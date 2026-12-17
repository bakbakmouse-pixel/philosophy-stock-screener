# 2단계 재현 번들 — 고정 입력 50종목 · 전후 결과 · 체크섬

이 브랜치는 **파일 배포 전용**이다(코드 없음). `stage2/pass-reliability-oe-na` 브랜치의
2단계 PASS 신뢰성 판정(기준 SHA `34a166ddc77a378a2fcd850233eedea0a211f6dd`, 코드 `f890c10`)을
**그때 쓴 입력 그대로** 다시 돌려 볼 수 있게 만든 zip 을 담고 있다. 다시 모으거나 실시간 조회하지 않는다.

## 받기

| 파일 | 내용 |
|---|---|
| `stage2-repro-34a166d.zip` | 고정 입력 50종목 + 전후 결과 + 체크섬 (69개 파일 + `ZIP_CONTENTS.json`) |

```
https://raw.githubusercontent.com/bakbakmouse-pixel/philosophy-stock-screener/repro/stage2-frozen-inputs/stage2-repro-34a166d.zip
```

zip SHA256: `e8833c33b4960d1a12056f302471712d12d7c3650ea9e767e05e9048e7a7cb55` (14,758,913 바이트)

## zip 안

```
data/v3/cache/company_tickers.json                 티커→CIK 색인
data/v3/cache/companyfacts/CIK##########.json       공개 SEC EDGAR companyfacts 50개(원본 208.9MB)
out/v3_3_screen.json                               50종목 가격·저장 라벨
out/v3_3_analyze_HD.json                           risk_free_10y=0.04839
replay_50_before_de7dfcf.json                      수정 전(de7dfcf) 50종목 결과
replay_50_after_final.json                         최종 코드 50종목 결과
replay_rowdiff_de7dfcf_vs_final.json               행 단위 비교(변경 필드 0)
hd_low_company_identity_audit.json                 OE 근거 회사 일치 감사(HD 근거를 LOW 에 넣어 봄)
evidence/*.json                                    위 감사의 가상 근거 입력 5종
input_checksums.txt / companyfacts_checksums.txt   입력 SHA256(3+50줄)
SHA256SUMS.txt                                     zip 안 모든 파일 SHA256
scripts/replay_frozen_inputs_stage2.py             재현 러너
scripts/audit_stage2_company_identity.py           회사 일치 감사 러너
README.md                                          검증 절차·기대 출력
```

## 확인하는 법

```bash
unzip stage2-repro-34a166d.zip -d repro
git clone https://github.com/bakbakmouse-pixel/philosophy-stock-screener.git screener
cd screener && git checkout stage2/pass-reliability-oe-na
cp -r ../repro/data ../repro/out .

sha256sum -c input_checksums.txt   # 3줄 OK (저장소 구조 경로 — 클론 안에서 실행)
python3 ../repro/verify_checksums.py --root ../repro   # 3 + 50 + 번들 전체 대조

PYTHONPATH=src python3 scripts/replay_frozen_inputs_stage2.py \
  --screen out/v3_3_screen.json --rate-analysis out/v3_3_analyze_HD.json \
  --ticker-index data/v3/cache/company_tickers.json \
  --facts-dir data/v3/cache/companyfacts --cutoff 2026-12-15 --out /tmp/replay.json
```

기대 출력:

```
50 rows; {'HOLD': 37, 'FAIL': 13}; 0 failures
hold_category: {'evidence': 37, 'NONE': 13} / dcf_reason: {'OE_UNVERIFIED': 50}
oe_status: {'missing': 50} / cross_check: {'NONE': 50}
```

`/tmp/replay.json` 은 zip 안 `replay_50_after_final.json` 과 같아야 한다
(SHA256 `aee26842793747183804c1872b1f3f504bcaa85ec304563d89d6155e28fae158`).

## 주의

- `evidence/*.json` 의 유지 CapEx·유지 운전자본 값은 **가상**이다(규칙 확인용). 회사 식별자(CIK·티커)만 실존 값이다.
  이 값으로 나온 OE·판정은 실제 홈디포 공시가 아니다.
- `companyfacts` 는 공개 SEC EDGAR 응답 캐시이며, 판정에는 `filed <= 2026-12-15` 인 사실만 쓴다.
- zip 을 로컬에서 다시 만들면 ZIP 메타데이터(생성 시각) 때문에 zip 해시가 달라질 수 있다.
  내용 동일성은 `SHA256SUMS.txt`·`input_checksums.txt`·`companyfacts_checksums.txt` 로 확인한다.
- 분석·리뷰 문서는 코드 브랜치에 있다: `docs/reviews/stage2_pickle_implementation_and_replay.md` §11,
  `docs/reviews/repro_stage2/`.
