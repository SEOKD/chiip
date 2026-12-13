# 마스터가 직접 하실 일

> 치입이 안전 규칙상 대신할 수 없는 일(로그인·키 입력·계정 연결·공개 게시)과 마스터 판단이 필요한 일. 위에서부터 중요한 순서.

## A. 바로 하면 시스템이 '실제로' 돌기 시작하는 것

| # | 할 일 | 방법 | 효과 |
|---|---|---|---|
| 1 | **Claude CLI 로그인** (완료 10-28) | 터미널에서 `claude` 실행 → 안내에 따라 브라우저 로그인(한 번만) | 레이더 신규 항목을 모델이 자동 판정(P0 즉시 알림·P1 묶음). 지금은 판정 대상이 전부 브리프 대기열로 감 |
| 2 | **텔레그램 봇** (완료 10-28, @chiip_dean_bot) | 텔레그램에서 @BotFather → `/newbot` → 토큰 받기. 만든 봇에게 아무 말이나 보낸 뒤 채팅 id 확인 | 알림 수신. 지금은 `radar/state/outbox.log`에만 기록 |
| 3·4 | ~~DART·네이버 키~~ | **제외(2026-10-28 마스터 결정)** — 국내 공시·뉴스는 마스터가 이미 접함. `BUILD_PROMPT.md` §21.6 | 국내 레이더는 Google News(ko)·뉴스룸으로 최소 유지 |
| 5 | 키 입력 | `D:\local-only\secrets\.env` — `TELEGRAM_BOT_TOKEN=`, `TELEGRAM_CHAT_ID=` | 완료(10-28). 치입은 이 값을 보지 않습니다 |
| 6 | 알림 시험 | `py radar/notify.py "시험"` | 완료(10-28 07:17 발송 성공) |

선택 키(2026-10-29 즉시 포착 점검): `EODHD_API_KEY` — 있으면 보유 종목 장중 급락 트리거(Culper처럼 사이트가 자동 접근을 막는 숏 리포트도 주가 급락으로 먼저 감지)를 만들 수 있음(지연 시세 플랜 확인 필요). `SEC_USER_AGENT=이름 이메일`(SEC 접속 예절 — 없으면 일반 UA로 동작), api.data.gov 키(`REGULATIONS_GOV_API_KEY`, `CONGRESS_API_KEY`, `GOVINFO_API_KEY` — 의견서·의회 추적).

## B. Claude 데스크톱 앱에서

| # | 할 일 | 이유 |
|---|---|---|
| 7 | ~~브리프 권한 모드~~ | **완료(10-28)** — 예약 작업 4개(아침·저녁 브리프, 주간 리뷰, 역방향 판정)를 저장소 폴더·Auto 모드로 재등록. 바꾸려면 Scheduled에서 작업 편집 |
| 8 | ~~주간·역방향 등록~~ | **완료(10-28)** — chiip-weekly-review(토 09:00), chiip-reverse-scout(매일 08:30) |
| 9 | **Notion 커넥터 연결**(연결 카드 또는 Settings → Connectors) | 인사이트 게시용. 게시는 매번 마스터 승인 후 |

## C. GitHub

| # | 할 일 | 방법 |
|---|---|---|
| 10 | @claude 연동 | 터미널 `claude` → `/install-github-app` (또는 `claude setup-token` → 저장소 Settings → Secrets에 `CLAUDE_CODE_OAUTH_TOKEN`) + Claude GitHub App 설치 |
| 11 | 브랜치 보호(선택) | 결정 ②로 마스터 본인 커밋의 main 직접 반영을 허용했으므로, 보호 규칙을 켜려면 "관리자 우회 허용"으로 |

## D. 검토·결정 (치입이 초안을 만들어 둔 것)

