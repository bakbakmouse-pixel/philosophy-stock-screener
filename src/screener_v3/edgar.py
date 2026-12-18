"""SEC EDGAR 공개 API 접근 계층 — 유니버스 매핑과 XBRL companyfacts 시계열 추출.

정책
----
* 요청마다 ``User-Agent`` 에 실제 연락처를 넣는다(SEC 요구). 초당 8요청 이하로 스로틀한다.
* 받은 원본은 디스크에 캐시하고, 캐시 시각(``fetched_at``)을 그대로 출력에 넘긴다.
* 네트워크가 실패하면 ① 신선한 캐시 → ② 오래된 캐시(``stale_cache`` 로 표시) → ③ ``None``
  순서로 물러난다. **어떤 경우에도 숫자를 만들어 넣지 않는다.**
"""
from __future__ import annotations

import datetime as dt
import gzip
import json
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Any, Iterable

from . import config

CENTRAL = dt.timezone.utc


def now_iso() -> str:
    return dt.datetime.now(CENTRAL).isoformat(timespec="seconds")


class SecError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# 레이트 리밋 (프로세스 전역)
# ---------------------------------------------------------------------------
_rate_lock = threading.Lock()
_last_request_at = 0.0


def _throttle() -> None:
    global _last_request_at
    with _rate_lock:
        wait = config.SEC_MIN_INTERVAL_SEC - (time.monotonic() - _last_request_at)
        if wait > 0:
            time.sleep(wait)
        _last_request_at = time.monotonic()


@dataclass
class FetchResult:
    """한 원천 호출의 결과와 그 출처 메타데이터."""

    payload: Any
    api_status: str            # ok | cached | stale_cache | error
    source: str
    source_url: str
    fetched_at: str | None     # 원본을 받은 시각 (캐시면 그 시각)
    observed_at: str           # 이번 조회 시각
    is_delayed: bool = False
    error: str | None = None

    def status_block(self) -> dict[str, Any]:
        return {
            "api_status": self.api_status,
            "source": self.source,
            "source_url": self.source_url,
            "fetched_at": self.fetched_at,
            "observed_at": self.observed_at,
            "is_delayed": self.is_delayed,
            "error": self.error,
        }


# ---------------------------------------------------------------------------
# HTTP + 디스크 캐시
# ---------------------------------------------------------------------------
def http_get_bytes(url: str, *, timeout: int = 45, accept: str = "application/json") -> bytes:
    """SEC 요청 한 건(스로틀·재시도·gzip 해제 포함). 응답 원문 바이트를 그대로 돌려준다.

    SEC 정책(User-Agent 식별·초당 8요청 이하)을 한 곳에서 지키기 위해 JSON 조회와
    공시 원문 HTML 조회가 모두 이 함수를 쓴다.
    """
    headers = {
        "User-Agent": config.sec_identity(),
        "Accept": accept,
        "Accept-Encoding": "gzip, deflate",
        "Host": url.split("/")[2],
    }
    last_err: Exception | None = None
    for attempt in range(1, config.SEC_RETRY_ATTEMPTS + 1):
        _throttle()
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                raw = resp.read()
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
                return raw
        except urllib.error.HTTPError as exc:
            last_err = exc
            if exc.code in (403, 404):
                raise SecError(f"HTTP {exc.code} for {url}") from exc
            if exc.code in (429, 500, 502, 503, 504) and attempt < config.SEC_RETRY_ATTEMPTS:
                time.sleep(config.SEC_RETRY_BACKOFF_SEC * attempt)
                continue
            raise SecError(f"HTTP {exc.code} for {url}") from exc
        except Exception as exc:  # noqa: BLE001 - 네트워크/파싱 실패는 전부 N/A 처리
            last_err = exc
            if attempt < config.SEC_RETRY_ATTEMPTS:
                time.sleep(config.SEC_RETRY_BACKOFF_SEC * attempt)
                continue
    raise SecError(f"{type(last_err).__name__}: {last_err}")


def _http_get_json(url: str, timeout: int = 45) -> Any:
    return json.loads(http_get_bytes(url, timeout=timeout).decode("utf-8", "replace"))


def _cache_paths(cache_file) -> tuple[Any, Any]:
    from pathlib import Path

    path = Path(cache_file)
    return path, path.with_suffix(path.suffix + ".meta.json")


