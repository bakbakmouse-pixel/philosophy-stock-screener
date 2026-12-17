# 버핏 기준 원문 대조표 — 1단계 (기업발굴노트)

- 단계: **1단계 (버핏 기준 원문 대조)**
- 담당: 피클 (작성) · 뮤즈 (독립 검수 예정)
- 검수 대상(기준) 커밋 SHA: `8da0fc68d9b1efef5e6bc74f64b1ec6e402c96c0` (= `origin/v3-realtime-engine` HEAD, 2026-12-17 13:29 KST `git fetch` 후 `git rev-parse` 확인)
- 작업 브랜치: `review/stage1-buffett-source-map` (위 SHA에서 분기, 기존 `investment-screen` 워킹트리는 건드리지 않고 별도 워크트리에서 작업)
- 원문 확인 시각: 2026-12-17 13:28~13:32 KST (UTC 04:28~04:32). 모든 원문은 이 시각에 직접 내려받아 본문 문자열을 grep·PDF 텍스트 추출로 확인했다.
- 규칙·스키마 버전(기준 SHA): `SCHEMA_VERSION = 3.3.3` · `RULE_VERSION = v3-rules-1.0.2` · `FORMULA_VERSION = v3-math-1.3.0` (`src/screener_v3/config.py:33-39`)
- 대상 문서: `docs/philosophy_framework.md` 224행(문서 표기 223줄) · `research/methodology.md` §6.12
- 이 문서의 성격: **피클 자체 보고·재현 근거**다. 뮤즈의 독립 검수와 단계 승인은 아직 받지 않았다(§9 참조).

---

## 0. 읽는 법

### 0.1 `구분` 열의 정의 (원문 근거의 성격)

| 값 | 정의 |
|---|---|
| `원문확인` | 행의 기준(또는 그 취지)을 **1차 문서 원문에서 직접 열어 문장으로 확인**했다. 버크셔 주주서한은 공식 아카이브 `berkshirehathaway.com`에서 내려받은 파일만 인정했다. 검색 스니펫·2차 요약·블로그 인용만 본 항목은 이 값으로 쓰지 않았다. |
| `해석` | 원문에 그 기준의 문장이 **없고**, 팀이 원문 취지를 옮겨 만든 지표·수치·규칙이다(임계값·가중치·산식 포함). |
| `미확인` | 원문 근거를 찾지 못했거나(책 인용 포함), 1차 문서를 직접 열람하지 못했다. |

`원문확인` 35행은 원천별로 나누면 **버크셔 서한 26행(BUF-xx) · Fundsmith 4행(TS-xx) · Oaktree 4행(HM-xx) · NBER 초록 1행(NM-01)** 이다. 버크셔 원문이 아닌 항목도 검색 스니펫·2차 요약이 아니라 발행기관 1차 문서를 직접 내려받아 문장을 확인했고, §1 대장에 크기·SHA-256을 남겼다. 뮤즈가 '버크셔 원문확인'만 따로 세고 싶으면 ID 접두로 분리할 수 있다. Novy-Marx만 초록 페이지 열람이고 본문 PDF는 열지 않았으므로 `NM-01`의 근거 범위는 초록까지다.

### 0.2 `일치·불일치` 열의 정의 (현행 구현과 원문의 관계)

| 값 | 정의 |
|---|---|
| `일치` | 현행 코드가 원문 취지를 그대로 판정에 반영한다. |
| `부분일치` | 방향은 반영하나 정의·범위·수치가 원문과 다르다(대체 지표, 다른 분모, 팀 임계값). |
| `불일치` | 원문 기준이 현행 v3 코드에서 판정되지 않거나, 다른 것으로 대체되어 원문 기준으로 쓸 수 없다. |
| `미확인` | 원문 근거 자체를 확인하지 못해 비교 불가. |

### 0.3 `숫자화 가능 여부` 열의 값

- `숫자 판정` — 공시 숫자로 계산해 통과/탈락·점수를 낼 수 있다.
- `반대 근거로 표시` — 좋다/나쁘다를 단정할 수는 없지만, 관측되면 해석을 깎는 반증 신호로 붙일 수 있다.
- `사람 판단` — 숫자로 대체하면 오독이 커서 사람이 읽어야 한다.

### 0.4 표기 규칙

- 인용은 원문 표기를 그대로 옮겼다(따옴표·철자·대소문자). 길이는 요지 파악에 필요한 만큼만 잘랐다.
- 코드 위치 `파일:줄`은 기준 SHA의 파일 실제 줄 번호다. v3에는 `gates.py`가 없고 하드 필터는 `src/screener_v3/math_engine.py:hard_gate()`에 있다.
- `philosophy_framework.md 위치` 열은 그 문서의 절과 **실제 줄 번호**다. v3에만 있고 문서에 없는 기준은 `해당 없음`으로 적었고, 그 사실 자체를 §3 불일치 목록에 올렸다.

---

## 1. 원문 출처 대장 (직접 열람·확인)

버크셔 주주서한은 모두 공식 아카이브(`https://www.berkshirehathaway.com/letters/`)에서 받았다. HTTP 200, 확인 시각 2026-12-17 13:28~13:32 KST.

| 출처ID | 문서 | URL | 형식·크기 | SHA-256 |
|---|---|---|---|---|
| L1977 | 1977 주주서한 | https://www.berkshirehathaway.com/letters/1977.html | HTML 21,781 B | `ef4c39cbca16040bb824764eca719cd934ec62380e1b9c61396e2f483d07d9e0` |
| L1983 | 1983 주주서한 | https://www.berkshirehathaway.com/letters/1983.html | HTML 79,963 B | `3d74da78af60d748df810860af64100a52c8031f572e9f9411e42ab5afbd69a9` |
| L1986 | 1986 주주서한 | https://www.berkshirehathaway.com/letters/1986.html | HTML 112,247 B | `7a1c77d00cd18b0ce312eae72c95bf45c8da7d0169451f4ed67924dbff2562e8` |
| L1987 | 1987 주주서한 | https://www.berkshirehathaway.com/letters/1987.html | HTML 82,757 B | `88ea72481dcae5940e908f91646afb8f775cae542250d500fad2c3e28e5a58c0` |
| L1988 | 1988 주주서한 | https://www.berkshirehathaway.com/letters/1988.html | HTML 77,771 B | `0effa5b4934e404eebc8e1a50143b21026074f3f38e4761364b4e38bcb9ad16d` |
| L1989 | 1989 주주서한 | https://www.berkshirehathaway.com/letters/1989.html | HTML 93,861 B | `4dae70ca027a554a523a1de398cf7310e1cbdcc146c0cce74659931d57141afa` |
| L1991 | 1991 주주서한 | https://www.berkshirehathaway.com/letters/1991.html | HTML 62,912 B | `7ee3610bfdfb0c6dda9ffeab2f2c6590df70951452ad8c7ff435aaa4d5b55867` |
| L1992 | 1992 주주서한 | https://www.berkshirehathaway.com/letters/1992.html | HTML 76,201 B | `281218259801b95b4fad83f3e92a3e7bfbc15389b8f308b4f5992730f19cdde8` |
| L1994 | 1994 주주서한 | https://www.berkshirehathaway.com/letters/1994.html | HTML 65,391 B | `291a33c8e9c8e9ec636b2fa0b7ac8e81303c86551a1b3c2b3cb9f56296827f4c` |
| L1996 | 1996 주주서한 | https://www.berkshirehathaway.com/letters/1996.html | HTML 78,056 B | `8518b0b6a2c2586cb46fe2507cf2bbf22ce3b557e9989e0ffe93d43e05980ced` |
| L2007 | 2007 주주서한 | https://www.berkshirehathaway.com/letters/2007ltr.pdf | PDF 476,332 B (21쪽, 텍스트 추출) | `8288aa8a17b677ca1215c31ef0afb887d3f95dbb0e2241f77b54b51f0c3f7cfa` |
| FSOM | Fundsmith Owner's Manual | https://www.fundsmith.co.uk/media/mv3abv1h/owner-s-manual.pdf | PDF 1,436,245 B (24쪽, 텍스트 추출) | `61d9edd9525fc14a9052f5c5306091fe2112e484a8171080bbd41bfaaf3b3082` |
| MARKS22 | Howard Marks, I Beg to Differ (2022-07-26) | https://www.oaktreecapital.com/insights/memo/i-beg-to-differ | HTML 94,631 B | `24f06a3d6cdf432da1427260959f81e677c5fce76d9456ab99dbf7a5df7529ba` |
| NM2010 | Novy-Marx, NBER WP 15940 (2010) | https://www.nber.org/papers/w15940 | HTML(초록 페이지, 본문 PDF 미열람) | — (해시 미기록) |

