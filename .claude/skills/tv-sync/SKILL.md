---
name: tv-sync
description: Chiip이 찾은 종목을 TradingView 와치리스트에 넣는다(단방향 — 2026-12-01 마스터 지시로 와치리스트 → 발굴 편입은 없앴다, 발굴은 글로벌 전 종목 명부). 와치리스트에 없으면 폴더(국가)·섹션(섹터)에 맞게 추가한다. 예약 작업 chiip-tv-sync 또는 마스터 요청 시.
---

운영 규칙: `docs/channels/discovery.md`를 먼저 읽는다.

절차는 `docs/tasks/chiip-tv-sync.md`를 읽고 그대로 따른다.

- 입력: 없음(설정 `config/tradingview.yaml`).
- 지우지 않는다. 마스터가 지운 종목도 Chiip 선정에 남아 있으면 다시 넣는다(2026-11-09 마스터 지시) — 보고에 '다시 넣음: 이름'으로 적는다.
- 완료 기준: 호출 수가 rate_budget 이하, 추가한 종목이 응답 목록의 맞는 섹션에 있음, 확인 필요 항목을 보고에 첨부.
