# v3.3 배포 가이드 — 서버 구동 · 환경변수 · CORS · UI 연동 (보안 보강 v3.3.1 포함)

이 문서는 뮤즈 #153 이 요청한 네 가지(+ #155·#156 보완 세 가지)를 한 곳에 고정하고,
공개 배포 전 보안 보강(v3.3.1)의 기본값을 함께 적는다.

| # | 질문 | 답 |
|---|---|---|
| ① | 서버를 어떻게 띄우나 | [§2 서버 구동 명령](#2-서버-구동-명령) — 로컬 `uvicorn`, `scripts/start_server.sh`, Docker 3가지. **기본 바인딩은 `127.0.0.1`** |
| ② | 환경변수 기본값과 필수 여부 | [§3 환경변수](#3-환경변수-기본값과-필수-여부) — 필수 항목 없음(전부 기본값 존재). `PYTHONPATH` 만 방법에 따라 필요, `EDGAR_IDENTITY` 는 권장 |
| ③ | CORS 허용 범위 | [§4 CORS 허용 범위](#4-cors-허용-범위) — **기본값은 로컬 개발 주소만**(§4-1), 공개 배포 전 제한 방법(§4-2), 쓰기 API 보호(§4-3) |
| ④ | UI 가 호출하는 엔드포인트 | [§5 UI 연동 엔드포인트](#5-ui-연동-엔드포인트-목록) — 11개 경로와 쿼리·응답 핵심 필드, 탭 매핑 |
| ⑤ | `GET /` UI 가 실제 API 에 붙어 있는지 확인 순서 | [§7 UI ↔ 실제 API 연결 검증 순서](#7-get--통합-ui--실제-api-연결-검증-순서) — 7단계 + 자동화 스크립트 |
| ⑥ | 공개 배포 전 보안 기본값 | [§4-3 쓰기 API 보호](#4-3-쓰기-apijournal-보호--screener_write_token) · `SCREENER_WRITE_TOKEN`(미설정 = 읽기 전용) · `HOST`(기본 루프백) · `EDGAR_IDENTITY` 상태 표기 |

| 항목 | 값 |
|---|---|
| 스키마 버전 | `3.3.3` (`schema_version`, v3.3.2 + P0 2건: 시총·PASS 입력 검증, verification_status `value_present` 분리) |
| 수식 버전 | `v3-math-1.3.0` (주식수 age 540일 잠정 · 다중 클래스 환산 불가 시총 N/A · 핵심 입력 결측 PASS 보류) |
| 규칙 버전 | `v3-rules-1.0.2` (`STALE_SHARES` · `MARKET_CAP_NA` · `MISSING_CORE_INPUT`) |
| 데이터 버전 | `v3-data-1.4.0` (`latest_instant_series`·shares 반환에 `accn`) |
| Journal 스키마 | `journal-1.0.0` |
| 인용 추출기 | `sources-extract-1.3.0` |
| 브랜치 | `v3-realtime-engine` |
| 계산·응답 계약 | [docs/api_v3_contract.md](api_v3_contract.md) |

v3.3 은 **계산을 바꾸지 않았다**. 더한 것은 ① `CORSMiddleware` 를 환경변수로 제어 ② `GET /` 실시간 웹 대시보드(단일 파일 UI) ③ 컨테이너/스크립트 배포 파일과 이 문서다. `GET /` 는 v3.2 까지 JSON(서비스 정보)을 돌려줬고, 그 JSON 은 `GET /api` 로 옮겼다.

**v3.3.3(P0 2건 — 셋톡 #194 뮤즈 지시)** — ① 주식수 기준일이 가격 기준일보다 `MAX_SHARES_AGE_DAYS`(잠정 540일) 초과 오래됐거나 집계 희석주식수 없이 표지 주식수가 일부 클래스만 커버하면 그 주식수로 시총을 계산하지 않고 시총·안전마진을 `null`(N/A)로 둔다. ② 시총 N/A 종목은 WATCH 상한 + `MARKET_CAP_NA`(오래된 주식수면 `STALE_SHARES`). ③ `evidence.metrics.*.verification_status` 를 `verified`/`value_present`/`mismatch`/`NOT_EVALUABLE` 로 분리(`verified` 는 통과 검사 1개 이상일 때만). ④ `CORE_INPUT_FIELDS`(roic·gpa·opm·roe·owner_earnings·fcf_conversion) 결측 시 WATCH 상한 + `MISSING_CORE_INPUT` + 결측 목록·충족률. 상세는 [api_v3_contract.md](api_v3_contract.md) §0-7.

**v3.3.2(결함 2건 수정 · 수치별 출처)** — ① ROIC 표준편차 페널티 스케일을 소수 단위 `0.08` 로 바로잡았다. ② `moat.coverage` 가 잠정 하한 `MIN_MOAT_COVERAGE`(0.60, 확정 기준 아님) 미만이면 점수는 그대로 보이되 `verdict.label` 을 WATCH 이하로 제한하고 `LOW_COVERAGE` 를 붙인다(`verdict.label` 은 PASS/WATCH/FAIL 만 사용, `NOT_EVALUABLE` 쓰지 않음). ③ `edgar.latest_instant_series` 반환에 `accn` 을 더하고 `moat.components.*`·`gate.checks[]`·`valuation.source_lineage`·`evidence.metrics.*`·최상위 `source_lineage` 에 연도별 `tag·accn·form·filed·period_end` 배열을 붙였다. ④ `GET /` UI 가 각 수치 아래에 이 출처를 표시한다.

**v3.3.1(공개 배포 전 보안 보강)** — 판정·수식·응답 필드는 그대로이고 기본값만 안전한 쪽으로 바꿨다.

| # | 보강 | 기본 동작 |
|---|---|---|
| 1 | 로컬 바인딩 | `HOST` 기본값이 `0.0.0.0` → **`127.0.0.1`**. 외부 노출은 `HOST` 를 명시할 때만 |
| 2 | CORS 기본값 | `*` → **로컬 개발 주소**(`http://127.0.0.1:<PORT>`, `http://localhost:<PORT>`). 외부 origin 은 `SCREENER_CORS_ORIGINS` 로 명시 |
| 3 | 쓰기 API 보호 | `POST /api/journal` 에 토큰 인증. `SCREENER_WRITE_TOKEN` 미설정이면 **읽기 전용**(`403 WRITE_READ_ONLY`), 불일치·누락은 `401 WRITE_AUTH_REQUIRED`, 일치 시에만 저장 |
| 4 | `EDGAR_IDENTITY` 상태 | 미설정·예시값이면 기동 로그 경고 + `GET /api/health` 의 `security.edgar_identity.status`(`default`/`dummy`)·`security.warnings` 표기 |
| 5 | Journal 저장 오류 UI | `GET /` 에서 저장 실패(401/403/500)를 원인별 문구로 표시하고, 선택 쓰기 토큰 입력란(`Authorization: Bearer`)을 제공 |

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
uvicorn api_v3.app:app --host 127.0.0.1 --port 8000   # 기본은 이 기기에서만
# 외부에 열어야 할 때만:  uvicorn api_v3.app:app --host 0.0.0.0 --port 8000
# 포트를 바꾸려면:  uvicorn api_v3.app:app --host 127.0.0.1 --port ${PORT:-8000}
# 모듈 실행(같은 효과, PORT·HOST 환경변수 인식):  PYTHONPATH=src python -m api_v3.app
```

### 2-3. 방법 B — 기동 스크립트 (환경변수 기본값·디렉터리 준비 포함)

```bash
bash scripts/start_server.sh                 # 127.0.0.1:8000 (이 기기에서만)
PORT=8766 bash scripts/start_server.sh       # 포트 변경
SCREENER_WRITE_TOKEN=$(python -c "import secrets;print(secrets.token_urlsafe(32))" ) \
  bash scripts/start_server.sh               # Journal 저장 허용(토큰 필요)
HOST=0.0.0.0 SCREENER_CORS_ORIGINS=https://muse.example bash scripts/start_server.sh  # 외부 노출(명시)
bash scripts/start_server.sh --reload        # 개발용(인자는 uvicorn 으로 그대로 전달)
```

스크립트가 하는 일: `PYTHONPATH=src` 자동 설정, `SCREENER_CACHE_DIR`·`SCREENER_JOURNAL_PATH` 디렉터리 생성과 쓰기 가능 여부 확인, `EDGAR_IDENTITY` 미설정·예시값 경고, `PORT` 유효성 검증(1~65535), 쓰기 토큰 유무·바인딩 범위 안내, 실제 적용될 포트·바인딩· 캐시·Journal·CORS·쓰기 모드를 한 번 출력한 뒤 `uvicorn` 을 `exec` 한다.

### 2-4. 방법 C — Docker

```bash
docker build -t investment-screen:v3.3.1 .
docker run -d --name screener -p 127.0.0.1:8000:8000 \
  -e EDGAR_IDENTITY="<이름> <실제 이메일>" \
  -e SCREENER_WRITE_TOKEN="<충분히 긴 난수>" \
  -e SCREENER_CORS_ORIGINS="https://muse.example" \
  -v screener-data:/app/data \
  investment-screen:v3.3.1
```

* 베이스: `python:3.12-slim`, 비루트 사용자(`screener`, uid 10001)로 실행.
* 이미지 안의 경로: 코드 `/app/src`, 캐시 `/app/data/v3/cache`, Journal `/app/data/v3/journal.json` (`ENV` 로 지정돼 있다).
* 이미지는 컨테이너 **안에서** `HOST=0.0.0.0` 을 쓴다(포트 게시를 위해 필요). 호스트에 노출되는 범위는 `-p 127.0.0.1:8000:8000` 처럼 **게시 주소로 제한**한다. `-e SCREENER_WRITE_TOKEN` 을 주지 않으면 컨테이너도 읽기 전용이다.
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
| `EDGAR_IDENTITY` | 선택(권장) | **기본값 사용** — `Investment Screener (configure EDGAR_IDENTITY)` (`config.DEFAULT_SEC_IDENTITY`). 기동 로그에 **경고**가 남고, `GET /api/health` 의 `security.edgar_identity` 가 `status: "default"`, `security.warnings` 에 교체 안내가 들어간다(`"dummy"` 는 예시·자리표시자 값). 요청은 그대로 나간다. 단, SEC 가 요청을 거부하면 해당 조회는 `502 UPSTREAM_FAILED`(detail 에 `api_status: "error"`) | SEC EDGAR 요청의 `User-Agent`(요청자 식별) | SEC 정책상 **실제 연락 가능한** 이름·이메일 권장. 요청은 초당 8회 이하(`SEC_MAX_REQUESTS_PER_SECOND=8`)로 제한. 결측·오류 시 추정값을 만들지 않는다 |
| `SCREENER_JOURNAL_PATH` | 선택 | **기본값** `data/v3/journal.json`(저장소 루트 기준). 파일이 없으면 빈 Journal 로 시작(첫 저장 시 생성). **디렉터리에 쓸 수 없으면** `POST /api/journal` 은 `500 INTERNAL_ERROR`(저장 실패), `GET /api/journal` 은 빈 목록. **파일이 손상돼 있으면** 빈 Journal 로 읽고 원본을 덮어쓰지 않는다 | 투자 Journal(판정 고정 저장) 파일 경로 | 쓰기 가능한 디렉터리여야 한다(기동 스크립트가 확인·경고). 테스트는 임시 경로를 쓴다. 실제 경로는 `GET /api/journal` 의 `journal_path` 에 표시. 재배포 대상 아님(`.gitignore`) |
| `SCREENER_CACHE_DIR` | 선택 | **기본값** `data/v3/cache`(없으면 자동 생성). **쓸 수 없으면** 캐시 저장만 조용히 건너뛴다 — API 응답은 정상이고 매 요청마다 원천을 다시 조회한다(느려질 뿐 틀리지 않는다) | 캐시 루트. 하위 `screen/`(30분) `analyze/`(6시간) `companyfacts/`(SEC 7일) `sources/`(공시 목록·원문 인용) `company_tickers.json` | **프로세스 시작 전에** 설정해야 한다(모듈 import 시점에 하위 경로가 고정됨). Docker 기본값 `/app/data/v3/cache` |
| `SCREENER_WRITE_TOKEN` | 선택 | **미설정 = 읽기 전용**. `POST /api/journal` 은 `403 WRITE_READ_ONLY` 로 거부되고, 읽기 API 는 모두 정상이다. 토큰을 설정하면 `Authorization: Bearer <토큰>` 또는 `X-Screener-Write-Token: <토큰>` 이 일치할 때만 `201`, 없거나 틀리면 `401 WRITE_AUTH_REQUIRED`(+`WWW-Authenticate: Bearer`) | 쓰기 API(Journal 저장) 인증 토큰 | [§4-3](#4-3-쓰기-apijournal-보호--screener_write_token). 16자 이상 난수 권장. 비교는 상수시간(`hmac.compare_digest`) |
| `SCREENER_CORS_ORIGINS` | 선택 | **기본값은 로컬 개발 주소** `http://127.0.0.1:<PORT>,http://localhost:<PORT>` — 그 밖의 origin 은 CORS 헤더를 못 받는다(프리플라이트 400). 공백뿐이면 기본값으로 돌아간다. 와일드카드는 `*` 를 **직접 적었을 때만** 적용되고, 그때는 기동 로그·`security.warnings` 에 경고가 남는다 | 브라우저 허용 origin 목록(쉼표 구분) | [§4](#4-cors-허용-범위). 외부 화면 origin 은 §4-2 처럼 명시한다 |
| `PORT` | 선택 | **기본값** `8000` (`config.DEFAULT_PORT`). 숫자가 아니거나 1~65535 밖이면 8000 | uvicorn 바인딩 포트 | `Dockerfile` 의 `CMD`, `scripts/start_server.sh`, `python -m api_v3.app` 이 읽는다. `uvicorn` 을 직접 부를 때는 `--port` 인자를 쓴다 |
| `HOST` | 선택 | **기본값 `127.0.0.1`** (이 기기에서만 열린다). `0.0.0.0` 등으로 바인딩하면 기동 로그·`security.warnings` 에 "루프백 밖" 경고가 남는다 | 바인딩 주소 | `scripts/start_server.sh` 와 `python -m api_v3.app` 이 읽는다. `uvicorn` 을 직접 부를 때는 `--host` 인자를 쓴다. Docker 이미지는 컨테이너 안에서 `HOST=0.0.0.0` 을 쓴다(게시 범위는 `-p 127.0.0.1:8000:8000` 으로 제한) |

값 확인:

```bash
curl -s http://127.0.0.1:8000/api | python -m json.tool   # 버전·엔드포인트·적용된 CORS 범위
```

* `SCREENER_CACHE_DIR`·`SCREENER_JOURNAL_PATH` 에 **상대경로**를 주면 프로세스 작업 디렉터리 기준으로
  해석된다. `scripts/start_server.sh` 는 저장소 루트로 `cd` 한 뒤 기동하므로 루트 기준이고, `uvicorn 을`
  직접 부를 때는 실행한 위치 기준이다. 배포에서는 **절대경로**를 권장한다.
* 유료 API 키·결제는 쓰지 않는다(SEC EDGAR·Yahoo Finance·미 재무부 모두 공개·무료).
* 캐시·Journal·`data/` 는 재배포하지 않는다(`.dockerignore` 에서 제외).

---

## 4. CORS 허용 범위

`SCREENER_CORS_ORIGINS` 하나로 제어한다. 값은 **쉼표 구분 origin** 이고, 앞뒤 공백과 빈 항목은 무시된다.

| 설정값 | `allow_origins` | `allow_credentials` | 의미 |
|---|---|---|---|
| 미설정 / 빈 문자열 | `["http://127.0.0.1:<PORT>", "http://localhost:<PORT>"]` (`PORT` 기본 8000) | `False` | 같은 기기의 브라우저만 CORS 허용 (와일드카드 아님) |
| `https://muse.example` | `["https://muse.example"]` | `False` | 지정 origin 만 허용. 목록 밖 origin 에는 `Access-Control-Allow-Origin` 을 붙이지 않는다(프리플라이트는 400) |
| `https://muse.example,https://app.example` | 위 둘 | `False` | 복수 허용 |
| `*` | `["*"]` | `False` | 모든 origin 허용 — **명시적으로 적었을 때만**. 공개 배포에 비권장(경고 로그) |

허용 메서드·헤더(고정):

| 항목 | 값 |
|---|---|
| `allow_methods` | `GET`, `POST`, `OPTIONS` |
| `allow_headers` | `Accept`, `Accept-Language`, `Authorization`, `Content-Type`, `Origin`, `User-Agent`, `X-Requested-With` (Starlette 기본 `Content-Language` 추가) |
| `allow_credentials` | 항상 `False` — 이 API 는 쿠키·세션·Basic 인증을 쓰지 않는다 |
| 노출 헤더(`expose_headers`) | 없음(응답 본문만 읽으면 된다) |

### 4-1. 왜 기본값이 로컬 주소인가

v3.3 까지 기본값은 `*` 였고, v3.3.1 에서 **로컬 개발 주소**로 바꿨다. 이유는 이 서버가
읽기 API 와 함께 **파일을 쓰는 API**(`POST /api/journal`)를 제공하기 때문이다.

* CORS 는 **브라우저만** 막는다. `curl`·스크립트 같은 비브라우저 클라이언트는 origin 목록과
  무관하게 요청할 수 있으므로, CORS 기본값은 "무엇이 막히는가"의 답이 될 수 없다. 그래서
  v3.3.1 은 ① 기본 바인딩을 `127.0.0.1` 로 좁히고 ② 쓰기 API 에 토큰 인증을 넣고
  (아래 §4-3) ③ CORS 기본값도 로컬 주소로 좁혔다.
* 화면(`GET /`)은 **같은 서버의 상대경로**만 호출하므로 CORS 가 필요 없다. 기본값
  `http://127.0.0.1:<PORT>`, `http://localhost:<PORT>` 는 로컬에서 다른 포트의 개발 화면을
  붙일 때를 위한 것이고, 이 API 는 쿠키·세션·자격증명을 쓰지 않아 `allow_credentials=False`
  로 고정한다(와일드카드 + 자격증명은 브라우저가 거부한다).
* 외부 화면(스페이스 도메인 등)을 붙일 때는 그 origin 을 `SCREENER_CORS_ORIGINS` 로
  **명시**한다(§4-2). "설정 없이 일단 붙고, 공개 배포 전에 넓힌다" 대신 "설정한 곳만 붙는다"가
  v3.3.1 의 기본 자세다.

### 4-2. 공개 배포 전 운영 환경에서의 제한 방법 (권장)

`POST /api/journal` 은 Journal 파일을 **쓰는** 엔드포인트다. v3.3.1 부터는 토큰이 없으면
**읽기 전용**이라 무인증 쓰기가 불가능하지만, 공개 배포에서는 CORS·바인딩·토큰을 함께
확인한다.

1. 화면이 뜨는 origin 을 확정한다(예: `https://muse.example`, `https://screener.example`).
2. 쉼표로 이어 붙여 환경변수로 넣는다(공백·후행 쉼표 무해). 쓰기 토큰도 함께 넣는다.

```bash
# 방법 B: 기동 스크립트 (바인딩·CORS·토큰을 명시)
SCREENER_CORS_ORIGINS="https://muse.example,https://screener.example" \
SCREENER_WRITE_TOKEN="<충분히 긴 난수>" \
HOST=0.0.0.0 bash scripts/start_server.sh

# 방법 C: Docker (게시 주소를 127.0.0.1 로 제한하거나, 리버스 프록시 뒤에 둔다)
docker run -d --name screener -p 127.0.0.1:8000:8000 \
  -e EDGAR_IDENTITY="<이름> <이메일>" \
  -e SCREENER_CORS_ORIGINS="https://muse.example,https://screener.example" \
  -e SCREENER_WRITE_TOKEN="<충분히 긴 난수>" \
  -v screener-data:/app/data investment-screen:v3.3.1

# systemd 등 환경 파일로 관리할 때 (/etc/investment-screen.env)
SCREENER_CORS_ORIGINS=https://muse.example,https://screener.example
SCREENER_WRITE_TOKEN=<충분히 긴 난수>
HOST=0.0.0.0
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

# 현재 적용된 범위·보안 상태를 서버가 스스로 알려준다
curl -s https://screener.example/api | python -m json.tool | grep -A8 '"cors"'
curl -s https://screener.example/api/health | python -m json.tool | grep -A12 '"security"'
```

4. 서버를 재기동해야 반영된다(CORS·바인딩·토큰은 앱 생성 시 고정된다).
5. 같은 서버를 여는 CLI·서버 간 호출(`curl`, 스케줄러)은 CORS 와 무관하지만 **쓰기 토큰은
   똑같이 필요**하다 — `Authorization: Bearer <토큰>` 을 붙인다.

2026-12-15 실측 결과(`out/v3_3_live_check.json`, v3.3.0 기본값 `*` 기준):

| 확인 | 요청 | 결과 |
|---|---|---|
| 기본 `*` 프리플라이트 | `OPTIONS /api/analyze/HD` + `Origin: https://muse.example` | `200` · `access-control-allow-origin: *` · `allow-methods: GET, POST, OPTIONS` · `allow-credentials` 헤더 없음 |
| 목록 허용 | `GET /api/universe` + `Origin: https://app.example` (목록 지정 서버) | `200` · `access-control-allow-origin: https://app.example` |
| 목록 차단(단순 요청) | `GET /api/universe` + `Origin: https://evil.example` | `200` 이지만 `access-control-*` 헤더 없음 |
| 목록 차단(프리플라이트) | `OPTIONS /api/analyze/HD` + `Origin: https://evil.example` | `400 Bad Request` |

> 위 표는 v3.3.0 시점의 기록이다. v3.3.1 의 기본값(로컬 주소) 실측은 §8-5 에 있다.
> `Authorization` 헤더는 허용 목록에 그대로 있으므로 쓰기 토큰을 브라우저에서 보낼 수 있다.

### 4-3. 쓰기 API(Journal) 보호 — `SCREENER_WRITE_TOKEN`

상태를 바꾸는 엔드포인트는 `POST /api/journal` 하나다. `SCREENER_WRITE_TOKEN` 으로 보호한다.

| 서버 설정 | 요청 | 응답 |
|---|---|---|
| 토큰 미설정(기본) | 모든 `POST /api/journal` | `403` · `{"error":{"code":"WRITE_READ_ONLY", ...}}` — 읽기 API 는 정상 |
| 토큰 설정 | 헤더 없음 / 토큰 불일치 | `401` · `{"error":{"code":"WRITE_AUTH_REQUIRED", ...}}` · `WWW-Authenticate: Bearer` |
| 토큰 설정 | `Authorization: Bearer <토큰>` 일치 | `201` — 기존과 같은 응답(entry_id·verdict·disproof_conditions·drift_check) |
| 토큰 설정 | `X-Screener-Write-Token: <토큰>` 일치 | `201` |

```bash
# 토큰 만들기(16자 이상 난수 권장)
python -c "import secrets; print(secrets.token_urlsafe(32))"

# 서버: 토큰을 설정해 기동
SCREENER_WRITE_TOKEN="<토큰>" bash scripts/start_server.sh

# 저장(성공)
curl -X POST http://127.0.0.1:8000/api/journal \
  -H 'Content-Type: application/json' \
  -H "Authorization: Bearer <토큰>" \
  -d '{"ticker":"HD","note":"검증"}'

# 인증 없이 저장(거부) — 401
curl -i -X POST http://127.0.0.1:8000/api/journal \
  -H 'Content-Type: application/json' -d '{"ticker":"HD"}'

# 토큰 없는 서버(읽기 전용) — 403
curl -i -X POST http://127.0.0.1:8000/api/journal \
  -H 'Content-Type: application/json' -d '{"ticker":"HD"}'
```

* 토큰은 `hmac.compare_digest` 로 비교한다(길이·내용 유추 방지).
* `GET /api/health`·`GET /api` 의 `security.write_protection` 에 현재 모드(`token`/`read_only`),
  보호 대상, 받는 헤더가 나온다. `GET /` 의 Journal 저장 카드도 이 값으로 모드를 표시한다.
* 저장이 실패하면 `GET /` 는 **조용히 넘기지 않고** 원인(401 인증 필요 / 403 읽기 전용 /
  500 서버 오류 / 400·422 요청 형식)을 화면에 표시하고, 선택 입력란에 넣은 토큰을
  `Authorization: Bearer` 로 붙여 다시 시도한다(토큰은 브라우저 저장소에 남기지 않는다).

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
| 401 | `WRITE_AUTH_REQUIRED` | 쓰기 API 에 토큰이 필요한데 `Authorization: Bearer`/`X-Screener-Write-Token` 헤더가 없거나 불일치 (`WWW-Authenticate: Bearer`) |
| 403 | `WRITE_READ_ONLY` | 서버에 `SCREENER_WRITE_TOKEN` 이 없어 쓰기 API 를 거부(기본 모드) |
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
| 1 | 서버가 살아 있고 버전이 v3.3.1 인가 | `curl -s $BASE/api/health` | `status: "ok"`, `schema_version: "3.3.1"`, `universe_preset_size: 50` | 기동 로그, `universe_api_status`(`error` 면 SEC 접근 문제) |
| 2 | `GET /` 가 **HTML** 을 주는가(JSON 이 아님) | `curl -s -o /dev/null -w '%{http_code} %{content_type}\n' $BASE/` | `200 text/html; charset=utf-8` | `src/api_v3/static/index.html` 존재 여부(404 면 파일 누락) |
| 3 | 화면이 부르는 endpoint 문자열·고정 배너가 페이지에 있는가 | `curl -s $BASE/ \| grep -c "가설 통과 목록"` / `grep -o "/api/[a-z/{}\-]*"` | 배너 1회 이상, `/api/screen` `/api/analyze/` `/api/sources/` `/api/journal` `/api/watch/check` 모두 등장 | HTML 편집 오류 |
| 4 | 적용될 CORS 범위가 서버가 아는 값과 같은가 | `curl -s $BASE/api` | `cors.allow_origins` 가 설정값(기본값이면 로컬 주소 목록), `allow_credentials: false` | `SCREENER_CORS_ORIGINS`, 재기동 여부 |
| 5 | 탭 ① 의 데이터源: `/api/screen` 이 50종목을 실제로 계산하는가 | `curl -s "$BASE/api/screen?limit=50" \| python -m json.tool \| head` | `scanned: 50`, `items` 50건, `failed: []`, `items[].label ∈ {PASS,WATCH,FAIL}`, `disclaimer` 존재 (`cached: true/false` 는 무관) | `failed[]` 사유, 서버 로그 |
| 6 | 탭 ② 의 데이터源: `/api/analyze/HD` 가 판정·가설·evidence·DCF 를 주는가 | `curl -s $BASE/api/analyze/HD` | `verdict.label`, `moat.components` 7개, `evidence.metrics` 9개(모두 `verification_status`), `valuation.dcf.status: "ok"`, `sources_summary.sources_endpoint` | 422/502 envelope, `null_fields` |
| 7 | 탭 ② "원문 인용 보기": `/api/sources/HD` 가 SEC 원문 발췌를 주는가 | `curl -s $BASE/api/sources/HD` | `citations` 6건 내외, `status: "verified"`, `excerpt` 300자 내외, `verification.offset_matches: true` | `api_status: "partial"`, `null_fields` |
| 8 | 탭 ② 저장 → 탭 ③ 목록: `POST /api/journal` 이 쓰고 `GET /api/journal` 이 읽는가 | `curl -X POST $BASE/api/journal -H 'Content-Type: application/json' -H "Authorization: Bearer $SCREENER_WRITE_TOKEN" -d '{"ticker":"HD","note":"검증"}'` → `curl -s $BASE/api/journal` | 토큰 설정 서버면 POST `201` + `entry_id`, 토큰 없는 서버면 **`403 WRITE_READ_ONLY`(정상)**, GET `count ≥ 1`, `entries[].drift_check.status ∈ {intact,warning,disproved,unknown}` | `journal_path` 쓰기 권한(500 이면 권한 문제), 토큰 설정 여부(`/api/health` 의 `security.write_protection`) |
| 9 | 탭 ③ "워치 실행": `/api/watch/check` 가 발화 코드를 주는가 | `curl -s "$BASE/api/watch/check?force_drift=true"` | `trigger_codes` 3종, `summary.by_code`, `items[].recommended_action ∈ {REANALYZE, NONE}` | 대상 0건이면 Journal 이 비었는지 확인 |
| 10 | 브라우저에서 실제로 붙는가 | 브라우저 개발자도구 → Network 에서 `/` 로드 후 | 요청이 **모두 같은 origin 의 `/api/*`** 이고 외부 CDN·번들 요청 없음. 행 클릭→`/api/analyze/…`, "원문 인용 보기"→`/api/sources/…`, "저장"→`POST /api/journal`, "워치 실행"→`/api/watch/check` 가 각각 발생 | 콘솔 오류, CORS 오류(§4-2 3번) |
| 11 | 결측·오류가 화면에서 숨지 않는가 | `curl -s $BASE/api/analyze/ZZZZ`, `curl -s "$BASE/api/screen?limit=0"` | `404 TICKER_NOT_FOUND`, `400 INVALID_PARAMETER` envelope → UI 는 코드·메시지를 그대로 표시. `null` 값은 `N/A` | 화면에 사유가 안 보이면 UI 오류 |
| 12 | 쓰기 보호가 실제로 걸려 있는가 | 토큰 없이 `POST /api/journal` / 토큰 설정 후 헤더 없이 같은 요청 | `403 WRITE_READ_ONLY` / `401 WRITE_AUTH_REQUIRED`(+`WWW-Authenticate: Bearer`) | `/api/health` 의 `security.write_protection.mode` |
| 13 | 보안 기본값이 적용되었는가 | `curl -s $BASE/api/health \| python -m json.tool \| grep -A12 security` · `curl -s $BASE/ ...` | `security.bind.applied: "127.0.0.1"`, `security.cors_allow_origins` 가 로컬 주소, `security.edgar_identity.status`, `security.warnings` 목록. 화면의 "쓰기 모드" 줄이 같은 값 | `/api/health` 가 구버전이면 `security` 키 없음 |

자동화(같은 순서를 스크립트로 고정):

```bash
# ① HTTP 실호출: 두 서버(기본 CORS / 목록 CORS)를 띄워 위 1~9·11 을 확인 → out/v3_3_live_check.json
bash scripts/run_v3_3_live_check.sh

# ①-2 v3.3.1 보안 전용 실호출: 읽기 전용 403 · 토큰 401/201 · 로컬 CORS → out/v3_3_1_sec_check.json
bash scripts/run_v3_3_1_sec_check.sh

# ② UI 렌더 로직: index.html 의 스크립트를 실제 응답 JSON 으로 실행해 탭별 렌더 결과를 검사
#    (DOM 스텁 사용 — 브라우저 없이 렌더 함수를 그대로 돌린다) → out/v3_3_ui_render_check.json
/workspace/.local/lib/python3.12/site-packages/playwright/driver/node scripts/run_v3_3_ui_render_check.js

# ③ (Chromium 이 있는 환경에서만) 실제 브라우저로 클릭·스크린샷까지 — 위 표 10번의 자동판
#    python3 scripts/run_v3_3_ui_check.py     # 브라우저 바이너리 필요(playwright install chromium)
```

`run_v3_3_ui_render_check.js` 는 `loadHealth`/`loadUniverse`/`loadScreen` 이 실제로 `/api/health`·`/api/universe`·`/api/screen?limit=50&sort=score` 를 호출하는지, 탭 ① 표 50행·PASS/WATCH/FAIL 배지, 탭 ② 3대 가설 카드·evidence 9배지·DCF 미검증 가설 태그, 원문 인용 6블록, 탭 ③ Journal 행·drift 배지·워치 표를 검사하고, `null → N/A`·HTML 이스케이프도 함께 확인한다.

> 이 저장소 개발 환경에는 Chromium 바이너리가 없어(설치 다운로드 차단) **실제 브라우저 클릭·스크린샷 검증은 하지 못했다.** 그래서 위 10번은 배포 후 브라우저에서 한 번 수행해야 하고, 자동 검증은 ① HTTP 실호출 + ② 렌더 로직 실행까지다. 이 사실은 §8 에도 `N/A` 로 적었다.

---

## 8. 검증 기록

### 8-1. v3.3 (2026-12-15 실측)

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

### 8-2. v3.3.1 보안 보강 실측 (2026-12-16 04:08 KST / 19:08 UTC)

실행: `bash scripts/run_v3_3_1_sec_check.sh` → `out/v3_3_1_sec_check.json`, `out/v3_3_1_journal_post.json`
(두 서버: A=`8814` 토큰 없음 / B=`8815` 토큰 설정, 둘 다 임시 Journal·기본 바인딩 `127.0.0.1`).

| # | 확인 | 명령 | 결과 |
|---|---|---|---|
| 1 | 기본 바인딩이 로컬인가 | 기동 로그 / `/api/health` `security.bind` | `applied: "127.0.0.1"` (`default: "127.0.0.1"`) |
| 2 | `GET /` 200 HTML | `curl -i http://127.0.0.1:8814/` | **200 `text/html; charset=utf-8`**, 66,607 bytes, 배너 1회, `id="journal-token"`·`id="journal-write-mode"` 포함 |
| 3 | `GET /api/health` 200 | `curl -i .../api/health` | **200**, `status: ok`, `schema_version: 3.3.1`, `security.write_protection.mode: read_only`, `security.edgar_identity.status: default`, `security.warnings` **2건** |
| 4 | 무인증 `POST /api/journal` 거부 | `curl -X POST .../api/journal -d '{"ticker":"HD"}'` | **403** `{"error":{"code":"WRITE_READ_ONLY", ...}}` — 읽기 API 는 200 |
| 5 | 기본 CORS 가 로컬만인가 | `OPTIONS .../api/analyze/HD` + `Origin: http://127.0.0.1:8814` / `https://evil.example` | 로컬 **200** `access-control-allow-origin: http://127.0.0.1:8814` / 외부 **400**, `allow-origin` 헤더 없음 |
| 6 | 토큰 서버: 헤더 없음·오타 | `POST` 헤더 없음 / `Authorization: Bearer wrong-token` | 둘 다 **401** `WRITE_AUTH_REQUIRED`, `WWW-Authenticate: Bearer` |
| 7 | 토큰 서버: 정상 저장 | `POST` + `Authorization: Bearer <토큰>` | **201**, `entry_id: jrn_20261215T190852_HD_717ffb`, `WATCH`, 총점 64.29, 반증 조건 10건, `drift_check: intact` |
| 8 | 저장이 목록에 보이는가 | `GET /api/journal` | **200**, `count: 1`, `[["HD","intact"]]` |
| 9 | 대체 헤더 경로 | `X-Screener-Write-Token: <토큰>` | **201** (`jrn_20261215T190852_HD_fc8537`) |
| 10 | `/api` 가 보안 상태를 알리는가 | `GET /api` | `cors.allow_origins` 로컬 2개, `security.write_protection.mode: token`, `security.bind.applied: 127.0.0.1` |
| 11 | 기동 로그 경고 | `bash scripts/start_server.sh` 로그 | `[security] EDGAR_IDENTITY 미설정 — 저장소 기본 식별자(...)로 요청합니다...`, `[security] SCREENER_WRITE_TOKEN 미설정 — 읽기 전용 모드...` 2줄 출력 확인 |
| 12 | 기존 API 계약 회귀 없음 | `bash scripts/run_v3_3_live_check.sh`(v3.3.1 기준으로 갱신) → `out/v3_3_1_live_check.json` | `GET /` 200 · CORS 로컬/외부 200/400 · `/api/screen?limit=50` **scanned 50, failed 0, PASS 3/WATCH 28/FAIL 19** · `/api/analyze/HD` WATCH(총점 64.29, evidence 9/9 `verified`, DCF `ok`) · `/api/sources/HD` 인용 6건 전부 `verified` · 토큰 저장 201×2 · `GET /api/journal` `count: 2, intact 2` · `/api/watch/check` 2종목/발화 0 · 오류 envelope 404/400 |
| 13 | UI 렌더 로직(쓰기 모드·오류 안내) | `node scripts/run_v3_3_ui_render_check.js` → `out/v3_3_ui_render_check.json` | `ok: true`, `write_mode_read_only`(읽기 전용·`WRITE_READ_ONLY`·경고 1건 표시), `write_mode_token`(토큰 필요·`Authorization: Bearer`), 401/403/500 안내 문구 매핑 통과 |
| 14 | 전체 테스트 | `python -m pytest tests -q` | **254 passed** (기존 237 + 보안 17건), 실패 0 |

> `/api/analyze/HD` 의 총점이 2026-12-15 의 64.08 → 64.29 로 바뀐 것은 **수식이 바뀌어서가 아니라 시세·관측 시점이 갱신되어서**다(`formula_version: v3-math-1.1.0`, `rule_version: v3-rules-1.0.0` 그대로, `PASS/WATCH/FAIL` 판정·분포 동일).
> Docker 이미지 빌드·실제 브라우저 클릭은 이 환경에 docker/Chromium 이 없어 **N/A**(v3.3 과 동일).

---

## 9. 운영 체크리스트

1. `EDGAR_IDENTITY` 에 실제 연락처를 넣었다(`/api/health` 의 `security.edgar_identity.status` 가 `configured` 인지 확인).
2. `SCREENER_CACHE_DIR`·`SCREENER_JOURNAL_PATH` 가 **쓰기 가능한 볼륨**을 가리킨다(컨테이너면 `-v`).
3. 인터넷 노출 시 `HOST`·`SCREENER_CORS_ORIGINS` 를 명시하고 화면 origin 목록으로 좁혔다(§4-2).
4. Journal 저장이 필요하면 `SCREENER_WRITE_TOKEN` 을 충분한 난수로 넣었고, 무인증 `POST /api/journal` 이 `403 WRITE_READ_ONLY`/`401 WRITE_AUTH_REQUIRED` 로 거부되는 것을 확인했다(§4-3).
5. `/api/health` 가 `status: "ok"` 이고 `universe_api_status` 가 `ok`/`cached` 인지, `security.warnings` 가 비었는지 확인했다.
6. 배치 스캔을 미리 한 번 돌려 캐시를 채웠다: `PYTHONPATH=src python scripts/run_batch_screen.py --limit 50 --out out/v3_screen.json`.
7. 워치를 스케줄러에 붙였다면 종료 코드 규약(0=발화 있음, 3=없음, 2=오류)을 확인했다.
8. `GET /` 를 열어 §7 표의 10번(브라우저 Network)과 Journal 저장(토큰 입력)을 한 번 확인했다.

## 10. 트러블슈팅

| 증상 | 원인 | 확인·조치 |
|---|---|---|
| 기동 직후 `GET /` 404 | `src/api_v3/static/index.html` 누락(배포 시 static 디렉터리 제외) | 이미지/압축본에 `src/api_v3/static/` 이 들어갔는지 확인 |
| `ModuleNotFoundError: No module named 'api_v3'` | `PYTHONPATH` 미설정(방법 A) | `export PYTHONPATH=src` 또는 `scripts/start_server.sh` 사용 |
| `GET /api/analyze/...` 502 `UPSTREAM_FAILED` | SEC 요청 거부·네트워크 차단·캐시 없음 | `EDGAR_IDENTITY` 설정, 초당 8요청 제한 준수, `detail.api_status` 확인 |
| 403/`User-Agent` 관련 오류 | SEC 정책 위반(식별자 없음·과도한 요청) | 실제 이메일로 `EDGAR_IDENTITY` 지정, 재시도 백오프 대기 |
| `POST /api/journal` 500 | Journal 경로 쓰기 불가·파일 손상 | `journal_path` 쓰기 권한 확인. 손상 파일은 빈 Journal 로 읽고 덮어쓰지 않는다(원본 보존) — 백업 후 이동 |
| `POST /api/journal` 403 `WRITE_READ_ONLY` | 서버에 `SCREENER_WRITE_TOKEN` 이 없어 읽기 전용 | 서버를 `SCREENER_WRITE_TOKEN=<토큰>` 으로 재기동하고, 화면의 쓰기 토큰 입력란 또는 `Authorization: Bearer <토큰>` 사용 |
| `POST /api/journal` 401 `WRITE_AUTH_REQUIRED` | 토큰이 필요한데 헤더가 없거나 값이 다름 | `/api/health` 의 `security.write_protection.mode: token` 확인 후 올바른 토큰 전송(`X-Screener-Write-Token` 도 가능) |
| 다른 기기/브라우저에서 접속이 안 됨 | 기본 바인딩이 `127.0.0.1`(v3.3.1) | 의도한 노출이면 `HOST=0.0.0.0` 으로 재기동하고, `security.warnings` 의 루프백 밖 경고를 확인 |
| 브라우저에서 CORS 오류 | origin 목록에 화면 origin 누락 | `SCREENER_CORS_ORIGINS` 에 `https://<화면 도메인>` 추가 후 **재기동** |
| 첫 `GET /api/screen` 이 매우 느림 | 50종목 실시간 스캔(캐시 비어 있음) | 배치 스캔으로 캐시 예열, 이후 30분 캐시 응답 |
| `SCREENER_CACHE_DIR` 를 바꿨는데 반영 안 됨 | 모듈 import 시점에 경로 고정 | 프로세스를 완전히 재시작(환경변수는 기동 전에 설정) |
| 포트 충돌 | 8000 사용 중 | `PORT=8766` 또는 `--port` 변경 |

---

## 11. 이번 버전에서 추가·변경된 파일

| 파일 | 내용 |
|---|---|
| `src/api_v3/app.py` | `create_app()` 팩토리, `CORSMiddleware` 환경변수 연동, `GET /` → HTML 대시보드, 서비스 정보는 `GET /api` 로 이동. **v3.3.1**: `require_write_access` 의존성(`POST /api/journal` 403/401), 기동 시 보안 경고 로그, `/api` 의 `security` 블록, `main()` 기본 바인딩 `config.server_host()` |
| `src/api_v3/static/index.html` | 단일 파일 실시간 웹 대시보드(3탭, 실제 API 만 호출). **v3.3.1**: 쓰기 모드 표시, 선택 쓰기 토큰 입력란(`Authorization: Bearer`), 401/403/500 원인별 오류 안내 |
| `src/screener_v3/config.py` | `SCREENER_CORS_ORIGINS`·`SCREENER_CACHE_DIR`·`PORT` 처리(`cors_settings()`, `cache_root()`, `server_port()`), `SCHEMA_VERSION` `3.3.1`. **v3.3.1**: `server_host()`/`DEFAULT_HOST=127.0.0.1`, `local_cors_origins()` 기본값, `write_token()`/`write_protection()`, `sec_identity_status()`/`security_warnings()` |
| `src/screener_v3/service.py` | `health()` 에 `security`(바인딩·CORS·쓰기 보호·EDGAR identity·경고) 추가 — 기존 필드 유지 |
| `Dockerfile` · `.dockerignore` | Python 3.12-slim 이미지, 비루트 실행, `/api/health` 헬스체크, 상태 볼륨. 컨테이너 안에서는 `HOST=0.0.0.0`, 게시 범위는 `-p 127.0.0.1:8000:8000` |
| `scripts/start_server.sh` | 환경변수 기본값·디렉터리 준비·기동. **v3.3.1**: 기본 `HOST=127.0.0.1`, `PORT` 유효성 검증, 쓰기 토큰 유무·바인딩 범위 안내 |
| `scripts/run_v3_3_live_check.sh` | HTTP 실호출 검증(기본/목록 CORS 두 서버, 응답 원본 저장) — v3.3.1 기본값(로컬 CORS·토큰 저장)으로 갱신 |
| `scripts/run_v3_3_1_sec_check.sh` | **v3.3.1 보안 검증** — 읽기 전용 403 · 토큰 401/201 · 로컬 CORS · `/api/health` 보안 상태 → `out/v3_3_1_sec_check.json` |
| `scripts/run_v3_3_ui_render_check.js` | UI 스크립트를 실제 응답 JSON 으로 실행하는 렌더 검증(DOM 스텁). **v3.3.1**: 쓰기 모드·오류 안내 검사 추가 |
| `docs/deploy_v3.md` | 이 문서(뮤즈 #153 네 가지 + #155·#156 세 가지 + v3.3.1 보안 기본값) |
| `docs/api_v3_contract.md` | §0-4 v3.3 변경 요약, 엔드포인트 표(`GET /`·`GET /api`), §18 CORS·배포 환경(쓰기 토큰·바인딩 포함) |
| `.env.example` | `EDGAR_IDENTITY`·`SCREENER_WRITE_TOKEN`·`SCREENER_CORS_ORIGINS`·`HOST`·`PORT` 기본값과 설명 |
| `tests/test_v3_3_deploy_ui.py` | CORS(기본 로컬/목록)·`GET /` 200 HTML·단일 파일 UI·환경변수 기본값·문서 항목 검사 |
| `tests/test_v3_3_1_security.py` | **v3.3.1 보안 17건** — 바인딩·CORS 기본값·쓰기 토큰(403/401/201)·EDGAR identity 상태·health security·UI 쓰기 모드·문서 |

## 12. 테스트

```bash
python -m pytest tests -q     # 254 passed (2026-12-16)
```

v3.3 추가분 17건: `tests/test_v3_3_deploy_ui.py` — 대시보드 HTML·배너 고정, 외부 CDN/가짜 데이터 없음, `GET /api` 이동, CORS 기본/목록/프리플라이트, `cors_settings()`·`cache_root()`·`server_port()` 기본값, Journal 경로 환경변수, 이 문서의 필수 항목(네 가지 질문 + CORS 기본값 이유·운영 제한 절차 + 환경변수 필수/미설정 동작 + UI↔API 검증 순서) 존재. (v3.3.1 에서 기본 CORS 기대값만 로컬 주소로 갱신)

v3.3.1 추가분 17건: `tests/test_v3_3_1_security.py` — `server_host()` 기본값·기동 스크립트 검사, 기본 CORS 가 로컬이고 `*` 는 명시할 때만, 무인증 `POST /api/journal` 403 `WRITE_READ_ONLY`, 토큰 누락·오타 401 `WRITE_AUTH_REQUIRED`(+`WWW-Authenticate`), Bearer·`X-Screener-Write-Token` 201, 인증 후에도 본문 400 규격 유지, `EDGAR_IDENTITY` default/dummy/configured 판정, `security_warnings()`, `health()`·`/api` 보안 블록, 대시보드 쓰기 토큰·오류 안내·문서 항목.
