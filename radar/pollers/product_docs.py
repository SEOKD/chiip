"""팔로업 기업 공식 사이트의 제품·기술 문서 새 글 감시 (마스터 지시 2026-12-16
"이처럼 내가 팔로업하는 기업의 공식 웹사이트의 세일즈 매뉴얼이나 설명서, 제품 설명서 관련 내용도 업데이트되면 위처럼 해설해 텔레그램 피드로 보내줘. 아니면 기사 소재로 다뤄").

계기: 삼성전기 Component Center의 'Low ESL MLCC(3단자, 4단자) 소개'(4단자 2Q27 출시 예정)를 증권사 텔레그램 채널이 먼저 퍼 날랐다.
회사 제품 문서는 보도자료보다 구체적(사양·로드맵·적용처)인데 어떤 수집기도 보지 않았다.

config/product_docs.yaml sites — 회사마다 둘 중 하나:
  mode: list     목록 페이지(HTML)에서 item_rx(이름 붙은 그룹 id·title·date)로 글을 뽑고 view 틀로 주소를 만든다
  mode: sitemap  사이트맵(색인이면 한 단계 아래까지)에서 path 정규식에 맞는 **처음 보는 URL**만 낸다
                 (lastmod는 쓰지 않는다 — 삼성전자 반도체처럼 매일 전체를 다시 찍는 사이트가 있다)
첫 회차는 기준선만 저장하고 내지 않는다. robots.txt를 지키고, 막히면 건너뛴다. 본문은 앞부분 요약(snippet)만 — 원문 전체를 저장하지 않는다.
"""
import hashlib
import html
import re
import urllib.parse
import urllib.robotparser

from . import common

SRC = "src-product-docs"
CFG = "config/product_docs.yaml"
TAG_RE = re.compile(r"<[^>]+>")
DROP_RE = re.compile(r"<(script|style|nav|header|footer)[^>]*>.*?</\1>", re.S | re.I)


def _robots_ok(url, _cache={}):
    p = urllib.parse.urlparse(url)
    base = f"{p.scheme}://{p.netloc}"
    if base not in _cache:
        rp = urllib.robotparser.RobotFileParser()
        try:
            rp.parse(common.http_get(base + "/robots.txt", timeout=15).decode("utf-8", "ignore").splitlines())
        except Exception:
            rp = None   # robots.txt가 없으면 허용(표준)
        _cache[base] = rp
    rp = _cache[base]
    return True if rp is None else rp.can_fetch("*", url)


def text_of(raw, limit=700, marker=None):
    """HTML → 본문 앞부분 텍스트. 사이트별 본문 표지(marker)가 있으면 거기서부터, 없으면 article·main, 그다음 og:description.
    메뉴·스크립트는 지운다. 원문 전체는 저장하지 않는다"""
    s = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else str(raw)
    body = ""
    if marker and marker in s:
        i = s.index(">", s.index(marker)) + 1
        body = s[i:i + 20000]
    else:
        m = re.search(r"<(article|main)[^>]*>(.*?)</\1>", s, re.S | re.I)
        body = m.group(2) if m else ""
    txt = re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", DROP_RE.sub(" ", body)))).strip()
    if not marker:   # 표지가 없으면 회사가 쓴 요약(og:description)을 앞에 둔다 — main 안에도 메뉴가 섞인 사이트가 있다(마이크론)
        d = re.search(r'<meta[^>]+(?:property|name)=["\'](?:og:)?description["\'][^>]+content=["\']([^"\']+)', s, re.I)
        if d:
            txt = html.unescape(d.group(1)).strip() + (" — " + txt if len(txt) >= 80 else "")
    return txt[:limit]


def locs(sitemap, depth=1):
    """사이트맵 URL 목록 — 이름공간이 틀린 사이트맵(바이코: w3.org 이름공간)도 읽도록 정규식으로 뽑는다. 색인이면 한 단계 아래까지"""
    raw = common.http_get(sitemap, timeout=30).decode("utf-8", "ignore")
    urls = [html.unescape(u).strip() for u in re.findall(r"<loc>\s*([^<]+?)\s*</loc>", raw)]
    nested = urls and sum(u.lower().split("?")[0].endswith(".xml") for u in urls) >= len(urls) * 0.8   # urlset 안에 사이트맵만 나열한 사이트(브로드컴)
    if (re.search(r"<sitemapindex", raw) or nested) and depth > 0:
        out = []
        for u in urls:
            try:
                out += locs(u, depth - 1)
            except Exception:
                continue
        return out
    return urls


