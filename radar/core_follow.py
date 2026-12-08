"""Chiip 핵심 팔로우 명단 — 발굴한 종목 + 섹터 대표·대형 종목, 알파 높은 순 (마스터 지시 2026-12-07
"신규 종목 발굴을 넘어 발굴한 종목은 리스트에 넣어 두고 알파가 높은 순으로 소식을 가져와 정보를 실시간으로 알려주고 알파를 산정하고 리포트를 쓰고
포트폴리오 매니지먼트하는 게 Chiip의 핵심 역할이다 … 특히 대형 종목들과 섹터를 대표하는 종목들은 반드시 팔로업하라")

명단(knowledge/models/discovery/core_follow.json):
  ① 발굴 — 신규 발굴 할당 장부(daily_new.csv) 전부(알파 결과와 무관하게 남는다)
  ② 섹터 대표·대형 — config/industry_taxonomy.yaml members의 GICS 세부 산업 74개마다 fiscal 목록 앞 TOP_N(시가총액 큰 순으로 적힌 목록) + assigned
  ③ 알파 판단을 받은 종목 전부(knowledge/models/alpha/latest.json rows)
  각 종목에 알파(없으면 null)·출처를 달고 알파 높은 순(미산정은 뒤, 섹터 대표 먼저)으로 정렬한다.
쓰임: gate.extra_focus()·watch_ids()가 이 id를 더해 공시·IB 커버리지·보도자료·실적·콘퍼런스를 상시 수집한다.
      Pulse는 한 회차에 보낼 건이 상한보다 많으면 이 순위(rank)가 앞선 종목부터 보낸다(docs/tasks/chiip-pulse.md).
      알파가 없는 섹터 대표는 하루 ALPHA_PER_DAY개씩 v2_queue '알파 산정'으로 올린다.
사용: py radar/core_follow.py [--top 20]   / run_hourly 180분
"""
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

ROOT = common.ROOT
OUT = ROOT / "knowledge" / "models" / "discovery" / "core_follow.json"
TOP_N = 5
MAINLAND = ("cn-", "sh-", "sz-")   # 상해·심천 상장 id 앞머리 — 홍콩(hk-)은 허용
ALPHA_PER_DAY = 10


def _code_map():
    """티커·코드 → id (글로벌 명부 + valuation·earnings_watch)"""
    m = {}
    g = ROOT / "knowledge" / "models" / "universe" / "global.csv"
    if g.exists():
        with g.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                m.setdefault(r["code"].upper(), r["id"])
    for path in ("config/valuation.yaml", "config/earnings_watch.yaml"):
        y = common.load_yaml(path) or {}
        for u in (y.get("universe") or []) + (y.get("extra") or []):
            c = str(u.get("code") or "").upper().split(".")[0]
            if c:
                m[c] = u["id"]   # 기존 id(co-…)를 우선 — 판단 이력과 같은 id
    return m


def build():
    cm = _code_map()
    ent = {}

    def add(i, src, name=None):
        if not i or str(i).startswith(MAINLAND):   # 중국 본토 A주는 팔로업하지 않는다(2026-12-08 마스터 지시 "내가 투자할 수 없는 중국 본토(심천, 상해 등) 종목은 팔로업하지 마라. 홍콩 상장 중국 주식은 해도 된다")
            return
        e = ent.setdefault(i, {"id": i, "name": name or i, "src": []})
        if src not in e["src"]:
            e["src"].append(src)

    tax = common.load_yaml("config/industry_taxonomy.yaml") or {}
    for sub, v in (tax.get("members") or {}).items():
        for tk in list((v or {}).get("fiscal") or [])[:TOP_N] + list((v or {}).get("assigned") or [])[:2]:
            add(cm.get(str(tk).upper()), f"섹터 대표:{sub}", str(tk))
    log = ROOT / "knowledge" / "models" / "discovery" / "daily_new.csv"
    if log.exists():
        with log.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                add(r["id"], "신규 발굴", r.get("name"))
    try:
        rows = json.loads((ROOT / "knowledge" / "models" / "alpha" / "latest.json").read_text(encoding="utf-8")).get("rows") or {}
    except (OSError, ValueError):
        rows = {}
    for k, v in rows.items():
        add(k, "알파 산정", v.get("name"))
    for k, e in ent.items():
        a = (rows.get(k) or {}).get("total")
        e["alpha"] = float(a) if a is not None else None
        if rows.get(k, {}).get("name"):
            e["name"] = rows[k]["name"]
    order = sorted(ent.values(), key=lambda e: (e["alpha"] is None, -(e["alpha"] or 0), not any(s.startswith("섹터 대표") for s in e["src"])))
    for n, e in enumerate(order, 1):
        e["rank"] = n
    doc = {"as_of": common.iso(common.now_kst()), "n": len(order), "rows": order}
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return doc


def follow_ids():
    try:
        return {r["id"] for r in json.loads(OUT.read_text(encoding="utf-8"))["rows"]}
    except (OSError, ValueError, KeyError):
        return set()


def rank():
    """id → 순위(작을수록 먼저) — Pulse 발송 순서"""
    try:
        return {r["id"]: r["rank"] for r in json.loads(OUT.read_text(encoding="utf-8"))["rows"]}
    except (OSError, ValueError, KeyError):
        return {}


def queue_unscored(doc, n=ALPHA_PER_DAY):
    """알파가 없는 섹터 대표를 하루 n개 알파 산정 대기열로"""
    st = common.load_state("core_follow", {})
    today = common.now_kst().date().isoformat()
    if st.get("date") == today:
        return 0
    sys.path.insert(0, str(ROOT / "scripts" / "valuation" / "v2"))
    import alpha_watch
    queued = {x["id"] for x in alpha_watch.load_queue()}
    k = 0
    for e in doc["rows"]:
        if k >= n:
            break
        if e["alpha"] is None and any(s.startswith("섹터 대표") for s in e["src"]) and e["id"] not in queued:
            k += bool(alpha_watch.enqueue(e["id"], e["name"], f"섹터 대표 팔로업 — {e['src'][0]} (알파 미산정)", "알파 산정"))
    common.save_state("core_follow", {"date": today, "queued": k})
    return k


def run():
    doc = build()
    k = queue_unscored(doc)
    return (f"핵심 팔로우 {doc['n']}종목 · 섹터 대표 알파 대기열 {k}", 0)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    doc = build()
    top = int(argv[argv.index("--top") + 1]) if "--top" in argv else 15
    print(f"핵심 팔로우 {doc['n']}종목")
    for e in doc["rows"][:top]:
        print(e["rank"], e["id"], e["name"], e["alpha"], "·", ", ".join(e["src"][:2]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
