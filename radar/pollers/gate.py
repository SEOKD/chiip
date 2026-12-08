"""수집 관문 (BUILD_PROMPT §21.13) — common.save_new_items가 저장 직전에 부른다.

0) 신선도: 공개 시각이 오래된 항목은 버린다(config/alert_rules.yaml freshness — 마스터 지시 "무조건 시의성").
1) 관심도 집계: 관문에 걸러지기 전 모든 항목의 종목 언급을 날짜별로 센다(포커스 점수의 attention 재료).
   걸러진 종목도 세야 다시 포커스에 들어올 수 있다.
2) 뉴스 제한: doc_type '기사'는 마스터가 정한 9개 매체(alert_rules telegram_filter.allowed_publishers)만 저장.
3) 포커스 관문: 종목이 잡힌 항목은 포커스 종목(점수 ≥ 기준)이 하나라도 있어야 저장.
   종목이 안 잡힌 항목은 정책·학회·협회·X·리서치·지정 매체 기사만 저장(업계 전반 자료). 보도자료·공시는 종목이 있어야 한다.
"""
import json
import re
from datetime import datetime, timedelta

from . import common

FOCUS_FILE = common.ROOT / "knowledge" / "models" / "focus" / "latest.json"
SECTOR_TYPES = {"규제·정책", "학회·협회", "SNS", "리서치", "기사"}
_CACHE = {}


def _cfg():
    return common.load_yaml("config/focus.yaml") or {}


def focus_state():
    """(포커스 id 집합 또는 None=관문 열림, 사유)"""
    cfg = _cfg()
    if cfg.get("retired"):   # 포커스 점수 기능 정리(2026-10-29) — 점수 대신 감시 목록 전체를 추적한다
        return None, "포커스 점수 폐지 — 감시 목록 전체"
    if not FOCUS_FILE.exists():
        return (None, "점수 파일 없음") if cfg.get("fail_open", True) else (set(cfg.get("always_include") or []), "")
    data = json.loads(FOCUS_FILE.read_text(encoding="utf-8"))
    try:
        age = common.now_kst().date() - datetime.fromisoformat(data["as_of"]).date()
    except (KeyError, ValueError):
        age = timedelta(days=999)
    if age > timedelta(days=int(cfg.get("stale_days", 3))) and cfg.get("fail_open", True):
        return None, f"점수 {age.days}일 지남"
    return set(data.get("focus", [])) | set(cfg.get("always_include") or []) | extra_focus(), ""


def extra_focus():
    """알파 잠재력 기준 이상 + 마스터 노션 Stocks + 레이더 테마(config/earnings_watch.yaml radar_themes) — 포커스 점수와 무관하게 추적"""
    if "extra_focus" not in _CACHE:
        ew = common.load_yaml("config/earnings_watch.yaml") or {}
        s = set(ew.get("master_stocks") or [])
        for ids in (ew.get("radar_themes") or {}).values():   # 레이더 테마(데이터센터 전력 등, 마스터 지시)
            s |= set(ids or [])
        s |= portfolio_ids()   # 마스터 포트폴리오(config/portfolio.yaml, 2026-10-29)
        s |= {c["id"] for c in common.defense_companies()}   # 방위 섹터 지도(config/defense.yaml, 2026-10-29 마스터 지시)
        s |= {c["id"] for c in common.consumer_companies()}   # 소비재·게임·콘텐츠IP 지도(config/consumer.yaml, 2026-10-30 마스터 지시)
        try:   # 산업 리포트로 다룬 섹터의 종목 — 실적을 계속 팔로우(2026-12-06 마스터 지시, radar/industry_follow.py)
            import industry_follow
            s |= industry_follow.follow_ids()
        except ImportError:
            from radar import industry_follow
            s |= industry_follow.follow_ids()
        try:   # 핵심 팔로우 — 발굴 종목·섹터 대표·대형·알파 산정 종목 전부(2026-12-07 마스터 지시, radar/core_follow.py)
            import core_follow
        except ImportError:
            from radar import core_follow
        s |= core_follow.follow_ids()
        s |= common.watch_theme_ids()   # 원자력·위성 밸류체인(config/discovery.yaml watch 테마, 2026-10-31 마스터 지시)
        p = common.ROOT / "knowledge" / "models" / "alpha" / "latest.json"
        if p.exists():
            try:
                s |= set(json.loads(p.read_text(encoding="utf-8")).get("pass", []))
            except ValueError:
                pass
        _CACHE["extra_focus"] = s
    return _CACHE["extra_focus"]


