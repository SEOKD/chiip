"""Portfolio 와치리스트 자동 편입·제외 (마스터 지시 2026-11-04 "에이전트가 스스로 판단해 추가하고 제외하라. 단, 체계적인 판단 흐름과
정량적 지표에 따라") — 규칙은 config/watchlist.yaml, 판단은 이 스크립트(결정론). 모델은 결과를 데일리에 옮겨 적기만 한다.

흐름(매 Portfolio 회차, composite.py·buy_call.py 다음):
  1. 지표 모으기  알파(knowledge/models/alpha/latest.json) · 종합 점수·기술적·거래대금·킬(composite_latest.json rows) · 리포트 등급(buy_call_latest.json)
  2. 편입 후보    킬·거래대금 미달이 아니고, 알파 ≥ alpha_min, 그리고 (종합 ≥ composite_min 또는 Buy Call)
                 서로 다른 날 confirm_days일 연속 충족 → 편입. 자동 편입 상한(max_auto)이면 가장 낮은 자동 편입보다 replace_margin 이상 높을 때만 교체
  3. 제외         status 관심만(보유는 마스터 몫이라 건드리지 않는다). 킬 발동은 즉시, 편입 기준(2번)에 못 미치는 날이
                 confirm_days일 연속이면 제외(알파 미달은 종합 점수 없이도 판정, pin: true는 제외 안 함). 지표가 없는 날은 판정하지 않는다(모르면 미확인 — 없는 숫자로 빼지 않는다)
  4. 반영         편입은 scripts/portfolio/watch_review.py 편입 기준(알파·리서치·시총·유동성·실적 확인·킬 조건)을 모두 통과한 종목만
                 config/portfolio.yaml에 블록 추가(added_by: chiip). 제외는 자동 반영하지 않는다(마스터 결정 2026-11-13) —
                 '제외 후보'로 radar/state/watch_proposals.json에 남기고 마스터 승인 뒤 watch_review.py --apply로만 status: 종료.
                 관심 종목 수 상한 없음(config cap.max_auto: null).
                 기록 knowledge/models/portfolio/watchlist_log.csv(편입·제외일 지표 — 성적표 재료)
지표·연구 후보이지 매수 권유가 아니다. 마스터 포지션 파일은 읽지 않는다.
사용: py scripts/portfolio/watchlist.py [--dry]
"""
import csv
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
PORT = ROOT / "config" / "portfolio.yaml"
CFG = ROOT / "config" / "watchlist.yaml"
M = ROOT / "knowledge" / "models"
STATE = ROOT / "radar" / "state" / "watchlist_auto.json"
PROPOSALS = ROOT / "radar" / "state" / "watch_proposals.json"   # 편입 후보·제외 후보(마스터 승인 대기) — watch_review.py가 Daily 문장에 쓴다
LOG = M / "portfolio" / "watchlist_log.csv"
KST = timezone(timedelta(hours=9))


def jload(p, default):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def metrics():
    """id → {ticker, name, alpha, composite, technical, adv_ok, killed, buy}"""
    out = {}
    for k, v in (jload(M / "alpha" / "latest.json", {}).get("rows") or {}).items():
        out.setdefault(k, {})
        out[k].update({"alpha": v.get("total"), "name": v.get("name")})
    for r in jload(M / "portfolio" / "composite_latest.json", {}).get("rows") or []:
        if not r.get("id"):
            continue
        why = " ".join(r.get("why") or [])
        out.setdefault(r["id"], {}).update({"ticker": r.get("ticker"), "composite": r.get("composite"), "technical": r.get("technical"),
                                            "adv_ok": "거래대금" not in why, "killed": "킬" in why})
        out[r["id"]].setdefault("name", r.get("name"))
    for k, v in (jload(M / "portfolio" / "buy_call_latest.json", {}).get("calls") or {}).items():
        d = out.setdefault(k, {})
        d["buy"] = v.get("grade_now") in ("Strong Buy", "Buy")
        d["strong"] = v.get("grade_now") == "Strong Buy"
        d.setdefault("ticker", v.get("ticker"))
        d["name"] = d.get("name") or v.get("company")
    return out


def pct(vals, q):
    v = sorted(x for x in vals if x is not None)
    return v[int(q * (len(v) - 1))] if v else None


def cuts(mt, c):
    """그날 분포의 분위 문턱 — 고정값 대신(점수 눈금 변화에 강하고 피팅이 아니다)"""
    al, co = [m.get("alpha") for m in mt.values()], [m.get("composite") for m in mt.values()]
    return {"add_comp": pct(co, c["add"]["composite_pct"]), "rm_alpha": pct(al, c["remove"]["alpha_pct"]), "rm_comp": pct(co, c["remove"]["composite_pct"])}


