# ADR-052 데이터 채널 다변화 — 한도 MCP(Fiscal.ai·TradingView·Easyconomics) 장부·캐시·속도와 무료 채널 지도

- 날짜: 2026-12-13
- 상태: 채택
- 지시(마스터 원문): "Fiscal.ai와 TradingView, Easynomics는 호출에 제한이 있으니까 다양한 채널을 참조할 수 있도록 구상하라."
- 관련: ADR-014(Fiscal.ai 1순위·2순위 채널), `config/data_sources.yaml` outage·market_data, `config/tv_budget.yaml`, ADR-051

## 실측 — 2026-12-01~13 세션 기록
| 채널 | 한도(응답 원문·관측) | 사용 | 한도 응답 | 같은 호출 6시간 안 반복 |
|---|---|---|---|---|
| Fiscal.ai | 주 10,000건(월 00:00 UTC 초기화)·일 3,000건(00:00 UTC)·분 500건 | execute_code 1,594회(한 번에 평균 약 15건) | 110회 — 주간 한도 두 번(12/5 07:07·12/12 18:11 KST, 3.9·4.4일), 일 한도 두 번(12/2·12/3) | 7% |
| Easyconomics | 하루 약 500회(12/5 520회 뒤 막힘, 원문 미확인) | 1,981회(company_profile 628·company_ir_events 351) | — | 14% |
| TradingView | 공개 안 됨(관측 하루 수십 건, 기존 예산 25건) | 700회 | 149회 | 9%(공용 캐시 있음) |

Fiscal 기능별 몫(코드 안 호출 수 정적 추정, 비율만): Analysis 39% · Pulse 34% · Valuation Queue 13% · Portfolio 6% · Industry 3%.

## 진단
1. Fiscal·Easyconomics는 **세는 장치가 없었다.** 한도에 닿아야 알았다(TradingView만 예산 훅).
2. Fiscal 한도 응답 뒤 **1시간만 막았다.** 주간 한도 뒤 사흘 동안 같은 호출이 되풀이됐다(12/5~7, 한도 응답 110회).
3. **세션 사이 공용 캐시가 Fiscal·Easyconomics에 없었다.** Easyconomics 호출 14%가 6시간 안 같은 인자.
4. 대체 채널(시세 키 API 9곳, SEC XBRL, 회사 IR)은 있었지만 **항목별 순서가 한곳에 없었다** — 회차마다 Fiscal부터 불렀다.
5. **미국 펀더멘털·추정·의견의 무료 채널이 없었다.** 동종 6~8곳 비교·사전 업사이드·알파 재료가 전부 Fiscal `fundamentals.js`였다.

## 결정
1. **무료 키 API 펀더멘털 채널** `radar/fund_free.py` — 2026-12-13 실제 호출로 범위 확인:
   - Finnhub(분당 60회, 중소형주 포함): 의견 분포, 최근 4분기 EPS 실적·추정·서프라이즈, 지표(선행 P/E·EV/EBITDA·EV/매출·마진·성장률·시총·EV·52주), 프로필(산업·주식 수), 실적 일정(한 번 호출로 미국 전체, EPS·매출 추정). 목표가는 유료(403).
   - FMP(하루 230회, market_data와 나눠 씀): 분기 손익·연간 컨센서스(매출·EBITDA·EPS)·목표가 컨센서스·의견·TTM 지표 — **무료 키는 일부 대형주만**(NVDA·TSM 됨, ACMR·UCTT·CRDO·HPE·INOD 402). 402 종목은 이달 건너뛰고 원천 전체는 식히지 않는다.
   - `--fund-line`은 Fiscal `fundamentals.js`와 같은 꼴 → `adapter.py --fund`가 그대로 받는다. 캐시는 하루(`radar/inbox/fund_free/`, git 제외, 재배포 안 함).
2. **채널 지도** `config/channel_map.yaml` — 항목 15개(시세·일봉·펀더멘털 한 줄·재무제표·추정·서프라이즈·의견·지금 배수·과거 배수·전문·실적 일정·개요·세그먼트·스크리너·뉴스)마다 free → key → mcp 순서와 명령. 원칙: 한도 없는 원천 먼저, MCP는 남은 예산 큰 쪽, **Fiscal은 대체 없는 항목(reserve: 과거 배수·추정 변경 이력·어닝콜 전문·세그먼트)에 남긴다.** 리포트 대상 종목의 추정·서프라이즈·의견·지금 배수(`fiscal_first`)는 Fiscal이 속도선 안이면 맨 앞 — 11/01 "Fiscal.ai 1순위" 지시를 유지한다.
3. **라우터** `py scripts/fiscal/source_router.py plan <항목> [시장]`(지금 쓸 수 있는 순서·사유) · `budget`(세 MCP와 키 API 사용량).
4. **장부·캐시·속도 훅** `.claude/hooks/connector_budget.py`(PreToolUse·PostToolUse, Fiscal·Easyconomics):
   - 한도 막힘 중이면 호출 전 거부 + 대체 경로 안내(서버 오류·시간 초과 막힘은 거부하지 않는다).
   - 공용 캐시: 같은 도구·인자(Fiscal은 같은 코드)는 TTL 안에 다시 부르지 않고 `radar/state/connector_cache/` 파일을 읽게 한다. 폴링 본보기(전문 게재·실적 일정·IB 콘퍼런스)는 `nocache`.
   - 속도: Fiscal 주간 속도선(경과 비율 × 10,000)의 1.25배를 넘고 그 작업도 제 몫(Analysis 40%·Pulse 28%·Valuation Queue 12%·Portfolio 7%·기타 13%)을 넘으면 거부, 일 3,000건의 95% 근접 시 거부. Easyconomics 하루 480회. 사람 세션은 속도로 막지 않는다.
   - 장부 `radar/state/connector_usage.json`: 일·주 호출 수·추정 요청 수·작업별. 주간 한도 응답 때 그 순간 추정으로 배율(calib) 제안을 남긴다.
5. **정확한 초기화 시각** — `connector_watch.py`가 Fiscal 응답 원문을 읽어 주간 → 다음 월 00:00 UTC, 일간 → 다음 00:00 UTC, 분당 → 2분으로 막는다(전에는 1시간). 막힘 사유는 `channel_down_why.json`.

## 반증 조건·다음 확인
- 12/14~12/20 주에 Fiscal 주간 한도가 금요일 전에 다시 바닥나면: 장부의 작업별 몫으로 큰 소비처를 찾아 `share`·`deny_over`를 고치거나 그 작업의 호출을 `fund_free`로 옮긴다.
- 캐시 거부가 신선도를 해친 사례(전문 게재 늦게 감지 등)가 나오면 그 도구 TTL을 줄이거나 본보기에 `nocache`.
- 정적 추정과 실제의 차이 — 주간 한도 응답 때 `calib_suggest`가 1.3에서 크게 벗어나면 `budgets.fiscal.calib`를 고친다.
- Finnhub·FMP 무료 범위가 바뀌면(402·403 증가) `fund_free` 범위표를 다시 잰다.
