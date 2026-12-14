"""Chiip IB Digest — 노션 IB Report에 새 PDF가 올라오면 가치가 높은 몇 건을 골라 요약을 텔레그램으로 (마스터 지시 2026-11-08
"IB Report에 새로운 PDF 파일이 올라오면 스스로 판단하기에 밸류가 높은 리포트 몇 개를 직접 선정하고 이 리포트들을 요약해 텔레그램 피드로 전달")

결정론: 새 IB PDF(knowledge/notion/library.csv, radar/notion_library.py가 30분마다 색인·텍스트 추출)를 찾고 1차 점수(prescore)를 매긴다. 고르기·요약은 모델(Pulse 2-6).
  prescore = 감시 종목 주 대상 3 / 업종·테마 연결 2 + 문서 유형(개시·등급 변경·목표가 변경·입문서·심층 2, 실적 첫인상 1) + 분량(4만 자 이상 1) + 증권사 확인 0.5
+ 2026-11-12 마스터 지시 "IB Report에 새로 올라오는 pdf 중에 하나 골라 풀이할 때 해석본 한 개만 보내라. 하나의 리포트를 갖고 여러 차례
  보내던데 그러지 말라 … 대신 한 번 해석할 때 상세하게 풀이하라": 회차당 1건만, 같은 리포트는 한 번만(같은 PDF를 두 번 올려 id가 둘이어도
  파일 이름 열쇠로 막는다 — 11/12 Top of Mind 중복 발송), 해석은 결론·핵심 주장·근거 숫자·논리·시장 기대와 차이·약한 고리·다음 확인으로 상세하게.
발송 양식은 이 스크립트가 고정한다(--send). 요약은 자기 말로만(원문 문장·도표 복제 금지 — notion_library --digest가 겹침을 거절), 마스터 개인 봇만.
사용: py radar/ib_digest_feed.py --status             # 새 IB PDF 후보(prescore 순)
+ 2026-12-05 마스터 지시 "내가 Notion의 IB Report 페이지에 pdf 업로드 파일을 업로드하는 즉시 산업 & 기업 관련 리포트는 모두 풀이하고 해설해 텔레그램 피드로 공유하라. 제목에 리포트 발행 날짜도 명시하라(pdf 내용 안에 있는 일자로)":
  매크로는 다시 빼고(본 것으로 표시) 산업·기업 PDF는 하루 상한 없이 전부, 제목 `증권사 - 업종/회사 - 리포트 제목 (YYYY-MM-DD 발행)` — 날짜는 PDF 본문 일자.
      py radar/ib_digest_feed.py --send <json 파일>    # [{id, title, date, why, conclusion, claims[3~6], numbers[2~6], logic, gap, weak, next}] 1건 → 텔레그램 1통
      py radar/ib_digest_feed.py --done <id> [<id> ...]   # 본 자료 표시(보낸 것·안 고른 것 모두)
"""
import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

STATE = "ib_digest_feed"
TYPE_HI = re.compile(r"Initiat|Upgrade|Downgrade|Raise|Cut|Primer|Deep ?Dive|Black ?Book|Outlook|Model|Forecast|개시|상향|하향|입문", re.I)
TYPE_MID = re.compile(r"First ?Take|Earnings|Review|Q[1-4]|[1-4]Q", re.I)
MAX_PICK = 1      # 한 통에 리포트 1건(2026-11-12 마스터 지시 — 같은 리포트를 여러 통으로 나누지 않는다)
MAX_SEND = 15     # 회차당 통수 — 15통(2026-12-12 마스터 재지시 "기존보다 1.5배", 10→15). 전 — 20통(2026-12-11 "2배"). 전 — 10통(2026-12-05 마스터 지시 "회차당 1건만 고른다 — 이 조건을 회차당 10건으로 상한을 올리겠다. 주말과 주중 Pulse에 모두 적용"). 전: 3 — 고르지 않고 매크로 외 전건을 차례로(2026-11-18 마스터 지시), 남은 것은 다음 회차
# 매크로(금리·환율·경제·전략·자산배분·원자재 시황) 자료는 해설하지 않는다(2026-11-18 마스터 지시 "매크로 외 산업 및 기업 관련 pdf는 읽도록").
# 파일 이름으로 가른다 — 애매하면 산업·기업 쪽으로 둔다(놓치는 쪽보다 한 통 더 보내는 쪽).
# 2026-12-15: 'for Rates'(번스타인 미국 트럭 운임)·'Precious Metals & Mining'(씨티 귀금속·광업 업종)은 산업 리포트 — 매크로로 빠지던 것을 바로잡았다
MACRO = re.compile(r"(?<!for )(?<!Freight )(?<!Spot )(?<!Charter )Rates|\bFX\b|Macro|Economics? (Outlook|Indicators|Analyst)|Economics 20|Treasur|Fixed Income|Strategy|Equity Outlook|Global Outlook|"
                   r"Market Review|Week Ahead|Inflation|Indicators|Kickstart|HY and Leveraged|Precious Metals(?! & Mining)|Oil 2027|Iron Ore|USD-CNY|CTA.Report|"
                   r"China Insights|Chart of the Week|Volatility|^Barclays - 2027 Outlook|EM Equity", re.I)


