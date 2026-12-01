"""Chiip Spotlight — 실시간 주목 종목 감지 → 알파 산정 대기열 (마스터 지시 2026-12-01, 설정 config/spotlight.yaml)

마스터: "Fiscal.ai·Telegram·Quantral·X·Reddit·TradingView·finviz·Investing.com 등 재무 데이터와 어닝콜 스크립트, IB 커버리지 등 모든 파이프라인을
다 활용해 전 종목을 발굴하라. 단, 처음부터 전 종목 정량 사전 점수를 매기지 말고 특정 이벤트와 투자자 관심, 거래량, 어닝, IB 커버리지 등으로
실시간 주목받는 종목을 감지하고 이를 알파 점수로 매겨 … 주요 EU 국가와 영국, 홍콩도 포함하라."

흐름(이 파일은 결정론 — 모델 호출 없음):
  감지 → v2_queue '알파 산정'(alpha_watch.enqueue, 주목 점수 spot 우선) → chiip-valuation-queue가 알파 판단
  → 알파 ≥ 5.0 TradingView 와치리스트(tv_sync.chiip_picks) → 업사이드 ≥ 10%·손익비 ≥ 1.0 Analysis(pick_report)
  → Strong Buy 포트폴리오 매니지먼트(portfolio/tenbagger_gate·watchlist)
범주(종목별 상한 합 ≥ threshold면 주목):
  earnings   inbox 실적(8-K 2.02·決算·營收·RNS 결과·IR 실적 보도) + 모델이 넘긴 earnings_change_radar
  ib         모델이 넘긴 애널리스트 등급 변경(Easyconomics analyst_rating_changes·alpha_signals analyst_change)
  volume     결정론 일별 시세(대만 TWSE·TPEx 전 종목, 한국 공공데이터포털 금융위 주식시세 — 활용 승인 뒤, 미국 Tiingo IEX 등락)
             + 모델이 넘긴 스크리너(Easyconomics us·jp·eu·tw 이상 거래량·급등락, TradingView 홍콩·영국) + inbox 주가 급변(src-price-move)
  disclosure inbox 공시·IR·보도자료(8-K·TDnet·MOPS·RNS, 정례 공시 제외)
  news       inbox 실체 언급 수 급증(24시간 ÷ 14일 일평균)
  social     Quantral 급증 Z(knowledge/models/social/latest.json) · WSB 감성 상위(retail_latest — Reddit은 집계만)
  leads      발굴 단서 장부 7일(내부자·행동주의·구루·특수상황·핵심 솔루션·국장 테마)
원천 경계: Finviz·Investing.com 직접 수집은 robots·약관 미통과 — Finviz 등급 변경은 Easyconomics 커넥터가 주는 집계만 쓴다. X는 언론 인용 제목,
  Reddit은 ApeWisdom·Quantral 집계, 텔레그램은 공개 채널(본문·작성자 미저장). 신호는 주장(claim)이 아니다 — 금지표: 주가 급등·관심 → 펀더멘털이 아니다.
저장: knowledge/models/discovery/spotlight_latest.json(오늘 주목 명단) · spotlight_log.csv(넣은 기록 — 성적표) · 모델 입력·시세 이력은 radar/state/spotlight/(git 제외)
사용: py radar/spotlight.py                 # 감지 + 대기열(run_hourly 60분)
      py radar/spotlight.py --dry           # 감지만 출력
      py radar/spotlight.py --put <종류> <파일> [시장]   # 종류 ratings | screener | earnings | tv  (모델 하루 1회 스윕)
      py radar/spotlight.py --specs         # 모델 스윕 호출 목록
      py radar/spotlight.py --sweep-due | --sweep-done   # 하루 1회 스윕 관문(chiip-tenbagger 1-0)
"""
import csv
import glob
import json
import math
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

ROOT = common.ROOT
DISC = ROOT / "knowledge" / "models" / "discovery"
LATEST = DISC / "spotlight_latest.json"
LOG = DISC / "spotlight_log.csv"
LOG_COLS = ["date", "id", "name", "market", "score", "cats", "reason"]
SDIR = common.STATE / "spotlight"
JUDG = ROOT / "knowledge" / "models" / "alpha" / "judgments"
UNIV = ROOT / "knowledge" / "models" / "universe" / "global.csv"

