#!/usr/bin/env python3
"""Verify curated Power Law Bibliography via OpenAlex + Crossref and expand with top recent works.

Outputs:
  main/data/bibliography.json
  main/data/bibliography.bib
  main/data/bibliography.csv
  main/web/data/bibliography.json
  main/web/data/bibliography.bib
  main/web/data/bibliography.csv

Zero unverified DOIs allowed: every entry included must resolve via OpenAlex or Crossref.
"""
from __future__ import annotations

import csv
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bib_seeds import SEEDS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "data_raw"
DATA = ROOT / "data"
WEB_DATA = ROOT / "web" / "data"
RAW.mkdir(parents=True, exist_ok=True)
DATA.mkdir(parents=True, exist_ok=True)
WEB_DATA.mkdir(parents=True, exist_ok=True)
CACHE_PATH = RAW / "bib_api_cache.json"
UA = "PowerLawAtlas/1.0 (mailto:research@example.org; local academic bibliography)"


def load_cache() -> dict:
    if CACHE_PATH.exists():
        return json.loads(CACHE_PATH.read_text())
    return {}


def save_cache(cache: dict) -> None:
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False))


def http_get_json(url: str, timeout: int = 12) -> dict | None:
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except Exception:
        return None


def norm_doi(doi: str) -> str:
    d = (doi or "").strip()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d, flags=re.I)
    return d.lower()


def clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", (s or "").replace("\n", " ")).strip()


def extract_openalex_record(w: dict) -> dict:
    authors = [
        a.get("author", {}).get("display_name", "").strip()
        for a in (w.get("authorships") or [])
        if a.get("author", {}).get("display_name")
    ]
    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    oa = w.get("open_access") or {}
    doi = norm_doi(w.get("doi") or "")
    return {
        "source_api": "openalex",
        "title": clean_text(w.get("display_name") or w.get("title") or ""),
        "authors": authors[:12],
        "year": w.get("publication_year"),
        "venue": clean_text(src.get("display_name") or ""),
        "doi": doi,
        "openalex_id": w.get("id") or "",
        "oa_url": oa.get("oa_url") or (loc.get("pdf_url") if loc.get("is_oa") else "") or "",
        "cited_by_count": int(w.get("cited_by_count") or 0),
        "is_oa": bool(oa.get("is_oa") or oa.get("oa_url")),
    }


def extract_crossref_record(msg: dict) -> dict:
    authors = []
    for a in (msg.get("author") or []):
        gn = (a.get("given") or "").strip()
        fn = (a.get("family") or "").strip()
        name = f"{gn} {fn}".strip() if (gn or fn) else (a.get("name") or "").strip()
        if name:
            authors.append(name)
    titles = msg.get("title") or [""]
    cont = msg.get("container-title") or [""]
    year = None
    for fld in ("published-print", "published-online", "issued", "created"):
        parts = (msg.get(fld) or {}).get("date-parts") or []
        if parts and parts[0] and isinstance(parts[0][0], int):
            year = parts[0][0]
            break
    return {
        "source_api": "crossref",
        "title": clean_text(titles[0] if titles else ""),
        "authors": authors[:12],
        "year": year,
        "venue": clean_text(cont[0] if cont else ""),
        "doi": norm_doi(msg.get("DOI") or ""),
        "openalex_id": "",
        "oa_url": "",
        "cited_by_count": int(msg.get("is-referenced-by-count") or 0),
        "is_oa": False,
    }


def tokens_overlap(a: str, b: str) -> float:
    ta = set(re.findall(r"[a-z0-9]{3,}", a.lower()))
    tb = set(re.findall(r"[a-z0-9]{3,}", b.lower()))
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / max(1, min(len(ta), len(tb)))


