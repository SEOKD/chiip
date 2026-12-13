"""Consumer Trends 텔레그램 피드 안전망 (마스터 지시 2026-12-13 "Consumer Report는 매주 업데이트하면 텔레그램 피드로 보내라 했는데
12월 12일(토)에는 왜 안 보냈는가? 문제를 해결하고 시스템에 반영하라")

원인(2026-12-13 확인): 예약 작업 chiip-consumer-board 지시문이 '절차 1~9 · 텔레그램으로 보내지 않는다'로 남아 있어,
2026-12-07에 붙인 10번(노션 기록·텔레그램 링크 피드)을 모델이 건너뛰었다. 12-13 판도 보드만 갱신되고 피드가 빠졌다.

이 모듈(run_hourly, 1시간마다, 모델 없음): 가장 최근 보드(outputs/consumer/trends_<날짜>.md)가 만들어진 지 GRACE_H시간이 지났는데
그 판을 아직 보내지 않았으면(radar/state/consumer_publish.json의 sent 없음) publish_trends.send로 한 통 보낸다.
노션이 아직 없으면 메시지에 '노션 기록 실패 — 다음 회차에 다시 올립니다'가 붙는다. 같은 판은 한 번만(send가 막는다).
MAX_AGE_D일보다 오래된 판은 보내지 않는다(옛 판 뒤늦은 발송 방지).
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "consumer"))
GRACE_H = 2      # 보드 생성 뒤 예약 작업이 10번을 마칠 시간
MAX_AGE_D = 3


def run():
    import publish_trends as pt
    try:
        day = pt.latest_day()
    except SystemExit:
        return {"skipped": "보드 없음"}
    f = pt.OUT / f"trends_{day}.md"
    age_h = (time.time() - f.stat().st_mtime) / 3600
    if age_h < GRACE_H:
        return {"wait": day, "age_h": round(age_h, 1)}
    if age_h > MAX_AGE_D * 24:
        return {"skipped": f"{day} 판이 {MAX_AGE_D}일 넘게 지났다"}
    st = pt.common.load_state(pt.STATE, {})
    if (st.get(day) or {}).get("sent"):
        return {"ok": day, "sent": st[day]["sent"]}
    r = pt.send(day)
    return {"sent_by_guard": day, "result": bool(r.get("sent"))}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(run())