EARN_TITLE = re.compile(r"決算短信|決算発表|業績予想の修正|上方修正|下方修正|四半期報告|營收|營業收入|財務報告|잠정실적|영업\(잠정\)|실적 발표|"
                        r"(?:quarter(?:ly)?|fiscal|annual|half[- ]year|interim|preliminary|financial|operating)\W+(?:\w+\W+){0,3}results|"
                        r"results\W+(?:\w+\W+){0,4}(?:quarter|fiscal|year)|earnings|trading update", re.I)
DISC_SRC = {"src-sec-filings", "src-jp-disclosure", "src-tw-disclosure", "src-uk-ir", "src-ir-press", "src-cn-hk-disclosure", "src-sec-self",
            "src-prn", "src-company-sites", "src-jp-ir-qa", "src-tw-hk-ir-docs", "src-sec-earnings-all"}
ROUTINE = re.compile(r"Total Voting Rights|Form 8\.3|Block listing|Transaction in Own Shares|Holding\(s\) in Company|自己株式の取得状況|Annual Financial Report", re.I)
MEDIA_TAIL = re.compile(r"\s[-－]\s*(?:Yahoo|日本経済新聞|日経|みんかぶ|株探|ロイター|Reuters|Bloomberg|ブルームバーグ|時事|トレーダーズ|Nikkei|MarketWatch|Investing)|〔DZH|\(トレーダーズ・ウェブ\)|\(時事通信\)", re.I)
NEWS_SKIP = {"src-patent", "src-arxiv-csar", "src-gpu-rental", "src-legistar_austintexas", "src-job-boards", "src-kr-foreign-hiring"}
TICK_PR = re.compile(r"\((?:NASDAQ|NYSE|NYSE American|NYSE Arca|Nasdaq|AMEX|OTCQX|CBOE)\s*:\s*([A-Z][A-Z.\-]{0,5})\)")


def cfg():
    return common.load_yaml("config/spotlight.yaml") or {}


# ---------- id 잇기 ----------
_RES = {}


def resolver():
    """(시장, 코드) → (id, 이름). 글로벌 명부 + 기존 엔티티 code 접미사(CWR.GB → uk) — 같은 회사에 새 id를 만들지 않는다"""
    if _RES:
        return _RES
    c = cfg()
    suf = c.get("suffix_market") or {}
    if UNIV.exists():
        with UNIV.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                _RES[(r["market"], r["code"].upper())] = (r["id"], r.get("name") or r.get("name_local") or r["code"])
    try:
        import notify
        for eid, (name, code) in notify._tickers().items():
            code = str(code or "").upper()
            if not code or not eid:
                continue
            m = re.match(r"^(.+?)\.([A-Z]+)$", code)
            if m and m.group(2) in suf:
                _RES.setdefault((suf[m.group(2)], m.group(1)), (eid, name))
            elif re.fullmatch(r"[A-Z][A-Z.\-]{0,5}", code):
                _RES.setdefault(("us", code), (eid, name))
    except Exception:
        pass
    return _RES


def resolve(market, code, name=""):
    code = str(code or "").upper().strip()
    if market == "hk":
        code = code.lstrip("0").zfill(4) if code.isdigit() else code
    hit = resolver().get((market, code))
    if not hit and market == "hk" and code.isdigit():
        hit = resolver().get((market, code.zfill(5)))
    if hit:
        return hit[0], hit[1] or name
    return f"{market}-{re.sub(r'[^a-z0-9]', '', code.lower())}", name or code


def tv_split(sym, call_market=""):
    """'XETR:SAP' → ('de', 'SAP'). EURONEXT는 호출 시장(france·italy…)으로"""
    c = cfg()
    ex, _, code = str(sym).partition(":")
    if not code:
        return "", ex
    m = (c.get("tv_market") or {}).get(ex.upper(), "")
    if m == "eu":
        m = {"france": "fr", "italy": "it", "spain": "es", "netherlands": "nl", "germany": "de", "belgium": "be", "portugal": "pt"}.get(call_market, "fr")
    return m, code


