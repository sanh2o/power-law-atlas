#!/usr/bin/env python3
"""Zero-dependency statistical estimation and testing engine for PowerLawAtlas.

Implements:
- Continuous Clauset-Shalizi-Newman (2009) MLE and KS xmin selection
- Discrete CSN (2009) MLE with Hurwitz zeta via Euler-Maclaurin summation
- Binned official-table MLE (Virkar & Clauset 2014)
- Semi-parametric KS bootstrap goodness-of-fit p-value (seed-deterministic)
- Vuong (1989) log-likelihood ratio tests vs Lognormal, Exponential,
  Truncated Power Law, and Stretched Exponential (Weibull)
- Hill plot alpha(k), CCDF curve points with model overlays
- Lorenz curve, Gini, Top-share ladder, Palma ratio, HHI, Zipf exponent
- Moment regime & 5-tier honest verdict classification
"""
from __future__ import annotations

import math
import random
from concurrent.futures import ProcessPoolExecutor
from typing import Any, Sequence

SQRT2 = math.sqrt(2.0)
LOG_SQRT_2PI = 0.5 * math.log(2.0 * math.pi)


# ---------------------------------------------------------------------------
# Special functions (stdlib only)
# ---------------------------------------------------------------------------

def norm_cdf(z: float) -> float:
    return 0.5 * math.erfc(-z / SQRT2)


def norm_sf(z: float) -> float:
    return 0.5 * math.erfc(z / SQRT2)


def erfc_two_sided_p(r_norm: float) -> float:
    return math.erfc(abs(r_norm) / SQRT2)


def hurwitz_zeta(s: float, q: float, terms: int = 16) -> float:
    """Compute Hurwitz zeta sum_{k=0}^{inf} (k + q)^{-s} for s > 1, q > 0.

    Uses direct summation for the first `terms` entries followed by the
    Euler-Maclaurin remainder with Bernoulli numbers up to B_8.
    """
    if s <= 1.0:
        raise ValueError("Hurwitz zeta requires s > 1")
    if q <= 0.0:
        raise ValueError("Hurwitz zeta requires q > 0")
    total = 0.0
    for k in range(terms):
        total += (k + q) ** (-s)
    m = q + terms
    inv_m = 1.0 / m
    m_pow = m ** (-s)
    # Integral + endpoint term
    rem = (m_pow * m) / (s - 1.0) + 0.5 * m_pow
    # Bernoulli correction terms: B2/2!, B4/4!, B6/6!, B8/8!
    # d^(2r-1)/dx^(2r-1) x^-s = -(s)(s+1)...(s+2r-2) x^-(s+2r-1)
    # Formula adds + sum_{r=1} B_{2r}/(2r)! * (-f^{(2r-1)}(m))
    # since f'(m) = -s m^(-s-1), -f'(m) = +s m^(-s-1), term1 = + s / (12 m^(s+1))
    b_coeffs = (
        (1.0 / 12.0, 1),
        (-1.0 / 720.0, 3),
        (1.0 / 30240.0, 5),
        (-1.0 / 1209600.0, 7),
    )
    for b_div_fact, deriv_order in b_coeffs:
        poch = 1.0
        for j in range(deriv_order):
            poch *= (s + j)
        rem += b_div_fact * poch * (m_pow * (inv_m ** deriv_order))
    return total + rem


def upper_incomplete_gamma_reg(s: float, x: float) -> float:
    """Estimate Q(s, x) = int_x^inf t^{s-1} e^{-t} dt / Gamma(s) for s real, x > 0.

    Uses numerical integration after shifting s upward if s <= 0 via recurrence
    Gamma(s, x) = (Gamma(s+1, x) - x^s e^{-x}) / s.
    Returns unnormalized upper incomplete Gamma(s, x) directly via a helper.
    """
    return upper_incomplete_gamma(s, x)


def upper_incomplete_gamma(s: float, x: float) -> float:
    """Compute unnormalized upper incomplete gamma int_x^inf t^{s-1} e^{-t} dt for x > 0.

    Accurate for any real s (including negative s via stable upward recurrence
    when x is moderate/small, or Lentz continued fraction for x >= max(1, s+1)).
    """
    if x <= 0.0:
        if s > 0.0:
            return math.gamma(s)
        raise ValueError("x must be > 0 when s <= 0")
    if s > 0.0 and x < s + 1.0:
        # Lower incomplete gamma series: gamma(s, x) = e^-x x^s sum x^n / (s(s+1)...(s+n))
        ap = s
        summ = 1.0 / s
        delta = summ
        for _ in range(400):
            ap += 1.0
            delta *= x / ap
            summ += delta
            if abs(delta) <= abs(summ) * 1e-14:
                break
        lower = math.exp(-x + s * math.log(x)) * summ
        return max(1e-300, math.exp(math.lgamma(s)) - lower)
    # Modified Lentz continued fraction for Gamma(s, x) (valid for all real s, x > 0!)
    tiny = 1e-300
    b = x + 1.0 - s
    c = 1.0 / tiny
    d = 1.0 / b if abs(b) > tiny else 1.0 / tiny
    h = d
    for i in range(1, 500):
        an = -i * (i - s)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-13:
            break
    log_val = -x + s * math.log(x) + math.log(max(h, tiny))
    if log_val < -700:
        return 0.0
    if log_val > 700:
        return float("inf")
    return math.exp(log_val)


def log_upper_incomplete_gamma(s: float, x: float) -> float:
    """Compute ln(Gamma(s, x)) stably for x > 0 and real s."""
    if x <= 0.0:
        if s > 0.0:
            return math.lgamma(s)
        return float("inf")
    if s > 0.0 and x < s + 1.0:
        val = upper_incomplete_gamma(s, x)
        return math.log(max(val, 1e-300))
    tiny = 1e-300
    b = x + 1.0 - s
    c = 1.0 / tiny
    d = 1.0 / b if abs(b) > tiny else 1.0 / tiny
    h = d
    for i in range(1, 500):
        an = -i * (i - s)
        b += 2.0
        d = an * d + b
        if abs(d) < tiny:
            d = tiny
        c = b + an / c
        if abs(c) < tiny:
            c = tiny
        d = 1.0 / d
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-13:
            break
    return -x + s * math.log(x) + math.log(max(h, tiny))


