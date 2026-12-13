"""각국 CPI(소비자물가) — 발표되면 바로 대시보드·텔레그램에 반영 (마스터 지시 2026-12-13 "각 국 11월 CPI 리포트를 대시보드에 반영해 업데이트하라"
· 같은 날 "물가(CPI, PPI) 지표가 뜨면 바로 반영하도록 시스템을 설계하라")

나라마다 헤드라인·근원의 전년 동월비(%)를 공식 API로 받는다. 모델 없음(run_hourly 60분). 새 달이 나오면 개인 텔레그램 한 통.
  미국   FRED CPIAUCSL·CPILFESL(지수 → 전년비 계산)                         BLS 원자료, FRED_API_KEY
  유로존 Eurostat teicp000(PCH_M12, 속보 포함) EA·독일·프랑스·이탈리아·스페인   2026년부터 유로존 21개국(불가리아 가입)
  영국   ONS 시계열 D7G7(CPI 전년비)·DKO8(근원)                              공식 JSON
  일본   e-Stat 0004052037(2025년 기준) 全国 総合·生鮮食品を除く総合, 東京都区部 総合(전국보다 약 3주 먼저) ESTAT_APP_ID
  한국   한국은행 ECOS 901Y009 총지수·901Y010 농산물및석유류제외(지수 → 전년비 계산) ECOS_API_KEY
  중국   미수록(공식 API 경로 미확인 — 국가통계국 웹은 자동 수집 경로가 없다)
출력 knowledge/models/consumer_trends/cpi_world.json · 대시보드 dataset cpiworld(scripts/consumer/board_export.py가 함께 내보낸다).
"""
import json
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

OUT = common.ROOT / "knowledge" / "models" / "consumer_trends" / "cpi_world.json"
STATE = "cpi_world"
UA = {"User-Agent": "Chiip research bot (personal, non-commercial)"}


def _j(url, timeout=60):
    return json.loads(common.http_get(url, headers=UA, timeout=timeout))


def yoy_from_index(s):
    """{YYYY-MM: 지수} → {YYYY-MM: 전년비 %}"""
    out = {}
    for m, v in s.items():
        p = f"{int(m[:4]) - 1}{m[4:]}"
        if p in s and s[p]:
            out[m] = round((v / s[p] - 1) * 100, 2)
    return out


def us(env):
    k = env.get("FRED_API_KEY")
    rows = []
    for sid, measure in (("CPIAUCSL", "헤드라인"), ("CPILFESL", "근원(식품·에너지 제외)")):
        js = _j("https://api.stlouisfed.org/fred/series/observations?" + urllib.parse.urlencode(
            {"series_id": sid, "api_key": k, "file_type": "json", "observation_start": "2024-01-01"}))
        s = {o["date"][:7]: float(o["value"]) for o in js["observations"] if o["value"] not in (".", "")}
        rows.append(("us", "미국", measure, yoy_from_index(s), "BLS(FRED 경유)"))
    return rows


def eu():
    rows = []
    d = _j("https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/teicp000?format=JSON&lang=EN&unit=PCH_M12&sinceTimePeriod=2025-01")
    ids, size = d["id"], d["size"]
    idx = {k: d["dimension"][k]["category"]["index"] for k in ids}
    for geo, name in (("EA", "유로존"), ("DE", "독일"), ("FR", "프랑스"), ("IT", "이탈리아"), ("ES", "스페인")):
        if geo not in idx["geo"]:
            continue
        s = {}
        for t, ti in idx["time"].items():
            pos = 0
            for k, n in zip(ids, size):
                i = {"geo": idx["geo"][geo], "time": ti}.get(k, 0)
                pos = pos * n + i
            v = d["value"].get(str(pos))
            if v is not None:
                s[t] = float(v)
        rows.append(("eu" if geo == "EA" else geo.lower(), name, "헤드라인(HICP)", s, "Eurostat(속보 포함)"))
    return rows


def uk():
    rows = []
    mon = {m: i for i, m in enumerate(["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"], 1)}
    for sid, measure in (("d7g7", "헤드라인"), ("dko8", "근원(에너지·식품·주류·담배 제외)")):
        d = _j(f"https://www.ons.gov.uk/economy/inflationandpriceindices/timeseries/{sid}/mm23/data")
        s = {f"{x['date'][:4]}-{mon[x['date'][5:8]]:02d}": float(x["value"]) for x in d.get("months") or [] if x["date"][:4] >= "2024"}
        rows.append(("uk", "영국", measure, s, "ONS"))
    return rows


