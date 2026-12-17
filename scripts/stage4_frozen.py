#!/usr/bin/env python3
"""4단계 — 3단계 고정 입력 번들(`stage3-frozen-inputs-238ca5d`)을 오프라인으로 재생하는 공용 도구.

번들에 들어 있는 것(원문확인)
  * `cache/screener/companyfacts/CIK*.json` (+`.meta.json`) — 25종목 SEC companyfacts 캐시
  * `cache/screener/company_tickers.json` — 티커↔CIK 인덱스
  * `http/index.json` + `http/*.body` — 엔진이 요청한 URL 응답 기록(SEC 26 · Yahoo 51 · 재무부 1)
  * `out/frozen_25.json` — 고정 25종목

이 모듈은 **네트워크를 코드로 차단**하고, 엔진이 요청하는 HTTP 만 번들 기록으로 응답한다.
엔진 소스(`src/screener_v3/`)는 한 줄도 고치지 않는다(프로세스 안 monkeypatch 만).

실행 환경
  * 이 샌드박스는 `data.sec.gov` 를 직접 호출하면 HTTP 403 이 온다(2026-12-18 확인).
    그래서 화면 증거·전후 비교는 이 번들(2026-12-17 수신분)로만 만든다.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import socket
import tempfile
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

REQUIRED = ("out/frozen_25.json", "cache/screener/company_tickers.json",
            "cache/screener/companyfacts", "http/index.json")


class OfflineURLError(BaseException):
    """번들에 없는 URL·차단된 네트워크 시도 — 엔진의 ``except Exception`` 에 삼켜지지 않게 BaseException."""


def materialize(bundle_arg: str | Path, base: Path) -> tuple[Path, Path | None]:
    """번들 디렉터리 또는 zip → (루트, 임시폴더). zip 은 ``base`` 아래에 푼다."""
    path = Path(bundle_arg).expanduser().resolve()
    tmp: Path | None = None
    if path.is_dir():
        root = path
    elif path.suffix == ".zip":
        tmp = Path(tempfile.mkdtemp(prefix=".stage4_bundle_", dir=str(base)))
        with zipfile.ZipFile(path) as zf:
            zf.extractall(tmp)
        entries = [p for p in tmp.iterdir() if p.is_dir()]
        root = entries[0] if len(entries) == 1 else tmp
    else:
        raise SystemExit(f"번들 경로가 디렉터리도 zip 도 아님: {path}")
    for need in REQUIRED:
        if not (root / need).exists():
            raise SystemExit(f"번들에 필요한 파일이 없음: {need} (기준 {root})")
    return root, tmp


def prepare_workdir(bundle: Path, work: Path) -> None:
    """고정 입력만 복사한 새 실행 디렉터리(분석 캐시는 비어 있어 엔진이 실제로 다시 계산한다).

    주의: ``work`` 가 번들 경로와 같거나 번들을 품고 있으면 지우면 안 된다(입력 삭제 방지).
    """
    bundle = Path(bundle).resolve()
    work = Path(work).resolve()
    if work == bundle or work in bundle.parents:
        raise SystemExit(f"실행 디렉터리가 고정 입력 경로를 포함합니다(입력 삭제 방지): {work}")
    if work.exists():
        shutil.rmtree(work)
    (work / "cache" / "screener").mkdir(parents=True)
    (work / "out").mkdir(parents=True)
    shutil.copy2(bundle / "cache/screener/company_tickers.json",
                 work / "cache/screener/company_tickers.json")
    shutil.copytree(bundle / "cache/screener/companyfacts",
                    work / "cache/screener/companyfacts")
    shutil.copy2(bundle / "out/frozen_25.json", work / "out/frozen_25.json")


def resolve_workdir(tmp: Path, workdir: Path | None) -> Path:
    """실행 디렉터리 — 기본값은 **번들을 푼 폴더 안이 아니라 그 아래 ``work/``**.

    기본값을 ``tmp`` 자체로 두면 ``prepare_workdir`` 의 비우기가 방금 풀어 둔
    번들 입력까지 지운다(ZIP + 기본 옵션 재현이 깨지던 원인).
    """
    if workdir is not None:
        return Path(workdir)
    return Path(tmp) / "work"


def inputs_preserved(bundle: Path) -> bool:
    """번들 입력(풀어 둔 ZIP 내용)이 실행 뒤에도 그대로 있는지."""
    return all((Path(bundle) / need).exists() for need in REQUIRED)


def frozen_tickers(bundle: Path) -> list[str]:
    payload = json.loads((bundle / "out/frozen_25.json").read_text(encoding="utf-8"))
    rows = payload.get("top25") or payload.get("tickers") or payload.get("frozen") or []
    if isinstance(rows, dict):
        rows = rows.get("items") or list(rows.values())
    out: list[str] = []
    for row in rows:
        if isinstance(row, str):
            out.append(row.upper())
        elif isinstance(row, dict):
            ticker = row.get("ticker") or row.get("symbol")
            if ticker:
                out.append(str(ticker).upper())
    seen: set[str] = set()
    return [t for t in out if not (t in seen or seen.add(t))]


class Offline:
    """번들 기록으로만 HTTP 에 응답하고, 그 밖의 네트워크는 차단한다."""

    def __init__(self, bundle: Path):
        self.bundle = bundle
        self.served: dict[str, int] = {}
        self.blocked_attempts = 0
        index = json.loads((bundle / "http/index.json").read_text(encoding="utf-8"))
        self.table: dict[str, dict[str, Any]] = {e["url"]: e for e in index["entries"]}
        self.index_meta = {k: index.get(k) for k in ("recorded_at", "note")}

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

    def install(self) -> None:
        offline = self

        def blocked(*_a: Any, **_k: Any) -> None:
            offline.blocked_attempts += 1
            raise OfflineURLError("OFFLINE: 네트워크 차단됨(이 실행은 네트워크를 쓰지 않는다)")

        socket.create_connection = blocked          # type: ignore[assignment]
        socket.socket.connect = blocked             # type: ignore[assignment]
        urllib.request.urlopen = blocked            # type: ignore[assignment]

        from screener_v3 import edgar, market, sources

        def market_http_get(url: str, timeout: int = 25, attempts: int = 3) -> bytes:
            return offline.body(url)

        def sec_http_get(url: str, *, timeout: int = 45, accept: str = "application/json") -> bytes:
            return offline.body(url)

        market._http_get = market_http_get         # noqa: SLF001 - 프로세스 한정 패치
        edgar.http_get_bytes = sec_http_get        # noqa: SLF001

        # 번들에는 SEC submissions 응답이 없다(3단계 실행이 요청하지 않았다).
        # 없는 값을 지어내지 않고 "조회 불가" 상태로 남긴다(화면에는 N/A + 사유).
        def submissions_unavailable(cik: int, *, refresh: bool = False,
                                    allow_network: bool = True) -> tuple[dict[str, Any], dict[str, Any]]:
            from screener_v3 import freshness
            offline.blocked_attempts += 1
            return {}, {"api_status": "error", "source_url": None, "fetched_at": None,
                        "observed_at": freshness.now_iso(),
                        "error": "OFFLINE: 번들에 SEC submissions 응답이 없음(3단계 실행이 요청하지 않음)"}

        sources.load_submissions = submissions_unavailable  # noqa: SLF001


def frozen_as_of(bundle: Path) -> str:
    """번들이 고정한 기준일(3단계 25종목 = 2026-12-16 종가 스냅샷)."""
    payload = json.loads((bundle / "out/frozen_25.json").read_text(encoding="utf-8"))
    return str(payload.get("as_of"))


def force_as_of(as_of: str) -> None:
    """``analyze_ticker`` 를 그 기준일 재현 모드로 고정한다(번들 기록 URL 과 일치시키기 위해).

    엔진 소스는 고치지 않고 프로세스 안에서만 바꾼다. 스캔 엔드포인트도 같은 기준일로 돌린다.
    """
    from screener_v3 import service

    real = service.analyze_ticker

    def wrapped(ticker: str, *, refresh: bool = False, as_of: str | None = None,
                **_kw: Any) -> dict[str, Any]:
        return real(ticker, refresh=refresh, as_of=as_of or frozen)

    frozen = as_of
    service.analyze_ticker = wrapped  # type: ignore[assignment]
