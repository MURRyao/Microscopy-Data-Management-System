"""Read-only integrity audit for committed raw lakehouse objects.

The DAG never deletes a raw object.  Any mismatch is recorded in the catalog
and intentionally fails the task so it is visible in Airflow.
"""

import hashlib
import os
from datetime import datetime, timedelta
from uuid import uuid4

import psycopg2
from airflow import DAG
from airflow.exceptions import AirflowException
from airflow.operators.python import PythonOperator
from minio import Minio


def _catalog_connection():
    return psycopg2.connect(
        os.getenv(
            "CATALOG_DSN",
            "dbname=microscopy_db user=microscopy password=microscopy host=postgres port=5432",
        )
    )


def _client():
    return Minio(
        os.getenv("MINIO_ENDPOINT", "minio:9000"),
        access_key=os.getenv("MINIO_PROMOTER_ACCESS_KEY", "lakehouse-promoter"),
        secret_key=os.getenv("MINIO_PROMOTER_SECRET_KEY", "lakehouse-promoter-secret"),
        secure=os.getenv("MINIO_SECURE", "false").lower() == "true",
    )


def _sha256_from_minio(client, bucket, key):
    response = client.get_object(bucket, key)
    digest = hashlib.sha256()
    try:
        for chunk in response.stream(1024 * 1024):
            digest.update(chunk)
    finally:
        response.close()
        response.release_conn()
    return digest.hexdigest()


def _record_mismatch(cur, asset, reason):
    cur.execute(
        "UPDATE data_assets SET lifecycle_status = 'integrity_error' WHERE asset_id = %s",
        (asset["asset_id"],),
    )
    cur.execute(
        """
        INSERT INTO upload_events
            (event_id, asset_id, original_filename, sha256, byte_size, status, error_message, completed_at)
        VALUES (%s, %s, %s, %s, %s, 'reconciliation_required', %s, NOW())
        """,
        (uuid4(), asset["asset_id"], asset["original_filename"], asset["sha256"], asset["byte_size"], reason),
    )


def audit_raw_integrity(**context):
    check_hash = context["logical_date"].day == 1
    bucket = os.getenv("MINIO_BUCKET", "microscopy-data")
    client = _client()
    failures = []
    with _catalog_connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT asset_id, original_filename, storage_key, sha256, byte_size
                FROM data_assets WHERE lifecycle_status = 'committed'
                """
            )
            columns = [column.name for column in cur.description]
            assets = [dict(zip(columns, row)) for row in cur.fetchall()]
            for asset in assets:
                try:
                    stat = client.stat_object(bucket, asset["storage_key"])
                    if stat.size != asset["byte_size"]:
                        raise ValueError(f"size mismatch: catalog={asset['byte_size']}, minio={stat.size}")
                    if check_hash and _sha256_from_minio(client, bucket, asset["storage_key"]) != asset["sha256"]:
                        raise ValueError("SHA-256 mismatch")
                except Exception as exc:
                    _record_mismatch(cur, asset, str(exc))
                    failures.append(f"{asset['asset_id']}: {exc}")
    if failures:
        raise AirflowException("Raw integrity mismatches: " + "; ".join(failures))


with DAG(
    dag_id="microscopy_raw_integrity_audit",
    start_date=datetime(2026, 7, 22),
    schedule_interval=timedelta(days=1),
    catchup=False,
    max_active_runs=1,
    tags=["microscopy", "lakehouse", "integrity"],
) as dag:
    audit_task = PythonOperator(
        task_id="audit_raw_integrity",
        python_callable=audit_raw_integrity,
        retries=2,
        retry_delay=timedelta(minutes=10),
    )
