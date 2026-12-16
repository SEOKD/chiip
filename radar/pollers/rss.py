"""RSS/Atom 폴러 — 기업 뉴스룸(B), Google News 쿼리(F), 뉴스레터(L8) 공통

source_registry.yaml 에서 method: rss 이고 feed_url(또는 feed_queries)이 있는 원천을 읽는다.
"""
import hashlib
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime

from . import common

ATOM = "{http://www.w3.org/2005/Atom}"
GNEWS = "https://news.google.com/rss/search?q={q}&hl={hl}&gl={gl}&ceid={gl}:{hl}"


def parse_feed(raw):
    root = ET.fromstring(raw)
    out = []
    for it in root.iter("item"):
        out.append({"title": it.findtext("title") or "", "link": it.findtext("link") or "",
                    "date": it.findtext("pubDate") or "", "desc": it.findtext("description") or "",
                    "publisher": it.findtext("source") or "",
                    "publisher_url": (it.find("source").get("url") if it.find("source") is not None else "") or ""})   # 구글 뉴스 <source url> — 원문 찾기(fulltext 발행사 경로, 2026-11-14)
    for it in root.iter(f"{ATOM}entry"):
        link = it.find(f"{ATOM}link")
        out.append({"title": it.findtext(f"{ATOM}title") or "", "link": link.get("href") if link is not None else "",
                    "date": it.findtext(f"{ATOM}updated") or it.findtext(f"{ATOM}published") or "",
                    "desc": it.findtext(f"{ATOM}summary") or ""})
    return out


def to_iso(s):
    if not s:
        return ""
    try:
        return common.iso(parsedate_to_datetime(s))
    except (TypeError, ValueError):
        return s  # Atom은 이미 ISO


def _older_than(iso_s, days):
    """날짜를 못 읽으면(정적 페이지 등) 오래된 것으로 본다"""
    try:
        dt = datetime.fromisoformat(iso_s.replace("Z", "+00:00"))
    except (AttributeError, ValueError):
        return True
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=common.KST)
    return common.now_kst() - dt > timedelta(days=days)


# 마스터 지정 매체(7곳 → 9곳, 2026-10-28 CNBC·Seeking Alpha 추가). 두 곳은 robots.txt가 AI 수집기를 막아 Google News 색인으로만 본다
NEWS7_SITES = ("(site:reuters.com OR site:bloomberg.com OR site:wsj.com OR site:theinformation.com OR site:businessinsider.com"
               " OR site:cnbc.com OR site:seekingalpha.com)")
# 포화 분할용 매체 묶음 — 한 종목만으로도 100건 상한에 닿으면(엔비디아 등) 주요 4곳과 나머지로 나눠 다시 묻는다
NEWS7_SITE_GROUPS = ("(site:reuters.com OR site:bloomberg.com OR site:wsj.com OR site:theinformation.com)",
                     "(site:businessinsider.com OR site:cnbc.com OR site:seekingalpha.com)")
GNEWS_CAP = 95   # Google News RSS는 한 쿼리 최대 100건 — 이 이상이면 최신 기사가 잘렸을 수 있다(2026-10-29 측정: 14개 쿼리 중 7개 포화)


FOCUS7_WINDOW = "6h"        # 15분마다 도는 회차는 최근 6시간만 묻는다(포화 줄이기) — when:은 시간 단위도 먹는다(2026-10-29 시험)
FOCUS7_SWEEP_H = 12          # 12시간마다 한 번은 when:1d로 빠진 것 쓸어 담기(2026-12-11: 3시간이면 한 바퀴(85묶음 ≈ 3시간)가 끝나자마자 다시 1d로 돌아가
                             #  평소 6h 창을 한 번도 못 썼다 — 감지 지연 중앙값 167분, 3시간 넘은 기사 47%. BBC NHS–Palantir 누락 점검, 마스터 지시)
FOCUS7_WORKERS = 1           # 동시 질의 수. 2026-12-11 4개 동시 시험에서 Google News가 429(요청 과다)로 막았다 — 1(순차) 유지. 늘리려면 다시 시험한다
FOCUS7_BUDGET_S = 480        # 한 회차에 @focus7 쿼리에 쓰는 시간 상한(초) — run_poll 원천별 한도 12분 안에서 끝내고, 못 한 묶음은 다음 회차가 이어 받는다
                             # (2026-11-13 점검: 감시 종목이 늘어 묶음 36개·요청 76회 → 11-09 이후 182회 연속 12분 초과로 회차 전체가 버려졌다)


