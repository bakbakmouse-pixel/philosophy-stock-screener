# Open-source audit: SEC filing cross-check (read-only)

This adds an opt-in command against a single SEC accession. It does **not**
replace Company Facts, alter the engine or UI, export audit results to the
score, or install additional dependencies. It uses the already-pinned MIT
[EdgarTools 6.6.0](https://pypi.org/project/edgartools/6.6.0/) for XBRL facts,
contexts, and currencies. No upstream source was copied.

From the project folder, with dependencies installed and your own SEC
`EDGAR_IDENTITY` set to name and email in the current shell, run in PowerShell:

```powershell
& "$HOME\screen-env\Scripts\python.exe" .\scripts\audit_sec_xbrl.py --cik 916540 --accession 0000916540-26-000008 --form 10-K --period 2026-01-03 --cash-usd 88671000 --debt-usd 3937460000
```

The expected values are optional; without them, outputs say `observed`, not
`match`. An expected value of zero is compared, not treated as missing. Exit
codes are 0 (observed/matched), 1 (at least one mismatch), 2 (unverified with no
confirmed mismatch). Read the status for each metric separately.

- Uses the instance listed on the specified SEC accession's filing index.
  Checks actual CIK, filing form, and report period from XBRL. Keeps only
  matching company-level instant facts in USD, without segments/scenarios.
- Cash means cash and equivalents, not restricted cash. Debt means only the
  two tagged current/noncurrent portions of long-term debt (including capital
  leases where the tag says so). It does not infer total borrowings, add separate
  short-term borrowing tags, join custom tags, or assume a missing line is zero.
- Disagreeing matching facts are not confirmed. Unsupported formats, archive
  failures, and mismatches are not permission to change a verdict. This only
  checks the filing's report-end balance, not prior-year comparative columns
  or whether a filing is the latest one available.

## Checks

- [DAR 10-K, 2026-01-03](https://www.sec.gov/Archives/edgar/data/916540/000091654026000008/dar-20260103.htm):
  cash $88,671,000; $75,217,000 current + $3,862,243,000 noncurrent =
  $3,937,460,000. Exact consolidated context `c-4`; ignores other periods and
  the unconsolidated investee's debt. Report retains the instance URL and hash.
- [KDP 10-K](https://www.sec.gov/Archives/edgar/data/1418135/000141813519000007/0001418135-19-000007-index.htm):
  2018-12-31 cash is $83,000,000; an expected $0 produces mismatch.
  [KDP 10-Q](https://www.sec.gov/Archives/edgar/data/1418135/000141813518000035/0001418135-18-000035-index.htm)
  submitted as a 10-K is rejected, not used as the annual source.
- Six targeted regression tests exercise the pinned parser; the fixed-price
  engine and UI files are untouched. Neither a full-market audit nor a
  Windows run was performed.
