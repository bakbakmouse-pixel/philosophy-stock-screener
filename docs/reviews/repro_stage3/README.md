# 3단계 재현 번들 — 25종목 고정 입력 · A/B 실행 · 공시 평가(참고, 블라인드 준수 `미검증`)

이 폴더는 3단계 '발굴 성능 검증'의 **재현 가능한 입력·스크립트·결과**다. 승인 엔진(`src/screener_v3/`)은 건드리지 않았다(0줄 변경).

- 실행 기준 SHA: `238ca5dfe78b915c06368d95f7a2025b1677a0b3` (`review/stage3-discovery-benchmark`, 2차 푸시)
- 25종목 명단은 이 SHA 그대로 고정이다. 3차는 재현 자료·표기 보완, **4차(2026-12-17)는 방식 B 차입금 처리 수정**이다
  (`fb73b61` → 수정 커밋). 방식 A·고정 입력·25종목은 바뀌지 않았고, 방식 B 결과만 다시 만들었다(보고서 §8).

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
| `tools/run_method_b.py` | 방식 B — ROIC·FCF 필터(설계 §2.2, 보고서 §7.2 구현 규칙). 차입금은 대차대조표 줄 단위 합산(보고서 §8.1) |
| `tools/audit_debt_25.py` | 25종목 × 4시점 차입금 원공시(10-K R-file 대차대조표) 대조표 생성기 |
| `tools/fetch_filings.py` | 공시 평가용 최신 10-K·최근 10-Q 원문 내려받기 |
| `tools/verify_results.py` | 실행 시각 필드를 뺀 실질 결과 다이제스트(재현 확인용) |
| `tools/replay_offline.py` | **고정 입력 번들만으로 네트워크 0 재실행**(A·B) + 기대 다이제스트 대조. `--tools repo`(기본, 최신 코드)·`--tools bundle`(238ca5d 당시 코드) |
| `tests/test_method_b_debt.py` | 방식 B 차입금 회귀 테스트(6종목 24시점 + 합계·결측 경로) · `tests/fixtures/debt_cases_6.json` |
| `input_checksums.txt` | 고정 입력 번들 파일별 SHA256·바이트 크기(144개) |
| `selection/` | 선정 입력·출력 JSON + `selection_checksums.txt`(sha256) |
| `results/method_a.json` | 25종목 엔진 결과(라벨·사유·가격·기준일 메타) |
| `results/method_b.json` | 25종목 ROIC/FCF 계산·결측 사유·순위(**차입금 수정 후**) |
| `results/method_b_fb73b61.json` | 수정 전(`fb73b61`) 방식 B 결과 사본(전후 비교 기준) |
| `results/debt_audit_25.json` | 25종목 × 4시점 차입금 원공시 대조(대차대조표 줄·accession·수정 전/후·판정) |
| `DEBT_AUDIT_25.md` | 위 대조표 표본(100시점) |
| `results/disclosure_scores.json` | 8항목 채점표(점수·근거·accession·위치·미확인) — 참고 평가·블라인드 `미검증` 표기 |
| `results/filings_index.json` | 채점에 쓴 10-K/10-Q accession·URL·글자수 |
| `results/results_checksums.txt` | 결과 체크섬(stable = 실행 시각 제외) |

## 재현

### 1) 오프라인 재현(권장 — 네트워크 0, 새 조회 없음)

`repro/stage3-frozen-inputs` 브랜치의 번들에 **238ca5d 실행이 실제로 읽은 입력**(25종목 공시 캐시, SEC 티커 인덱스,
2026-12-16 종가·시총 스냅샷, 무위험수익률, 엔진이 요청한 78개 URL 응답 기록, 공시 채점 원문)이 들어 있다.

```bash
git checkout 238ca5dfe78b915c06368d95f7a2025b1677a0b3
curl -fL -o stage3-frozen-inputs-238ca5d.zip \
  https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/repro/stage3-frozen-inputs/stage3-frozen-inputs-238ca5d.zip
python3 docs/reviews/repro_stage3/tools/replay_offline.py --bundle stage3-frozen-inputs-238ca5d.zip
```

기대 출력(stable 다이제스트):

```
method_a.json   74f7905289a487644e77a4df47004dd6a79c23975ef3d940b381b2e4abdb9cde  → 일치
method_b.json   13d2f97ef34f96dea8517414d43ec5867d25954dfa263b512817bf96e88141f7  → 일치
차단된 네트워크 시도: 0건
판정: 재현 성공 — 238ca5d 결과와 100% 동일(stable)
```

- `method_a.json` 은 차입금 수정 전후 **바이트 동일**(승인 엔진은 건드리지 않았다).
- 수정 전 코드(238ca5d 당시 `run_method_b.py`)로 같은 번들을 돌리려면 `--tools bundle` 을 준다 → `method_b.json` `e556bf5c…`.

`replay_offline.py` 는 `socket.create_connection`·`socket.socket.connect`·`urllib.request.urlopen` 을 차단하고,
엔진이 요청하는 HTTP 만 번들의 `http/` 기록으로 응답한다(기록에 없는 URL 이면 즉시 중단, exit 2).
엔진 소스는 고치지 않는다(프로세스 안에서만 monkeypatch).

### 2) 원래 실행 순서(새 조회 — 선정부터 다시 하려면)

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

두 번 실행했을 때 `results/results_checksums.txt` 의 **stable** 값이 같으면 결과가 재현된 것이다(raw 값은 실행 시각 때문에 달라진다).

### 3) 차입금 회귀 테스트

```bash
python3 -m pytest docs/reviews/repro_stage3/tests -q   # 37 passed (6종목 24시점 + 합계·결측 경로)
```

## 하지 않은 것

- 승인 엔진 코드·판정 문턱 수정(0줄)
- 2026-12-17 종가 사용(기준일은 2026-12-16 마감), 조회 실패 시 이전 날짜 종가로 대체·종목 교체 없음
- 결과 확인 후 종목·업종·규칙 변경
- 공시 평가를 우위 판정 근거로 사용(참고 평가), 블라인드 준수를 확인했다고 주장(→ `미검증`)
- 차입금 수정(4차)에서 **공시 채점을 다시 하지 않았다** — §5 채점은 수정 전 Top 5(`MNST·HSY·PPC·DAR·GIS`)에 대한 참고 평가이고,
  새 Top 5 에 든 `STZ`·`INGR` 은 **미채점(`미검증`)** 으로 남겼다(억지 채점 없음).
- A·B 우위 결론은 여전히 **보류**(방식 A 비교 가능 후보 0) — 차입금 수정은 B 계산 오류 수정이지 우위 판정 변경이 아니다.
- 차입금 정의에서 **금융리스부채는 제외**(회사가 차입금 줄에 포함해 공시한 경우는 그대로 반영).
