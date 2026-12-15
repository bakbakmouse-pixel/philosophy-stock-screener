# ADR: Loupist 아키텍처 클린룸 차용 결정 기록

- **날짜**: 2026-12-15
- **상태**: 합의 (구현 전 라이선스·범위 기록)
- **참고 출처**: `https://github.com/loupistai/loupist` (**AGPL-3.0-only**)

## 1. 라이선스 및 클린룸 원칙

1. `loupist` 저장소는 **AGPL-3.0-only** 라이선스를 사용하므로, 소스 코드·프롬프트 문구·JSON 스키마 텍스트·상표/로고를 **일체 복사하거나 번역·수정하여 병합하지 않는다.**
2. 오직 공개된 **설계 개념(Architecture Pattern)**만 참고해, 우리 v3 코드베이스(`philosophy-stock-screener`)의 자체 구조와 데이터 모델로 클린룸 재구현(Clean-room implementation)한다.
3. **AGPL-3.0 §13(네트워크 상호작용 조항)**: AGPL 은 사용자가 네트워크를 통해 프로그램과 상호작용할 때 해당 소스 전체를 제공할 의무를 진다. 우리 v3 는 `/api/analyze`·`/api/screen`·`/api/journal` 을 **HTTP 로 서비스하는 서버**이므로, Loupist 코드를 한 줄이라도 섞으면 이 API 서버 전체의 소스 공개 의무가 발생한다. 그것이 우리 정책(원본 시계열 비재배포, 내부 계산식 비공개)과 정면으로 충돌하므로 **복사를 금지하는 첫 번째 이유**다.
4. **공유 팩 금지**: Loupist 가 배포하는 공유 팩·프롬프트 팩 등은 별도 라이선스(**CC-BY-NC-SA**)다. 비상업 조건과 동일조건변경(SA) 조건이 붙어 우리 코드베이스에 섞을 수 없으므로, 공유 팩도 **열람·복사·번역 모두 하지 않는다.**
5. **가격 데이터 재배포 약관 확인 필요**: Yahoo Finance 공개 chart API·stockanalysis 등에서 받은 일별 시세는 **재배포 권리가 확인되지 않은 데이터**다. 현재 v3 는 원본 시계열을 `.gitignore`(`data/prices/raw/`, `data/v3/cache/`)로 제외하고 인용 종가만 `out/*.json` 에 남긴다. 외부에 데이터를 제공하는 화면·API 를 만들 때는 각 원천의 약관(재배포·캐시·표시 조건)을 **별도로 확인**해야 하며, 이 ADR 은 그 확인을 대신하지 않는다.
6. **클린룸 절차**: 구현자는 Loupist 소스·공유 팩을 **직접 열람하거나 복사하지 않는다.** 구현 근거는 ① 이 ADR 의 개념 표 ② 우리 자체 API 명세(`docs/api_v3_contract.md`) ③ SEC·Yahoo 공개 데이터 사양뿐이다. 새 개념을 차용할 때도 "무엇을 왜 만드는가"만 적고, 상대 구현의 코드·문구·스키마 텍스트를 참조하지 않는다.

## 2. 채택할 설계 개념 및 우리 v3 구현과의 차이

| 적용 순서 | 채택 개념 | 우리 v3 구현과의 차이 및 반영 방향 |
| --- | --- | --- |
| 1 | **`evidence` 숫자 검증 필드** | 기존 v3는 `tag_usage`·`formula`를 분리해 두었으나, 모든 핵심 수치마다 원공시 XBRL 태그·기간·수식·대조 상태(`verified` / `mismatch` / `NOT_EVALUABLE`)를 한 객체로 묶는 `evidence` 블록을 표준화한다. **(v3.1.0 구현 완료 — `src/screener_v3/math_engine.py: build_evidence`)** |
| 2 | **투자 `Journal` (판정·반증 고정 저장)** | 기존 v3는 실시간 단발 응답(`out/v3_*.json`)만 저장한다. 판정 시점의 입력값·가설·반증 조건을 고정 저장하고, 다음 분기 실적 공시와 자동 대조하는 자체 Journal 모듈을 추가한다. **(v3.1.0 구현 완료 — `src/screener_v3/journal.py`, `data/v3/journal.json`)** |
| 3 | **`Source` 원문 인용 보존** | 웹 검색 요약이 아니라 SEC EDGAR 10-K/10-Q 원문 구간(MD&A·위험요인·재무제표·주석)과 Accession/URL·문자 오프셋을 연결해 저장한다. **(v3.2.0 구현 완료 — `src/screener_v3/sources.py`, `GET /api/sources/{ticker}`, 계약 §16)** |
| 4 | **`as_of` 시간축 재현** | 이미 v1/v2에서 A/B 관측일 동결(`decisions.json`)을 구현했으므로, 이를 v3 실시간 엔진에도 `as_of` 필터(공시 제출일 `filed <= as_of` 필터링)로 확장한다. **(v3.1.0 구현 완료 — 가격·금리·주식분할까지 그 시점으로 고정, 정정공시는 범위 안 최신 `filed` 우선)** |
| 5 | **조건 발화 시 재분석 스케줄** | 매 주기 무조건 전체 LLM 분석을 돌리지 않고, 새 공시(10-K/10-Q)·가격 임계치 변화·판정 악화가 감지된 종목만 재계산하는 경량 워치 스크립트로 연결한다. **(v3.2.0 구현 완료 — `src/screener_v3/watch.py`, `GET /api/watch/check`, `scripts/check_watch_triggers.py`, 계약 §17)** |

