# chiip-consumer-board — 소비 트렌드 보드 주간 갱신 (마스터 지시 2026-11-15 "주간 갱신 설정")

매주 일요일 09:00 KST(2026-11-15 마스터 지시로 토요일 09:30에서 변경). 대시보드 https://claude.ai/artifact/N2m2yXnCF1Us7owpj6Qcpk (비공개, Data 유형)의 고정 자료 파일 3개를 최신 수집분으로 바꾼다.
**2026-12-13 마스터 지시("매주 업데이트하면 텔레그램 피드로 보내라 했는데 12월 12일(토)에는 왜 안 보냈는가? 문제를 해결하고 시스템에 반영하라"):** 절차 10번(노션 기록·텔레그램 링크 피드)은 **필수**다 — 예약 지시문의 '절차 1~9 · 텔레그램으로 보내지 않는다'는 옛 문구이고 10번이 우선한다. 12-06·12-13 판이 이 문구 때문에 피드 없이 끝났다. 안전망: radar/consumer_feed_guard.py(run_hourly 1시간)가 보드 생성 2시간 뒤에도 안 보냈으면 텔레그램 한 통을 보낸다(노션은 이 작업이나 catchup이 채운다).

수집은 run_hourly가 이미 한다(radar/consumer_macro.py 6시간·radar/consumer_discovery.py 하루 1회). 이 작업은 보드를 다시 만들고 올리기만 한다 — 해석·텔레그램 발송 없음.

## 지표 발표 즉시 갱신 (2026-12-18 마스터 지시 "Consumer Trends 대시보드에서 CPI, PPI, Retail Sales, PCE 등 지표가 업데이트되는 즉시 대시보드에 업데이트하는 명령을 Chiip Consumer Trends 기능에 넣어줘")
주간 회차를 기다리지 않는다. 흐름:
1. 감지(결정론, 10분마다): `radar/pollers/price_release.py`가 FRED 최신 달을 본다 — CPI(CPIAUCSL)·PPI(PPIFIS)·소매판매(RSAFS)·PCE(PCEPI, BEA 개인소득·지출 — PCE 물가·근원·명목 지출이 한 발표). 각국 CPI는 `radar/cpi_world.py`.
2. 새 달이면 즉시: 소비 통계 전부 다시 받기(`consumer_macro.run`) → 보드 md·board.json(`trends_board.py`) → 개인 봇 한 통(CPI·PPI·PCE 전체·근원, 소매·PCE 지출) → `radar/consumer_dash.py` 대기 표시.
3. 대시보드 올리기(모델, Artifact 도구가 있는 앱 예약 회차): 다음 Pulse 회차(주중 10분·주말 1시간)가 펄스 파일 `consumer_dash.due`를 보고 `docs/tasks/chiip-pulse.md` 2-7h대로 heat·series·discovery·cpiworld 자료 파일을 바꾸고 `py radar/consumer_dash.py --done`. 실패하면 --done 하지 않아 다음 회차가 다시 한다.
4. 이 주간 작업이 돌 때 `py radar/consumer_dash.py`가 due이면 절차 2~6이 그 몫까지 한 번에 처리하므로 끝에 `--done`도 부른다.
지표를 더 붙일 때: `config/consumer_trends.yaml` us 목록에 FRED 시계열(물가는 cat: price)을 넣고, 발표 감지가 필요하면 `price_release.SERIES`에 대표 시계열 하나를 넣는다(처음 실행은 기준만 잡는다).

