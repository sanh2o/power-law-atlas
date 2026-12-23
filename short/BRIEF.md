# Power Law Bibliography & Atlas — 1-Minute Brief

**Status:** Tier 1 · Owner-only (`/power-law-atlas/`) · Study Edition 2026-12-22

## One-Sentence Thesis
Once tested rigorously with zero floating-point shortcuts, **0 of 55** unbinned real-world datasets decisively beat the truncated lognormal distribution — yet heavy tails still dominate outcomes, **26 of 55** remain indistinguishable from Pareto due to Vuong boundary-nesting asymmetry, and biology/ratings cleanly reject power laws.

## Headline Numbers (Exact, Reproducible · Corpus Seed 42 · Study Seed 20261222)
- **55 core empirical distributions** (**128 total sliceable fits** across 10 domains)
- **204 API-verified bibliography entries** (199 resolved DOIs, 110 Open Access, **301,683 OpenAlex citations**)
- **Verdict breakdown (55 series, post-IEEE-754 upper-tail fix):** `0` strong-power-law · `26` plausible-contested · `8` truncated-power-law · `5` lognormal-preferred · `16` rejected-non-power-law (including `2/2` negative controls: Olympic heights α = 37.38, Chess.com blitz α = 70.61)
- **Moment regimes:** `15` infinite-mean (α ≤ 2) · `23` infinite-variance (2 < α ≤ 3) · `17` finite-variance (α > 3)

## Four Headline Study Findings
1. **IEEE-754 Pitfall Caught & Fixed:** Naive `norm_cdf(hi) - norm_cdf(lo)` cancels to `0.0` at z > 8.3, creating fake Vuong R_norm > 1,400–9,500 on 8 series (4 spurious `strong-power-law` flags). Using `norm_sf(lo) - norm_sf(hi)` moves `us_cities_pop` to R_norm = −0.205 (p = 0.838) and `ica_singer_credits` to R_norm = −0.007 (p = 0.995).
2. **Monte Carlo Boundary-Nesting Asymmetry:** Vuong LLR rejects Pareto for true truncated lognormal with ≥80% power by n_tail ≈ 123–145 (100% by 500), but rejects truncated lognormal for true Pareto only 1.0–2.3% of the time even at n_tail = 2,500. All **26/26 (100%)** `plausible-contested` series (median n_tail = 50) sit inside the underpowered zone.
3. **USGS Earthquake Quantization Rescue:** Continuous KS falsely rejects Gutenberg–Richter (p = 0.000) because 0.1-magnitude rounding ties **99.22%** of energies. Exact Virkar–Clauset 0.1-mag binning recovers α = 1.712 ± 0.018 (**b = 1.068 ± 0.027**, p_KS = 0.268).
4. **Bibliometric Asymmetry:** Pro-power-law papers receive **5.15×** more citations than skeptical/nuanced papers overall (217,391 vs. 42,200), yet in 2019–2026 **57.9%** of papers (and >90% of era citations) are nuanced or critical.

## Key Empirical Examples
- **US Top 1,000 Cities (`us_cities_pop`, n=1,000):** α = 2.39 ± 0.06, p_KS = 0.808, Vuong p = 0.838 (`plausible-contested`)
- **Indian Cinema Playback Singers (`ica_singer_credits`, n=1,500):** α = 2.08 ± 0.05, p_KS = 0.671, Vuong p = 0.995 (`plausible-contested`)
- **ClinicalTrials.gov Completed (`n=21,982`) vs. Terminated (`n=6,995`):** α = 2.03 (`truncated-power-law`) vs. α = 2.08 (`plausible-contested`)
- **French MTPL Auto Claims (`fremtpl2`, n=26,639):** α = 2.25 ± 0.02, p_KS = 0.050 (`rejected-non-power-law`)
- **IMD Monsoon 2025 Cell Max (`n=4,954`):** α = 5.76 ± 0.25 (`rejected-non-power-law`)
- **Sports — The Rosen Split:** F1 wins α = 2.49, Grand Slam Women α = 2.82 (Court 24 / Serena 23 / Graf 22), Grand Slam Men α = 3.23 (Djokovic 24 / Nadal 22 / Federer 20) — all `plausible-contested` vs. Heights α = 37.38 & Chess Elo α = 70.61 (`rejected`).
