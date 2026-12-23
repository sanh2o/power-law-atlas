/* Power Law Bibliography & Atlas — main SPA router & views (strict CSP, zero inline JS). */
(function () {
  "use strict";

  let DS_DATA = null;
  let BIB_DATA = null;
  let DEBATES_DATA = null;

  const exState = {
    domain: "",
    region: "",
    verdict: "",
    regime: "",
    q: "",
    selectedId: null,
    activeSlice: "",
    overlayIds: [],
    showPL: true,
    showLN: true,
    showExp: false,
    normX: false,
  };
  let activePillar = "wealth";

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }
  function vBadge(v) {
    const m = PLCharts.VERDICT_META[v] || { label: v, cls: "b-muted" };
    return `<span class="badge ${m.cls}">${esc(m.label)}</span>`;
  }
  function rBadge(r) {
    if (!r) return "";
    return `<span class="badge b-region">${esc(r)}</span>`;
  }
  function fmt(v) { return PLCharts.fmtNum(v); }
  function getById(id) { return DS_DATA.datasets.find((d) => d.id === id); }

  function resolveActive(ds) {
    if (!ds) return null;
    if (exState.activeSlice && ds.slices && ds.slices[exState.activeSlice]) {
      return { ...ds, ...ds.slices[exState.activeSlice], _sliceName: exState.activeSlice };
    }
    return { ...ds, _sliceName: "" };
  }

  function jumpToDataset(id) {
    const ds = getById(id);
    if (!ds) return;
    exState.selectedId = ds.id;
    exState.activeSlice = "";
    exState.overlayIds = [ds.id];
    location.hash = "#explorer";
  }

  function renderTabs(tab) {
    document.querySelectorAll("#main-tabs a").forEach((a) => {
      a.classList.toggle("on", a.dataset.tab === tab);
    });
  }

  // ---------------- TAB 1: OVERVIEW ----------------
  function viewOverview(root) {
    const list = DS_DATA.datasets;
    const counts = { strong: 0, plausible: 0, truncated: 0, lognormal: 0, rejected: 0 };
    list.forEach((d) => {
      if (d.verdict === "strong-power-law") counts.strong++;
      else if (d.verdict === "plausible-contested") counts.plausible++;
      else if (d.verdict === "truncated-power-law") counts.truncated++;
      else if (d.verdict === "lognormal-preferred") counts.lognormal++;
      else counts.rejected++;
    });
    const totalSlices = list.reduce((a, d) => a + 1 + Object.keys(d.slices || {}).length, 0);
    const byDom = d3.groups(list, (d) => d.domain).map(([dom, items]) => {
      const alphas = items.map((x) => x.alpha).sort((a, b) => a - b);
      const med = alphas[Math.floor(alphas.length / 2)];
      return { dom, n: items.length, med, strong: items.filter((x) => x.verdict === "strong-power-law" || x.verdict === "plausible-contested").length };
    });
    const byRegion = d3.groups(list, (d) => d.region || "Global")
      .map(([reg, items]) => ({ reg, n: items.length }))
      .sort((a, b) => b.n - a.n);

    root.innerHTML = `
      <div class="kicker">Empirical Cross-Domain Atlas &amp; Verified Bibliography</div>
      <h1>Where Power Laws Actually Hold — and Where They Break</h1>
      <p class="thesis">Every distribution below is tested honestly using <strong>Clauset–Shalizi–Newman (2009)</strong> maximum likelihood estimation, semi-parametric KS bootstrap goodness-of-fit, <strong>Vuong (1989)</strong> log-likelihood ratio tests against Lognormal/Exponential/Stretched-Exponential alternatives, and nested χ² tests for Truncated Power Laws — paired with a <strong>${BIB_DATA.total}-paper API-verified bibliography (1896–2026)</strong>.</p>
      <div class="callout teal"><strong>Core empirical finding:</strong> Exact pure power laws are rarer than popular books claim, yet heavy tails dominate economics, geography, citations, and winner-take-all sports trophies. Human physiology and rating bodies act as clean negative controls — proving the difference between <em>bounded skill</em> and <em>unbounded reward</em>.</div>

      <div class="kpi-grid">
        <div class="kpi"><div class="val">${list.length}</div><div class="lbl">Core Empirical Series</div><div class="sub">${totalSlices} total sliceable fits</div></div>
        <div class="kpi"><div class="val">${counts.strong + counts.plausible}</div><div class="lbl">Pass CSN (p ≥ 0.10)</div><div class="sub">${counts.strong} strong · ${counts.plausible} plausible</div></div>
        <div class="kpi"><div class="val">${counts.lognormal + counts.truncated}</div><div class="lbl">Contested / Tapered</div><div class="sub">${counts.lognormal} lognormal · ${counts.truncated} truncated</div></div>
        <div class="kpi"><div class="val">${counts.rejected}</div><div class="lbl">Rejected / Non-PL</div><div class="sub">incl. negative controls</div></div>
        <div class="kpi"><div class="val">${BIB_DATA.total}</div><div class="lbl">Verified References</div><div class="sub">${BIB_DATA.with_doi_count} DOIs · ${BIB_DATA.oa_count} OA</div></div>
        <div class="kpi"><div class="val">${d3.median(list, (d) => d.alpha).toFixed(2)}</div><div class="lbl">Median Tail α</div><div class="sub">Zipf line is α = 2.0</div></div>
      </div>

      <div class="card">
        <div class="chart-head">
          <h2>The α-Horizon: Tail Exponents &amp; Moment Regimes</h2>
          <span class="chart-note">Click any circle to inspect its CCDF, Hill plot, Vuong tests, and linked references</span>
        </div>
        <div class="chart-wrap" id="ov-horizon"></div>
        <div class="legend-row">
          <span><i class="sw dot" style="background:#4B7957"></i>Strong PL</span>
          <span><i class="sw dot" style="background:#1A6B6D"></i>Plausible / Contested</span>
          <span><i class="sw dot" style="background:#B58129"></i>Truncated PL</span>
          <span><i class="sw dot" style="background:#445B7E"></i>Lognormal Preferred</span>
          <span><i class="sw dot" style="background:#C0553A"></i>Rejected / Non-PL</span>
          <span class="muted">· Whiskers = ±1.96σ · Dot size = log(n<sub>tail</sub>)</span>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <div class="chart-head"><h3>Tail Exponent α vs. Top-10% Share</h3><span class="chart-note">Dashed line = theoretical pure Pareto share</span></div>
          <div class="chart-wrap" id="ov-scatter"></div>
        </div>
        <div class="card">
          <div class="chart-head"><h3>Summary by Domain</h3><span class="chart-note">Click row to jump to Explorer</span></div>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Domain</th><th class="num">Series</th><th class="num">Pass CSN</th><th class="num">Median α</th></tr></thead>
              <tbody>
                ${byDom.map((b) => `<tr class="click-row" data-dom="${esc(b.dom)}"><td><i class="sw dot" style="background:${PLCharts.DOMAIN_COLORS[b.dom] || "#1A6B6D"}"></i><b>${esc(b.dom)}</b></td><td class="num">${b.n}</td><td class="num">${b.strong} / ${b.n}</td><td class="num">${b.med.toFixed(2)}</td></tr>`).join("")}
              </tbody>
            </table>
          </div>
          <div class="region-bar">
            <span class="mono small muted">Filter by region:</span>
            ${byRegion.map((r) => `<span class="chip ov-reg-chip" data-reg="${esc(r.reg)}">${esc(r.reg)} (${r.n})</span>`).join("")}
          </div>
          <div class="mt-12" style="display:flex;gap:8px;flex-wrap:wrap">
            <a class="btn primary" href="#pillars">Explore Wealth · Land · Countries · Sports</a>
            <a class="btn" href="#bibliography">Open Bibliography (${BIB_DATA.total})</a>
          </div>
        </div>
      </div>
    `;

    PLCharts.renderAlphaHorizon(root.querySelector("#ov-horizon"), list, jumpToDataset);
    PLCharts.renderConcentrationScatter(root.querySelector("#ov-scatter"), list, jumpToDataset);
    root.querySelectorAll("tr.click-row").forEach((tr) => {
      tr.addEventListener("click", () => {
        exState.domain = tr.dataset.dom;
        exState.region = "";
        exState.verdict = "";
        exState.regime = "";
        exState.q = "";
        location.hash = "#explorer";
      });
    });
    root.querySelectorAll(".ov-reg-chip").forEach((ch) => {
      ch.addEventListener("click", () => {
        exState.region = ch.dataset.reg;
        exState.domain = "";
        exState.verdict = "";
        exState.regime = "";
        exState.q = "";
        exState.selectedId = null;
        exState.overlayIds = [];
        location.hash = "#explorer";
      });
    });
  }

  // ---------------- TAB 2: SLICE & DICE EXPLORER ----------------
  function viewExplorer(root) {
    const all = DS_DATA.datasets;
    const domains = [...new Set(all.map((d) => d.domain))].sort();
    const regions = [...new Set(all.map((d) => d.region || "Global"))].sort();
    const verdicts = [...new Set(all.map((d) => d.verdict))];
    const q = exState.q.trim().toLowerCase();
    const filtered = all.filter((d) => {
      if (exState.domain && d.domain !== exState.domain) return false;
      if (exState.region && (d.region || "Global") !== exState.region) return false;
      if (exState.verdict && d.verdict !== exState.verdict) return false;
      if (exState.regime && d.moment_regime !== exState.regime) return false;
      if (q && !`${d.id} ${d.title} ${d.domain} ${d.subdomain} ${d.region || ""} ${d.source_name}`.toLowerCase().includes(q)) return false;
      return true;
    });
    if (!exState.selectedId || !getById(exState.selectedId) || (filtered.length && !filtered.some((d) => d.id === exState.selectedId))) {
      exState.selectedId = (filtered[0] || all[0]).id;
      exState.activeSlice = "";
    }
    if (!exState.overlayIds.length) exState.overlayIds = [exState.selectedId];

    const baseDs = getById(exState.selectedId);
    const active = resolveActive(baseDs);
    const overlayList = exState.overlayIds.map((id) => resolveActive(getById(id))).filter(Boolean);
    const relatedBib = BIB_DATA.entries.filter((b) =>
      (baseDs.related_bib_ids || []).includes(b.id) || (b.linked_datasets || []).includes(baseDs.id)
    );
    const sliceNames = Object.keys(baseDs.slices || {});

    root.innerHTML = `
      <div class="kicker">Slice &amp; Dice Empirical Lab</div>
      <h1>Compare Distributions, Sub-Slices &amp; Competing Models</h1>
      <div class="ctl-bar">
        <input id="ex-q" type="search" placeholder="Search dataset…" value="${esc(exState.q)}">
        <label>Region <select id="ex-region"><option value="">All</option>${regions.map((r) => `<option value="${esc(r)}"${exState.region === r ? " selected" : ""}>${esc(r)}</option>`).join("")}</select></label>
        <label>Domain <select id="ex-dom"><option value="">All</option>${domains.map((d) => `<option value="${esc(d)}"${exState.domain === d ? " selected" : ""}>${esc(d)}</option>`).join("")}</select></label>
        <label>Verdict <select id="ex-ver"><option value="">All</option>${verdicts.map((v) => `<option value="${esc(v)}"${exState.verdict === v ? " selected" : ""}>${esc(PLCharts.VERDICT_META[v]?.label || v)}</option>`).join("")}</select></label>
        <label>Regime <select id="ex-reg">
          <option value="">All</option>
          <option value="infinite-mean"${exState.regime === "infinite-mean" ? " selected" : ""}>α ≤ 2 (Infinite mean)</option>
          <option value="infinite-variance"${exState.regime === "infinite-variance" ? " selected" : ""}>2 < α ≤ 3 (Infinite var)</option>
          <option value="finite-variance"${exState.regime === "finite-variance" ? " selected" : ""}>α > 3 (Finite var)</option>
        </select></label>
        <button id="ex-reset">Reset</button>
      </div>

      <div class="explorer-layout">
        <div>
          <div class="muted small mono mb-8">${filtered.length} series (click to inspect · toggle Overlay to compare up to 5)</div>
          <div class="ds-list" id="ex-list">
            ${filtered.map((d) => {
              const inOv = exState.overlayIds.includes(d.id);
              return `<div class="ds-row${d.id === exState.selectedId ? " sel" : ""}" data-id="${esc(d.id)}">
                <div class="t">${esc(d.title)}</div>
                <div class="m">
                  ${vBadge(d.verdict)}
                  ${d.region && d.region !== "Global" ? rBadge(d.region) : ""}
                  <span>α=${d.alpha.toFixed(2)}</span>
                  <span>n=${d.n_total.toLocaleString()}</span>
                  <span class="chip${inOv ? " on" : ""} ov-toggle" data-ov="${esc(d.id)}" style="margin-left:auto;padding:1px 6px;font-size:10px">${inOv ? "Overlay ✓" : "+ Overlay"}</span>
                </div>
              </div>`;
            }).join("")}
          </div>
        </div>

        <div>
          <div class="card">
            <div style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:flex-start">
              <div>
                <div class="kicker">${esc(baseDs.domain)} · ${esc(baseDs.subdomain)} · ${esc(baseDs.region || "Global")} · ${esc(baseDs.data_type)}</div>
                <h2 style="margin:2px 0 6px">${esc(baseDs.title)}${active._sliceName ? ` <span class="badge b-plum">${esc(active._sliceName)}</span>` : ""}</h2>
              </div>
              <div>${vBadge(active.verdict)} ${rBadge(baseDs.region || "Global")} <span class="badge b-muted">${esc(active.moment_regime)}</span></div>
            </div>
            <p class="small" style="color:var(--ink2);margin:4px 0 10px">${esc(baseDs.interpretation_note)}</p>

            ${sliceNames.length ? `<div class="mb-8"><span class="mono small muted">Sub-slices: </span>
              <span class="chip sl-chip${exState.activeSlice === "" ? " on" : ""}" data-sl="">Full / Default</span>
              ${sliceNames.map((sn) => `<span class="chip sl-chip${exState.activeSlice === sn ? " on" : ""}" data-sl="${esc(sn)}">${esc(sn)}</span>`).join("")}
            </div>` : ""}

            <div class="calc-grid">
              <div class="calc-stat"><div class="v">${active.alpha.toFixed(3)} ± ${active.alpha_se.toFixed(3)}</div><div class="k">${active.gr_b_value ? `Tail α (G-R b=${active.gr_b_value.toFixed(2)})` : "Tail Exponent α"}</div></div>
              <div class="calc-stat"><div class="v">${fmt(active.xmin)}</div><div class="k">${active.xmin_mag ? `x_min (M≥${active.xmin_mag}, ${active.n_tail}/${active.n_total})` : `x_min (${active.n_tail}/${active.n_total})`}</div></div>
              <div class="calc-stat"><div class="v">${active.ks_p.toFixed(3)}</div><div class="k">KS p (D=${active.ks_d.toFixed(3)})</div></div>
              <div class="calc-stat"><div class="v">${active.gini.toFixed(3)}</div><div class="k">Gini · Palma ${active.palma ?? "—"}</div></div>
              <div class="calc-stat"><div class="v">${active.top_shares["1%"]}%</div><div class="k">Top 1% Share</div></div>
              <div class="calc-stat"><div class="v">${active.top_shares["10%"]}%</div><div class="k">Top 10% Share</div></div>
            </div>

            <div class="ctl-bar mt-12" style="padding:7px 10px">
              <label><input type="checkbox" id="opt-pl"${exState.showPL ? " checked" : ""}> Power Law fit</label>
              <label><input type="checkbox" id="opt-ln"${exState.showLN ? " checked" : ""}> Lognormal fit</label>
              <label><input type="checkbox" id="opt-exp"${exState.showExp ? " checked" : ""}> Exponential fit</label>
              <label><input type="checkbox" id="opt-norm"${exState.normX ? " checked" : ""}> Normalize x / x<sub>min</sub></label>
              <span class="mono small muted" style="margin-left:auto">${overlayList.length} overlaid</span>
            </div>
            <div class="chart-wrap" id="ex-ccdf"></div>
            <div class="legend-row">
              ${overlayList.map((s, idx) => `<span><i class="sw dot" style="background:${PLCharts.OVERLAY_PALETTE[idx % PLCharts.OVERLAY_PALETTE.length]}"></i>${esc(s.title)}${s._sliceName ? ` [${esc(s._sliceName)}]` : ""} (α=${s.alpha.toFixed(2)})</span>`).join("")}
            </div>
          </div>

          <div class="grid-2">
            <div class="card">
              <h3>Lorenz Curve &amp; 80/20 Point</h3>
              <div class="chart-wrap" id="ex-lorenz"></div>
              <div class="mono small muted mt-8">Top shares: 0.1%: <b>${active.top_shares["0.1%"]}%</b> · 1%: <b>${active.top_shares["1%"]}%</b> · 5%: <b>${active.top_shares["5%"]}%</b> · 10%: <b>${active.top_shares["10%"]}%</b> · 20%: <b>${active.top_shares["20%"]}%</b></div>
            </div>
            <div class="card">
              <h3>Hill Plot α(k) Stability</h3>
              <div class="chart-wrap" id="ex-hill"></div>
            </div>
          </div>

          <div class="grid-2">
            <div class="card">
              <h3>Competing Tail Model Tests (Vuong / Nested χ²)</h3>
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr><th>Alternative</th><th class="num">R (LLR)</th><th class="num">R<sub>norm</sub></th><th class="num">p</th><th>Preferred</th></tr></thead>
                  <tbody>
                    ${Object.entries(active.vuong || {}).map(([k, v]) => `<tr><td><b>${esc(k)}</b></td><td class="num">${v.R}</td><td class="num">${v.R_norm}</td><td class="num">${v.p}</td><td>${esc(v.preferred)}</td></tr>`).join("")}
                  </tbody>
                </table>
              </div>
              <p class="muted small mt-8">Positive R favors pure power law; negative R favors the alternative. For <code>truncated_pl</code>, nested χ²₁ boundary LRT applies.</p>
            </div>
            <div class="card">
              <h3>Top Ranked Entities</h3>
              <div class="table-wrap">
                <table class="data-table">
                  <thead><tr><th>#</th><th>Entity</th><th class="num">Value (${esc(baseDs.unit)})</th></tr></thead>
                  <tbody>
                    ${(active.top_entities || baseDs.top_entities || []).slice(0, 10).map((e, i) => `<tr><td class="num">${i + 1}</td><td>${esc(e.name)}</td><td class="num">${fmt(e.value)}</td></tr>`).join("") || `<tr><td colspan="3" class="muted">Aggregate/binned series</td></tr>`}
                  </tbody>
                </table>
              </div>
            </div>
          </div>

          <div class="card">
            <h3>Provenance &amp; Related Verified Literature</h3>
            <div class="mono small muted">Source: <b>${esc(baseDs.source_name)}</b> · ${baseDs.source_url ? `<a href="${esc(baseDs.source_url)}" target="_blank" rel="noopener">${esc(baseDs.source_url)}</a>` : "local"} · Retrieved: ${esc(baseDs.retrieved_at)} · SHA-256: <code>${esc((baseDs.sha256 || "").slice(0, 16))}…</code></div>
            <div class="mt-8">
              ${relatedBib.slice(0, 6).map((b) => `<div class="small" style="margin:4px 0">• <b>${esc(b.authors[0] || "")} (${b.year})</b> — ${esc(b.title)} ${b.doi ? `<a href="https://doi.org/${encodeURIComponent(b.doi)}" target="_blank" rel="noopener">[DOI]</a>` : ""}</div>`).join("") || `<p class="muted small">Browse the full Bibliography tab for domain literature.</p>`}
            </div>
          </div>
        </div>
      </div>
    `;

    PLCharts.renderCCDFOverlay(root.querySelector("#ex-ccdf"), overlayList, {
      showPL: exState.showPL, showLN: exState.showLN, showExp: exState.showExp, normalizeX: exState.normX,
    });
    PLCharts.renderLorenzOverlay(root.querySelector("#ex-lorenz"), overlayList);
    PLCharts.renderHillPlot(root.querySelector("#ex-hill"), active.hill_points, active.alpha);

    // Events
    root.querySelector("#ex-q").addEventListener("input", (e) => { exState.q = e.target.value; viewExplorer(root); const el = root.querySelector("#ex-q"); if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); } });
    root.querySelector("#ex-region").addEventListener("change", (e) => { exState.region = e.target.value; exState.overlayIds = []; viewExplorer(root); });
    root.querySelector("#ex-dom").addEventListener("change", (e) => { exState.domain = e.target.value; viewExplorer(root); });
    root.querySelector("#ex-ver").addEventListener("change", (e) => { exState.verdict = e.target.value; viewExplorer(root); });
    root.querySelector("#ex-reg").addEventListener("change", (e) => { exState.regime = e.target.value; viewExplorer(root); });
    root.querySelector("#ex-reset").addEventListener("click", () => { exState.domain = ""; exState.region = ""; exState.verdict = ""; exState.regime = ""; exState.q = ""; viewExplorer(root); });
    root.querySelector("#opt-pl").addEventListener("change", (e) => { exState.showPL = e.target.checked; viewExplorer(root); });
    root.querySelector("#opt-ln").addEventListener("change", (e) => { exState.showLN = e.target.checked; viewExplorer(root); });
    root.querySelector("#opt-exp").addEventListener("change", (e) => { exState.showExp = e.target.checked; viewExplorer(root); });
    root.querySelector("#opt-norm").addEventListener("change", (e) => { exState.normX = e.target.checked; viewExplorer(root); });

    root.querySelectorAll(".ov-toggle").forEach((el) => {
      el.addEventListener("click", (evt) => {
        evt.stopPropagation();
        const id = el.dataset.ov;
        if (exState.overlayIds.includes(id)) {
          if (exState.overlayIds.length > 1) exState.overlayIds = exState.overlayIds.filter((x) => x !== id);
        } else if (exState.overlayIds.length < 5) {
          exState.overlayIds.push(id);
        }
        viewExplorer(root);
      });
    });
    root.querySelectorAll(".ds-row").forEach((el) => {
      el.addEventListener("click", () => {
        exState.selectedId = el.dataset.id;
        exState.activeSlice = "";
        if (!exState.overlayIds.includes(el.dataset.id)) exState.overlayIds = [el.dataset.id];
        viewExplorer(root);
      });
    });
    root.querySelectorAll(".sl-chip").forEach((el) => {
      el.addEventListener("click", () => { exState.activeSlice = el.dataset.sl; viewExplorer(root); });
    });
  }

  // ---------------- TAB 3: DEEP-DIVE PILLARS ----------------
  function viewPillars(root) {
    const meta = {
      wealth: {
        title: "Wealth, Income & Corporate Scale",
        kicker: "Pillar I · Pareto's Original Domain (1896–2026)",
        thesis: "Personal fortunes, top incomes, and corporate balance sheets sit at the heart of power-law economics — driven by multiplicative capital returns (Kesten 1973; Gabaix et al. 2016) above an exponential/lognormal wage body.",
        domains: ["wealth", "finance"],
        note: "<strong>Key Paradox:</strong> A pure Pareto tail with α = 2.16 produces the classic 80/20 rule (top 20% hold ~80%), whereas shifting α just 0.3 lower creates extreme winner-take-all concentration with divergent variance.",
      },
      land: {
        title: "Land, Farms, Cities & Drainage Basins",
        kicker: "Pillar II · Space, Borders & Urban Hierarchies",
        thesis: "Physical geography sets outer limits on land area, while urban population hierarchies obey near-Zipf scaling (α ≈ 2) at the metro tail and lognormal curvature across small towns (Eeckhout 2004; Rozenfeld et al. 2011).",
        domains: ["land"],
        note: "<strong>Key Paradox:</strong> Globally, ~84% of farms are under 2 ha occupying only ~12% of agricultural land (Lowder et al. 2016), while administrative city boundaries routinely distort Zipf exponents.",
      },
      countries: {
        title: "Countries, Economies & Geopolitical Output",
        kicker: "Pillar III · From Sovereign Land to Global Innovation",
        thesis: "Compare nations along the exact same 200-country spine: inequality escalates dramatically as you climb from physical geography (land, population) to economic output (GDP, ports, air traffic) to concentrated knowledge (patents, research, Olympic medals).",
        domains: ["countries"],
        note: "<strong>Key Paradox:</strong> Country population changes slowly, yet technological and export tails amplify scale differences into granular national volatility (Gabaix 2011).",
      },
      sports: {
        title: "Sports & Human Performance: The Rosen Split",
        kicker: "Pillar IV · Bounded Biology vs. Winner-Take-All Trophies",
        thesis: "Athletic height, speed, and Elo ratings are thin-tailed or Gaussian because human biology is bounded (Einmahl & Magnus 2008). Yet Grand Slam titles, F1 wins, Olympic medals, and endorsements explode into steep winner-take-all tails via Rosen (1981) convexity.",
        domains: ["sports"],
        note: "<strong>Empirical Proof:</strong> Our negative control (Olympic Athlete Heights) sits far to the right and rejects power-law scaling decisively, while career F1 wins, Grand Slams, and Olympic athlete medals show extreme top-10% concentration.",
      },
    };
    const pm = meta[activePillar];
    const items = DS_DATA.datasets.filter((d) => pm.domains.includes(d.domain));
    const bibItems = BIB_DATA.entries.filter((b) => pm.domains.some((dm) => b.domains.includes(dm))).slice(0, 10);

    root.innerHTML = `
      <div class="kicker">${pm.kicker}</div>
      <h1>${pm.title}</h1>
      <div class="pillar-nav" id="pil-nav">
        <button class="${activePillar === "wealth" ? "active" : ""}" data-p="wealth">Wealth &amp; Firms</button>
        <button class="${activePillar === "land" ? "active" : ""}" data-p="land">Land &amp; Cities</button>
        <button class="${activePillar === "countries" ? "active" : ""}" data-p="countries">Countries &amp; Geopolitics</button>
        <button class="${activePillar === "sports" ? "active" : ""}" data-p="sports">Sports &amp; Rosen Split</button>
      </div>
      <p class="thesis">${pm.thesis}</p>
      <div class="callout">${pm.note}</div>

      ${activePillar === "wealth" ? `
        <div class="card">
          <div class="chart-head"><h3>Interactive Pareto 80/20 Wealth Share Calculator</h3><span class="chart-note">W(p) = p<sup>(α−2)/(α−1)</sup> for exact pure Pareto tail (α &gt; 2)</span></div>
          <div class="ctl-bar">
            <label>Tail exponent α <input id="pw-alpha" type="range" min="2.03" max="4.0" step="0.01" value="2.16" style="width:200px"> <b class="mono" id="pw-av">2.16</b></label>
            <button id="pw-classic">Classic 80/20 (α=2.16)</button>
            <button id="pw-zipf">Near-Zipf (α=2.05)</button>
            <button id="pw-forbes">Forbes-like (α=2.49)</button>
          </div>
          <div class="calc-grid" id="pw-calc"></div>
        </div>` : ""}

      <div class="grid-2">
        <div class="card">
          <h3>Empirical Top-10% Share Comparison</h3>
          <div class="chart-wrap" id="pil-top10"></div>
        </div>
        <div class="card">
          <h3>Normalized Tail Overlay (x / x<sub>min</sub>)</h3>
          <div class="chart-wrap" id="pil-ccdf"></div>
          <div class="legend-row">
            ${items.slice(0, 5).map((s, idx) => `<span><i class="sw dot" style="background:${PLCharts.OVERLAY_PALETTE[idx % PLCharts.OVERLAY_PALETTE.length]}"></i>${esc(s.title)}</span>`).join("")}
          </div>
        </div>
      </div>

      <div class="card">
        <h3>Series in This Pillar</h3>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>Dataset</th><th class="num">N</th><th class="num">α ± SE</th><th class="num">KS p</th><th class="num">Gini</th><th class="num">Top 10%</th><th>Verdict</th></tr></thead>
            <tbody>
              ${items.map((d) => `<tr class="click-row" data-id="${esc(d.id)}"><td><b>${esc(d.title)}</b><div class="small muted">${esc(d.subdomain)}</div></td><td class="num">${d.n_total.toLocaleString()}</td><td class="num">${d.alpha.toFixed(2)} ± ${d.alpha_se.toFixed(2)}</td><td class="num">${d.ks_p.toFixed(3)}</td><td class="num">${d.gini.toFixed(3)}</td><td class="num">${d.top_shares["10%"]}%</td><td>${vBadge(d.verdict)}</td></tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <div class="chart-head"><h3>Core Verified Literature (${esc(activePillar)})</h3><button id="pil-go-bib">View all in Bibliography &rarr;</button></div>
        ${bibItems.map((b) => `<div style="padding:6px 0;border-top:1px solid var(--line)"><b>${esc(b.authors[0] || "")} (${b.year})</b> — ${esc(b.title)} <span class="mono small muted">(${b.cited_by_count.toLocaleString()} cites)</span> ${b.doi ? `<a href="https://doi.org/${encodeURIComponent(b.doi)}" target="_blank" rel="noopener">[DOI]</a>` : ""}<div class="small muted">${esc(b.key_finding)}</div></div>`).join("")}
      </div>
    `;

    PLCharts.renderComparisonBars(root.querySelector("#pil-top10"), items, (d) => d.top_shares["10%"], (d, v) => `${v.toFixed(1)}% (α=${d.alpha.toFixed(2)})`, "EMPIRICAL TOP-10% CONCENTRATION");
    PLCharts.renderCCDFOverlay(root.querySelector("#pil-ccdf"), items.slice(0, 5), { showPL: true, normalizeX: true });

    root.querySelectorAll("#pil-nav button").forEach((b) => b.addEventListener("click", () => { activePillar = b.dataset.p; viewPillars(root); }));
    root.querySelectorAll("tr.click-row").forEach((tr) => tr.addEventListener("click", () => jumpToDataset(tr.dataset.id)));
    root.querySelector("#pil-go-bib").addEventListener("click", () => { PLBib.filterForDomain(pm.domains[0]); location.hash = "#bibliography"; });

    if (activePillar === "wealth") {
      const updateCalc = () => {
        const a = parseFloat(root.querySelector("#pw-alpha").value);
        root.querySelector("#pw-av").textContent = a.toFixed(2);
        const s = (f) => (PLStats.paretoTopShare(a, f) * 100).toFixed(1) + "%";
        root.querySelector("#pw-calc").innerHTML = `
          <div class="calc-stat"><div class="v">${s(0.001)}</div><div class="k">Top 0.1% holds</div></div>
          <div class="calc-stat"><div class="v">${s(0.01)}</div><div class="k">Top 1% holds</div></div>
          <div class="calc-stat"><div class="v">${s(0.10)}</div><div class="k">Top 10% holds</div></div>
          <div class="calc-stat"><div class="v">${s(0.20)}</div><div class="k">Top 20% holds</div></div>
          <div class="calc-stat"><div class="v">${(a - 1).toFixed(2)}</div><div class="k">Pareto Index α<sub>P</sub></div></div>
          <div class="calc-stat"><div class="v">${(1 / (2 * a - 3)).toFixed(3)}</div><div class="k">Theoretical Tail Gini</div></div>
        `;
      };
      root.querySelector("#pw-alpha").addEventListener("input", updateCalc);
      root.querySelector("#pw-classic").addEventListener("click", () => { root.querySelector("#pw-alpha").value = 2.16; updateCalc(); });
      root.querySelector("#pw-zipf").addEventListener("click", () => { root.querySelector("#pw-alpha").value = 2.05; updateCalc(); });
      root.querySelector("#pw-forbes").addEventListener("click", () => { root.querySelector("#pw-alpha").value = 2.49; updateCalc(); });
      updateCalc();
    }
  }

  // ---------------- TAB 6: DEBATES ----------------
  function viewDebates(root) {
    const bibMap = new Map(BIB_DATA.entries.map((e) => [e.id, e]));
    const citeLinks = (ids) => (ids || []).map((id) => {
      const b = bibMap.get(id);
      if (!b) return "";
      const lbl = `${(b.authors[0] || id).split(" ").slice(-1)[0]} (${b.year})`;
      return b.doi ? `<a href="https://doi.org/${encodeURIComponent(b.doi)}" target="_blank" rel="noopener">${esc(lbl)}</a>` : `<span>${esc(lbl)}</span>`;
    }).filter(Boolean).join(" · ");

    root.innerHTML = `
      <div class="kicker">Scholarly Synthesis</div>
      <h1>${esc(DEBATES_DATA.title)}</h1>
      <p class="thesis">${esc(DEBATES_DATA.subtitle)}</p>
      ${DEBATES_DATA.debates.map((d) => `
        <article class="debate-card">
          <div class="meta-row mb-8">${d.domains.map((dm) => `<span class="badge b-muted">${esc(dm)}</span>`).join("")}</div>
          <h2>${esc(d.title)}</h2>
          <div class="debate-cols">
            <div class="debate-box claim"><strong>${esc(d.claim_title)}</strong><p>${esc(d.claim_text)}</p><div class="mono small muted">${citeLinks(d.claim_cites)}</div></div>
            <div class="debate-box critique"><strong>${esc(d.critique_title)}</strong><p>${esc(d.critique_text)}</p><div class="mono small muted">${citeLinks(d.critique_cites)}</div></div>
          </div>
          <div class="debate-box consensus"><strong>Current Synthesis:</strong> ${esc(d.consensus)} <span class="mono small muted">(${citeLinks(d.consensus_cites)})</span></div>
          <div class="mt-8" style="display:flex;justify-content:space-between;flex-wrap:wrap;gap:8px;align-items:center">
            <span class="small muted"><b>Atlas takeaway:</b> ${esc(d.atlas_takeaway)}</span>
            ${d.atlas_link ? `<button class="jump-db" data-ds="${esc(d.atlas_link)}">Inspect ${esc(d.atlas_link)} &rarr;</button>` : ""}
          </div>
        </article>
      `).join("")}
    `;
    root.querySelectorAll(".jump-db").forEach((b) => b.addEventListener("click", () => jumpToDataset(b.dataset.ds)));
  }

  // ---------------- TAB 7: METHODS & PROVENANCE ----------------
  function viewMethods(root) {
    const list = DS_DATA.datasets;
    root.innerHTML = `
      <div class="kicker">Reproducibility &amp; Audit Trail</div>
      <h1>Methods, Equations &amp; Dataset Provenance</h1>
      <div class="grid-2">
        <div class="card">
          <h3>Continuous, Discrete &amp; Binned MLE</h3>
          <div class="formula">Continuous:  α̂ = 1 + n · [Σ ln(xᵢ / x_min)]⁻¹   SE = (α̂ − 1)/√n</div>
          <div class="formula">Discrete:    Hurwitz-zeta exact MLE  ζ(α, x_min) = Σ (k + x_min)⁻ᵅ</div>
          <div class="formula">Binned:      Virkar–Clauset (2014)  Σ cⱼ ln[(bⱼ/b_min)¹⁻ᵅ − (bⱼ₊₁/b_min)¹⁻ᵅ]</div>
          <p class="small muted">Lower cutoff x<sub>min</sub> minimizes the Kolmogorov–Smirnov distance D between empirical and fitted tail CDFs (never OLS on log-log histograms).</p>
        </div>
        <div class="card">
          <h3>Goodness-of-Fit &amp; Model Comparison</h3>
          <div class="formula">KS Bootstrap:  p_KS = Pr(D_syn ≥ D_emp)  [reject pure PL if p_KS &lt; 0.10]</div>
          <div class="formula">Vuong (1989):  R_norm = Σ(ℓ_PL − ℓ_alt) / (√n · σ_R)  [non-nested models]</div>
          <div class="formula">Nested χ²₁:    −2(ℓ_PL − ℓ_TPL) ~ ½δ₀ + ½χ²₁  [PL nested inside TPL]</div>
          <p class="small muted">Deterministic seed <code>42</code> throughout. Moment regimes: α ≤ 2 (infinite mean), 2 &lt; α ≤ 3 (infinite variance), α &gt; 3 (finite variance).</p>
        </div>
      </div>

      <div class="card">
        <h3>Full Provenance Table (${list.length} Core Empirical Series)</h3>
        <div class="table-wrap">
          <table class="data-table">
            <thead><tr><th>ID</th><th>Domain</th><th>Region</th><th>Source</th><th class="num">N</th><th class="num">n_tail</th><th class="num">α</th><th>SHA-256</th></tr></thead>
            <tbody>
              ${list.map((d) => `<tr><td><code>${esc(d.id)}</code></td><td>${esc(d.domain)}</td><td>${rBadge(d.region || "Global")}</td><td>${esc(d.source_name)}${d.source_url ? ` <a href="${esc(d.source_url)}" target="_blank" rel="noopener">[src]</a>` : ""}</td><td class="num">${d.n_total.toLocaleString()}</td><td class="num">${d.n_tail.toLocaleString()}</td><td class="num">${d.alpha.toFixed(2)}</td><td><code>${esc((d.sha256 || "").slice(0, 12))}</code></td></tr>`).join("")}
            </tbody>
          </table>
        </div>
      </div>

      <div class="card">
        <h3>Known Limitations &amp; Privacy Guard</h3>
        <ul>
          <li>Small-sample country and trophy series (n &lt; 150) carry wider standard errors and lower statistical power to separate Pareto from lognormal tails.</li>
          <li>Wikipedia-derived lists (billionaires, F1 winners, Grand Slams) reflect snapshot wiki tables parsed reproducibly from cached MediaWiki wikitext with SHA-256 hashes.</li>
          <li>Official sibling-project pulls (<code>IndianCinemaArchive</code>, <code>Setu</code>, <code>FinanceAtlas</code>, <code>GlobalFloodBench</code>, <code>BharataBhashaAtlas</code>) expose strictly numeric aggregate distributions — zero lyrics, subtitles, PANs, or personal case text.</li>
          <li>OpenAlex expansion bibliography entries carry auto-classified stance/mechanism tags clearly marked <code>curated: false</code>, distinct from hand-annotated seminal entries.</li>
        </ul>
      </div>
    `;
  }

  // ---------------- TAB 8: PAPER & STUDY ----------------
  let STUDY_DATA = null;
  async function viewPaper(root) {
    root.innerHTML = `<section class="loading-box"><p class="kicker">Loading Study Results</p><h1>Preparing Finite-Sample Audit Manuscript&hellip;</h1></section>`;
    try {
      if (!STUDY_DATA) {
        const res = await fetch("paper/study_results.json");
        if (!res.ok) throw new Error(`HTTP ${res.status}`);
        STUDY_DATA = await res.json();
      }
    } catch (err) {
      root.innerHTML = `<div class="card"><h2>Failed to load study results</h2><p class="mono small">${esc(err && err.message ? err.message : String(err))}</p></div>`;
      return;
    }

    const e1 = STUDY_DATA.exp1_empirical_audit;
    const e2 = STUDY_DATA.exp2_mc_power;
    const e3 = STUDY_DATA.exp3_ablations;
    const e4 = STUDY_DATA.exp4_bibliometrics;
    const uq = e3.usgs_quantization_recovery;
    const proj = e2.empirical_projection;
    const vc = e1.verdict_counts_all;

    root.innerHTML = `
      <div class="kicker">Publishable Research Manuscript · December 2026</div>
      <h1>How Often Do Claimed Power Laws Survive Finite-Sample Testing?</h1>
      <p class="thesis">A cross-domain empirical audit of <strong>${e1.n_core_series} real-world series (${e1.total_sliceable_fits} sliceable fits)</strong>, Monte Carlo Vuong statistical-power mapping, quantization/binning/top-<em>k</em> ablations, and a <strong>${e4.total_papers}-paper OpenAlex/Crossref bibliometric asymmetry analysis</strong>.</p>

      <div class="callout teal">
        <strong>1-Minute Short-Equivalent Takeaway:</strong> Only <strong>${vc["strong-power-law"]} of ${e1.n_core_series}</strong> series pass every strict power-law test — yet <strong>${proj.n_contested_power_lt_80} of ${proj.n_contested} (${proj.pct_contested_power_lt_80}%)</strong> "plausible-contested" series sit inside the <strong>underpowered zone (&lt;80% Vuong power)</strong>. Meanwhile, continuous KS falsely rejects 0.1-magnitude-rounded USGS earthquakes (<em>p</em> = ${uq.continuous_fit.ks_p.toFixed(3)}) until Virkar–Clauset binning recovers Gutenberg–Richter (<em>b</em> = ${uq.binned_fit_exact.b_value.toFixed(2)}, <em>p</em> = ${uq.binned_fit_exact.ks_p.toFixed(3)}). Across ${e4.total_citations.toLocaleString()} citations, pro-power-law papers receive <strong>${e4.pro_vs_skeptical_cite_ratio.toFixed(2)}×</strong> more citations than skeptical/nuanced work.
        <div class="paper-actions">
          <a class="btn-link" href="paper/power_laws_finite_sample_audit.pdf" target="_blank" rel="noopener">Open Manuscript PDF</a>
          <a class="btn-link secondary" href="paper/power_laws_finite_sample_audit.pdf" download>Download PDF</a>
          <a class="btn-link secondary" href="paper/study_results.json" download>Download study_results.json</a>
          <a class="btn-link secondary" href="data/bibliography.bib" download>Download bibliography.bib</a>
        </div>
      </div>

      <div class="kpi-grid">
        <div class="kpi"><div class="val">${vc["strong-power-law"]} / ${e1.n_core_series}</div><div class="lbl">Strong Power Law</div><div class="sub">${vc["plausible-contested"]} plausible-contested</div></div>
        <div class="kpi"><div class="val">${e1.neg_controls_rejected} / ${e1.n_negative_controls}</div><div class="lbl">Negative Controls</div><div class="sub">100% specificity</div></div>
        <div class="kpi"><div class="val">${proj.pct_contested_power_lt_80}%</div><div class="lbl">Contested &lt;80% Power</div><div class="sub">${proj.n_contested_power_lt_80}/${proj.n_contested} series underpowered</div></div>
        <div class="kpi"><div class="val">b = ${uq.binned_fit_exact.b_value.toFixed(2)}</div><div class="lbl">USGS Binned Recovery</div><div class="sub">p = ${uq.continuous_fit.ks_p.toFixed(3)} → ${uq.binned_fit_exact.ks_p.toFixed(3)}</div></div>
        <div class="kpi"><div class="val">${e4.pro_vs_skeptical_cite_ratio.toFixed(2)}×</div><div class="lbl">Pro / Skept. Cites</div><div class="sub">${e4.total_citations.toLocaleString()} total citations</div></div>
        <div class="kpi"><div class="val">${e2.engine_parity_delta_r_norm.toFixed(5)}</div><div class="lbl">MC Engine Parity</div><div class="sub">|ΔR<sub>norm</sub>| vs stdlib CSN</div></div>
      </div>

      <div class="card">
        <h3>Publication Figures (Vector PDF in Manuscript · 300 dpi PNG Below)</h3>
        <div class="fig-grid">
          <figure class="fig-card">
            <img src="paper/fig1_corpus_verdicts.png" alt="Figure 1: Cross-domain verdicts and tail exponent vs sample size" loading="lazy">
            <figcaption><strong>Figure 1.</strong> (A) Five-tier CSN/Vuong verdict distribution across all 10 domains (N = ${e1.n_core_series}). (B) Fitted tail sample size <em>n</em><sub>tail</sub> versus exponent α̂ with moment-regime boundaries and negative controls.</figcaption>
          </figure>
          <figure class="fig-card">
            <img src="paper/fig2_mc_power_identifiability.png" alt="Figure 2: Monte Carlo Vuong power curves" loading="lazy">
            <figcaption><strong>Figure 2.</strong> Monte Carlo Vuong LLR statistical power (p &lt; 0.10, ${e2.reps_per_cell} draws/cell) separating true Pareto from truncated Lognormal (A) and vice versa (B), overlaid with empirical <em>n</em><sub>tail</sub> rugs.</figcaption>
          </figure>
          <figure class="fig-card">
            <img src="paper/fig3_binning_truncation_ablation.png" alt="Figure 3: Binning and top-k censoring ablations" loading="lazy">
            <figcaption><strong>Figure 3.</strong> (A) Virkar–Clauset log-binning exponent bias and SE ratio across M = 5–20 bins with USGS 0.1-magnitude quantization recovery callout. (B) Top-<em>k</em> censoring exponent drift α̂(<em>k</em>)/α̂<sub>all</sub>.</figcaption>
          </figure>
          <figure class="fig-card">
            <img src="paper/fig4_bibliometric_asymmetry.png" alt="Figure 4: Bibliometric citation asymmetry" loading="lazy">
            <figcaption><strong>Figure 4.</strong> (A) OpenAlex citation share by stance across publication eras (1896–2026). (B) Domain-level comparison of pro-power-law literature share against empirical strong-PL and contested rates.</figcaption>
          </figure>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <h3>Exp 3A · USGS Quantization Recovery</h3>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Estimator</th><th class="num">α̂</th><th class="num">SE</th><th class="num">p<sub>KS</sub></th><th>Verdict</th></tr></thead>
              <tbody>
                <tr><td>Continuous CSN (${uq.continuous_tie_rate_pct.toFixed(1)}% tied)</td><td class="num">${uq.continuous_fit.alpha.toFixed(2)}</td><td class="num">${uq.continuous_fit.alpha_se.toFixed(3)}</td><td class="num">${uq.continuous_fit.ks_p.toFixed(3)}</td><td>${vBadge(uq.continuous_fit.verdict)}</td></tr>
                <tr><td>Binned (0.1-mag exact)</td><td class="num">${uq.binned_fit_exact.alpha.toFixed(2)}</td><td class="num">${uq.binned_fit_exact.alpha_se.toFixed(3)}</td><td class="num">${uq.binned_fit_exact.ks_p.toFixed(3)}</td><td>${vBadge(uq.binned_fit_exact.verdict)}</td></tr>
                <tr><td>Binned (open top ≥7.4)</td><td class="num">${uq.binned_fit_open_top.alpha.toFixed(2)}</td><td class="num">${uq.binned_fit_open_top.alpha_se.toFixed(3)}</td><td class="num">${uq.binned_fit_open_top.ks_p.toFixed(3)}</td><td>${vBadge(uq.binned_fit_open_top.verdict)}</td></tr>
              </tbody>
            </table>
          </div>
          <p class="small muted mt-8">Direct Aki (1965) Gutenberg–Richter MLE: <em>b</em> = ${uq.gr_aki_direct_b.toFixed(3)} (implied α = ${uq.gr_aki_implied_alpha.toFixed(3)}).</p>
        </div>

        <div class="card">
          <h3>Exp 3B · Micro-to-Binned Summary</h3>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th class="num">Bins M</th><th class="num">Med |Δα̂|</th><th class="num">Med SE Ratio</th><th class="num">Verdict Match</th></tr></thead>
              <tbody>
                ${e3.bin_summary_by_m.map((r) => `<tr><td class="num">${r.n_bins}</td><td class="num">${r.median_abs_delta.toFixed(3)}</td><td class="num">${r.median_se_ratio.toFixed(2)}×</td><td class="num">${r.verdict_concordance_pct.toFixed(1)}%</td></tr>`).join("")}
              </tbody>
            </table>
          </div>
          <p class="small muted mt-8">Open-top brackets <code>[b<sub>M−1</sub>, ∞)</code> enforce exact Pareto PMF normalization; evaluated across 6 large micro-empirical series.</p>
        </div>
      </div>

      <div class="grid-2">
        <div class="card">
          <h3>Exp 1 · Domain Verdict Matrix</h3>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Domain</th><th class="num">N</th><th class="num">Strong</th><th class="num">Contested</th><th class="num">TPL/LN</th><th class="num">Rej.</th><th class="num">Med α̂</th></tr></thead>
              <tbody>
                ${e1.domain_summary.map((d) => `<tr><td><b>${esc(d.domain)}</b></td><td class="num">${d.total}</td><td class="num">${d.strong_pl}</td><td class="num">${d.plausible_contested}</td><td class="num">${d.truncated_pl + d.lognormal_preferred}</td><td class="num">${d.rejected}</td><td class="num">${d.median_alpha.toFixed(2)}</td></tr>`).join("")}
              </tbody>
            </table>
          </div>
        </div>

        <div class="card">
          <h3>Exp 4 · Bibliography by Stance (${e4.total_papers} Works)</h3>
          <div class="table-wrap">
            <table class="data-table">
              <thead><tr><th>Stance</th><th class="num">Papers</th><th class="num">Citations</th><th class="num">Share</th><th class="num">Med.</th></tr></thead>
              <tbody>
                ${e4.by_stance.map((s) => `<tr><td><b>${esc(s.stance)}</b></td><td class="num">${s.n_papers}</td><td class="num">${s.total_citations.toLocaleString()}</td><td class="num">${s.pct_citations.toFixed(1)}%</td><td class="num">${s.median_citations.toFixed(0)}</td></tr>`).join("")}
              </tbody>
            </table>
          </div>
          <p class="small muted mt-8">Note: ${e4.dropped_unverified_seed_count} unverified candidate seeds were excluded after failing OpenAlex/Crossref API verification. Seed: <code>${STUDY_DATA.seed}</code>.</p>
        </div>
      </div>
    `;
  }

  function route() {
    const hash = (location.hash || "#overview").replace(/^#/, "");
    const root = document.getElementById("app");
    if (hash === "explorer") { renderTabs("explorer"); viewExplorer(root); }
    else if (hash === "pillars") { renderTabs("pillars"); viewPillars(root); }
    else if (hash === "bibliography") { renderTabs("bibliography"); PLBib.render(root, BIB_DATA, jumpToDataset); }
    else if (hash === "mechanisms") { renderTabs("mechanisms"); PLSandbox.render(root); }
    else if (hash === "debates") { renderTabs("debates"); viewDebates(root); }
    else if (hash === "methods") { renderTabs("methods"); viewMethods(root); }
    else if (hash === "paper") { renderTabs("paper"); viewPaper(root); }
    else { renderTabs("overview"); viewOverview(root); }
    window.scrollTo(0, 0);
  }

  async function init() {
    try {
      const [dsRes, bibRes, debRes] = await Promise.all([
        fetch("data/datasets.json"),
        fetch("data/bibliography.json"),
        fetch("data/debates.json"),
      ]);
      DS_DATA = await dsRes.json();
      BIB_DATA = await bibRes.json();
      DEBATES_DATA = await debRes.json();
      const fm = document.getElementById("footer-meta");
      if (fm) {
        fm.textContent = `Power Law Bibliography & Atlas · ${DS_DATA.datasets.length} empirical series · ${BIB_DATA.total} verified references (generated ${DS_DATA.generated_at}) · Owner-only view`;
      }
      window.addEventListener("hashchange", route);
      route();
    } catch (err) {
      document.getElementById("app").innerHTML = `<div class="card"><h2>Failed to load atlas data</h2><p class="mono small">${esc(err && err.message ? err.message : String(err))}</p></div>`;
    }
  }

  init();
})();
