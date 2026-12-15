---
name: tenbagger-card
description: 텐배거(10배) 후보 발굴·카드·가상 추적(§21.14 3대 산출물 ③). 병목→해결 기술→작은 공급사 경로와 정량 요인 선별로 AI 하드웨어 밸류체인 중소형주를 찾고, 10배 경로 숫자·가격 내포 기대·킬 조건을 카드로 쓴 뒤 watch.csv에 등록일 가격과 함께 올린다. 예약 작업(주 1회) 또는 마스터 요청 시. 연구 후보이지 매수 권유 아님.
argument-hint: "[발굴 | 카드 <회사> | 점검]"
---

운영 규칙: `docs/channels/discovery.md`를 먼저 읽는다.

# tenbagger-card — 텐배거 후보 (ADR-010 §5, config/tenbagger.yaml)
## 발굴 (주 1회)
- 경로 A 병목(치입 엣지): 최근 `bottleneck-scan`·페어북·카드·학회에서 해소가 필요한 병목 → 해결 기술 → 그 기술의 **작은 공급사**(시가총액 구간 `universe.market_cap`). 양산 엔지니어 관점으로 "정말 그 회사 기술이 병목을 푸나"를 먼저 검증(금지표: 신기술 발표→경쟁우위, 샘플 출하→양산 성공).
- 경로 B 정량: `factors` 점수 상위(가격·재무 데이터 확보 후). 미국은 `knowledge/models/fundamentals/us/` 재무 이력으로 FCF 수익률·수익성 계산 가능.
- 주당 신규 후보 최대 2개. 억지로 채우지 않는다.

## 카드 (`knowledge/models/tenbagger/cards/TB-YYYYMMDD-NN.md`, 템플릿 `_template.md`)
- 10배 경로를 숫자로: TAM × 점유율 × 마진 → 5년 이익 → 출구 배수(등록부 id) → 내포 시가총액 / 현재. 10배에 필요한 가정과 그 확률(판단).
- 가격 내포 기대: 지금 주가가 이미 가정하는 성장(역DCF).
- **구루 교차 점검**(2026-11-21 마스터 지시, `knowledge/methods/tenbagger_playbook.md`): `py scripts/tenbagger/playbook.py <회사 id>`로 10배 산술·ROIC·재투자율·2년 뒤 EPS 변화·유동성 국면을 먼저 뽑고, 머리말 `playbook:` 칸에 여섯 관점(성장 여지·해자와 자본수익률·재투자 복리·사람과 문화·변화의 방향·5배 경로)을 통과·미달·미확인 + 이유 + 근거로 적는다. 가장 약한 관점(dissent)과 보유 규율(투자 논리 지표 2개 이상)도 적고 `py scripts/tenbagger/playbook.py --check <카드>`로 확인한다. 모르면 미확인 — 미확인은 통과가 아니다. 비중·금액은 쓰지 않는다.
- 킬 조건 2~4개(측정 가능), 다음 카탈리스트, 반대 검증(`red-team`), 부가가치 원천.
- `prediction-log`에 측정 가능한 중간 예측 1개 이상 등록(owner 치입, origin 카드 id).

## 가상 추적 (`knowledge/models/tenbagger/watch.csv`)
- 등록 시 가격·날짜·시가총액(공개 시세, 출처 기록. 모르면 '미확인'으로 두고 다음 점검 때 채움). 행은 지우지 않는다.
- 월 1회 점검 때 `py scripts/tenbagger/playbook.py --drawdowns` — 고점 대비 −50% 이상 종목은 **재심사**(제외가 아니다): 킬 조건과 투자 논리 지표를 1차 자료로 다시 확인해 지표가 살아 있으면 유지, 죽었으면 종료. 가격만으로 종료하지 않는다.
- 월 1회 점검: 킬 조건 충족 → status 종료 + close_reason. 1·3·5년 성과를 기준지수 대비로 — 성적표이자 요인 가중치 피팅 재료(`model-lab`).

