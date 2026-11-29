"""삼성 파운드리 웨이퍼 가격 추적 — Silicon Analysts 공개 페이지 (마스터 지시 2026-11-29
"https://siliconanalysts.com/data/wafer-pricing를 Analysis와 Ten-bagger의 데이터 파이프라인으로 사용하라. 삼성 3GAE, 5nm, SF7, 14LPP 가격이
변할 때마다(이중 하나라도) 지난 12개월치 그래프를 그려 텔레그램 제공")

원천: siliconanalysts.com/data/wafer-pricing — robots.txt `Allow: /`, 약관은 '대량 데이터의 상업적 재배포'만 사전 동의 대상(개인 봇 발송·자체 분석 가능).
  페이지는 현재 추정치(평균·범위·근거·신뢰도)만 준다. 과거는 인터넷 아카이브(web.archive.org) 스냅숏으로 되짚는다(--backfill) — 지어내지 않는다.
  값의 성격: 업계 합의·공개 브리핑 기반 '추정 계약가'(실거래 시세 아님, 페이지 confidence 표기를 함께 저장).
저장: knowledge/models/wafer_price.csv (date, node_key, foundry, avg, low, high, confidence, source, url, fetched_at) — 전 파운드리·노드 행을 다 남긴다(Analysis·Ten-bagger 재료)
알림: 삼성 4개 노드(SAMSUNG) 중 하나라도 평균·범위가 직전 관측과 다르면 12개월 그림 + 캡션 1통(개인 텔레그램)
사용: py radar/wafer_price.py --collect | --backfill | --chart | --check(바뀌면 발송) | --latest(Analysis용 JSON)
"""
import csv
import json
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

URL = "https://siliconanalysts.com/data/wafer-pricing"
CSV = common.ROOT / "knowledge" / "models" / "wafer_price.csv"
PNG = common.ROOT / "radar" / "state" / "wafer_price_samsung.png"
STATE = "wafer_price"
FIELDS = ["date", "foundry", "node", "avg", "low", "high", "confidence", "source", "url", "fetched_at"]
SAMSUNG = [("Samsung 3GAE", "3GAE"), ("Samsung 5nm", "5nm"), ("Samsung SF7", "SF7"), ("Samsung 14LPP", "14LPP")]   # (foundry 칸 포함 문자열, 그림 이름)
COLORS = [(0.85, 0.15, 0.2), (0.1, 0.35, 0.75), (0.15, 0.6, 0.3), (0.55, 0.55, 0.55)]
NUM = re.compile(r"[\d,]+")


def _usd(s):
    m = NUM.findall(str(s or ""))
    return [float(x.replace(",", "")) for x in m if x.replace(",", "")]


def parse(text):
    """페이지(또는 아카이브 사본) → [{foundry, node, avg, low, high, confidence, source}] — 'avgPrice'가 있는 행만(마스크 비용 표는 뺀다)"""
    if isinstance(text, bytes):
        text = text.decode("utf-8", "ignore")
    t = text.replace('\\"', '"')
    out, seen = [], set()
    for m in re.finditer(r'\{[^{}]*"avgPrice":"[^"]*"[^{}]*\}', t):
        try:
            d = json.loads(m.group(0).replace("$$", "$"))
        except ValueError:
            continue
        avg, rng = _usd(d.get("avgPrice")), _usd(d.get("priceRange"))
        key = (d.get("foundry"), d.get("node"))
        if not avg or key in seen:
            continue
        seen.add(key)
        out.append({"foundry": d.get("foundry") or "", "node": d.get("node") or "", "avg": avg[0],
                    "low": rng[0] if rng else "", "high": rng[-1] if len(rng) > 1 else "",
                    "confidence": d.get("confidence") or "", "source": (d.get("source") or "")[:200]})
    return out


def rows():
    if not CSV.exists():
        return []
    with CSV.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _write(allr):
    CSV.parent.mkdir(parents=True, exist_ok=True)
    allr = sorted(allr, key=lambda r: (r["date"], r["foundry"], r["node"]))
    with CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS)
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in FIELDS} for r in allr)


def _get(url):
    return common.http_get(url, timeout=40)