| # | 대상 | 파일 |
|---|---|---|
| 12 | 행동 규칙 | `CLAUDE.md` |
| 13 | 감시 기업 T1 후보 10·T2 후보 15 확정 | `config/watchlist.csv` |
| 14 | 키워드·알림 규칙·폴링 간격 | `config/keywords.yaml`, `config/alert_rules.yaml` |
| 15 | 다국어 사전 7종(draft) | `config/lexicon/` |
| 16 | 페어 가설 5개 우선순위 | `knowledge/pairs/` |
| 17 | 거울 매트릭스 대만 코드(6274는 장외라 미수집) | `config/mirror_matrix.yaml` |
| 18 | 분야 모듈 11종 기술 내용 — 특히 포토·트랙·EUV·메모리 공정 | `.claude/skills/domain-*` |
| 19 | 커뮤니티 원천: Reddit 켤지, 구독할 Substack 피드 | `config/community_sources.yaml` |
| 20 | 웹 변경 감시 페이지, 잡보드 대상 | `config/page_watch.yaml`, `config/job_boards.yaml` |
| 21 | ~~EODHD 무료·$29.99 요금제~~ → 21-0 ALL-IN-ONE으로 통합(위클리 주간 상승률·가격 포함). 같은 `EODHD_API_KEY` 하나로 쓴다 | `radar/markets/weekly_movers.py` |
| 21-0 | **⏸ 보류(10-28 마스터 결정 변경): 무료 조합 먼저(21-7), 컨센서스 공백이 판단을 막으면 EODHD ALL-IN-ONE 재검토.** (이전: ALL-IN-ONE 승인) 마스터 할 일: ① eodhd.com 가입 → ALL-IN-ONE 구독(월 $99.99 또는 연 $999.90 ≈ 월 $83.33, 2026-10-28 요금표) ② 대시보드의 API 토큰을 `D:\local-only\secrets\.env`에 `EODHD_API_KEY=` 한 줄로 입력(채팅에 붙여 넣지 않기) ③ 치입에게 '키 넣었다' → 치입이 키 존재만 확인하고 종목 코드 일괄 확인(한국 KO·KQ·대만·일본 지원 여부는 요금표에 명시 없음 — 키로 직접 확인), 가격 30년+·펀더멘털 이력 백필, B단계(피팅·DCF 실수치·텐배거 정량 선별) 착수. 개인 요금제 데이터는 표시·재배포 금지 — 결과는 비공개(저장소·비공개 Artifact)로만. 한국 추정치가 비면 T0 7종목만 `manual_consensus.csv` 주 1회 | `config/valuation.yaml`, `knowledge/models/valuation/README.md` |
| 21-1 | Business Wire 피드 주소 추가: 브라우저에서 businesswire.com RSS 페이지 → Semiconductor·Technology·Earnings·Contracts 피드 주소 복사 → 치입에게 전달 | `config/press_wire.yaml` (지금은 M&A 피드만) |
| 21-2 | 예약 작업 산출물(브리프·역방향 요약)은 커밋하지 않고 남음 — 마스터 세션에서 "브리프 커밋해"로 일괄 커밋 | `outputs/brief/`, `radar/cards/` |
| 21-3 | **X 공식 API 비용 승인 여부(10-28).** 리서치·투자자 X 계정 감시는 코드 완성·꺼짐 상태. 사용량 과금(글 1건 $0.005, 29개 계정 예상 월 4~5천 건 ≈ $20~25, 월 상한 1만 건 ≈ $50 안전장치). 승인 시: ① console.x.com 개발자 계정·크레딧 구매(마스터 직접) ② Bearer Token을 `D:\local-only\secrets\.env`에 `X_BEARER_TOKEN=`으로 입력 ③ 치입에게 'X 켜' → 등록부 enabled·§21.6·CLAUDE.md 제외 원천 문구 수정. 계정 목록에서 `x_handle: null`·`# verify` 항목 확인·추가 | `config/research_watch.yaml`, `config/source_registry.yaml` src-research-x |
| 21-4 | **노션·SEC 키(10-28).** ① 노션 ⭐ 즉시 기록을 원하면 notion.so/profile/integrations에서 내부 통합 생성 → 허브 '치입 인텔리전스' 페이지 ⋯ → 연결 추가 → 토큰을 `.env`에 `NOTION_TOKEN=` (없으면 매일 06:40에 반영) ② SEC 접속 규칙상 연락처가 든 User-Agent를 `.env`에 `SEC_USER_AGENT="Chiip research <연락 이메일>"` ③ 포커스 점수 기준·가중치·고정 종목(always_include) 검토 | `config/focus.yaml`, `config/notion.yaml` |
| 21-5 | **부가가치 엔진(10-28, §21.14·ADR-010).** ① 노션 '오피니언·인사이트'에 글을 쓰고 `상태`를 작성 중·완성으로 두거나 `검토 요청`을 체크하면 매일 07:30·21:30에 치입이 검토(하위 페이지 '치입 검토' + 판정·정성 점수·정량 갭) ② 텐배거 유니버스 추천안 검토 — 시가총액 구간(한국 1,000억~2조 원, 미·대만·일 1억~30억 달러)·요인 사전값 ③ **B단계(피팅·DCF 실수치·텐배거 정량 선별)는 21-0 데이터 요금제 결정이 선행 조건** ④ 기사 소재 채택 시 치입에게 '○○ 채택'이라고 말해 주면 성적표에 반영 | `config/tenbagger.yaml`, `knowledge/models/params/registry.yaml` |
| 21-6 | **어닝 캘린더·알파 점수(10-28).** ① `config/earnings_watch.yaml` 감시 목록(AI 밸류체인 + 마스터 Stocks) 검토·추가 ② `config/alpha.yaml` 기준(5.0)·요소 가중치 검토 ③ **EODHD 키(21-0)를 넣으면 미국·EU·영국·일본·대만 일정도 자동으로 켜짐** — 그 전엔 한국(KIND)만 ④ 노션 Stocks에 종목 페이지를 만들면 토요일 작업이 감시 목록에 자동 추가 | `config/earnings_watch.yaml`, `config/alpha.yaml` |
| 21-7 | **무료 데이터 키(10-28).** ① **KRX OPEN API**: openapi.krx.co.kr 회원가입 → 로그인 → 마이페이지 'API 인증키 신청' → '유가증권 일별매매정보'·'코스닥 일별매매정보'·종목기본정보 서비스 신청 → 승인 후 '인증키 발급내역'의 키를 `.env`에 `KRX_API_KEY=` ② **Finnhub**: finnhub.io → 'Get free API key' 가입 → 대시보드의 키를 `.env`에 `FINNHUB_API_KEY=` (무료: 미국 시세·1개월 실적 일정·EPS 서프라이즈, 개인 용도) ③ **SEC_USER_AGENT**(21-4와 같음): `.env`에 `SEC_USER_AGENT="Chiip research <마스터 연락 이메일>"` — SEC 일괄 재무(미국 전 상장사 기저율)는 이게 없으면 403 ④ 키를 넣고 '키 넣었다'고 말해 주면 치입이 공식 문서로 접속 방식을 확인하고 붙임. 채팅에 키를 붙여 넣지 않기 | `radar/markets/prices_free.py`, `scripts/valuation/v2/sec_bulk.py` |
| 21-8 | **치입 크롬 확장(10-28).** ① PowerShell에서 `scripts/start_chiip_server.ps1` 실행(로그인 때 자동 시작은 선택: `shell:startup`에 바로가기) ② 크롬 `chrome://extensions` → 개발자 모드 → '압축해제된 확장 프로그램을 로드합니다' → `extension/chiip` 폴더 ③ 확장 옵션에 `radar/state/ext_token.txt` 값 붙여넣기 → '연결 시험'. 토큰은 채팅·저장소에 붙이지 않기 | `extension/chiip/README.md` |
| 21-9 | ✅ **동인 자동 작성 예약 작업 등록(10-28 마스터 승인).** chiip-valuation-queue, 매일 08:10·18:10 — 대기열(radar/state/v2_queue.json) 종목의 v2 동인을 작성·갱신하고 3요인 텔레그램 발송. 자동 모드로 저장됨(앱 Scheduled에서 변경 가능) | `docs/tasks/chiip-valuation-queue.md` |
| 21-10 | ✅ **valuation-queue 개정(10-28 마스터 승인·반영).** 알파 5점 이상 종목의 동인 작성 전에 내러티브 프리미엄(스킬 narrative-premium)을 먼저 쓴다. 3요인 메시지에 '내러티브' 줄 | `docs/tasks/chiip-valuation-queue.md` |
| 21-7a | **노션 PDF 본문 읽기(11-04, 급함).** 아래 21-7과 같은 토큰 하나로 된다. 통합을 **IB Report** 페이지에도 연결해야 한다(Informations에 연결하면 하위 페이지도 포함되는지 노션 화면에서 확인). 토큰을 넣고 '노션 토큰 넣었다'고 하면 `py radar/notion_library.py --pull`로 쌓인 134건부터 읽는다 | `radar/notion_library.py` |
| 21-7 | **노션 즉시 처리를 '5분·수정 감지'로 올리려면 NOTION_TOKEN(10-28).** ① notion.so/profile/integrations → 새 내부 통합(읽기·쓰기·댓글 없음 가능) ② **Insights·Informations·Stocks 세 페이지 각각** ⋯ → 연결 추가 → 그 통합 선택(허브 '치입 인텔리전스'도) ③ 토큰을 `D:\local-only\secrets\.env`에 `NOTION_TOKEN=` (채팅에 붙이지 않기) ④ 치입에게 '노션 토큰 넣었다' → 기준선 시각 채우기(`py radar/notion_watch.py --baseline`)·시험. 그 전엔 매시간(07~23시) 새 페이지만 감지 | `config/notion.yaml`, `radar/notion_watch.py` |
| 21-11 | ✅ **프로바이저 예약 작업 등록(10-29 마스터 지시).** chiip-proviser, 매일 22:00 — 6개 기능 재평가 → 보강 지시 갱신·텔레그램 1통. 자동 모드로 저장됨(앱 Scheduled에서 변경 가능) | `docs/tasks/chiip-proviser.md` |
| 21-12 | ✅ **Chiip Portfolio 예약 작업 등록(10-29 마스터 승인).** chiip-portfolio, 매시 35분(앱 분산 지연으로 실제 44분 전후) — 보유 종목(config/portfolio.yaml) 새 공시·실적·IB 커버리지·관심도가 있을 때만 판정·텔레그램, 화~토 아침 데일리 1통. 자동 모드로 저장됨(앱 Scheduled에서 변경 가능), 프로바이저도 7개 대상으로 개정. 보유 종목이 바뀌면 치입에게 말로 알려주기 | `docs/tasks/chiip-portfolio.md`, `config/portfolio.yaml` |
| 21-13 | (2026-10-31 마스터 결정: X 유료 키 미사용 — 대신 `src-x-cited-gn`) **X·텔레그램 관심도(10-29 마스터 허용, ADR-011).** ① X 언급 수 집계는 키만 넣으면 바로 가동: console.x.com 개발자 계정·크레딧(마스터 직접) → Bearer Token을 `D:\local-only\secrets\.env`에 `X_BEARER_TOKEN=`으로 입력(21-3과 같은 키). 비용 종목당 하루 1요청 $0.005 ≈ 월 $4.5, 상한 1,500요청(≈ $7.5). 타임라인 본문 수집(21-3)은 별도 승인 ② 텔레그램: 지금 공개 채널 6곳(하나·키움·신한·SK증권 리서치, IH Research, MojoTrick). **Dean's Ticker 등 추가할 공개 채널의 핸들(t.me/뒤 이름)을 알려주기** — 치입은 핸들을 추측하지 않는다 | `config/discovery.yaml` attention.sources |
| 21-15 | **텐배거 리포트 개편(10-29) — 선택.** EODHD 키(21-0)를 넣으면 리포트의 일봉(`ohlcv.csv`)을 모델이 옮기지 않고 스크립트가 받고, 월봉 피보나치가 5년 이상 실제 월봉으로 그려진다(지금은 easyconomics 1년 일봉 + 장기 기준점 1개 — 5년 응답은 가운데가 잘림). 수급 지표의 FINRA 자료는 키 불필요(공개 API) | `scripts/tenbagger/levels.py`, `flow.py` |
| 21-14 | **방위 섹터·시가총액 구간(10-29 마스터 지시) — 마스터 확인 몫.** ① 방위 지도 `config/defense.yaml`의 기업·제품 대분류·방산 비중(exposure)을 한 번 훑어 빠진 회사(예: 한국 방산 — 지시 범위에 없어 넣지 않음)나 잘못 넣은 회사를 알려주기 ② EODHD 키(21-0 승인 건)를 `D:\local-only\secrets\.env`에 `EODHD_API_KEY=`로 넣으면 시가총액 구간 유니버스가 스크리너로 자동 확대(지금은 시드 + easyconomics 주간 갱신) ③ 선택: SAM.gov API 키(미 국방 계약 본문 — 지금은 국방부 사이트 자동 접속 차단으로 색인 제목만) | `config/defense.yaml`, `config/tenbagger.yaml` bands |
| 22 | 미국 거점 회의 플랫폼(테일러·윌리엄슨 카운티·웨스트라피엣·티피카누 카운티) — 오스틴은 Legistar 확인됨 | `config/us_gov/sites.yaml` |

