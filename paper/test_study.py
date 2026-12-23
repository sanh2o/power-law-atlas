#!/usr/bin/env python3
"""Automated verification tests for the PowerLawAtlas study deliverables."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
PAPER = ROOT / "paper"
RESULTS = PAPER / "results" / "study_results.json"


def _assert_finite(obj, path="root"):
    if isinstance(obj, float):
        assert math.isfinite(obj), f"Non-finite float at {path}: {obj}"
    elif isinstance(obj, dict):
        for k, v in obj.items():
            _assert_finite(v, f"{path}.{k}")
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            _assert_finite(v, f"{path}[{i}]")


def test_study_results_schema_and_finite():
    assert RESULTS.exists(), "study_results.json missing"
    res = json.loads(RESULTS.read_text())
    _assert_finite(res)
    for k in ("inputs_manifest", "exp1_empirical_audit", "exp2_mc_power", "exp3_ablations", "exp4_bibliometrics"):
        assert k in res, f"Missing section {k}"


def test_counts_match_source_data():
    res = json.loads(RESULTS.read_text())
    ds = json.loads((DATA / "datasets.json").read_text())
    bib = json.loads((DATA / "bibliography.json").read_text())
    exp1 = res["exp1_empirical_audit"]
    exp4 = res["exp4_bibliometrics"]
    assert exp1["n_core_series"] == len(ds["datasets"])
    assert exp1["n_core_series"] >= 54
    assert exp1["neg_controls_rejected"] == exp1["n_negative_controls"] == 2
    assert sum(exp1["verdict_counts_all"].values()) == exp1["n_core_series"]
    assert exp4["total_papers"] == len(bib["entries"])


def test_mc_power_monotonicity_and_parity():
    res = json.loads(RESULTS.read_text())
    exp2 = res["exp2_mc_power"]
    assert exp2["engine_parity_delta_r_norm"] < 0.05
    # Verify boundary asymmetry: LN vs Pareto power rises cleanly to >95% at n=2500
    ln_n30 = [c["power_p10"] for c in exp2["lognormal_cells"] if c["n_tail"] == 30]
    ln_n2500 = [c["power_p10"] for c in exp2["lognormal_cells"] if c["n_tail"] == 2500]
    assert sum(ln_n2500) / len(ln_n2500) > 0.95
    assert sum(ln_n2500) / len(ln_n2500) > sum(ln_n30) / len(ln_n30)
    # While true Pareto vs truncated Lognormal stays low (<15%) due to boundary nesting
    pl_n2500 = [c["power_p10"] for c in exp2["pareto_cells"] if c["n_tail"] == 2500]
    assert sum(pl_n2500) / len(pl_n2500) < 0.15
    # Alpha RMSE shrinks monotonically from n=30 to n=2500
    rmse_by_n = {r["n_tail"]: r["mean_alpha_rmse"] for r in exp2["mean_pareto_by_n"]}
    assert rmse_by_n[2500] < rmse_by_n[30] / 5.0


def test_usgs_quantization_recovery():
    res = json.loads(RESULTS.read_text())
    uq = res["exp3_ablations"]["usgs_quantization_recovery"]
    assert uq["continuous_tie_rate_pct"] > 90.0
    assert uq["continuous_fit"]["ks_p"] < 0.05
    assert 0.5 < uq["binned_fit_exact"]["b_value"] < 1.6


def test_artifacts_and_sha256sums():
    for name in (
        "fig1_corpus_verdicts",
        "fig2_mc_power_identifiability",
        "fig3_binning_truncation_ablation",
        "fig4_bibliometric_asymmetry",
    ):
        assert (PAPER / "figures" / f"{name}.pdf").exists()
        assert (PAPER / "figures" / f"{name}.png").exists()
    pdf = PAPER / "power_laws_finite_sample_audit.pdf"
    assert pdf.exists() and pdf.stat().st_size > 50_000
    sums = PAPER / "SHA256SUMS.txt"
    assert sums.exists()
    for line in sums.read_text().splitlines():
        if not line.strip():
            continue
        expected_hash, rel = line.split(None, 1)
        p = PAPER / rel.strip()
        assert p.exists(), f"Missing checksum file {rel}"
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        assert h == expected_hash, f"Checksum mismatch for {rel}"
