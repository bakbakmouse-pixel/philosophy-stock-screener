#!/usr/bin/env python3
"""3단계(238ca5d) 고정 입력 **오프라인 재실행** — 네트워크 0.

이 스크립트는 `stage3-frozen-inputs-238ca5d.zip` 안의 고정 입력만으로
승인 엔진(`src/screener_v3/`, 238ca5d 그대로)을 다시 돌려 방식 A·B 결과를 만든다.

원칙
- 네트워크를 **코드로 차단**한다(`socket.create_connection`·`socket.socket.connect`·`urllib.request.urlopen`).
  차단된 호출이 하나라도 생기면 실행이 실패한다.
- 엔진이 요청하는 HTTP 는 번들의 `http/` 기록(SEC companyfacts·ticker index, Yahoo 시세·분할, 미 재무부 CSV)으로만 응답한다.
  기록에 없는 URL 은 오류로 남긴다(임의 대체 없음).
- 엔진 소스는 한 줄도 고치지 않는다. 패치는 이 프로세스 안에서만(monkeypatch) 적용된다.
- 결과 비교는 실행 시각 필드(`elapsed_s`·`secs`·`observed_at`·`generated_at`)를 뺀 **stable 다이제스트**.

입력은 **번들 그대로** 쓰고, 실행 코드(도구)는 `--tools` 로 고른다.
- `--tools repo`(기본): 저장소 `docs/reviews/repro_stage3/tools/` 의 최신 스크립트(차입금 수정 반영).
- `--tools bundle`: 번들 안의 스크립트(=`238ca5d` 당시 코드, 수정 전 재현용).

사용
    python3 docs/reviews/repro_stage3/tools/replay_offline.py --bundle /path/to/stage3-frozen-inputs-238ca5d
    # zip 을 그대로 주면 임시 폴더에 풀어서 실행한다.
    python3 docs/reviews/repro_stage3/tools/replay_offline.py --bundle stage3-frozen-inputs-238ca5d.zip
    python3 docs/reviews/repro_stage3/tools/replay_offline.py --bundle stage3-frozen-inputs-238ca5d.zip --tools bundle

종료 코드 0 = A·B 모두 기대 다이제스트와 일치.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import socket
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

VOLATILE = {"elapsed_s", "secs", "observed_at", "generated_at"}
EXPECTED = {
    # A(승인 엔진)는 수정 전과 바이트 동일해야 한다.
    "method_a.json": "74f7905289a487644e77a4df47004dd6a79c23975ef3d940b381b2e4abdb9cde",
    # B 는 차입금 처리 수정(방식 B 스크립트) 반영 후 다이제스트.
    "method_b.json": "13d2f97ef34f96dea8517414d43ec5867d25954dfa263b512817bf96e88141f7",
}
# 수정 전(fb73b61) 방식 B 스크립트로 돌릴 때의 기대 다이제스트
EXPECTED_BY_TOOLS = {
    "bundle": {
        "method_a.json": "74f7905289a487644e77a4df47004dd6a79c23975ef3d940b381b2e4abdb9cde",
        "method_b.json": "e556bf5c6d5ba0a935c352c079d244891af3e88d6b41035755362cdb193ef96b",
    },
}
AS_OF = "2026-12-16"


# ---------------------------------------------------------------------------
# stable 다이제스트(실행 시각 제외)
# ---------------------------------------------------------------------------
def canon(obj):
    if isinstance(obj, dict):
        return {k: canon(v) for k, v in obj.items() if k not in VOLATILE}
    if isinstance(obj, list):
        return [canon(v) for v in obj]
    return obj


def stable_digest(path: Path) -> str:
    raw = json.loads(path.read_text(encoding="utf-8"))
    blob = json.dumps(canon(raw), ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


# ---------------------------------------------------------------------------
# 번들 준비
# ---------------------------------------------------------------------------
def materialize(bundle_arg: str, base: Path) -> tuple[Path, Path | None]:
    path = Path(bundle_arg).expanduser().resolve()
    if path.is_dir():
        root = path
        tmp = None
    elif path.suffix == ".zip":
        # /tmp 가 작은 환경도 있으므로 zip 은 실행 디렉터리(base) 아래에 푼다.
        tmp = Path(tempfile.mkdtemp(prefix=".stage3_bundle_", dir=str(base)))
        with zipfile.ZipFile(path) as zf:
            zf.extractall(tmp)
        entries = [p for p in tmp.iterdir() if p.is_dir()]
        root = entries[0] if len(entries) == 1 else tmp
    else:
        raise SystemExit(f"번들 경로가 디렉터리도 zip 도 아님: {path}")
    for need in ("out/frozen_25.json", "cache/screener/company_tickers.json",
                 "cache/screener/companyfacts", "http/index.json", "tools/run_method_a.py"):
        if not (root / need).exists():
            raise SystemExit(f"번들에 필요한 파일이 없음: {need} (기준 {root})")
    return root, tmp


def prepare_workdir(bundle: Path, work: Path) -> None:
    """고정 입력만 복사한 새 실행 디렉터리. 분석 캐시는 비어 있어 엔진이 실제로 다시 계산한다."""
    if work.exists():
        shutil.rmtree(work)
    (work / "cache" / "screener").mkdir(parents=True)
    (work / "out").mkdir(parents=True)
    shutil.copy2(bundle / "cache/screener/company_tickers.json", work / "cache/screener/company_tickers.json")
    shutil.copytree(bundle / "cache/screener/companyfacts", work / "cache/screener/companyfacts")
    shutil.copy2(bundle / "out/frozen_25.json", work / "out/frozen_25.json")


# ---------------------------------------------------------------------------
# 네트워크 차단 + 기록 응답 재생
# ---------------------------------------------------------------------------
class OfflineURLError(BaseException):
    """번들에 없는 URL·차단된 네트워크 시도 — 엔진의 except Exception 에 삼켜지지 않도록 BaseException."""


class Offline:
    def __init__(self, bundle: Path):
        self.bundle = bundle
        self.served: dict[str, int] = {}
        self.blocked_attempts = 0
        index = json.loads((bundle / "http/index.json").read_text(encoding="utf-8"))
        self.table: dict[str, dict] = {e["url"]: e for e in index["entries"]}
        self.index_meta = {k: index.get(k) for k in ("recorded_at", "note")}

    # --- 응답 본문 ---------------------------------------------------------
    def body(self, url: str) -> bytes:
        entry = self.table.get(url)
        if entry is None:
            raise OfflineURLError(f"OFFLINE: 번들에 없는 URL 요청 — {url}")
        if "body_path" in entry:
            data = (self.bundle / entry["body_path"]).read_bytes()
        else:
            data = (self.bundle / "http" / entry["body_file"]).read_bytes()
        expect = entry.get("sha256")
        if expect and hashlib.sha256(data).hexdigest() != expect:
            raise OfflineURLError(f"OFFLINE: 기록 본문 체크섬 불일치 — {url}")
        self.served[url] = self.served.get(url, 0) + 1
        return data

    # --- 패치 --------------------------------------------------------------
    def install(self) -> None:
        offline = self

        def blocked(*_a, **_k):
            offline.blocked_attempts += 1
            raise OfflineURLError("OFFLINE: 네트워크 차단됨(이 실행은 네트워크를 쓰지 않는다)")

        socket.create_connection = blocked          # type: ignore[assignment]
        socket.socket.connect = blocked             # type: ignore[assignment]
        urllib.request.urlopen = blocked            # type: ignore[assignment]

        from screener_v3 import edgar, market

        def market_http_get(url: str, timeout: int = 25, attempts: int = 3) -> bytes:
            return offline.body(url)

        def sec_http_get(url: str, *, timeout: int = 45, accept: str = "application/json") -> bytes:
            return offline.body(url)

        market._http_get = market_http_get         # noqa: SLF001 - 프로세스 한정 패치
        edgar.http_get_bytes = sec_http_get        # noqa: SLF001


# ---------------------------------------------------------------------------
# 도구 모듈 실행
# ---------------------------------------------------------------------------
def load_tool(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="3단계 고정 입력 오프라인 재실행(네트워크 0)")
    ap.add_argument("--bundle", required=True, help="stage3-frozen-inputs-238ca5d 디렉터리 또는 zip")
    ap.add_argument("--workdir", default=None, help="실행 디렉터리(기본: 현재 디렉터리의 stage3_offline_run)")
    ap.add_argument("--repo", default=None, help="엔진 저장소 경로(기본: 이 파일 기준 저장소 루트)")
    ap.add_argument("--tools", choices=("repo", "bundle"), default="repo",
                    help="실행 스크립트 위치(기본 repo = 수정 반영본, bundle = 238ca5d 당시 코드)")
    args = ap.parse_args(argv[1:])

    repo = Path(args.repo).resolve() if args.repo else Path(__file__).resolve().parents[4]
    if not (repo / "src" / "screener_v3").is_dir():
        raise SystemExit(f"엔진 저장소 경로가 아님: {repo}")

    work = (Path(args.workdir).resolve() if args.workdir
            else Path.cwd() / "stage3_offline_run")
    work.parent.mkdir(parents=True, exist_ok=True)
    bundle, tmp = materialize(args.bundle, work.parent)
    prepare_workdir(bundle, work)

    os.environ["STAGE3_RUN"] = str(work)
    os.environ["SCREENER_CACHE_DIR"] = str(work / "cache" / "screener")
    os.environ.setdefault("EDGAR_IDENTITY", "<YOUR_NAME> <YOUR_EMAIL>")
    sys.path.insert(0, str(repo / "src"))

    offline = Offline(bundle)
    offline.install()

    print(f"bundle   : {bundle}")
    print(f"repo     : {repo}")
    print(f"workdir  : {work}")
    print(f"offline  : socket/urlopen 차단 · 기록 응답 {len(offline.table)}개 URL")
    print(f"as_of    : {AS_OF}\n")

    tools_dir = (repo / "docs" / "reviews" / "repro_stage3" / "tools") if args.tools == "repo" else (bundle / "tools")
    expected_table = EXPECTED_BY_TOOLS.get(args.tools, EXPECTED)
    print(f"tools    : {tools_dir}")
    for script in ("run_method_a.py", "run_method_b.py"):
        p = tools_dir / script
        print(f"  {script:18} sha256 {hashlib.sha256(p.read_bytes()).hexdigest()[:16]}")
    print()

    results: dict[str, dict] = {}
    for label, script, out_name in (("A", "run_method_a.py", "method_a.json"),
                                    ("B", "run_method_b.py", "method_b.json")):
        t0 = time.time()
        module = load_tool(tools_dir / script, f"stage3_{label.lower()}")
        module.REPO = str(repo)
        module.RUN = str(work)
        try:
            module.main()
        except OfflineURLError as exc:
            print(f"\n{label} 중단: {exc}")
            if tmp is not None:
                shutil.rmtree(tmp, ignore_errors=True)
            return 2
        out_path = work / "out" / out_name
        digest = stable_digest(out_path)
        expected = expected_table[out_name]
        results[out_name] = {"digest": digest, "expected": expected, "match": digest == expected,
                             "path": str(out_path), "secs": round(time.time() - t0, 1)}

    print("\n=== 결과 stable 다이제스트 ===")
    ok = True
    for name, r in results.items():
        mark = "일치" if r["match"] else "불일치"
        ok = ok and r["match"]
        print(f"{name:15} {r['digest']}\n{'':15} 기대 {r['expected']}  → {mark}")

    print(f"\n기록 응답 사용: {sum(offline.served.values())}건 / 서로 다른 URL {len(offline.served)}개")
    print(f"차단된 네트워크 시도: {offline.blocked_attempts}건")
    verdict = "재현 성공 — 238ca5d 결과와 100% 동일(stable)" if ok else "재현 실패 — 다이제스트 불일치"
    print(f"\n판정: {verdict}")

    if tmp is not None:
        shutil.rmtree(tmp, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
