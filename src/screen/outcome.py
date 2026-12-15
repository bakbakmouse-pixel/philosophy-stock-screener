"""Post-B follow-up records, kept strictly apart from the A/B verdict.

Stage 1 only defines the structure and a loader.  The loader returns an empty
mapping when the directory is missing, which is what makes the screen result
independent of the outcome files (test ⑥): the screen never reads them unless
asked, and never feeds them back into a judgement.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

OUTCOME_SCHEMA_VERSION = "outcome-1.0.0"


def outcome_template(symbol: str, candidate_as_of: str, candidate_label: str,
                     accession: str) -> dict[str, Any]:
    return {
        "schema_version": OUTCOME_SCHEMA_VERSION,
        "symbol": symbol,
        "record_type": "outcome",
        "candidate_as_of": candidate_as_of,
        "candidate_label": candidate_label,
        "candidate_accession": accession,
        "frozen_at": None,
        "observations": [
            {
                "kind": "quarterly",
                "sort_order": 1,
                "period_end": None,
                "accession": None,
                "filing_url": None,
                "accepted_at": None,
                "metrics": {},
                "hypothesis_result": None,
                "notes": [],
            }
        ],
        "hypothesis_result": None,
        "limitations": [
            "outcome 레코드는 후보 판정을 고정한 뒤에만 채운다.",
            "이 레코드는 어떤 스크리닝 판정에도 입력으로 쓰이지 않는다.",
        ],
    }


def load_outcomes(directory: Path | None) -> dict[str, Any]:
    """Read outcome files if they exist; otherwise return an empty mapping."""
    if directory is None:
        return {}
    directory = Path(directory)
    if not directory.exists():
        return {}
    out: dict[str, Any] = {}
    for path in sorted(directory.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            continue
        symbol = payload.get("symbol") or path.stem.upper()
        payload.setdefault("source_file", str(path))
        out[symbol] = payload
    return out
