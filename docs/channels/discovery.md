# 종목 발굴 범위 운영 규칙

> CLAUDE.md '출력 채널'에서 옮긴 마스터 지시(2026-10-31, AAP-20261031-02). 새 지시도 여기에 적는다.

- **Chiip Ten-bagger Discovery**(2026-10-29 마스터 지시, Ten-bagger 기능의 발굴 단계 — 일요일 첫 회차 전체 선별·매 회차 신호 기반 후보 추가, `docs/tasks/chiip-tenbagger.md`): 엣지 AI 밸류체인 종목(일·대만·한국·미국) 발굴 — `config/discovery.yaml` 테마·후보 → `radar/attention.py` 관심도(가속·쏠림·IB 행사 초청) → `scripts/discovery/screen.py` IB식 단계 관문·위원회 메모 → `config/coverage.yaml` 편입 시 원문 팔로업(대만 重大訊息·일본 적시공시·IR Q&A)·실적·텐배거 리포트 자동 연결. X·텔레그램 관심도는 언급 수만(2026-10-29 마스터 허용 — X Counts API는 키 입력 후, 텔레그램은 `attention.sources.telegram.channels` 공개 채널). **조용한 매집형 상승**(같은 날 마스터 지시 "FormFactor·Nova 같은 엣지 중소형 반드시 관측 — 기관 자금이 들어오며 조용히 꾸준히 오르는 종목"): `scripts/discovery/quiet.py`(꾸준한 상승·FINRA 기관 매집·관심 부족·실적 확인·엣지, 관문 200일선·낙폭·52주 고점) → watch·`always_watch`는 레이더 종목 인식·SEC 공시 수집·펄스 알파 레이더에 연결(일반어 회사명은 정식 이름 aliases로만 인식).
- **방위(Defense) 섹터**(2026-10-29 마스터 지시 "Ten-bagger와 Pulse에 방위 섹터 — 유럽(독·프·이·스)·일본·미국, 대기업·제품 제조사·서비스·솔루션, 제품은 대분류로"): 지도 `config/defense.yaml`(부문 4·제품 대분류 10·기업 102 — 같은 날 "Kongsberg, CSG 같은 유럽 방위 종목도" 지시로 노르웨이·체코·스웨덴·영국·그리스·오스트리아·핀란드 추가, 레이더 종목 인식·수집 관문·기업 1줄에 자동 연결) · 원천 `src-defense-gov-gn`(미 국방부 일일 계약·DSCA·NATO/EU·각국 국방부 — war.gov는 자동 접속 차단이라 Google News 색인만)·`src-defense-newsroom-gn`(방위 기업 뉴스룸, 도메인별 귀속) · 펄스 🛡 Defense(미보도 규칙 없음) · 판정 상향 방위 수주·DSCA · 분석 틀 `knowledge/methods/defense_lens.md`(예산 단계·금지 연결) · Ten-bagger 발굴 방위 병목 테마 6개 · 일본 방위 13종목 적시공시·IR Q&A.
- **원자력·위성 밸류체인**(2026-10-31 마스터 지시 "CCJ, LEU, Babcock 같은 원자력 밸류체인 종목과 YSS, RKLB, PL 같은 위성 밸류체인 종목도 종목발굴 레이더 망에"): `config/discovery.yaml` 테마 4개(핵연료 주기·원자로·발사와 위성 제조·위성 데이터, `watch: true` → 레이더 종목 인식·SEC 공시·수집 관문 자동 연결, `common.watch_theme_ids`) · 관심도·선별·조용한 상승·시가총액 구간(섹터 nuclear·space) · 분석 틀 `knowledge/methods/nuclear_space_lens.md`(단계·금지 연결) · 원천 `src-nuclear-nrc`·`src-nuclear-doe`(공식 RSS)·`src-space-gov-gn`(우주개발청·우주군·NASA·FCC·FAA, Google News 색인) → 펄스 ☢ Nuclear·🛰 Space(미보도 규칙 없음) · 판정 상향 인허가·계약.
- **산업 부품**(2026-11-03 마스터 지시 "RBC 같은 산업 부품 섹터도 레이더 망에"): `config/discovery.yaml` 테마 `industrial_components`(`watch: true`, 섹터 industrial, 미국 11종목 — CW는 원자력 테마에 있다). RBC는 'RBC Bearings'로만 인식한다.
- **라이브·스포츠 엔터테인먼트**(2026-11-05 마스터 지시 "FWONK(Formula 1), LYV, TKO, SPHR 같은 엔터테인먼트 섹터도 레이더 망에"): `config/discovery.yaml` 테마 `live_entertainment`(`watch: true`, 섹터 consumer, 미국 4종목) — 레이더 종목 인식·SEC 공시·수집 관문 자동 연결. 중계권 재계약·티켓·스폰서 단가가 관건이다.
- **소비재·게임·콘텐츠IP(Chiip Consumer)**(2026-10-30 마스터 지시 "Non-AI 섹터 중 급성장하는 소비재·게임·콘텐츠IP — 전례 없는 구조적 성장·상승 사이클 진입·여력, AI·방위와 다른 관점, 이커머스 관심도·커뮤니티 반응으로 내러티브를 엣지 있게, Pulse와 Ten-bagger에"): 렌즈 `knowledge/methods/consumer_lens.md`(공급 병목이 아니라 수요가 팔려 나가는가·여력, 소비재 금지 연결 6행) · 지도 `config/consumer.yaml`(일·한·홍·미·영 30종목, IP·브랜드 위키 문서·스팀·앱·검색어) · 수요 관심도 `radar/consumer_attention.py`(하루 1회 — IP 위키 조회 가속·스팀 추천 증가·애플 순위·브랜드 뉴스) + 리테일·투자자 반응 `radar/attention.py`(같은 종목 포함) · 국면 판정 `scripts/discovery/consumer.py`(구조적 성장·상승 사이클 진입·후반 경고·여력, 상수 등록부 prm-consumer-*, 재무 = Fiscal.ai consumer.js(미·영) / 株探 무료 표 `--kabutan`(일본) / 회사 결산 자료 `--put-q`(한·홍)) → 펄스 🛍 Consumer(지도 종목 실적·업적 수정·월차·수요 급가속) · Ten-bagger 일요일 d3·구간 엔진 sectors.consumer. **아마존은 원천에서 제외**(같은 날 마스터 결정) — robots.txt가 ClaudeBot을 막아 직접 수집 금지, PA-API는 폐지, 후속 Creators API는 약관이 분석 용도를 제한.
  - **B2C 앱·검색 지표**(2026-11-12 마스터 지시 'B2C 종목 분석 파이프라인'): 애플 iTunes 조회 API로 개발사 전체 앱 누적 평점 수 7일 증가(다운로드 대용, `apple_artist` 또는 순위 RSS에서 자동 학습) → 수요 가속·펄스 급가속(7일 +1,000건 이상). 수만 저장하고 아이콘·미리보기는 쓰지 않는다. 키워드별 검색량은 Google Trends 공식 API(알파) 승인 후 붙인다(TODO 21-48) — 비공식 pytrends는 robots(/explore?) 금지라 쓰지 않는다.
  - **소비재 트렌드 A단계**(2026-11-14 마스터 승인, 설계안 `knowledge/methods/consumer_trends_design.md`)
    - ① 애플: 순위 RSS에는 개발사 id가 없어(앱 id만) 자동 학습이 한 번도 돌지 않았다. 앱 id 조회로 개발사 id를 얻게 고쳤고, 닌텐도·코나미·위버스·크래프톤·로블록스 id를 넣었다. 순위 RSS가 504를 내면 두 번 더 묻는다.
    - ② 위키 조회수 10년 백필 `--wiki-backfill`(2015-07~).
      - 일별은 `radar/state/wiki_views.sqlite`, 월별은 `knowledge/models/consumer/wiki_monthly.csv`에 쌓고, 매일 35일 창이 이어 붙인다.
      - 문서 제목이 바뀌면 옛 조회가 옛 제목에 남으므로 `wiki_old`로 합친다(BTS·HYBE·PUBG·Asics·Hoka). Hoka는 2025-06부터 넘겨주기 조회만 재고 있었다.
      - 2020-05 전 user 조회에는 봇이 일부 섞여 수준 단절이 있을 수 있다.
    - ③ 소비재 품목의 미국 수입을 나라별로 받는다(`config/consumer.yaml` trade 8개 품목, `radar/trade_hs.py` 하루 1회, 요약 `knowledge/models/consumer/trade_partner.csv`, 2016-11~). 나라·품목 합계이지 회사 매출이 아니다. 회사별 적합도는 C단계 표본 외 검정이 정한다.
  - **소비재 KPI 나우캐스트 C단계**(2026-11-14 마스터 승인): `scripts/discovery/consumer_nowcast.py` — 기본(지난 분기 YoY) vs +위키·+수입을 패널 walk-forward·nested_test(본페로니)로 검정한다. 1차 결과는 둘 다 불채택(위키 −2.6%, t 1.61 < 2.24 · 수입 악화)이다.
    - 채택 전에는 나우캐스트 숫자·컨센서스 비교·Pulse를 내지 않는다. 회사별 개선만으로 쓰지 않는다(다중 비교).
    - 매출 이력 갱신은 Fiscal.ai 44개 분기 → `--put-fiscal`이다. 분기마다 같은 설계로 다시 돌린다.
    - 한국은 `--put-tv`로 넣는다(TradingView, DART 키 대기 중). 라벨을 믿지 않고 개수·YoY로 검증한다. 같은 가설을 다시 보면 시도 수가 쌓여 문턱이 오른다(changelog). 2026-11-14 재검정(한국 5개사 추가)도 둘 다 불채택이었다. 같은 날 DART 키가 들어와 `--dart`(OpenDART 2015~, 겹치는 분기 TradingView 대조)로 바꿨고, 3차 검정(시도 6)도 불채택이었다.
