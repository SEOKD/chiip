# 데이터 원천 운영 규칙

- **데이터 채널 다변화(2026-12-13 마스터 지시 "Fiscal.ai와 TradingView, Easyconomics는 호출에 제한이 있으니까 다양한 채널을 참조할 수 있도록", ADR-052):** Fiscal.ai·Easyconomics·TradingView를 부르기 전에 `py scripts/fiscal/source_router.py plan <항목> [시장]`으로 순서를 본다(항목: price_quote·ohlcv·fundamentals_line·financial_statements·estimates·surprise·ratings_targets·multiples_now·multiples_history·transcripts·earnings_calendar·profile_peers·segments_kpi·screener·news, `config/channel_map.yaml`). 미국 동종 비교·사전 업사이드·알파 재료는 `py radar/fund_free.py <티커> [--fund-line]`(Finnhub·FMP 무료 키, Fiscal 한도를 쓰지 않는다), 미국 재무는 SEC XBRL, 실적 일정은 `fund_free.py --calendar`. Fiscal은 리포트 대상의 추정·의견·지금 배수(속도선 안일 때)와 대체 없는 항목(과거 배수·추정 변경 이력·어닝콜 전문·세그먼트)에 쓴다. 훅(`.claude/hooks/connector_budget.py`)이 같은 호출을 공용 캐시 파일로 돌려보내거나 속도·한도로 거부하면 그 안내대로 대체 채널을 쓴다 — 되풀이하지 않는다. 사용량 `source_router.py budget`.
- **데이터 추출 우선순위**(2026-11-01 마스터 지시 "Fiscal.ai를 1순위, Easyconomics와 Zacks를 2순위로. Easyconomics도 호출 제한이 있으니 같은 우선순위인 Zacks와 번갈아 쓰고, 2순위 채널끼리 서로 보완할 부분이 있으면 보완하는 구조도 만들어라", ADR-014, 아래 2026-10-30 '퇴역·호출 금지'보다 우선):
  - Fiscal.ai 칸이 비었을 때만 2순위를 부른다. 항목별 경로는 `config/data_sources.yaml`.
  - 두 채널이 모두 내는 항목(지난 분기 추정 매출·EPS, 의견 분포·목표가)은 `py scripts/fiscal/source_router.py next <항목>`이 회차마다 번갈아 고른다. Easyconomics를 부르면 `used easyconomics`, 호출 제한 응답을 받으면 `limited easyconomics`를 기록한다. 하루 상한은 `limits`(실제 한도 미확인, 보수적 값).
  - 보완: 차례인 채널에 빈칸이 남으면 다른 채널이 채운다. `scripts/fiscal/estimates.py`가 한다. Easyconomics는 실적이 Fiscal.ai 실적과 2% 안에서 맞을 때만 쓴다(응답에 깨진 칸이 있고 EPS 기준이 다를 수 있다). 두 채널 추정이 10% 넘게 벌어지면 출력에 표시한다.
  - 한쪽만 내는 항목: Zacks = EBIT·EBITDA 추정, EPS 리비전 이력, 과거 Fwd 멀티플. Easyconomics = 상향·하향 피드, 일본·대만·유럽 요약 재무, 포지셔닝·유동성·매크로.
  - Easyconomics `company_profile`은 응답의 출처 표시가 yfinance다. `company_ratios`는 응답이 매우 커서 쓰지 않는다. 라이선스는 비공개 산출물에만.
- **Chiip Analysis 2순위 세 채널**(2026-11-01 마스터 지시 "1순위 Fiscal.ai, 2순위 Easyconomics, Zacks, yfinance. 한 가지 방법만 쓰지 말고 세 가지를 모두 써라. 세 가지 모두 균형 있게", 위 번갈아 쓰기보다 우선):
  - 리포트마다 세 채널을 모두 호출하고, 지금까지 덜 쓴 채널부터 빈칸을 채운다. 누적 사용량은 `radar/state/data_sources.json` `served`, 확인은 `py scripts/fiscal/source_router.py status`.
  - **yfinance 직접 호출 금지.** finance.yahoo.com robots.txt가 ClaudeBot·anthropic-ai를 전면 금지하고 query1 API는 모든 봇을 금지하며, 라이브러리가 의존하는 `curl_cffi`는 브라우저 위장 용도로 쓰인다. Easyconomics `company_profile`의 yfinance 출처 자료만 쓴다.
  - Easyconomics `earnings_summary_dates`와 `company_profile` 추정은 값이 거의 같다(FORM 4개 분기 확인). 원출처가 같을 가능성이 커서 두 채널의 일치를 독립 확인으로 세지 않는다.
