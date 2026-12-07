# Lakehouse v1

## Data contract

The uploader accepts only `.nd2`, `.tif` and `.tiff` originals. An upload must
select an existing experiment and instrument. Operator, subject, resolution,
channel count, IHC markers and structure assessments are optional. A supplied
subject must include genetic line, sex (`male` or `female`) and age in weeks.

`data_assets` is the canonical record of a stored file. It contains the legacy
`images` identity, storage location, resolution, channel count and upload time.
`subjects`, `asset_structure_assessments` and `asset_marker_assessments` hold
the former mouse, structure and IHC relationships. See `postgres_init.sql` for
the authoritative constraints and seeded controlled vocabularies.

Administrators create experiments before uploads, for example:

```sql
INSERT INTO experiments (name, description) VALUES ('pilot-001', 'Initial pilot');
```

The legacy Docker volume contains an incompatible demonstration schema. Before
first lakehouse startup, remove it only when its contents are confirmed
disposable: `docker compose -f config/docker-compose.yml down -v`. This is a
destructive local operation and is not part of the application startup.

## Object lifecycle

`ingest/` is temporary. A validated object is copied to
`raw/<asset_uuid>/original.<extension>` and catalogued as `committed`; it is
never deleted by the application or Airflow. Failed temporary uploads may be
moved to `quarantine/`. `derived/` is reserved for future transformed data.

The MinIO bootstrap removes anonymous access and creates a write-only ingest
account plus a promoter account. Neither can delete objects under `raw/`.
Manual raw deletion is an infrastructure-administrator procedure outside this
application.

## Capacity and resilience

All zones share a 10 TiB useful-data limit. Alerts are required at 8 TiB and
9.5 TiB; uploads stop at 10 TiB. Maintaining 25% free capacity requires at
least 13.34 TiB usable formatted physical storage. v1 intentionally has one
copy only, so it provides no RPO/RTO guarantee.

The daily Airflow integrity audit compares catalogued raw objects with MinIO
size. On the first day of a month it also recalculates SHA-256. Any mismatch is
recorded and fails the task; the raw object is not removed.
