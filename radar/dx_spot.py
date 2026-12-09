"""DRAMeXchange 대시보드 현물가격 — Session Average가 바뀔 때마다 12개월 그림(마스터 지시 2026-11-30
"DRAM Spot Price와 DRAM Module Spot Price를 dramexchange.com 대시보드에서 가져와라. Session Average가 업데이트될 때마다
그래프를 그려 제공하라. 지난 12개월 시계열. NAND Spot Price는 512Gb TLC Wafer Spot Price만. y축을 늘려 변화가 극적으로 보이도록").

원천: www.dramexchange.com 첫 화면(로그인 없이 보이는 표) — 'DRAM Spot Price'(하루 2회 11:00·18:10 GMT+8),
  'Module Spot Price'·'Wafer Spot Price'(주 1회). robots.txt 없음(404).
약관: DRAMeXchange는 TrendForce 사이트다 — 이용약관이 서면 동의 없는 크롤러 수집·복제를 금지한다.
  마스터 결정(2026-11-19 "켜라(개인 봇 한정)", radar/trendforce_spot.py와 같은 조건): 수치는 git 제외 폴더(radar/inbox/trendforce_spot/rows.csv)에만,
  그림은 마스터 개인 텔레그램으로만. 노션·리포트·공개 산출물·커밋에 쓰지 않는다.
보고 시점: 매주 월요일 13~18시(KST) 갱신 때 주 1회만(2026-12-10 마스터 지시). 갱신 판정: 표마다 'Last Update' 시각을 상태에 적어 두고, 바뀐 표만 그림 1장(그 표의 품목 전부) + 캡션 1통.
그림: 지난 365일, y축은 기간 최저~최고에 맞춰 좁힌다(0에서 시작하지 않는다 — 변화를 크게 보이게, 마스터 지시).
run(): run_hourly 60분(모델 없음).
사용: py radar/dx_spot.py            # 읽고 바뀐 표만 보내기(run)
      py radar/dx_spot.py --backfill [20251125]   # 아카이브 스냅숏으로 12개월 이력(모듈표)
      py radar/dx_spot.py --chart dram|module|wafer   # 그림만 만들어 경로 출력(보내지 않음)
"""
import json
import math
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402
import trendforce_spot as T  # noqa: E402   저장 장부(rows.csv)·날짜 읽기·병합을 같이 쓴다

URL = "https://www.dramexchange.com/"
STATE = "dx_spot"
TABLES = {   # 표 머리 → (키, 저장 table 칸, 제목)
    "DRAM Spot Price": ("dram", "DRAM", "DRAM Spot Price"),
    "Module Spot Price": ("module", "DRAM 모듈", "DRAM Spot Price"),
    "Wafer Spot Price": ("wafer", "NAND 웨이퍼", "NAND Wafer Spot Price (TLC)"),
}
WAFER_KEEP = "Wafer 512Gb TLC"
# 2026-12-01 마스터 지시 "NAND Wafer Spot Price는 512Gb TLC와 함께 256Gb, 128Gb도 함께 제공하라. 하나의 그래프에 넣어라"
WAFERS = ["Wafer 512Gb TLC", "Wafer 256Gb TLC", "Wafer 128Gb TLC"]
LINE = [(0.165, 0.471, 0.839), (0.80, 0.33, 0.10), (0.20, 0.60, 0.35)]
# 2026-12-01 마스터 지시 "DRAM Spot Price에 아래 항목만 그려라" — 모듈표의 두 품목만 'DRAM Spot Price'로 그린다. 칩 현물표(dram)는 저장만, 그림·발송 없음
KEEP = {"module": ["DDR5 RDIMM 32GB 4800/5600", "DDR5 UDIMM 16GB 4800/5600"], "wafer": WAFERS}
SEND = ("wafer",)   # 모듈 표는 Chiip Spot "DRAM 모듈 현물가 추이"(radar/spot_report.py)가 보낸다 — 같은 값 두 통 방지(2026-12-04)


def _item(key, name):
    name = re.sub(r"\s+", " ", name).strip()
    return T.canon(name) if key == "dram" else ("Wafer " + name if key == "wafer" else name)


