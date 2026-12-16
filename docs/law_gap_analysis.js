/* Renders docs/law_gap_analysis.html from window.GAP_ANALYSIS (data/gap_analysis_bundle.js). */
(function () {
  "use strict";
  const fmt = (n) => (typeof n === "number" ? n.toLocaleString("en-US") : n == null ? "—" : String(n));
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  function lookup(d, key) {
    const [head, ...rest] = key.split(".");
    const path = rest.join(".");
    switch (head) {
      case "rel": return d.by_relationship[path] ?? 0;
      case "ver": return d.verification[path] ?? 0;
      case "laws": return d.facts.law_count_by_code[path] ?? 0;
      case "facts": return d.facts[path];
      case "geo": { const [code, field] = rest; return (d.facts.geo[code] || {})[field]; }
      case "sub": { const [code, field] = rest; const s = d.subclasses.find((x) => x.code === code); return s ? s[field] : 0; }
      default: return d[key];
    }
  }

  function chart(el, subs) {
    const data = subs.filter((s) => s.gap > 0);
    const max = Math.max(...data.map((s) => s.gap), 1);
    const rowH = 26, labelW = 230, barW = 520, pad = 40;
    const h = data.length * rowH + 8;
    const bars = data.map((s, i) => {
      const y = i * rowH + 4, w = Math.max(2, (s.gap / max) * barW);
      const fill = s.code === "E3" ? "#3b82f6" : "#94a3b8";
      const label = `${s.code} · ${s.name}`;
      return `<g><title>${esc(label)}: ${s.gap} gap items</title>
        <text x="${labelW - 8}" y="${y + 15}" text-anchor="end" fill="#475569" font-size="11">${esc(label.length > 36 ? label.slice(0, 35) + "…" : label)}</text>
        <rect x="${labelW}" y="${y + 3}" width="${w}" height="16" rx="3" fill="${fill}"></rect>
        <text x="${labelW + w + 6}" y="${y + 15}" fill="#1e293b" font-size="11" font-weight="600">${s.gap}</text></g>`;
    }).join("");
    el.innerHTML = `<svg viewBox="0 0 ${labelW + barW + pad} ${h}" width="100%" style="max-width:${labelW + barW + pad}px" xmlns="http://www.w3.org/2000/svg">${bars}</svg>`;
  }

  const td = (v, cls = "") => `<td class="py-2.5 px-3.5 ${cls}">${v}</td>`;

  function render(d) {
    document.querySelectorAll("[data-k]").forEach((el) => { el.textContent = fmt(lookup(d, el.dataset.k)); });

    const nav = d.nav_app_laws || [];
    document.getElementById("nav-law-list").textContent = nav.length
      ? nav.map((l) => `${l.id} (${l.citation})`).join("; ") : "none in the verified database";
    const eff = nav.map((l) => (l.effective_date || "").match(/\d{4}-\d{2}-\d{2}/)).filter(Boolean).map((m) => m[0]);
    document.getElementById("nav-law-effective").textContent = eff.length ? eff.sort()[0] : "date not recorded";

    chart(document.getElementById("gap-chart"), d.subclasses);

    document.getElementById("sub-tbody").innerHTML = d.subclasses.map((s) => `<tr class="hover:bg-slate-900/60${s.code === "E3" ? " bg-blue-950/30" : ""}">
      ${td(`<code class="text-slate-200">${esc(s.code)}</code>`)}${td(esc(s.name), "text-slate-300")}
      ${td(s.gap, "text-right text-amber-300 font-semibold")}${td(s.associated, "text-right text-blue-300")}
      ${td(s.tied, "text-right text-emerald-300")}${td(s.code === "None" ? "—" : fmt(s.verified_laws), "text-right text-slate-200")}</tr>`).join("");

    document.getElementById("state-tbody").innerHTML = d.states.map((s) => `<tr class="hover:bg-slate-900/60">
      ${td(esc(s.state), "text-slate-200")}${td(s.tied, "text-right text-emerald-300")}${td(s.associated, "text-right text-blue-300")}
      ${td(s.gap, "text-right text-amber-300 font-semibold")}${td(s.items, "text-right text-slate-300")}</tr>`).join("");

    document.getElementById("tied-tbody").innerHTML = d.tied_examples.map((t) => `<tr class="hover:bg-slate-900/60">
      ${td(`${t.url ? `<a class="text-blue-300 hover:text-white underline" href="${esc(t.url)}" target="_blank" rel="noopener">${esc(t.headline)}</a>` : esc(t.headline)}
        <div class="text-[10px] text-slate-500 mt-0.5">${esc(t.news_id)} · ${esc(t.date)}</div>`)}
      ${td(esc(t.state), "text-slate-300")}${td(`<code>${esc(t.code)}</code>`, "text-slate-300")}
      ${td(`${esc(t.citation)}<div class="text-[10px] text-slate-500 mt-0.5">${esc(t.law_id)}</div>`, "text-slate-200")}</tr>`).join("");

    document.getElementById("gap-load-status").textContent =
      `Computed from the current law database and News ↔ Law crosswalk: ${fmt(d.news_total)} news items, ${fmt(d.laws_total)} law records.`;
  }

  function start() {
    const d = window.GAP_ANALYSIS;
    const status = document.getElementById("gap-load-status");
    if (!d) { status.textContent = "Gap analysis data failed to load (data/gap_analysis_bundle.js)."; return; }
    try { render(d); } catch (e) { status.textContent = "Could not render the gap analysis."; throw e; }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start); else start();
})();