def page_title(raw):
    s = raw.decode("utf-8", "ignore") if isinstance(raw, bytes) else str(raw)
    m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', s, re.I) or re.search(r"<title[^>]*>(.*?)</title>", s, re.S | re.I)
    return re.sub(r"\s+", " ", html.unescape(m.group(1))).strip()[:160] if m else ""


def list_items(site, lst):
    """목록 페이지 → [(id, title, date, url)]"""
    raw = common.http_get(lst["url"], timeout=25).decode("utf-8", "ignore")
    out = []
    for m in re.finditer(site["item_rx"], raw, re.S):
        g = m.groupdict()
        title = re.sub(r"\s+", " ", html.unescape(TAG_RE.sub("", g.get("title") or ""))).strip()
        url = site["view"].format(id=g["id"], section=lst.get("section", ""))
        out.append((g["id"], title, (g.get("date") or "").strip(), url))
    return out


def link_items(site):
    """메뉴·목록 페이지의 링크 → [(주소, 글자, "", 주소)] — 사이트맵이 없는 국내 소부장·TSMC 등(2026-12-16 마스터 지시 "붙여라").
    메뉴에 새 제품 링크가 생기면 새 제품 공개로 본다(한미반도체 TC 본더 라인업, 리노공업 제품 목록). 같은 주소는 가장 긴 글자를 제목으로"""
    rx = re.compile(site["link_rx"], re.I)
    skip = re.compile(site["skip"], re.I) if site.get("skip") else None
    best = {}
    for page in site["pages"]:
        raw = common.http_get(page, timeout=25).decode("utf-8", "ignore")
        for m in re.finditer(r'<a\b[^>]*href=["\']([^"\'#]+)["\'][^>]*>(.*?)</a>', raw, re.S | re.I):
            url = urllib.parse.urljoin(page, html.unescape(m.group(1)).strip())
            if not rx.search(url) or (skip and skip.search(url)):
                continue
            text = re.sub(r"\s+", " ", html.unescape(TAG_RE.sub(" ", m.group(2)))).strip(" ·-")
            if len(text) >= len(best.get(url, "")):
                best[url] = text
    return [(u, t, "", u) for u, t in best.items()]


def feed_items(site):
    """RSS·Atom 피드 → [(링크, 제목, 날짜, 링크)]. title_rx가 있으면 제목이 맞는 글만(엔비디아 기술 블로그는 소프트웨어 글이 대부분)"""
    raw = common.http_get(site["feed"], timeout=25).decode("utf-8", "ignore")
    rx = re.compile(site["title_rx"], re.I) if site.get("title_rx") else None
    out = []
    for blk in re.findall(r"<(?:item|entry)\b.*?</(?:item|entry)>", raw, re.S):
        t = re.search(r"<title[^>]*>(.*?)</title>", blk, re.S)
        title = re.sub(r"\s+", " ", html.unescape(re.sub(r"<!\[CDATA\[|\]\]>", "", t.group(1)))).strip() if t else ""
        lk = re.search(r'<link[^>]*href="([^"]+)"', blk) or re.search(r"<link>\s*([^<]+?)\s*</link>", blk)
        if not lk or (rx and not rx.search(title)):
            continue
        d = re.search(r"<(?:published|updated|pubDate)>([^<]+)<", blk)
        url = html.unescape(lk.group(1)).strip()
        out.append((url, title, "", url))
    return out


def sitemap_items(site):
    rx = re.compile(site["path"], re.I)
    skip = re.compile(site["skip"], re.I) if site.get("skip") else None
    out = []
    for sm in site["sitemaps"]:
        for url in locs(sm):
            if rx.search(url) and not (skip and skip.search(url)):
                title = urllib.parse.unquote(url.rstrip("/").rsplit("/", 1)[-1]).replace("-", " ").replace("_", " ")
                out.append((url, title, "", url))
    return out


