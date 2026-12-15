"use strict";

(() => {
  // Exact verified mapping from legacy News crosswalk instrument_ids to current_law_database.json IDs
  const NEWS_LEGACY_TO_LAW_DB = {
    "CA-AB2015": "CA-0001",
    "CA-35701": "CA-0002",
    "CA-01": "CA-0011",
    "CA-04": "CA-0006",
    "CA-09": "CA-0023",
    "CA-CVC21101": "CA-0011",
    "LA-CF14-1741": "CA-0011",
    "CA-0045": "CA-0045",
    "DC-0010": "DC-0010",
    "CT-HB5071": "SB-0008",
    "CT-HB6709": "SB-0011",
    "MA-HD4949": "SB-0069",
    "MA-01": "SP-0939",
    "IL-01": "SP-0611",
    "NJ-01": "SP-1537",
    "WA-03": "SP-2540",
    "FED-01": "FP-0099",
    "FED-10": "FP-0301",
  };

  function normalizeTier(rawLayer, rel) {
    const s = String(rawLayer || "");
    if (rel === "Unaddressed Gap" || s.includes("Void") || s.includes("Unregulated")) {
      return { key: "void", label: "Legal Void", full: "Legal Void (Unregulated Phenomenon)" };
    }
    if (s.includes("Tier 1") || s.includes("Layer 1")) {
      return { key: "tier1", label: "Tier 1: Direct Mandates", full: "Tier 1: Direct Mandates" };
    }
    if (s.includes("Tier 3")) {
      return { key: "tier3", label: "Tier 3: Connected Frameworks", full: "Tier 3: Connected Legal Frameworks" };
    }
    // Note: in the unified Three-Tier Law DB framework, both legacy Layer 2 (route-linked bans)
    // and legacy Layer 3 (indirect road/traffic controls) belong to Tier 2: Indirect Traffic Controls.
    return { key: "tier2", label: "Tier 2: Indirect Traffic Controls", full: "Tier 2: Indirect Traffic Controls" };
  }

  function prepareNewsRow(r) {
    const nid = r.news_id || r["\ufeffnews_id"] || "";
    const rawInst = String(r.instrument_id || "").trim();
    const mappedLawId = NEWS_LEGACY_TO_LAW_DB[rawInst] || (/^(CA|DC|TN|NJ|FP|FB|SP|SB)-\d{4}$/.test(rawInst) ? rawInst : "");
    const tierInfo = normalizeTier(r.governance_layer, r.legal_relationship);
    return {
      ...r,
      corpus: "news",
      record_id: nid,
      display_id: nid,
      law_db_id: r.legal_relationship !== "Unaddressed Gap" ? mappedLawId : "",
      context_law_db_id: r.legal_relationship === "Unaddressed Gap" ? mappedLawId : "",
      secondary_law_db_ids: [],
      tier_key: tierInfo.key,
      tier_badge_label: tierInfo.label,
      jurisdiction_display: r.news_jurisdiction || r.source_and_jurisdiction || "",
      codes: r.category_code && r.category_code !== "None" ? [r.category_code] : [],
    };
  }

  function preparePolicyRow(r) {
    const pid = r.policy_id || r.record_id || "";
    const tierInfo = normalizeTier(r.governance_layer, r.legal_relationship);
    return {
      ...r,
      corpus: "policy",
      record_id: pid,
      display_id: pid,
      tier_key: tierInfo.key,
      tier_badge_label: tierInfo.label,
      jurisdiction_display: r.policy_jurisdiction || r.source_and_jurisdiction || "",
      codes: Array.isArray(r.codes) ? r.codes : (r.category_code ? [r.category_code] : []),
      secondary_law_db_ids: Array.isArray(r.secondary_law_db_ids) ? r.secondary_law_db_ids : [],
    };
  }

  const NEWS_ROWS = (window.NEWS_CROSSWALK || []).map(prepareNewsRow);
  const POLICY_ROWS = (window.POLICY_CROSSWALK || []).map(preparePolicyRow);
  const ALL_ROWS = [...POLICY_ROWS, ...NEWS_ROWS];

  const GAP_THEMES_META = [
    {
      prefix: "Theme 2:",
      shortTag: "Theme 2 · Voluntary MOUs & Platform Requests",
      title: "Voluntary Pacts vs. Enforceable Control",
      barrier: "Public agencies join Waze Connected Citizens / Waze for Cities bilateral data pacts or petition Google Maps/Waze to de-prioritize residential streets and bike boulevards, yet platforms retain unilateral control over routing cost-weights.",
      doctrine: "Municipal contract and planning powers cannot compel private software algorithm changes absent express state or federal statutory mandates.",
    },
    {
      prefix: "Theme 5:",
      shortTag: "Theme 5 · Tort Duty & CDA § 230",
      title: "Tort Liability Void & CDA § 230 Shield",
      barrier: "Algorithmic detours onto steep grades, wildfire evacuation zones, or hazardous unmaintained corridors trigger crashes and emergency-access failures while platforms invoke lack of common-law duty and 47 U.S.C. § 230.",
      doctrine: "Communications Decency Act § 230(c)(1) & absence of tort duty/privity for third-party traffic routed onto public streets.",
    },
    {
      prefix: "Theme 1:",
      shortTag: "Theme 1 · Police Alerts & Speech",
      title: "First Amendment & Police Crowdsourcing",
      barrier: "Law enforcement agencies object to crowdsourced speed-trap, DUI-checkpoint, and officer-presence pins, while courts and platforms treat observations of public-road policing as protected speech.",
      doctrine: "First Amendment protection for crowdsourced reporting of publicly visible official activity on public roadways.",
    },
    {
      prefix: "Theme 4:",
      shortTag: "Theme 4 · Local Bans & Preemption",
      title: "Municipal Spillover & State Preemption",
      barrier: "Local towns and neighborhoods confront regional cut-through spillover, but state vehicle-code uniformity rules preempt unilateral gates, non-resident street bans, or discriminatory closures.",
      doctrine: "State highway/vehicle-code preemption (e.g., CVC § 21101.6; Rumford v. Berkeley; City of Lafayette; Rosa v. Leonia).",
    },
    {
      prefix: "Theme 6:",
      shortTag: "Theme 6 · Freight GPS & FAAAA",
      title: "Commercial Freight GPS & Preemption",
      barrier: "Consumer navigation apps route heavy trucks and tour buses onto weight-restricted or low-clearance local streets because consumer apps are not legally required to ingest municipal truck-route exclusions.",
      doctrine: "FAAAA preemption (49 U.S.C. § 14501(c)), STAA reasonable access (23 CFR § 658.19), and lack of consumer-GPS truck mandates.",
    },
    {
      prefix: "Theme 3:",
      shortTag: "Theme 3 · Phantom Jams & Spoofing",
      title: "Algorithmic Spoofing & Manipulation",
      barrier: "Residents or actors inject synthetic congestion signals (e.g., multi-phone wagons or coordinated false incident pins) to trick routing engines into diverting commuter traffic elsewhere.",
      doctrine: "No federal or state traffic statute specifically governs non-destructive crowdsourced telemetry spoofing.",
    },
  ];

  const CA_GAPS_META = [
    {
      id: "ca-gap-1",
      title: "GAP 1: The AB 2015 Scope Boundary (Study Charter vs. Binding Rulemaking)",
      desc: "California AB 2015 (Ch. 207, Stats. 2026; Cal. Sts. & Hy. Code § 155.8, Law DB CA-0001) mandates a Caltrans empirical study of third-party navigation app impacts, but confers zero administrative rulemaking or penalty power to force apps to honor municipal route exclusions.",
      matchFn: r => /ab\s*2015|155\.8|study|bicycle boulevard|bike|san pablo|actc/i.test(`${r.headline} ${r.doc_title || ""} ${r.key_takeaway_and_relevance} ${r.instrument_name}`),
    },
    {
      id: "ca-gap-2",
      title: "GAP 2: CVC § 21101.6 & Judicial Preemption of Selective / Non-Resident Closures",
      desc: "Under Cal. Veh. Code § 21101.6 (CA-0024) and California Supreme Court precedent (Rumford v. City of Berkeley; City of Lafayette), cities cannot erect selective barriers or close public streets to non-resident cut-through commuters without express statutory authorization.",
      matchFn: r => r.legal_gap_theme.includes("Theme 4:") || /21101|rumford|cut-through|side street|silver lake|fremont|mission|diverter|slow street/i.test(`${r.headline} ${r.key_takeaway_and_relevance} ${r.controlling_case_law}`),
    },
    {
      id: "ca-gap-3",
      title: "GAP 3: Voluntary Municipal-Platform MOUs & Unenforceable Routing Requests",
      desc: "California cities and counties (Berkeley, Los Angeles, Fremont, Hayward, San Jose, Ventura) submit map-change requests or join Waze for Cities MOUs, yet platforms face no statutory obligation under California law to re-weight residential corridors.",
      matchFn: r => r.legal_gap_theme.includes("Theme 2:"),
    },
    {
      id: "ca-gap-4",
      title: "GAP 4: Commercial Truck & Bus Routing on Local Streets (CVC § 35701 vs. Consumer GPS)",
      desc: "While Cal. Veh. Code §§ 35701 & 35712 (CA-0002, CA-0030) authorize local truck-weight ordinances, California law does not require consumer navigation apps (Google Maps, Waze, Apple Maps) to provide commercial truck-route filtering.",
      matchFn: r => r.legal_gap_theme.includes("Theme 6:") || /truck|35701|commercial|freight/i.test(`${r.headline} ${r.key_takeaway_and_relevance}`),
    },
    {
      id: "ca-gap-5",
      title: "GAP 5: Steep-Grade, Wildfire Evacuation & First Amendment / CDA § 230 Boundaries",
      desc: "From Echo Park's 32%-grade Baxter Street and wildfire evacuation closures (Thomas Fire, Berkeley Genasys-Waze feed) to LAPD crowdsourced alert disputes, common-law duty voids, 47 U.S.C. § 230, and the First Amendment constrain state tort and speech remedies.",
      matchFn: r => r.legal_gap_theme.includes("Theme 5:") || r.legal_gap_theme.includes("Theme 1:") || /baxter|evacuation|fire|genasys|lapd|police/i.test(`${r.headline} ${r.key_takeaway_and_relevance}`),
    },
  ];

  function escapeHTML(str) {
    if (!str) return "";
    return String(str)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#039;");
  }

  const defaultFromBody = document.body.dataset.defaultCorpus || "all";
  let activeCorpus = (() => {
    const q = new URLSearchParams(window.location.search).get("corpus");
    if (q === "news" || q === "policy" || q === "all") return q;
    return defaultFromBody;
  })();

  let activeTab = "";
  let activeTheme = "";
  let activeTier = "";
  let searchQuery = "";

  function activeDataset() {
    if (activeCorpus === "policy") return POLICY_ROWS;
    if (activeCorpus === "news") return NEWS_ROWS;
    return ALL_ROWS;
  }

  function unitWords() {
    if (activeCorpus === "policy") return { sing: "Policy measure", plur: "Policy measures", short: "Measures" };
    if (activeCorpus === "news") return { sing: "News incident", plur: "News incidents", short: "News" };
    return { sing: "record", plur: "News & Policy records", short: "Records" };
  }

  function renderCiteChip(r) {
    const isPol = r.corpus === "policy";
    const idTag = isPol ? `◆ ${r.display_id}` : `● ${r.display_id}`;
    const badgeCls = isPol
      ? "bg-amber-950 text-amber-300 border-amber-800/80"
      : "bg-blue-950 text-blue-300 border-blue-800/80";
    const title = isPol ? r.headline : (r.headline || r.article_title || "Untitled");
    const subMeta = isPol
      ? `${r.jurisdiction_display}${r.date ? " • " + r.date : ""} • ${r.measure_id}`
      : `${r.source_and_jurisdiction || ""}${r.date ? " • " + r.date : ""}`;
    return `
      <div class="flex items-start gap-1.5 text-[11px] bg-slate-950/80 p-2 rounded-lg border border-slate-800/80 hover:border-blue-500/60 transition">
        <span class="px-1.5 py-0.5 rounded text-[9px] font-mono font-bold border shrink-0 ${badgeCls}">${escapeHTML(idTag)}</span>
        <div class="min-w-0 flex-1">
          <a href="${escapeHTML(r.url || "#")}" target="_blank" rel="noopener noreferrer" class="font-medium text-slate-200 hover:text-blue-300 transition line-clamp-1 underline underline-offset-2 decoration-slate-700">
            ${escapeHTML(title)}
          </a>
          <div class="text-[10px] text-slate-400 flex flex-wrap items-center gap-1.5 mt-0.5">
            <span>${escapeHTML(subMeta)}</span>
            <span>•</span>
            <button type="button" data-highlight-id="${escapeHTML(r.display_id)}" class="js-highlight-btn text-blue-400 hover:text-blue-300 hover:underline font-semibold">
              Highlight in Table &darr;
            </button>
          </div>
        </div>
      </div>
    `;
  }

  function renderGapThemesSection(rows) {
    const grid = document.getElementById("gap-themes-grid");
    if (!grid) return;
    const gapRows = rows.filter(r => r.legal_relationship === "Unaddressed Gap");
    const gapTotal = gapRows.length;
    const uw = unitWords();

    const subEl = document.getElementById("gap-section-subtitle");
    if (subEl) {
      subEl.innerHTML = `Synthesis of <strong>${gapTotal} ${escapeHTML(uw.plur)}</strong> confronting structural statutory voids or preemption barriers across federal, state, and local law.`;
    }
    const btnAllGap = document.getElementById("gap-view-all-btn");
    if (btnAllGap) {
      btnAllGap.textContent = `View All ${gapTotal} Gap ${uw.short}`;
    }

    grid.innerHTML = GAP_THEMES_META.map(tm => {
      const matched = gapRows.filter(r => String(r.legal_gap_theme || "").startsWith(tm.prefix));
      const pct = gapTotal > 0 ? ((matched.length / gapTotal) * 100).toFixed(1) : "0.0";
      // Pick up to 3 illustrative citations (preferring a mix of Policy & News in 'all' mode!)
      let picks = matched.slice(0, 3);
      if (activeCorpus === "all" && matched.length > 3) {
        const pSub = matched.filter(r => r.corpus === "policy").slice(0, 2);
        const nSub = matched.filter(r => r.corpus === "news").slice(0, 2);
        picks = [...pSub, ...nSub].slice(0, 3);
      }
      const citesHtml = picks.length
        ? picks.map(renderCiteChip).join("")
        : `<div class="text-[11px] text-slate-500 italic py-2">No ${escapeHTML(uw.plur)} classified under this gap theme in the active corpus view.</div>`;

      return `
        <div class="bg-slate-950 border border-slate-800 rounded-xl p-4 flex flex-col justify-between hover:border-amber-700/60 transition">
          <div>
            <div class="flex items-center justify-between gap-2">
              <span class="text-xs font-bold text-amber-300 uppercase tracking-wide">${escapeHTML(tm.title)}</span>
              <span class="text-xs font-mono font-bold text-slate-400 shrink-0">${matched.length} (${pct}%)</span>
            </div>
            <div class="w-full bg-slate-800 h-1.5 rounded-full mt-2 overflow-hidden">
              <div class="bg-amber-500 h-full rounded-full" style="width: ${Math.min(100, parseFloat(pct))}%"></div>
            </div>
            <p class="text-[11px] text-slate-300 mt-3 leading-relaxed">
              <strong class="text-white">Legal Barrier:</strong> ${escapeHTML(tm.barrier)}
            </p>
            <div class="mt-2 text-[10px] text-slate-400 bg-slate-900/80 p-2 rounded border border-slate-800/60">
              <strong>Key Doctrine:</strong> ${escapeHTML(tm.doctrine)}
            </div>
            <div class="mt-3 pt-2.5 border-t border-amber-900/40">
              <div class="text-[10px] font-bold text-amber-300 uppercase tracking-wider mb-1.5 flex items-center justify-between">
                <span>Key Empirical Citations</span>
                <span class="text-[9px] font-normal text-slate-400">${activeCorpus === "policy" ? "Policy measures" : activeCorpus === "news" ? "News articles" : "Policy + News"}</span>
              </div>
              <div class="space-y-1.5">${citesHtml}</div>
            </div>
          </div>
          <div class="mt-3.5 pt-2 border-t border-slate-800/80 flex items-center justify-between">
            <span class="text-[10px] text-slate-500 font-mono">${escapeHTML(tm.shortTag)}</span>
            <button type="button" data-theme-prefix="${escapeHTML(tm.prefix)}" class="js-theme-btn text-xs font-semibold text-amber-400 hover:text-amber-300 transition">
              Filter (${matched.length}) &rarr;
            </button>
          </div>
        </div>
      `;
    }).join("");
  }

  function renderCaliforniaSection(rows) {
    const caRows = rows.filter(r => String(r.is_california || "").toLowerCase() === "true");
    const uw = unitWords();
    const caSub = document.getElementById("ca-section-subtitle");
    if (caSub) {
      const caTied = caRows.filter(r => r.legal_relationship === "Directly Tied").length;
      const caAssoc = caRows.filter(r => r.legal_relationship === "Potentially Associated").length;
      const caGap = caRows.filter(r => r.legal_relationship === "Unaddressed Gap").length;
      caSub.innerHTML = `Geo-fenced legal synthesis of <strong>${caRows.length} California ${escapeHTML(uw.plur)}</strong> (${caTied} Directly Tied, ${caAssoc} Potentially Associated, ${caGap} Unaddressed Gaps) against the California Vehicle Code, Streets &amp; Highways Code § 155.8 (<a class="underline" href="law_database.html#law-CA-0001">CA-0001 · AB 2015</a>), and California appellate precedent.`;
    }
    const caBtn = document.getElementById("ca-view-all-btn");
    if (caBtn) {
      caBtn.textContent = `View All ${caRows.length} California ${uw.short}`;
    }

    const caList = document.getElementById("ca-gaps-list");
    if (!caList) return;
    const caGapPool = caRows.filter(r => r.legal_relationship === "Unaddressed Gap");

    caList.innerHTML = CA_GAPS_META.map(g => {
      let matched = caGapPool.filter(g.matchFn);
      if (!matched.length) matched = caRows.filter(g.matchFn);
      let picks = matched.slice(0, 2);
      if (activeCorpus === "all" && matched.length > 2) {
        const pOne = matched.find(r => r.corpus === "policy");
        const nOne = matched.find(r => r.corpus === "news");
        picks = [pOne, nOne].filter(Boolean);
        if (picks.length < 2) picks = matched.slice(0, 2);
      }
      return `
        <li class="bg-slate-900/80 p-2.5 rounded-lg border border-amber-900/40">
          <div class="font-semibold text-amber-300 text-[11px] mb-0.5">${escapeHTML(g.title)}</div>
          <p class="text-[11px] text-slate-400 leading-relaxed">${escapeHTML(g.desc)}</p>
          ${picks.length ? `<div class="mt-2.5 pt-2 border-t border-amber-900/40 space-y-1.5">${picks.map(renderCiteChip).join("")}</div>` : ""}
        </li>
      `;
    }).join("");
  }

  function renderLawDbChip(lawId, labelPrefix = "") {
    if (!lawId) return "";
    return `<a href="law_database.html#law-${encodeURIComponent(lawId)}" target="_blank" rel="noopener noreferrer" title="Open ${escapeHTML(lawId)} in U.S. Law Database" class="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-slate-800 hover:bg-blue-950 text-blue-300 hover:text-white border border-slate-700 hover:border-blue-500 transition">${escapeHTML(labelPrefix + lawId)} ↗</a>`;
  }

  function renderTable() {
    const tbody = document.getElementById("cross-tbody");
    if (!tbody) return;
    const rows = activeDataset();

    const filtered = rows.filter(r => {
      const isCa = String(r.is_california || "").toLowerCase() === "true";
      if (activeTab === "California") {
        if (!isCa) return false;
      } else if (activeTab && r.legal_relationship !== activeTab) {
        return false;
      }
      if (activeTier && r.tier_key !== activeTier) {
        return false;
      }
      if (activeTheme && !String(r.legal_gap_theme || "").includes(activeTheme)) {
        return false;
      }
      if (searchQuery) {
        const blob = [
          r.display_id, r.measure_id, r.doc_id, r.source_id, r.headline, r.doc_title,
          r.article_title, r.source_and_jurisdiction, r.jurisdiction_display, r.sublocal_site,
          r.instrument_id, r.law_db_id, r.context_law_db_id, ...(r.secondary_law_db_ids || []),
          r.instrument_name, r.matched_statute_or_ordinance, r.enabling_authority,
          r.controlling_case_law, r.factual_summary, r.key_takeaway_and_relevance,
          r.relevance_to_ca_ab2015, r.legal_gap_theme, ...(r.codes || []),
        ].join(" ").toLowerCase();
        if (!blob.includes(searchQuery)) return false;
      }
      return true;
    });

    const countEl = document.getElementById("cross-count");
    if (countEl) {
      const uw = unitWords();
      countEl.textContent = `Showing ${filtered.length} of ${rows.length} synthesized ${uw.plur}`;
    }

    tbody.innerHTML = "";
    if (!filtered.length) {
      const tr = document.createElement("tr");
      tr.innerHTML = `<td colspan="5" class="py-8 px-4 text-center text-slate-400">No crosswalk records match the active filters.</td>`;
      tbody.appendChild(tr);
      return;
    }

    const frag = document.createDocumentFragment();
    filtered.forEach(r => {
      const isPol = r.corpus === "policy";
      const tr = document.createElement("tr");
      tr.className = "hover:bg-slate-900/60 transition";
      tr.id = "doc-" + r.display_id;
      tr.dataset.recordId = r.display_id;
      tr.dataset.sourceId = r.source_id || "";
      if (r.measure_id) tr.dataset.measureId = r.measure_id;
      if (r.doc_id) tr.dataset.docId = "pc-" + r.doc_id;

      // 1. Relationship badge
      let relBadge = "";
      if (r.legal_relationship === "Directly Tied") {
        relBadge = `<span class="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-emerald-950 border border-emerald-700/60 text-emerald-300 inline-flex items-center gap-1.5"><span class="w-1.5 h-1.5 rounded-full bg-emerald-400"></span>Directly Tied</span>`;
      } else if (r.legal_relationship === "Potentially Associated") {
        relBadge = `<span class="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-blue-950 border border-blue-700/60 text-blue-300 inline-flex items-center gap-1.5"><span class="w-1.5 h-1.5 rounded-full bg-blue-400"></span>Associated</span>`;
      } else {
        relBadge = `<span class="px-2.5 py-1 rounded-full text-[11px] font-semibold bg-amber-950 border border-amber-700/60 text-amber-300 inline-flex items-center gap-1.5"><span class="w-1.5 h-1.5 rounded-full bg-amber-400"></span>Unaddressed Gap</span>`;
      }

      // 2. Unified Three-Tier badge
      let tierBadge = "";
      if (r.tier_key === "tier1") {
        tierBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-mono bg-purple-900/50 text-purple-300 border border-purple-700/60">Tier 1: Direct Mandate</span>`;
      } else if (r.tier_key === "tier2") {
        tierBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-mono bg-blue-900/50 text-blue-300 border border-blue-700/60">Tier 2: Indirect Traffic Control</span>`;
      } else if (r.tier_key === "tier3") {
        tierBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-mono bg-emerald-900/50 text-emerald-300 border border-emerald-700/60">Tier 3: Connected Framework</span>`;
      } else {
        tierBadge = `<span class="px-2 py-0.5 rounded text-[10px] font-mono bg-amber-900/50 text-amber-300 border border-amber-700/60">Legal Void</span>`;
      }

      // 3. Primary instrument / Law DB badge
      let primaryInstBadge = "";
      if (r.law_db_id) {
        primaryInstBadge = renderLawDbChip(r.law_db_id);
      } else if (r.instrument_id === "MOU-WAZE-CC") {
        primaryInstBadge = `<span class="px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-amber-950 text-amber-300 border border-amber-800/80">MOU-WAZE-CC (VOLUNTARY)</span>`;
      } else if (r.legal_relationship === "Unaddressed Gap" || !r.instrument_id || r.instrument_id.includes("None")) {
        primaryInstBadge = `<span class="px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-amber-950 text-amber-300 border border-amber-800/80">NO STATUTE (VOID)</span>`;
      } else {
        primaryInstBadge = `<span class="px-1.5 py-0.5 rounded text-[9px] font-mono font-bold bg-slate-800 text-slate-300 border border-slate-700">${escapeHTML(r.instrument_id)}</span>`;
      }

      const contextChips = [];
      if (r.context_law_db_id && r.context_law_db_id !== r.law_db_id) {
        contextChips.push(renderLawDbChip(r.context_law_db_id, r.legal_relationship === "Unaddressed Gap" ? "Baseline: " : "Also: "));
      }
      (r.secondary_law_db_ids || []).forEach(sid => {
        if (sid && sid !== r.law_db_id && sid !== r.context_law_db_id) {
          contextChips.push(renderLawDbChip(sid));
        }
      });

      const isCaRow = String(r.is_california || "").toLowerCase() === "true";
      const caTag = isCaRow ? `<span class="px-1.5 py-0.5 rounded text-[9px] font-bold bg-cyan-950 text-cyan-300 border border-cyan-800/80">CA JURISDICTION</span>` : "";

      const corpusPill = isPol
        ? `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-amber-950 text-amber-300 border border-amber-700/70">◆ Policy · ${escapeHTML(r.display_id)}</span>`
        : `<span class="px-1.5 py-0.5 rounded text-[10px] font-mono font-bold bg-sky-950 text-sky-300 border border-sky-700/70">● News · ${escapeHTML(r.display_id)}</span>`;

      const dbBacklink = isPol
        ? `<a href="policy_measure_review.html#${encodeURIComponent(r.measure_id)}" class="text-[11px] font-mono text-amber-300 hover:underline">${escapeHTML(r.measure_id)} →</a>`
        : `<a href="news_database.html#doc-${encodeURIComponent(String(r.source_id || "").replace(/[^A-Za-z0-9]+/g, "-"))}" class="text-[11px] font-mono text-sky-300 hover:underline">News DB →</a>`;

      const sublocalHtml = (isPol && r.sublocal_site)
        ? `<div class="text-[11px] text-amber-200/90 mt-0.5">Site: ${escapeHTML(r.sublocal_site)}</div>`
        : "";
      const docSourceHtml = (isPol && r.doc_title)
        ? `<div class="text-[11px] text-slate-400 mt-1">Source Doc: <span class="text-slate-300">${escapeHTML(r.doc_title)}</span> (PC ${escapeHTML(r.doc_id)})</div>`
        : "";
      const statusChip = (isPol && r.lifecycle_status)
        ? `<span class="px-1.5 py-0.5 rounded text-[10px] uppercase font-semibold bg-slate-800 text-slate-200 border border-slate-700">${escapeHTML(r.lifecycle_status.replaceAll("_", " "))}</span>`
        : "";

      const codeChips = (r.codes && r.codes.length)
        ? r.codes.map(c => isPol
            ? `<a href="policy_measure_review.html?code=${encodeURIComponent(c)}" class="px-1.5 py-0.5 rounded font-mono text-[10px] font-bold bg-slate-800 text-blue-300 border border-slate-700 hover:border-blue-500">${escapeHTML(c)}</a>`
            : `<span class="px-1.5 py-0.5 rounded font-mono text-[10px] font-bold bg-slate-800 text-slate-300 border border-slate-700">${escapeHTML(c)}</span>`
          ).join(" ")
        : `<span class="text-[10px] text-slate-500 font-mono">—</span>`;

      const vs = r.verification_status || "";
      const verBadge = vs.includes("Verified")
        ? `<span class="text-[10px] text-emerald-400 flex items-center gap-1 whitespace-normal"><span class="w-1.5 h-1.5 rounded-full bg-emerald-400 shrink-0"></span><span>${escapeHTML(vs)}</span></span>`
        : `<span class="text-[10px] text-slate-400 flex items-center gap-1 whitespace-normal"><span class="w-1.5 h-1.5 rounded-full bg-slate-500 shrink-0"></span><span>${escapeHTML(vs)}</span></span>`;

      tr.innerHTML = `
        <td class="py-3 px-3.5 align-top">
          <div class="flex flex-wrap items-center gap-1.5 mb-1">
            ${corpusPill}
            ${statusChip}
            ${dbBacklink}
          </div>
          <div class="font-semibold text-slate-100 text-xs leading-snug">
            <a href="${escapeHTML(r.url || "#")}" target="_blank" rel="noopener noreferrer" class="hover:text-blue-300 transition underline underline-offset-2 decoration-slate-700">
              ${escapeHTML(r.headline || r.article_title || "Untitled Record")}
            </a>
          </div>
          ${sublocalHtml}
          ${docSourceHtml}
          <div class="text-[11px] text-slate-400 mt-1 flex flex-wrap items-center gap-1.5">
            <span class="font-medium text-slate-300">${escapeHTML(r.source_and_jurisdiction || r.jurisdiction_display)}</span>
            ${r.date ? `<span>·</span><span>${escapeHTML(r.date)}</span>` : ""}
          </div>
        </td>
        <td class="py-3 px-3.5 align-top whitespace-nowrap">
          <div class="space-y-1.5">
            ${relBadge}
            <div>${caTag}</div>
          </div>
        </td>
        <td class="py-3 px-3.5 align-top">
          <div class="space-y-1.5">
            <div class="flex items-center gap-1.5 flex-wrap">
              ${primaryInstBadge}
              ${tierBadge}
            </div>
            <div class="font-medium text-slate-200 text-[11px] leading-tight">
              ${escapeHTML(r.instrument_name || r.matched_statute_or_ordinance || "Unaddressed Legal Gap")}
            </div>
            ${r.matched_statute_or_ordinance && r.matched_statute_or_ordinance !== r.instrument_name ? `<div class="text-[10px] text-slate-400"><strong>Citation:</strong> ${escapeHTML(r.matched_statute_or_ordinance)}</div>` : ""}
            ${r.enabling_authority ? `<div class="text-[10px] text-slate-400"><strong>Enabling:</strong> ${escapeHTML(r.enabling_authority)}</div>` : ""}
            ${contextChips.length ? `<div class="flex flex-wrap items-center gap-1 pt-0.5"><span class="text-[10px] text-slate-400">Law DB:</span>${contextChips.join("")}</div>` : ""}
            ${r.controlling_case_law && r.controlling_case_law !== "N/A" ? `<div class="text-[10px] text-slate-500 font-mono"><strong>Case:</strong> ${escapeHTML(r.controlling_case_law)}</div>` : ""}
          </div>
        </td>
        <td class="py-3 px-3.5 align-top">
          <div class="space-y-2">
            <div class="text-[11px] text-slate-300 leading-relaxed bg-slate-900/60 p-2.5 rounded-lg border border-slate-800/80">
              <span class="text-[9px] font-bold uppercase tracking-wider text-slate-400 block mb-1">${isPol ? "Documented Policy Measure:" : "Empirical News Incident:"}</span>
              ${escapeHTML(r.factual_summary || r.headline || "")}
            </div>
            <div class="text-[11px] text-slate-300 leading-relaxed bg-slate-950 p-2.5 rounded-lg border border-slate-800">
              <span class="text-[9px] font-bold uppercase tracking-wider ${r.legal_relationship === "Unaddressed Gap" ? "text-amber-400" : "text-blue-400"} block mb-1">
                ${r.legal_relationship === "Unaddressed Gap" ? "Legal Void & Statutory Barrier:" : "Geo-Fenced Legal Synthesis:"}
              </span>
              ${escapeHTML(r.key_takeaway_and_relevance || r.legal_feasibility_assessment || "")}
              ${r.relevance_to_ca_ab2015 ? `<div class="mt-1.5 pt-1.5 border-t border-slate-800/80 text-[10px] text-slate-400"><strong>AB 2015 Relevance:</strong> ${escapeHTML(r.relevance_to_ca_ab2015)}</div>` : ""}
            </div>
            ${r.legal_gap_theme && !r.legal_gap_theme.startsWith("N/A") ? `
              <div class="text-[10px] text-amber-300/90 bg-amber-950/30 px-2 py-1 rounded border border-amber-900/40">
                <strong>Gap Theme:</strong> ${escapeHTML(r.legal_gap_theme)}
              </div>
            ` : ""}
          </div>
        </td>
        <td class="py-3 px-3.5 align-top max-w-[175px]">
          <div class="space-y-1.5">
            ${verBadge}
            <div class="flex flex-wrap items-center gap-1 pt-0.5">
              ${codeChips}
            </div>
          </div>
        </td>
      `;
      frag.appendChild(tr);
    });
    tbody.appendChild(frag);
  }

  function refreshHeaderAndKpis() {
    const rows = activeDataset();
    const total = rows.length;
    const tied = rows.filter(r => r.legal_relationship === "Directly Tied").length;
    const assoc = rows.filter(r => r.legal_relationship === "Potentially Associated").length;
    const gaps = rows.filter(r => r.legal_relationship === "Unaddressed Gap").length;
    const ca = rows.filter(r => String(r.is_california || "").toLowerCase() === "true").length;
    const distinctLawIds = new Set();
    rows.forEach(r => {
      if (r.law_db_id) distinctLawIds.add(r.law_db_id);
      if (r.context_law_db_id) distinctLawIds.add(r.context_law_db_id);
      (r.secondary_law_db_ids || []).forEach(s => { if (s) distinctLawIds.add(s); });
    });

    // Switcher buttons
    const lblAll = document.getElementById("cw-lbl-all");
    const lblNews = document.getElementById("cw-lbl-news");
    const lblPol = document.getElementById("cw-lbl-policy");
    if (lblAll) lblAll.textContent = `All Measures & News (${ALL_ROWS.length})`;
    if (lblNews) lblNews.textContent = `News ↔ Law (${NEWS_ROWS.length})`;
    if (lblPol) lblPol.textContent = `Policy ↔ Law (${POLICY_ROWS.length})`;

    ["all", "news", "policy"].forEach(m => {
      const btn = document.getElementById("cw-btn-" + m);
      if (!btn) return;
      btn.className = m === activeCorpus
        ? "px-3 py-1.5 rounded-lg font-semibold bg-blue-600 text-white shadow-sm transition flex items-center gap-1.5"
        : "px-3 py-1.5 rounded-lg font-semibold text-slate-300 hover:text-white hover:bg-slate-800 transition flex items-center gap-1.5";
    });

    const pageTitleEl = document.getElementById("cw-page-heading");
    const pageDescEl = document.getElementById("cw-page-subtitle");
    const kpiTotalTitle = document.getElementById("kpi-total-title");
    const csvBar = document.getElementById("cw-download-links");

    if (activeCorpus === "policy") {
      if (pageTitleEl) pageTitleEl.textContent = "Policy ↔ Law Crosswalk";
      if (pageDescEl) {
        pageDescEl.innerHTML = `Geo-fenced instance-level crosswalk connecting <strong>${total} dual-audited Policy measure instances</strong> to the <strong>3,832-record U.S. Law Database</strong> (Three-Tier framework) and appellate precedent: <strong>${tied} Directly Tied</strong>, <strong>${assoc} Potentially Associated</strong>, and <strong>${gaps} Unaddressed Legal Gaps</strong>.`;
      }
      if (kpiTotalTitle) kpiTotalTitle.textContent = "Active Policy Measures";
      if (csvBar) csvBar.innerHTML = `<a class="text-blue-300 underline font-medium" href="data/policy_to_law_crosswalk.csv">Download Policy ↔ Law CSV (260)</a> · <a class="text-blue-300 underline" href="data/policy_to_law_crosswalk.json">JSON</a> · <a class="text-blue-300 underline" href="policy_measure_review.html">Policy Measure DB</a>`;
    } else if (activeCorpus === "news") {
      if (pageTitleEl) pageTitleEl.textContent = "News ↔ Law Crosswalk";
      if (pageDescEl) {
        pageDescEl.innerHTML = `Synthesized crosswalk connecting <strong>${total} verified empirical News incidents</strong> to governing statutory mechanisms and appellate precedents: <strong>${tied} Directly Tied</strong>, <strong>${assoc} Potentially Associated</strong>, and <strong>${gaps} Unaddressed Legal Gaps</strong>.`;
      }
      if (kpiTotalTitle) kpiTotalTitle.textContent = "Verified News Incidents";
      if (csvBar) csvBar.innerHTML = `<a class="text-blue-300 underline font-medium" href="data/news_to_law_crosswalk.csv">Download News ↔ Law CSV (298)</a> · <a class="text-blue-300 underline" href="news_database.html">News Database</a>`;
    } else {
      if (pageTitleEl) pageTitleEl.textContent = "Measure ↔ Law Crosswalk";
      if (pageDescEl) {
        pageDescEl.innerHTML = `Geo-fenced legal crosswalk across <strong>${POLICY_ROWS.length} dual-audited Policy measure instances (◆)</strong> and <strong>${NEWS_ROWS.length} verified News records (●)</strong> (${total} total records): <strong>${tied} Directly Tied</strong>, <strong>${assoc} Potentially Associated</strong>, and <strong>${gaps} Unaddressed Legal Gaps</strong> under the Three-Tier legal architecture.`;
      }
      if (kpiTotalTitle) kpiTotalTitle.textContent = "Combined Records";
      if (csvBar) csvBar.innerHTML = `<a class="text-blue-300 underline font-medium" href="data/policy_to_law_crosswalk.csv">Policy ↔ Law CSV (260)</a> · <a class="text-blue-300 underline font-medium" href="data/news_to_law_crosswalk.csv">News ↔ Law CSV (298)</a>`;
    }

    const setTxt = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = String(v); };
    setTxt("kpi-total-val", total);
    setTxt("kpi-tied-val", tied);
    setTxt("kpi-assoc-val", assoc);
    setTxt("kpi-gap-val", gaps);
    setTxt("kpi-ca-val", ca);
    setTxt("kpi-lawdb-val", distinctLawIds.size);

    const uw = unitWords();
    setTxt("tab-all", `All ${uw.short} (${total})`);
    const tabTied = document.getElementById("tab-tied-lbl");
    const tabAssoc = document.getElementById("tab-assoc-lbl");
    const tabGap = document.getElementById("tab-gap-lbl");
    const tabCa = document.getElementById("tab-ca-lbl");
    if (tabTied) tabTied.textContent = `Directly Tied (${tied})`;
    if (tabAssoc) tabAssoc.textContent = `Potentially Associated (${assoc})`;
    if (tabGap) tabGap.textContent = `Unaddressed Gaps (${gaps})`;
    if (tabCa) tabCa.textContent = `California Focus (${ca})`;

    renderGapThemesSection(rows);
    renderCaliforniaSection(rows);
  }

  function updateRelTabStyles() {
    document.querySelectorAll(".rel-tab").forEach(btn => {
      const t = btn.dataset.relTab || "";
      btn.className = t === activeTab
        ? "rel-tab px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-blue-600 text-white shadow-sm transition flex items-center gap-1.5"
        : "rel-tab px-3.5 py-1.5 rounded-lg text-xs font-semibold bg-slate-950 border border-slate-800 text-slate-300 hover:text-white transition flex items-center gap-1.5";
    });
  }

  function switchFilterTab(tabName, shouldScroll = false) {
    activeTab = tabName;
    updateRelTabStyles();
    renderTable();
    if (shouldScroll) {
      const target = document.getElementById("table-filter-section");
      if (target) target.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  function filterByTheme(themePrefix) {
    activeTheme = themePrefix;
    const bar = document.getElementById("theme-filter-bar");
    const label = document.getElementById("theme-filter-label");
    if (bar && label) {
      bar.classList.remove("hidden");
      bar.classList.add("flex");
      label.textContent = `Active Gap Theme Filter: "${themePrefix}"`;
    }
    switchFilterTab("Unaddressed Gap", true);
  }

  function clearThemeFilter() {
    activeTheme = "";
    const bar = document.getElementById("theme-filter-bar");
    if (bar) {
      bar.classList.add("hidden");
      bar.classList.remove("flex");
    }
    renderTable();
  }

  function setCorpusMode(mode, updateUrl = true) {
    activeCorpus = mode;
    if (updateUrl) {
      const u = new URL(window.location.href);
      u.searchParams.set("corpus", mode);
      history.replaceState(null, "", u.pathname + u.search + u.hash);
    }
    refreshHeaderAndKpis();
    updateRelTabStyles();
    renderTable();
  }

  function highlightRecord(queryOrId) {
    const clean = String(queryOrId || "").replace(/^#?doc-/, "").trim();
    if (!clean) return;

    // Ensure activeCorpus includes the target record
    const inPol = POLICY_ROWS.find(
      r => r.display_id === clean || r.measure_id === clean || ("pc-" + r.doc_id) === clean
    );
    const inNews = NEWS_ROWS.find(
      r => r.display_id === clean || r.source_id === clean ||
           String(r.source_id || "").replace(/[^A-Za-z0-9]+/g, "-") === clean.replace(/[^A-Za-z0-9]+/g, "-")
    );

    if (inPol && activeCorpus === "news") {
      setCorpusMode("policy", false);
    } else if (inNews && activeCorpus === "policy") {
      setCorpusMode("news", false);
    }

    const targetRow = inPol || inNews;
    activeTab = "";
    activeTier = "";
    const tierSel = document.getElementById("tier-filter");
    if (tierSel) tierSel.value = "";
    clearThemeFilter();
    updateRelTabStyles();

    const targetDisplayId = targetRow ? targetRow.display_id : clean;
    searchQuery = targetDisplayId.toLowerCase();
    const searchBox = document.getElementById("cross-search");
    if (searchBox) searchBox.value = targetDisplayId;
    renderTable();

    requestAnimationFrame(() => {
      document.querySelectorAll("#cross-tbody tr.marked").forEach(el => el.classList.remove("marked"));
      const rowEl = document.getElementById("doc-" + targetDisplayId);
      if (rowEl) {
        rowEl.classList.add("marked");
        rowEl.scrollIntoView({ behavior: "smooth", block: "center" });
      }
    });
  }

  // Expose handlers for inline buttons
  window.setCrosswalkCorpus = setCorpusMode;
  window.switchFilterTab = switchFilterTab;
  window.filterByTheme = filterByTheme;
  window.clearThemeFilter = clearThemeFilter;
  window.highlightRecord = highlightRecord;

  // Delegated click listener for dynamically rendered citation & theme buttons
  document.addEventListener("click", (e) => {
    const hBtn = e.target.closest(".js-highlight-btn");
    if (hBtn) {
      highlightRecord(hBtn.dataset.highlightId);
      return;
    }
    const tBtn = e.target.closest(".js-theme-btn");
    if (tBtn) {
      filterByTheme(tBtn.dataset.themePrefix);
    }
  });

  const searchInput = document.getElementById("cross-search");
  if (searchInput) {
    searchInput.addEventListener("input", (e) => {
      searchQuery = (e.target.value || "").trim().toLowerCase();
      renderTable();
    });
  }

  const tierSelect = document.getElementById("tier-filter");
  if (tierSelect) {
    tierSelect.addEventListener("change", () => {
      activeTier = tierSelect.value;
      renderTable();
    });
  }

  const resetBtn = document.getElementById("cross-reset-btn");
  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      activeTab = "";
      activeTier = "";
      activeTheme = "";
      searchQuery = "";
      if (searchInput) searchInput.value = "";
      if (tierSelect) tierSelect.value = "";
      clearThemeFilter();
      updateRelTabStyles();
      renderTable();
    });
  }

  window.addEventListener("hashchange", () => {
    if (window.location.hash) highlightRecord(decodeURIComponent(window.location.hash.slice(1)));
  });

  refreshHeaderAndKpis();
  updateRelTabStyles();
  renderTable();
  if (window.location.hash) {
    highlightRecord(decodeURIComponent(window.location.hash.slice(1)));
  }
})();
