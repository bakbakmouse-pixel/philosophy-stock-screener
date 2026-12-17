"""512MB 파일 한도 때문에 여러 조각(part_*.bin)으로 나눠 받은 zip 을 하나의 seekable 파일처럼 읽는다."""
from __future__ import annotations

import os


class MultiFile:
    def __init__(self, paths):
        self.paths = list(paths)
        self.sizes = [os.path.getsize(p) for p in self.paths]
        self.starts = []
        acc = 0
        for s in self.sizes:
            self.starts.append(acc)
            acc += s
        self.total = acc
        self._pos = 0
        self._fh = [None] * len(self.paths)

    def _handle(self, idx):
        if self._fh[idx] is None:
            self._fh[idx] = open(self.paths[idx], "rb")
        return self._fh[idx]

    def _locate(self, pos):
        for i in range(len(self.paths) - 1, -1, -1):
            if pos >= self.starts[i]:
                return i, pos - self.starts[i]
        return 0, pos

    def read(self, n=-1):
        if n is None or n < 0:
            n = self.total - self._pos
        out = []
        remaining = n
        while remaining > 0 and self._pos < self.total:
            i, off = self._locate(self._pos)
            f = self._handle(i)
            f.seek(off)
            take = min(remaining, self.sizes[i] - off)
            chunk = f.read(take)
            if not chunk:
                break
            out.append(chunk)
            self._pos += len(chunk)
            remaining -= len(chunk)
        return b"".join(out)

    def seek(self, pos, whence=0):
        if whence == 0:
            self._pos = pos
        elif whence == 1:
            self._pos += pos
        elif whence == 2:
            self._pos = self.total + pos
        return self._pos

    def tell(self):
        return self._pos

    def seekable(self):
        return True

    def close(self):
        for f in self._fh:
            if f:
                f.close()
        self._fh = [None] * len(self.paths)


def open_multi(directory, pattern="part_", count=4):
    paths = [os.path.join(directory, f"{pattern}{i}.bin") for i in range(count)]
    return MultiFile(paths)