- **발표 전 추정 저장**(2026-11-01): 발표 10일 안의 종목은 매일 Fiscal.ai 추정을 `knowledge/models/estimates/snapshots.csv`에 쌓는다(값이 바뀔 때만). Chiip Portfolio의 그날 첫 일정 갱신 회차가 돌린다.

> CLAUDE.md '출력 채널'에서 옮긴 마스터 지시(2026-10-31, AAP-20261031-02). 새 지시도 여기에 적는다.

- **데이터 원천 = Fiscal.ai(MCP)**(2026-10-30 마스터 지시 "Pulse·Portfolio·Ten-bagger·Reporter·Analysis·Notion Tracker·Model Laboratory·Proviser·Weekly Review는 Easyconomics를 쓰지 말고 Fiscal.ai만 — 7가지 기능 모두", ADR-012): easyconomics MCP는 **퇴역**(호출 금지). 뉴스(종목·톱뉴스·중요도 1~5)·컨센서스(Zacks 평균·분산·5년 리비전·목표가·의견 + Fiscal 자체 추정·가이던스 출처)·재무/세그먼트/일별 배수/일봉·IR/트랜스크립트(Q&A·화자)/실적 일정·13F/내부자·펀드 레터·피어/Fiscal 포트폴리오(읽기 전용)를 `execute_code` 본보기 `scripts/fiscal/templates/*.js`로 받고 `scripts/fiscal/adapter.py`로 엔진 파일에 넣는다(데이터 계약 `knowledge/methods/data_fiscal.md`, 회사 키 `config/fiscal_keys.yaml`). **Zacks 수치를 보여 줄 때마다 'Data provided by Zacks Investment Research, Inc., www.zacksdata.com' 표기.** 일봉에 고가·저가가 없어 근사 표기, 공매도 거래량은 FINRA, 매크로는 FRED 공개 자료(Portfolio 시장 국면), 포지셔닝은 쓰지 않는다. fiscal.ai 링크는 응답의 auditUrl·terminalUrl만(손으로 만들지 않는다).
- **데이터 채널 탐색**(2026-11-01 마스터 지시 "Proviser는 작동할 때마다 데이터 파이프라인 채널을 찾도록 해라"): Chiip Proviser가 매 회차 전 분야(`config/data_channels.yaml`)에서 새 채널을 찾아 약관·robots.txt 결과, 판단, 사유를 `knowledge/models/channels/scout.csv`에 남긴다(`radar/channel_scout.py`, `docs/tasks/chiip-proviser.md` 6-5). 기록이 없으면 `run_hourly`가 그 회차를 '미완료'로 적는다. 유료·키·로그인 채널은 승인 대기로만 둔다.
- **컨센서스 채널 확장**(2026-11-01 마스터 지시): 같은 단계에서 `config/consensus_channels.yaml`을 보고 기사 인용값을 모은다(`scripts/fiscal/cited.py`).
  - 기사 인용값은 `knowledge/models/estimates/cited.csv`에 제공사·매체·주소·게재 시각·기간·기준과 함께 쌓는다. 제공사 직접 데이터가 아니고 est. 비교에 넣지 않는다. 순위와 표기 문구는 마스터 결정 대기.
  - CNBC·Reuters·MarketWatch·Barron's·Seeking Alpha는 robots.txt가, Investing.com은 저장소 기록상 약관이 막아 직접 열지 않는다. 검색 결과에 보이는 값만 쓴다.
  - TradingView `mcp-tv-get-forecasts`는 후보 채널이다. 응답에 원제공사 표시가 없다.