def _golden_section_min(fn, a: float, b: float, tol: float = 1e-6, max_iter: int = 80) -> tuple[float, float]:
    phi = (math.sqrt(5.0) - 1.0) / 2.0
    c = b - phi * (b - a)
    d = a + phi * (b - a)
    fc = fn(c)
    fd = fn(d)
    for _ in range(max_iter):
        if abs(b - a) < tol * (1.0 + abs(a) + abs(b)):
            break
        if fc < fd:
            b, d, fd = d, c, fc
            c = b - phi * (b - a)
            fc = fn(c)
        else:
            a, c, fc = c, d, fd
            d = a + phi * (b - a)
            fd = fn(d)
    x = 0.5 * (a + b)
    return x, fn(x)


def _nelder_mead_2d(fn, x0: float, y0: float, sx: float = 0.2, sy: float = 0.2, max_iter: int = 200):
    simplex = [
        [x0, y0, fn(x0, y0)],
        [x0 + sx, y0, fn(x0 + sx, y0)],
        [x0, y0 + sy, fn(x0, y0 + sy)],
    ]
    for _ in range(max_iter):
        simplex.sort(key=lambda p: p[2])
        best, mid, worst = simplex
        if abs(worst[2] - best[2]) < 1e-9 and abs(worst[0] - best[0]) + abs(worst[1] - best[1]) < 1e-6:
            break
        cx = 0.5 * (best[0] + mid[0])
        cy = 0.5 * (best[1] + mid[1])
        xr, yr = cx + (cx - worst[0]), cy + (cy - worst[1])
        fr = fn(xr, yr)
        if best[2] <= fr < mid[2]:
            simplex[2] = [xr, yr, fr]
        elif fr < best[2]:
            xe, ye = cx + 2.0 * (xr - cx), cy + 2.0 * (yr - cy)
            fe = fn(xe, ye)
            simplex[2] = [xe, ye, fe] if fe < fr else [xr, yr, fr]
        else:
            xc, yc = cx + 0.5 * (worst[0] - cx), cy + 0.5 * (worst[1] - cy)
            fc = fn(xc, yc)
            if fc < worst[2]:
                simplex[2] = [xc, yc, fc]
            else:
                simplex[1] = [best[0] + 0.5 * (mid[0] - best[0]), best[1] + 0.5 * (mid[1] - best[1]), 0.0]
                simplex[1][2] = fn(simplex[1][0], simplex[1][1])
                simplex[2] = [best[0] + 0.5 * (worst[0] - best[0]), best[1] + 0.5 * (worst[1] - best[1]), 0.0]
                simplex[2][2] = fn(simplex[2][0], simplex[2][1])
    simplex.sort(key=lambda p: p[2])
    return simplex[0][0], simplex[0][1], simplex[0][2]


# ---------------------------------------------------------------------------
# Core CSN estimators (continuous & discrete)
# ---------------------------------------------------------------------------

def fit_continuous_at_xmin(tail: Sequence[float], xmin: float) -> tuple[float, float, float]:
    """Return (alpha, alpha_se, ks_d) for continuous Pareto on sorted tail >= xmin."""
    n = len(tail)
    if n < 2 or xmin <= 0.0:
        return 2.0, 1.0, 1.0
    log_sum = 0.0
    for x in tail:
        log_sum += math.log(x / xmin)
    if log_sum <= 1e-12:
        return 50.0, 50.0, 1.0
    alpha = 1.0 + n / log_sum
    se = (alpha - 1.0) / math.sqrt(n)
    # Exact KS distance between empirical CDF and continuous Pareto CDF
    # F(x) = 1 - (x / xmin)^(1 - alpha)
    d = 0.0
    inv_n = 1.0 / n
    neg_exp = 1.0 - alpha
    for i, x in enumerate(tail):
        cdf_model = 1.0 - (x / xmin) ** neg_exp
        d1 = abs((i + 1) * inv_n - cdf_model)
        d2 = abs(i * inv_n - cdf_model)
        if d1 > d:
            d = d1
        if d2 > d:
            d = d2
    return alpha, se, d


def fit_discrete_at_xmin(tail: Sequence[float], xmin: float) -> tuple[float, float, float]:
    """Return (alpha, alpha_se, ks_d) for discrete integer Pareto on sorted tail >= xmin.

    Uses the CSN (2009) closed-form approximation for alpha and exact Hurwitz zeta
    for the CDF when computing KS distance.
    """
    n = len(tail)
    if n < 2 or xmin < 1.0:
        return 2.0, 1.0, 1.0
    denom_base = max(0.5, xmin - 0.5)
    log_sum = 0.0
    for x in tail:
        log_sum += math.log(x / denom_base)
    if log_sum <= 1e-12:
        return 50.0, 50.0, 1.0
    alpha = 1.0 + n / log_sum
    # Refine alpha by exact discrete MLE for small xmin where CSN approx has slight bias
    if xmin <= 20.0 and alpha > 1.05:
        sum_log_x = sum(math.log(x) for x in tail)

        def nll(a: float) -> float:
            if a <= 1.02 or a > 25.0:
                return 1e30
            return n * math.log(hurwitz_zeta(a, xmin)) + a * sum_log_x

        lo = max(1.03, alpha - 0.6)
        hi = min(20.0, alpha + 0.6)
        alpha, _ = _golden_section_min(nll, lo, hi, tol=1e-5, max_iter=35)

    se = (alpha - 1.0) / math.sqrt(n)
    z_norm = hurwitz_zeta(alpha, xmin)
    # Compute exact discrete CDF at unique values in tail
    d = 0.0
    inv_n = 1.0 / n
    i = 0
    while i < n:
        xv = tail[i]
        j = i + 1
        while j < n and tail[j] == xv:
            j += 1
        # CDF(xv) = 1 - zeta(alpha, xv + 1) / zeta(alpha, xmin)
        if xv - xmin < 10000:
            cdf_model = 1.0 - hurwitz_zeta(alpha, xv + 1.0) / z_norm
        else:
            cdf_model = 1.0 - ((xv + 0.5) / (xmin - 0.5)) ** (1.0 - alpha)
        d1 = abs(j * inv_n - cdf_model)
        d2 = abs(i * inv_n - cdf_model)
        if d1 > d:
            d = d1
        if d2 > d:
            d = d2
        i = j
    return alpha, se, d


def _candidate_xmins(sorted_vals: Sequence[float], min_tail: int, max_candidates: int = 80) -> list[float]:
    n = len(sorted_vals)
    limit_idx = n - min_tail
    if limit_idx <= 0:
        return [sorted_vals[0]]
    # Unique candidate values up to limit_idx
    uniq = sorted(set(sorted_vals[: limit_idx + 1]))
    if len(uniq) <= max_candidates:
        return uniq
    # Subsample evenly across index positions
    idxs = [round(k * (len(uniq) - 1) / (max_candidates - 1)) for k in range(max_candidates)]
    return sorted(set(uniq[i] for i in idxs))


