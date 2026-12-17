# 3단계(238ca5d) 고정 입력 번들 — 오프라인 재현용

- 대상 실행: `238ca5dfe78b915c06368d95f7a2025b1677a0b3`
  (브랜치 `review/stage3-discovery-benchmark`, 3단계 2차 푸시 = 25종목 선정 + 방식 A/B 실행 + 공시 평가)
- 이 zip 은 그 실행이 **실제로 읽은 입력 바이트**를 모은 것이다. 25종목 명단과 결과를 다시 만들지 않았고,
  실행 후 새로 조회한 값으로 대체하지 않았다.
- 표기: **원문확인**(파일·출력 직접 확인) · **계산**(실행해 산출)

## 구성

| 경로 | 내용 |
|---|---|
| `cache/screener/companyfacts/CIK##########.json` (+`.meta.json`) | 방식 A·B 가 읽은 25종목 SEC companyfacts 캐시(2026-12-17 22:49~22:51 KST 수신) |
| `cache/screener/company_tickers.json` | SEC 티커↔CIK 인덱스 캐시(티커 해석용) |
| `out/frozen_25.json` | 고정 25종목(순위·시총·주식수 근거·accession) |
| `out/mcap.json` | 65개 후보의 2026-12-16 종가·시총 스냅샷 |
| `out/sic20xx_all.json`, `out/universe_steps.json`, `out/pool_tickers.txt`, `selection/company_tickers_exchange.json` | 선정 단계 입력·출력 |
| `inputs/price_snapshot_2026-12-16.json` | 25종목 2026-12-16 종가·시총(위 `out/mcap.json`에서 추출) |
| `inputs/risk_free_2026-12-16.json` | 무위험수익률 입력(^TNX 4.895% · 미 재무부 10년물 4.90% 교차 확인) |
| `filings/<TICKER>/10-K_<accn>.txt`·`.clean.txt`, `10-Q_…` | 공시 채점(참고 평가)에 쓴 원문 평문 — 5종목(MNST·HSY·PPC·DAR·GIS)+COKE |
| `http/index.json` + `http/*.body` | 엔진이 요청한 **78개 URL** 응답 기록(SEC 26 · Yahoo 시세 25 · 분할 25 · ^TNX 1 · 재무부 CSV 1) |
| `tools/run_method_a.py`, `tools/run_method_b.py` | 238ca5d 실행에 쓴 스크립트 그대로 |
| `tools/replay_offline.py` | 네트워크 0 재실행 + 기대 다이제스트 대조 |
| `tools/verify_results.py` | stable 다이제스트 계산기 |
| `results_checksums.txt` | 기대 결과 체크섬(stable/raw) |
| `input_checksums.txt` | 이 번들 파일별 SHA256·바이트 크기 |
| `SHA256SUMS.txt` | zip 안 모든 파일 SHA256(zip 생성 시 재계산) |

## 실행

```bash
# 저장소를 기준 SHA 로 체크아웃한 뒤
python3 docs/reviews/repro_stage3/tools/replay_offline.py --bundle stage3-frozen-inputs-238ca5d.zip
# 또는 이 폴더의 사본으로
python3 stage3-frozen-inputs-238ca5d/tools/replay_offline.py --bundle stage3-frozen-inputs-238ca5d.zip
```

- 네트워크를 코드로 차단한다(`socket`·`urllib.request.urlopen`). 기록에 없는 URL 은 즉시 중단(exit 2).
- 기대: `method_a.json` stable `74f79052…`, `method_b.json` stable `e556bf5c…` 와 일치(100%).

## 포함하지 않은 것

- SEC bulk submissions 원본(1,586,190,968B, 4조각 `part_0~3.bin`): 선정 재실행에만 필요하고 A/B 재현에는 쓰이지 않아 zip 에 넣지 않았다.
  조각 SHA256 은 `out/selection_checksums.txt` 에 있다.
- 개인 이메일: 번들 안 어떤 파일에도 없다. SEC 요청 연락처는 `"<YOUR_NAME> <YOUR_EMAIL>"` 자리표시자만 있다.