**열람하지 못한 것**: 1998·2000 서한 HTML은 공식 사이트에서 PDF 연결 페이지(약 1.4 KB)만 받아져 본문을 열지 못했다. 이번 대조에는 쓰지 않았다.

---

## 2. 대조표 (본표 48행)

`philosophy_framework.md 위치`는 `§절 L줄` 형식이다.

| 기준ID | 현행 문서/구현 문구 | philosophy_framework.md 위치 | 버핏 원문 출처(서한 연도 또는 책 장·쪽, URL) | 원문 요지(짧은 인용) | 구분 | 숫자화 가능 여부 | 현행 코드 위치 | 일치·불일치 |
|---|---|---|---|---|---|---|---|---|
| BUF-01 | 사업 이해 가능성 자동 판정 없음. 종목은 `UNIVERSE_PRESET` 50종목(금융업 제외)으로만 제한 | 해당 없음 (문서에 항목 없음) | 1977 서한 https://www.berkshirehathaway.com/letters/1977.html ; 1996 서한 https://www.berkshirehathaway.com/letters/1996.html ; 2007 서한 p.5 https://www.berkshirehathaway.com/letters/2007ltr.pdf | "We want the business to be (1) one that we can understand…" (1977) · "You only have to be able to evaluate companies within your circle of competence." (1996) · "a business we understand" (2007) | 원문확인 | 사람 판단 | src/screener_v3/config.py:177-196 (유니버스만, 판정 없음) | 불일치 |
| BUF-02 | 장기 경제성 판정 없음(과거 10년 재무만 사용) | 해당 없음 | 1977 서한 ; 2007 서한 p.5 | "with favorable long-term prospects" (1977) · "favorable long-term economics" (2007) | 원문확인 | 사람 판단 | 없음 | 불일치 |
| BUF-03 | 경영진 항목 없음(정직·유능 평가 없음) | 해당 없음 | 1977 서한 ; 2007 서한 p.5 | "operated by honest and competent people" (1977) · "able and trustworthy management" (2007) | 원문확인 | 사람 판단 | 없음 | 불일치 |
| BUF-04 | 가격은 DCF 내재가치 대비 안전마진으로만 판정 | §3 [대리] L121-128, §3 경계 L149-153 | 1977 서한 ; 2007 서한 p.5 ; 1992 서한 https://www.berkshirehathaway.com/letters/1992.html | "available at a very attractive price" (1977) · "a sensible price tag" (2007) · "we insist on a margin of safety in our purchase price" (1992) | 원문확인 | 숫자 판정 | src/screener_v3/math_engine.py:878-940, 1044 ; config.py:376 | 부분일치 |
| BUF-05 | 해자를 ROIC 25점·GP/A 10점·마진 15점으로 대리 점수화 | §1 [원문] L22-30, §1 [대리] L31-36 | 2007 서한 p.5 | "A truly great business must have an enduring “moat” that protects excellent returns on invested capital." | 원문확인 | 숫자 판정 | src/screener_v3/math_engine.py:681-701 (ROIC), config.py:316-335 | 부분일치 |
| BUF-06 | 해자 방향(확대/유지/축소) 판정 없음(v3). v2에만 `moat_direction` | 해당 없음 (methodology §6.4에만) | 2007 서한 p.14 | "The first test is improvement in earnings… The second test… is whether their “moats”… have widened during the year." | 원문확인 | 사람 판단 | v3 없음 ; v2 src/screen/moat.py:107-240 | 불일치 |
| BUF-07 | 산업 안정성·해자 재건 필요성 판정 없음 | §1 [원문] L26 | 2007 서한 p.5 | "A moat that must be continuously rebuilt will eventually be no moat at all." · "Our criterion of “enduring” causes us to rule out companies in industries prone to rapid and continuous change." | 원문확인 | 반대 근거로 표시 | 없음 | 불일치 |
| BUF-08 | 저비용 생산자·브랜드 구분 없음 | §1 [원문] L25 | 2007 서한 p.5 | "such as a company’s being the low-cost producer (GEICO, Costco) or possessing a powerful world-wide brand (Coca-Cola, Gillette, American Express)" | 원문확인 | 반대 근거로 표시 | 없음 | 불일치 |
| BUF-09 | 가격 결정력·프랜차이즈 3조건 판정 없음 | 해당 없음 (methodology §6.5에만) | 1991 서한 https://www.berkshirehathaway.com/letters/1991.html | "An economic franchise arises from a product or service that: (1) is needed or desired; (2) is thought by its customers to have no close substitute and; (3) is not subject to price regulation." | 원문확인 | 반대 근거로 표시 | 없음 | 불일치 |
| BUF-10 | ROE 15점 = 10×수준 + 5×흑자연수비율 | 해당 없음 | 1977 서한 | "a more appropriate measure of managerial economic performance to be return on equity capital" | 원문확인 | 숫자 판정 | src/screener_v3/config.py:329-330 ; math_engine.py:703-716 | 부분일치 |
| BUF-11 | ROE와 부채를 분리 판정: ROE 점수 + 하드필터(부채상환연수 5배) + 재무건전성 10점 | 해당 없음 | 1983 서한 https://www.berkshirehathaway.com/letters/1983.html | "businesses earning good returns on equity while employing little or no debt" | 원문확인 | 숫자 판정 | config.py:307-308, 357 ; math_engine.py:553-581, 807-836 | 부분일치 |
| BUF-12 | 다년 적자 비율 20% 초과 시 탈락 + ROE 흑자연수 비율 | §1 [대리] L35-36 (부분 대응) | 1983 서한 | "(2) demonstrated consistent earning power (future projections are of little interest to us, nor are “turn-around” situations)" | 원문확인 | 숫자 판정 | config.py:307, 310 ; math_engine.py:533-551 | 부분일치 |
| BUF-13 | 5·10·20년 이익 증가 요건 없음 | 해당 없음 | 1996 서한 | "a part interest in an easily-understandable business whose earnings are virtually certain to be materially higher five, ten and twenty years from now" | 원문확인 | 사람 판단 | 없음 | 불일치 |
| BUF-14 | ROIC 평균(수준)만 계산. 증분자본수익률 미산출 | 해당 없음 | 1992 서한 | "the best business to own is one that over an extended period can employ large amounts of incremental capital at very high rates of return" | 원문확인 | 숫자 판정 | math_engine.py:491 (기말 투하자본), 681-701 ; v2 반증 F3 src/screen/moat.py:369-401 | 불일치 |
| BUF-15 | 주주환원 10점 = 6×min(환원율/0.5,1) + 4×주식수 감소 | 해당 없음 | 1992 서한 | "Shareholders of such a business usually will benefit if it pays out most of its earnings in dividends or makes significant stock repurchases." | 원문확인 | 숫자 판정 | config.py:353-355 ; math_engine.py:791-805 | 부분일치 |
| BUF-16 | `owner_earnings = OCF − CapEx` 단일 값 — **FCF 대리지표**(1986 OE 정의 아님) | §2 [대리] L67 (FCF 수식), L72-76 | 1986 서한 https://www.berkshirehathaway.com/letters/1986.html | "These represent (a) reported earnings plus (b) depreciation, depletion, amortization… less (c) the average annual amount of capitalized expenditures… that the business requires to fully maintain its long-term competitive position and its unit volume. (If the business requires additional working capital… the increment also should be included in (c).)" | 원문확인 | 숫자 판정 | math_engine.py:460-462, 496 ; v2는 구간 구현 src/screen/v2_metrics.py:147-200 | 불일치 |
| BUF-17 | DCF는 bear/base/bull 범위(주당 low/base/high)를 산출하나 **판정·가치점수는 base만 사용, 가정 민감도(시나리오 간 판정 뒤집힘) 미확인**. OE는 시나리오 간 단일값 | 해당 없음 (methodology §6.6에만) | 1986 서한 | "(c) must be a guess - and one sometimes very difficult to make" · "I would rather be vaguely right than precisely wrong." | 원문확인 | 반대 근거로 표시 | 범위·안전마진 2종 math_engine.py:917-937, 986-987 ; 판정은 base :1010, 1044 | 불일치 |
| BUF-18 | 2단계 Owner Earnings DCF(1단계 10년, 영구성장 2.5%, ERP 4.5%) | §3 [대리] L127-128 (당시 보류) | 1994 서한 https://www.berkshirehathaway.com/letters/1994.html | "We define intrinsic value as the discounted value of the cash that can be taken out of a business during its remaining life." · "a number that is impossible to pinpoint but essential to estimate" | 원문확인 | 숫자 판정 | math_engine.py:861-940 ; config.py:363-373 | 부분일치 |
| BUF-19 | 안전마진 20% 이상이어야 PASS | 해당 없음 | 1992 서한 | "If we calculate the value of a common stock to be only slightly higher than its price, we’re not interested in buying." · "cornerstone of investment success" | 원문확인 | 숫자 판정 | config.py:376 ; math_engine.py:937, 1044 | 부분일치 |
| BUF-20 | 가격은 안전마진·OE 수익률에만 쓰고, 장기 가격 수렴은 가정하지 않음 | 해당 없음 | 1987 서한 https://www.berkshirehathaway.com/letters/1987.html | "In the short run, the market is a voting machine but in the long run it is a weighing machine." (버핏이 그레이엄을 인용) | 원문확인 | 사람 판단 | math_engine.py:878-1010 (가격 사용처) | 부분일치 |
| BUF-21 | 보유기간 개념 없음(스크리너 범위 밖) | 해당 없음 | 1988 서한 https://www.berkshirehathaway.com/letters/1988.html | "when we own portions of outstanding businesses with outstanding managements, our favorite holding period is forever" | 원문확인 | 사람 판단 | 없음 | 불일치 |
| BUF-22 | 10년 보유 요건 없음 | 해당 없음 | 1996 서한 | "If you aren’t willing to own a stock for ten years, don’t even think about owning it for ten minutes." | 원문확인 | 사람 판단 | 없음 | 불일치 |
| BUF-23 | 경영진 평가 없음. 사업 경제성만 판정 | 해당 없음 | 1989 서한 https://www.berkshirehathaway.com/letters/1989.html | "Good jockeys will do well on good horses, but not on broken-down nags." · "when a management with a reputation for brilliance tackles a business with a reputation for bad economics, it is the reputation of the business that remains intact." | 원문확인 | 반대 근거로 표시 | 없음 | 불일치 |
| BUF-24 | 질 점수 75 이상 + 안전마진 20% 동시 요구 | 해당 없음 | 1989 서한 | "It’s far better to buy a wonderful company at a fair price than a fair company at a wonderful price." | 원문확인 | 사람 판단 | math_engine.py:1044 ; config.py:379 | 부분일치 |
| BUF-25 | 과거 10년 데이터만 사용, 턴어라운드 별도 배제 없음 | §1 [대리] L35-36 (부분 대응) | 1983 서한 | "future projections are of little interest to us, nor are “turn-around” situations" | 원문확인 | 사람 판단 | math_engine.py:412-505 | 부분일치 |
| BUF-26 | OE 수익률 − 10년물 금리 스프레드를 점수화 | 해당 없음 | 1992 서한 | "When bonds are calculated to be the more attractive investment, they should be bought." | 원문확인 | 숫자 판정 | math_engine.py:957, 1002-1004, 1011-1020 | 부분일치 |
| TS-01 | ROIC 25점 + Owner Earnings 15점으로 '높은 자본수익률' 대리 | §2 [원문] L58, [대리] L70 | Fundsmith Owner's Manual p.10 https://www.fundsmith.co.uk/media/mv3abv1h/owner-s-manual.pdf | "a high quality business is one which can sustain a high return on operating capital employed. In cash." | 원문확인 | 숫자 판정 | math_engine.py:681-701, 764-790 | 부분일치 |
| TS-02 | EPS를 쓰지 않고 주당 FCF·OE를 씀 | §2 [원문] L59, [대리] L68 | Fundsmith Owner's Manual p.10 | "Earnings per share is not the same as cash, but more importantly it takes no account of the capital employed…" | 원문확인 | 숫자 판정 | math_engine.py:460-462 (EPS 미사용) | 일치 |
| TS-03 | 고수익·현금창출·일관성을 ROIC·OE·ROE로 각각 점수화 | §2 [원문] L60, [대리] L69 | Fundsmith Owner's Manual p.15 | "a screening process of their financial results to identify high return, cash generative, consistently performing businesses" | 원문확인 | 숫자 판정 | config.py:316-324 ; math_engine.py:660-860 | 일치 |
| TS-04 | 재투자 1파운드당 1파운드 이상 가치 창출 검증 없음(DCF 성장 haircut만) | §2 [원문] L61 | Fundsmith Owner's Manual p.12 | "reinvest at least a portion of their excess cash flow back into the business to grow while generating a high return on the cash thus reinvested… more than a pound of stock market value for each pound reinvested" | 원문확인 | 숫자 판정 | math_engine.py:892-896 (역사 OE CAGR×0.6) | 부분일치 |
| HM-01 | 스크리너가 초과성과를 주장하지 않도록 면책 문구 고정 | §3 [원문] L106-108 | I Beg to Differ https://www.oaktreecapital.com/insights/memo/i-beg-to-differ | "The consensus opinion of market participants is baked into market prices." (2022 메모가 2006 메모를 인용한 문장) | 원문확인 | 사람 판단 | config.py:629-633 (SCREEN_DISCLAIMER) | 일치 |
| HM-02 | 동일 면책·'미검증 가설' 표기 | §3 [원문] L106-108 | I Beg to Differ | "if investors lack insight that is superior to the average of the people who make up the consensus, they should expect average risk-adjusted performance" | 원문확인 | 사람 판단 | config.py:629-638 | 일치 |
| HM-03 | 동종 대비 가격 비교는 v2에만 있고 v3에는 없음 | §3 [원문] L109-110 | I Beg to Differ | "you have to invest in things that others haven’t flocked to and caused to be fully valued" | 원문확인 | 사람 판단 | v3 없음 | 부분일치 |
| HM-04 | '현재의 양적 정보'로 초과성과를 주장하지 않는다고 문서·면책에 명시 | §3 [원문] L111-119 | I Beg to Differ | "Readily available quantitative information with regard to the present cannot be the source of superior performance." (앤드루 막스) | 원문확인 | 사람 판단 | config.py:629-633 | 일치 |
| HM-05 | 가격 컨텍스트 4지표(fcf_yield_latest, 3년 평균, peer.diff_pp, 평균 대비 pp) | §3 [대리] L121-128 | 해당 없음(원문 문장 없음 — 팀 지표) | 원문에 없는 팀 대리지표. 원문 취지는 '컨센서스가 가격에 반영된다'까지 | 해석 | 숫자 판정 | v3는 owner_earnings_yield만 구현(math_engine.py:957), 3년 평균·동종 비교 없음 | 불일치 |
| NM-01 | GP/A 10점 (매출총이익/총자산) | §4 L155-167 | Novy-Marx NBER WP 15940 초록 https://www.nber.org/papers/w15940 | "Profitability, as measured by gross profits-to-assets, has roughly the same power as book-to-market predicting the cross-section of average returns." | 원문확인 | 숫자 판정 | config.py:331 ; math_engine.py:718-726 | 부분일치 |
| NM-02 | 코드 주석이 GP/A를 "버핏: 회계 왜곡이 적은 수익성 지표"로 귀속 | §4 L155-167 (문서는 버핏 귀속 안 함) | 버핏 원문에서 확인 못함 (확인한 11개 서한 전체 검색) | 원문에 GP/A·매출총이익/총자산 기준 없음. 1986 서한의 'Gross Profit'은 재무제표 행 이름 1건뿐 | 미확인 | 사람 판단 | math_engine.py:725 (주석) | 미확인 |
| V3-G01 | 다년 적자 비율 20% 초과 시 탈락 (`GATE_LOSS_RATIO_MAX`) | 해당 없음 | 1983 서한 (취지만) | "demonstrated consistent earning power" — 20% 허용 수치는 원문에 없음 | 해석 | 숫자 판정 | config.py:307, 310 ; math_engine.py:521-551 | 부분일치 |
| V3-G02 | 장기부채/최근 3년 평균 순이익 5배 초과 시 탈락 | 해당 없음 | 1983 서한 (취지만) | "employing little or no debt" — 5배 수치는 원문에 없음 | 해석 | 숫자 판정 | config.py:308 ; math_engine.py:553-581 | 부분일치 |
| V3-G03 | 희석주식수 CAGR +2% 초과 시 탈락 | 해당 없음 | 1983 서한 (주식 발행 가치 대등성, 부분 취지) | "we will consider issuance of stock when we receive as much in intrinsic business value as we give" — 연 2% 상한은 원문에 없음 | 해석 | 숫자 판정 | config.py:309 ; math_engine.py:583-613 | 부분일치 |
| V3-G04 | 최신 분기 자기자본 음수면 탈락 | 해당 없음 | 원문 근거 못 찾음 | 확인한 서한에 '자기자본 음수 탈락' 기준 없음(1977 서한은 'unusual debt-equity ratios'를 예외로 언급) | 미확인 | 숫자 판정 | math_engine.py:615-627 | 미확인 |
| V3-G05 | 자기자본 50% 이상 감소 + 자사주매입 > 순이익 0.5배면 경고 | 해당 없음 | 1992 서한 (자사주매입 취지만) | "makes significant stock repurchases" — 50%·0.5배 수치는 원문에 없음 | 해석 | 반대 근거로 표시 | config.py:311 ; math_engine.py:628-651 | 부분일치 |
| V3-D01 | 종합 점수 임계치 PASS 75 / WATCH 55 / **FAIL 55 미만** (`VERDICT_SCORE_FAIL=40`은 정의만 있고 분기에 쓰이지 않음) | 해당 없음 | 원문 근거 없음 | 원문에 점수 합산·컷오프 없음 | 미확인 | 숫자 판정 | config.py:379-381 ; math_engine.py:1037-1062(분기), 1122-1129(노출) | 미확인 |
| V3-D02 | 해자 점수 커버리지 0.60 미만이면 PASS 차단 | 해당 없음 | 원문 근거 없음 | 원문에 커버리지 개념 없음 | 미확인 | 숫자 판정 | config.py:385 ; math_engine.py:1035, 1082 | 미확인 |
| V3-D03 | EV/EBIT 지표 산출 | 해당 없음 | 원문 근거 없음 | 확인한 서한에 EV/EBIT 없음 | 미확인 | 숫자 판정 | math_engine.py:894, 959-961 | 미확인 |
| V3-H01 | 가설 1 "경쟁우위(해자)가 있고 장기적으로 일관된다" | §1 전체 취지 (가설문 자체는 없음) | 2007 서한 p.5 | "enduring “moat” that protects excellent returns on invested capital" | 해석 | 숫자 판정 | src/screener_v3/journal.py:343-353 | 부분일치 |
| V3-H02 | 가설 2 "높은 자기자본이익률이 유지된다" | §2 취지 (ROE 항목 없음) | 1977 서한 | "return on equity capital" | 해석 | 숫자 판정 | journal.py:355-365 | 부분일치 |
| V3-H03 | 가설 3 "이익이 현금으로 남고 주주에게 돌아간다" | §2 [원문] L58-61 | 1986 서한 ; 1992 서한 | OE 정의(1986) + 배당·자사주매입(1992) | 해석 | 숫자 판정 | journal.py:367-377 | 부분일치 |