def qualifies(m, c, k):
    a = c["add"]
    if m.get("killed") or m.get("adv_ok") is False or m.get("alpha") is None or not m.get("ticker"):
        return False
    if a.get("strong_buy_only"):   # 마스터 지시 2026-12-01 "Strong Buy가 나오는 종목은 포트폴리오 매니지먼트로"
        return m["alpha"] >= a["alpha_min"] and bool(m.get("strong"))
    return m["alpha"] >= a["alpha_min"] and ((m.get("composite") or 0) >= (k["add_comp"] or 99) or bool(a["buy_call_counts"] and m.get("buy")))


def failing(m, c, k):
    """None = 판정 불가(지표 없음), "" = 기준 충족, 그 밖 = 미달 이유"""
    if m.get("killed") and c["remove"]["killed_immediate"]:
        return "킬 조건 발동"
    a = c["add"]
    if c["remove"].get("use_add_criteria", True) and m.get("alpha") is not None and m["alpha"] < a["alpha_min"]:
        return f"알파 {m['alpha']:.1f} < {a['alpha_min']}"   # 알파 미달은 종합 점수 없이도 판정한다(2026-11-06 점검 — 종합 미산정 종목이 영영 안 빠지던 구멍)
    if a.get("strong_buy_only") and c["remove"].get("use_add_criteria", True) and m.get("alpha") is not None:
        if m.get("adv_ok") is False:
            return "거래대금 미달"
        return "" if m.get("strong") else "Strong Buy 아님(현재가 기준 리포트 규칙 등급)"
    if m.get("alpha") is None or m.get("composite") is None or k["add_comp"] is None:
        return None
    # 편입 기준과 같은 잣대로 판정한다(마스터 지시 2026-11-06 "와치리스트 후보 기준에 충족하지 못하면 디리스트하도록 해라")
    if c["remove"].get("use_add_criteria", True):
        if m.get("adv_ok") is False:
            return "거래대금 미달"
        if m["composite"] < k["add_comp"] and not (a["buy_call_counts"] and m.get("buy")):
            return f"종합 {m['composite']:.1f} < 상위 {round((1 - a['composite_pct']) * 100)}% 문턱 {k['add_comp']:.1f}·Buy Call 아님"
        return ""
    if m["alpha"] < k["rm_alpha"] and m["composite"] < k["rm_comp"]:
        return f"알파 {m['alpha']:.1f}·종합 {m['composite']:.1f} 둘 다 중앙값({k['rm_alpha']:.1f}·{k['rm_comp']:.1f}) 아래"
    return ""


def streak(st, key, iid, today, hit):
    """서로 다른 날 연속 충족 일수(같은 날 여러 회차는 한 번). 끊기면 0부터"""
    book = st.setdefault(key, {})
    if not hit:
        book.pop(iid, None)
        return 0
    s = book.get(iid)
    if s and s["last"] == today:
        return s["n"]
    y = (datetime.fromisoformat(today) - timedelta(days=1)).date().isoformat()
    book[iid] = {"n": s["n"] + 1 if s and s["last"] == y else 1, "last": today}
    return book[iid]["n"]


