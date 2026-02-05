from __future__ import annotations

import argparse
import os

from .config import load_settings
from .db import connect, ensure_schema, init_db
from .download_geoboundaries import download_geoboundaries
from .geojson_import import import_adm1_geojson, import_adm2_geojson
from .importers import import_cities, import_countries, import_districts
from .manifest_import import download_from_manifest, import_manifest
from .providers.google_places import GooglePlacesProvider
from .providers.mock_places import MockPlacesProvider
from .scheduler import run_loop, run_once
from .seed import seed_geo


def _build_provider(args: argparse.Namespace, settings):
    if args.provider == "mock":
        if args.fixture:
            fixture_path = args.fixture
        else:
            fixture_path = os.path.join(settings.fixtures_dir, "places_berlin.json")
        return MockPlacesProvider(fixture_path)
    if args.provider == "google":
        if args.fixture:
            raise ValueError("--fixture is only valid for provider=mock")
        api_key_str = settings.google_api_key
        if not api_key_str:
            raise ValueError("GOOGLE_MAPS_API_KEY is required for provider=google")
        
        api_keys = [k.strip() for k in api_key_str.split(",") if k.strip()]
        
        return GooglePlacesProvider(
            api_keys=api_keys,
            language=settings.google_language,
            region=settings.google_region,
            min_interval_seconds=settings.google_min_interval_seconds,
            max_result_count=settings.google_max_result_count,
        )
    raise ValueError(f"Unknown provider: {args.provider}")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Avrupa Isletme Kesif & Enrichment Sistemi")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init-db", help="Create database schema")
    sub.add_parser("seed-sample", help="Seed sample geo data and grids (Berlin)")

    import_countries_parser = sub.add_parser("import-countries", help="Import countries CSV")
    import_countries_parser.add_argument("--csv", required=True)

    import_cities_parser = sub.add_parser("import-cities", help="Import cities CSV")
    import_cities_parser.add_argument("--csv", required=True)

    import_districts_parser = sub.add_parser("import-districts", help="Import districts CSV and build grids")
    import_districts_parser.add_argument("--csv", required=True)
    import_districts_parser.add_argument("--rebuild-grids", action="store_true")

    import_adm1_parser = sub.add_parser("import-adm1-geojson", help="Import ADM1 GeoJSON as cities")
    import_adm1_parser.add_argument("--geojson", required=True)
    import_adm1_parser.add_argument("--country-code", required=True)
    import_adm1_parser.add_argument("--name-property", default=None)

    import_adm2_parser = sub.add_parser("import-adm2-geojson", help="Import ADM2 GeoJSON as districts and build grids")
    import_adm2_parser.add_argument("--geojson", required=True)
    import_adm2_parser.add_argument("--country-code", required=True)
    import_adm2_parser.add_argument("--name-property", default=None)
    import_adm2_parser.add_argument("--default-density", default="mixed")
    import_adm2_parser.add_argument("--rebuild-grids", action="store_true")

    import_manifest_parser = sub.add_parser("import-manifest", help="Import multiple countries from a manifest CSV")
    import_manifest_parser.add_argument("--csv", required=True)
    import_manifest_parser.add_argument("--default-density", default="mixed")
    import_manifest_parser.add_argument("--rebuild-grids", action="store_true")

    download_manifest_parser = sub.add_parser("download-from-manifest", help="Download GeoJSON using a manifest CSV")
    download_manifest_parser.add_argument("--csv", required=True)
    download_manifest_parser.add_argument("--outdir", default="data/geoboundaries")
    download_manifest_parser.add_argument("--release", default="gbOpen")
    download_manifest_parser.add_argument("--sleep", type=float, default=0.5)

    download_parser = sub.add_parser("download-geoboundaries", help="Download GeoBoundaries GeoJSON files")
    download_parser.add_argument("--countries", required=True, help="Comma-separated ISO3 codes")
    download_parser.add_argument("--levels", default="ADM1,ADM2")
    download_parser.add_argument("--outdir", default="data/geoboundaries")
    download_parser.add_argument("--release", default="gbOpen")
    download_parser.add_argument("--sleep", type=float, default=0.5)

    run_once_parser = sub.add_parser("run-once", help="Run one ingestion + enrichment cycle")
    run_once_parser.add_argument("--grid-batch", type=int, default=5)
    run_once_parser.add_argument("--enrich-batch", type=int, default=5)
    run_once_parser.add_argument("--provider", default="mock", choices=["mock", "google"])
    run_once_parser.add_argument("--fixture", default=None)

    run_loop_parser = sub.add_parser("run-loop", help="Run continuous loop")
    run_loop_parser.add_argument("--interval", type=int, default=300)
    run_loop_parser.add_argument("--provider", default="mock", choices=["mock", "google"])
    run_loop_parser.add_argument("--fixture", default=None)

    sub.add_parser("stats", help="Show basic stats")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    settings = load_settings()

    conn = connect(settings.db_path, settings.database_url)
    ensure_schema(conn)

    if args.command == "init-db":
        schema_file = "schema.postgres.sql" if conn.dialect == "postgres" else "schema.sql"
        schema_path = os.path.join(os.path.dirname(__file__), schema_file)
        init_db(conn, schema_path)
        print(f"Initialized DB at {settings.db_path}")
        return

    if args.command == "seed-sample":
        seed_geo(conn, settings)
        print("Seeded geo data and grids")
        return

    if args.command == "import-countries":
        imported = import_countries(conn, args.csv)
        print(f"Imported {imported} countries")
        return

    if args.command == "import-cities":
        imported = import_cities(conn, args.csv)
        print(f"Imported {imported} cities")
        return

    if args.command == "import-districts":
        created = import_districts(conn, args.csv, settings, rebuild_grids=args.rebuild_grids)
        print(f"Imported districts and created {created} grids")
        return

    if args.command == "import-adm1-geojson":
        created = import_adm1_geojson(
            conn,
            args.geojson,
            args.country_code,
            name_key=args.name_property,
        )
        print(f"Imported {created} ADM1 features into cities")
        return

    if args.command == "import-adm2-geojson":
        created = import_adm2_geojson(
            conn,
            args.geojson,
            args.country_code,
            settings,
            name_key=args.name_property,
            default_density=args.default_density,
            rebuild_grids=args.rebuild_grids,
        )
        print(f"Imported {created} ADM2 features into districts and grids")
        return

    if args.command == "import-manifest":
        processed = import_manifest(
            conn,
            args.csv,
            settings,
            default_density=args.default_density,
            rebuild_grids=args.rebuild_grids,
        )
        print(f"Processed {processed} manifest rows")
        return

    if args.command == "download-from-manifest":
        download_from_manifest(
            args.csv,
            args.outdir,
            release=args.release,
            sleep_seconds=args.sleep,
        )
        return

    if args.command == "download-geoboundaries":
        countries = [item.strip().upper() for item in args.countries.split(",") if item.strip()]
        levels = [item.strip().upper() for item in args.levels.split(",") if item.strip()]
        download_geoboundaries(
            countries,
            levels,
            args.outdir,
            release=args.release,
            sleep_seconds=args.sleep,
        )
        return

    if args.command == "run-once":
        provider = _build_provider(args, settings)
        inserted, enriched = run_once(
            conn,
            provider,
            settings,
            grid_batch=args.grid_batch,
            enrich_batch=args.enrich_batch,
        )
        print(f"Inserted {inserted} new places, enriched {enriched} places")
        return

    if args.command == "run-loop":
        provider = _build_provider(args, settings)
        # Use simple defaults or allow passing batches if we wanted, 
        # but for now run_loop uses package defaults which we just changed in run_once if we were to pass them.
        # Actually run_loop calls run_once with defaults.
        # Let's modify scheduler.py to accept batches in run_loop too if needed, 
        # but for now the change in run_once signature defaults (if they were there) would help.
        # Wait, run_once in scheduler.py has defaults 50. Let's fix that too.
        run_loop(conn, provider, settings, interval_seconds=args.interval)
        return

    if args.command == "stats":
        countries = conn.execute("SELECT COUNT(*) AS count FROM countries").fetchone()
        cities = conn.execute("SELECT COUNT(*) AS count FROM cities").fetchone()
        districts = conn.execute("SELECT COUNT(*) AS count FROM districts").fetchone()
        grids = conn.execute("SELECT COUNT(*) AS count FROM grids").fetchone()
        grid_states = conn.execute("SELECT COUNT(*) AS count FROM grid_search_state").fetchone()
        row = conn.execute("SELECT COUNT(*) AS count FROM places").fetchone()
        contacts = conn.execute("SELECT COUNT(*) AS count FROM place_contacts").fetchone()
        socials = conn.execute("SELECT COUNT(*) AS count FROM place_socials").fetchone()
        print(
            "Countries: {countries} | Cities: {cities} | Districts: {districts} | Grids: {grids} | "
            "GridStates: {grid_states} | Places: {places} | Contacts: {contacts} | Socials: {socials}".format(
                countries=countries["count"],
                cities=cities["count"],
                districts=districts["count"],
                grids=grids["count"],
                grid_states=grid_states["count"],
                places=row["count"],
                contacts=contacts["count"],
                socials=socials["count"],
            )
        )
        return


if __name__ == "__main__":
    main()
