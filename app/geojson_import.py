from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from typing import Dict, Iterable, Iterator, List, Optional, Tuple

from .config import Settings
from .grid import BoundingBox
from .importers import build_grids_for_district, rebuild_grids_for_district

try:
    import ijson  # type: ignore
except Exception:
    ijson = None

@dataclass(frozen=True)
class FeatureBounds:
    name: str
    bbox: BoundingBox
    properties: Dict[str, object]


NAME_KEYS = [
    "shapeName",
    "name",
    "NAME",
    "NAME_1",
    "NAME_2",
    "ADM1_EN",
    "ADM2_EN",
    "adm1nm",
    "adm2nm",
]


def _iter_coords(geometry: dict) -> Iterable[Tuple[float, float]]:
    gtype = geometry.get("type")
    coords = geometry.get("coordinates", [])

    if gtype == "Polygon":
        for ring in coords:
            for lng, lat in ring:
                yield lat, lng
    elif gtype == "MultiPolygon":
        for polygon in coords:
            for ring in polygon:
                for lng, lat in ring:
                    yield lat, lng


def _bbox_from_geometry(geometry: dict) -> Optional[BoundingBox]:
    min_lat = min_lng = None
    max_lat = max_lng = None
    for lat, lng in _iter_coords(geometry):
        if min_lat is None:
            min_lat = max_lat = lat
            min_lng = max_lng = lng
            continue
        min_lat = min(min_lat, lat)
        max_lat = max(max_lat, lat)
        min_lng = min(min_lng, lng)
        max_lng = max(max_lng, lng)

    if min_lat is None:
        return None
    return BoundingBox(min_lat=min_lat, min_lng=min_lng, max_lat=max_lat, max_lng=max_lng)


def _name_from_properties(props: Dict[str, object], name_key: Optional[str]) -> str:
    if name_key and name_key in props and props[name_key]:
        return str(props[name_key]).strip()
    for key in NAME_KEYS:
        value = props.get(key)
        if value:
            return str(value).strip()
    return "Unknown"


def _feature_bounds(feature: dict, name_key: Optional[str]) -> Optional[FeatureBounds]:
    geometry = feature.get("geometry")
    if not geometry:
        return None
    bbox = _bbox_from_geometry(geometry)
    if not bbox:
        return None
    props = feature.get("properties", {})
    name = _name_from_properties(props, name_key)
    return FeatureBounds(name=name, bbox=bbox, properties=props)


def _iter_features(path: str) -> Iterator[dict]:
    if ijson:
        with open(path, "r", encoding="utf-8") as handle:
            for feature in ijson.items(handle, "features.item"):
                yield feature
        return

    with open(path, "r", encoding="utf-8") as handle:
        data = json.load(handle)
    features = data.get("features")
    if not isinstance(features, list):
        raise ValueError("GeoJSON must be a FeatureCollection with features[]")
    for feature in features:
        yield feature


def _ensure_country(conn: sqlite3.Connection, country_code: str, name: Optional[str] = None) -> None:
    country_name = name or country_code
    conn.execute(
        "INSERT OR IGNORE INTO countries (code, name) VALUES (?, ?)",
        (country_code, country_name),
    )
    conn.execute(
        "UPDATE countries SET name = ? WHERE code = ?",
        (country_name, country_code),
    )


def _upsert_city(conn: sqlite3.Connection, country_code: str, name: str, bbox: BoundingBox) -> int:
    conn.execute(
        """
        INSERT OR IGNORE INTO cities (
            country_code, name, bbox_min_lat, bbox_min_lng, bbox_max_lat, bbox_max_lng
        ) VALUES (?, ?, ?, ?, ?, ?)
        """,
        (country_code, name, bbox.min_lat, bbox.min_lng, bbox.max_lat, bbox.max_lng),
    )
    conn.execute(
        """
        UPDATE cities
        SET bbox_min_lat = ?, bbox_min_lng = ?, bbox_max_lat = ?, bbox_max_lng = ?
        WHERE country_code = ? AND name = ?
        """,
        (bbox.min_lat, bbox.min_lng, bbox.max_lat, bbox.max_lng, country_code, name),
    )
    row = conn.execute(
        "SELECT id FROM cities WHERE country_code = ? AND name = ?",
        (country_code, name),
    ).fetchone()
    return row["id"]


def _city_bbox_contains(city_bbox: BoundingBox, lat: float, lng: float) -> bool:
    return (
        city_bbox.min_lat <= lat <= city_bbox.max_lat
        and city_bbox.min_lng <= lng <= city_bbox.max_lng
    )


def _bbox_area(bbox: BoundingBox) -> float:
    return (bbox.max_lat - bbox.min_lat) * (bbox.max_lng - bbox.min_lng)


def _find_city_id(conn: sqlite3.Connection, country_code: str, lat: float, lng: float) -> Optional[int]:
    rows = conn.execute(
        """
        SELECT id, bbox_min_lat, bbox_min_lng, bbox_max_lat, bbox_max_lng
        FROM cities
        WHERE country_code = ?
        """,
        (country_code,),
    ).fetchall()
    matches: List[Tuple[int, float]] = []
    for row in rows:
        bbox = BoundingBox(
            min_lat=row["bbox_min_lat"],
            min_lng=row["bbox_min_lng"],
            max_lat=row["bbox_max_lat"],
            max_lng=row["bbox_max_lng"],
        )
        if _city_bbox_contains(bbox, lat, lng):
            matches.append((row["id"], _bbox_area(bbox)))
    if not matches:
        return None
    matches.sort(key=lambda item: item[1])
    return matches[0][0]


