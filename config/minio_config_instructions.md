# MinIO Configuration Instructions

The Docker Compose bootstrap creates the private `microscopy-data` bucket and
two least-privilege accounts. The ingest account can write only to `ingest/`.
The promoter account can read/delete `ingest/` and read/write `raw/` and
`quarantine/`; it cannot delete `raw/`.

## 1. Accessing MinIO Console

After running the project's infrastructure via Docker Compose, the MinIO web console becomes available at:

http://localhost:9001

Use the credentials specified in the `docker-compose.yml` file.

## 2. Creating a Bucket

The bootstrap creates the storage bucket:

microscopy-data

Objects use `ingest/`, `raw/`, `derived/`, and `quarantine/` prefixes. Do not
enable anonymous download: raw microscopy data is catalogued through PostgreSQL
and remains private.

## 3. Connecting to MinIO Programmatically

Below is a basic template for connecting to MinIO using a Python SDK. Full examples will be added in future updates.

```python
from minio import Minio

client = Minio(
    "localhost:9000",
    access_key="YOUR_ACCESS_KEY",
    secret_key="YOUR_SECRET_KEY",
    secure=False
)