## 리포트 이미지(2026-11-08, ADR-017) — 마스터 몫
- [ ] **Gemini 선불 크레딧 충전**: 첫 호출이 HTTP 402 "prepayment credits are depleted"(과금 없음). AI Studio(https://ai.studio/projects) → 결제에서 충전한 뒤 Chiip에 알려 주시면 `product_images.py resume`으로 이번 달 생성을 다시 엽니다. 구글 예산 한도 ₩13,000은 그대로 둡니다.
- [ ] **Pillow 설치 승인**: webp 변환·1600px·200KB 축소용(`pip install Pillow==11.0.0`). 승인 전에는 원본 형식으로 저장되고 검수에서 용량 경고.

## E. 실전 시험 (게이트 대신)

| # | 할 일 |
|---|---|
| 23 | 방법론 문서 2개를 `docs/methodology/`에 넣기 → 규칙 후보·충돌 목록 작성 요청 |
| 24 | 취재 메모 3건으로 `field-intake` 시험(F4는 원문 대신 포인터만) |
| 25 | SK하이닉스 3분기 실적(2026-10-28 오전)으로 `earnings-delta` 실전 시험 — 2분기 주장 C-20261027-001~005가 비교 기준 |
| 26 | CES 이후: 역방향 백테스트 사건 10건 선정(`reverse-backtest`) |
| 27 | (2026-10-29 펄스 제안) PDF 텍스트 추출 패키지 `pypdf` 설치 승인 여부 — 일본·해외 IR 결산 PDF(예: 富士通 2Q 요약)를 펄스가 3회차 연속 읽지 못함. 승인 시 `py -m pip install pypdf` |
| 21-30 | **Fiscal.ai 전환 뒤 정리(2026-10-30).** ① easyconomics 커넥터는 2026-11-01부터 2순위 채널이므로 연결을 유지한다(ADR-014) ② Fiscal.ai REST API 키가 있으면 `D:\local-only\secrets\.env`에 `FISCAL_API_KEY=`로 — 수집기가 시가총액·일봉을 직접 받게 바꿀 수 있다(선택, 없으면 모델이 MCP로) ③ 예약 작업 chiip-valuation-queue는 목록에 없다(지시문만 갱신) — 다시 켤지 결정 | `knowledge/methods/data_fiscal.md`, ADR-012 |
| 28 | ✅ **승인 완료(2026-11-09) — faster-whisper(로컬, PyTorch 없음) 설치, `radar/ir_audio.py`가 회사·IR 대행 사이트가 직접 올린 음성·영상만 전사(YouTube는 약관상 제외).** (2026-10-30 IR Q&A 절차) 일본·대만·홍콩 설명회 **영상 자체 전사(D등급)** 도구 승인 여부 — 예: 로컬 음성 인식 `openai-whisper`(오픈소스, 설치 시 PyTorch 포함 수 GB). 회사 사이트가 직접 배포하는 영상·음성 파일만 대상, YouTube는 약관상 내려받지 않음. 승인 전엔 영상 주소·길이만 기록 | `knowledge/methods/jp_ir_qa_procedure.md`, `tw_hk_ir_qa_procedure.md` |
| 29 | (2026-10-30 Chiip Consumer) **YouTube Data API 키(선택)** — 트레일러·MV 조회수를 수요 관심도에 더하고 싶을 때만. 아마존 관심도는 마스터 결정으로 제외(2026-10-30) — 사유는 `knowledge/methods/consumer_lens.md` | `config/consumer.yaml`, `knowledge/methods/consumer_lens.md` |
| 30 | **작업지시서 개정 요청(프로바이저 2026-10-30).** ① `scripts/notion_state.py`가 `notion_log.csv`에 오른 Chiip 생성 페이지를 SKIP하도록(오탐 하루 2회) ② 기사 소재 채택 기록 경로 — `outputs/article/pitch/log.csv` adopted 칸을 채울 방법이 없어 KPI 0/5가 빈칸을 0으로 센다 ③ 멀티플 엔진 문구 '시장이 동종보다 더 얹은 기대'를 대상이 동종보다 낮을 때 뒤집기(UCTT) ④ `scripts/proviser/quality.py` KPI 합성이 관측 수 가중이라 재발송 93건이 놓친 사건 7일 2건을 덮는다(pulse 9.72) ⑤ proviser 지시문 6-3e 발행 경로를 `publish_tenbagger.py`로 갱신하고, 정정본의 노션 본문 교체를 프로바이저 몫에 넣을지 결정 ⑥ `report_audit.py` '보강 적용' 점검이 새 양식과 충돌하고 UCTT의 v2 비교 문장을 찾지 못한다 |
| 31 | (2026-10-31 Ten-bagger) **PDF 쪽 그림 도구 승인 여부** — 글자가 그림으로 든 IR PDF(두산에너빌리티 3Q PT)를 모델이 읽으려면 poppler(`pdftoppm`) 또는 파이썬 `pypdfium2`가 필요하다. 지금은 이 PC에 없어 해당 PT를 읽지 못한다. 27번 `pypdf`는 글자 추출용이라 이 경우는 해결하지 못한다. |
| 32 | **Proviser 요청(2026-10-31).** ① Weekly Review 재설계 보고서(2026-W44)를 다시 평가해 주십시오. 재평가 전까지 Weekly 점수는 3.0에 묶입니다. ② 렌더러 개정 요청: `scripts/tenbagger/ladder.py`의 한 장 요약 배수 문장 분할, 값이 전부 미확인인 수주 표 생략, `scripts/proviser/report_audit.py`의 '확률 가중'·v2 배수 오탐 수정. ③ `discovery.quiet`는 `quiet_latest.json`이 최신값만 남겨 피팅 자료가 쌓이지 않습니다. 일자별 보관을 켜야 0단계를 넘습니다. ④ `prm-val-erp-us`는 값·출처가 비어 있습니다. Model Lab이 다모다란 공개값을 날짜와 함께 등록해야 합니다. |
| 33 | **Proviser 요청(2026-11-02).** ① 11/1 주간 사용 한도로 Model Lab 일요일 회차·Proviser가 실패했습니다. 일요일 회차가 실패하면 다음 날 보충하도록 지시문 개정을 승인해 주십시오. 지금은 다음 채택 기회가 11/8입니다. ② `scripts/proviser/report_audit.py` 개정: 의무 절에서 수급·피보나치 제외(11/1 지시), '목표주가는' 오탐 제거. 오탐이 오늘 3건 자동 점수를 낮췄습니다. ③ 기사 소재 `adopted` 칸 공백이 KPI 0으로 계산됩니다(30번 ②, Reporter 점수를 약 1.4점 낮춤). ④ `radar/portfolio.py` `due_events`가 종료 종목을 거르지 않습니다(재발). ⑤ 노션 수정 페이지가 분석 경로에 없습니다. ⑥ 정정본의 Artifact·노션 본문 교체 경로 결정(30번 ⑤, 오늘 정정 3건은 GitHub·텔레그램만 갱신). ⑦ 채널 승인: SEC XBRL frames API 연결, EDINET API 키 발급. ⑧ Weekly W44 재평가 대기(32번 ①). ⑨(2026-11-04 추가) `report_audit.py` ⑧ '보강 표시'가 최종 JSON만 읽습니다. 렌더러 `report_html.py` NOT_SOURCE가 10/30부터 '보강 적용' 줄을 출처에서 지우므로, 11/2부터 9건 연속 오탐입니다(기능은 `_model.json`에 적고 있음). `_model.json`을 읽도록 고쳐 주십시오. ⑩(2026-11-04) PUMP 대시보드: 약세 값이 현재가보다 높으면 손익비가 '0.0', 다운사이드가 '+5%'로 표시됩니다. '정의 안 됨'으로 표기해야 합니다. 같은 경우 현재가 아래에 피보나치 지지선이 없으면 지지 칸과 일봉 선이 비는데, '가장 가까운 지지: 거래 범위 최저 $6.99'처럼 다른 기준선을 보여 주는 규칙도 필요합니다. |
| 21-31 | **소비재 리테일 공식 API 무료 키(선택, 2026-11-01).** Rakuten Ichiba Ranking API, Best Buy Products API, 네이버 데이터랩 쇼핑인사이트 키를 `D:\local-only\secrets\.env`에 넣으면 판매 순위 신호를 연결한다 | `docs/channels/discovery.md` |
| 21-32 | **예약 작업 2개 재등록 필요(2026-11-02).** `chiip-valuation-queue`(cron `10 8,18 * * *`, 지시문 `docs/tasks/chiip-valuation-queue.md`)와 `chiip-focus-score`(cron `40 6 * * *`, 지시문은 앱 예약 폴더의 chiip-focus-score SKILL.md)가 앱 등록 목록에 없다. 치입이 등록하려 했으나 앱 자동 권한 판정이 거부했다. 마스터가 앱에서 등록하거나 예약 작업 생성 권한을 허용하면 된다. 없는 동안 동인 대기열 32건이 처리되지 않고 포커스 점수가 10/28에 멈춰 있다. |
| 21-33 | **공공데이터포털 관세청 활용신청(2026-11-02).** 전달받은 키가 `SERVICE_KEY_IS_NOT_REGISTERED_ERROR`(등록되지 않은 서비스키)로 거부된다. data.go.kr에서 관세청 '품목별 수출입실적' 서비스를 활용신청한 뒤 알려 주시면 한국 무역 수집기를 붙입니다. 나머지 키 4개(Census·BLS·e-Stat·ECOS)는 작동합니다. 대화창에 올린 키는 대화 기록에 남았으니 재발급을 권합니다. 재발급하면 `D:\local-only\secrets\.env`를 고칩니다. |
| 21-34 | **OpenStreetMap Overpass 사용 범위 확인(2026-11-03, 선택).** 공개 서버 지침이 상업적 이용은 자체 서버나 유료 서버를 권한다. 시설 윤곽을 시설당 30일 1회만 조회하게 해 두었다. 리포트를 유료로 판매하게 되면 자체 서버·유료 서버 또는 영상 판독 윤곽으로 바꾼다. 영상을 주는 Planetary Computer도 '평가·시험용 미리보기' 약관이라 중단될 수 있고, 업무 핵심 용도로 쓰지 말라고 적혀 있다. |
| 21-35 | **LDA.gov 키 발급 — 선택(2026-11-08).** lda.gov 전체가 한국 접속을 막는다(Akamai Access Denied). 로비 지출·쟁점은 Easyconomics 하원 LD 분기 집계로 대신 받게 연결했다(대형주 약 120개). 로비 회사 이름·법안명까지 보려면 차단 화면 Reference 번호를 붙여 data-requests@clerk.house.gov 등에 접근 허용을 요청한다. 우회하지 않는다. |
| 21-36 | **TradingView 알림 개수 한도(2026-11-05).** 신호 가격 알림 생성이 `max_primitive_alerts_count_exceeded`로 8건 모두 거부됐다(대기 46건). 쓰지 않는 알림을 정리하거나 요금제 한도를 늘려 주시면 다음 회차부터 다시 만든다. 멈춘 알림은 지우지 않았다. |
| 21-37 | **연락처 UA 넣기(2026-11-08).** 외부 요청 헤더에 박혀 있던 이메일을 코드에서 뺐다(`common.contact_ua()`). Wikimedia·Census 등은 연락처가 든 User-Agent를 요구하므로 `D:\local-only\secrets\.env`에 `CHIIP_CONTACT_UA=Chiip research <연락처 이메일 또는 URL>` 한 줄을 넣는다. 넣기 전에는 연락처 없는 UA로 나가 일부 원천이 거부할 수 있다. |
| 21-38 | **api.data.gov 무료 키(2026-11-08, 선택).** 정당별 기업 PAC 기부 수집(`radar/usgov/fec_money.py`, FEC 공개 API)이 공용 DEMO_KEY의 시간당·하루 한도에 걸려 전력·금융 PAC을 받지 못했다. https://api.data.gov/signup/ 에서 이메일로 무료 키를 받아 `D:\local-only\secrets\.env`에 `DATA_GOV_API_KEY=키`로 넣으면 다음 수집부터 쓴다 |
| 21-39 | **특허 레이더 무료 키(2026-11-08, 선택).** 한국 전자기업 특허 분쟁·등록 수집(`radar/patent_watch.py`)은 지금 키 없이 기자 페이지·미 ITC 공고·언론 색인으로 돈다. 1차 자료를 더 받으려면 `D:\local-only\secrets\.env`에 넣는다(채팅에 붙이지 않기): ① **CourtListener** courtlistener.com 가입 → 프로필 'Developer Tools'의 API 토큰 → `COURTLISTENER_TOKEN=` (미국 연방법원 특허 소송 접수) ② **USPTO Open Data Portal** data.uspto.gov 가입(USPTO.gov 계정·본인 확인) → API 키 → `USPTO_API_KEY=` (PTAB 무효심판·특허 등록) ③ **DART** `DART_API_KEY=` 값이 비어 있다(아래 2026-11-06 항목과 같은 키 — 소송등의제기 공시) ④ **KIPRIS Plus** plus.kipris.or.kr 회원가입 → 오픈API 신청 → `KIPRIS_API_KEY=` (한국 특허심판원 심판·등록, 키가 오면 공식 문서로 붙임). 키를 넣고 '특허 키 넣었다'고 하면 첫 응답으로 접속 방식을 확인한다(USPTO·CourtListener 경로는 아직 실제 응답으로 확인 전) | `config/patent_watch.yaml`, `radar/patent_watch.py` |

- **DART_API_KEY 값 입력(2026-11-06)**: SK하이닉스 DART 공시 감시를 켰지만 `D:\local-only\secrets\.env`의 `DART_API_KEY=` 값이 비어 있어 수집이 "키 없음"으로 건너뛴다. opendart.fss.or.kr에서 발급한 인증키를 그 줄에 넣으면 다음 5분 수집부터 돈다.
| 21-40 | **YouTube Data API 무료 키(2026-11-09, 선택).** JX금속처럼 결산 설명회를 YouTube 공식 IR 채널에만 올리는 회사의 새 영상 게시 탐지(`radar/pollers/yt_ir.py`, `config/yt_ir_channels.yaml`). Google Cloud 콘솔에서 'YouTube Data API v3'를 사용 설정하고 API 키를 만들어 `D:\local-only\secrets\.env`에 `YOUTUBE_API_KEY=`로 넣으면 된다. 메타데이터만 읽는다(영상·자막 내려받기는 약관·robots상 하지 않는다). 기자 경로: 설명회 음성·전사가 필요하면 회사 IR에 직접 요청. |
| 21-50 | **파이프라인 점검(11-13) — 키 2개가 막고 있음.** ① `SEC_USER_AGENT`(21-4·21-7과 같음): 11-11 14시부터 www.sec.gov가 연락처 없는 User-Agent를 403으로 막아 **SEC 최신 공시 실시간 감시(src-edgar-current)가 198회 연속 실패** 중 — `.env`에 `SEC_USER_AGENT="Chiip research <연락 이메일>"` 한 줄이면 풀린다(data.sec.gov·전문 검색은 정상) ② **FRED API 키(무료)**: fred.stlouisfed.org → 로그인/회원가입 → My Account → API Keys → 'Request API Key' → 키를 `.env`에 `FRED_API_KEY=` — 공개 CSV 주소가 응답하지 않아 **미 10년 금리·신용 스프레드·환율이 11-11 값에 멈춰** 밸류에이션 할인율이 갱신되지 않는다. 키가 들어오면 치입이 regime.py를 공식 API로 바꾼다 | `radar/pollers/edgar_current.py`, `scripts/valuation/v2/regime.py` |
| 21-51 | **한국 반도체 수출 세부(11-13) — 공공데이터포털 활용신청 1건.** data.go.kr 로그인 → 검색창에 '관세청_품목별 수출입실적' → 'Open API' 탭의 그 API → '활용신청' → 활용 목적(예: 개인 연구 — 반도체·컴퓨터 HS 품목 월별 수출 추적) 입력 후 신청 → 보통 자동 승인(1~2시간 뒤 반영). 키는 이미 `.env`의 `DATA_GO_KR_KEY`를 그대로 쓴다(새 키 아님). 승인되면 HS 8542(반도체)·8471(컴퓨터)·8523(SSD 등 저장매체) 월별을 산업부 보도자료 수치 옆에 붙인다. 관세청 10일·20일 잠정치는 공개 자동 경로가 없어(기사 경로 robots 금지, 무역통계 사이트 자동 접속 차단) 수집하지 않는다 | `radar/kr_exports.py` |
| 21-53 | **알파 발굴 엔진(2026-11-15, ADR-043) — 마스터 결정·가입 7건.** ① **Google News RSS**: news.google.com robots.txt가 /rss를 모든 수집기에 금지하고 ClaudeBot을 전면 차단한다(2026-11-15 확인). 새 채널은 쓰지 않았다. 기존 파이프라인(src-*-gn 원천·attention.py 관심도 등)에서 계속 쓸지 정해 주십시오. ② **HKEXnews**: HKEX 이용약관 5조가 서면 허락 없는 데이터 마이닝·스크래핑·프로그램 접근을 금지한다(조사 C 원문 확인). 기존 `radar/pollers/cn_hk_disclosure.py`(홍콩 원문 공시)를 멈출지, HKEX(info@hkex.com.hk)에 서면 허락을 구할지 정해 주십시오. 새 홍콩 사유화 채널은 넣지 않았다. ③ **EDINET API 키**(21-46과 같음): 일본 행동주의(大量保有 重要提案行為)·제3자 TOB 채널이 키를 기다린다. ④ **data.go.kr '금융위원회_주식시세정보' 활용신청**: 지금 키로는 403이다. 승인되면 한국 전 종목 일봉으로 국장 테마 동반 상승 군집(상관 네트워크)을 붙인다. ⑤ **KRX Open API 키**(21-7 ①과 같음). ⑥ ~~SPAC 기저율 재현 불가~~ → **해결(2026-11-15, ADR-044)**: 커밋본 history.csv로는 재현됐다 — 작업 트리가 2026-11-14 다른 회차에 덮어쓰여 시세 열을 잃었던 것을 '재현 불가'로 잘못 적었다. Fiscal.ai로 509행을 다시 받아(CIK 일치 255 + 티커 52) 스팩만·생존 편향 보정·$10/종결가 두 기준으로 재계산했다(`py scripts/tenbagger/spac_history.py rates`). 마스터 몫 없음. ⑦ **KRX 투자경고 목록**(open.krx.co.kr — robots 허용, 거래소 법적고지상 무단 재배포 금지): 국장 테마 과열 판정의 내부 표지로만 쓰고 목록은 다시 싣지 않는다 — 이 쓰임이 괜찮은지 확인해 주십시오. | `knowledge/methods/discovery_engine.md` §5, `config/discovery_channels.yaml` |
| 21-60 | **USITC DataWeb 토큰(선택, 2026-11-21)** — 미국 수입 나라별 비중은 Census API로 이미 돈다(`radar/trade_share.py`). 관세액·통관 항구·특혜 프로그램까지 보려면 ① dataweb.usitc.gov 무료 계정(Login.gov 연결) ② API 탭 Generate Token(6개월 유효) ③ `D:\local-only\secrets\.env`에 `USITC_DATAWEB_TOKEN=` ④ DataWeb 화면에서 질의를 저장(이름 예 `ramen_kr_share`). 그 뒤 `py radar/usitc_dataweb.py --run <이름>`. | `knowledge/methods/usitc_dataweb.md` |
| 21-61 | **Flow 대체 시세 무료 키(2026-11-22, 선택이지만 권장)** — TradingView 한도 때 Easyconomics 다음 단계. ① api.tiingo.com 무료 가입(개인·내부 사용) → API 토큰 ② twelvedata.com 무료 Basic 가입 → API 키 ③ `D:\local-only\secrets\.env`에 `TIINGO_API_KEY=`·`TWELVEDATA_API_KEY=`. 키가 생기면 `py radar/markets/sector_flow.py --api`가 바로 쓴다. | `radar/markets/sector_flow.py` |
| 21-65 | **나쁜양파(BadOnion) MCP 연결(선택, 2026-11-23)** — DDR5 RDIMM 현물·계약가 그래프(`radar/rdimm_spot.py`)는 지금 Badonions 채널 주간 글의 숫자와 그림 판독으로 만든다(과거 이력·계약가는 판독값, 오차 수십 달러). badonion.co.kr이 안내하는 Claude용 MCP(`badonion.co.kr/mcp-guide`)를 앱 커넥터에 연결해 주시면 판독 대신 원값을 받게 바꾼다. 사이트는 robots.txt가 Claude 수집기를 막아 Chiip이 안내 페이지를 직접 열지 않았다 — 이용 조건(유료 여부·재사용 범위)은 마스터 확인 필요. | 선택 |
| 21-67 | **파이프라인 점검 결정 3건(2026-11-24 점검).** ① 앱 예약 작업의 모델·주기 — 사용 한도(11/23 주간, 11/24 Fable — 둘 다 16:00 재개)로 판단 기능 (Pulse·Ten-bagger·Analysis·Valuation Queue·Industry)이 함께 멈춘다. Pulse 앱 회차 7일 729번 중 89%가 발송 없이 끝난다. ㉠ 일부 작업(Ten-bagger 30분·Pulse 10분)의 모델을 바꾼다 ㉡ Pulse 앱 간격을 늘리고 긴급 자료는 문턱이 띄운다(2026-10-31 '항상 켜 둔다' 지시 변경) ㉢ 유지 — 중 선택. ② 평가기 재잠금 `py radar/verifier_lock.py --relock "11/20 지시 ①를 쓰지 않는 펄스 머리줄 양식 반영"`. ③ CLAUDE.md 12,239자 — 시험 상한 12,000자(`test_claude_md_stays_common_only`) | `docs/audit/20261124_pipeline_audit.md` 5절 |

- [ ] (2026-11-24) Consumer Trends 판매 채널 키 — Jungle Scout API(Suite·Pro 구독, 키 이름+키 → JUNGLESCOUT_KEY_NAME·JUNGLESCOUT_API_KEY), FastMoss OpenAPI(콘솔 /profile/api/apisecrets의 client_secret → FASTMOSS_API_KEY, 호출당 $0.01부터), TickerTrends(TICKERTRENDS_API_KEY, 기존). 모두 D:\local-only\secrets\.env. Viral Launch는 공개 API 확인 못 함 → 화면에서 내보낸 CSV를 radar/drop/viral_launch/에 넣기. 키 발급 때 약관 재확인. radar/consumer_market.py
- [ ] (2026-12-01) 한국 전 종목 일별 시세 — 공공데이터포털(data.go.kr) '금융위원회_주식시세정보'(GetStockSecuritiesInfoService) 활용신청. 키(DATA_GO_KR_KEY)는 있으나 이 API는 승인 전이라 403. 승인되면 Chiip Spotlight(radar/spotlight.py)가 한국 거래량 급증을 자동으로 본다(주 1회 재시도, 다른 설정 필요 없음).
- [ ] **Legistar Web API 토큰(선택, 2026-12-08)** — `webapi.legistar.com`이 모든 시 클라이언트에 403(Access Denied)을 돌려 오스틴 시의회 안건 수집(`src-legistar`)을 멈췄다. 차단은 우회하지 않는다. 오스틴 시(City Clerk) 또는 Granicus에 Legistar Web API 토큰을 신청해 받으면 `D:\local-only\secrets\.env`에 이름 `LEGISTAR_AUSTIN_TOKEN`으로 값을 넣고, `config/us_gov/sites.yaml` austintexas 줄에 토큰 칸(값은 위 환경 변수 이름)을 더한 뒤 `blocked`를 지우면 다시 돈다.

## 로그미(ログミーFinance) 로그인 세션 넣기 (2026-12-13 — 애니칼라 등 일본 상장사 결산설명회 잠긴 질의응답 구간)
- [ ] 브라우저에서 https://finance.logmi.jp/signin 에 구글 계정으로 로그인 → F12(개발자 도구) → Application → Cookies → https://finance.logmi.jp → `finance_session_id` 값 복사
- [ ] PowerShell에서 `py radar/login_fetch.py --set logmi` 실행 → 값 붙여 넣기(화면에 안 보임) → "열림(로그인 확인)"이 나오면 끝. 세션이 만료되면 개인 텔레그램으로 다시 하라는 알림이 옵니다.