def _focus7_url(names, sites=NEWS7_SITES, window="1d"):
    q = f"{sites} (" + " OR ".join(f'"{n}"' for n in names) + f") when:{window}"
    return GNEWS.format(q=urllib.parse.quote(q), hl="en-US", gl="US")


def focus7_entries(names, sites=NEWS7_SITES, stats=None, window="1d"):
    """포화(100건 상한)면 종목을 반으로 나눠 다시 묻고, 한 종목이면 매체 묶음으로 나눈다 — 상한에 밀려 최신 기사가 빠지던 문제
    (MRVL–Lumentum 보도 지연·누락 점검, 2026-10-29). stats는 {"requests": n, "saturated": n}"""
    import time
    entries = parse_feed(common.http_get(_focus7_url(names, sites, window)))
    if stats is not None:
        stats["requests"] = stats.get("requests", 0) + 1
    if len(entries) < GNEWS_CAP:
        return entries
    if stats is not None:
        stats["saturated"] = stats.get("saturated", 0) + 1
    time.sleep(0.3)
    if len(names) > 1:
        mid = len(names) // 2
        parts = [focus7_entries(names[:mid], sites, stats, window), focus7_entries(names[mid:], sites, stats, window)]
    elif sites == NEWS7_SITES:
        parts = [focus7_entries(names, g, stats, window) for g in NEWS7_SITE_GROUPS]
    else:
        return entries   # 한 종목·한 매체 묶음도 포화 — 더 나누지 않는다(상태에 포화로 남음)
    seen, out = set(), []
    for e in entries + [x for part in parts for x in part]:
        if e["link"] and e["link"] not in seen:
            seen.add(e["link"])
            out.append(e)
    return out


NEWS_GENERIC = {"Cohort", "Shark"}   # 기사 질의에 쓰면 일반어로 오탐하는 이름(영국 방산 Cohort plc 등)


def non_ai_follow():
    """9개 매체 뉴스 질의에 더할 발굴 감시 종목 — watch 테마(엔터·원자력·산업 부품 등)·방위 지도 상장사·소비재 지도.
    2026-12-17 점검: 이 종목들은 SEC 공시·이름 인식은 받았지만 매체 질의 명단(valuation universe + earnings_watch extra)에 없어
    미국 엔터 22·방위 71·소비재 30곳의 기사를 직접 묻지 않았다. 영문 매체 질의라 영문 이름(aliases 첫째)이 있는 종목만"""
    out = []
    for u in common.edge_watch_entries():
        out.append({"id": u["id"], "name": u["name"], "aliases": u.get("aliases") or [u["name"]]})
    for u in common.defense_companies():
        if u.get("listed") is False:
            continue
        out.append({"id": u["id"], "name": u["name"], "aliases": u.get("aliases") or [u["name"]]})
    for u in common.consumer_companies():
        en = [a for a in (u.get("aliases") or [u.get("name")]) if a and a.isascii()]
        if en:
            out.append({"id": u["id"], "name": en[0], "aliases": en})
    res = []
    for u in out:   # 기사에 실제로 쓰이는 짧은 이름 — 'Roku, Inc.'·'Comcast Corporation' 같은 정식명 그대로 묶으면 정확 일치가 안 걸린다
        cand = [re.sub(r",?\s+(Inc\.?|Incorporated|Corporation|Corp\.?|PLC|plc|Ltd\.?|N\.V\.|S\.A\.|AG|SE)$", "", a.strip()) for a in u["aliases"] if a]
        cand = [a for a in cand if a.isascii() and len(a) >= 4 and a not in common.GENERIC_NAMES and a not in NEWS_GENERIC]
        long_ = [a for a in cand if len(a) >= 6]   # 6자 이상을 먼저 — 'Shark' 같은 일반어 별칭을 피한다
        if cand:
            res.append(dict(u, aliases=[min(long_ or cand, key=len)]))
    return res


