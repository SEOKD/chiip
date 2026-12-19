"""글로벌 증시 주간 상승률 수집 — EODHD 스크리너 API (위클리 리뷰 · Dean's Ticker 형식)

지역(US·US 중소형·Europe·Japan·Korea)별로 5거래일 상승률 상위 종목을 받아 시총·거래량·종목 유형으로 거른 뒤
knowledge/models/weekly_movers/YYYY-Www.csv 에 저장한다. 모델을 부르지 않는다.
한글 회사명·업종 표기는 위클리 리뷰(모델)가 붙인다.

사용: py radar/markets/weekly_movers.py            (토요일 06:00~09:00 KST에만 실행, 주 1회 — run_hourly가 30분마다 호출)
      py radar/markets/weekly_movers.py --force    (시간·중복 무시하고 지금 실행)
      py radar/markets/weekly_movers.py --exchanges   (EODHD 지원 거래소 목록에서 일본·한국·유럽 코드 확인)
"""
import csv
import json
import re
import sys
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pollers import common  # noqa: E402

CONFIG = "config/weekly_movers.yaml"
OUT_DIR = common.ROOT / "knowledge" / "models" / "weekly_movers"
API = "https://eodhd.com/api"
COLS = ["region", "rank", "pct_change", "name_en", "ticker", "exchange", "currency", "market_cap_usd",
        "sector", "industry", "last_day", "as_of", "name_ko", "desc_ko", "theme"]


def _key():
    key = common.load_env().get("EODHD_API_KEY")
    if not key:
        raise RuntimeError("EODHD_API_KEY 없음 (D:\\local-only\\secrets\\.env)")
    return key


def _get(path, key, **params):
    params["api_token"] = key
    params.setdefault("fmt", "json")
    raw = common.http_get(f"{API}/{path}?{urllib.parse.urlencode(params)}", timeout=60)
    return json.loads(raw)


def fx_rates(key, cfg):
    """통화 → 1 USD당 단위. EODHD 환율 실패 시 설정값"""
    rates = dict(cfg.get("fx_fallback_per_usd", {}))
    for cur in [c for c in rates if c not in ("USD", "GBX")]:
        try:
            d = _get(f"real-time/USD{cur}.FOREX", key)
            if float(d.get("close") or 0) > 0:
                rates[cur] = float(d["close"])
        except Exception:  # 환율 하나 실패는 설정값으로
            pass
    if "GBP" in rates:
        rates["GBX"] = rates["GBP"] * 100  # 런던 시세는 펜스(GBX) 단위가 섞임
    return rates


def screen(key, exchange, limit):
    filters = json.dumps([["exchange", "=", exchange]])
    d = _get("screener", key, filters=filters, sort="refund_5d_p.desc", limit=limit)
    return d.get("data", d) if isinstance(d, dict) else d


def to_usd(value, currency, rates):
    try:
        return float(value) / rates[currency]
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        return None


def pick(rows, region, cfg, rates):
    excl = re.compile(cfg.get("exclude_name_pattern", r"$^"), re.I)
    lo, hi = region.get("market_cap_usd_min", 0), region.get("market_cap_usd_max")
    seen, out = set(), []
    for r in sorted(rows, key=lambda r: float(r.get("refund_5d_p") or -1e9), reverse=True):
        name = (r.get("name") or "").strip()
        if not name or excl.search(name) or not (r.get("sector") or r.get("industry")):
            continue  # 업종 없는 행은 대부분 ETF·펀드
        if float(r.get("avgvol_200d") or 0) < cfg.get("min_avg_volume_200d", 0):
            continue
        cap = to_usd(r.get("market_capitalization"), r.get("currency_symbol") or r.get("currency"), rates)
        if cap is None or cap < lo or (hi and cap >= hi):
            continue
        norm = re.sub(r"\W+", "", name.lower())[:30]
        if norm in seen:  # 여러 거래소 중복 상장
            continue
        seen.add(norm)
        out.append({"pct_change": round(float(r["refund_5d_p"]), 1), "name_en": name, "ticker": r.get("code"),
                    "exchange": r.get("exchange"), "currency": r.get("currency_symbol") or r.get("currency"),
                    "market_cap_usd": round(cap), "sector": r.get("sector") or "", "industry": r.get("industry") or "",
                    "last_day": r.get("last_day_data_date") or ""})
        if len(out) >= region["count"]:
            break
    return out