def portfolio_ids():
    """마스터 포트폴리오 보유 종목 id — 레이더·어닝 캘린더가 점수와 무관하게 항상 포함"""
    hs = (common.load_yaml("config/portfolio.yaml") or {}).get("holdings") or []
    return {h["id"] for h in hs if h.get("status", "보유") in ("보유", "관심") and h.get("id")}   # 관심(와치리스트)도 추적


def watch_ids():
    """어닝 감시 전체(valuation universe + earnings_watch extra) — 이 종목들의 공시·실적은 포커스와 무관하게 저장"""
    if "watch" not in _CACHE:
        ids = {u["id"] for u in (common.load_yaml("config/valuation.yaml") or {}).get("universe", [])}
        ids |= {u["id"] for u in (common.load_yaml("config/earnings_watch.yaml") or {}).get("extra") or []}
        ids |= set((common.load_yaml("config/entity_overrides.yaml") or {}).get("always_watch") or [])   # 실체 보정 파일의 상시 감시(2026-11-10 jp-sbg)
        ids |= expanded_ids() - ids
        try:   # 산업 리포트 종목 실적 팔로우(2026-12-06 마스터 지시) — 공시·실적을 포커스와 무관하게 저장
            import industry_follow
        except ImportError:
            from radar import industry_follow
        ids |= industry_follow.follow_ids()
        try:
            import core_follow
        except ImportError:
            from radar import core_follow
        ids |= core_follow.follow_ids()
        _CACHE["watch"] = ids
    return _CACHE["watch"]


def expanded_ids():
    """감시 확장(마스터 지시 2026-11-28 "감시 목록의 범위를 100% 이상 넓혀라", HPE 실적 누락 뒤) —
    발굴 후보·커버리지·텐배거 시드(common.discovery_entities)와 TradingView 와치리스트 대응표 종목을 감시에 더한다.
    config/earnings_watch.yaml watch_expand로 원천을 고른다(비우면 확장 끔)"""
    if "expanded" not in _CACHE:
        src = set((common.load_yaml("config/earnings_watch.yaml") or {}).get("watch_expand") or [])
        ids = set()
        if "discovery" in src:
            ids |= {c for c, _, _ in common.discovery_entities()}
        if "global" in src:   # 글로벌 전 종목 명부(scripts/discovery/universe.py) — 마스터 지시 2026-12-01 "감시 목록에 제한을 두지 말라".
            import csv          # TradingView 와치리스트를 감시·발굴에 넣는 원천('tradingview')은 같은 지시로 뺐다(Chiip → 와치리스트 단방향)
            g = common.ROOT / "knowledge" / "models" / "universe" / "global.csv"
            if g.exists():
                with g.open(encoding="utf-8", newline="") as fh:
                    ids |= {r["id"] for r in csv.DictReader(fh) if r.get("id")}
        _CACHE["expanded"] = ids
    return _CACHE["expanded"]


def news_allowed(item):
    if item.get("doc_type") != "기사":
        return True
    if item.get("source_id") == "src-jp-disclosure":   # 일본 매체는 수집기가 config/jp_watch.yaml publishers로 이미 거름(2026-10-29)
        return True
    if "allowed" not in _CACHE:
        rule = (common.load_yaml("config/alert_rules.yaml") or {}).get("telegram_filter") or {}
        _CACHE["allowed"] = {p.lower() for p in rule.get("allowed_publishers", [])}
    pub = item.get("publisher") or (item.get("title", "").rsplit(" - ", 1)[1] if " - " in item.get("title", "") else "")
    return pub.strip().lower() in _CACHE["allowed"]


# 여러 소식을 묶은 브리프·주간 정리 기사(마스터 지시 2026-12-09 "이렇게 여러 소식을 묶은 브리프 같은 기사는 가져오지 마라" —
# 로이터 '기술 주간 뉴스: SpaceX와 Tesla 합병 무산, 엔비디아 기한 놓쳐'). 기사(doc_type 기사)에만 — 공시·IR·정책은 그대로.
ROUNDUP = re.compile(
    r"주간\s*뉴스|주간\s*정리|주간\s*브리핑|뉴스\s*브리핑|모닝\s*브리핑|이번\s*주\s*(?:뉴스|이슈)|주요\s*뉴스|오늘의\s*(?:뉴스|헤드라인)|뉴스\s*(?:요약|모음|종합)|"
    r"\bweek(?:ly)?\s+(?:in\s+review|news|roundup|recap|wrap)|\bthis\s+week\s+in\b|\b(?:news|morning|daily|evening|market|tech|weekly)\s+(?:roundup|round-up|digest|briefing|wrap|recap)|"
    r"\bmorning\s+bid\b|\bthings\s+to\s+know\b|\bwhat\s+to\s+know\b|\btop\s+stories\b|\b(?:top|today'?s|morning|tech|key)\s+headlines\b|^headlines\b|\bstocks?\s+to\s+watch\b|\bbiggest\s+(?:stories|movers)\b|"
    r"\bnewsletter\b|\bin\s+brief\b|\bthe\s+download\b|,\s*and\s+more\b|週間ニュース|今週の|ニュースまとめ|週報|新聞摘要|本週", re.I)