def is_macro(name):
    return bool(MACRO.search(str(name or "").replace("_", " ")))
MSG_MAX = 3800    # 텔레그램 한 통(4,096자) 안
DAILY_MAX = 999   # 하루 상한 없음 — 올리는 즉시 전부(2026-12-05 마스터 지시, 2026-12-13 재확인 "새 PDF는 올라온 지 하루 안에 모두 — 한도 때문에 다음 날로 밀리면 안 된다"). 전 이력: 11-23 10건 → 11-28 15건


def report_key(name):
    """같은 리포트 판별 열쇠 — 확장자·기호·공백을 걷어낸 파일 이름(같은 PDF를 두 번 올리면 id만 다르다)"""
    return re.sub(r"[\W_]+", "", re.sub(r"\.pdf$", "", str(name or ""), flags=re.I).lower())


FRESH_DAYS = 1    # 오늘·어제 올린 PDF만 해설한다(2026-12-15 마스터 지시 "실시간으로 해설해 올리도록 하라. 과거에 밀린 리포트 올리는 건 그만둬라").
#                   그보다 먼저 올린 미발송분(12/05·12/08·12/11 일괄 업로드 대기 약 250건)은 대기열에서 뺀다 — 보내지 않는다


def fresh_cut(today=None):
    from datetime import timedelta
    return ((today or common.now_kst().date()) - timedelta(days=FRESH_DAYS)).isoformat()


def candidates(rows=None, st=None, cfg=None, today=None):
    import notion_library as NL
    rows = rows if rows is not None else NL.read()
    cfg = cfg or NL.config()
    st = st if st is not None else common.load_state(STATE, {})
    if "baseline" not in st:   # 처음 실행: 지금까지 쌓인 자료는 기준선(새 PDF만 보낸다)
        return [], {"baseline": sorted(r["id"] for r in rows if r["cls"] == "IB 리포트"), "done": []}
    seen = set(st["baseline"]) | set(st.get("done") or [])
    sent_keys = set(st.get("sent_keys") or [])
    out, keys = [], set()
    themes = None
    cut = fresh_cut(today)
    for r in rows:
        if r["cls"] != "IB 리포트" or r["id"] in seen or r["status"] not in ("text", "digest", "image"):
            continue
        if r.get("added") and r["added"][:10] < cut:   # 밀린 대기분은 보내지 않는다(2026-12-15)
            continue
        k = report_key(r["name"])
        if k in sent_keys or k in keys:   # 이미 보낸 리포트·이번 목록 안의 중복 사본
            continue
        keys.add(k)
        name = r["name"].replace("_", " ")
        s, why = 0.0, []
        if r["entities"]:
            s += 3
            why.append("감시 종목 주 대상")
        else:
            if themes is None:
                themes = cfg.get("themes") or []
            if any(any(re.search(m, name, re.I) for m in t["match"]) for t in themes):
                s += 2
                why.append("업종·테마(세부 산업 연결)")
        if TYPE_HI.search(name):
            s += 2
            why.append("개시·등급/목표가 변경·입문서·전망")
        elif TYPE_MID.search(name):
            s += 1
            why.append("실적 리뷰")
        if int(r.get("chars") or 0) >= 40000:
            s += 1
            why.append("심층 분량")
        if r.get("broker") and r["broker"] != "미확인":
            s += 0.5
        out.append({"id": r["id"], "name": r["name"], "broker": r.get("broker"), "doc_date": r.get("doc_date"), "entities": r["entities"],
                    "chars": int(r.get("chars") or 0), "prescore": s, "why": why, "text": f"radar/inbox/notion_files/{r['id']}.txt", "digest": r["status"] == "digest",
                    "scanned": r["status"] == "image", "macro": is_macro(r["name"]), "added": r.get("added") or ""})   # scanned = 이미지 PDF → --pages로 페이지를 그림으로 읽는다
    # 새로 올린 것부터(2026-12-12 마스터 지시 "IB Report pdf를 너무 늦게 읽는다") — 올린 날짜 최신순, 같은 날 안에서 점수순.
    # 점수순만 쓰면 12/11에 올린 642건 뒤에 방금 올린 PDF가 줄을 섰다
    return sorted(out, key=lambda x: (x["added"], x["prescore"]), reverse=True), st