- **무역·PPI 세부 항목**(2026-11-02 마스터 지시 "BOM과 공급망 파악, 밸류에이션 계산할 때 미국, 대만, 유럽연합, 영국, 일본, 한국의 무역 지표의 세부항목 데이터와 생산자물가지수(PPI)의 세부항목 데이터를 가져오도록"): `radar/trade_ppi.py`가 `config/trade_ppi.yaml`의 품목을 하루 1회 공식 API에서 받아 `knowledge/models/trade_ppi/latest.json`에 쓴다(모델 없음). 작동: 미국 PPI(BLS), EU PPI·무역(Eurostat·Comext), 영국 PPI·무역(ONS 시리즈·HMRC), 일본 PPI(일본은행). 키 대기: 미국 무역(`CENSUS_API_KEY`). 미작동: 일본 무역, 한국 무역·PPI, 대만 무역·PPI — 공식 요청 형식을 확인하기 전에는 코드를 쓰지 않고 `gaps`에 남긴다. EU의 나라별 수입(대만·한국·일본 등)이 그동안 거울 지표다. PPI는 나라마다 분류가 달라 합치지 않고 전년비로 나란히 쓴다. 품목보다 넓은 업종 지수는 `proxy`로 표시한다. Eurostat의 비EU 데이터는 상업적 재사용 제한이 있어 공개 산출물에는 쓰지 않는다. Census를 켜면 비보증 문구를 표기한다.
- **무역·PPI 추가(2026-11-02):** 키 5개 저장 후 미국 무역(Census), 일본 무역(e-Stat 品別国別表, 표 번호는 해마다 이름으로 찾는다), 한국 PPI(ECOS 404Y014), 대만 PPI(data.gov.tw 148439)·무역(28573, HS 21개 류·주요국), 홍콩 무역(C&SD 410-50031, SITC 대분류)·PPI(520-62001, 분기·업종)를 붙였다. 대만 6단위 HS와 홍콩 HS 품목별 공개 자료는 찾지 못했다. 한국 무역은 공공데이터포털 키가 관세청 서비스에 등록되지 않아 대기 중이다.
- **수집 채널 자가 복구(2026-11-02 마스터 지시):** `radar/self_heal.py`, `config/pipeline_health.yaml`. 탐지 → 분류 → 재시도 → 채널 우회 → 모델 복구 → 마스터 보고 순서다. 새 수집 채널은 설정 파일에 등록한다. **우회 경로(2026-11-14 점검):** Fiscal.ai 연결 장애는 `config/data_sources.yaml` `outage.fiscal`(항목별 대체 원천), FRED 장애는 미 재무부 일일 국채 수익률 XML(`scripts/valuation/v2/regime.py` — 10·30년만, 신용 스프레드·환율은 대체 없음)로 우회한다. 우회는 공식·허용 원천만 쓴다 — 접속을 막은 사이트를 브라우저로 위장하거나 robots를 어기는 우회는 하지 않는다.
- **HS 시계열·급등 품목(2026-11-02 마스터 지시 "공개 소개 기능만 참고해 데이터 수집 체계를 갖춰라. 오로지 파이프라인만"):** `radar/trade_hs.py`가 하루 1회 공식 통계를 `radar/state/trade_hs.sqlite`(git 제외)에 쌓고 `knowledge/models/trade_ppi/surge.json`을 쓴다. 미국 HS 6단위 전 품목, EU·일본 관심 장, 대만 HS 류, 홍콩 SITC 대분류다. 영국·한국은 아직 시계열에 없다. 나쁜양파 사이트의 데이터·내부 구조는 쓰지 않고 접속하지도 않는다(robots.txt와 약관이 자동 접근을 금지한다). 그래프나 대시보드는 만들지 않는다.
- **시설 위성 영상(2026-11-03 마스터 지시):** Sentinel-2 L2A와 NAIP를 Microsoft Planetary Computer 공개 API로 받고(토큰 없음), 건물 윤곽은 OpenStreetMap Overpass에서 30일에 한 번만 받는다. 출처 표기: `Contains modified Copernicus Sentinel data <연도>`, `© OpenStreetMap contributors`. 유료 위성 API는 쓰지 않는다. Google·Esri·Mapbox 지도 영상은 자동 수집하지 않는다.
- **한국 기업 미국 활동·해외 M&A(2026-11-03 마스터 지시):** `radar/usgov/korea_watch.py`가 6시간마다 SEC 전문 검색, 연방 로비 공시, 뉴욕·오하이오 기관 회의 자료 목록, 언론 제목을 `knowledge/models/korea_watch/latest.json`에 모은다. Chiip Report는 이 파일을 읽고 1차 문서를 직접 확인한다. 항목은 단서이며 M&A 후보나 부지를 확정으로 쓰지 않는다. 마스터 개인 취재 내용은 필드 인텔 등급대로 다루고 이 파일에 넣지 않는다.

