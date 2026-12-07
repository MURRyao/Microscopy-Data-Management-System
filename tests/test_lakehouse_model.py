import sys
import tempfile
import types
import unittest
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src" / "etl"))

# Unit tests inject storage/database fakes, so they do not need local services.
if "minio" not in sys.modules:
    minio_module = types.ModuleType("minio")
    minio_module.Minio = object
    minio_commonconfig = types.ModuleType("minio.commonconfig")
    minio_commonconfig.CopySource = object
    sys.modules["minio"] = minio_module
    sys.modules["minio.commonconfig"] = minio_commonconfig
if "psycopg" not in sys.modules:
    psycopg_module = types.ModuleType("psycopg")
    psycopg_module.connect = lambda *args, **kwargs: None
    psycopg_rows = types.ModuleType("psycopg.rows")
    psycopg_rows.dict_row = object
    sys.modules["psycopg"] = psycopg_module
    sys.modules["psycopg.rows"] = psycopg_rows

from extract import extract_image
from load import ObjectStore
from model import ETLModel


class FakeRepository:
    def __init__(self, existing=None):
        self.existing = existing
        self.events = []

    def create_pending_event(self, *_):
        event_id = uuid4()
        self.events.append(("pending", event_id))
        return event_id

    def existing_asset(self, _):
        return self.existing

    def ensure_capacity(self, _):
        return 1

    def mark_deduplicated(self, event_id, asset_id):
        self.events.append(("deduplicated", event_id, asset_id))

    def commit_asset(self, event_id, asset_id, *_):
        self.events.append(("committed", event_id, asset_id))
        return asset_id

    def mark_failed(self, event_id, error):
        self.events.append(("failed", event_id, str(error)))

    def mark_reconciliation_required(self, event_id, asset_id, error):
        self.events.append(("reconciliation_required", event_id, asset_id, str(error)))


class FakeStore:
    bucket = "microscopy-data"

    def __init__(self):
        self.deleted = []

    def ingest(self, event_id, source):
        return f"ingest/{event_id}/{source.name}"

    def assert_size(self, *_):
        return None

    def new_asset_id(self):
        return uuid4()

    def promote_to_raw(self, _, asset_id, extension):
        return f"raw/{asset_id}/original.{extension}"

    def delete_ingest(self, key):
        self.deleted.append(key)

    def quarantine(self, *_):
        return "quarantine/test"


def metadata():
    return {
        "experiment_id": str(uuid4()),
        "instrument_id": str(uuid4()),
        "operator_id": None,
        "image_resolution": "0.25 um/px",
        "channel_count": 3,
        "subject": {"genetic_line": "C57BL/6", "sex": "female", "age_weeks": 12},
        "markers": {"dapi": True, "sma": False, "lyve1": False, "cd68": False},
        "structures": {"meninges": True, "brain": False},
    }


class LakehouseModelTests(unittest.TestCase):
    def _file(self, suffix):
        handle = tempfile.NamedTemporaryFile(suffix=suffix, delete=False)
        handle.write(b"microscopy raw")
        handle.close()
        self.addCleanup(lambda: Path(handle.name).unlink(missing_ok=True))
        return handle.name

    def test_accepts_nd2_and_tiff_extensions(self):
        self.assertEqual(extract_image(self._file(".ND2")).suffix, ".ND2")
        self.assertEqual(extract_image(self._file(".tiff")).suffix, ".tiff")

    def test_rejects_png(self):
        with self.assertRaises(ValueError):
            extract_image(self._file(".png"))

    def test_upload_promotes_raw_and_removes_only_ingest(self):
        repository, store = FakeRepository(), FakeStore()
        result = ETLModel(repository, store).run_etl(self._file(".tif"), metadata())
        self.assertFalse(result["deduplicated"])
        self.assertTrue(store.deleted[0].startswith("ingest/"))
        self.assertEqual(repository.events[-1][0], "committed")

    def test_same_hash_is_idempotent(self):
        asset_id = uuid4()
        repository, store = FakeRepository({"asset_id": asset_id}), FakeStore()
        result = ETLModel(repository, store).run_etl(self._file(".nd2"), metadata())
        self.assertTrue(result["deduplicated"])
        self.assertFalse(store.deleted)
        self.assertEqual(repository.events[-1][0], "deduplicated")

    def test_zero_age_is_allowed(self):
        data = metadata()
        data["subject"]["age_weeks"] = 0
        ETLModel.validate_metadata(data)

    def test_raw_key_cannot_be_deleted_by_object_store(self):
        store = ObjectStore.__new__(ObjectStore)
        with self.assertRaises(ValueError):
            store.delete_ingest("raw/abc/original.nd2")

    def test_schema_preserves_all_legacy_images_columns(self):
        schema = (Path(__file__).resolve().parents[1] / "config" / "postgres_init.sql").read_text()
        for required_column in (
            "asset_id UUID PRIMARY KEY",  # images.id
            "subject_id UUID REFERENCES subjects",  # images.mouse_id
            "experiment_id UUID NOT NULL REFERENCES experiments",  # images.experiment_id
            "storage_bucket TEXT NOT NULL",  # images.s3_path
            "storage_key TEXT NOT NULL",
            "image_resolution VARCHAR(50)",  # images.resolution
            "channel_count INTEGER",  # images.channels
            "uploaded_at TIMESTAMPTZ NOT NULL",  # images.uploaded_at
            "CREATE TABLE asset_structure_assessments",  # images.structure_id
            "CREATE TABLE asset_marker_assessments",  # images.ihc_id
        ):
            self.assertIn(required_column, schema)
