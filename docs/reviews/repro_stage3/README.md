# 3단계 재현 번들 — 25종목 고정 입력 · A/B 실행 · 블라인드 공시 채점

이 폴더는 3단계 '발굴 성능 검증'의 **재현 가능한 입력·스크립트·결과**다. 승인 엔진(`src/screener_v3/`)은 건드리지 않았다(0줄 변경).

## 내용

| 경로 | 설명 |
|---|---|
| `tools/collect_sic20xx.py` | SEC bulk submissions(1,586,190,968B) 전수 스캔 → SIC 2000~2099 제출사 931개 |
| `tools/multifile.py` | 512MB 파일 한도 때문에 4조각으로 받은 zip 을 seekable 파일처럼 읽는 래퍼 |
| `tools/select_step1.py` | 제외 규칙 4단계(우선주·ETF·SPAC / 20-F / 10-K 3년 / 기준일 종가) |
| `tools/fetch_facts.py` | 후보 companyfacts 수집(엔진 `edgar.load_company_facts` 그대로) |
| `tools/compute_mcap.py` | 2026-12-16 종가 × 주식수 규칙(보고서 §1.6-1) |
| `tools/freeze_25.py` | 시총 순위 상위 25 고정 + 기존 50 대조·교체 규칙 |
| `tools/run_method_a.py` | 방식 A — 승인 엔진 `service.analyze_ticker(ticker, as_of="2026-12-16")` |
| `tools/run_method_b.py` | 방식 B — ROIC·FCF 필터(설계 §2.2, 보고서 §7.2 구현 규칙) |
| `tools/fetch_filings.py` | 공시 평가용 최신 10-K·최근 10-Q 원문 내려받기 |
| `tools/verify_results.py` | 실행 시각 필드를 뺀 실질 결과 다이제스트(재현 확인용) |
| `selection/` | 선정 입력·출력 JSON + `selection_checksums.txt`(sha256) |
| `results/method_a.json` | 25종목 엔진 결과(라벨·사유·가격·기준일 메타) |
| `results/method_b.json` | 25종목 ROIC/FCF 계산·결측 사유·순위 |
| `results/disclosure_scores.json` | 8항목 채점표(점수·근거·accession·위치·미확인) |
| `results/filings_index.json` | 채점에 쓴 10-K/10-Q accession·URL·글자수 |
| `results/results_checksums.txt` | 결과 체크섬(stable = 실행 시각 제외) |

## 재현

`docs/reviews/stage3_discovery_benchmark.md` §7 참고. 요약:

```bash
export SCREENER_REPO=<승인 엔진 저장소, d83f3b5>
export STAGE3_RUN=<작업 디렉터리>
export EDGAR_IDENTITY="<YOUR_NAME> <YOUR_EMAIL>"   # SEC 요청 연락처(본인 값으로)

python3 tools/collect_sic20xx.py
python3 tools/select_step1.py
python3 tools/fetch_facts.py $(cat out/pool_tickers.txt)
python3 tools/compute_mcap.py $(cat out/pool_tickers.txt)
python3 tools/freeze_25.py
python3 tools/run_method_a.py        # -> out/method_a.json
python3 tools/run_method_b.py        # -> out/method_b.json
python3 tools/fetch_filings.py       # -> out/filings_index.json (채점 대상 5종목)
python3 tools/verify_results.py      # -> out/results_checksums.txt
```

재현 확인: 두 번 실행했을 때 `results/results_checksums.txt` 의 **stable** 값이 같으면 결과가 재현된 것이다(raw 값은 실행 시각 때문에 달라진다).

## 하지 않은 것

- 승인 엔진 코드·판정 문턱 수정(0줄)
- 2026-12-17 종가 사용(기준일은 2026-12-16 마감), 조회 실패 시 이전 날짜 종가로 대체·종목 교체 없음
- 결과 확인 후 종목·업종·규칙 변경
