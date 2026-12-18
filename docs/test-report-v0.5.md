# v0.5 automated test and acceptance report

## Observed results in build environment

- `python -m pytest -q backend-tests`: **54 passed** (including six v0.5 tests).
- `npm test`: **6 passed**.
- `npm run build`: succeeded; `node --check src/app.js`: succeeded.
- v0.5 tests cover public-profile approval without keys; Kraken identity/timestamp response fixtures; three-feed time-window and conflicts; selected job deduplication, unknown source rejection and per-source pause/resume; viewer permission; non-echo of invalid password; required-live-source monitor and production strict default.
- All test values are isolated fixtures, not a demonstration of actual market coverage or market accuracy.

## Blocked / not performed

- DNS lookup of api.kraken.com, api.exchange.coinbase.com and api.worldbank.org: temporary failure in name resolution. No live market-data contract, response content, entitlement, or value accuracy verified.
- Playwright launched Chromium but navigation to loopback failed `net::ERR_BLOCKED_BY_ADMINISTRATOR`. An intercepted HTTPS test origin was also blocked. Real browser end-to-end is unverified.
- Docker and local PostgreSQL executable unavailable. Production PostgreSQL, reverse proxy, security penetration, dependency vulnerability assessment, sustained load, backup restore, uptime, external notifications and licensing not verified.
- Strict publication can be empty, especially during source outages, closed sessions, or absent second feeds. No all-market or zero-defect guarantee. Production status: release candidate; acceptance required.