def _lower_bound(sorted_vals: Sequence[float], x: float) -> int:
    lo, hi = 0, len(sorted_vals)
    while lo < hi:
        mid = (lo + hi) // 2
        if sorted_vals[mid] < x:
            lo = mid + 1
        else:
            hi = mid
    return lo


def find_best_xmin(
    sorted_vals: Sequence[float],
    discrete: bool = False,
    min_tail: int = 30,
    max_candidates: int = 80,
) -> dict[str, Any]:
    n = len(sorted_vals)
    eff_min_tail = min(min_tail, max(10, n // 3))
    cands = _candidate_xmins(sorted_vals, eff_min_tail, max_candidates=max_candidates)
    best = None
    for xm in cands:
        idx = _lower_bound(sorted_vals, xm)
        tail = sorted_vals[idx:]
        if len(tail) < eff_min_tail:
            continue
        if discrete:
            alpha, se, d = fit_discrete_at_xmin(tail, xm)
        else:
            alpha, se, d = fit_continuous_at_xmin(tail, xm)
        if best is None or d < best["ks_d"]:
            best = {"xmin": xm, "alpha": alpha, "alpha_se": se, "ks_d": d, "n_tail": len(tail), "idx": idx}
    if best is None:
        alpha, se, d = (fit_discrete_at_xmin if discrete else fit_continuous_at_xmin)(sorted_vals, sorted_vals[0])
        best = {"xmin": sorted_vals[0], "alpha": alpha, "alpha_se": se, "ks_d": d, "n_tail": n, "idx": 0}
    return best


# ---------------------------------------------------------------------------
# Semi-parametric KS bootstrap (CSN 2009)
# ---------------------------------------------------------------------------

def _bootstrap_chunk(args: tuple) -> int:
    sorted_vals, head_vals, xmin, alpha, discrete, min_tail, n_reps, seed, max_cands = args
    rng = random.Random(seed)
    n = len(sorted_vals)
    n_tail = n - len(head_vals)
    p_tail = n_tail / n
    _, _, emp_d = (fit_discrete_at_xmin if discrete else fit_continuous_at_xmin)(
        sorted_vals[len(head_vals):], xmin
    )
    n_head = len(head_vals)
    inv_exp = -1.0 / (alpha - 1.0)
    ge_count = 0
    for _ in range(n_reps):
        syn = []
        for _j in range(n):
            if n_head > 0 and rng.random() > p_tail:
                syn.append(head_vals[rng.randrange(n_head)])
            else:
                u = rng.random()
                if u < 1e-12:
                    u = 1e-12
                if discrete:
                    v = math.floor((xmin - 0.5) * ((1.0 - u) ** inv_exp) + 0.5)
                    if v < xmin:
                        v = xmin
                    syn.append(float(v))
                else:
                    syn.append(xmin * ((1.0 - u) ** inv_exp))
        syn.sort()
        fit = find_best_xmin(syn, discrete=discrete, min_tail=min_tail, max_candidates=max_cands)
        if fit["ks_d"] >= emp_d:
            ge_count += 1
    return ge_count


def ks_bootstrap_p(
    sorted_vals: Sequence[float],
    xmin: float,
    alpha: float,
    emp_d: float,
    discrete: bool = False,
    min_tail: int = 30,
    n_boot: int = 300,
    seed: int = 42,
    max_workers: int = 1,
) -> float:
    if alpha <= 1.02 or n_boot <= 0:
        return 0.0
    idx = _lower_bound(sorted_vals, xmin)
    head_vals = list(sorted_vals[:idx])
    max_cands = 45 if len(sorted_vals) > 500 else 55
    if max_workers > 1 and n_boot >= 120:
        per = n_boot // max_workers
        chunks = []
        rem = n_boot
        for w in range(max_workers):
            reps = per + (1 if w < n_boot % max_workers else 0)
            rem -= reps
            chunks.append((list(sorted_vals), head_vals, xmin, alpha, discrete, min_tail, reps, seed + 1009 * (w + 1), max_cands))
        with ProcessPoolExecutor(max_workers=max_workers) as ex:
            ge = sum(ex.map(_bootstrap_chunk, chunks))
    else:
        ge = _bootstrap_chunk((list(sorted_vals), head_vals, xmin, alpha, discrete, min_tail, n_boot, seed, max_cands))
    return ge / n_boot


# ---------------------------------------------------------------------------
# Vuong (1989) LLR tests against alternative tail distributions
# ---------------------------------------------------------------------------

def _vuong_result(ll_pl: Sequence[float], ll_alt: Sequence[float], alt_params: dict[str, Any]) -> dict[str, Any]:
    n = len(ll_pl)
    if n < 3:
        return {"R": 0.0, "R_norm": 0.0, "p": 1.0, "preferred": "inconclusive", "params": alt_params}
    diffs = [a - b for a, b in zip(ll_pl, ll_alt)]
    r_total = sum(diffs)
    mean_d = r_total / n
    var_d = sum((d - mean_d) ** 2 for d in diffs) / (n - 1)
    if var_d <= 1e-18:
        return {"R": r_total, "R_norm": 0.0, "p": 1.0, "preferred": "inconclusive", "params": alt_params}
    r_norm = r_total / (math.sqrt(n) * math.sqrt(var_d))
    p = erfc_two_sided_p(r_norm)
    if p < 0.10:
        pref = "power_law" if r_norm > 0 else "alternative"
    else:
        pref = "inconclusive"
    return {
        "R": round(r_total, 4),
        "R_norm": round(r_norm, 4),
        "p": round(p, 5),
        "preferred": pref,
        "params": alt_params,
    }


def _pl_log_liks(tail: Sequence[float], xmin: float, alpha: float, discrete: bool) -> list[float]:
    if discrete:
        log_z = math.log(hurwitz_zeta(alpha, xmin))
        return [-alpha * math.log(x) - log_z for x in tail]
    c = math.log(alpha - 1.0) - math.log(xmin)
    return [c - alpha * math.log(x / xmin) for x in tail]


def _exp_log_liks(tail: Sequence[float], xmin: float, discrete: bool) -> tuple[list[float], dict[str, float]]:
    n = len(tail)
    mean_excess = sum(x - xmin for x in tail) / n
    lam = 1.0 / max(mean_excess, 1e-9)
    if discrete:
        # P(X=k) = (1 - e^-lam) e^(-lam*(k - xmin))
        # Exact MLE: 1 / (e^lam - 1) = mean_excess => lam = ln(1 + 1/mean_excess)
        if mean_excess > 1e-9:
            lam = math.log(1.0 + 1.0 / mean_excess)
        else:
            lam = 50.0
        log_c = math.log(max(1.0 - math.exp(-lam), 1e-300))
        lls = [log_c - lam * (x - xmin) for x in tail]
    else:
        log_lam = math.log(lam)
        lls = [log_lam - lam * (x - xmin) for x in tail]
    return lls, {"lambda": round(lam, 6)}


def _lognormal_log_liks(tail: Sequence[float], xmin: float, discrete: bool) -> tuple[list[float], dict[str, float]]:
    """Truncated lognormal MLE on tail >= xmin."""
    n = len(tail)
    logs = [math.log(x) for x in tail]
    mu0 = sum(logs) / n
    var0 = sum((y - mu0) ** 2 for y in logs) / n
    sigma0 = max(math.sqrt(var0), 0.15)
    log_xmin = math.log(xmin - 0.5 if discrete and xmin > 0.5 else xmin)

    def nll(mu: float, log_sig: float) -> float:
        sig = math.exp(log_sig)
        if sig < 0.05 or sig > 25.0:
            return 1e30
        z_min = (log_xmin - mu) / sig
        sf = norm_sf(z_min)
        if sf <= 1e-300:
            return 1e30
        inv2s2 = 0.5 / (sig * sig)
        ss = sum((y - mu) ** 2 for y in logs)
        return n * (math.log(sf) + math.log(sig) + LOG_SQRT_2PI) + sum(logs) + ss * inv2s2

    # Un-truncated first guess vs truncated optimization
    mu_hat, log_sig_hat, _ = _nelder_mead_2d(
        nll, mu0, math.log(sigma0), sx=max(0.3, 0.3 * sigma0), sy=0.35, max_iter=180
    )
    sig_hat = math.exp(log_sig_hat)
    z_min = (log_xmin - mu_hat) / sig_hat
    sf = max(norm_sf(z_min), 1e-300)
    if discrete:
        lls = []
        for x in tail:
            lo = (math.log(max(x - 0.5, 1e-9)) - mu_hat) / sig_hat
            hi = (math.log(x + 0.5) - mu_hat) / sig_hat
            if lo > 0.0:
                p_bin = max(norm_sf(lo) - norm_sf(hi), 1e-300)
            else:
                p_bin = max(norm_cdf(hi) - norm_cdf(lo), 1e-300)
            lls.append(math.log(p_bin / sf))
    else:
        c = -math.log(sf) - math.log(sig_hat) - LOG_SQRT_2PI
        inv2s2 = 0.5 / (sig_hat * sig_hat)
        lls = [c - y - ((y - mu_hat) ** 2) * inv2s2 for y in logs]
    return lls, {"mu": round(mu_hat, 5), "sigma": round(sig_hat, 5)}


def _truncated_pl_log_liks(
    tail: Sequence[float], xmin: float, alpha0: float, discrete: bool
) -> tuple[list[float], dict[str, float]]:
    """Exponentially truncated power law p(x) ~ x^{-alpha} e^{-lambda x} on x >= xmin."""
    n = len(tail)
    logs = [math.log(x) for x in tail]
    sum_logs = sum(logs)
    sum_x = sum(tail)
    max_x = max(tail)
    lam0 = max(1e-7, 1.0 / (max_x * 1.5))

    def norm_log(a: float, lam: float) -> float:
        s = 1.0 - a
        if discrete:
            # Fast tail approximation for discrete truncated PL when xmin >= 15
            if xmin >= 15.0:
                return log_upper_incomplete_gamma(s, lam * (xmin - 0.5)) - s * math.log(lam)
            # Direct sum for initial terms + integral tail
            acc = 0.0
            k_terms = 40
            for k in range(k_terms):
                xk = xmin + k
                val = -a * math.log(xk) - lam * xk
                if val > -700:
                    acc += math.exp(val)
            x_cut = xmin + k_terms - 0.5
            lg_rem = log_upper_incomplete_gamma(s, lam * x_cut) - s * math.log(lam)
            if acc <= 0.0:
                return lg_rem
            la = math.log(acc)
            hi, lo = (la, lg_rem) if la >= lg_rem else (lg_rem, la)
            return hi + math.log1p(math.exp(lo - hi))
        return log_upper_incomplete_gamma(s, lam * xmin) - s * math.log(lam)

    def nll(a: float, log_lam: float) -> float:
        if a < -0.5 or a > 8.0 or log_lam < -28.0 or log_lam > 4.0:
            return 1e30
        lam = math.exp(log_lam)
        try:
            lnz = norm_log(a, lam)
        except Exception:
            return 1e30
        if not math.isfinite(lnz):
            return 1e30
        return n * lnz + a * sum_logs + lam * sum_x

    a_init = min(max(alpha0 - 0.25, 0.2), 5.0)
    a_hat, log_lam_hat, _ = _nelder_mead_2d(
        nll, a_init, math.log(lam0), sx=0.35, sy=1.2, max_iter=180
    )
    lam_hat = math.exp(log_lam_hat)
    lnz = norm_log(a_hat, lam_hat)
    lls = [-a_hat * y - lam_hat * x - lnz for x, y in zip(tail, logs)]
    return lls, {"alpha": round(a_hat, 5), "lambda": round(lam_hat, 8)}


def _stretched_exp_log_liks(tail: Sequence[float], xmin: float, discrete: bool) -> tuple[list[float], dict[str, float]]:
    """Truncated stretched exponential (Weibull) on x >= xmin."""
    n = len(tail)
    mean_x = sum(tail) / n
    lam0 = 1.0 / max(mean_x, 1e-9)

    def nll(log_lam: float, log_beta: float) -> float:
        if log_beta < -2.3 or log_beta > 1.6 or log_lam < -30.0 or log_lam > 10.0:
            return 1e30
        lam = math.exp(log_lam)
        beta = math.exp(log_beta)
        x_base = max(xmin - 0.5, 1e-9) if discrete else xmin
        c_min = (lam * x_base) ** beta
        s1 = 0.0
        s2 = 0.0
        for x in tail:
            lx = lam * x
            s1 += math.log(lx)
            s2 += lx ** beta
        return -n * (math.log(beta) + math.log(lam) + c_min) - (beta - 1.0) * s1 + s2

    log_lam_hat, log_beta_hat, _ = _nelder_mead_2d(
        nll, math.log(lam0), math.log(0.5), sx=1.0, sy=0.45, max_iter=180
    )
    lam_hat = math.exp(log_lam_hat)
    beta_hat = math.exp(log_beta_hat)
    x_base = max(xmin - 0.5, 1e-9) if discrete else xmin
    c_min = (lam_hat * x_base) ** beta_hat
    if discrete:
        lls = []
        for x in tail:
            p_lo = math.exp(-((lam_hat * max(x - 0.5, 1e-9)) ** beta_hat) + c_min)
            p_hi = math.exp(-((lam_hat * (x + 0.5)) ** beta_hat) + c_min)
            lls.append(math.log(max(p_lo - p_hi, 1e-300)))
    else:
        c = math.log(beta_hat) + math.log(lam_hat) + c_min
        lls = [c + (beta_hat - 1.0) * math.log(lam_hat * x) - ((lam_hat * x) ** beta_hat) for x in tail]
    return lls, {"lambda": round(lam_hat, 8), "beta": round(beta_hat, 5)}


def _nested_lrt_result(ll_pl: Sequence[float], ll_alt: Sequence[float], alt_params: dict[str, Any]) -> dict[str, Any]:
    """Nested likelihood ratio test (CSN 2009 Appendix C): PL (lambda=0) vs Truncated PL.

    Because PL is nested inside Truncated PL with 1 extra parameter (lambda >= 0),
    under H0: -2 * (ll_PL - ll_TPL) ~ 0.5 * delta(0) + 0.5 * chi2(df=1).
    """
    n = len(ll_pl)
    r_total = sum(a - b for a, b in zip(ll_pl, ll_alt))
    if n < 3:
        return {"R": 0.0, "R_norm": 0.0, "p": 1.0, "preferred": "inconclusive", "params": alt_params}
    # If numerical tolerance leaves r_total >= 0, PL is at least as good
    if r_total >= -1e-6:
        return {"R": round(r_total, 4), "R_norm": 0.0, "p": 1.0, "preferred": "inconclusive", "params": alt_params}
    lr_stat = max(0.0, -2.0 * r_total)
    # One-sided boundary chi2_1 p-value: P(Z >= sqrt(lr_stat)) = 0.5 * erfc(sqrt(lr_stat / 2))
    # Multiply by 2 for conservative two-sided comparison threshold compatibility, or use standard boundary p:
    p_chi2 = 0.5 * math.erfc(math.sqrt(lr_stat / 2.0))
    # Require both p < 0.05 (chi2_1 boundary) and non-trivial deviance gain (-R > 1.92)
    pref = "alternative" if (p_chi2 < 0.05 and -r_total > 1.92) else "inconclusive"
    return {
        "R": round(r_total, 4),
        "R_norm": round(-math.sqrt(lr_stat), 4),
        "p": round(p_chi2, 5),
        "preferred": pref,
        "params": alt_params,
    }


def compare_distributions(tail: Sequence[float], xmin: float, alpha: float, discrete: bool) -> dict[str, Any]:
    ll_pl = _pl_log_liks(tail, xmin, alpha, discrete)
    ll_ln, p_ln = _lognormal_log_liks(tail, xmin, discrete)
    ll_exp, p_exp = _exp_log_liks(tail, xmin, discrete)
    ll_tpl, p_tpl = _truncated_pl_log_liks(tail, xmin, alpha, discrete)
    ll_se, p_se = _stretched_exp_log_liks(tail, xmin, discrete)
    return {
        "lognormal": _vuong_result(ll_pl, ll_ln, p_ln),
        "exponential": _vuong_result(ll_pl, ll_exp, p_exp),
        "truncated_pl": _nested_lrt_result(ll_pl, ll_tpl, p_tpl),
        "stretched_exp": _vuong_result(ll_pl, ll_se, p_se),
    }


# ---------------------------------------------------------------------------
# Diagnostics: Hill plot, CCDF curves, Lorenz, Gini, Palma, HHI, Verdict
# ---------------------------------------------------------------------------

def hill_plot(sorted_vals: Sequence[float], n_points: int = 24) -> list[dict[str, float]]:
    """Compute Hill tail-index alpha(k) = 1 + k / sum_{i=1}^k ln(x_(i)/x_(k+1))."""
    n = len(sorted_vals)
    if n < 12:
        return []
    desc = list(reversed(sorted_vals))  # descending
    k_min = max(8, int(0.02 * n))
    k_max = max(k_min + 2, min(n - 1, int(0.65 * n)))
    if k_max <= k_min:
        return []
    ks = sorted(set(
        max(k_min, min(k_max, round(math.exp(math.log(k_min) + i * (math.log(k_max) - math.log(k_min)) / (n_points - 1)))))
        for i in range(n_points)
    ))
    log_desc = [math.log(x) for x in desc]
    prefix = [0.0]
    for lv in log_desc:
        prefix.append(prefix[-1] + lv)
    out = []
    for k in ks:
        ref = log_desc[k]  # x_(k+1)
        denom = prefix[k] - k * ref
        if denom <= 1e-12:
            continue
        a = 1.0 + k / denom
        se = (a - 1.0) / math.sqrt(k)
        out.append({
            "k": k,
            "xmin": round(desc[k], 6),
            "alpha": round(a, 4),
            "se": round(se, 4),
            "lo": round(max(1.0, a - 1.96 * se), 4),
            "hi": round(min(12.0, a + 1.96 * se), 4),
        })
    return out


def concentration_metrics(sorted_vals: Sequence[float], n_lorenz: int = 40) -> dict[str, Any]:
    """Compute Gini, Lorenz curve, top-share ladder, Palma ratio, and HHI."""
    n = len(sorted_vals)
    total = sum(sorted_vals)
    if n == 0 or total <= 0:
        return {
            "gini": 0.0, "palma": 0.0, "hhi": 0.0,
            "top_shares": {"0.1%": 0.0, "1%": 0.0, "5%": 0.0, "10%": 0.0, "20%": 0.0},
            "lorenz_points": [[0.0, 0.0], [1.0, 1.0]],
        }
    prefix = [0.0]
    for v in sorted_vals:
        prefix.append(prefix[-1] + v)
    # Exact Gini for sorted non-negative values
    weighted = sum((2 * (i + 1) - n - 1) * v for i, v in enumerate(sorted_vals))
    gini = max(0.0, min(1.0, weighted / (n * total)))
    hhi = sum((v / total) ** 2 for v in sorted_vals)

    def top_share(frac: float) -> float:
        k = max(1, math.ceil(n * frac))
        return (prefix[n] - prefix[n - k]) / total

    def bottom_share(frac: float) -> float:
        k = max(1, round(n * frac))
        return prefix[k] / total

    b40 = bottom_share(0.40)
    t10 = top_share(0.10)
    palma = t10 / b40 if b40 > 1e-9 else None

    lorenz = [[0.0, 0.0]]
    for j in range(1, n_lorenz):
        p = j / n_lorenz
        idx = min(n, round(p * n))
        lorenz.append([round(idx / n, 4), round(prefix[idx] / total, 5)])
    lorenz.append([1.0, 1.0])
    return {
        "gini": round(gini, 4),
        "palma": round(palma, 3) if palma is not None else None,
        "hhi": round(hhi, 5),
        "top_shares": {
            "0.1%": round(top_share(0.001) * 100, 2),
            "1%": round(top_share(0.01) * 100, 2),
            "5%": round(top_share(0.05) * 100, 2),
            "10%": round(t10 * 100, 2),
            "20%": round(top_share(0.20) * 100, 2),
        },
        "lorenz_points": lorenz,
    }


def ccdf_curve_points(
    sorted_vals: Sequence[float],
    xmin: float,
    alpha: float,
    vuong: dict[str, Any],
    discrete: bool = False,
    max_points: int = 85,
) -> list[dict[str, float]]:
    """Log-spaced empirical CCDF points with fitted PL, Lognormal, and Exponential overlays."""
    n = len(sorted_vals)
    idx_tail = _lower_bound(sorted_vals, xmin)
    p_tail = (n - idx_tail) / n
    uniq = sorted(set(sorted_vals))
    if len(uniq) > max_points:
        idxs = sorted(set(round(i * (len(uniq) - 1) / (max_points - 1)) for i in range(max_points)))
        # Ensure xmin and max are included
        sample_x = sorted(set([uniq[i] for i in idxs] + [xmin, uniq[-1]]))
    else:
        sample_x = uniq

    ln_p = vuong["lognormal"]["params"]
    exp_p = vuong["exponential"]["params"]
    ln_mu, ln_sig = ln_p["mu"], ln_p["sigma"]
    exp_lam = exp_p["lambda"]
    log_xmin = math.log(xmin - 0.5 if discrete and xmin > 0.5 else xmin)
    sf_ln_min = max(norm_sf((log_xmin - ln_mu) / ln_sig), 1e-300)

    points = []
    for x in sample_x:
        i = _lower_bound(sorted_vals, x)
        emp_ccdf = (n - i) / n
        if emp_ccdf <= 0:
            continue
        pt: dict[str, float] = {"x": round(x, 6), "emp": round(emp_ccdf, 6)}
        if x >= xmin:
            if discrete:
                pt["pl"] = round(min(1.0, p_tail * ((x - 0.5) / (xmin - 0.5)) ** (1.0 - alpha)), 6)
            else:
                pt["pl"] = round(min(1.0, p_tail * ((x / xmin) ** (1.0 - alpha))), 6)
            ln_sf = norm_sf((math.log(max(x - 0.5 if discrete else x, 1e-9)) - ln_mu) / ln_sig)
            pt["ln"] = round(max(1e-9, min(1.0, p_tail * ln_sf / sf_ln_min)), 6)
            pt["exp"] = round(max(1e-9, min(1.0, p_tail * math.exp(-exp_lam * (x - xmin)))), 6)
        points.append(pt)
    return points


def moment_regime(alpha: float) -> str:
    if alpha <= 2.0:
        return "infinite-mean"
    if alpha <= 3.0:
        return "infinite-variance"
    return "finite-variance"


def classify_verdict(ks_p: float, vuong: dict[str, Any], n_tail: int, alpha: float, tail_fraction: float = 1.0) -> str:
    """5-tier honest statistical verdict following CSN (2009) & Vuong (1989)."""
    if alpha > 4.5 or (alpha > 3.8 and vuong["exponential"]["preferred"] != "power_law"):
        return "rejected-non-power-law"
    if ks_p < 0.05:
        if vuong["lognormal"]["preferred"] == "alternative":
            return "lognormal-preferred"
        if vuong["truncated_pl"]["preferred"] == "alternative":
            return "truncated-power-law"
        return "rejected-non-power-law"
    # ks_p >= 0.05: check alternative comparisons
    if vuong["exponential"]["preferred"] == "alternative":
        return "rejected-non-power-law"
    if vuong["truncated_pl"]["preferred"] == "alternative":
        return "truncated-power-law"
    if vuong["lognormal"]["preferred"] == "alternative":
        return "lognormal-preferred"
    if (
        ks_p >= 0.10
        and n_tail >= 35
        and tail_fraction >= 0.05
        and vuong["exponential"]["preferred"] == "power_law"
        and vuong["lognormal"]["preferred"] == "power_law"
    ):
        return "strong-power-law"
    if ks_p >= 0.10 and (vuong["exponential"]["preferred"] == "power_law" or tail_fraction >= 0.12):
        return "plausible-contested"
    if ks_p >= 0.10 and n_tail >= 25 and alpha <= 3.5:
        return "plausible-contested"
    return "rejected-non-power-law"


def analyze_series(
    values: Sequence[float],
    discrete: bool = False,
    min_tail: int = 30,
    n_boot: int = 300,
    seed: int = 42,
    max_workers: int = 1,
    max_sample_for_boot: int = 2500,
) -> dict[str, Any]:
    """Run full CSN + Vuong + diagnostic suite on a positive numeric series."""
    clean = sorted(float(v) for v in values if v is not None and math.isfinite(float(v)) and float(v) > 0.0)
    n_total = len(clean)
    if n_total < 15:
        raise ValueError(f"Need at least 15 positive values, got {n_total}")

    eff_min_tail = min_tail if n_total >= 100 else max(15, min(min_tail, n_total // 2))
    best = find_best_xmin(clean, discrete=discrete, min_tail=eff_min_tail, max_candidates=90)
    xmin = best["xmin"]
    alpha = best["alpha"]
    se = best["alpha_se"]
    ks_d = best["ks_d"]
    tail = clean[best["idx"]:]
    n_tail = len(tail)

    vuong = compare_distributions(tail, xmin, alpha, discrete=discrete)

    # For huge series (>2500), subsample deterministically for bootstrap timing while keeping exact full-data fit
    if n_total > max_sample_for_boot:
        rng = random.Random(seed)
        boot_vals = sorted(rng.sample(clean, max_sample_for_boot))
        b_fit = find_best_xmin(boot_vals, discrete=discrete, min_tail=eff_min_tail, max_candidates=50)
        ks_p = ks_bootstrap_p(
            boot_vals, b_fit["xmin"], b_fit["alpha"], b_fit["ks_d"],
            discrete=discrete, min_tail=eff_min_tail, n_boot=n_boot, seed=seed, max_workers=max_workers,
        )
    else:
        ks_p = ks_bootstrap_p(
            clean, xmin, alpha, ks_d,
            discrete=discrete, min_tail=eff_min_tail, n_boot=n_boot, seed=seed, max_workers=max_workers,
        )

    conc = concentration_metrics(clean)
    hill = hill_plot(clean)
    ccdf = ccdf_curve_points(clean, xmin, alpha, vuong, discrete=discrete)
    zipf_s = (1.0 / (alpha - 1.0)) if alpha > 1.05 else None
    regime = moment_regime(alpha)
    verdict = classify_verdict(ks_p, vuong, n_tail, alpha, tail_fraction=n_tail / n_total)

    return {
        "n_total": n_total,
        "n_tail": n_tail,
        "tail_fraction": round(n_tail / n_total, 4),
        "xmin": round(xmin, 6),
        "alpha": round(alpha, 4),
        "alpha_se": round(best["alpha_se"], 4),
        "ks_d": round(ks_d, 5),
        "ks_p": round(ks_p, 4),
        "n_boot": n_boot,
        "zipf_s": round(zipf_s, 4) if zipf_s is not None else None,
        "moment_regime": regime,
        "verdict": verdict,
        "vuong": vuong,
        "gini": conc["gini"],
        "palma": conc["palma"],
        "hhi": conc["hhi"],
        "top_shares": conc["top_shares"],
        "lorenz_points": conc["lorenz_points"],
        "hill_points": hill,
        "ccdf_points": ccdf,
    }


def analyze_binned_table(
    edges: Sequence[float],
    counts: Sequence[float],
    min_bins_tail: int = 3,
    n_boot: int = 250,
    seed: int = 42,
) -> dict[str, Any]:
    """Virkar & Clauset (2014) binned power-law MLE for official bracket tables.

    edges: length M+1 strictly increasing positive boundaries [b_0, b_1, ..., b_M]
           (use None or math.inf as last edge for open-ended top bracket).
    counts: length M non-negative bin counts.
    """
    m = len(counts)
    if len(edges) != m + 1 or m < min_bins_tail:
        raise ValueError("edges must have len(counts)+1 and at least min_bins_tail bins")
    clean_edges = [float("inf") if e is None else float(e) for e in edges]
    clean_counts = [max(0.0, float(c)) for c in counts]
    n_total = int(round(sum(clean_counts)))

    def fit_from(start_bin: int) -> tuple[float, float, float, int]:
        bmin = clean_edges[start_bin]
        tail_c = clean_counts[start_bin:]
        n_t = sum(tail_c)
        if n_t < 10 or bmin <= 0:
            return 2.0, 1.0, 1.0, int(round(n_t))

        def nll(a: float) -> float:
            if a <= 1.02 or a > 12.0:
                return 1e30
            exp = 1.0 - a
            ll = 0.0
            for j, c in enumerate(tail_c):
                if c <= 0:
                    continue
                lo = clean_edges[start_bin + j]
                hi = clean_edges[start_bin + j + 1]
                p_lo = (lo / bmin) ** exp
                p_hi = 0.0 if math.isinf(hi) else (hi / bmin) ** exp
                prob = p_lo - p_hi
                if prob <= 1e-300:
                    return 1e30
                ll += c * math.log(prob)
            return -ll

        a_hat, _ = _golden_section_min(nll, 1.05, 8.0, tol=1e-6, max_iter=70)
        # Approximate Fisher-info SE via finite difference
        h = 1e-3
        d2 = (nll(a_hat + h) - 2.0 * nll(a_hat) + nll(a_hat - h)) / (h * h)
        se = 1.0 / math.sqrt(d2) if d2 > 1e-6 else (a_hat - 1.0) / math.sqrt(n_t)

        # Binned KS distance across tail bin boundaries
        cum_emp = 0.0
        d = 0.0
        exp = 1.0 - a_hat
        for j in range(len(tail_c) - 1):
            cum_emp += tail_c[j] / n_t
            hi = clean_edges[start_bin + j + 1]
            cdf_m = 1.0 - (hi / bmin) ** exp
            d = max(d, abs(cum_emp - cdf_m))
        return a_hat, se, d, int(round(n_t))

    best = None
    for s in range(0, m - min_bins_tail + 1):
        a, se, d, n_t = fit_from(s)
        if best is None or d < best["ks_d"]:
            best = {"start": s, "xmin": clean_edges[s], "alpha": a, "alpha_se": se, "ks_d": d, "n_tail": n_t}

    assert best is not None
    # Binned parametric KS bootstrap on tail bins
    rng = random.Random(seed)
    s0 = best["start"]
    bmin = best["xmin"]
    tail_edges = clean_edges[s0:]
    a0 = best["alpha"]
    n_t = max(1, best["n_tail"])
    # Cap multinomial draw scale for speed when official census N is millions
    draw_n = min(n_t, 50000)
    probs = []
    for j in range(len(tail_edges) - 1):
        p_lo = (tail_edges[j] / bmin) ** (1.0 - a0)
        p_hi = 0.0 if math.isinf(tail_edges[j + 1]) else (tail_edges[j + 1] / bmin) ** (1.0 - a0)
        probs.append(max(0.0, p_lo - p_hi))
    p_sum = sum(probs)
    probs = [p / p_sum for p in probs]
    cdf_probs = []
    acc = 0.0
    for p in probs:
        acc += p
        cdf_probs.append(acc)

    ge = 0
    for _ in range(n_boot):
        sim_counts = [0.0] * len(probs)
        for _k in range(min(draw_n, 4000)):
            u = rng.random()
            for j, cp in enumerate(cdf_probs):
                if u <= cp:
                    sim_counts[j] += 1.0
                    break
        sim_tot = sum(sim_counts) or 1.0
        # Fit alpha quickly on simulated bin counts
        def sim_nll(a: float) -> float:
            exp = 1.0 - a
            ll = 0.0
            for j, c in enumerate(sim_counts):
                if c <= 0:
                    continue
                p_lo = (tail_edges[j] / bmin) ** exp
                p_hi = 0.0 if math.isinf(tail_edges[j + 1]) else (tail_edges[j + 1] / bmin) ** exp
                pr = p_lo - p_hi
                if pr <= 1e-300:
                    return 1e30
                ll += c * math.log(pr)
            return -ll

        a_sim, _ = _golden_section_min(sim_nll, 1.05, 8.0, tol=1e-4, max_iter=30)
        cum = 0.0
        ds = 0.0
        for j in range(len(probs) - 1):
            cum += sim_counts[j] / sim_tot
            ds = max(ds, abs(cum - (1.0 - (tail_edges[j + 1] / bmin) ** (1.0 - a_sim))))
        if ds >= best["ks_d"]:
            ge += 1
    ks_p = ge / n_boot if n_boot > 0 else 0.0

    # Empirical CCDF at bin lower edges
    ccdf = []
    cum = 0.0
    for j in range(m):
        emp = (n_total - cum) / n_total
        pt: dict[str, float] = {"x": round(clean_edges[j], 6), "emp": round(emp, 6)}
        if j >= s0:
            p_tail = (n_total - sum(clean_counts[:s0])) / n_total
            pt["pl"] = round(min(1.0, p_tail * (clean_edges[j] / bmin) ** (1.0 - a0)), 6)
        ccdf.append(pt)
        cum += clean_counts[j]

    # Lorenz & Gini from bin midpoints (open top bracket estimated via Pareto mean if alpha > 2 else 2.2x edge)
    mids = []
    for j in range(m):
        lo = clean_edges[j]
        hi = clean_edges[j + 1]
        if math.isinf(hi):
            mid = lo * (a0 - 1.0) / (a0 - 2.0) if a0 > 2.15 else lo * 2.5
        else:
            mid = math.sqrt(lo * hi) if lo > 0 else 0.5 * hi
        mids.append(mid)
    tot_mass = sum(c * md for c, md in zip(clean_counts, mids)) or 1.0
    lorenz = [[0.0, 0.0]]
    cum_p = 0.0
    cum_w = 0.0
    gini_area = 0.0
    for c, md in zip(clean_counts, mids):
        dp = c / n_total
        dw = (c * md) / tot_mass
        prev_w = cum_w
        cum_p += dp
        cum_w += dw
        gini_area += 0.5 * (prev_w + cum_w) * dp
        lorenz.append([round(cum_p, 4), round(cum_w, 5)])
    gini = max(0.0, min(1.0, 1.0 - 2.0 * gini_area))

    def approx_top_share(frac: float) -> float:
        target = 1.0 - frac
        for j in range(len(lorenz) - 1):
            p0, w0 = lorenz[j]
            p1, w1 = lorenz[j + 1]
            if p0 <= target <= p1:
                t = (target - p0) / (p1 - p0) if p1 > p0 else 0.0
                return (1.0 - (w0 + t * (w1 - w0))) * 100.0
        return 0.0

    # Binned Vuong approximation vs lognormal on bin probabilities
    ll_pl_b, ll_ln_b = 0.0, 0.0
    log_mids = [math.log(md) for md in mids[s0:]]
    n_tb = sum(clean_counts[s0:]) or 1.0
    mu = sum(c * lm for c, lm in zip(clean_counts[s0:], log_mids)) / n_tb
    sig = max(math.sqrt(sum(c * (lm - mu) ** 2 for c, lm in zip(clean_counts[s0:], log_mids)) / n_tb), 0.15)
    sf_m = max(norm_sf((math.log(bmin) - mu) / sig), 1e-300)
    diffs_w = []
    for j in range(s0, m):
        c = clean_counts[j]
        if c <= 0:
            continue
        lo, hi = clean_edges[j], clean_edges[j + 1]
        p_pl = max((lo / bmin) ** (1.0 - a0) - (0.0 if math.isinf(hi) else (hi / bmin) ** (1.0 - a0)), 1e-300)
        p_ln = max((norm_sf((math.log(lo) - mu) / sig) - (0.0 if math.isinf(hi) else norm_sf((math.log(hi) - mu) / sig))) / sf_m, 1e-300)
        d = math.log(p_pl) - math.log(p_ln)
        ll_pl_b += c * math.log(p_pl)
        ll_ln_b += c * math.log(p_ln)
        diffs_w.append((c, d))
    r_tot = ll_pl_b - ll_ln_b
    md_d = r_tot / n_tb
    var_d = sum(c * (d - md_d) ** 2 for c, d in diffs_w) / n_tb
    r_norm = r_tot / (math.sqrt(n_tb) * math.sqrt(var_d)) if var_d > 1e-18 else 0.0
    p_v = erfc_two_sided_p(r_norm)
    pref_ln = "power_law" if (p_v < 0.10 and r_norm > 0) else ("alternative" if (p_v < 0.10 and r_norm < 0) else "inconclusive")

    verdict = "plausible-contested" if ks_p >= 0.10 else ("lognormal-preferred" if pref_ln == "alternative" else "rejected-non-power-law")
    if ks_p >= 0.10 and pref_ln == "power_law":
        verdict = "strong-power-law"

    b40_w = 0.0
    for j in range(len(lorenz) - 1):
        p0, w0 = lorenz[j]
        p1, w1 = lorenz[j + 1]
        if p0 <= 0.40 <= p1:
            t = (0.40 - p0) / (p1 - p0) if p1 > p0 else 0.0
            b40_w = w0 + t * (w1 - w0)
            break
    t10_w = approx_top_share(0.10) / 100.0
    palma = round(t10_w / b40_w, 3) if b40_w > 1e-6 else None

    return {
        "n_total": n_total,
        "n_tail": int(round(n_tb)),
        "tail_fraction": round(n_tb / max(1, n_total), 4),
        "xmin": round(bmin, 6),
        "alpha": round(a0, 4),
        "alpha_se": round(best["alpha_se"], 4),
        "ks_d": round(best["ks_d"], 5),
        "ks_p": round(ks_p, 4),
        "n_boot": n_boot,
        "zipf_s": round(1.0 / (a0 - 1.0), 4) if a0 > 1.05 else None,
        "moment_regime": moment_regime(a0),
        "verdict": verdict,
        "vuong": {
            "lognormal": {"R": round(r_tot, 2), "R_norm": round(r_norm, 4), "p": round(p_v, 5), "preferred": pref_ln, "params": {"mu": round(mu, 4), "sigma": round(sig, 4)}},
            "exponential": {"R": 0.0, "R_norm": 0.0, "p": 1.0, "preferred": "inconclusive", "params": {}},
            "truncated_pl": {"R": 0.0, "R_norm": 0.0, "p": 1.0, "preferred": "inconclusive", "params": {}},
            "stretched_exp": {"R": 0.0, "R_norm": 0.0, "p": 1.0, "preferred": "inconclusive", "params": {}},
        },
        "gini": round(gini, 4),
        "palma": palma,
        "hhi": None,
        "top_shares": {
            "0.1%": round(approx_top_share(0.001), 2),
            "1%": round(approx_top_share(0.01), 2),
            "5%": round(approx_top_share(0.05), 2),
            "10%": round(approx_top_share(0.10), 2),
            "20%": round(approx_top_share(0.20), 2),
        },
        "lorenz_points": lorenz,
        "hill_points": [],
        "ccdf_points": ccdf,
    }
