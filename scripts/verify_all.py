#!/usr/bin/env python3
"""Comprehensive verification suite for PowerLawAtlas deliverables."""
from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
WEB = ROOT / "web"


def check_finite(obj, path="root", errors=None):
    if errors is None:
        errors = []
    if isinstance(obj, float):
        if not math.isfinite(obj):
            errors.append(f"non-finite float at {path}: {obj}")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            check_finite(v, f"{path}.{k}", errors)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            check_finite(v, f"{path}[{i}]", errors)
    return errors


def main() -> None:
    errs: list[str] = []

    # 1. Datasets checks
    ds_path = DATA / "datasets.json"
    ds_web = WEB / "data" / "datasets.json"
    if not ds_path.exists() or not ds_web.exists():
        sys.exit("FAIL: datasets.json missing in data/ or web/data/")
    ds = json.loads(ds_path.read_text())
    datasets = ds["datasets"]
    total_slices = sum(1 + len(d.get("slices", {})) for d in datasets)
    print(f"Datasets: {len(datasets)} core series, {total_slices} total sliceable fits")
    if len(datasets) < 34:
        errs.append(f"Expected >= 34 core datasets, got {len(datasets)}")
    if total_slices < 70:
        errs.append(f"Expected >= 70 total slices, got {total_slices}")

    # Check domain coverage
    dom_counts = {}
    for d in datasets:
        dom_counts[d["domain"]] = dom_counts.get(d["domain"], 0) + 1
        if not d.get("sha256"):
            errs.append(f"Missing sha256 on {d['id']}")
        if d.get("n_total", 0) < 15:
            errs.append(f"Too few rows on {d['id']}: {d.get('n_total')}")
    print("Domain counts:", dict(sorted(dom_counts.items())))
    for req in ("wealth", "land", "countries", "sports", "physics", "science", "language", "culture"):
        if dom_counts.get(req, 0) < 1:
            errs.append(f"Missing required domain: {req}")

    # Negative controls MUST be rejected
    ds_map = {d["id"]: d for d in datasets}
    for nc in ("olympic_athlete_heights", "chess_blitz_top"):
        if nc in ds_map:
            v = ds_map[nc]["verdict"]
            print(f"Negative control {nc}: alpha={ds_map[nc]['alpha']}, verdict={v}")
            if v in ("strong-power-law", "plausible-contested"):
                errs.append(f"Negative control {nc} falsely passed as {v}")
        else:
            errs.append(f"Missing negative control {nc}")

    # No NaN/Infinity anywhere in datasets.json
    fin_errs = check_finite(ds)
    if fin_errs:
        errs.extend(fin_errs[:10])

    # 2. Bibliography checks
    bib_path = DATA / "bibliography.json"
    bib_web = WEB / "data" / "bibliography.json"
    if not bib_path.exists() or not bib_web.exists():
        sys.exit("FAIL: bibliography.json missing")
    bib = json.loads(bib_path.read_text())
    entries = bib["entries"]
    print(f"Bibliography: {len(entries)} entries ({bib['with_doi_count']} DOIs, {bib['oa_count']} OA, {bib['curated_count']} curated)")
    if len(entries) < 170:
        errs.append(f"Expected >= 170 verified bibliography entries, got {len(entries)}")
    seen_ids = set()
    for e in entries:
        if e["id"] in seen_ids:
            errs.append(f"Duplicate bib id: {e['id']}")
        seen_ids.add(e["id"])
        if not e.get("title") or not e.get("source_api"):
            errs.append(f"Unverified bib entry: {e.get('id')}")
        if e.get("doi") and not re.match(r"^10\.\d{4,9}/\S+$", e["doi"]):
            errs.append(f"Malformed DOI on {e['id']}: {e['doi']}")
    for ext in ("bib", "csv"):
        p = DATA / f"bibliography.{ext}"
        pw = WEB / "data" / f"bibliography.{ext}"
        if not p.exists() or not pw.exists() or p.stat().st_size < 1000:
            errs.append(f"Missing/small bibliography.{ext}")

    # 3. CSP & Zero-Inline-JS check on index.html
    html = (WEB / "index.html").read_text()
    inline_scripts = re.findall(r"<script(?![^>]*\bsrc=)[^>]*>", html, flags=re.I)
    if inline_scripts:
        errs.append(f"Inline <script> found in index.html: {inline_scripts}")
    if re.search(r"\son[a-z]+\s*=", html, flags=re.I):
        errs.append("Inline event handler on*= found in index.html")
    if re.search(r"https?://(cdn\.|unpkg\.|fonts\.googleapis|cdnjs)", html, flags=re.I):
        errs.append("External CDN link found in index.html")

    # 4. Privacy / copyright guard
    raw_ds_txt = ds_path.read_text()
    if re.search(r"[A-Z]{5}[0-9]{4}[A-Z]\b", raw_ds_txt):
        errs.append("Possible PAN-like string detected in datasets.json")
    for bad_key in ("lyrics", "subtitles", "full_text"):
        if f'"{bad_key}"' in raw_ds_txt:
            errs.append(f"Forbidden key {bad_key} detected in datasets.json")

    # 5. Vendored assets present
    for rel in ("vendor/d3.v7.min.js", "fonts/Newsreader.woff2", "fonts/JetBrainsMono.woff2", "fonts/inter.woff2", "data/debates.json"):
        if not (WEB / rel).exists():
            errs.append(f"Missing vendored/data asset: web/{rel}")

    if errs:
        print("FAIL:")
        for e in errs:
            print("  -", e)
        sys.exit(1)
    print("PASS: all PowerLawAtlas verification checks succeeded!")


if __name__ == "__main__":
    main()
