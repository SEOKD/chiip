"""ログミーFinance 일본 상장사 決算説明会 書き起こし·質疑応答 — 마스터 세션으로 잠긴 구간까지 (마스터 지시 2026-12-13 "애니칼라뿐 아니라 일본 상장종목 중에서
이런 접근을 요구하는 곳은 모두 같은 방식을 적용하라", config/login_sites.yaml, radar/login_fetch.py)

흐름(결정론, 판단은 Pulse ⑥ IR 질의응답):
  ① /companies?page=1..PAGES — 회사 목록은 최근 글 날짜순이고 행마다 (로그미 회사 번호, 종목코드, 최근 날짜)가 있다. 지난 회차 뒤 날짜인 회사만 본다.
  ② 추적 종목(config/jp_watch.yaml 코드 + 감시 목록·알파 산정·포트폴리오의 일본 종목)만 /companies/<번호>에서 글 목록(개최일)을 받아 새 글을 고른다.
  ③ 새 글을 login_fetch.get(마스터 세션 쿠키)으로 받아 본문 글자를 radar/inbox/jp_qa/(git 제외)에 저장하고 수집 항목(src-logmi-qa)을 낸다.
     세션이 없거나 만료면 공개 구간만 저장하고 항목에 '잠긴 구간 미수집'을 적는다(login_fetch가 마스터에게 하루 한 번 알림).
첫 회차는 기준선(알림 없이 지난 글을 본 것으로). 요청 사이 2초(config delay_s), 회차당 목록 PAGES쪽·글 MAX_ART건.
사용: py radar/pollers/logmi_qa.py [--dry]
"""
import csv
import hashlib
import html as htmlmod
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pollers import common  # noqa: E402
import login_fetch  # noqa: E402

SRC = "src-logmi-qa"
BASE = "https://finance.logmi.jp"
PAGES = 4          # 회차당 회사 목록 쪽수(쪽당 약 30곳, 최근 날짜순)
MAX_ART = 12       # 회차당 글 받기 상한
FRESH_DAYS = 21
ROW_RE = re.compile(r'href="https://finance\.logmi\.jp/companies/(\d+)">(.*?)(?=href="https://finance\.logmi\.jp/companies/\d+"|$)', re.S)
ART_RE = re.compile(r'href="(?:https://finance\.logmi\.jp)?/articles/(\d+)"')


def _plain(h):
    h = re.sub(r"<(script|style|noscript)\b.*?</\1>", " ", h, flags=re.S | re.I)
    return re.sub(r"[ \t　]+", " ", htmlmod.unescape(re.sub(r"<[^>]+>", "\n", h))).strip()


def parse_index(h):
    """회사 목록 HTML → [(로그미 번호, 종목코드, 회사명, 최근 날짜 YYYY-MM-DD)]"""
    out, seen = [], set()
    for m in ROW_RE.finditer(h):
        cid = m.group(1)
        if cid in seen:
            continue
        txt = _plain(m.group(2)[:3000])
        code = re.search(r"\(\s*\n*\s*([0-9][0-9A-Z]{3})\s*\n*\s*\)", txt)
        d = re.search(r"(20\d\d)/(\d\d)/(\d\d)", txt)
        name = next((ln.strip() for ln in txt.splitlines() if ln.strip() and not ln.strip().startswith("(")), "")
        if code:
            seen.add(cid)
            out.append((cid, code.group(1), name, f"{d.group(1)}-{d.group(2)}-{d.group(3)}" if d else ""))
    return out


def parse_company(h):
    """회사 페이지 HTML → [(글 번호, 개최일 YYYY-MM-DD 또는 '', 제목)] — 글 링크 주변 글자에서 '開催日: 2026.12.09'"""
    out, seen = [], set()
    for m in ART_RE.finditer(h):
        a = m.group(1)
        if a in seen:
            continue
        seen.add(a)
        st = h.find(">", m.end()) + 1   # 링크 태그 안(href=…) 글자는 빼고 그 뒤부터
        txt = _plain(h[st:st + 2500])
        d = re.search(r"開催日[:：]\s*(20\d\d)\.(\d\d)\.(\d\d)", txt)
        title = " ".join(ln.strip() for ln in txt.splitlines() if ln.strip() and "開催日" not in ln)[:160]
        out.append((a, f"{d.group(1)}-{d.group(2)}-{d.group(3)}" if d else "", title))
    return out


def article_text(h):
    """글 HTML → 본문(제목~'この企業のログ一覧' 앞). 잠긴 구간 안내 폼 글자는 뺀다"""
    t = _plain(h)
    a = t.find("開催日")
    b = t.find("この企業のログ一覧")
    body = t[a if a >= 0 else 0: b if b > 0 else len(t)]
    body = re.sub(r"(会員登録|Googleで登録|メールアドレスで登録|利用規約に同意)[^\n]*", "", body)
    return re.sub(r"\n{3,}", "\n\n", body).strip()