- **한국 외 소비 트렌드**(2026-11-14 마스터 지시 "메인은 미국, 일본, 유럽이다. 한국 외 소비재 시장 트렌드를 파악하는 파이프라인을 만들어라"): 설정 `config/consumer_trends.yaml`.
  - **공식 통계** `radar/consumer_macro.py`(run_hourly 6시간)
    - 미국: FRED 경유 Census 소매 12업종 + BLS 업종 물가 8개
    - 일본: 総務省 家計調査 품목 23개(e-Stat 0004023601) + JNTO 방일객 시장 6개
    - 유럽: Eurostat 소매 판매량 8업종 × EU27·독·프·이·스·네
    - 영국: ONS 6개
    - 지표: 3개월 YoY·가속·5년 z, 짝지은 물가가 있으면 실질 근사
    - 새 달에 문턱(가속과 z가 같은 방향, 등록부 `prm-ctrend-*`)을 넘는 업종이 있을 때만 Pulse '지표 발표'(`src-consumer-macro`). 처음 켠 날은 기준만 잡는다.
  - **상향식 발굴** `radar/consumer_discovery.py`(하루 1회)
    - 원천: 애플 차트(미·일·영·독·프), 스팀 판매 순위(미·일·독), Wikimedia 상위 1,000 문서(영·일·독·프), Google Trends 급상승(미·일·영·독·프)
    - 상장사 연결: 개발사·퍼블리셔·브랜드·시리즈 사전. 같은 회사·같은 시리즈는 한 건으로 합치고, 다른 언어 위키에서도 뜨면 함께 적는다.
    - 애플·스팀은 기록 7일 뒤부터 신규 진입을 판정한다. 위키는 지난 35일을 처음에 받는다.
    - 매핑된 것만 Pulse '소비재'(`fetch_consumer_trends`, 하루 6건까지)로 보낸다.
  - **보드** `scripts/consumer/trends_board.py` → `outputs/consumer/trends_<날짜>.md` · `knowledge/models/consumer_trends/board.json`. 유럽은 업종 × 나라 격자로 보인다.
  - **원천 제외**
    - 경제산업성 商業動態統計: robots.txt까지 비브라우저 접속 403, 접속 가장 금지
    - 위키백과 자체 API: robots `/api/`·`/w/` 금지 — Wikimedia 조회수 API만 쓴다
    - Eurostat 의류(G47_NF_CLTH)·화장품(G47_NF_HLTH): 6개 지역 모두 자료가 없어 G477 기타 전문점으로 대신한다
  - **해석 경계**: 노출 종목은 가설이다(금지표: 업종 판매 증가 → 특정 기업 매출, 관심 증가 → 매출). 가계조사 품목은 표본 잡음이 커 문턱이 ±8%p다.
  - **출처 표기**: Census·BLS(FRED 경유)·総務省統計局·日本政府観光局（JNTO）·Eurostat·ONS.
