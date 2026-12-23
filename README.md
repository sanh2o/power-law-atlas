# PowerLawAtlas — Power Law Bibliography & Finite-Sample Audit

**Live Atlas (GitHub Pages):** https://sanh2o.github.io/power-law-atlas/

A reproducible, empirically tested cross-domain atlas and OpenAlex/Crossref API-verified scholarly bibliography spanning **wealth, land & cities, countries & geopolitics, sports & human performance, finance & firms, physics/earth/hydrology, science, language, culture, and law** — with dedicated regional coverage across **Africa, South America, and SE Asia**.

## By the Numbers

- **68 core empirical series** (**186 sliceable fits**), including 13 dedicated regional distributions from Africa, South America, and SE Asia (`n ≥ 214` per series).
- **225 OpenAlex/Crossref API-verified scholarly references** (`220` resolved DOIs, `148` Open Access, `202` curated — including 30 regional studies covering Africa, South America, and SE Asia).
- **2 explicit negative controls** (`olympic_athlete_heights`, `chess_blitz_top`), both cleanly rejected.
- **Finite-sample audit manuscript PDF** (`paper/power_laws_finite_sample_audit.pdf`) testing boundary-nesting Vuong LLR power and quantization artifacts (USGS 0.1-mag Gutenberg–Richter binning).

## Statistical Methodology (`engine/powerlaw_stats.py`)

- Continuous Clauset–Shalizi–Newman (2009) MLE
- Discrete Hurwitz-zeta MLE (Euler–Maclaurin)
- Virkar–Clauset (2014) binned MLE (for rounded/tied magnitudes)
- Semi-parametric KS bootstrap goodness-of-fit
- Vuong (1989) log-likelihood ratio tests against Lognormal, Exponential, Truncated Power Law, and Stretched Exponential alternatives (with IEEE-754 `norm_sf` precision handling in the extreme upper tail)
- Hill stability plots, Lorenz curves, Gini, Palma, and HHI metrics

## Interactive Tabs

- **Overview** (`#overview`) · **Explorer** (`#explorer`) · **Pillars** (`#pillars`) · **Bibliography** (`#bibliography`) · **Mechanisms** (`#mechanisms`) · **Debates** (`#debates`) · **Methods & Provenance** (`#methods`) · **Paper & Study** (`#paper`)

## Reproducibility & Checks

```bash
python3 engine/test_stats.py
python3 scripts/verify_all.py
pytest paper/test_study.py
```

Raw archive files (~86 MB) are excluded from this repository; `data_raw/raw_manifest.json` records SHA-256 hashes and official upstream source URLs so every dataset can be reproduced cleanly.

## Open Data Attributions

Upstream datasets retain their respective open licenses, including **GeoNames** (`cities15000`), **IBGE Brazil** (2022 Census Tabela 4714), **USGS** FDSNWS Earthquake Catalog (Public Domain), **OpenAlex** (CC0), **Crossref** metadata, **OpenFlights**, **World Bank Open Data** (CC-BY 4.0), and public sports/research registries listed in `web/data/provenance.json`.

## License

Code is released under the [MIT License](LICENSE).
