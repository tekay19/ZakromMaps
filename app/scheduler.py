from __future__ import annotations

import time
import sqlite3
import asyncio
from typing import Tuple

from .config import Settings
from .enrichment import enrich_places
from .enrich_async import enrich_places_async
from .ingestion import ingest_grid_state, select_due_grid_states
from .providers import PlacesProvider
from .utils import export_to_txt, log


def run_once(
    conn: sqlite3.Connection,
    provider: PlacesProvider,
    settings: Settings,
    grid_batch: int = 5,
    enrich_batch: int = 5,
) -> Tuple[int, int]:
    inserted_total = 0
    due_states = select_due_grid_states(conn, limit=grid_batch)
    log(f"[run_once] found {len(due_states)} due grid states, batch size={grid_batch}")
    for i, state in enumerate(due_states):
        log(f"  [step] grid {i+1}/{len(due_states)}: id={state['grid_id']}")
        inserted_total += ingest_grid_state(conn, provider, state, settings)

    log(f"[run_once] starting enrichment, batch size={enrich_batch}")
    # Run async enrichment
    enriched = asyncio.run(enrich_places_async(conn, settings, limit=enrich_batch))
    
    log("[run_once] exporting database to VERITABANI.txt...")
    export_to_txt(conn)
    
    return inserted_total, enriched


def run_loop(
    conn: sqlite3.Connection,
    provider: PlacesProvider,
    settings: Settings,
    interval_seconds: int = 300,
) -> None:
    while True:
        inserted, enriched = run_once(conn, provider, settings)
        log(f"[loop] inserted={inserted} enriched={enriched}")
        log(f"[loop] sleeping for {interval_seconds} seconds before next cycle...")
        time.sleep(interval_seconds)