def parse(text):
    """첫 화면 → ({키: 갱신시각}, [행]). 세 표만 읽는다"""
    import gpu_daily
    c = gpu_daily._cells(text)
    upd, rows, key, when = {}, [], None, None
    for i, x in enumerate(c):
        if x.startswith("Last Update"):
            head = c[i - 1].strip() if i else ""
            hit = TABLES.get(head)
            key, when = (hit[0], T._updated(x)) if hit else (None, None)
            if key and when:
                upd[key] = when
            continue
        if not key or not when or x in ("Item", "History", "<Price Notice>") or re.fullmatch(r"[-+0-9.,% ]+", x):
            continue
        nums, pct = [], None
        for y in c[i + 1:i + 9]:
            if re.fullmatch(r"[-+]?[0-9][0-9,]*\.?\d*", y):
                nums.append(T._num(y))
            elif re.fullmatch(r"[-+]?[0-9.]+\s*%", y):
                pct = T._num(y.rstrip("% "))
                break
            else:
                break
        if len(nums) < 5:
            continue
        item = _item(key, x)
        if key == "dram" and not item.startswith("DDR") and re.fullmatch(r"DDR\d\w*", c[i - 1].strip()):
            item = f"{c[i - 1].strip()} {item}"   # 'DDR3' 칸이 따로 붙은 줄 → 'DDR3 4Gb 512Mx8 1600/1866'(아카이브 이력과 같은 이름)
        if key == "wafer" and item not in WAFERS:
            continue
        rows.append({"date": when[:10], "updated": when, "table": TABLES[[k for k, v in TABLES.items() if v[0] == key][0]][1],
                     "item": item, "high": nums[2], "low": nums[3], "avg": nums[4], "chg": pct, "source": "live", "url": URL})
    return upd, rows


def _series(item, since, rows):
    pts = sorted((date.fromisoformat(r["date"]), float(r["avg"])) for r in rows if r["item"] == item and r["avg"] not in ("", None))
    return [p for p in pts if p[0] >= since]


def _panel(page, box, item, pts):
    from memory_spot import _nice, _txt
    x0, y0, x1, y1 = box
    ys = [v for _, v in pts]
    lo, hi = min(ys), max(ys)
    pad = (hi - lo) * 0.06 or hi * 0.02 or 1
    step = _nice((hi - lo + 2 * pad) / 6)
    lo, hi = math.floor((lo - pad) / step) * step, math.ceil((hi + pad) / step) * step   # 0이 아니라 최저 근처에서 — 변화가 크게 보이게
    d0, d1 = pts[0][0], pts[-1][0]
    span = max((d1 - d0).days, 1)
    X = lambda d: x0 + (x1 - x0) * (d - d0).days / span   # noqa: E731
    Y = lambda v: y1 - (y1 - y0) * (v - lo) / (hi - lo)    # noqa: E731
    _txt(page, (x0, y0 - 8), item.replace("Wafer ", "웨이퍼 "), 9.5, T.INK)
    v = lo
    while v <= hi + 1e-9:
        page.draw_line((x0, Y(v)), (x1, Y(v)), color=T.GRID, width=0.5)
        _txt(page, (x0 - 4, Y(v) + 3), f"${v:,.0f}" if step >= 1 else f"${v:,.2f}", 7, T.MUTED, right=True)
        v += step
    m = date(d0.year, d0.month, 1)
    while m <= d1:
        if m >= d0:
            _txt(page, (X(m) - 6, y1 + 11), f"{m.month}월", 7, T.MUTED)
        m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
    xy = [(X(d), Y(v)) for d, v in pts]
    if len(xy) > 1:
        page.draw_polyline(xy, color=T.BLUE, width=1.5)
    page.draw_circle(xy[-1], 2.8, color=T.SURF, fill=T.BLUE, width=1.0)
    yr = [p for p in pts if p[0] <= d1 - timedelta(days=330)]
    tail = f" · 12개월 {pts[-1][1] / yr[-1][1] - 1:+.0%}" if yr else f" · {d0.strftime('%y/%m/%d')} 대비 {pts[-1][1] / pts[0][1] - 1:+.0%}"
    _txt(page, (x1, y0 - 8), f"${pts[-1][1]:,.2f}{tail}", 8.5, T.INK, right=True)


