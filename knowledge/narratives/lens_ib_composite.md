---
id: lens-ib-composite
as_of: 2026-12-11
summary: 알파 점수의 병목 노출·상방 여지·기대 괴리 판단은 글로벌 IB 리서치 하우스와 SemiAnalysis의 의사결정·논리·사고 체계를 하나로 종합한 모델로 한다(마스터 지시 2026-12-11). SemiAnalysis 단독 렌즈(lens_semianalysis.md, 2026-10-28)를 대체하고, 그 일곱 원리는 이 모델의 한 축으로 남는다.
used_by: [config/alpha.yaml lens, .claude/skills/tenbagger-card '알파 점수', .claude/skills/narrative-premium, scripts/valuation/v2/alpha_watch.py CAUSES]
---
# IB 종합 렌즈 — 알파 점수의 판단 모델

> 마스터 지시(2026-12-11): "병목과 상방 여지는 SemiAnalysis 렌즈만 쓰는 게 아니라 Morgan Stanley, Goldman Sachs, J.P. Morgan, Bank of America, Wells Fargo, Citi, TD Cowen, Bernstein, Nomura, MUFG 등 글로벌 IB 리서치 하우스들의 의사결정과 논리 및 사고 체계를 모두 종합한 하나의 모델로 판단하도록 하라."
>
> 근거 범위: 노션 IB Report 라이브러리(라이선스 원문 — 자기 말 요지만, 문장 복제 금지), 하우스들의 공개 리서치 방법 설명·공개 보도, SemiAnalysis 공개 제목·제품 설명. 채널체크 결론은 쓰지 않는다(CLAUDE.md). 아래 '하우스별 틀'은 각 하우스 리서치에서 반복되는 판단 방식을 Chiip이 정리한 것이며 하우스의 공식 방법론 문서가 아니다 — 하우스 단정 표현 금지.

## 1. 하우스별 사고 틀 (Chiip 정리, 가설)
| 하우스 | 판단을 움직이는 핵심 질문 | 주로 쓰는 요소 |
|---|---|---|
| Morgan Stanley | 수요·공급 바텀업 TAM과 강세·기본·약세 확률 비대칭(risk-reward) | upside·asymmetry |
| Goldman Sachs | 추정치 리비전 방향과 사이클 위치, 수급 타이트니스 | gap·bottleneck |
| J.P. Morgan | 고객 CAPEX → 부품 물량(CoWoS·HBM·광) 유닛 모델, 실적 델타 | upside·bottleneck |
| Bank of America | 마진·FCF 전환과 CAPEX 사이클, 포지셔닝 | upside(질) |
| Wells Fargo | 하이퍼스케일러 CAPEX 추적과 데이터센터 지출 배분 | upside |
| Citi | 카탈리스트 일정·가격(ASP) 방향, 이벤트 기반 | gap |
| TD Cowen | 공급망 수급 논리(채널체크 결론은 Chiip이 쓰지 않음) | bottleneck |
| Bernstein | 장기 구조 경제성·원가 곡선·점유율, 통념 반대 밸류에이션 | bottleneck(지속성)·gap |
| Nomura | 아시아 공급망·일본 장비·소재 수주 데이터 | bottleneck |
| MUFG | 신용·자금 조달·재무 건전성, 인프라 금융 | upside(하방) |
| SemiAnalysis | 결속 병목과 이동, TCO 승자, 바텀업 공급망 숫자(lens_semianalysis.md L1~L7) | bottleneck·upside |

## 2. 종합 규칙 (점수 산정)
- **IB1 병목(bottleneck):** 결속 병목 보유 여부를 SA(L2)·JPM 유닛 모델·Nomura 수주 데이터·GS 수급으로 함께 본다. 하나의 틀만 병목이라 하면 최대 6점, 세 틀 이상이 같은 병목을 가리키고 서류·물건 증거(수주·출하·CAPEX 배분)가 있을 때 7점 이상. Bernstein식 지속성 검토 — 2년 안에 공급이 따라잡는 병목은 −1.
- **IB2 상방(upside):** '시스템 출하 × 콘텐츠 × 가격'(SA L1·JPM·WF)으로 숫자를 만들고, MS식 강세·약세 비대칭과 BofA식 마진·FCF 전환으로 질을 본다. 숫자로 못 바꾸면 ≤5. 매출만 늘고 FCF 전환이 없거나 차입 의존(MUFG·SA L7)이면 −1.
- **IB3 괴리(gap):** GS식 리비전 방향과 Citi식 카탈리스트를 컨센서스·가격 내포 기대와 대조한다. Bernstein·SA L5처럼 통념과 숫자가 다를수록 높다.
- **IB4 크라우딩:** 다수 하우스(3곳 이상)가 같은 논지를 이미 커버리지에 담았거나 SA가 공개적으로 민 논지면 gap −1. 알파는 하우스들이 아직 숫자로 담지 않은 종목·숫자에서 나온다(치입 엣지: 한국 공급망·양산 관점·역방향 흔적).
- **IB5 이견 기록:** 하우스 틀끼리 결론이 갈리면(예: 병목 vs 사이클 정점) 다수결로 덮지 않고 점수 이유에 이견을 한 줄 남기고 보수 쪽 점수를 쓴다.
- **표기:** 판단 이유(reason)에 `IB1:`처럼 적용 규칙을, 어느 틀이 근거인지 괄호로(예: `IB1(SA·JPM·Nomura): …`) 붙인다. 하우스 수치는 IB Report 라이브러리 요지·공개 보도로 확인된 것만.

## 3. 반증 조건 (렌즈 자체)
- 렌즈 교체 뒤 알파 상위군의 6·12개월 초과수익이 SA 단독 렌즈 시기보다 낮으면(가상 추적·`model-lab` 주간 검증) 가중을 되돌리는 안을 마스터에게 보고한다.
