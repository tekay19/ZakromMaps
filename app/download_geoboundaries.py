from __future__ import annotations

import argparse
import json
import os
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen


def _get_metadata(release: str, country: str, level: str) -> dict | None:
    url = f"https://www.geoboundaries.org/api/current/{release}/{country}/{level}/"
    try:
        with urlopen(url, timeout=20) as response:
            payload = response.read().decode("utf-8", errors="ignore")
        return json.loads(payload)
    except HTTPError as err:
        print(f"[skip] {country} {level} http={err.code}")
        return None
    except URLError as err:
        print(f"[skip] {country} {level} url error={err.reason}")
        return None


def _download(url: str, dest_path: str) -> None:
    with urlopen(url, timeout=60) as response:
        content = response.read()
    with open(dest_path, "wb") as handle:
        handle.write(content)


def download_geoboundaries(
    countries: list[str],
    levels: list[str],
    outdir: str,
    release: str = "gbOpen",
    sleep_seconds: float = 0.5,
) -> None:
    os.makedirs(outdir, exist_ok=True)
    for country in countries:
        for level in levels:
            meta = _get_metadata(release, country, level)
            if not meta:
                continue
            url = meta.get("gjDownloadURL")
            if not url:
                print(f"[skip] {country} {level} no gjDownloadURL")
                continue
            filename = f"{country}_{level}.geojson"
            dest_path = os.path.join(outdir, filename)
            print(f"[download] {country} {level} -> {dest_path}")
            _download(url, dest_path)
            time.sleep(sleep_seconds)


def main() -> None:
    parser = argparse.ArgumentParser(description="Download GeoBoundaries GeoJSON files")
    parser.add_argument("--countries", required=True, help="Comma-separated ISO3 codes")
    parser.add_argument("--levels", default="ADM1,ADM2")
    parser.add_argument("--outdir", default="data/geoboundaries")
    parser.add_argument("--release", default="gbOpen")
    parser.add_argument("--sleep", type=float, default=0.5)
    args = parser.parse_args()

    countries = [item.strip().upper() for item in args.countries.split(",") if item.strip()]
    levels = [item.strip().upper() for item in args.levels.split(",") if item.strip()]
    outdir = os.path.abspath(args.outdir)

    download_geoboundaries(countries, levels, outdir, release=args.release, sleep_seconds=args.sleep)


if __name__ == "__main__":
    main()
