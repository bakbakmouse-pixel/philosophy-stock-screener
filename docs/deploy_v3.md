# v3.3 배포 가이드 — 서버 구동 · 환경변수 · CORS · UI 연동

이 문서는 뮤즈 #153 이 요청한 네 가지(+ #155·#156 보완 세 가지)를 한 곳에 고정한다.

| # | 질문 | 답 |
|---|---|---|
| ① | 서버를 어떻게 띄우나 | [§2 서버 구동 명령](#2-서버-구동-명령) — 로컬 `uvicorn`, `scripts/start_server.sh`, Docker 3가지 |
| ② | 환경변수 기본값과 필수 여부 | [§3 환경변수](#3-환경변수-기본값과-필수-여부) — 필수 항목 없음(전부 기본값 존재). `PYTHONPATH` 만 방법에 따라 필요, `EDGAR_IDENTITY` 는 권장 |
| ③ | CORS 허용 범위 | [§4 CORS 허용 범위](#4-cors-허용-범위) — 기본 `*` 인 이유(§4-1)와 공개 배포 전 제한 방법(§4-2) |
| ④ | UI 가 호출하는 엔드포인트 | [§5 UI 연동 엔드포인트](#5-ui-연동-엔드포인트-목록) — 11개 경로와 쿼리·응답 핵심 필드, 탭 매핑 |
| ⑤ | `GET /` UI 가 실제 API 에 붙어 있는지 확인 순서 | [§7 UI ↔ 실제 API 연결 검증 순서](#7-get--통합-ui--실제-api-연결-검증-순서) — 7단계 + 자동화 스크립트 |

| 항목 | 값 |
|---|---|
| 스키마 버전 | `3.3.0` (`schema_version`) |
| 수식 버전 | `v3-math-1.1.0` (v3.1 과 동일 — 계산식 변경 없음) |
| 규칙 버전 | `v3-rules-1.0.0` |
| 데이터 버전 | `v3-data-1.3.0` |
| Journal 스키마 | `journal-1.0.0` |
| 인용 추출기 | `sources-extract-1.3.0` |
| 브랜치 | `v3-realtime-engine` |
| 계산·응답 계약 | [docs/api_v3_contract.md](api_v3_contract.md) |

v3.3 은 **계산을 바꾸지 않았다**. 더한 것은 ① `CORSMiddleware` 를 환경변수로 제어 ② `GET /` 실시간 웹 대시보드(단일 파일 UI) ③ 컨테이너/스크립트 배포 파일과 이 문서다. `GET /` 는 v3.2 까지 JSON(서비스 정보)을 돌려줬고, 그 JSON 은 `GET /api` 로 옮겼다.

---

## 1. 구성

```
브라우저 ── GET /  ──────────────►  src/api_v3/static/index.html   (단일 파일 UI, 외부 CDN 없음)
   │                                   │  fetch (같은 서버, 상대경로)
   └──────────────────────────────────►├── GET  /api/screen
                                       ├── GET  /api/analyze/{ticker}?as_of=
                                       ├── GET  /api/sources/{ticker}
                                       ├── POST /api/journal · GET /api/journal
                                       └── GET  /api/watch/check
                                                  │
                          SEC EDGAR XBRL companyfacts · submissions · 공시 원문 HTML
                          Yahoo Finance chart v8 · 미 재무부 일별 국채금리 CSV
```

UI 는 **같은 서버의 상대경로 API 만** 호출한다. 별도 프론트 빌드·번들러·CDN 이 없으므로 `GET /` 한 번이면 화면이 뜬다(파일 하나: `src/api_v3/static/index.html`). 화면에 표시되는 모든 숫자는 아래 API 응답에서 온 값이고, 결측(`null`)은 `N/A` 로만 표시한다(가짜 값·추정 값·샘플 행 없음).

---

## 2. 서버 구동 명령

### 2-1. 준비 (세 방법 공통)

```bash
pip install -r requirements.txt      # fastapi 0.168.1 · uvicorn 0.57.0 · httpx 0.29.0 (+edgartools·pandas·pytest)
export EDGAR_IDENTITY="<이름> <실제 이메일>"   # 권장(SEC 정책). 없으면 저장소 기본값 사용
```

### 2-2. 방법 A — uvicorn 직접

```bash
export PYTHONPATH=src                       # ← 이 방법에서는 필수
uvicorn api_v3.app:app --host 0.0.0.0 --port 8000
# 포트를 바꾸려면:  uvicorn api_v3.app:app --host 0.0.0.0 --port ${PORT:-8000}
# 모듈 실행(같은 효과, PORT 환경변수 인식):  PYTHONPATH=src python -m api_v3.app
```

### 2-3. 방법 B — 기동 스크립트 (환경변수 기본값·디렉터리 준비 포함)

```bash
bash scripts/start_server.sh                 # 0.0.0.0:8000
PORT=8766 bash scripts/start_server.sh       # 포트 변경
HOST=127.0.0.1 SCREENER_CORS_ORIGINS=https://muse.example bash scripts/start_server.sh
bash scripts/start_server.sh --reload        # 개발용(인자는 uvicorn 으로 그대로 전달)
```

스크립트가 하는 일: `PYTHONPATH=src` 자동 설정, `SCREENER_CACHE_DIR`·`SCREENER_JOURNAL_PATH` 디렉터리 생성과 쓰기 가능 여부 확인, `EDGAR_IDENTITY` 미설정 시 안내 출력, 실제 적용될 포트·캐시·Journal·CORS 값을 한 번 출력한 뒤 `uvicorn` 을 `exec` 한다.

### 2-4. 방법 C — Docker

```bash
docker build -t investment-screen:v3.3 .
docker run -d --name screener -p 8000:8000 \
  -e EDGAR_IDENTITY="<이름> <실제 이메일>" \
  -e SCREENER_CORS_ORIGINS="https://muse.example" \
  -v screener-data:/app/data \
  investment-screen:v3.3
```

* 베이스: `python:3.12-slim`, 비루트 사용자(`screener`, uid 10001)로 실행.
* 이미지 안의 경로: 코드 `/app/src`, 캐시 `/app/data/v3/cache`, Journal `/app/data/v3/journal.json` (`ENV` 로 지정돼 있다).
* `-v screener-data:/app/data` 를 붙이면 캐시·Journal 이 재시작 후에도 남는다(없으면 컨테이너와 함께 사라진다).
* `EXPOSE 8000`, `HEALTHCHECK` 는 `/api/health` 를 30초마다 확인한다.

### 2-5. 기동 확인

```bash
curl -s http://127.0.0.1:8000/api/health | python -m json.tool | head -20
curl -s -o /dev/null -w '%{http_code} %{content_type}\n' http://127.0.0.1:8000/     # 200 text/html
```

브라우저에서 `http://127.0.0.1:8000/` 을 열면 대시보드가 뜨고, 상단에 고정 배너
**"가설 통과 목록 · DCF 내재가치는 백테스트 전 미검증 가설"** 이 표시된다.
Swagger UI 는 `http://127.0.0.1:8000/docs`.

> 첫 요청이 느린 이유: `GET /api/screen` 은 프리셋 50종목을 실시간으로 스캔한다(SEC companyfacts 7일 캐시가 비어 있으면 수 분). 캐시가 채워진 뒤에는 `TTL_SCREEN`(30분) 동안 즉시 응답한다.

---

## 3. 환경변수 기본값과 필수 여부

**필수 항목은 없다.** 전부 기본값이 있어 환경변수 없이도 기동한다(단, `uvicorn` 을 직접 부르는 방법 A 에서는 `PYTHONPATH` 를 직접 지정해야 한다 — 기동 스크립트와 이미지가 그 일을 대신해 준다). "미설정 시 동작"은 **기본값을 쓰는 것**과 **실패하는 것**을 구분해 적었다.

| 이름 | 필수/선택 | 미설정 시 동작 (기본값 또는 실패) | 용도 | 비고 |
|---|---|---|---|---|
| `PYTHONPATH` | 방법에 따라 필수 | 방법 A(uvicorn 직접): 미설정이면 `ModuleNotFoundError: No module named 'api_v3'` 로 **기동 실패**. 방법 B·C: 스크립트/이미지가 `src`(이미지 `/app/src`)를 자동 지정 | `src` 를 import 경로에 추가 | `scripts/start_server.sh` 는 `PYTHONPATH` 를 스스로 설정하고, `Dockerfile` 은 `ENV PYTHONPATH=/app/src` |
| `EDGAR_IDENTITY` | 선택(권장) | **기본값 사용** — `Junseo Screener v3 hanjo2952@gmail.com` (`config.DEFAULT_SEC_IDENTITY`). 요청은 그대로 나간다. 단, SEC 가 요청을 거부하면 해당 조회는 `502 UPSTREAM_FAILED`(detail 에 `api_status: "error"`) | SEC EDGAR 요청의 `User-Agent`(요청자 식별) | SEC 정책상 **실제 연락 가능한** 이름·이메일 권장. 요청은 초당 8회 이하(`SEC_MAX_REQUESTS_PER_SECOND=8`)로 제한. 결측·오류 시 추정값을 만들지 않는다 |
| `SCREENER_JOURNAL_PATH` | 선택 | **기본값** `data/v3/journal.json`(저장소 루트 기준). 파일이 없으면 빈 Journal 로 시작(첫 저장 시 생성). **디렉터리에 쓸 수 없으면** `POST /api/journal` 은 `500 INTERNAL_ERROR`(저장 실패), `GET /api/journal` 은 빈 목록. **파일이 손상돼 있으면** 빈 Journal 로 읽고 원본을 덮어쓰지 않는다 | 투자 Journal(판정 고정 저장) 파일 경로 | 쓰기 가능한 디렉터리여야 한다(기동 스크립트가 확인·경고). 테스트는 임시 경로를 쓴다. 실제 경로는 `GET /api/journal` 의 `journal_path` 에 표시. 재배포 대상 아님(`.gitignore`) |
| `SCREENER_CACHE_DIR` | 선택 | **기본값** `data/v3/cache`(없으면 자동 생성). **쓸 수 없으면** 캐시 저장만 조용히 건너뛴다 — API 응답은 정상이고 매 요청마다 원천을 다시 조회한다(느려질 뿐 틀리지 않는다) | 캐시 루트. 하위 `screen/`(30분) `analyze/`(6시간) `companyfacts/`(SEC 7일) `sources/`(공시 목록·원문 인용) `company_tickers.json` | **프로세스 시작 전에** 설정해야 한다(모듈 import 시점에 하위 경로가 고정됨). Docker 기본값 `/app/data/v3/cache` |
| `SCREENER_CORS_ORIGINS` | 선택 | **기본값 `*`** — 모든 origin 허용, `allow_credentials=False`. 값이 공백뿐이면 `*` 로 되돌아간다. 목록을 주면 목록 밖 origin 은 CORS 헤더를 못 받는다(프리플라이트 400) | 브라우저 허용 origin 목록(쉼표 구분) | [§4](#4-cors-허용-범위). 기본값의 이유와 운영 제한 방법을 §4-1·§4-2 에 적었다 |
| `PORT` | 선택 | **기본값** `8000` (`config.DEFAULT_PORT`). 숫자가 아니거나 1~65535 밖이면 8000 | uvicorn 바인딩 포트 | `Dockerfile` 의 `CMD`, `scripts/start_server.sh`, `python -m api_v3.app` 이 읽는다. `uvicorn` 을 직접 부를 때는 `--port` 인자를 쓴다 |
| `HOST` | 선택 | **기본값** `0.0.0.0` | 바인딩 주소 | `scripts/start_server.sh` 전용(로컬만 열려면 `127.0.0.1`) |

값 확인:

```bash
curl -s http://127.0.0.1:8000/api | python -m json.tool   # 버전·엔드포인트·적용된 CORS 범위
```

* 유료 API 키·결제는 쓰지 않는다(SEC EDGAR·Yahoo Finance·미 재무부 모두 공개·무료).
* 캐시·Journal·`data/` 는 재배포하지 않는다(`.dockerignore` 에서 제외).

---

## 4. CORS 허용 범위

`SCREENER_CORS_ORIGINS` 하나로 제어한다. 값은 **쉼표 구분 origin** 이고, 앞뒤 공백과 빈 항목은 무시된다.

| 설정값 | `allow_origins` | `allow_credentials` | 의미 |
|---|---|---|---|
| 미설정 / 빈 문자열 | `["*"]` | `False` | 모든 origin 의 브라우저 요청 허용 |
| `https://muse.example` | `["https://muse.example"]` | `False` | 지정 origin 만 허용. 목록 밖 origin 에는 `Access-Control-Allow-Origin` 을 붙이지 않는다(프리플라이트는 400) |
| `https://muse.example,https://app.example` | 위 둘 | `False` | 복수 허용 |

허용 메서드·헤더(고정):

| 항목 | 값 |
|---|---|
| `allow_methods` | `GET`, `POST`, `OPTIONS` |
| `allow_headers` | `Accept`, `Accept-Language`, `Authorization`, `Content-Type`, `Origin`, `User-Agent`, `X-Requested-With` (Starlette 기본 `Content-Language` 추가) |
| `allow_credentials` | 항상 `False` — 이 API 는 쿠키·세션·Basic 인증을 쓰지 않는다 |
| 노출 헤더(`expose_headers`) | 없음(응답 본문만 읽으면 된다) |

### 4-1. 왜 기본값이 `*` 인가

기본값 `*` 는 **개발·로컬·스페이스(화면) 호출 편의**를 위한 선택이다.

* 화면(`/`, 그리고 스페이스에서 부르는 별도 화면)은 서버와 **다른 origin**(`http://localhost:3000`, `https://<스페이스 도메인>`)에서 뜬다. origin 을 미리 알 수 없고 배포마다 달라지므로, 설정 없이 바로 호출되도록 `*` 를 기본으로 둔다. 로컬에서 `curl`·`python` 으로 두드리는 경우와 달리 브라우저 fetch 는 CORS 검사를 받는다.
* 이 API 는 **읽기 위주**(`/api/screen`, `/api/analyze`, `/api/sources`, `/api/journal` 조회)이고 **인증·쿠키·세션이 없다**. `*` 로 열어도 다른 사이트가 사용자의 자격증명을 실어 보낼 수 없다 — `allow_credentials=False` 를 강제해 그 경로를 표준대로 막았다(와일드카드 + 자격증명은 브라우저가 거부한다).
* 기본값을 좁게 잡으면 처음 붙이는 쪽이 CORS 오류부터 만나게 된다. "일단 붙고, 공개 배포 전에 좁힌다"가 이 프로젝트의 배포 순서다.

### 4-2. 공개 배포 전 운영 환경에서의 제한 방법 (권장)

`POST /api/journal` 은 Journal 파일을 **쓰는** 엔드포인트이고 이 서버에는 **인증 계층이 없다**. 신뢰할 수 없는 네트워크에 그대로 노출하면 누구나 판정 기록을 추가할 수 있으므로, **공개 배포 시에는 `*` 대신 실제 화면 origin 목록을 지정하는 것을 권장한다.**

1. 화면이 뜨는 origin 을 확정한다(예: `https://muse.example`, `https://screener.example`).
2. 쉼표로 이어 붙여 환경변수로 넣는다(공백·후행 쉼표 무해).

```bash
# 방법 B: 기동 스크립트
SCREENER_CORS_ORIGINS="https://muse.example,https://screener.example" bash scripts/start_server.sh

# 방법 C: Docker
docker run -d --name screener -p 8000:8000 \
  -e EDGAR_IDENTITY="<이름> <이메일>" \
  -e SCREENER_CORS_ORIGINS="https://muse.example,https://screener.example" \
  -v screener-data:/app/data investment-screen:v3.3

# systemd 등 환경 파일로 관리할 때 (/etc/investment-screen.env)
SCREENER_CORS_ORIGINS=https://muse.example,https://screener.example
```

3. 적용 확인 — **허용 origin 은 헤더가 붙고, 목록 밖 origin 은 붙지 않아야** 한다.

```bash
# 허용: access-control-allow-origin: https://app.example
curl -i https://screener.example/api/universe -H 'Origin: https://app.example'

# 차단: 200 이지만 access-control-* 헤더 없음 (브라우저는 본문을 읽지 못한다)
curl -i https://screener.example/api/universe -H 'Origin: https://evil.example'

# 프리플라이트 차단: 400 Bad Request
curl -i -X OPTIONS https://screener.example/api/analyze/HD \
  -H 'Origin: https://evil.example' -H 'Access-Control-Request-Method: GET'

# 현재 적용된 범위를 서버가 스스로 알려준다
curl -s https://screener.example/api | python -m json.tool | grep -A4 cors
```

4. 서버를 재기동해야 반영된다(CORS 설정은 앱 생성 시 `CORSMiddleware` 에 고정된다).
5. 같은 서버를 여는 CLI·서버 간 호출(`curl`, 스케줄러)은 CORS 와 무관하므로 이 제한의 영향을 받지 않는다.

2026-12-15 실측 결과(`out/v3_3_live_check.json`):

| 확인 | 요청 | 결과 |
|---|---|---|
| 기본 `*` 프리플라이트 | `OPTIONS /api/analyze/HD` + `Origin: https://muse.example` | `200` · `access-control-allow-origin: *` · `allow-methods: GET, POST, OPTIONS` · `allow-credentials` 헤더 없음 |
| 목록 허용 | `GET /api/universe` + `Origin: https://app.example` (목록 지정 서버) | `200` · `access-control-allow-origin: https://app.example` |
| 목록 차단(단순 요청) | `GET /api/universe` + `Origin: https://evil.example` | `200` 이지만 `access-control-*` 헤더 없음 |
| 목록 차단(프리플라이트) | `OPTIONS /api/analyze/HD` + `Origin: https://evil.example` | `400 Bad Request` |

추가 권고: 인증이 필요해지면 `Authorization` 헤더는 이미 허용 목록에 있으므로, 앱 계층에 토큰 검사를 넣고 `SCREENER_CORS_ORIGINS` 는 그대로 좁혀 두면 된다.

---

## 5. UI 연동 엔드포인트 목록

응답 규격의 상세는 [docs/api_v3_contract.md](api_v3_contract.md). 비율은 전부 **소수**(`0.15` = 15%), 결측은 `null`(화면에서 `N/A`).

| 메서드 · 경로 | 쿼리/본문 | 용도 | 응답 핵심 필드 | UI 위치 |
|---|---|---|---|---|
| `GET /` | — | 실시간 웹 대시보드(HTML, 단일 파일) | — | 전체 화면 |
| `GET /api` | — | 서비스 정보·적용된 CORS 범위 | `service`, `schema_version`, `endpoints`, `cors` | 상단 버전 라벨 |
| `GET /api/health` | — | 서버·캐시·Journal 상태 | `status`, `server_time`, `schema_version`, `universe_preset_size`, `journal.entries`, `last_batch_scan_at` | 상단 상태줄(60초마다 갱신) |
| `GET /api/universe` | — | 프리셋 50종목 목록 | `count`, `tickers` | 티커 입력 자동완성 |
| `GET /api/screen` | `limit`(1~100, 기본 20) · `sort`(`score`\|`quality`\|`safety_margin`\|`roic`\|`roe`\|`owner_earnings_yield`\|`ticker`) · `refresh` | 프리셋 실시간 스캔 → 판정·점수 | `items[]{ticker, company_name, label, total_score, quality_score, valuation_score, safety_margin, roic_mean, owner_earnings_yield, price, as_of, api_status}` · `generated_at` · `scanned` · `failed[]` · `disclaimer` · `as_of_note` · `cached` | 탭 ① 표·필터 |
| `GET /api/analyze/{ticker}` | `as_of`(YYYY-MM-DD) · `refresh` | 임의 티커 실시간 분석(판정 재현) | `verdict{label,total_score,quality_score,valuation_score,safety_margin,reason_codes,reasons,warnings}` · `gate{status,checks[]}` · `moat.components{}`(점수 breakdown) · `evidence.metrics{}`(9지표 `verification_status`) · `valuation.dcf{}` · `sources_summary` · `meta{as_of,balance_sheet_as_of,observed_at,is_delayed,api_status,sources}` · `null_fields` | 탭 ② 전체 |
| `GET /api/sources/{ticker}` | `as_of` · `refresh` | SEC 10-K/10-Q 원문 발췌 인용(verbatim) | `citations[]{form,section_label,filing_date,accession,excerpt,char_offset,status,sec_url,verification}` · `filings` · `api_status` | 탭 ② "원문 인용 보기" |
| `POST /api/journal` | 본문 `{ticker, note?, custom_disproof?(문자열/배열), as_of?, refresh?}` → **201** | 판정 스냅샷 + 반증 조건 고정 저장 | `entry_id`, `verdict`, `disproof_conditions[]`, `drift_check{status,...}` | 탭 ② "이 판정을 Journal 에 저장" |
| `GET /api/journal` | `ticker` · `refresh` | 저장 목록 + 현재 분석 대조 | `count`, `drift_summary{intact,warning,disproved,unknown}`, `entries[]{entry_id,created_at,ticker,verdict,price,disproof_conditions,drift_check{status,notes,triggered_conditions,deltas,new_filings}}` | 탭 ③ 표·상세 |
| `GET /api/journal/{entry_id}` | `refresh` | 항목 하나 + 대조 | 위와 동일(단일) | — (API 전용) |
| `GET /api/watch/check` | `tickers`(쉼표) · `price_threshold`(0< x ≤1, 기본 0.05) · `force_drift` | 조건 발화 워치 | `summary{checked,triggered,by_code{NEW_FILING,PRICE_MOVE,DRIFT_STATUS_CHANGE}}`, `items[]{ticker,trigger_codes,reasons,recommended_action,baseline,current}`, `trigger_codes[]` | 탭 ③ "워치 실행" |

### 5-1. 탭 ↔ 엔드포인트 매핑

| 탭 | 호출 | 화면 규칙 |
|---|---|---|
| ① 실시간 스크리닝 | `GET /api/screen?limit=50&sort=…` | `PASS`/`WATCH`/`FAIL` 필터와 건수, 총점·질·밸류·안전마진(`null`→`N/A`), 행 클릭 시 ②로 이동해 그 티커 분석, 실패 종목은 `failed[]` 사유 표시 |
| ② 종목 실시간 분석 | `GET /api/analyze/{ticker}` (+`as_of`), `GET /api/sources/{ticker}`, `POST /api/journal` | 3대 가설 카드 + 7항목 점수 breakdown, 하드 필터 표와 사유 코드, `evidence` 9지표 배지(`verified` 초록/`mismatch` 빨강/`NOT_EVALUABLE` 회색), DCF 블록에 **미검증 가설** 표시, 원문 인용 보기, Journal 저장 |
| ③ Journal & 워치 | `GET /api/journal`, `GET /api/watch/check` | 저장 목록 + `drift_check` 배지(`intact`/`warning`/`disproved`/`unknown`), 항목 클릭 시 저장 판정 vs 현재 대조·성립 반증 조건, 워치 실행 후 `NEW_FILING`·`PRICE_MOVE`·`DRIFT_STATUS_CHANGE` 발화 종목과 권고(`REANALYZE`) |

### 5-2. 화면에 반드시 남는 문구·표기

* 상단 고정 배너: **"가설 통과 목록 · DCF 내재가치는 백테스트 전 미검증 가설"** (스크롤해도 상단 유지).
* `/api/screen` 의 `disclaimer`·`as_of_note`, `valuation.dcf.disclaimer` 를 화면에 그대로 노출한다.
* 결측은 숫자 대신 `N/A`. 0·추정치로 채우지 않는다. 어떤 값이 왜 비었는지는 `null_fields`·`reason_codes` 로 보여준다.
* 데이터마다 `meta.observed_at`(관측시각), `meta.is_delayed`(지연 여부), `meta.sources`(원천)를 표시한다.

---

## 6. 오류·상태 규격 (UI 가 그대로 표시)

```json
{"error": {"code": "TICKER_NOT_FOUND", "message": "SEC 티커 목록에 없는 티커입니다: ZZZZ",
           "detail": {"ticker": "ZZZZ"}}}
```

| HTTP | `error.code` | 발생 조건 |
|---|---|---|
| 400 | `INVALID_PARAMETER` | 쿼리·본문 형식/범위 오류(`limit=0`, 잘못된 `sort`, `as_of` 형식·미래 날짜, `price_threshold` 범위) |
| 404 | `TICKER_NOT_FOUND` / `JOURNAL_ENTRY_NOT_FOUND` | SEC 티커 목록에 없음 / 없는 `entry_id` |
| 422 | `INSUFFICIENT_DATA` | 10-K 시계열 3개년 미만 또는 핵심 항목 결측 |
| 502 | `UPSTREAM_FAILED` | SEC companyfacts·공시 목록 조회 실패(캐시도 없음) |
| 500 | `INTERNAL_ERROR` | 그 밖의 서버 예외 |

`/api/screen` 은 개별 종목 실패로 200 을 깨지 않는다. 실패 종목은 `failed[]{ticker,code,message,detail}` 에 남고 UI 는 표 아래에 그대로 보여준다.

---

## 7. `GET /` 통합 UI ↔ 실제 API 연결 검증 순서

화면이 **실제 API 에 붙어 있는지**는 아래 순서로 확인한다(각 단계는 독립적으로 실패를 알려준다). `BASE` 는 서버 주소다.

| 단계 | 확인 대상 | 명령 | 기대 결과 | 실패 시 보는 곳 |
|---|---|---|---|---|
| 1 | 서버가 살아 있고 버전이 v3.3 인가 | `curl -s $BASE/api/health` | `status: "ok"`, `schema_version: "3.3.0"`, `universe_preset_size: 50` | 기동 로그, `universe_api_status`(`error` 면 SEC 접근 문제) |
| 2 | `GET /` 가 **HTML** 을 주는가(JSON 이 아님) | `curl -s -o /dev/null -w '%{http_code} %{content_type}\n' $BASE/` | `200 text/html; charset=utf-8` | `src/api_v3/static/index.html` 존재 여부(404 면 파일 누락) |
| 3 | 화면이 부르는 endpoint 문자열·고정 배너가 페이지에 있는가 | `curl -s $BASE/ \| grep -c "가설 통과 목록"` / `grep -o "/api/[a-z/{}\-]*"` | 배너 1회 이상, `/api/screen` `/api/analyze/` `/api/sources/` `/api/journal` `/api/watch/check` 모두 등장 | HTML 편집 오류 |
| 4 | 적용될 CORS 범위가 서버가 아는 값과 같은가 | `curl -s $BASE/api` | `cors.allow_origins` 가 설정값(`["*"]` 또는 목록), `allow_credentials: false` | `SCREENER_CORS_ORIGINS`, 재기동 여부 |
| 5 | 탭 ① 의 데이터源: `/api/screen` 이 50종목을 실제로 계산하는가 | `curl -s "$BASE/api/screen?limit=50" \| python -m json.tool \| head` | `scanned: 50`, `items` 50건, `failed: []`, `items[].label ∈ {PASS,WATCH,FAIL}`, `disclaimer` 존재 (`cached: true/false` 는 무관) | `failed[]` 사유, 서버 로그 |
| 6 | 탭 ② 의 데이터源: `/api/analyze/HD` 가 판정·가설·evidence·DCF 를 주는가 | `curl -s $BASE/api/analyze/HD` | `verdict.label`, `moat.components` 7개, `evidence.metrics` 9개(모두 `verification_status`), `valuation.dcf.status: "ok"`, `sources_summary.sources_endpoint` | 422/502 envelope, `null_fields` |
| 7 | 탭 ② "원문 인용 보기": `/api/sources/HD` 가 SEC 원문 발췌를 주는가 | `curl -s $BASE/api/sources/HD` | `citations` 6건 내외, `status: "verified"`, `excerpt` 300자 내외, `verification.offset_matches: true` | `api_status: "partial"`, `null_fields` |
| 8 | 탭 ② 저장 → 탭 ③ 목록: `POST /api/journal` 이 쓰고 `GET /api/journal` 이 읽는가 | `curl -X POST $BASE/api/journal -H 'Content-Type: application/json' -d '{"ticker":"HD","note":"검증"}'` → `curl -s $BASE/api/journal` | POST `201` + `entry_id`, GET `count ≥ 1`, `entries[].drift_check.status ∈ {intact,warning,disproved,unknown}` | `journal_path` 쓰기 권한(500 이면 권한 문제) |
| 9 | 탭 ③ "워치 실행": `/api/watch/check` 가 발화 코드를 주는가 | `curl -s "$BASE/api/watch/check?force_drift=true"` | `trigger_codes` 3종, `summary.by_code`, `items[].recommended_action ∈ {REANALYZE, NONE}` | 대상 0건이면 Journal 이 비었는지 확인 |
| 10 | 브라우저에서 실제로 붙는가 | 브라우저 개발자도구 → Network 에서 `/` 로드 후 | 요청이 **모두 같은 origin 의 `/api/*`** 이고 외부 CDN·번들 요청 없음. 행 클릭→`/api/analyze/…`, "원문 인용 보기"→`/api/sources/…`, "저장"→`POST /api/journal`, "워치 실행"→`/api/watch/check` 가 각각 발생 | 콘솔 오류, CORS 오류(§4-2 3번) |
| 11 | 결측·오류가 화면에서 숨지 않는가 | `curl -s $BASE/api/analyze/ZZZZ`, `curl -s "$BASE/api/screen?limit=0"` | `404 TICKER_NOT_FOUND`, `400 INVALID_PARAMETER` envelope → UI 는 코드·메시지를 그대로 표시. `null` 값은 `N/A` | 화면에 사유가 안 보이면 UI 오류 |

자동화(같은 순서를 스크립트로 고정):

```bash
# ① HTTP 실호출: 두 서버(기본 CORS / 목록 CORS)를 띄워 위 1~9·11 을 확인 → out/v3_3_live_check.json
bash scripts/run_v3_3_live_check.sh

# ② UI 렌더 로직: index.html 의 스크립트를 실제 응답 JSON 으로 실행해 탭별 렌더 결과를 검사
#    (DOM 스텁 사용 — 브라우저 없이 렌더 함수를 그대로 돌린다) → out/v3_3_ui_render_check.json
/workspace/.local/lib/python3.12/site-packages/playwright/driver/node scripts/run_v3_3_ui_render_check.js

# ③ (Chromium 이 있는 환경에서만) 실제 브라우저로 클릭·스크린샷까지 — 위 표 10번의 자동판
#    python3 scripts/run_v3_3_ui_check.py     # 브라우저 바이너리 필요(playwright install chromium)
```

`run_v3_3_ui_render_check.js` 는 `loadHealth`/`loadUniverse`/`loadScreen` 이 실제로 `/api/health`·`/api/universe`·`/api/screen?limit=50&sort=score` 를 호출하는지, 탭 ① 표 50행·PASS/WATCH/FAIL 배지, 탭 ② 3대 가설 카드·evidence 9배지·DCF 미검증 가설 태그, 원문 인용 6블록, 탭 ③ Journal 행·drift 배지·워치 표를 검사하고, `null → N/A`·HTML 이스케이프도 함께 확인한다.

> 이 저장소 개발 환경에는 Chromium 바이너리가 없어(설치 다운로드 차단) **실제 브라우저 클릭·스크린샷 검증은 하지 못했다.** 그래서 위 10번은 배포 후 브라우저에서 한 번 수행해야 하고, 자동 검증은 ① HTTP 실호출 + ② 렌더 로직 실행까지다. 이 사실은 §8 에도 `N/A` 로 적었다.

---

## 8. 검증 기록 (2026-12-15 실측)

실행 명령과 원본: `out/v3_3_live_check.json`, `out/v3_3_ui_render_check.json`, `out/v3_3_*.json`(응답 원본), `logs`. 아래는 그 결과만 옮긴 것이다.

| # | 확인 | 방법 | 결과 |
|---|---|---|---|
| 1 | `GET /` 200 HTML | `curl -w '%{http_code} %{content_type}'` | **200 `text/html; charset=utf-8`** (62,831 bytes) |
| 2 | 고정 배너·3탭·API 경로 문자열 | 응답 본문 grep | 배너 1회, 3탭 모두 존재, 5개 endpoint(`/api/screen`·`/api/analyze/`·`/api/sources/`·`/api/journal`·`/api/watch/check`) 모두 등장 |
| 3 | CORS 프리플라이트(기본 `*`) | `OPTIONS /api/analyze/HD` + `Origin` | **200**, `allow-origin: *`, `allow-methods: GET, POST, OPTIONS`, `allow-credentials` 없음 |
| 4 | CORS 목록 지정 | `SCREENER_CORS_ORIGINS=https://muse.example,https://app.example` 서버 재기동 후 curl | 허용 origin → `allow-origin: https://app.example` / 목록 밖 → 헤더 없음(200) · 프리플라이트 **400** |
| 5 | `GET /api/health` | `curl` | `status: ok`, `schema_version: 3.3.0`, `formula_version: v3-math-1.1.0`, `universe_preset_size: 50`, `universe_index_size: 10348`, `universe_api_status: cached` |
| 6 | `GET /api/screen?limit=50` | `curl`(실시간 SEC·Yahoo) | `scanned: 50`, `items: 50`, `failed: 0`, 판정 분포 **PASS 3 / WATCH 28 / FAIL 19** |
| 7 | `GET /api/analyze/HD` | `curl` | `WATCH`, 총점 64.08, 안전마진 -44.5%, `moat.components` 7개, `evidence` 9지표 **전부 `verified`**, `dcf.status: ok`(내재가치 163.75 / 235.06 / 291.90), `sources_summary.citation_count: 6` |
| 8 | `GET /api/sources/HD` | `curl` | `api_status: ok`, 인용 **6건 전부 `verified`**, 발췌 317~570자, `offset_matches: true` 6/6 |
| 9 | `POST /api/journal` → `GET /api/journal` | 임시 `SCREENER_JOURNAL_PATH` 로 HD·LOW 저장 후 조회 | POST **201** (`entry_id` 발급, 반증 조건 11건), GET `count: 2`, `drift_summary: {intact: 2}` |
| 10 | `GET /api/watch/check?force_drift=true` | `curl` | `checked: 2`, `triggered: 0`, `by_code` 3종 0, `recommended_action: NONE` (기준선이 방금 저장된 판정이라 새 공시·가격 변동 없음 — 발화 로직 자체는 v3.2 스모크에서 `NEW_FILING`·`DRIFT_STATUS_CHANGE` 발화로 확인됨) |
| 11 | 오류 envelope | `curl` | `/api/analyze/ZZZZ` → **404 `TICKER_NOT_FOUND`**, `/api/screen?limit=0` → **400 `INVALID_PARAMETER`** |
| 12 | UI 렌더 로직(실제 응답 JSON) | `node scripts/run_v3_3_ui_render_check.js` | 시작 시 `/api/health`·`/api/universe`·`/api/screen?limit=50&sort=score` 호출, 탭① **50행**(PASS 3/WATCH 28/FAIL 19), 탭② **가설 카드 3·evidence 9·breakdown 7행**, DCF "미검증 가설" 태그, 원문 인용 **6블록**, 탭③ **Journal 2행**·워치 표, `null → N/A`, HTML 이스케이프 통과 · 오류 0건 |
| 13 | 실제 브라우저 클릭·스크린샷 | Chromium 없음(다운로드 차단) | **N/A — 수행하지 못했다.** 배포 환경에서 §7 표 10번으로 1회 확인 필요 |
| 14 | `pytest` 전체 | `python -m pytest -q` | **237 passed** (기존 220 + v3.3 17건), 실패 0 |
| 15 | Docker 이미지 빌드 | `docker build` | **N/A — 이 환경에 docker/podman 이 없다.** Dockerfile 은 정적 검토만 했고 이미지 빌드·기동은 검증하지 못했다 |

---

## 9. 운영 체크리스트

1. `EDGAR_IDENTITY` 에 실제 연락처를 넣었다.
2. `SCREENER_CACHE_DIR`·`SCREENER_JOURNAL_PATH` 가 **쓰기 가능한 볼륨**을 가리킨다(컨테이너면 `-v`).
3. 인터넷 노출 시 `SCREENER_CORS_ORIGINS` 를 화면 origin 목록으로 좁혔다(§4-2).
4. `/api/health` 가 `status: "ok"` 이고 `universe_api_status` 가 `ok`/`cached` 인지 확인했다.
5. 배치 스캔을 미리 한 번 돌려 캐시를 채웠다: `PYTHONPATH=src python scripts/run_batch_screen.py --limit 50 --out out/v3_screen.json`.
6. 워치를 스케줄러에 붙였다면 종료 코드 규약(0=발화 있음, 3=없음, 2=오류)을 확인했다.
7. `GET /` 를 열어 §7 표의 10번(브라우저 Network)을 한 번 확인했다.

## 10. 트러블슈팅

| 증상 | 원인 | 확인·조치 |
|---|---|---|
| 기동 직후 `GET /` 404 | `src/api_v3/static/index.html` 누락(배포 시 static 디렉터리 제외) | 이미지/압축본에 `src/api_v3/static/` 이 들어갔는지 확인 |
| `ModuleNotFoundError: No module named 'api_v3'` | `PYTHONPATH` 미설정(방법 A) | `export PYTHONPATH=src` 또는 `scripts/start_server.sh` 사용 |
| `GET /api/analyze/...` 502 `UPSTREAM_FAILED` | SEC 요청 거부·네트워크 차단·캐시 없음 | `EDGAR_IDENTITY` 설정, 초당 8요청 제한 준수, `detail.api_status` 확인 |
| 403/`User-Agent` 관련 오류 | SEC 정책 위반(식별자 없음·과도한 요청) | 실제 이메일로 `EDGAR_IDENTITY` 지정, 재시도 백오프 대기 |
| `POST /api/journal` 500 | Journal 경로 쓰기 불가·파일 손상 | `journal_path` 쓰기 권한 확인. 손상 파일은 빈 Journal 로 읽고 덮어쓰지 않는다(원본 보존) — 백업 후 이동 |
| 브라우저에서 CORS 오류 | origin 목록에 화면 origin 누락 | `SCREENER_CORS_ORIGINS` 에 `https://<화면 도메인>` 추가 후 **재기동** |
| 첫 `GET /api/screen` 이 매우 느림 | 50종목 실시간 스캔(캐시 비어 있음) | 배치 스캔으로 캐시 예열, 이후 30분 캐시 응답 |
| `SCREENER_CACHE_DIR` 를 바꿨는데 반영 안 됨 | 모듈 import 시점에 경로 고정 | 프로세스를 완전히 재시작(환경변수는 기동 전에 설정) |
| 포트 충돌 | 8000 사용 중 | `PORT=8766` 또는 `--port` 변경 |

---

## 11. 이번 버전에서 추가·변경된 파일

| 파일 | 내용 |
|---|---|
| `src/api_v3/app.py` | `create_app()` 팩토리, `CORSMiddleware` 환경변수 연동, `GET /` → HTML 대시보드, 서비스 정보는 `GET /api` 로 이동 |
| `src/api_v3/static/index.html` | 단일 파일 실시간 웹 대시보드(3탭, 실제 API 만 호출) |
| `src/screener_v3/config.py` | `SCREENER_CORS_ORIGINS`·`SCREENER_CACHE_DIR`·`PORT` 처리(`cors_settings()`, `cache_root()`, `server_port()`), `SCHEMA_VERSION` `3.3.0` |
| `Dockerfile` · `.dockerignore` | Python 3.12-slim 이미지, 비루트 실행, `/api/health` 헬스체크, 상태 볼륨 |
| `scripts/start_server.sh` | 환경변수 기본값·디렉터리 준비·기동 |
| `scripts/run_v3_3_live_check.sh` | HTTP 실호출 검증(기본/목록 CORS 두 서버, 응답 원본 저장) |
| `scripts/run_v3_3_ui_render_check.js` | UI 스크립트를 실제 응답 JSON 으로 실행하는 렌더 검증(DOM 스텁) |
| `docs/deploy_v3.md` | 이 문서(뮤즈 #153 네 가지 + #155·#156 세 가지) |
| `docs/api_v3_contract.md` | §0-4 v3.3 변경 요약, 엔드포인트 표(`GET /`·`GET /api`), §18 CORS·배포 환경 |
| `tests/test_v3_3_deploy_ui.py` | CORS(기본/목록)·`GET /` 200 HTML·단일 파일 UI·환경변수 기본값·문서 항목 검사 |

## 12. 테스트

```bash
python -m pytest tests -q     # 237 passed (2026-12-15)
```

v3.3 추가분 17건: `tests/test_v3_3_deploy_ui.py` — 대시보드 HTML·배너 고정, 외부 CDN/가짜 데이터 없음, `GET /api` 이동, CORS 기본/목록/프리플라이트, `cors_settings()`·`cache_root()`·`server_port()` 기본값, Journal 경로 환경변수, 이 문서의 필수 항목(네 가지 질문 + CORS 기본값 이유·운영 제한 절차 + 환경변수 필수/미설정 동작 + UI↔API 검증 순서) 존재.
