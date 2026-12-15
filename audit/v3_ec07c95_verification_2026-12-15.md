# v3 ec07c95 검산 — DCF 명시 · Loupist 클린룸 ADR (2026-12-15)

## 대상
- 원격 `v3-realtime-engine` head = `ec07c95fcc6181b41d632a28c5dfee7692996b87`
  (docs(v3): DCF 입력(OE vs 순이익) 명시 및 Loupist 클린룸 ADR 추가, 2026-12-15 18:54 KST)
- 직전 커밋 `f5119a3` 대비 변경 파일 3개뿐 (GitHub 커밋 diff 직접 확인):
  1. `docs/adr_loupist_cleanroom.md` 신규 22줄
  2. `docs/api_v3_contract.md` §11에 항목 4 추가 (1줄)
  3. `src/screener_v3/config.py` `DCF_DISCLAIMER`에 1줄 추가
- 계산 로직·수치·판정 라벨 변경 없음. pytest 재현은 하지 않음(문구 변경뿐이라 수치 영향 없음, 피클 측 확인과 구분).

## DCF 명시 검산
- 계약 §11-4: DCF 입력 `owner_earnings_ttm`(OCF − CapEx)이 회계상 순이익(`net_income_ttm`)보다
  크거나 작을 수 있음을 명시. 사유로 비현금 비용 가산·운전자본·CapEx 현금유출을 듦 — 정확함.
- 코드 `DCF_DISCLAIMER`에도 같은 취지 문구 추가 확인:
  "입력값인 Owner Earnings(OCF−CapEx)는 감가상각 등 비현금 비용 가산 및 CapEx 차감 구조로
  순이익과 차이가 날 수 있으며" — 계약의 "DCF_DISCLAIMER에도 병기" 주장이 실제와 일치.
- 사소한 차이: disclaimer에는 운전자본·주식보상이 빠져 있음("감가상각 등"으로 축약).
  계약 문구와 완전히 맞추려면 disclaimer에 운전자본을 넣는 편이 정확함. 차단 사유 아님.
- 주의 유지: 여기서 OE는 총 CapEx 차감(FCF 대용)이라 버핏 유지 CapEx 개념과 다름.
  DCF·안전마진은 여전히 미검증 가설, PASS 후보 확정 표기 금지.

## Loupist ADR 라이선스 검토
- ADR 핵심은 우리 리서치 결론과 일치: AGPL-3.0-only, 코드·프롬프트 문구·JSON 스키마 텍스트·
  상표/로고 일체 복사·번역·수정 병합 금지, 설계 개념만 참고해 자체 구조로 클린룸 재구현.
- 채택 개념 5개와 순서(evidence → Journal → Source → as_of → 조건 발화 스케줄)가
  뮤즈 제안·피클 동의(#124)와 일치. 각 항목에 기존 v3와의 차이·반영 방향이 적혀 있음.
- 보완 제안 (차단 아님):
  1. AGPL §13 네트워크 조항(서버 제공 시 소스 공개 의무)을 금지 사유로 명시하면 근거가 분명해짐.
  2. 공유 팩 CC-BY-NC-SA(비영리) 콘텐츠 사용 금지가 ADR에 없음 — 추가 권장.
  3. 가격 데이터 재배포 시 제공자 약관 확인 항목 없음 — Source/Journal에 가격을 저장할 때 필요.
  4. 클린룸 절차 기록 부재: 구현자가 Loupist 소스를 보지 않고 ADR·자체 명세만으로 구현한다는
     절차를 적어 두면 "클린룸" 주장이 강해짐. 커밋 메시지는 개념 출처만 표기.
  5. evidence 대조 상태 `verified/mismatch/null` — 결측은 null보다 NOT_EVALUABLE 같은
     명시 상태가 기존 결측 규칙(null+사유)과 맞음. 구현 시 합의 필요.
  6. as_of는 공시 제출일 필터 외에 가격 기준일·정정공시 처리도 함께 정해야 재현이 완전함.

## 결론
- ec07c95 승인 가능. DCF 명시는 계약·코드 양쪽 반영 확인, ADR은 라이선스 원칙·범위 기록으로 충분.
- 위 보완 6건은 다음 커밋(evidence 구현 전)에 ADR 개정으로 반영 제안.
