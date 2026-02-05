from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Dict, List, Optional


@dataclass(frozen=True)
class Settings:
    db_path: str
    database_url: Optional[str]  # e.g., postgresql://user:pass@host:port/dbname
    fixtures_dir: str
    default_place_types: List[str]
    detail_rating_threshold: float
    recrawl_days_by_type: Dict[str, int]
    enrichment_retry_days: int
    google_api_key: Optional[str]
    google_language: str
    google_region: Optional[str]
    google_min_interval_seconds: float
    google_max_result_count: int
    split_threshold: int
    max_split_depth: int
    min_grid_radius_m: int


def load_settings() -> Settings:
    base_dir = os.path.dirname(os.path.dirname(__file__))
    db_path = os.getenv("AIES_DB_PATH", os.path.join(base_dir, "data", "aies.db"))
    database_url = os.getenv("DATABASE_URL")
    fixtures_dir = os.getenv("AIES_FIXTURES_DIR", os.path.join(base_dir, "data", "fixtures"))

    default_place_types = [
        "restaurant",
        "cafe",
        "bar",
        "entertainment",
        "bakery",
    ]

    recrawl_days_by_type = {
        "restaurant": 30,
        "cafe": 45,
        "bar": 45,
        "entertainment": 60,
        "bakery": 45,
    }

    return Settings(
        db_path=db_path,
        database_url=database_url,
        fixtures_dir=fixtures_dir,
        default_place_types=default_place_types,
        detail_rating_threshold=float(os.getenv("AIES_DETAIL_RATING_THRESHOLD", "4.3")),
        recrawl_days_by_type=recrawl_days_by_type,
        enrichment_retry_days=int(os.getenv("AIES_ENRICHMENT_RETRY_DAYS", "14")),
        google_api_key=os.getenv("GOOGLE_MAPS_API_KEY") or os.getenv("AIES_GOOGLE_API_KEY"),
        google_language=os.getenv("AIES_GOOGLE_LANGUAGE", "en"),
        google_region=os.getenv("AIES_GOOGLE_REGION"),
        google_min_interval_seconds=float(os.getenv("AIES_GOOGLE_MIN_INTERVAL_SECONDS", "0.2")),
        google_max_result_count=int(os.getenv("AIES_GOOGLE_MAX_RESULT_COUNT", "20")),
        split_threshold=int(os.getenv("AIES_SPLIT_THRESHOLD", "19")),
        max_split_depth=int(os.getenv("AIES_MAX_SPLIT_DEPTH", "3")),
        min_grid_radius_m=int(os.getenv("AIES_MIN_GRID_RADIUS_M", "150")),
    )