def week_id(dt=None):
    y, w, _ = (dt or common.now_kst()).isocalendar()
    return f"{y}-W{w:02d}"


def collect(force=False):
    now = common.now_kst()
    wid = week_id(now)
    state = common.load_state("weekly_movers")
    if not force and (now.weekday() != 5 or not 6 <= now.hour < 9 or state.get("last_week") == wid):
        return 0, 0  # 토요일 06~09시 KST, 주 1회
    cfg = common.load_yaml(CONFIG) or {}
    key = _key()
    rates = fx_rates(key, cfg)
    rows_out, missing = [], []
    for region in cfg.get("regions", []):
        if not region.get("exchanges"):
            missing.append(region["key"])
            continue
        rows = []
        for ex in region["exchanges"]:
            try:
                rows += screen(key, ex, cfg.get("fetch_limit", 100))
            except Exception as exc:  # 거래소 하나 실패는 기록만
                missing.append(f"{region['key']}:{ex}:{type(exc).__name__}")
        for i, r in enumerate(pick(rows, region, cfg, rates), 1):
            rows_out.append({"region": region["key"], "rank": i, **r, "as_of": common.iso(now)})
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{wid}.csv"
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows_out)
    state.update(last_week=wid, last_file=str(path.name), missing=missing)
    common.save_state("weekly_movers", state)
    common.record_health("src-weekly-movers", True, f"누락 {missing}" if missing else None)
    return len(rows_out), len(rows_out)


def put(src, wid=None, merge=False):
    """Weekly Review 모델이 TradingView 스크리너(change|1W)로 뽑아 쓴 JSON → 주차 CSV(2026-10-31 재설계, 지시서 .claude/skills/weekly-review)
    merge=True: 새 파일에 있는 지역만 바꾸고 다른 지역 행은 둔다 — 빠진 지역 보충(chiip-weekly-fill, 2026-11-21 마스터 지시)"""
    rows = json.loads(Path(src).read_text(encoding="utf-8"))
    import yaml   # 업종은 config/weekly_review.yaml themes 중 하나(2026-11-14 마스터 지시 "섹터 분류를 제대로 해라")
    themes = (yaml.safe_load((common.ROOT / "config" / "weekly_review.yaml").read_text(encoding="utf-8")) or {}).get("themes") or {}
    bad = [f"{r.get('name_ko')}({r.get('theme')})" for r in rows if themes and r.get("theme") not in themes]
    if bad:
        raise SystemExit(f"업종이 분류표에 없음: {', '.join(bad)} — config/weekly_review.yaml themes에서 고른다")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path = OUT_DIR / f"{wid or week_id()}.csv"
    if merge and path.exists():
        new = {r.get("region") for r in rows}
        with path.open(encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if r.get("region") not in new] + rows
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return path, len(rows)


# ---- TradingView 한 번 호출로 지역 상위 뽑기(2026-12-19 마스터 지시 "Weekly Report에서 유럽&영국과 일본, 한국 주식종목의 주간상승률 상위순도 표기하라")
# 49~51주차 3주 연속 미수록. TradingView 스크리너는 이제 시가총액(market_cap_basic)을 주지 않고 거르지도 않는다("cannot be offered") — 시총 하한 대신
# 30일 평균 거래대금(average_volume_30d_calc × close, 달러 환산) 하한과 주가 하한으로 동전주·초소형주를 거른다(대리 지표, 보고서 각주에 밝힌다).
# 유럽은 market "global" + exchange 목록으로 한 번에(나라별 10번 대신). 일본·한국은 market japan·korea 한 번씩. 각 limit 100~150, sort change|1W.
TV_EXCLUDE = re.compile(r"Special Purpose|SPAC|Acquisition Co|\bPref|Preferred|우선주|Trust\b|Investment Trust|\bETF\b|\bETN\b|Fund\b", re.I)


JP_SIZE_KEEP = {"1", "2", "4"}   # TOPIX Core30·Large70·Mid400 ≈ 시총 상위 500(하한 약 2천억 엔) — 일본은 공식 규모 구분으로 시총을 대신한다


