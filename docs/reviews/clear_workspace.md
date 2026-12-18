# Clear workspace UI trial

Base: `f6c4af3a6f7665636be6fbddb4e688fc5ab8d84c`. The visual reference is used for information hierarchy, not brand, code or market data. No API, scoring, data, cache, or order changes.

Light default with an in-tab dark toggle; quieter sidebar/search; compact scan list with sector, verdict and ROIC visible on mobile. Full columns remain recoverable. The older-result indicator, failed ticker count, source clocks and detailed evidence are still accessible. Candidate comparison is a visible disclosure above the list; it retains the same analysis endpoint and safeguards. No new dependency in the application.

Chromium fixtures at 1280 and 390 pixels passed: theme toggle, compact/full columns, comparison disclosure, selection, analysis cutoff, N/A and failure handling, no extra scan. See `tests/test_compare_screen.cjs`. Windows and live market data not tested; no merge or deployment.