def collect(get=None, day=None):
    got = parse((get or _get)(URL))
    if not got:
        common.record_health("src-wafer-price", False, "표 파싱 0행")
        return []
    day = day or common.now_kst().date().isoformat()
    old = [r for r in rows() if r["date"] != day]
    new = [{**g, "date": day, "url": URL, "fetched_at": common.iso(common.now_kst())} for g in got]
    _write(old + new)
    common.record_health("src-wafer-price", True, f"{len(got)}행")
    return new


def backfill():
    """인터넷 아카이브 스냅숏마다 그날 값 — 스냅숏이 없는 달은 비워 둔다"""
    import gpu_daily
    q = f"{gpu_daily.CDX}?url=siliconanalysts.com/data/wafer-pricing&output=json&filter=statuscode:200&collapse=timestamp:8&fl=timestamp,original"
    snaps = json.loads(gpu_daily._wb_get(q))[1:]
    have = {r["date"] for r in rows()}
    add = []
    for ts, orig in snaps:
        day = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
        if day in have:
            continue
        try:
            got = parse(gpu_daily._wb_get(f"https://web.archive.org/web/{ts}id_/{orig}").decode("utf-8", "ignore"))
        except Exception:
            continue
        add += [{**g, "date": day, "url": f"https://web.archive.org/web/{ts}/{orig}", "fetched_at": common.iso(common.now_kst())} for g in got]
    _write(rows() + add)
    print(f"wafer_price: 스냅숏 {len(snaps)}장 · 새 행 {len(add)}")
    return add


def _match(r, key):
    f = r["foundry"].lower()
    k = key.lower()
    if k == "samsung 5nm":
        return f == "samsung 5nm"
    return k.split()[-1] in f and "samsung" in f or f == k


def samsung(rs=None):
    rs = rows() if rs is None else rs
    out = {}
    for key, name in SAMSUNG:
        out[name] = sorted((r["date"], float(r["avg"]), float(r["low"] or r["avg"]), float(r["high"] or r["avg"])) for r in rs if _match(r, key))
    return out


def changes(rs=None):
    """마지막 관측일에 직전 관측과 달라진 삼성 노드 [(이름, 이전, 지금)]"""
    out = []
    for name, pts in samsung(rs).items():
        if len(pts) >= 2 and pts[-1][1:] != pts[-2][1:]:
            out.append((name, pts[-2], pts[-1]))
    return out


