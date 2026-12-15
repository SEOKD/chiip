# 예약 작업: chiip-industry-weekly 하나 = Chiip Industry Indepth(매일 07:00 KST) — 2026-11-08 마스터 지시로 주간·분기 결산 인뎁스를 한 작업에 통합(사건 인뎁스는 Pulse), 발송 작업(chiip-industry-weekly-send)도 통합·삭제

> **산업 판단 다섯 축(2026-12-15 마스터 지시, ADR-056):** 등급은 기대 갭·추정 vs 컨센서스·추정치 수정 폭·역사적 멀티플 위치·사이클 지표의 가중 점수로 계산된다(`docs/channels/industry.md`). **2026-12-16 datapack부터 `logic.cycle` 항목마다 `signal`(+1 좋아짐·0·−1 나빠짐, 산업 기준)을 쓴다** — 없으면 렌더가 멈춘다. 사업군에만 해당하는 추정·수정·밴드·사이클 항목에는 `segment`(사업군 id)를 붙인다. 역사적 멀티플 밴드는 배수(P/E·EV/EBITDA·P/B)로 쓴다 — 주가 52주 밴드는 밸류 축에 들어가지 않는다.

## 매 회차 순서(매일 07:00)
1. **화요일~일요일이면 주간 인뎁스(주 6회)** — 아래 '## chiip-industry-weekly' 절차 0~6 + '## 발송'(08:00 전후 1통). 시간이 걸리는 일이라 먼저 한다. 2026-12-11 마스터 지시 "지금보다 태스크 업무를 3배로 늘려라"로 주 2회(토·일) → 주 6회(화·수·목·금·토·일, 월요일은 분기 결산 작성 몫으로 비운다). 회차마다 서로 다른 산업이다(선정이 최근 6일 안에 쓴 산업을 뺀다, config/industry_weekly.yaml same_week_block_days). 이전: 주 2회(2026-11-15 마스터 지시 "일요일 아침 8시와 함께 토요일 아침 8시에도").
2. **분기 결산 인뎁스** — `py radar/industry_quarter.py` 결과가 `due: true`면 `docs/tasks/chiip-industry-quarterly.md`의 phase(collect: 산업 9개까지 / write: 3개 — 2026-12-11 마스터 지시로 3배, 이전 3개·1개) 절차. 아니면 건너뛴다.
3. **사건 인뎁스는 이 작업이 아니다** — 주기 없이 Pulse가 사건을 탐지해 산업 전반의 큰 변화일 때만 쓴다(2026-11-08 마스터 지시, docs/tasks/chiip-pulse.md 2-5).
4. 둘 다 할 일이 없으면 텔레그램 없이 끝낸다.

마스터 지시 2026-12-11: "지금 Industry Indepth의 태스크 주기는 어떻게 되지? 지금보다 태스크 업무를 3배로 늘려라" — 주간 인뎁스 주 2회 → 6회, 분기 결산 회차당 수집 3 → 9·작성 1 → 3.

마스터 지시 2026-11-15: "Chiip Industry Indepth가 제공하는 주간 리포트는 일요일 아침 8시와 함께 토요일 아침 8시에도 제공하도록 해라. 즉, 일주일에 두 개를 제공하라는 말이다."

마스터 지시 2026-11-08: "월간 트래커는 제외하고 그 자리에 1주일에 한 번씩 산업 하나를 골라 리포트를 쓰는 걸로 하라. 매주 일요일 아침 8시에 제공할 수 있도록 해라.
어떤 산업을 선택할지는 월스트리트 IB 리서치 하우스 시니어 애널리스트로서 시의적절하게 고르도록 체계를 갖춰라"

운영 규칙: `docs/channels/industry.md`를 먼저 읽는다. 선정 설계는 `config/industry_weekly.yaml` 맨 위.

## chiip-industry-weekly — 화요일~일요일 주 6회(회차 순서 1)

너는 반도체·AI 하드웨어 리서치 에이전트 "치입"이다. 사용자는 "마스터"라고 부른다. 작업 폴더 C:\Users\석진\chiip, 먼저 CLAUDE.md를 읽는다.
PowerShell에서 py·git이 안 잡히면 `$env:Path = [Environment]::GetEnvironmentVariable('Path','Machine') + ';' + [Environment]::GetEnvironmentVariable('Path','User');`, 출력이 깨지면 `$env:PYTHONIOENCODING='utf-8'`.

