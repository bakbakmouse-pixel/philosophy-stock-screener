# 3단계 재현 번들 — 25종목 고정 입력·선정 스크립트

이 폴더는 3단계 '발굴 성능 검증'의 **재현 가능한 입력과 스크립트**다. 승인 엔진(`src/screener_v3/`)은 건드리지 않는다.

## 내용

| 경로 | 설명 |
|---|---|
| `tools/collect_sic20xx.py` | SEC bulk submissions(1,586,190,968B) 전수 스캔 → SIC 2000~2099 제출사 931개 |
| `tools/multifile.py` | 512MB 파일 한도 때문에 4조각으로 받은 zip 을 seekable 파일처럼 읽는 래퍼 |
| `tools/select_step1.py` | 제외 규칙 4단계(우선주·ETF·SPAC / 20-F / 10-K 3년 / 기준일 종가) |
| `tools/fetch_facts.py` | 후보 companyfacts 수집(엔진 `edgar.load_company_facts` 그대로) |
| `tools/compute_mcap.py` | 2026-12-16 종가 × 주식수(§1.6-1 규칙) |
| `tools/freeze_25.py` | 시총 순위 상위 25 고정 + 기존 50 대조·교체 규칙 |
| `selection/sic20xx_all.json` | SIC 2000~2099 제출사 931개 레코드 |
| `selection/universe_steps.json` | 후보 95개 → 64개 단계별 통과·제외 사유 |
| `selection/mcap.json` | 후보 65개 종목별 종가·주식수·시총 |
| `selection/frozen_25.json` | **고정된 25종목**(선정 근거·accession·URL 포함) |
| `selection/pool_tickers.txt` | 주식수 계산 대상 65 티커 |
| `selection/selection_checksums.txt` | 입력·출력 sha256 |

## 재현

`docs/reviews/stage3_discovery_benchmark.md` §1.7 참고. 요약:

```bash
export SCREENER_REPO=<승인 엔진 저장소, d83f3b5>
export STAGE3_RUN=<작업 디렉터리>
export EDGAR_IDENTITY="Junseo Screener v3 hanjo2952@gmail.com"
python3 tools/collect_sic20xx.py
python3 tools/select_step1.py
python3 tools/fetch_facts.py $(cat out/pool_tickers.txt)
python3 tools/compute_mcap.py $(cat out/pool_tickers.txt)
python3 tools/freeze_25.py
```

`out/` 에 결과가 생기며 `selection/` 의 파일과 같아야 한다(네트워크 원천이 갱신되면 달라질 수 있음 — 그 경우 관측 시각과 체크섬 차이를 남긴다).

## 하지 않은 것

- 승인 엔진 코드·판정 문턱 수정(0줄)
- 2026-12-17 종가 사용(기준일은 2026-12-16 마감)
- 결과 확인 후 종목·업종·규칙 변경
