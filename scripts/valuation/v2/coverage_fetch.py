"""알파 감지 '커버리지' 자동 채움 (마스터 지시 2026-12-12 — "'최근 기록 없음'이 뜨는데 최근 커버리지는 여러 웹사이트·서비스를 통해 반드시 찾아 명시하라")

IB 장부(ib_actions.csv)에 최근 90일 기록이 없으면, 발송 직전 Google News RSS(investing.com·MarketScreener·TipRanks·
MarketBeat·Benzinga·finanzen.net·ad-hoc-news 등 기사 제목 색인)를 영어·독일어·일본어·한국어로 검색해
'기관 + 목표가/의견' 제목을 뽑아 장부에 넣는다. 제목 메타데이터만 쓰고 본문은 저장하지 않는다.
investing.com 페이지를 직접 긁지 않는다(약관이 자동 수집 금지 — 그 기사 제목이 Google News에 색인된 것만 쓴다).
사용: py scripts/valuation/v2/coverage_fetch.py <id> <회사명> [--dry]
"""
import re
import sys
import urllib.parse
from datetime import date, datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path
from xml.etree import ElementTree as ET

sys.path[:0] = [str(Path(__file__).resolve().parent), str(Path(__file__).resolve().parents[3] / "radar")]
import ib_actions  # noqa: E402

GN = "https://news.google.com/rss/search"
FIRMS = ["Goldman Sachs", "Morgan Stanley", "JPMorgan", "J.P. Morgan", "JP Morgan", "Bank of America", "BofA", "Citi", "Citigroup",
         "Wells Fargo", "Barclays", "UBS", "Deutsche Bank", "Jefferies", "Bernstein", "Berenberg", "Kepler Cheuvreux", "Kepler",
         "Exane", "BNP Paribas", "HSBC", "Societe Generale", "Société Générale", "Oddo", "Warburg", "DZ Bank", "Baader", "Metzler",
         "Hauck", "Mainfirst", "Alster", "Commerzbank", "LBBW", "Jefferies", "RBC", "TD Cowen", "Cowen", "Nomura", "Mizuho", "MUFG",
         "Daiwa", "SMBC Nikko", "Macquarie", "CLSA", "Evercore", "Piper Sandler", "Needham", "Stifel", "Raymond James", "KeyBanc",
         "Truist", "Oppenheimer", "Bernstein SocGen", "Rothschild", "Redburn", "Santander", "Equita", "Mediobanca", "Intesa",
         "Kepler", "Pareto", "Carnegie", "SEB", "Danske", "Morningstar", "Cantor", "Susquehanna", "Wedbush", "Bernstein",
         "미래에셋", "한국투자", "NH투자", "KB증권", "삼성증권", "키움", "하나증권", "신한투자", "대신", "메리츠"]
NORM = {"J.P. Morgan": "JPMorgan", "JP Morgan": "JPMorgan", "BofA": "Bank of America", "Citigroup": "Citi", "Cowen": "TD Cowen",
        "Société Générale": "Societe Generale", "Kepler": "Kepler Cheuvreux"}
CUR = [(r"€|EUR|Euro", "EUR"), (r"\$|USD|dollar", "USD"), (r"£|GBP|pence|GBp", "GBP"), (r"¥|JPY|円", "JPY"), (r"₩|원|KRW", "KRW"),
       (r"CHF", "CHF"), (r"SEK|kronor", "SEK")]
ACT = [(r"\b(raise[sd]?|lift[sd]?|boost[sd]?|hike[sd]?|ups?|increase[sd]?)\b|erhöht|hebt|anhebt|상향|引き上げ", "상향"),
       (r"\bstreicht Kaufempfehlung|abgestuft|\bdowngrade\w*\b|투자의견 하향", "의견 하향"),
       (r"\b(cut[s]?|lower[sd]?|trim\w*|reduce[sd]?)\b|senkt|kappt|gekürzt|runter|zurück|streicht|Kurszielkürzung|하향|引き下げ", "하향"),
       (r"\b(initiat\w*|start\w* coverage|begins coverage)\b|nimmt .* auf|커버리지 개시|分析開始", "개시"),
       (r"\bupgrade\w*\b|hochgestuft|투자의견 상향", "의견 상향"), (r"\bdowngrade\w*\b|abgestuft|투자의견 하향", "의견 하향"),
       (r"\b(reiterat\w*|maintain\w*|keeps?|confirm\w*)\b|bestätigt|belässt|lässt|유지", "유지")]
RATING = [(r"\b(Buy|Overweight|Outperform|Kaufen|Strong Buy|Add|Accumulate)\b|매수", "매수"),
          (r"\b(Hold|Neutral|Equal[- ]?weight|Market Perform|Halten|Sector Perform)\b|중립", "중립"),
          (r"\b(Sell|Underweight|Underperform|Verkaufen|Reduce)\b|매도", "매도")]
NUM = r"(?<![A-Za-z])(\d{1,3}(?:[.,]\d{3})+|\d+(?:[.,]\d+)?)"


def _num(s):
    s = s.strip()
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", s):   # 1.900 / 1,900 → 천 단위
        return float(re.sub(r"[.,]", "", s))
    return float(s.replace(",", "."))


