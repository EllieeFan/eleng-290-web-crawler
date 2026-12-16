// Render JS-heavy or bot-filtered official pages with headless Chromium and store their
// visible text in the law_verify fetch cache, so common.fetch() picks them up.
// Usage: node scripts/law_verify/render.js urls.txt [r]   ('r' = store as rendered fallback copy)
const { chromium } = require('playwright');
const fs = require('fs'), crypto = require('crypto');
const CACHE = '/tmp/law_verify_cache';
const BAD = /(you have been blocked|forbidden|access denied|upstream request failed|not found|page not found)/i;
(async () => {
  fs.mkdirSync(CACHE, { recursive: true });
  const urls = [...new Set(fs.readFileSync(process.argv[2], 'utf8').split('\n').filter(Boolean))];
  const browser = await chromium.launch({ proxy: { server: process.env.HTTPS_PROXY } });
  const ctx = await browser.newContext({ userAgent: 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36' });
  await ctx.route(/google-analytics|googletagmanager|cloudflareinsights|doubleclick/, r => r.abort());
  let ok = 0, bad = 0, i = 0;
  async function one(u) {
    const key = process.argv[3] === 'r' ? 'r_' + crypto.createHash('sha256').update(u).digest('hex')
      : crypto.createHash('sha256').update(u + '{}').digest('hex');
    if (fs.existsSync(`${CACHE}/${key}`)) { ok++; return; }
    const p = await ctx.newPage();
    try {
      const r = await p.goto(u, { waitUntil: 'networkidle', timeout: 60000 });
      await p.waitForTimeout(1500);
      let t = '';
      for (const f of p.frames()) {  // framesets (e.g. NJ gateway.dll) keep the text in child frames
        try { t += '\n' + await f.evaluate(() => document.body ? document.body.innerText : ''); } catch (e) {}
      }
      if (r && r.status() === 200 && t.length > 400 && !BAD.test(t.slice(0, 300))) {
        fs.writeFileSync(`${CACHE}/${key}`, '<html><body><pre>' + t.replace(/&/g, '&amp;').replace(/</g, '&lt;') + '</pre></body></html>');
        ok++;
      } else { bad++; console.log('BAD', r && r.status(), u, JSON.stringify(t.slice(0, 80))); }
    } catch (e) { bad++; console.log('ERR', u, String(e).split('\n')[0].slice(0, 120)); }
    await p.close();
  }
  const queue = urls.slice();
  await Promise.all(Array.from({ length: 6 }, async () => { while (queue.length) { await one(queue.shift()); if (++i % 50 === 0) console.log('progress', i, urls.length, ok, bad); } }));
  console.log('done', ok, bad);
  await browser.close();
})();
