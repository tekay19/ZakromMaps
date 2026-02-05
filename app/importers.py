from __future__ import annotations

import csv
import sqlite3
from dataclasses import dataclass
from typing import Iterable, List, Optional

from .config import Settings
from .grid import BoundingBox, choose_radius_m, generate_grid
from .grid_state import ensure_grid_state


@dataclass(frozen=True)
class DistrictRow:
    country_code: str
    city_name: str
    name: str
    bbox_min_lat: float
    bbox_min_lng: float
    bbox_max_lat: float
    bbox_max_lng: float
    density_class: str


def import_countries(conn: sqlite3.Connection, csv_path: str) -> int:
    with open(csv_path, "r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)

    inserted = 0
    for row in rows:
        code = row["code"].strip()
        name = row["name"].strip()
        conn.execute(
            "INSERT OR IGNORE INTO countries (code, name) VALUES (?, ?)",
            (code, name),
        )
        conn.execute(
            "UPDATE countries SET name = ? WHERE code = ?",
            (name, code),
        )
        inserted += 1

    conn.commit()
    return inserted


def import_cities(conn: sqlite3.Connection, csv_path: str) -> int:
    with open(csv_path, "r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)

    inserted = 0
    for row in rows:
        country_code = row["country_code"].strip()
        name = row["name"].strip()
        bbox = (
            float(row["bbox_min_lat"]),
            float(row["bbox_min_lng"]),
            float(row["bbox_max_lat"]),
            float(row["bbox_max_lng"]),
        )
        conn.execute(
            """
            INSERT OR IGNORE INTO cities (
                country_code, name, bbox_min_lat, bbox_min_lng, bbox_max_lat, bbox_max_lng
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (country_code, name, *bbox),
        )
        conn.execute(
            """
            UPDATE cities
            SET bbox_min_lat = ?, bbox_min_lng = ?, bbox_max_lat = ?, bbox_max_lng = ?
            WHERE country_code = ? AND name = ?
            """,
            (*bbox, country_code, name),
        )
        inserted += 1

    conn.commit()
    return inserted


def _get_city_id(conn: sqlite3.Connection, country_code: str, city_name: str) -> Optional[int]:
    row = conn.execute(
        "SELECT id FROM cities WHERE country_code = ? AND name = ?",
        (country_code, city_name),
    ).fetchone()
    if not row:
        return None
    return row["id"]


def _upsert_district(conn: sqlite3.Connection, city_id: int, row: DistrictRow) -> int:
    conn.execute(
        """
        INSERT OR IGNORE INTO districts (
            city_id, name, bbox_min_lat, bbox_min_lng, bbox_max_lat, bbox_max_lng, density_class
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (
            city_id,
            row.name,
            row.bbox_min_lat,
            row.bbox_min_lng,
            row.bbox_max_lat,
            row.bbox_max_lng,
            row.density_class,
        ),
    )
    conn.execute(
        """
        UPDATE districts
        SET bbox_min_lat = ?, bbox_min_lng = ?, bbox_max_lat = ?, bbox_max_lng = ?, density_class = ?
        WHERE city_id = ? AND name = ?
        """,
        (
            row.bbox_min_lat,
            row.bbox_min_lng,
            row.bbox_max_lat,
            row.bbox_max_lng,
            row.density_class,
            city_id,
            row.name,
        ),
    )
    district_row = conn.execute(
        "SELECT id FROM districts WHERE city_id = ? AND name = ?",
        (city_id, row.name),
    ).fetchone()
    return district_row["id"]


def rebuild_grids_for_district(conn: sqlite3.Connection, district_id: int) -> None:
    conn.execute(
        "DELETE FROM grid_search_state WHERE grid_id IN (SELECT id FROM grids WHERE district_id = ?)",
        (district_id,),
    )
    conn.execute("DELETE FROM grids WHERE district_id = ?", (district_id,))


def build_grids_for_district(
    conn: sqlite3.Connection,
    district_id: int,
    bbox: BoundingBox,
    density_class: str,
    settings: Settings,
) -> int:
    radius_m = choose_radius_m(density_class)
    grid_points = generate_grid(bbox, radius_m)
    created = 0
    for lat, lng, radius in grid_points:
        conn.execute(
            """
            INSERT OR IGNORE INTO grids (district_id, center_lat, center_lng, radius_m)
            VALUES (?, ?, ?, ?)
            """,
            (district_id, lat, lng, radius),
        )
        grid_row = conn.execute(
            "SELECT id FROM grids WHERE district_id = ? AND center_lat = ? AND center_lng = ? AND radius_m = ?",
            (district_id, lat, lng, radius),
        ).fetchone()
        grid_id = grid_row["id"]
        ensure_grid_state(conn, grid_id, settings.default_place_types)
        created += 1
    conn.commit()
    return created


def import_districts(
    conn: sqlite3.Connection,
    csv_path: str,
    settings: Settings,
    rebuild_grids: bool = False,
) -> int:
    with open(csv_path, "r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)

    created_grids = 0
    for raw in rows:
        row = DistrictRow(
            country_code=raw["country_code"].strip(),
            city_name=raw["city_name"].strip(),
            name=raw["name"].strip(),
            bbox_min_lat=float(raw["bbox_min_lat"]),
            bbox_min_lng=float(raw["bbox_min_lng"]),
            bbox_max_lat=float(raw["bbox_max_lat"]),
            bbox_max_lng=float(raw["bbox_max_lng"]),
            density_class=raw.get("density_class", "mixed").strip() or "mixed",
        )

        city_id = _get_city_id(conn, row.country_code, row.city_name)
        if city_id is None:
            raise ValueError(f"City not found for district {row.name}: {row.city_name}/{row.country_code}")

        district_id = _upsert_district(conn, city_id, row)
        if rebuild_grids:
            rebuild_grids_for_district(conn, district_id)

        bbox = BoundingBox(
            row.bbox_min_lat,
            row.bbox_min_lng,
            row.bbox_max_lat,
            row.bbox_max_lng,
        )
        created_grids += build_grids_for_district(conn, district_id, bbox, row.density_class, settings)

    return created_grids