- **무역·PPI 파이프라인 점검(2026-11-04 마스터 지시)**: ① 일본 수출이 HS 저장소에 0건 — e-Stat 표 검색이 輸入만 찾았다 → 輸出 표(2026 0004049306·2025 0003425293)도 받게 고침(radar/trade_ppi.py estat_tables flow, radar/trade_hs.py), 다음 일일 회차부터 채워진다 ② 한국 무역은 여전히 비어 있다 — 공공데이터포털 관세청 서비스 활용신청이 필요(마스터 몫, docs/TODO_MASTER.md) ③ EU 변압기 말레이시아발 수입이 2025-07에서 멈춤 — 0 값은 저장하지 않는 규칙이라 수입이 끊긴 것일 가능성(수집 오류 아님, 원자료로 확인 대기) ④ 최신 달: 미국·EU·영국 무역 2026-08, 일본·대만·홍콩 2026-09, PPI 대부분 2026-09(홍콩 분기 2026-06) — 공표 주기대로 ⑤ 중국 세관은 공식 공개 API가 없어 수집하지 않는다(EU·일본 상대국 거울로 대신).
- **대만 무역·PPI 확장(2026-11-07 마스터 지시 "대만 수출입 통계 데이터, PPI 데이터 파이프라인도 함께 구현하라"):** `radar/trade_ppi.py`의 대만 칸에 재정부 통계 DB(`web02.mof.gov.tw`, data.gov.tw 28573·8380이 가리키는 같은 조회 엔진)를 붙였다. ① 세부 품목 월간 수출입(i9161·i9162, 천 달러, 세계 합계, 10년): 積體電路(집적회로)·DRAM/記憶體·自動資料處理機(서버, HS 8471 대응)·電腦之零附件·半導體設備·生產半導體等機械·印刷電路·交換器及路由器 등 ② 국가×주요 품목군(i8201·i8202): 電子零組件·資通與視聽產品·機械 등의 상대국별 수출입 ③ 업종 PPI(주계총처 148439, 101개 항목) 중 AI 밸류체인 10개를 `taiwan.ppi_watch`로. 입력 품목은 `tw_goods`·`tw_main`으로 잇고 `server` 입력을 새로 넣었다. `--status` 끝에 '대만' 절이 나온다. 약관: 재정부·국제무역서 '데이터 개방 선언'이 정부 데이터 개방 라이선스 1판(출처 표기)이고 재정부는 robots·CAPTCHA가 없다. **제약:** HS 4·6단위×국가 조회는 국제무역서 `publicinfo.trade.gov.tw`에만 있고 6개 조회 화면이 모두 CAPTCHA라 자동 수집하지 않는다 — 품목 단위는 세계 합계, 나라 단위는 품목군까지다. 재정부 품목 정의와 HS 코드의 일대일 대응(예: 生產半導體等機械 ↔ 8486)은 미확인이다. 통관 포털 `portal.sw.nat.gov.tw`는 이 PC에서 접속되지 않았다.
- **대만 공시 재무(2026-11-07 마스터 지시):** 원천·약관과 운영은 `docs/channels/earnings.md` '대만 공시 재무', 설정 `config/tw_filings.yaml`.
- **Alpha Vantage(2026-11-11 마스터 지시 "데이터 채널: Alpha Vantage와 파이프라인을 만들어라"):** 2순위 보조 채널(`config/data_sources.yaml` tier2·limits, Fiscal.ai 칸이 빌 때만). 무료 키 하루 25회라 `radar/alphavantage.py`가 24회 예산·한도 응답 정지·7일 캐시를 지킨다. ① 매일 1회 감시 미국 종목 실적 일정(EARNINGS_CALENDAR) → `knowledge/models/alphavantage/earnings_calendar.csv`, 신규·변경은 Pulse '실적 일정'(회사 IR로 대조 전 표시) ② 필요할 때 `--transcript <티커> <YYYYQn>`(Fiscal.ai에 없는 어닝콜 전사), `--get EARNINGS_ESTIMATES|EARNINGS|OVERVIEW|INSIDER_TRANSACTIONS <티커>`. 전사 원문은 `radar/state/alphavantage/` 캐시(git 제외)에만, 산출물에는 자기 말 요약. 프리미엄 함수는 쓰지 않는다. 키 `ALPHA_VANTAGE_API_KEY`.

