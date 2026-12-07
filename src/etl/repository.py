"""PostgreSQL catalog access for lakehouse assets."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row

from config import CATALOG_DSN, USEFUL_CAPACITY_BYTES, UPLOADER_VERSION


class CapacityExceededError(ValueError):
    pass


class CatalogRepository:
    def __init__(self, dsn: str = CATALOG_DSN):
        self.dsn = dsn

    def _connect(self):
        return psycopg.connect(self.dsn, row_factory=dict_row)

    def create_pending_event(self, original_filename: str, sha256: str, byte_size: int) -> UUID:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                INSERT INTO upload_events (event_id, original_filename, sha256, byte_size, status)
                VALUES (%s, %s, %s, %s, 'pending') RETURNING event_id
                """,
                (uuid4(), original_filename, sha256, byte_size),
            )
            return cur.fetchone()["event_id"]

    def existing_asset(self, sha256: str) -> dict[str, Any] | None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """SELECT asset_id, storage_bucket, storage_key FROM data_assets
                   WHERE sha256 = %s AND lifecycle_status = 'committed'""",
                (sha256,),
            )
            return cur.fetchone()

    def ensure_capacity(self, incoming_bytes: int) -> int:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT committed_bytes FROM lakehouse_storage_usage")
            used = cur.fetchone()["committed_bytes"]
        if used + incoming_bytes > USEFUL_CAPACITY_BYTES:
            raise CapacityExceededError("Достигнут лимит полезной ёмкости lakehouse: 10 ТиБ.")
        return used + incoming_bytes

    def mark_deduplicated(self, event_id: UUID, asset_id: UUID) -> None:
        self._complete_event(event_id, asset_id, "deduplicated")

    def mark_failed(self, event_id: UUID, error: Exception | str) -> None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """UPDATE upload_events
                   SET status = 'failed', error_message = %s, completed_at = NOW()
                   WHERE event_id = %s""",
                (str(error), event_id),
            )

    def mark_reconciliation_required(
        self, event_id: UUID, asset_id: UUID | None, error: Exception | str
    ) -> None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """UPDATE upload_events
                   SET asset_id = %s, status = 'reconciliation_required',
                       error_message = %s, completed_at = NOW()
                   WHERE event_id = %s""",
                (asset_id, str(error), event_id),
            )

    def commit_asset(
        self,
        event_id: UUID,
        asset_id: UUID,
        metadata: dict[str, Any],
        prepared: Any,
        storage_bucket: str,
        storage_key: str,
    ) -> UUID:
        """Persist one confirmed raw object and all legacy-image equivalents atomically."""
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT asset_id FROM data_assets WHERE sha256 = %s", (prepared.sha256,))
            existing = cur.fetchone()
            if existing:
                self._complete_event_in_cursor(cur, event_id, existing["asset_id"], "deduplicated")
                return existing["asset_id"]

            subject_id = self._upsert_subject(cur, metadata)
            cur.execute(
                """
                INSERT INTO data_assets (
                    asset_id, data_type, file_format, original_filename, storage_bucket,
                    storage_key, byte_size, sha256, image_resolution, channel_count,
                    subject_id, experiment_id, instrument_id, operator_id, uploader_version
                ) VALUES (%s, 'microscopy_raw', %s, %s, %s, %s, %s, %s, %s, %s,
                          %s, %s, %s, %s, %s)
                """,
                (
                    asset_id,
                    prepared.file_format,
                    prepared.path.name,
                    storage_bucket,
                    storage_key,
                    prepared.byte_size,
                    prepared.sha256,
                    metadata.get("image_resolution") or None,
                    metadata.get("channel_count"),
                    subject_id,
                    metadata["experiment_id"],
                    metadata["instrument_id"],
                    metadata.get("operator_id") or None,
                    UPLOADER_VERSION,
                ),
            )
            self._insert_assessments(cur, asset_id, "asset_marker_assessments", "marker_code", metadata["markers"])
            self._insert_assessments(
                cur, asset_id, "asset_structure_assessments", "structure_code", metadata["structures"]
            )
            self._complete_event_in_cursor(cur, event_id, asset_id, "committed")
            return asset_id

    @staticmethod
    def _insert_assessments(cur, asset_id: UUID, table: str, code_column: str, values: dict[str, bool]) -> None:
        for code, present in values.items():
            cur.execute(
                f"INSERT INTO {table} (asset_id, {code_column}, present) VALUES (%s, %s, %s)",
                (asset_id, code, bool(present)),
            )

    @staticmethod
    def _upsert_subject(cur, metadata: dict[str, Any]) -> UUID | None:
        subject = metadata.get("subject")
        if not subject:
            return None
        cur.execute(
            """
            INSERT INTO subjects (genetic_line, sex, age_weeks)
            VALUES (%s, %s, %s)
            ON CONFLICT (genetic_line, sex, age_weeks)
            DO UPDATE SET genetic_line = EXCLUDED.genetic_line
            RETURNING subject_id
            """,
            (subject["genetic_line"], subject["sex"], subject["age_weeks"]),
        )
        return cur.fetchone()["subject_id"]

    def _complete_event(self, event_id: UUID, asset_id: UUID, status: str) -> None:
        with self._connect() as conn, conn.cursor() as cur:
            self._complete_event_in_cursor(cur, event_id, asset_id, status)

    @staticmethod
    def _complete_event_in_cursor(cur, event_id: UUID, asset_id: UUID, status: str) -> None:
        cur.execute(
            """UPDATE upload_events SET asset_id = %s, status = %s, completed_at = NOW()
               WHERE event_id = %s""",
            (asset_id, status, event_id),
        )

    def references(self) -> dict[str, list[dict[str, Any]]]:
        with self._connect() as conn, conn.cursor() as cur:
            def rows(query: str):
                cur.execute(query)
                return list(cur.fetchall())

            return {
                "experiments": rows("SELECT experiment_id, name FROM experiments ORDER BY name"),
                "instruments": rows("SELECT instrument_id, name FROM instruments ORDER BY name"),
                "operators": rows("SELECT operator_id, login FROM operators ORDER BY login"),
                "markers": rows("SELECT marker_code, display_name FROM marker_definitions ORDER BY marker_code"),
                "structures": rows("SELECT structure_code, display_name FROM structure_definitions ORDER BY structure_code"),
            }

    def search_assets(self, filters: dict[str, Any]) -> list[dict[str, Any]]:
        clauses = ["a.lifecycle_status = 'committed'"]
        params: list[Any] = []
        if filters.get("experiment_id"):
            clauses.append("a.experiment_id = %s")
            params.append(filters["experiment_id"])
        if filters.get("sex"):
            clauses.append("s.sex = %s")
            params.append(filters["sex"])
        if filters.get("age_from") is not None:
            clauses.append("s.age_weeks >= %s")
            params.append(filters["age_from"])
        if filters.get("age_to") is not None:
            clauses.append("s.age_weeks <= %s")
            params.append(filters["age_to"])
        if filters.get("date_from"):
            clauses.append("a.uploaded_at >= %s")
            params.append(filters["date_from"])
        if filters.get("date_to"):
            clauses.append("a.uploaded_at < %s")
            params.append(filters["date_to"])
        for marker_code in filters.get("markers", []):
            clauses.append(
                "EXISTS (SELECT 1 FROM asset_marker_assessments ama "
                "WHERE ama.asset_id = a.asset_id AND ama.marker_code = %s AND ama.present)"
            )
            params.append(marker_code)
        query = f"""
            SELECT a.asset_id, a.original_filename, e.name AS experiment_name,
                   i.name AS instrument_name, a.uploaded_at, a.file_format, a.byte_size,
                   a.image_resolution, a.channel_count, a.lifecycle_status,
                   a.storage_bucket || '/' || a.storage_key AS s3_uri
            FROM data_assets a
            JOIN experiments e ON e.experiment_id = a.experiment_id
            JOIN instruments i ON i.instrument_id = a.instrument_id
            LEFT JOIN subjects s ON s.subject_id = a.subject_id
            WHERE {' AND '.join(clauses)}
            ORDER BY a.uploaded_at DESC
            LIMIT 100
        """
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(query, params)
            return list(cur.fetchall())
