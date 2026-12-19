"""Bluesky 관심 조회 도우미 (2026-12-19 마스터 승인 Bluesky 1단계 "Go with stage 1" — 사용처: Pulse 관심 급증·Analysis 관심도 절·기사 소재 후보)

입력: knowledge/models/discovery/attention.csv의 bluesky 줄(radar/retail_channels.py bsky_count — 7일 글 수만, 본문·작성자 없음)과
      attention_latest.json(다른 투자자 원천의 가속). 결정론, 모델 없음.
  line(eid)      → 'Bluesky 7일 n건(4주 전 대비 ±x%)' 또는 '기준선 쌓는 중' / 한·일·대만 종목·자료 없음은 None
  surges(today)  → 4주 기준선 대비 급증 + 다른 원천과 수렴한 종목(Pulse). Bluesky만 오른 건은 solo로 따로(기록용)
커뮤니티 신호는 S1 — 주장이 아니고, 관심 급증은 주가·펀더멘털 변화가 아니다(금지표).
"""
import csv
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

DISC = common.ROOT / "knowledge" / "models" / "discovery"
CSV = DISC / "attention.csv"
LATEST = DISC / "attention_latest.json"
BASE_DAYS = 21        # 기준선이 이만큼 쌓이기 전에는 급증을 판정하지 않는다(4주 창 중 3주)
SURGE_X = 2.0         # 최근 7일 ÷ 기준선(이전 7·14·21·28일 전 값 평균)
SURGE_MIN = 30        # 최근 7일 글 수 하한 — 몇 건짜리 종목의 비율 잡음
CONVERGE_ACCEL = 1.5  # 다른 투자자 원천 가속(attention_latest by_source accel)이 이 이상이면 수렴


def series(path=None):
    """{id: {날짜: 7일 글 수}}"""
    out = {}
    p = Path(path or CSV)
    if not p.exists():
        return out
    with p.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("source") == "bluesky" and r.get("count7d") not in (None, ""):
                out.setdefault(r["id"], {})[r["date"]] = float(r["count7d"])
    return out


def stats(s, today=None):
    """(최근 날짜, 최근 값, 기준선, 쌓인 일수, 4주 전 대비 비율)"""
    if not s:
        return None
    last = max(s)
    t = date.fromisoformat(last)
    past = [s.get((t - timedelta(days=k)).isoformat()) for k in (7, 14, 21, 28)]
    past = [x for x in past if x is not None]
    span = (t - date.fromisoformat(min(s))).days
    base = sum(past) / len(past) if past else None
    ago = s.get((t - timedelta(days=28)).isoformat())
    return {"date": last, "n": s[last], "base": base, "days": span,
            "chg": (s[last] - ago) / ago if ago else None}


def line(eid, ser=None):
    st = stats((ser if ser is not None else series()).get(eid))
    if not st:
        return None
    s = f"Bluesky 7일 {int(st['n']):,}건"
    if st["chg"] is not None:
        s += f"(4주 전 대비 {st['chg'] * 100:+.0f}%)"
    elif st["days"] < BASE_DAYS:
        s += f"(기준선 쌓는 중 {st['days']}일)"
    return s


def surges(ser=None, latest=None):
    """→ {"converge": [...], "solo": [...]} — 항목 {id, n, base, x, others}"""
    ser = ser if ser is not None else series()
    if latest is None:
        try:
            latest = json.loads(LATEST.read_text(encoding="utf-8")).get("rows") or {}
        except Exception:
            latest = {}
    out = {"converge": [], "solo": []}
    for eid, s in ser.items():
        st = stats(s)
        if not st or st["days"] < BASE_DAYS or not st["base"] or st["n"] < SURGE_MIN:
            continue
        x = (st["n"] + 1) / (st["base"] + 1)
        if x < SURGE_X:
            continue
        others = [k for k, v in ((latest.get(eid) or {}).get("by_source") or {}).items()
                  if k != "bluesky" and (v.get("accel") or 0) >= CONVERGE_ACCEL]
        row = {"id": eid, "n": int(st["n"]), "base": round(st["base"], 1), "x": round(x, 2), "others": others}
        out["converge" if others else "solo"].append(row)
    for k in out:
        out[k].sort(key=lambda r: -r["x"])
    return out


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) > 1 and sys.argv[1] != "--surges":
        print(line(sys.argv[1]) or "자료 없음")
    else:
        print(json.dumps(surges(), ensure_ascii=False, indent=1))