### 2.1 판정 역할 구분표 — 발굴 신호 / PASS 근거 / 사람 확인 항목 (준서 #303)

**설계 원칙 (이번 합의는 설계 방향만 확정 — 1단계 승인·2단계 구현 시작 아님)**:
1. **높은 점수만으로 해자·경영진을 검증했다고 처리하지 않는다.** `ROIC`·`FCF(OCF−CapEx)` 같은 정량 수치는 **발굴에 쓸 신호**다.
2. **핵심 근거가 없거나 합리적인 DCF 가정(5년/10년, bear/base/bull, OE 정의 등)에 따라 결론이 바뀌면, 발굴 후보로는 남겨도 `PASS`는 보류한다.**
3. **정성 기준은 지우지 않고 확인할 증거와 반대 근거를 남긴다.**
4. **`BOOK-01~07`은 확인된 원문만 근거로 쓰고, 확인 안 된 주장은 자동 판정에 넣지 않는다.**

| 구분 (역할) | 해당 기준ID (본표 48행 전체) | 자동 판정·화면 처리 원칙 |
|---|---|---|
| **① 발굴에 쓸 신호** (후보 추출·정렬·1차 경고; 점수만으로 해자/경영진 검증 금지) | `BUF-05`·`BUF-10`·`BUF-11`·`BUF-12`·`BUF-14`·`BUF-15`·`BUF-25`·`BUF-26`, `TS-01`·`TS-02`·`TS-03`·`TS-04`, `HM-03`·`HM-05`, `NM-01`·`NM-02`(귀속 주석 제거·지표는 `NM-01`에 통합), `V3-G01`·`V3-G02`·`V3-G03`·`V3-G04`·`V3-G05`, `V3-H01`·`V3-H02`·`V3-H03` (24건) | 정량 점수·하드필터·동종 비교 신호로 후보를 추린다. 단, 해자·경영진·장기 경제성이 자동으로 검증된 것으로 표시하지 않는다. (`NM-02` 버핏 귀속 주석은 제거 대상) |
| **② PASS에 필요한 근거** (핵심 근거 부재 또는 합리적 DCF 가정 민감 시 발굴 후보는 유지·PASS는 보류) | `BUF-04`·`BUF-16`·`BUF-17`·`BUF-18`·`BUF-19`·`BUF-24`, `V3-D01`·`V3-D02`·`V3-D03`, `HM-01`·`HM-02`·`HM-04` (12건) | `OCF−CapEx`(FCF 대리)와 1986 OE 구분, DCF 가정(`config.py:363-376`) 민감도 확인(`bear`/`base`/`bull`·5년/10년 등), 커버리지·면책 충족이 없으면 `PASS`를 보류하고 후보(`WATCH`/보류)로만 남긴다. |
| **③ 사람이 확인할 항목** (정성 기준 — 지우지 않음, 증거와 반대 근거 필수 기록) | `BUF-01`·`BUF-02`·`BUF-03`·`BUF-06`·`BUF-07`·`BUF-08`·`BUF-09`·`BUF-13`·`BUF-20`·`BUF-21`·`BUF-22`·`BUF-23` (12건) | 자동 점수화 대신 아래 **확인할 증거 / 반대 근거** 체크리스트를 사람 판단 칸에 남긴다. (합계 24+12+12 = 48행) |

