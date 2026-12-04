"""실적 지표 정리의 주가 줄 — 보고 시점이 장중·장전·장후 중 어디인가 (마스터 지시 2026-10-30 "장중이면 보고 시점에 주가 변화를 %로, 장중이 아니라면 장전·장후 주가 반응으로")

정규장 시각만 본다. 거래소 휴장일은 모른다(평일 휴장이면 그날 장이 없으니 주가 줄을 쓰기 전에 확인). 주말은 장후.
tzdata가 없어 zoneinfo를 쓰지 않고 시차·서머타임 규칙을 직접 계산한다.
주가 줄 값(마스터 지시 2026-10-31 "실적 지표 정리할 때 주가 반응도 넣어" — 그때까지 ① 12건 모두 줄이 빠졌다. 규칙만 있고 값을 가져올 길이 없었다):
  TradingView mcp-tv-get-symbol-data(열 COLUMNS)의 값을 reaction()에 넘긴다. 장중 = 일간 등락, 장전 = 장전 등락, 장후 = 시간외 등락. 시간외 값이 없는 시장은
  발표가 그날 정규장 전·중이면 `종가 ±x%`, 장 마감 뒤 발표면 아직 반응이 없으므로 빈 값(줄을 뺀다). 지연 시세는 `(20분 지연)`을 붙인다.
사용: py radar/markets/session.py <회사 키·TradingView 종목·거래소>   예) NASDAQ_UCTT · XKRX_009150 · KRX:000660 · XJPX → 장·현지 시각·TradingView 종목
      py radar/markets/session.py <종목> --line <get-symbol-data의 data JSON 파일> [--after-close]  → 주가 줄
      py radar/markets/session.py <종목> --event "<발표 현지 시각>" [--line 시세.json] [--bars 일봉.json]  → 실적 사건 기준 주가 줄(늦게 파악해도, 2026-12-04)
"""
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone

UTC_H = {"US": -5, "KR": 9, "JP": 9, "TW": 8, "HK": 8, "EU": 1, "UK": 0}   # 표준시
HOURS = {"US": ("09:30", "16:00"), "KR": ("09:00", "15:30"), "JP": ("09:00", "15:30"), "TW": ("09:00", "13:30"),
         "HK": ("09:30", "16:00"), "EU": ("09:00", "17:30"), "UK": ("08:00", "16:30")}
MARKET = {"NASDAQ": "US", "NYSE": "US", "AMEX": "US", "XKRX": "KR", "KRX": "KR", "XKOS": "KR", "XJPX": "JP", "TSE": "JP", "XTAI": "TW", "TWSE": "TW", "TPEX": "TW", "XHKG": "HK", "HKEX": "HK",
          "XETR": "EU", "XPAR": "EU", "XMIL": "EU", "XAMS": "EU", "XMAD": "EU", "XSTO": "EU", "XOSL": "EU", "XCSE": "EU", "XHEL": "EU", "EURONEXT": "EU", "MIL": "EU", "BME": "EU",
          "OSL": "EU", "OMXSTO": "EU", "OMXHEX": "EU", "VIE": "EU", "SIX": "EU", "XLON": "UK", "LSE": "UK"}
COLUMNS = ["close", "change", "premarket_change", "postmarket_change", "update_mode"]
FISCAL_TV = {"XKRX": "KRX", "XKOS": "KRX", "XJPX": "TSE", "XHKG": "HKEX", "XTAI": "TWSE", "XETR": "XETR", "XLON": "LSE", "XPAR": "EURONEXT", "XAMS": "EURONEXT", "XMIL": "MIL", "XMAD": "BME", "XSTO": "OMXSTO", "XOSL": "OSL", "XHEL": "OMXHEX"}


def _sunday(y, m, nth):
    """그달 n번째 일요일(nth = -1이면 마지막)"""
    if nth > 0:
        d = date(y, m, 1)
        return d + timedelta(days=(6 - d.weekday()) % 7 + 7 * (nth - 1))
    d = date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)
    return d - timedelta(days=(d.weekday() + 1) % 7)


def _dst(mkt, utc):
    """서머타임이면 1시간 — 미국 3월 둘째~11월 첫째 일요일, 유럽·영국 3월 마지막~10월 마지막 일요일(날짜 단위 근사)"""
    d = utc.date()
    if mkt == "US":
        return _sunday(d.year, 3, 2) <= d < _sunday(d.year, 11, 1)
    return mkt in ("EU", "UK") and _sunday(d.year, 3, -1) <= d < _sunday(d.year, 10, -1)