def focus7_urls(src, chunk=8):
    from . import gate
    focus, _ = gate.focus_state()
    uni = list((common.load_yaml("config/valuation.yaml") or {}).get("universe", []))
    uni += (common.load_yaml("config/earnings_watch.yaml") or {}).get("extra") or []   # 알파·마스터 Stocks·레이더 테마 종목도
    extra = non_ai_follow()   # Non-AI 밸류체인 팔로업(2026-12-17 마스터 지시 "Non-AI 밸류체인도 잘 팔로업하라") — 포커스 관문과 무관
    uni += extra
    xid = {u["id"] for u in extra}
    names, seen = [], set()
    for u in uni:
        if u["id"] in seen:
            continue
        seen.add(u["id"])
        if focus is not None and u["id"] not in focus and u["id"] not in xid:
            continue
        if u.get("region") == "KR":  # 영문 매체 검색엔 영문명이 필요 — 한국 종목은 universe의 en 또는 lexicon 영문명
            lex = common.load_yaml(f"config/lexicon/{u['id']}.yaml") or {}
            en = u.get("en") or ((lex.get("names") or {}).get("en") or [None])[0]
            if not en:
                continue
            names.append(en)
        else:
            names.append((u.get("aliases") or [u["name"]])[0].strip())
    for i in range(0, len(names), chunk):
        yield "@focus7", names[i:i + chunk]   # poll_source가 focus7_entries로 포화 분할하며 받는다


def feed_urls(src):
    if src.get("feed_url"):
        yield src["feed_url"], None
    for u in src.get("feed_urls", []) or []:
        yield u, None
    for q in src.get("feed_queries", []) or []:
        if q == "@focus7":  # 포커스 종목 × 마스터 지정 7개 매체(도메인 제한), 8종목씩 묶어 한 쿼리
            yield from focus7_urls(src)
            continue
        if q == "@watchlist":
            for row in common.load_watchlist():
                if row["tier"] in src.get("scope", ["T0"]):
                    name = row["name"].split("(")[0].strip()
                    yield GNEWS.format(q=urllib.parse.quote(f'"{name}" when:1d'),
                                       hl=src.get("hl", "ko"), gl=src.get("gl", "KR")), row["entity_id"]
        else:
            # {q, hl, gl}이면 질의마다 언어·지역을 따로 — 한 원천에 여러 나라 정부 도메인(방위, 2026-10-29)
            hl, gl = (q.get("hl"), q.get("gl")) if isinstance(q, dict) else (None, None)
            q = q["q"] if isinstance(q, dict) else q
            ents = common.match_entities(q)
            yield (GNEWS.format(q=urllib.parse.quote(q), hl=hl or src.get("hl", "ko"), gl=gl or src.get("gl", "KR")),
                   ents[0] if ents else None)
    # 회사 뉴스룸 도메인 → 그 회사로 귀속(제목에 회사명이 없는 보도자료도 관문을 통과하게, 방위 2026-10-29)
    for dom, ent in (src.get("domain_entities") or {}).items():
        q = src.get("domain_query", "site:{d} when:2d").format(d=dom)
        yield GNEWS.format(q=urllib.parse.quote(q), hl=src.get("hl", "en-US"), gl=src.get("gl", "US")), ent


