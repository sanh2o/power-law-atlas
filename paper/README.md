# PowerLawAtlas Manuscript — Finite-Sample Power-Law Audit

Publication-ready LaTeX/PDF monograph synthesizing **55 real-world empirical series (128 sliceable fits)**, Monte Carlo Vuong statistical-power mapping, Virkar–Clauset quantization/binning & top-$k$ ablations, and a **204-paper API-verified bibliometric audit** (301,683 OpenAlex citations).

## Files

- `power_laws_finite_sample_audit.tex` / `.pdf` — full journal manuscript (Mineral Editorial typography, `natbib`, `booktabs`).
- `run_study_experiments.py` — reproducible runner (seed `20261222`) generating `results/study_results.json`.
- `build_figures.py` — generates all 4 vector PDF + 300 dpi PNG figures (`figures/fig1..4.{pdf,png}`) strictly from `results/study_results.json`.
- `test_study.py` — automated verification tests (schema, finiteness, count parity, MC boundary asymmetry, USGS quantization recovery, `SHA256SUMS.txt`).
- `SHA256SUMS.txt` — cryptographic manifest of all study artifacts.

## Rebuild Commands

```bash
cd ./main/paper
../DroughtInterpLab/main/.venv/bin/python run_study_experiments.py
../DroughtInterpLab/main/.venv/bin/python build_figures.py
~/.local/bin/tectonic power_laws_finite_sample_audit.tex
../GlobalFloodBench/main/.venv/bin/pytest test_study.py
```

## Pre-Submission Checklist (Before Journal Submission)

1. Add nested truncated-PL LRT and stretched-exponential comparators inside `analyze_binned_table()` to achieve parity with unbinned verdict tiers.
2. Add official binned agricultural-census farm-size tables (USDA, Eurostat, India Ag Census) and full-tail Forbes billionaire microdata where licensing permits.
3. Run a formal citation-age-normalized regression (citations per year since publication) alongside raw OpenAlex citation totals for Experiment 4.
4. Manually audit the 29 auto-tagged (`curated: false`) OpenAlex expansion references prior to public Zenodo archiving.
5. Prepare an anonymized replication bundle with a permanent Zenodo DOI and update the Data Availability section.