def chart(key, rows=None, today=None, path=None):
    import pymupdf
    from memory_spot import _txt
    rows = rows if rows is not None else T.read_rows()
    today = today or common.now_kst().date()
    since = today - timedelta(days=365)
    table, title = next((v[1], v[2]) for v in TABLES.values() if v[0] == key)
    items = (common.load_state(STATE, {}).get("items") or {}).get(key) or sorted({r["item"] for r in rows if r.get("table") == table})   # 대시보드 순서
    items = KEEP.get(key, items)
    S = [(it, [p for p in T.wafer_series(it, rows) if p[0] >= since] if key == "wafer" else _series(it, since, rows)) for it in items]
    S = [(it, p) for it, p in S if p]
    if not S:
        return None
    if key == "wafer":
        return _one(key, title, S, since, path)
    cols = 1 if len(S) == 1 else 2
    nr = math.ceil(len(S) / cols)
    ph, W = 170, 720
    H = 90 + nr * (ph + 40) + 30
    doc = pymupdf.open()
    page = doc.new_page(width=W, height=H)
    page.draw_rect(page.rect, color=None, fill=T.SURF)
    last = max(p[-1][0] for _, p in S)
    _txt(page, (30, 32), f"{title} — 지난 12개월", 14, T.INK)
    _txt(page, (30, 50), f"Session Average(달러) · {since.strftime('%y/%m/%d')} ~ {last.strftime('%y/%m/%d')} · y축은 기간 최저~최고에 맞춤", 8, T.INK2)
    cw = (W - 60) / cols
    for n, (it, p) in enumerate(S):
        r, cc = divmod(n, cols)
        x0 = 30 + cc * cw + 48
        y0 = 90 + r * (ph + 40)
        _panel(page, (x0, y0, x0 + cw - 66, y0 + ph), it, p)
    _txt(page, (30, H - 14), "자료: DRAMeXchange 공개 가격표(개인 열람용, 재배포 금지). 관측이 없는 날은 선으로 이었다.", 7, T.MUTED)
    T.OUT.mkdir(parents=True, exist_ok=True)
    path = Path(path or T.OUT / f"dx_{key}_{last.strftime('%Y%m%d')}.png")
    page.get_pixmap(dpi=150).save(str(path))
    return path, S


def _one(key, title, S, since, path=None):
    """여러 품목을 한 그림에 — 웨이퍼 128·256·512Gb TLC(마스터 지시 2026-12-01). y축은 셋을 합친 기간 최저~최고"""
    import pymupdf
    from memory_spot import _nice, _txt
    W, H = 720, 420
    x0, y0, x1, y1 = 78, 110, 690, 370
    doc = pymupdf.open()
    page = doc.new_page(width=W, height=H)
    page.draw_rect(page.rect, color=None, fill=T.SURF)
    last = max(p[-1][0] for _, p in S)
    d0 = min(p[0][0] for _, p in S)
    _txt(page, (30, 32), f"{title} — 지난 12개월", 14, T.INK)
    _txt(page, (30, 50), f"Session Average(달러) · {since.strftime('%y/%m/%d')} ~ {last.strftime('%y/%m/%d')} · y축은 기간 최저~최고에 맞춤 · 주 1회 갱신", 8, T.INK2)
    ys = [v for _, p in S for _, v in p]
    lo, hi = min(ys), max(ys)
    pad = (hi - lo) * 0.06 or hi * 0.02 or 1
    step = _nice((hi - lo + 2 * pad) / 6)
    lo, hi = math.floor((lo - pad) / step) * step, math.ceil((hi + pad) / step) * step
    span = max((last - d0).days, 1)
    X = lambda d: x0 + (x1 - x0) * (d - d0).days / span   # noqa: E731
    Y = lambda v: y1 - (y1 - y0) * (v - lo) / (hi - lo)    # noqa: E731
    v = lo
    while v <= hi + 1e-9:
        page.draw_line((x0, Y(v)), (x1, Y(v)), color=T.GRID, width=0.5)
        _txt(page, (x0 - 4, Y(v) + 3), f"${v:,.0f}" if step >= 1 else f"${v:,.2f}", 7.5, T.MUTED, right=True)
        v += step
    m = date(d0.year, d0.month, 1)
    while m <= last:
        if m >= d0:
            _txt(page, (X(m) - 6, y1 + 13), f"{m.month}월", 7.5, T.MUTED)
        m = date(m.year + (m.month == 12), m.month % 12 + 1, 1)
    lx = 30
    for n, (it, p) in enumerate(S):
        col = LINE[n % len(LINE)]
        xy = [(X(d), Y(v)) for d, v in p]
        if len(xy) > 1:
            page.draw_polyline(xy, color=col, width=1.6)
        for q in xy:
            page.draw_circle(q, 1.3, color=col, fill=col)
        page.draw_circle(xy[-1], 3.0, color=T.SURF, fill=col, width=1.0)
        _txt(page, (xy[-1][0] - 4, xy[-1][1] - 6), f"${p[-1][1]:,.2f}", 8, col, right=True)
        page.draw_line((lx, 78), (lx + 16, 78), color=col, width=2.2)
        lab = it.replace("Wafer ", "")
        _txt(page, (lx + 20, 81), lab, 9, T.INK)
        lx += 40 + len(lab) * 6
    _txt(page, (30, H - 14), "자료: DRAMeXchange 공개 가격표(개인 열람용, 재배포 금지). 점은 관측일, 사이는 선으로 이었다.", 7, T.MUTED)
    T.OUT.mkdir(parents=True, exist_ok=True)
    path = Path(path or T.OUT / f"dx_{key}_{last.strftime('%Y%m%d')}.png")
    page.get_pixmap(dpi=150).save(str(path))
    return path, S


