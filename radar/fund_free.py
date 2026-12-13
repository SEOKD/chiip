"""무료 키 API 펀더멘털 채널 — FMP·Finnhub (마스터 지시 2026-12-13 "Fiscal.ai와 TradingView, Easyconomics는 호출에 제한이 있으니까
다양한 채널을 참조할 수 있도록 구상하라", ADR-052)

MCP 한도(Fiscal.ai 주 10,000건·일 3,000건, TradingView 하루 수십 건, Easyconomics 하루 약 500건)를 쓰지 않는 미국 상장·ADR 재무·추정·목표가 채널.
2026-12-13 실제 호출로 확인한 무료 범위:
  ※ FMP 무료 키는 일부 대형주만 열린다(NVDA·TSM 됨, ACMR·UCTT·CRDO·HPE·INOD는 402) — 402가 난 종목은 30일 건너뛰고(_fmp_no.json) Finnhub만 쓴다.
     Finnhub는 중소형주도 열린다 → 기본 원천. stock/metric에 forwardPE·evEbitdaTTM·evRevenueTTM·마진·성장률·시총·EV가 있다.
  FMP(stable, 하루 250회 — radar/market_data.py와 같은 상한 230을 나눠 쓴다): quote(가격·50/200일 평균·52주) · profile(섹터·산업) ·
      income-statement(분기·연간) · analyst-estimates(연간 매출·EBITDA·EPS 평균/고/저, 앞으로 여러 해) · price-target-consensus · grades-consensus ·
      ratios-ttm · key-metrics-ttm · earnings(발표일·EPS·매출 추정/실적)
  Finnhub(분당 60회): stock/recommendation(의견 분포 월별) · stock/earnings(최근 4분기 EPS 실적·추정·서프라이즈) · stock/metric · stock/profile2 ·
      calendar/earnings(EPS·매출 추정 포함). stock/price-target은 유료(403).
쓰는 곳: Analysis 동종 비교·사전 업사이드·Portfolio·Valuation Queue 알파 재료처럼 '대체 가능한' 항목. Fiscal.ai는 대체가 없는 항목(어닝콜 전문·추정 변경 이력·
  과거 Fwd 배수 레인지·세그먼트 KPI·비미국 커버리지)에 남긴다(config/channel_map.yaml).
결과는 하루 캐시(radar/inbox/fund_free/<티커>.json, git 제외 — 개인·내부 사용, 재배포하지 않는다). 키 값은 출력하지 않는다.
사용: py radar/fund_free.py NVDA                 # 요약 JSON(캐시 우선)
      py radar/fund_free.py NVDA --fresh         # 캐시 무시
      py radar/fund_free.py NVDA --fund-line     # scripts/fiscal/templates/fundamentals.js와 같은 꼴 → adapter.py --fund <id> <파일>
      py radar/fund_free.py --status             # 오늘 FMP·Finnhub 사용량
      py radar/fund_free.py --calendar 2026-12-14 2026-12-18 [티커…]   # Finnhub 실적 일정(EPS·매출 추정 포함, 한 번 호출로 미국 전체)
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402
import market_data as md  # noqa: E402

CACHE = common.ROOT / "radar" / "inbox" / "fund_free"
FMP = "https://financialmodelingprep.com/stable/{path}{sep}apikey={key}"
FH = "https://finnhub.io/api/v1/{path}{sep}token={key}"
FMP_PATHS = {   # 이름 → 경로(요약에 쓰는 것만, 한 종목 9회)
    "quote": "quote?symbol={t}",
    "profile": "profile?symbol={t}",
    "income_q": "income-statement?symbol={t}&period=quarter&limit=8",
    "estimates_a": "analyst-estimates?symbol={t}&period=annual&limit=4",
    "target": "price-target-consensus?symbol={t}",
    "grades": "grades-consensus?symbol={t}",
    "ratios": "ratios-ttm?symbol={t}",
    "metrics": "key-metrics-ttm?symbol={t}",
    "earnings": "earnings?symbol={t}&limit=6",
}
FH_PATHS = {"recommendation": "stock/recommendation?symbol={t}", "surprise": "stock/earnings?symbol={t}", "metric": "stock/metric?symbol={t}&metric=all",
            "profile2": "stock/profile2?symbol={t}", "fh_quote": "quote?symbol={t}"}
FMP_NO = CACHE / "_fmp_no.json"   # FMP 무료 범위 밖(402) 종목 → 날짜


class Limited(Exception):
    pass


class OutOfPlan(Exception):
    pass


def _fmp_no():
    try:
        return json.loads(FMP_NO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _call(src, url_tpl, path, key, st, c, get):
    if not md._ok(src, st, c) or not md._pace(src, c):
        raise Limited(f"{src} 하루 상한·속도")
    url = url_tpl.format(path=path, sep="&" if "?" in path else "?", key=key)
    try:
        d = get(url)
    except Exception as e:
        msg = str(e)
        if "402" in msg or "403" in msg:
            raise OutOfPlan(msg[:60])   # 무료 범위 밖(FMP 중소형주 402, Finnhub price-target 403) — 원천 전체를 식히지 않는다
        if "429" in msg or "Limit" in msg:
            md._off(src, st, msg)
            raise Limited(f"{src} {msg[:60]}")
        raise
    md._spend(src, st)
    return d


def fetch(ticker, get=None, env=None, parts=None):
    """원자료(이름 → 응답). 키가 없거나 상한이면 그 원천은 빈칸 — 어느 칸이 비었는지 missing에 남긴다"""
    get = get or md._get
    env = env if env is not None else common.load_env()
    st, c = md._st(), md.cfg()
    t = ticker.upper().replace(".", "-") if "." in ticker and not ticker.upper().endswith((".T", ".KS", ".TW")) else ticker.upper()
    raw, missing = {}, []
    no = _fmp_no()
    fmp_ok = bool(env.get("FMP_API_KEY")) and not (no.get(t) and no[t] >= (datetime.now(timezone.utc).date().replace(day=1)).isoformat()[:7])
    for name, p in FMP_PATHS.items():
        if parts and name not in parts or not fmp_ok:
            continue
        try:
            raw[name] = _call("fmp", FMP, p.format(t=t), env["FMP_API_KEY"], st, c, get)
        except OutOfPlan:
            no[t] = datetime.now(timezone.utc).date().isoformat()   # 이 종목은 FMP 무료 범위 밖 — 이달 건너뜀
            CACHE.mkdir(parents=True, exist_ok=True)
            FMP_NO.write_text(json.dumps(no, ensure_ascii=False, indent=0), encoding="utf-8")
            fmp_ok = False
        except Limited as e:
            missing.append(f"fmp:{name}({e})")
            fmp_ok = False
        except Exception as e:
            missing.append(f"fmp:{name}({type(e).__name__})")
    for name, p in FH_PATHS.items():
        if parts and name not in parts:
            continue
        if not env.get("FINNHUB_API_KEY"):
            missing.append(f"finnhub:{name}(키 없음)")
            continue
        try:
            raw[name] = _call("finnhub", FH, p.format(t=t), env["FINNHUB_API_KEY"], st, c, get)
        except OutOfPlan:
            continue
        except Limited as e:
            missing.append(f"finnhub:{name}({e})")
        except Exception as e:
            missing.append(f"finnhub:{name}({type(e).__name__})")
    return raw, missing


def _first(x):
    return x[0] if isinstance(x, list) and x else (x if isinstance(x, dict) else {})


def summarize(ticker, raw, missing=(), today=None):
    """원자료 → 요약(필드 이름은 Fiscal fundamentals 줄과 맞춘다). 모르는 값은 None — 지어 채우지 않는다"""
    today = today or datetime.now(timezone.utc).date().isoformat()
    q, pf, tg, gr, rt, km = (_first(raw.get(k)) for k in ("quote", "profile", "target", "grades", "ratios", "metrics"))
    inc = sorted([r for r in (raw.get("income_q") or []) if isinstance(r, dict)], key=lambda r: r.get("date") or "")
    rev = [r.get("revenue") for r in inc]
    ttm = sum(rev[-4:]) if len(rev) >= 4 and all(v is not None for v in rev[-4:]) else None
    prev = sum(rev[-8:-4]) if len(rev) >= 8 and all(v is not None for v in rev[-8:-4]) else None
    opi = [r.get("operatingIncome") for r in inc[-4:]]
    op = sum(opi) if len(opi) == 4 and all(v is not None for v in opi) else None
    eps_ttm_l = [r.get("epsDiluted") if r.get("epsDiluted") is not None else r.get("eps") for r in inc[-4:]]
    eps_ttm = sum(eps_ttm_l) if len(eps_ttm_l) == 4 and all(v is not None for v in eps_ttm_l) else None
    est = sorted([r for r in (raw.get("estimates_a") or []) if isinstance(r, dict)], key=lambda r: r.get("date") or "")
    fwd = [r for r in est if (r.get("date") or "") > today]
    sur = sorted([r for r in (raw.get("surprise") or []) if isinstance(r, dict)], key=lambda r: r.get("period") or "", reverse=True)
    rec = sorted([r for r in (raw.get("recommendation") or []) if isinstance(r, dict)], key=lambda r: r.get("period") or "", reverse=True)
    rec0 = rec[0] if rec else {}
    nxt = sorted([r for r in (raw.get("earnings") or []) if isinstance(r, dict) and r.get("epsActual") is None and (r.get("date") or "") >= today],
                 key=lambda r: r.get("date") or "")
    fm = (raw.get("metric") or {}).get("metric") or {} if isinstance(raw.get("metric"), dict) else {}
    p2 = raw.get("profile2") if isinstance(raw.get("profile2"), dict) else {}
    fq = raw.get("fh_quote") if isinstance(raw.get("fh_quote"), dict) else {}
    price = q.get("price") or fq.get("c") or None
    eps_f = fwd[0].get("epsAvg") if fwd else None
    sh = p2.get("shareOutstanding")   # 백만 주
    fh_rev = fm.get("revenuePerShareTTM") * sh * 1e6 if fm.get("revenuePerShareTTM") and sh else None
    pct = lambda v: v / 100 if v is not None else None
    if ttm is None and fh_rev:
        ttm = fh_rev
    return {
        "ticker": ticker.upper(), "as_of": today, "src": "FMP·Finnhub(무료 키 API)", "currency": pf.get("currency") or (inc[-1].get("reportedCurrency") if inc else None),
        "price": price, "ma50": q.get("priceAvg50"), "ma200": q.get("priceAvg200"), "high_52w": q.get("yearHigh") or fm.get("52WeekHigh"), "low_52w": q.get("yearLow") or fm.get("52WeekLow"),
        "mcap": q.get("marketCap") or km.get("marketCap") or (fm["marketCapitalization"] * 1e6 if fm.get("marketCapitalization") else None),
        "ev": km.get("enterpriseValueTTM") or (fm["enterpriseValue"] * 1e6 if fm.get("enterpriseValue") else None), "ev_sales": km.get("evToSalesTTM") or fm.get("evRevenueTTM"),
        "ev_ebitda": km.get("evToEBITDATTM") or km.get("enterpriseValueOverEBITDATTM") or fm.get("evEbitdaTTM"),
        "rev_ttm": ttm, "rev_growth": (ttm / prev - 1) if ttm and prev else pct(fm.get("revenueGrowthTTMYoy")),
        "op_margin": (op / ttm) if ttm and op is not None else pct(fm.get("operatingMarginTTM")),
        "gross_margin": rt.get("grossProfitMarginTTM") or pct(fm.get("grossMarginTTM")), "pe_ttm": rt.get("priceToEarningsRatioTTM") or fm.get("peTTM"),
        "pb": rt.get("priceToBookRatioTTM") or fm.get("pb"),
        "eps_ttm": eps_ttm if eps_ttm is not None else fm.get("epsTTM"), "eps_fwd": eps_f,
        "pe_fwd": (price / eps_f) if price and eps_f and eps_f > 0 else fm.get("forwardPE"), "fwd_fy": fwd[0].get("date") if fwd else None,
        "estimates": [{"fy_end": r.get("date"), "rev": r.get("revenueAvg"), "ebitda": r.get("ebitdaAvg"), "eps": r.get("epsAvg"), "eps_low": r.get("epsLow"),
                       "eps_high": r.get("epsHigh"), "n_eps": r.get("numAnalystsEps")} for r in fwd[:3]],
        "surprises": [round(r["surprisePercent"], 1) if r.get("surprisePercent") is not None else None for r in sur[:4]],
        "surprise_rows": [{"period": r.get("period"), "eps": r.get("actual"), "est": r.get("estimate")} for r in sur[:4]],
        "target_mean": tg.get("targetConsensus"), "target_median": tg.get("targetMedian"), "target_high": tg.get("targetHigh"), "target_low": tg.get("targetLow"),
        "ratings": {k: rec0.get(k) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")} if rec0 else {k: gr.get(k) for k in ("strongBuy", "buy", "hold", "sell", "strongSell")} if gr else None,
        "ratings_period": rec0.get("period") if rec0 else None, "consensus": gr.get("consensus"),
        "n_analysts": sum(v or 0 for v in (rec0 or gr or {}).values() if isinstance(v, (int, float))) if (rec0 or gr) else None,
        "next_earnings": ({"date": nxt[0].get("date"), "eps_est": nxt[0].get("epsEstimated"), "rev_est": nxt[0].get("revenueEstimated")} if nxt else None),
        "quarters": [{"period": r.get("date"), "fy": r.get("fiscalYear"), "fp": r.get("period"), "rev": r.get("revenue"), "op": r.get("operatingIncome"),
                      "eps": r.get("epsDiluted") if r.get("epsDiluted") is not None else r.get("eps")} for r in inc[-8:]],
        "sector": pf.get("sector"), "industry": pf.get("industry") or p2.get("finnhubIndustry"), "missing": list(missing),
        "fmp": bool(q or inc), "finnhub": bool(fm or rec),
    }


def get_pack(ticker, fresh=False, get=None, env=None):
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{ticker.upper().replace('/', '_')}.json"
    today = datetime.now(timezone.utc).date().isoformat()
    if not fresh and f.exists():
        d = json.loads(f.read_text(encoding="utf-8"))
        if d.get("as_of") == today and (d.get("finnhub") or not d.get("missing")):
            return d
    raw, missing = fetch(ticker, get=get, env=env)
    d = summarize(ticker, raw, missing, today)
    if any(d.get(k) is not None for k in ("price", "rev_ttm", "eps_fwd", "target_mean")):
        f.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    return d


def fund_line(d):
    """fundamentals.js 출력과 같은 꼴(adapter.py --fund가 읽는다) — 출처 표시는 src"""
    keep = ("as_of", "currency", "mcap", "ev_sales", "rev_ttm", "rev_growth", "op_margin", "n_analysts", "price", "ma50", "ma200", "high_52w", "low_52w",
            "eps_fwd", "eps_ttm", "surprises", "target_mean", "sector", "industry")
    return {"key": d["ticker"], **{k: d.get(k) for k in keep}, "src": d.get("src")}


def calendar(start, end, tickers=None, get=None, env=None):
    """Finnhub calendar/earnings — 한 번 호출로 기간 안 미국 발표 전부(시각 bmo·amc, EPS·매출 추정). tickers를 주면 그 종목만"""
    get = get or md._get
    env = env if env is not None else common.load_env()
    if not env.get("FINNHUB_API_KEY"):
        return {"error": "키 없음(FINNHUB_API_KEY)"}
    st, c = md._st(), md.cfg()
    d = _call("finnhub", FH, f"calendar/earnings?from={start}&to={end}", env["FINNHUB_API_KEY"], st, c, get) or {}
    rows = d.get("earningsCalendar") or []
    if tickers:
        want = {t.upper() for t in tickers}
        rows = [r for r in rows if str(r.get("symbol") or "").upper() in want]
    CACHE.mkdir(parents=True, exist_ok=True)
    (CACHE / f"calendar_{start}_{end}.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    return {"n": len(rows), "rows": [{"symbol": r.get("symbol"), "date": r.get("date"), "hour": r.get("hour"), "q": f"{r.get('year')}Q{r.get('quarter')}",
                                      "eps_est": r.get("epsEstimate"), "rev_est": r.get("revenueEstimate")} for r in rows]}


def status():
    st, c = md._st(), md.cfg()
    return {k: f"{st['used'].get(k, 0)}/{c['daily_cap'].get(k, '∞')}" for k in ("fmp", "finnhub")}


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if argv and argv[0] == "--calendar":
        r = calendar(argv[1], argv[2], argv[3:] or None)
        print(json.dumps(r if argv[3:] else {"n": r.get("n"), "rows": (r.get("rows") or [])[:40], "error": r.get("error")}, ensure_ascii=False, indent=1))
        return 0
    if not argv or argv[0] == "--status":
        print(json.dumps(status(), ensure_ascii=False))
        return 0
    d = get_pack(argv[0], fresh="--fresh" in argv)
    print(json.dumps(fund_line(d) if "--fund-line" in argv else d, ensure_ascii=False, indent=None if "--fund-line" in argv else 1))
    return 0 if not d.get("missing") else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