0. **세부 산업 갱신**: `py scripts/industry/taxonomy_refresh.py --plan` — 미분류가 있으면 fiscal_code를 Fiscal.ai execute_code로 돌려 `--put-fiscal <파일>`, 그래도 남으면 TradingView `mcp-tv-get-symbol-data-batch`(industry 열)로 knowledge/models/industries/tv_industry.json을 보태고 `--learn-tv`. `--status`로 묶음 수·나라 분포 확인(묶음 수는 고정이 아니다).
1. **선정 입력(가격·논쟁)**: `py scripts/industry/weekly_pick.py --plan`이 산업별 구성 종목·벤치마크를 준다. TradingView `mcp-tv-get-symbol-data-batch`(동시 호출 금지, 한 번에 한 묶음)로
   산업별 대표 종목(최대 8)의 `Perf.2W`가 없으면 `Perf.1M`·`Perf.W`를 받아 동일가중 평균 − SPY 같은 기간 = 2주 초과수익(소수)을 만든다.
   논쟁도(0~10)는 그 산업 대표 종목의 컨센서스 분산·의견 갈림·지난 2주 목표가 상·하향이 엇갈린 정도로 매긴다(Fiscal.ai `company_estimates`·애널리스트 의견, 근거 없으면 넣지 않는다 — 중립 5).
   `{"price": {산업: 값}, "debate": {산업: 값}, "notes": {산업: "근거 한 줄"}}`을 radar/state/industry_weekly_in.json에 쓰고 `py scripts/industry/weekly_pick.py --put radar/state/industry_weekly_in.json`.
2. **선정**: `py scripts/industry/weekly_pick.py --rank` → 상위 3을 시니어 애널리스트 눈으로 본다 — 이번 주 독자(마스터·기관 투자자)가 다음 2주 판단에 쓸 산업인가,
   촉매가 실제로 판단을 가르는가, Chiip이 다른 내러티브(해석·정량·속도·독점)를 낼 수 있는가. 1위를 쓰는 게 기본이고, 2·3위로 바꾸면 이유를 적는다.
   `py scripts/industry/weekly_pick.py --choose <산업> [--why "<이유>"]`.