def status(now=None):
    """Pulse 관문 — 새 IB PDF가 있으면 due"""
    try:
        cands, st = candidates()
    except Exception as e:
        return {"due": False, "error": type(e).__name__}
    if "done" in st and "baseline" in st and not common.load_state(STATE, {}).get("baseline"):
        common.save_state(STATE, st)   # 첫 기준선 저장
    macro = [c["id"] for c in cands if c["macro"]]   # 산업·기업만(2026-12-05 마스터 지시 — 11-28 "모든 pdf"를 대신한다). 매크로는 본 것으로 표시
    if macro and st.get("baseline"):
        done(macro)
        cands = [c for c in cands if not c["macro"]]
    left = left_today()
    cands = cands[:left]
    return {"due": bool(cands), "left_today": left, "n": len(cands), "skipped_macro": len(macro),
            "top": [{k: c[k] for k in ("id", "name", "broker", "doc_date", "entities", "prescore", "why", "text", "scanned")} for c in cands[:MAX_SEND]],
            "max_send": min(MAX_SEND, left), "worker_ok": _worker_ok()}


def _worker_ok():
    """전용 작업자(radar/ib_digest_worker.py)가 최근 30분 안에 돌았으면 Pulse 2-6은 건너뛴다(2026-12-12)"""
    try:
        import ib_digest_worker
        return ib_digest_worker.recent(30)
    except Exception:
        return False


def left_today(now=None):
    st = common.load_state(STATE, {})
    day = (now or common.now_kst()).date().isoformat()
    return max(0, DAILY_MAX - int((st.get("daily") or {}).get(day, 0)))


def message(picks, rows=None):
    import notion_library as NL
    rows = {r["id"]: r for r in (rows if rows is not None else NL.read())}
    p = picks[0]
    r = rows.get(p["id"]) or {}
    title = str(p.get("title") or "").strip() or re.sub(r"\.pdf$", "", str(r.get("name") or p["id"])).replace("_", " ")
    date = str(p.get("date") or r.get("doc_date") or "").strip()
    # 양식(2026-12-05 마스터 지시): 제목 `증권사 - 업종/회사 - 리포트 제목 (발행일)`, ■ 머리 다음 줄에 본문, 주장·숫자는 줄마다 빈 줄
    L = ["[Chiip IB Digest]", f"{title[:150]}" + (f" ({date} 발행)" if date else ""), "",
         "■결론", p["conclusion"], "", "■왜 골랐나", p["why"], "", "■핵심 주장"]
    for x in p["claims"]:
        L += ["", f"• {x}"]
    L += ["", "■근거 숫자"]
    for x in p["numbers"]:
        L += ["", f"• {x}"]
    L += ["", "■논리", p["logic"], "", "■시장 기대", p["gap"], "", "■약한 고리", p["weak"], "", "■다음 확인", p["next"]]
    return "\n".join(L)


