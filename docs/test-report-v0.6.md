# Test report — 0.6.0

- Python `python -m pytest -q backend-tests`: 57 passed.
- JavaScript `npm test`: 6 passed, 0 failed.
- `npm run build`: successful.
- New tests use isolated fabricated fixtures only: correct BLS series/period, wrong BLS series rejection, wrong ECB currency rejection. Existing ECB test now uses identity fields. No fixtures serve as real market data.
- GitHub repository, live frontend, live backend: could not access from this environment; git ls-remote failed DNS. No live market source, browser, production PostgreSQL, penetration or load testing certified in this release. No deploy performed.