def decide(holdings, mt, c, st, today):
    # 자동 제외는 Chiip이 넣은 종목만 — 마스터가 손으로 지정한 관심 종목은 마스터 몫(마스터 지시 2026-11-07 "내가 수동으로 지정하거나, 알파 7점 이상 중에서")
    watch = {h["id"]: h for h in holdings if h.get("status") == "관심" and h.get("added_by") == "chiip" and not h.get("pin")}
    sweep = {h["id"]: h for h in holdings if h.get("status") == "관심" and h.get("added_by") == SWEEP and not h.get("pin")}
    held = {h["id"] for h in holdings if h.get("status") in ("보유", "관심")}
    held |= {h["id"] for h in holdings if h.get("status") == "종료" and h.get("added_by") != "chiip" and not h.get("reentry")}   # 마스터가 뺀 종목은 자동으로 다시 넣지 않는다(2026-11-05 AEIS 제외 지시). reentry: true(2026-11-25 마스터 리셋분)는 기준을 다시 통과하면 넣는다
    held |= {h["id"] for h in holdings if h.get("status") in ("보유", "관심")}   # 같은 id 블록이 여러 개일 때 살아 있는 블록이 우선
    adds, drops, k = [], [], cuts(mt, c)
    for iid, h in watch.items():
        why = failing(mt.get(iid, {}), c, k)
        if why is None:
            continue
        if why == "킬 조건 발동":
            drops.append((iid, why))
            continue
        if streak(st, "fail", iid, today, bool(why)) >= c["remove"]["confirm_days"]:
            drops.append((iid, f"{why} {c['remove']['confirm_days']}일 연속"))
    for iid, h in sweep.items():   # 실적 발표 알파 점검 편입분 — 자기 알파 문턱(alpha_floor)만 본다(종합 점수 기준은 적용하지 않는다)
        al = mt.get(iid, {}).get("alpha")
        if al is None:
            continue
        floor = float(h.get("alpha_floor") or c["add"]["alpha_min"])
        if streak(st, "fail", iid, today, al < floor) >= c["remove"]["confirm_days"]:
            drops.append((iid, f"알파 {al:.1f} < 실적 점검 문턱 {floor} {c['remove']['confirm_days']}일 연속"))
    auto = [i for i, h in watch.items() if h.get("added_by") == "chiip" and i not in dict(drops)]
    cands = []
    for iid, m in mt.items():
        if iid in held:
            continue
        if streak(st, "pass", iid, today, qualifies(m, c, k)) >= c["add"]["confirm_days"]:
            cands.append(iid)
    cands.sort(key=lambda i: -(mt[i].get("composite") or 0))
    for iid in cands:
        if c["cap"].get("max_auto") is None or len(auto) < c["cap"]["max_auto"]:   # 상한 없음(마스터 결정 2026-11-13)
            adds.append(iid)
            auto.append(iid)
            continue
        low = min(auto, key=lambda i: mt.get(i, {}).get("composite") or 0)
        if (mt[iid].get("composite") or 0) - (mt.get(low, {}).get("composite") or 0) >= c["cap"]["replace_margin"]:
            drops.append((low, f"상한 {c['cap']['max_auto']} — {mt[iid].get('ticker')}(종합 {mt[iid].get('composite')})로 교체"))
            auto.remove(low)
            adds.append(iid)
            auto.append(iid)
    return adds, drops


SWEEP = "earnings-sweep"


def add_sweep(passed, floor, added_by, tag, today, port=None):
    """실적 발표 알파 점검(scripts/discovery/earnings_sweep.py) 통과 종목을 관심으로 넣는다(마스터 지시 2026-11-07 — 일회성 7점·매주 6점).
    이미 보유·관심이거나 마스터가 뺀(종료, added_by가 Chiip 계열이 아님) 종목은 넣지 않는다. 자동 편입 상한(max_auto)과 따로 센다"""
    port = port or PORT
    text = port.read_text(encoding="utf-8")
    holdings = yaml.safe_load(text).get("holdings") or []
    skip = {h["id"] for h in holdings if h.get("status") in ("보유", "관심")}
    skip |= {h["id"] for h in holdings if h.get("status") == "종료" and h.get("added_by") not in ("chiip", SWEEP)}
    skip |= {str(h.get("ticker") or "").upper() for h in holdings if h.get("status") in ("보유", "관심")}
    adds = [x for x in passed if x["id"] not in skip and x["ticker"].upper() not in skip]
    if not adds:
        return []
    blocks = ""
    for x in adds:
        name = str(x.get("name") or x["ticker"]).replace('"', "'")
        blocks += (f"  - id: {x['id']}\n    ticker: \"{x['ticker']}\"\n    name: \"{name}\"\n    names: [\"{name}\"]\n    related: []\n"
                   f"    since: {today}\n    status: 관심\n    added_by: {added_by}                 # 실적 발표 알파 점검 {tag} — 알파 {x['alpha']:.1f} ≥ {floor}\n"
                   f"    alpha_floor: {floor}\n")
    cut = re.search(r"(?m)^(?:#.*\n)*events:", text)
    pos = cut.start() if cut else len(text)
    port.write_text(text[:pos].rstrip("\n") + "\n" + blocks + "\n" + text[pos:], encoding="utf-8")
    log([[today, "편입", x["id"], x["ticker"], x["alpha"], "", "", f"실적 발표 알파 점검 {tag}"] for x in adds])
    return [x["id"] for x in adds]


def block(iid, m, today):
    why = f"알파 {m.get('alpha')} · 종합 {m.get('composite')}" + (" · Buy Call" if m.get("buy") else "")
    name = str(m.get("name") or m.get("ticker")).replace('"', "'")
    return (f"  - id: {iid}\n    ticker: \"{m['ticker']}\"\n    name: \"{name}\"\n    names: [\"{name}\"]\n    related: []\n"
            f"    since: {today}\n    status: 관심\n    added_by: chiip                         # 와치리스트 자동 편입(scripts/portfolio/watchlist.py) — {why}\n")