def market_of(ref):
    head = re.split(r"[_:\-]", str(ref))[0].upper()   # 'us-gwre'·'kr-000660' 같은 Chiip id도 받는다(2026-12-04)
    if head in UTC_H:
        return head
    if head not in MARKET:
        raise ValueError(f"거래소를 모른다: {ref}")
    return MARKET[head]


def label(ref, now=None):
    """(장중|장전|장후, 현지 시각). 실적 지표 정리 ①의 주가 줄 이름"""
    mkt = market_of(ref)
    utc = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    local = utc + timedelta(hours=UTC_H[mkt] + _dst(mkt, utc))
    hm = local.strftime("%H:%M")
    open_, close = HOURS[mkt]
    if local.weekday() >= 5 or hm >= close:
        name = "장후"
    else:
        name = "장전" if hm < open_ else "장중"
    return name, local.strftime("%Y-%m-%d %H:%M")


def tv_symbol(ref):
    """Fiscal.ai 회사 키 → TradingView 종목(NASDAQ_UCTT → NASDAQ:UCTT, XKRX_009150 → KRX:009150). 대만은 상장처가 둘이라 틀리면 search-symbols로 찾는다"""
    s = str(ref)
    if ":" in s or "_" not in s:
        return s
    ex, tk = s.split("_", 1)
    return f"{FISCAL_TV.get(ex.upper(), ex.upper())}:{tk}"


def delay_note(mode):
    m = re.search(r"delayed\w*?_(\d+)$", str(mode or ""))
    return f" ({int(m.group(1)) // 60}분 지연)" if m else ""


def reaction(ref, data, after_close=False, now=None):
    """주가 줄 — 값이 없으면 빈 문자열(줄을 뺀다). after_close = 발표가 그날 정규장 마감 뒤"""
    name, _ = label(ref, now)
    data = data or {}
    key = {"장중": "change", "장전": "premarket_change", "장후": "postmarket_change"}[name]
    v = data.get(key)
    if not v and name == "장후":     # 시간외 거래가 없는 시장은 0이나 빈 값으로 온다(LSE)
        v = None
        if not after_close:
            name, v = "종가", data.get("change")
    if v is None:
        return ""
    return f"{name} {v:+.1f}%" + (delay_note(data.get("update_mode")) if name in ("장중", "장전") else "")


# ---------- 실적 사건 기준 반응(마스터 지시 2026-12-04 "실적을 늦게 파악하더라도 종가든 장후, 장전 반응이든 실적 발표에 의한 주가 반응을 넣도록") ----------
# 보고 시점이 아니라 발표 시각을 기준으로 반응일을 정한다. 반응일 = 정규장 전·중 발표면 그날, 마감 뒤·주말 발표면 다음 평일.
# 반응일 정규장 전 → 장후(발표 당일 저녁)·장전(반응일 아침) 시간외 등락 / 반응일 장중 → 장중 등락 /
# 반응일 마감 뒤 → '반응일 종가 ±x%(MM-DD)' — 며칠 늦게 파악해도 일봉으로 계산하고, 그 뒤 움직임은 '이후 ±y%'로 따로 붙인다.
def _local(mkt, t):
    if isinstance(t, str):
        t = datetime.fromisoformat(t.strip().replace(" ", "T"))
        if t.tzinfo is None:           # 시간대 없는 값은 거래소 현지 시각
            off = UTC_H[mkt]
            t = t.replace(tzinfo=timezone(timedelta(hours=off)))
            t = t - timedelta(hours=_dst(mkt, t.astimezone(timezone.utc)))
            t = t.replace(tzinfo=timezone(timedelta(hours=off)))
    utc = t.astimezone(timezone.utc)
    return (utc + timedelta(hours=UTC_H[mkt] + _dst(mkt, utc))).replace(tzinfo=None)


def _next_weekday(d):
    d += timedelta(days=1)
    while d.weekday() >= 5:
        d += timedelta(days=1)
    return d


def reaction_day(ref, announced):
    """(반응일, 발표 구분 pre|intra|post) — 거래소 휴장일은 모른다(일봉이 있으면 일봉의 다음 거래일을 쓴다)"""
    mkt = market_of(ref)
    a = _local(mkt, announced)
    open_, close = HOURS[mkt]
    hm = a.strftime("%H:%M")
    if a.weekday() >= 5 or hm >= close:
        return _next_weekday(a.date()), "post"
    return a.date(), ("pre" if hm < open_ else "intra")


