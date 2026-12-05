# chiip-catchup — 예약 작업 누락 재실행 (마스터 지시 2026-11-04 "각 기능이 주기대로 실행 실패하면 넘어간 태스크를 반드시 재시행하는 구조")

3시간마다 20분(00·03·06·09·12·15·18·21시, 마스터 지시 2026-11-08 — 이전 매시간 20·50분). 누락 탐색은 지난 24시간이라 주기가 길어도 빠지지 않는다. 판정은 `scripts/ops/catchup.py`가 한다. 모델은 목록을 받아 저장하고, 재실행을 부르는 일만 한다.

1. `list_scheduled_tasks`를 부른다. 켜진 작업마다 `list_task_runs`를 한 번씩 부른다. 자기 자신(chiip-catchup)은 빼고, 1회성 작업도 뺀다.
2. `{"now": "<지금 KST ISO>", "tasks": [목록 행에 "runs": 실행 목록을 더한 것]}`을 `radar/state/catchup_in.json`에 쓴다(git 제외). 그다음 `py scripts/ops/catchup.py radar/state/catchup_in.json`을 실행한다.
3. 결과의 `rerun` 항목마다:
   - `run_scheduled_task`로 다시 실행한다.
   - 바로 뒤에 `py scripts/ops/catchup.py --mark <taskId> <slot>`을 실행한다. 같은 회차는 두 번 돌리지 않는다.
4. `rerun`이 있을 때만 텔레그램을 한 번 보낸다. 형식은 `[Chiip Ops] 누락 회차 재실행: <작업 이름> <회차 KST>(실행 기록 없음|실패)`이고, 발송은 `notify.send(..., "OPS")`로 한다. 없으면 아무것도 보내지 않는다.
5. 같은 작업이 3회 연속 재실행 대상이면 재실행은 계속한다. 다만 텔레그램 끝에 `반복 누락 — 원인 점검 필요` 한 줄을 붙인다(판정 기록 `radar/state/catchup.json`).

- 고빈도 작업(Pulse 10분·Pulse Weekend 1시간·Ten-bagger 30분)은 재실행하지도, '재실행 거부' 알림을 보내지도 않는다 — 다음 회차가 이어받는다(`catchup.py` NEXT_ROUND, 2026-12-06 마스터 지시 "재실행 거부 … chiip-pulse-weekend … 문제를 해결하라"). Chiip Flow는 남긴다 — 옛 id chiip-midterm-intraday를 지웠다가 같은 날 마스터 지시("Chiip Flow는 남겨둬야지. midterm 수급 관련해서만 지워라")로 chiip-midterm-intraday-2로 다시 등록했다.
- 재실행된 작업은 원래 지시문대로 돈다. 산출물의 날짜·회차 표기는 실제 실행 시각 기준이고, 재실행이라는 사실은 Ops 알림에만 적는다.
- `stale`(24시간이 지난 누락)는 재실행하지 않는다. 알림에 `오래된 누락: <작업> <회차>` 줄만 붙인다.
- 무인 실행에서 앱이 `run_scheduled_task`를 거부하면 텔레그램 `재실행 거부 — 앱에서 지금 실행 필요: <작업>`은 같은 작업·같은 회차에 **한 번만** 보낸다(이미 보낸 회차는 `radar/state/catchup.json`의 `refused`에 적고 다시 보내지 않는다). `--mark`는 하지 않는다. (2026-11-19 마스터 지시 "이게 왜 뜨는 건가? 문제를 해결하라" — 무인 재실행은 앱이 거부해 같은 알림이 반복됐다.)
- **호출 한도로 못 한 회차는 재실행하지 않는다**(2026-11-19): 실행 요약·오류에 한도·limit·냉각이 있으면 `catchup.py`가 `waiting`·`limit_hold`로 둔다. 다시 돌려도 같은 한도에 걸린다. 다음 정규 회차가 이어받는다.
- **'성공'이어도 산출물을 본다**(2026-11-18 마스터 지시): `catchup.py produced`가 Analysis는 회차 시작 3시간 안 텔레그램 발송 기록(`outputs/tenbagger/reports/delivery/*.json`), TradingView 동기화는 와치리스트 스냅숏 갱신으로 판정한다. 없으면 `why: 성공 표시지만 산출물 없음`으로 한 번 재실행한다(Analysis 재실행은 막힌 종목을 건너뛰고 다음 후보를 쓴다).
