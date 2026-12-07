from __future__ import annotations

from typing import Any

from config import CRITICAL_CAPACITY_BYTES, WARNING_CAPACITY_BYTES
from load import ObjectStore
from repository import CatalogRepository
from transform import PreparedAsset, validate_and_prepare


class ETLModel:
    def __init__(self, repository: CatalogRepository | None = None, store: ObjectStore | None = None):
        self.repository = repository or CatalogRepository()
        self.store = store or ObjectStore()

    @staticmethod
    def validate_metadata(metadata: dict[str, Any]) -> None:
        if not metadata.get("experiment_id"):
            raise ValueError("Выберите эксперимент.")
        if not metadata.get("instrument_id"):
            raise ValueError("Выберите прибор.")
        if metadata.get("channel_count") is not None and metadata["channel_count"] <= 0:
            raise ValueError("Число каналов должно быть положительным.")
        subject = metadata.get("subject")
        if subject:
            if (
                not subject.get("genetic_line")
                or subject.get("sex") is None
                or subject.get("age_weeks") is None
            ):
                raise ValueError("Для субъекта обязательны линия, пол и возраст.")
            if subject["sex"] not in {"male", "female"}:
                raise ValueError("Пол субъекта должен быть male или female.")
            if subject["age_weeks"] < 0:
                raise ValueError("Возраст не может быть отрицательным.")

    def run_etl(self, file_path: str, metadata: dict[str, Any]) -> dict[str, Any]:
        self.validate_metadata(metadata)
        prepared = validate_and_prepare(file_path)
        event_id = self.repository.create_pending_event(prepared.path.name, prepared.sha256, prepared.byte_size)

        try:
            existing = self.repository.existing_asset(prepared.sha256)
            if existing:
                self.repository.mark_deduplicated(event_id, existing["asset_id"])
                return {"asset_id": existing["asset_id"], "deduplicated": True, "capacity_level": None}

            projected_usage = self.repository.ensure_capacity(prepared.byte_size)
            ingest_key = self.store.ingest(event_id, prepared.path)
            self.store.assert_size(ingest_key, prepared.byte_size)
            asset_id = self.store.new_asset_id()
            raw_key = self.store.promote_to_raw(ingest_key, asset_id, prepared.file_format)
            reconciliation_required = False
            try:
                committed_id = self.repository.commit_asset(
                    event_id,
                    asset_id,
                    metadata,
                    prepared,
                    self.store.bucket,
                    raw_key,
                )
            except Exception as exc:
                # A raw copy may already exist. It is intentionally retained for the audit DAG.
                self.repository.mark_reconciliation_required(event_id, None, exc)
                reconciliation_required = True
                try:
                    self.store.quarantine(ingest_key, event_id)
                except Exception:
                    pass
                raise
            self.store.delete_ingest(ingest_key)
            level = "critical" if projected_usage >= CRITICAL_CAPACITY_BYTES else (
                "warning" if projected_usage >= WARNING_CAPACITY_BYTES else None
            )
            return {"asset_id": committed_id, "deduplicated": committed_id != asset_id, "capacity_level": level}
        except Exception as exc:
            if not locals().get("reconciliation_required", False):
                try:
                    self.repository.mark_failed(event_id, exc)
                except Exception:
                    pass
            raise

    def reference_data(self) -> dict[str, list[dict[str, Any]]]:
        return self.repository.references()

    def search(self, filters: dict[str, Any]) -> list[dict[str, Any]]:
        return self.repository.search_assets(filters)
