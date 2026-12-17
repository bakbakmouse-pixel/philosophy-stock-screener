#!/usr/bin/env python3
"""재현 번들 체크섬 대조 — 네트워크 0. 받은 파일이 그때 쓴 파일과 같은지 확인한다.

사용
  cd repro            # zip 을 푼 디렉터리 (또는 저장소의 docs/reviews/repro_stage2)
  python3 verify_checksums.py [--root .]

확인하는 것
  1. `input_checksums.txt` 3줄(가격·금리·티커 색인) — SHA256 재계산
  2. `companyfacts_checksums.txt` 50줄(Company Facts) — SHA256 + 바이트 크기 재계산
  3. (zip 안에 있으면) `SHA256SUMS.txt` — 번들 모든 파일

경로는 체크섬 목록에 적힌 그대로(저장소 구조 기준) 찾는다. 하나라도 다르면 exit 1.
"""
import argparse
import hashlib
import pathlib
import sys


def sha256(path: pathlib.Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def check(listing: pathlib.Path, root: pathlib.Path, *, with_size: bool) -> tuple[int, list[str]]:
    if not listing.exists():
        return 0, [f"missing list: {listing}"]
    checked, problems = 0, []
    for line in listing.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        digest, relative = parts[0], parts[1]
        expected_size = int(parts[2]) if with_size and len(parts) > 2 else None
        target = root / relative
        if not target.exists():
            problems.append(f"missing: {relative}")
            continue
        actual = sha256(target)
        if actual != digest:
            problems.append(f"sha256: {relative} expected {digest} got {actual}")
        elif expected_size is not None and target.stat().st_size != expected_size:
            problems.append(f"size: {relative} expected {expected_size} got {target.stat().st_size}")
        else:
            checked += 1
    return checked, problems


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=pathlib.Path, default=pathlib.Path("."))
    args = ap.parse_args()
    root = args.root
    results = {
        "input_checksums.txt": check(root / "input_checksums.txt", root, with_size=False),
        "companyfacts_checksums.txt": check(root / "companyfacts_checksums.txt", root,
                                            with_size=True),
        "SHA256SUMS.txt": check(root / "SHA256SUMS.txt", root, with_size=False),
    }
    problems: list[str] = []
    total = 0
    for name, (checked, issues) in results.items():
        total += checked
        problems += [f"{name}: {issue}" for issue in issues]
        print(f"{name:28s} {checked:3d} files checked, {len(issues)} problems")
    if problems:
        print("\n".join(problems))
        return 1
    print(f"OK — {total} checksums verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