def fetch_json_cached(
    url: str,
    cache_file,
    ttl: int,
    source: str,
    *,
    refresh: bool = False,
    force_cache_only: bool = False,
) -> FetchResult:
    """캐시 우선 JSON 조회.

    ``force_cache_only`` 는 테스트/배치 재현용으로 네트워크를 아예 쓰지 않는다.
    """
    import os
    from pathlib import Path

    path, meta_path = _cache_paths(cache_file)
    observed_at = now_iso()
    cached_payload = None
    cached_at = None
    if path.exists():
        try:
            cached_payload = json.loads(path.read_text(encoding="utf-8"))
            if meta_path.exists():
                cached_at = json.loads(meta_path.read_text(encoding="utf-8")).get("fetched_at")
            else:
                cached_at = dt.datetime.fromtimestamp(
                    path.stat().st_mtime, CENTRAL).isoformat(timespec="seconds")
        except Exception:  # noqa: BLE001 - 깨진 캐시는 없는 것으로 본다
            cached_payload, cached_at = None, None

    age_ok = False
    if cached_payload is not None and cached_at:
        try:
            stamp = dt.datetime.fromisoformat(cached_at)
            age_ok = (dt.datetime.now(CENTRAL) - stamp).total_seconds() < ttl
        except Exception:  # noqa: BLE001
            age_ok = False

    if cached_payload is not None and age_ok and not refresh:
        return FetchResult(cached_payload, "cached", source, url, cached_at, observed_at)
    if force_cache_only:
        if cached_payload is not None:
            status = "cached" if age_ok else "stale_cache"
            return FetchResult(cached_payload, status, source, url, cached_at, observed_at,
                               error="force_cache_only")
        raise SecError(f"no cache for {url}")

    try:
        payload = _http_get_json(url)
    except SecError as exc:
        if cached_payload is not None:
            return FetchResult(cached_payload, "stale_cache", source, url, cached_at, observed_at,
                               error=str(exc))
        return FetchResult(None, "error", source, url, None, observed_at, error=str(exc))

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        tmp.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
        os.replace(tmp, path)
        meta_path.write_text(json.dumps({"fetched_at": observed_at, "source_url": url}),
                             encoding="utf-8")
    except Exception:  # noqa: BLE001 - 캐시 쓰기 실패는 조회 자체를 막지 않는다
        pass
    return FetchResult(payload, "ok", source, url, observed_at, observed_at)


# ---------------------------------------------------------------------------
# 유니버스: 티커 ↔ CIK
# ---------------------------------------------------------------------------
_TICKER_INDEX: dict[str, dict[str, Any]] | None = None
_TICKER_STATUS: dict[str, Any] | None = None


def load_ticker_index(refresh: bool = False) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    """SEC company_tickers.json → {TICKER: {cik, title}}. 실패 시 빈 dict."""
    global _TICKER_INDEX, _TICKER_STATUS
    if _TICKER_INDEX is not None and not refresh:
        return _TICKER_INDEX, dict(_TICKER_STATUS or {})

    result = fetch_json_cached(
        config.SEC_TICKERS_URL, config.UNIVERSE_CACHE, config.TTL_UNIVERSE,
        "SEC EDGAR company_tickers.json", refresh=refresh,
    )
    index: dict[str, dict[str, Any]] = {}
    if isinstance(result.payload, dict):
        for row in result.payload.values():
            try:
                ticker = str(row["ticker"]).upper()
                index[ticker] = {"cik": int(row["cik_str"]), "title": row.get("title") or ""}
            except (KeyError, TypeError, ValueError):
                continue
    _TICKER_INDEX = index
    _TICKER_STATUS = result.status_block()
    return index, dict(_TICKER_STATUS)


def resolve_ticker(ticker: str, refresh: bool = False) -> tuple[dict[str, Any] | None, dict[str, Any]]:
    index, status = load_ticker_index(refresh=refresh)
    key = ticker.upper().replace(".", "-").strip()
    return index.get(key), status


# ---------------------------------------------------------------------------
# companyfacts → 연차 시계열
# ---------------------------------------------------------------------------
def _days_between(start: str, end: str) -> int:
    return (dt.date.fromisoformat(end) - dt.date.fromisoformat(start)).days


