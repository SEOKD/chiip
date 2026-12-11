"""Chiip Flow — 미국 장초·장마감 섹터 로테이션 관측 (마스터 지시 2026-11-08 "Chiip Midterm을 Chiip Flow로 바꾸고 미국 주식 시장의 장초, 장마감
섹터 로테이션 흐름을 관측") — 설정 config/chiip_flow.yaml, 계산은 결정론, 해석 2~3줄만 모델

회차: 장초(ET 09:45, 개장 15분 뒤)·장마감(ET 15:45, 조기 폐장일 12:45). 서머타임은 미국 규칙으로 계산해, NYSE 휴장일은 설정으로 거른다.
지표(모두 당일 등락 기준, %·%p):
  흐름 = (ETF 등락 − SPY 등락) × 상대 거래량(10일, rv_floor~rv_cap) — 섹터 11 + 세부 업종 19, 유입·유출 상위 3
  로테이션 축 = 왼쪽 묶음 평균 등락 − 오른쪽 묶음 평균 등락(경기민감↔방어, 성장↔가치, 소형↔대형, 고베타↔저변동, 반도체↔소프트웨어, 시장 폭, 신용)
  교차 자산 = 장기 국채·달러·금·VIX·하이일드 — 위험 선호와 같은 방향인지
  장마감 회차: 같은 날 장초 대비 지속(상위 유지)·반전(상위 → 하위)·새 진입 / 다일 로테이션(장마감 기준 연속 n일 상위)
단서이지 사실이 아니다: 등락·거래량만 본 흐름이고 원인(뉴스)은 1차 출처로 확인된 것만 모델이 덧붙인다(금지표: 주가 급등 → 펀더멘털 변화).
사용: py radar/markets/sector_flow.py --session            → '장초'·'장마감'·'장외'
      py radar/markets/sector_flow.py --symbols            → TradingView get-symbol-data-batch 심볼 목록(JSON)
      py radar/markets/sector_flow.py --tick <응답 파일> [--out <tg 파일>]  → 계산·기록·텔레그램 본문(해석 자리 '{해석}')
저장: knowledge/models/chiip_flow/log.csv(회차별), state.json(당일 장초·최근 장마감)
"""
import csv
import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pollers import common  # noqa: E402

KST = timezone(timedelta(hours=9), "KST")


def et_tz(d):
    """미국 동부 시각대 — 서머타임(3월 둘째 일요일 ~ 11월 첫째 일요일)이면 UTC−4, 아니면 −5. Windows 파이썬에 tzdata가 없어 규칙으로 계산"""
    def sunday(y, m, nth):
        x = date(y, m, 1)
        return x + timedelta(days=(6 - x.weekday()) % 7 + 7 * (nth - 1))
    on = sunday(d.year, 3, 2) <= d < sunday(d.year, 11, 1)
    return timezone(timedelta(hours=-4 if on else -5), "EDT" if on else "EST")


def to_et(t):
    t = t.astimezone(timezone.utc)
    return t.astimezone(et_tz((t - timedelta(hours=5)).date()))
DIR = common.ROOT / "knowledge" / "models" / "chiip_flow"


def cfg():
    return common.load_yaml("config/chiip_flow.yaml")


def session(now=None, c=None):
    """지금이 장초·장마감 회차인지(체크포인트 ± tolerance). 주말·NYSE 휴장일은 장외"""
    c = c or cfg()
    now = to_et(now or common.now_kst())
    d = now.date().isoformat()
    if now.weekday() >= 5 or d in (c.get("holidays") or []):
        return "장외", now
    tol = timedelta(minutes=int(c.get("tolerance_min") or 40))
    close = "12:45" if d in (c.get("early_close") or []) else c["checkpoints"]["close"]
    for name, hm in (("장초", c["checkpoints"]["open"]), ("장마감", close)):
        h, m = map(int, hm.split(":"))
        if abs(now - now.replace(hour=h, minute=m, second=0, microsecond=0)) <= tol:
            return name, now
    return "장외", now


def symbols(c=None):
    c = c or cfg()
    s = [c["benchmark"]] + c["sectors"] + c["industries"] + c["cross"]
    for a in c["axes"]:
        s += a["left"] + a["right"]
    return list(dict.fromkeys(s))