def poll_source(src):
    items = []
    # 잡음이 많은 원천(정부 피드·도메인 제한 검색)은 include_regex에 맞는 글만 받는다
    inc = re.compile(src["include_regex"], re.I) if src.get("include_regex") else None
    exclude = re.compile(src["exclude_regex"], re.I) if src.get("exclude_regex") else None   # 채용 공고·행사 안내 등 잡음
    max_age = src.get("max_age_days")
    urls = list(feed_urls(src))
    failed = []
    stats, window = {}, FOCUS7_WINDOW
    if any(u == "@focus7" for u, _ in urls):
        st7 = common.load_state("focus7_stats", {})
        last = (st7.get("sweep") or {}).get(src["id"])
        if not last or datetime.fromisoformat(last) < common.now_kst() - timedelta(hours=FOCUS7_SWEEP_H):
            window = "1d"
    f7 = [i for i, (u, _) in enumerate(urls) if u == "@focus7"]
    if f7:   # 돌아가며 시작 — 지난 회차가 멈춘 묶음부터
        cur = (common.load_state("focus7_stats", {}).get("cursor") or {}).get(src["id"], 0) % len(f7)
        order = f7[cur:] + f7[:cur]
        rest = [x for i, x in enumerate(urls) if i not in set(f7)]
        urls = rest + [urls[i] for i in order]
    import time as _time
    t0, done7 = _time.monotonic(), 0
    pre = {}   # @focus7 묶음은 FOCUS7_WORKERS개씩 동시에 받아 둔다(순서·시간 상한은 그대로)
    if f7:
        from concurrent.futures import ThreadPoolExecutor
        jobs = [(i, ent) for i, (u, ent) in enumerate(urls) if u == "@focus7"]

        def _one(ent):
            st1 = {}
            try:
                return focus7_entries(ent, stats=st1, window=window), st1, None
            except Exception as exc:
                return None, st1, exc
        with ThreadPoolExecutor(max_workers=FOCUS7_WORKERS) as ex:
            for k in range(0, len(jobs), FOCUS7_WORKERS):
                if _time.monotonic() - t0 > FOCUS7_BUDGET_S:
                    stats["deferred"] = stats.get("deferred", 0) + len(jobs) - k   # 시간 상한 — 다음 회차로
                    break
                wave = jobs[k:k + FOCUS7_WORKERS]
                for (i, _), res in zip(wave, ex.map(lambda j: _one(j[1]), wave)):
                    pre[i] = res
                    for key, v in res[1].items():
                        stats[key] = stats.get(key, 0) + v
    for idx, (url, entity) in enumerate(urls):
        if url == "@focus7" and idx not in pre:
            continue   # 시간 상한으로 못 받은 묶음(deferred에 셌다)
        try:
            if url == "@focus7":
                done7 += 1
                entries, _st, err = pre[idx]
                entity = None
                if err:
                    raise err
            else:
                entries = parse_feed(common.http_get(url))
        except Exception as exc:  # 피드 여럿 중 하나가 죽어도 나머지는 받는다
            if len(urls) == 1:
                raise
            failed.append(f"{url[:60]}: {type(exc).__name__}")
            continue
        for e in entries:
            if not e["link"]:
                continue
            if inc and not inc.search(f"{e['title']} {common.strip_tags(e['desc'])}"):
                continue
            if exclude and exclude.search(e["title"]):
                continue
            # 제목 단어 수 하한(' - 매체' 꼬리 제외) — 빈 제목·직무 페이지 거름
            if src.get("min_title_words") and len(re.sub(r"\s+[-–]\s+[^-–]+$", "", e["title"]).split()) < src["min_title_words"]:
                continue
            if max_age and _older_than(to_iso(e["date"]), max_age):  # site: 쿼리는 when:이 잘 안 먹어 옛 문서가 섞인다
                continue
            extra = {"tier": src.get("tier_hint")}
            if e.get("publisher") or src.get("publisher"):   # 매체 직접 RSS는 원천에 매체명을 적는다(2026-10-29 Bloomberg 직접 피드)
                extra["publisher"] = (e.get("publisher") or src["publisher"]).strip()
            if e.get("publisher_url"):
                extra["publisher_url"] = e["publisher_url"].strip()
            if entity:
                extra["query_entity"] = entity
            it = common.make_item(
                src["id"], hashlib.sha1(e["link"].encode()).hexdigest()[:16], e["link"],
                common.strip_tags(e["title"]), to_iso(e["date"]), src.get("doc_type", "기사"),
                src.get("language", "ko"), common.strip_tags(e["desc"]), extra=extra)
            if entity and entity not in it["entities_matched"]:
                it["entities_matched"].append(entity)
            if src.get("require_entity") and not it["entities_matched"]:   # 일반 매체 직접 RSS — 감시 기업이 잡힌 글만(2026-12-11 src-bbc-business, 포커스 관문이 열려 있어 생활·영국 경제 기사가 섞인다)
                continue
            items.append(it)
    if stats:
        st = common.load_state("focus7_stats", {})
        st[src["id"]] = {**stats, "window": window, "queries": len(f7), "done": done7, "at": common.iso(common.now_kst())}
        if f7:
            st.setdefault("cursor", {})[src["id"]] = (cur + done7) % len(f7)
        if window == "1d":   # 쓸어 담기는 여러 회차에 걸쳐 묶음을 한 바퀴 다 돌면 끝난 것으로 본다
            # (2026-11-20 점검: '시간 상한 미루기 없이 한 회차에 다 돈 경우'만 끝으로 쳐서 11-17 이후 매 회차 when:1d로만 돌았다 —
            #  무거운 질의·포화로 감지 지연 중앙값 194분. 이제 누적 묶음 수로 판정해 평소 회차는 when:6h로 돌아간다)
            prog = st.setdefault("sweep_done", {})
            prog[src["id"]] = prog.get(src["id"], 0) + done7
            if f7 and prog[src["id"]] >= len(f7):
                st.setdefault("sweep", {})[src["id"]] = common.iso(common.now_kst())
                prog[src["id"]] = 0
        common.save_state("focus7_stats", st)
    if failed and len(failed) == len(urls):
        raise RuntimeError("피드 전부 실패: " + "; ".join(failed[:3]))
    # 뉴스룸처럼 scope가 단일 기업이면 매칭 보강
    scope = src.get("scope") or []
    if len(scope) == 1 and str(scope[0]).startswith("co-"):
        for it in items:
            if scope[0] not in it["entities_matched"]:
                it["entities_matched"].append(scope[0])
    return items
