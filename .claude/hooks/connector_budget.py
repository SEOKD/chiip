"""Fiscal.ai·Easyconomics 호출 장부·공용 캐시·속도 훅 (마스터 지시 2026-12-13 "Fiscal.ai와 TradingView, Easyconomics는 호출에 제한이 있으니까
다양한 채널을 참조할 수 있도록 구상하라", ADR-052). TradingView는 tv_budget.py가 같은 일을 한다.

pre :
  ① 막힘 — radar/state/channel_down.json에 그 채널이 한도로 막혀 있으면(connector_watch가 초기화 시각까지 기록) 부르지 않게 거부하고 대체 경로를 알린다.
  ② 캐시 — 같은 도구·같은 인자(Fiscal은 같은 코드 본문)를 config/channel_map.yaml cache_ttl_min 안에 다시 부르면 radar/state/connector_cache/<키>.json을 읽으라고 거부.
     코드에 'nocache'가 있으면(폴링 본보기) 건너뛴다.
  ③ 속도 — Fiscal 주간 예산을 남은 일수로 나눈 속도선을 전체 사용이 deny_over배 넘고, 그 작업도 제 몫(share) 속도를 넘으면 거부(사람 세션은 막지 않는다).
     Easyconomics는 하루 daily를 넘으면 거부.
  ④ 장부 — radar/state/connector_usage.json: 채널별 일·주 호출 수와 추정 요청 수(Fiscal은 코드 안 codemode 호출 × 종목 수 정적 추정 × calib), 작업별.
post: 정상 응답을 캐시에 쓴다. Fiscal 주간 한도 응답이면 그때 추정 사용량으로 calib를 다시 맞춘다(다음 주 속도선이 실제에 가까워진다).
훅 오류는 작업을 막지 않는다(허용).
"""
import hashlib
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "radar" / "state" / "connector_usage.json"
CACHE = ROOT / "radar" / "state" / "connector_cache"
DOWN = ROOT / "radar" / "state" / "channel_down.json"
KST = timezone(timedelta(hours=9))
CHANNELS = (("mcp__4056a804-908b-4b7a-b720-ace3a2bcabc9__", "fiscal"), ("mcp__easyconomics__", "easyconomics"))
KEY = re.compile(r"\b(?:NYSE|NASDAQ|NYSEAM|XTAI|XJPX|XKRX|XETR|XLON|XAMS|XPAR|XMIL|XSTO|BIT|OB|TWSE|TPEX)_[A-Z0-9.\-]+")
ALT = {
    "fiscal": "시세·일봉 py radar/market_data.py quote|history · 미국 펀더멘털 한 줄·추정·의견·선행 배수 py radar/fund_free.py <티커> · 미국 재무 py radar/markets/sec_xbrl.py --ticker <티커> · "
              "어닝콜 py scripts/tenbagger/call_source.py <id>(회사 IR·Easyconomics·TradingView 문서) · 항목별 순서 py scripts/fiscal/source_router.py plan <항목>",
    "easyconomics": "시세·일봉 py radar/market_data.py quote|history · 미국 펀더멘털 py radar/fund_free.py <티커> · 재무·추정 Fiscal.ai(남은 예산 안) · 항목별 순서 py scripts/fiscal/source_router.py plan <항목>",
}


def cfg():
    try:
        import yaml
        return yaml.safe_load((ROOT / "config" / "channel_map.yaml").read_text(encoding="utf-8")) or {}
    except Exception:
        return {}


def load(p, default):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return default


def save(p, d):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


def week_start(now_utc):
    """Fiscal 주간 한도 기준 — 월요일 00:00 UTC"""
    d = now_utc.date() - timedelta(days=now_utc.weekday())
    return datetime(d.year, d.month, d.day, tzinfo=timezone.utc)


def est_requests(ch, tool, args):
    """Fiscal execute_code 한 번의 요청 수 정적 추정 — codemode 호출 자리 × (종목 키·항목 수). Easyconomics는 1"""
    if ch != "fiscal" or "execute_code" not in tool:
        return 1
    code = str((args or {}).get("code") or "")
    n = len(re.findall(r"codemode\.\w+\(", code))
    k = max(1, len(set(KEY.findall(code))), len(re.findall(r"\{\s*\"?(?:key|id)\"?\s*:", code)))
    return max(1, n * k if n <= 8 else n + k * 3)


