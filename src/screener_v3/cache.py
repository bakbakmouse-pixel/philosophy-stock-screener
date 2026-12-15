"""분석·스캔 결과 캐시 (메모리 + 디스크, TTL).

재무 데이터는 자주 바뀌지 않고(분기), 시세는 자주 바뀐다. 그래서
`analyze` 결과는 6시간, 유니버스 스캔 결과는 30분 캐시하고
``?refresh=true`` 로 강제 갱신한다.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import threading
import time
from pathlib import Path
from typing import Any

from . import config

_lock = threading.Lock()


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _parse(value: str | None) -> dt.datetime | None:
    if not value:
        return None
    try:
        stamp = dt.datetime.fromisoformat(value)
    except ValueError:
        return None
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=dt.timezone.utc)


class DiskCache:
    """JSON 파일 캐시. 손상된 파일은 없는 것으로 취급한다."""

    def __init__(self, directory: Path):
        self.directory = Path(directory)
        self._memory: dict[str, dict[str, Any]] = {}

    def _path(self, key: str) -> Path:
        safe = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in key)
        return self.directory / f"{safe}.json"

    def get(self, key: str, ttl: int) -> dict[str, Any] | None:
        with _lock:
            hit = self._memory.get(key)
        if hit is not None:
            stamp = _parse(hit.get("generated_at"))
            if stamp and (_now() - stamp).total_seconds() < ttl:
                return {**hit, "cached": True}
        path = self._path(key)
        if not path.exists():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001
            return None
        stamp = _parse(payload.get("generated_at"))
        if stamp is None or (_now() - stamp).total_seconds() >= ttl:
            return None
        with _lock:
            self._memory[key] = payload
        return {**payload, "cached": True}

    def set(self, key: str, payload: dict[str, Any]) -> None:
        stamped = {**payload, "generated_at": payload.get("generated_at") or _now().isoformat(timespec="seconds")}
        with _lock:
            self._memory[key] = stamped
        path = self._path(key)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(json.dumps(stamped, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, path)
        except Exception:  # noqa: BLE001 - 캐시 쓰기 실패는 응답을 막지 않는다
            pass

    def age_seconds(self, key: str) -> float | None:
        path = self._path(key)
        if not path.exists():
            return None
        return max(0.0, time.time() - path.stat().st_mtime)

    def clear(self) -> None:
        with _lock:
            self._memory.clear()


analyze_cache = DiskCache(config.ANALYZE_CACHE_DIR)
screen_cache = DiskCache(config.SCREEN_CACHE_DIR)
