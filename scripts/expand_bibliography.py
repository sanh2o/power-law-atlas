#!/usr/bin/env python3
"""Second-pass upgrade for bibliography: rescue dropped iconic classics via clean title search
and expand with verified high-citation OpenAlex works across Wealth, Land, Countries, Sports, Methods.
Merges cleanly into main/data/bibliography.{json,bib,csv} and main/web/data/.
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
import build_bibliography as bb  # noqa: E402
from bib_seeds import SEEDS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WEB_DATA = ROOT / "web" / "data"
RAW = ROOT / "data_raw"
CACHE_PATH = RAW / "bib_api_cache.json"

RESCUE_QUERIES = {
    "rosen1981": ("The Economics of Superstars", "Rosen", 1981),
    "adler1985": ("Stardom and Talent", "Adler", 1985),
    "richardson1948": ("Variation of the frequency of fatal quarrels with magnitude", "Richardson", 1948),
    "ioannides2003": ("Zipf's law for cities: an empirical examination", "Ioannides", 2003),
    "malevergne2011": ("Testing the Pareto against the lognormal distributions", "Malevergne", 2011),
    "banerjee2010": ("Universal patterns of inequality", "Banerjee", 2010),
    "nirei2007": ("Two factors in the distribution of income", "Nirei", 2007),
    "bauluz2020": ("Historical Land Inequality", "Bauluz", 2020),
    "auerbach1913": ("Das Gesetz der Bevölkerungskonzentration", "Auerbach", 1913),
    "bernard2004": ("Who Wins the Olympic Games: Economic Resources and Medal Totals", "Bernard", 2004),
    "clauset2015": ("Safe leads and lead changes in competitive team sports", "Clauset", 2015),
    "einmahl2008": ("Records in Athletics Through Extreme-Value Theory", "Einmahl", 2008),
    "franck2012": ("Talent and/or popularity: what does it take to be a superstar", "Franck", 2012),
    "glickman1995": ("Dynamic Paired Comparison Models with Stochastic Variances", "Glickman", 1995),
    "bennaim2007": ("What is the most competitive sport?", "Ben-Naim", 2007),
    "sire2009": ("Understanding baseball team standings and streaks", "Sire", 2009),
    "clementi2016": ("The κ-generalized distribution: New descriptive evidence", "Clementi", 2016),
    "pumain2015": ("Hierarchy in Natural and Social Sciences", "Pumain", 2006),
}


def rescue_via_title(title_q: str, author_q: str, yr_hint: int) -> dict | None:
    q = urllib.parse.quote(f"{title_q} {author_q}")
    u = (
        f"https://api.openalex.org/works?search={q}&per-page=6"
        "&select=id,display_name,authorships,publication_year,primary_location,doi,open_access,cited_by_count"
    )
    d = bb.http_get_json(u, timeout=12)
    if d is None:
        time.sleep(0.8)
        d = bb.http_get_json(u, timeout=14)
    best, best_sc = None, 0.0
    for w in (d or {}).get("results") or []:
        rec = bb.extract_openalex_record(w)
        if not rec["title"]:
            continue
        ov = bb.tokens_overlap(title_q, rec["title"])
        auth_ok = any(author_q.lower() in a.lower() for a in rec["authors"])
        yr_ok = rec["year"] is not None and abs(rec["year"] - yr_hint) <= 4
        sc = ov + (0.35 if auth_ok else -0.3) + (0.25 if yr_ok else -0.1) + min(0.1, rec["cited_by_count"] / 10000.0)
        if ov >= 0.45 and auth_ok and sc > best_sc:
            best_sc = sc
            best = rec
    time.sleep(0.35)
    return best


def main() -> None:
    payload = json.loads((DATA / "bibliography.json").read_text())
    entries: list[dict] = payload["entries"]
    used_keys = {e["id"] for e in entries}
    seen_dois = {bb.norm_doi(e["doi"]) for e in entries if e.get("doi")}
    seen_titles = {re.sub(r"[^a-z0-9]", "", e["title"].lower()) for e in entries}
    seed_map = {s["id"]: s for s in SEEDS}

    print(f"Starting from {len(entries)} verified entries...")
    rescued = 0
    for sid, (tq, aq, yh) in RESCUE_QUERIES.items():
        if sid in used_keys:
            continue
        rec = rescue_via_title(tq, aq, yh)
        if not rec:
            print(f"  [still miss] {sid}")
            continue
        doi = rec["doi"]
        tn = re.sub(r"[^a-z0-9]", "", rec["title"].lower())
        if (doi and doi in seen_dois) or tn in seen_titles:
            continue
        seed = seed_map[sid]
        if doi:
            seen_dois.add(doi)
        seen_titles.add(tn)
        used_keys.add(sid)
        entries.append({
            "id": sid,
            "title": rec["title"],
            "authors": rec["authors"],
            "year": rec["year"] or yh,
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
        rescued += 1
        print(f"  [RESCUED] {sid} -> {rec['title']} ({rec['year']}, {rec['cited_by_count']} cites)")

    # Targeted OpenAlex discovery using clean title_and_abstract queries
    oa_topics = [
        ("wealth_pareto_recent", "title_and_abstract.search:\"Pareto tail\" AND \"wealth\"", ["wealth"]),
        ("wealth_inequality_pl", "title_and_abstract.search:\"power law\" AND \"wealth\"", ["wealth"]),
        ("land_zipf_city", "title_and_abstract.search:\"Zipf's law\" AND \"cities\"", ["land"]),
        ("land_farm_size", "title_and_abstract.search:\"farm size distribution\"", ["land"]),
        ("countries_trade_pl", "title_and_abstract.search:\"power law\" AND \"world trade\"", ["countries"]),
        ("countries_war_pl", "title_and_abstract.search:\"power law\" AND \"war\"", ["countries"]),
        ("sports_pl", "title_and_abstract.search:\"power law\" AND \"sports\"", ["sports"]),
        ("sports_superstar", "title_and_abstract.search:\"superstar\" AND \"salaries\" AND \"sports\"", ["sports", "wealth"]),
        ("methods_pl_recent", "title_and_abstract.search:\"power-law\" AND \"goodness-of-fit\"", ["methods"]),
        ("finance_tail_pl", "title_and_abstract.search:\"power law\" AND \"firm size\"", ["finance"]),
        ("language_zipf_pl", "title_and_abstract.search:\"Zipf's law\" AND \"language\"", ["language"]),
        ("physics_flood_pl", "title_and_abstract.search:\"power law\" AND \"earthquake\"", ["physics"]),
    ]
    added = 0
    for qid, flt, doms in oa_topics:
        u = (
            f"https://api.openalex.org/works?filter={urllib.parse.quote(flt)},has_doi:true,cited_by_count:>30"
            "&sort=cited_by_count:desc&per-page=12"
            "&select=id,display_name,authorships,publication_year,primary_location,doi,open_access,cited_by_count"
        )
        d = bb.http_get_json(u, timeout=14)
        for w in (d or {}).get("results") or []:
            rec = bb.extract_openalex_record(w)
            tn = re.sub(r"[^a-z0-9]", "", rec["title"].lower())
            if not rec["doi"] or rec["doi"] in seen_dois or tn in seen_titles:
                continue
            if not rec["title"] or not rec["authors"] or not rec["year"]:
                continue
            tl = rec["title"].lower()
            if not any(k in tl for k in ("power", "pareto", "zipf", "heavy", "fat-tail", "scale-free", "scaling", "superstar", "farm size", "city", "firm", "wealth", "inequality", "earthquake", "war", "trade", "sport", "tennis", "football", "salary", "tail")):
                continue
            seen_dois.add(rec["doi"])
            seen_titles.add(tn)
            key = bb.make_bib_key(rec, used_keys)
            if any(k in tl for k in ("review", "survey", "primer", "overview")):
                etype, stance = "review", "nuance"
            elif any(k in tl for k in ("rare", "critique", "against", "false", "myth", "problem", "revisit")):
                etype, stance = "critique", "critiques"
            elif any(k in tl for k in ("test", "estimat", "fitting", "goodness", "likelihood")):
                etype, stance = "method", "method"
            else:
                etype, stance = "empirical", "supports" if any(k in tl for k in ("power", "zipf", "pareto", "scale-free")) else "nuance"

            mech = (
                "superstar-convexity" if any(k in tl for k in ("superstar", "salar", "sport"))
                else "preferential-attachment" if any(k in tl for k in ("network", "citation", "preferential"))
                else "extreme-value-soc" if any(k in tl for k in ("earthquake", "flood", "war", "critical", "extreme"))
                else "multiplicative-kesten" if any(k in tl for k in ("wealth", "firm", "growth", "gibrat", "income"))
                else "statistical-test" if any(k in tl for k in ("test", "estimat", "goodness", "fitting"))
                else "descriptive"
            )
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
                "domains": doms,
                "entry_type": etype,
                "verdict_stance": stance,
                "mechanism_family": mech,
                "measured_quantity": "OpenAlex verified discovery",
                "reported_alpha": "see paper",
                "region_scope": "Global",
                "key_finding": f"API-verified high-citation paper ({rec['venue'] or 'journal'}, {rec['year']}, {rec['cited_by_count']:,} citations).",
                "linked_datasets": [],
                "curated": False,
            })
            added += 1
        time.sleep(0.18)

    entries.sort(key=lambda e: (-e["cited_by_count"], e.get("year") or 0))
    dropped = [x for x in payload.get("dropped_unverified_seeds", []) if x not in used_keys]
    new_payload = {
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
    bib_text = bb.to_bibtex(entries)
    for target in (DATA, WEB_DATA):
        (target / "bibliography.json").write_text(json.dumps(new_payload, ensure_ascii=False, indent=1) + "\n")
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
    print(f"=== Rescued: {rescued} | Expanded: {added} | Final total: {len(entries)} verified entries ({new_payload['with_doi_count']} DOIs, {new_payload['oa_count']} OA) ===")


if __name__ == "__main__":
    main()