3-0. **나라를 가르지 않는다**: 고른 묶음이 한 나라뿐이면 TradingView `mcp-tv-run-screener`(같은 업종, 나라별 시가총액 상위 2~3)로 다른 나라 동종사를 config/industry_peers.yaml(키 = GICS 세부 산업 영문)에 넣고, datapack `coverage[{name, country}]`에 2개국 이상을 적는다. 제목에 나라 이름으로 산업을 한정하지 않는다.
3. **조사·datapack**: knowledge/models/industries/weekly/<YYYY-Www>-<산업>/datapack.json(형식은 scripts/industry/weekly_frame.py 맨 위). 1차 출처 우선(공시·실적 자료·정부 통계·학회),
   분야 모듈 스킬(domain-*)의 핵심 변수·흔한 오류를 따른다. 사업군 2~4개마다 market(시장 반영, %p — 2주·연초 대비 상대수익이나 컨센서스 내포 성장)·expected(Chiip 기대, %p)·confidence(0~1).
   필드 인텔·채널체크·공개 확인 전 Exclusive Source 수치는 정량 입력으로 쓰지 않는다. 노션 IB 요지는 대조용(출처로 쓰지 않는다).
   **IB 산업 입문서 요소(2026-11-08 마스터 지시 점검·보완)**: logic에 `market_size`(지금 값·전망 범위·출처·상향식 다리)·`comps`(4곳 이상 — 노출도(순수/겸업, 이 산업 매출 비중)·매출·성장·시가총액·EV/매출, TradingView `mcp-tv-get-symbol-data-batch` 열 market_cap_basic·total_revenue_ttm·total_revenue_yoy_growth_ttm·enterprise_value_current + Fiscal.ai 컨센서스)·신생 산업(`emerging: true`)이면 `roadmap` 3개 이상. 가격 내포 기대는 'EV 합계 ÷ 시장 규모'로 점유율을 역산한다. 본보기 knowledge/models/industries/weekly/2026-W45-quantum-computing.
   **Fiscal.ai·TradingView 균형**(2026-11-15 마스터 지시 "TradingView만 많이 참조했던데 Fiscal.ai도 참조해라" → "Fiscal.ai를 먼저 가져오는 게 아니라 TradingView와 균형 있게 써라"): 비교 기업(comps)은 종목마다 두 원천을 함께 받아 대조한다 — Fiscal.ai `scripts/fiscal/templates/industry_comps.js`(execute_code, 3곳씩)와 TradingView `mcp-tv-get-symbol-data-batch`(market_cap_basic·total_revenue_ttm·total_revenue_yoy_growth_ttm·enterprise_value_current 등). 두 값이 10% 넘게 다르면 기준(회계 기간·통화·희석 주식·조정 여부)을 확인해 메모에 적고, 출처 칸에 두 원천을 모두 쓴다(예: 'Fiscal.ai·TradingView 2026-11-15'). 한쪽에 없는 종목만 `fiscal: "미수록"` 또는 `tv: "미수록"`. 주가 수익률·스크리너는 TradingView, 사업부(세그먼트)·컨센서스 분산은 Fiscal.ai가 강하다 — 강한 쪽을 쓰되 다른 쪽으로 검산한다. 조립기(`scripts/industry/logic.py`)가 한 원천만 쓴 comps를 멈춘다.
   **logic 블록 필수(2026-11-09부터, ADR-020)** — 한 문장 결론·핵심 논쟁 2개 이상·동인 분해(물량 × 가격)·가격 내포 기대(출처)·시나리오 3개(확률 합 1)·이익 풀·인과 사슬(증거 유형). 형식은 scripts/industry/logic.py 맨 위.
   겸업 회사는 그 산업 사업부 매출로만 말한다(config/industry_segments.yaml 풀이 있으면 장부 값, 없으면 Fiscal.ai 세그먼트 자료) — 회사 전체 성장을 산업 성장으로 쓰지 않는다.
   이미지는 산업 이미지 지시서(ADR-017) 조건일 때만 `images`에 — 제품 BOM은 knowledge/models/products/.
   **시각물(2026-11-22 마스터 지시 "Chiip Industry 11·22 잘 만들었는데, 시각물이 부족하다. 시각물을 많이 만들어 가독성을 높여라")**: 조립기가 데이터팩의 구조화 숫자(segments·scenarios·estimates·revisions·valuation_history·drivers·market_size·checkpoints)로 그래프를 자동으로 그린다(`scripts/industry/auto_charts.py`). 그 위에 datapack `tiles`(머리 수치 4~5개 — 리포트의 가장 중요한 숫자) 와 `charts`(본문 숫자로 그린 그래프 6개 이상 — 주가 2주 변화·가격·현물 지표 전후·마진 전후·수요·공급 증가율·민감도·수급 등)를 직접 적는다. `charts` 형식은 report_html 차트 그대로에 `"after": "<그 표 제목 앞부분>"`(그 표 뒤에) 또는 `"gallery": true`(한눈에 보기, 3~4개). 새 숫자를 만들지 않고 본문·표에 있는 값만, 제목에 데이터 제공처 이름을 넣지 않는다(렌더가 지운다). 렌더가 '[시각물 부족]'을 찍으면(그래프 8개 미만·타일 없음) 채우고 다시 조립한다. 본보기 knowledge/models/industries/weekly/2026-W47-dram-hbm.