**정성 기준(사람이 확인할 항목 12건) 확인할 증거 · 반대 근거**:

| 기준ID | 정성 항목 | 확인할 증거 | 반대 근거 (반증 신호) |
|---|---|---|---|
| `BUF-01` | 사업 이해 가능성(능력범위) | 사업모델·핵심 매출원·고객·경쟁구도를 10-K로 설명 가능 | 수익구조 불투명·복잡한 금융/파생 의존·기술 변화 예측 불가 |
| `BUF-02` | 장기 경제성 | 10년 이상 수요 지속·단가 유지·자본효율 구조 확인 | 구조적 사양 산업·대체재 잠식·규제 리스크 |
| `BUF-03` | 경영진 정직·유능 | 자본배분 일관성·주주서한 실책 인정·현명한 자사주매입/배당 | 과도한 희석·무리한 M&A·경영진 보수 괴리·회계 불투명 |
| `BUF-06` | 해자 방향(확대/축소) | 최근 3~5년 점유율·매출총이익률·가격결정력 추세 유지/개선 | 핵심 부문 점유율 하락·마진 축소·경쟁사 추격 |
| `BUF-07` | 산업 안정성(해자 재건 불필요) | 제품·유통 변화 속도가 낮고 유지 CapEx 비중이 낮음 | 해자 유지를 위해 매년 대규모 R&D·설비 재투자 필수 |
| `BUF-08` | 저비용 생산자·브랜드 | 공시·주석에서 원가 우위 또는 가격 프리미엄 근거 확인 | 동종 대비 원가 열위·할인 판촉 의존 |
| `BUF-09` | 프랜차이즈 3조건 | (1) 필수/선호 (2) 대체재 부재 (3) 가격규제 없음 모두 확인 | 대체재 출현·가격 규제·고객 이탈 |
| `BUF-13` | 5·10·20년 이익 증가 | 장기 시장 성장·가격결정력·재투자 여력 근거 | 성숙 포화·단기 일회성 이익·원가 전가 실패 |
| `BUF-20` | 장기 보유 관점(가격 수렴 비가정) | 단기 주가 반등이 아닌 사업 내재가치 복리 논지 | 단기 이벤트·멀티플 확장만 기대 |
| `BUF-21`·`BUF-22` | 10년 이상 보유 요건 | 10년 보유 시에도 핵심 해자가 훼손되지 않는 근거 | 3년 내 구조 변화 위험으로 장기 보유 불가 |
| `BUF-23` | 사업 경제성 vs 경영진 | 열악한 산업이 아닌 우량 사업 경제성 자체를 1차 확인 | 좋은 경영진에만 의존하는 구조적 열위 산업 |

