# Release acceptance gate — all checks required before financial use

- [ ] Dedicated always-on service, synchronized clock, TLS, fixed origin, one worker; PostgreSQL connection/lock and stable volume verified.
- [ ] Admin TOTP and password recovery tested offline; no public data access, no old frontend/cache; rotate any legacy credentials.
- [ ] Provider permissions for use, history and redistribution; quotas for 5-minute polling; actual real-time entitlement (not delayed).
- [ ] Observe each enabled source across market sessions; verify asset identity, amount/unit, timestamp/time zone against original provider and independent sources. Record coverage and sample evidence; do not treat source_checked as independently certified.
- [ ] Simulate stale timestamp, API failure, rate limit, DNS and TLS failure, clock skew and server restart. Current view must empty on expiration; historical data must remain labeled; audit source conflicts and false positives.
- [ ] Validate PostgreSQL migration/transaction, history/revision integrity, concurrent access, backup and recovery on staging; ensure reports disk persists.
- [ ] Run browser suite on supported desktop/mobile; check CSP, 401, expiry, logout and no offline prices. Remove legacy public deployment or redirect it.
- [ ] Independent security audit, dependency/container vulnerability scan, load test, reverse proxy request/IP limits, external freshness and uptime monitoring, incident response.
- [ ] Verify contractual delays and availability of each source; document known gaps and inform users. No investment reliance until acceptance signed off.

## v0.4 additional gates
- [ ] Verify TSETMC instrument identity/time zone/IRR and actual availability; Codal JSON/XML contracts and dates/links on target network. Approve only after permission and schema review.
- [ ] Verify Twelve Data rate endpoint support for each commodity, timestamps, unit, entitlement and quote type. Check against a second truly comparable source before trading reliance.
- [ ] Verify Massive/Alpaca entitlement and comparisons across market sessions; review engineering thresholds and source provenance. Cross-provider agreement is not a guarantee of accuracy.
- [ ] Validate actual OHLCV and provider gaps, splits/corporate actions, SEC filing facts and ratios against original reports, holdings isolation and simulation assumptions.
- [ ] Enable independent watchdog and test outage notification delivery, including separate machine failure. Run PostgreSQL, browser, load, recovery and security acceptance in staging.

## v0.5 additional gates
- [ ] Verify public Kraken PostTrade response schema and last_ts, source timestamps, asset identity and publication rights on target network. Approve Coinbase/Kraken public profile only after review.
- [ ] Confirm strict corroboration is enabled for production; test three-provider comparisons, missing/paused feeds, timestamp mismatch and conflicting observations. Uncovered markets must remain empty.
- [ ] Verify selected job, queue limits, pause/resume during in-flight requests, role permissions, source-specific quota, retry skipped status, scheduler restart, and logout/session expiry in a real browser.
- [ ] Configure EIP_REQUIRED_LIVE_SOURCES for 24/7 feeds only; test missing-source, delayed-source and external watchdog notifications. Market-hours readiness needs explicit exchange calendar handling.
- [ ] Record all remaining acceptance evidence before declaring service suitable for financial decisions.
