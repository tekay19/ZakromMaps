from __future__ import annotations

import sqlite3
from typing import Iterable

from .utils import utc_now


def ensure_grid_state(conn: sqlite3.Connection, grid_id: int, place_types: Iterable[str]) -> None:
    now = utc_now()
    for place_type in place_types:
        conn.execute(
            """
            INSERT OR IGNORE INTO grid_search_state (grid_id, place_type, next_crawl_at)
            VALUES (?, ?, ?)
            """,
            (grid_id, place_type, now),
        )
    conn.commit()