READ_MIN = 90   # 읽기 기록 유효 시간(분)


def mark_read(i):
    """--read: 이 PDF 한 건을 처음부터 끝까지 연다(본문 전체 출력, 이미지 PDF는 페이지 PNG 목록) — 읽은 시각을 남긴다
    (2026-12-08 마스터 지시 "IB Report 페이지에 pdf를 읽을 때 하나씩 읽고 다뤄서 텔레그램 피드로 제공하라")"""
    f = common.ROOT / "radar" / "inbox" / "notion_files" / f"{i}.txt"
    t = f.read_text(encoding="utf-8", errors="ignore") if f.exists() else ""
    out = t
    if len(t.strip()) < 300:   # 이미지 PDF
        import channel_check_feed
        out = "이미지 PDF — 아래 페이지 PNG를 모두 그림으로 읽는다" + chr(10) + chr(10).join(channel_check_feed.pages(i))
    st = common.load_state(STATE, {})
    st.setdefault("read", {})[i] = common.iso(common.now_kst())
    common.save_state(STATE, st)
    return out


def _read_ok(i):
    at = (common.load_state(STATE, {}).get("read") or {}).get(i)
    if not at:
        return False
    from datetime import datetime
    return (common.now_kst() - datetime.fromisoformat(at)).total_seconds() <= READ_MIN * 60


def check(picks, rows=None, need_read=True):
    bad = []
    for p in picks:   # 한 건씩 읽고 다룬다 — 이 PDF를 --read로 열지 않았으면 쓰지 않는다(2026-12-08)
        if need_read and p.get("id") and not _read_ok(p["id"]):
            bad.append(f"{p['id']}: 먼저 `--read {p['id']}`로 이 PDF 전체를 읽는다(한 건씩, {READ_MIN}분 안)")
    if len(picks) != MAX_PICK:
        bad.append(f"한 통에 리포트 {len(picks)}건 — {MAX_PICK}건만(2026-11-12 마스터 지시)")
    for p in picks:
        miss = [k for k in ("title", "date", "why", "conclusion", "logic", "gap", "weak", "next") if not str(p.get(k) or "").strip()]
        if p.get("date") and not re.fullmatch(r"20\d\d-\d\d-\d\d", str(p["date"])):
            bad.append(f"{p.get('id')}: date는 PDF 본문 발행일 YYYY-MM-DD")
        elif p.get("date") and not date_in_text(p["id"], p["date"]):
            bad.append(f"{p.get('id')}: 발행일 {p['date']}이 PDF 본문에 없음(본문 일자로)")
        if miss:
            bad.append(f"{p.get('id')}: {', '.join(miss)} 없음")
        if not 3 <= len(p.get("claims") or []) <= 6:
            bad.append(f"{p.get('id')}: 핵심 주장 3~6개")
        if not 2 <= len(p.get("numbers") or []) <= 6:
            bad.append(f"{p.get('id')}: 근거 숫자 2~6개")
        if any(len(x) > 260 for x in (p.get("claims") or []) + (p.get("numbers") or [])):
            bad.append(f"{p.get('id')}: 항목은 260자 안")
        c = p.get("company")
        if c is not None and (not isinstance(c, dict) or not str(c.get("name") or "").strip() or not str(c.get("ticker") or "").strip()
                              or str(c.get("market") or "").lower() not in ("us", "jp", "kr", "tw", "hk", "eu", "uk", "cn", "기타")):
            bad.append(f"{p.get('id')}: company는 {{name, ticker(모르면 '미확인'), market(us|jp|kr|tw|hk|eu|uk|cn|기타), kind, rating, target}}")
        if re.search(r"(사라|팔아라|매수하라|매도하라|비중 확대|비중 축소)", json.dumps({k: v for k, v in p.items() if k != "company"}, ensure_ascii=False)):
            bad.append(f"{p.get('id')}: 매매 지시 표현")
    if not bad:
        n = len(message(picks, rows))
        if n > MSG_MAX:
            bad.append(f"해석본 {n}자 — 한 통 {MSG_MAX}자 안으로")
    return bad


MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]


def date_in_text(i, date):
    """발행일이 PDF 본문에 있나(2026-12-05 마스터 지시 'pdf 내용 안에 있는 일자로'). 본문이 없거나 이미지 PDF면 통과"""
    f = common.ROOT / "radar" / "inbox" / "notion_files" / f"{i}.txt"
    try:
        t = f.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return True
    if len(t) < 300:
        return True
    y, m, d = (int(x) for x in date.split("-"))
    M, Mb = MONTHS[m - 1], MONTHS[m - 1][:3]
    pats = [rf"{y}-0?{m}-0?{d}\b", rf"{y}\s*[./]\s*0?{m}\s*[./]\s*0?{d}\b", rf"\b0?{m}/0?{d}/(?:{y}|{y % 100})\b", rf"\b0?{d}/0?{m}/{y}\b",
            rf"\b(?:{M}|{Mb})\.?\s+0?{d}(?:st|nd|rd|th)?,?\s+{y}", rf"\b0?{d}(?:st|nd|rd|th)?\s+(?:{M}|{Mb})\.?,?\s+{y}",
            rf"{y}\s*년\s*0?{m}\s*월\s*0?{d}\s*일", rf"{y}年\s*0?{m}月\s*0?{d}日", rf"\b{y}{m:02d}{d:02d}\b", rf"\b{y % 100}{m:02d}{d:02d}\b"]
    return any(re.search(x, t, re.I) for x in pats)


def already_sent(picks, rows=None):
    """이미 보낸 PDF(같은 id이거나 같은 파일 이름 열쇠)인가 — --send 직전 확인"""
    st = common.load_state(STATE, {})
    keys = set(st.get("sent_keys") or [])
    import notion_library as NL
    names = {r["id"]: r["name"] for r in (rows if rows is not None else NL.read())}
    return [p["id"] for p in picks if report_key(names.get(p.get("id"), "")) in keys and report_key(names.get(p.get("id"), ""))]


def done(ids, sent=False, rows=None):
    """본 자료 표시. 보낸 리포트는 이름 열쇠도 남겨 같은 PDF의 다른 사본까지 막는다"""
    st = common.load_state(STATE, {})
    ids = set(ids)
    if sent:
        import notion_library as NL
        rows = rows if rows is not None else NL.read()
        names = {r["id"]: r["name"] for r in rows}
        keys = {report_key(names.get(i, "")) for i in ids} - {""}
        st["sent_keys"] = sorted(set(st.get("sent_keys") or []) | keys)
        ids |= {r["id"] for r in rows if report_key(r["name"]) in keys}
    if sent:   # 하루 상한 집계(보낸 리포트 수)
        day = common.now_kst().date().isoformat()
        st["daily"] = {day: int((st.get("daily") or {}).get(day, 0)) + len(keys)}   # 오늘 것만 남긴다
    st["done"] = sorted(set(st.get("done") or []) | ids)
    common.save_state(STATE, st)


# ---------- IB 커버리지 → Analysis 후보(2026-12-13 마스터 지시) ----------
# "Notion의 IB Report에도 텐배거 리포트로 안 다룬 종목의 커버리지 리포트가 올라오면 텐배거 리포트로 쓰도록 시스템을 설계하라"
# 발송한 해설의 company 칸(작업자가 PDF를 읽고 채운다) 또는 결정론 예비 판정(주 대상 감시 종목 1개 + 파일 이름이 개시·등급·실적 리뷰 유형)
# → knowledge/models/tenbagger/ib_coverage_queue.csv. Analysis를 한 번도 쓰지 않은 종목만. pick_report.ib_cov_pick이 마스터 요청 다음 순서로 꺼낸다.
COV_Q = common.ROOT / "knowledge" / "models" / "tenbagger" / "ib_coverage_queue.csv"
COV_QF = ["added", "id", "name", "ticker", "market", "kind", "rating", "target", "broker", "doc_date", "file_id", "title", "status", "note"]