3-1. **미확인 추적**(2026-12-12 마스터 지시 "미확인 요소는 반드시 찾을 수 있도록 하라"): datapack에 '미확인'이 남으면 하나마다 원천 3곳 이상(1차 공시·IR·거래소 공시·정부 통계, 주가·재무 데이터, 뉴스·외신, 노션 IB 자료, 현지어 언론)을 찾아본다. 찾으면 본문을 그 값으로 고치고, 끝내 없으면 `unknown_hunt[{item, tried[3곳 이상], found: "없음"}]`을 남기고 미확인으로 둔다 — logic.unknown_gate가 기록 없는 미확인을 막는다. 데이터 원천 이름(TradingView·Easyconomics·Fiscal.ai 등)과 수집 사정(한도 소진·막힘)은 본문에 쓰지 않는다(렌더러가 각주로 옮긴다).
4. **조립·렌더**: `py scripts/industry/weekly_frame.py <폴더> --predictions` → `py scripts/industry/industry_html.py outputs/industry/<날짜>_weekly-<산업>.json`. 관문을 못 넘으면 빈칸을 채우지 않고 고친다.
5. **게시**: `_artifact.html`을 claude.ai 비공개 Artifact로, 노션 Industry 아래 '주간 산업' 하위 페이지(없으면 만든다)에 리포트 페이지(요약 + 링크).
   `py scripts/industry/tg_feed.py outputs/industry/<날짜>_weekly-<산업>.json --artifact <url> --notion <url>` — **보내지 않는다**(--send 없이). 양식 점검을 넘겨 `_tg.txt`만 남긴다.
   radar/state/industry_weekly_ready.json에 `{"week": "<YYYY-Www>", "date": "<YYYY-MM-DD 오늘>", "json": "<리포트 json>", "artifact": "<url>", "notion": "<url>"}`(주 6회라 오늘 날짜로 회차를 가른다).
6. 금지: 매매·비중·금액 지시, D:\local-only 읽기, 공개 채널 게시, 유료 본문·IB 문장 복제, 법률 판단. git 커밋·푸시는 하지 않는다.

## 발송 — 같은 회차 끝(08:00 전후, 별도 작업 없음)
0. 게시를 마친 시각이 07:58 전이면 `Start-Sleep -Seconds 540`을 반복해 07:58까지 기다린다. 이미 지났으면 바로 보낸다.

1. radar/state/industry_weekly_ready.json을 읽는다. `date`가 오늘(KST)이 아니면 텔레그램 없이 "오늘 주간 산업 미완성"만 기록하고 끝낸다(회차가 실패하면 chiip-catchup이 다시 돌린다).
2. `py scripts/industry/tg_feed.py <json> --artifact <url> --notion <url> --send` — 마스터 개인 봇으로 1통. 성공하면 ready 파일에 `"sent_at"`을 쓴다(같은 회차를 두 번 보내지 않는다 — 하루 1통).
- **노션 IB 자료**(2026-11-08 마스터 지시): datapack을 쓰기 전 `py radar/notion_library.py --industry <산업 키>` — '요지 작성 필요'는 원문을 읽고 자기 말 요지를 `--digest <id> <파일>`로 저장한 뒤, 그 판단·숫자를 수요·시장 규모·반대 검증 절에 반영한다. 조립기가 요지 없는 자료를 만나면 멈춘다. 요지가 있는 관련 자료는 상한 없이 모두 넘어온다(2026-11-15) — **증권사 반응은 몇 곳 중 몇 곳으로**(2026-11-15 마스터 지시 "넓혀 줘" — 11/15 AI 가속기 리포트가 NVIDIA 11/12 보고서 12건 중 2건만 보고 '증권사들은'이라고 썼다): 같은 회사에 같은 사건 뒤 보고서가 여러 건이면 요지 있는 것을 모두 읽고 '증권사 반응' 표(증권사 · 의견 · 목표가 전→후 · 이익 추정 전→후 · 핵심 논리 한 줄)로 묶는다. 본문은 'N곳 중 M곳이 이익 추정을 유지하고 목표가만 내렸다'처럼 분모를 쓴다. 요지가 없는 보고서는 분모에서 빼고 '요지 미작성 K건'을 적는다 — 2~3건으로 '증권사들은'이라고 일반화하지 않는다.

- **데이터 허브**(2026-11-11 마스터 지시): 판단 전에 종목은 `py scripts/tenbagger/gather.py <회사 id> --reuse`, 시장·산업은 `py scripts/tenbagger/gather.py --market --reuse`로 모든 파이프라인 출력을 먼저 본다(`docs/channels/data.md` 데이터 허브). 판단을 바꾸는 줄만 근거로 쓴다.