def short(tool):
    return tool.split("__")[-1]


def cache_key(tool, args):
    return hashlib.sha1((short(tool) + json.dumps(args or {}, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:16]


def ttl(c, ch, tool):
    t = ((c.get("cache_ttl_min") or {}).get(ch) or {})
    return float(t.get(short(tool), t.get("default", 0)))


def task_of(inp):
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import tv_budget
        return tv_budget.task_of(inp)
    except Exception:
        return None


def share_key(task, shares):
    if not task:
        return None
    return next((k for k in shares if k != "other" and str(task).startswith(k)), "other")


def deny(msg):
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": msg}}, ensure_ascii=False))


def roll(st, ch, now_utc):
    """채널 장부를 오늘(UTC)·이번 주(월 00:00 UTC)로 맞춘다"""
    s = st.setdefault(ch, {})
    day, wk = now_utc.date().isoformat(), week_start(now_utc).date().isoformat()
    if s.get("day") != day:
        s.update({"day": day, "d_calls": 0, "d_est": 0, "d_by_task": {}})
    if s.get("week") != wk:
        s.update({"week": wk, "w_calls": 0, "w_est": 0, "w_by_task": {}, "denied": 0})
    return s


def pace_line(budget, now_utc):
    """주간 속도선 — 이번 주 지금까지 써도 되는 양(주 시작부터 경과 비율 × 예산, 첫날 몫 1/7을 미리 준다)"""
    el = (now_utc - week_start(now_utc)).total_seconds() / (7 * 86400)
    return budget * min(1.0, el + 1 / 7)


def check_pre(inp, now_utc=None, c=None, st=None):
    """→ 거부 문구 또는 None. 장부는 st에 반영(호출자가 저장)"""
    tool = str(inp.get("tool_name") or "")
    ch = next((n for p, n in CHANNELS if tool.startswith(p)), None)
    if not ch or tool.endswith("api_docs"):
        return None
    now_utc = now_utc or datetime.now(timezone.utc)
    c = c if c is not None else cfg()
    st = st if st is not None else load(STATE, {})
    args = inp.get("tool_input") or {}
    s = roll(st, ch, now_utc)
    until = load(DOWN, {}).get(ch)
    if until and load(DOWN.with_name("channel_down_why.json"), {}).get(ch, "quota") != "quota":
        until = None   # 서버 오류·시간 초과 막힘은 호출 전에 거부하지 않는다(connector_watch가 안내만)
    if until:
        try:
            u = datetime.fromisoformat(until)
            if u > now_utc and (u - now_utc) > timedelta(minutes=50):   # 한도 막힘(초기화 시각까지) — 1시간 이하 짧은 막힘은 서버 오류라 다시 시도를 막지 않는다
                s["denied"] = s.get("denied", 0) + 1
                return (f"{ch} 한도 막힘({u.astimezone(KST).strftime('%m-%d %H:%M')} KST까지, radar/state/channel_down.json) — 부르지 말고 대체 경로: {ALT[ch]}")
        except ValueError:
            pass
    t = ttl(c, ch, tool)
    if t > 0 and "nocache" not in json.dumps(args, ensure_ascii=False):
        f = CACHE / f"{cache_key(tool, args)}.json"
        d = load(f, None)
        if d and now_utc - datetime.fromisoformat(d["at"]) < timedelta(minutes=t):
            s["cache_hits"] = s.get("cache_hits", 0) + 1
            return (f"같은 {ch} 호출을 {int((now_utc - datetime.fromisoformat(d['at'])).total_seconds() // 60)}분 전에 다른 회차가 했다 — 다시 부르지 말고 "
                    f"{(f.relative_to(ROOT) if f.is_relative_to(ROOT) else f).as_posix()}의 response를 Read로 읽어 쓴다(한도 절약, config/channel_map.yaml cache_ttl_min). 새 값이 꼭 필요하면 인자를 바꾸거나 코드에 'nocache' 주석")
    b = (c.get("budgets") or {}).get(ch) or {}
    task = task_of(inp)
    n = est_requests(ch, tool, args) * (float(b.get("calib", 1.0)) if ch == "fiscal" else 1)
    if ch == "fiscal" and b.get("weekly") and task:
        line = pace_line(float(b["weekly"]), now_utc)
        shares = b.get("share") or {}
        sk = share_key(task, shares)
        mine = (s.get("w_by_task") or {}).get(sk, 0)
        if s.get("w_est", 0) + n > line * float(b.get("deny_over", 1.25)) and mine + n > line * float(shares.get(sk, 0.1)):
            s["denied"] = s.get("denied", 0) + 1
            return (f"Fiscal.ai 주간 속도 초과 — 이번 주 추정 {int(s.get('w_est', 0))}건(속도선 {int(line)}건), {sk} 몫 {int(mine)}건 > {int(line * float(shares.get(sk, 0.1)))}건. "
                    f"대체 가능한 항목은 다른 채널로: {ALT['fiscal']}. 대체가 없는 항목(어닝콜 전문·추정 변경 이력·과거 배수)만 다음 회차로 미룬다")
        if b.get("daily") and s.get("d_est", 0) + n > float(b["daily"]) * 0.95:
            s["denied"] = s.get("denied", 0) + 1
            return f"Fiscal.ai 일 한도(3,000건) 근접 — 오늘 추정 {int(s.get('d_est', 0))}건. 00:00 UTC(09:00 KST) 뒤에 부르고, 지금은 대체 경로: {ALT['fiscal']}"
    if ch == "easyconomics" and b.get("daily") and task and s.get("d_calls", 0) + 1 > float(b["daily"]) * float(b.get("deny_over", 1.0)):
        s["denied"] = s.get("denied", 0) + 1
        return f"Easyconomics 오늘 {s.get('d_calls', 0)}회 — 하루 예산 {b['daily']}회 소진. 대체 경로: {ALT['easyconomics']}"
    s["d_calls"] = s.get("d_calls", 0) + 1
    s["w_calls"] = s.get("w_calls", 0) + 1
    s["d_est"] = round(s.get("d_est", 0) + n, 1)
    s["w_est"] = round(s.get("w_est", 0) + n, 1)
    sk = share_key(task, ((b.get("share") or {}) if ch == "fiscal" else {})) or (task or "사람")
    for k in ("d_by_task", "w_by_task"):
        s.setdefault(k, {})[sk] = round(s[k].get(sk, 0) + n, 1)
    return None


def post(inp, now_utc=None, c=None):
    tool = str(inp.get("tool_name") or "")
    ch = next((n for p, n in CHANNELS if tool.startswith(p)), None)
    if not ch:
        return
    now_utc = now_utc or datetime.now(timezone.utc)
    c = c if c is not None else cfg()
    resp = json.dumps(inp.get("tool_response") or inp.get("error") or "", ensure_ascii=False)
    if ch == "fiscal" and re.search(r"Weekly request limit exceeded", resp):
        st = load(STATE, {})
        s = roll(st, ch, now_utc)
        if s.get("w_est") and not s.get("calibrated_week") == s.get("week"):   # 한도에 닿은 순간의 추정 → 배율 다시 맞춤(주 1회)
            b = (c.get("budgets") or {}).get("fiscal") or {}
            raw = s["w_est"] / float(b.get("calib", 1.0))
            s["calib_suggest"] = round(float(b.get("weekly", 10000)) / max(1.0, raw), 2)
            s["calibrated_week"] = s.get("week")
            save(STATE, st)
        return
    t = ttl(c, ch, tool)
    args = inp.get("tool_input") or {}
    if t > 0 and inp.get("tool_response") and '"isError": true' not in resp and not re.search(r"limit exceeded|rate limit|Execution error", resp, re.I) \
            and "nocache" not in json.dumps(args, ensure_ascii=False):
        CACHE.mkdir(parents=True, exist_ok=True)
        save(CACHE / f"{cache_key(tool, args)}.json", {"at": now_utc.isoformat(), "tool": short(tool), "args": args, "response": inp.get("tool_response")})


def main(mode):
    try:
        inp = json.load(sys.stdin)
    except Exception:
        return
    if mode == "pre":
        st = load(STATE, {})
        msg = check_pre(inp, st=st)
        save(STATE, st)
        if msg:
            deny(msg)
    else:
        post(inp)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        main(sys.argv[1] if len(sys.argv) > 1 else "pre")
    except Exception:
        pass
    sys.exit(0)