## 절차
1. 저장소 `C:\Users\석진\chiip`에서 `py scripts/consumer/trends_board.py` → `outputs/consumer/trends_<오늘>.md`.
2. `py scripts/consumer/board_export.py <스크래치 폴더>\ctrend_dash` → heat.json · series.json · discovery.json · cpiworld.json(각국 CPI, radar/cpi_world.py — 2026-12-13).
3. Artifact `action: "read"`로 위 대시보드를 먼저 읽는다(읽지 않은 대시보드에는 올리기가 거부된다).
4. 세 파일을 각각 Artifact `publish`(`url` = 위 대시보드, `asset: true`, `file_path` 한 개씩 — JSON은 한 번에 하나)로 올리고 새 `/_blob/…` 주소를 받는다.
5. ArtifactData로 `datasets/heat`·`datasets/series`·`datasets/discovery`·`datasets/cpiworld`를 `get`해 버전과 옛 blob 주소를 본 뒤, `batch` `update`(각 `if_version`)로 `source.url`만 새 주소로 바꾸고 `updated: {at: <UTC ISO 지금>, by: "Chiip chiip-consumer-board"}`, `edit: {via: "claude", at: <같은 시각>}`을 쓴다. `source`의 다른 칸·페이지(`files/index.html`)는 건드리지 않는다.
6. 옛 blob은 Artifact `delete`(`url` + `path` = 옛 id)로 지운다 — 방금 바꾼 세 개만, 이 작업이 올렸던 것만.
7. `data/users/me` 의 `check`를 읽는다. `failed`이거나 `runs`가 있으면 무엇이 틀렸는지 보고에 적는다(페이지 코드는 고치지 않는다 — 마스터에게 보고).
8. `outputs/consumer/trends_<오늘>.md`와 `knowledge/models/consumer_trends/` 변경분만 커밋·푸시(한국어 메시지, 다른 파일은 건드리지 않는다. --force·--no-verify 금지).
9. 보고: 문턱 업종 수·이름, 상향식 경보 수, 원천 오류(macro_latest.json·discovery_latest.json의 errors). 바뀐 것이 없으면 한 줄.
10. **노션 기록·텔레그램 링크 피드**(2026-12-07 마스터 지시 "Consumer Trends는 왜 노션에도 기록이 안 돼 있고, html 링크를 텔레그램 피드로 안 보내 주는가?" — 위 '해석·텔레그램 발송 없음'을 대신한다): `py scripts/consumer/publish_trends.py --prep` → 노션 커넥터(notion-create-pages)로 `parent`(Weekly 페이지) 아래 `title` 하위 페이지를 만들고 `body` 파일 내용을 본문으로 넣는다(`existing_page`가 있으면 그 페이지를 갱신). 성공하면 `--notion <페이지 URL>`, 실패하면 `--notion-fail "<이유>"`. 그다음 `--send` — 개인 봇 한 통(문턱 업종 요약 + 대시보드 링크 + 노션 링크). 같은 날짜 판은 한 번만 보낸다.

## 경계
- 수집기·설정·페이지를 고치지 않는다. 숫자를 지어내지 않는다 — 원천 오류면 그대로 보고.
- 공개 자료 기반 분석이며 투자 권유가 아님.

- **디자인**(2026-12-13 마스터 지시 "Consumer Report도 디자인을 알록달록 꾸며 직관적이게 보이도록 하라"): 대시보드 페이지(files/index.html, 대시보드 저장소)를 색 중심으로 바꿨다 — 무지개 그라데이션 머리띠와 머리 수치 4개(문턱 업종·▲·▼·새 단서), 절마다 고유 색 띠, 문턱 업종은 빨강▲·파랑▼ 카드, 원천 선택은 색 칩, 유럽 격자는 색 진하기 열지도, 새로 뜨는 것은 원천 색 띠 카드, 추이는 초록 면 그래프. 모바일(600px 이하)은 따로 줄인다. 주간 갱신은 datasets의 source.url만 바꾸고 페이지는 건드리지 않는다.
- **상승 먼저**(2026-12-13 마스터 지시 "왜 하락 가속화된 종목을 문턱을 넘은 업종으로 제시하고 노출 종목을 제시하는 거야? 투자자 입장에서는 상승이 가속화된 종목을 알고 싶어 하지 않을까?" → "지금 고쳐"): '문턱을 넘은 업종' 한 덩어리를 ▲ 상승 가속(두 조건 모두, 관심 후보) → ▲ 상승 근접(하나만 넘고 다른 하나도 플러스, 모자란 조건 표시) → ▼ 하락 가속(위험 점검, 노출 종목 = 실적 하향 위험 점검)으로 나눴다. 보드 md(trends_board.near)·텔레그램 피드·노션 제목(publish_trends)·대시보드 페이지(calc near) 모두 같은 순서. 물가 지표는 업종 판매가 아니라 세 목록에서 뺀다.
