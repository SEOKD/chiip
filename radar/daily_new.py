"""Chiip 신규 발굴 할당 — 하루 20종목, 한 번도 알파를 매기지 않은 종목만 (마스터 지시 2026-12-07
"요새 보면 다루는 종목만 다룬다. 하루에 20종목씩 새로운 종목을 발굴하고 알파를 산정한 이후 알파 점수가 5.0점 이상인 경우 텐배거 리포트를 쓰고
포트폴리오 조건에 부합할 경우 와치리스트에 넣고, 공시든 커버리지든 프레스든 어닝이든 지속적으로 이벤트를 팔로우업하는 구조를 만들어라")

흐름(기존 사슬에 '신규' 할당을 붙인다):
  ① 여기: 알파 판단 이력(knowledge/models/alpha/judgments/*.csv·latest.json)·대기열에 한 번도 없던 종목 20개를 고른다.
     후보 순서 — 최근 7일 Spotlight 감지(주목 점수 순) → 발굴 원천 파일(leads·rotation·enabler·quiet·insider·retail·asia·attention)
     → 그래도 모자라면 글로벌 명부(knowledge/models/universe/global.csv) 미국 종목을 날짜 시드로 돌려 채운다(같은 종목이 다시 뽑히지 않는다).
  ② v2_queue '알파 산정'(reason '신규 발굴 …', spot 2.5로 처리 순서를 앞당김) → chiip-valuation-queue가 알파를 매긴다.
  ③ 알파 ≥ 5.0 → gate.extra_focus(알파 pass)로 공시·IB 커버리지·보도자료·실적 레이더 상시 추적 + TradingView 와치리스트(tv_sync)
     + Analysis 대기열(pick_report — 업사이드 10%·손익비 1.0 관문은 그대로) → 리포트 등급이 Portfolio 조건(config/watchlist.yaml)이면 관심 종목.
  ④ 이 파일은 신규 발굴 장부(knowledge/models/discovery/daily_new.csv)에 남기고, 알파 결과를 다음 날 채워 적중률(5.0 이상 비율)을 잰다.
사용: py radar/daily_new.py            # 오늘 할당(이미 했으면 건너뜀)
      py radar/daily_new.py --dry      # 고르기만
      py radar/daily_new.py --stats    # 지난 할당의 알파 5.0 이상 비율
run_hourly 60분 — 하루 한 번(08시 이후 첫 회차)만 실제로 넣는다.
"""
import csv
import json
import random
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

ROOT = common.ROOT
DAILY_N = 20
SPOT = 2.5          # 대기열 처리 순서 — Spotlight 문턱(1.5)보다 위, 실적 단독(2.0)보다 위
STATE = "daily_new"
LOG = ROOT / "knowledge" / "models" / "discovery" / "daily_new.csv"
DISC = ROOT / "knowledge" / "models" / "discovery"
JUDG = ROOT / "knowledge" / "models" / "alpha" / "judgments"
SOURCES = ["leads.csv", "rotation_candidates.json", "enabler_latest.json", "quiet_latest.json", "insider_latest.json",
           "retail_latest.json", "asia_candidates.json", "attention_latest.json"]