def compute(quotes, c=None):
    c = c or cfg()
    ch = lambda s: (quotes.get(s) or {}).get("change")
    spy = ch(c["benchmark"]) or 0.0
    flow, thin = {}, []
    for s in c["sectors"] + c["industries"]:
        q = quotes.get(s) or {}
        if q.get("change") is None:
            continue
        rv = q.get("relative_volume_10d_calc") or 1.0
        flow[s] = round((q["change"] - spy) * min(max(rv, c["rv_floor"]), c["rv_cap"]), 2)
        if q["change"] - spy > 0.3 and rv < c["thin_rv"]:
            thin.append(s)
    rank = sorted(flow, key=lambda k: -flow[k])
    sec = sorted((s for s in c["sectors"] if s in flow), key=lambda k: -flow[k])
    axes = []
    for a in c["axes"]:
        L = [ch(s) for s in a["left"] if ch(s) is not None]
        R = [ch(s) for s in a["right"] if ch(s) is not None]
        if L and R:
            v = round(sum(L) / len(L) - sum(R) / len(R), 2)
            left, right = [x.strip() for x in a["name"].split("↔")[0:2]]
            right = right.split("(")[0].strip()
            lean = "중립" if abs(v) < c["axis_dead"] else (left if v > 0 else right)
            axes.append({"name": a["name"], "value": v, "lean": lean})
    cross = {s: ch(s) for s in c["cross"] if ch(s) is not None}
    return {"spy": round(spy, 2), "top": rank[:3], "bottom": rank[-3:][::-1], "sector_top": sec[:3], "sector_bottom": sec[-3:][::-1],
            "flow": flow, "axes": axes, "cross": cross, "thin": thin,
            "change": {s: ch(s) for s in flow}, "rv": {s: (quotes.get(s) or {}).get("relative_volume_10d_calc") for s in flow}}


def name(s, c):
    return f"{c['names'].get(s, s.split(':')[-1])}({s.split(':')[-1]})"


def compare(open_, cur):
    """장마감 vs 같은 날 장초 — 지속·반전·새 진입"""
    if not open_:
        return None
    held = [s for s in cur["top"] if s in open_["top"]]
    flipped = [s for s in open_["top"] if s in cur["bottom"]] + [s for s in open_["bottom"] if s in cur["top"]]
    new = [s for s in cur["top"] if s not in open_["top"]]
    turned = [a["name"] for a, b in ((a, next((x for x in open_["axes"] if x["name"] == a["name"]), None)) for a in cur["axes"])
              if b and a["lean"] != b["lean"] and "중립" not in (a["lean"], b["lean"])]
    return {"held": held, "flipped": flipped, "new": new, "axes_turned": turned}


def streaks(log, cur_top, n):
    """장마감 기준 연속 상위 일수(오늘 포함)"""
    closes = [r for r in log if r.get("session") == "장마감"]
    out = {}
    for s in cur_top:
        k = 1
        for r in reversed(closes):
            if s in (r.get("top") or "").split("|"):
                k += 1
            else:
                break
        if k >= n:
            out[s] = k
    return out


def _read_log():
    f = DIR / "log.csv"
    if not f.exists():
        return []
    with f.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def cftc_line():
    """주간 포지션 배경(CFTC COT, 화요일 기준·금요일 공표, radar/cftc.py) — 지수 선물 자산운용사·레버리지 펀드의 3년 백분위(2026-11-09)"""
    f = common.ROOT / "knowledge" / "models" / "cftc" / "latest.json"
    if not f.exists():
        return None
    import json as _j
    d = _j.loads(f.read_text(encoding="utf-8"))
    parts = []
    for k in ("es", "nq", "rty"):
        v = (d.get("contracts") or {}).get(k)
        if v:
            g = v["groups"]
            parts.append(f"{v['name']} 운용사 {g['asset_mgr']['pctile']:.0f}·레버리지 {g['lev_money']['pctile']:.0f}" if "asset_mgr" in g and "lev_money" in g else "")
    parts = [p for p in parts if p]
    return f"주간 포지션 배경(CFTC, {d.get('report_date')} 화 기준, 3년 백분위): " + " · ".join(parts) if parts else None


