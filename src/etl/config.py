"""Runtime configuration for the local lakehouse services."""

import os


def _env(name: str, default: str) -> str:
    return os.getenv(name, default)


CATALOG_DSN = _env(
    "CATALOG_DSN",
    "dbname=microscopy_db user=microscopy password=microscopy host=localhost port=5432",
)
MINIO_ENDPOINT = _env("MINIO_ENDPOINT", "localhost:9000")
MINIO_SECURE = _env("MINIO_SECURE", "false").lower() == "true"
MINIO_BUCKET = _env("MINIO_BUCKET", "microscopy-data")
MINIO_INGEST_ACCESS_KEY = _env("MINIO_INGEST_ACCESS_KEY", "lakehouse-ingest")
MINIO_INGEST_SECRET_KEY = _env("MINIO_INGEST_SECRET_KEY", "lakehouse-ingest-secret")
MINIO_PROMOTER_ACCESS_KEY = _env("MINIO_PROMOTER_ACCESS_KEY", "lakehouse-promoter")
MINIO_PROMOTER_SECRET_KEY = _env("MINIO_PROMOTER_SECRET_KEY", "lakehouse-promoter-secret")

USEFUL_CAPACITY_BYTES = 10 * 1024**4
WARNING_CAPACITY_BYTES = 8 * 1024**4
CRITICAL_CAPACITY_BYTES = int(9.5 * 1024**4)
UPLOADER_VERSION = "lakehouse-v1"
