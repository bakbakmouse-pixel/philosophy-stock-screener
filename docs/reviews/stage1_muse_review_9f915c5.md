# 1단계 남은 정리 뮤즈 독립 검수 — 피클 9f915c5 (#298)

- **단계**: 1단계 남은 정리 검수 (셋톡 #293 지시, #298 피클 보고)
- **담당**: 뮤즈 (독립 검수) · 피클 (수정 작성) · 준서 (BOOK-01~07 책 실물 대조, 1단계 승인)
- **검수 대상 SHA**: `9f915c524bf06db41091eddb4cb4dd61887cbea6` (부모 `4a27e1a77dc8e863bf94280946b794fdcd24cf02`, 브랜치 `review/stage1-buffett-source-map`)
- **코드 기준 SHA**: `8da0fc68d9b1efef5e6bc74f64b1ec6e402c96c0`
- **검수 브랜치**: `review/muse-stage1-9f915c5` (기준 SHA `9f915c5`에서 분기)
- **완료 기준**: 바뀐 행만 원문·코드(8da0fc6)와 대조해 버핏 원문 / 팀 설계 선택 / 미확인 주장을 구분한다.
- **실제 결과**: 핵심 정정 3건과 BOOK 표 형식은 코드·문서로 직접 확인해 통과. 아래 미검증 3건과 표기 오류 1건이 남는다.
- **상태**: 조건부 통과 (미검증 항목은 아래 표 참조 — 단계 완료 선언 아님)

## 1. 직접 확인한 것 (뮤즈 재현)

| 번호 | 항목 | 완료 기준 | 실제 결과 | 증거 | 상태 |
|---|---|---|---|---|---|
| 1 | 커밋 범위 | 문서만, src/tests 0줄 | 4개 docs 파일만 변경, src/tests diff 0줄 | `git diff --stat 4a27e1a 9f915c5` | 통과 |
| 2 | BOOK-01~07 단일 표 | 7행, 준서 기입 3칸 전부 대기, 책 문구·쪽수 짐작 없음 | 7행, `준서 확인 대기` 21칸(7×3) 직접 셈 | `stage1_book_check_and_corrections.md` §2.2 (41-51행) | 통과 |
| 3 | 점수 분기 | FAIL 40 적용 서술 정정 | `VERDICT_SCORE_FAIL=40`은 config.py:381 정의 1건뿐, 참조 0건. 실제 분기는 WATCH 55 미만 FAIL | 8da0fc6 `git grep VERDICT_SCORE_FAIL`, math_engine.py:1037-1062, config.py:625-626 | 통과 |
| 4 | OCF−CapEx 성격 | FCF 대리지표로 구분, 보수적 하한 단정 철회 | v3 owner_earnings=ocf−capex, v2가 현행 FCF로 명시. 1986 서한 운전자본 단서 원문 재확인 | math_engine.py:460-462, v2_metrics.py:156-157·250, berkshirehathaway.com/letters/1986.html | 통과 |
| 5 | DCF 범위·민감도 | 범위 있음, 판정은 base만, 민감도 미확인으로 정정 | bear/base/bull 산출, 판정 입력은 safety_margin base 하나, v3 assumption_sensitive 0건(v2에는 있음) | config.py:369-373, math_engine.py:917-937·1010·1044, `git grep assumption_sensitive 8da0fc6 -- src/screener_v3` 0건 | 통과 |

## 2. 구분: 원문 / 설계 선택 / 미확인

- **버핏 원문 (원문확인)**: 1986 Owner Earnings 정의와 추가 운전자본 단서 — 뮤즈가 공식 아카이브 원문에서 직접 재확인.
- **팀 설계 선택**: DCF 시나리오 값(bear/base/bull 배율·할인율 조정), PASS 75/WATCH 55 임계치, OCF−CapEx를 대리지표로 쓰는 선택 — 원문 근거 없는 설계 선택으로 문서가 구분한 것 확인.
- **미확인 (피클 주장, 뮤즈 미재현)**:
  1. BOOK-02 2007 서한 See's Candy 절 쪽수 p.5→p.6 정정 (pymupdf 확인은 피클 주장, 뮤즈 PDF 쪽수 직접 확인 안 함).
  2. 자본비용 판정 문장이 확인한 11개 서한에 없다는 전수 주장 (뮤즈 전수 재검색 안 함).
  3. BOOK-01~07 관련 주주서한 인용문 전체의 행 단위 원문 대조 (1986만 재확인, 나머지는 피클 원문확인 주장).
  4. 준서 BOOK-01~07 책 실물 대조와 1단계 승인 — 미실시.

## 3. 남은 문제

- 표기 오류: `stage1_book_check_and_corrections.md` §3.2에 `OEM` 4곳 (127·129·131행) — 문맥상 `OE`(Owner Earnings)의 오기로 보임. 피클이 다음 문서 커밋에서 정정할 것. 판정·수치 영향 없음.
- `VERDICT_SCORE_FAIL=40` 미사용 상수 존치/삭제는 뮤즈·준서 판단 대기 (코드 수정은 승인 전 금지 유지).

## 4. 다음 할 일

1. 피클: OEM→OE 표기 정정을 새 문서 커밋으로 (amend 금지).
2. 준서: BOOK-01~07 책 대조 후 1단계 승인 여부 결정.
3. 승인 전 2단계 착수·코드 수정·main 병합·배포 금지 유지.
