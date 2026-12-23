#!/usr/bin/env python3
"""Unit tests for PowerLawAtlas statistical estimation engine."""
from __future__ import annotations

import math
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import powerlaw_stats as pls  # noqa: E402


class TestPowerLawStats(unittest.TestCase):
    def test_hurwitz_zeta_known_values(self):
        # zeta(2, 1) = pi^2 / 6
        self.assertAlmostEqual(pls.hurwitz_zeta(2.0, 1.0), math.pi ** 2 / 6.0, places=6)
        # zeta(2, 2) = pi^2 / 6 - 1
        self.assertAlmostEqual(pls.hurwitz_zeta(2.0, 2.0), math.pi ** 2 / 6.0 - 1.0, places=6)
        # zeta(4, 1) = pi^4 / 90
        self.assertAlmostEqual(pls.hurwitz_zeta(4.0, 1.0), math.pi ** 4 / 90.0, places=6)

    def test_upper_incomplete_gamma(self):
        # Gamma(1, x) = exp(-x)
        self.assertAlmostEqual(pls.upper_incomplete_gamma(1.0, 2.5), math.exp(-2.5), places=8)
        # Gamma(2, x) = (1 + x) exp(-x)
        self.assertAlmostEqual(pls.upper_incomplete_gamma(2.0, 1.7), 2.7 * math.exp(-1.7), places=8)
        # Negative s via log helper: finite and positive
        self.assertTrue(math.isfinite(pls.log_upper_incomplete_gamma(-1.5, 0.5)))

    def test_synthetic_pareto_recovery(self):
        rng = random.Random(42)
        alpha_true = 2.5
        xmin_true = 10.0
        inv_exp = -1.0 / (alpha_true - 1.0)
        data = [xmin_true * ((1.0 - rng.random()) ** inv_exp) for _ in range(600)]
        res = pls.analyze_series(data, discrete=False, min_tail=30, n_boot=150, seed=42)
        self.assertAlmostEqual(res["alpha"], alpha_true, delta=0.25)
        self.assertGreaterEqual(res["ks_p"], 0.10)
        self.assertIn(res["verdict"], ("strong-power-law", "plausible-contested"))
        self.assertEqual(res["vuong"]["exponential"]["preferred"], "power_law")
        self.assertEqual(res["moment_regime"], "infinite-variance")

    def test_synthetic_exponential_rejected(self):
        rng = random.Random(202)
        data = [rng.expovariate(0.1) for _ in range(500)]
        res = pls.analyze_series(data, discrete=False, min_tail=30, n_boot=100, seed=42)
        self.assertNotIn(res["verdict"], ("strong-power-law", "plausible-contested"))
        self.assertNotEqual(res["vuong"]["exponential"]["preferred"], "power_law")

    def test_synthetic_normal_negative_control(self):
        rng = random.Random(303)
        data = [max(100.0, rng.gauss(175.0, 8.5)) for _ in range(500)]
        res = pls.analyze_series(data, discrete=False, min_tail=30, n_boot=100, seed=42)
        self.assertNotIn(res["verdict"], ("strong-power-law", "plausible-contested"))

    def test_synthetic_lognormal_preferred(self):
        rng = random.Random(404)
        data = [math.exp(rng.gauss(2.0, 1.0)) for _ in range(800)]
        res = pls.analyze_series(data, discrete=False, min_tail=30, n_boot=100, seed=42)
        self.assertNotEqual(res["verdict"], "strong-power-law")
        # Either lognormal preferred or rejected by Vuong
        self.assertIn(res["vuong"]["lognormal"]["preferred"], ("alternative", "inconclusive"))

    def test_synthetic_truncated_power_law(self):
        # Rejection sampling from x^-1.8 * exp(-x/500) on x >= 2
        rng = random.Random(505)
        data = []
        while len(data) < 600:
            x = 2.0 * ((1.0 - rng.random()) ** (-1.0 / 0.8))
            if rng.random() < math.exp(-x / 400.0):
                data.append(x)
        res = pls.analyze_series(data, discrete=False, min_tail=30, n_boot=100, seed=42)
        self.assertIn(res["vuong"]["truncated_pl"]["preferred"], ("alternative", "inconclusive"))

    def test_discrete_power_law(self):
        rng = random.Random(606)
        alpha_true = 2.3
        xmin_true = 5.0
        inv_exp = -1.0 / (alpha_true - 1.0)
        data = [max(xmin_true, math.floor((xmin_true - 0.5) * ((1.0 - rng.random()) ** inv_exp) + 0.5)) for _ in range(500)]
        res = pls.analyze_series(data, discrete=True, min_tail=30, n_boot=120, seed=42)
        self.assertAlmostEqual(res["alpha"], alpha_true, delta=0.35)
        self.assertGreaterEqual(res["ks_p"], 0.05)

    def test_binned_official_table_mle(self):
        # Exact counts from Pareto alpha=2.2 on [1, 2, 5, 10, 20, 50, 100, inf)
        edges = [1, 2, 5, 10, 20, 50, 100, float("inf")]
        alpha_true = 2.2
        n = 10000
        counts = []
        for i in range(len(edges) - 1):
            p_lo = edges[i] ** (1.0 - alpha_true)
            p_hi = 0.0 if math.isinf(edges[i + 1]) else edges[i + 1] ** (1.0 - alpha_true)
            counts.append(round(n * (p_lo - p_hi)))
        res = pls.analyze_binned_table(edges, counts, min_bins_tail=3, n_boot=100, seed=42)
        self.assertAlmostEqual(res["alpha"], alpha_true, delta=0.08)
        self.assertGreater(res["gini"], 0.3)

    def test_lorenz_gini_identities(self):
        # Equal distribution => Gini == 0
        eq = pls.concentration_metrics([10.0] * 100)
        self.assertAlmostEqual(eq["gini"], 0.0, places=4)
        self.assertAlmostEqual(eq["top_shares"]["10%"], 10.0, places=2)
        # Single winner => Gini approaches 1
        one = pls.concentration_metrics([0.0001] * 99 + [1000.0])
        self.assertGreater(one["gini"], 0.98)
        self.assertGreater(one["top_shares"]["1%"], 99.9)
        self.assertEqual(one["lorenz_points"][0], [0.0, 0.0])
        self.assertEqual(one["lorenz_points"][-1], [1.0, 1.0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
