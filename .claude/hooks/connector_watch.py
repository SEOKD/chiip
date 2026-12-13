"""커넥터 장애 감지 훅 — Fiscal.ai·Easyconomics MCP가 한도·인증·서버 오류를 내면 막힘을 기록하고 대체 경로를 모델에게 알린다
(마스터 지시 2026-11-22 "TradingView, Fiscal.ai 등 커넥터가 막힐 경우 다른 대안으로 이를 쓰도록 하는 시스템을 설계하라")

post: 응답(또는 실패)에 한도·인증·서버 오류 표지가 있으면 radar/state/channel_down.json에 '<채널>: 막힘 끝 시각'(DOWN_H시간)을 남기고,
      additionalContext로 radar/market_data.FALLBACK 안내문을 붙인다. source_router·self_heal·market_data --status가 같은 기록을 읽는다.
TradingView는 tv_budget.py가 따로 맡는다(일일 예산·냉각). 훅 오류는 작업을 막지 않는다.
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
KST = timezone(timedelta(hours=9))
CHANNELS = (("mcp__4056a804-908b-4b7a-b720-ace3a2bcabc9__", "fiscal"), ("mcp__easyconomics__", "easyconomics"))
DOWN_H = {"fiscal": 1, "easyconomics": 6}
# 상태 코드는 앞뒤가 글자·숫자·소수점이 아닐 때만 — 정상 응답의 소수(hit_rate 0.502 등), 필터 코드 o500k를 502·500으로 읽어 6시간 막던 오탐(2026-12-01)
BAD = re.compile(r"rate.?limit|too many requests|(?<![\w.])429(?![\w.])|quota|limit exceeded|exceeded (?:your|the)|unauthori[sz]ed|(?<![\w.])40[13](?![\w.])|forbidden|"
                 r"(?<![\w.])50[0234](?![\w.])|service unavailable|bad gateway|internal server error|timed? ?out|connection (?:refused|reset)", re.I)


def fallback(ch):
    try:
        sys.path.insert(0, str(ROOT / "radar"))
        import market_data
        return market_data.FALLBACK.get(ch, "")
    except Exception:
        return ""


def down_until(ch, resp, now):
    """막힘 끝 시각(KST) — 2026-12-13(ADR-052): Fiscal 한도 응답은 초기화 시각이 정해져 있다. 전에는 1시간만 막아 주간 한도 뒤 사흘 동안 같은 호출이 되풀이됐다
    (12/5~7 한도 응답 110회). 주간 'reset at Monday 00:00 UTC' → 다음 월요일 00:00 UTC, 일간 'reset at midnight UTC' → 다음 00:00 UTC, 분당 → 2분"""
    utc = now.astimezone(timezone.utc)
    if re.search(r"Weekly request limit", resp, re.I):
        d = utc.date() + timedelta(days=7 - utc.weekday())
        return datetime(d.year, d.month, d.day, tzinfo=timezone.utc).astimezone(KST) + timedelta(minutes=1)
    if re.search(r"Daily request limit|reset at midnight UTC", resp, re.I):
        d = utc.date() + timedelta(days=1)
        return datetime(d.year, d.month, d.day, tzinfo=timezone.utc).astimezone(KST) + timedelta(minutes=1)
    if re.search(r"requests per minute|per minute", resp, re.I):
        return now + timedelta(minutes=2)
    return now + timedelta(hours=DOWN_H[ch])


def main(event):
    try:
        inp = json.load(sys.stdin)
    except Exception:
        return
    tool = str(inp.get("tool_name") or "")
    ch = next((c for p, c in CHANNELS if tool.startswith(p)), None)
    if not ch:
        return
    resp = json.dumps(inp.get("tool_response") or inp.get("error") or "", ensure_ascii=False)[:4000]
    failed = event == "failure"
    if failed and not BAD.search(resp) and re.search(r"(?<![\w.])(?:400|404|422)(?![\w.])|unsupported|invalid|validation", resp, re.I):
        return   # 입력 오류(잘못된 필터·인자)는 장애가 아니다 — 6시간 막지 않는다(2026-12-01 screener_scan 422)
    if failed and not BAD.search(resp) and re.search(r"is not a function|is not defined|is not iterable|Cannot read propert|SyntaxError|Unexpected token|ReferenceError|TypeError", resp):
        return   # 내가 쓴 execute_code 본문의 자바스크립트 오류 — 원천 장애가 아니다(2026-12-04 Fiscal '(r.data || r).map is not a function'을 막힘으로 기록)
    if not (failed or BAD.search(resp)):
        return
    if not failed and '"error":null' in resp.replace(" ", "") and not re.search(r"rate.?limit|too many|quota|exceeded", resp, re.I):
        return   # 정상 응답 본문에 숫자 401·503 등이 섞인 경우
    now = datetime.now(KST)
    f = ROOT / "radar" / "state" / "channel_down.json"
    try:
        st = json.loads(f.read_text(encoding="utf-8"))
    except Exception:
        st = {}
    until = down_until(ch, resp, now)
    st[ch] = until.isoformat(timespec="seconds")
    try:   # 막힘 사유 — connector_budget 훅은 한도(quota) 막힘만 호출 전에 거부한다(서버 오류·시간 초과는 다시 시도를 막지 않는다)
        wf = ROOT / "radar" / "state" / "channel_down_why.json"
        why = json.loads(wf.read_text(encoding="utf-8")) if wf.exists() else {}
        why[ch] = "quota" if re.search(r"limit exceeded|rate.?limit|too many requests|quota|(?<![\w.])429(?![\w.])", resp, re.I) else "error"
        wf.write_text(json.dumps(why, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(st, ensure_ascii=False, indent=1), encoding="utf-8")
    msg = (f"[커넥터 막힘] {ch} 오류(한도·인증·서버) — {until.strftime('%m-%d %H:%M')} KST까지 막힘으로 기록했다(radar/state/channel_down.json). "
           f"같은 호출을 되풀이하지 말고 대체 경로를 쓴다: {fallback(ch)} · 상태 확인 py radar/market_data.py --status")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUseFailure" if failed else "PostToolUse", "additionalContext": msg}}, ensure_ascii=False))


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        main(sys.argv[1] if len(sys.argv) > 1 else "post")
    except Exception:
        pass
    sys.exit(0)
