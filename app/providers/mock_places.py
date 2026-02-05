from __future__ import annotations

import json
from typing import Dict, List, Optional

from ..utils import haversine_m
from . import PlaceDetails, PlaceResult, PlacesProvider


class MockPlacesProvider(PlacesProvider):
    def __init__(self, fixture_path: str) -> None:
        with open(fixture_path, "r", encoding="utf-8") as handle:
            self._places = json.load(handle)
        self._index: Dict[str, dict] = {item["place_id"]: item for item in self._places}

    def search(self, lat: float, lng: float, radius_m: int, place_type: str) -> List[PlaceResult]:
        results: List[PlaceResult] = []
        for place in self._places:
            if place_type not in place.get("types", []):
                continue
            distance = haversine_m(lat, lng, place["lat"], place["lng"])
            if distance > radius_m:
                continue
            results.append(
                PlaceResult(
                    place_id=place["place_id"],
                    name=place["name"],
                    types=place.get("types", []),
                    lat=place["lat"],
                    lng=place["lng"],
                    address=place.get("address", ""),
                    rating=place.get("rating"),
                    user_ratings_total=place.get("user_ratings_total"),
                )
            )
            if len(results) >= 60:
                break
        return results

    def details(self, place_id: str) -> Optional[PlaceDetails]:
        item = self._index.get(place_id)
        if not item:
            return None
        return PlaceDetails(
            place_id=place_id,
            website=item.get("website"),
            phone=item.get("phone"),
        )
