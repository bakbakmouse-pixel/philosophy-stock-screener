# 피클 v3 서버 검산 (2026-12-15)

- 기준: v3-realtime-engine `7fffe28a40a1d73ff5a314763f2871225d7dae50` 원격 head 일치 확인.
- 계약: docs/api_v3_contract.md — 단위/결측 null/enum/as_of·source/TTM/주식수/사유코드/breakdown/에러 규격 존재. DCF 미검증 가설 disclaimer 존재.
- HD TTM(2026-11-01): 매출 171,222 / 영업이익 21,148 / OCF 18,843 / CapEx 3,737 (백만달러) SEC companyfacts 재계산과 일치. 순이익 피클 14,343 vs 재계산 14,339 (차이 4백만, 0.03%).
- LOW TTM(2026-10-30): 매출 92,375 / 순이익 6,699 / OCF 10,257 / CapEx 2,267 일치. **영업이익 피클 8,850 vs 원공시 OperatingIncomeLoss 재계산 10,386 — 불일치.** 원인: 태그가 세전이익(IncomeLossFromContinuingOperationsBeforeIncomeTaxes...)으로 폴백됨. EV/EBIT 18.64(실제 약 15.9), OPM 과소평가.
- 재무상태표는 최신 분기가 아닌 최근 회계연도 말 기준: HD 자기자본 12,813(2026-02-01, 최신 Q3는 18,134), LOW 자기자본 -9,917(2026-01-30, 최신 -6,408), LOW 현금 982도 연말 기준. 게이트 판정 방향은 유지되나 값은 낡음. meta.as_of도 연말 기준이라 TTM 기간말과 다름.
- HD 자사주 TTM 0.0은 10K_ONLY 혼합 기준.
- ROE 평균 HD 26.12(2,612%) — 자기자본이 작았던 연도 영향, 점수는 상한 처리되나 원값 표시는 왜곡.
- 스캔 파일 out/v3_screen_20261215.json은 상위 20개만 수록(PASS 3/WATCH 14/FAIL 3). 피클 주장 WATCH 28/FAIL 19는 파일로 검증 불가.
- PASS 3개: ADBE 97.63, V 92.44, INTU 92.01. 전부 valuation_score 100, 안전마진 55~65%로 DCF 가정에 크게 의존. OE yield 11~13%. DCF는 미검증 가설 표기됨.
- pytest 139는 실행 재현하지 않음(외부 코드 실행 위험 검사). 피클 측 확인으로만 기록.

결론: UI 연결은 가능하되, LOW 영업이익 태그 폴백 수정과 재무상태표 최신 분기 반영, 스캔 전체 결과 파일 수록이 선행되어야 함. PASS는 DCF 가설 의존이라 후보 확정으로 표기 금지.