def render(sess, et, r, cmp_, stk, c):
    """텔레그램 양식 — 2026-12-12 마스터 지시 "더 직관적이고 깔끔하고 간결하게": 지수·교차 자산은 한 줄, 유입·유출은 이름+티커+소수 1자리,
    로테이션 축은 숫자 대신 '쏠린 쪽'만 강한 순으로 한 줄(중립 축은 뺀다). 전: 2026-12-06 양식(축마다 줄·소수 2자리)"""
    pc = lambda v: f"{v:+.1f}%".replace("-", "−")
    kst = et.astimezone(KST)
    L = [f"🔄 미국 {sess} 섹터 로테이션 · {kst:%m/%d}", "", "✅{해석}", ""]
    idx = [(lab, v) for lab, v in (("S&P500", r["spy"]), ("나스닥100", r["cross"].get("NASDAQ:QQQ")), ("동일가중", r["cross"].get("AMEX:RSP"))) if v is not None]
    if idx:
        L.append(" · ".join(f"{lab} {v:+.2f}%".replace("-", "−") for lab, v in idx))   # 지수는 소수 2자리(+0.04%가 +0.0%로 뭉개지지 않게)
    # 거래량 원천이 없으면 ±5% 넘는 값에 단일 거래소 표시 — Proviser R-20261205-01(2026-12-05). 줄 끝 '*' + 맨 아래 한 줄
    has_rv = any(r["rv"].get(s) is not None for s in list(r["top"]) + list(r["bottom"]))
    star = []
    def row(s):
        t = s.split(":")[-1]
        mark = ""
        if not has_rv and abs(r["change"][s]) > 5:
            mark = "*"
            star.append(s)
        return f"{c['names'].get(s, t)} {t} {pc(r['change'][s])}{mark}"
    def sec(title, items):
        L.extend(["", title] + items)
    sec("📈 유입 (SPY 대비)", [row(s) for s in r["top"]])
    sec("📉 유출", [row(s) for s in r["bottom"]])
    lean = [a for a in sorted(r["axes"], key=lambda a: -abs(a["value"])) if a["lean"] != "중립"]
    if lean:
        sec("🧭 쏠린 쪽 (강한 순)", [" · ".join(a["lean"] for a in lean)])
    if cmp_:
        it = []
        for k, lab in (("held", "유지"), ("flipped", "반전"), ("new", "새 유입")):
            if cmp_[k]:
                it.append(f"{lab}: " + ", ".join(c["names"].get(s, s.split(":")[-1]) for s in cmp_[k]))
        if cmp_["axes_turned"]:
            it.append("방향 바뀐 축: " + ", ".join(cmp_["axes_turned"]))
        if it:
            sec("↔️ 장초 대비", it)
    if stk:
        sec("🔁 연속 유입", [", ".join(f"{c['names'].get(s, s.split(':')[-1])} {k}일" for s, k in stk.items())])
    x = r["cross"]
    short = {"NASDAQ:TLT": "장기국채", "AMEX:HYG": "하이일드", "AMEX:UUP": "달러", "AMEX:GLD": "금", "CBOE:VIX": "VIX"}
    parts = [f"{short[s]} {pc(x[s])}" for s in short if s in x]
    if parts:
        sec("🌐 교차 자산", [" · ".join(parts)])
    if star:
        L.extend(["", "* 단일 거래소 가격, 통합 종가 확인 전"])
    return "\n".join(L)


def tick(path, out=None, now=None):
    c = cfg()
    sess, et = session(now, c)
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    data = raw.get("data", raw)
    if isinstance(data, list):   # get-symbol-data-batch rows → {심볼: 값}
        data = {d.get("symbol"): d.get("values", d) for d in data}
    r = compute(data, c)
    DIR.mkdir(parents=True, exist_ok=True)
    sf = DIR / "state.json"
    st = json.loads(sf.read_text(encoding="utf-8")) if sf.exists() else {}
    day = et.date().isoformat()
    open_ = st.get("open") if (st.get("open") or {}).get("day") == day else None
    cmp_ = compare(open_, r) if sess == "장마감" else None
    log = _read_log()
    stk = streaks(log, r["top"], int(c["streak_days"])) if sess == "장마감" else {}
    if sess in ("장초", "장마감"):
        st["open" if sess == "장초" else "close"] = {**r, "day": day}
        sf.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
        f = DIR / "log.csv"
        new = not f.exists()
        with f.open("a", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=["at_et", "day", "session", "spy", "top", "bottom", "axes"])
            if new:
                w.writeheader()
            w.writerow({"at_et": et.isoformat(timespec="minutes"), "day": day, "session": sess, "spy": r["spy"], "top": "|".join(r["top"]),
                        "bottom": "|".join(r["bottom"]), "axes": "; ".join(f"{a['name']} {a['value']:+.2f}" for a in r["axes"])})
    text = render(sess, et, r, cmp_, stk, c)
    if out:
        Path(out).write_text(text, encoding="utf-8")
    return {"session": sess, "result": r, "vs_open": cmp_, "streaks": stk, "text": text}


EC_MAX_AGE_MIN = 45   # 대체 시세가 이보다 오래되면 쓰지 않는다(장초에 전날 종가로 보내지 않게)


