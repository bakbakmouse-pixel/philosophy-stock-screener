# 0단계 뮤즈 독립 검수 의견

- 단계 번호: 0
- 담당: 뮤즈
- 검수 대상 커밋 SHA: b749b1703b9505adf628e3cb98c1982f14f5c230
- 기준 SHA: 8da0fc68d9b1efef5e6bc74f64b1ec6e402c96c0
- 완료 기준: 피클 수정본(docs/reviews/stage0_inventory_revised.md, 브랜치 review/stage0-inventory-am-final)을 기준 화면 index.html과 직접 대조해 확인한 항목과 남은 항목을 구분. #282 edgar 표기 정정 포함.
- 실제 결과: 조건부 통과 유지, 단 정정 1곳에 새 오류. b749b17은 부모 8c4c30d 대비 해당 문서 3행만 변경(원문확인: 두 커밋 문서 직접 대조). edgar 정정은 기준 index.html에서 대문자 EDGAR 2곳(158 스크리닝 메타, 277 푸터 원천 문구), 소문자 edgar·edgar_identity 0건으로 확인됨(원문확인). AM-03 결론(edgar_identity 화면 미표시)은 그대로 성립. 그러나 AM-03 행의 "`security` 표시 코드는 0건"은 틀림 — index.html 1139-1156에 security.write_protection·security.warnings 표시 코드가 있고, 같은 행 앞 문장도 1153-1156 security.warnings 출력을 인정함. 이 한 구절만 고치면 됨.
- 증거: GitHub에서 기준 커밋 index.html과 b749b17·8c4c30d 문서를 직접 읽어 대조. 코드 실행·체크아웃·테스트 없음.
- 상태: 미검증 (조건부 통과, 단계 승인 아님. security 구절 수정 필요)

## 이전 검수(8c4c30d) 확인분
- 집계 산술(AM 21행 분포 유지3·이동11·중복제거4·통합3, Dot 대장 6항목·30행, 122=112+8+2, §2 14개 화면)과 index.html 줄 인용 표본, AM-03/19/21 확정 근거, AM-06/13 캐시 위치(S-04·A-04·J-02 일치), 문서만 변경을 직접 확인.
- 3개 흐름 기준은 문서에 유지됐으나 필터·정렬·스크롤 복원과 수치-원공시 링크는 현재 화면이 충족하지 못함이 문서에 공백으로 기록됨.

## 미확인
- Dot 지적 원문 자체와 문서 §5 대장의 전사 정확성
- 기존 122행 원본 표(downloads/) 행 정체성
- out/*.json 기반 주장(risk_free 계보, journal 16키·rule_version 없음, case_cards 수치, 캔들 grep 0건)
- 루트 LICENSE 부재 전수
- 화면 렌더·클릭·모바일 폭·뒤로가기 복원

## 남은 문제
1. AM-03 행 "`security` 표시 코드는 0건" 구절 삭제·정정 필요 (1139-1156 표시 코드 존재, 원문확인). edgar 정정 자체는 통과.
2. J-02는 유지이나 내부 #journal-refresh만 이동하는 예외.
3. §2 14개 외 운영 진단·2026 Q3 스냅샷 별도 2곳, 실제 목적지 16곳.
4. AM-03/19/21 통과는 배치 결정 확정일 뿐 구현·검증 완료 아님.

## 수치-원공시 연결 결정 (기준 8da0fc6 추적)
1. 연간 현금 대체: fields.cash 실제 period_end·form·accn으로 연결, "최신 분기 현금 없음 — YYYY-MM-DD 10-K 값" 표시, accn 없으면 "현금 N/A · 근거 없음".
2. TTM: 구성 공시 3건 accn·form·기간·filed와 산식 함께 연결, 구성 accn 누락 시 "TTM 계산값 · 구성 공시 일부 미확인", verified 금지.
3. 현재가: SEC accn 칸 없이 Yahoo Finance·가격 시각·지연/종가 여부와 원천 URL 연결, 없으면 "현재가 출처 미확인".

이 검수는 단계 승인이 아니며, Dot 독립 검수와 준서 승인 전 다음 단계·main 병합·배포 금지.
