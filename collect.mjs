// Fetches each hospital's own public wait-time feed, one request at a time with a pause between
// requests (pacing lives in ercol.js), and writes public/waits.json.
import { createRequire } from 'node:module';
import { mkdirSync, writeFileSync, readFileSync, existsSync } from 'node:fs';
const require = createRequire(import.meta.url);
globalThis.window = globalThis.window || {};
const ERCOL = require('./ercol.js');

const UA = 'canada-er-wait-times (+https://github.com/adammikulis/canada-er-wait-times)';
const check = async r => {
  if (!r.ok) throw new Error('HTTP ' + r.status);
  return r.text();
};
const http = {
  get: (url, headers = {}) => fetch(url, { headers: { 'User-Agent': UA, ...headers }, signal: AbortSignal.timeout(25000) }).then(check),
  post: (url, headers = {}, body = '') => fetch(url, { method: 'POST', headers: { 'User-Agent': UA, ...headers }, body, signal: AbortSignal.timeout(25000) }).then(check),
};

const r = await ERCOL.collect(http, null);
mkdirSync('public', { recursive: true });
const out = { at: r.at, h: r.h, errs: r.errs };

// ERstat closures (free-tier key). The key comes from the ER_API_KEY secret, goes in a header,
// and is never logged or written to the output. Data is CC BY-NC 4.0, attributed to erstat.ca.
const key = process.env.ER_API_KEY;
if (key) {
  try {
    await new Promise(z => setTimeout(z, 3000 + Math.random() * 2000));
    const res = await fetch('https://erstat.ca/api/v1/closures', { headers: { 'X-API-Key': key, 'User-Agent': UA }, signal: AbortSignal.timeout(25000) });
    if (!res.ok) throw new Error('HTTP ' + res.status);
    const j = await res.json();
    out.closures = (j.closures || []).map(c => ({ id: c.id, name: c.name, city: c.city, province: c.province, status: c.status, message: c.message, updated_at: c.updated_at, expected_reopen: c.expected_reopen }));
    out.closuresAt = j.generated_at;
    out.closuresSource = 'ERstat (https://erstat.ca), CC BY-NC 4.0';
  } catch (e) { out.errs.closures = String((e && e.message) || e).slice(0, 200); }
}
writeFileSync('public/waits.json', JSON.stringify(out));
console.log('feeds ok:', Object.keys(r.h).length, 'errors:', Object.keys(out.errs).length, 'closures:', out.closures ? out.closures.length : 'not fetched');
for (const [id, e] of Object.entries(out.errs)) console.log('ERR', id, e);
