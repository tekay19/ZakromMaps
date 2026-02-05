from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timedelta, timezone
from typing import List, Optional

from .config import Settings
from .grid_state import ensure_grid_state
from .providers import PlaceDetails, PlaceResult, PlacesProvider
from .splitting import mark_grid_split, should_split, split_grid
from .utils import log, utc_now


def select_due_grid_states(conn: sqlite3.Connection, limit: int = 50) -> List[sqlite3.Row]:
    now = utc_now()
    if getattr(conn, "dialect", "sqlite") == "postgres":
        cursor = conn.execute(
            """
            WITH cte AS (
                SELECT gss.id
                FROM grid_search_state gss
                WHERE gss.status = 'READY'
                  AND (gss.next_crawl_at IS NULL OR gss.next_crawl_at <= ?)
                ORDER BY gss.next_crawl_at ASC NULLS FIRST
                LIMIT ?
                FOR UPDATE SKIP LOCKED
            )
            UPDATE grid_search_state gss
            SET status = 'RUNNING'
            FROM cte
            JOIN grids g ON g.id = gss.grid_id
            WHERE gss.id = cte.id
            RETURNING gss.id as state_id, gss.grid_id, gss.place_type, gss.last_crawled_at, gss.next_crawl_at,
                      g.center_lat, g.center_lng, g.radius_m, g.depth, g.district_id
            """,
            (now, limit),
        )
        rows = cursor.fetchall()
        conn.commit()
        return rows

    cursor = conn.execute(
        """
        SELECT gss.id as state_id, gss.grid_id, gss.place_type, gss.last_crawled_at, gss.next_crawl_at,
               g.center_lat, g.center_lng, g.radius_m, g.depth, g.district_id
        FROM grid_search_state gss
        JOIN grids g ON g.id = gss.grid_id
        WHERE gss.status = 'READY'
          AND (gss.next_crawl_at IS NULL OR gss.next_crawl_at <= ?)
        ORDER BY gss.next_crawl_at ASC
        LIMIT ?
        """,
        (now, limit),
    )
    rows = cursor.fetchall()
    if rows:
        ids = [row["state_id"] for row in rows]
        placeholders = ",".join(["?"] * len(ids))
        conn.execute(
            f"UPDATE grid_search_state SET status = 'RUNNING' WHERE id IN ({placeholders})",
            tuple(ids),
        )
        conn.commit()
    return rows


def should_fetch_details(result: PlaceResult, settings: Settings, is_new: bool) -> bool:
    if is_new:
        return True
    if result.rating is not None and result.rating >= settings.detail_rating_threshold:
        return True
    return False


def _insert_place(conn: sqlite3.Connection, result: PlaceResult) -> int:
    now = utc_now()
    return conn.insert_returning_id(
        """
        INSERT OR IGNORE INTO places (
            place_id, name, types_json, lat, lng, address, rating, user_ratings_total,
            website, phone, last_google_sync, created_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, NULL, ?, ?)
        """,
        (
            result.place_id,
            result.name,
            json.dumps(result.types),
            result.lat,
            result.lng,
            result.address,
            result.rating,
            result.user_ratings_total,
            now,
            now,
        ),
    )


def _update_place(conn: sqlite3.Connection, result: PlaceResult) -> None:
    conn.execute(
        """
        UPDATE places
        SET name = ?, types_json = ?, lat = ?, lng = ?, address = ?,
            rating = ?, user_ratings_total = ?, last_google_sync = ?
        WHERE place_id = ?
        """,
        (
            result.name,
            json.dumps(result.types),
            result.lat,
            result.lng,
            result.address,
            result.rating,
            result.user_ratings_total,
            utc_now(),
            result.place_id,
        ),
    )


def _update_details(conn: sqlite3.Connection, place_id: str, details: PlaceDetails) -> None:
    conn.execute(
        """
        UPDATE places
        SET website = COALESCE(?, website),
            phone = COALESCE(?, phone),
            last_google_sync = ?
        WHERE place_id = ?
        """,
        (details.website, details.phone, utc_now(), place_id),
    )


def ingest_grid_state(
    conn: sqlite3.Connection,
    provider: PlacesProvider,
    state_row: sqlite3.Row,
    settings: Settings,
) -> int:
    results = provider.search(
        lat=state_row["center_lat"],
        lng=state_row["center_lng"],
        radius_m=state_row["radius_m"],
        place_type=state_row["place_type"],
    )
    log(f"[ingest] grid_id={state_row['grid_id']} type={state_row['place_type']} results={len(results)}")

    inserted = 0
    for result in results:
        existing = conn.execute(
            "SELECT id FROM places WHERE place_id = ?",
            (result.place_id,),
        ).fetchone()
        if existing is None:
            _insert_place(conn, result)
            inserted += 1
            is_new = True
        else:
            _update_place(conn, result)
            is_new = False

        if should_fetch_details(result, settings, is_new):
            details = provider.details(result.place_id)
            if details:
                log(f"  [details] {result.name} -> {details.website or 'no-website'}")
                _update_details(conn, result.place_id, details)

    conn.commit()
    effective_threshold = settings.split_threshold
    max_result_count = getattr(provider, "max_result_count", None)
    if max_result_count is not None:
        effective_threshold = min(effective_threshold, max(1, int(max_result_count) - 1))

    if should_split(len(results), state_row["radius_m"], state_row["depth"], effective_threshold, settings):
        created = split_grid(conn, state_row, settings)
        if created > 0:
            mark_grid_split(conn, state_row["grid_id"])
        else:
            _mark_grid_state_complete(conn, state_row, settings)
    else:
        _mark_grid_state_complete(conn, state_row, settings)
    return inserted


def _mark_grid_state_complete(
    conn: sqlite3.Connection,
    state_row: sqlite3.Row,
    settings: Settings,
) -> None:
    last_crawled = datetime.now(timezone.utc)
    recrawl_days = settings.recrawl_days_by_type.get(state_row["place_type"], 60)
    next_crawl = last_crawled + timedelta(days=recrawl_days)
    conn.execute(
        """
        UPDATE grid_search_state
        SET last_crawled_at = ?, next_crawl_at = ?, status = 'READY'
        WHERE id = ?
        """,
        (
            last_crawled.isoformat(),
            next_crawl.isoformat(),
            state_row["state_id"],
        ),
    )
    conn.commit()
