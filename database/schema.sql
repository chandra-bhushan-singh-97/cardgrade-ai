-- PostgreSQL production-oriented starting schema. For local MVP, SQLAlchemy creates equivalent tables.
CREATE TABLE users (
  id BIGSERIAL PRIMARY KEY,
  email VARCHAR(255) NOT NULL UNIQUE,
  display_name VARCHAR(120),
  role VARCHAR(30) NOT NULL DEFAULT 'collector',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CHECK (role IN ('collector','inspector','admin'))
);

CREATE TABLE card_references (
  id BIGSERIAL PRIMARY KEY,
  category VARCHAR(40) NOT NULL,
  manufacturer VARCHAR(120),
  year INTEGER,
  set_name VARCHAR(180),
  card_name VARCHAR(180),
  card_number VARCHAR(80),
  variant VARCHAR(120),
  verification_status VARCHAR(40) NOT NULL DEFAULT 'unverified',
  source_notes TEXT,
  front_image_path VARCHAR(500),
  back_image_path VARCHAR(500),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_card_references_lookup
  ON card_references(category, manufacturer, year, set_name, card_number);

CREATE TABLE inspections (
  id BIGSERIAL PRIMARY KEY,
  public_id UUID NOT NULL UNIQUE,
  user_id BIGINT REFERENCES users(id),
  category VARCHAR(40) NOT NULL,
  card_name VARCHAR(180),
  set_name VARCHAR(180),
  card_number VARCHAR(80),
  front_image_path VARCHAR(500) NOT NULL,
  back_image_path VARCHAR(500) NOT NULL,
  status VARCHAR(40) NOT NULL DEFAULT 'processing',
  risk_level VARCHAR(40) NOT NULL DEFAULT 'inconclusive',
  risk_score DOUBLE PRECISION,
  quality_report JSONB NOT NULL DEFAULT '{}'::jsonb,
  findings JSONB NOT NULL DEFAULT '[]'::jsonb,
  limitations JSONB NOT NULL DEFAULT '[]'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX ix_inspections_created_at ON inspections(created_at DESC);
