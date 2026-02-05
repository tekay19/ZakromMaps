# AVRUPA ISLETME KESIF & ENRICHMENT SISTEMI (MVP)

Bu repo, paylastigin dokumandaki mimariyi calisan bir MVP olarak uygular:
- Grid tabanli toplama (district -> grid -> Places provider)
- Dedup (place_id unique)
- State tracking (grid + type tekrar tarama takvimi)
- Enrichment (email + sosyal link ayri tablolara)

Bu MVP **offline** calisir: Google Places yerine `MockPlacesProvider` kullanir ve fixture verisi uzerinden akisi gosterir.
Gercek sistem icin ayni akisi CSV/GeoJSON ile Avrupa genelinde yayginlastirabilecegin bir CLI pipeline vardir.

## Hizli Baslangic

```bash
python -m pip install -r requirements.txt
python -m app.cli init-db
python -m app.cli seed-sample
python -m app.cli run-once
python -m app.cli stats
```

Surekli calistirmak icin:

```bash
python -m app.cli run-loop --interval 300
```

## VPS (Postgres) ile Coklu Worker

Iki makinenin ayni anda calisip tek bir ana veritabanini guncellemesi icin `DATABASE_URL` kullan.

1. VPS uzerinde Postgres kur ve bir veritabani olustur.
2. Bu repo icinde her makinede `DATABASE_URL` ortam degiskenini ayarla.
3. `init-db` komutunu yalnizca bir kez calistir.
4. GeoJSON/CSV importlarini yalnizca bir kez calistir.
5. Her iki makinada `run-loop` calistir.

Ornek:

```bash
export DATABASE_URL="postgresql://user:pass@host:5432/aies"
export GOOGLE_MAPS_API_KEY="YOUR_KEY"
export AIES_WORKER_NAME="macbook"
python -m app.cli init-db
python -m app.cli run-loop --interval 300 --provider google
```

Notlar:
- `DATABASE_URL` ayarlandiginda otomatik Postgres kullanilir.
- Postgres icin `psycopg` gereklidir.
- `AIES_WORKER_NAME` loglarda makine adini gosterir (opsiyonel).

## Google Places Provider

Gercek tarama icin `provider=google` kullanabilirsin. Key'i terminal ortam degiskeni olarak ver:

```bash
export GOOGLE_MAPS_API_KEY="YOUR_KEY"
python -m app.cli run-once --provider google
```

Opsiyonel ayarlar:

- `AIES_GOOGLE_LANGUAGE` (default: `en`)
- `AIES_GOOGLE_REGION` (default: bos)
- `AIES_GOOGLE_MIN_INTERVAL_SECONDS` (default: `0.2`)
- `AIES_GOOGLE_MAX_RESULT_COUNT` (default: `20`)

## Adaptif Grid Bolme

Places API (New) 20 sonuc limitine yaklasinca grid otomatik bolunur.

Varsayilanlar:

- `AIES_SPLIT_THRESHOLD=19` (Places API New max 20 sonuc yaklasinca bolme)
- `AIES_MAX_SPLIT_DEPTH=3` (en fazla 3 seviye bolme)
- `AIES_MIN_GRID_RADIUS_M=150` (min radius)

## Avrupa Pipeline (CLI)

CSV tabanli import ile Almanya'dan baslayip tum Avrupa'yi yukleyebilirsin.

Ornek (Berlin):

```bash
python -m app.cli import-countries --csv data/fixtures/countries_sample.csv
python -m app.cli import-cities --csv data/fixtures/cities_sample.csv
python -m app.cli import-districts --csv data/fixtures/districts_sample.csv
```

CSV formatlari:

- `countries.csv`: `code,name`
- `cities.csv`: `country_code,name,bbox_min_lat,bbox_min_lng,bbox_max_lat,bbox_max_lng`
- `districts.csv`: `country_code,city_name,name,bbox_min_lat,bbox_min_lng,bbox_max_lat,bbox_max_lng,density_class`

`density_class` icin: `center`, `dense`, `mixed`, `suburb`

## GeoJSON (ADM1/ADM2) Pipeline

Avrupa icin en pratik yol: GeoBoundaries gbOpen (ADM1 + ADM2) dosyalarini indirip GeoJSON olarak import etmek.
Bu yol **istek limiti kullanmaz**, tamamen offline calisir.

Ornek (ISO3 kullanarak):

```bash
python -m app.cli download-geoboundaries --countries DEU --levels ADM1,ADM2 --outdir data/geoboundaries
python -m app.cli import-adm1-geojson --geojson data/geoboundaries/DEU_ADM1.geojson --country-code DEU
python -m app.cli import-adm2-geojson --geojson data/geoboundaries/DEU_ADM2.geojson --country-code DEU --default-density mixed
```

Notlar:

- `country_code` DB'de hangi kodu kullanmak istiyorsan odur (ISO2/ISO3 serbest). GeoBoundaries API ISO3 ile gelir; bu nedenle ISO3 tavsiye edilir.
- ADM2 importu, ADM1 bboxes uzerinden city eslesmesi yapar. Eslesemezse `DEU-FALLBACK` gibi bir city olusturur.

Manifest ile toplu import:

```bash
python -m app.cli import-manifest --csv data/fixtures/manifest_sample.csv
```

Avrupa manifesti ile toplu download + import:

```bash
python -m app.cli download-from-manifest --csv data/fixtures/europe_manifest.csv --outdir data/geoboundaries
python -m app.cli import-manifest --csv data/fixtures/europe_manifest.csv
```

Not: ADM2 olmayan ulkelerde otomatik fallback uygulanir ve ADM1 verisi district olarak kullanilir.
Not: GeoJSON import streaming icin `ijson` kuruluysa otomatik kullanilir (RAM dusurur).

## Mimari Notlar

- `app/grid.py`: grid uretimi (density sinifina gore radius)
- `app/ingestion.py`: Places arama, upsert, dedup ve grid state guncelleme
- `app/enrichment.py`: website tarama, email + sosyal link cikarma
- `app/schema.sql`: tablo tasarimi (ayri contacts/socials)

## Gercek Places API icin

`app/providers/__init__.py` icindeki arayuzu implemente ederek gercek bir provider ekleyebilirsin.
`MockPlacesProvider` yerine onu kullanirsin.

## Notlar

- Grid tekrar tarama per-type olarak `grid_search_state` tablosunda tutulur.
- Enrichment kurali: `last_enrichment` eskiyse tekrar denenir.
- Email/sosyal kayitlari unique constraint ile dedup edilir.
