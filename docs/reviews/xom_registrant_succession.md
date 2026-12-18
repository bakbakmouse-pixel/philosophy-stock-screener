# XOM registrant succession trial

Base: `3d40cf1fa15ed6fa51bdd13aaf744a5c3be5f3ad`. Trial only; no main merge or deployment.

- Rule 12g-3(a) succession, effective 2026-07-01: [8-K12B](https://www.sec.gov/Archives/edgar/data/2115436/000119312526291990/d71068d8k12b.htm). Explicitly pairs 34088 with 2115436 for XOM only. No name/duplicate-ticker inference; wrong response CIK is rejected.
- Prior annual facts are limited to filings available before the transition. Current registrant TTM, share and latest balance-sheet blocks are not filled with prior registrant inputs. Current annual periods win overlaps. Different flow tags on overlapping histories are not silently treated as equivalent.
- The combined view is research-only: HOLD / REGISTRANT_TRANSITION; no total score. UI filing links and the cash/debt source check route a known older accession to the older CIK. Before the effective date the analysis uses the prior registrant.
- [Prior 10-K](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/xom-20251231.htm), [current 10-Q](https://www.sec.gov/Archives/edgar/data/2115436/000211543626000020/0002115436-26-000020-index.html).
- Real SEC Company Facts replay: 34088 SHA-256 `9b95535419e5662e3deed01de803e83deead477a4c81316e1c45186368fdd8b8`; 2115436 SHA-256 `a645889498c0edf616388372a882fc895a0ed1e6f0e5e3892b99388302552d21`. API HTTP 200; 10 annual periods through 2025-12-31; latest balance 2026-09-30 from 2115436; HOLD with no total. 2026-06-30 retained CIK 34088; on 2026-07-01 no future-quarter balance appeared. External price and filing-list calls were disabled for replay.
- Focused tests: 12 passed (succession, filing audit, expansion). Node: 3 route assertions passed. Existing broader suite has two legacy UI assertions against any browser storage, which also fail on the base with the already-present audit session cache. HD/LOW network/cache fixture tests were not independently verified in this run. No live Windows run or new 100-company scan.