def jp(env):
    a = env.get("ESTAT_APP_ID")
    rows = []
    for area, name, cats in (("00000", "일본", (("0001", "헤드라인"), ("0161", "근원(신선식품 제외)"))), ("13100", "일본(도쿄 속보)", (("0001", "헤드라인"),))):
        for code, measure in cats:
            q = {"appId": a, "statsDataId": "0004052037", "cdTab": "3", "cdCat01": code, "cdArea": area, "cdTimeFrom": "2025000101"}
            d = _j("https://api.e-stat.go.jp/rest/3.0/app/json/getStatsData?" + urllib.parse.urlencode(q), timeout=90)
            vals = (d["GET_STATS_DATA"].get("STATISTICAL_DATA") or {}).get("DATA_INF", {}).get("VALUE") or []
            vals = vals if isinstance(vals, list) else [vals]
            s = {}
            for v in vals:
                t = v.get("@time", "")
                if len(t) == 10 and t[6:8] != "00" and v.get("$") not in (None, "-", "***"):
                    s[f"{t[:4]}-{t[6:8]}"] = float(v["$"])
            rows.append(("jp" if area == "00000" else "jp-tokyo", name, measure, s, "総務省統計局(e-Stat)"))
    return rows


def kr(env):
    k = env.get("ECOS_API_KEY")
    rows = []
    for stat, item, measure in (("901Y009", "0", "헤드라인"), ("901Y010", "QB", "근원(농산물·석유류 제외)")):
        d = _j(f"https://ecos.bok.or.kr/api/StatisticSearch/{k}/json/kr/1/60/{stat}/M/202401/209912/{item}")
        s = {f"{r['TIME'][:4]}-{r['TIME'][4:6]}": float(r["DATA_VALUE"]) for r in (d.get("StatisticSearch") or {}).get("row") or []}
        rows.append(("kr", "한국", measure, yoy_from_index(s), "통계청(한국은행 ECOS 경유)"))
    return rows


def run(alert=True):
    env = common.load_env()
    rows, errors = [], []
    for name, fn in (("us", lambda: us(env)), ("eu", eu), ("uk", uk), ("jp", lambda: jp(env)), ("kr", lambda: kr(env))):
        try:
            rows += fn()
        except Exception as exc:
            errors.append(f"{name}: {type(exc).__name__}: {str(exc)[:100]}")
    out = []
    for cid, country, measure, s, src in rows:
        if not s:
            continue
        ms = sorted(s)
        last = ms[-1]
        prev = ms[-2] if len(ms) > 1 else None
        out.append({"id": f"{cid}-{'core' if measure.startswith('근원') else 'head'}", "country": country, "measure": measure, "month": last,
                    "yoy_pct": s[last], "prev_month": prev, "prev_pct": s.get(prev) if prev else None,
                    "chg_pp": round(s[last] - s[prev], 2) if prev else None, "source": src,
                    "series": [{"month": m, "yoy_pct": s[m]} for m in ms[-13:]]})
    order = ["미국", "유로존", "독일", "프랑스", "이탈리아", "스페인", "영국", "일본", "일본(도쿄 속보)", "한국"]
    out.sort(key=lambda r: (order.index(r["country"]) if r["country"] in order else 99, r["id"].endswith("core")))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"as_of": common.iso(common.now_kst()), "rows": out, "errors": errors,
                               "missing": ["중국(공식 API 경로 미확인)"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    st = common.load_state(STATE, {})
    new = [r for r in out if r["id"].endswith("head") and st.get(r["id"]) not in (None, r["month"])]
    first = not st
    for r in out:
        st[r["id"]] = r["month"]
    common.save_state(STATE, st)
    common.record_health("cpi-world", not (errors and not out), "; ".join(errors[:2]) or None)
    if new and not first:
        import consumer_dash
        consumer_dash.mark("각국 CPI " + "·".join(f"{r['country']} {r['month']}" for r in new))
    if alert and new and not first:
        import notify
        L = ["[Chiip 각국 물가] " + " · ".join(f"{r['country']} {r['month'][5:]}월" for r in new) + " CPI 발표", ""]
        for r in new:
            core = next((x for x in out if x["country"] == r["country"] and x["id"].endswith("core")), None)
            L.append(f"· {r['country']} {r['month']}: 전년 대비 {r['yoy_pct']:+.1f}%" + (f"(전월 {r['prev_pct']:+.1f}%)" if r.get("prev_pct") is not None else "")
                     + (f" · 근원 {core['yoy_pct']:+.1f}%" if core and core["month"] == r["month"] else ""))
        L += ["", "대시보드 '각국 물가'는 다음 Pulse 회차에 바뀝니다. 공개 자료 기반 분석이며 투자 권유가 아님"]
        notify.send("\n".join(L), "P1")
    return f"각국 CPI {len(out)}개 · 새 발표 {len(new)} · 오류 {len(errors)}"


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(run(alert="--no-alert" not in sys.argv))
    for r in json.loads(OUT.read_text(encoding="utf-8"))["rows"]:
        print(f"{r['country']:10} {r['measure']:22} {r['month']} {r['yoy_pct']:+.2f}% (전월 {r['prev_pct']}) · {r['source']}")
    print("오류", json.loads(OUT.read_text(encoding="utf-8"))["errors"])