def caption(key, S):
    """간결 양식(2026-12-04 마스터 지시 "NAND Spot Price도 DRAM Spot Price와 텔레그램 양식을 같게") — 제목 줄, 품목마다 ➡️이름·1주·1개월"""
    from spot_report import _chg, _pct
    name = {"wafer": "NAND 웨이퍼 현물가 추이", "module": "DRAM 모듈 현물가 추이", "dram": "DRAM 칩 현물가 추이"}.get(key, key)
    L = [f"[Chiip Spot] {name} — {max(p[-1][0] for _, p in S if p).isoformat()}"]
    for it, p in S:
        if p:
            lab = f"{it.replace('Wafer ', '')} 웨이퍼 현물" if it.startswith("Wafer ") else f"{it} 현물"
            L += ["", f"➡️{lab}", f"1주 {_pct(_chg(p, 7))}", f"1개월 {_pct(_chg(p, 30))}"]
    return "\n".join(L)


def backfill(since="20251125", pause=6.0, done_key="wb_done"):
    """인터넷 아카이브의 첫 화면 스냅숏(하루 1장)을 다시 읽어 모듈표 등 12개월 이력 채우기 — 이어받기 가능, 6초 간격"""
    import time
    import gpu_daily
    st = common.load_state(STATE, {})
    done = set(st.get(done_key) or [])
    snaps = json.loads(gpu_daily._wb_get(f"{gpu_daily.CDX}?url=www.dramexchange.com/&from={since}&output=json&filter=statuscode:200&collapse=timestamp:8&fl=timestamp,original"))[1:]
    total = 0
    for ts, orig in snaps:
        if ts in done:
            continue
        time.sleep(pause)
        url = f"https://web.archive.org/web/{ts}id_/{orig}"
        try:
            _, got = parse(gpu_daily._wb_get(url).decode("utf-8", "ignore"))
        except Exception as e:
            print(f"[DX] {ts} 실패 {type(e).__name__}")
            continue
        n = T.merge([{**r, "source": f"wayback:{ts}", "url": url} for r in got])
        total += n
        done.add(ts)
        st[done_key] = sorted(done)
        common.save_state(STATE, st)
        print(f"[DX] {ts[:8]} {len(got)}행 새 {n}", flush=True)
    return total


