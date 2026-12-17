# 2단계 재현 번들 (고정 입력 · 전후 결과 · 체크섬)

이 폴더는 **2단계 PASS 신뢰성**(브랜치 `stage2/pass-reliability-oe-na`, 기준 SHA `34a166d`)의
**50종목 고정 입력과 전후 실행 결과**를 그대로 공유하기 위한 것이다. 입력을 다시 모으거나
SEC 에 실시간 조회하지 않는다 — 여기 있는 파일이 2026-12-15 판정에 실제로 쓰인 바이트 그대로다.

- 코드 SHA = **이 폴더를 포함한 커밋**(아래 재현 명령의 `git checkout` 값).
- 릴리스 자산(입력 50종목 포함 zip): 태그 **`stage2-repro-34a166d`**
  → `https://github.com/bakbakmouse-pixel/philosophy-stock-screener/releases/download/stage2-repro-34a166d/stage2-repro-34a166d.zip`
- 표기: **원문확인**(파일·출력 직접 확인) · **계산**(실행해 산출) · **미확인**

## 1. 구성

| 파일 | 내용 | 저장소 커밋 |
|---|---|---|
| `replay_50_before_de7dfcf.json` | 수정 전(`de7dfcf`) 50종목 실행 결과(50행 전부) | 커밋됨 |
| `replay_50_after_final.json` | 최종 코드 50종목 실행 결과(50행 전부) | 커밋됨 |
| `replay_rowdiff_de7dfcf_vs_final.json` | 위 두 결과의 행 단위 비교(변경 필드 0) | 커밋됨 |
| `hd_low_company_identity_audit.json` | 실제 캐시(HD·LOW)에 **가상** 유지투자 근거를 넣어 회사 일치 검증을 확인한 감사 | 커밋됨 |
| `evidence/*.json` | 위 감사의 **가상** 근거 입력 5종(회사별 키·최상위 목록·records 단독·CIK/티커 불일치) | 커밋됨 |
| `input_checksums.txt` | 가격·금리·티커 색인 입력 SHA256 | 커밋됨 |
| `companyfacts_checksums.txt` | Company Facts 50개 SHA256 + 바이트 크기 | 커밋됨 |
| `SHA256SUMS.txt` | **zip 안의** 모든 파일 SHA256(릴리스 zip 생성 시 재계산) | zip 에만 |

zip 에는 위 파일과 함께, 저장소에 커밋하지 않는(`.gitignore`) **고정 입력 원본**이
저장소와 같은 경로로 들어 있다.

```
data/v3/cache/company_tickers.json
data/v3/cache/companyfacts/CIK##########.json   (50개, 공개 SEC EDGAR companyfacts)
out/v3_3_screen.json                            (50종목 가격·저장 라벨)
out/v3_3_analyze_HD.json                        (risk_free_10y=0.04839)
scripts/replay_frozen_inputs_stage2.py
scripts/audit_stage2_company_identity.py
```

## 2. 검증 절차 (네트워크 0)

```bash
# 1) zip 풀기 — 저장소 클론 위에 덮으면 그대로 재현 환경이 된다.
unzip stage2-repro-34a166d.zip -d repro && cd philosophy-stock-screener
cp -r ../repro/data ../repro/out .

# 2) 숫자 그대로인지 확인: 입력 체크섬 재계산
sha256sum -c repro/input_checksums.txt
python3 - <<'PY'
import hashlib, pathlib
bad = []
for line in pathlib.Path('repro/companyfacts_checksums.txt').read_text().splitlines():
    digest, path, size = line.split()
    data = pathlib.Path(path).read_bytes()
    if hashlib.sha256(data).hexdigest() != digest or len(data) != int(size):
        bad.append(path)
print(f"companyfacts: 50 files, mismatches={len(bad)}", bad[:3])
PY

# 3) 50종목 재실행 — 결과 JSON 이 replay_50_after_final.json 과 같은지 비교
PYTHONPATH=src python3 scripts/replay_frozen_inputs_stage2.py \
  --screen out/v3_3_screen.json --rate-analysis out/v3_3_analyze_HD.json \
  --ticker-index data/v3/cache/company_tickers.json \
  --facts-dir data/v3/cache/companyfacts --cutoff 2026-12-15 --out /tmp/stage2_replay.json
python3 -c "import json;a=json.load(open('/tmp/stage2_replay.json'));b=json.load(open('repro/replay_50_after_final.json'));print('rows equal:', a['rows']==b['rows'], 'n=', len(a['rows']))"

# 4) 회사 일치 감사 재현 (가상 근거 입력)
PYTHONPATH=src python3 scripts/audit_stage2_company_identity.py \
  --screen out/v3_3_screen.json --rate-analysis out/v3_3_analyze_HD.json \
  --ticker-index data/v3/cache/company_tickers.json --facts-dir data/v3/cache/companyfacts \
  --cutoff 2026-12-15 --evidence-dir /tmp/audit_evidence --out /tmp/audit.json
```

## 3. 기대 출력 (원문확인)

```
50 rows; {'HOLD': 37, 'FAIL': 13}; 0 failures
hold_category: {'evidence': 37, 'NONE': 13} / dcf_reason: {'OE_UNVERIFIED': 50}
oe_status: {'missing': 50} / cross_check: {'NONE': 50}
```

감사(4번) 기대값 — `hd_keyed_with_cik.json`(HD 키 + HD CIK) 기준:

| 변형 | evidence | records_used | OE | 판정 |
|---|---|---|---|---|
| 근거 없음(HD) | missing | 0 | `missing` / `OE_UNVERIFIED` | HOLD |
| HD 키 파일 · HD 분석 | complete | 10 | `complete` (5년 평균 17,443,800,000) | HOLD(가정 민감도) |
| HD 키 파일 · **LOW 분석** | missing | 0 | `missing` / `OE_UNVERIFIED` | FAIL(하드 게이트) |
| 최상위 `list` | rejected `company_key_missing` | 0 | `missing` | HOLD(근거 부족) |
| `records` 단독 | rejected `company_key_missing` | 0 | `missing` | HOLD(근거 부족) |
| HD 키 · 레코드 CIK=LOW | `cik_mismatch` 10건 | 0 | `missing` | HOLD(근거 부족) |
| HD CIK 키 · 레코드 티커=LOW | `ticker_mismatch` 10건 | 0 | `missing` | HOLD(근거 부족) |

## 4. 주의

- `evidence/*.json` 의 유지 CapEx·유지 운전자본 값은 **가상**이다(감사용). 회사 식별자(CIK·티커)만 실존 값이다.
  이 값으로 나온 OE·안전마진·판정은 실제 홈디포 공시가 아니다.
- `companyfacts/CIK*.json` 은 공개 SEC EDGAR `companyfacts` 응답을 2026-12-16 에 받아 둔 캐시다(재배포 가능한 공개 데이터).
  판정에는 `filed <= 2026-12-15` 인 사실만 쓴다(`filter_companyfacts_by_filed`).
- 저장소 zip 안의 `SHA256SUMS.txt` 는 **zip 을 만들 때 다시 계산한** 값이다. 위 2)의 두 체크섬 목록과
  교차 확인하면 "공유된 파일 = 그때 쓴 파일"이 동시에 증명된다.