- **데이터 허브(2026-11-11 마스터 지시 "모든 데이터 파이프라인은 Analysis, Pulse, Ten-bagger, Weekly 등 모든 기능에 연결해 최대한 많이 사용할 수 있도록 하라"):** 판단 전에 허브를 먼저 본다.
  - 종목 판단: `py scripts/tenbagger/gather.py <회사 id> --reuse` — `config/analysis_sources.yaml`의 모든 종목 원천(공시·IR·텔레그램·딘스티커·노션·무역·PPI·HS·위성·로비·EIA·GPU 렌털료·Alpha Vantage·지역 공시·장부)을 모은다. 3일 안 장부가 있으면 다시 돌리지 않는다. 출력은 `radar/state/gather/<id>/`.
  - 시장·산업 판단: `py scripts/tenbagger/gather.py --market --reuse` — 거시 국면·EIA 전력·GPU 렌털료·무역·PPI 현황·Alpha Vantage 실적 일정. 출력은 `radar/state/gather/_market/`.
  - 쓰임: 판단을 바꾸는 줄만 근거로 쓴다(없으면 쓰지 않는다). 데이터 우선순위(Fiscal.ai 1순위)와 각 원천의 금지 규칙은 그대로다.
- **피드의 Zacks 표기 줄 제외**(2026-11-11 마스터 지시 "마지막 줄 Data provided는 제외하라. 다음 피드부터 적용하라"): 텔레그램 피드에는 'Data provided by Zacks…' 줄을 쓰지 않는다. `radar/notify.py` `brand()`가 발송 직전 지운다(모든 피드 공통).
- **수집 속도 점검·보완**(2026-11-11 마스터 지시 "데이터 파이프라인을 보완할 점이 있는지 점검하라. 특히 실시간 속도로 가져올 수 있는 구조"):
  - 실시간 체인 = `radar/run_poll.py`(작업 chiip-radar 2분) — 밀린 순서·원천별 프로세스·22분 예산. 감시 종목 SEC 서류는 EDGAR 최신 목록(2분)이 즉시 깨운다.
  - 저빈도 체인 `radar/run_hourly.py`(chiip-hourly 30분)도 같은 구조로 바꿨다: 밀린 비율 큰 작업부터, 작업마다 별도 프로세스(10분 한도), 24분 예산. 전에는 30분 한도 강제 종료로 끝쪽 작업(관심도·소비재 관심도·P2 요약)이 10~11일 멈췄다.
  - 실적 보도자료(PR Newswire·Business Wire)는 8-K보다 먼저 뜨므로 실시간 체인 `src-press-fast`(5분)로 옮겨 규칙 선알림을 받는다. run_hourly 쪽은 60분 예비. 전체 미국 실적 스캐너는 60→30분.
  - 남은 빈칸: GlobeNewswire는 자동 접속 403이라 쓰지 않는다. Business Wire는 M&A 피드뿐 — 실적·기술 피드 주소는 목록 페이지가 자동 접속을 막아 마스터가 브라우저에서 복사해야 한다(docs/TODO_MASTER.md).
- **알파 감지 피드 양식**(2026-11-11 마스터 지시 "알파 감지 근거는 자세하게 풀이하되 매수 매력과 위험 예산 지표, 상방은 % 같은 딱 수치만. 내러티브도 자세히 풀이. 마지막 가정: 부분은 제외"): 회사 1줄 → '왜 감지됐나'(근거마다 무엇이 나왔고 왜 다시 계산했는지) → ①②③ 수치만 → 내러티브(요약·단계·과밀 뜻·프리미엄/디스카운트 요인·확인할 것) → '투자자문 아님'. 가정 줄 없음. `scripts/valuation/v2/alpha_watch.py` message().
- **상장사 IR 보도자료 직접 감시**(2026-11-11 마스터 지시 "Business Wire와 GlobeNewswire 접근이 거부된다면 상장 기업들의 Press 및 IR 채널을 접근하도록 하라"): `radar/pollers/ir_press.py`.
  - 찾기 = run_hourly `ir-press-find`(30분, 회차당 8곳, 30일마다 재확인). 실적 8-K 첨부 본문의 IR 주소 → 없으면 investors·ir·investor.<티커·회사명>.com 추측 → RSS 안내·IR 플랫폼 경로(Q4 /rss/pressrelease.aspx 등). 추측 호스트는 피드 글에 그 회사 이름이 나와야 채택(남의 회사 IR 오매칭 방지).
  - 읽기 = run_poll `src-ir-press`(10분) → Pulse '보도자료'. 대상은 감시·포트폴리오 미국 종목 147곳.
  - SEC 원문 서버(www.sec.gov)는 연락처 없는 User-Agent를 403으로 막는다(2026-11-11 14:06부터 EDGAR 최신 목록 실시간 트리거도 멈춤). data.sec.gov(감시 종목 15분)는 정상. 마스터가 `.env`에 `SEC_USER_AGENT`를 넣으면 둘 다 풀린다(TODO 21-4).
  - 유럽·영국(2026-11-11 마스터 지시 "추가해" — 지멘스 에너지 4분기 보도자료 미탐지 후): earnings_watch extra의 EU·UK 감시 종목(키 'EU:티커'). 회사 사이트는 RSS가 드물고 목록을 스크립트로 그려, 회사 도메인 한정 Google News RSS('site:도메인', 채용 글 제외)로 읽는다. 지멘스 에너지 4Q 보도자료가 게재 수분 뒤 잡혔다.