> **참고**: 다중 에이전트 토론·리스크 매니저 역할 분리는 `loupist` 코드를 옮기지 않고, 피클(수집·정량 수학 엔진)과 뮤즈(UI·해석 로직)의 기존 분담 구조 위에서 자체 설계로 유지한다.

## 3. v3.1.0 클린룸 이행 기록 (2026-12-15)

- 구현자는 Loupist 저장소의 소스·프롬프트·공유 팩을 **열람하거나 복사하지 않았고**, 이 ADR §2 의 개념 표와 `docs/api_v3_contract.md` 자체 명세, SEC·Yahoo 공개 데이터 사양만으로 `evidence`·`Journal`·`as_of` 를 자체 설계·구현했다.
- 클래스·함수 이름, 응답 키, 판정 규칙(`drift_check` 의 `intact`/`warning`/`disproved`, 자동 반증 조건 10종, `verified`/`mismatch`/`NOT_EVALUABLE`)은 모두 이 저장소의 기존 v3 구조(`math_engine`·`data`·`service`)와 계약 문서를 기준으로 새로 정한 것이다.
- `evidence` 의 결측 상태는 문자열 `"null"` 이 아니라 **`NOT_EVALUABLE`** 로 통일했다 — 계약 §1-2 의 "숫자·객체는 `null`, 상태는 고정 enum" 원칙을 따른 것이다. `"null"` 은 상태 enum 자리에 들어갈 수 없다.
- 구현 결과의 검증 근거: `tests/test_v3_evidence.py`(12), `tests/test_v3_journal.py`(19), `tests/test_v3_as_of.py`(14), 및 실데이터 `out/v3_1_*.json`.

## 4. v3.2.0 클린룸 이행 기록 (2026-12-15) — `Source` 원문 인용 · 조건 발화 워치

- 구현자는 이번에도 Loupist 저장소의 소스·프롬프트·공유 팩을 **열람하거나 복사하지 않았고**, §2 의 개념 표(3번 `Source` 원문 인용 보존 · 5번 조건 발화 시 재분석)와 `docs/api_v3_contract.md` 자체 명세, SEC EDGAR 공개 데이터 사양(`submissions` API·Archives 원문 문서)만으로 자체 설계·구현했다.
- `Source` 의 클래스·함수(`load_submissions`·`extract_document`·`find_section`·`cut_excerpt`·`build_sources`)과 응답 키(`accession`·`section`·`excerpt`·`char_offset`·`sec_url`·`status`)는 이 저장소의 v3 구조(`edgar`·`data`·`service`)와 계약 문서의 표기 원칙(`verified`/`NOT_EVALUABLE`, `null` 규칙)을 기준으로 새로 정했다.
- 원문 인용은 **2차 요약을 만들지 않는다**는 원칙을 코드로 강제했다: 발췌는 정제 텍스트의 부분 문자열이고, 생성 시점에 `text[offset:offset+len] == excerpt` 를 실제로 검사해 통과한 것만 `verified` 다(§16-4 `verification`). 공시·섹션을 못 얻으면 `excerpt: null` + `NOT_EVALUABLE` 이며 요약·추정으로 채우지 않는다.
- 워치는 **판정을 새로 만들지 않는다** — `NEW_FILING`·`PRICE_MOVE`·`DRIFT_STATUS_CHANGE` 세 가지 트리거만 계산하고 `recommended_action`(`REANALYZE`/`NONE`)을 돌려준다. 확인하지 못한 검사는 `unknown`(발화 아님)으로 남겨 '모름'과 '조용함'을 구분한다.
- 스케줄러 연결은 이 저장소의 scheduled action 규약에 맡기고, CLI 종료 코드(0 발화 / 3 없음 / 2 오류)만 고정했다.
- 구현 결과의 검증 근거: `tests/test_v3_2_sources_watch.py`(28), 전체 `pytest` 220 passed, 실데이터 `out/v3_2_sources_HD.json`·`out/v3_2_sources_LOW.json`(각 6건 `verified`), `out/v3_2_watch_journal.json`·`out/v3_2_smoke.json`.
