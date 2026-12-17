#!/usr/bin/env python3
"""2단계 재현 번들 생성 — Dot 이 URL 하나로 받아 검증할 수 있는 고정 입력·결과 zip.

저장소에 커밋된 `docs/reviews/repro_stage2/`(결과·체크섬·감사)와
저장소에 커밋하지 않는 고정 입력(`data/v3/cache/company_tickers.json`,
`data/v3/cache/companyfacts/CIK*.json` 50개, `out/v3_3_screen.json`, `out/v3_3_analyze_HD.json`)을
한 zip 으로 묶고, 묶은 뒤 **다시 계산한 SHA256** 으로 체크섬 목록을 만든다.
네트워크 요청은 0건이다(이미 있는 파일만 복사·검증).

실행 예
  cd <체크아웃> && PYTHONPATH=src python3 scripts/build_stage2_repro_bundle.py \
    --bundle-dir /tmp/stage2-repro --zip /workspace/downloads/stage2-repro.zip
"""
import argparse
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

REPRO_DOCS = Path("docs/reviews/repro_stage2")
FACTS = "data/v3/cache/companyfacts"
TICKER_INDEX = "data/v3/cache/company_tickers.json"
SCREEN_INPUTS = ("out/v3_3_screen.json", "out/v3_3_analyze_HD.json")
SCRIPTS = ("scripts/replay_frozen_inputs_stage2.py", "scripts/audit_stage2_company_identity.py")


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_checksums(path: Path) -> list[tuple[str, str, int | None]]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        parts = line.split()
        if len(parts) < 2:
            continue
        rows.append((parts[0], parts[1], int(parts[2]) if len(parts) > 2 else None))
    return rows


def copy(repo: Path, source: str, bundle: Path, target: str) -> Path:
    src = repo / source
    if not src.exists():
        raise SystemExit(f"missing input: {source}")
    out = bundle / target
    out.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, out)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--repo-root", type=Path, default=Path("."))
    ap.add_argument("--bundle-dir", type=Path, required=True)
    ap.add_argument("--zip", type=Path, required=True)
    ap.add_argument("--baseline-sha", default="de7dfcf66854e723086b738d02c3e87c3c4c4d8")
    args = ap.parse_args()
    repo = args.repo_root.resolve()
    bundle = args.bundle_dir.resolve()

    if bundle.exists():
        shutil.rmtree(bundle)
    bundle.mkdir(parents=True)

    # 1) 저장소에 커밋된 재현 문서·결과·체크섬
    for src in sorted((repo / REPRO_DOCS).rglob("*")):
        if src.is_file() and src.name != "SHA256SUMS.txt":
            copy(repo, str(src.relative_to(repo)), bundle, str(src.relative_to(repo / REPRO_DOCS)))
    # 2) 고정 입력(커밋하지 않는 캐시) — 경로는 저장소 구조 그대로
    copy(repo, TICKER_INDEX, bundle, TICKER_INDEX)
    for name in SCREEN_INPUTS:
        copy(repo, name, bundle, name)
    facts = sorted((repo / FACTS).glob("CIK*.json"))
    facts = [path for path in facts if not path.name.endswith(".meta.json")]
    if len(facts) != 50:
        raise SystemExit(f"expected 50 companyfacts files, found {len(facts)}")
    for path in facts:
        copy(repo, str(path.relative_to(repo)), bundle, f"{FACTS}/{path.name}")
    # 3) 러너 스크립트
    for name in SCRIPTS:
        copy(repo, name, bundle, name)

    # 4) 체크섬 재계산 — 목록 파일이 가리키는 파일이 실제로 같은지 확인한다.
    verified = {"input_checksums.txt": 0, "companyfacts_checksums.txt": 0}
    for name in verified:
        listing = bundle / name
        if not listing.exists():
            raise SystemExit(f"missing checksum list: {name}")
        for digest, source, size in read_checksums(listing):
            target = bundle / source
            actual = sha256(target)
            if actual != digest:
                raise SystemExit(f"SHA256 mismatch: {source} (expected {digest}, got {actual})")
            if size is not None and target.stat().st_size != size:
                raise SystemExit(f"size mismatch: {source}")
            verified[name] += 1

    # 5) 번들 전체 SHA256SUMS.txt (자기 자신 제외)
    lines = []
    for path in sorted(bundle.rglob("*")):
        if path.is_file() and path.name != "SHA256SUMS.txt":
            lines.append(f"{sha256(path)}  {path.relative_to(bundle).as_posix()}")
    (bundle / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 6) zip (번들 루트 기준 상대경로, 재현 가능한 순서)
    args.zip.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(args.zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(bundle.rglob("*")):
            if path.is_file():
                archive.write(path, path.relative_to(bundle).as_posix())
        archive.writestr("ZIP_CONTENTS.json", json.dumps({
            "files": len(lines) + 1,
            "verified_checksums": verified,
            "baseline_sha": args.baseline_sha,
            "zip_name": args.zip.name,
        }, ensure_ascii=False, indent=2) + "\n")

    summary = {
        "bundle_dir": str(bundle),
        "zip": str(args.zip),
        "zip_bytes": args.zip.stat().st_size,
        "zip_sha256": sha256(args.zip),
        "files": len(lines) + 1,
        "verified_checksums": verified,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
