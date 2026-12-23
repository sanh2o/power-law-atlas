#!/usr/bin/env python3
"""Run all 4 reproducible experiments for the PowerLawAtlas journal study.

Writes:
  main/paper/results/study_results.json

Experiments:
  1. Cross-Domain Empirical Audit (all core series & slices in datasets.json)
  2. Monte Carlo Statistical-Power & n_tail Identifiability Map (Pareto vs Lognormal)
  3. Measurement Quantization (USGS 0.1-mag recovery), Micro-to-Binned Degradation
     (Virkar & Clauset 2014), and Top-k Censoring Ablations
  4. Bibliometric Claim-vs-Evidence Asymmetry (204 API-verified papers)

Deterministic seed: 20261222. CPU-light (<= 2 workers).
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import re
import sys
import time
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from scipy.optimize import minimize
from scipy.special import erfc

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW = ROOT / "data_raw"
PAPER = ROOT / "paper"
RESULTS_DIR = PAPER / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

sys.path.insert(0, str(ROOT / "engine"))
import powerlaw_stats as pls  # noqa: E402

SEED = 20261222
LOG_SQRT_2PI = 0.5 * math.log(2.0 * math.pi)
SQRT2 = math.sqrt(2.0)


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Vectorized exact MLE & Vuong LLR for Experiment 2 (verified vs pls)
# ---------------------------------------------------------------------------

def fast_vuong_pl_vs_ln(tail: np.ndarray, xmin: float = 1.0) -> dict[str, float]:
    """Exact continuous Pareto vs truncated Lognormal Vuong (1989) LLR on tail >= xmin."""
    n = tail.size
    logs = np.log(tail)
    log_xmin = math.log(xmin)
    log_ratio_sum = float(np.sum(logs - log_xmin))
    alpha = 1.0 + n / max(log_ratio_sum, 1e-12)
    c_pl = math.log(alpha - 1.0) - log_xmin
    ll_pl = c_pl - alpha * (logs - log_xmin)

    mu0 = float(np.mean(logs))
    sig0 = max(float(np.std(logs)), 0.15)
    sum_logs = float(np.sum(logs))

    def ln_nll(params: np.ndarray) -> float:
        mu, log_sig = float(params[0]), float(params[1])
        sig = math.exp(log_sig)
        if sig < 0.05 or sig > 25.0:
            return 1e30
        z_min = (log_xmin - mu) / sig
        sf = 0.5 * erfc(z_min / SQRT2)
        if sf <= 1e-300:
            return 1e30
        ss = float(np.sum((logs - mu) ** 2))
        return n * (math.log(sf) + math.log(sig) + LOG_SQRT_2PI) + sum_logs + 0.5 * ss / (sig * sig)

    opt = minimize(
        ln_nll,
        x0=np.array([mu0, math.log(sig0)]),
        method="Nelder-Mead",
        options={"xatol": 1e-4, "fatol": 1e-4, "maxiter": 200},
    )
    mu_h, sig_h = float(opt.x[0]), math.exp(float(opt.x[1]))
    sig_h = min(max(sig_h, 0.05), 25.0)
    z_min = (log_xmin - mu_h) / sig_h
    sf = max(0.5 * erfc(z_min / SQRT2), 1e-300)
    c_ln = -math.log(sf) - math.log(sig_h) - LOG_SQRT_2PI
    ll_ln = c_ln - logs - 0.5 * ((logs - mu_h) / sig_h) ** 2

    diffs = ll_pl - ll_ln
    r_tot = float(np.sum(diffs))
    var_d = float(np.var(diffs, ddof=1)) if n > 2 else 0.0
    if var_d <= 1e-18:
        return {"alpha": alpha, "r_norm": 0.0, "p": 1.0}
    r_norm = r_tot / (math.sqrt(n) * math.sqrt(var_d))
    p = float(erfc(abs(r_norm) / SQRT2))
    return {"alpha": alpha, "r_norm": r_norm, "p": p}


def sample_trunc_lognormal(rng: np.random.Generator, n: int, sigma: float, xmin: float = 1.0, mu: float = 0.0) -> np.ndarray:
    """Exact draw from Lognormal(mu, sigma) conditioned on X >= xmin."""
    out = np.empty(n, dtype=np.float64)
    filled = 0
    while filled < n:
        need = n - filled
        batch = max(need * 3, 64)
        cand = np.exp(rng.normal(mu, sigma, size=batch))
        keep = cand[cand >= xmin]
        take = min(keep.size, need)
        if take > 0:
            out[filled:filled + take] = keep[:take]
            filled += take
    return out


# ---------------------------------------------------------------------------
# Experiment 1: Cross-Domain Empirical Audit
# ---------------------------------------------------------------------------

def run_exp1(datasets: list[dict]) -> dict:
    verdict_order = [
        "strong-power-law",
        "plausible-contested",
        "truncated-power-law",
        "lognormal-preferred",
        "rejected-non-power-law",
    ]
    by_verdict = Counter(d["verdict"] for d in datasets)
    by_regime = Counter(d["moment_regime"] for d in datasets)
    by_domain = defaultdict(lambda: Counter())
    domain_alphas = defaultdict(list)
    domain_ntails = defaultdict(list)

    rows = []
    neg_controls = []
    for d in datasets:
        dom = d["domain"]
        by_domain[dom][d["verdict"]] += 1
        by_domain[dom]["_total"] += 1
        domain_alphas[dom].append(d["alpha"])
        domain_ntails[dom].append(d["n_tail"])
        rec = {
            "id": d["id"],
            "title": d["title"],
            "domain": dom,
            "subdomain": d["subdomain"],
            "unit": d["unit"],
            "discrete": bool("discrete" in d.get("subdomain", "").lower() or d["unit"] in ("citations", "medals", "occurrences", "songs", "films", "audience votes", "participants", "trucks", "crashes/cell", "events", "judicial citations")),
            "n_total": d["n_total"],
            "n_tail": d["n_tail"],
            "tail_fraction": d["tail_fraction"],
            "xmin": d["xmin"],
            "alpha": d["alpha"],
            "alpha_se": d["alpha_se"],
            "ks_d": d["ks_d"],
            "ks_p": d["ks_p"],
            "verdict": d["verdict"],
            "moment_regime": d["moment_regime"],
            "gini": d["gini"],
            "n_slices": len(d.get("slices", {})),
            "vuong_ln_r": d["vuong"]["lognormal"]["R_norm"],
            "vuong_ln_p": d["vuong"]["lognormal"]["p"],
            "vuong_ln_pref": d["vuong"]["lognormal"]["preferred"],
            "vuong_exp_r": d["vuong"]["exponential"]["R_norm"],
            "vuong_exp_p": d["vuong"]["exponential"]["p"],
            "tpl_p": d["vuong"]["truncated_pl"]["p"],
            "tpl_pref": d["vuong"]["truncated_pl"]["preferred"],
            "is_negative_control": d["id"] in ("olympic_athlete_heights", "chess_blitz_top"),
        }
        rows.append(rec)
        if rec["is_negative_control"]:
            neg_controls.append(rec)

    # Non-negative-control summary
    real_rows = [r for r in rows if not r["is_negative_control"]]
    real_by_verdict = Counter(r["verdict"] for r in real_rows)
    domain_summary = []
    for dom in sorted(by_domain.keys()):
        vc = by_domain[dom]
        tot = vc["_total"]
        al = sorted(domain_alphas[dom])
        nt = sorted(domain_ntails[dom])
        domain_summary.append({
            "domain": dom,
            "total": tot,
            "strong_pl": vc["strong-power-law"],
            "plausible_contested": vc["plausible-contested"],
            "truncated_pl": vc["truncated-power-law"],
            "lognormal_preferred": vc["lognormal-preferred"],
            "rejected": vc["rejected-non-power-law"],
            "strong_pct": round(100.0 * vc["strong-power-law"] / tot, 1),
            "contested_pct": round(100.0 * vc["plausible-contested"] / tot, 1),
            "median_alpha": round(float(np.median(al)), 2),
            "median_n_tail": int(round(float(np.median(nt)))),
        })

    total_slices = sum(1 + len(d.get("slices", {})) for d in datasets)
    return {
        "n_core_series": len(datasets),
        "n_substantive_series": len(real_rows),
        "n_negative_controls": len(neg_controls),
        "neg_controls_rejected": sum(1 for r in neg_controls if r["verdict"] == "rejected-non-power-law"),
        "total_sliceable_fits": total_slices,
        "verdict_order": verdict_order,
        "verdict_counts_all": {v: by_verdict[v] for v in verdict_order},
        "verdict_counts_substantive": {v: real_by_verdict[v] for v in verdict_order},
        "moment_regime_counts": dict(by_regime),
        "median_n_tail_all": int(round(float(np.median([r["n_tail"] for r in rows])))),
        "median_n_tail_contested": int(round(float(np.median([r["n_tail"] for r in rows if r["verdict"] == "plausible-contested"])))) if any(r["verdict"] == "plausible-contested" for r in rows) else None,
        "median_n_tail_strong": int(round(float(np.median([r["n_tail"] for r in rows if r["verdict"] == "strong-power-law"])))) if any(r["verdict"] == "strong-power-law" for r in rows) else None,
        "frac_ntail_lt_100": round(sum(1 for r in real_rows if r["n_tail"] < 100) / len(real_rows), 4),
        "frac_ntail_lt_200": round(sum(1 for r in real_rows if r["n_tail"] < 200) / len(real_rows), 4),
        "domain_summary": domain_summary,
        "series_rows": rows,
        "negative_controls": neg_controls,
    }


# ---------------------------------------------------------------------------
# Experiment 2: Monte Carlo Power & n_tail Identifiability Map
# ---------------------------------------------------------------------------

def run_exp2(exp1_rows: list[dict]) -> dict:
    rng = np.random.default_rng(SEED)
    n_grid = [30, 50, 100, 200, 500, 1000, 2500]
    alphas = [1.8, 2.2, 2.6, 3.2]
    sigmas = [1.0, 1.5, 2.0]
    reps = 120

    # Cross-check fast_vuong_pl_vs_ln vs pls.compare_distributions on one synthetic Pareto sample
    test_sample = (1.0 - rng.random(250)) ** (-1.0 / (2.2 - 1.0))
    fast_res = fast_vuong_pl_vs_ln(test_sample, xmin=1.0)
    pls_ll_pl = pls._pl_log_liks(sorted(test_sample.tolist()), 1.0, fast_res["alpha"], False)
    pls_ll_ln, _ = pls._lognormal_log_liks(sorted(test_sample.tolist()), 1.0, False)
    pls_v = pls._vuong_result(pls_ll_pl, pls_ll_ln, {})
    parity_delta = abs(fast_res["r_norm"] - pls_v["R_norm"])

    pareto_cells = []
    for a in alphas:
        inv_exp = -1.0 / (a - 1.0)
        for n in n_grid:
            pow_10 = 0
            pow_05 = 0
            wrong_dir_10 = 0
            a_hats = []
            for _ in range(reps):
                u = np.clip(rng.random(n), 1e-12, 1.0 - 1e-12)
                x = (1.0 - u) ** inv_exp
                res = fast_vuong_pl_vs_ln(x, xmin=1.0)
                a_hats.append(res["alpha"])
                if res["p"] < 0.10:
                    if res["r_norm"] > 0:
                        pow_10 += 1
                    else:
                        wrong_dir_10 += 1
                if res["p"] < 0.05 and res["r_norm"] > 0:
                    pow_05 += 1
            arr_a = np.array(a_hats)
            pareto_cells.append({
                "dgp": "pareto",
                "param": a,
                "n_tail": n,
                "reps": reps,
                "power_p10": round(pow_10 / reps, 4),
                "power_p05": round(pow_05 / reps, 4),
                "wrong_dir_p10": round(wrong_dir_10 / reps, 4),
                "alpha_bias": round(float(np.mean(arr_a - a)), 4),
                "alpha_rmse": round(float(np.sqrt(np.mean((arr_a - a) ** 2))), 4),
            })

    lognormal_cells = []
    for sig in sigmas:
        for n in n_grid:
            pow_10 = 0
            pow_05 = 0
            wrong_dir_10 = 0
            for _ in range(reps):
                x = sample_trunc_lognormal(rng, n, sigma=sig, xmin=1.0, mu=0.0)
                res = fast_vuong_pl_vs_ln(x, xmin=1.0)
                if res["p"] < 0.10:
                    if res["r_norm"] < 0:
                        pow_10 += 1
                    else:
                        wrong_dir_10 += 1
                if res["p"] < 0.05 and res["r_norm"] < 0:
                    pow_05 += 1
            lognormal_cells.append({
                "dgp": "lognormal",
                "param": sig,
                "n_tail": n,
                "reps": reps,
                "power_p10": round(pow_10 / reps, 4),
                "power_p05": round(pow_05 / reps, 4),
                "wrong_dir_p10": round(wrong_dir_10 / reps, 4),
            })

    # Project empirical datasets onto Pareto power curve (interpolated at nearest alpha & log n_tail)
    # Using alpha=2.2 (representative heavy tail) for global threshold markers
    def interp_power(cells: list[dict], target_param: float, n_val: int) -> float:
        sub = sorted([c for c in cells if abs(c["param"] - target_param) < 1e-6], key=lambda c: c["n_tail"])
        xs = np.log([c["n_tail"] for c in sub])
        ys = np.array([c["power_p10"] for c in sub])
        lx = math.log(max(min(n_val, sub[-1]["n_tail"]), sub[0]["n_tail"]))
        return float(np.interp(lx, xs, ys))

    def n_for_power(cells: list[dict], target_param: float, target_p: float) -> int | None:
        sub = sorted([c for c in cells if abs(c["param"] - target_param) < 1e-6], key=lambda c: c["n_tail"])
        for i in range(len(sub) - 1):
            p0, p1 = sub[i]["power_p10"], sub[i + 1]["power_p10"]
            if p0 <= target_p <= p1 and p1 > p0:
                t = (target_p - p0) / (p1 - p0)
                return int(round(math.exp(math.log(sub[i]["n_tail"]) + t * (math.log(sub[i + 1]["n_tail"]) - math.log(sub[i]["n_tail"])))))
        return sub[0]["n_tail"] if sub[0]["power_p10"] >= target_p else None

    contested = [r for r in exp1_rows if r["verdict"] == "plausible-contested"]
    substantive = [r for r in exp1_rows if not r["is_negative_control"]]
    contested_lt_50 = 0
    contested_lt_80 = 0
    all_lt_50 = 0
    all_lt_80 = 0
    for r in substantive:
        nearest_a = min(alphas, key=lambda a: abs(a - r["alpha"]))
        est_pow = interp_power(pareto_cells, nearest_a, r["n_tail"])
        if est_pow < 0.50:
            all_lt_50 += 1
        if est_pow < 0.80:
            all_lt_80 += 1
        if r["verdict"] == "plausible-contested":
            if est_pow < 0.50:
                contested_lt_50 += 1
            if est_pow < 0.80:
                contested_lt_80 += 1

    # Also compute mean Pareto power across alphas at each n_tail
    mean_pareto_by_n = []
    for n in n_grid:
        ps = [c["power_p10"] for c in pareto_cells if c["n_tail"] == n]
        rmses = [c["alpha_rmse"] for c in pareto_cells if c["n_tail"] == n]
        mean_pareto_by_n.append({
            "n_tail": n,
            "mean_power_p10": round(float(np.mean(ps)), 4),
            "min_power_p10": round(float(np.min(ps)), 4),
            "max_power_p10": round(float(np.max(ps)), 4),
            "mean_alpha_rmse": round(float(np.mean(rmses)), 4),
        })

    return {
        "n_grid": n_grid,
        "alphas": alphas,
        "sigmas": sigmas,
        "reps_per_cell": reps,
        "engine_parity_delta_r_norm": round(parity_delta, 5),
        "pareto_cells": pareto_cells,
        "lognormal_cells": lognormal_cells,
        "mean_pareto_by_n": mean_pareto_by_n,
        "n_for_80pct_power_pareto": {str(a): n_for_power(pareto_cells, a, 0.80) for a in alphas},
        "n_for_50pct_power_pareto": {str(a): n_for_power(pareto_cells, a, 0.50) for a in alphas},
        "n_for_80pct_power_lognormal": {str(s): n_for_power(lognormal_cells, s, 0.80) for s in sigmas},
        "empirical_projection": {
            "n_substantive": len(substantive),
            "n_substantive_power_lt_50": all_lt_50,
            "pct_substantive_power_lt_50": round(100.0 * all_lt_50 / len(substantive), 1),
            "n_substantive_power_lt_80": all_lt_80,
            "pct_substantive_power_lt_80": round(100.0 * all_lt_80 / len(substantive), 1),
            "n_contested": len(contested),
            "n_contested_power_lt_50": contested_lt_50,
            "pct_contested_power_lt_50": round(100.0 * contested_lt_50 / max(1, len(contested)), 1),
            "n_contested_power_lt_80": contested_lt_80,
            "pct_contested_power_lt_80": round(100.0 * contested_lt_80 / max(1, len(contested)), 1),
        },
    }


# ---------------------------------------------------------------------------
# Experiment 3: Quantization Recovery, Binning Degradation & Top-k Censoring
# ---------------------------------------------------------------------------

def load_raw_series_for_ablation() -> dict[str, tuple[list[float], bool]]:
    """Load clean positive micro values directly from cached local sources."""
    out: dict[str, tuple[list[float], bool]] = {}

    # us_cities_pop
    uc = json.loads((RAW / "us_cities_top1000.json").read_text())
    out["us_cities_pop"] = ([float(r["population"]) for r in uc if float(r.get("population", 0)) > 0], False)

    # fremtpl2_claim_severity
    import pyarrow.parquet as pq
    sev_p = Path("~/margadata/reality/insurance/eu_fremtpl2_sev.parquet")
    sv = pq.read_table(sev_p, columns=["claim_amount_eur"]).to_pandas()["claim_amount_eur"]
    out["fremtpl2_claim_severity"] = ([float(v) for v in sv if v > 0], False)

    # gfb_flood_peaks
    gfb_p = Path("../GlobalFloodBench/main/state/g12/dashboard/peaks.csv")
    if gfb_p.exists():
        import csv
        gvals = []
        with gfb_p.open(encoding="utf-8", errors="ignore") as f:
            for r in csv.DictReader(f):
                try:
                    v = float(r.get("observedPeak") or 0)
                    if math.isfinite(v) and v > 0:
                        gvals.append(v)
                except ValueError:
                    pass
        if len(gvals) >= 100:
            out["gfb_flood_peaks"] = (gvals[:5000], False)

    # nasa_fireballs
    fb = json.loads((RAW / "nasa_fireballs.json").read_text())
    idx_e = fb["fields"].index("impact-e")
    out["nasa_fireballs"] = ([float(row[idx_e]) for row in fb["data"] if row[idx_e] is not None and float(row[idx_e]) > 0], False)

    # ctgov_completed_enrollment
    ctp = Path("../TrialWatch/main/data_raw/ctgov_completed.jsonl")
    enr = []
    with ctp.open(encoding="utf-8") as f:
        for line in f:
            rec = json.loads(line)
            c = rec.get("protocolSection", {}).get("designModule", {}).get("enrollmentInfo", {}).get("count")
            if isinstance(c, (int, float)) and c > 0:
                enr.append(float(c))
    out["ctgov_completed_enrollment"] = (enr, True)

    # camels_ind_catchment_area
    import csv, zipfile
    cz = Path("../GlobalFloodBench/main/state/g6/india.zip")
    with zipfile.ZipFile(cz) as z:
        with z.open("attributes_csv/camels_ind_topo.csv") as f:
            areas = [float(r["cwc_area"]) for r in csv.DictReader(line.decode("utf-8", "replace") for line in f) if float(r.get("cwc_area") or 0) > 0]
    out["camels_ind_catchment_area"] = (areas, False)

    # moby_dick_words
    txt = (RAW / "moby_dick.txt").read_text(encoding="utf-8", errors="ignore").lower()
    wc = Counter(re.findall(r"[a-z]+", txt))
    out["moby_dick_words"] = ([float(c) for _, c in wc.most_common(4500)], True)

    # ica_movie_votes
    import sqlite3
    ica_cat = Path("../IndianCinemaArchive/data/catalog.db")
    con = sqlite3.connect(f"file:{ica_cat}?mode=ro", uri=True)
    v_rows = con.execute("SELECT vote_count FROM movies WHERE vote_count > 10 ORDER BY vote_count DESC LIMIT 2500").fetchall()
    con.close()
    out["ica_movie_votes"] = ([float(r[0]) for r in v_rows], True)

    return out


def make_log_bins(vals: list[float], n_bins: int) -> tuple[list[float], list[float]]:
    lo = min(vals)
    hi = max(vals)
    # n_bins log-spaced boundaries ending with an open-top bracket [b_{M-1}, inf)
    # matching official census tables and ensuring exact Pareto normalization sum(p_j)=1.
    finite_edges = np.geomspace(lo * 0.9999, hi * 0.95, n_bins).tolist()
    edges = finite_edges + [float("inf")]
    counts, _ = np.histogram(vals, bins=edges)
    return edges, counts.astype(float).tolist()


def run_exp3(datasets_map: dict[str, dict]) -> dict:
    # 3a: USGS Earthquake 0.1-magnitude quantization recovery
    eq = json.loads((RAW / "usgs_earthquakes_2022_2026.json").read_text())["features"]
    mags = [round(float(f["properties"]["mag"]), 1) for f in eq if f.get("properties", {}).get("mag") is not None and f["properties"]["mag"] >= 4.5]
    n_eq_full = len(mags)
    n_eq_uniq = len(set(mags))
    mag_counts = Counter(mags)
    min_m = min(mag_counts)
    max_m = max(mag_counts)
    # Build exact 0.1-magnitude energy bin edges: [M - 0.05, M + 0.05] -> E = 10^(1.5M + 4.8)
    m_steps = [round(min_m + 0.1 * i, 1) for i in range(int(round((max_m - min_m) * 10)) + 1)]
    edges_eq = [10.0 ** (1.5 * (m - 0.05) + 4.8) for m in m_steps] + [10.0 ** (1.5 * (m_steps[-1] + 0.05) + 4.8)]
    counts_eq = [float(mag_counts.get(m, 0)) for m in m_steps]
    # Also test M >= 4.5 open top-bin collapsed at >= 7.0
    eq_binned = pls.analyze_binned_table(edges_eq, counts_eq, min_bins_tail=5, n_boot=250, seed=SEED)
    # Exact Gutenberg-Richter b-value: alpha_energy = 1 + (2/3) * b
    b_val = 1.5 * (eq_binned["alpha"] - 1.0)
    b_se = 1.5 * eq_binned["alpha_se"]
    eq_cont = datasets_map["usgs_earthquake_energy"]
    # Tie fraction in top 4000 continuous energies
    e_top4k = sorted([10.0 ** (1.5 * m + 4.8) for m in mags[:4000]])
    tie_rate_pct = round(100.0 * (1.0 - len(set(e_top4k)) / len(e_top4k)), 2)

    # Also test clean core bins (M=4.5..7.4) with open top bracket >=7.4
    core_steps = [round(4.5 + 0.1 * i, 1) for i in range(29)]  # 4.5..7.3
    core_edges = [10.0 ** (1.5 * (m - 0.05) + 4.8) for m in core_steps] + [10.0 ** (1.5 * 7.35 + 4.8), float("inf")]
    core_counts = [float(mag_counts.get(m, 0)) for m in core_steps] + [float(sum(c for m, c in mag_counts.items() if m >= 7.4))]
    eq_binned_open = pls.analyze_binned_table(core_edges, core_counts, min_bins_tail=5, n_boot=250, seed=SEED)

    # Also compare directly on Gutenberg-Richter magnitude (shifted exponential) MLE: b = log10(e) / (mean(M) - (Mmin - 0.05))
    m_mean = float(np.mean(mags))
    gr_b_direct = math.log10(math.e) / (m_mean - 4.45)
    gr_alpha_implied = 1.0 + (2.0 / 3.0) * gr_b_direct

    usgs_recovery = {
        "n_quakes_catalog": n_eq_full,
        "n_unique_magnitudes": n_eq_uniq,
        "continuous_tie_rate_pct": tie_rate_pct,
        "continuous_fit": {
            "n_total": eq_cont["n_total"],
            "n_tail": eq_cont["n_tail"],
            "xmin": eq_cont["xmin"],
            "alpha": eq_cont["alpha"],
            "alpha_se": eq_cont["alpha_se"],
            "ks_d": eq_cont["ks_d"],
            "ks_p": eq_cont["ks_p"],
            "verdict": eq_cont["verdict"],
        },
        "binned_fit_exact": {
            "n_total": eq_binned["n_total"],
            "n_tail": eq_binned["n_tail"],
            "n_bins": len(counts_eq),
            "xmin": eq_binned["xmin"],
            "xmin_mag": round((math.log10(eq_binned["xmin"]) - 4.8) / 1.5 + 0.05, 2),
            "alpha": eq_binned["alpha"],
            "alpha_se": eq_binned["alpha_se"],
            "b_value": round(b_val, 3),
            "b_se": round(b_se, 3),
            "ks_d": eq_binned["ks_d"],
            "ks_p": eq_binned["ks_p"],
            "vuong_ln_r": eq_binned["vuong"]["lognormal"]["R_norm"],
            "vuong_ln_p": eq_binned["vuong"]["lognormal"]["p"],
            "vuong_ln_pref": eq_binned["vuong"]["lognormal"]["preferred"],
            "verdict": eq_binned["verdict"],
        },
        "binned_fit_open_top": {
            "xmin_mag": round((math.log10(eq_binned_open["xmin"]) - 4.8) / 1.5 + 0.05, 2),
            "alpha": eq_binned_open["alpha"],
            "alpha_se": eq_binned_open["alpha_se"],
            "b_value": round(1.5 * (eq_binned_open["alpha"] - 1.0), 3),
            "ks_d": eq_binned_open["ks_d"],
            "ks_p": eq_binned_open["ks_p"],
            "verdict": eq_binned_open["verdict"],
        },
        "gr_aki_direct_b": round(gr_b_direct, 3),
        "gr_aki_implied_alpha": round(gr_alpha_implied, 3),
    }

    # 3b: Micro-to-Binned degradation across 6 large series
    raw_series = load_raw_series_for_ablation()
    bin_targets = [
        "us_cities_pop",
        "fremtpl2_claim_severity",
        "gfb_flood_peaks",
        "nasa_fireballs",
        "ctgov_completed_enrollment",
        "camels_ind_catchment_area",
    ]
    bin_counts_grid = [5, 8, 12, 20]
    binning_rows = []
    for ds_id in bin_targets:
        if ds_id not in raw_series or ds_id not in datasets_map:
            continue
        vals, _ = raw_series[ds_id]
        micro = datasets_map[ds_id]
        for m in bin_counts_grid:
            edges, counts = make_log_bins(vals, m)
            min_bt = max(3, min(4, m - 1))
            bres = pls.analyze_binned_table(edges, counts, min_bins_tail=min_bt, n_boot=160, seed=SEED)
            binning_rows.append({
                "id": ds_id,
                "n_bins": m,
                "micro_alpha": micro["alpha"],
                "micro_se": micro["alpha_se"],
                "micro_verdict": micro["verdict"],
                "binned_alpha": bres["alpha"],
                "binned_se": bres["alpha_se"],
                "delta_alpha": round(bres["alpha"] - micro["alpha"], 4),
                "abs_delta_alpha": round(abs(bres["alpha"] - micro["alpha"]), 4),
                "se_ratio": round(bres["alpha_se"] / max(micro["alpha_se"], 1e-6), 3),
                "binned_ks_p": bres["ks_p"],
                "binned_verdict": bres["verdict"],
                "verdict_match": bres["verdict"] == micro["verdict"],
            })

    # 3c: Top-k censoring sensitivity across 5 full-tail datasets
    topk_targets = [
        "us_cities_pop",
        "moby_dick_words",
        "fremtpl2_claim_severity",
        "ica_movie_votes",
        "gfb_flood_peaks",
    ]
    k_grid = [30, 50, 100, 200, 500]
    topk_rows = []
    for ds_id in topk_targets:
        if ds_id not in raw_series or ds_id not in datasets_map:
            continue
        vals, is_disc = raw_series[ds_id]
        vals_desc = sorted(vals, reverse=True)
        full = datasets_map[ds_id]
        for k in k_grid:
            if k >= len(vals_desc):
                continue
            sub = vals_desc[:k]
            res = pls.analyze_series(
                sub, discrete=is_disc, min_tail=min(20, max(12, k // 3)), n_boot=140, seed=SEED, max_workers=1
            )
            topk_rows.append({
                "id": ds_id,
                "k": k,
                "full_n": full["n_total"],
                "full_alpha": full["alpha"],
                "full_verdict": full["verdict"],
                "k_alpha": res["alpha"],
                "k_se": res["alpha_se"],
                "k_ntail": res["n_tail"],
                "k_ks_p": res["ks_p"],
                "k_verdict": res["verdict"],
                "alpha_ratio": round(res["alpha"] / max(full["alpha"], 1e-6), 3),
                "delta_alpha": round(res["alpha"] - full["alpha"], 4),
                "verdict_match": res["verdict"] == full["verdict"],
            })
        # Append "all" anchor row
        topk_rows.append({
            "id": ds_id,
            "k": full["n_total"],
            "full_n": full["n_total"],
            "full_alpha": full["alpha"],
            "full_verdict": full["verdict"],
            "k_alpha": full["alpha"],
            "k_se": full["alpha_se"],
            "k_ntail": full["n_tail"],
            "k_ks_p": full["ks_p"],
            "k_verdict": full["verdict"],
            "alpha_ratio": 1.0,
            "delta_alpha": 0.0,
            "verdict_match": True,
        })

    # Summary stats for binning & top-k
    bin_summary_by_m = []
    for m in bin_counts_grid:
        sub = [r for r in binning_rows if r["n_bins"] == m]
        bin_summary_by_m.append({
            "n_bins": m,
            "median_abs_delta": round(float(np.median([r["abs_delta_alpha"] for r in sub])), 3),
            "median_se_ratio": round(float(np.median([r["se_ratio"] for r in sub])), 2),
            "verdict_concordance_pct": round(100.0 * sum(1 for r in sub if r["verdict_match"]) / len(sub), 1),
        })

    topk_summary_by_k = []
    for k in k_grid:
        sub = [r for r in topk_rows if r["k"] == k and r["k"] < r["full_n"]]
        if not sub:
            continue
        topk_summary_by_k.append({
            "k": k,
            "n_series": len(sub),
            "median_alpha_ratio": round(float(np.median([r["alpha_ratio"] for r in sub])), 3),
            "median_abs_delta": round(float(np.median([abs(r["delta_alpha"]) for r in sub])), 3),
            "verdict_concordance_pct": round(100.0 * sum(1 for r in sub if r["verdict_match"]) / len(sub), 1),
            "n_strong_at_k": sum(1 for r in sub if r["k_verdict"] == "strong-power-law"),
        })

    return {
        "usgs_quantization_recovery": usgs_recovery,
        "binning_rows": binning_rows,
        "bin_summary_by_m": bin_summary_by_m,
        "topk_rows": topk_rows,
        "topk_summary_by_k": topk_summary_by_k,
    }


# ---------------------------------------------------------------------------
# Experiment 4: Bibliometric Claim-vs-Evidence Asymmetry
# ---------------------------------------------------------------------------

def run_exp4(bib: dict, exp1: dict) -> dict:
    entries = bib["entries"]
    stance_order = ["foundational", "supports", "method", "nuance", "critiques"]
    eras = [
        ("<2000", 0, 1999),
        ("2000–2008", 2000, 2008),
        ("2009–2018", 2009, 2018),
        ("2019–2026", 2019, 2026),
    ]

    by_stance = []
    total_cites_all = sum(e.get("cited_by_count") or 0 for e in entries)
    for st in stance_order:
        sub = [e for e in entries if e.get("verdict_stance") == st]
        cites = sorted(e.get("cited_by_count") or 0 for e in sub)
        tot_c = sum(cites)
        by_stance.append({
            "stance": st,
            "n_papers": len(sub),
            "pct_papers": round(100.0 * len(sub) / len(entries), 1),
            "total_citations": tot_c,
            "pct_citations": round(100.0 * tot_c / max(1, total_cites_all), 1),
            "median_citations": round(float(np.median(cites)), 1) if cites else 0.0,
            "iqr_citations": [
                round(float(np.percentile(cites, 25)), 1) if cites else 0.0,
                round(float(np.percentile(cites, 75)), 1) if cites else 0.0,
            ],
            "oa_count": sum(1 for e in sub if e.get("is_oa")),
        })

    era_matrix = []
    for label, y0, y1 in eras:
        sub = [e for e in entries if y0 <= int(e.get("year") or 0) <= y1]
        sc = Counter(e.get("verdict_stance") for e in sub)
        ct = defaultdict(int)
        for e in sub:
            ct[e.get("verdict_stance")] += (e.get("cited_by_count") or 0)
        tot_era = len(sub)
        pro = sc["foundational"] + sc["supports"]
        skept = sc["nuance"] + sc["critiques"]
        era_matrix.append({
            "era": label,
            "n_papers": tot_era,
            "counts": {st: sc[st] for st in stance_order},
            "citations": {st: ct[st] for st in stance_order},
            "pro_share_pct": round(100.0 * pro / max(1, tot_era), 1),
            "skeptical_share_pct": round(100.0 * skept / max(1, tot_era), 1),
        })

    # Domain-level comparison: literature pro-PL share vs empirical strong-PL rate
    dom_emp = {d["domain"]: d for d in exp1["domain_summary"]}
    domain_gap = []
    for dom in sorted(dom_emp.keys()):
        lit_sub = [e for e in entries if dom in (e.get("domains") or [])]
        n_lit = len(lit_sub)
        pro_lit = sum(1 for e in lit_sub if e.get("verdict_stance") in ("foundational", "supports"))
        sk_lit = sum(1 for e in lit_sub if e.get("verdict_stance") in ("nuance", "critiques"))
        c_tot = sum(e.get("cited_by_count") or 0 for e in lit_sub)
        c_pro = sum(e.get("cited_by_count") or 0 for e in lit_sub if e.get("verdict_stance") in ("foundational", "supports"))
        de = dom_emp[dom]
        domain_gap.append({
            "domain": dom,
            "n_lit": n_lit,
            "pro_lit_pct": round(100.0 * pro_lit / max(1, n_lit), 1),
            "skept_lit_pct": round(100.0 * sk_lit / max(1, n_lit), 1),
            "pro_cite_pct": round(100.0 * c_pro / max(1, c_tot), 1),
            "n_emp": de["total"],
            "emp_strong_pct": de["strong_pct"],
            "emp_contested_pct": de["contested_pct"],
            "gap_pro_minus_strong_pp": round((100.0 * pro_lit / max(1, n_lit)) - de["strong_pct"], 1),
        })

    pro_entries = [e for e in entries if e.get("verdict_stance") in ("foundational", "supports")]
    sk_entries = [e for e in entries if e.get("verdict_stance") in ("nuance", "critiques")]
    pro_cites = sum(e.get("cited_by_count") or 0 for e in pro_entries)
    sk_cites = sum(e.get("cited_by_count") or 0 for e in sk_entries)

    return {
        "total_papers": len(entries),
        "with_doi": bib["with_doi_count"],
        "oa_count": bib["oa_count"],
        "total_citations": total_cites_all,
        "pro_vs_skeptical_cite_ratio": round(pro_cites / max(1, sk_cites), 2),
        "pro_vs_skeptical_paper_ratio": round(len(pro_entries) / max(1, len(sk_entries)), 2),
        "stance_order": stance_order,
        "by_stance": by_stance,
        "era_matrix": era_matrix,
        "domain_gap": domain_gap,
        "dropped_unverified_seed_count": len(bib.get("dropped_unverified_seeds", [])),
    }


def main() -> None:
    t0 = time.time()
    print("=== Running PowerLawAtlas Study Experiments (seed=20261222) ===")
    ds_path = DATA / "datasets.json"
    bib_path = DATA / "bibliography.json"
    ds_payload = json.loads(ds_path.read_text())
    bib_payload = json.loads(bib_path.read_text())
    datasets = ds_payload["datasets"]
    datasets_map = {d["id"]: d for d in datasets}

    print("  [1/4] Cross-domain empirical audit...")
    exp1 = run_exp1(datasets)
    print(f"        {exp1['n_core_series']} core series ({exp1['total_sliceable_fits']} fits) | verdicts: {exp1['verdict_counts_all']}")

    print("  [2/4] Monte Carlo power & n_tail identifiability map...")
    exp2 = run_exp2(exp1["series_rows"])
    print(f"        parity delta={exp2['engine_parity_delta_r_norm']} | contested <80% power: {exp2['empirical_projection']['n_contested_power_lt_80']}/{exp2['empirical_projection']['n_contested']} ({exp2['empirical_projection']['pct_contested_power_lt_80']}%)")

    print("  [3/4] Quantization recovery, binning degradation & top-k censoring...")
    exp3 = run_exp3(datasets_map)
    uq = exp3["usgs_quantization_recovery"]
    print(f"        USGS cont p={uq['continuous_fit']['ks_p']} -> binned(exact) alpha={uq['binned_fit_exact']['alpha']} b={uq['binned_fit_exact']['b_value']} p={uq['binned_fit_exact']['ks_p']} [{uq['binned_fit_exact']['verdict']}]")
    print(f"        Binning summary: {exp3['bin_summary_by_m']}")
    print(f"        Top-k summary: {exp3['topk_summary_by_k']}")

    print("  [4/4] Bibliometric claim-vs-evidence asymmetry...")
    exp4 = run_exp4(bib_payload, exp1)
    print(f"        {exp4['total_papers']} papers, {exp4['total_citations']} citations, pro/skept cite ratio={exp4['pro_vs_skeptical_cite_ratio']}x")

    out = {
        "generated_at_utc": datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z"),
        "seed": SEED,
        "runtime_sec": round(time.time() - t0, 2),
        "inputs_manifest": {
            "datasets_json_sha256": sha256_file(ds_path),
            "bibliography_json_sha256": sha256_file(bib_path),
            "datasets_generated_at": ds_payload.get("generated_at"),
            "bibliography_generated_at": bib_payload.get("generated_at"),
        },
        "exp1_empirical_audit": exp1,
        "exp2_mc_power": exp2,
        "exp3_ablations": exp3,
        "exp4_bibliometrics": exp4,
    }
    out_path = RESULTS_DIR / "study_results.json"
    out_path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(f"=== Saved {out_path} in {out['runtime_sec']}s ===")


if __name__ == "__main__":
    main()