- **시가총액 구간 엔진**(2026-10-29 마스터 지시 "$1B~$10B 반도체·AI 밸류체인·소프트웨어·방위도 다루고 $10B~$20B … $200B 이상 구간별로 나눠 접근하라"): `scripts/tenbagger/bands.py` — B0 $0.1–1B · B1 $1–10B · B2 $10–20B · B3~B5 $10B 단위 · B6 $50–60B(구간을 잇기 위해 추가) · B7 $60–80B · B8 $80–100B · B9 $100–150B · B10 $150–200B · B11 $200B+(`config/tenbagger.yaml` bands). 구간 안에서만 백분위 점수, 구간별 상위 3, 10배 산술(목표 시총 → 필요 매출 → 참조 시장 점유), 구간 이동 기록. 시가총액은 일요일 Ten-bagger 회차가 Fiscal.ai로(`--stale` → `scripts/fiscal/adapter.py --fund`, 비달러는 ECB 환율), EODHD 키가 들어오면 스크리너로 자동 유니버스. 펄스 🚀 머리줄에 구간 표기.
- **TradingView 와치리스트 양방향 동기화**(2026-10-31 마스터 지시 "내 와치리스트 종목도 알파·텐배거 발굴 레이더 망에 포함, 반대로 Chiip이 찾은 종목이 없으면 폴더(국가)·Section(섹터)에 맞게 추가, 적절한 Section이 없으면 직접 만들어줘"): 공식 MCP로 `radar/tv_sync.py`(`docs/tasks/chiip-tv-sync.md`, 스킬 `tv-sync`) — 와치리스트 → `config/discovery.yaml` 생성 구역 테마(`watch: true`, 레이더 인식·SEC 공시·관심도·선별·구간·리포트 후보·알파 점수 대상), Chiip 발굴 종목 → 와치리스트 추가(`config/tradingview.yaml` 폴더·섹션). 추가만 하고 지우지 않으며 마스터가 지운 종목은 다시 넣지 않는다(`knowledge/models/tradingview/added.csv`). 도구 목록·시세 지연 `docs/integrations/tradingview_tools.md`.
- **리테일 채널**(2026-11-01 마스터 지시 "레딧, X에 직접 접속하지 말고 우회 방법을 찾아라"): `radar/retail_channels.py`가 하루 1회 `radar/attention.py` 안에서 돈다. 종목별 ApeWisdom·Tradestie 레딧 집계, Wikimedia 조회, Hacker News, Lemmy, TWSE 신용잔고, 시장별 Google Trends 급상승·Kalshi. 수만 저장한다. robots 금지·ClaudeBot 금지·차단 사이트(네이버 토론, 에펨코리아, 디시, PTT, Xueqiu 등)와 스크래퍼 재판매는 쓰지 않는다. Stocktwits는 약관 확인 전 보류.
- **Discovery 피드 양식**(2026-11-01 마스터 지시): `scripts/discovery/feed.py`가 고정한다. 결론부터, 절 제목 ■, 회사 ▶, 사실은 하이픈 줄 하나에 하나.
  - 한 절의 하이픈 줄은 6줄까지(2026-11-14 Proviser 6-8): 알파 진입·이탈이 6건을 넘으면 '진입'·'이탈' 소절로 나누고, 각 소절은 점수 상위 5건만 줄로 쓰고 나머지는 '그 외 n종목: 이름·이름…' 한 줄로 묶는다. 결론 줄에 이름을 든 종목(예: 원익IPS·ASM·Unimicron)은 목록에도 반드시 보인다.