---

## 3. 불일치·부분일치 상세 (검수용)

각 항목은 "무엇이 어긋났는가 / 근거 / 영향 / 권고" 순서다. **권고는 제안일 뿐이고, 기준·산식 변경은 이 단계 범위 밖이다**(규칙 1: 코드·PASS 기준·산식 변경 금지).

### F-01. `docs/philosophy_framework.md`가 v2 파이프라인 문서이고, v3 판정 체계와 다르다 (구조 불일치)

- 문서: 판정 규칙 `screen-rules-v1.0.0` = "영업이익률 and 희석주당 FCF 모두 개선 + 3년 누적 FCF > 0 → 정량 검토 후보"(L35-36). 이 규칙은 v2 `src/screen/rules.py:14-95`에 그대로 구현돼 있다(C1/C2/C3).
- v3 현행: `math_engine.verdict()`는 **질 점수 75점 + 안전마진 20%**로 PASS를 정하고(L1044), 영업이익률·주당 FCF의 '개선 여부'를 판정에 쓰지 않는다. 3년 누적 FCF 조건도 없다.
- 영향: 문서를 읽고 v3 동작을 예상하면 틀린다. 뮤즈·Dot이 문서를 기준으로 v3를 검수하면 존재하지 않는 규칙을 확인하게 된다.
- 권고: 1단계에서는 문서를 고치지 않는다(기준 동결). 2단계에서 `philosophy_framework.md`에 v3 절을 추가하거나 v2/v3 문서를 분리할지 뮤즈·준서가 결정.

### F-02. v3의 `owner_earnings`는 FCF 대리지표이고, 1986 Owner Earnings 정의와 다르다 (BUF-16/F-02)

