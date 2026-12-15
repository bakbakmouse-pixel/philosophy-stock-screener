# 피클 v3 수정 커밋 재검산 (2026-12-15)

- 원격 v3-realtime-engine head: `f5119a326c04d132fb566ce54c2b2142fcd12118` (main 836c6f8 불변 주장과 함께 확인).
- ① LOW 영업이익: tag_usage가 OperatingIncomeLoss 선택. TTM $10,386M. SEC 원공시 독립 재계산: FY2025(2026-01-30 종료) 10,153 + FY2026 9M(2026-10-30) 8,678 − 전년 9M(2025-10-31) 8,445 = 10,386 일치. EV/EBIT 15.46, OPM 평균 10.44%, ROIC 평균 31.08%.
- ② 재무상태표 최신: HD latest_bs 2026-11-01 10-Q 자기자본 $18,134M·현금 $1,968M·총부채 $52,483M, LOW 2026-10-30 10-Q 자기자본 −$6,408M·현금 $3,428M·총부채 $37,928M. 자기자본은 SEC StockholdersEquity 원공시와 일치. meta.as_of(손익 연말)와 balance_sheet_as_of 분리, 계약 문서 §5-1 반영.
- ③ 스캔: out/v3_screen_20261215.json rows=items=50, scanned 50 failed [], PASS 3(ADBE 97.63·V 92.44·INTU 92.26)/WATCH 28/FAIL 19, 잔액 기준 10-Q 43·10-K 7.
- 판정: HD WATCH 64.08(이전 63.86), LOW FAIL 69.92(이전 69.32, 사유 NET_DEBT_OVER_5X_NI·NEGATIVE_EQUITY·QUALITY_BELOW_THRESHOLD). 라벨 불변.
- 미재현: pytest 147은 외부 코드 실행이라 재현하지 않음(피클 측 확인). PASS는 DCF 미검증 가설 의존 유지, 후보 확정 표기 금지. ORCL·DE·GIS 부채 N/A 한계 문서화 확인.

결론: 지적 3건 수정 확인. UI 연결 가능. 다음은 evidence 필드·Journal·as_of 시간축(Loupist 개념 자체 구현).
