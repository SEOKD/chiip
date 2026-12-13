"""데이터 2순위 채널 호출 순서 (마스터 지시 2026-11-01, config/data_sources.yaml, ADR-014)

Fiscal.ai 칸이 빈 항목에서 Easyconomics·Zacks·yfinance를 균형 있게 쓴다. 지금까지 덜 쓴 채널이 앞이고, 같으면 회차마다 돌아간다.
Easyconomics는 하루 상한이나 호출 제한 응답이 있으면 그 시간 동안 뒤로 보낸다. yfinance 자료는 Easyconomics MCP로 받으므로 함께 묶인다(config/data_sources.yaml via).
사용: py scripts/fiscal/source_router.py next <항목>        # 이번 회차 순서 출력(차례를 넘긴다)
      py scripts/fiscal/source_router.py used easyconomics [횟수]
      py scripts/fiscal/source_router.py limited easyconomics   # 호출 제한 응답을 받았을 때
      py scripts/fiscal/source_router.py status
      py scripts/fiscal/source_router.py plan <항목> [시장]   # 채널 지도(config/channel_map.yaml) 순서 + 지금 쓸 수 있는지(막힘·예산) — ADR-052
      py scripts/fiscal/source_router.py budget               # Fiscal·Easyconomics·TradingView·키 API 오늘·이번 주 사용량
"""
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "radar"))
from pollers import common  # noqa: E402

STATE = "data_sources"


def config():
    return common.load_yaml("config/data_sources.yaml")


def available(src, st, cfg, now):
    """호출 상한·제한 대기에 걸리지 않았으면 True. 상한이 없는 채널은 항상 True"""
    src = (cfg.get("via") or {}).get(src, src)
    until = common.load_state("channel_down", {}).get(src)   # radar/self_heal.py가 장애 채널을 잠시 건너뛴다
    if until and datetime.fromisoformat(until) > now:
        return False
    lim = (cfg.get("limits") or {}).get(src)
    if not lim:
        return True
    s = (st.get("sources") or {}).get(src) or {}
    if s.get("until") and datetime.fromisoformat(s["until"]) > now:
        return False
    return s.get("day") != now.date().isoformat() or s.get("calls", 0) < lim["daily_cap"]


def order(item, st, cfg, now):
    """이번 회차 순서. 항목을 낼 수 없는 상태의 채널은 뒤로 보낸다"""
    pool = cfg["items"][item]["tier2"]
    n = (st.get("turns") or {}).get(item, 0) % len(pool)
    done = (st.get("served") or {}).get(item) or {}
    seq = sorted(pool[n:] + pool[:n], key=lambda s: done.get(s, 0))   # 정렬은 안정적이라 같은 횟수면 차례를 유지한다
    return [s for s in seq if available(s, st, cfg, now)] + [s for s in seq if not available(s, st, cfg, now)]


def advance(item, now=None):
    now = now or common.now_kst()
    st, cfg = common.load_state(STATE, {}), config()
    seq = order(item, st, cfg, now)
    turns = st.setdefault("turns", {})
    turns[item] = turns.get(item, 0) + 1
    done = st.setdefault("served", {}).setdefault(item, {})
    done[seq[0]] = done.get(seq[0], 0) + 1
    common.save_state(STATE, st)
    return seq


def served(item):
    return dict((common.load_state(STATE, {}).get("served") or {}).get(item) or {})


def save_served(item, tally):
    st = common.load_state(STATE, {})
    st.setdefault("served", {})[item] = tally
    common.save_state(STATE, st)


def used(src, n=1, now=None):
    now = now or common.now_kst()
    st = common.load_state(STATE, {})
    s = st.setdefault("sources", {}).setdefault(src, {})
    if s.get("day") != now.date().isoformat():
        s.update({"day": now.date().isoformat(), "calls": 0})
    s["calls"] += n
    common.save_state(STATE, st)
    return s["calls"]


def limited(src, now=None):
    now = now or common.now_kst()
    st, cfg = common.load_state(STATE, {}), config()
    until = now + timedelta(hours=cfg["limits"][src]["cooldown_h"])
    st.setdefault("sources", {}).setdefault(src, {})["until"] = common.iso(until)
    common.save_state(STATE, st)
    return until


# ---------- 채널 지도(2026-12-13 마스터 지시 "Fiscal.ai와 TradingView, Easyconomics는 호출에 제한이 있으니까 다양한 채널을 참조할 수 있도록", ADR-052) ----------
def channel_map():
    return common.load_yaml("config/channel_map.yaml") or {}