def jp_sizes():
    """{종목코드: 규모코드} — JPX 上場銘柄一覧(data_j.xlsx, robots 허용, scripts/discovery/universe.py와 같은 원천). 7일 캐시"""
    st = common.load_state("jpx_size")
    if st.get("at") and (common.now_kst() - __import__("datetime").datetime.fromisoformat(st["at"])).days < 7:
        return st.get("size") or {}
    sys.path.insert(0, str(common.ROOT / "scripts" / "discovery"))
    import universe
    rows = list(universe._xlsx_rows(common.http_get(universe.JPX, timeout=60)))
    size = {str(r.get("B") or "").strip(): str(r.get("I") or "").strip() for r in rows[1:] if r.get("B")}
    common.save_state("jpx_size", {"at": common.iso(common.now_kst()), "size": size})
    return size


def tv_filter(rows, region, cfg=None, sizes=None):
    """TradingView 스크리너 행(description·close·change|1W·currency·average_volume_30d_calc·symbol) → 거른 상위 count개"""
    cfg = cfg or common.load_yaml(CONFIG) or {}
    tv = cfg.get("tradingview") or {}
    fx = cfg.get("fx_fallback_per_usd") or {}
    floor = (tv.get("min_turnover_usd") or {}).get(region, 5_000_000)
    pmin = tv.get("min_price") or {}
    count = next((r.get("count", 10) for r in cfg.get("regions") or [] if r.get("key") == region), 10)
    out = []
    for r in sorted(rows, key=lambda r: -(r.get("change|1W") or -1e9)):
        cur, px, vol = r.get("currency") or "USD", r.get("close"), r.get("average_volume_30d_calc")
        if px is None or vol is None or not fx.get(cur) or TV_EXCLUDE.search(str(r.get("description") or "")):
            continue
        if px < float(pmin.get(cur, 0)):
            continue
        usd = px * vol / float(fx[cur])
        if usd < floor:
            continue
        sym = str(r.get("symbol") or "")
        if region == "JP":
            sizes = sizes if sizes is not None else jp_sizes()
            if sizes.get(sym.split(":")[-1]) not in JP_SIZE_KEEP:
                continue
        out.append({"region": region, "rank": len(out) + 1, "pct_change": round(float(r["change|1W"]), 1), "name_en": r.get("description"),
                    "ticker": sym.split(":")[-1], "exchange": sym.split(":")[0], "currency": cur, "avg_turnover_usd_m": round(usd / 1e6, 1)})
        if len(out) >= count:
            break
    return out


def tv_pending(files_regions, wid=None):
    """[(TradingView 응답 JSON 파일, 지역)] → knowledge/models/weekly_movers/<주차>_tv_pending.json(이름·업종은 Weekly 모델이 붙인다)"""
    rows = []
    for f, region in files_regions:
        d = json.loads(Path(f).read_text(encoding="utf-8"))
        d = d.get("data", d)
        rows += tv_filter(d.get("rows") or [], region)
    path = OUT_DIR / f"{wid or week_id()}_tv_pending.json"
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    return path, len(rows)


def run():  # run_hourly 진입점 — provider가 eodhd일 때만 스스로 수집한다
    return collect() if (common.load_yaml(CONFIG) or {}).get("provider") == "eodhd" else (0, 0)


def list_exchanges():
    d = _get("exchanges-list/", _key())
    for e in d:
        if e.get("CountryISO2") in ("JP", "KR", "GB", "DE", "FR", "NL", "IT", "ES", "CH", "SE", "DK", "FI", "BE", "NO", "US"):
            print(f"{e.get('Code'):8} {e.get('CountryISO2')} {e.get('Currency'):4} {e.get('Name')}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--exchanges" in sys.argv:
        list_exchanges()
    elif "--tv-pending" in sys.argv:   # --tv-pending <주차> <응답.json>=EU <응답.json>=JP ...
        i = sys.argv.index("--tv-pending")
        pairs = [tuple(a.rsplit("=", 1)) for a in sys.argv[i + 2:] if "=" in a]
        print(tv_pending(pairs, sys.argv[i + 1]))
    elif "--put" in sys.argv:
        i = sys.argv.index("--put")
        wid = sys.argv[i + 2] if len(sys.argv) > i + 2 and not sys.argv[i + 2].startswith("--") else None
        print(put(sys.argv[i + 1], wid, merge="--merge" in sys.argv))
    else:
        print(collect(force="--force" in sys.argv))