# ---------- 신호 ----------
class Board:
    def __init__(self, caps):
        self.caps = caps
        self.rows = {}

    def add(self, eid, name, market, cat, pts, note, ref=None):
        r = self.rows.setdefault(eid, {"id": eid, "name": name, "market": market, "cats": {}, "notes": {}, "refs": {}})
        if name and not r["name"]:
            r["name"] = name
        r["cats"][cat] = min(self.caps.get(cat, 1.0), r["cats"].get(cat, 0.0) + pts)
        n = r["notes"].setdefault(cat, [])
        if note and note not in n and len(n) < 3:
            n.append(note)
        if ref and cat not in r["refs"]:
            r["refs"][cat] = ref

    def scored(self):
        out = []
        for r in self.rows.values():
            r["score"] = round(sum(r["cats"].values()), 2)
            out.append(r)
        return sorted(out, key=lambda r: -r["score"])


def _items(day):
    for f in glob.glob(str(ROOT / "radar" / "inbox" / day.strftime("%Y%m%d") / "*.json")):
        try:
            x = json.loads(Path(f).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        for it in (x if isinstance(x, list) else [x]):
            if isinstance(it, dict):
                yield it


def _ents(it):
    e = it.get("entities_matched") or []
    if isinstance(e, str):
        e = re.findall(r"'([^']+)'", e)
    out = [x if isinstance(x, str) else x.get("id") for x in e]
    for t in TICK_PR.findall(f"{it.get('title', '')} {it.get('snippet', '')}"):
        out.append(resolve("us", t)[0])
    return [x for x in dict.fromkeys(out) if x]


def _ts(s):
    try:
        d = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=common.KST)
    except ValueError:
        return None


def news_counts(day, cache):
    """그날 실체별 뉴스 언급 수(지난 날은 캐시)"""
    k = day.isoformat()
    if k in cache and day < common.now_kst().date() - timedelta(days=1):
        return cache[k]
    cnt = defaultdict(int)
    for it in _items(day):
        sid = str(it.get("source_id") or "")
        if sid in DISC_SRC or any(sid.startswith(s) for s in NEWS_SKIP):
            continue
        for e in _ents(it):
            cnt[e] += 1
    cache[k] = dict(cnt)
    return cache[k]


def from_inbox(b, c, now, names):
    since = now - timedelta(hours=c.get("window_hours", 72))
    days = {(now - timedelta(days=i)).date() for i in range(math.ceil(c.get("window_hours", 72) / 24) + 1)}
    for d in sorted(days):
        for it in _items(d):
            t = _ts(it.get("saved_at") or it.get("detected_at") or it.get("published_at"))
            if not t or t < since:
                continue
            sid, title = str(it.get("source_id") or ""), str(it.get("title") or "")
            ents = _ents(it)
            if not ents:
                continue
            if sid == "src-price-move":
                for e in ents:
                    b.add(e, names.get(e, ""), "", "volume", 1.0, "주가 급변(원인 추적)", it)
                continue
            relay = bool(MEDIA_TAIL.search(title) or (re.search(r"\s[-－]\s[^-－]{2,30}$", title) and "適時開示" not in title and sid not in ("src-sec-filings", "src-uk-ir")))
            if sid not in DISC_SRC or relay:
                continue   # 공시 원천의 뉴스 중계(… - 日本経済新聞)는 뉴스 언급으로만 센다
            if ROUTINE.search(title) or it.get("rns_category") in ("TVR", "HOL", "POS", "RDS"):
                continue
            earn = sid == "src-sec-earnings-all" or "2.02" in str(it.get("sec_items") or "") or bool(EARN_TITLE.search(title))
            for e in ents[:2]:   # 제목에 여러 회사가 나오면 앞 둘만(나열 기사)
                if earn:
                    b.add(e, names.get(e, ""), "", "earnings", 2.0, f"실적: {title[:60]}", it)
                else:
                    b.add(e, names.get(e, ""), "", "disclosure", 0.75, f"공시: {title[:60]}", it)


