from __future__ import annotations

import math
import sqlite3
from typing import List, Tuple

from .config import Settings
from .grid_state import ensure_grid_state
from .utils import meters_to_lat_deg, meters_to_lng_deg, utc_now


def should_split(result_count: int, radius_m: int, depth: int, threshold: int, settings: Settings) -> bool:
    if result_count < threshold:
        return False
    if depth >= settings.max_split_depth:
        return False
    if radius_m <= settings.min_grid_radius_m:
        return False
    return True


def split_grid(conn: sqlite3.Connection, grid_row: sqlite3.Row, settings: Settings) -> int:
    radius_m = int(grid_row["radius_m"])
    depth = int(grid_row["depth"])
    if depth >= settings.max_split_depth or radius_m <= settings.min_grid_radius_m:
        return 0

    child_radius = int(round(radius_m / math.sqrt(2)))
    if child_radius <= settings.min_grid_radius_m:
        child_radius = settings.min_grid_radius_m
    if child_radius >= radius_m:
        return 0

    lat = float(grid_row["center_lat"])
    lng = float(grid_row["center_lng"])
    offset_m = radius_m / 2.0
    delta_lat = meters_to_lat_deg(offset_m)
    delta_lng = meters_to_lng_deg(offset_m, lat)

    centers: List[Tuple[float, float]] = [
        (lat - delta_lat, lng - delta_lng),
        (lat - delta_lat, lng + delta_lng),
        (lat + delta_lat, lng - delta_lng),
        (lat + delta_lat, lng + delta_lng),
    ]

    created = 0
    for c_lat, c_lng in centers:
        conn.execute(
            """
            INSERT OR IGNORE INTO grids (district_id, center_lat, center_lng, radius_m, parent_id, depth)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                grid_row["district_id"],
                c_lat,
                c_lng,
                child_radius,
                grid_row["grid_id"],
                depth + 1,
            ),
        )
        grid_id_row = conn.execute(
            "SELECT id FROM grids WHERE district_id = ? AND center_lat = ? AND center_lng = ? AND radius_m = ?",
            (grid_row["district_id"], c_lat, c_lng, child_radius),
        ).fetchone()
        grid_id = grid_id_row["id"]
        ensure_grid_state(conn, grid_id, settings.default_place_types)
        created += 1

    conn.commit()
    return created


def mark_grid_split(conn: sqlite3.Connection, grid_id: int) -> None:
    now = utc_now()
    conn.execute(
        """
        UPDATE grid_search_state
        SET last_crawled_at = ?, status = 'SPLIT'
        WHERE grid_id = ?
        """,
        (now, grid_id),
    )
    conn.commit()
