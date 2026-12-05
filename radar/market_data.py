"""시세·일봉 대체 라우터 — TradingView·Fiscal.ai 커넥터가 막힐 때 스크립트가 직접 부르는 키 API
(마스터 지시 2026-11-22 "Tingo, Twelvedata, Apify 모두 API Key를 넣어뒀다. TradingView, Fiscal.ai 등 커넥터가 막힐 경우 다른 대안으로 이를 쓰도록 하는 시스템을 설계하라")

순서(설정 config/data_sources.yaml 'market_data'):
  시세  quote   Tiingo IEX(여러 티커 1회, 미국) → Twelve Data /quote(8개씩·분당 8크레딧, 평균 거래량 포함) → EODHD real-time(무료 20회/일, 해외 종목 최후)
  일봉  history Tiingo daily(티커당 1회) → Twelve Data time_series → EODHD eod
  원천마다 하루 상한(state market_data)을 지키고, 실패·한도 응답이면 그날 그 원천을 건너뛴다. 빈 종목만 다음 원천이 채운다.
웹 시세 사이트(Yahoo·Finviz·Investing.com·MarketScreener·Stooq·Nasdaq·Cboe)는 robots·약관이 자동 수집을 막아 쓰지 않는다(2026-11-22 점검).
커넥터 상태: --status가 TradingView(훅 예산·막힘 시각), Fiscal.ai·Easyconomics(radar/state/channel_down.json)를 읽어 지금 쓸 길을 알려 준다.
  훅 .claude/hooks/tv_budget.py(거부 문구)·connector_watch.py(Fiscal.ai·Easyconomics 오류 뒤 안내)가 모델을 이 스크립트로 보낸다.
키: D:\\local-only\\secrets\\.env TIINGO_API_KEY·TWELVEDATA_API_KEY·EODHD_API_KEY(값은 출력하지 않는다). 개인·내부 사용 — 시세를 재배포하지 않는다.
사용: py radar/market_data.py --status
      py radar/market_data.py quote SPY NVDA LSE:RR.        → JSON {심볼: {price, change_pct, volume, avg_volume, at, src}}
      py radar/market_data.py history NVDA [일수=60]          → JSON [{date, open, high, low, close, volume}]

2026-12-05 확장(마스터 지시 "주가를 파악하는 파이프라인을 더 찾자. 그렇게 하면 TradingView, easycomics, Fiscal.ai 일일 한도를 넘기지 않을 수 있을 것 같다"
· "대만 TWSE·TPEx OpenAPI는 키 없이 URL로 접근하라"):
  새 원천  Finnhub /quote(미국, 60회/분) · FMP stable/quote·historical-price-eod(250회/일, 묶음 조회는 유료라 종목별) ·
           Polygon v2/aggs 일봉(5회/분, 전 종목 grouped는 무료 키로 403) · 공공데이터포털 금융위 주식시세정보(한국, 키 DATA_GO_KR_KEY) ·
           TWSE·TPEx OpenAPI 전 종목 당일 종가(키 없음, 하루 1회 받아 캐시)
  속도 제한 원천마다 분당·시간당 상한(config market_data.rate) — 넘으면 짧게 기다리거나(≤15초) 다음 원천으로. 429는 하루 전체가 아니라 cooldown_min만 막는다
           (2026-12-05 Tiingo가 63/900건에서 시간당 50건 한도로 429 → 그날 전체를 막던 문제).
  일봉 캐시 radar/state/bars/<심볼>.json — 마지막 거래일까지 있으면 호출 없이 돌려주고, 없으면 빈 날짜만 받아 붙인다.
2026-12-05 추가(마스터 "Alpaca·J-Quants·Marketstack·Nasdaq Data Link 넣었다 · robots.txt가 허용한 사이트 5곳도 파이프라인으로 연결하라"):
  Alpaca 스냅숏(미국, 여러 종목 1회 — 키 ID+시크릿 둘 다 있어야, 시크릿 대기) · J-Quants v2 일봉(일본, x-api-key, 무료 플랜은 지연 — 이력용) ·
  Marketstack eod(월 100회라 하루 3회, 해외 최후) · companiesmarketcap 순위 CSV(`mcap <분류 경로>`, 하루 1회 캐시 — 약관이 비편집 재배포만 막아 내부 참고용)
  Nasdaq Data Link 무료 키로는 현재 주가 데이터셋이 없다(WIKI는 2018년 종료) — 주가 원천에서 뺀다.
  약관 점검(2026-12-05): nasdaq.com 약관이 자동 수집 명시 금지 → api.nasdaq.com 제외. kabutan·minkabu는 약관 페이지부터 봇에 403(사실상 차단) → 제외.
  stockanalysis.com 약관 원문 못 찾음 → 확인 전 제외. Cboe 약관은 '개인 비상업 열람·사본 1부'만 — 마스터 사용 승인(2026-12-05 "Use it")했으나 지연 시세 API(cdn-api.cboe.com)가 비브라우저 요청에 Cloudflare 403 → 봇 차단 우회는 하지 않으므로 연결 불가.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

STATE = "market_data"
DEFAULT = {"quote": ["tiingo", "twelvedata", "eodhd"], "history": ["tiingo", "twelvedata", "eodhd"],
           "daily_cap": {"tiingo": 900, "twelvedata": 700, "eodhd": 15}}
KEYS = {"tiingo": "TIINGO_API_KEY", "twelvedata": "TWELVEDATA_API_KEY", "eodhd": "EODHD_API_KEY",
        "finnhub": "FINNHUB_API_KEY", "fmp": "FMP_API_KEY", "polygon": "POLYGON_API_KEY", "datagokr": "DATA_GO_KR_KEY", "twse": None,
        "alpaca": "ALPACA_SECRET_KEY", "jquants": "JQUANTS_REFRESH_TOKEN", "marketstack": "MARKETSTACK_API_KEY"}
JP_EX = {"TSE", "TYO", "JP", "T"}
RATE = {"alpaca": {"min": 150}, "jquants": {"min": 20}, "finnhub": {"min": 55}, "fmp": {"min": 20}, "polygon": {"min": 4}, "tiingo": {"hour": 45}, "twelvedata": {"min": 7}, "datagokr": {"min": 30}}
COOL = {"tiingo": 65, "twelvedata": 2, "finnhub": 2, "polygon": 2, "fmp": 10, "eodhd": 24 * 60, "datagokr": 60, "twse": 60}
KR_EX = {"KRX", "KS", "KQ", "KO", "KOSPI", "KOSDAQ"}
TW_EX = {"TWSE", "TW", "TPEX", "TWO"}
BARS = common.ROOT / "radar" / "state" / "bars"
US_EX = {"NASDAQ", "NYSE", "AMEX", "ARCA", "BATS", "NYSEARCA", "US", ""}
EOD_EX = {"LSE": "LSE", "XETR": "XETRA", "TSE": "TSE", "KRX": "KO", "KOSDAQ": "KQ", "TWSE": "TW", "HKEX": "HK", "EURONEXT": "PA", "SIX": "SW"}


def cfg():
    c = (common.load_yaml("config/data_sources.yaml") or {}).get("market_data") or {}
    return {**DEFAULT, **c, "daily_cap": {**DEFAULT["daily_cap"], **(c.get("daily_cap") or {})}}


def split(sym):
    """'NASDAQ:NVDA' → ('NASDAQ', 'NVDA'), 'NVDA' → ('', 'NVDA'), 'RR.LSE' → ('LSE', 'RR')"""
    s = sym.strip()
    if ":" in s:
        ex, t = s.split(":", 1)
        return ex.upper(), t
    m = re.match(r"^(.+?)\.(LSE|XETRA|TSE|T|KO|KQ|KS|TW|TWO|HK|PA|SW)$", s)
    return (m.group(2), m.group(1)) if m else ("", s)


def is_us(sym):
    return split(sym)[0] in US_EX


def _day():
    return common.now_kst().date().isoformat()


def _st():
    st = common.load_state(STATE, {})
    if st.get("day") != _day():
        st = {"day": _day(), "used": {}, "off": st.get("off") or {}}
    return st


def _ok(src, st, c, n=1):
    off = (st.get("off") or {}).get(src)
    if off and off >= _day():
        return False
    until = (common.load_state(STATE + "_until", {}) or {}).get(src)
    if until and datetime.fromisoformat(until) > datetime.now(timezone.utc):
        return False
    return st["used"].get(src, 0) + n <= int(c["daily_cap"].get(src, 10 ** 6))


def _spend(src, st, n=1):
    st["used"][src] = st["used"].get(src, 0) + n
    common.save_state(STATE, st)


def _off(src, st, why):
    """429·402 → 원천별 냉각(COOL 분). 하루 상한형(FMP·EODHD)만 그날 전체를 막는다"""
    mins = COOL.get(src, 60)
    st.setdefault("why", {})[src] = why[:120]
    if mins >= 24 * 60:
        st.setdefault("off", {})[src] = _day()
    else:
        u = common.load_state(STATE + "_until", {}) or {}
        u[src] = (datetime.now(timezone.utc) + timedelta(minutes=mins)).isoformat()
        common.save_state(STATE + "_until", u)
    common.save_state(STATE, st)


def _pace(src, c=None):
    """분당·시간당 상한 — 자리가 15초 안에 나면 기다리고, 아니면 False(다음 원천으로)"""
    lim = {**RATE.get(src, {}), **(((c or {}).get("rate") or {}).get(src) or {})}
    if not lim:
        return True
    for _ in range(2):
        r = common.load_state(STATE + "_rate", {}) or {}
        now = time.time()
        ts = [t for t in r.get(src, []) if now - t < 3600]
        wait = 0
        if lim.get("min") and len([t for t in ts if now - t < 60]) >= lim["min"]:
            wait = 60 - (now - sorted(t for t in ts if now - t < 60)[-lim["min"]])
        if lim.get("hour") and len(ts) >= lim["hour"]:
            wait = max(wait, 3600 - (now - sorted(ts)[-lim["hour"]]))
        if wait <= 0:
            r[src] = ts + [now]
            common.save_state(STATE + "_rate", r)
            return True
        if wait > 15:
            return False
        time.sleep(wait + 0.5)
    return False


def _get(url):
    return json.loads(common.http_get(url, timeout=30).decode("utf-8"))


# ---------- 원천별 ----------
def tiingo_quote(key, syms, get=_get):
    us = [s for s in syms if is_us(s)]
    if not us:
        return {}, 0
    tick = {split(s)[1].lower().replace(".", "-"): s for s in us}
    out = {}
    for r in get(f"https://api.tiingo.com/iex/?tickers={','.join(tick)}&token={key}") or []:
        s = tick.get(str(r.get("ticker") or "").lower())
        last = r.get("last") or r.get("tngoLast")
        prev = r.get("prevClose")
        if s and last:
            out[s] = {"price": last, "change_pct": round((last / prev - 1) * 100, 3) if prev else None, "volume": None, "avg_volume": None,
                      "at": r.get("timestamp"), "src": "Tiingo IEX(거래량은 IEX 몫뿐이라 뺌)"}
    return out, 1


def twelvedata_quote(key, syms, get=_get, pause=61):
    us = [s for s in syms if is_us(s)]
    tick = {split(s)[1].upper(): s for s in us}
    names, out, calls = list(tick), {}, 0
    for i in range(0, len(names), 8):
        if i:
            time.sleep(pause)
        d = get(f"https://api.twelvedata.com/quote?symbol={','.join(names[i:i + 8])}&apikey={key}")
        calls += len(names[i:i + 8])
        if d.get("status") == "error":
            raise RuntimeError(str(d.get("message"))[:100])
        d = {names[i]: d} if "symbol" in d else d
        for k, r in d.items():
            s = tick.get(str(k).upper())
            if not s or not isinstance(r, dict) or r.get("close") in (None, ""):
                continue
            out[s] = {"price": float(r["close"]), "change_pct": float(r["percent_change"]) if r.get("percent_change") not in (None, "") else None,
                      "volume": float(r.get("volume") or 0) or None, "avg_volume": float(r.get("average_volume") or 0) or None,
                      "at": datetime.fromtimestamp(int(r["last_quote_at"] or r["timestamp"]), timezone.utc).isoformat() if r.get("timestamp") else None,
                      "src": "Twelve Data"}
    return out, calls


def _eod_code(sym):
    ex, t = split(sym)
    return f"{t.rstrip('.')}.{EOD_EX.get(ex, 'US') if ex not in US_EX else 'US'}"


def eodhd_quote(key, syms, get=_get):
    if not syms:
        return {}, 0
    codes = {_eod_code(s): s for s in syms}
    first, rest = list(codes)[0], list(codes)[1:]
    d = get(f"https://eodhd.com/api/real-time/{first}?fmt=json&api_token={key}" + (f"&s={','.join(rest)}" if rest else ""))
    rows = d if isinstance(d, list) else [d]
    out = {}
    for r in rows:
        s = codes.get(str(r.get("code") or ""))
        if s and r.get("close") not in (None, "NA"):
            out[s] = {"price": r["close"], "change_pct": r.get("change_p"), "volume": r.get("volume"), "avg_volume": None,
                      "at": datetime.fromtimestamp(int(r["timestamp"]), timezone.utc).isoformat() if str(r.get("timestamp") or "").isdigit() else None,
                      "src": "EODHD(지연 시세)"}
    return out, 1


def finnhub_quote(key, syms, get=_get):
    out, calls = {}, 0
    for s in [x for x in syms if is_us(x)]:
        if not _pace("finnhub"):
            break
        r = get(f"https://finnhub.io/api/v1/quote?symbol={split(s)[1].upper()}&token={key}")
        calls += 1
        if r and r.get("c"):
            out[s] = {"price": r["c"], "change_pct": r.get("dp"), "volume": None, "avg_volume": None,
                      "at": datetime.fromtimestamp(int(r["t"]), timezone.utc).isoformat() if r.get("t") else None, "src": "Finnhub"}
    return out, calls


def fmp_quote(key, syms, get=_get):
    out, calls = {}, 0
    for s in [x for x in syms if is_us(x)]:
        if not _pace("fmp"):
            break
        d = get(f"https://financialmodelingprep.com/stable/quote?symbol={split(s)[1].upper()}&apikey={key}")
        calls += 1
        r = (d or [{}])[0] if isinstance(d, list) else {}
        if r.get("price"):
            out[s] = {"price": r["price"], "change_pct": r.get("changePercentage"), "volume": r.get("volume"), "avg_volume": None,
                      "at": datetime.fromtimestamp(int(r["timestamp"]), timezone.utc).isoformat() if r.get("timestamp") else None, "src": "FMP"}
    return out, calls


def _kr_code(sym):
    ex, t = split(sym)
    return t.zfill(6) if ex in KR_EX and t.isdigit() else None


def _datagokr(key, code, rows=1, start=None, get=_get):
    q = {"serviceKey": key, "resultType": "json", "numOfRows": rows, "likeSrtnCd": code}
    if start:
        q["beginBasDt"] = start.replace("-", "")
    d = get("https://apis.data.go.kr/1160100/service/GetStockSecuritiesInfoService/getStockPriceInfo?" + urllib.parse.urlencode(q))
    items = (((d.get("response") or {}).get("body") or {}).get("items") or {}).get("item") or []
    return [r for r in (items if isinstance(items, list) else [items]) if r.get("srtnCd") == code]


def datagokr_quote(key, syms, get=_get):
    """한국 — 금융위 주식시세정보(전 영업일 종가, 하루 늦음)"""
    out, calls = {}, 0
    for s in syms:
        code = _kr_code(s)
        if not code or not _pace("datagokr"):
            continue
        rows = _datagokr(key, code, 1, get=get)
        calls += 1
        if rows:
            r = rows[0]
            out[s] = {"price": float(r["clpr"]), "change_pct": float(r.get("fltRt") or 0), "volume": float(r.get("trqu") or 0), "avg_volume": None,
                      "at": f"{r['basDt'][:4]}-{r['basDt'][4:6]}-{r['basDt'][6:]}", "src": "금융위 주식시세정보(전 영업일 종가)"}
    return out, calls


def _tw_table(get=_get):
    """TWSE·TPEx OpenAPI 전 종목 당일 종가 — 키 없음, 하루 1회 받아 캐시(radar/state/tw_close.json)"""
    st = common.load_state("tw_close", {})
    if st.get("day") == _day() and st.get("rows"):
        return st["rows"], 0
    rows = {}
    for r in get("https://openapi.twse.com.tw/v1/exchangeReport/STOCK_DAY_ALL") or []:
        try:
            c, ch = float(r["ClosingPrice"]), float(r.get("Change") or 0)
            rows[r["Code"]] = {"close": c, "chg": ch, "vol": float(r.get("TradeVolume") or 0), "date": r.get("Date"), "mkt": "TWSE"}
        except (ValueError, KeyError, TypeError):
            continue
    for r in get("https://www.tpex.org.tw/openapi/v1/tpex_mainboard_daily_close_quotes") or []:
        try:
            c, ch = float(r["Close"]), float(str(r.get("Change") or 0).strip() or 0)
            rows[r["SecuritiesCompanyCode"]] = {"close": c, "chg": ch, "vol": float(r.get("TradingShares") or 0), "date": r.get("Date"), "mkt": "TPEx"}
        except (ValueError, KeyError, TypeError):
            continue
    common.save_state("tw_close", {"day": _day(), "rows": rows})
    return rows, 2


def twse_quote(key, syms, get=_get):
    tw = [s for s in syms if split(s)[0] in TW_EX]
    if not tw:
        return {}, 0
    rows, calls = _tw_table(get)
    out = {}
    for s in tw:
        r = rows.get(split(s)[1])
        if r and r["close"]:
            prev = r["close"] - r["chg"]
            d = str(r.get("date") or "")   # 민국력 1151204 → 2026-12-04
            at = f"{int(d[:3]) + 1911}-{d[3:5]}-{d[5:7]}" if len(d) == 7 and d.isdigit() else None
            out[s] = {"price": r["close"], "change_pct": round(r["chg"] / prev * 100, 3) if prev else None, "volume": r["vol"], "avg_volume": None,
                      "at": at, "src": f"{r['mkt']} OpenAPI(당일 종가)"}
    return out, calls


def alpaca_quote(key, syms, get=None):
    """Alpaca 스냅숏 — 키 ID(ALPACA_API_KEY)+시크릿(ALPACA_SECRET_KEY), 여러 종목 1회"""
    us = [x for x in syms if is_us(x)]
    if not us or not _pace("alpaca"):
        return {}, 0
    env = common.load_env()
    tick = {split(x)[1].upper(): x for x in us}
    req = urllib.request.Request("https://data.alpaca.markets/v2/stocks/snapshots?feed=iex&symbols=" + ",".join(tick),
                                 headers={"APCA-API-KEY-ID": env.get("ALPACA_API_KEY", ""), "APCA-API-SECRET-KEY": key, "User-Agent": "ChiipResearch/1.0"})
    d = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
    out = {}
    for t, r in (d or {}).items():
        s = tick.get(t)
        last = ((r or {}).get("latestTrade") or {}).get("p")
        prev = ((r or {}).get("prevDailyBar") or {}).get("c")
        if s and last:
            out[s] = {"price": last, "change_pct": round((last / prev - 1) * 100, 3) if prev else None, "volume": ((r.get("dailyBar") or {}).get("v")),
                      "avg_volume": None, "at": (r.get("latestTrade") or {}).get("t"), "src": "Alpaca(IEX)"}
    return out, 1


def marketstack_quote(key, syms, get=_get):
    """해외 최후 — 월 100회라 하루 3회(daily_cap)"""
    codes = {}
    for x in syms:
        ex, t = split(x)
        codes[(t if ex in US_EX else f"{t}.{ {'TSE': 'XTKS', 'T': 'XTKS', 'LSE': 'XLON', 'XETRA': 'XETRA', 'HK': 'XHKG', 'HKEX': 'XHKG', 'PA': 'XPAR'}.get(ex, ex)}")] = x
    d = get(f"https://api.marketstack.com/v2/eod/latest?access_key={key}&symbols={','.join(codes)}")
    out = {}
    for r in (d or {}).get("data") or []:
        s = codes.get(r.get("symbol"))
        if s and r.get("close"):
            out[s] = {"price": r["close"], "change_pct": None, "volume": r.get("volume"), "avg_volume": None, "at": str(r.get("date"))[:10], "src": "Marketstack(종가)"}
    return out, 1


QUOTE = {"alpaca": alpaca_quote, "marketstack": marketstack_quote, "tiingo": tiingo_quote, "twelvedata": twelvedata_quote, "eodhd": eodhd_quote,
         "finnhub": finnhub_quote, "fmp": fmp_quote, "datagokr": datagokr_quote, "twse": twse_quote}


def tiingo_history(key, sym, start, get=_get):
    if not is_us(sym):
        return None
    t = split(sym)[1].lower().replace(".", "-")
    rows = get(f"https://api.tiingo.com/tiingo/daily/{t}/prices?startDate={start}&token={key}")
    return [{"date": r["date"][:10], "open": r.get("adjOpen"), "high": r.get("adjHigh"), "low": r.get("adjLow"), "close": r.get("adjClose"),
             "volume": r.get("volume")} for r in rows or []]


def twelvedata_history(key, sym, start, get=_get):
    if not is_us(sym):
        return None
    d = get(f"https://api.twelvedata.com/time_series?symbol={split(sym)[1]}&interval=1day&start_date={start}&apikey={key}")
    if d.get("status") == "error":
        raise RuntimeError(str(d.get("message"))[:100])
    return sorted(({"date": v["datetime"][:10], "open": float(v["open"]), "high": float(v["high"]), "low": float(v["low"]), "close": float(v["close"]),
                    "volume": float(v.get("volume") or 0)} for v in d.get("values") or []), key=lambda r: r["date"])


def eodhd_history(key, sym, start, get=_get):
    rows = get(f"https://eodhd.com/api/eod/{_eod_code(sym)}?from={start}&fmt=json&api_token={key}")
    return [{"date": r["date"], "open": r.get("open"), "high": r.get("high"), "low": r.get("low"), "close": r.get("adjusted_close") or r.get("close"),
             "volume": r.get("volume")} for r in rows or []]


def polygon_history(key, sym, start, get=_get):
    if not is_us(sym):
        return None
    if not _pace("polygon"):
        raise RuntimeError("분당 상한")
    end = common.now_kst().date().isoformat()
    d = get(f"https://api.polygon.io/v2/aggs/ticker/{split(sym)[1].upper()}/range/1/day/{start}/{end}?adjusted=true&sort=asc&limit=5000&apiKey={key}")
    return [{"date": datetime.fromtimestamp(r["t"] / 1000, timezone(timedelta(hours=-5))).date().isoformat(), "open": r.get("o"), "high": r.get("h"),
             "low": r.get("l"), "close": r.get("c"), "volume": r.get("v")} for r in (d or {}).get("results") or []]


def fmp_history(key, sym, start, get=_get):
    if not is_us(sym):
        return None
    if not _pace("fmp"):
        raise RuntimeError("분당 상한")
    d = get(f"https://financialmodelingprep.com/stable/historical-price-eod/full?symbol={split(sym)[1].upper()}&from={start}&apikey={key}")
    return sorted(({"date": r["date"][:10], "open": r.get("open"), "high": r.get("high"), "low": r.get("low"), "close": r.get("close"),
                    "volume": r.get("volume")} for r in (d if isinstance(d, list) else [])), key=lambda r: r["date"])


def datagokr_history(key, sym, start, get=_get):
    code = _kr_code(sym)
    if not code:
        return None
    if not _pace("datagokr"):
        raise RuntimeError("분당 상한")
    rows = _datagokr(key, code, 500, start, get=get)
    return sorted(({"date": f"{r['basDt'][:4]}-{r['basDt'][4:6]}-{r['basDt'][6:]}", "open": float(r["mkp"]), "high": float(r["hipr"]),
                    "low": float(r["lopr"]), "close": float(r["clpr"]), "volume": float(r.get("trqu") or 0)} for r in rows), key=lambda r: r["date"])


def jquants_history(key, sym, start, get=None):
    """J-Quants v2 일봉(x-api-key) — 무료 플랜은 지연 데이터라 이력 보충용"""
    ex, t = split(sym)
    if ex not in JP_EX or not t[:4].isdigit():
        return None
    if not _pace("jquants"):
        raise RuntimeError("분당 상한")
    req = urllib.request.Request(f"https://api.jquants.com/v2/equities/bars/daily?code={t[:4]}",
                                 headers={"x-api-key": key, "User-Agent": "ChiipResearch/1.0"})
    d = json.loads(urllib.request.urlopen(req, timeout=30).read().decode("utf-8"))
    return sorted(({"date": r["Date"], "open": r.get("AdjO"), "high": r.get("AdjH"), "low": r.get("AdjL"), "close": r.get("AdjC"), "volume": r.get("AdjVo")}
                   for r in (d or {}).get("data") or [] if r.get("AdjC") is not None and r["Date"] >= start), key=lambda r: r["date"])
    # 무료 플랜은 약 12주 지연 — 최근 구간을 물으면 빈 목록(지난 날짜를 현재처럼 돌려주지 않는다)


def marketstack_history(key, sym, start, get=_get):
    ex, t = split(sym)
    code = t if ex in US_EX else f"{t}.{ {'TSE': 'XTKS', 'T': 'XTKS', 'LSE': 'XLON', 'XETRA': 'XETRA', 'HK': 'XHKG', 'HKEX': 'XHKG', 'PA': 'XPAR'}.get(ex, ex)}"
    d = get(f"https://api.marketstack.com/v2/eod?access_key={key}&symbols={code}&date_from={start}&limit=1000")
    return sorted(({"date": str(r["date"])[:10], "open": r.get("adj_open") or r.get("open"), "high": r.get("adj_high") or r.get("high"),
                    "low": r.get("adj_low") or r.get("low"), "close": r.get("adj_close") or r.get("close"), "volume": r.get("volume")}
                   for r in (d or {}).get("data") or []), key=lambda r: r["date"])


def mcap(path, get=None):
    """companiesmarketcap 순위 CSV(전 세계 시가총액·USD 가격) — 하루 1회 캐시. 약관상 비편집 재배포 금지 → 내부 참고만, 피드에 표를 옮기지 않는다"""
    path = path.strip("/")
    st = common.load_state("mcap_cache", {})
    if (st.get(path) or {}).get("day") == _day():
        return st[path]["rows"]
    import csv
    import io
    raw = common.http_get(f"https://companiesmarketcap.com/{path}/?download=csv", timeout=30).decode("utf-8")
    rows = [{"rank": int(r["Rank"]), "name": r["Name"], "symbol": r["Symbol"], "mcap_usd": float(r["marketcap"] or 0),
             "price_usd": float(r["price (USD)"] or 0), "country": r["country"]} for r in csv.DictReader(io.StringIO(raw)) if r.get("Rank")]
    st[path] = {"day": _day(), "rows": rows}
    common.save_state("mcap_cache", st)
    return rows


HISTORY = {"jquants": jquants_history, "marketstack": marketstack_history, "tiingo": tiingo_history, "twelvedata": twelvedata_history, "eodhd": eodhd_history,
           "polygon": polygon_history, "fmp": fmp_history, "datagokr": datagokr_history}


def _bars_path(sym):
    return BARS / (re.sub(r"[^A-Za-z0-9._-]", "_", sym.upper()) + ".json")


def _last_session(today=None):
    """마지막으로 끝난 거래일(주말만 고려 — 휴장일은 캐시가 한 번 더 부르는 정도로 넘어간다)"""
    d = (today or common.now_kst().date()) - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d.isoformat()


def _cache_get(sym, days):
    p = _bars_path(sym)
    try:
        c = json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None, []
    rows = c.get("rows") or []
    fresh = bool(rows) and (rows[-1]["date"] >= _last_session() or c.get("checked") == _day())
    return (rows[-days:] if fresh and len(rows) >= min(days, c.get("max_days", days)) else None), rows


def _cache_put(sym, rows, src, old=()):
    m = {r["date"]: r for r in old}
    m.update({r["date"]: r for r in rows})
    BARS.mkdir(parents=True, exist_ok=True)
    allr = [m[k] for k in sorted(m)][-800:]
    _bars_path(sym).write_text(json.dumps({"src": src, "checked": _day(), "max_days": len(allr), "rows": allr}, ensure_ascii=False), encoding="utf-8")
    return allr


# ---------- 라우터 ----------
def quote(syms, env=None, fns=None):
    """→ ({심볼: 값}, {원천: 사유}) — 원천 순서대로, 빈 심볼만 다음 원천이 채운다"""
    c, st = cfg(), _st()
    env = env if env is not None else common.load_env()
    fns = fns or QUOTE
    out, why = {}, {}
    for src in c["quote"]:
        left = [s for s in syms if s not in out]
        if not left:
            break
        if KEYS.get(src) and not env.get(KEYS[src]):
            why[src] = "키 없음"
            continue
        if not _ok(src, st, c, 1):
            why[src] = "오늘 상한·막힘"
            continue
        try:
            got, calls = fns[src](env.get(KEYS[src] or "", ""), left)
            _spend(src, st, calls)
            out.update(got)
        except urllib.error.HTTPError as e:
            if e.code in (401, 402, 403, 429):
                _off(src, st, f"HTTP {e.code}")
            why[src] = f"HTTP {e.code}"
        except Exception as e:   # 원천 하나가 실패해도 다음 원천으로
            why[src] = f"{type(e).__name__}: {str(e)[:60]}"
    return out, why


def history(sym, days=60, env=None, fns=None, cache=True):
    c, st = cfg(), _st()
    env = env if env is not None else common.load_env()
    fns = fns or HISTORY
    old = []
    if cache:
        hit, old = _cache_get(sym, days)
        if hit:
            return hit, "캐시", {}
    start = (common.now_kst().date() - timedelta(days=int(days * 1.5) + 5)).isoformat()
    if old and len(old) >= days:   # 빈 날짜만 받는다
        start = old[-1]["date"]
    why = {}
    for src in c["history"]:
        if not env.get(KEYS[src]):
            why[src] = "키 없음"
            continue
        if not _ok(src, st, c, 1):
            why[src] = "오늘 상한·막힘"
            continue
        try:
            rows = fns[src](env[KEYS[src]], sym, start)
            if rows is None:
                why[src] = "이 시장 미지원"
                continue
            _spend(src, st, 1)
            if rows:
                allr = _cache_put(sym, rows, src, old) if cache else rows
                return allr[-days:], src, why
            why[src] = "빈 응답"
        except urllib.error.HTTPError as e:
            if e.code in (401, 402, 403, 429):
                _off(src, st, f"HTTP {e.code}")
            why[src] = f"HTTP {e.code}"
        except Exception as e:
            why[src] = f"{type(e).__name__}: {str(e)[:60]}"
    return [], None, why


def _miss(syms):
    """못 구한 심볼 기록 — TradingView get-ohlcv 훅(tv_budget.py)이 이 기록이 있을 때만 통과시킨다"""
    if not syms:
        return
    m = common.load_state("market_data_miss", {}) or {}
    now = datetime.now(timezone(timedelta(hours=9))).isoformat()
    for s in syms:
        m[s] = now
    common.save_state("market_data_miss", dict(sorted(m.items(), key=lambda kv: kv[1])[-300:]))


def connectors(now=None):
    """커넥터 상태 — TradingView(훅 예산 상태), Fiscal.ai·Easyconomics(channel_down), 키 API 사용량"""
    now = now or common.now_kst()
    out = {}
    tv = common.load_state("tv_budget", {})
    try:
        tvc = common.load_yaml("config/tv_budget.yaml") or {}
    except Exception:
        tvc = {}
    bu = tv.get("blocked_until")
    blocked = bool(bu and datetime.fromisoformat(bu) > now)
    out["tradingview"] = {"ok": not blocked and tv.get("used", 0) < int(tvc.get("daily_budget", 25)),
                          "note": f"막힘 {bu[5:16]}까지" if blocked else f"오늘 {tv.get('used', 0)}/{tvc.get('daily_budget', '?')}건"}
    down = common.load_state("channel_down", {})
    for ch in ("fiscal", "easyconomics"):
        until = down.get(ch)
        bad = bool(until and datetime.fromisoformat(until) > now)
        out[ch] = {"ok": not bad, "note": f"막힘 {until[5:16]}까지" if bad else "정상(기록상)"}
    st, c, env = _st(), cfg(), common.load_env()
    u = common.load_state(STATE + "_until", {}) or {}
    for src in KEYS:
        has = not KEYS[src] or bool(env.get(KEYS[src]))
        cool = u.get(src) and datetime.fromisoformat(u[src]) > datetime.now(timezone.utc)
        out[src] = {"ok": has and _ok(src, st, c), "note": f"오늘 {st['used'].get(src, 0)}/{c['daily_cap'].get(src, '-')}" +
                    ("" if has else " · 키 없음") + (f" · 막힘({(st.get('why') or {}).get(src)})" if (st.get('off') or {}).get(src) == _day() else "") +
                    (f" · 냉각 {datetime.fromisoformat(u[src]).astimezone(timezone(timedelta(hours=9))).strftime('%H:%M')}까지" if cool else "")}
    return out


FALLBACK = {   # 막힌 커넥터 → 대신 쓸 길(모델 안내문). config/data_sources.yaml connector_fallback와 같은 내용
    "tradingview": "시세·등락·거래량 = py radar/market_data.py quote <심볼…> · 일봉 = py radar/market_data.py history <심볼> [일수] · "
                   "ETF 시세 = Easyconomics etf_list · 스크리너 = Easyconomics screener_scan · 일본 컨센서스는 대체 없음('한도로 못 함')",
    "fiscal": "재무·추정 = Easyconomics company_financial_statements·company_profile·earnings_summary(2순위, scripts/fiscal/source_router.py next) · "
              "주가·일봉 = py radar/market_data.py history <심볼> · 어닝콜 = Easyconomics earnings_call_transcript·py radar/alphavantage.py --transcript",
    "easyconomics": "주가·일봉 = py radar/market_data.py · 재무 = Fiscal.ai(1순위) · 추정 = Zacks(Fiscal.ai company_analyst_estimates)",
}


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if not argv or argv[0] == "--status":
        st = connectors()
        for k, v in st.items():
            print(f"{'정상' if v['ok'] else '막힘'}  {k:13} {v['note']}")
        for k in ("tradingview", "fiscal", "easyconomics"):
            if not st[k]["ok"]:
                print(f"→ {k} 대신: {FALLBACK[k]}")
        return 0
    if argv[0] == "quote":
        q, why = quote(argv[1:])
        _miss([s for s in argv[1:] if s not in q])
        print(json.dumps({"quotes": q, "missing": [s for s in argv[1:] if s not in q], "why": why}, ensure_ascii=False, indent=1))
        return 0 if q else 2
    if argv[0] == "mcap":
        rows = mcap(argv[1] if len(argv) > 1 else "semiconductors/largest-semiconductor-companies-by-market-cap")
        print(json.dumps(rows[: int(argv[2]) if len(argv) > 2 else 50], ensure_ascii=False))
        return 0 if rows else 2
    if argv[0] == "history":
        rows, src, why = history(argv[1], int(argv[2]) if len(argv) > 2 else 60)
        if not rows:
            _miss([argv[1]])
        print(json.dumps({"symbol": argv[1], "src": src, "rows": rows, "why": why}, ensure_ascii=False))
        return 0 if rows else 2
    raise SystemExit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
