# Short Script — "Why 0 of 55 Power Laws Strictly Beat Lognormal"

- **Target length:** 45–50 seconds (~126 words, vertical 9:16)
- **Status:** Script only (per 2026-12-19 short-equivalent priority; no render or upload)
- **Source data:** `./main/paper/results/study_results.json` (seed 20261222)

---

**[0:00–0:05 · HOOK]**
We tested 55 real-world datasets for pure power laws — cities, billionaires, earthquakes, sports trophies, clinical trials.

**[0:05–0:14 · SURPRISE]**
How many decisively beat a lognormal curve? Zero out of 55. At first our code said four — until we caught a floating-point bug that hides in standard normal CDF math.

**[0:14–0:24 · WHY]**
Math explains why: Pareto sits on the edge of the lognormal family. Our simulations prove you can spot a lognormal at 140 tail points — yet even at 2,500 points you rarely prove pure Pareto.

**[0:24–0:36 · CONTRAST]**
Still, rounding trips you up: continuous tests falsely kill earthquakes (p = 0.000) until binning restores Gutenberg–Richter (b = 1.07, p = 0.27). And biology? Heights sit at alpha 37.4 — decisively rejected.

**[0:36–0:47 · TAKEAWAY]**
Across 204 verified papers, pro-power-law work gets 5.15× more citations — but after 2018, nuance took over. Heavy tails rule; pure power laws are harder to prove than books claim.
