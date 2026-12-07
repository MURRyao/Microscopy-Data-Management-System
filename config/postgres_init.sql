-- This file is run by the official Postgres image through psql.
-- Airflow keeps its metadata in airflow_db; the lakehouse catalog is isolated.
CREATE DATABASE microscopy_db;
\connect microscopy_db

CREATE EXTENSION IF NOT EXISTS pgcrypto;

CREATE TABLE experiments (
    experiment_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(200) NOT NULL UNIQUE,
    description TEXT,
    experiment_date TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE instruments (
    instrument_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name VARCHAR(100) NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE operators (
    operator_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    login VARCHAR(100) NOT NULL UNIQUE,
    first_name VARCHAR(100),
    last_name VARCHAR(100),
    role VARCHAR(50),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE subjects (
    subject_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    genetic_line VARCHAR(100) NOT NULL,
    sex VARCHAR(10) NOT NULL CHECK (sex IN ('male', 'female')),
    age_weeks INTEGER NOT NULL CHECK (age_weeks >= 0),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (genetic_line, sex, age_weeks)
);

CREATE TABLE marker_definitions (
    marker_code VARCHAR(64) PRIMARY KEY,
    display_name VARCHAR(100) NOT NULL
);

CREATE TABLE structure_definitions (
    structure_code VARCHAR(64) PRIMARY KEY,
    display_name VARCHAR(150) NOT NULL,
    category VARCHAR(32) NOT NULL CHECK (category IN ('region', 'phenotype'))
);

CREATE TABLE data_assets (
    asset_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    data_type VARCHAR(64) NOT NULL DEFAULT 'microscopy_raw',
    file_format VARCHAR(16) NOT NULL CHECK (file_format IN ('nd2', 'tif', 'tiff')),
    original_filename TEXT NOT NULL,
    storage_bucket TEXT NOT NULL,
    storage_key TEXT NOT NULL,
    byte_size BIGINT NOT NULL CHECK (byte_size >= 0),
    sha256 CHAR(64) NOT NULL UNIQUE,
    lifecycle_status VARCHAR(32) NOT NULL DEFAULT 'committed'
        CHECK (lifecycle_status IN ('committed', 'integrity_error')),
    image_resolution VARCHAR(50),
    channel_count INTEGER CHECK (channel_count IS NULL OR channel_count > 0),
    subject_id UUID REFERENCES subjects(subject_id),
    experiment_id UUID NOT NULL REFERENCES experiments(experiment_id),
    instrument_id UUID NOT NULL REFERENCES instruments(instrument_id),
    operator_id UUID REFERENCES operators(operator_id),
    uploaded_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    uploader_version VARCHAR(50) NOT NULL DEFAULT 'lakehouse-v1',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (storage_bucket, storage_key)
);

CREATE TABLE asset_marker_assessments (
    asset_id UUID NOT NULL REFERENCES data_assets(asset_id) ON DELETE CASCADE,
    marker_code VARCHAR(64) NOT NULL REFERENCES marker_definitions(marker_code),
    present BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (asset_id, marker_code)
);

CREATE TABLE asset_structure_assessments (
    asset_id UUID NOT NULL REFERENCES data_assets(asset_id) ON DELETE CASCADE,
    structure_code VARCHAR(64) NOT NULL REFERENCES structure_definitions(structure_code),
    present BOOLEAN NOT NULL DEFAULT FALSE,
    PRIMARY KEY (asset_id, structure_code)
);

CREATE TABLE upload_events (
    event_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    asset_id UUID REFERENCES data_assets(asset_id),
    original_filename TEXT NOT NULL,
    sha256 CHAR(64) NOT NULL,
    byte_size BIGINT NOT NULL CHECK (byte_size >= 0),
    status VARCHAR(32) NOT NULL CHECK (status IN (
        'pending', 'committed', 'deduplicated', 'failed', 'reconciliation_required'
    )),
    error_message TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE INDEX data_assets_experiment_idx ON data_assets(experiment_id);
CREATE INDEX data_assets_instrument_idx ON data_assets(instrument_id);
CREATE INDEX data_assets_subject_idx ON data_assets(subject_id);
CREATE INDEX data_assets_uploaded_at_idx ON data_assets(uploaded_at DESC);
CREATE INDEX subjects_sex_age_idx ON subjects(sex, age_weeks);
CREATE INDEX asset_marker_present_idx ON asset_marker_assessments(marker_code, asset_id) WHERE present;
CREATE INDEX asset_structure_present_idx ON asset_structure_assessments(structure_code, asset_id) WHERE present;
CREATE INDEX upload_events_status_idx ON upload_events(status, created_at DESC);

CREATE VIEW lakehouse_storage_usage AS
SELECT COALESCE(SUM(byte_size), 0) AS committed_bytes
FROM data_assets
WHERE lifecycle_status = 'committed';

INSERT INTO instruments(name) VALUES ('Nikon');
INSERT INTO operators(login, first_name, last_name, role)
VALUES ('admin', 'admin', 'admin', 'administrator');
INSERT INTO marker_definitions(marker_code, display_name) VALUES
    ('dapi', 'DAPI'), ('sma', 'SMA'), ('lyve1', 'LYVE-1'), ('cd68', 'CD68');
INSERT INTO structure_definitions(structure_code, display_name, category) VALUES
    ('meninges', 'Оболочки', 'region'),
    ('brain', 'Головной мозг', 'region'),
    ('superior_sagittal_sinus', 'Верхний сагиттальный синус', 'region'),
    ('confluence_of_sinuses', 'Слияние синусов', 'region'),
    ('transverse_sinus', 'Поперечный синус', 'region'),
    ('cortex', 'Кора', 'region'),
    ('thalamus', 'Таламус', 'region'),
    ('hypothalamus', 'Гипоталамус', 'region'),
    ('lymphatic_vessels', 'Лимфатические сосуды', 'phenotype');
