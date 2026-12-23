/* Client-side deterministic statistics & generative simulators (zero network, zero deps). */
(function () {
  "use strict";

  function mulberry32(seed) {
    let a = seed >>> 0;
    return function () {
      a |= 0;
      a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  }

  function randNormal(rng) {
    let u = 0, v = 0;
    while (u === 0) u = rng();
    while (v === 0) v = rng();
    return Math.sqrt(-2.0 * Math.log(u)) * Math.cos(2.0 * Math.PI * v);
  }

  function fitAtXmin(tail, xmin) {
    const n = tail.length;
    if (n < 2 || xmin <= 0) return { alpha: 2, se: 1, ksD: 1 };
    let logSum = 0;
    for (let i = 0; i < n; i++) logSum += Math.log(tail[i] / xmin);
    if (logSum <= 1e-12) return { alpha: 50, se: 50, ksD: 1 };
    const alpha = 1 + n / logSum;
    const se = (alpha - 1) / Math.sqrt(n);
    const invN = 1 / n;
    const negExp = 1 - alpha;
    let d = 0;
    for (let i = 0; i < n; i++) {
      const cdf = 1 - Math.pow(tail[i] / xmin, negExp);
      const d1 = Math.abs((i + 1) * invN - cdf);
      const d2 = Math.abs(i * invN - cdf);
      if (d1 > d) d = d1;
      if (d2 > d) d = d2;
    }
    return { alpha, se, ksD: d };
  }

  function lowerBound(arr, x) {
    let lo = 0, hi = arr.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (arr[mid] < x) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  }

  function analyzeArray(values, minTail = 20) {
    const clean = values.filter((v) => Number.isFinite(v) && v > 0).sort((a, b) => a - b);
    const n = clean.length;
    if (n < 12) return { error: "Need at least 12 positive numbers." };
    const effMin = Math.min(minTail, Math.max(8, Math.floor(n / 3)));
    const uniq = [...new Set(clean.slice(0, Math.max(1, n - effMin + 1)))];
    const maxC = 65;
    let cands = uniq;
    if (uniq.length > maxC) {
      cands = [];
      for (let k = 0; k < maxC; k++) {
        cands.push(uniq[Math.round((k * (uniq.length - 1)) / (maxC - 1))]);
      }
      cands = [...new Set(cands)];
    }
    let best = null;
    for (const xm of cands) {
      const idx = lowerBound(clean, xm);
      const tail = clean.slice(idx);
      if (tail.length < effMin) continue;
      const f = fitAtXmin(tail, xm);
      if (!best || f.ksD < best.ksD) {
        best = { xmin: xm, alpha: f.alpha, se: f.se, ksD: f.ksD, nTail: tail.length, idx };
      }
    }
    if (!best) {
      const f = fitAtXmin(clean, clean[0]);
      best = { xmin: clean[0], alpha: f.alpha, se: f.se, ksD: f.ksD, nTail: n, idx: 0 };
    }

    // Concentration
    const total = clean.reduce((a, b) => a + b, 0);
    const prefix = [0];
    let weighted = 0;
    for (let i = 0; i < n; i++) {
      prefix.push(prefix[i] + clean[i]);
      weighted += (2 * (i + 1) - n - 1) * clean[i];
    }
    const gini = Math.max(0, Math.min(1, weighted / (n * total)));
    const topShare = (frac) => {
      const k = Math.max(1, Math.ceil(n * frac));
      return ((prefix[n] - prefix[n - k]) / total) * 100;
    };

    // Empirical CCDF points + PL fit
    const allUniq = [...new Set(clean)];
    const sample = allUniq.length > 75
      ? Array.from({ length: 75 }, (_, k) => allUniq[Math.round((k * (allUniq.length - 1)) / 74)])
      : allUniq;
    const pTail = best.nTail / n;
    const ccdf = sample.map((x) => {
      const emp = (n - lowerBound(clean, x)) / n;
      const pt = { x, emp };
      if (x >= best.xmin) {
        pt.pl = Math.min(1, pTail * Math.pow(x / best.xmin, 1 - best.alpha));
      }
      return pt;
    });

    // Hill plot
    const desc = clean.slice().reverse();
    const logDesc = desc.map((x) => Math.log(x));
    const lPref = [0];
    for (let i = 0; i < logDesc.length; i++) lPref.push(lPref[i] + logDesc[i]);
    const kMin = Math.max(6, Math.floor(n * 0.03));
    const kMax = Math.max(kMin + 2, Math.min(n - 1, Math.floor(n * 0.65)));
    const hill = [];
    const ks = [...new Set(Array.from({ length: 20 }, (_, i) =>
      Math.round(Math.exp(Math.log(kMin) + (i * (Math.log(kMax) - Math.log(kMin))) / 19))
    ))];
    for (const k of ks) {
      const denom = lPref[k] - k * logDesc[k];
      if (denom <= 1e-12) continue;
      const a = 1 + k / denom;
      const se = (a - 1) / Math.sqrt(k);
      hill.push({ k, xmin: desc[k], alpha: a, lo: Math.max(1, a - 1.96 * se), hi: Math.min(12, a + 1.96 * se) });
    }

    // Lorenz curve
    const lorenz = [[0, 0]];
    for (let j = 1; j < 35; j++) {
      const idx = Math.min(n, Math.round((j / 35) * n));
      lorenz.push([idx / n, prefix[idx] / total]);
    }
    lorenz.push([1, 1]);

    // Quick exponential LLR check
    const tail = clean.slice(best.idx);
    const meanEx = Math.max(1e-9, tail.reduce((a, x) => a + (x - best.xmin), 0) / tail.length);
    const lam = 1 / meanEx;
    const cPl = Math.log(Math.max(1e-9, best.alpha - 1)) - Math.log(best.xmin);
    const diffs = tail.map((x) => (cPl - best.alpha * Math.log(x / best.xmin)) - (Math.log(lam) - lam * (x - best.xmin)));
    const rTot = diffs.reduce((a, b) => a + b, 0);
    const mD = rTot / tail.length;
    const vD = diffs.reduce((a, d) => a + (d - mD) ** 2, 0) / Math.max(1, tail.length - 1);
    const rNormExp = vD > 1e-15 ? rTot / (Math.sqrt(tail.length) * Math.sqrt(vD)) : 0;

    let regime = "finite-variance";
    if (best.alpha <= 2) regime = "infinite-mean";
    else if (best.alpha <= 3) regime = "infinite-variance";

    return {
      nTotal: n,
      nTail: best.nTail,
      xmin: best.xmin,
      alpha: best.alpha,
      alphaSe: best.se,
      ksD: best.ksD,
      rNormExp,
      gini,
      top1: topShare(0.01),
      top10: topShare(0.10),
      top20: topShare(0.20),
      regime,
      zipfS: best.alpha > 1.05 ? 1 / (best.alpha - 1) : null,
      ccdf,
      hill,
      lorenz,
    };
  }

  // ---- Generative mechanism simulators ----
  function simYuleSimon(nSteps, pNew, seed = 7) {
    const rng = mulberry32(seed);
    const counts = [1];
    let total = 1;
    for (let t = 0; t < nSteps; t++) {
      if (rng() < pNew) {
        counts.push(1);
        total += 1;
      } else {
        let r = rng() * total;
        let idx = 0;
        for (; idx < counts.length - 1; idx++) {
          r -= counts[idx];
          if (r <= 0) break;
        }
        counts[idx] += 1;
        total += 1;
      }
    }
    return counts;
  }

  function simKesten(nAgents, steps, sigma, barrier, seed = 11) {
    const rng = mulberry32(seed);
    const x = new Array(nAgents).fill(1.0);
    const mu = -0.005;
    for (let t = 0; t < steps; t++) {
      for (let i = 0; i < nAgents; i++) {
        const g = Math.exp(mu + sigma * randNormal(rng));
        const nxt = x[i] * g + barrier * 0.05;
        x[i] = nxt < barrier ? barrier : nxt;
      }
    }
    return x;
  }

  function simDoublePareto(nSamples, growthRate, deathRate, seed = 13) {
    const rng = mulberry32(seed);
    const out = [];
    for (let i = 0; i < nSamples; i++) {
      const age = -Math.log(Math.max(1e-9, rng())) / Math.max(0.05, deathRate);
      const val = Math.exp(growthRate * age + 0.15 * Math.sqrt(age) * randNormal(rng));
      out.push(val);
    }
    return out;
  }

  function simRosenSuperstar(nAgents, convexity, talentSigma, seed = 17) {
    const rng = mulberry32(seed);
    const out = [];
    for (let i = 0; i < nAgents; i++) {
      const talent = 100 + talentSigma * randNormal(rng);
      const z = (talent - 100) / Math.max(1, talentSigma);
      // Bounded talent maps nonlinearly into reward: exp(convexity * z)
      out.push(Math.max(1, 100 * Math.exp(convexity * z)));
    }
    return out;
  }

  function paretoTopShare(alpha, topFraction) {
    if (alpha <= 2) return 1.0;
    return Math.pow(topFraction, (alpha - 2) / (alpha - 1));
  }

  window.PLStats = {
    analyzeArray,
    simYuleSimon,
    simKesten,
    simDoublePareto,
    simRosenSuperstar,
    paretoTopShare,
    mulberry32,
  };
})();
