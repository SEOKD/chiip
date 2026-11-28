"""Ten-bagger → Portfolio 와치리스트 편입 관문 + 포트폴리오 매니지먼트 제언 (마스터 지시 2026-11-29)

마스터 지시: "Ten-bagger 리스트 중 알파 5.0점 넘는 종목 중에서 업사이드가 20% 이상 열려 있고 손익비가 1.0 이상, 구매 등급이 Buy인
종목을 Portfolio 와치리스트에 넣도록 하라 … Ten-bagger와 Analysis를 주기적으로 수행하는 최종 목적은 포트폴리오 매니지먼트다."

규칙(결정론, 모델이 바꾸지 않는다 — 값은 config/watchlist.yaml tenbagger_gate):
  대상   outputs/tenbagger/reports 종목별 최신 양식 3 리포트(scripts/discovery/buy_call.reports), report_days 안
  등급   리포트 규칙 등급을 현재가로 다시 잰다(buy_call.regrade) — Buy·Strong Buy
  조건   알파 ≥ 5.0(alpha/latest.json, 없으면 리포트 값) · 업사이드 ≥ 20% · 손익비 ≥ 1.0 · 킬 미발동
  편입   즉시 config/portfolio.yaml status: 관심, added_by: tenbagger-gate (자동 편입 상한 max_auto와 따로 센다)
  편출   이 관문이 넣은 종목만, 조건 미달이 서로 다른 날 remove_days일 연속이면 status: 종료(pin 제외, 사후 보고)
  현재가 radar/state/composite_in.json 시세. 없으면 리포트 기준가로 재고 '현재가 미확인'으로 표시한다
제언: 통과 종목을 알파 순으로 늘어놓고, 보유 섹터와 다른 섹터를 먼저 보여 준다(분산). 점검 틀·연구 후보이며
매매·비중·금액 지시가 아니다. 마스터 포지션 파일은 읽지 않는다(보유 표시는 portfolio.yaml status만).
사용: py scripts/portfolio/tenbagger_gate.py [--dry] [--daily]
"""
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "discovery"))
sys.path.insert(0, str(ROOT / "scripts" / "tenbagger"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
PORT = ROOT / "config" / "portfolio.yaml"
CFG = ROOT / "config" / "watchlist.yaml"
STATE = ROOT / "radar" / "state" / "tenbagger_gate.json"
LATEST = ROOT / "knowledge" / "models" / "portfolio" / "tenbagger_gate_latest.json"
KST = timezone(timedelta(hours=9))
TAG = "tenbagger-gate"
DEFAULT = {"alpha_min": 5.0, "upside_min": 0.20, "rr_min": 1.0, "grades": ["Strong Buy", "Buy"], "report_days": 45, "remove_days": 2, "suggest_n": 5}
FOOT = "규칙 계산 등급·지표이며 매매·비중·금액 지시가 아님 · 공개 자료 기반 분석이며 투자 권유가 아님"


def cfg():
    c = yaml.safe_load(CFG.read_text(encoding="utf-8")) or {}
    return {**DEFAULT, **(c.get("tenbagger_gate") or {})}


def screen(today, c, reps=None, px=None, alphas=None, killed=()):
    """{id: 행} — 행마다 ok(통과 여부)·why(미달 이유)"""
    import buy_call as bc
    import composite
    reps = bc.reports() if reps is None else reps
    px = bc.prices() if px is None else px
    alphas = composite.alpha_rows() if alphas is None else alphas
    lay = bc.report_layout.config()
    out = {}
    for cid, r in reps.items():
        price = px.get(r["ticker"])
        grade, up, rr = bc.regrade(r, price or r["price"], lay)
        al = bc.alpha_of(r, alphas)
        age = (today - date.fromisoformat(r["date"])).days
        why = []
        if r["ticker"] in killed:
            why.append("킬 조건 발동")
        if al is None or al < c["alpha_min"]:
            why.append(f"알파 {al if al is not None else '없음'} < {c['alpha_min']}")
        if up < c["upside_min"]:
            why.append(f"업사이드 {up:+.0%} < {c['upside_min']:.0%}")
        if rr < c["rr_min"]:
            why.append(f"손익비 {rr:.1f} < {c['rr_min']}")
        if grade not in c["grades"]:
            why.append(f"등급 {grade}")
        if age > c["report_days"]:
            why.append(f"리포트 {r['date']}, {age}일 경과")
        out[cid] = {"id": cid, "ticker": r["ticker"], "company": r.get("company"), "alpha": al, "grade": grade, "upside": up, "rr": rr,
                    "price": price or r["price"], "price_known": price is not None, "report": r["date"], "stem": r.get("stem"),
                    "target_text": r.get("target_text"), "swing": r.get("swing"), "ok": not why, "why": "·".join(why)}
    return out


def _sector(cid, ticker):
    import ops_card
    return ops_card._sector(cid, ticker)


def _streak(st, iid, today, hit):
    book = st.setdefault("fail", {})
    if not hit:
        book.pop(iid, None)
        return 0
    s = book.get(iid)
    if s and s["last"] == today:
        return s["n"]
    book[iid] = {"n": (s["n"] + 1) if s else 1, "last": today}
    return book[iid]["n"]


def block(x, today):
    name = str(x.get("company") or x["ticker"]).replace('"', "'")
    why = f"알파 {x['alpha']:.1f} · {x['grade']} · 업사이드 {x['upside']:+.0%} · 손익비 {x['rr']:.1f} (리포트 {x['report']})"
    return (f"  - id: {x['id']}\n    ticker: \"{x['ticker']}\"\n    name: \"{name}\"\n    names: [\"{name}\"]\n    related: []\n"
            f"    since: {today}\n    status: 관심\n    added_by: {TAG}                 # Ten-bagger 관문(scripts/portfolio/tenbagger_gate.py) — {why}\n")


def apply(text, adds, drops, today):
    for iid, why in drops:   # 지우지 않고 종료로
        m = re.search(rf"(?ms)^  - id: {re.escape(iid)}\n(.*?)(?=^  - id: |^\S)", text)
        if not m or f"added_by: {TAG}" not in m[1]:
            continue
        body = re.sub(r"(?m)^    status: 관심[ \t]*$", f"    status: 종료\n    ended: {today}\n    ended_reason: \"Ten-bagger 관문 미달 — {why}\"\n    reentry: true", m[1], count=1)
        text = text[:m.start(1)] + body + text[m.end(1):]
    if adds:
        cut = re.search(r"(?m)^(?:#.*\n)*events:", text)
        pos = cut.start() if cut else len(text)
        text = text[:pos].rstrip("\n") + "\n" + "".join(block(x, today) for x in adds) + "\n" + text[pos:]
    return text


def decide(holdings, rows, c, st, today):
    live = {h["id"]: h for h in holdings if h.get("status") in ("보유", "관심")}
    live_t = {str(h.get("ticker") or "").upper() for h in live.values()}
    banned = {h["id"] for h in holdings if h.get("status") == "종료" and not h.get("reentry")
              and h.get("added_by") not in ("chiip", TAG, "earnings-sweep")}   # 마스터가 손으로 뺀 종목은 다시 넣지 않는다
    adds = [x for x in rows.values() if x["ok"] and x["id"] not in live and x["ticker"].upper() not in live_t and x["id"] not in banned]
    drops = []
    for iid, h in live.items():
        if h.get("status") != "관심" or h.get("added_by") != TAG or h.get("pin"):
            continue
        x = rows.get(iid)
        if x is None:
            continue   # 리포트가 없으면 판정하지 않는다(모르면 미확인)
        if _streak(st, iid, today, not x["ok"]) >= c["remove_days"]:
            drops.append((iid, f"{x['why']} {c['remove_days']}일 연속"))
    for x in adds:
        _streak(st, x["id"], today, False)
    return sorted(adds, key=lambda x: -(x["alpha"] or 0)), drops


def suggest(rows, holdings, c):
    """제언 — 통과 종목 중 아직 보유가 아닌 것을 알파 순으로, 보유 섹터와 다른 섹터를 앞에"""
    held = [h for h in holdings if h.get("status") == "보유"]
    held_ids = {h["id"] for h in held}
    held_sec = {_sector(h["id"], h.get("ticker")) for h in held}
    pool = [dict(x, sector=_sector(x["id"], x["ticker"])) for x in rows.values() if x["ok"] and x["id"] not in held_ids]
    for x in pool:
        x["diversifies"] = x["sector"] not in held_sec
    pool.sort(key=lambda x: (not x["diversifies"], not x["price_known"], -(x["alpha"] or 0), -x["upside"]))
    return pool[: c["suggest_n"]], sorted(held_sec)


def run(dry=False, today=None, reps=None, px=None, alphas=None, killed=()):
    c = cfg()
    d = today or datetime.now(KST).date()
    today_s = d.isoformat()
    text = PORT.read_text(encoding="utf-8")
    holdings = yaml.safe_load(text).get("holdings") or []
    st = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    rows = screen(d, c, reps, px, alphas, killed)
    adds, drops = decide(holdings, rows, c, st, today_s)
    sugg, held_sec = suggest(rows, holdings, c)
    out = {"as_of": today_s, "rule": {k: c[k] for k in ("alpha_min", "upside_min", "rr_min", "grades", "report_days")},
           "passed": sorted((x for x in rows.values() if x["ok"]), key=lambda x: -(x["alpha"] or 0)),
           "add": [x["ticker"] for x in adds], "remove": [{"id": i, "reason": w} for i, w in drops],
           "suggest": sugg, "held_sectors": held_sec}
    if not dry:
        if adds or drops:
            PORT.write_text(apply(text, adds, drops, today_s), encoding="utf-8")
        import watchlist
        watchlist.log([[today_s, "편입", x["id"], x["ticker"], x["alpha"], "", x["grade"], f"Ten-bagger 관문 — 업사이드 {x['upside']:+.0%}·손익비 {x['rr']:.1f}"] for x in adds] +
                      [[today_s, "제외", i, "", "", "", "", "Ten-bagger 관문 미달 — " + w] for i, w in drops])
        STATE.parent.mkdir(parents=True, exist_ok=True)
        STATE.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
        LATEST.write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return out


def daily(out):
    r = out["rule"]
    L = [f"**포트폴리오 제언** — Ten-bagger 관문(알파 ≥ {r['alpha_min']} · 업사이드 ≥ {r['upside_min']:.0%} · 손익비 ≥ {r['rr_min']} · {'/'.join(r['grades'])}) 통과 {len(out['passed'])}종목"]
    if out["add"]:
        L.append("새로 관심 편입: " + ", ".join(out["add"]))
    for x in out["remove"]:
        L.append(f"관심 종료: {x['id']} — {x['reason']}")
    L.append(f"담을 후보(보유 섹터 {', '.join(out['held_sectors']) or '없음'} 밖을 먼저):")
    for i, x in enumerate(out["suggest"], 1):
        px = "" if x["price_known"] else " · 현재가 미확인(리포트 기준가로 계산)"
        div = "새 섹터" if x["diversifies"] else "보유 섹터와 겹침"
        L.append(f"{i}. {x['ticker']} ({x['sector']}, {div}) — 알파 {x['alpha']:.1f} · {x['grade']} · 목표 {x['target_text']} · 업사이드 {x['upside']:+.0%} · 손익비 {x['rr']:.1f}{px}"
                 + (f"\n   가를 것: {x['swing']}" if x.get("swing") else ""))
    L.append(FOOT)
    return "\n".join(L)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    out = run(dry="--dry" in argv)
    print(daily(out) if "--daily" in argv else json.dumps(out, ensure_ascii=False, indent=1, default=str))


if __name__ == "__main__":
    main(sys.argv[1:])