def from_easyconomics(paths, now=None, c=None):
    """TradingView가 막혔을 때 대체 시세 — Easyconomics etf_list(q=심볼) 응답들 → tick 입력 {심볼: {change, relative_volume_10d_calc}}.
    2026-11-21 마스터 지시("요새 왜 Flow 안 가져다주나?"): 11-18부터 TradingView 계정 일일 한도가 아침에 차서 회차가 전부 조용히 끝났다.
    등락(change, %)은 같은 정의, 상대 거래량은 3개월 평균 대비(rel_volume)라 10일 기준과 다르다 — 본문에 표시. VIX 등 ETF가 아닌 심볼은 빠진다.
    반환 (quotes, 시세 시각 또는 None, 사유). 시세가 EC_MAX_AGE_MIN보다 오래되면 quotes를 비운다"""
    c = c or cfg()
    now = now or datetime.now(KST)
    want = {s.split(":")[-1].upper(): s for s in symbols(c)}
    quotes, at = {}, None
    for p in paths:
        try:
            raw = json.loads(Path(p).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        d = raw.get("data", raw) or {}
        if d.get("quote_as_of"):
            t = datetime.fromisoformat(d["quote_as_of"].replace("Z", "+00:00"))
            at = t if at is None or t < at else at
        for r in d.get("rows") or []:
            s = want.get(str(r.get("symbol") or "").upper())
            if s and r.get("change") is not None:
                quotes[s] = {"change": r["change"], "relative_volume_10d_calc": r.get("rel_volume"), "close": r.get("price")}
    if at is None:
        return {}, None, "시세 시각 없음"
    age = (now - at).total_seconds() / 60
    if age > EC_MAX_AGE_MIN:
        return {}, at, f"대체 시세가 {age:.0f}분 전 것이라 쓰지 않음"
    return quotes, at, ""


# ---- 키 API 대체 시세(2026-11-22 마스터 지시 "Flow 태스크 시 TradingView가 안될 경우를 대비해 … 다른 우회 경로를 찾고 파이프라인을 설계하라") ----
# 점검(2026-11-22): 로그인 없는 웹 경로는 모두 탈락 — Yahoo(robots Disallow /·약관 §2(d)(9) 자동 수집 금지), Finviz(내보내기 robots 금지·약관 미확인),
#   Investing.com(데이터 사용·저장 금지 문구), MarketScreener(robots부터 접근 거부), Stooq(robots Disallow /·봇 차단), Cboe(403), Nasdaq API(robots Disallow /).
#   통과 = 무료 키 API: Tiingo IEX(개인·내부 사용 허용, 여러 티커 1회 호출, 시간당 50회) → Twelve Data(무료 800 크레딧/일·분당 8, 평균 거래량 포함).
#   보유 키 EODHD는 무료 20회/일(이미 다른 작업이 씀), Alpha Vantage는 25회/일이라 35종목에 모자라 쓰지 않는다. 키는 마스터가 무료 가입(TODO).
API_ORDER = ("tiingo", "twelvedata")


def _http_json(url):
    return json.loads(common.http_get(url, timeout=30).decode("utf-8"))


def from_tiingo(key, syms, now, fetch=_http_json):
    """Tiingo IEX 최신 시세 — 1회 호출. 거래량은 IEX 거래소 몫뿐이라 상대 거래량은 쓰지 않는다(1.0)"""
    tick = {s.split(":")[-1].lower(): s for s in syms}
    rows = fetch(f"https://api.tiingo.com/iex/?tickers={','.join(tick)}&token={key}")
    q, at = {}, None
    for r in rows or []:
        s = tick.get(str(r.get("ticker") or "").lower())
        last, prev = r.get("last") or r.get("tngoLast"), r.get("prevClose")
        if s and last and prev:
            q[s] = {"change": round((last / prev - 1) * 100, 3), "relative_volume_10d_calc": None, "close": last}
            t = r.get("timestamp") or r.get("lastSaleTimestamp")
            if t:
                t = datetime.fromisoformat(str(t).replace("Z", "+00:00"))
                at = t if at is None or t < at else at
    return q, at, "Tiingo IEX · 거래량 미반영"


def from_twelvedata(key, syms, now, fetch=_http_json, pause=61):
    """Twelve Data /quote — 무료 분당 8크레딧이라 8개씩 끊어 부른다(35종목 ≈ 5분). 상대 거래량 = volume ÷ average_volume"""
    import time
    tick = {s.split(":")[-1].upper(): s for s in syms}
    names, q, at = list(tick), {}, None
    for i in range(0, len(names), 8):
        if i:
            time.sleep(pause)
        d = fetch(f"https://api.twelvedata.com/quote?symbol={','.join(names[i:i + 8])}&apikey={key}")
        d = {names[i]: d} if "symbol" in d else d
        for k, r in d.items():
            s = tick.get(str(k).upper())
            if not s or not isinstance(r, dict) or r.get("percent_change") in (None, ""):
                continue
            vol, avg = float(r.get("volume") or 0), float(r.get("average_volume") or 0)
            q[s] = {"change": float(r["percent_change"]), "relative_volume_10d_calc": round(vol / avg, 2) if avg else None, "close": float(r.get("close") or 0)}
            if r.get("timestamp"):
                t = datetime.fromtimestamp(int(r["timestamp"]), timezone.utc)
                at = t if at is None or t < at else at
    return q, at, "Twelve Data · 거래량은 평균 대비"


def from_api(now=None, env=None, fetchers=None):
    """키가 있는 원천을 차례로 — (quotes, 시각, 원천 이름, 사유). 시세가 EC_MAX_AGE_MIN보다 오래되면 다음 원천"""
    now = now or datetime.now(KST)
    env = env if env is not None else common.load_env()
    fetchers = fetchers or {"tiingo": ("TIINGO_API_KEY", from_tiingo), "twelvedata": ("TWELVEDATA_API_KEY", from_twelvedata)}
    syms = [s for s in symbols() if not s.upper().endswith("VIX")]
    why = []
    for name in API_ORDER:
        env_key, fn = fetchers[name]
        if not env.get(env_key):
            why.append(f"{name} 키 없음")
            continue
        try:
            q, at, label = fn(env[env_key], syms, now)
        except Exception as exc:
            why.append(f"{name} {type(exc).__name__}")
            continue
        if not q or at is None:
            why.append(f"{name} 시세 없음")
            continue
        age = (now - at).total_seconds() / 60
        if age > EC_MAX_AGE_MIN:
            why.append(f"{name} {age:.0f}분 전 시세")
            continue
        return q, at, label, ""
    return {}, None, "", " · ".join(why)


def _fallback_text(q, label, out):
    DIR.mkdir(parents=True, exist_ok=True)
    tmp = DIR / "_ec_tick.json"
    tmp.write_text(json.dumps({"data": q}, ensure_ascii=False), encoding="utf-8")
    res = tick(tmp, None)
    miss = [s for s in symbols() if s not in q]
    text = res["text"] + "\n" + f"시세: 대체 원천(TradingView 한도) · {label}" + (f" · 빠진 심볼 {len(miss)}개" if miss else "")
    if out:
        Path(out).write_text(text, encoding="utf-8")
    print(text)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if "--ec" in argv:   # 대체 시세(Easyconomics etf_list 응답 파일들) → --tick과 같은 출력
        i = argv.index("--ec")
        files = []
        for a in argv[i + 1:]:   # 다음 '--' 옵션 전까지가 응답 파일
            if a.startswith("--"):
                break
            files.append(a)
        out = argv[argv.index("--out") + 1] if "--out" in argv else None
        q, at, why = from_easyconomics(files)
        if not q:
            print(f"대체 시세 실패 — {why}. 조용히 끝낸다")
            return
        tmp = DIR / "_ec_tick.json"
        DIR.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps({"data": q}, ensure_ascii=False), encoding="utf-8")
        res = tick(tmp, None)
        miss = [s for s in symbols() if s not in q]
        text = res["text"] + f"\n시세: 대체 원천(TradingView 한도) · 거래량은 3개월 평균 대비" + (f" · 빠진 심볼 {len(miss)}개" if miss else "")
        if out:
            Path(out).write_text(text, encoding="utf-8")
        print(text)
        return
    if "--api" in argv:   # 3단 대체(키 API) — Easyconomics도 실패했을 때
        q, at, label, why = from_api()
        if not q:
            print(f"대체 시세 실패 — {why}. 조용히 끝낸다")
            return
        _fallback_text(q, label, argv[argv.index("--out") + 1] if "--out" in argv else None)
        return
    if "--session" in argv:
        print(session()[0])
    elif "--symbols" in argv:
        print(json.dumps(symbols()))
    elif "--tick" in argv:
        out = argv[argv.index("--out") + 1] if "--out" in argv else None
        res = tick(argv[argv.index("--tick") + 1], out)
        print(res["text"])
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
