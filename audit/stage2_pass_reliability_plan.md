# 2단계 PASS 신뢰성 계획
- 기준 SHA: 8da0fc6, HOLD 브랜치: 3e316ab, 새 브랜치: muse/stage2-pass-reliability (기준 3e316ab)
- 재사용: HOLD 라벨, 재가중 금지, 주식수 stale 차단, pytest 288 passed 2 skipped (로컬 재현)
- 남은 문제: OE 5년 평균·A/B 교차·운전자본 OE 입력·민감도 5종·50종목 전후 비교·Visa/HSY/INTU/ADBE 회귀 실데이터
- 이번 구현: DCF 5년, 영구성장 1.5%, bear +1%p, base>=20% & bear>=0% PASS, bear 음수면 HOLD
- 다음: 실데이터 회귀와 50종목 비교 (캐시 필요), main 병합·배포 금지
