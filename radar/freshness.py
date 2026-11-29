"""재색인된 옛 기사 거르기 (마스터 지적 2026-11-29 — 8/30 Stocktwits 기사가 11/28 '협업 흔적'으로 Pulse에 나감)

원인: Google News RSS는 기사를 다시 색인하면 pubDate를 새 날짜로 준다. 수집기는 그 날짜만 보고 '새 글'로 판정했다.
처방(결정론): Pulse가 고른 Google News 건마다 같은 제목을 `before:<게재일-7일>`로 한 번 더 검색한다.
  같은 제목이 그 전에 이미 있으면 옛 기사 → 보내지 않고, 원 게재일을 기록한다. 검색 실패는 통과(모르면 막지 않는다 — 오류는 errors에 남긴다).
새 원천·패키지 없음 — 이미 쓰는 Google News RSS 검색 한 번(건당).
"""
import re
from datetime import datetime, timedelta

from pollers import common
from pollers.rss import parse_feed, to_iso

GN = "https://news.google.com/rss/search"
GAP_DAYS = 7


def _norm(t):
    t = re.sub(r"\s+-\s+[^-]{2,40}$", "", t or "")   # 끝의 ' - 매체' 떼기
    t = re.sub(r"^\[[^\]]*\]\s*", "", t)               # 앞의 '[협업 흔적]' 같은 머리표 떼기
    return re.sub(r"[^0-9a-z가-힣]+", " ", t.lower().replace("’", "'")).strip()


def _phrase(title):
    """검색용 구절 — 머리표·매체 뗀 제목의 가운데 8단어(따옴표 정확 일치)"""
    w = re.sub(r"[\"“”]", "", re.sub(r"\s+-\s+[^-]{2,40}$", "", re.sub(r"^\[[^\]]*\]\s*", "", title or ""))).split()
    return " ".join(w[max(0, len(w) // 2 - 4):][:8])


def first_seen(title, pub, get=None):
    """같은 제목이 pub-7일 이전에 이미 색인돼 있으면 그 가장 이른 날짜(ISO), 없으면 None"""
    if not title or not pub:
        return None
    d = datetime.fromisoformat(pub.replace("Z", "+00:00")) - timedelta(days=GAP_DAYS)
    q = f'"{_phrase(title)}" before:{d.date().isoformat()}'
    xml = (get or (lambda: common.http_get(GN, {"q": q, "hl": "en-US", "gl": "US", "ceid": "US:en"}, timeout=20)))()
    me = _norm(title)
    old = [to_iso(e["date"]) for e in parse_feed(xml) if _norm(e["title"]) == me and e.get("date")]
    return min((x for x in old if x), default=None)


def stale_of(it):
    """한 건 — Google News 링크이고 옛 기사면 첫 색인 날짜, 아니면 None(확인 실패도 None)"""
    if "news.google.com" not in str(it.get("url") or "") or not it.get("published_at"):
        return None
    try:
        return first_seen(it.get("title"), it["published_at"])
    except Exception:
        return None


def drop_stale(items, errors=None):
    """Google News 링크 건 중 옛 기사를 빼고 남은 목록을 돌려준다. 뺀 건은 item['stale_first_seen']에 남겨 로그로"""
    keep, gone = [], []
    for it in items:
        if "news.google.com" not in str(it.get("url") or "") or not it.get("published_at"):
            keep.append(it)
            continue
        try:
            fs = first_seen(it.get("title"), it["published_at"])
        except Exception as exc:
            if errors is not None:
                errors.append(f"옛 기사 확인: {type(exc).__name__}")
            fs = None
        if fs:
            gone.append({**it, "stale_first_seen": fs})
        else:
            keep.append(it)
    return keep, gone