def parse_title(title, name):
    """제목 하나 → {firm, action, rating, target, prev_target, currency} 또는 None"""
    t = re.sub(r"\s+-\s+[^-]+$", "", title)   # 끝의 ' - 매체명' 제거
    if name.split()[0].lower() not in t.lower():
        return None
    firm = next((f for f in sorted(FIRMS, key=len, reverse=True) if re.search(r"(?<!\w)" + re.escape(f) + r"(?!\w)", t)), None)
    if not firm:
        return None
    if not re.search(r"price target|PT\b|target|Kursziel|Ziel|rating|Rating|coverage|upgrade|downgrade|stuft|목표가|투자의견|目標株価|格付", t, re.I):
        return None
    cur = next((c for p, c in CUR if re.search(p, t)), "")
    nums = []
    for m in re.finditer(NUM, t):   # 퍼센트·변동폭('um 300 Euro', '660 Euro vom', 'by $20')은 목표가가 아니다
        after, before = t[m.end():m.end() + 12], t[max(0, m.start() - 6):m.start()]
        if re.match(r"\s*(%|Prozent|percent|pct)", after, re.I) or re.search(r"\b(um|by|vom|von)\s*[€$£]?\s*$", before, re.I) \
                or re.match(r"\s*(Euro|EUR|€|\$|USD)?\s*(vom|from the)\b", after, re.I):
            continue
        n = _num(m.group(1))
        if n >= 1 and not 1990 <= n <= 2100:
            nums.append(n)
    tgt = prev = ""
    m = re.search(NUM + r"\s*(?:€|EUR|USD|\$|£|GBp|円|원)?\s*(?:to|auf|→|->|에서)\s*(?:€|\$|£)?\s*" + NUM, t)
    if m:
        prev, tgt = _num(m.group(1)), _num(m.group(2))
    elif nums and re.search(r"Kursziel|Ziel|target|PT\b|목표가|目標株価", t, re.I):
        tgt = nums[-1]
    act = next((a for p, a in ACT if re.search(p, t, re.I)), "")
    if prev and tgt and not act:
        act = "상향" if tgt > prev else "하향"
    rating = next((r for p, r in RATING if re.search(p, t)), "")
    if not (tgt or rating or act in ("개시", "의견 상향", "의견 하향")):
        return None
    return {"firm": NORM.get(firm, firm), "action": act, "rating": rating, "target": tgt, "prev_target": prev, "currency": cur}


def search(name, days=90, http=None):
    """Google News RSS 4개 언어 검색 → [(date, title, link)]"""
    import pollers.common as C
    http = http or (lambda u: C.http_get(u, timeout=20).decode("utf-8", "ignore"))
    qs = [(f'"{name}" (price target OR rating OR upgrade OR downgrade OR coverage) when:{days}d', ("en-US", "US", "US:en")),
          (f'"{name}" Kursziel when:{days}d', ("de", "DE", "DE:de")),
          (f'"{name}" 目標株価 when:{days}d', ("ja", "JP", "JP:ja")),
          (f'"{name}" 목표가 when:{days}d', ("ko", "KR", "KR:ko"))]
    out, seen = [], set()
    for q, (hl, gl, ceid) in qs:
        try:
            x = http(GN + "?" + urllib.parse.urlencode({"q": q, "hl": hl, "gl": gl, "ceid": ceid}))
            items = ET.fromstring(x).iter("item")
        except Exception:
            continue
        for it in items:
            title = (it.findtext("title") or "").strip()
            if title in seen:
                continue
            seen.add(title)
            try:
                d = parsedate_to_datetime(it.findtext("pubDate")).date()
            except Exception:
                continue
            src = (it.find("source").text if it.find("source") is not None else "") or ""
            out.append((d, title, it.findtext("link") or "", src))
    return out


def fill(eid, name, days=90, dry=False, http=None, today=None):
    """장부에 최근 days일 기록이 없으면 웹 제목으로 채운다. 넣은(또는 넣을) 행 목록"""
    today = today or date.today()
    cut = (today - timedelta(days=days)).isoformat()
    have = [r for r in ib_actions.recent(eid, 10) if r["date"] >= cut]
    if len(have) >= 3:   # 최근 90일 3건 이상이면 검색하지 않는다
        return []
    rows, keys = [], set()
    for d, title, link, src in sorted(search(name, days, http), reverse=True):
        p = parse_title(title, name)
        if not p or (d.isoformat(), p["firm"]) in keys:
            continue
        if p["firm"] in {k[1] for k in keys} | {r["firm"] for r in have}:   # 기관마다 가장 최근 한 건
            continue
        keys.add((d.isoformat(), p["firm"]))
        rows.append({"date": d.isoformat(), "id": eid, **p, "source": f"{src or '웹'} 제목(Google News 색인, 자동)", "url": link})
    if not dry:
        for r in rows[:6]:
            ib_actions.add(r)
    return rows[:6]


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    for r in fill(sys.argv[1], sys.argv[2], dry="--dry" in sys.argv):
        print(r["date"], ib_actions.fmt(r), "|", r["source"])
