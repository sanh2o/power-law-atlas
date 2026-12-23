/* Mechanisms Simulator & Client-Side "Test Your Own Data" Lab (#mechanisms). */
(function () {
  "use strict";

  const PRESETS = {
    pareto22: { label: "Synthetic Pareto (α=2.2)", fn: () => { const r = PLStats.mulberry32(42); return Array.from({ length: 400 }, () => 10 * Math.pow(1 - r(), -1 / 1.2)); } },
    lognormal: { label: "Synthetic Lognormal (σ=1.1)", fn: () => { const r = PLStats.mulberry32(77); return Array.from({ length: 400 }, () => Math.exp(3 + 1.1 * Math.sqrt(-2 * Math.log(Math.max(1e-9, r()))) * Math.cos(2 * Math.PI * r()))); } },
    exp: { label: "Synthetic Exponential", fn: () => { const r = PLStats.mulberry32(99); return Array.from({ length: 400 }, () => -25 * Math.log(Math.max(1e-9, r()))); } },
    gaussian: { label: "Gaussian Human Height (cm)", fn: () => { const r = PLStats.mulberry32(123); return Array.from({ length: 400 }, () => 175 + 9 * Math.sqrt(-2 * Math.log(Math.max(1e-9, r()))) * Math.cos(2 * Math.PI * r())); } },
    rosen: { label: "Rosen Superstar Pay", fn: () => PLStats.simRosenSuperstar(400, 2.1, 10, 17) },
  };

  let simMode = "yule";

  function render(root) {
    root.innerHTML = `
      <div class="kicker">Equifinality &amp; Interactive Sandbox</div>
      <h1>Four Recipes That All Make Straight Lines</h1>
      <p class="thesis">A core warning of Stumpf &amp; Porter (2012) and Mitzenmacher (2004): <strong>fitting a straight line on a log-log plot never identifies a unique mechanism.</strong> Explore four completely different generative processes below — then paste your own column of numbers to test it 100% locally in your browser.</p>

      <div class="card">
        <div class="pillar-nav" id="mech-tabs">
          <button class="${simMode === "yule" ? "active" : ""}" data-m="yule">1. Yule–Simon (Rich-Get-Richer)</button>
          <button class="${simMode === "kesten" ? "active" : ""}" data-m="kesten">2. Kesten Multiplicative + Floor</button>
          <button class="${simMode === "dpareto" ? "active" : ""}" data-m="dpareto">3. Growth × Exponential Age</button>
          <button class="${simMode === "rosen" ? "active" : ""}" data-m="rosen">4. Rosen Superstar Convexity</button>
        </div>
        <div id="mech-desc" class="callout teal"></div>
        <div class="ctl-bar" id="mech-sliders"></div>
        <div class="calc-grid" id="mech-stats"></div>
        <div class="grid-2 mt-12">
          <div>
            <h3>Log-Log CCDF &amp; MLE Fit</h3>
            <div class="chart-wrap" id="mech-ccdf"></div>
          </div>
          <div>
            <h3>Hill Plot α(k) Stability</h3>
            <div class="chart-wrap" id="mech-hill"></div>
          </div>
        </div>
      </div>

      <div class="card">
        <div class="kicker">Zero-Upload Browser Lab</div>
        <h2>Test Your Own Data</h2>
        <p class="thesis small">Paste any column of positive numbers (comma, space, or newline separated). Everything computes strictly inside your browser — zero bytes leave your machine.</p>
        <div class="chips mb-8">
          ${Object.entries(PRESETS).map(([k, p]) => `<span class="chip preset-chip" data-p="${k}">${p.label}</span>`).join("")}
        </div>
        <textarea id="own-input" class="code-input" placeholder="Paste positive numbers here, e.g. 12, 18, 45, 190, 1200..."></textarea>
        <div class="mt-8" style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
          <button class="primary" id="own-run">Analyze Locally</button>
          <span id="own-msg" class="muted small"></span>
        </div>
        <div id="own-out" class="mt-12"></div>
      </div>
    `;

    function drawSim() {
      const desc = root.querySelector("#mech-desc");
      const sl = root.querySelector("#mech-sliders");
      if (simMode === "yule") {
        desc.innerHTML = "<strong>Yule–Simon Preferential Attachment (1925 / 1955):</strong> With probability <em>p</em> a new entity enters; with 1−<em>p</em> an existing entity gains +1 proportional to its current size. Predicted theoretical tail exponent: <code>α = 1 + 1/(1−p)</code>.";
        sl.innerHTML = `<label>Birth rate p <input id="ms-1" type="range" min="0.05" max="0.45" step="0.05" value="0.20"><span class="mono" id="ms-1v">0.20</span></label><label>Steps <input id="ms-2" type="range" min="500" max="4000" step="500" value="2000"><span class="mono" id="ms-2v">2000</span></label><button id="ms-run" class="primary">Resimulate</button>`;
      } else if (simMode === "kesten") {
        desc.innerHTML = "<strong>Kesten Multiplicative Process (1973):</strong> Wealth/firm sizes multiply by random shocks every period, bounced off a minimum floor <code>b</code>. Without the floor it becomes lognormal; WITH the floor it locks onto a stationary Pareto tail!";
        sl.innerHTML = `<label>Volatility σ <input id="ms-1" type="range" min="0.08" max="0.45" step="0.03" value="0.26"><span class="mono" id="ms-1v">0.26</span></label><label>Floor barrier b <input id="ms-2" type="range" min="0.1" max="1.0" step="0.1" value="0.5"><span class="mono" id="ms-2v">0.50</span></label><button id="ms-run" class="primary">Resimulate</button>`;
      } else if (simMode === "dpareto") {
        desc.innerHTML = "<strong>Reed (2001) Double Pareto:</strong> Entities grow exponentially at rate <code>g</code> and exit/reset at Poisson hazard rate <code>λ</code>. Even pure constant growth produces an exact power-law tail <code>α = 1 + λ/g</code>!";
        sl.innerHTML = `<label>Growth g <input id="ms-1" type="range" min="0.2" max="1.5" step="0.1" value="0.8"><span class="mono" id="ms-1v">0.80</span></label><label>Exit hazard λ <input id="ms-2" type="range" min="0.4" max="2.5" step="0.1" value="1.0"><span class="mono" id="ms-2v">1.00</span></label><button id="ms-run" class="primary">Resimulate</button>`;
      } else {
        desc.innerHTML = "<strong>Rosen (1981) Superstar Convexity:</strong> Underlying athletic/artistic skill is <em>tightly Gaussian</em> (N(100, 10)), yet broadcast replication maps skill exponentially into earnings/fame: <code>Pay = 100·exp(c·z)</code>. Bounded skill yields extreme Pareto inequality.";
        sl.innerHTML = `<label>Convexity c <input id="ms-1" type="range" min="0.4" max="2.8" step="0.2" value="1.8"><span class="mono" id="ms-1v">1.80</span></label><label>Talent σ <input id="ms-2" type="range" min="5" max="20" step="1" value="10"><span class="mono" id="ms-2v">10</span></label><button id="ms-run" class="primary">Resimulate</button>`;
      }

      const compute = () => {
        const v1 = parseFloat(root.querySelector("#ms-1").value);
        const v2 = parseFloat(root.querySelector("#ms-2").value);
        root.querySelector("#ms-1v").textContent = v1.toFixed(2).replace(/\.00$/, "");
        root.querySelector("#ms-2v").textContent = v2.toFixed(2).replace(/\.00$/, "");
        let arr = [];
        if (simMode === "yule") arr = PLStats.simYuleSimon(Math.round(v2), v1, 42);
        else if (simMode === "kesten") arr = PLStats.simKesten(600, 80, v1, v2, 11);
        else if (simMode === "dpareto") arr = PLStats.simDoublePareto(600, v1, v2, 13);
        else arr = PLStats.simRosenSuperstar(600, v1, v2, 17);

        const res = PLStats.analyzeArray(arr, 20);
        if (res.error) return;
        root.querySelector("#mech-stats").innerHTML = `
          <div class="calc-stat"><div class="v">${res.alpha.toFixed(2)} ± ${res.alphaSe.toFixed(2)}</div><div class="k">Fitted α</div></div>
          <div class="calc-stat"><div class="v">${PLCharts.fmtNum(res.xmin)}</div><div class="k">x_min (${res.nTail}/${res.nTotal})</div></div>
          <div class="calc-stat"><div class="v">${res.gini.toFixed(3)}</div><div class="k">Gini</div></div>
          <div class="calc-stat"><div class="v">${res.top10.toFixed(1)}%</div><div class="k">Top 10% Share</div></div>
          <div class="calc-stat"><div class="v">${res.regime.replace("-", " ")}</div><div class="k">Moment Regime</div></div>
        `;
        PLCharts.renderCCDFOverlay(root.querySelector("#mech-ccdf"), [{
          title: simMode, xmin: res.xmin, ccdf_points: res.ccdf,
        }], { showPL: true });
        PLCharts.renderHillPlot(root.querySelector("#mech-hill"), res.hill, res.alpha);
      };

      root.querySelector("#ms-1").addEventListener("input", compute);
      root.querySelector("#ms-2").addEventListener("input", compute);
      root.querySelector("#ms-run").addEventListener("click", compute);
      compute();
    }

    root.querySelectorAll("#mech-tabs button").forEach((b) => {
      b.addEventListener("click", () => {
        simMode = b.dataset.m;
        root.querySelectorAll("#mech-tabs button").forEach((x) => x.classList.toggle("active", x === b));
        drawSim();
      });
    });

    function runOwn() {
      const raw = root.querySelector("#own-input").value;
      const nums = raw.split(/[\s,;]+/).map(Number).filter((v) => Number.isFinite(v) && v > 0);
      const msg = root.querySelector("#own-msg");
      const out = root.querySelector("#own-out");
      if (nums.length < 12) {
        msg.textContent = `Found ${nums.length} positive values (need at least 12).`;
        out.innerHTML = "";
        return;
      }
      const r = PLStats.analyzeArray(nums, 20);
      if (r.error) { msg.textContent = r.error; return; }
      msg.textContent = `Analyzed ${r.nTotal.toLocaleString()} values locally in browser.`;
      const expNote = r.rNormExp > 1.65 ? "Beats exponential" : r.rNormExp < -1.65 ? "Exponential fits BETTER" : "Inconclusive vs exponential";
      out.innerHTML = `
        <div class="calc-grid">
          <div class="calc-stat"><div class="v">${r.alpha.toFixed(2)} ± ${r.alphaSe.toFixed(2)}</div><div class="k">MLE α</div></div>
          <div class="calc-stat"><div class="v">${PLCharts.fmtNum(r.xmin)}</div><div class="k">x_min</div></div>
          <div class="calc-stat"><div class="v">${r.ksD.toFixed(4)}</div><div class="k">KS Distance D</div></div>
          <div class="calc-stat"><div class="v">${r.gini.toFixed(3)}</div><div class="k">Gini</div></div>
          <div class="calc-stat"><div class="v">${r.top10.toFixed(1)}%</div><div class="k">Top 10% Share</div></div>
          <div class="calc-stat"><div class="v">${r.rNormExp.toFixed(2)}</div><div class="k">Vuong vs Exp (${expNote})</div></div>
        </div>
        <div class="grid-2 mt-12">
          <div class="chart-wrap" id="own-ccdf"></div>
          <div class="chart-wrap" id="own-hill"></div>
        </div>
      `;
      PLCharts.renderCCDFOverlay(out.querySelector("#own-ccdf"), [{ title: "User data", xmin: r.xmin, ccdf_points: r.ccdf }], { showPL: true });
      PLCharts.renderHillPlot(out.querySelector("#own-hill"), r.hill, r.alpha);
    }

    root.querySelectorAll(".preset-chip").forEach((ch) => {
      ch.addEventListener("click", () => {
        const p = PRESETS[ch.dataset.p];
        if (!p) return;
        root.querySelector("#own-input").value = p.fn().map((v) => v.toFixed(2)).join(", ");
        runOwn();
      });
    });
    root.querySelector("#own-run").addEventListener("click", runOwn);
    drawSim();
  }

  window.PLSandbox = { render };
})();
