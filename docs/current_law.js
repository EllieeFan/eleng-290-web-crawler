/* Current-law publication views share one explicit, fail-closed collection. */
(() => {
  'use strict';
  const pageSize = 20;
  const el = id => document.getElementById(id);
  const node = (tag, text = '', className = '') => {
    const n = document.createElement(tag);
    if (text !== null) n.textContent = text;
    if (className) n.className = className;
    return n;
  };
  const number = n => n.toLocaleString('en-US');
  const link = (text, href) => {
    const n = node('a', text); n.href = href;
    if (/^https?:/.test(href)) { n.target = '_blank'; n.rel = 'noopener noreferrer'; }
    return n;
  };
  async function load(path) {
    if (path.includes('current_law_database.json')) {
      const emb = document.getElementById('current-law-data');
      if (emb && emb.textContent.trim()) {
        try { return JSON.parse(emb.textContent); } catch (e) {}
      }
    }
    if (path.includes('current_news_law_crosswalk.json')) {
      const emb = document.getElementById('current-crosswalk-data');
      if (emb && emb.textContent.trim()) {
        try { return JSON.parse(emb.textContent); } catch (e) {}
      }
    }
    const response = await fetch(path + '?v=current-law-20261129-3832', { cache: 'no-cache' });
    if (!response.ok) throw new Error('The checked collection could not be loaded.');
    return response.json();
  }
  function checkCollection(data) {
    if (!Array.isArray(data.records) || data.records.length !== data.counts.total) throw new Error('Collection count mismatch.');
    const ids = new Set();
    for (const r of data.records) {
      if (ids.has(r.id) || ![1, 2, 3].includes(r.tier)) throw new Error('An unapproved or inconsistent legal entry was rejected.');
      ids.add(r.id);
    }
    for (const tier of [1, 2, 3]) if (data.records.filter(r => r.tier === tier).length !== data.counts.by_tier[tier]) throw new Error('Tier count mismatch.');
  }
  function silentReset(form) { form.dataset.silentReset = '1'; form.reset(); delete form.dataset.silentReset; }
  function detail(dl, label, text) {
    const group = node('div'); group.append(node('dt', label), node('dd', text)); dl.append(group);
  }
  function record(r) {
    const item = node('details', null, `law-record tier-${r.tier}`); item.id = 'law-' + r.id;
    const summary = node('summary');
    summary.append(
      node('span', `${r.tier_label || ('Tier ' + r.tier)} · ${r.jurisdiction} · ${r.category_code}`, 'record-meta'),
      node('strong', r.title),
      node('span', r.citation, 'record-citation')
    );
    item.append(summary, node('p', r.summary));
    const dl = node('dl', null, 'record-details');
    detail(dl, 'Legal instrument', `${r.instrument_type} · ${r.id}`);
    detail(dl, 'Primary codebook subclass', `${r.category_code} · ${r.category_name}`);
    detail(dl, 'Scope of application', r.scope);
    detail(dl, 'Tier classification', r.tier_label || `Tier ${r.tier}`);
    detail(dl, 'Classification rationale', r.classification_rationale);
    if (r.operative_evidence) detail(dl, 'Operative supporting passage', r.operative_evidence);
    detail(dl, 'Current status', `${r.current_status}. Checked ${r.status_checked_on}.`);
    detail(dl, 'Source currency', r.source_currency);
    detail(dl, 'Commencement', r.effective_date);
    detail(dl, 'Amendment/version information', r.latest_amendment);
    detail(dl, 'Liability and penalties', r.penalties_and_liability);
    detail(dl, 'Exceptions and qualifications', r.exceptions);
    if (r.notes) detail(dl, 'Notes', r.notes);
    item.append(dl, link('Read the official operative source ↗', r.official_url));
    return item;
  }
  function countTable(body, groups, records, describe) {
    body.replaceChildren();
    for (const group of groups) {
      const subset = records.filter(r => describe.key(r) === group);
      const row = node('tr'); row.append(node('td', describe.label(group)));
      for (const tier of [1, 2, 3]) row.append(node('td', number(subset.filter(r => r.tier === tier).length)));
      row.append(node('td', number(subset.length))); body.append(row);
    }
    const total = node('tr'); total.append(node('th', 'Total'));
    for (const tier of [1, 2, 3]) total.append(node('td', number(records.filter(r => r.tier === tier).length)));
    total.append(node('td', number(records.length))); body.append(total);
  }
  const VERIFIED = new Set(['verified_official', 'verified_amended', 'verified_mirror']);
  const STATUS_LABEL = {verified_official: 'official text', verified_amended: 'amended since crawl', verified_mirror: 'mirror', text_differs: 'text differs', fetch_failed: 'not retrieved', unverified: 'unverified'};
  function counted(rows, key) {
    const c = new Map();
    for (const r of rows) c.set(r[key], (c.get(r[key]) || 0) + 1);
    return [...c.entries()].sort((a, b) => b[1] - a[1] || String(a[0]).localeCompare(String(b[0])));
  }
  function statRow(dl, label, value) {
    const row = node('div'); row.append(node('dt', label), node('dd', value)); dl.append(row);
  }
  function tierOverview(data) {
    for (const card of document.querySelectorAll('[data-tier-overview]')) {
      const tier = Number(card.dataset.tierOverview);
      const rows = data.records.filter(r => r.tier === tier);
      const box = card.querySelector('.tier-overview-stats');
      const dl = node('dl', null, 'tier-overview-list');
      const federal = rows.filter(r => r.jurisdiction === 'Federal').length;
      statRow(dl, 'Records', number(rows.length));
      statRow(dl, 'Federal / state & D.C.', `${number(federal)} / ${number(rows.length - federal)}`);
      statRow(dl, 'Jurisdictions', number(new Set(rows.map(r => r.jurisdiction)).size));
      statRow(dl, 'Verification', counted(rows, 'verification_status').map(([k, v]) => `${number(v)} ${STATUS_LABEL[k] || k}`).join(' · '));
      const cats = counted(rows, 'category_code');
      statRow(dl, tier === 3 ? 'General (GEN) / connected (NONE)' : 'Top subclasses',
        tier === 3 ? cats.map(([k, v]) => `${k} ${number(v)}`).join(' · ')
                   : cats.slice(0, 5).map(([k, v]) => `${k} ${data.codebook[k]} (${number(v)})`).join(' · '));
      statRow(dl, 'Top jurisdictions', counted(rows, 'jurisdiction').slice(0, 5).map(([k, v]) => `${k} (${number(v)})`).join(' · '));
      box.append(dl);
      // Representative records: verified official text, one per leading subclass, lowest ID first.
      const picks = [];
      for (const [code] of cats) {
        const r = rows.filter(x => x.category_code === code && x.verification_status === 'verified_official')
                      .sort((a, b) => a.id.localeCompare(b.id, 'en', {numeric: true}))
                      .find(x => !picks.includes(x));
        if (r) picks.push(r);
        if (picks.length === 3) break;
      }
      for (const r of rows.filter(x => VERIFIED.has(x.verification_status)).sort((a, b) => a.id.localeCompare(b.id, 'en', {numeric: true}))) {
        if (picks.length >= Math.min(3, rows.length)) break;
        if (!picks.includes(r)) picks.push(r);
      }
      box.append(node('p', 'Representative records', 'tier-overview-label'));
      const ul = node('ul', null, 'tier-overview-examples');
      for (const r of picks) {
        const li = node('li', null);
        li.append(node('span', r.citation, 'tier-overview-cite'), node('span', ` — ${r.title}`));
        ul.append(li);
      }
      box.append(ul);
    }
  }
  function lawPage(data) {
    const records = data.records; let currentPage = 0;
    el('law-total').textContent = number(records.length);
    document.querySelectorAll('[data-law-total]').forEach(n => { n.textContent = number(records.length); });
    const tierNames = {1: 'Tier 1: Direct Mandates', 2: 'Tier 2: Indirect Traffic Controls', 3: 'Tier 3: Connected Legal Frameworks'};
    document.querySelectorAll('[data-tier-option]').forEach(o => {
      const t = o.dataset.tierOption;
      o.textContent = t === 'all' ? `All three tiers (${number(records.length)})` : `${tierNames[t]} (${number(data.counts.by_tier[t])})`;
    });
    el('law-jurisdictions').textContent = number(Object.keys(data.counts.by_jurisdiction).length);
    el('law-categories').textContent = '6';
    tierOverview(data);
    el('collection-description').textContent = `${number(records.length)} codified legal instruments systematically screened across federal statutes, federal regulations, all 50 states, and the District of Columbia organized under the three-tier governance framework.`;
    el('screening-summary').textContent = `This codified collection covers federal statutes, federal agency rules, all 50 states, and the District of Columbia, totaling ${number(records.length)} codified records organized under the three-tier governance framework and six-category codebook.`;
    for (const tier of [1, 2, 3]) el('tier-count-' + tier).textContent = number(data.counts.by_tier[tier]);
    const jurisdictions = Object.keys(data.counts.by_jurisdiction).sort();
    for (const value of jurisdictions) { const o = node('option', value); o.value = value; el('current-law-jurisdiction').append(o); }
    for (const code of Object.keys(data.codebook).sort()) { const o = node('option', `${code} · ${data.codebook[code]}`); o.value = code; el('current-law-category').append(o); }
    for (const type of Object.keys(data.counts.by_instrument_type).sort()) { const o = node('option', type); o.value = type; el('current-law-type').append(o); }
    countTable(el('jurisdiction-counts'), jurisdictions, records, {key: r => r.jurisdiction, label: g => g});
    countTable(el('category-counts'), Object.keys(data.codebook).sort(), records, {key: r => r.category_code, label: g => `${g} · ${data.codebook[g]}`});
    for (const [type, count] of Object.entries(data.counts.by_instrument_type)) el('instrument-counts').append(node('p', `${type}: ${number(count)}`));
    function filtered() {
      const query = el('current-law-search').value.trim().toLowerCase();
      const tierFilter = el('current-law-tier').value;
      return records.filter(r => {
        if (tierFilter && String(r.tier) !== tierFilter) return false;
        if (el('current-law-jurisdiction').value && r.jurisdiction !== el('current-law-jurisdiction').value) return false;
        if (el('current-law-category').value && r.category_code !== el('current-law-category').value) return false;
        if (el('current-law-type').value && r.instrument_type !== el('current-law-type').value) return false;
        if (query && ![r.id, r.title, r.citation, r.summary, r.scope, r.classification_rationale, r.category_name, r.tier_label].join(' ').toLowerCase().includes(query)) return false;
        return true;
      });
    }
    function render() {
      const rows = filtered(); const pages = Math.max(1, Math.ceil(rows.length / pageSize)); currentPage = Math.min(currentPage, pages - 1);
      el('current-law-results-count').textContent = `${number(rows.length)} of ${number(records.length)} codified legal records`;
      el('current-law-records').replaceChildren(...rows.slice(currentPage * pageSize, (currentPage + 1) * pageSize).map(record));
      if (!rows.length) el('current-law-records').append(node('p', 'No checked instruments match these filters.'));
      el('law-page').textContent = `Page ${currentPage + 1} of ${pages}`;
      el('law-previous').disabled = currentPage === 0; el('law-next').disabled = currentPage + 1 >= pages;
    }
    function activate(id) {
      for (const section of document.querySelectorAll('.research-pane')) section.hidden = section.id !== id;
      for (const a of document.querySelectorAll('[data-section]')) { if (a.dataset.section === id) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current'); }
    }
    function hash() {
      const value = decodeURIComponent(location.hash.slice(1)) || 'summary';
      if (value.startsWith('law-')) {
        const r = records.find(r => 'law-' + r.id === value);
        if (r) { silentReset(el('current-law-filters')); el('current-law-search').value = r.id; currentPage = 0; render(); activate('database'); const item = el(value); item.open = true; item.scrollIntoView({block: 'start'}); return; }
      }
      activate(['summary', 'empirical', 'database'].includes(value) ? value : 'summary');
    }
    el('current-law-filters').addEventListener('input', () => { currentPage = 0; render(); });
    el('current-law-filters').addEventListener('change', () => { currentPage = 0; render(); });
    el('current-law-filters').addEventListener('submit', e => e.preventDefault());
    el('current-law-filters').addEventListener('reset', () => { if (el('current-law-filters').dataset.silentReset) return; queueMicrotask(() => { currentPage = 0; render(); }); });
    el('law-previous').onclick = () => { currentPage--; render(); };
    el('law-next').onclick = () => { currentPage++; render(); };
    for (const a of document.querySelectorAll('[data-tier-link]')) a.addEventListener('click', () => { silentReset(el('current-law-filters')); el('current-law-tier').value = a.dataset.tierLink; currentPage = 0; render(); activate('database'); });
    window.addEventListener('hashchange', hash); render(); hash();
    el('law-load-status').textContent = `Current collection loaded · ${number(records.length)} entries · reviewed ${data.as_of}`;
  }
  function crosswalkPage(laws, data) {
    const eligible = new Set(laws.records.map(r => r.id));
    const links = data.verified_links.filter(r => eligible.has(r.instrument_id) && r.verification_status === 'Verified article-to-current-provision relationship');
    if (links.length !== data.verified_links.length) throw new Error('An unapproved crosswalk relationship was rejected.');
    el('crosswalk-law-total').textContent = number(laws.records.length);
    el('crosswalk-link-total').textContent = number(links.length);
    el('crosswalk-news-total').textContent = number(data.news.length);
    el('crosswalk-status').textContent = data.status;
    el('crosswalk-load-status').textContent = 'Current-law references reconciled with the checked collection.';
    for (const r of links) el('verified-crosswalk-links').append(link(r.instrument_id, 'law_database.html#law-' + encodeURIComponent(r.instrument_id)));
    let currentPage = 0;
    function newsRecord(r) {
      const d = node('details', null, 'news-reference'); d.id = 'doc-' + r.source_id;
      const s = node('summary'); s.append(node('span', `${r.date || 'Date not established'} · ${r.jurisdiction}`, 'record-meta'), node('strong', r.headline));
      d.append(s, node('p', r.factual_summary || 'No archived factual summary is available.'), node('p', 'Current-law relationship: not independently established in this review.', 'method-note'), link('Open the news source ↗', r.url)); return d;
    }
    function filtered() {
      const query = el('crosswalk-search').value.trim().toLowerCase();
      return data.news.filter(r => !query || [r.news_id, r.source_id, r.headline, r.jurisdiction, r.factual_summary].join(' ').toLowerCase().includes(query));
    }
    function render() {
      const rows = filtered(); const pages = Math.max(1, Math.ceil(rows.length / pageSize)); currentPage = Math.min(currentPage, pages - 1);
      el('crosswalk-results-count').textContent = `${number(rows.length)} of ${number(data.news.length)} reference news records`;
      el('crosswalk-news-records').replaceChildren(...rows.slice(currentPage * pageSize, (currentPage + 1) * pageSize).map(newsRecord));
      el('crosswalk-page').textContent = `Page ${currentPage + 1} of ${pages}`; el('crosswalk-previous').disabled = currentPage === 0; el('crosswalk-next').disabled = currentPage + 1 >= pages;
    }
    function hash() {
      const id = decodeURIComponent(location.hash.slice(1)); if (!id.startsWith('doc-')) return;
      const index = data.news.findIndex(r => 'doc-' + r.source_id === id); if (index < 0) return;
      silentReset(el('crosswalk-filters')); currentPage = Math.floor(index / pageSize); render(); const item = el(id); if (item) { item.open = true; item.scrollIntoView({block: 'start'}); }
    }
    el('crosswalk-filters').addEventListener('input', () => { currentPage = 0; render(); });
    el('crosswalk-filters').addEventListener('reset', () => { if (el('crosswalk-filters').dataset.silentReset) return; queueMicrotask(() => { currentPage = 0; render(); }); });
    el('crosswalk-filters').addEventListener('submit', e => e.preventDefault());
    el('crosswalk-previous').onclick = () => { currentPage--; render(); }; el('crosswalk-next').onclick = () => { currentPage++; render(); };
    window.addEventListener('hashchange', hash); render(); hash();
  }
  async function init() {
    const page = document.body.dataset.researchPage;
    const status = el(page === 'law' ? 'law-load-status' : 'crosswalk-load-status');
    try {
      const data = await load('data/current_law_database.json'); checkCollection(data);
      if (page === 'law') lawPage(data);
      else crosswalkPage(data, await load('data/current_news_law_crosswalk.json'));
    } catch (error) {
      status.textContent = 'The verified collection is unavailable or inconsistent. No historical candidate data has been substituted. Please reload or consult the research audit.';
      status.setAttribute('role', 'alert'); console.error(error);
    }
  }
  init();
})();
