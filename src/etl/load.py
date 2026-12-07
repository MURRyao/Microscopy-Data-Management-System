"""MinIO operations. Raw objects are intentionally never deleted here."""

from pathlib import Path
from uuid import UUID, uuid4

from minio import Minio
from minio.commonconfig import CopySource

from config import (
    MINIO_BUCKET,
    MINIO_ENDPOINT,
    MINIO_INGEST_ACCESS_KEY,
    MINIO_INGEST_SECRET_KEY,
    MINIO_PROMOTER_ACCESS_KEY,
    MINIO_PROMOTER_SECRET_KEY,
    MINIO_SECURE,
)


class ObjectStore:
    def __init__(self, bucket: str = MINIO_BUCKET):
        self.bucket = bucket
        self._ingest = Minio(
            MINIO_ENDPOINT,
            access_key=MINIO_INGEST_ACCESS_KEY,
            secret_key=MINIO_INGEST_SECRET_KEY,
            secure=MINIO_SECURE,
        )
        self._promoter = Minio(
            MINIO_ENDPOINT,
            access_key=MINIO_PROMOTER_ACCESS_KEY,
            secret_key=MINIO_PROMOTER_SECRET_KEY,
            secure=MINIO_SECURE,
        )

    def ingest(self, event_id: UUID, source: Path) -> str:
        key = f"ingest/{event_id}/{source.name}"
        self._ingest.fput_object(self.bucket, key, str(source))
        return key

    def assert_size(self, key: str, expected_size: int) -> None:
        actual_size = self._promoter.stat_object(self.bucket, key).size
        if actual_size != expected_size:
            raise ValueError(
                f"Размер объекта MinIO ({actual_size}) не совпадает с размером файла ({expected_size})."
            )

    def promote_to_raw(self, ingest_key: str, asset_id: UUID, file_format: str) -> str:
        raw_key = f"raw/{asset_id}/original.{file_format}"
        self._promoter.copy_object(
            self.bucket,
            raw_key,
            CopySource(self.bucket, ingest_key),
        )
        return raw_key

    def delete_ingest(self, key: str) -> None:
        if not key.startswith("ingest/"):
            raise ValueError("Удалять можно только временные объекты ingest.")
        self._promoter.remove_object(self.bucket, key)

    def quarantine(self, key: str, event_id: UUID) -> str:
        if not key.startswith("ingest/"):
            raise ValueError("В quarantine можно перемещать только ingest-объекты.")
        filename = key.rsplit("/", 1)[-1]
        destination = f"quarantine/{event_id}/{filename}"
        self._promoter.copy_object(self.bucket, destination, CopySource(self.bucket, key))
        self._promoter.remove_object(self.bucket, key)
        return destination

    @staticmethod
    def new_asset_id() -> UUID:
        return uuid4()
