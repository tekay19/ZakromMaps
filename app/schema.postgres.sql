CREATE TABLE IF NOT EXISTS countries (
  code TEXT PRIMARY KEY,
  name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cities (
  id BIGSERIAL PRIMARY KEY,
  country_code TEXT NOT NULL REFERENCES countries(code),
  name TEXT NOT NULL,
  bbox_min_lat DOUBLE PRECISION NOT NULL,
  bbox_min_lng DOUBLE PRECISION NOT NULL,
  bbox_max_lat DOUBLE PRECISION NOT NULL,
  bbox_max_lng DOUBLE PRECISION NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_cities_country_name
  ON cities(country_code, name);

CREATE TABLE IF NOT EXISTS districts (
  id BIGSERIAL PRIMARY KEY,
  city_id BIGINT NOT NULL REFERENCES cities(id),
  name TEXT NOT NULL,
  bbox_min_lat DOUBLE PRECISION NOT NULL,
  bbox_min_lng DOUBLE PRECISION NOT NULL,
  bbox_max_lat DOUBLE PRECISION NOT NULL,
  bbox_max_lng DOUBLE PRECISION NOT NULL,
  density_class TEXT NOT NULL
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_districts_city_name
  ON districts(city_id, name);

CREATE TABLE IF NOT EXISTS grids (
  id BIGSERIAL PRIMARY KEY,
  district_id BIGINT NOT NULL REFERENCES districts(id),
  center_lat DOUBLE PRECISION NOT NULL,
  center_lng DOUBLE PRECISION NOT NULL,
  radius_m INTEGER NOT NULL,
  parent_id BIGINT,
  depth INTEGER NOT NULL DEFAULT 0
);

CREATE UNIQUE INDEX IF NOT EXISTS idx_grids_unique
  ON grids(district_id, center_lat, center_lng, radius_m);

CREATE INDEX IF NOT EXISTS idx_grids_parent
  ON grids(parent_id);

CREATE TABLE IF NOT EXISTS grid_search_state (
  id BIGSERIAL PRIMARY KEY,
  grid_id BIGINT NOT NULL REFERENCES grids(id),
  place_type TEXT NOT NULL,
  last_crawled_at TEXT,
  next_crawl_at TEXT,
  status TEXT NOT NULL DEFAULT 'READY',
  UNIQUE(grid_id, place_type)
);

CREATE INDEX IF NOT EXISTS idx_grid_search_state_status_next_crawl
  ON grid_search_state(status, next_crawl_at);

CREATE TABLE IF NOT EXISTS places (
  id BIGSERIAL PRIMARY KEY,
  place_id TEXT NOT NULL UNIQUE,
  name TEXT NOT NULL,
  types_json TEXT NOT NULL,
  lat DOUBLE PRECISION NOT NULL,
  lng DOUBLE PRECISION NOT NULL,
  address TEXT,
  rating DOUBLE PRECISION,
  user_ratings_total INTEGER,
  website TEXT,
  phone TEXT,
  last_google_sync TEXT,
  last_enrichment TEXT,
  created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS place_contacts (
  id BIGSERIAL PRIMARY KEY,
  place_id BIGINT NOT NULL REFERENCES places(id),
  email TEXT NOT NULL,
  source TEXT NOT NULL,
  confidence DOUBLE PRECISION NOT NULL,
  found_at TEXT NOT NULL,
  UNIQUE(place_id, email)
);

CREATE TABLE IF NOT EXISTS place_socials (
  id BIGSERIAL PRIMARY KEY,
  place_id BIGINT NOT NULL REFERENCES places(id),
  platform TEXT NOT NULL,
  url TEXT NOT NULL,
  source TEXT NOT NULL,
  confidence DOUBLE PRECISION NOT NULL,
  found_at TEXT NOT NULL,
  UNIQUE(place_id, platform, url)
);