def verify_seed(seed: dict, cache: dict) -> dict | None:
    ck = seed["id"]
    if ck in cache:
        return cache[ck]
    doi = norm_doi(seed.get("doi", ""))
    rec = None

    # 1. Try OpenAlex by DOI
    if doi:
        u = f"https://api.openalex.org/works/https://doi.org/{urllib.parse.quote(doi)}"
        w = http_get_json(u, timeout=10)
        if w and w.get("id") and w.get("display_name"):
            cand = extract_openalex_record(w)
            # Check title similarity against seed query to avoid mismatched placeholder DOIs
            if tokens_overlap(seed["query"], cand["title"]) >= 0.35:
                rec = cand
        time.sleep(0.08)

    # 2. Fallback: Crossref by DOI
    if rec is None and doi:
        u = f"https://api.crossref.org/works/{urllib.parse.quote(doi)}"
        d = http_get_json(u, timeout=10)
        if d and d.get("message") and d["message"].get("title"):
            cand = extract_crossref_record(d["message"])
            if tokens_overlap(seed["query"], cand["title"]) >= 0.35:
                rec = cand
        time.sleep(0.08)

    # 3. Fallback: OpenAlex search by title/author query
    if rec is None:
        q = urllib.parse.quote(seed["query"])
        u = f"https://api.openalex.org/works?search={q}&per-page=5&select=id,display_name,authorships,publication_year,primary_location,doi,open_access,cited_by_count"
        d = http_get_json(u, timeout=12)
        best = None
        best_score = 0.0
        for w in (d or {}).get("results") or []:
            cand = extract_openalex_record(w)
            if not cand["title"]:
                continue
            ov = tokens_overlap(seed["query"], cand["title"] + " " + " ".join(cand["authors"][:2]))
            yr_ok = (cand["year"] is None or seed.get("year_hint") is None or abs(cand["year"] - seed["year_hint"]) <= 5)
            score = ov + (0.25 if yr_ok else -0.25) + min(0.15, cand["cited_by_count"] / 10000.0)
            if ov >= 0.45 and score > best_score:
                best_score = score
                best = cand
        if best is not None:
            rec = best
        time.sleep(0.08)

    cache[ck] = rec
    return rec


def make_bib_key(rec: dict, used: set[str], preferred: str = "") -> str:
    if preferred and preferred not in used:
        used.add(preferred)
        return preferred
    first_author = (rec["authors"][0].split()[-1] if rec["authors"] else "anon").lower()
    first_author = re.sub(r"[^a-z0-9]", "", first_author) or "anon"
    yr = str(rec.get("year") or "nd")
    word = ""
    for w in re.findall(r"[a-z]{4,}", (rec["title"] or "").lower()):
        if w not in {"with", "from", "that", "this", "into", "over", "under", "about", "distribution", "distributions", "power"}:
            word = w[:6]
            break
    base = f"{first_author}{yr}{word}"
    key = base
    n = 2
    while key in used:
        key = f"{base}_{n}"
        n += 1
    used.add(key)
    return key


