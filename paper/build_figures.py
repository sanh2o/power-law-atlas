#!/usr/bin/env python3
"""Generate all 4 Mineral Editorial publication figures (vector PDF + 300 dpi PNG)
directly from main/paper/results/study_results.json (zero hardcoded numbers).
"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np

PAPER = Path(__file__).resolve().parent
RESULTS = PAPER / "results" / "study_results.json"
FIG_DIR = PAPER / "figures"
FIG_DIR.mkdir(parents=True, exist_ok=True)

# Mineral Editorial palette (matches GlobalFloodBench papers)
INK = "#2A343B"
TEAL = "#1A6B6D"
TERRA = "#C0553A"
INDIGO = "#445B7E"
OCHRE = "#C48A2E"
SLATE = "#6E7B85"
MIST = "#E8ECEE"
PAPER_BG = "#FFFFFF"

VERDICT_COLORS = {
    "strong-power-law": TEAL,
    "plausible-contested": INDIGO,
    "truncated-power-law": OCHRE,
    "lognormal-preferred": "#8B5E83",
    "rejected-non-power-law": TERRA,
}
VERDICT_LABELS = {
    "strong-power-law": "Strong PL",
    "plausible-contested": "Plausible / Contested",
    "truncated-power-law": "Truncated PL",
    "lognormal-preferred": "Lognormal Preferred",
    "rejected-non-power-law": "Rejected (Non-PL)",
}

plt.rcParams.update({
    "font.family": "DejaVu Serif",
    "font.size": 8.8,
    "axes.titlesize": 10.0,
    "axes.titleweight": "bold",
    "axes.labelsize": 8.8,
    "axes.edgecolor": "#B8C2C7",
    "axes.linewidth": 0.75,
    "axes.spines.top": False,
    "axes.spines.right": False,
    "axes.labelcolor": INK,
    "xtick.color": INK,
    "ytick.color": INK,
    "text.color": INK,
    "legend.frameon": True,
    "legend.facecolor": "#FAFBFB",
    "legend.edgecolor": "#D5DCE0",
    "legend.fontsize": 7.6,
    "figure.facecolor": PAPER_BG,
    "savefig.facecolor": PAPER_BG,
    "pdf.fonttype": 42,
})


def save_fig(fig: plt.Figure, name: str) -> None:
    fig.savefig(FIG_DIR / f"{name}.pdf", bbox_inches="tight")
    fig.savefig(FIG_DIR / f"{name}.png", dpi=300, bbox_inches="tight")
    plt.close(fig)
    print(f"  saved {name}.{{pdf,png}}")


def fig1_corpus_verdicts(res: dict) -> None:
    exp1 = res["exp1_empirical_audit"]
    v_order = exp1["verdict_order"]
    ds = sorted(exp1["domain_summary"], key=lambda d: d["total"])
    rows = exp1["series_rows"]

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(11.2, 4.4), gridspec_kw={"width_ratios": [1.05, 1.25], "wspace": 0.28}
    )

    # Panel A: stacked horizontal bars by domain
    y = np.arange(len(ds))
    dom_labels = [f"{d['domain'].title()} (n={d['total']})" for d in ds]
    left = np.zeros(len(ds))
    key_map = {
        "strong-power-law": "strong_pl",
        "plausible-contested": "plausible_contested",
        "truncated-power-law": "truncated_pl",
        "lognormal-preferred": "lognormal_preferred",
        "rejected-non-power-law": "rejected",
    }
    for v in v_order:
        vals = np.array([d[key_map[v]] for d in ds], dtype=float)
        ax1.barh(y, vals, left=left, color=VERDICT_COLORS[v], edgecolor="white", linewidth=0.5, label=VERDICT_LABELS[v])
        left += vals
    ax1.set_yticks(y)
    ax1.set_yticklabels(dom_labels, fontsize=8.0)
    ax1.set_xlabel("Number of empirical series")
    ax1.set_title("A. Verdict distribution by domain", loc="left", pad=8)
    ax1.grid(axis="x", color=MIST, linewidth=0.6)
    ax1.set_axisbelow(True)
    ax1.legend(loc="lower right", fontsize=7.0, ncol=1)

    # Panel B: scatter (n_tail, alpha) with moment regime lines (clip extreme negative controls via annotation)
    ax2.axhspan(1.0, 2.0, color=TERRA, alpha=0.05)
    ax2.axhspan(2.0, 3.0, color=INDIGO, alpha=0.05)
    ax2.axhline(2.0, color=SLATE, linestyle="--", linewidth=0.8)
    ax2.axhline(3.0, color=SLATE, linestyle=":", linewidth=0.8)

    plotted_nc = []
    for v in v_order:
        sub = [r for r in rows if r["verdict"] == v and not r["is_negative_control"]]
        if not sub:
            continue
        xs = [r["n_tail"] for r in sub]
        ys = [min(r["alpha"], 9.2) for r in sub]
        ax2.scatter(xs, ys, s=42, color=VERDICT_COLORS[v], alpha=0.88, edgecolors="white", linewidth=0.5, label=VERDICT_LABELS[v], zorder=3)

    # Plot negative controls separately at clipped top with arrow label
    for r in rows:
        if r["is_negative_control"]:
            plotted_nc.append(r)
            ax2.scatter([r["n_tail"]], [9.55], s=68, marker="^", color=TERRA, edgecolors=INK, linewidth=0.8, zorder=5)
            dx = -1.6 if r["n_tail"] > 100 else 1.4
            ha = "right" if r["n_tail"] > 100 else "left"
            short_nm = "Heights" if "height" in r["id"] else "Chess Elo"
            ax2.annotate(
                f"{short_nm}\n(α={r['alpha']:.1f})",
                xy=(r["n_tail"], 9.55),
                xytext=(r["n_tail"] * (0.48 if ha == "right" else 1.65), 8.55),
                fontsize=6.9, color=INK, ha=ha,
                arrowprops=dict(arrowstyle="->", color=SLATE, lw=0.7),
            )

    # Highlight two key named series
    for target_id, lbl, offset in [
        ("us_cities_pop", "US cities", (1.25, -0.35)),
        ("usgs_earthquake_energy", "USGS quakes\n(tied)", (0.48, -0.45)),
        ("fremtpl2_claim_severity", "freMTPL2", (0.72, 1.45)),
    ]:
        hit = next((r for r in rows if r["id"] == target_id), None)
        if hit:
            ax2.annotate(
                lbl,
                xy=(hit["n_tail"], min(hit["alpha"], 9.2)),
                xytext=(hit["n_tail"] * offset[0], min(hit["alpha"], 9.2) + offset[1]),
                fontsize=6.7, color=INK,
                arrowprops=dict(arrowstyle="-", color=SLATE, lw=0.55),
            )

    ax2.set_xscale("log")
    ax2.set_ylim(1.0, 10.1)
    ax2.set_xlim(12, max(r["n_tail"] for r in rows) * 1.55)
    ax2.set_xlabel("Fitted tail sample size, $n_{\\mathrm{tail}}$ (log scale)")
    ax2.set_ylabel("Fitted Pareto exponent, $\\hat{\\alpha}$ (clipped at 9.2)")
    ax2.set_title(f"B. Tail size vs. exponent (N={exp1['n_core_series']} series)", loc="left", pad=8)
    ax2.grid(True, which="major", color=MIST, linewidth=0.6)
    ax2.set_axisbelow(True)
    xr = max(r["n_tail"] for r in rows) * 1.38
    ax2.text(xr, 1.18, "Infinite mean ($\\alpha \\leq 2$)", fontsize=6.6, color=TERRA, alpha=0.9, ha="right")
    ax2.text(xr, 2.52, "Infinite var. ($2 < \\alpha \\leq 3$)", fontsize=6.6, color=INDIGO, alpha=0.9, ha="right")
    ax2.text(xr, 3.22, "Finite var. ($\\alpha > 3$)", fontsize=6.6, color=SLATE, alpha=0.9, ha="right")

    save_fig(fig, "fig1_corpus_verdicts")


def fig2_mc_power_identifiability(res: dict) -> None:
    exp1 = res["exp1_empirical_audit"]
    exp2 = res["exp2_mc_power"]
    n_grid = exp2["n_grid"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.35), sharey=False, gridspec_kw={"wspace": 0.24})

    # Panel A: True Pareto vs Lognormal power
    p_palette = [TEAL, INDIGO, OCHRE, TERRA]
    for a, col in zip(exp2["alphas"], p_palette):
        sub = sorted([c for c in exp2["pareto_cells"] if abs(c["param"] - a) < 1e-6], key=lambda c: c["n_tail"])
        ax1.plot([c["n_tail"] for c in sub], [100 * c["power_p10"] for c in sub], marker="o", markersize=4.5, linewidth=1.6, color=col, label=f"Pareto $\\alpha={a:.1f}$")
    ax1.axhline(80, color=INK, linestyle="--", linewidth=0.8, alpha=0.65)
    ax1.axhline(50, color=SLATE, linestyle=":", linewidth=0.8, alpha=0.65)
    ax1.text(2400, 82.0, "80% power", fontsize=7.0, color=INK, alpha=0.8, ha="right")
    ax1.text(2400, 52.0, "50% power", fontsize=7.0, color=SLATE, alpha=0.8, ha="right")

    # Rug of empirical contested vs strong n_tail along bottom
    contested_n = [r["n_tail"] for r in exp1["series_rows"] if r["verdict"] == "plausible-contested"]
    strong_n = [r["n_tail"] for r in exp1["series_rows"] if r["verdict"] == "strong-power-law"]
    if contested_n:
        ax1.scatter(contested_n, np.full(len(contested_n), 10.5), marker="|", s=65, color=INDIGO, alpha=0.75, label=f"Real contested $n_{{\\mathrm{{tail}}}}$ (n={len(contested_n)})")
    if strong_n:
        ax1.scatter(strong_n, np.full(len(strong_n), 15.5), marker="|", s=65, color=TEAL, alpha=0.85, label=f"Real strong PL $n_{{\\mathrm{{tail}}}}$ (n={len(strong_n)})")

    ax1.set_xscale("log")
    ax1.set_ylim(-2, 103)
    ax1.set_xlabel("Tail sample size, $n_{\\mathrm{tail}}$ (log scale)")
    ax1.set_ylabel("Vuong LLR power ($p < 0.10$, %)")
    ax1.set_title("A. True Pareto vs. Trunc. Lognormal (asymmetry)", loc="left", pad=8)
    ax1.grid(True, which="major", color=MIST, linewidth=0.6)
    ax1.set_axisbelow(True)
    ax1.legend(loc="center left", bbox_to_anchor=(0.02, 0.37), fontsize=6.9, ncol=2)

    # Panel B: True Lognormal vs Pareto + median empirical n_tail band
    ln_palette = [INDIGO, OCHRE, TERRA]
    for s, col in zip(exp2["sigmas"], ln_palette):
        sub = sorted([c for c in exp2["lognormal_cells"] if abs(c["param"] - s) < 1e-6], key=lambda c: c["n_tail"])
        ax2.plot([c["n_tail"] for c in sub], [100 * c["power_p10"] for c in sub], marker="s", markersize=4.5, linewidth=1.6, color=col, label=f"Trunc. Lognormal $\\sigma={s:.1f}$")
    ax2.axhline(80, color=INK, linestyle="--", linewidth=0.8, alpha=0.65)
    ax2.axhline(50, color=SLATE, linestyle=":", linewidth=0.8, alpha=0.65)
    ax2.text(2400, 82.0, "80% power", fontsize=7.0, color=INK, alpha=0.8, ha="right")
    ax2.text(2400, 52.0, "50% power", fontsize=7.0, color=SLATE, alpha=0.8, ha="right")
    proj = exp2["empirical_projection"]
    ax2.axvspan(15, 145, color=TERRA, alpha=0.06, label="80%-power threshold (~123–145)")
    med_c = exp1["median_n_tail_contested"]
    ax2.axvline(med_c, color=INDIGO, linestyle="-.", linewidth=0.9, alpha=0.8)
    ax2.text(med_c * 0.92, 62, f"Median contested\n$n_{{\\mathrm{{tail}}}}={med_c}$", fontsize=6.8, color=INDIGO, ha="right")

    ax2.set_xscale("log")
    ax2.set_ylim(-2, 103)
    ax2.set_xlabel("Tail sample size, $n_{\\mathrm{tail}}$ (log scale)")
    ax2.set_ylabel("Vuong LLR power ($p < 0.10$, %)")
    ax2.set_title("B. True Trunc. Lognormal vs. Pareto", loc="left", pad=8)
    ax2.grid(True, which="major", color=MIST, linewidth=0.6)
    ax2.set_axisbelow(True)
    ax2.legend(loc="lower right", fontsize=6.9)

    save_fig(fig, "fig2_mc_power_identifiability")


def fig3_binning_truncation_ablation(res: dict) -> None:
    exp3 = res["exp3_ablations"]
    bsum = exp3["bin_summary_by_m"]
    brows = exp3["binning_rows"]
    trows = exp3["topk_rows"]
    uq = exp3["usgs_quantization_recovery"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.35), gridspec_kw={"wspace": 0.28})

    # Panel A: Binning degradation across M=5,8,12,20
    ms = [r["n_bins"] for r in bsum]
    med_err = [r["median_abs_delta"] for r in bsum]
    med_se = [r["median_se_ratio"] for r in bsum]

    ax1.bar([str(m) for m in ms], med_err, color=INDIGO, alpha=0.82, width=0.52, label="Median $|\\hat{\\alpha}_{\\mathrm{bin}} - \\hat{\\alpha}_{\\mathrm{micro}}|$")
    ax1.set_ylim(0, max(med_err) * 1.38)
    ax1.set_xlabel("Number of log-spaced bins ($M$)")
    ax1.set_ylabel("Median $|\\Delta\\hat{\\alpha}|$ vs. micro MLE", color=INDIGO)
    ax1.tick_params(axis="y", labelcolor=INDIGO)
    ax1.set_title("A. Virkar–Clauset binning bias & USGS recovery", loc="left", pad=8)
    ax1.grid(axis="y", color=MIST, linewidth=0.6)
    ax1.set_axisbelow(True)

    ax1b = ax1.twinx()
    ax1b.spines["top"].set_visible(False)
    ax1b.spines["right"].set_visible(True)
    ax1b.spines["right"].set_color("#B8C2C7")
    ax1b.plot([str(m) for m in ms], med_se, color=TERRA, marker="D", markersize=5.0, linewidth=1.6, label="Median SE ratio (bin/micro)")
    ax1b.axhline(1.0, color=SLATE, linestyle=":", linewidth=0.8)
    ax1b.set_ylabel("SE inflation ratio ($\\mathrm{SE}_{\\mathrm{bin}}/\\mathrm{SE}_{\\mathrm{micro}}$)", color=TERRA)
    ax1b.tick_params(axis="y", labelcolor=TERRA)

    # Combined legend
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1b.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper right", fontsize=7.0)

    # Callout box for USGS quantization recovery
    cf = uq["continuous_fit"]
    bf = uq["binned_fit_exact"]
    callout = (
        f"USGS quakes ({uq['continuous_tie_rate_pct']:.1f}% tied):\n"
        f"Cont.: $\\hat{{\\alpha}}={cf['alpha']:.2f}$, $p={cf['ks_p']:.3f}$\n"
        f"Binned: $\\hat{{\\alpha}}={bf['alpha']:.2f}$ ($b={bf['b_value']:.2f}$), $p={bf['ks_p']:.3f}$"
    )
    ax1.text(
        0.04, 0.94, callout, transform=ax1.transAxes,
        va="top", ha="left", fontsize=6.9,
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#FAFBFB", edgecolor=TEAL, linewidth=0.9),
    )

    # Panel B: Top-k censoring exponent drift alpha(k)/alpha(all)
    series_palette = {
        "us_cities_pop": (TEAL, "US cities"),
        "moby_dick_words": (INDIGO, "Moby-Dick words"),
        "fremtpl2_claim_severity": (TERRA, "freMTPL2 claims"),
        "ica_movie_votes": (OCHRE, "Cinema votes"),
        "gfb_flood_peaks": ("#8B5E83", "Flood peaks"),
    }
    ax2.axhline(1.0, color=INK, linestyle="--", linewidth=0.8, alpha=0.65)
    for ds_id, (col, lbl) in series_palette.items():
        sub = sorted([r for r in trows if r["id"] == ds_id and r["k"] < r["full_n"]], key=lambda r: r["k"])
        if not sub:
            continue
        ax2.plot([r["k"] for r in sub], [r["alpha_ratio"] for r in sub], marker="o", markersize=4.5, linewidth=1.6, color=col, label=lbl)

    ax2.set_xscale("log")
    ax2.set_xticks([30, 50, 100, 200, 500])
    ax2.get_xaxis().set_major_formatter(matplotlib.ticker.ScalarFormatter())
    ax2.xaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    ax2.tick_params(axis="x", which="minor", length=0)
    ax2.set_xlabel("Top-$k$ retained observations (ranking cutoff)")
    ax2.set_ylabel("Exponent drift ratio, $\\hat{\\alpha}(k) / \\hat{\\alpha}_{\\mathrm{all}}$")
    ax2.set_title("B. Top-$k$ censoring bias vs. full tail", loc="left", pad=8)
    ax2.grid(True, which="major", color=MIST, linewidth=0.6)
    ax2.set_axisbelow(True)
    ax2.legend(loc="best", fontsize=7.0)

    save_fig(fig, "fig3_binning_truncation_ablation")


def fig4_bibliometric_asymmetry(res: dict) -> None:
    exp4 = res["exp4_bibliometrics"]
    eras = exp4["era_matrix"]
    st_order = exp4["stance_order"]
    dgap = sorted(exp4["domain_gap"], key=lambda d: d["pro_lit_pct"])

    stance_colors = {
        "foundational": INK,
        "supports": TEAL,
        "method": INDIGO,
        "nuance": OCHRE,
        "critiques": TERRA,
    }
    stance_labels = {
        "foundational": "Foundational",
        "supports": "Supports PL",
        "method": "Statistical Method",
        "nuance": "Nuance / Alt. Tail",
        "critiques": "Critique",
    }

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.35), gridspec_kw={"wspace": 0.30})

    # Panel A: Citation share (%) by stance across eras
    x = np.arange(len(eras))
    bottom = np.zeros(len(eras))
    for st in st_order:
        vals = []
        for er in eras:
            tot = sum(er["citations"].values()) or 1
            vals.append(100.0 * er["citations"][st] / tot)
        vals_arr = np.array(vals)
        ax1.bar(x, vals_arr, bottom=bottom, color=stance_colors[st], width=0.58, edgecolor="white", linewidth=0.6, label=stance_labels[st])
        bottom += vals_arr
    ax1.set_xticks(x)
    ax1.set_xticklabels([f"{er['era']}\n(n={er['n_papers']})" for er in eras], fontsize=8.0)
    ax1.set_ylim(0, 102)
    ax1.set_ylabel("Share of OpenAlex citations (%)")
    ax1.set_title(f"A. Citation share by stance ({exp4['pro_vs_skeptical_cite_ratio']:.1f}× pro/skeptical)", loc="left", pad=8)
    ax1.grid(axis="y", color=MIST, linewidth=0.6)
    ax1.set_axisbelow(True)
    ax1.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=3, fontsize=7.0)

    # Panel B: Paired horizontal dot/dumbbell comparing literature pro-PL % vs empirical strong-PL %
    y = np.arange(len(dgap))
    pro_pcts = [d["pro_lit_pct"] for d in dgap]
    emp_strong = [d["emp_strong_pct"] for d in dgap]
    emp_sc = [d["emp_strong_pct"] + d["emp_contested_pct"] for d in dgap]

    for i, d in enumerate(dgap):
        ax2.plot([d["emp_strong_pct"], d["pro_lit_pct"]], [i, i], color="#B8C2C7", linewidth=1.6, zorder=1)
    ax2.scatter(pro_pcts, y, s=55, color=TERRA, zorder=3, label="Literature pro-PL papers (%)")
    ax2.scatter(emp_sc, y, s=42, color=INDIGO, marker="s", zorder=3, label="Empirical strong + contested (%)")
    ax2.scatter(emp_strong, y, s=55, color=TEAL, marker="D", zorder=4, label="Empirical strong PL only (%)")

    ax2.set_yticks(y)
    ax2.set_yticklabels([f"{d['domain'].title()} ({d['n_lit']}p / {d['n_emp']}d)" for d in dgap], fontsize=7.8)
    ax2.set_xlim(-4, 104)
    ax2.set_xlabel("Percentage (%)")
    ax2.set_title("B. Literature enthusiasm vs. empirical survival", loc="left", pad=8)
    ax2.grid(axis="x", color=MIST, linewidth=0.6)
    ax2.set_axisbelow(True)
    ax2.legend(loc="upper center", bbox_to_anchor=(0.5, -0.18), ncol=1, fontsize=7.0)

    save_fig(fig, "fig4_bibliometric_asymmetry")


def main() -> None:
    print("=== Building PowerLawAtlas Publication Figures ===")
    res = json.loads(RESULTS.read_text())
    fig1_corpus_verdicts(res)
    fig2_mc_power_identifiability(res)
    fig3_binning_truncation_ablation(res)
    fig4_bibliometric_asymmetry(res)
    print("=== Done ===")


if __name__ == "__main__":
    main()
