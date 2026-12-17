#!/usr/bin/env python3
"""결과 재현 검증 — 실행 시각(observed_at·secs·elapsed_s)처럼 매번 달라지는 필드를 뺀
'실질 결과' 다이제스트를 계산한다. 두 번 실행해 다이제스트가 같으면 결과가 재현된 것이다.

사용: python3 tools/verify_results.py            # 현재 out/ 기준 다이제스트 출력
"""
from __future__ import annotations

import hashlib
import json
import os
import sys

RUN = os.environ.get("STAGE3_RUN", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
VOLATILE = {"elapsed_s", "secs", "observed_at", "generated_at"}


def canon(obj):
    if isinstance(obj, dict):
        return {k: canon(v) for k, v in obj.items() if k not in VOLATILE}
    if isinstance(obj, list):
        return [canon(v) for v in obj]
    return obj


def digest(path: str) -> tuple[str, str]:
    raw = json.load(open(path, encoding="utf-8"))
    blob = json.dumps(canon(raw), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest(), hashlib.sha256(
        open(path, "rb").read()).hexdigest()


def main() -> int:
    rows = []
    for name in ("method_a.json", "method_b.json", "disclosure_scores.json"):
        p = f"{RUN}/out/{name}"
        stable, raw = digest(p)
        rows.append((name, stable, raw))
        print(f"{name:26} stable={stable[:16]} raw={raw[:16]}")
    with open(f"{RUN}/out/results_checksums.txt", "w", encoding="utf-8") as f:
        f.write("# 3단계 결과 체크섬 (sha256)\n# stable = 실행 시각 필드(elapsed_s·secs·observed_at·generated_at) 제외 실질 결과\n")
        f.write("# raw = 파일 전체(실행 시각 포함이므로 재실행마다 달라질 수 있음)\n")
        for name, stable, raw in rows:
            f.write(f"{stable}  stable  results/{name}\n{raw}  raw     results/{name}\n")
        for extra in sorted(__import__("glob").glob(f"{RUN}/selection/*.json")):
            name = os.path.basename(extra)
            f.write(f"{hashlib.sha256(open(extra,'rb').read()).hexdigest()}  input   selection/{name}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
