from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional


@dataclass(frozen=True)
class PlaceResult:
    place_id: str
    name: str
    types: List[str]
    lat: float
    lng: float
    address: str
    rating: Optional[float]
    user_ratings_total: Optional[int]


@dataclass(frozen=True)
class PlaceDetails:
    place_id: str
    website: Optional[str]
    phone: Optional[str]


class PlacesProvider:
    def search(self, lat: float, lng: float, radius_m: int, place_type: str) -> List[PlaceResult]:
        raise NotImplementedError

    def details(self, place_id: str) -> Optional[PlaceDetails]:
        raise NotImplementedError