def _pct(a, b):
    return (a / b - 1) * 100 if a and b else None


def event_reaction(ref, announced, data=None, bars=None, now=None, tag="실적 반응일"):
    """실적 사건 기준 주가 줄. data = TradingView get-symbol-data(COLUMNS), bars = 일봉 [{date, close}] 오름차순. 값이 없으면 빈 문자열"""
    mkt = market_of(ref)
    day, _ = reaction_day(ref, announced)
    bars = sorted((b for b in bars or [] if b.get("close")), key=lambda b: b["date"])
    if bars:                         # 휴장일 보정 — 반응일은 발표 뒤 첫 일봉
        after = [b["date"] for b in bars if b["date"] >= day.isoformat()]
        if after:
            day = date.fromisoformat(after[0][:10])
    n = _local(mkt, now or datetime.now(timezone.utc))
    open_, close = HOURS[mkt]
    hm = n.strftime("%H:%M")
    data = data or {}
    before_open = n.date() < day or (n.date() == day and hm < open_)
    if before_open:
        name, _ = label(ref, now)
        key = "premarket_change" if name == "장전" else "postmarket_change"
        v = data.get(key)
        if v in (None, 0) and name == "장후" and n.date() < day:
            return ""                # 시간외 값 없음(LSE 등) — 아직 반응 전
        return f"{'장전' if key == 'premarket_change' else '장후'} {v:+.1f}%" + delay_note(data.get("update_mode")) if v is not None else ""
    if n.date() == day and hm < close and n.weekday() < 5:
        v = data.get("change")
        return f"장중 {v:+.1f}%" + delay_note(data.get("update_mode")) if v is not None else ""
    # 반응일 정규장이 끝났다 — 일봉 우선, 오늘이 반응일이면 TradingView 일간 등락도 종가
    ds = [b["date"][:10] for b in bars]
    v, since = None, None
    if day.isoformat() in ds:
        i = ds.index(day.isoformat())
        if i > 0:
            v = _pct(bars[i]["close"], bars[i - 1]["close"])
            if i < len(bars) - 1:
                since = _pct(bars[-1]["close"], bars[i]["close"])
    elif n.date() == day and data.get("change") is not None:
        v = data["change"]
    if v is None:
        return ""
    out = f"종가 {v:+.1f}%" + ("" if n.date() == day else f"({day.month:02d}-{day.day:02d} {tag})")
    if since is not None:
        out += f" · 이후 {since:+.1f}%"
    post = data.get("postmarket_change")
    if n.date() == day and hm >= close and post:
        out += f" · 장후 {post:+.1f}%"
    return out


def fetch_bars(ref, days=15):
    """일봉 — radar/market_data.py 라우터(Tiingo→Twelve Data→EODHD, 키·상한 관리). TradingView 한도에 걸려도 종가 반응을 낸다"""
    sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
    import market_data
    s = str(ref)
    if re.match(r"^us-", s, re.I):
        s = s.split("-", 1)[1].upper()
    elif "_" in s and ":" not in s:
        s = tv_symbol(s)
    rows, _, _ = market_data.history(s, days)
    return rows


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    argv = sys.argv[1:]
    if "--event" in argv:   # py radar/markets/session.py <종목> --event "2026-12-03 16:05"(현지 시각, 또는 +09:00 붙인 KST) [--line 시세.json] [--bars 일봉.json]
        g = lambda f: argv[argv.index(f) + 1] if f in argv else None
        rd = lambda f: json.loads(open(g(f), encoding="utf-8").read()) if g(f) else None
        bars = rd("--bars")
        if bars is None:
            try:
                bars = fetch_bars(argv[0])
            except Exception as e:      # 일봉 원천이 없으면 시세만으로
                print(f"[일봉 없음] {type(e).__name__}", file=sys.stderr)
        print(event_reaction(argv[0], g("--event"), rd("--line"), bars, tag=g("--tag") or "실적 반응일"))   # IB 콘퍼런스는 --tag 행사일
    elif "--line" in argv:
        i = argv.index("--line")
        print(reaction(argv[0], json.loads(open(argv[i + 1], encoding="utf-8").read()), "--after-close" in argv))
    else:
        print(*label(argv[0]), "·", tv_symbol(argv[0]), "· 열", ",".join(COLUMNS))