def _annual_flow(entries: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """회계연도(약 1년) 구간 사실만 남기고, 같은 기간 말 중복은 최근 제출본으로 정리."""
    best: dict[str, dict[str, Any]] = {}
    for row in entries:
        start, end = row.get("start"), row.get("end")
        if not start or not end or row.get("val") is None:
            continue
        try:
            days = _days_between(start, end)
        except ValueError:
            continue
        if not (config.ANNUAL_DAYS_MIN <= days <= config.ANNUAL_DAYS_MAX):
            continue
        item = {
            "period_end": end,
            "period_start": start,
            "value": float(row["val"]),
            "filed": row.get("filed"),
            "form": row.get("form"),
            "accn": row.get("accn"),
            "frame": row.get("frame"),
            "fy": row.get("fy"),
            "fp": row.get("fp"),
            "duration_days": days,
        }
        prev = best.get(end)
        if prev is None or _newer(item, prev):
            best[end] = item
    return sorted(best.values(), key=lambda r: r["period_end"])


def _newer(candidate: dict[str, Any], incumbent: dict[str, Any]) -> bool:
    """최근 제출본 우선, 같은 제출본이면 1년(365일)에 가까운 구간 우선."""
    if (candidate.get("filed") or "") != (incumbent.get("filed") or ""):
        return (candidate.get("filed") or "") > (incumbent.get("filed") or "")
    return abs(candidate.get("duration_days", 365) - 365) < abs(incumbent.get("duration_days", 365) - 365)


#: 회계연도 말 잔액을 '연간 공시'로 인정하는 서식.
ANNUAL_FORMS: tuple[str, ...] = ("10-K", "10-K/A")


def _pick_instant_row(items: list[dict[str, Any]]) -> dict[str, Any]:
    """같은 기간 말 잔액이 여러 공시에 실렸을 때 그 한 행을 고른다.

    ① 값은 **가장 최근 제출본**을 쓴다(재작성·재분류를 반영한다).
    ② 그 값과 **같은 값**을 연간 공시(10-K·10-K/A)가 싣고 있으면 그 행의 계보를 쓴다(값 불변).
       분기 10-Q 는 비교 열에 직전 회계연도 말 잔액을 같은 값으로 다시 싣는다. 값이 같다면
       연간 공시가 그 기간의 원공시이므로 접수번호·서식도 연간 공시에서 가져온다
       (2단계 Dot 검수 지적 2: 연간 현금 300 의 출처가 180 을 담은 10-Q 로 바뀌는 경로 차단).
    ③ 값이 다르면(재작성·재분류) 최근 제출본의 값과 **그 행의** 계보를 그대로 쓴다. 값과 출처는
       언제나 같은 행에서만 온다.
    """
    ranked = sorted(items, key=lambda r: (r.get("filed") or "", r.get("accn") or ""))
    chosen = ranked[-1]
    if (chosen.get("form") or "") not in ANNUAL_FORMS:
        same_value = [row for row in ranked
                      if (row.get("form") or "") in ANNUAL_FORMS
                      and float(row.get("value") or 0) == float(chosen.get("value") or 0)]
        if same_value:
            chosen = same_value[-1]
    return chosen


def _annual_instant(entries: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """회계연도 말(과 분기 말) 잔액 사실을 기간별로 하나씩 고른다(값·출처 같은 행).

    같은 ``end`` 에 여러 공시가 실린 값이 있으면 ``_pick_instant_row`` 로 하나만 남긴다.
    남은 행의 ``value``·``period_end``·``filed``·``form``·``accn`` 은 모두 그 한 행에서 온다.
    """
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in entries:
        end = row.get("end")
        if not end or row.get("val") is None or row.get("start"):
            continue
        grouped.setdefault(end, []).append({
            "period_end": end,
            "value": float(row["val"]),
            "filed": row.get("filed"),
            "form": row.get("form"),
            "accn": row.get("accn"),
            "frame": row.get("frame"),
            "fy": row.get("fy"),
            "fp": row.get("fp"),
        })
    return sorted((_pick_instant_row(items) for items in grouped.values()),
                  key=lambda r: r["period_end"])


def _unit_entries(gaap: dict[str, Any], tag: str, unit: str) -> list[dict[str, Any]] | None:
    node = gaap.get(tag)
    if not isinstance(node, dict):
        return None
    units = node.get("units") or {}
    if unit in units:
        return units[unit]
    # 통화 단위가 다르게 표기된 경우(USD만 허용)
    for name, rows in units.items():
        if name.upper() == unit.upper():
            return rows
    return None


def _freshness_cutoff(latest: str, tolerance_days: int) -> str:
    return (dt.date.fromisoformat(latest) - dt.timedelta(days=tolerance_days)).isoformat()


def _is_continuous(series: list[dict[str, Any]], max_gap_days: int = 800) -> bool:
    """최근 구간에 **두 해 이상 빈 구간(> 800일)** 이 없는 시계열인지.

    같은 태그를 중간에 끊었다 다시 쓰는 기업(예: CAT ``NetIncomeLoss`` — 2010 년 뒤 2021 년에 재등장)
    이 있다. 이런 시계열은 최신성은 갖추었지만 다년 평균·추세의 기저가 비어 있어,
    개념 우선순위만으로 선택하면 10년 창이 2007~2010 + 2021~2025 처럼 뒤섞인다.
    한 해 결번(최대 731일)은 허용하고, 두 해 이상 빠지면 교체된 태그로 본다.
    """
    rows = series[-config.MAX_YEARS:]
    for prev, cur in zip(rows, rows[1:]):
        try:
            gap = _days_between(prev["period_end"], cur["period_end"])
        except ValueError:
            return False
        if gap > max_gap_days:
            return False
    return True


def _choose_candidate(candidates: list[dict[str, Any]], min_points: int,
                      tolerance_days: int, *, prefer: str = "preference") -> dict[str, Any]:
    """① 최신 시점이 가장 앞선 태그군(신선도) → ② 연속 시계열 → ③ 개념 우선순위/기간 수 → ④ 점수.

    개념 우선순위가 최신성보다 뒤에 서면, 더 이상 쓰지 않는 광범위 태그(예: 세전이익)가
    연차 점수가 많다는 이유만으로 우선 개념(영업이익)을 덮어쓴다. 반대로 후보 순서만 쓰면
    태그 교체 뒤 끊긴 옛 태그가 선택된다. 그래서 **최신 시점이 같은(±tolerance) 태그 중에서만**
    개념 우선순위를 적용하고, 그 전에 중간에 두 해 이상 빠진 시계열은 후보에서 밀어낸다.

    ``prefer`` 는 신선도가 같은 후보들 사이의 순서다.
    * ``"preference"`` — ``select_series(kind="flow")`` 용. 개념이 다르면 값의 의미가 달라지므로
      (영업이익 vs 세전이익) 선언된 후보 순서를 우선한다.
    * ``"coverage"`` — 잔액(``kind="instant"``) 용. 개념 차이는 작고(자기자본 vs 지배주주지분),
      **몇 년치가 있는지**가 다년 정렬에 더 중요하므로 기간 수가 많은 쪽을 먼저 본다.
    """
    latest_max = max(c["latest"] for c in candidates)
    cutoff = _freshness_cutoff(latest_max, tolerance_days)
    fresh = [c for c in candidates if c["latest"] >= cutoff]
    rich = [c for c in fresh if c["points"] >= min_points] or fresh
    continuous = [c for c in rich if c.get("continuous", True)]
    pool = continuous or rich
    if prefer == "coverage":
        return max(pool, key=lambda c: (c["points"], c["preference"], c["latest"]))
    return max(pool, key=lambda c: (c["preference"], c["points"], c["latest"]))


def select_series(
    gaap: dict[str, Any],
    tags: Iterable[str],
    unit: str,
    kind: str,
    *,
    min_points: int = 3,
    limit: int | None = config.MAX_YEARS,
    freshness_tolerance_days: int | None = None,
) -> dict[str, Any]:
    """태그 후보 중 **가장 최근 연차까지 이어지면서 개념 우선순위가 앞선** 시계열을 고른다.

    기업은 XBRL 태그를 바꾸기도 한다(예: 매출 태그 교체). 후보를 순서대로 첫 번째로
    만족하는 태그를 쓰면 옛 태그에서 시계열이 끊긴 채 남는다. 그래서
    ① 최신 회계연도가 가장 최신인 태그군만 남기고(±``CONCEPT_FRESHNESS_TOLERANCE_DAYS``),
    ② 그 안에서 후보 순서(개념 우선순위) → ③ 연차 점수 순으로 고른다.

    이 순서가 중요한 이유: ``OperatingIncomeLoss`` 와 세전이익 태그가 **같은 최신 연도**까지
    있을 때 연차 점수가 많다는 이유로 세전이익이 선택되면 영업이익·OPM·EV/EBIT 가 전부
    세전이익 기준으로 계산된다(예: LOW). 신선도가 같은 후보에서는 선언된 개념 순서가 이긴다.
    선택 이유는 ``tag_attempts`` 에 남긴다.
    """
    attempts: list[str] = []
    candidates: list[dict[str, Any]] = []
    tolerance = (config.CONCEPT_FRESHNESS_TOLERANCE_DAYS
                 if freshness_tolerance_days is None else freshness_tolerance_days)
    for index, tag in enumerate(tags):
        entries = _unit_entries(gaap, tag, unit)
        if not entries:
            attempts.append(f"{tag}:absent")
            continue
        series = _annual_flow(entries) if kind == "flow" else _annual_instant(entries)
        attempts.append(f"{tag}:{len(series)}")
        if not series:
            continue
        full = series[-limit:] if limit else series
        candidates.append({
            "tag": tag,
            "unit": unit,
            "annual": full,
            "latest": series[-1]["period_end"],
            "points": len(series),
            "preference": -index,
            "continuous": _is_continuous(series),
            "status": "ok",
        })

    if not candidates:
        return {"tag": None, "unit": unit, "annual": [], "tag_attempts": attempts,
                "status": "unavailable"}

    chosen = _choose_candidate(candidates, min_points, tolerance,
                               prefer="coverage" if kind == "instant" else "preference")
    return {k: chosen[k] for k in ("tag", "unit", "annual", "status")} | {"tag_attempts": attempts}

# ---------------------------------------------------------------------------
# TTM (최신 10-Q 기반) — 가능할 때만
# ---------------------------------------------------------------------------
def quarter_end_dates(entries: list[dict[str, Any]]) -> list[str]:
    """90일(±20) 구간 사실에서 뽑은 분기 종료일 전체 목록(오름차순)."""
    found: set[str] = set()
    for row in entries:
        start, end = row.get("start"), row.get("end")
        if not start or not end or row.get("val") is None:
            continue
        try:
            days = _days_between(start, end)
        except ValueError:
            continue
        if 80 <= days <= 100:
            found.add(end)
    return sorted(found)


def _quarter_ends(entries: list[dict[str, Any]], end_date: str,
                  lookback_days: int = 380) -> list[str]:
    """TTM 구간 안에서 확인되는 분기 종료일 목록(오름차순)."""
    end = dt.date.fromisoformat(end_date)
    found: set[str] = set()
    for row in entries:
        start, e = row.get("start"), row.get("end")
        if not start or not e or row.get("val") is None:
            continue
        try:
            days = _days_between(start, e)
            gap = (end - dt.date.fromisoformat(e)).days
        except ValueError:
            continue
        if 80 <= days <= 100 and -10 <= gap <= lookback_days:
            found.add(e)
    return sorted(found)


def compute_ttm(gaap: dict[str, Any], tag: str | None, unit: str,
                annual: list[dict[str, Any]]) -> dict[str, Any]:
    """TTM = 직전 회계연도 + 최신 YTD − 전년 동기 YTD.

    최신 10-Q 의 누적(YTD) 기간이 1년에 가까우면 그 값을 그대로 쓴다.
    전년 동기 YTD 가 없으면 계산하지 않고 사유를 남긴다(추정 금지).

    ``basis_type`` 은 ``TTM_PLUS_10K``(10-Q 누적치로 TTM 구성) 또는
    ``10K_ONLY``(10-K 확정 연차만) 이고, ``ttm_quarters`` 는 합산 구간 안에서
    확인된 분기 종료일 목록이다.
    """
    if not tag:
        return {"status": "unavailable", "reason": "no_tag", "value": None,
                "basis_type": None, "ttm_quarters": []}
    entries = _unit_entries(gaap, tag, unit) or []

    ytd_candidates: list[dict[str, Any]] = []
    for row in entries:
        start, end = row.get("start"), row.get("end")
        if not start or not end or row.get("val") is None:
            continue
        if row.get("form") not in ("10-Q", "10-Q/A"):
            continue
        try:
            days = _days_between(start, end)
        except ValueError:
            continue
        if days < 60:
            continue
        ytd_candidates.append({**row, "duration_days": days})

    if not ytd_candidates:
        if annual:
            last = annual[-1]
            return {"status": "ok", "value": last["value"], "period_end": last["period_end"],
                    "method": "latest_fiscal_year", "period_start": last.get("period_start"),
                    "tag": tag, "unit": unit, "filed": last.get("filed"), "form": last.get("form"),
                    "accn": last.get("accn"), "frame": last.get("frame"),
                    "basis_type": "10K_ONLY",
                    "ttm_quarters": _quarter_ends(entries, last["period_end"]),
                    "note": "10-Q YTD 데이터 없음 — 최근 회계연도 확정치 사용"}
        return {"status": "unavailable", "reason": "no_quarterly_data", "value": None,
                "basis_type": None, "ttm_quarters": []}

    latest = max(ytd_candidates, key=lambda r: (r["end"], r.get("filed") or ""))
    # 최근 10-K 가 최신 10-Q 보다 같거나 최신이면 확정 연차를 그대로 TTM 으로 쓴다.
    if annual and annual[-1]["period_end"] >= latest["end"]:
        last = annual[-1]
        return {"status": "ok", "value": last["value"], "period_end": last["period_end"],
                "period_start": last.get("period_start"), "method": "latest_fiscal_year",
                "tag": tag, "unit": unit, "filed": last.get("filed"), "form": last.get("form"),
                "accn": last.get("accn"), "frame": last.get("frame"),
                "basis_type": "10K_ONLY",
                "ttm_quarters": _quarter_ends(entries, last["period_end"]),
                "note": "최근 10-K 가 최신 10-Q 이후 — 최근 확정 회계연도를 TTM 으로 사용"}

    if latest["duration_days"] >= config.ANNUAL_DAYS_MIN:
        return {"status": "ok", "value": float(latest["val"]), "period_end": latest["end"],
                "period_start": latest["start"], "method": "ytd_annual",
                "tag": tag, "unit": unit, "filed": latest.get("filed"), "form": latest.get("form"),
                "accn": latest.get("accn"), "frame": latest.get("frame"),
                "basis_type": "10K_ONLY",
                "ttm_quarters": _quarter_ends(entries, latest["end"])}

    # 전년 동기: 같은 길이(±15일)의 YTD, 끝나는 날이 약 1년 전
    prior = None
    for row in ytd_candidates:
        if abs(row["duration_days"] - latest["duration_days"]) > 15:
            continue
        gap = (dt.date.fromisoformat(latest["end"]) - dt.date.fromisoformat(row["end"])).days
        if 355 <= gap <= 380:
            if prior is None or row["end"] > prior["end"]:
                prior = row
    if prior is None:
        return {"status": "unavailable", "reason": "no_prior_year_ytd", "value": None,
                "period_end": latest["end"], "basis_type": None, "ttm_quarters": []}

    # 직전 회계연도 확정치: YTD 시작 직전에 끝난 연차
    fy = None
    for row in annual:
        # 회계연도 말과 YTD 시작일은 같거나 하루 앞선다(다음 분기 시작일 기준).
        gap = (dt.date.fromisoformat(row["period_end"]) - dt.date.fromisoformat(latest["start"])).days
        if -12 <= gap <= 12:
            fy = row
            break
    if fy is None:
        return {"status": "unavailable", "reason": "no_preceding_fiscal_year", "value": None,
                "period_end": latest["end"], "basis_type": None, "ttm_quarters": []}

    value = float(fy["value"]) + float(latest["val"]) - float(prior["val"])
    return {
        "status": "ok",
        "value": value,
        "period_end": latest["end"],
        "period_start": latest["start"],
        "method": "fy_plus_ytd_minus_prior_ytd",
        "basis_type": "TTM_PLUS_10K",
        "ttm_quarters": _quarter_ends(entries, latest["end"]),
        "tag": tag,
        "unit": unit,
        "filed": latest.get("filed"),
        "form": latest.get("form"),
        "accn": latest.get("accn"),
        "frame": latest.get("frame"),
        "components": {
            "fiscal_year_value": float(fy["value"]),
            "fiscal_year_end": fy["period_end"],
            "fiscal_year_filed": fy.get("filed"),
            "ytd_value": float(latest["val"]),
            "ytd_period_end": latest["end"],
            "prior_ytd_value": float(prior["val"]),
            "prior_ytd_period_end": prior["end"],
            "prior_ytd_filed": prior.get("filed"),
        },
    }


def latest_instant_series(gaap: dict[str, Any], tags: Iterable[str], unit: str = "USD",
                          *, freshness_tolerance_days: int | None = None) -> dict[str, Any]:
    """개념 우선순위를 지키면서 **가장 최근 공시된 잔액 한 점**을 고른다.

    ``select_series(kind="instant")`` 는 시계열 전체를 돌려주지만, 재무상태표 스냅샷은
    태그·기간·제출서식까지 함께 남겨야 화면에서 "이 숫자가 10-Q 인지 10-K 인지" 를 밝힐 수 있다.
    """
    tolerance = (config.CONCEPT_FRESHNESS_TOLERANCE_DAYS
                 if freshness_tolerance_days is None else freshness_tolerance_days)
    candidates: list[dict[str, Any]] = []
    for index, tag in enumerate(tags):
        entries = _unit_entries(gaap, tag, unit)
        if not entries:
            continue
        series = _annual_instant(entries)
        if not series:
            continue
        candidates.append({"tag": tag, "unit": unit, "series": series, "annual": series,
                           "latest": series[-1]["period_end"], "points": len(series),
                           "preference": -index, "continuous": _is_continuous(series),
                           "status": "ok"})
    if not candidates:
        return {"status": "unavailable", "value": None, "tag": None,
                "period_end": None, "form": None, "filed": None, "accn": None, "unit": unit}
    chosen = _choose_candidate(candidates, 1, tolerance, prefer="coverage")
    last = chosen["series"][-1]
    return {"status": "ok", "value": float(last["value"]), "tag": chosen["tag"],
            "unit": unit, "period_end": last["period_end"], "form": last.get("form"),
            "filed": last.get("filed"), "accn": last.get("accn"), "points": chosen["points"]}


def latest_instant(gaap: dict[str, Any], tags: Iterable[str], unit: str) -> dict[str, Any]:
    """가장 최근 공시된 잔액(대차대조표) 값."""
    best: dict[str, Any] | None = None
    used_tag = None
    for tag in tags:
        entries = _unit_entries(gaap, tag, unit)
        if not entries:
            continue
        series = _annual_instant(entries)
        if not series:
            continue
        candidate = {**series[-1], "tag": tag, "unit": unit}
        if best is None or candidate["period_end"] > best["period_end"]:
            best, used_tag = candidate, tag
    if best is None:
        return {"status": "unavailable", "value": None, "tag": used_tag, "accn": None}
    best.setdefault("accn", None)
    best["status"] = "ok"
    return best


# ---------------------------------------------------------------------------
# v3.3.3 P0-1: 주식수 기준일 경과(age)·다중 클래스 환산 불가 판정
# ---------------------------------------------------------------------------
_CLASS_MARKER_TOKENS = ("class", "member", "dimension", "axis", "segment")


def _share_class_markers(rows: Iterable[dict[str, Any]]) -> list[str]:
    """주식수 사실 행에 클래스·차원 표시가 있으면 그 목록을 돌려준다.

    SEC companyfacts 는 보통 비차원(non-dimensional) 사실만 담지만, 행에 클래스 구분이
    남아 있으면 그 주식수는 집계 총계가 아니라 일부 클래스(또는 차원별) 값으로 본다.
    """
    markers: set[str] = set()
    for row in rows:
        if not isinstance(row, dict):
            continue
        for key, value in row.items():
            lowered = str(key).lower()
            if any(token in lowered for token in _CLASS_MARKER_TOKENS) and value not in (None, ""):
                markers.add(f"{key}={value}")
    return sorted(markers)


def _multi_class_ambiguity(rows: list[dict[str, Any]], focus_end: str | None) -> dict[str, Any]:
    """표지 주식수가 일부 클래스만 커버하는지 판정한다(추정 금지, 근거만 기록).

    신호: ① 같은 기준일(end)에 값이 서로 다른 행이 2개 이상(클래스별 개별 기재),
          ② 행에 클래스·차원 표시가 있음(그 값은 집계 총계가 아님).
    """
    markers = _share_class_markers(rows)
    same_period = [r for r in rows if r.get("end") == focus_end] if focus_end else []
    # 같은 기준일·같은 기간(start/end) 안에서 값이 갈리면 클래스별 값이 섞인 것으로 본다.
    if same_period:
        by_key: dict[str, set[float]] = {}
        for row in same_period:
            key = f"{row.get('start') or ''}~{row.get('end') or ''}"
            by_key.setdefault(key, set()).add(float(row["val"]))
        conflicting = {k: sorted(v) for k, v in by_key.items() if len(v) > 1}
    else:
        conflicting = {}
    ambiguous = bool(markers) or bool(conflicting)
    return {
        "multi_class_ambiguous": ambiguous,
        "multi_class_evidence": {
            "class_markers": markers,
            "conflicting_values_same_period": conflicting,
            "basis": ("같은 기준일의 값이 갈리거나 클래스·차원 표시가 있는 표지 주식수는 "
                      "집계 총계로 볼 수 없음 → 시총 N/A"),
        },
    }


def evaluate_shares_age(shares_block: dict[str, Any] | None, price_date: Any,
                        max_age_days: int | None = None) -> dict[str, Any]:
    """주식수 기준일(end)이 가격 기준일보다 얼마나 오래됐는지 계산한다.

    age_days = 가격 기준일(YYYY-MM-DD) − 주식수 기준일(end). 0보다 크면 주식수가 더 오래됐다.
    age_days > MAX_SHARES_AGE_DAYS(잠정 540일) 이면 stale 로 표시한다. 값 자체는 건드리지 않는다.
    """
    limit = config.MAX_SHARES_AGE_DAYS if max_age_days is None else max_age_days
    block = shares_block or {}
    period_end = block.get("period_end")
    out: dict[str, Any] = {
        "price_date": str(price_date)[:10] if price_date else None,
        "shares_period_end": period_end,
        "age_days": None,
        "max_shares_age_days": limit,
        "stale": False,
        "basis": "age_days = 가격 기준일 − 주식수 기준일(end) (일); 초과 시 시총 N/A",
    }
    if not price_date or not period_end:
        return out
    try:
        price_day = dt.date.fromisoformat(str(price_date)[:10])
        shares_day = dt.date.fromisoformat(str(period_end)[:10])
    except ValueError:
        return out
    age_days = (price_day - shares_day).days
    out["age_days"] = age_days
    out["stale"] = age_days > limit
    if out["stale"]:
        out["stale_reason"] = "stale_shares"
    return out


def latest_reported_shares(gaap: dict[str, Any], tags: Iterable[str],
                           unit: str = "shares",
                           *, price_date: Any = None,
                           max_age_days: int | None = None) -> dict[str, Any]:
    """가장 최근 공시된 가중평균 희석주식수(분기/누적/연차 중 최신·최장 구간).

    ``price_date`` 를 주면 기준일 경과(age)를 함께 판정하고, 같은 기간 값이 갈리거나
    클래스 표시가 있으면 다중 클래스 환산 불가로 표시한다(시총 계산에서 거부됨).
    """
    best: dict[str, Any] | None = None
    chosen_entries: list[dict[str, Any]] = []
    for tag in tags:
        entries = _unit_entries(gaap, tag, unit)
        for row in entries or []:
            if row.get("val") is None or not row.get("end"):
                continue
            try:
                duration = (_days_between(row["start"], row["end"])
                            if row.get("start") else 0)
            except ValueError:
                duration = 0
            candidate = {
                "value": float(row["val"]),
                "period_end": row["end"],
                "period_start": row.get("start"),
                "filed": row.get("filed"),
                "form": row.get("form"),
                "accn": row.get("accn"),
                "duration_days": duration,
                "tag": tag,
                "unit": unit,
            }
            key = (candidate["period_end"], candidate.get("filed") or "", duration)
            if best is None or key > (best["period_end"], best.get("filed") or "", best["duration_days"]):
                best = candidate
                chosen_entries = list(entries or [])
    if best is None:
        return {"status": "unavailable", "value": None, "accn": None}
    best["status"] = "ok"
    focus_start = best.get("period_start")
    focus_rows = [r for r in chosen_entries
                  if r.get("end") == best["period_end"]
                  and (r.get("start") or None) == (focus_start or None)
                  and r.get("val") is not None]
    best.update(_multi_class_ambiguity(focus_rows, best["period_end"]))
    if price_date is not None:
        best.update(evaluate_shares_age(best, price_date, max_age_days))
    return best


def cover_shares_outstanding(companyfacts: dict[str, Any],
                             *, price_date: Any = None,
                             max_age_days: int | None = None) -> dict[str, Any]:
    """dei:EntityCommonStockSharesOutstanding — 표지에 적힌 발행주식수(최신).

    표지 발행주식수는 클래스별로만 적힌 경우가 있어(예: Visa 2010년 Class A만) 최신 값이
    오래됐거나 같은 기준일 값이 갈리면 집계 주식수로 쓰지 않는다. ``price_date`` 를 주면
    기준일 경과(age)를 함께 판정한다.
    """
    dei = (companyfacts.get("facts") or {}).get("dei") or {}
    node = dei.get("EntityCommonStockSharesOutstanding")
    if not isinstance(node, dict):
        return {"status": "unavailable", "value": None}
    entries = (node.get("units") or {}).get("shares") or []
    rows = [r for r in entries if r.get("val") is not None and r.get("end")]
    if not rows:
        return {"status": "unavailable", "value": None}
    latest = max(rows, key=lambda r: (r["end"], r.get("filed") or ""))
    result = {"status": "ok", "value": float(latest["val"]), "period_end": latest["end"],
              "filed": latest.get("filed"), "form": latest.get("form"),
              "accn": latest.get("accn"),
              "tag": "dei:EntityCommonStockSharesOutstanding",
              "row_count": len(rows)}
    result.update(_multi_class_ambiguity(rows, latest["end"]))
    if price_date is not None:
        result.update(evaluate_shares_age(result, price_date, max_age_days))
    return result


# ---------------------------------------------------------------------------
# as_of 시간축 — 공시 제출일(filed) 필터
# ---------------------------------------------------------------------------
def filter_companyfacts_by_filed(companyfacts: dict[str, Any],
                                 as_of: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """`as_of` 시점에 **실제로 제출돼 있던 사실만** 남긴 companyfacts 사본.

    SEC companyfacts 의 모든 사실에는 제출일 ``filed`` 가 붙는다. ``filed > as_of`` 인 행을
    버리면 그 날짜에 투자자가 볼 수 있었던 데이터만으로 시계열·TTM·게이트·점수를 다시 계산할 수
    있다(look-ahead bias 제거).

    같은 기간(``end``)에 여러 제출본이 남아 있으면 정정공시(10-K/A·10-Q/A)도 후보에 남고,
    이후 단계의 ``_annual_flow``/``_annual_instant`` 가 **남은 행 중 가장 늦은 ``filed``** 를 고른다
    (원본 제출 → 정정 순서를 그대로 재현).

    ``filed`` 가 없는 행은 그 시점에 공시됐음을 증명할 수 없으므로 버린다(추정 금지).
    원본 payload 는 건드리지 않고 필요한 구조만 새로 만든다.
    """
    kept = dropped = undated = 0
    facts_out: dict[str, Any] = {}
    for namespace, tags in (companyfacts.get("facts") or {}).items():
        if not isinstance(tags, dict):
            continue
        tags_out: dict[str, Any] = {}
        for tag, node in tags.items():
            if not isinstance(node, dict):
                continue
            units_in = node.get("units") or {}
            units_out: dict[str, Any] = {}
            for unit, rows in units_in.items():
                kept_rows: list[dict[str, Any]] = []
                for row in rows or []:
                    filed = row.get("filed") if isinstance(row, dict) else None
                    if not filed:
                        undated += 1
                        continue
                    if filed > as_of:
                        dropped += 1
                        continue
                    kept_rows.append(row)
                kept += len(kept_rows)
                if kept_rows:
                    units_out[unit] = kept_rows
            if units_out:
                tags_out[tag] = {**node, "units": units_out}
        if tags_out:
            facts_out[namespace] = tags_out
    filtered = {**companyfacts, "facts": facts_out}
    stats = {
        "as_of": as_of,
        "basis": "SEC companyfacts 의 filed(제출일) <= as_of 인 사실만 사용",
        "facts_kept": kept,
        "facts_dropped_after_as_of": dropped,
        "facts_dropped_without_filed": undated,
        "namespaces": sorted(facts_out),
    }
    return filtered, stats


@dataclass
class CompanyFacts:
    ticker: str
    cik: int
    entity_name: str
    gaap: dict[str, Any]
    companyfacts: dict[str, Any]
    status: dict[str, Any]
    fetched_at: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


# SEC Form 8-K12B, Rule 12g-3(a), effective 2026-07-01.
# Not inferred from a shared ticker or company name.
XOM_SUCCESSION = {
    "predecessor": 34088, "successor": 2115436, "effective": "2026-07-01",
    "source": "https://www.sec.gov/Archives/edgar/data/2115436/000119312526291990/d71068d8k12b.htm",
}


def filing_cik_at(ticker: str, cik: int, as_of: str | None) -> int:
    if (ticker.upper() == "XOM" and cik == XOM_SUCCESSION["successor"]
            and as_of and as_of < XOM_SUCCESSION["effective"]):
        return XOM_SUCCESSION["predecessor"]
    return cik


def load_company_facts(ticker: str, *, refresh: bool = False,
                       force_cache_only: bool = False,
                       as_of: str | None = None) -> tuple[CompanyFacts | None, dict[str, Any]]:
    """티커 → companyfacts. 매핑 실패·조회 실패는 (None, status) 로 돌려준다.

    ``as_of``(YYYY-MM-DD)를 주면 원본은 그대로 캐시하고, 반환하는 facts 만
    ``filed <= as_of`` 로 자른 사본으로 바꾼다(캐시 파일에는 필터 결과를 쓰지 않는다).
    """
    info, universe_status = resolve_ticker(ticker, refresh=False)
    if info is None:
        return None, {
            "api_status": "error",
            "source": "SEC EDGAR company_tickers.json",
            "source_url": config.SEC_TICKERS_URL,
            "fetched_at": universe_status.get("fetched_at"),
            "observed_at": now_iso(),
            "is_delayed": False,
            "error": f"unknown ticker: {ticker}",
        }
    cik = filing_cik_at(ticker, info["cik"], as_of)
    return _load_facts_for_cik(ticker, cik, info.get("title") if cik == info["cik"] else None,
                              refresh=refresh, force_cache_only=force_cache_only, as_of=as_of)


def _load_facts_for_cik(ticker, cik, title=None, *, refresh=False, force_cache_only=False, as_of=None):
    cache_file = config.FACTS_CACHE_DIR / f"CIK{cik:010d}.json"
    result = fetch_json_cached(
        config.SEC_FACTS_URL.format(cik=cik), cache_file, config.TTL_COMPANY_FACTS,
        "SEC EDGAR XBRL companyfacts (data.sec.gov)", refresh=refresh,
        force_cache_only=force_cache_only,
    )
    if not isinstance(result.payload, dict) or "facts" not in result.payload:
        return None, result.status_block()
    payload = result.payload
    status = result.status_block()
    if ticker.upper() == "XOM" and str(payload.get("cik", "")).lstrip("0") != str(cik):
        return None, {**status, "api_status": "error", "error": "companyfacts CIK mismatch"}
    if as_of:
        payload, filter_stats = filter_companyfacts_by_filed(payload, as_of)
        status = {**status, "filed_cutoff": as_of, "as_of_filter": filter_stats}
    gaap = (payload.get("facts") or {}).get("us-gaap") or {}
    facts = CompanyFacts(
        ticker=ticker.upper(),
        cik=cik,
        entity_name=title or payload.get("entityName") or ticker.upper(),
        gaap=gaap,
        companyfacts=payload,
        status=status,
        fetched_at=result.fetched_at,
        extra={"as_of": as_of} if as_of else {},
    )
    return facts, status