def is_roundup(item):
    return item.get("doc_type") == "기사" and bool(ROUNDUP.search(item.get("title") or ""))


# 시세·종목 정보 페이지(Business Insider '주가 및 데이터', Yahoo 'Stock Price, News, Quote' 등) — 새 정보가 아니다(마스터 지시 2026-12-09)
QUOTE_PAGE = re.compile(
    r"주가\s*(?:및|와|&)\s*(?:데이터|정보|차트|시세|뉴스)|주가\s*(?:정보|시세|차트)\s*$|실시간\s*(?:주가|시세)|"
    r"\bstock\s+(?:price|quote|chart)s?\s*(?:,|&|and|\||-|$)|\bshare\s+price\s*(?:&|and|\||-|$)|\bstock\s+(?:price\s+)?(?:today|history|forecast)\b|"
    r"\bquote\s*(?:&|and)\s*(?:history|news)|\bprice\s*(?:&|and)\s*(?:data|news)\b|株価・|株価チャート|股價走勢|股價資訊", re.I)


def is_quote_page(item):
    return bool(QUOTE_PAGE.search(item.get("title") or ""))


def keep(item, focus):
    if item.get("sec_always"):   # SEC 상시 감시(config/sec_always.yaml) — 포커스와 무관(2026-11-10 앤트로픽 S-1/A)
        return True
    if item.get("source_id") in ("src-short-sites", "src-uk-ir", "src-nrc-aps", "src-jp-ir-qa", "src-jp-ir-docs", "src-kr-ir-docs", "src-kr-ir-qa", "src-tw-disclosure",
                                 "src-tw-hk-ir-docs", "src-tw-hk-ir-qa", "src-fiscal-ir-docs",
                                 "src-tw-revenue-surge", "src-cn-hk-disclosure", "src-yt-ir", "src-gpu-rental", "src-trendforce-pr", "src-price-move", "src-keyperson-gn", "src-semianalysis-jobs", "src-alphavantage", "src-job-boards", "src-partner-trace", "src-gamma-blog", "src-kr-foreign-hiring", "src-deal-watch", "src-tickertrends", "src-consumer-market", "src-ppi-release", "src-cpi-release", "src-kr-exports", "src-consumer-macro"):   # 대만 월매출 급증·중국·홍콩 공시는 수집기가 이미 좁혔다(엔티티 없는 지도 밖 후보, 2026-11-09)   # 대만·홍콩 IR·Fiscal IR 문서(2026-11-08 AT&S 점검)   # 숏 운용사 원문·일본 IR 질의응답은 포커스와 무관하게 저장(2026-10-29)
        return True
    if not news_allowed(item) or is_roundup(item) or is_quote_page(item):
        return False
    ents = item.get("entities_matched") or []
    if item.get("doc_type") in ("규제·정책", "학회·협회"):
        return True
    if focus is None:
        return True
    if ents and item.get("doc_type") in ("공시", "실적") and any(e in watch_ids() for e in ents):
        return True   # 감시 종목의 공시·실적은 핵심 루프(알파 감지)의 원천이라 항상 저장
    if ents:
        return any(e in focus for e in ents)
    return item.get("doc_type") in SECTOR_TYPES


def count_mentions(items):
    """종목별 일 언급 수(같은 항목은 하루 한 번). radar/state/mentions.json"""
    st = common.load_state("mentions", {"days": {}, "seen": {}})
    day = common.now_kst().strftime("%Y%m%d")
    counts = st["days"].setdefault(day, {})
    seen = set(st["seen"].get(day, []))
    for it in items:
        if it["item_id"] in seen:
            continue
        seen.add(it["item_id"])
        for e in it.get("entities_matched") or []:
            counts[e] = counts.get(e, 0) + 1
    st["seen"][day] = sorted(seen)
    keep_days = sorted(st["days"])[-14:]
    st["days"] = {d: st["days"][d] for d in keep_days}
    st["seen"] = {d: v for d, v in st["seen"].items() if d in keep_days[-2:]}
    common.save_state("mentions", st)