- **주기**(2026-11-01 마스터 지시 "주중에는 30분마다 유지하고, 토요일에는 알파 재산정 1번만, 일요일은 발굴 전체 선별 1번만"): 월~금 `chiip-tenbagger` 30분마다, 토·일 `chiip-tenbagger-weekend` 08시 15분 1회. 한국 시각 기준이다. 그 달 첫 토요일의 월간 점검은 토요일 회차에 함께 한다.
- **리테일·커뮤니티 대체 경로**(2026-11-01 마스터 지시 "MCP 및 API 연결에 돈을 지불해야 한다면 우회 경로를 찾아라", "레딧과 X, Substack에서 정보를 수집할 때도 우회 방법을 찾아라"). 공개·무료이고 약관과 robots가 허용하는 경로만 쓴다.
  - 소비재는 Pulse(소비재 분류)·Ten-bagger(일요일 전체 선별, `config/consumer.yaml` 30개사)·Analysis 모두 대상이다.
  - 쓰는 것: Wikipedia 조회수, Steam 추천 수, 애플 앱 순위, Google Trends, 브랜드 뉴스, HN, ApeWisdom, Arctic Shift(레딧 글 제목 수, 제목 저장 안 함), Substack 공개 RSS 16곳.
  - 쓰지 않는 것: Amazon(robots가 ClaudeBot·Claude-User 금지), Walmart·Target(약관이 자동 수집 금지), Sephora·Etsy·올리브영·라쿠텐 웹(403), 레딧 RSS(robots 금지), Nitter(X를 긁는 우회 서비스), 키 없는 Bluesky 검색(403).
  - X는 언론 인용 제목과 공개 텔레그램 채널로 간접 파악한다.
  - 무료 키가 있으면 넓힐 수 있는 공식 경로: Rakuten Ichiba Ranking API, Best Buy Products API, 네이버 데이터랩 쇼핑인사이트. 가입은 마스터 몫이다(`docs/TODO_MASTER.md`).
- **발굴 적극성 9점**(2026-11-04 마스터 지시): 찾는 폭과 횟수만 넓힌다 — 신규 후보 하루 2→5개, 심층 대기열 3→6, 테마 지도 점검 회차당 3→6개, 동종사 확장 10→20개, 실적 상회·HS 급등·IB 추정 상향·조용한 상승·와치리스트 원천을 매 회차 훑는다(`docs/tasks/chiip-tenbagger.md` 0-A). 선별 관문과 발송 기준은 그대로라 과잉 공유는 늘지 않는다.