- 원문(1986): (a) 보고이익 + (b) 감가상각·비현금비용 − (c) **유지에 필요한** 설비투자(추정) − (c)에 포함되는 **유지에 필요한 추가 운전자본**. 전문과 운전자본 단서 문장은 [reviews/stage1_book_check_and_corrections.md](reviews/stage1_book_check_and_corrections.md) §3.2.
- v2: 하한 = OCF − 총 CapEx, 상한 = OCF − D&A의 **민감도 구간**(`src/screen/v2_metrics.py:147-200`). v2 코드 자신이 하한을 "현행 FCF"(`:156-157`, `:250`)로 적고, 두 끝값의 순서가 뒤집힌 경우를 `ordering_inverted`(`:263`)로 따로 표시한다.
- v3: `owner_earnings = ocf - capex` 단일 값(`math_engine.py:460-462`)만 남고 상한·구간이 없다. DCF도 이 단일 값을 쓴다. **이 값은 `OCF − CapEx`(레버리지드 FCF)이며, 유지투자 추정과 운전자본 범위가 빠져 있다.**
- 정정(2026-12-17, #293): 종전 이 항목은 v3 값을 "1986년 정의의 보수적 하한"이라고 적었다. 그 표현은 **철회**한다 — OCF−CapEx는 성장 CapEx가 큰 해에는 OEM보다 작지만 운전자본이 풀린 해에는 커질 수 있어 **OE의 하한이라고 단정할 수 없다**(항목별 대조는 새 문서 §3.2).
- 영향: 필드 이름은 `owner_earnings`인데 값은 FCF 대리지표다. "버핏의 Owner Earnings"라고 부르면 과대 표기다. methodology §6.6이 요구한 "구간 폭이 판정을 뒤집으면 '가정에 민감'" 표기가 v3에 없다.
- 권고: 표기 문제(v3 응답에서 `owner_earnings`를 "FCF 대리지표(OCF−CapEx) / Owner Earnings 대리"로 명시)는 2단계 후보. 산식 변경은 하지 않는다.

### F-03. 현금전환 계산 방식이 문서와 v3가 다르다 (TS-03)

- 문서: `ΣFCF(최근 3개 회계연도) / Σ순이익(같은 3개 연도)` 단일 비율(L69).
- v3: 연도별 `fcf_conversion = OE/순이익`의 **단순 평균**(`math_engine.py:462, 778`).
- 영향: 두 값은 3년 누적 비율과 연평균 비율로 다르며, 이익이 큰 해에 가중이 달라진다. 같은 종목이 문서 기준과 v3 기준에서 다른 숫자로 보인다.
- 권고: v3 산식을 바꾸지 않고, 2단계에서 지표 정의표에 두 방식을 병기.

### F-04. ROIC 정의가 세 곳에서 다르다 (BUF-05)

- 문서(L70): NOPAT / **평균** 투자자본, 투자자본 = 자기자본 + 장기부채(유동·비유동) + 단기차입 + **운용리스부채 + 금융리스부채** − 현금.
- v2: 같은 정의를 재무상태표 표시값으로 구현(평균, 리스 포함) — `src/screen/metrics.py:422-470`.
- v3: `invested_capital = (장기부채 + 단기차입) + 자기자본 − 현금`을 **기말 잔액**으로 계산(`math_engine.py:445-447, 491`), 운용리스부채 태그 없음(`config.py:241-258 INSTANT_TAGS`).
- 영향: v3 ROIC는 리스가 큰 소매·항공에서 과대, 자본이 급변한 해에 왜곡. 문서의 "기초·기말 평균" 요건 미충족.
- 권고: 2단계에서 v3 ROIC 필드에 `basis: period_end` 표기를 노출할지 검토. 계산 변경은 뮤즈 범위 지정 후.

### F-05. GP/A를 버핏 지표로 귀속한 코드 주석은 근거가 없다 (NM-02)

- `math_engine.py:725` 주석: "GP/A = 매출총이익 / 총자산 (버핏: 회계 왜곡이 적은 수익성 지표)".
- 확인한 11개 서한 전체에서 'gross profit' 언급은 1986 서한의 재무제표 행 이름 1건뿐이고, 총이익/총자산 지표나 그에 대한 버핏 발언은 없다.
- GP/A의 실제 출처는 Novy-Marx(2010)이며 문서 §4도 그렇게 적고 있다.
- 영향: 공개 저장소에서 코드 주석이 버핏에게 없는 주장을 붙인다. 준서의 "모르는 걸 아는 척하지 않기" 규칙에 정면으로 걸린다.
- 권고: 주석 정정(버핏 → Novy-Marx)은 텍스트 1줄 수정이지만 이 단계 규칙상 코드 변경 금지이므로 **뮤즈 승인 후 2단계 첫 수정 후보**로 올린다.

### F-06. 가격 컨텍스트 4지표 중 3개가 v3에 없다 (HM-05)

- 문서 §3 대리: `fcf_yield_3y_avg`, `peer.diff_pp`, `fcf_yield_vs_3y_avg_pp`.
- v3: `owner_earnings_yield`, `owner_earnings_spread`(10년물 대비)만 있음. 3년 평균·동종 비교·그 차이 pp는 없다.
- 영향: 막스 관점의 "역사적 평균·동종 대비" 판단을 v3 화면에서 할 수 없다. `peer.diff_pp`는 v2 가격 컨텍스트에만 있다.

### F-07. DCF·안전마진은 문서에서 '보류'였는데 v3에서 판정 기준이 됐다 — 그리고 가정 민감도를 확인하지 않는다 (BUF-17/18/19)

- 문서 §3 L127-128: "역산(DCF)·내재 성장률·민감도는 하지 않았다… [보류]". §3 경계 L150: "단일 시점 종가 ÷ 단일 연도 FCF는 밸류에이션이 아니다."
- v3: 2단계 DCF + 3시나리오 + 안전마진 20% PASS 조건. `DCF_DISCLAIMER`로 미검증 가설임을 표기하지만 **PASS/FAIL을 가르는 조건**이다.
- 정정(2026-12-17, #293): 종전 BUF-17 서술은 "OE 구간 없음 / 범위 없음"으로 읽히게 적혀 있었다. 실제로는 v3가 **`bear`·`base`·`bull` 세 시나리오로 주당가치 low/base/high와 안전마진 base·conservative를 산출한다**(`math_engine.py:917-937`, `:986-987`). 문제는 범위의 부재가 아니라 **판정이 `base` 하나만 쓰고(`:1010`, `:1044`) 시나리오에 따라 판정이 뒤집히는지 확인·표기하지 않는 것**(`assumption_sensitive` v3 0건, v2에만 있음)이다.
- 영향: 문서만 읽은 사람은 v3가 밸류에이션을 판정에 쓰는 것을 모른다. 원문(1992·1994)은 안전마진과 내재가치 추정을 지지하므로 '버핏 위반'은 아니지만, 문서-코드 불일치다. 또 화면의 `low/base/high`는 보이는데 그 범위가 판정에 반영되지 않는다는 점이 드러나지 않는다(새 문서 §3.3).

### F-08. 해자 관련 원문 기준 5개가 v3에서 판정되지 않는다 (BUF-06~09, 23)

해자 방향(두 시험), 해자 재건 필요성, 저비용/브랜드 구분, 프랜차이즈 3조건, 경영진 평가가 모두 없다. v3는 "해자"를 ROIC·GP/A·마진·OE 점수로만 대리한다.
- v2에는 `moat_direction`(src/screen/moat.py:107-240)과 falsification triggers(:291-420)가 있다.
- 영향: v3 응답의 `hypotheses[0]`이 "해자가 있고 일관된다"고 말하지만, 실제로는 자본수익률·마진·현금 점수일 뿐이다. 뮤즈 #114의 "후보 추천이 아니라 가설 통과 목록" 표현과도 어긋날 수 있다.

### F-09. 부채를 ROE와 분리해 판정한다 (BUF-11)

- 원문(1983): "good returns on equity **while employing little or no debt**" — 한 조건.
- v3: ROE 점수는 레버리지를 보지 않고(자기자본 평균만), 부채는 하드필터(장기부채/순이익 5배)와 재무건전성 6점으로 따로 본다.
- 영향: 자기자본이 작아 ROE가 높은 기업이 ROE 15점 만점을 받을 수 있다. 원문의 결합 조건을 충족하지 않는데도.
- 비고: 하드필터의 `NEGATIVE_EQUITY`와 `EQUITY_SHRED_BY_BUYBACKS`가 일부를 잡지만, '적은 부채' 요건은 아니다.

### F-10. 증분자본수익률·재투자 1파운드 검증이 없다 (BUF-14, TS-04)

- 원문(1992·Fundsmith)은 "증분 자본을 높은 수익률로 투입"과 "재투자 1파운드당 1파운드 이상 시장가치"를 요구.
- v3: 평균 ROIC와 과거 OE CAGR×0.6(성장 haircut)만. 증분 개념 없음.
- v2: 반증 F3(이익 성장 < 투하자본 성장)이 부분 대체(`src/screen/moat.py:369-401`)하나 지표로 산출되지는 않음.

### F-11. v3 전용 수치 규칙 3건은 원문에 없는 팀 임계값이다 (V3-G01~G03)

적자 비율 20%, 부채/순이익 5배, 희석 2%는 모두 팀 규칙이고 원문은 정성 표현("consistent earning power", "little or no debt")만 준다. 이 사실은 methodology 서두가 이미 밝히고 있다("숫자 문턱은 전부 '팀의 1차 분석 규칙'"). 문서-코드 불일치는 아니지만, **원문 대조표에서 '버핏 기준'으로 오인되지 않도록** 구분 열을 `해석`으로 두었다.

### F-12. 0단계 애매 21건은 이 단계에서도 미검증이다

`docs/mobile-ia-reorg.md`(0단계 인벤토리, 122개 항목·애매 21건)의 애매 항목 분류는 준서 확인 전이며, 이번 원문 대조와 별개로 **여전히 미검증**이다. 이 표가 그 21건을 해소하지 않는다.

---

## 4. 책 실물 확인 대기 항목 (준서 직접 확인 대기 — `미확인`)

`research/methodology.md` §6.12의 7개 항목이다. **책 제목·판본·쪽수를 특정하지 않았고, 지어내지 않았다.** 책에서 확인하기 전까지 이 7건은 `미확인`이며, v2·v3 규칙의 근거는 서한 원문까지만이다.

**표 위치(2026-12-17 이동)**: 준서 님이 책을 보며 채우는 **단일 표**는 [reviews/stage1_book_check_and_corrections.md](reviews/stage1_book_check_and_corrections.md) **§2.2**에 있다(7행, `확인할 문장이나 핵심 주장`·`관련 주주서한`·`판본(준서 기입)`·`쪽수(준서 기입)`·`대조 결과(준서 기입)` 열). 같은 표를 두 곳에 두면 어긋나므로 여기서는 표를 두지 않는다. 행 ID와 연결 근거(서한)는 이전과 같다: BOOK-01(BUF-05·07·08) · BOOK-02(2007 p.6 See's Candy) · BOOK-03(BUF-09) · BOOK-04(BUF-18·19) · BOOK-05(BUF-16·17) · BOOK-06(BUF-06) · BOOK-07(BUF-21·22).

책 실물 확인 시 기록할 것(방법론 §6.12 절차 유지): ① 제목·저자·판본·페이지 ② 주장별 책 문장과 서한 원문 대조 ③ 불일치 시 서한 우선·차이 기록 ④ 2차 해설서면 해설자 해석과 버핏 원문 분리.

**확인할 책 제목**: 미정. 준서가 지정하기 전에는 임의로 지목하지 않는다(예: 특정 번역서를 '그 책'으로 단정하지 않음).

---

## 5. `docs/philosophy_framework.md` 전수 인덱스 (누락 없음 확인용)

문서 224행 전체를 절 단위로 훑어, 각 항목이 본표 어느 행으로 갔는지 적었다.

| 문서 절·줄 | 항목 | 본표 행 | 비고 |
|---|---|---|---|
| L1-18 | 제목·4층 표(원문/대리/증거/보류)·표본 한계 | — | 문서 구조. 기준 아님 |
| L20-21 | §1 버핏 제목 "가격 인상과 경쟁 이후에도 남는 해자" | BUF-05 | — |
| L22-30 | §1 [원문] 2007 서한 인용 6건 + 출처 | BUF-05, BUF-07, BUF-08 | 6건 모두 2007 PDF p.5·p.14에서 문장 확인 |
| L31-33 | §1 [대리] 영업이익률·전년 대비 pp | BUF-05 | v3는 점수 곡선(OPM_CURVE)으로 대체 |
| L34 | §1 [대리] 3년 누적 FCF > 0 | TS-03 | v3에 '3년 누적' 조건 없음 |
| L35-36 | §1 [대리] 판정 규칙 screen-rules-v1.0.0 | BUF-12, BUF-25, F-01 | v2 rules.py에 구현, v3에 없음 |
| L38-44 | §1 [증거] HD·LOW 관측표 | — | 데이터(기준 아님) |
| L46-52 | §1 경계(마진≠가격결정력, comp 매출 미수치화, 해자 넓어짐 보류) | BUF-09, BUF-06 | 경계 서술이 곧 미구현 항목 |
| L55-56 | §2 테리 스미스 제목 | TS-01~04 | — |
| L57-63 | §2 [원문] Fundsmith 인용 4건 + 출처 | TS-01, TS-02, TS-03, TS-04 | PDF p.10·12·15에서 문장 확인 |
| L64-70 | §2 [대리] FCF·희석주당 FCF·현금전환(3년)·ROIC(보조) 수식 | BUF-16, BUF-05, TS-03 | 현금전환·ROIC 정의 불일치 F-03·F-04 |
| L72-76 | §2 현금전환 3년 해설 | TS-03 | — |
| L78-82 | §2 ROIC N/A 사유(LOW·HD 자기자본 음수) | BUF-05 | v3는 `invested_capital > 0` 조건만 |
| L84-94 | §2 [증거] HD·LOW 관측표 | — | 데이터 |
| L96-101 | §2 경계(자사주매입 효과 분리 보류, 52/53주 표시만) | V3-G05, BUF-15 | v3 `ANNUAL_DAYS_MIN/MAX`는 채택 창구 |
| L103-104 | §3 하워드 막스 제목 | HM-01~05 | — |
| L105-119 | §3 [원문] I Beg to Differ 인용 4건 + 경고문 | HM-01, HM-02, HM-03, HM-04 | 원문 HTML에서 문장 확인. 1번 문장은 2022 메모가 2006 메모를 인용한 것 |
| L121-128 | §3 [대리] 가격 컨텍스트 5줄(fcf_yield_latest·3y_avg·peer.diff_pp·vs_3y_avg·DCF 보류) | BUF-04, HM-05, F-06, F-07 | v3는 2개만 구현 |
| L130-147 | §3 [증거] 관측 가격·수익률표 | — | 데이터 |
| L149-153 | §3 경계(단일 시점·단일 연도 FCF는 밸류에이션 아님) | BUF-04, BUF-19 | — |
| L155-167 | §4 Novy-Marx와 이 프로젝트의 차이(GP/A) | NM-01, NM-02 | 논문 초록에서 변수 확인 |
| L169-184 | §5 사전 판정·사후 평가 분리 프로토콜 | — | 기준 아님(절차). v3에서는 Journal 고정 저장이 대응 |
| L186-201 | §6 가격 데이터 출처·검증·재배포 | — | 기준 아님(데이터 품질) |
| L203-223 | §7 자비스 팀용 JSON 실행법 | — | 기준 아님(실행법) |

**결론**: 기준에 해당하는 항목은 §1·§2·§3·§4의 원문 인용과 대리지표이며, 본표 BUF-01~26·TS-01~04·HM-01~05·NM-01~02로 전부 매핑했다. §5~§7은 기준이 아니라 절차·데이터·실행법이다.

---

## 6. v3 현행 코드 기준 인덱스 (버핏 기준 외 항목 포함)

### 6.1 하드 필터 `math_engine.hard_gate()` — `src/screener_v3/math_engine.py:521`

| 점검 | 임계값(상수 위치) | 판정 | 관련 행 |
|---|---|---|---|
| FREQUENT_LOSSES | 적자연수/전체 > 0.20 (`config.py:307`, 최소 5년 `:310`) | 탈락 | V3-G01, BUF-12 |
| NET_DEBT_OVER_5X_NI | 장기부채 / 최근 3년 평균 순이익 > 5 (`config.py:308`) | 순이익≤0이면 탈락 | V3-G02, BUF-11 |
| SHARE_DILUTION | 희석주식수 CAGR > 0.02 (`config.py:309`) | 탈락, 0.5%~2%는 경고 | V3-G03 |
| NEGATIVE_EQUITY | 최신 분기 자기자본 < 0 (`math_engine.py:615-627`) | 탈락 | V3-G04 |
| EQUITY_SHRED_BY_BUYBACKS | 자기자본 50%↓ + 자사주매입 > 순이익 0.5배 (`config.py:311`) | 경고 | V3-G05 |

### 6.2 해자 점수 `moat_score()` — `math_engine.py:660`, 가중치 `config.py:316-324`

| 구성 | 배점 | 계산 위치 | 관련 행 |
|---|---|---|---|
| roic | 25 | `math_engine.py:681-701` (ROIC_CURVE `config.py:327`) | BUF-05, TS-01 |
| roe | 15 | `:703-716` (ROE_CURVE `:329`) | BUF-10, V3-H02 |
| gp_over_assets | 10 | `:718-726` (GPA_CURVE `:331`) | NM-01, NM-02 |
| margins | 15 | `:728-762` (OPM_CURVE `:333`) | BUF-05 |
| owner_earnings | 15 | `:764-789` | BUF-16, BUF-17 |
| shareholder_returns | 10 | `:791-805` (SH_RETURN_FULL `:353`) | BUF-15, V3-G05 |
| balance_sheet | 10 | `:807-836` | BUF-11 |
| 가중 평균 재정규화 | — | `:839-855`, 커버리지 하한 `config.py:385` | V3-D02 |

### 6.3 밸류에이션·판정

| 항목 | 계산 위치 | 관련 행 |
|---|---|---|
| OE 수익률·10년물 스프레드 | `math_engine.py:951-958` | BUF-26 |
| EV/EBIT | `:894, 959-961` | V3-D03 |
| 2단계 DCF·3시나리오 | `:861-940`, 가정 `config.py:363-373` | BUF-18, BUF-17 |
| 안전마진(base·conservative) | `:930-937`, PASS 기준 `config.py:376` | BUF-19 |
| 종합 점수(질 70% + 가치 30%) | `:1006-1060` — 판정 분기 `:1037-1062`(PASS ≥75 · WATCH ≥55 · FAIL <55). `VERDICT_SCORE_FAIL=40`은 `config.py:381` 정의만, 참조 0건 | V3-D01 |
| PASS 차단(커버리지·시총 N/A·핵심입력 결측) | `:1080-1093` | V3-D02 |

### 6.4 버핏 기준이 아닌 데이터 품질·운영 규칙 (대조표에서 제외)

`MAX_SHARES_AGE_DAYS=540`(config.py:279), `BS_COMPONENT_MAX_AGE_DAYS=400`, `CORE_INPUT_FIELDS`(config.py:285-292), `MIN_YEARS_FOR_SCORING=3`, TTL·캐시·보안 토큰·CORS, `SEC_MAX_REQUESTS_PER_SECOND=8`. 이들은 원문 대조 대상이 아니라 데이터 신뢰성 규칙이다.

---

## 7. v3 자동 반증 조건 10건 (`journal.disproof_conditions()` — `src/screener_v3/journal.py:253`)

임계값은 `journal.py:48-58 DISPROOF_THRESHOLDS`.

| ID | 조건 | 임계 | 원문 근거 | 구분 | 일치·불일치 |
|---|---|---|---|---|---|
| DIS-01 | TTM 영업이익률 < 다년 평균 | 동적(10년 평균) | 1991 프랜차이즈·2007 해자 (취지) | 해석 | 부분일치 |
| DIS-02 | ROIC 평균 < 12% | 0.12 | 2007 "excellent returns on invested capital" | 해석 | 부분일치 |
| DIS-03 | ROE 평균 < 15% | 0.15 | 1977 "return on equity capital" | 해석 | 부분일치 |
| DIS-04 | 자기자본 < 0 | 0 | 원문 근거 없음 | 미확인 | 미확인 |
| DIS-05 | FCF 전환율 평균 < 0.6 | 0.60 | Fundsmith "In cash" (취지) | 해석 | 부분일치 |
| DIS-06 | TTM Owner Earnings ≤ 0 | 0 | 1986 OE (취지) | 해석 | 부분일치 |
| DIS-07 | 장기부채 상환연수 > 5 | 5.0 | 1983 "little or no debt" (취지) | 해석 | 부분일치 |
| DIS-08 | 희석주식수 CAGR > 2% | 0.02 | 1983 주식 발행 가치 대등성 (부분 취지) | 해석 | 부분일치 |
| DIS-09 | 안전마진 < 0 | 0 | 1992 margin of safety | 해석 | 부분일치 |
| DIS-10 | OE 수익률 − 10년물 < 0 | 0 | 1992 채권 비교 | 해석 | 부분일치 |

---

## 8. 우선 대조 후보 매핑 (지시서 목록 → 본표 행)

| 우선 후보 | 본표 행 |
|---|---|
| 이해 가능성 | BUF-01 |
| 경제적 해자 | BUF-05, BUF-06, BUF-07, BUF-08, BUF-09 |
| 자본수익률 ROE·ROIC | BUF-10, BUF-05, BUF-14 |
| 부채 수준 | BUF-11, V3-G02 |
| 이익의 일관성 | BUF-12, BUF-13, BUF-25 |
| 자본배분 | BUF-14, BUF-15, V3-G05 |
| 경영진 평가 | BUF-03, BUF-06, BUF-23 |
| 가격 대비 가치·안전마진 | BUF-04, BUF-19, BUF-24, BUF-26 |
| 오너 어닝·현금흐름 | BUF-16, BUF-17, TS-01, TS-02, TS-03 |
| 보유 기간 | BUF-21, BUF-22 |

---

## 9. 미확인·한계 (이 단계에서 확정하지 않은 것)

1. **책 인용 7건(§4)** — 준서 직접 확인 전까지 `미확인`. 확인 없이 '책으로 확인했다'고 쓰지 않는다.
2. **Novy-Marx 논문 본문** — 초록 페이지만 열었다. GP/A 정의 문장은 초록에서 확인했으나 표본·방법 수치는 본문 미열람.
3. **1998·2000 서한** — 공식 사이트에서 본문을 받지 못했다(HTML이 PDF 연결 페이지). 이번 대조 대상 문장은 없지만, "확인한 11개 서한 전체"라는 표현의 범위는 1977·1983·1986·1987·1988·1989·1991·1992·1994·1996·2007로 한정한다.
4. **`docs/philosophy_framework.md`의 v2 관측값**(HD·LOW 마진·현금전환·FCF 수익률) — 이 표는 기준과 코드 위치만 대조했고, 관측 숫자를 재계산해 검증하지 않았다.
5. **0단계 애매 21건** — 미검증 유지(F-12).
6. **뮤즈 독립 검수·단계 승인** — 아직 없다. 이 문서는 피클 자체 보고이며, 검수 결과에 따라 행 추가·판정 변경이 가능하다.
7. **FX·시점**: 원문 확인은 2026-12-17 13:28~13:32 KST 시점의 공식 사이트 응답이다. 이후 페이지가 바뀌면 재확인 필요(§1 SHA-256로 대조 가능).
8. **탐색 범위 확장(2026-12-17 13:43~13:48 KST 보완, 판정 변경 없음)**: 미확인 5행 탐색을 위해 연례 서한 **48건(1977~2024)** 과 `An Owner's Manual`을 다시 내려받아 검색했다. 이때 1998·1999는 `letters/1998htm.html`·`letters/1999htm.html`, 2000·2001은 `2000ar/2000letter.html`·`2001ar/2001letter.html`로 **본문 HTML을 열 수 있었다** — 위 3번의 "1998·2000 열람 실패"는 그 시점 접근 결과이며, 이번에 열렸다. 다만 이 문서의 48행 판정은 11건 서한으로 이미 성립하므로 **판정은 그대로 동결**한다. 탐색 결과는 [stage1_follow_up_hypotheses.md](reviews/stage1_follow_up_hypotheses.md) §6에 있다(5행 전부 `미확인` 유지).
9. **2026-12-17 #293 정정 3건(판정 변경 없음, 서술 정정)**: ① 종합 점수 분기는 `55` 미만이 FAIL이며 `VERDICT_SCORE_FAIL=40`은 미사용 상수다(§2 V3-D01). ② `owner_earnings = OCF−CapEx`는 **FCF 대리지표**이지 1986 OE 정의가 아니며 "보수적 하한" 단정을 철회했다(§3 F-02). ③ DCF는 bear/base/bull 범위를 **이미 산출**하므로 문제는 범위 부재가 아니라 **판정이 base만 쓰고 가정 민감도를 확인하지 않는 것**이다(§3 F-07). 상세는 [reviews/stage1_book_check_and_corrections.md](reviews/stage1_book_check_and_corrections.md) §3.

---

## 10. 재현 방법

```bash
# 1) 공식 서한 내려받기 (예: 2007)
curl -sS -A "Mozilla/5.0 (research)" -o 2007ltr.pdf https://www.berkshirehathaway.com/letters/2007ltr.pdf
sha256sum 2007ltr.pdf   # 8288aa8a17b677ca1215c31ef0afb887d3f95dbb0e2241f77b54b51f0c3f7cfa

# 2) PDF 텍스트 추출 후 문장 확인
python -c "import pymupdf;print('\n'.join(p.get_text() for p in pymupdf.open('2007ltr.pdf')))" | grep -n "enduring"

# 3) 코드 위치 확인 (기준 SHA 8da0fc6)
git -C <repo> rev-parse HEAD
sed -n '521,660p' src/screener_v3/math_engine.py   # hard_gate
sed -n '660,860p' src/screener_v3/math_engine.py   # moat_score
sed -n '1006,1090p' src/screener_v3/math_engine.py # verdict
```

원문 파일과 SHA-256은 이 저장소에 넣지 않았다(재배포·저작권·공개 저장소 규칙). 필요하면 위 명령으로 다시 받아 해시를 대조한다.

---

## 11. 정정 기록 (2026-12-17, 셋톡 #293)

정정은 기존 커밋을 덮어쓰지 않고 **새 커밋으로만** 쌓는다. 아래 3건이 이번 정정 커밋의 내용이며, 항목 판정(일치·부분일치·불일치·미확인)과 행 수(48행)는 **바꾸지 않았다**(서술만 정정).

| # | 정정 대상 | 종전 표기 | 정정 후 | 코드·원문 근거 |
|---|---|---|---|---|
| 1 | §2 V3-D01, §6.3 종합 점수 | `PASS 75 / WATCH 55 / FAIL 40` | `PASS 75 / WATCH 55 / **FAIL 55 미만**`. `VERDICT_SCORE_FAIL=40`은 **정의만·참조 0건** | 분기 `math_engine.py:1037-1062`(분기 5 = `else` → FAIL) · 사유 문구 `config.py:625-626`(`total_score < 55`) · 노출 `math_engine.py:1122-1129`(`pass_score`·`watch_score`만) · `grep -rn "VERDICT_SCORE_FAIL" .` → 정의 1건 |
| 2 | §2 BUF-16, §3 F-02 | "v3는 1986년 정의의 **보수적 하한**만 쓰면서…" | **FCF 대리지표(`OCF − CapEx`)** 로 규정. 1986 OE 정의((a)+(b)−(c), (c)에 유지용 추가 운전자본 포함)와 구분. "보수적 하한" 단정 **철회** | 1986 서한 운전자본 단서 문장 재확인 · `math_engine.py:460-462` · v2가 같은 값을 "현행 FCF"로 표기(`src/screen/v2_metrics.py:156-157`, `:250`), 순서 역전 별도 표시(`:263`) · SBC 차이는 `DCF_DISCLAIMER`(`config.py:634-638`)가 이미 명시 |
| 3 | §2 BUF-17, §3 F-07 | "OE 구간 없음 / 범위 없음"으로 읽히는 서술 | **범위는 이미 있음**(`bear`·`base`·`bull` → 주당 `low`/`base`/`high`, 안전마진 `base`/`conservative`). 문제는 **판정·가치점수가 `base`만 쓰고(`:1010`, `:1044`) 시나리오 간 판정 뒤집힘(가정 민감도)을 확인·표기하지 않는 것**(`assumption_sensitive` v3 0건) | 범위 `math_engine.py:917-937`, `:986-987` · 판정 `:1010`, `:1044` · v2 민감도 규칙 `src/screen/v2_metrics.py:223`, `:266-268` |

- 상세·재현 명령·실측 예는 [reviews/stage1_book_check_and_corrections.md](reviews/stage1_book_check_and_corrections.md) §3에 있다.
- BOOK-01~07 책 대조용 단일 표도 같은 문서 §2.2로 옮겼다(§4 참조).
