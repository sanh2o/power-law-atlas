/* Bibliography Workbench tab (#bibliography) — search, multi-facet slice & BibTeX/CSV/JSON export. */
(function () {
  "use strict";

  const state = {
    q: "",
    domain: "",
    region: "",
    stance: "",
    type: "",
    mech: "",
    yrMin: 1890,
    yrMax: 2026,
    minCite: 0,
    oaOnly: false,
    curatedOnly: false,
    sort: "cited_desc",
    limit: 60,
  };

  function esc(s) {
    return String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function filterEntries(entries) {
    const q = state.q.trim().toLowerCase();
    const out = entries.filter((e) => {
      if (state.domain && !e.domains.includes(state.domain)) return false;
      if (state.region && (e.region_scope || "Global") !== state.region) return false;
      if (state.stance && e.verdict_stance !== state.stance) return false;
      if (state.type && e.entry_type !== state.type) return false;
      if (state.mech && e.mechanism_family !== state.mech) return false;
      if (e.year && (e.year < state.yrMin || e.year > state.yrMax)) return false;
      if (e.cited_by_count < state.minCite) return false;
      if (state.oaOnly && !e.is_oa) return false;
      if (state.curatedOnly && !e.curated) return false;
      if (q) {
        const hay = `${e.id} ${e.title} ${e.authors.join(" ")} ${e.venue} ${e.key_finding} ${e.domains.join(" ")} ${e.region_scope || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
    if (state.sort === "cited_desc") out.sort((a, b) => b.cited_by_count - a.cited_by_count);
    else if (state.sort === "year_desc") out.sort((a, b) => (b.year || 0) - (a.year || 0));
    else if (state.sort === "year_asc") out.sort((a, b) => (a.year || 9999) - (b.year || 9999));
    else if (state.sort === "author_asc") out.sort((a, b) => (a.authors[0] || "").localeCompare(b.authors[0] || ""));
    return out;
  }

  function bibtexOf(e) {
    const type = e.entry_type === "book" ? "book" : "article";
    const auth = (e.authors || []).join(" and ") || "Unknown";
    const lines = [
      `@${type}{${e.id},`,
      `  author = {${auth}},`,
      `  title = {{${e.title}}},`,
    ];
    if (e.year) lines.push(`  year = {${e.year}},`);
    if (e.venue) lines.push(`  ${type === "book" ? "publisher" : "journal"} = {${e.venue}},`);
    if (e.doi) lines.push(`  doi = {${e.doi}},`);
    if (e.oa_url) lines.push(`  url = {${e.oa_url}},`);
    lines.push(`}`);
    return lines.join("\n");
  }

  function downloadBlob(name, mime, text) {
    const blob = new Blob([text], { type: mime });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function stanceBadge(s) {
    const cls = { foundational: "b-plum", supports: "b-strong", nuance: "b-plausible", method: "b-lognormal", critiques: "b-rejected" }[s] || "b-muted";
    return `<span class="badge ${cls}">${esc(s)}</span>`;
  }

  function render(root, bibData, onOpenDataset) {
    const all = bibData.entries || [];
    const filtered = filterEntries(all);
    const domains = [...new Set(all.flatMap((e) => e.domains))].sort();
    const regions = [...new Set(all.map((e) => e.region_scope || "Global"))].sort();
    const stances = [...new Set(all.map((e) => e.verdict_stance))].sort();
    const types = [...new Set(all.map((e) => e.entry_type))].sort();
    const mechs = [...new Set(all.map((e) => e.mechanism_family))].sort();

    root.innerHTML = `
      <div class="kicker">Power Law Bibliography · 1896–2026 · 100% API-Verified</div>
      <h1>The Power Law Bibliography</h1>
      <p class="thesis"><strong>${all.length}</strong> scholarly works verified live via OpenAlex and Crossref (${bibData.curated_count} hand-curated seminal/domain works + ${bibData.expanded_count} high-citation OpenAlex discoveries; ${bibData.with_doi_count} with resolved DOIs; ${bibData.oa_count} Open Access). Slice by domain, stance, generative mechanism, year, or citation count, then export any slice as BibTeX, CSV, or JSON.</p>

      <div class="grid-2">
        <div class="card">
          <div class="chart-head"><h3>Publication Timeline (1890s–2020s)</h3><span class="chart-note">Stacked by verdict stance</span></div>
          <div class="chart-wrap" id="bib-timeline"></div>
          <div class="legend-row">
            <span><i class="sw" style="background:#2A343B"></i>foundational</span>
            <span><i class="sw" style="background:#4B7957"></i>supports</span>
            <span><i class="sw" style="background:#1A6B6D"></i>nuance</span>
            <span><i class="sw" style="background:#445B7E"></i>method</span>
            <span><i class="sw" style="background:#C0553A"></i>critiques</span>
          </div>
        </div>
        <div class="card">
          <div class="chart-head"><h3>Domain × Stance Matrix</h3><span class="chart-note">Click any cell to filter below</span></div>
          <div class="chart-wrap" id="bib-heatmap"></div>
        </div>
      </div>

      <div class="ctl-bar" id="bib-controls">
        <input id="bib-q" type="search" placeholder="Search title, author, venue, finding…" value="${esc(state.q)}" style="min-width:210px">
        <label>Region <select id="bib-reg"><option value="">All</option>${regions.map((r) => `<option value="${esc(r)}"${state.region === r ? " selected" : ""}>${esc(r)}</option>`).join("")}</select></label>
        <label>Domain <select id="bib-dom"><option value="">All</option>${domains.map((d) => `<option value="${esc(d)}"${state.domain === d ? " selected" : ""}>${esc(d)}</option>`).join("")}</select></label>
        <label>Stance <select id="bib-stance"><option value="">All</option>${stances.map((s) => `<option value="${esc(s)}"${state.stance === s ? " selected" : ""}>${esc(s)}</option>`).join("")}</select></label>
        <label>Type <select id="bib-type"><option value="">All</option>${types.map((t) => `<option value="${esc(t)}"${state.type === t ? " selected" : ""}>${esc(t)}</option>`).join("")}</select></label>
        <label>Mechanism <select id="bib-mech"><option value="">All</option>${mechs.map((m) => `<option value="${esc(m)}"${state.mech === m ? " selected" : ""}>${esc(m)}</option>`).join("")}</select></label>
        <label>From <input id="bib-ymin" type="number" min="1890" max="2026" value="${state.yrMin}" style="width:66px"></label>
        <label>To <input id="bib-ymax" type="number" min="1890" max="2026" value="${state.yrMax}" style="width:66px"></label>
        <label>Sort <select id="bib-sort">
          <option value="cited_desc"${state.sort === "cited_desc" ? " selected" : ""}>Most cited</option>
          <option value="year_desc"${state.sort === "year_desc" ? " selected" : ""}>Newest first</option>
          <option value="year_asc"${state.sort === "year_asc" ? " selected" : ""}>Oldest first</option>
          <option value="author_asc"${state.sort === "author_asc" ? " selected" : ""}>First author A–Z</option>
        </select></label>
        <label><input id="bib-oa" type="checkbox"${state.oaOnly ? " checked" : ""}> OA only</label>
        <label><input id="bib-cur" type="checkbox"${state.curatedOnly ? " checked" : ""}> Curated only</label>
        <button id="bib-reset">Reset</button>
      </div>

      <div class="ctl-bar" style="justify-content:space-between">
        <div class="mono small">Showing <b>${Math.min(state.limit, filtered.length)}</b> of <b>${filtered.length}</b> matching entries (${all.length} total verified)</div>
        <div style="display:flex;gap:6px;flex-wrap:wrap">
          <button class="primary" id="exp-bib">Export .bib</button>
          <button id="exp-csv">Export .csv</button>
          <button id="exp-json">Export .json</button>
        </div>
      </div>

      <div id="bib-list">
        ${filtered.slice(0, state.limit).map((e) => `
          <article class="bib-card">
            <div class="meta-row">
              ${stanceBadge(e.verdict_stance)}
              <span class="badge b-muted">${esc(e.entry_type)}</span>
              ${e.region_scope && e.region_scope !== "Global" && e.region_scope !== "Theoretical" ? `<span class="badge b-region">${esc(e.region_scope)}</span>` : ""}
              ${e.domains.map((d) => `<span class="badge b-muted">${esc(d)}</span>`).join("")}
              <span>${e.year || "n.d."}</span>
              <span>· <b>${e.cited_by_count.toLocaleString()}</b> citations (${esc(e.source_api)})</span>
              ${e.reported_alpha && e.reported_alpha !== "n/a" ? `<span>· α: <b>${esc(e.reported_alpha)}</b></span>` : ""}
              ${e.is_oa ? `<span class="badge b-strong">OA</span>` : ""}
              ${e.curated ? `<span class="badge b-plum">curated</span>` : ""}
            </div>
            <div class="title">${esc(e.title)}</div>
            <div class="authors">${esc((e.authors || []).join(", "))}${e.venue ? ` — <em>${esc(e.venue)}</em>` : ""}</div>
            <div class="finding">${esc(e.key_finding)}</div>
            <div class="bib-actions">
              ${e.doi ? `<a href="https://doi.org/${encodeURIComponent(e.doi)}" target="_blank" rel="noopener">DOI: ${esc(e.doi)}</a>` : ""}
              ${e.openalex_id ? `<a href="${esc(e.openalex_id)}" target="_blank" rel="noopener">OpenAlex</a>` : ""}
              ${e.oa_url ? `<a href="${esc(e.oa_url)}" target="_blank" rel="noopener">Open PDF/Text</a>` : ""}
              <button class="copy-bib-btn" data-id="${esc(e.id)}">Copy BibTeX</button>
              ${(e.linked_datasets || []).slice(0, 3).map((ds) => `<button class="jump-ds-btn" data-ds="${esc(ds)}">Inspect: ${esc(ds)}</button>`).join("")}
            </div>
          </article>
        `).join("") || `<div class="card"><p class="muted">No bibliography entries match the current filters.</p></div>`}
      </div>
      ${filtered.length > state.limit ? `<div style="text-align:center;margin:12px 0"><button class="primary" id="bib-more">Load ${Math.min(60, filtered.length - state.limit)} more entries</button></div>` : ""}
    `;

    PLCharts.renderBibTimeline(root.querySelector("#bib-timeline"), filtered);
    PLCharts.renderDomainStanceHeatmap(root.querySelector("#bib-heatmap"), all, (d, s) => {
      state.domain = state.domain === d && state.stance === s ? "" : d;
      state.stance = state.domain ? s : "";
      state.limit = 60;
      render(root, bibData, onOpenDataset);
    });

    const rerun = () => { state.limit = 60; render(root, bibData, onOpenDataset); };
    const qEl = root.querySelector("#bib-q");
    qEl.addEventListener("input", () => { state.q = qEl.value; rerun(); const el = root.querySelector("#bib-q"); if (el) { el.focus(); el.setSelectionRange(el.value.length, el.value.length); } });
    root.querySelector("#bib-reg").addEventListener("change", (e) => { state.region = e.target.value; rerun(); });
    root.querySelector("#bib-dom").addEventListener("change", (e) => { state.domain = e.target.value; rerun(); });
    root.querySelector("#bib-stance").addEventListener("change", (e) => { state.stance = e.target.value; rerun(); });
    root.querySelector("#bib-type").addEventListener("change", (e) => { state.type = e.target.value; rerun(); });
    root.querySelector("#bib-mech").addEventListener("change", (e) => { state.mech = e.target.value; rerun(); });
    root.querySelector("#bib-ymin").addEventListener("change", (e) => { state.yrMin = parseInt(e.target.value, 10) || 1890; rerun(); });
    root.querySelector("#bib-ymax").addEventListener("change", (e) => { state.yrMax = parseInt(e.target.value, 10) || 2026; rerun(); });
    root.querySelector("#bib-sort").addEventListener("change", (e) => { state.sort = e.target.value; rerun(); });
    root.querySelector("#bib-oa").addEventListener("change", (e) => { state.oaOnly = e.target.checked; rerun(); });
    root.querySelector("#bib-cur").addEventListener("change", (e) => { state.curatedOnly = e.target.checked; rerun(); });
    root.querySelector("#bib-reset").addEventListener("click", () => {
      Object.assign(state, { q: "", domain: "", region: "", stance: "", type: "", mech: "", yrMin: 1890, yrMax: 2026, minCite: 0, oaOnly: false, curatedOnly: false, sort: "cited_desc", limit: 60 });
      render(root, bibData, onOpenDataset);
    });

    const more = root.querySelector("#bib-more");
    if (more) more.addEventListener("click", () => { state.limit += 60; render(root, bibData, onOpenDataset); });

    root.querySelector("#exp-bib").addEventListener("click", () => {
      downloadBlob("power_law_bibliography_filtered.bib", "text/plain;charset=utf-8", filtered.map(bibtexOf).join("\n\n"));
    });
    root.querySelector("#exp-csv").addEventListener("click", () => {
      const hdr = ["id", "year", "authors", "title", "venue", "doi", "oa_url", "cited_by_count", "domains", "stance", "mechanism"];
      const rows = filtered.map((e) => [e.id, e.year || "", e.authors.join("; "), e.title, e.venue, e.doi, e.oa_url, e.cited_by_count, e.domains.join("|"), e.verdict_stance, e.mechanism_family]
        .map((v) => `"${String(v ?? "").replace(/"/g, '""')}"`).join(","));
      downloadBlob("power_law_bibliography_filtered.csv", "text/csv;charset=utf-8", [hdr.join(","), ...rows].join("\n"));
    });
    root.querySelector("#exp-json").addEventListener("click", () => {
      downloadBlob("power_law_bibliography_filtered.json", "application/json", JSON.stringify(filtered, null, 2));
    });

    root.querySelectorAll(".copy-bib-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const entry = all.find((x) => x.id === btn.dataset.id);
        if (!entry) return;
        const txt = bibtexOf(entry);
        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(txt).then(() => { btn.textContent = "Copied!"; setTimeout(() => { btn.textContent = "Copy BibTeX"; }, 1200); });
        } else {
          btn.textContent = "Use Export .bib";
        }
      });
    });
    root.querySelectorAll(".jump-ds-btn").forEach((btn) => {
      btn.addEventListener("click", () => onOpenDataset && onOpenDataset(btn.dataset.ds));
    });
  }

  function filterForDomain(dom) {
    Object.assign(state, { q: "", domain: dom, region: "", stance: "", type: "", mech: "", yrMin: 1890, yrMax: 2026, minCite: 0, oaOnly: false, curatedOnly: false, sort: "cited_desc", limit: 60 });
  }

  window.PLBib = { render, filterForDomain };
})();
