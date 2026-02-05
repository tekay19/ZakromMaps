from __future__ import annotations

import sqlite3
from typing import List, Tuple

from .config import Settings
from .grid import BoundingBox, choose_radius_m, generate_grid
from .grid_state import ensure_grid_state


DISTRICTS = [
    {
        "name": "Mitte",
        "bbox": (52.515, 13.375, 52.535, 13.415),
        "density": "center",
    },
    {
        "name": "Kreuzberg",
        "bbox": (52.490, 13.370, 52.510, 13.420),
        "density": "dense",
    },
    {
        "name": "Charlottenburg",
        "bbox": (52.505, 13.280, 52.530, 13.330),
        "density": "mixed",
    },
]


def seed_geo(conn: sqlite3.Connection, settings: Settings) -> None:
    existing = conn.execute("SELECT COUNT(*) AS count FROM districts").fetchone()
    if existing and existing["count"] > 0:
        return
    conn.execute(
        "INSERT OR IGNORE INTO countries (code, name) VALUES (?, ?)",
        ("DE", "Germany"),
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO cities (
            id, country_code, name, bbox_min_lat, bbox_min_lng, bbox_max_lat, bbox_max_lng
        ) VALUES (?, ?, ?, ?, ?, ?, ?)
        """,
        (1, "DE", "Berlin", 52.338, 13.088, 52.675, 13.761),
    )

    for district in DISTRICTS:
        district_id = conn.insert_returning_id(
            """
            INSERT INTO districts (city_id, name, bbox_min_lat, bbox_min_lng, bbox_max_lat, bbox_max_lng, density_class)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                1,
                district["name"],
                district["bbox"][0],
                district["bbox"][1],
                district["bbox"][2],
                district["bbox"][3],
                district["density"],
            ),
        )
        bbox = BoundingBox(*district["bbox"])
        radius_m = choose_radius_m(district["density"])
        grid_points = generate_grid(bbox, radius_m)
        for lat, lng, radius in grid_points:
            conn.execute(
                """
                INSERT OR IGNORE INTO grids (district_id, center_lat, center_lng, radius_m)
                VALUES (?, ?, ?, ?)
                """,
                (district_id, lat, lng, radius),
            )
            grid_id = conn.execute(
                "SELECT id FROM grids WHERE district_id = ? AND center_lat = ? AND center_lng = ? AND radius_m = ?",
                (district_id, lat, lng, radius),
            ).fetchone()["id"]
            ensure_grid_state(conn, grid_id, settings.default_place_types)

    conn.commit()