def tracked():
    """종목코드 → 치입 id. 일본 감시(jp_watch) + 감시 목록·알파·포트폴리오에 있는 jp- 종목"""
    out = {}
    for c in (common.load_yaml("config/jp_watch.yaml") or {}).get("companies") or []:
        if c.get("code"):
            out[str(c["code"])] = c["id"]
    for path in ("config/valuation.yaml", "config/earnings_watch.yaml"):
        y = common.load_yaml(path) or {}
        for u in (y.get("universe") or []) + (y.get("extra") or []):
            code = str(u.get("code") or "")
            if code.endswith((".T", ".TSE", ".JP")) or (u.get("region") == "JP" and code[:4].isalnum()):
                out.setdefault(code.split(".")[0], u["id"])
    try:
        rows = json.loads((common.ROOT / "knowledge" / "models" / "alpha" / "latest.json").read_text(encoding="utf-8")).get("rows") or {}
        for k in rows:
            if k.startswith("jp-"):
                out.setdefault(k[3:].upper(), k)
    except (OSError, ValueError):
        pass
    jp = set()
    g = common.ROOT / "knowledge" / "models" / "universe" / "global.csv"
    if g.exists():
        with g.open(encoding="utf-8", newline="") as fh:
            jp = {r["code"].upper() for r in csv.DictReader(fh) if r["market"] == "jp"}
    for k in ((common.load_yaml("config/company_lines.yaml") or {}).get("lines") or common.load_yaml("config/company_lines.yaml") or {}):
        if isinstance(k, str) and k.upper() in jp:   # 기업 설명 1줄이 있는 일본 종목(다룬 적 있는 종목 — ANYCOLOR 5032 등)
            out.setdefault(k.upper(), f"jp-{k.lower()}")
    for h in (common.load_yaml("config/portfolio.yaml") or {}).get("holdings") or []:
        if str(h.get("id", "")).startswith("jp-") or str(h.get("ticker", "")).endswith(".T"):
            out.setdefault(str(h.get("ticker") or h["id"][3:]).split(".")[0].upper(), h["id"])
    return out


def poll(dry=False, get=None):
    get = get or login_fetch.get
    st = common.load_state("logmi_qa", {"seen": [], "ids": {}, "last_index": None})
    now = common.now_kst()
    track = tracked()
    first = not st.get("last_index")
    cut_idx = st.get("last_index") or (now.date() - timedelta(days=3)).isoformat()
    hot = []
    for p in range(1, PAGES + 1):
        h, _ = get(f"{BASE}/companies" + (f"?page={p}" if p > 1 else ""))
        rows = parse_index(h)
        for cid, code, name, d in rows:
            st["ids"][code] = cid
            if code in track and d and d >= cut_idx:
                hot.append((cid, code, name, d))
        if not rows or all(d and d < cut_idx for _, _, _, d in rows):
            break
    items, n = [], 0
    seen = set(st.get("seen") or [])
    for cid, code, name, d in hot:
        h, _ = get(f"{BASE}/companies/{cid}")
        for art, held, title in parse_company(h):
            if art in seen:
                continue
            if first or (held and held < (now.date() - timedelta(days=FRESH_DAYS)).isoformat()):
                seen.add(art)   # 기준선·오래된 글은 본 것으로만
                continue
            if n >= MAX_ART:
                break
            url = f"{BASE}/articles/{art}"
            ah, info = get(url)
            n += 1
            text = article_text(ah)
            seen.add(art)
            if dry:
                print(code, track[code], art, held, info, len(text), title[:60])
                continue
            from pollers.jp_ir_qa import save_text
            path = save_text(track[code], url, text)
            qa = bool(re.search(r"質疑応答|質問者", text))
            partial = info["locked"]
            items.append(common.make_item(
                SRC, hashlib.sha1(url.encode()).hexdigest()[:16], url, f"{name}（{code}）ログミー 書き起こし: {title[:80]}",
                f"{held}T00:00:00+09:00" if held else common.iso(now), "IR 질의응답", "ja",
                f"글자 {len(text)} · 로컬 {path.name}" + (" · 잠긴 구간 미수집(로그인 필요 — py radar/login_fetch.py --set logmi)" if partial else ""),
                extra={"entities_matched": [track[code]], "local_text": (path.relative_to(common.ROOT) if path.is_relative_to(common.ROOT) else path).as_posix(), "chars": len(text), "publisher": name,
                       "source_class": "IR 질의응답", "tier": "Q&A(로그미)" if qa else "전문(로그미)", "grade": "C", "lang": "ja",
                       "doc_date": held or None, "partial": partial}))
    st["seen"] = sorted(seen)[-3000:]
    st["last_index"] = now.date().isoformat()
    if not dry:
        common.save_state("logmi_qa", st)
    print(f"로그미: 추적 {len(track)}종목 · 새 날짜 회사 {len(hot)} · 글 {n}건" + (" (기준선)" if first else ""))
    return items


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    r = poll(dry="--dry" in argv)
    print(len(r), "건")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
