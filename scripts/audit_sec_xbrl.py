"""Command-line entry point for the read-only SEC XBRL auditor."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from screener_v3.sec_xbrl import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
