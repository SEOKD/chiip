# Chiip Industry Report — 운영 규칙

> 마스터 지시 2026-11-08 "Chiip Industry Report 기능도 만들자. BofA, Goldman Sachs, J.P Morgan, Morgan Stanley, Bernstein, UBS, Nomura, Mizuho, HSBC, Citi, TD Cowen, Wedbush, SemiAnalysis 등 리서치 하우스들의 산업 리포트 양식을 답습해 Chiip 자체적으로 분석 시스템을 갖춰라" → 초안·디벨롭 안 승인 단계.

## 마스터 결정(2026-11-08)
- **노션 위치:** 노션 최상위 `Industry` 페이지(https://app.notion.com/p/412b5d1e099880278f28ca96aaadf834) 아래에 산업별 하위 페이지를 만들고 리포트를 올린다. 이 페이지 아래만 쓴다.
- **산업 판단 등급:** 텐배거처럼 예외를 두고 제시한다. 등급은 규칙이 계산하고(2026-12-15부터 다섯 축 — 아래), 모델 토론은 한 단계까지만 조정한다.
- **다섯 축(2026-12-15 마스터 지시 "리포트를 작성할 때 쓰는 밸류에이션 모델링과 투자 아이디어 디벨롭 알고리즘을 … IB 리서치 하우스의 접근 방식과 사고 논리, 의사결정 체제를 참조해 … 더 세분화해라", ADR-056):** 사업군마다 기대 갭 0.35 · 추정 vs 컨센서스(logic.estimates) 0.15 · 추정치 수정 폭(logic.revisions) 0.20 · 역사적 멀티플 위치(logic.valuation_history — 주가 52주 밴드 줄은 밸류가 아니라 뺀다) 0.15 · 사이클 지표(logic.cycle의 signal) 0.15를 −1~+1 신호로 가중해 종합 ±0.30이면 Attractive·Cautious(`scripts/industry/event_frame.py rate_multi`). 갭만 있으면 옛 규칙(±5%p)과 같은 등급. 확신도는 모델 값과 재료 축 비율·근거 사슬 평균 강도를 반씩 섞는다(재료 축이 없으면 모델 값 그대로). **2026-12-16 datapack부터 cycle 항목마다 `signal`(+1 좋아짐·0·−1 나빠짐, 산업 기준)이 필수**(`logic.gate`) — 글 '읽기'를 기계가 추측하지 않는다. estimates·revisions·valuation_history·cycle 항목에 `segment`(사업군 id)를 붙이면 그 사업군 판단에만 쓰인다. 리포트에 '산업 판단 다섯 축' 표와 근거 문단이 실린다. 상수 `config/ib_framework.yaml industry_view`. 매매·비중·금액 지시는 쓰지 않는다. 등급은 산업 판단이고 개별 종목 투자 권유가 아니다(종목은 Analysis 리포트가 맡는다).
- **주기 — 세 축:** ① 주간 산업(매주 토·일 08:00 KST 산업 하나씩, 주 2회 — 2026-11-15 마스터 지시 "일요일 아침 8시와 함께 토요일 아침 8시에도", 토·일은 다른 산업. 처음은 2026-11-08 마스터 지시로 월간 트래커를 대체한 일요일 1회. 선정은 시니어 애널리스트식 시의성 점수 `config/industry_weekly.yaml`·`scripts/industry/weekly_pick.py`, 조립 `weekly_frame.py`, 절차 `docs/tasks/chiip-industry-weekly.md`, 예약 chiip-industry-weekly 하나 — 토·일 07:00 작성·게시 후 08:00 전후 발송, 2026-11-08 발송 작업 통합) ② 분기 결산(실적 시즌 뒤, 산업마다 따로 — 산업별 구성 매출 80% 발표 또는 분기 말 + 55일, Industry Indepth 작업이 매일 07:00 회차를 연다(2026-11-08, 그전엔 Pulse). 아시아 가이던스·재고 빈칸은 국내 증권사 공개 요약(언론 보도 제목, C등급)으로 보완. `radar/industry_quarter.py`·`scripts/industry/quarter_frame.py`, 절차 `docs/tasks/chiip-industry-quarterly.md`, ADR-018. 첫 시험판 2026년 3분기 NAND·스토리지 2026-11-08) ③ 사건 때 심층(주기 없음 — 2026-11-08 마스터 지시로 Pulse가 `scripts/industry/event_gate.py`로 사건을 탐지하고 산업 전반의 큰 변화로 판정될 때만 하루 1편, 절차 docs/tasks/chiip-pulse.md 2-5). 산업 입문서(Primer)는 산업마다 한 번 만들고 분기마다 고친다.

## 고정 원칙(설계안)
- 리서치 하우스의 형식·방법만 가져온다. 리포트 내용·도표·브랜드 상품명은 쓰지 않는다. IB 원문은 local-only에 두고 시장 기대의 증거로만 쓴다.
- 표지에 부가가치 원천(독점·해석·속도·정량)을 표시한다. 표시할 수 없으면 내지 않는다.
- 모든 숫자에는 claim id나 원자료가 있다. 데이터층(캐파·공급 관계·지표)이 비어 있으면 빈칸을 채우지 않고 '핵심 근거 부족'으로 끝낸다.
- 시범 산업부터 A~F 단계를 통과한 뒤 다음 산업으로 넓힌다.

## 사건 때 심층 — 논리 구조(2026-11-08 마스터 지시)
마스터의 논리를 고정 틀로 구현했다: ① 사건과 명목 해석(시장 반응 측정) ② 돈의 흐름(로비·PAC·슈퍼 PAC, 양당 확인 필수) ③ 지연 유인 vs 실행 압력 ④ 실행 경로와 시계(선거·취임 직후 창) ⑤ 산업 영향 ⑥ 시장 반영 vs Chiip(갭 → 산업 판단 등급) ⑦ 반대 검증 ⑧ 반증 조건·체크포인트(예측 장부).
절차는 스킬 `industry-event`, 설정 `config/industry_event.yaml`, 엔진 `scripts/industry/event_frame.py`, 렌더 `scripts/industry/industry_html.py`, 데이터 `knowledge/models/industries/events/<id>/`. 정당별 기업 PAC 기부는 `radar/usgov/fec_money.py`(FEC 공개 API, `.env` FEC_API_KEY 또는 DATA_GOV_API_KEY — 없으면 시간당 약 30회 DEMO_KEY).
첫 리포트: 2026-11-08 「블루 스윕은 데이터센터를 멈추지 않는다 — 값을 매긴다」(2026 중간선거 뒤 규제산업).
- **텔레그램 피드 양식**(2026-11-08 마스터 지시 "산업 리포트를 텔레그램 피드로 제공할 때 글이 가독성 있게 정리되도록"): `scripts/industry/tg_feed.py`가 리포트 JSON에서 조립한다 — 머리(종류·날짜) → 제목 → 산업 판단(등급별 묶음·🟢⚪🔴) → 핵심 Q&A 한 줄씩(괄호 풀이 빼고 절 경계에서 끊음) → 숫자 4개(기준 병기) → 다음 확인(날짜·무엇·Chiip 확률) → 링크 → 안내문. 문단 사이 빈 줄, 한 줄 120자 안. 손으로 쓰지 않는다.

## 세그먼트 귀속·IB 사고 논리(2026-11-08 마스터 지시, ADR-020)
- "스토리지(낸드) 사업이 전체 매출의 믹스로 잡히는 삼성전자, SK하이닉스, 마이크론은 세그먼트별 실적을 분류해서 봐야지. 이 구조를 앞으로 산업 리포트 쓸 때도 반영하라" → 모든 산업 리포트는 겸업 회사를 그 산업 사업부 매출로만 센다. 풀·회원·근거 등급(A 공시·B IR·C 제3자·E 브리지 추정·U 미공시) `config/industry_segments.yaml`, 장부 `radar/industry_segments.py`. 회사 전체 지표는 '회사 전체' 표로 따로. A·B 근거 60% 미만 풀은 등급 보류.
- "산업 리포트 양식이 사고 논리가 부실하다. IB 리포트 양식과 … 논리 구조를 참조해 고도화하라" → 주간·분기·사건 공통 논리 층 `scripts/industry/logic.py`·`config/industry_logic.yaml`: 결론 먼저 + 인과 사슬(증거 유형·가장 약한 고리) · 핵심 논쟁(시장 ↔ Chiip ↔ 판가름 신호) · 가격 내포 기대 · 동인 분해(물량 × 가격, 잔차 검산) · 사이클 지표판 · 이익 풀 · 시나리오 확률 가중. 관문이 빠진 고리를 이름으로 막는다(2026-11-09 이후 리포트).

## 세부 산업 갱신·나라 구분 없음·TradingView 섹션(2026-11-08 마스터 지시)
- "32개 기준으로 고정하지 말고 세부 산업이 지속 업데이트해라" → 산업 묶음은 매 회차 `weekly_pick.groups()`가 다시 센다(분류표 `config/industry_taxonomy.yaml`). 새 종목은 `scripts/industry/taxonomy_refresh.py --plan` → Fiscal.ai GICS(`--put-fiscal`) → 빈 곳은 TradingView 업종(`--learn-tv`).
- "분류가 애매한 것들은 시장이 일반적으로 많이 분류하는 곳에" → 원천 우선순위 GICS(Fiscal) > TradingView > Chiip 배정. TV 업종 → GICS 변환표는 이미 분류된 종목의 최다 득표로 배운다(1·2위 차이 2표 미만이면 변환 안 함). 엇갈린 값은 `knowledge/models/industries/taxonomy_conflicts.csv`.
- "산업 리포트에서 다루는 섹터는 한 국가를 특정하지 말아라" → 묶음은 나라를 가르지 않는다. 주간·분기 리포트는 `coverage`에 2개국 이상(논리 관문), 제목·산업명에 나라 한정 금지. 유니버스가 한 나라뿐인 묶음은 TradingView 스크리너로 다른 나라 동종사를 `config/industry_peers.yaml`에 채운다.
- "트레이딩뷰와도 연동해 세부 섹터가 정해지면 이를 와치리스트 섹션에 넣고 추가하거나 업데이트하라" → `py radar/tv_sections.py --taxonomy <list-watchlists 출력>`이 폴더(나라)별로 유니버스 종목을 세부 산업 섹션으로 옮기고 빠진 종목을 더한 순서를 낸다(지우지 않음). 적용은 add-to-watchlist로 와치리스트마다 한 번에(동시 호출 금지).
- **노션 IB 자료 참조 의무**(2026-11-08 마스터 지시 "산업 리포트 쓸 때 Notion에 있는 IB 리포트를 참조하라 — Quantum 리포트엔 Quantum computing FAQ BOA.pdf"): 쓰기 전 `py radar/notion_library.py --industry <산업 키>`로 참조할 자료를 본다. 세 경로 — ① `config/notion_library.yaml` industry_refs(산업 키 정규식 → 파일 이름, 신흥 산업 연결) ② 그 세부 산업을 다루는 업종·테마 리포트 ③ 구성 종목이 주 대상인 IB 리포트. ④ 본문에서 구성 종목을 5번 이상 다루는 자료(2026-11-15). ①은 전부, ②~④는 45일 안에서 요지가 이미 있는 자료는 상한 없이 전부 참조하고, 요지가 없는 자료는 최신 6건만 새로 요지를 쓴다(2026-11-15 마스터 지시 "넓혀 줘" — 전엔 요지가 있어도 6건에서 잘렸다). 요지가 없으면 주간·분기 조립기(사건 심층은 datapack `industry_key`가 있을 때)가 멈추고, 있으면 출처에 '마스터 노션 IB 자료' 인용을 자동으로 붙인다. 본문에는 요지의 판단·숫자를 자기 말로 넣는다(원문 복제 금지, 외부 공유 금지). **증권사 반응은 몇 곳 중 몇 곳으로**(2026-11-15 마스터 지시 "넓혀 줘" — 11/15 AI 가속기 리포트가 NVIDIA 11/12 보고서 12건 중 2건만 보고 '증권사들은'이라고 썼다): 같은 회사에 같은 사건 뒤 보고서가 여러 건이면 요지 있는 것을 모두 읽고 '증권사 반응' 표(증권사 · 의견 · 목표가 전→후 · 이익 추정 전→후 · 핵심 논리 한 줄)로 묶는다. 본문은 'N곳 중 M곳이 이익 추정을 유지하고 목표가만 내렸다'처럼 분모를 쓴다. 요지가 없는 보고서는 분모에서 빼고 '요지 미작성 K건'을 적는다 — 2~3건으로 '증권사들은'이라고 일반화하지 않는다.
- **Fiscal.ai·TradingView 균형**(2026-11-15 마스터 지시 "TradingView만 많이 참조했던데 Fiscal.ai도 참조해라" → "Fiscal.ai를 먼저 가져오는 게 아니라 TradingView와 균형 있게 써라"): 비교 기업(comps)은 종목마다 두 원천을 함께 받아 대조한다 — Fiscal.ai `scripts/fiscal/templates/industry_comps.js`(execute_code, 3곳씩)와 TradingView `mcp-tv-get-symbol-data-batch`(market_cap_basic·total_revenue_ttm·total_revenue_yoy_growth_ttm·enterprise_value_current 등). 두 값이 10% 넘게 다르면 기준(회계 기간·통화·희석 주식·조정 여부)을 확인해 메모에 적고, 출처 칸에 두 원천을 모두 쓴다(예: 'Fiscal.ai·TradingView 2026-11-15'). 한쪽에 없는 종목만 `fiscal: "미수록"` 또는 `tv: "미수록"`. 주가 수익률·스크리너는 TradingView, 사업부(세그먼트)·컨센서스 분산은 Fiscal.ai가 강하다 — 강한 쪽을 쓰되 다른 쪽으로 검산한다. 조립기(`scripts/industry/logic.py`)가 한 원천만 쓴 comps를 멈춘다.

## 월가 IB 산업 노트 요소(2026-11-15 마스터 지시 "IB 리서치 하우스의 접근 방법과 사고 논리가 제대로 반영돼 있는지 점검하고 양식을 고도화하라")
점검 결과 빠져 있던 것: 우리 추정 vs 컨센서스, 추정치 수정 폭, 역사적 멀티플 밴드, 민감도, 노출 지도, 수급·포지셔닝, 첫 쪽 핵심 요지. 2026-11-16 발행분부터 datapack `logic`에 넣어야 관문을 통과한다(`config/industry_logic.yaml` `ib_required`, `scripts/industry/logic.py` `ib_gate`·`ib_sections`).
| 키 | 내용 | 위치 |
|---|---|---|
| `takeaways` | 핵심 요지 3~5문장 | 결론 아래 |
| `estimates` | {company, metric, period, chiip, street, basis, source} 3줄 이상 — 차이(%)는 자동 계산, Chiip 근거 필수 | ⑥ 첫머리 |
| `revisions` | {metric, window, up, down, source} — 순 수정 비율 자동 | ⑥ |
| `valuation_history` | {name, multiple, now, avg, low, high, years, source} — 밴드 위치(0~100%) 자동 | ⑥ |
| `sensitivity` | {driver, shock, metric, impact, basis} | ⑥ 시나리오 앞 |
| `exposure` | {name, lever, direction, why} 3곳 이상 — 매매 의견이 아니다 | ⑥ 뒤 절 |
| `positioning` | {indicator, value, read, source} — 공매도·13F·옵션 내재 변동성·투자의견 분포, 모르면 "미확인" | ⑥ 뒤 절 |
사건 심층은 takeaways·sensitivity·exposure만 필수. 추정·배수 수치는 Fiscal.ai·TradingView를 함께 대조한다(위 comps 규칙과 같다). 함께 고친 결함: 주간·분기 리포트 머리에 '사건 때 심층'이 찍히던 것(`industry_html.CYCLE`), 선정 표가 렌더 때 순위를 다시 매겨 그날 고른 산업이 빠지던 것(picks.csv 발행일 상위 3을 쓴다).

**시각물(2026-11-22 마스터 지시 "시각물이 부족하다. 시각물을 많이 만들어 가독성을 높여라")**: 주간·분기 조립기가 데이터팩 숫자로 그래프를 자동으로 그리고(`scripts/industry/auto_charts.py`), 데이터팩 `tiles`·`charts`로 본문 숫자 그래프를 더한다. 그래프 8개 미만이거나 타일이 없으면 렌더가 '[시각물 부족]'을 찍는다. 절차는 `docs/tasks/chiip-industry-weekly.md` 3단계.
- **IB 자료 출처는 리포트 제목만**(2026-11-22 마스터 지시 "Weekly 리포트에서 마스터 노션 IB 자료 요지라는 말을 빼고 리포트 제목만 넣어라"): 주간 산업 리포트는 렌더 때 `radar/notion_library.py` `title_cites_obj`가 '마스터 노션 IB 자료 요지(MS 2026-11-09)'를 그 리포트 제목으로, 출처 줄 '마스터 노션 IB 자료: … (요지만, 외부 공유 금지)'를 제목만으로 바꾼다(증권사·날짜는 이 리포트가 참조한 자료에서 먼저 찾는다). 파일 이름이 코드·번호뿐인 자료는 `config/notion_library.yaml` `titles`에 원문 제목을 적는다 — 요지를 쓸 때 함께. datapack에는 지금처럼 써도 된다.
- **제목·부제목 짧게**(2026-12-05 마스터 지시 "제목과 부제목에 너무 글이 많이 들어간다. 줄여라"): 제목 32자 이내 '주제 — 결론 한 구절', 부제목 60자 이내 한 문장·괄호 없음. 숫자 나열·합산 기준·괄호 풀이는 한 장 요약·본문으로. 논리 관문 scripts/industry/logic.py TITLE_MAX·SUBTITLE_MAX가 막는다.
- **투자 논리 지도**(2026-12-05 마스터 지시 "쭉 읽으면 피로하다. 투자 논리가 화살표와 도식으로 전개되도록" → "논리를 체계화하고 구체적으로, IB 리서치 하우스 접근 방식 참조"): 리포트 첫 화면이 지도다 — 결론(피라미드 원칙) → 근거 기둥 3개(수요·누가 가져가나·가격, 기둥마다 인과 고리 2~4개·숫자 1개·증거 등급 배지, 끝에 시장 시각 ↔ 제 시각) → 가격에 들어간 기대 → 차이 → 산업 판단 → 시나리오 확률 → 다음 확인(날짜·판가름 문턱) → 반증(점선). 서술형 Chiip View는 지도 아래 접는다. datapack logic.map 필수(2026-12-05 이후, scripts/industry/logic_map.py 관문 — 문구 길이 한도). 텔레그램 피드는 🧭 한 줄로 기둥 세 개를 화살표로 잇는다. 첫 적용: 2026-W49 PQC·QKD.
- **텔레그램 '왜' 문답 띄우기**(Proviser 6-8, 2026-12-05): 텔레그램 '왜' 절의 `▸ 질문` + `↳ 답` 한 쌍마다 사이에 빈 줄을 하나 둔다. 다섯 쌍을 한 덩어리로 붙이지 않는다(휴대폰 첫 화면에서 질문 다섯 개가 한 문단으로 보임).

- **미국 제조업 수요 지표 — Census M3**(Proviser 6-5 연결 2026-12-06): 하드웨어·전기전자 업종 판단의 수요 쪽 근거로 `knowledge/models/macro/census_m3_latest.json`(컴퓨터·전자 34S, 전자 부품 34H, 컴퓨터 34A, 통신 장비 34X의 출하·신규 수주·수주 잔고·재고, 백만 달러 계절 조정, 전월·전년 대비)을 본다. 수집 `radar/census_m3.py`(run_hourly 하루 1회). 업종 합계이지 회사 매출이 아니다(금지표: 산업 성장 → 기업 이익). 세부 합이 34S보다 작은 차이를 반도체 출하로 읽지 않는다.

## 양식 개선 기록
- 2026-12-05 · 덩어리(Industry 주간 텔레그램 3통 8.3 — 방산·사이버보안·PQC, Analysis 묶음 최저) · '왜' 문답 쌍 사이 빈 줄 · 덩어리 감점 0.5 → 0.2 예상, 묶음 9.0 → 9.2 예상(12/12 재측정, 오르지 않으면 철회)

- **산업 리포트 종목 실적 팔로우**(2026-12-06 마스터 지시 "산업 리포트로 다룬 섹터에 있는 종목은 실적이 나오면 적극적으로 다뤄라. 예를 들어 PQC 리포트를 적었으면 Thales, IBM, Arqit, BTQ, SEALSQ 등 종목은 앞으로 실적을 계속 팔로우하라"): `radar/industry_follow.py`가 Industry Report datapack의 coverage·value_chain·segments 회사명을 종목 id로 바꿔 `knowledge/models/industries/follow.json`에 쌓는다(기한 없음, run_hourly 3시간마다 datapack이 새로울 때). 이 종목들은 `gate.extra_focus()`·`watch_ids()`에 들어가 레이더 추적·공시 저장 대상이고, 실적·어닝콜 전문은 tier 1 = **Dean's Ticker 3단**(① 지표 ② 뉴팩트 ③ 해설)으로 다룬다. 이름 대응이 안 되는 상장사는 `config/industry_follow.yaml` names에, 리포트 본문에만 있는 종목은 extra에 적는다(`--unresolved`로 확인). 새 리포트를 쓰면 coverage에 상장 종목을 빠짐없이 적는다.
- **표 출처는 각주로**(2026-12-06 마스터 지시 "산업 리포트에서 표마다 출처를 기재하지 말고 최하단에 작은 글씨로 다 넣어라"): 렌더(scripts/industry/industry_html.py footnotes)가 표의 '출처' 열을 지우고 값을 맨 아래 작은 글씨 각주로 옮긴다. 표 제목에 각주 번호를 단다. '시장 견해(출처)'처럼 내용 열에 붙은 출처는 칸 끝 괄호만 각주로 뺀다. datapack은 지금처럼 source를 적는다.
- **업무량 3배**(2026-12-11 마스터 지시 "지금 Industry Indepth의 태스크 주기는 어떻게 되지? 지금보다 태스크 업무를 3배로 늘려라"): 예약 chiip-industry-weekly는 매일 07:00 그대로. 주간 인뎁스 주 2회(토·일) → 주 6회(화~일, 월요일은 분기 결산 작성 몫), 분기 결산은 회차당 수집 3 → 9개·작성 1 → 3개. 사건 인뎁스(Pulse)는 이 지시 범위 밖. 절차 docs/tasks/chiip-industry-weekly.md·chiip-industry-quarterly.md.
- **인과 사슬 표 근거 열 제외**(2026-12-12 마스터 지시 "Industry Indepth 양식의 인과 사슬 표에 근거 항목을 제외하라"): 열은 #·고리·증거 유형만. 고리의 ref는 datapack에 남기되 표에는 싣지 않는다(scripts/industry/logic.py).
- **핵심 논쟁 = 카드 대시보드**(2026-12-12 마스터 지시 "'핵심 논쟁' 항목을 하나의 표에 넣지 말고 대시보드로 나누어서 직관적으로 읽히게"): 논쟁 1건 = 카드 1장 — 질문 + 제 확률 게이지 → 시장 견해 | 제 견해(나란히, 숫자는 굵게 아래) → 왜 다른가 한 줄 → 판가름 신호 칩(날짜·지표·문턱). 시장 견해 출처는 카드에 쓰지 않고 맨 아래 각주. logic.py가 type 'debates' 블록을 만들고 industry_html.debate_cards가 그린다. 좁은 화면은 한 줄로 쌓인다.
- **Chiip Desk 양식**(2026-12-12 마스터 지시 "리포트 양식 전반을 더 세분화된 대시보드로 나눠서 가독성을 높여라. 대시보드는 색이나 표기, 디자인을 달리해 … 글로벌 IB 리포트들의 양식을 참조해 독창적인 양식"): 절마다 패널 — 번호 블록 + 역할 꼬리표·색(CALL 금·WHY NOW 하늘·DEBATE 파랑·DEMAND 초록·SUPPLY 청록·PRICING·CYCLE 주황·VALUE CHAIN 보라·VALUATION 하늘파랑·BEAR CASE 빨강·WATCH 호박) → '한 줄'(첫 강조문·첫 문장) 머리띠 → 표·그림마다 EXHIBIT 번호(리포트 전체 연번), 그림은 두 칸 격자, 서술은 노트 상자, 표 칸의 등급은 알약·증거 유형은 색 배지. 색은 리포트 테마 변수를 써서 밝은·어두운 화면 모두 읽힌다. scripts/industry/desk_layout.py, 숫자·내용은 바꾸지 않는다.
- **표 최소화·PC/모바일 분리**(2026-12-12 마스터 지시 "표를 쓰더라도 행을 길게 하지 마라. 옆으로 스크롤을 옮겨 행을 보는 것 자체가 불편하다 … 텍스트 수가 많다면 표 말고 다른 양식을 써라 · PC 양식과 모바일 양식을 따로 … 아이폰15 프로"): desk_layout.table_modes가 표마다 판정 — 칸 하나라도 40자 초과·평균 22자 초과면 어디서나 행 카드(첫 열 = 카드 제목, 나머지 = 이름표:값 줄, '#' 열은 제목 앞 번호). 짧은 숫자 표는 PC 7열·폭 합 110자까지 표, 모바일(600px 이하, 아이폰 15 프로 393pt 기준)은 3열·폭 합 34자까지만 표, 넘으면 카드. 6행 넘으면 나머지는 접는다. 가로 스크롤 표 금지(목차 한 줄 칩만 예외). 모바일은 패널 여백·글자 크기·논쟁 카드를 따로 맞춘다.
- **본문 출처명 제외·미확인 추적**(2026-12-12 마스터 지시 "TradingView, Easyconomics 같은 출처는 본문에서 빼라. 미확인 요소는 반드시 찾을 수 있도록 하라"): ① industry_html.scrub_sources가 본문(문단·강조·목록·표 칸·요약·View·논쟁 카드·논리 지도)에서 데이터 원천 이름이 든 괄호는 괄호째, 괄호 밖 문장은 문장째 각주로 옮긴다('야후파이낸스 집계'는 '공개 컨센서스 집계'로). ② logic.unknown_gate(2026-12-13 datapack부터): 미확인 하나마다 unknown_hunt 기록(원천 3곳 이상)이 없으면 관문 실패 — 찾으면 고치고, 끝내 없을 때만 미확인으로 남긴다. 절차 docs/tasks/chiip-industry-weekly.md 3-1.