- **협업사 공개 채용 공고 — 삼성·SK하이닉스 파트너십 과제**(2026-11-11 마스터 지시 "대안 만들어" — 링크드인 이력 캡처 글 대신): `radar/talent/collectors/jobs_boards.py`, 대상 `config/job_boards.yaml`(AI 칩·인프라 25곳 — Greenhouse·Lever·Ashby 공개 게시 API, 토큰은 응답 확인분만). 회사 이름·공정 이름(SF2·I-Cube·Exynos, SK hynix·Solidigm)을 단어 경계로 찾고, 계열사(Samsung SDS 등)는 지우고, 보드 공고의 40% 이상에 나오는 이름은 회사 소개 상용구로 1건만. 과제 꼬리표(HBM·base die·PDK·tape-out·2nm·CXL…)가 같이 나오면 Pulse '채용 공고'로, 이름만이면 역방향 후보(scout). 6시간마다(run_hourly). 채용은 의도이지 실행이 아니다. 엔비디아·AMD·구글·메타처럼 Workday 등 자체 채용 시스템 회사는 아직 못 본다. 링크드인·개인 이력은 쓰지 않는다(제외 원천·신원 추적 금지).
- **협업 흔적 확장(2026-11-11 마스터 지시 "1, 2, 3 모두 구현해")**:
  - ① 대형사 자체 채용 — `config/job_boards.yaml` workday(엔비디아·인텔·브로드컴·마벨·케이던스·ADI·HPE·어플라이드·KLA, Workday 공개 검색 'Samsung·SK hynix·Hynix', robots 허용 확인). AMD·Arm·Synopsys·Dell·Amkor·Lam은 응답 422로 제외.
  - ② 블로그 주장 판정 표 `outputs/report/20261111_gamma_partnership_claims.md`(공개 확인·정황·확인 불가) — 미확인 주장은 ③의 claims 질의로 경보.
  - ③ 협업사 공식 자료 `radar/pollers/partner_trace.py`(run_poll 30분) — 협업사 뉴스룸·기술 블로그·학회 사이트 한정 Google News RSS에서 삼성·SK하이닉스 언급, 새 글만 Pulse '협업 흔적'.
  - 링크드인·개인 이력 원본 찾기는 하지 않는다(제외 원천·신원 추적 금지, 마스터와 합의 2026-11-11).
  - 마스터 키워드 목록(2026-11-11 "넣어" — 링크드인 검색 대신): HBM4·HBM4E·HBM5, zHBM·NVHBM·sHBM·맞춤 HBM(C-HBM), 베이스/IO·로직 다이, 삼성 SF 계열(SF1.4·SF2·SF2P·SF2X·SF2Z·SF2A·SF4X), 삼성 2·4nm, 테일러·오스틴 팹. ① 채용: Workday 검색어 + 본문 과제어(회사 이름 없이 과제어만 있어도 Pulse — keyword_only) ② partner_trace keywords 질의 7개 + OpenAlex 논문(기업 소속 저자, 이름 미저장) ③ 특허 grant_keywords. Workday 본문은 공고별 캐시(radar/state/job_boards_wd)로 회차 약 4분.
