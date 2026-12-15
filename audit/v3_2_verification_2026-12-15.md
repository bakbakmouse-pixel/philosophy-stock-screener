# v3.2 검산 — 피클 커밋 e399c6a (2026-12-15)

대상: `v3-realtime-engine` head `e399c6a8397d7712768a07b07fd95f2d36488c02`
(SEC 공시 원문 인용 Source + 조건 발화 워치, 계약 §16·§17)

## 확인된 것

- 원격 head가 주장 커밋과 일치. 직전 9ed77ff(v3.1) 위 단일 feat 커밋.
- Source 오프셋: `cut_excerpt`가 정제 텍스트에서 발췌를 자르고
  `text[offset:offset+len(excerpt)] == excerpt`를 실제 검사해
  `verification.offset_matches`에 기록, 실패 시 `NOT_EVALUABLE`+`offset_check_failed`.
  실패·섹션 없음은 `excerpt=null`/`NOT_EVALUABLE` (가짜 인용 금지 원칙 유지).
  `as_of`는 `filingDate <= as_of` 필터로 미래 공시 차단.
- 실데이터 `out/v3_2_sources_HD.json`·`LOW.json`: 각 6건 전부 verified,
  `excerpt_chars == len(excerpt)`, `offset_matches=true`,
  `text_sha256 == sha256(excerpt)` 독립 재계산 일치.
  HD 10-K 0001628280-26-019436 / 10-Q 0001628280-26-075287,
  LOW 10-K 0000060667-26-000029 / 10-Q 0000060667-26-000130.
  LOW 10-Q 위험요인은 180자로 `short_section=true` 표기됨(300자 목표 미만, 숨기지 않음).
- 조건 발화 워치: NEW_FILING(제출일 증가 또는 같은 날 다른 접수번호),
  PRICE_MOVE(|변동률| >= 임계치, 기본 0.05), DRIFT_STATUS_CHANGE
  (drift warning/disproved) 3종. 가격·공시 없으면 `unknown`으로 미발화 구분,
  drift 대조는 발화 후보에만 수행(`skipped`), `force_drift`로 강제 가능.
  `triggered/trigger_codes/reasons/recommended_action(REANALYZE/NONE)` 구조가 계약 §17과 일치.
- 실데이터 `out/v3_2_watch_journal.json`: HD NEW_FILING+DRIFT_STATUS_CHANGE 발화,
  PRICE_MOVE 미발화(334.22→339.63, +1.62% 재계산 일치), summary by_code 합계 일치.
- 테스트 파일에 신규 테스트 28건 존재 확인 (이름·개수만).

## 미재현 / 주의

- pytest 220 실행은 재현하지 않음 — 외부 코드 실행 위험 검사로 차단됨.
  피클 측 확인으로 구분.
- 오프셋은 정제 텍스트 기준이라 원문 HTML 바이트 오프셋이 아님 — 계약에 명시됨.
  문서 본문 자체는 산출물에 없어 offset의 원문 대조는 코드 검사 기록에 의존.
- DRIFT_STATUS_CHANGE는 이전 상태와의 전이 비교가 아니라 현재 deteriorated 여부로
  발화 — 이미 warning이던 종목도 공시·가격 발화 시 함께 재발화할 수 있음.
- NEW_FILING은 10-K/10-Q만 감지, 정정공시(10-K/A 등)는 미포함.

결론: v3.2 승인 가능. 다음은 배포·UI 연결, 위 주의 2건은 후속 개선 후보.
