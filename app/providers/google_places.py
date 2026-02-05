from __future__ import annotations

import json
import time
from typing import List, Optional
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from . import PlaceDetails, PlaceResult, PlacesProvider
from ..utils import log


class GooglePlacesProvider(PlacesProvider):
    TYPE_MAP = {
        "restaurant": ["restaurant"],
        "cafe": ["cafe"],
        "bar": ["bar"],
        "bakery": ["bakery"],
        "entertainment": [
            "tourist_attraction",
            "movie_theater",
            "night_club",
            "amusement_park",
            "aquarium",
            "art_gallery",
            "museum",
            "casino",
            "stadium",
            "zoo",
        ],
    }
    def __init__(
        self,
        api_keys: List[str],
        language: str = "en",
        region: Optional[str] = None,
        min_interval_seconds: float = 0.2,
        page_token_delay_seconds: float = 2.2,
        max_result_count: int = 20,
    ) -> None:
        self._api_keys = api_keys
        self._key_index = 0
        self._language = language
        self._region = region
        self._min_interval_seconds = min_interval_seconds
        self._page_token_delay_seconds = page_token_delay_seconds
        self.max_result_count = max_result_count
        self._last_call = 0.0

    def _throttle(self) -> None:
        elapsed = time.monotonic() - self._last_call
        if elapsed < self._min_interval_seconds:
            time.sleep(self._min_interval_seconds - elapsed)

    def _get_current_key(self) -> str:
        key = self._api_keys[self._key_index]
        self._key_index = (self._key_index + 1) % len(self._api_keys)
        return key

    def _post(self, endpoint: str, body: dict, field_mask: str) -> dict:
        for _ in range(len(self._api_keys)):
            self._throttle()
            current_key = self._get_current_key()
            data = json.dumps(body).encode("utf-8")
            req = Request(
                endpoint,
                data=data,
                headers={
                    "Content-Type": "application/json",
                    "X-Goog-Api-Key": current_key,
                    "X-Goog-FieldMask": field_mask,
                },
                method="POST",
            )
            try:
                with urlopen(req, timeout=10) as response:
                    payload = response.read().decode("utf-8", errors="ignore")
                self._last_call = time.monotonic()
                return json.loads(payload)
            except HTTPError as err:
                detail = err.read().decode("utf-8", errors="ignore")
                if err.code in (400, 403):
                    log(f"[google] key error (code={err.code}), trying next available key...")
                    continue
                log(f"[google] http={err.code} error={detail or err.reason}")
                return {}
            except URLError as err:
                log(f"[google] url error={err.reason}")
                return {}
        return {}

    def _get(self, endpoint: str, params: dict) -> dict:
        for _ in range(len(self._api_keys)):
            current_key = self._get_current_key()
            params["key"] = current_key
            self._throttle()
            url = f"{endpoint}?{urlencode(params)}"
            req = Request(
                url,
                headers={
                    "X-Goog-Api-Key": current_key,
                },
                method="GET",
            )
            try:
                with urlopen(req, timeout=10) as response:
                    payload = response.read().decode("utf-8", errors="ignore")
                self._last_call = time.monotonic()
                return json.loads(payload)
            except HTTPError as err:
                detail = err.read().decode("utf-8", errors="ignore")
                if err.code in (400, 403):
                    log(f"[google] key error (code={err.code}), trying next available key...")
                    continue
                log(f"[google] http={err.code} error={detail or err.reason}")
                return {}
            except URLError as err:
                log(f"[google] url error={err.reason}")
                return {}
        return {}

    def search(self, lat: float, lng: float, radius_m: int, place_type: str) -> List[PlaceResult]:
        results: List[PlaceResult] = []
        endpoint = "https://places.googleapis.com/v1/places:searchNearby"
        included_types = self.TYPE_MAP.get(place_type, [place_type])
        if not included_types:
            return results
        body = {
            "locationRestriction": {
                "circle": {
                    "center": {"latitude": lat, "longitude": lng},
                    "radius": float(radius_m),
                }
            },
            "includedTypes": included_types,
            "maxResultCount": int(self.max_result_count),
            "languageCode": self._language or "en",
        }
        if self._region:
            body["regionCode"] = self._region

        field_mask = (
            "places.id,places.displayName,places.types,places.location,"
            "places.formattedAddress,places.rating,places.userRatingCount"
        )
        data = self._post(endpoint, body, field_mask)
        for item in data.get("places", []):
            location = item.get("location", {})
            display = item.get("displayName", {})
            results.append(
                PlaceResult(
                    place_id=item.get("id", ""),
                    name=display.get("text", "") if isinstance(display, dict) else str(display or ""),
                    types=item.get("types", []),
                    lat=location.get("latitude", 0.0),
                    lng=location.get("longitude", 0.0),
                    address=item.get("formattedAddress", ""),
                    rating=item.get("rating"),
                    user_ratings_total=item.get("userRatingCount"),
                )
            )

        return results

    def details(self, place_id: str) -> Optional[PlaceDetails]:
        endpoint = f"https://places.googleapis.com/v1/places/{place_id}"
        params = {"fields": "websiteUri,internationalPhoneNumber"}
        data = self._get(endpoint, params)
        result = data or {}
        return PlaceDetails(
            place_id=place_id,
            website=result.get("websiteUri"),
            phone=result.get("internationalPhoneNumber"),
        )