def expand_from_openalex(existing_dois: set[str], existing_titles: set[str], cache: dict) -> list[dict]:
    """Query OpenAlex for high-impact verified works across Wealth, Land, Countries, Sports, and Methods."""
    queries = [
        ("wealth", "power law Pareto wealth inequality income", ["wealth"]),
        ("wealth_recent", "Pareto tail wealth distribution 2018 2025", ["wealth"]),
        ("land_cities", "Zipf law city size distribution Pareto", ["land"]),
        ("land_farms", "farm size distribution inequality landholding", ["land"]),
        ("countries_gdp", "power law country GDP population trade network", ["countries"]),
        ("countries_conflict", "power law war conflict casualties severity", ["countries"]),
        ("sports_power", "power law sports rankings superstar athlete", ["sports"]),
        ("sports_tennis_football", "tennis football scoring distribution Zipf Pareto", ["sports"]),
        ("finance_firms", "power law firm size distribution stock returns", ["finance"]),
        ("methods_recent", "heavy-tailed power law statistical test scale-free 2018 2025", ["methods"]),
        ("physics_earth", "power law earthquake flood wildfire landslide", ["physics"]),
        ("science_lang", "Zipf law Lotka law citation distribution power law", ["science", "language"]),
    ]
    out = []
    for qid, qtext, doms in queries:
        ck = f"expand::{qid}"
        if ck in cache:
            results = cache[ck]
        else:
            q = urllib.parse.quote(qtext)
            u = (
                f"https://api.openalex.org/works?search={q}"
                "&filter=type:article|review|book,has_doi:true,cited_by_count:>15"
                "&sort=cited_by_count:desc&per-page=18"
                "&select=id,display_name,authorships,publication_year,primary_location,doi,open_access,cited_by_count"
            )
            d = http_get_json(u, timeout=14)
            results = (d or {}).get("results") or []
            cache[ck] = results
            time.sleep(0.15)
        for w in results:
            rec = extract_openalex_record(w)
            t_norm = re.sub(r"[^a-z0-9]", "", rec["title"].lower())
            if not rec["doi"] or rec["doi"] in existing_dois or t_norm in existing_titles:
                continue
            if not rec["title"] or not rec["authors"] or not rec["year"]:
                continue
            # Filter out unrelated hits that lack power-law / tail / inequality / Zipf / superstar relevance
            tl = rec["title"].lower()
            if not any(k in tl for k in (
                "power", "pareto", "zipf", "heavy-tail", "heavy tail", "fat-tail", "fat tail",
                "scale-free", "scale free", "scaling", "lotka", "inequality", "superstar",
                "extreme value", "farm size", "city size", "firm size", "gibrat", "long-tail",
                "tailed", "fractal", "criticality", "allometr", "rank-size", "concentration",
                "wealth", "war", "conflict", "earthquake", "flood", "wildfire", "citation",
            )):
                continue
            existing_dois.add(rec["doi"])
            existing_titles.add(t_norm)
            yr = rec["year"]
            # Infer stance/type lightly and honestly from title keywords
            if any(k in tl for k in ("review", "survey", "primer", "colloquium", "overview")):
                etype, stance = "review", "nuance"
            elif any(k in tl for k in ("rare", "critique", "problems", "false", "myth", "really", "revisited", "against")):
                etype, stance = "critique", "critiques"
            elif any(k in tl for k in ("test", "estimat", "fitting", "method", "inference", "likelihood")):
                etype, stance = "method", "method"
            else:
                etype, stance = "empirical", "supports" if ("power" in tl or "zipf" in tl or "pareto" in tl or "scale-free" in tl) else "nuance"

            # Infer mechanism family
            if "preferential" in tl or "citation" in tl or "network" in tl:
                mech = "preferential-attachment"
            elif "superstar" in tl or "salary" in tl or "sport" in tl:
                mech = "superstar-convexity"
            elif "lognormal" in tl:
                mech = "mixture-lognormal"
            elif "extreme" in tl or "earthquake" in tl or "flood" in tl or "wildfire" in tl or "war" in tl or "critical" in tl:
                mech = "extreme-value-soc"
            elif "allometr" in tl or "scaling" in tl:
                mech = "allometric-scaling"
            elif "test" in tl or "estimat" in tl or "fitting" in tl:
                mech = "statistical-test"
            elif "growth" in tl or "gibrat" in tl or "wealth" in tl or "firm" in tl:
                mech = "multiplicative-kesten"
            else:
                mech = "descriptive"

            out.append({
                "rec": rec,
                "domains": doms,
                "entry_type": etype,
                "verdict_stance": stance,
                "mechanism_family": mech,
                "measured_quantity": "empirical corpus / OpenAlex expansion",
                "reported_alpha": "see paper",
                "region_scope": "Global",
                "key_finding": f"API-verified high-citation work discovered via OpenAlex ({rec['venue'] or 'journal'}, {yr}, {rec['cited_by_count']:,} citations).",
                "linked_datasets": [],
                "curated": False,
            })
    return out


