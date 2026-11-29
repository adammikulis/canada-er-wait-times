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
writeFileSync('public/waits.json', JSON.stringify(out));
console.log('feeds ok:', Object.keys(r.h).length, 'errors:', Object.keys(r.errs).length);
for (const [id, e] of Object.entries(r.errs)) console.log('ERR', id, e);
