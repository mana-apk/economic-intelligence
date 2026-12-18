# v0.3.0 test report

- Backend: `python -m pytest -q backend-tests` — 33 passed, 0 failed (local SQLite, isolated fixtures).
- Frontend: `npm test` — 6 passed, 0 failed.
- Static build: `npm run build` — passed; dist uncompressed asset size 39,453 bytes.
- Backend compile and frontend JS syntax checks: passed.
- Browser integration: attempted; Chromium navigation blocked by environment (`ERR_BLOCKED_BY_ADMINISTRATOR`). Not passed or certified. Reproducible script in `backend-tests/browser_live.py`.
- No live provider network verification; no PostgreSQL or Docker runtime test, external vulnerability scan, production penetration/load/backup-restore test. No guarantee of source correctness or availability.
- Tests use synthetic values only inside temporary DB or test code. No runtime database or seed prices are shipped.
- Provider adapters based on documented response shape; all market feeds require explicit operator approval. Independent verification is required.