def from_news(b, c, now, names):
    cache_f = SDIR / "news_days.json"
    try:
        cache = json.loads(cache_f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    nc = c.get("news") or {}
    today = now.date()
    cur = defaultdict(int)
    for d in (today, today - timedelta(days=1)):
        for k, v in news_counts(d, cache).items():
            cur[k] += v
    base = defaultdict(float)
    nb = nc.get("base_days", 14)
    for i in range(2, nb + 2):
        for k, v in news_counts(today - timedelta(days=i), cache).items():
            base[k] += v / nb
    keep = {(today - timedelta(days=i)).isoformat() for i in range(nb + 3)}
    SDIR.mkdir(parents=True, exist_ok=True)
    cache_f.write_text(json.dumps({k: v for k, v in cache.items() if k in keep}, ensure_ascii=False), encoding="utf-8")
    for e, n in cur.items():
        per_day = n / 2
        if per_day < nc.get("min_mentions", 3):
            continue
        ratio = (per_day + 1) / (base.get(e, 0) + 1)
        pts = max(0.0, min(1.0, math.log2(ratio) / 3))
        if pts >= 0.2:
            b.add(e, names.get(e, ""), "", "news", pts, f"뉴스 언급 하루 {per_day:.0f}건(평소 {base.get(e, 0):.1f}건)")


def from_social(b, c, names):
    f = ROOT / "knowledge" / "models" / "social" / "latest.json"
    full = (c.get("social") or {}).get("z_full", 3.0)
    try:
        rows = json.loads(f.read_text(encoding="utf-8")).get("rows") or {}
    except (OSError, ValueError):
        rows = {}
    for eid, r in rows.items():
        z = float(r.get("Z") or 0)
        if z >= 1.5:
            b.add(eid, names.get(eid, ""), "", "social", min(1.0, z / full), f"커뮤니티 관심 급증 Z {z:.1f}")
    try:
        wsb = (json.loads((DISC / "retail_latest.json").read_text(encoding="utf-8")).get("wsb_sentiment") or {})
    except (OSError, ValueError):
        wsb = {}
    for i, (tk, s) in enumerate(list(wsb.items())[:30]):
        eid, nm = resolve("us", tk)
        if eid.startswith("us-") and ("us", tk.upper()) not in resolver():
            continue   # ETF·명부 밖 기호는 뺀다
        b.add(eid, nm, "us", "social", 0.4 if i < 10 else 0.2, f"WSB 언급 상위 {i + 1}위({s})")


def from_leads(b, c, now):
    lc = c.get("leads") or {}
    f = DISC / "leads.csv"
    if not f.exists():
        return
    cut = (now.date() - timedelta(days=lc.get("days", 7))).isoformat()
    kinds = set(lc.get("kinds") or [])
    with f.open(encoding="utf-8", newline="") as fh:
        for r in csv.DictReader(fh):
            if r.get("date", "") < cut or r.get("channel") not in kinds:
                continue
            mkt = (r.get("market") or "us").lower()
            m, code = tv_split(r["tv"]) if r.get("tv") else (mkt, r.get("ticker"))
            eid, nm = resolve(m or mkt, code, r.get("name"))
            b.add(eid, nm, m or mkt, "leads", 0.75, f"단서 {r['channel']}: {str(r.get('signal') or '')[:50]}")


# ---------- 모델이 넘긴 스윕 ----------
def _num(x):
    try:
        return float(str(x).replace(",", "").replace("%", "").replace("+", ""))
    except (TypeError, ValueError):
        return None


def _pick(r, *keys):
    for k in keys:
        if r.get(k) not in (None, ""):
            return r[k]
    return None


def _rows(d):
    if isinstance(d, list):
        return d
    for k in ("rows", "data", "items", "results"):
        v = d.get(k) if isinstance(d, dict) else None
        if isinstance(v, list):
            return v
        if isinstance(v, dict):
            return _rows(v)
    return []


def put(kind, path, market=""):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    SDIR.mkdir(parents=True, exist_ok=True)
    rows = _rows(d)
    slim = []
    for r in rows:   # 집계 필드만 남긴다(본문·작성자 없음)
        slim.append({k: r.get(k) for k in r if not isinstance(r.get(k), (dict, list))})
    out = SDIR / f"{common.now_kst():%Y%m%d}_{kind}_{market or 'all'}.json"
    out.write_text(json.dumps({"kind": kind, "market": market, "at": common.iso(common.now_kst()), "rows": slim}, ensure_ascii=False), encoding="utf-8")
    return len(slim), out


def from_puts(b, c, now):
    since = now - timedelta(hours=c.get("window_hours", 72))
    ic, vc = c.get("ib") or {}, c.get("volume") or {}
    for f in sorted(SDIR.glob("2*_*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        at = _ts(d.get("at"))
        if not at or at < since:
            continue
        kind, mk = d.get("kind"), d.get("market") or ""
        for r in d.get("rows") or []:
            sym = str(_pick(r, "symbol", "ticker", "Ticker", "code") or "")
            if not sym:
                continue
            if ":" in sym:
                m, code = tv_split(sym, mk)
            else:
                m, code = ({"eu": "", "jp": "jp", "tw": "tw", "us": "us", "hongkong": "hk", "uk": "uk"}.get(mk, mk or "us"), sym)
                if mk == "eu":
                    mm = re.match(r"^(.+?)\.([A-Z]+)$", sym.upper())
                    if mm:
                        m, code = (c.get("suffix_market") or {}).get(mm.group(2), "eu"), mm.group(1)
                    else:
                        m = "eu"
                if m == "jp":
                    code = code.split(".")[0]
                if m == "tw":
                    code = code.split(".")[0]
            name = str(_pick(r, "description", "company", "name", "Company", "company_name") or "")
            if name == sym or name == code:
                name = ""
            eid, nm = resolve(m, code, name)
            if kind == "ratings":
                act = str(r.get("action") or "").lower()
                to = str(r.get("rating_to") or "")
                pts = ic.get("initiate", 1.0) if act.startswith("init") else ic.get("up", 1.0) if act == "upgrade" else ic.get("down", 0.5) if act == "downgrade" else 0.3
                if eid in b.rows and "ib" in b.rows[eid]["cats"]:
                    pts = ic.get("each_more", 0.5)
                pt = f" 목표 {r['pt_to']}" if r.get("pt_to") else ""
                b.add(eid, nm, m, "ib", pts, f"IB {act} {r.get('analyst') or ''} → {to}{pt}".strip())
            elif kind == "earnings":
                b.add(eid, nm, m, "earnings", 2.0, f"실적 변화: {str(_pick(r, 'summary', 'headline', 'change', 'note') or '')[:50]}".rstrip(": "))
            elif kind in ("screener", "tv"):
                chg = _num(_pick(r, "change", "change_pct", "Change", "chg", "change_percent"))
                rv = _num(_pick(r, "relative_volume_10d_calc", "rel_volume", "relative_volume", "Rel Volume", "relvol", "vol_ratio_10d"))
                pts, why = vol_points(chg, rv, vc)
                if pts:
                    b.add(eid, nm, m, "volume", pts, why)


def vol_points(chg, rv, vc):
    chg = chg or 0.0
    if rv is not None and rv >= vc.get("rvol_min", 2.5) and abs(chg) >= vc.get("move_min", 5.0):
        return min(1.5, 0.75 + 0.25 * math.log2(rv / vc.get("rvol_min", 2.5) + 1) + abs(chg) / 40), f"거래량 {rv:.1f}배·{chg:+.1f}%"
    if abs(chg) >= vc.get("move_only", 10.0):
        return 0.75, f"일간 {chg:+.1f}%"
    return 0.0, ""


# ---------- 결정론 일별 시세 ----------
def _hist(name):
    f = SDIR / f"vol_{name}.json"
    try:
        return json.loads(f.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_hist(name, h):
    SDIR.mkdir(parents=True, exist_ok=True)
    (SDIR / f"vol_{name}.json").write_text(json.dumps(h, ensure_ascii=False), encoding="utf-8")


def roll(name, snap, vc, min_value, market):
    """snap = {code: (date, close, volume)} → 이력에 더하고 오늘 이상 거래 [(code, chg, rv)]"""
    h = _hist(name)
    hits = []
    for code, (d, px, vol) in snap.items():
        if not px or vol is None:
            continue
        arr = [x for x in h.get(code, []) if x[0] != d][-24:]
        if arr:
            prev_px = arr[-1][1]
            vols = sorted(x[2] for x in arr[-20:] if x[2])
            med = vols[len(vols) // 2] if vols else 0
            chg = (px / prev_px - 1) * 100 if prev_px else 0
            rv = vol / med if med else None
            if len(arr) >= 5 and px * vol >= min_value and rv:
                pts, _ = vol_points(chg, rv, vc)
                if pts:
                    hits.append((code, round(chg, 1), round(rv, 1)))
        h[code] = arr + [[d, px, vol]]
    _save_hist(name, h)
    return hits


def daily_quotes(b, c, st):
    """하루 한 번(시장별 새 거래일만) — 대만 전 종목, 한국 전 종목(활용 승인 뒤), 미국 Tiingo IEX 등락"""
    vc = c.get("volume") or {}
    done = st.setdefault("quotes", {})
    hits = st.setdefault("quote_hits", {})
    on = set(c.get("markets") or ["us", "tw", "kr"])
    # 대만
    try:
        if "tw" not in on:
            raise StopIteration
        sys.path.insert(0, str(ROOT / "radar" / "markets"))
        import prices_free as pf
        snap = {}
        for url, parse in ((pf.TWSE, pf.parse_twse), (pf.TPEX, pf.parse_tpex)):
            for k, v in parse(json.loads(common.http_get(url, timeout=60))).items():
                snap[k.split(".")[0]] = (v["date"], v["close"], v["volume"])
        d = max((v[0] for v in snap.values()), default="")
        if d and done.get("tw") != d:
            hits["tw"] = [list(x) for x in roll("tw", snap, vc, vc.get("min_value_tw", 5e7), "tw")]
            done["tw"] = d
    except StopIteration:
        pass
    except Exception as exc:
        print(f"[주목] 대만 시세 실패 {type(exc).__name__}"[:120])
    # 한국 — 공공데이터포털 금융위원회_주식시세정보(활용신청 승인 필요, 403이면 건너뜀)
    key = common.load_env().get("DATA_GO_KR_KEY")
    if "kr" in on and key and st.get("kr_off_until", "") < common.now_kst().date().isoformat():
        try:
            day = (common.now_kst() - timedelta(days=1)).strftime("%Y%m%d")
            if done.get("kr") != day:
                raw = json.loads(common.http_get("https://apis.data.go.kr/1160100/service/GetStockSecuritiesInfoService/getStockPriceInfo",
                                                 {"serviceKey": key, "numOfRows": "4000", "pageNo": "1", "resultType": "json", "basDt": day}, timeout=60))
                items = ((raw.get("response") or {}).get("body") or {}).get("items") or {}
                snap = {str(r["srtnCd"]): (day, _num(r.get("clpr")), _num(r.get("trqu"))) for r in (items.get("item") or [])}
                if snap:
                    hits["kr"] = [list(x) for x in roll("kr", snap, vc, vc.get("min_value_kr", 3e9), "kr")]
                    done["kr"] = day
        except Exception as exc:
            if "403" in str(exc):
                st["kr_off_until"] = (common.now_kst().date() + timedelta(days=7)).isoformat()   # 활용 승인 전 — 주 1회만 다시 본다
            print(f"[주목] 한국 시세 실패 {type(exc).__name__}"[:120])
    # 미국 — Tiingo IEX 전 종목 1회(거래량은 IEX 몫뿐이라 등락만)
    tk = common.load_env().get("TIINGO_API_KEY")
    if "us" in on and tk:
        try:
            day = common.now_kst().date().isoformat()
            if done.get("us") != day and common.now_kst().hour >= 7:
                us_codes = {code for (m, code) in resolver() if m == "us"}
                out = []
                for r in json.loads(common.http_get("https://api.tiingo.com/iex/", {"token": tk}, timeout=90)):
                    t = str(r.get("ticker") or "").upper().replace("-", ".")
                    last, prev = r.get("tngoLast") or r.get("last"), r.get("prevClose")
                    ts = _ts(r.get("timestamp"))
                    if re.search(r"(?:W|WS|U|R)$", t) and t[:-1] in us_codes or (t.endswith("WS") and t[:-2] in us_codes):
                        continue   # 워런트·유닛·권리
                    if t in us_codes and last and prev and last >= vc.get("min_price_us", 3.0) and ts and ts > common.now_kst() - timedelta(days=3):
                        chg = (last / prev - 1) * 100
                        if abs(chg) >= vc.get("move_only", 10.0):
                            out.append([t, round(chg, 1), None])
                hits["us"] = out
                done["us"] = day
        except Exception as exc:
            print(f"[주목] 미국 시세 실패 {type(exc).__name__}"[:120])
    for mk, rows in hits.items():
        for code, chg, rv in rows:
            pts, why = vol_points(chg, rv, vc)
            if pts:
                eid, nm = resolve(mk, code)
                b.add(eid, nm, mk, "volume", pts, why)


# ---------- 알파 상태 ----------
def last_judged():
    out = {}
    for f in sorted(JUDG.glob("*.csv")):
        d = f.stem
        with f.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if r.get("id"):
                    out[r["id"]] = f"{d[:4]}-{d[4:6]}-{d[6:8]}"
    return out


def entity_names():
    out = {v[0]: v[1] for v in resolver().values() if v[1]}
    try:
        import notify
        out.update({k: v[0] for k, v in notify._tickers().items() if v[0]})
    except Exception:
        pass
    return out


def detect(now=None, st=None, quotes=True):
    now = now or common.now_kst()
    c = cfg()
    st = st if st is not None else {}
    b = Board(c.get("caps") or {})
    names = entity_names()
    from_inbox(b, c, now, names)
    from_news(b, c, now, names)
    from_social(b, c, names)
    from_leads(b, c, now)
    from_puts(b, c, now)
    if quotes:
        daily_quotes(b, c, st)
    thr, minc = c.get("threshold", 2.0), c.get("min_categories", 1)
    rows = [r for r in b.scored() if r["score"] >= thr and (len(r["cats"]) >= minc or "earnings" in r["cats"])]   # 실적은 혼자서도, 나머지는 서로 다른 범주가 겹쳐야
    mkts = {"us", "jp", "tw", "kr", "hk", "uk", "de", "fr", "it", "es", "nl", "se", "ch", "eu", "cn"}
    for r in rows:
        tail = re.search(r"(us|jp|tw|kr|hk)-([a-z0-9]+)$", r["id"])
        if not r["name"] and tail:
            hit = resolver().get((tail.group(1), tail.group(2).upper()))
            r["name"] = hit[1] if hit else ""
        r["name"] = r["name"] or names.get(r["id"], "") or r["id"]
        if not r["market"]:
            r["market"] = id_market().get(r["id"]) or (tail.group(1) if tail else (r["id"].split("-")[0] if r["id"].split("-")[0] in mkts else ""))
    on = set(c.get("markets") or [])
    if on:   # 가동 시장만(2026-12-02 마스터 지시 "미국 종목으로만 일단 가동") — 시장을 모르는 id는 뺀다
        rows = [r for r in rows if r["market"] in on]
    return rows, b


def id_market():
    """id → 시장(명부·기존 엔티티 코드에서) — co-… id의 시장을 안다"""
    out = {}
    for (m, _code), (eid, _n) in resolver().items():
        out.setdefault(eid, m)
    return out


def reason(r):
    lab = {"earnings": "실적", "ib": "IB", "volume": "거래량·주가", "disclosure": "공시", "news": "뉴스", "social": "관심", "leads": "단서"}
    parts = [f"{lab.get(k, k)}({'; '.join(r['notes'].get(k) or [])})" for k in sorted(r["cats"], key=lambda k: -r["cats"][k])]
    return f"주목 {r['score']:.1f}: " + " · ".join(parts)


def enqueue_rows(rows, c, st, today):
    sys.path.insert(0, str(ROOT / "scripts" / "valuation" / "v2"))
    import alpha_watch
    lj = last_judged()
    fresh = c.get("fresh_alpha_days", 21)
    cap = c.get("daily_cap", 80)
    day = st.setdefault("enq", {})
    if day.get("date") != today.isoformat():
        day.clear()
        day.update({"date": today.isoformat(), "ids": []})
    added, logs = [], []
    queued = {x["id"] for x in alpha_watch.load_queue() if x["kind"] == "알파 산정"}
    for r in rows:
        if len(day["ids"]) >= cap:
            break
        eid = r["id"]
        last = lj.get(eid)
        if last and (today - date.fromisoformat(last)).days < fresh and not ("earnings" in r["cats"] and last < today.isoformat()):
            continue
        if eid in day["ids"] or eid in queued:
            continue
        why = reason(r)
        refs = {k: v for k, v in (r.get("refs") or {}).items()}
        new = alpha_watch.enqueue(eid, r["name"], why[:380], "알파 산정", refs={why[:120]: refs.get("earnings") or refs.get("disclosure")} if refs else None)
        set_spot(alpha_watch, eid, r["score"], r["market"])
        if new:
            day["ids"].append(eid)
            added.append(r)
            logs.append({"date": today.isoformat(), "id": eid, "name": r["name"], "market": r["market"], "score": r["score"],
                         "cats": "|".join(sorted(r["cats"])), "reason": why[:300]})
    if logs:
        new_f = not LOG.exists()
        with LOG.open("a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=LOG_COLS, lineterminator="\n")
            if new_f:
                w.writeheader()
            w.writerows(logs)
    return added


def set_spot(alpha_watch, eid, score, market):
    q = alpha_watch.load_queue()
    for x in q:
        if x["id"] == eid and x["kind"] == "알파 산정":
            x["spot"] = max(float(x.get("spot") or 0), score)
            if market:
                x["market"] = market
    alpha_watch.QUEUE.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")


def specs():
    c = cfg()
    calls = [{"tool": "mcp__easyconomics__analyst_rating_changes", "args": {"days": 2}, "put": "ratings"},
             {"tool": "mcp__easyconomics__earnings_change_radar", "args": {"days": 2, "changed_only": True, "limit": 100}, "put": "earnings"}]
    for m in (c.get("screener_markets") or {}).get("easyconomics") or []:
        for sig in ("ta_unusualvolume", "ta_topgainers", "ta_toplosers"):
            calls.append({"tool": "mcp__easyconomics__screener_scan", "args": {"market": m, "filters": "ind_stocksonly", "signal": sig, "limit": 100}, "put": "screener", "market": m})
    for m in (c.get("screener_markets") or {}).get("tradingview") or []:
        calls.append({"tool": "mcp__101aca71-f224-48d5-a4b3-c2f866dda943__mcp-tv-run-screener",
                      "args": {"market": m, "symbol_types": ["stock"], "filters": {"relative_volume_10d_calc": [2.5, None], "average_volume_30d_calc": [100000, None]},
                               "columns": ["name", "description", "close", "change", "relative_volume_10d_calc", "average_volume_30d_calc"],
                               "sort_by": "relative_volume_10d_calc", "limit": 150}, "put": "tv", "market": m})
    return calls


def run(send=False, now=None):
    """run_hourly용 — 감지 + 알파 산정 대기열. 텔레그램은 보내지 않는다(알파 5.0 이상 진입은 chiip-valuation-queue가 알린다)"""
    now = now or common.now_kst()
    c = cfg()
    st = common.load_state("spotlight")
    rows, b = detect(now, st)
    added = enqueue_rows(rows, c, st, now.date())
    common.save_state("spotlight", st)
    LATEST.parent.mkdir(parents=True, exist_ok=True)
    LATEST.write_text(json.dumps({"as_of": common.iso(now), "n_signals": len(b.rows), "n_spot": len(rows),
                                  "rows": [{k: r[k] for k in ("id", "name", "market", "score", "cats", "notes")} for r in rows[:200]]},
                                 ensure_ascii=False, indent=1), encoding="utf-8")
    mk = defaultdict(int)
    for r in rows:
        mk[r["market"] or "?"] += 1
    return f"주목 {len(rows)}종목(신호 {len(b.rows)}) · 알파 산정 대기열 +{len(added)} · 시장 {dict(mk)}"


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] == ["--put"]:
        n, out = put(argv[1], argv[2], argv[3] if len(argv) > 3 else "")
        print(f"[주목] {argv[1]} {n}행 → {out.name}")
        return 0
    if argv[:1] in (["--sweep-due"], ["--sweep-done"]):
        st = common.load_state("spotlight")
        today = common.now_kst().date().isoformat()
        if argv[0] == "--sweep-done":
            st["sweep"] = today
            common.save_state("spotlight", st)
            print("기록")
            return 0
        due = st.get("sweep") != today and common.now_kst().hour >= 7   # 미국 장 마감(06:00 KST) 뒤 하루 한 번
        down = sorted(k for k, v in (json.loads((common.STATE / "channel_down.json").read_text(encoding="utf-8")) if (common.STATE / "channel_down.json").exists() else {}).items()
                      if v > common.iso(common.now_kst()))
        print(json.dumps({"due": due, "connectors_down": down}, ensure_ascii=False))
        return 0
    if argv[:1] == ["--specs"]:
        print(json.dumps(specs(), ensure_ascii=False, indent=1))
        return 0
    if argv[:1] == ["--dry"]:
        st = common.load_state("spotlight")
        rows, b = detect(st=dict(st), quotes="--quotes" in argv)
        print(f"신호 {len(b.rows)}종목 · 주목 {len(rows)}")
        for r in rows[:40]:
            print(f"{r['score']:.1f} {r['id']:<22} {str(r['name'])[:24]:<24} {reason(r)[:150]}")
        return 0
    print(run())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
