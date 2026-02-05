from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, List, Tuple

from .utils import meters_to_lat_deg, meters_to_lng_deg


@dataclass(frozen=True)
class BoundingBox:
    min_lat: float
    min_lng: float
    max_lat: float
    max_lng: float


DENSITY_TO_RADIUS_M = {
    "center": 300,
    "dense": 250,
    "mixed": 400,
    "suburb": 600,
}


def choose_radius_m(density_class: str) -> int:
    return int(DENSITY_TO_RADIUS_M.get(density_class, 500))


def generate_grid(bbox: BoundingBox, radius_m: int) -> List[Tuple[float, float, int]]:
    # Step slightly overlaps circles to avoid gaps at edges.
    step_lat = meters_to_lat_deg(radius_m * 1.6)
    mid_lat = (bbox.min_lat + bbox.max_lat) / 2.0
    step_lng = meters_to_lng_deg(radius_m * 1.6, mid_lat)

    points: List[Tuple[float, float, int]] = []
    lat = bbox.min_lat
    while lat <= bbox.max_lat:
        lng = bbox.min_lng
        while lng <= bbox.max_lng:
            points.append((lat, lng, radius_m))
            lng += step_lng
        lat += step_lat

    return points