def live(text, rows_now=None, today=None):
    """실시간 첫 화면 행 — 사이트의 'Last Update' 날짜를 믿지 않고 Session Average 값이 바뀌었는지로 갱신을 판정한다
    (2026-12-07 마스터 지시 "12월 7일인데도 Last Update:Nov.30 2026 14:40라고 돼 있다. 그럼에도 내가 추적하라는 DRAM 및 NAND 현물가격 평균(Session Average)이
    바뀌면 업데이트하도록 하라. 사이트에 있는 업데이트 날짜는 보지 마라. 스케줄상 현 날짜를 봐라").
    품목마다 저장된 최신 행과 평균(·고·저)이 다르면 오늘(KST) 날짜로 바꿔 새 관측으로 낸다. 같으면 저장된 최신 행의 날짜를 그대로 둔다(새 관측 아님)."""
    _, rows = parse(text)
    now = common.now_kst()
    today = today or now.date().isoformat()
    last, any_last = {}, {}
    for r in rows_now if rows_now is not None else T.read_rows():
        if r.get("avg") in ("", None):
            continue
        if r["item"] not in any_last or r["date"] > any_last[r["item"]]["date"]:
            any_last[r["item"]] = r
        if "dramexchange.com" not in str(r.get("url") or ""):
            continue   # 같은 원천(DRAMeXchange 첫 화면·그 아카이브)끼리 비교
        if r["item"] not in last or r["date"] > last[r["item"]]["date"]:
            last[r["item"]] = r
    out = []
    for r in rows:
        prev = last.get(r["item"])
        same = prev is not None and all(abs(float(prev.get(k) or 0) - float(r.get(k) or 0)) < 1e-6 for k in ("avg", "high", "low"))
        a = any_last.get(r["item"])   # 다른 원천(TrendForce 인사이트 글)이 같은 주 값을 이미 실었으면(반올림 0.1% 안) 새 관측이 아니다 — 12.657 vs 12.659
        if not same and a is not None and a["date"] >= (prev or {}).get("date", "") and abs(float(a["avg"]) - float(r["avg"] or 0)) <= 0.001 * abs(float(a["avg"])):
            same, prev = True, a
        if same:
            out.append(dict(r, date=prev["date"], updated=prev["updated"]))
        else:
            out.append(dict(r, date=today, updated=now.strftime("%Y-%m-%d %H:%M"), site_update=r["updated"]))
    return out


def run(send=True):
    import notify
    rows = live(common.http_get(URL, timeout=40).decode("utf-8", "ignore"))   # 값 변화 = 갱신(사이트 날짜 무시, 2026-12-07)
    upd = {}
    for r in rows:
        k = next(v[0] for v in TABLES.values() if v[1] == r["table"])
        upd[k] = max(upd.get(k, ""), r["updated"])
    T.merge(rows)
    st = common.load_state(STATE, {})
    for k in upd:
        st.setdefault("items", {})[k] = list(dict.fromkeys(r["item"] for r in rows if next(v[0] for v in TABLES.values() if v[1] == r["table"]) == k))
    seen = st.setdefault("updated", {})
    sent = []
    for k, when in upd.items():
        if seen.get(k) == when:
            continue
        if seen.get(k) is None and not st.get("primed"):
            seen[k] = when   # 첫 실행은 기준선만(이미 나간 값 재발송 방지)
            continue
        # 보내는 것은 매주 월요일 13~18시(KST) 갱신 때 주 1회만(2026-12-09·10 마스터 지시 "위 피드는 매주 월요일에 지표가 업데이트될 때만 보내라니까?"
        # — 12/10에 12/07 웨이퍼 표가 나갔다). 그 밖의 갱신은 값만 합치고 보내지 않는다
        now = common.now_kst()
        week = (now.date() - timedelta(days=now.weekday())).isoformat()
        sw = st.setdefault("sent_week", {})
        ok_window = now.weekday() == 0 and 13 <= now.hour < 18 and sw.get(k) != week
        out = chart(k) if k in SEND and ok_window else None
        if out and send:
            sw[k] = week
            notify.send_photo(out[0], caption(k, out[1]), level="P2")
        seen[k] = when
        sent.append(k)
    st["primed"] = True
    st["last_run"] = common.iso(common.now_kst())
    common.save_state(STATE, st)
    return f"DRAMeXchange 현물 {len(rows)}행 · 갱신 {', '.join(sent) or '없음'}"


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] == ["--backfill"]:
        print(f"[DX] 새 {backfill(argv[1] if len(argv) > 1 else '20251125')}행")
    elif argv[:1] == ["--backfill-wafer"]:   # 256·128Gb 웨이퍼 이력(2026-12-01 이전 소급분은 512Gb만 읽었다) — 스냅숏을 다시 읽는다
        print(f"[DX] 새 {backfill(argv[1] if len(argv) > 1 else '20251125', done_key='wb_wafer')}행")
    elif argv[:1] == ["--chart"]:
        out = chart(argv[1] if len(argv) > 1 else "dram")
        print(out[0] if out else "자료 없음")
        if out:
            print(caption(argv[1] if len(argv) > 1 else "dram", out[1]))
    else:
        print(run())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
