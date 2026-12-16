"""제품 문서 감시 대상 점검 — 회사 사이트의 robots.txt·사이트맵을 읽어 제품·기술 문서 경로가 있는지 보고 config/product_docs.yaml 줄을 제안한다
(마스터 지시 2026-12-16 "넓혀라" — 팔로업 기업 제품 문서 감시를 포트폴리오·감시 목록 나머지로).

사용: py scripts/ops/product_docs_probe.py co-ttm=https://www.ttm.com co-cohu=https://www.cohu.com ...
      --yaml  통과한 사이트를 product_docs.yaml 형식으로 출력
판정: robots가 '/'와 사이트맵을 허용 → 사이트맵(robots의 Sitemap 줄, 없으면 /sitemap.xml·/sitemap_index.xml) URL 중
      DOC_RX에 맞는 주소가 min_hits개 이상이면 통과. 맞은 경로 앞부분(첫 두 단계) 빈도로 path 정규식을 만든다.
"""
import collections
import re
import sys
import urllib.parse
import urllib.robotparser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "radar"))
from pollers import common  # noqa: E402
from pollers.product_docs import locs  # noqa: E402

DOC_RX = re.compile(r"/(blogs?|tech-?blog|technical-(articles?|resources|library|documents?)|white-?papers?|application-?notes?|app-?notes?|"
                    r"resource-library|resources/(articles|white|technical|application)|knowledge-?center|insights|product-news|"
                    r"news-?and-?insights|datasheets?|products?)/[^/]+", re.I)
SKIP_RX = re.compile(r"/(careers?|jobs?|investors?|ir|press|newsroom|news/press|legal|privacy|cookie|sustainability|esg|events?|contact)/", re.I)


def robots(base):
    rp = urllib.robotparser.RobotFileParser()
    try:
        txt = common.http_get(base + "/robots.txt", timeout=15).decode("utf-8", "ignore")
    except Exception:
        return None, []
    rp.parse(txt.splitlines())
    return rp, re.findall(r"(?im)^\s*sitemap:\s*(\S+)", txt)


def probe(eid, base, min_hits=10):
    base = base.rstrip("/")
    rp, maps = robots(base)
    if rp is not None and not rp.can_fetch("*", base + "/"):
        return {"id": eid, "ok": False, "why": "robots 전체 차단"}
    cands = maps or [base + "/sitemap.xml", base + "/sitemap_index.xml"]
    urls, used = [], []
    for sm in cands[:4]:
        if rp is not None and not rp.can_fetch("*", sm):
            continue
        try:
            got = locs(sm)
        except Exception:
            continue
        if got:
            urls += got
            used.append(sm)
    if not urls:
        return {"id": eid, "ok": False, "why": "사이트맵 못 읽음"}
    host = urllib.parse.urlparse(base).netloc.replace("www.", "")
    hits = [u for u in urls if host in u and DOC_RX.search(u) and not SKIP_RX.search(u)]
    if len(hits) < min_hits:
        return {"id": eid, "ok": False, "why": f"문서 경로 {len(hits)}개(사이트맵 {len(urls)}개)"}
    heads = collections.Counter("/".join(urllib.parse.urlparse(u).path.strip("/").split("/")[:1]) for u in hits)
    top = [h for h, n in heads.most_common(6) if n >= 3]
    path = "/(" + "|".join(re.escape(h) for h in top) + ")/" if top else DOC_RX.pattern
    return {"id": eid, "ok": True, "sitemaps": used, "path": path, "hits": len(hits), "urls": len(urls), "heads": dict(heads.most_common(6))}


def main(argv):
    as_yaml = "--yaml" in argv
    for a in [x for x in argv if "=" in x]:
        eid, base = a.split("=", 1)
        r = probe(eid, base)
        if not as_yaml:
            print(r)
        elif r["ok"]:
            print(f"  - id: {eid}\n    name: {eid}\n    mode: sitemap\n    sitemaps: {r['sitemaps']}\n    path: '{r['path']}'\n    skip: '{SKIP_RX.pattern}'\n    kind: 제품·기술 페이지\n")
        else:
            print(f"  # {eid} {base}: {r['why']}")


if __name__ == "__main__":
    main(sys.argv[1:])