def _fallback_city(conn: sqlite3.Connection, country_code: str, bbox: BoundingBox) -> int:
    name = f"{country_code}-FALLBACK"
    row = conn.execute(
        "SELECT id, bbox_min_lat, bbox_min_lng, bbox_max_lat, bbox_max_lng FROM cities WHERE country_code = ? AND name = ?",
        (country_code, name),
    ).fetchone()
    if not row:
        return _upsert_city(conn, country_code, name, bbox)

    updated_bbox = BoundingBox(
        min_lat=min(row["bbox_min_lat"], bbox.min_lat),
        min_lng=min(row["bbox_min_lng"], bbox.min_lng),
        max_lat=max(row["bbox_max_lat"], bbox.max_lat),
        max_lng=max(row["bbox_max_lng"], bbox.max_lng),
    )
    return _upsert_city(conn, country_code, name, updated_bbox)


def import_adm1_geojson(
    conn: sqlite3.Connection,
    geojson_path: str,
    country_code: str,
    name_key: Optional[str] = None,
) -> int:
    _ensure_country(conn, country_code)
    created = 0
    for feature in _iter_features(geojson_path):
        info = _feature_bounds(feature, name_key)
        if not info:
            continue
        _upsert_city(conn, country_code, info.name, info.bbox)
        created += 1
    conn.commit()
    return created


def import_adm1_as_districts(
    conn: sqlite3.Connection,
    geojson_path: str,
    country_code: str,
    settings: Settings,
    name_key: Optional[str] = None,
    default_density: str = "mixed",
    rebuild_grids: bool = False,
    city_name: Optional[str] = None,
) -> int:
    _ensure_country(conn, country_code)
    city_label = city_name or f"{country_code}-FALLBACK"

    overall_bbox: Optional[BoundingBox] = None
    for feature in _iter_features(geojson_path):
        info = _feature_bounds(feature, name_key)
        if not info:
            continue
        if overall_bbox is None:
            overall_bbox = info.bbox
        else:
            overall_bbox = BoundingBox(
                min_lat=min(overall_bbox.min_lat, info.bbox.min_lat),
                min_lng=min(overall_bbox.min_lng, info.bbox.min_lng),
                max_lat=max(overall_bbox.max_lat, info.bbox.max_lat),
                max_lng=max(overall_bbox.max_lng, info.bbox.max_lng),
            )

    if overall_bbox is None:
        return 0

    city_id = _upsert_city(conn, country_code, city_label, overall_bbox)

    created = 0
    for feature in _iter_features(geojson_path):
        info = _feature_bounds(feature, name_key)
        if not info:
            continue
        conn.execute(
            """
            INSERT OR IGNORE INTO districts (
                city_id, name, bbox_min_lat, bbox_min_lng, bbox_max_lat, bbox_max_lng, density_class
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                city_id,
                info.name,
                info.bbox.min_lat,
                info.bbox.min_lng,
                info.bbox.max_lat,
                info.bbox.max_lng,
                default_density,
            ),
        )
        conn.execute(
            """
            UPDATE districts
            SET bbox_min_lat = ?, bbox_min_lng = ?, bbox_max_lat = ?, bbox_max_lng = ?, density_class = ?
            WHERE city_id = ? AND name = ?
            """,
            (
                info.bbox.min_lat,
                info.bbox.min_lng,
                info.bbox.max_lat,
                info.bbox.max_lng,
                default_density,
                city_id,
                info.name,
            ),
        )
        district_row = conn.execute(
            "SELECT id FROM districts WHERE city_id = ? AND name = ?",
            (city_id, info.name),
        ).fetchone()
        district_id = district_row["id"]

        if rebuild_grids:
            rebuild_grids_for_district(conn, district_id)

        build_grids_for_district(
            conn,
            district_id,
            info.bbox,
            default_density,
            settings,
        )
        created += 1

    return created


def import_adm2_geojson(
    conn: sqlite3.Connection,
    geojson_path: str,
    country_code: str,
    settings: Settings,
    name_key: Optional[str] = None,
    default_density: str = "mixed",
    rebuild_grids: bool = False,
) -> int:
    _ensure_country(conn, country_code)
    created = 0
    for feature in _iter_features(geojson_path):
        info = _feature_bounds(feature, name_key)
        if not info:
            continue

        centroid_lat = (info.bbox.min_lat + info.bbox.max_lat) / 2.0
        centroid_lng = (info.bbox.min_lng + info.bbox.max_lng) / 2.0
        city_id = _find_city_id(conn, country_code, centroid_lat, centroid_lng)
        if city_id is None:
            city_id = _fallback_city(conn, country_code, info.bbox)

        conn.execute(
            """
            INSERT OR IGNORE INTO districts (
                city_id, name, bbox_min_lat, bbox_min_lng, bbox_max_lat, bbox_max_lng, density_class
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                city_id,
                info.name,
                info.bbox.min_lat,
                info.bbox.min_lng,
                info.bbox.max_lat,
                info.bbox.max_lng,
                default_density,
            ),
        )
        conn.execute(
            """
            UPDATE districts
            SET bbox_min_lat = ?, bbox_min_lng = ?, bbox_max_lat = ?, bbox_max_lng = ?, density_class = ?
            WHERE city_id = ? AND name = ?
            """,
            (
                info.bbox.min_lat,
                info.bbox.min_lng,
                info.bbox.max_lat,
                info.bbox.max_lng,
                default_density,
                city_id,
                info.name,
            ),
        )
        district_row = conn.execute(
            "SELECT id FROM districts WHERE city_id = ? AND name = ?",
            (city_id, info.name),
        ).fetchone()
        district_id = district_row["id"]

        if rebuild_grids:
            rebuild_grids_for_district(conn, district_id)

        build_grids_for_district(
            conn,
            district_id,
            info.bbox,
            default_density,
            settings,
        )
        created += 1

    return created
