/* D3.js v7 Mineral Editorial Chart Gallery for PowerLawAtlas. */
(function () {
  "use strict";

  const DOMAIN_COLORS = {
    wealth: "#B58129",
    land: "#4B7957",
    countries: "#445B7E",
    sports: "#C0553A",
    finance: "#6D5477",
    physics: "#1A6B6D",
    science: "#2D7D8C",
    language: "#7A6A4F",
    culture: "#9B5260",
    law: "#50647A",
    networks: "#3E6B6B",
    methods: "#5E6870",
  };

  const VERDICT_META = {
    "strong-power-law": { label: "Strong PL", cls: "b-strong", color: "#4B7957" },
    "plausible-contested": { label: "Plausible / Contested", cls: "b-plausible", color: "#1A6B6D" },
    "truncated-power-law": { label: "Truncated PL", cls: "b-truncated", color: "#B58129" },
    "lognormal-preferred": { label: "Lognormal Preferred", cls: "b-lognormal", color: "#445B7E" },
    "rejected-non-power-law": { label: "Rejected / Non-PL", cls: "b-rejected", color: "#C0553A" },
  };

  const OVERLAY_PALETTE = ["#1A6B6D", "#C0553A", "#445B7E", "#B58129", "#4B7957", "#6D5477"];

  const tt = document.getElementById("tooltip");
  function showTip(evt, html) {
    tt.innerHTML = html;
    tt.hidden = false;
    const x = Math.min(window.innerWidth - 325, evt.clientX + 14);
    const y = Math.min(window.innerHeight - 160, evt.clientY + 14);
    tt.style.left = Math.max(8, x) + "px";
    tt.style.top = Math.max(8, y) + "px";
  }
  function hideTip() {
    tt.hidden = true;
  }

  function fmtNum(v) {
    if (v === null || v === undefined || !Number.isFinite(v)) return "—";
    if (Math.abs(v) >= 1e9) return (v / 1e9).toFixed(2) + "B";
    if (Math.abs(v) >= 1e6) return (v / 1e6).toFixed(2) + "M";
    if (Math.abs(v) >= 1e4) return (v / 1e3).toFixed(1) + "k";
    if (Math.abs(v) >= 100) return v.toFixed(0);
    if (Math.abs(v) >= 1) return v.toFixed(2);
    return v.toExponential(2);
  }

  // 1. Alpha-Horizon Beeswarm with ±1.96σ whiskers and moment regime bands
  function renderAlphaHorizon(container, datasets, onSelect) {
    d3.select(container).selectAll("*").remove();
    const W = 980, H = 430;
    const m = { t: 28, r: 24, b: 46, l: 118 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const svg = d3.select(container).append("svg").attr("viewBox", `0 0 ${W} ${H}`);
    const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);

    const domains = [...new Set(datasets.map((d) => d.domain))];
    const x = d3.scaleLinear().domain([1.0, 5.2]).range([0, iw]).clamp(true);
    const y = d3.scaleBand().domain(domains).range([0, ih]).padding(0.22);

    // Moment regime background bands
    const bands = [
      { x0: 1.0, x1: 2.0, fill: "#F2DDD6", op: 0.48, lbl: "α ≤ 2 · Infinite Mean" },
      { x0: 2.0, x1: 3.0, fill: "#F2E7CF", op: 0.50, lbl: "2 < α ≤ 3 · Infinite Variance" },
      { x0: 3.0, x1: 5.2, fill: "#DCE8DE", op: 0.40, lbl: "α > 3 · Finite Variance" },
    ];
    bands.forEach((b) => {
      g.append("rect").attr("x", x(b.x0)).attr("y", 0).attr("width", x(b.x1) - x(b.x0)).attr("height", ih)
        .attr("fill", b.fill).attr("opacity", b.op);
      g.append("text").attr("x", (x(b.x0) + x(b.x1)) / 2).attr("y", -10)
        .attr("text-anchor", "middle").attr("font-family", "JetBrains Mono, monospace")
        .attr("font-size", 10.5).attr("font-weight", 600).attr("fill", "#4C5760").text(b.lbl);
    });

    // Zipf reference line α = 2.0
    g.append("line").attr("x1", x(2.0)).attr("x2", x(2.0)).attr("y1", 0).attr("y2", ih)
      .attr("stroke", "#C0553A").attr("stroke-dasharray", "4,3").attr("stroke-width", 1.2);
    g.append("line").attr("x1", x(3.0)).attr("x2", x(3.0)).attr("y1", 0).attr("y2", ih)
      .attr("stroke", "#4B7957").attr("stroke-dasharray", "4,3").attr("stroke-width", 1.2);

    // Grid & axes
    g.append("g").attr("transform", `translate(0,${ih})`).call(d3.axisBottom(x).ticks(9))
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 11);
    g.append("text").attr("x", iw / 2).attr("y", ih + 36).attr("text-anchor", "middle")
      .attr("font-family", "Inter, sans-serif").attr("font-size", 12).attr("fill", "#4C5760")
      .text("Fitted Tail Exponent α (PDF p(x) ∝ x⁻ᵅ; smaller α = heavier tail; capped at 5.2 for display)");

    domains.forEach((dom) => {
      const cy = y(dom) + y.bandwidth() / 2;
      g.append("line").attr("x1", 0).attr("x2", iw).attr("y1", cy).attr("y2", cy)
        .attr("stroke", "#D3CEC2").attr("stroke-width", 1);
      g.append("text").attr("x", -10).attr("y", cy + 4).attr("text-anchor", "end")
        .attr("font-family", "JetBrains Mono, monospace").attr("font-size", 11.5)
        .attr("font-weight", 600).attr("fill", DOMAIN_COLORS[dom] || "#1F272D")
        .text(dom.toUpperCase());
    });

    // Jitter deterministically per domain to avoid overlaps
    const byDom = d3.group(datasets, (d) => d.domain);
    byDom.forEach((list, dom) => {
      list.sort((a, b) => a.alpha - b.alpha);
      list.forEach((d, idx) => {
        const off = ((idx % 5) - 2) * (y.bandwidth() * 0.14);
        const cy = y(dom) + y.bandwidth() / 2 + off;
        const lo = Math.max(1.0, d.alpha - 1.96 * d.alpha_se);
        const hi = Math.min(5.2, d.alpha + 1.96 * d.alpha_se);
        const vm = VERDICT_META[d.verdict] || VERDICT_META["rejected-non-power-law"];
        const r = Math.max(4.5, Math.min(8.5, 3.2 + Math.log10(Math.max(10, d.n_tail)) * 1.4));

        g.append("line").attr("x1", x(lo)).attr("x2", x(hi)).attr("y1", cy).attr("y2", cy)
          .attr("stroke", vm.color).attr("stroke-width", 1.4).attr("opacity", 0.55);

        g.append("circle").attr("cx", x(Math.min(5.2, d.alpha))).attr("cy", cy).attr("r", r)
          .attr("fill", vm.color).attr("stroke", "#F2EFE8").attr("stroke-width", 1.2)
          .style("cursor", "pointer")
          .on("mousemove", (evt) => {
            showTip(evt, `
              <div class="tt-h">${d.domain} · ${vm.label}</div>
              <div class="tt-t">${d.title}</div>
              <div>α = <b>${d.alpha.toFixed(2)} ± ${d.alpha_se.toFixed(2)}</b> · x<sub>min</sub> = ${fmtNum(d.xmin)}</div>
              <div>n<sub>tail</sub> = ${d.n_tail.toLocaleString()} / ${d.n_total.toLocaleString()} · KS p = ${d.ks_p.toFixed(3)}</div>
              <div>Gini = ${d.gini.toFixed(3)} · Top 10% = ${d.top_shares["10%"]}%</div>
            `);
          })
          .on("mouseleave", hideTip)
          .on("click", () => onSelect && onSelect(d.id));
      });
    });
  }

  // 2. Alpha vs Concentration (Top 10% share) scatter
  function renderConcentrationScatter(container, datasets, onSelect) {
    d3.select(container).selectAll("*").remove();
    const W = 540, H = 330;
    const m = { t: 18, r: 18, b: 42, l: 48 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const svg = d3.select(container).append("svg").attr("viewBox", `0 0 ${W} ${H}`);
    const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);

    const x = d3.scaleLinear().domain([1.0, 4.8]).range([0, iw]).clamp(true);
    const y = d3.scaleLinear().domain([0, 100]).range([ih, 0]);

    // Theoretical pure Pareto Top-10% share curve W(0.1) = 0.1^((alpha-2)/(alpha-1))
    const curvePts = d3.range(2.01, 4.8, 0.04).map((a) => ({
      a, s: Math.min(100, 100 * Math.pow(0.1, (a - 2) / (a - 1))),
    }));
    g.append("path").datum(curvePts)
      .attr("fill", "none").attr("stroke", "#2A343B").attr("stroke-dasharray", "4,3").attr("stroke-width", 1.3).attr("opacity", 0.55)
      .attr("d", d3.line().x((d) => x(d.a)).y((d) => y(d.s)));
    g.append("text").attr("x", x(2.75)).attr("y", y(32)).attr("font-family", "JetBrains Mono, monospace")
      .attr("font-size", 9.5).attr("fill", "#4C5760").text("pure Pareto curve");

    g.append("g").attr("transform", `translate(0,${ih})`).call(d3.axisBottom(x).ticks(7))
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 10.5);
    g.append("g").call(d3.axisLeft(y).ticks(5).tickFormat((d) => d + "%"))
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 10.5);
    g.append("text").attr("x", iw / 2).attr("y", ih + 34).attr("text-anchor", "middle")
      .attr("font-size", 11.5).attr("fill", "#4C5760").text("Tail Exponent α (lower = fatter tail)");
    g.append("text").attr("transform", "rotate(-90)").attr("x", -ih / 2).attr("y", -36).attr("text-anchor", "middle")
      .attr("font-size", 11.5).attr("fill", "#4C5760").text("Empirical Top 10% Share");

    g.selectAll("circle").data(datasets).enter().append("circle")
      .attr("cx", (d) => x(Math.min(4.8, d.alpha)))
      .attr("cy", (d) => y(d.top_shares["10%"]))
      .attr("r", 5.5)
      .attr("fill", (d) => DOMAIN_COLORS[d.domain] || "#1A6B6D")
      .attr("opacity", 0.85).attr("stroke", "#F2EFE8").attr("stroke-width", 1.1)
      .style("cursor", "pointer")
      .on("mousemove", (evt, d) => {
        showTip(evt, `
          <div class="tt-h">${d.domain}</div>
          <div class="tt-t">${d.title}</div>
          <div>α = <b>${d.alpha.toFixed(2)}</b> · Top 10% = <b>${d.top_shares["10%"]}%</b></div>
          <div>Gini = ${d.gini.toFixed(3)} · Top 1% = ${d.top_shares["1%"]}%</div>
        `);
      })
      .on("mouseleave", hideTip)
      .on("click", (_, d) => onSelect && onSelect(d.id));
  }

  // 3. Multi-Dataset Log-Log CCDF Overlay with fitted PL, LN, Exp reference lines
  function renderCCDFOverlay(container, seriesList, opts = {}) {
    d3.select(container).selectAll("*").remove();
    const { showPL = true, showLN = false, showExp = false, normalizeX = false } = opts;
    const W = 680, H = 360;
    const m = { t: 18, r: 18, b: 44, l: 56 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const svg = d3.select(container).append("svg").attr("viewBox", `0 0 ${W} ${H}`);
    const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);

    const getX = (d, s) => normalizeX ? d.x / Math.max(1e-9, s.xmin) : d.x;
    const allPts = seriesList.flatMap((s) => s.ccdf_points.map((p) => ({ x: getX(p, s), y: p.emp })));
    const xVals = allPts.map((p) => p.x).filter((v) => v > 0);
    const yVals = allPts.map((p) => p.y).filter((v) => v > 0);
    if (!xVals.length) return;

    const x = d3.scaleLog().domain([d3.min(xVals), d3.max(xVals)]).nice().range([0, iw]);
    const y = d3.scaleLog().domain([Math.max(1e-5, d3.min(yVals) * 0.7), 1.05]).range([ih, 0]);

    // Subtle log gridlines
    g.append("g").attr("opacity", 0.16)
      .call(d3.axisLeft(y).ticks(5).tickSize(-iw).tickFormat(""));
    g.append("g").attr("transform", `translate(0,${ih})`).attr("opacity", 0.16)
      .call(d3.axisBottom(x).ticks(5).tickSize(-ih).tickFormat(""));

    g.append("g").attr("transform", `translate(0,${ih})`)
      .call(d3.axisBottom(x).ticks(5, "~s"))
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 10.5);
    g.append("g").call(d3.axisLeft(y).ticks(5, ".0e"))
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 10.5);

    g.append("text").attr("x", iw / 2).attr("y", ih + 35).attr("text-anchor", "middle")
      .attr("font-size", 11.5).attr("fill", "#4C5760")
      .text(normalizeX ? "Relative Value x / x_min (log scale)" : "Value x (log scale)");
    g.append("text").attr("transform", "rotate(-90)").attr("x", -ih / 2).attr("y", -44).attr("text-anchor", "middle")
      .attr("font-size", 11.5).attr("fill", "#4C5760").text("P(X ≥ x) CCDF (log scale)");

    seriesList.forEach((s, idx) => {
      const col = OVERLAY_PALETTE[idx % OVERLAY_PALETTE.length];
      const pts = s.ccdf_points.filter((p) => getX(p, s) > 0 && p.emp > 0);
      // Empirical dots
      g.selectAll(null).data(pts).enter().append("circle")
        .attr("cx", (p) => x(getX(p, s))).attr("cy", (p) => y(p.emp)).attr("r", seriesList.length > 1 ? 2.8 : 3.3)
        .attr("fill", col).attr("opacity", 0.85)
        .on("mousemove", (evt, p) => {
          showTip(evt, `
            <div class="tt-h">${s.title}</div>
            <div>x = <b>${fmtNum(p.x)}</b> · P(X≥x) = <b>${(p.emp * 100).toFixed(2)}%</b></div>
            ${p.pl ? `<div>PL fit: ${(p.pl * 100).toFixed(2)}%</div>` : ""}
          `);
        })
        .on("mouseleave", hideTip);

      // Fitted PL line
      if (showPL) {
        const plPts = pts.filter((p) => p.pl && p.pl >= y.domain()[0] * 0.5);
        if (plPts.length > 1) {
          g.append("path").datum(plPts).attr("fill", "none").attr("stroke", col).attr("stroke-width", 2)
            .attr("d", d3.line().x((p) => x(getX(p, s))).y((p) => y(Math.max(y.domain()[0], p.pl))));
        }
      }
      // Fitted Lognormal dashed line (only for primary dataset when comparing)
      if (showLN && idx === 0) {
        const lnPts = pts.filter((p) => p.ln && p.ln >= y.domain()[0] * 0.5);
        if (lnPts.length > 1) {
          g.append("path").datum(lnPts).attr("fill", "none").attr("stroke", "#445B7E")
            .attr("stroke-dasharray", "6,3").attr("stroke-width", 1.8)
            .attr("d", d3.line().x((p) => x(getX(p, s))).y((p) => y(Math.max(y.domain()[0], p.ln))));
        }
      }
      // Fitted Exponential dotted line
      if (showExp && idx === 0) {
        const expPts = pts.filter((p) => p.exp && p.exp >= y.domain()[0] * 0.5);
        if (expPts.length > 1) {
          g.append("path").datum(expPts).attr("fill", "none").attr("stroke", "#C0553A")
            .attr("stroke-dasharray", "2,3").attr("stroke-width", 1.8)
            .attr("d", d3.line().x((p) => x(getX(p, s))).y((p) => y(Math.max(y.domain()[0], p.exp))));
        }
      }
      // Mark xmin vertical line for single series
      if (seriesList.length === 1 && s.xmin > 0) {
        const xmX = x(getX({ x: s.xmin }, s));
        g.append("line").attr("x1", xmX).attr("x2", xmX).attr("y1", 0).attr("y2", ih)
          .attr("stroke", "#1F272D").attr("stroke-dasharray", "3,3").attr("opacity", 0.5);
        g.append("text").attr("x", xmX + 4).attr("y", 12).attr("font-family", "JetBrains Mono, monospace")
          .attr("font-size", 10).attr("fill", "#1F272D").text(`x_min=${fmtNum(s.xmin)}`);
      }
    });
  }

  // 4. Multi-Dataset Lorenz Curve & 80/20 Overlay
  function renderLorenzOverlay(container, seriesList) {
    d3.select(container).selectAll("*").remove();
    const W = 440, H = 310;
    const m = { t: 16, r: 16, b: 38, l: 46 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const svg = d3.select(container).append("svg").attr("viewBox", `0 0 ${W} ${H}`);
    const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);
    const x = d3.scaleLinear().domain([0, 1]).range([0, iw]);
    const y = d3.scaleLinear().domain([0, 1]).range([ih, 0]);

    // Equality diagonal
    g.append("line").attr("x1", 0).attr("y1", ih).attr("x2", iw).attr("y2", 0)
      .attr("stroke", "#B8B2A4").attr("stroke-dasharray", "4,3").attr("stroke-width", 1.2);
    // 80/20 reference dot
    g.append("circle").attr("cx", x(0.8)).attr("cy", y(0.2)).attr("r", 3.5).attr("fill", "#2A343B");
    g.append("text").attr("x", x(0.78)).attr("y", y(0.24)).attr("text-anchor", "end")
      .attr("font-family", "JetBrains Mono, monospace").attr("font-size", 9.5).attr("fill", "#4C5760").text("80/20 point");

    g.append("g").attr("transform", `translate(0,${ih})`).call(d3.axisBottom(x).ticks(5).tickFormat(d3.format(".0%")))
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 10);
    g.append("g").call(d3.axisLeft(y).ticks(5).tickFormat(d3.format(".0%")))
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 10);

    seriesList.forEach((s, idx) => {
      const col = OVERLAY_PALETTE[idx % OVERLAY_PALETTE.length];
      g.append("path").datum(s.lorenz_points || [[0, 0], [1, 1]])
        .attr("fill", "none").attr("stroke", col).attr("stroke-width", 2.2)
        .attr("d", d3.line().x((p) => x(p[0])).y((p) => y(p[1])));
    });
  }

  // 5. Hill Plot alpha(k) diagnostic
  function renderHillPlot(container, hillPoints, fittedAlpha) {
    d3.select(container).selectAll("*").remove();
    if (!hillPoints || hillPoints.length < 3) {
      d3.select(container).append("p").attr("class", "muted small").text("Hill plot unavailable (binned official table or too few tail observations).");
      return;
    }
    const W = 440, H = 260;
    const m = { t: 16, r: 16, b: 38, l: 46 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const svg = d3.select(container).append("svg").attr("viewBox", `0 0 ${W} ${H}`);
    const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);

    const x = d3.scaleLog().domain(d3.extent(hillPoints, (p) => p.k)).range([0, iw]);
    const yMax = Math.min(8, Math.max(4, d3.max(hillPoints, (p) => p.hi) || 4));
    const y = d3.scaleLinear().domain([1.0, yMax]).range([ih, 0]);

    // 95% CI ribbon
    g.append("path").datum(hillPoints)
      .attr("fill", "#1A6B6D").attr("opacity", 0.16)
      .attr("d", d3.area().x((p) => x(p.k)).y0((p) => y(Math.max(1, p.lo))).y1((p) => y(Math.min(yMax, p.hi))));

    // CSN MLE alpha line
    if (fittedAlpha) {
      g.append("line").attr("x1", 0).attr("x2", iw).attr("y1", y(Math.min(yMax, fittedAlpha))).attr("y2", y(Math.min(yMax, fittedAlpha)))
        .attr("stroke", "#C0553A").attr("stroke-dasharray", "4,3").attr("stroke-width", 1.3);
    }

    g.append("path").datum(hillPoints)
      .attr("fill", "none").attr("stroke", "#1A6B6D").attr("stroke-width", 2)
      .attr("d", d3.line().x((p) => x(p.k)).y((p) => y(Math.min(yMax, p.alpha))));

    g.append("g").attr("transform", `translate(0,${ih})`).call(d3.axisBottom(x).ticks(4, "~d"))
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 10);
    g.append("g").call(d3.axisLeft(y).ticks(5))
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 10);
    g.append("text").attr("x", iw / 2).attr("y", ih + 31).attr("text-anchor", "middle")
      .attr("font-size", 11).attr("fill", "#4C5760").text("Top k tail observations (flat plateau = true power law)");
  }

  // 6. Horizontal Comparison Bar Chart (for Pillar chapters)
  function renderComparisonBars(container, items, metricFn, labelFmt, titleText) {
    d3.select(container).selectAll("*").remove();
    const rowH = 30;
    const W = 720, H = Math.max(160, items.length * rowH + 54);
    const m = { t: 24, r: 68, b: 30, l: 210 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const svg = d3.select(container).append("svg").attr("viewBox", `0 0 ${W} ${H}`);
    const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);
    const vals = items.map(metricFn);
    const x = d3.scaleLinear().domain([0, d3.max(vals) * 1.08 || 1]).range([0, iw]);
    const y = d3.scaleBand().domain(items.map((d) => d.title)).range([0, ih]).padding(0.24);

    if (titleText) {
      g.append("text").attr("x", 0).attr("y", -9).attr("font-family", "JetBrains Mono, monospace")
        .attr("font-size", 10.5).attr("font-weight", 600).attr("fill", "#4C5760").text(titleText);
    }
    items.forEach((d) => {
      const v = metricFn(d);
      const col = (VERDICT_META[d.verdict] && VERDICT_META[d.verdict].color) || "#1A6B6D";
      const label = d.title.length > 31 ? d.title.slice(0, 29) + "…" : d.title;
      g.append("text").attr("x", -8).attr("y", y(d.title) + y.bandwidth() / 2 + 4).attr("text-anchor", "end")
        .attr("font-size", 11.5).attr("fill", "#1F272D").text(label);
      g.append("rect").attr("x", 0).attr("y", y(d.title)).attr("height", y.bandwidth()).attr("width", Math.max(2, x(v)))
        .attr("rx", 3).attr("fill", col).attr("opacity", 0.85);
      g.append("text").attr("x", x(v) + 6).attr("y", y(d.title) + y.bandwidth() / 2 + 4)
        .attr("font-family", "JetBrains Mono, monospace").attr("font-size", 11).attr("fill", "#1F272D").text(labelFmt(d, v));
    });
  }

  // 7. Bibliography Timeline (stacked by stance, 1896-2026)
  function renderBibTimeline(container, entries) {
    d3.select(container).selectAll("*").remove();
    const W = 700, H = 220;
    const m = { t: 16, r: 16, b: 32, l: 40 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const svg = d3.select(container).append("svg").attr("viewBox", `0 0 ${W} ${H}`);
    const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);

    const stances = ["foundational", "supports", "nuance", "method", "critiques"];
    const scol = { foundational: "#2A343B", supports: "#4B7957", nuance: "#1A6B6D", method: "#445B7E", critiques: "#C0553A" };
    const decades = d3.range(1890, 2030, 10);
    const buckets = decades.map((dec) => {
      const row = { dec };
      stances.forEach((s) => (row[s] = 0));
      entries.forEach((e) => {
        if (e.year >= dec && e.year < dec + 10) {
          row[stances.includes(e.verdict_stance) ? e.verdict_stance : "nuance"] += 1;
        }
      });
      return row;
    });
    const stacked = d3.stack().keys(stances)(buckets);
    const x = d3.scaleBand().domain(decades).range([0, iw]).padding(0.18);
    const y = d3.scaleLinear().domain([0, d3.max(buckets, (b) => stances.reduce((a, s) => a + b[s], 0)) || 1]).nice().range([ih, 0]);

    stacked.forEach((layer) => {
      g.selectAll(null).data(layer).enter().append("rect")
        .attr("x", (d) => x(d.data.dec)).attr("y", (d) => y(d[1]))
        .attr("height", (d) => Math.max(0, y(d[0]) - y(d[1])))
        .attr("width", x.bandwidth()).attr("fill", scol[layer.key]).attr("rx", 1.5)
        .on("mousemove", (evt, d) => {
          showTip(evt, `<div class="tt-h">${d.data.dec}s · ${layer.key}</div><div><b>${d[1] - d[0]}</b> verified works</div>`);
        })
        .on("mouseleave", hideTip);
    });
    g.append("g").attr("transform", `translate(0,${ih})`).call(d3.axisBottom(x).tickFormat((d) => d + "s"))
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 10);
    g.append("g").call(d3.axisLeft(y).ticks(5))
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 10);
  }

  // 8. Domain x Stance Interactive Heatmap
  function renderDomainStanceHeatmap(container, entries, onCellClick) {
    d3.select(container).selectAll("*").remove();
    const domains = ["wealth", "land", "countries", "sports", "finance", "physics", "networks", "science", "language", "culture", "law", "methods"];
    const stances = ["foundational", "supports", "nuance", "method", "critiques"];
    const matrix = [];
    let maxV = 1;
    domains.forEach((d) => {
      stances.forEach((s) => {
        const cnt = entries.filter((e) => e.domains.includes(d) && e.verdict_stance === s).length;
        if (cnt > maxV) maxV = cnt;
        matrix.push({ d, s, cnt });
      });
    });

    const W = 440, H = 260;
    const m = { t: 26, r: 10, b: 14, l: 84 };
    const iw = W - m.l - m.r, ih = H - m.t - m.b;
    const svg = d3.select(container).append("svg").attr("viewBox", `0 0 ${W} ${H}`);
    const g = svg.append("g").attr("transform", `translate(${m.l},${m.t})`);
    const x = d3.scaleBand().domain(stances).range([0, iw]).padding(0.06);
    const y = d3.scaleBand().domain(domains).range([0, ih]).padding(0.08);
    const col = d3.scaleSequential(d3.interpolate("#EBE7DE", "#1A6B6D")).domain([0, maxV]);

    g.selectAll("rect").data(matrix).enter().append("rect")
      .attr("x", (c) => x(c.s)).attr("y", (c) => y(c.d)).attr("width", x.bandwidth()).attr("height", y.bandwidth())
      .attr("rx", 2).attr("fill", (c) => (c.cnt === 0 ? "#EBE7DE" : col(c.cnt)))
      .style("cursor", "pointer")
      .on("click", (_, c) => onCellClick && onCellClick(c.d, c.s));

    g.selectAll(".ct").data(matrix.filter((c) => c.cnt > 0)).enter().append("text")
      .attr("x", (c) => x(c.s) + x.bandwidth() / 2).attr("y", (c) => y(c.d) + y.bandwidth() / 2 + 3.5)
      .attr("text-anchor", "middle").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 9.5)
      .attr("fill", (c) => (c.cnt > maxV * 0.55 ? "#fff" : "#1F272D")).style("pointer-events", "none")
      .text((c) => c.cnt);

    g.append("g").call(d3.axisTop(x).tickSize(0))
      .call((gg) => gg.select(".domain").remove())
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 9.5).attr("fill", "#4C5760");
    g.append("g").call(d3.axisLeft(y).tickSize(0))
      .call((gg) => gg.select(".domain").remove())
      .selectAll("text").attr("font-family", "JetBrains Mono, monospace").attr("font-size", 9.5).attr("fill", "#4C5760");
  }

  window.PLCharts = {
    DOMAIN_COLORS,
    VERDICT_META,
    OVERLAY_PALETTE,
    fmtNum,
    renderAlphaHorizon,
    renderConcentrationScatter,
    renderCCDFOverlay,
    renderLorenzOverlay,
    renderHillPlot,
    renderComparisonBars,
    renderBibTimeline,
    renderDomainStanceHeatmap,
  };
})();