## 알파 점수 (마스터 지시 2026-10-28, `config/alpha.yaml`) — '텐배거 가능성' 10점
- 뜻: 실제 10배가 아니라 **그만큼 알파(초과수익)가 큰 종목**. 5.0 이상 종목만 어닝 캘린더 텔레그램에 실린다(`radar/markets/earnings_calendar.py`).
- 요소(0~10, 상방 한 방향): upside(상방 여지) · gap(가격 내포 기대가 낮음) · bottleneck(병목 노출, 치입 엣지) · asymmetry(작은 규모·낮은 커버리지·카탈리스트). 정의는 `config/alpha.yaml` components.
- 주 1회(토요일) **전 종목 재산정**: 대상 = `config/earnings_watch.yaml`의 valuation universe + extra + `master_stocks`(마스터 노션 Stocks) + `watch.csv` 추적 종목 + **`config/discovery.yaml`의 TradingView 테마 종목(2026-10-31 마스터 지시 — 한 회차에 점수가 없는 종목부터 50개까지)** + **섹터 순환 후보(`knowledge/models/discovery/rotation_candidates.json`, 2026-11-13 — 판단 카드가 있는 종목 먼저, 회차당 10개까지, edge_struct 줄을 함께)**. 바뀐 종목만 `knowledge/models/alpha/judgments/YYYYMMDD.csv`에 쓴다(열 id,component,score,reason,evidence — 날짜 파일이 여러 개면 종목·요소별 최신 판단을 씀).
- 노션 Stocks에 새 종목 페이지가 생겼으면 `earnings_watch.yaml` extra·master_stocks에 추가하고 점수를 매긴다.
- reason 한 문장, evidence는 URL·카드 id·파일 경로. 근거가 약하면 4~6점과 '근거 약함'. 공개 자료만(local-only·필드 인텔·Informations 채널체크 금지).
- 내러티브(마스터 지시 2026-10-28): 5.0 이상 종목은 스킬 narrative-premium으로 `knowledge/narratives/companies/<id>.md`를 쓴다(멀티플 프리미엄을 정하는 섹터·기업 내러티브, 단계·과밀, IB 커버리지 흐름, 커뮤니티 논조). 30일 이내 파일이 있으면 그 `alpha_effect`(gap·upside 보정 제안)를 판정에 반영하고 이유에 '내러티브: 단계'를 붙인다 — 과밀·컨센서스면 gap을 낮추고, 태동·확산 + 숫자 전환 직전이면 높인다.
- **IB 종합 렌즈(마스터 지시 2026-12-11, `knowledge/narratives/lens_ib_composite.md`) — 병목·상방·괴리는 MS·GS·JPM·BofA·WF·Citi·TD Cowen·Bernstein·Nomura·MUFG·SemiAnalysis의 사고 틀을 하나로 종합해 판단한다(IB1~IB5: 세 틀 이상 + 물건 증거여야 병목 7점 이상, FCF 전환 없는 상방 −1, 다수 하우스가 이미 민 논지 gap −1, 이견은 보수 쪽). 아래 SA 원리는 그 한 축이다. 이유에는 `IB1(SA·JPM): …`처럼 적는다.**
- **SemiAnalysis 렌즈(한 축, 마스터 지시 2026-10-28, `knowledge/narratives/lens_semianalysis.md`) — 모든 판단에 적용:** upside는 '시스템 출하 × 시스템당 콘텐츠 × 가격'으로 바꿀 수 있어야 하고(L1, 못 바꾸면 ≤5), 모델·소프트웨어 변화가 콘텐츠를 늘리는지 본다(L6), 차입·자본 투입으로 용량을 파는 쪽은 −1(L7). bottleneck은 지금·다음 결속 병목 보유가 높고 해소 쪽 병목은 −1(L2), 고객 TCO를 낮추는 제품은 가산(L3). gap은 시장 통념과 바텀업 숫자의 차이(L5) — SA가 이미 공개적으로 민 논지는 −1(크라우딩). 근거가 주장뿐이면 '근거 약함'(L4). reason 끝에 적용 원리를 `SA L2:` 처럼 붙인다. SA 무료 글은 `radar/inbox`의 rw-semianalysis 항목(제목·부제)으로 매주 확인하고, 렌즈 '현재 적용' 절을 갱신한다. 유료 본문은 쓰지 않는다.
- **구조적 우위 edge_struct — 그림자 요소**(마스터 지시 2026-11-13 종목 범위 확대 3단계, ADR-028): AI 밸류체인 밖 섹터 종목(`py scripts/sectors/sector_map.py <id>`가 AI 밸류체인이 아닌 섹터)을 판단할 때는 bottleneck 줄에 더해 `edge_struct` 줄을 하나 더 쓴다 — 그 섹터 판단 틀(`knowledge/methods/sector_lenses/<틀>.md`, README 표)의 7번 질문 '동종보다 나은 숫자 1~2개'와 지속 이유로 README의 edge 기준(0~10)에 맞춰 매긴다. reason에 '틀 <이름>: 우위 숫자'를 붙이고 evidence는 1차 출처 URL. **2026-12-15부터 알파 합산이 edge_struct를 쓴다**(마스터 지시 "알파 대상을 전(全) 섹터로 확장하라", ADR-056): AI 밖 섹터는 병목 칸에 구조적 우위(섹터 판단 틀 카드 → 이 edge_struct 줄 → 없으면 병목 대체)가 들어간다(`scripts/alpha/score.py sector_neutral`). 그래서 AI 밖 종목은 edge_struct 줄을 빠뜨리지 않는다 — 빠지면 반도체식 병목 점수가 그대로 남아 구조적으로 낮게 나온다. 섹터를 이유로 '알파 대상 아님'이라고 판단하지 않는다(전 섹터가 대상).
- 끝나면 `py scripts/alpha/score.py --finalize` → `py scripts/alpha/sector_shadow.py`(그림자 기록, 날짜마다 한 번). 알파 점수는 매수 의견이 아니다.
- **알파 v2 병행 기록(ADR-016, 2026-11-07 마스터 승인):** `--finalize`가 `scripts/alpha/v2.py --run`도 돌린다 — 정량 요인 9블록(가치·품질·투자·리비전·가격·발견 여지·위험·관심·밸류 엔진)의 사전 점수 Q에 위 판단을 반만(λ 0.5, ±1σ 상한) 덧씌워 10·Φ(z)로 낸다. 판단은 **근거 URL이 있어야** v2에 들어간다. '판단 충돌'(|J − Q| > 1.5)이 뜬 종목은 red-team에 넘기고 reason에 정량과 다른 이유를 적는다. 2026-11-21까지는 게이트가 v1 그대로이고, 그날 `py scripts/alpha/v2.py --compare`로 마스터에게 전환 여부를 묻는다.

## 경계
- invest 모드: local-only·필드 인텔 사용 금지, 목표주가·매수 의견 없음. 끝에 "공개 자료 기반 분석이며 투자 권유가 아님". 결정은 마스터.
- 텐배거는 기저율이 낮다 — 성과는 일화가 아니라 기저율 대비로 말한다.