def mcp_state(ch, now=None):
    """MCP 채널 상태 → (쓸 수 있나, 한 줄 설명)"""
    now = now or common.now_kst()
    down = common.load_state("channel_down", {}).get("tradingview" if ch == "tradingview" else ch)
    why = common.load_state("channel_down_why", {}).get(ch, "")
    if down and datetime.fromisoformat(down) > now and why != "error":
        return False, f"막힘 {down[5:16].replace('T', ' ')}까지"
    if ch == "tradingview":
        tv = common.load_state("tv_budget", {})
        bu = tv.get("blocked_until")
        if bu and datetime.fromisoformat(bu) > now:
            return False, f"한도 대기 {bu[5:16].replace('T', ' ')}까지"
        lim = (common.load_yaml("config/tv_budget.yaml") or {}).get("daily_budget", 25)
        return tv.get("used", 0) < lim, f"오늘 {tv.get('used', 0)}/{lim}건"
    u = (common.load_state("connector_usage", {}) or {}).get(ch) or {}
    b = ((channel_map().get("budgets") or {}).get(ch)) or {}
    utc = now.astimezone(timezone.utc)
    if ch == "fiscal":
        wk = (utc.date() - timedelta(days=utc.weekday())).isoformat()
        w = u.get("w_est", 0) if u.get("week") == wk else 0
        d = u.get("d_est", 0) if u.get("day") == utc.date().isoformat() else 0
        el = (utc - datetime(*map(int, wk.split("-")), tzinfo=timezone.utc)).total_seconds() / (7 * 86400)
        line = b.get("weekly", 10000) * min(1.0, el + 1 / 7)
        return w < line * b.get("deny_over", 1.25) and d < b.get("daily", 3000) * 0.95, f"이번 주 추정 {int(w)}/{b.get('weekly', 10000)}건(속도선 {int(line)}) · 오늘 {int(d)}/{b.get('daily', 3000)}"
    d = u.get("d_calls", 0) if u.get("day") == utc.date().isoformat() else 0
    return d < b.get("daily", 480), f"오늘 {d}/{b.get('daily', 480)}회"


def key_state(name):
    if name in ("fund_free", "fund_free_calendar"):
        sys.path.insert(0, str(ROOT / "radar"))
        import fund_free
        return True, "FMP·Finnhub " + " · ".join(f"{k} {v}" for k, v in fund_free.status().items())
    if name == "alphavantage":
        sys.path.insert(0, str(ROOT / "radar"))
        import alphavantage
        st = alphavantage.budget()
        return not st.get("limited") and st.get("calls", 0) < alphavantage.BUDGET, f"오늘 {st.get('calls', 0)}/{alphavantage.BUDGET}회"
    if name == "market_data":
        return True, "키 API 9곳 순서·하루 상한은 radar/market_data.py가 지킨다"
    return True, ""


def plan(item, market=None, now=None):
    m = channel_map()
    it = (m.get("items") or {}).get(item)
    if not it:
        raise SystemExit(f"항목 없음: {item} — {', '.join(m.get('items') or {})}")
    out = []
    for step in it.get("order") or []:
        kind = next(k for k in ("free", "key", "mcp") if k in step)
        name = step[kind]
        mk = step.get("markets") or it.get("markets")
        if market and mk and market not in mk:
            continue
        ok, note = (True, "한도 없음") if kind == "free" else key_state(name) if kind == "key" else mcp_state(name, now)
        out.append({"kind": kind, "channel": name, "ok": ok, "note": note, "cmd": step.get("cmd", "")})
    if it.get("fiscal_first"):   # 리포트 대상 핵심 숫자 — Fiscal이 속도선 안이면 맨 앞(2026-11-01 "Fiscal.ai 1순위" 유지)
        fx = [x for x in out if x["channel"] == "fiscal" and x["ok"]]
        out = fx + [x for x in out if x not in fx]
    out = [x for x in out if x["ok"]] + [x for x in out if not x["ok"]]   # 쓸 수 있는 것 먼저(같은 상태 안에서는 지도 순서)
    return {"item": item, "name": it.get("name"), "reserve": bool(it.get("reserve")), "order": out}


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    cfg = config()
    if len(argv) >= 2 and argv[0] == "next":
        it = cfg["items"][argv[1]]
        seq = advance(argv[1])
        print(f"[{it['name']}] 1순위 fiscal → 2순위 " + " → ".join(seq))
        for s in seq:
            print(f"- {s}: {it.get(s)}")
        return 0
    if len(argv) >= 2 and argv[0] == "used":
        print(f"[{argv[1]}] 오늘 {used(argv[1], int(argv[2]) if len(argv) > 2 else 1)}회")
        return 0
    if len(argv) >= 2 and argv[0] == "limited":
        print(f"[{argv[1]}] {limited(argv[1]):%m-%d %H:%M}까지 뒤로 보낸다")
        return 0
    if len(argv) >= 2 and argv[0] == "plan":
        r = plan(argv[1], argv[2] if len(argv) > 2 else None)
        print(f"[{r['name']}]" + (" · Fiscal.ai 예산을 남겨 둘 항목(대체 없음)" if r["reserve"] else ""))
        for i, x in enumerate(r["order"], 1):
            print(f"{i}. {'✔' if x['ok'] else '✖'} {x['channel']}({x['kind']}) — {x['note']} · {x['cmd']}")
        return 0
    if argv[:1] == ["budget"]:
        for ch in ("fiscal", "easyconomics", "tradingview"):
            ok, note = mcp_state(ch)
            print(f"{ch}: {'사용 가능' if ok else '막힘·예산 소진'} · {note}")
        for k in ("fund_free", "alphavantage"):
            print(f"{k}: {key_state(k)[1]}")
        return 0
    if argv[:1] == ["status"]:
        st, now = common.load_state(STATE, {}), common.now_kst()
        for src in cfg.get("limits") or {}:
            s = (st.get("sources") or {}).get(src) or {}
            print(f"{src}: 오늘 {s.get('calls', 0) if s.get('day') == now.date().isoformat() else 0}회 · 사용 가능 {available(src, st, cfg, now)}")
        for item in cfg["items"]:
            print(f"{item}: {' → '.join(order(item, st, cfg, now))} · 사용 {(st.get('served') or {}).get(item) or {}}")
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
