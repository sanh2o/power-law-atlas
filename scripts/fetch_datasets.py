#!/usr/bin/env python3
"""Fetch and cache raw open datasets for PowerLawAtlas with SHA-256 provenance.

Only downloads files not already present in main/data_raw/.
Saves raw_manifest.json with exact URL, fetch timestamp, byte size, and SHA-256.
"""
from __future__ import annotations

import hashlib
import json
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data_raw"
RAW.mkdir(parents=True, exist_ok=True)
MANIFEST_PATH = RAW / "raw_manifest.json"
UA = "PowerLawAtlas/1.0 (https://github.com/sanh2o; local research)"


def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        return json.loads(MANIFEST_PATH.read_text())
    return {}


def save_manifest(m: dict) -> None:
    MANIFEST_PATH.write_text(json.dumps(m, indent=2, sort_keys=True) + "\n")


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_url(key: str, filename: str, url: str, manifest: dict, timeout: int = 30, sleep_after: float = 0.25) -> bool:
    out = RAW / filename
    if out.exists() and out.stat().st_size > 100 and key in manifest:
        print(f"  [cache] {key} ({out.stat().st_size:,} B)")
        return True
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read()
        if len(data) < 50:
            raise ValueError(f"Suspiciously small response: {len(data)} bytes")
        out.write_bytes(data)
        manifest[key] = {
            "file": filename,
            "url": url,
            "bytes": len(data),
            "sha256": sha256_file(out),
            "retrieved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        save_manifest(manifest)
        print(f"  [ok]    {key} ({len(data):,} B)")
        if sleep_after > 0:
            time.sleep(sleep_after)
        return True
    except Exception as e:
        print(f"  [ERR]   {key}: {e}")
        return False


def fetch_wb_indicator(key: str, indicator: str, year: str, manifest: dict) -> bool:
    url = f"https://api.worldbank.org/v2/country/all/indicator/{indicator}?format=json&per_page=320&date={year}"
    return fetch_url(key, f"wb_{key}.json", url, manifest, timeout=35, sleep_after=0.4)


def fetch_openalex_paginated(key: str, filename: str, base_url: str, manifest: dict, max_pages: int = 20, sleep_after: float = 0.2) -> bool:
    """Page-paginate an OpenAlex list endpoint into a single cached JSON file with SHA-256 provenance."""
    out = RAW / filename
    if out.exists() and out.stat().st_size > 100 and key in manifest:
        print(f"  [cache] {key} ({out.stat().st_size:,} B)")
        return True
    results: list[dict] = []
    meta_count = None
    try:
        for page in range(1, max_pages + 1):
            sep = "&" if "?" in base_url else "?"
            url = f"{base_url}{sep}per-page=200&page={page}"
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=25) as r:
                payload = json.loads(r.read().decode("utf-8"))
            if meta_count is None:
                meta_count = (payload.get("meta") or {}).get("count")
            batch = payload.get("results") or []
            results.extend(batch)
            if len(batch) < 200 or (meta_count is not None and len(results) >= meta_count):
                break
            time.sleep(sleep_after)
        if len(results) < 20:
            raise ValueError(f"Too few results from OpenAlex: {len(results)}")
        body = json.dumps({"source_url": base_url, "meta_count": meta_count, "results": results}, ensure_ascii=False).encode("utf-8")
        out.write_bytes(body)
        manifest[key] = {
            "file": filename,
            "url": base_url,
            "bytes": len(body),
            "sha256": sha256_file(out),
            "retrieved_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        }
        save_manifest(manifest)
        print(f"  [ok]    {key} ({len(results):,} records, {len(body):,} B)")
        return True
    except Exception as e:
        print(f"  [ERR]   {key}: {e}")
        return False


def main() -> None:
    manifest = load_manifest()
    print("=== Fetching core open datasets for PowerLawAtlas ===")

    # 1. World Bank country metadata (to exclude aggregates cleanly & slice by region/income)
    fetch_url(
        "wb_countries",
        "wb_countries.json",
        "https://api.worldbank.org/v2/country?format=json&per_page=350",
        manifest,
        timeout=30,
    )

    # 2. World Bank indicators across decades (Countries, Land, Wealth/Inequality, Innovation)
    wb_jobs = [
        ("land_total_2022", "AG.LND.TOTL.K2", "2022"),
        ("land_agri_2022", "AG.LND.AGRI.K2", "2022"),
        ("land_forest_2022", "AG.LND.FRST.K2", "2022"),
        ("pop_1960", "SP.POP.TOTL", "1960"),
        ("pop_1990", "SP.POP.TOTL", "1990"),
        ("pop_2024", "SP.POP.TOTL", "2024"),
        ("gdp_1970", "NY.GDP.MKTP.CD", "1970"),
        ("gdp_1995", "NY.GDP.MKTP.CD", "1995"),
        ("gdp_2024", "NY.GDP.MKTP.CD", "2024"),
        ("gdppc_2024", "NY.GDP.PCAP.CD", "2024"),
        ("patents_2022", "IP.PAT.RESD", "2022"),
        ("journal_articles_2020", "IP.JRN.ARTC.SC", "2020"),
        ("container_ports_2022", "IS.SHP.GOOD.TU", "2022"),
        ("air_pax_2019", "IS.AIR.PSGR", "2019"),
        ("top10_income_share_2021", "SI.DST.10TH.10", "2018:2023"),
        ("gini_2021", "SI.POV.GINI", "2018:2023"),
    ]
    for key, ind, yr in wb_jobs:
        fetch_wb_indicator(key, ind, yr, manifest)

    # 3. OWID CSVs (CO2, GDP long run, Population, Land, Forest, Gini)
    owid_jobs = [
        ("owid_co2", "owid_co2.csv", "https://ourworldindata.org/grapher/annual-co2-emissions-per-country.csv"),
        ("owid_land", "owid_land_km.csv", "https://ourworldindata.org/grapher/land-area-km.csv"),
        ("owid_agri_land", "owid_agri_land.csv", "https://ourworldindata.org/grapher/agricultural-land.csv"),
        ("owid_forest", "owid_forest_km.csv", "https://ourworldindata.org/grapher/forest-area-km.csv"),
        ("owid_gini", "owid_gini.csv", "https://ourworldindata.org/grapher/economic-inequality-gini-index.csv"),
    ]
    for key, fn, url in owid_jobs:
        fetch_url(key, fn, url, manifest, timeout=35)

    # 4. Cities (US Census top 1000 + GeoNames world cities >=15k)
    fetch_url(
        "us_cities_top1000",
        "us_cities_top1000.json",
        "https://gist.githubusercontent.com/Miserlou/c5cd8364bf9b2420bb29/raw/2bf258763cdddd704f8ffd3ea9a3e81d25e2c6f6/cities.json",
        manifest,
    )
    fetch_url(
        "geonames_world_cities",
        "world_cities.csv",
        "https://raw.githubusercontent.com/datasets/world-cities/master/data/world-cities.csv",
        manifest,
    )

    # 5. Sports & Human Performance
    fetch_url(
        "football_intl",
        "football_intl_results.csv",
        "https://raw.githubusercontent.com/martj42/international_results/master/results.csv",
        manifest,
    )
    fetch_url(
        "olympics_athlete_events",
        "olympics_athlete_events.csv",
        "https://raw.githubusercontent.com/rgriff23/Olympic_history/master/data/athlete_events.csv",
        manifest,
        timeout=60,
    )
    fetch_url(
        "mlb_batting",
        "mlb_batting.csv",
        "https://raw.githubusercontent.com/cbwinslow/baseballdatabank/master/core/Batting.csv",
        manifest,
        timeout=40,
    )
    fetch_url(
        "chess_com_leaderboards",
        "chess_com_leaderboards.json",
        "https://api.chess.com/pub/leaderboards",
        manifest,
    )

    # 6. Physics / Earth / Science / Space
    fetch_url(
        "usgs_earthquakes_m45",
        "usgs_earthquakes_2022_2026.json",
        "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&starttime=2024-01-01&endtime=2026-12-20&minmagnitude=4.5&limit=15000",
        manifest,
        timeout=45,
    )
    fetch_url(
        "nasa_jpl_fireballs",
        "nasa_fireballs.json",
        "https://ssd-api.jpl.nasa.gov/fireball.api",
        manifest,
    )
    # OpenAlex top works per discipline (citations power-law across sciences)
    oa_domains = [
        ("openalex_physics", "C121332964"),
        ("openalex_economics", "C162324750"),
        ("openalex_medicine", "C71924100"),
        ("openalex_cs", "C41008148"),
    ]
    for key, cid in oa_domains:
        # 200 most cited + 200 sample from 2015-2020 (sorted by cited_by_count desc)
        u = f"https://api.openalex.org/works?filter=concepts.id:{cid},publication_year:2010-2020,cited_by_count:>5&sort=cited_by_count:desc&per-page=200&select=id,title,publication_year,cited_by_count,doi"
        fetch_url(key, f"{key}.json", u, manifest, sleep_after=0.3)

    # OpenAlex country publication totals (group_by)
    fetch_url(
        "openalex_country_pubs",
        "openalex_country_pubs.json",
        "https://api.openalex.org/works?filter=publication_year:2020-2025&group_by=authorships.countries",
        manifest,
        sleep_after=0.3,
    )

    # 7. Public-domain literary text for Zipf's Law word frequency
    fetch_url(
        "gutenberg_moby_dick",
        "moby_dick.txt",
        "https://www.gutenberg.org/files/2701/2701-0.txt",
        manifest,
        timeout=30,
    )

    # 8. Polite Wikipedia API parses (1.8s sleep between calls to avoid 429)
    wiki_pages = [
        ("wiki_billionaires", "The_World's_Billionaires"),
        ("wiki_f1_winners", "List_of_Formula_One_Grand_Prix_winners"),
        ("wiki_slam_men", "List_of_Grand_Slam_men's_singles_champions"),
        ("wiki_slam_women", "List_of_Grand_Slam_women's_singles_champions"),
        ("wiki_largest_cities", "List_of_largest_cities"),
    ]
    for key, page in wiki_pages:
        u = f"https://en.wikipedia.org/w/api.php?action=parse&page={urllib.parse.quote(page)}&prop=wikitext&format=json&redirects=1"
        fetch_url(key, f"{key}.json", u, manifest, timeout=25, sleep_after=2.0)

    # 9. Regional open datasets (Africa, South America, SE Asia)
    # 9a. Official GeoNames cities >= 15,000 population dump
    fetch_url(
        "geonames_cities15000",
        "cities15000.zip",
        "https://download.geonames.org/export/dump/cities15000.zip",
        manifest,
        timeout=60,
        sleep_after=0.3,
    )

    # 9b. Official IBGE 2022 Brazilian Census — all 5,570 municipalities population
    fetch_url(
        "ibge_brazil_2022_mun",
        "ibge_brazil_2022_mun.json",
        "https://servicodados.ibge.gov.br/api/v3/agregados/4714/periodos/2022/variaveis/93?localidades=N6[all]",
        manifest,
        timeout=60,
        sleep_after=0.3,
    )

    # 9c. USGS Regional Seismicity (SE Asia Ring of Fire, South America Andes, East African Rift)
    fetch_url(
        "usgs_seasia_m45",
        "usgs_seasia_m45.json",
        "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&starttime=2020-01-01&endtime=2026-12-20&minmagnitude=4.5&minlatitude=-12&maxlatitude=22&minlongitude=92&maxlongitude=142&limit=15000",
        manifest,
        timeout=60,
        sleep_after=0.4,
    )
    fetch_url(
        "usgs_andes_m45",
        "usgs_andes_m45.json",
        "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&starttime=2020-01-01&endtime=2026-12-20&minmagnitude=4.5&minlatitude=-56&maxlatitude=12&minlongitude=-82&maxlongitude=-64&limit=10000",
        manifest,
        timeout=60,
        sleep_after=0.4,
    )
    fetch_url(
        "usgs_ear_m40",
        "usgs_ear_m40.json",
        "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson&starttime=2000-01-01&endtime=2026-12-20&minmagnitude=4.0&minlatitude=-26&maxlatitude=16&minlongitude=26&maxlongitude=46&limit=10000",
        manifest,
        timeout=60,
        sleep_after=0.4,
    )

    # 9d. OpenAlex Regional Universities (type:education, cited_by_count > 500 — complete upper census)
    africa_cc = "DZ|AO|BJ|BW|BF|BI|CV|CM|CF|TD|KM|CG|CD|CI|DJ|EG|GQ|ER|SZ|ET|GA|GM|GH|GN|GW|KE|LS|LR|LY|MG|MW|ML|MR|MU|MA|MZ|NA|NE|NG|RW|ST|SN|SC|SL|SO|ZA|SS|SD|TZ|TG|TN|UG|ZM|ZW"
    south_america_cc = "AR|BO|BR|CL|CO|EC|GY|PY|PE|SR|UY|VE"
    se_asia_cc = "BN|KH|ID|LA|MY|MM|PH|SG|TH|TL|VN"
    for key, cc in [
        ("openalex_uni_africa", africa_cc),
        ("openalex_uni_south_america", south_america_cc),
        ("openalex_uni_se_asia", se_asia_cc),
    ]:
        u = (
            f"https://api.openalex.org/institutions?filter=country_code:{cc},type:education,cited_by_count:>500"
            "&sort=cited_by_count:desc&select=id,display_name,country_code,cited_by_count,works_count"
        )
        fetch_openalex_paginated(key, f"{key}.json", u, manifest, max_pages=20, sleep_after=0.15)

    # 9e. OpenFlights Airports & Routes (regional aviation hub degree networks)
    fetch_url(
        "openflights_airports",
        "openflights_airports.dat",
        "https://raw.githubusercontent.com/jpatokal/openflights/master/data/airports.dat",
        manifest,
        timeout=30,
        sleep_after=0.2,
    )
    fetch_url(
        "openflights_routes",
        "openflights_routes.dat",
        "https://raw.githubusercontent.com/jpatokal/openflights/master/data/routes.dat",
        manifest,
        timeout=30,
        sleep_after=0.2,
    )

    print(f"=== Done. Manifest entries: {len(manifest)} ===")


if __name__ == "__main__":
    main()