- **감마의 하드웨어정보 단신**(2026-11-11 마스터 지시 "단신에 글이 올라오면 Pulse로 즉시"): `radar/pollers/gamma_blog.py`, 블로그 공식 RSS에서 분류 '단신/단신'만, run_poll 10분 → Pulse '블로그 단신'. 2차 출처·루머(S1·S2) — 주장은 공개 근거로 판정한 뒤에만(판정 표 방식). 글 속 이력 그림의 원본 프로필은 찾지 않는다.
- **해외 반도체 기업 한국 채용**(2026-11-11 마스터 지시 "마이크론·샌디스크·KIOXIA·Rapidus·CXMT·YMTC 등이 한국 지사에서 한국 엔지니어를 뽑는 공고"): `radar/pollers/kr_foreign_hiring.py`, `config/kr_foreign_hiring.yaml`. ① 회사 공식 Workday(마이크론·인텔·엔비디아·KLA·어플라이드) 한국 근무지 공고 ② 사람인 공개 API(회사 이름 검색 — 샌디스크·키옥시아·라피더스·CXMT·YMTC·웨스턴디지털·난야·윈본드, SARAMIN_API_KEY 키 대기). run_hourly 60분 → Pulse '채용 공고'. 링크드인 채용 검색은 robots 전체 금지·제외 원천이라 쓰지 않는다. 샌디스크·키옥시아 Workday는 422·401로 막혀 사람인으로 본다.

## TickerTrends(2026-11-12 마스터 지시)
- `radar/tickertrends.py`가 하루 1회 소비·검색·소셜 관심의 90일 가속을 본다(`config/tickertrends.yaml`). 유료 API — 키(`TICKERTRENDS_API_KEY`)가 들어오면 켜진다.
- 약관이 내부 업무용 한정·제3자 공유 금지다. 수치는 마스터 개인 Pulse와 내부 판단 입력으로만 쓰고, 기사·리포트·노션·공개 산출물에 옮기지 않는다(항목 `internal_only`). 저장 파일은 git에 올리지 않는다.
- 관심 가속은 실적이 아니다 — 판단에 쓸 때는 실적 동인(매출·KPI)과의 연결을 따로 확인한다.

## Chiip Trade — 매일 아침 수출입 추이(2026-11-21 마스터 지시)
- `radar/trade_daily.py`(설정 `config/trade_daily.yaml`): 매일 07~10시 KST 품목 하나를 골라 그래프 1장과 최근 6개월 표를 개인 봇으로 보낸다. 고르는 순서는 새 달 통계 > 최근 이틀 발송 글의 관련 낱말 수 > 가장 오래 안 본 품목. 모델 없이 스크립트가 한다.
- 원천: 미국 수입·수출은 USITC DataWeb API(`radar/usitc_dataweb.py monthly`, 토큰 `USITC_DATAWEB_TOKEN` 6개월마다 재발급), 일본 대한국 수출입은 일본 무역통계(trade_hs). 한국 → 미국은 미국의 한국산 수입으로 본다(상대국 통계).
- 메모리 현물가 보고(`radar/memory_spot.py`) 끝에 한국산 DRAM·플래시 대미 통관액 한 줄을 붙인다(월간 값이라 현물가와 직접 비교하지 않는다).
- HTS 10단위 나라별 비중 시계열은 `radar/trade_share.py`(Census API).

## 시세·일봉 조회 순서(2026-12-05 마스터 지시 "거기서 먼저 시세 조회하고 안 나오면 TradingView, Fiscal.ai, Easyconomics를 써라")
- 모든 기능(Pulse·Portfolio·Analysis·Valuation Queue·Industry·Weekly·발굴)은 주가·등락·거래량·일봉을 **먼저** `py radar/market_data.py quote <심볼…>`·`history <심볼> [일수]`로 구한다 — 일봉 캐시(radar/state/bars) → Finnhub·FMP·Polygon·Tiingo·Twelve Data(미국), TWSE·TPEx OpenAPI(대만, 키 없음), 금융위 주식시세정보(한국), EODHD(해외 최후).
- 거기서 `missing`으로 나온 심볼만 TradingView(get-ohlcv·symbol-data) → Fiscal.ai(company_stock_prices) → Easyconomics(company_price_history) 순으로 채운다. TradingView get-ohlcv는 훅(tv_budget.py)이 market_data가 최근 60분 안에 못 구한 심볼만 통과시킨다.
- 선행 멀티플·컨센서스·스크리너·기술 지표처럼 키 API에 없는 값은 지금처럼 TradingView·Fiscal.ai·Easyconomics를 쓴다.