def seen_ids():
    """알파를 한 번이라도 매겼거나 대기 중이거나 신규 할당을 받은 종목"""
    s = set()
    for f in JUDG.glob("*.csv"):
        with f.open(encoding="utf-8", newline="") as fh:
            s |= {r["id"] for r in csv.DictReader(fh) if r.get("id")}
    try:
        s |= set((json.loads((ROOT / "knowledge" / "models" / "alpha" / "latest.json").read_text(encoding="utf-8")).get("rows") or {}))
    except (OSError, ValueError):
        pass
    try:
        s |= {x["id"] for x in json.loads((common.STATE / "v2_queue.json").read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        pass
    if LOG.exists():
        with LOG.open(encoding="utf-8", newline="") as fh:
            s |= {r["id"] for r in csv.DictReader(fh)}
    return s


def _ids_in(obj, out):
    """JSON 어디에 있든 'id' 값(회사 id 모양)을 순서대로"""
    if isinstance(obj, dict):
        v = obj.get("id") or obj.get("cand_id")
        if isinstance(v, str) and "-" in v and len(v) < 40:
            out.append((v, obj.get("name") or obj.get("company") or v))
        for x in obj.values():
            _ids_in(x, out)
    elif isinstance(obj, list):
        for x in obj:
            _ids_in(x, out)


def candidates(today):
    out = []
    p = DISC / "spotlight_log.csv"   # ① 최근 7일 주목 감지
    if p.exists():
        since = (today - timedelta(days=7)).isoformat()
        with p.open(encoding="utf-8", newline="") as fh:
            rows = [r for r in csv.DictReader(fh) if r.get("date", "") >= since and r.get("id")]
        rows.sort(key=lambda r: -float(r.get("score") or 0))
        out += [(r["id"], r.get("name") or r["id"], f"주목 감지 {r.get('date')} {r.get('cats')}") for r in rows]
    for name in SOURCES:   # ② 발굴 원천 파일
        f = DISC / name
        if not f.exists():
            continue
        found = []
        try:
            if f.suffix == ".csv":
                with f.open(encoding="utf-8", newline="") as fh:
                    for r in csv.DictReader(fh):
                        i = r.get("id") or r.get("cand_id")
                        if i:
                            found.append((i, r.get("name") or r.get("company") or i))
            else:
                _ids_in(json.loads(f.read_text(encoding="utf-8")), found)
        except (OSError, ValueError):
            continue
        out += [(i, n, f"발굴 원천 {name}") for i, n in found]
    g = ROOT / "knowledge" / "models" / "universe" / "global.csv"   # ③ 명부 순환(미국, 날짜 시드)
    if g.exists():
        with g.open(encoding="utf-8", newline="") as fh:
            us = [(r["id"], r["name"] or r["code"]) for r in csv.DictReader(fh) if r["market"] == "us" and r.get("name") and not _shell(r)]
        random.Random(today.toordinal()).shuffle(us)
        out += [(i, n, "글로벌 명부 순환(미국)") for i, n in us]
    return out


_SHELL = ("ACQUISITION", " TRUST", " FUND", "WARRANT", " UNITS", " ETF", "PREFERRED", " NOTES", "CAPITAL CORP")


def _shell(r):
    """명부 순환에서 뺄 것 — 기업 인수 목적 회사(SPAC)·신탁·펀드·워런트·우선주·채권형(2026-12-08: 순환 표본에 이런 이름이 섞여 알파 산정 몫을 낭비)"""
    n = f" {str(r.get('name') or '').upper()}"
    c = str(r.get("code") or "").upper()
    return any(s in n for s in _SHELL) or "-" in c or "." in c or (len(c) == 5 and c[-1] in "UWR")   # 5자 끝 U·W·R = SPAC 유닛·워런트·권리


_TK = None


def ticker(i):
    """id → 시장:티커 — 같은 회사의 다른 id(co-onto·us-onto)를 한 종목으로 본다"""
    global _TK
    if _TK is None:
        _TK = {}
        g = ROOT / "knowledge" / "models" / "universe" / "global.csv"
        if g.exists():
            with g.open(encoding="utf-8", newline="") as fh:
                for r in csv.DictReader(fh):
                    _TK[r["id"]] = f"{r['market']}:{r['code'].upper()}"
        for path in ("config/valuation.yaml", "config/earnings_watch.yaml"):
            y = common.load_yaml(path) or {}
            for u in (y.get("universe") or []) + (y.get("extra") or []):
                c = str(u.get("code") or "").upper()
                if c.endswith(".US"):
                    _TK[u["id"]] = "us:" + c[:-3]
    if i in _TK:
        return _TK[i]
    if i.startswith("us-"):
        return "us:" + i[3:].upper()
    return i


def pick(today, n=DAILY_N):
    seen, got, ids = seen_ids(), [], set()
    seen_tk = {ticker(x) for x in seen}
    for i, name, why in candidates(today):
        if i in seen or i in ids or ticker(i) in seen_tk:
            continue
        ids.add(i)
        seen_tk.add(ticker(i))
        got.append({"id": i, "name": name, "why": why})
        if len(got) >= n:
            break
    return got


def run(today=None, dry=False):
    today = today or common.now_kst().date()
    st = common.load_state(STATE, {})
    if st.get("date") == today.isoformat() and not dry:
        return ("오늘 할당 끝", 0)
    if common.now_kst().hour < 8 and not dry:
        return ("08시 전", 0)
    rows = pick(today)
    if dry:
        return (rows, 0)
    sys.path.insert(0, str(ROOT / "scripts" / "valuation" / "v2"))
    import alpha_watch
    q_new = 0
    for r in rows:
        q_new += bool(alpha_watch.enqueue(r["id"], r["name"], f"신규 발굴 {today.isoformat()}: {r['why']}"[:380], "알파 산정"))
    q = alpha_watch.load_queue()
    pick_ids = {r["id"] for r in rows}
    for x in q:
        if x["id"] in pick_ids and x["kind"] == "알파 산정":
            x["spot"] = max(float(x.get("spot") or 0), SPOT)
    alpha_watch.QUEUE.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    new_file = not LOG.exists()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["date", "id", "name", "why"])
        if new_file:
            w.writeheader()
        for r in rows:
            w.writerow({"date": today.isoformat(), **r})
    st.update({"date": today.isoformat(), "n": len(rows)})
    common.save_state(STATE, st)
    return (f"신규 {len(rows)}종목 할당 · 대기열 {q_new}", 0)


def stats():
    if not LOG.exists():
        return {}
    try:
        rows = (json.loads((ROOT / "knowledge" / "models" / "alpha" / "latest.json").read_text(encoding="utf-8")).get("rows") or {})
    except (OSError, ValueError):
        rows = {}
    with LOG.open(encoding="utf-8", newline="") as fh:
        log = list(csv.DictReader(fh))
    scored = [r for r in log if r["id"] in rows and rows[r["id"]].get("total") is not None]
    hit = [r for r in scored if float(rows[r["id"]]["total"]) >= 5.0]
    return {"할당": len(log), "알파 산정 완료": len(scored), "5.0 이상": len(hit), "5.0 이상 종목": [r["id"] for r in hit][-20:]}


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if "--stats" in argv:
        print(json.dumps(stats(), ensure_ascii=False, indent=1))
    elif "--dry" in argv:
        for r in run(dry=True)[0]:
            print(r["id"], r["name"], "·", r["why"])
    else:
        print(run()[0])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