def _gid(ticker, market):
    """티커·시장 → 회사 id(글로벌 명부 → 감시 목록 → us-<티커>)"""
    t = str(ticker or "").strip().upper()
    m = str(market or "").strip().lower()
    if not t or t == "미확인":
        return None
    t = t.split(":")[-1].replace(" ", "")
    for k, v in ((((common.load_yaml("config/adr.yaml") or {}).get("adr")) or {}).items()):   # 미국 ADR → 감시 id(co-tsmc 등)
        if str(v.get("ticker") or "").upper() == t:
            return k
    if "." in t:   # 거래소 접미사 → 시장(2026-12-13 백필: GTK.NZ·ITX.MC가 us- id로 잡혔다)
        t, suf = t.split(".", 1)
        sm = {"T": "jp", "JP": "jp", "KS": "kr", "KQ": "kr", "TW": "tw", "TWO": "tw", "HK": "hk", "SS": "cn", "SZ": "cn",
              "PA": "eu", "FP": "eu", "BR": "eu", "MC": "eu", "AS": "eu", "NA": "eu", "DE": "eu", "GR": "eu", "MI": "eu", "IM": "eu", "L": "eu", "LN": "eu",
              "ST": "eu", "SS_": "eu", "HE": "eu", "CO": "eu", "VI": "eu", "LS": "eu", "IR": "eu", "SW": "other", "OL": "other", "AX": "other", "NZ": "other", "TO": "other"}.get(suf)
        m = m if m and m not in ("기타",) else (sm or "other")
    g = common.ROOT / "knowledge" / "models" / "universe" / "global.csv"
    if g.exists() and m in ("us", "jp", "kr", "tw", ""):
        with g.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                if r["code"].upper() == t and (not m or r["market"] == m):
                    return r["id"]
    for path in ("config/valuation.yaml", "config/earnings_watch.yaml"):
        y = common.load_yaml(path) or {}
        for u in (y.get("universe") or []) + (y.get("extra") or []):
            if str(u.get("code") or "").upper().split(".")[0] == t or str(u.get("sec_ticker") or "").upper() == t:
                return u["id"]
    if m in ("us", ""):
        return f"us-{t.lower()}"
    return f"{'eu' if m == 'uk' else m}-{t.lower()}"


