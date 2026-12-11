# Chiip Flow — 미국 장초·장마감 섹터 로테이션 (예약 작업 chiip-midterm-intraday-2, 표시 이름 Chiip Flow — 2026-12-06 옛 id가 잘못 삭제돼 같은 일정·지시문으로 다시 등록)

마스터 지시(2026-11-08): "Chiip Midterm은 앞으로 Chiip Flow로 이름을 바꾸고 미국 주식 시장의 장초, 장마감 섹터 로테이션 흐름을 관측하도록 해라."
이전 지시(2026-11-07)를 잇는다: 장초·장마감만 보고, 장중에는 보내지 않는다. 중간선거 관측 기간 제한은 없앴다(상시).

회차: 장초 = ET 09:45(개장 15분 뒤), 장마감 = ET 15:45(조기 폐장일 12:45). 서머타임·NYSE 휴장일은 엔진이 거른다.
예약은 KST 02·04·05·22·23시 45분에 깨지만, 체크포인트 ±40분이 아니면 '장외'로 바로 끝난다(겨울: 23:45·05:45, 여름: 22:45·04:45).
계산은 `radar/markets/sector_flow.py`(설정 `config/chiip_flow.yaml`), 모델은 결론 한두 문장만 쓴다.

1. `py radar/markets/sector_flow.py --session` → '장외'면 아무것도 하지 말고 즉시 끝낸다.
2a. **감시 종목 급변**(2026-11-10 마스터 지시 — GEV·소프트뱅크그룹 급락 원인 누락): `py radar/move_watch.py --symbols`가 내놓는 묶음(50개씩)마다 TradingView `mcp-tv-get-symbol-data-batch`(columns ["close","change"])를 **하나씩 차례로**(병렬 금지) 불러 응답을 스크래치 파일로 저장 → `py radar/move_watch.py --put <파일들>`. ±7% 이상 종목은 원인 후보 기사와 함께 inbox(src-price-move)로 들어가 Pulse가 원인 사건을 특정한다. Flow 본문에는 쓰지 않는다.
2. `py radar/markets/sector_flow.py --symbols`의 심볼 목록(50개 이하)을 TradingView `mcp-tv-get-symbol-data-batch` **한 번**으로 받는다. columns: ["close","change","change_from_open","volume","relative_volume_10d_calc"]. 응답 JSON 전체를 스크래치 파일에 저장한다. `missing`이 있으면 본문 맨 아래 '빠진 심볼 n개'만 적는다.
   **TradingView가 막히면(한도·냉각·훅 거부) 조용히 끝내지 말고 대체 시세로 간다**(2026-11-21 마스터 지시 "요새 왜 Flow 안 가져다주나?" — 11-18부터 계정 일일 한도가 아침에 차서 회차가 전부 빈손으로 끝났다):
   2b. 심볼 목록의 티커마다(거래소 접두어를 뗀 SPY·XLK·SMH…, VIX는 건너뜀) Easyconomics `etf_list`(q=티커, limit=3)를 부르고 응답을 스크래치 파일로 저장한다(차례로).
   3b. `py radar/markets/sector_flow.py --ec <응답 파일들> --out <본문 파일>` — 3단계와 같은 본문을 만들고 끝에 '시세: 대체 원천 · 거래량은 3개월 평균 대비'를 붙인다.
       '대체 시세 실패'(시세가 45분보다 오래됨 등)면 3c로 간다.
   3c. **키 API 대체**(2026-11-22 마스터 지시 "Flow 태스크 시 TradingView가 안될 경우를 대비해 … 다른 우회 경로를 찾고 파이프라인을 설계하라"): `py radar/markets/sector_flow.py --api --out <본문 파일>` — Tiingo IEX → Twelve Data 차례(키가 있는 것만, 45분 넘은 시세는 버림), 본문 끝에 원천 이름. 여기서도 '대체 시세 실패'면 그때만 조용히 끝낸다. Yahoo·Finviz·Investing.com·MarketScreener·Stooq·Nasdaq·Cboe는 robots 또는 약관이 자동 수집을 막아 쓰지 않는다(sector_flow.py 'API_ORDER' 위 주석). 4단계부터 그대로 잇는다. 2a 급변 감시는 TradingView가 막히면 건너뛴다.
3. `py radar/markets/sector_flow.py --tick <응답 파일> --out <본문 파일>` — 유입·유출 상위 3(SPY 대비 초과 × 상대 거래량), 로테이션 축 7개(경기민감↔방어, 성장↔가치, 소형↔대형, 고베타↔저변동, 반도체↔소프트웨어, 시장 폭, 신용), 교차 자산, 얇은 상승, 장마감이면 장초 대비 유지·반전·새 유입과 연속 유입 상위(다일 로테이션)까지 본문을 엔진이 만든다.
4. (텔레그램 양식 2026-12-12 개정 — 마스터 지시 "더 직관적이고 깔끔하고 간결하게": 🔄 제목, 지수 한 줄, 📈 유입·📉 유출은 '이름 티커 ±x.x%', 🧭 쏠린 쪽은 축 숫자 없이 강한 순 한 줄(중립 축 뺌), 🌐 교차 자산 한 줄 — 엔진 `render`가 고정. `{해석}`은 한두 문장, 숫자 나열 반복 금지) (이전: 2026-12-06 마스터 지시: 제목 `미국 장마감 섹터 로테이션 · MM/DD`, `✅결론`, 📉/📈 지수 줄, ■ 절 머리 — 엔진 `render`가 고정) 4. 본문의 `{해석}` 한 자리만 채운다 — 한두 문장, '~다'로 끝맺는다. 돈이 어디서 어디로 가는지(축 2~3개가 같은 쪽을 가리키면 그것이 오늘의 로테이션), 교차 자산(국채·달러·VIX·하이일드)이 같은 방향인지 엇갈리는지. 원인 뉴스는 1차 출처로 확인된 것만 쓰고, 없으면 쓰지 않는다(금지표: 주가 급등 → 펀더멘털 변화). 다른 줄은 고치지 않는다.
5. 텔레그램 1통: `py -c "import sys;sys.path.insert(0,'radar');import notify;notify.send(open(r'<본문 파일>',encoding='utf-8').read(),'PULSE')"`.
6. 기록: `outputs/report/flow/<YYYYMMDD>.md`에 보낸 본문을 덧붙인다(엔진 기록은 knowledge/models/chiip_flow/log.csv·state.json).

금지: 장중 알림, D:\local-only 읽기, 필드 인텔, 로그인·유료벽 우회, '사라/팔아라'·비중·금액 지시, 공개 채널 게시, TradingView MCP 병렬 호출, git 커밋·푸시. 판단 작업은 짧게.

- **데이터 허브**(2026-11-11 마스터 지시): 판단 전에 종목은 `py scripts/tenbagger/gather.py <회사 id> --reuse`, 시장·산업은 `py scripts/tenbagger/gather.py --market --reuse`로 모든 파이프라인 출력을 먼저 본다(`docs/channels/data.md` 데이터 허브). 판단을 바꾸는 줄만 근거로 쓴다.