def _item(site, kind, uid, title, date, url, snippet):
    name = site.get("name") or site["id"]
    published = common.iso(common.now_kst())
    if re.fullmatch(r"\d{4}[.\-/]\d{2}[.\-/]\d{2}", date or ""):
        published = date.replace(".", "-").replace("/", "-") + "T00:00:00+09:00"
    return common.make_item(SRC, hashlib.sha1(f"{site['id']}|{uid}".encode()).hexdigest()[:16], url,
                            f"[{name} {kind}] {title}", published, "제품 문서", site.get("language", "en"), snippet,
                            extra={"entity_ids": site.get("entity_ids") or [site["id"]], "source_class": "제품 문서",
                                   "doc_kind": kind, "company": name})


def poll(env=None, now=None):
    cfg = common.load_yaml(CFG) or {}
    sites = [s for s in (cfg.get("sites") or []) if s.get("enabled", True)]
    per_site = int(cfg.get("per_site_max") or 5)
    st = common.load_state("product_docs", {"seen": {}})
    items, errors = [], []
    for s in sites:
        try:
            if s.get("mode") == "list":
                found = []
                for lst in s["lists"]:
                    if not _robots_ok(lst["url"]):
                        raise PermissionError("robots")
                    found += [(f"{lst.get('section', '')}:{i}", t, d, u, lst.get("kind", "제품 문서")) for i, t, d, u in list_items(s, lst)]
            elif s.get("mode") == "links":
                if not all(_robots_ok(pg) for pg in s["pages"]):
                    raise PermissionError("robots")
                found = [(u, t, d, v, s.get("kind", "제품 페이지")) for u, t, d, v in link_items(s)]
            elif s.get("mode") == "feed":
                if not _robots_ok(s["feed"]):
                    raise PermissionError("robots")
                found = [(u, t, d, v, s.get("kind", "기술 문서")) for u, t, d, v in feed_items(s)]
            else:
                if not all(_robots_ok(sm) for sm in s["sitemaps"]):
                    raise PermissionError("robots")
                found = [(u, t, d, v, s.get("kind", "제품 문서")) for u, t, d, v in sitemap_items(s)]
            prev = st["seen"].get(s["id"])
            keys = [f[0] for f in found]
            if prev is not None:
                fresh = [f for f in found if f[0] not in set(prev)]
                # 사이트 개편으로 한꺼번에 수백 개가 '새 주소'가 되면 내지 않는다(기준선만 다시 잡는다)
                if len(fresh) > int(cfg.get("bulk_guard") or 25):
                    print(f"제품 문서 {s['id']}: 새 주소 {len(fresh)}개 — 개편으로 보고 기준선만 갱신")
                    fresh = []
                for uid, title, date, url, kind in fresh[:per_site]:
                    snippet = ""
                    if s.get("fetch_body", True) and _robots_ok(url):
                        try:
                            raw = common.http_get(url, timeout=25)
                            snippet = text_of(raw, marker=s.get("body_marker"))
                            if s.get("mode") == "sitemap" or not s.get("mode") or (s.get("mode") == "links" and len(title) < 4):   # 주소 끝 단어·빈 링크 글자면 페이지 제목으로
                                title = page_title(raw) or title
                        except Exception:
                            pass
                    items.append(_item(s, kind, uid, title, date, url, snippet))
                    # 낸 기록 — 시험·수동 실행으로 inbox에 안 들어간 건도 나중에 찾을 수 있게(2026-12-16: 기준선 점검 중 AMD 1건을 놓침)
                    st.setdefault("log", []).append({"site": s["id"], "key": uid, "title": title, "url": url, "at": common.iso(common.now_kst())})
                    st["log"] = st["log"][-300:]
            st["seen"][s["id"]] = sorted(set(prev or []) | set(keys))[-8000:]
        except Exception as exc:
            errors.append(f"{s['id']}: {type(exc).__name__}")
    common.save_state("product_docs", st)
    if errors and len(errors) == len(sites):
        raise RuntimeError("제품 문서 사이트 전부 실패: " + ", ".join(errors[:5]))
    if errors:
        print("제품 문서 일부 건너뜀:", ", ".join(errors))
    return items
