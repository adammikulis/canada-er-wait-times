# Canada ER wait times

Collects the wait times that hospitals and health authorities publish on their own public pages and writes them to one file, `waits.json`, every 9 to 15 minutes. A public viewer reads that file.

**These numbers can be wrong or out of date. Check the hospital's own page and your route before you leave. In an emergency, call 911.**

## How it works

- `collect.mjs` runs on GitHub Actions (`.github/workflows/collect.yml`), fetching each source one request at a time with a pause of a few seconds between requests, and one retry after a pause.
- Requests identify themselves with the user agent `canada-er-wait-times (+https://github.com/adammikulis/canada-er-wait-times)`. No browser headers are imitated.
- Nothing is estimated. A hospital with no published figure has no entry.
- Output is deployed to GitHub Pages as `waits.json`: `{ at, h: { <hospital id>: { wait, label, updatedText, ... } }, errs: { <hospital id>: message } }`. `wait` is minutes as the source states it; sources measure different things (see the viewer's notes).

## Sources currently wired

Ontario hospital systems with their own clocks, Halton Healthcare, and Alberta Health Services (one JSON for the province). The full list is in `ercol.js`.

## Not checked

The terms of use of each source have not been reviewed. If you run one of these sources and want it removed or changed, open an issue.
