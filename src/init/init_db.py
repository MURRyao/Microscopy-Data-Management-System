"""Initialize the lakehouse catalog outside Docker for local development."""

from pathlib import Path

import psycopg
from psycopg.errors import DuplicateDatabase


DB_NAME = "microscopy_db"
BASE_DIR = Path(__file__).resolve().parent
SQL_FILE = BASE_DIR.parent.parent / "config" / "postgres_init.sql"


def main():
    raw_sql = SQL_FILE.read_text()
    _, schema_sql = raw_sql.split("\\connect microscopy_db", 1)
    with psycopg.connect(
        "dbname=postgres user=microscopy password=microscopy host=localhost port=5432",
        autocommit=True,
    ) as conn:
        with conn.cursor() as cur:
            try:
                cur.execute(f"CREATE DATABASE {DB_NAME}")
            except DuplicateDatabase:
                pass
    with psycopg.connect(
        "dbname=microscopy_db user=microscopy password=microscopy host=localhost port=5432"
    ) as conn:
        with conn.cursor() as cur:
            cur.execute(schema_sql)


if __name__ == "__main__":
    main()