def apply(text, adds, drops, mt, today):
    for iid, why in drops:   # 지우지 않고 종료로
        m = re.search(rf"(?ms)^  - id: {re.escape(iid)}\n(.*?)(?=^  - id: |^\S)", text)
        if not m:
            continue
        body = re.sub(r"(?m)^    status: 관심[ \t]*$", f"    status: 종료\n    ended: {today}\n    ended_reason: \"자동 제외 — {why}\"", m[1], count=1)
        text = text[:m.start(1)] + body + text[m.end(1):]
    if adds:   # holdings 끝(events: 위 주석 앞)에 붙인다
        cut = re.search(r"(?m)^(?:#.*\n)*events:", text)
        pos = cut.start() if cut else len(text)
        text = text[:pos].rstrip("\n") + "\n" + "".join(block(i, mt[i], today) for i in adds) + "\n" + text[pos:]
    return text


def log(rows):
    new = not LOG.exists()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["date", "action", "id", "ticker", "alpha", "composite", "buy_call", "reason"])
        w.writerows(rows)


def _entry_gate(today):
    """(id, 티커) → (통과 여부, 미충족 기준 목록) — watch_review.py 편입 기준"""
    import watch_review as wr
    c, ctx, d = wr.cfg(), wr.context(), date.fromisoformat(today)

    def gate(iid, ticker):
        f = wr.facts({"id": iid, "ticker": ticker}, d, ctx)
        miss = [k for k, (v, _) in wr.entry(f, c, d).items() if v is not True]
        return not miss, miss
    return gate


def entry_ok(iid, ticker, today=None):
    """실적 점검 경로(earnings_sweep.finalize)도 같은 편입 심사를 거치게(2026-11-16)"""
    return _entry_gate(today or date.today().isoformat())(iid, ticker)


def run(dry=False, today=None, entry_gate=None):
    c = yaml.safe_load(CFG.read_text(encoding="utf-8"))
    text = PORT.read_text(encoding="utf-8")
    holdings = yaml.safe_load(text).get("holdings") or []
    today = today or datetime.now(KST).date().isoformat()
    st = jload(STATE, {})
    mt = metrics()
    adds, drops = decide(holdings, mt, c, st, today)
    tick = {h["id"]: h.get("ticker") for h in holdings}
    out = {"add": [{"id": i, "ticker": mt[i].get("ticker"), "alpha": mt[i].get("alpha"), "composite": mt[i].get("composite"), "buy_call": bool(mt[i].get("buy"))} for i in adds],
           "remove": [{"id": i, "ticker": tick.get(i), "reason": w} for i, w in drops],
           # 알파는 편입 기준을 넘는데 종합 점수가 없어 판정하지 못한 종목 — 다음 회차 composite_in.json에 TradingView 지표를 넣는다(발굴 누락 방지)
           "need_composite": sorted(mt[i].get("ticker") or i for i, m in mt.items() if (m.get("alpha") or 0) >= c["add"]["alpha_min"] and m.get("composite") is None
                                    and i not in {h["id"] for h in holdings if h.get("status") in ("보유", "관심")})}
    # 편입 기준(watch_review.entry) — 하나라도 미충족·미확인이면 넣지 않고 '편입 후보'로만 남긴다
    gate = entry_gate or _entry_gate(today)
    held_rows, cand_rows = [], []
    for a in out["add"]:
        ok, miss = gate(a["id"], a["ticker"])
        (held_rows if ok else cand_rows).append({**a, "missing": miss})
    out["add"] = held_rows
    out["candidates"] = cand_rows
    proposals = [{"kind": "편입", **x} for x in held_rows] + [{"kind": "편입 후보", **x} for x in cand_rows] + [{"kind": "제외 후보", **r} for r in out["remove"]]
    if not dry:
        if out["add"]:
            PORT.write_text(apply(text, [a["id"] for a in out["add"]], [], mt, today), encoding="utf-8")   # 제외는 반영하지 않는다
        log([[today, "편입", a["id"], a["ticker"], a["alpha"], a["composite"], a["buy_call"], ""] for a in out["add"]] +
            [[today, "편입 후보", x["id"], x["ticker"], x["alpha"], x["composite"], x["buy_call"], "기준 미충족: " + ", ".join(x["missing"])] for x in cand_rows] +
            [[today, "제외 후보", r["id"], r["ticker"], mt.get(r["id"], {}).get("alpha"), mt.get(r["id"], {}).get("composite"), "", r["reason"] + " — 마스터 승인 대기"] for r in out["remove"]])
        PROPOSALS.write_text(json.dumps(proposals, ensure_ascii=False, indent=1), encoding="utf-8")
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    return out


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(run(dry="--dry" in argv), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
