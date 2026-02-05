from __future__ import annotations

import csv
import os
import sqlite3
from typing import Optional

from .config import Settings
from .download_geoboundaries import download_geoboundaries
from .geojson_import import import_adm1_as_districts, import_adm1_geojson, import_adm2_geojson


def import_manifest(
    conn: sqlite3.Connection,
    csv_path: str,
    settings: Settings,
    default_density: str = "mixed",
    rebuild_grids: bool = False,
) -> int:
    with open(csv_path, "r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)

    processed = 0
    for row in rows:
        country_code = row["country_code"].strip()
        adm1_path = row.get("adm1_geojson", "").strip()
        adm2_path = row.get("adm2_geojson", "").strip()
        adm1_name_key = row.get("adm1_name_property") or None
        adm2_name_key = row.get("adm2_name_property") or None
        density = row.get("default_density", "").strip() or default_density

        adm1_available = bool(adm1_path and os.path.exists(adm1_path))
        adm2_available = bool(adm2_path and os.path.exists(adm2_path))

        if adm1_available:
            import_adm1_geojson(conn, adm1_path, country_code, name_key=adm1_name_key)
        elif adm1_path:
            print(f"[skip] missing ADM1 file: {adm1_path}")

        if adm2_available:
            import_adm2_geojson(
                conn,
                adm2_path,
                country_code,
                settings,
                name_key=adm2_name_key,
                default_density=density,
                rebuild_grids=rebuild_grids,
            )
        elif adm2_path:
            print(f"[skip] missing ADM2 file: {adm2_path}")

        if adm1_available and not adm2_available:
            print(f"[fallback] using ADM1 as districts for {country_code}")
            import_adm1_as_districts(
                conn,
                adm1_path,
                country_code,
                settings,
                name_key=adm1_name_key,
                default_density=density,
                rebuild_grids=rebuild_grids,
            )
        processed += 1

    return processed


def download_from_manifest(
    csv_path: str,
    outdir: str,
    release: str = "gbOpen",
    sleep_seconds: float = 0.5,
) -> None:
    with open(csv_path, "r", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        rows = list(reader)

    countries = sorted({row["country_code"].strip().upper() for row in rows if row.get("country_code")})
    levels = set()
    for row in rows:
        if row.get("adm1_geojson"):
            levels.add("ADM1")
        if row.get("adm2_geojson"):
            levels.add("ADM2")
    if not levels:
        levels = {"ADM1", "ADM2"}

    download_geoboundaries(countries, sorted(levels), outdir, release=release, sleep_seconds=sleep_seconds)