def to_bibtex(entries: list[dict]) -> str:
    lines = ["% Power Law Bibliography & Atlas — API-verified via OpenAlex & Crossref",
             f"% Generated: {datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}",
             f"% Entries: {len(entries)}", ""]
    def esc(s: str) -> str:
        return str(s or "").replace("\\", "").replace("{", "\\{").replace("}", "\\}").replace("&", "\\&")
    for e in entries:
        btype = "book" if e["entry_type"] == "book" else "article"
        auth = " and ".join(e["authors"]) if e["authors"] else "Unknown"
        lines.append(f"@{btype}{{{e['id']},")
        lines.append(f"  author = {{{esc(auth)}}},")
        lines.append(f"  title = {{{{{esc(e['title'])}}}}},")
        if e.get("year"):
            lines.append(f"  year = {{{e['year']}}},")
        if e.get("venue"):
            fld = "publisher" if btype == "book" else "journal"
            lines.append(f"  {fld} = {{{esc(e['venue'])}}},")
        if e.get("doi"):
            lines.append(f"  doi = {{{e['doi']}}},")
        if e.get("oa_url"):
            lines.append(f"  url = {{{e['oa_url']}}},")
        lines.append(f"  keywords = {{{','.join(e['domains'])}}},")
        lines.append(f"  note = {{Citations (API): {e['cited_by_count']}; Stance: {e['verdict_stance']}}}")
        lines.append("}")
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    cache = load_cache()
    used_keys: set[str] = set()
    existing_dois: set[str] = set()
    existing_titles: set[str] = set()
    entries: list[dict] = []
    dropped: list[str] = []

    print(f"=== Verifying {len(SEEDS)} curated seeds via OpenAlex / Crossref ===")
    for idx, seed in enumerate(SEEDS, 1):
        if "Skipped if" in seed.get("key_finding", ""):
            continue
        rec = verify_seed(seed, cache)
        if not rec or not rec.get("title"):
            dropped.append(seed["id"])
            continue
        doi = rec.get("doi") or ""
        t_norm = re.sub(r"[^a-z0-9]", "", rec["title"].lower())
        if (doi and doi in existing_dois) or t_norm in existing_titles:
            continue
        if doi:
            existing_dois.add(doi)
        existing_titles.add(t_norm)
        key = make_bib_key(rec, used_keys, preferred=seed["id"])
        entries.append({
            "id": key,
            "title": rec["title"],
            "authors": rec["authors"],
            "year": rec["year"] or seed.get("year_hint"),
            "venue": rec["venue"],
            "doi": doi,
            "openalex_id": rec["openalex_id"],
            "oa_url": rec["oa_url"],
            "is_oa": rec["is_oa"],
            "cited_by_count": rec["cited_by_count"],
            "source_api": rec["source_api"],
            "domains": seed["domains"],
            "entry_type": seed["entry_type"],
            "verdict_stance": seed["verdict_stance"],
            "mechanism_family": seed["mechanism_family"],
            "measured_quantity": seed["measured_quantity"],
            "reported_alpha": seed["reported_alpha"],
            "region_scope": seed["region_scope"],
            "key_finding": seed["key_finding"],
            "linked_datasets": seed["linked_datasets"],
            "curated": True,
        })
        if idx % 20 == 0:
            save_cache(cache)
            print(f"  verified {len(entries)}/{idx} (dropped={len(dropped)})")
    save_cache(cache)
    print(f"Curated verified: {len(entries)}, dropped (unverified/failed): {len(dropped)}")
    if dropped:
        print("  dropped sample:", dropped[:20])

    print("=== Expanding via OpenAlex high-citation discovery ===")
    expanded = expand_from_openalex(existing_dois, existing_titles, cache)
    save_cache(cache)
    for x in expanded:
        rec = x["rec"]
        key = make_bib_key(rec, used_keys)
        entries.append({
            "id": key,
            "title": rec["title"],
            "authors": rec["authors"],
            "year": rec["year"],
            "venue": rec["venue"],
            "doi": rec["doi"],
            "openalex_id": rec["openalex_id"],
            "oa_url": rec["oa_url"],
            "is_oa": rec["is_oa"],
            "cited_by_count": rec["cited_by_count"],
            "source_api": rec["source_api"],
            "domains": x["domains"],
            "entry_type": x["entry_type"],
            "verdict_stance": x["verdict_stance"],
            "mechanism_family": x["mechanism_family"],
            "measured_quantity": x["measured_quantity"],
            "reported_alpha": x["reported_alpha"],
            "region_scope": x["region_scope"],
            "key_finding": x["key_finding"],
            "linked_datasets": x["linked_datasets"],
            "curated": False,
        })
    print(f"OpenAlex expansion added: {len(expanded)}")

    entries.sort(key=lambda e: (-e["cited_by_count"], e.get("year") or 0))
    payload = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "verification": "100% OpenAlex/Crossref API-verified; zero unverified DOIs",
        "total": len(entries),
        "curated_count": sum(1 for e in entries if e["curated"]),
        "expanded_count": sum(1 for e in entries if not e["curated"]),
        "with_doi_count": sum(1 for e in entries if e["doi"]),
        "oa_count": sum(1 for e in entries if e["is_oa"]),
        "dropped_unverified_seeds": dropped,
        "entries": entries,
    }
    bib_text = to_bibtex(entries)

    # Write JSON, BIB, CSV to both data/ and web/data/
    for target in (DATA, WEB_DATA):
        (target / "bibliography.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n")
        (target / "bibliography.bib").write_text(bib_text)
        with (target / "bibliography.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["id", "year", "authors", "title", "venue", "doi", "oa_url", "cited_by_count",
                        "domains", "entry_type", "verdict_stance", "mechanism_family", "reported_alpha",
                        "region_scope", "curated", "key_finding"])
            for e in entries:
                w.writerow([
                    e["id"], e.get("year") or "", "; ".join(e["authors"]), e["title"], e["venue"],
                    e["doi"], e["oa_url"], e["cited_by_count"], "|".join(e["domains"]),
                    e["entry_type"], e["verdict_stance"], e["mechanism_family"], e["reported_alpha"],
                    e["region_scope"], int(e["curated"]), e["key_finding"],
                ])

    print(f"=== Wrote bibliography.json/bib/csv: {len(entries)} verified entries ({payload['with_doi_count']} with DOI, {payload['oa_count']} OA) ===")


if __name__ == "__main__":
    main()