def mentions(days=7, end=None):
    st = common.load_state("mentions", {"days": {}})
    end = end or common.now_kst().date()
    want = {(end - timedelta(days=i)).strftime("%Y%m%d") for i in range(days)}
    out = {}
    for d, c in st.get("days", {}).items():
        if d in want:
            for e, n in c.items():
                out[e] = out.get(e, 0) + n
    return out


def _published(item):
    s = str(item.get("published_at") or "").strip()
    if not s:
        return None
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        try:
            from email.utils import parsedate_to_datetime
            dt = parsedate_to_datetime(s)
        except (TypeError, ValueError):
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=common.KST)


def is_fresh(item, stage="collect"):
    """공개 시각 기준 신선도(config/alert_rules.yaml freshness). stage: collect | alert"""
    if "fresh" not in _CACHE:
        _CACHE["fresh"] = (common.load_yaml("config/alert_rules.yaml") or {}).get("freshness") or {}
    rule = _CACHE["fresh"]
    limits = rule.get(stage) or {}
    if not limits:
        return True
    dt = _published(item)
    dtype = item.get("doc_type")
    if dt is None:
        return dtype not in rule.get("drop_undated", [])
    hours = limits.get(dtype, limits.get("default", 48))
    if common.now_kst() - dt > timedelta(hours=hours):
        return False
    # 본문 일자 대조(2026-12-06 마스터 지시 "시의성을 준수하도록 하라" — Nebius×Bloom 5-20 보도자료가 사이트맵 수정 시각 12-06으로 새 글처럼 나갔다):
    # published_at이 수정 시각·탐지 시각 대체값이면 실제 발행일이 아니다. URL·제목·요약의 명시 일자, 없으면 원문 페이지의 발행 메타를 본다
    cd = content_date(item, fetch=_unverified(item, dt))
    return cd is None or common.now_kst() - cd <= timedelta(hours=max(hours, 72))


MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def _unverified(item, dt):
    """published_at이 실제 발행일이 아닐 수 있는가 — 사이트맵 lastmod이거나 탐지 시각과 2분 안(수집기가 날짜를 못 찾아 '지금'을 넣은 경우)"""
    if "lastmod" in str(item.get("snippet") or ""):
        return True
    try:
        det = datetime.fromisoformat(str(item.get("detected_at")))
        return abs((det - dt).total_seconds()) < 120
    except (TypeError, ValueError):
        return False


def _dates_in(text):
    out = []
    for y, m, d in re.findall(r"(20\d\d)[/._-](\d{1,2})[/._-](\d{1,2})(?!\d)", text):
        out.append((int(y), int(m), int(d)))
    for mon, d, y in re.findall(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(20\d\d)", text, re.I):
        out.append((int(y), MONTHS.index(mon.lower()[:3]) + 1, int(d)))
    for y, m, d in re.findall(r"(20\d\d)\s*년\s*(\d{1,2})\s*월\s*(\d{1,2})\s*일", text):
        out.append((int(y), int(m), int(d)))
    res = []
    for y, m, d in out:
        try:
            res.append(datetime(y, m, d, 23, 59, tzinfo=common.KST))
        except ValueError:
            pass
    return res


META = re.compile(r'(?:article:published_time|datePublished|"pubdate"|name="date"|property="og:published_time")[^>]{0,80}?(?:content=|:)\s*"?(20\d\d-\d\d-\d\d)', re.I)


def content_date(item, fetch=False):
    """본문이 말하는 발행일(가장 늦은 명시 일자) — URL·제목·요약, fetch면 원문 페이지 발행 메타(robots 허용 시). 못 찾으면 None"""
    ds = _dates_in(" ".join(str(item.get(k) or "") for k in ("url", "title")))
    if not ds and fetch and item.get("url", "").startswith("http"):
        try:
            import urllib.robotparser
            from urllib.parse import urlsplit
            u = urlsplit(item["url"])
            rp = urllib.robotparser.RobotFileParser(f"{u.scheme}://{u.netloc}/robots.txt")
            rp.read()
            if rp.can_fetch("*", item["url"]):
                html = common.http_get(item["url"], timeout=15).decode("utf-8", "replace")[:400000]
                ds = [datetime.fromisoformat(x).replace(hour=23, minute=59, tzinfo=common.KST) for x in META.findall(html)]
                if not ds:
                    ds = _dates_in(re.sub(r"<[^>]+>", " ", html)[:20000])[:1]   # 본문 앞쪽 첫 일자(머리 날짜줄)
        except Exception:
            return None
    return max(ds) if ds else None


def apply(items):
    if not items:
        return items
    count_mentions(items)
    focus, _ = focus_state()
    return [it for it in items if is_fresh(it, "collect") and keep(it, focus)]