def chart(path=PNG, today=None):
    import pymupdf
    from memory_spot import _nice, _txt
    ss = samsung()
    end = date.fromisoformat(today or common.now_kst().date().isoformat())
    d0 = end - timedelta(days=365)
    doc = pymupdf.open()
    page = doc.new_page(width=720, height=420)
    page.draw_rect(page.rect, color=None, fill=(1, 1, 1))
    _txt(page, (36, 34), "삼성 파운드리 웨이퍼 가격", 15, (0.05, 0.05, 0.05))
    _txt(page, (36, 52), f"300mm 웨이퍼 1장 평균 추정가(USD) · 지난 12개월 · 최신 {max((p[-1][0] for p in ss.values() if p), default='')}", 8.5, (0.4, 0.4, 0.4))
    x0, y0, x1, y1 = 70, 80, 600, 360
    vals = [v for p in ss.values() for (_, v, _, _) in p] or [0, 1]
    step = _nice(max(vals) / 5)
    top = (max(vals) // step + 1) * step
    X = lambda d: x0 + (x1 - x0) * (max(date.fromisoformat(d), d0) - d0).days / 365   # noqa: E731
    Y = lambda v: y1 - (y1 - y0) * v / top   # noqa: E731
    v = 0
    while v <= top + 1e-9:
        page.draw_line((x0, Y(v)), (x1, Y(v)), color=(0.9, 0.9, 0.9), width=0.5)
        _txt(page, (x0 - 6, Y(v) + 3), f"${v:,.0f}", 7, (0.45, 0.45, 0.45), right=True)
        v += step
    for k in range(13):
        dm = date(d0.year + (d0.month - 1 + k) // 12, (d0.month - 1 + k) % 12 + 1, 1)
        if d0 <= dm <= end:
            _txt(page, (X(dm.isoformat()) - 8, y1 + 14), dm.strftime("%y.%m"), 6.5, (0.45, 0.45, 0.45))
    for i, (name, pts) in enumerate(ss.items()):
        if not pts:
            continue
        c = COLORS[i]
        # 계단식 — 값은 다음 관측 전까지 유지(추정치는 발표 사이 그대로다). 12개월 전 마지막 값부터 이어 그린다
        before = [p for p in pts if p[0] < d0.isoformat()]
        seq = ([(d0.isoformat(), *before[-1][1:])] if before else []) + [p for p in pts if p[0] >= d0.isoformat()]
        for a, b in zip(seq, seq[1:] + [(end.isoformat(), *seq[-1][1:])]):
            page.draw_line((X(a[0]), Y(a[1])), (X(b[0]), Y(a[1])), color=c, width=1.6)
            if b[1] != a[1]:
                page.draw_line((X(b[0]), Y(a[1])), (X(b[0]), Y(b[1])), color=c, width=1.6)
        last = seq[-1]
        page.draw_circle((x1, Y(last[1])), 2.4, color=c, fill=c)
        _txt(page, (x1 + 6, Y(last[1]) + 3), f"{name} ${last[1]:,.0f}", 7.5, c)
    _txt(page, (36, 392), "계단선: 다음 발표 전까지 같은 값 · 범위·근거·신뢰도는 캡션", 7, (0.45, 0.45, 0.45))
    _txt(page, (36, 408), "자료: Silicon Analysts", 7, (0.5, 0.5, 0.5))
    page.get_pixmap(dpi=150).save(str(path))
    return path


def caption(ch=None):
    ss = samsung()
    ch = changes() if ch is None else ch
    moved = {n for n, _, _ in ch}
    L = ["삼성 파운드리 웨이퍼 가격"]
    for name, pts in ss.items():
        if not pts:
            L.append(f"■ {name} 자료 없음")
            continue
        d, a, lo, hi = pts[-1]
        yr = [p for p in pts if p[0] <= (date.fromisoformat(d) - timedelta(days=365)).isoformat()]
        base = yr[-1] if yr else pts[0]
        chg = (f" · 12개월 {a / base[1] - 1:+.0%}" if yr else f" · {base[0][:7]} 이후 {a / base[1] - 1:+.0%}") if base[1] else ""   # 12개월 전 관측이 없으면 첫 관측 기준이라고 밝힌다
        prev = next((p for n, p, _ in ch if n == name), None)
        mv = f" · 직전 ${prev[1]:,.0f} → ${a:,.0f}" if prev else ""
        L.append(f"■ {name} ${a:,.0f} (범위 ${lo:,.0f}~${hi:,.0f}){chg}{mv}" + (" ← 변동" if name in moved else ""))
    L += ["", "업계 합의·공개 브리핑 기반 추정 계약가(실거래 시세 아님) · 자료: Silicon Analysts"]
    return "\n".join(L)


def latest():
    """Analysis·Ten-bagger용 — 최신 관측일 전 파운드리·노드 행"""
    rs = rows()
    if not rs:
        return {}
    d = max(r["date"] for r in rs)
    return {"as_of": d, "source": URL, "rows": [r for r in rs if r["date"] == d], "samsung": {n: p[-1] if p else None for n, p in samsung(rs).items()}}


def check(send=True):
    """수집 뒤 삼성 4개 노드 중 하나라도 바뀌면 그림 + 캡션 1통(같은 관측일은 한 번)"""
    collect()
    ch = changes()
    st = common.load_state(STATE, {})
    last = max((r["date"] for r in rows()), default=None)
    if not ch or st.get("sent_for") == last:
        return False
    if send:
        import notify
        ok = notify.send_photo(chart(), caption(ch), "P2")
        if ok:
            st["sent_for"] = last
            common.save_state(STATE, st)
        return ok
    return True


def run():
    """run_hourly 6시간 주기 — 수집, 삼성 4개 노드가 바뀌었으면 발송"""
    check()
    return 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    a = sys.argv[1:] or ["--latest"]
    if a[0] == "--collect":
        print(len(collect()), "행")
    elif a[0] == "--backfill":
        backfill()
    elif a[0] == "--chart":
        print(chart())
        print(caption())
    elif a[0] == "--check":
        print(check())
    else:
        print(json.dumps(latest(), ensure_ascii=False, indent=1))