- **SPAC 감지 1단계**(2026-11-04 마스터 지시, 설계 `knowledge/methods/spac_discovery_design.md`): `radar/pollers/spac_watch.py`가 30분마다 SEC 전문 검색(SIC 6770)으로 스팩 서류를 받아 생애 단계(S0 상장·S2 확정 계약·S3 등록·S4 주총·S5 종결)를 매기고, 계약 뒤 SIC가 바뀐 S2~S4 스팩은 3시간마다 자체 제출 목록으로 따라간다. 장부 `knowledge/models/spac/registry.csv`·`transitions.csv`. 알림·테마 판정은 2단계.
- **SPAC 2단계**(2026-11-04): `radar/pollers/spac_theme.py`가 확정 계약 이후 스팩의 거래 서류로 피인수 기업 테마를 판정(`config/spac.yaml` 어휘, 결과 `knowledge/models/spac/themes.csv`)하고, `radar/pulse.py fetch_spac`이 테마가 맞은 단계 전환만 Pulse 원본 'SPAC'(🧩)으로 넘긴다.
- **SPAC 3단계**(2026-11-04): `scripts/tenbagger/spac_score.py` — 바닥(환매 전만)·희석(주당 순현금)·사업 엣지·가치(할인 전망 EV/매출 vs 동종, 없으면 공정성 의견)·오버행·관심 6요인, 주총 전/종결 뒤 가중 따로, 킬 조건 상한. 6.0 이상·테마 일치는 Ten-bagger 연구 후보(`candidates.json`), datapack은 회차당 2건씩 서류로 채운다.
- **소비재 지도 밖 발굴**(2026-11-04 마스터 지시 SharkNinja형): `scripts/discovery/consumer_screen.py`(TradingView 스크린 → `config/consumer_auto.yaml`), 부문 household_durables·retail, 국면 '복리 성장'(+12% 4기간 + 마진 개선). 렌즈 `knowledge/methods/consumer_lens.md` 6절.
- **SPAC 4단계**(2026-11-04): `scripts/tenbagger/spac_history.py` — 2021~2025 종결 8-K 509건 수집, 시세 표본 99건(시세 없음 51)으로 기저율 `knowledge/models/spac/base_rates.json`(24개월 중앙값 −69%, −50% 이하 68%, 3배 8%, 10배 0%). `config/spac.yaml score.base_rate`로 점수 결과에 한 줄로 붙는다. 가중 재피팅은 datapack 표본이 없어 하지 않았다.
- **SPAC 기저율 재계산·점수 개선**(2026-11-15, ADR-044): 기저율은 스팩만(EDGAR 종결 8-K 표지로 일반 인수합병 48건 제외)·생존 편향 보정(창 안 상장폐지 Shumway 보정, 시세 없는 파산·상장폐지를 실패로)·종결가와 $10 두 기준 — `py scripts/tenbagger/spac_history.py rates` 한 줄로 재현(24개월 중앙값 −82%, −90% 이하 38%, 3배 8.7%·10배 0.76% 하한). 점수는 KOR 주당 순현금·질·시간 압박·펀더멘털·성장 축소 가치·PSR 상한, 관심 가중 0, 새 킬 4개, 빈칸 25% 넘으면 5.9 상한. datapack 새 칸(ltm·sponsor·uw_rank·pipe_terms·clauses·next_redemption·structured_shares)은 S-4에서 채우고, `scripts/tenbagger/spac_xbrl.py`로 SPAC XBRL 희석 표를 교차 확인한다.
- **TradingView 섹션 재분배**(2026-11-04 마스터 지시 "Section에 포함되지 않거나 잘못된 Section에 들어간 종목은 적합한 Section에 재분배"): `radar/tv_sections.py` + 규칙 `config/tv_sections.yaml`(종목→섹션, 섹션 합치기, 새 섹션 — 분류 근거는 TradingView 업종 + Chiip 테마). 전체 순서를 add-to-watchlist로 한 번에 다시 넣어 옮긴다(종목은 지우지 않는다). 2026-11-04 1_US 107건·2_Korea 41건·3_Japan 49건·4_EU & UK 41건 재배치. 빈 옛 머리(1_US ###CHIIP PICKS·###SEMICONDUCTORS, 4_EU ###ALL)는 맨 위에 남아 있다(지우는 것은 마스터 몫). 이후 Chiip이 새로 넣는 종목도 CHIIP PICKS가 아니라 업종 섹션에 넣는다(tv-sync 회차).
- **알파 5점 표기 관문**(마스터 지시 2026-11-07 "Portfolio 항목과 Ten-bagger Discovery에서 알파 5점 이상인 종목만 표기하도록 해라"): 관심 종목·후보·명단 등 종목 줄은 알파 5.0 이상만 싣는다 — `py scripts/discovery/alpha_gate.py <티커…>`의 show가 true인 종목만. 알파가 없는 종목도 싣지 않는다. 마스터 보유 종목(status 보유)과 마스터가 직접 넣은 관심 종목(pin: true)의 팔로업은 예외로 계속 싣는다. Discovery 피드는 `scripts/discovery/feed.py`가 렌더 때 자동으로 거른다.
- **대만·중국·홍콩 발굴망**(마스터 지시 2026-11-09 "Pulse·Ten-bagger·Analysis 종목 탐지망에 대만·중국 발굴 파이프라인을 점검하고 전문 기법으로 체계적으로 보완"): 점검 때 발굴 후보 529종목 중 대만 20·홍콩 2·중국 본토 0, 중국·홍콩 공시 원천 0, Fiscal.ai 지원은 대만 15·중국 26·홍콩 21종목뿐이었다. 보완 —
  ① **계량 스크린** `scripts/discovery/asia_screen.py` + `config/asia_discovery.yaml`: TradingView 스크리너(시장별 전자·장비·소재 업종, 시가총액 $0.2–30B, 30일 거래대금 $2M 이상, 농업·포장재 업종 제외) → 시장 안 z점수(±3 절단) 가중합(성장·대만 월매출 가속·영업이익률·6개월 모멘텀·EV/매출·소형) + 테마·한국 공급망 연결 가점. 매출 +500% 넘는 값은 합병·기저 효과 의심으로 성장 z를 0으로 두고 표에 '이상치'. 홍콩 H주는 같은 회사 A주가 있으면 뺀다. 출력 `asia_candidates.json`·`outputs/discovery/asia_<날짜>.md`. 가중·문턱은 사전값(미검증).
  ② **발굴 선별 합류**: `screen.py`가 시장별 상위 15를 '아시아 스크리너' 테마로 넣는다(id `asia-<시장>-<코드>`, 성장 칸 = 시장 안 z합성). edge는 미판정(5)이라 점수가 높아도 '① 아이디어'에 머문다 — 병목 근거를 찾아 손으로 만든 테마로 옮기며 edge를 적을 때만 심층 대기열로 간다. Discovery 피드의 알파 5점 관문은 그대로다.
  ③ **Pulse**: 대만 전 종목 월매출(TWSE·TPEx 공개 CSV, 전자 업종 약 1,000곳) 급증(새 달·YoY +50% 이상·가속 +20%p 이상·월 3억 대만달러 이상) → `src-tw-revenue-surge`(run_hourly `asia-revenue` 180분), 중국·홍콩 원문 공시(cninfo·HKEXnews, 종목별 조회, 실적·수주·증설·자사주·설명회만) → `src-cn-hk-disclosure`(60분). 둘 다 Pulse '공시' 분류·언어 필터 예외·수집 관문 예외. 대만 스크리너 상위는 `src-tw-disclosure`(重大訊息) 감시에도 자동으로 든다.
  ④ **Analysis**: `scripts/tenbagger/gather.py` 지역표에 SSE·SZSE(cn)·HKEX(hk). `config/analysis_sources.yaml`에 cn·hk 원문 공시(`cn_hk_disclosure.py --about`)와 Fiscal.ai가 없을 때의 TradingView 재무 대체(tv_financials) 원천.
  금지 연결: 스크린 점수 → 경쟁우위가 아니다, 매출 급증 → 이익 증가가 아니다(가격·믹스·원가). 중국 공시 원문은 중문 그대로 보존하고 번역은 병기한다.
- **유럽·영국 감시 확대**(2026-11-11 마스터 지시 "지멘스 에너지(ENR) 같은 유럽연합 주요국 및 영국의 AI 밸류체인 및 성장주, 항공우주&방위주도 감시 대상에 포함"): `config/earnings_watch.yaml` extra에 26곳 — AI 밸류체인(Aixtron·Soitec·ST·Nordic·Mycronic·VAT·IQE·Halma·Spectris), 성장(Dassault Systèmes·Hexagon·Adyen), 항공우주·방위(Rheinmetall·Hensoldt·Renk·MTU·Airbus·Safran·Thales·Dassault Aviation·Leonardo·Saab·Kongsberg·BAE·QinetiQ·Chemring). 지멘스 에너지·ASML·인피니언·BESI·ASMI·롤스로이스 등은 이미 감시 중.
- **종목 범위 확대 1단계**(2026-11-13 마스터 지시 "Pulse 및 알파 감지 및 Ten-bagger 및 Analysis의 종목 범위를 조금 더 넓혀 다양한 섹터에서 찾도록", ADR-025): 공통 섹터 지도 `scripts/sectors/sector_map.py`(`config/sector_map.yaml` — Portfolio 섹터 후보 36개 + 태그 전용 8개, 결과 `knowledge/models/sectors/tags.json`)가 발굴 후보·감시 목록·소비재·방위·구간 시드에 섹터를 붙인다. 할당량: Discovery 심층 대기열(`screen.py`)은 AI 밸류체인 밖 최소 40%·같은 섹터 2개까지, Analysis(`pick_report.py`)는 최근 7일 리포트의 AI 밖 비율이 40% 아래면 다음 알파 순번을 AI 밖 알파 5.0 이상에서 고른다(후보가 없으면 원래대로). Pulse는 감시 이름 사전에 안 걸린 AI 밖 지도 종목의 보도자료·공시를 '섹터 확장'으로 살린다(회차당 4건·섹터당 2건). 40%는 사전값(마스터 미정). 2단계 섹터 순환 스크린·판단 틀, 3단계 알파 섹터 보정(그림자 4주)은 다음.
- **종목 범위 확대 2단계 — 섹터 순환 스크린·섹터 판단 틀**(2026-11-13 마스터 지시, ADR-027): `scripts/discovery/sector_rotation.py` + `config/sector_rotation.yaml` — 주중 하루 한 번 TradingView 섹터 2개씩(전자기술 제외 18개, 약 2주에 한 바퀴, Portfolio 섹터 신규 편입·편입 후보 섹터 먼저) 시가총액 $0.3~30B·매출 성장 10~300%를 스크린해 섹터 안 z합성 상위 5 → 발굴 선별에 '섹터 순환: <섹터>' 테마로 합류. 섹터 판단 틀 6개(`knowledge/methods/sector_lenses/` 헬스케어·금융·산업재·소비재·에너지·소재·소프트웨어, 질문 7개씩)로 쓴 판단 카드(`lens_cards/`, `--card-check` 통과·90일)만 edge가 들어간다 — 카드 없으면 edge 5로 '① 아이디어'.

- **알파 발굴 엔진 — 전 섹터·7개 시장·다채널**(2026-11-15 마스터 지시 "AI 밸류체인에 국한하지 말고 산업, 섹터 전반에서 알파가 높은 종목을 찾는 프로세스 … IB 리서치 하우스 접근 방법 … 행동주의 표적, SPAC, 국장 테마주, 구루 포지션 추종, 수급·관심이 덜 몰린 텐배거 조짐 등 다양한 채널", ADR-043, 설계 `knowledge/methods/discovery_engine.md`)
  - **단서 장부** `scripts/discovery/leads.py`: 모든 채널 단서를 탐지일·가격과 함께 덧붙이기만 한다(`knowledge/models/discovery/leads.csv`). 상태·무효는 `leads_events.csv`('void'는 지우지 않고 뺀다). 채널 등록부 `config/discovery_channels.yaml`(채널·종류별 사전값 = 문헌 효과 × 감쇠 0.5, 경보 규칙, 비교 지수).
  - **채널**(결정론 수집은 run_hourly, TradingView 호출은 Ten-bagger 회차 모델):
    - 행동주의 `radar/discovery_filings.py`(60분): 미 13D(명단 60개 CIK·명단 밖은 목적 어구 2개 이상)·13D/A·위임장 서류, 한 DART 5% 일반 서식·주주 측 의결권 권유, 일 EDINET(키 대기). 표적 유사도 스크린(화·목). 명단 `config/activists.yaml`.
    - 구루 `radar/guru13f.py`(360분): 명단 45곳 13F GuruScore(최고 확신·순위·기밀 공개·동반 매수·쏠림 감점), 13D·13G, 공개 포트폴리오 페이지(robots 허용만, 주 1회). 패니·프레디형 논지 장부 `config/special_situations.yaml`(촉매 서류 감시). 명단 `config/gurus.yaml`.
    - 내부자 매수·VIP 쏠림·N-PORT(2026-11-15 빈 채널 보완): `radar/insider_buys.py`(60분, 회차 6분 예산)가 미 Form 4 장내 매수(P)·한 소유상황보고 장내매수(01) 중 기회형만(같은 달 3년 반복 일상형·10b5-1·거래계획·공모 참여·늦은 제출·펀드형 발행사 제외) 30일 안 2명 이상 `cluster`·CEO·CFO `ceo` 단서로 넣는다(규칙 `channels.insider.rules`, 등록부 prm-insider-*). 구루 쏠림은 13F 가치 칸으로 GS VIP 복제(상위 10 비율 15% 이상 −0.3·바구니 50 강도 상한, 가치 칸 기관 85% 전에는 보유 기관 비율 근사 — prm-guru-crowd-vip-*), Fairholme N-PORT 보유는 논지 근거(`knowledge/models/guru/thesis_evidence.json`).
    - 특수 상황(같은 수집기): 미 SC TO-T·13E3·10-12B, 한 공개매수·분할·소각·취득·밸류업, 일 JPX 자본비용 공시 갱신(월간 xlsx), 대만 第35款(소각 전제 자사주 결의). 국장 적신호(희석 공시·시장조치·KRX 투자경고 — `kr_flags.json`).
    - 국장 테마 `scripts/discovery/kr_theme.py`: 평일 장 마감 뒤 TradingView 한국 +7% 이상 스냅숏 → 점화·확산·과열·소멸·구조적 확인. 언급은 공개 텔레그램 저장분 테마 어휘(`radar/kr_theme_news.py`, 1440분). 사전 `config/kr_themes.yaml`.
    - 저관심 10배 전조·IB 정량 복합 `scripts/discovery/channel_screens.py`: 7개 시장 순번(하루 2시장 / 월·수·금 1시장). 시장별 5년 3배·10배 기저율을 후보 옆에 붙인다.
  - **채널 선별** `scripts/discovery/channels.py`(공시 수집 뒤 매시): 종목별 채널 최고 강도 + 겹침 가점(채널 하나당 0.75, 상한 1.5) − 적신호. '② 채널 선별'(6.0 이상) → 판단 카드 대기열(채널 렌즈 `knowledge/methods/sector_lenses/activism·guru·special·kr_theme·multibagger.md`) → 발굴 선별(screen.py '채널: <이름>' 테마, 지도 종목엔 채널 신호 표시) → 위원회 메모 → `--promote`(채널 후보도 받는다).
  - **Pulse**: '발굴 채널' 분류 — 등록부 경보 규칙(행동주의 진입·위임장·요구 강화, 구루 지분·겹침·신규·논지, 공개매수·분할 등)을 넘은 새 단서만, 회차당 5건.
  - **IB식 관문**: 위원회 메모 머리말을 `py scripts/discovery/memo_check.py <메모>`로 검사한다(변이 관점·시나리오 확률·상방÷하방 2.0·촉매·사전 부검 3·킬 조건 2·기저율 분위·만료·red-team). focus·bench는 통과해야 편입한다. 선별 점수는 빈칸 2개 초과면 5.9 상한.
  - **성적표**: 토요일 회차 `py scripts/discovery/leads.py --price-specs` → TradingView get-symbol-data-batch(50개씩) → `--put-prices` → `--scorecard` → `outputs/discovery/scorecard_<날짜>.md`. 채널별 30건 전에는 가중을 바꾸지 않는다.
  - **쓰지 않는 원천**(약관·robots, 2026-11-15 확인): Google News RSS(robots 금지·ClaudeBot 차단 — 기존 파이프라인 사용은 마스터 결정 대기, TODO 21-53), HKEXnews(이용약관 5조), 영국 인수위원회 공시표(robots ClaudeBot 금지), FCA NSM(서면 동의), BaFin 포털·TDnet·옛 MOPS·네이버 금융(robots). KRX 투자경고 목록은 내부 표지로만(재배포 금지).
  - **금지 연결**: 채널 신호 → 경쟁우위·매출 아님, 5% 신고 → 경영권 분쟁 확정 아님, 구루 매입 → 주가 상승 아님, 공개매수 신고 → 성사 아님, 자사주 취득 → 소각 아님, 테마 급등 → 펀더멘털 변화 아님, 스크린 점수 → 경쟁우위 아님.
- **텐배거 판단 체계 — 구루 교차 점검**(2026-11-21 마스터 지시 "Ten-bagger 종목을 발굴할 수 있는 사고 논리와 판단 체계, 리서치 방법론에 대해 최신 기법을 조사하고 이를 시스템 기반에 업데이트 … 스탠리 드러켄밀러, 베일리 기포드, 론 바론, 피터 린치, 워렌 버핏 … 2020년대 최근 시장 역학과 투자 성공 방정식도 참조", ADR-050, 방법론 `knowledge/methods/tenbagger_playbook.md`)
  - 여섯 관점(성장 여지·해자와 자본수익률·재투자 복리·사람과 문화·변화의 방향·5배 경로)을 위원회 메모·카드 머리말 `playbook:` 칸에 통과·미달·미확인 + 이유 + 근거로 적는다(`config/tenbagger_playbook.yaml`).
  - 관문: 2026-11-22 메모부터 `scripts/discovery/memo_check.py`가 함께 본다 — focus 통과 4개 이상·해자 미달 불가, bench 3개 이상, 가장 약한 관점 지목, 투자 논리 지표 2개 이상, 판단 기간 3~10년.
  - 숫자는 `py scripts/tenbagger/playbook.py <id>`가 낸다(10배 필요 성장률·5년 매출 2배 시험·ROIC·재투자율·2년 뒤 EPS 변화·유동성 국면·낙폭). 재투자율·소유주 이익은 근사다.
  - 보유 규율: 월 1회 `--drawdowns` — 고점 대비 −50% 이상은 재심사이지 제외가 아니다. 유지·종료는 가격이 아니라 투자 논리 지표와 킬 조건으로 가른다.
  - 성적표: 2·3년 기간과 오른쪽 꼬리(2배 이상 비율·상위 10% 몫)를 함께 낸다. 구루의 집중·비중 논리는 쓰지 않는다(지표·질문만).
  - Analysis 리포트 본문 절(2026-11-22 마스터 "넣어라")은 `docs/channels/tenbagger.md` '구루 교차 점검 — 여섯 관점'.

## 양식 개선 기록
- 2026-11-14 · 토 알파 재산정 피드 7.5점(덩어리 −1.5·숫자 과밀 −1.0) — '알파 진입·이탈' 절이 13줄 한 덩어리이고, 결론에 든 원익IPS 5.8·ASM 5.2·Unimicron 5.0이 목록에 없다 · 절당 6줄 상한·소절 분리·상위 5건 + '그 외' 한 줄·결론 종목 목록 표시 · 전 7.5 → 후 9.0 예상(7일 뒤 확인)
- **국장 주도주 생애 단계**(2026-11-15 마스터 지시, DB금융투자 「주도주의 생로병사」 메커니즘): `scripts/discovery/kr_leader.py`. KOSPI 상승 장세(10/40주선)가 새로 시작되면 첫 3개월 KOSPI 200 수익률 상위 5%를 초기 주도주 후보로 단서 장부에 올린다(직전 장세 강세주는 표시). 주 1회 KOSPI 200 스냅숏(`--put-universe`)을 쌓아 다음 장세의 '직전 주도주 제외'와 표본 외 검증 재료로 쓴다. 국장 테마(kr_theme) 대장주도 같은 판정으로 확인한다 — 테마 급등은 생애 단계의 '생'이 아니다(KOSPI 200 순위·장세 조건을 따로 본다).
- **알파 감지 보고 빈도**(2026-11-19 마스터 지시 "알파 감지 보고가 너무 잦다. 알파 변화가 크게(±0.5 이상) 발생할 경우만 보고하도록 하라"): `scripts/valuation/v2/alpha_watch.py` `should_report` — 종목마다 마지막으로 보고한 알파를 `radar/state/alpha_reported.json`에 두고, 지금 알파가 그보다 ±0.5 이상 다를 때만 [알파 감지]를 보낸다. 처음 보고하는 종목은 보낸다. 밸류 계산·대기열 등록은 그대로 돌고 텔레그램만 거른다. 시행일 기준선은 그때까지 감지된 96종목의 점수.
- **Chiip Spotlight — 실시간 주목 감지 → 알파 → 와치리스트 → Analysis → 포트폴리오**(2026-12-01 마스터 지시 "처음부터 전 종목 정량 사전 점수를 매기지 말고 특정 이벤트와 투자자 관심, 거래량, 어닝, IB 커버리지 등으로 실시간 주목받는 종목을 감지하고 이를 알파 점수로 매겨 알파 점수가 5.0 이상이면 와치리스트로 팔로업하고 이 가운데 업사이드가 10%에다가 손익비 1.0 이상인 종목을 Analysis 리포트로 작성하고 Strong Buy가 나오는 종목은 포트폴리오 매니지먼트로" · "주요 EU 국가와 영국, 홍콩도 포함"): `radar/spotlight.py`(설정 `config/spotlight.yaml`, 등록부 prm-spot-*, run_hourly 60분).
  - 감지 범주(종목별 상한 합): 실적 2.0 · IB 등급 변경 1.5 · 거래량·주가 1.5 · 공시 0.75 · 뉴스 언급 급증 1.0 · 투자자 관심(Quantral Z·WSB) 1.0 · 단서 장부(내부자·행동주의·구루 등) 1.0. **문턱 1.5 + 서로 다른 범주 2개 이상**(독립 신호 수렴), 실적은 혼자 통과. 21일 안 알파 판단이 있으면 다시 넣지 않되 그 뒤 실적이 나왔으면 넣는다. 하루 80종목 상한.
  - 원천: inbox(8-K·TDnet·MOPS·RNS·IR·뉴스 — 감시 범위는 글로벌 명부), 결정론 일별 시세(대만 TWSE·TPEx 전 종목, 미국 Tiingo IEX 전 종목 등락, 한국 공공데이터포털 금융위 주식시세 — 활용 승인 뒤), 모델 하루 1회 스윕(chiip-tenbagger 1-0: Easyconomics 등급 변경·실적 변화·us·jp·eu·tw 이상 거래량·급등락, TradingView 홍콩·영국 — 예산 안).
  - 감지 → v2_queue '알파 산정'(주목 점수 spot이 처리 순서를 앞당김) → chiip-valuation-queue 하루 4회 × 25종목 → 알파 ≥ 5.0은 TradingView 와치리스트(tv_sync, 단방향) → 업사이드 ≥ 10%·손익비 ≥ 1.0만 Analysis(`pick_report.py` MIN_UPSIDE·MIN_RR — 지난 리포트 원장, 없으면 45일 안 v2 밸류에이션 시나리오로 미리 거름) → 현재가 기준 규칙 등급 Strong Buy만 포트폴리오 매니지먼트(`docs/channels/portfolio.md`).
  - 경계: Finviz·Investing.com은 robots·약관 미통과라 직접 수집하지 않는다(Finviz 등급 변경은 Easyconomics 커넥터 집계만). Reddit·X는 집계만(ApeWisdom·Quantral·언론 인용 제목). 주목 신호는 주장이 아니고 펀더멘털 근거도 아니다(금지표: 주가 급등 → 펀더멘털 변화). 기록 `knowledge/models/discovery/spotlight_log.csv` → 월 1회 감지 뒤 알파 5.0 이상 비율·20거래일 초과수익으로 문턱을 피팅한다.