def cov_load():
    if not COV_Q.exists():
        return []
    with COV_Q.open(encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def cov_register(picks, rows=None, today=None):
    import notion_library as NL
    sys.path.insert(0, str(common.ROOT / "scripts" / "tenbagger"))
    import pick_report
    rows = {r["id"]: r for r in (rows if rows is not None else NL.read())}
    ever = pick_report.ever_reported()
    q = cov_load()
    have = {x["id"] for x in q} | {x["ticker"].upper() for x in q if x.get("ticker")}
    today = today or common.now_kst().date().isoformat()
    added = []
    for p in picks:
        r = rows.get(p.get("id")) or {}
        c = p.get("company") or {}
        if not c:   # 예비 판정 — 해설 제목 '증권사 - 회사(티커) - 제목'에 티커가 하나이고 업종·시황·전망 묶음이 아닐 때만
            # (파일 이름의 감시 종목 매칭은 쓰지 않는다 — 2026-12-13 백필에서 '유럽 미디어 업종'→FIVE, '일일 시황'→아마존 오탐)
            t = str(p.get("title") or "")
            parts = [x.strip() for x in t.split(" - ")]
            tks = re.findall(r"\(([A-Z][A-Z0-9.]{0,9})\)", parts[1] if len(parts) > 1 else "")
            nm = re.sub(r"\(.*?\)", "", parts[1] if len(parts) > 1 else "").strip()
            group = re.search(r"^(미주|미국|유럽|아시아|중국|일본|한국|글로벌|신흥국|북미|남미|중동)\s|업종|시황|섹터|산업|증시|전망|지표|주간|지수| 등\b|등 |·|Daily|Morning", nm)
            if len(tks) == 1 and not group and not is_macro(r.get("name")):
                c = {"name": re.sub(r"\(.*?\)", "", parts[1]).strip(), "ticker": tks[0], "market": "", "kind": "제목 판정"}
        if not c:
            continue
        eid = c.get("id") or _gid(c.get("ticker"), c.get("market"))
        tk = str(c.get("ticker") or "").upper()
        if not eid or str(c.get("market") or "").lower() == "cn" or eid.startswith("cn-"):
            continue   # 티커 미확인·본토 A주(따라가지 않는다)
        if eid in ever or (tk and tk in ever) or eid in have or (tk and tk in have):
            continue   # 이미 Analysis로 다뤘거나 장부에 있다
        row = {"added": today, "id": eid, "name": c.get("name") or eid, "ticker": tk, "market": c.get("market") or "", "kind": c.get("kind") or "",
               "rating": c.get("rating") or "", "target": c.get("target") or "", "broker": r.get("broker") or "", "doc_date": p.get("date") or r.get("doc_date") or "",
               "file_id": p.get("id") or "", "title": str(p.get("title") or r.get("name") or "")[:160], "status": "pending", "note": ""}
        q.append(row)
        have |= {eid, tk}
        added.append(row)
    if added:
        COV_Q.parent.mkdir(parents=True, exist_ok=True)
        with COV_Q.open("w", encoding="utf-8", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=COV_QF)
            w.writeheader()
            for x in q:
                w.writerow({k: x.get(k, "") for k in COV_QF})
    return added


def cov_backfill():
    """이미 보낸 해설(ib_picks/*.json)에서 커버리지를 다시 찾아 장부에 넣는다 — 처음 한 번"""
    out = []
    for f in sorted((common.ROOT / "radar" / "inbox" / "ib_picks").glob("*.json")):
        try:
            picks = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        st = common.load_state(STATE, {})
        if all(p.get("id") in set(st.get("done") or []) for p in picks):
            out += cov_register(picks)
    return out


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] == ["--send"]:
        picks = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
        bad = check(picks)
        dup = already_sent(picks)
        if dup:   # 작업자와 Pulse 2-6이 같은 PDF를 동시에 잡아도 한 번만(2026-12-13 — 12-13 20:08 MU 1Q Preview 23초 간격 두 번)
            raise SystemExit("IB Digest 중복 — 이미 보낸 리포트: " + ", ".join(dup) + " (보내지 않았다)")
        if left_today() < len(picks):
            bad.append(f"오늘 리포트 {DAILY_MAX}건 상한 도달 — 다음 날(2026-11-23 마스터 지시)")
        if bad:
            raise SystemExit("IB Digest 관문 — " + " · ".join(bad))
        import notify
        ok = notify.send(message(picks), "P1")
        if ok:
            done([p["id"] for p in picks], sent=True)
            try:   # 단일 기업 커버리지 → Analysis 후보 장부(2026-12-13 마스터 지시)
                for x in cov_register(picks):
                    print(f"[IB Digest] Analysis 후보 등록 — {x['name']} ({x['ticker']}) · {x['id']}")
            except Exception as exc:
                print(f"[IB Digest] Analysis 후보 등록 실패: {type(exc).__name__}: {exc}")
        print("[IB Digest] 발송" if ok else "[IB Digest] 발송 실패")
        return 0
    if argv[:1] == ["--check"]:   # 보내지 않고 관문만(해설 문안 검사)
        bad = check(json.loads(Path(argv[1]).read_text(encoding="utf-8")))
        print("통과" if not bad else "고칠 것: " + " · ".join(bad))
        return 1 if bad else 0
    if argv[:1] == ["--read"]:   # 한 건 전체 읽기(2026-12-08)
        print(mark_read(argv[1]))
        return 0
    if argv[:1] == ["--pages"]:   # 이미지 PDF 페이지 PNG(git 제외 폴더)
        import channel_check_feed
        print("\n".join(channel_check_feed.pages(argv[1])))
        return 0
    if argv[:1] == ["--cov-backfill"]:
        for x in cov_backfill():
            print(f"{x['id']} {x['name']} {x['ticker']} · {x['title'][:60]}")
        return 0
    if argv[:1] == ["--done"]:
        done(argv[1:])
        print(f"[IB Digest] {len(argv) - 1}건 표시")
        return 0
    print(json.dumps(status(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
