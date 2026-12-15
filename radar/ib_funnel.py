"""Chiip IB식 발굴 깔때기 — Pulse 신규 발굴 하루 20종목의 단계 관문 (마스터 지시 2026-12-15
"종목 발굴 알고리즘을 IB 리서치 하우스의 접근 방식과 사고 논리, 의사결정 체제를 참조해 고도화하라. 지금 알고리즘보다 더 세분화해라", ADR-055)

2026-12-13 판(radar/daily_new.py ranked·pick)은 '사건이 있나 + 원천 가중치 하나'였다. 12/7~12/14 할당 160종목 중 알파 5.0 이상은 8종목(5%)
— 원천별로 조용한 매집 19%(5/26)·명부 순환 3%(3/112)·일반 8-K 0%(0/17). 단서 장부(leads.csv)·섹터 순환·병목 스크린 파일은 id 칸이 없어
한 번도 읽히지 않았다. 그래서 IB 리서치 하우스의 아이디어 파이프라인으로 나눈다:
  ① 소싱(idea sourcing) — 아이디어 계열 9개(사건·추정/의견·수급·특수 상황·정량·탑다운/리드어크로스·관심·촉매 일정·명부 순환) × 유형 22개.
     원천마다 강도(0~10)·날짜·계열별 반감기. 리드어크로스(같은 세부 산업 대장주 실적 → 아직 안 본 동종사)를 새로 둔다.
  ② 유니버스·투자 가능성 관문(coverage universe) — 상장·모델 적합(스팩·리츠·은행 지주·우선주·신탁 제외)·시가총액·거래대금·주가(미국은 Finnhub 무료 지표).
  ③ 적신호 — 희석(8-K 3.02 미등록 증권 발행·증자 설명서)·상장폐지 통지·파산·재무제표 신뢰 불가·역분할은 탈락, 그 밖(추격 급등·역성장 적자·고부채)은 감점.
  ④ 분류 심사표(triage) — 6문(무엇이 바뀌었나·왜 지금·무엇이 반영됐나·사업의 질·정보 우위·누가 확인하나) × 10항목. 빈칸은 None(지어 채우지 않는다),
     핵심 빈칸이 2개를 넘으면 점수 상한 5.9.
  ⑤ 확신 등급 — H(확신)·C(표준)·X(탐색) + 사전 확률 P(알파 ≥ 5.0)(미보정 — 성적표가 보정한다).
  ⑥ 위원회 규칙(slate) — 시장 할당(config quota) 안에서 등급순, 섹터 상한·계열 쏠림 상한·초소형 상한·탐색 몫(새 채널 적중률을 배우는 자리).
  ⑦ 아이디어 장부 — 종목마다 피치 카드(바뀐 것·왜 지금·반영된 것·위험), 기각 장부(무엇을 왜 안 골랐나 — 후회 측정).
  ⑧ 성적표 — 유형·계열·섹터·등급별 알파 5.0 이상 비율(베타 축소)·브라이어 점수 → 사전값(funnel_priors.json, 7일마다 갱신).
점수는 발굴 순서용 판단 보조다 — 매수 권유가 아니다.
사용: py radar/ib_funnel.py --dry [--n 20]     # 오늘 슬레이트 미리 보기(할당·기록 없음)
      py radar/ib_funnel.py --prefetch          # 미국 상위 후보 Finnhub 무료 지표 미리 받기(시간 예산 안)
      py radar/ib_funnel.py --attrib [--write]  # 성적표(유형·계열·섹터·등급), --write면 사전값 파일 갱신
      py radar/ib_funnel.py --card <id>         # 한 종목 심사표
"""
import csv
import json
import math
import random
import re
import sys
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402
import daily_new as dn  # noqa: E402

ROOT = common.ROOT
DISC = ROOT / "knowledge" / "models" / "discovery"
CARDS = DISC / "daily_new_cards.jsonl"
REJECTS = DISC / "daily_new_rejects.jsonl"
PRIORS = DISC / "funnel_priors.json"
TRIAGE = ROOT / "radar" / "inbox" / "fund_free" / "triage"   # git 제외 — 개인·내부 사용, 재배포하지 않는다
OUTD = ROOT / "outputs" / "discovery"
PARTS = ["metric", "recommendation", "surprise", "profile2"]   # Finnhub 무료 4회/종목(분당 55회 상한은 market_data가 지킨다)

FAMILIES = {"EVT": "사건", "REV": "추정·의견", "FLOW": "수급·포지셔닝", "SPEC": "특수 상황", "QNT": "정량 스크린",
            "TOP": "탑다운·리드어크로스", "ATT": "관심·가격 이상", "CAL": "촉매 일정", "FILL": "명부 순환"}
TYPES = {   # 유형: (계열, 이름, 기본 강도 0~10 — 사전값, 등록부 prm-funnel-type-strength)
    "E1": ("EVT", "실적·가이던스", 7.0), "E2": ("EVT", "기업 행동(M&A·분할·구조조정)", 6.5), "E3": ("EVT", "수주·계약·제휴", 5.0),
    "E4": ("EVT", "콘퍼런스·투자자의 날", 5.0), "E5": ("EVT", "경영진 변동", 3.5), "E0": ("EVT", "기타 공시·보도", 3.0),
    "R1": ("REV", "IB 등급·목표가 변경", 6.5), "R2": ("REV", "추천 분포 상향", 6.0),
    "F1": ("FLOW", "내부자 매수 군집", 6.5), "F2": ("FLOW", "행동주의 지분", 6.5), "F3": ("FLOW", "구루 13F", 6.0), "F4": ("FLOW", "조용한 매집", 6.0),
    "S1": ("SPEC", "특수 상황(공개매수·분할·소각)", 6.0),
    "Q1": ("QNT", "섹터 순환 스크린", 5.5), "Q2": ("QNT", "병목 공급사 스크린", 6.0), "Q3": ("QNT", "저관심·정량 복합", 6.0),
    "T1": ("TOP", "리드어크로스(같은 세부 산업 대장주 실적)", 5.0), "T2": ("TOP", "국장 테마", 4.0),
    "A1": ("ATT", "주목 감지(거래량·뉴스)", 4.0), "A2": ("ATT", "리테일 관심", 3.0),
    "C1": ("CAL", "실적 임박", 4.0),
    "Z1": ("FILL", "명부 순환(탐색)", 1.0),
}
INDEPENDENT = ("EVT", "REV", "FLOW", "SPEC", "QNT", "TOP", "ATT")   # 수렴은 서로 다른 계열만 센다(같은 원출처 재인용은 독립이 아니다)
SUBS = ("delta", "timing", "expectations", "trend", "quality", "growth", "edge", "convergence", "sector", "investability", "track")
SUB_KO = {"delta": "변화", "timing": "시점", "expectations": "가치(반영도)", "trend": "추세", "quality": "사업의 질", "growth": "성장", "edge": "정보 우위",
          "convergence": "수렴", "sector": "섹터 기저율", "investability": "투자 가능성", "track": "원천 적중률"}
CORE = ("delta", "expectations", "quality", "growth", "investability")   # 핵심 빈칸 — max_missing을 넘으면 점수 상한

DEFAULT = {
    "event_days": 3, "lead_days": 45, "readacross_per_event": 3, "fill_pool": 400,
    "prefetch": {"from_hour": 6, "budget_s": 120, "ttl_days": 7, "top_k": 80, "calls_per_min": 48},
    "gate": {"mcap_min_usd": 3.0e8, "mcap_min_conv_usd": 1.0e8, "adv_min_usd": 1.0e6, "price_min": 2.0, "dilution_kill_below_usd": 1.0e9,
             "model_mismatch": True},
    "weights": {"delta": 0.13, "timing": 0.06, "expectations": 0.10, "trend": 0.08, "quality": 0.10, "growth": 0.10, "edge": 0.07, "convergence": 0.10,
                "sector": 0.10, "investability": 0.06, "track": 0.10},
    "missing_cap": {"max_missing": 2, "cap": 5.9},
    "tiers": {"high": 7.0, "core": 5.0, "high_min_families": 2, "high_min_delta": 6.0, "high_max_penalty": 0.5},
    "slate": {"per_sector_max": 4, "family_max_share": 0.6, "micro_max": 4, "micro_usd": 1.0e9, "explore_slots": 3, "explore_min_samples": 30},
    "prior": {"p0": 0.08, "k_type": 20, "k_sector": 10, "logit_slope": 0.9, "logit_center": 5.0, "refresh_days": 7},
    "half_life_days": {"EVT": 3, "REV": 5, "ATT": 2, "TOP": 3, "FLOW": 21, "SPEC": 30, "QNT": 14, "CAL": 30, "FILL": 3650},
}
FLOOR = {"FLOW": 0.35, "SPEC": 0.35, "QNT": 0.35, "FILL": 1.0}   # 구조 신호는 오래가도 바닥을 둔다

KILL_RX = (r"증권 발행|미등록 증권|상장 ?폐지|delist|deficiency notice|파산|chapter 11|bankrupt|going concern|계속기업|재무제표 신뢰|non-reliance|"
           r"restat|역분할|reverse (stock )?split|주식 ?병합")
SOFT_RX = [(r"계약 해지", 0.5, "계약 해지 공시"), (r"손상", 0.5, "손상 인식"), (r"투자설명서 보충\(증자|증자", 1.0, "증자 설명서"),
           (r"일괄신고", 0.5, "일괄신고서(향후 증자 여력)"), (r"\bATM\b|at-the-market", 1.0, "시장가 분할 증자(ATM)"),
           (r"registered direct|private placement|사모", 1.0, "사모·직접 공모")]


def fcfg():
    c = dn.cfg().get("funnel") or {}
    out = {k: ({**v, **(c.get(k) or {})} if isinstance(v, dict) else c.get(k, v)) for k, v in DEFAULT.items()}
    out["enabled"] = bool(c.get("enabled", False))
    return out


def lin(x, x0, y0, x1, y1):
    if x is None:
        return None
    t = max(0.0, min(1.0, (x - x0) / (x1 - x0)))
    return y0 + (y1 - y0) * t


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def _d(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def _jl(p):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


# ---------- 식별자 ----------
_IDX = None


def _index():
    """(시장, 코드) → id · '시장:티커' → co- id(감시 목록 id가 있으면 그쪽을 쓴다)"""
    global _IDX
    if _IDX is None:
        mk, co, nm = {}, {}, {}
        g = ROOT / "knowledge" / "models" / "universe" / "global.csv"
        if g.exists():
            with g.open(encoding="utf-8", newline="") as fh:
                for r in csv.DictReader(fh):
                    mk[(r["market"], r["code"].upper())] = r["id"]
                    if r.get("name") or r.get("name_local"):
                        nm[r["id"]] = r.get("name_local") if r["market"] in ("kr", "jp") and r.get("name_local") else r.get("name") or r.get("name_local")
        dn.ticker("x")
        for i, t in (dn._TK or {}).items():
            if i.startswith("co-") and ":" in t:
                co.setdefault(t, i)
        _IDX = (mk, co, nm)
    return _IDX


def _idlike(s):
    return not s or bool(re.fullmatch(r"[a-z]{2,5}-[\w.\-]+", str(s)))


def name_of(i, fallback=None):
    """이름이 id 꼴이면 글로벌 명부 이름으로"""
    if fallback and not _idlike(fallback):
        return fallback
    return _index()[2].get(i) or fallback or i


def to_id(market, code):
    m, c = str(market or "").lower(), str(code or "").upper().strip()
    if ":" in c:
        c = c.split(":")[-1]
    if not c:
        return None
    mk, co, _nm = _index()
    if f"{m}:{c}" in co:
        return co[f"{m}:{c}"]
    if (m, c) in mk:
        return mk[(m, c)]
    if m == "us" and re.fullmatch(r"[A-Z]{1,5}", c):
        return "us-" + c.lower()
    return None


def us_code(i):
    t = dn.ticker(i)
    return t.split(":", 1)[1] if t.startswith("us:") else None


# ---------- 섹터 ----------
_TAGS = None
_GICS = None


def _tags():
    global _TAGS
    if _TAGS is None:
        d = _jl(ROOT / "knowledge" / "models" / "sectors" / "tags.json") or {}
        _TAGS = (d.get("by_id") or {}, d.get("by_ticker") or {}, set(d.get("ai_chain") or []))
    return _TAGS


def _gics():
    """미국 티커 → GICS 세부 산업, 세부 산업 → 구성 티커(시가총액 큰 순) — config/industry_taxonomy.yaml members"""
    global _GICS
    if _GICS is None:
        t2s, s2t = {}, {}
        for sub, v in ((common.load_yaml("config/industry_taxonomy.yaml") or {}).get("members") or {}).items():
            tks = [str(x).upper() for x in (v or {}).get("fiscal") or []]
            s2t[sub] = tks
            for tk in tks:
                t2s.setdefault(tk, sub)
        _GICS = (t2s, s2t)
    return _GICS


FH_SECTOR = {   # Finnhub 산업 → 섹터 지도 키(기저율을 빌려 쓰려고). 넓은 묶음(Technology 등)은 일부러 비운다 — 모르면 미확인
    "Semiconductors": "gics:Semiconductors", "Banking": "gics:Regional Banks", "Insurance": "gics:Property & Casualty Insurance",
    "Pharmaceuticals": "gics:Pharmaceuticals", "Biotechnology": "gics:Biotechnology", "Health Care": "gics:Health Care Equipment",
    "Life Sciences Tools & Services": "life_tools", "Real Estate": "real_estate", "Utilities": "utilities", "Energy": "energy",
    "Aerospace & Defense": "defense", "Machinery": "gics:Industrial Machinery & Supplies & Components",
    "Electrical Equipment": "gics:Electrical Components & Equipment", "Retail": "retail", "Hotels, Restaurants & Leisure": "cons_disc",
    "Media": "media_ent", "Communications": "comm", "Telecommunication": "comm", "Chemicals": "chemicals", "Metals & Mining": "materials",
    "Construction": "infra_build", "Building": "gics:Building Products", "Airlines": "airlines", "Auto Components": "autos", "Automobiles": "autos",
    "Logistics & Transportation": "industrials", "Marine": "shipping", "Financial Services": "financials", "Consumer products": "cons_disc",
    "Food Products": "cons_staples", "Beverages": "cons_staples", "Tobacco": "cons_staples", "Textiles, Apparel & Luxury Goods": "cons_disc",
    "Professional Services": "industrials", "Commercial Services & Supplies": "industrials", "Industrial Conglomerates": "industrials",
    "Trading Companies & Distributors": "industrials", "Packaging": "materials", "Paper & Forest": "materials", "Leisure Products": "cons_disc",
    "Diversified Consumer Services": "cons_disc", "Distributors": "industrials",
}


def sector_key(i, f=None):
    """섹터 지도(tags.json) → 섹터 순환 스크린 행의 group → GICS 세부 산업(industry_taxonomy) → Finnhub 산업 지도 → fh:<산업>"""
    by_id, by_t, _ai = _tags()
    if i in by_id:
        return by_id[i]
    code = (dn.ticker(i).split(":", 1) + [""])[1] if ":" in dn.ticker(i) else ""
    if code and code in by_t:
        return by_t[code]
    if f and f.get("group"):
        return f["group"]
    if code and code in _gics()[0]:
        return "gics:" + _gics()[0][code]
    if f and f.get("industry"):
        return FH_SECTOR.get(str(f["industry"])) or "fh:" + str(f["industry"])
    return None


def is_ai(sec):
    return bool(sec) and sec in _tags()[2]


# ---------- ① 소싱 ----------
ITEM_TYPES = [("실적", "E1"), ("인수·처분", "E2"), ("구조조정", "E2"), ("중요 계약", "E3"), ("임원 변동", "E5"), ("IR 자료", "E0"), ("기타 중요 사항", "E0")]
SPOT_TYPES = {"earnings": ("E1", 5.0), "ib": ("R1", 6.0), "volume": ("A1", 4.0), "price": ("A1", 4.0), "news": ("A1", 4.0),
              "interest": ("A2", 3.5), "quantral": ("A2", 3.5), "wsb": ("A2", 3.0), "disclosure": ("E0", 3.0)}
LEAD_TYPES = {"insider": "F1", "activist": "F2", "guru": "F3", "special": "S1", "enabler": "Q2", "neglected": "Q3", "channel": "Q3",
              "composite": "Q3", "kr_theme": "T2"}


DATE_NOTICE_RX = (r"\b(to|will) (announce|report|release|host|hold)\b.{0,60}\b(results|earnings|conference call)\b|"
                  r"\b(announces?|sets?|schedules?)\b.{0,40}\b(date|timing)\b.{0,40}\b(results|earnings|call)\b|실적 발표 (일정|예정)|決算発表(予定|日)")


def event_types(text):
    """사건 글(알림 제목·8-K 항목·대기열 이유) → 유형 집합. 8-K 항목 이름이 있으면 그것을 먼저 믿는다"""
    t = str(text or "")
    if re.search(DATE_NOTICE_RX, t, re.I):
        return {"C1"}   # '실적 발표 날짜 공지'는 사건이 아니라 촉매 일정이다(12/15 'Netflix to Announce Fourth Quarter … Results'가 실적으로 잡힘)
    out = set()
    m = re.search(r"\[SEC 8-K ([^\]]+)\]", t)
    if m:
        for lab, ty in ITEM_TYPES:
            if lab in m.group(1):
                out.add(ty)
    cats = dn.event_cat(t)
    for cat, ty in (("어닝", "E1"), ("M&A", "E2"), ("콘퍼런스", "E4")):
        if cat in cats:
            out.add(ty)
    if "MOU" in cats and "E3" not in out and not m:
        out.add("E3")
    if re.search(r"\b(CEO|CFO|chief executive|chief financial)\b|대표이사|선임|사임", t, re.I):
        out.add("E5")
    return out or {"E0"}


def _best_type(types):
    return max(types, key=lambda ty: TYPES[ty][2])


def _idea(i, name, typ, strength, day, why, **extra):
    return {"id": i, "name": name or i, "type": typ, "family": TYPES[typ][0], "strength": round(min(10.0, max(0.0, strength)), 2),
            "date": day.isoformat() if isinstance(day, date) else (str(day)[:10] if day else None), "why": why, **extra}


def ideas(today):
    """모든 원천 → 아이디어 목록(id, 유형, 강도, 날짜, 이유). 같은 종목의 여러 아이디어는 aggregate()가 묶는다"""
    c = fcfg()
    since = today - timedelta(days=int(c["event_days"]))
    out = []
    # 사건 — Pulse 알림(P0~P2, 사람이 아니라 Pulse 판정이 거른 것)
    alerts = common.load_state("alerts", {}) or {}
    lv = {"P0": 2.0, "P1": 1.0, "P2": 0.0}
    for a in alerts.values():
        day = _d(a.get("published_at") or a.get("sent_at"))
        if a.get("level") not in lv or not day or day < since:
            continue
        ents = a.get("entities") or []
        if isinstance(ents, str):
            ents = re.findall(r"[a-z]{2,5}-[\w.\-]+", ents)
        text = f"{a.get('doc_type') or ''} {a.get('title') or ''} {a.get('what') or ''}"
        ty = _best_type(event_types(text))
        s = TYPES[ty][2] + lv[a["level"]] + (0.5 if re.search(dn.MATERIAL_RX, text, re.I) else 0)
        why = f"Pulse {a['level']} {a.get('doc_type') or ''}: {str(a.get('title') or '')[:80]}"
        for e in ents:
            out.append(_idea(e, e, ty, s, day, why, level=a["level"], text=text[:300]))
    # 사건 — 알파 대기열의 사건 항목(8-K·실적·주목 감지, 신규 발굴 몫 제외)
    q = _jl(common.STATE / "v2_queue.json") or []
    for x in q:
        r = str(x.get("reason") or "")
        day = _d(x.get("event_at") or x.get("added"))
        if x.get("kind") != "알파 산정" or r.startswith("신규 발굴") or not day or day < since:
            continue
        if re.search(r"Acquisition Corp|Acquisition Co\b|SPAC|Blank Check", r, re.I):
            continue
        if r.startswith("주목"):
            ty, s = "A1", 4.0
        else:
            ty = _best_type(event_types(r))
            s = TYPES[ty][2] - 0.5 + (0.5 if re.search(dn.MATERIAL_RX, r, re.I) else 0)   # 대기열은 Pulse 판정 전 — 알림보다 0.5 낮게
        out.append(_idea(x["id"], x.get("name") or x["id"], ty, s, day, f"사건 대기열: {r[:90]}", text=r[:300]))
    # 촉매 일정 — 어닝 일정(앞으로 30일)
    up = _jl(ROOT / "knowledge" / "models" / "earnings" / "upcoming.json") or {}
    for e in up.get("events") or []:
        day = _d(e.get("date_kst") or e.get("date"))
        if e.get("id") and day and 0 <= (day - today).days <= 30:
            out.append(_idea(e["id"], e.get("name") or e["id"], "C1", 4.0 if (day - today).days <= 14 else 3.0, day,
                             f"어닝 일정 {day.isoformat()}: {str(e.get('title') or '')[:60]}"))
    # 추정·의견·관심 — 최근 7일 주목 감지(spotlight_log)
    p = DISC / "spotlight_log.csv"
    if p.exists():
        with p.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                day = _d(r.get("date"))
                if not day or (today - day).days > 7 or not r.get("id"):
                    continue
                try:
                    sc = float(r.get("score") or 0)
                except ValueError:
                    sc = 0.0
                cats = [k for k in str(r.get("cats") or "").split("|") if k in SPOT_TYPES]
                for k in cats:
                    ty, base = SPOT_TYPES[k]
                    out.append(_idea(r["id"], r.get("name") or r["id"], ty, base + 0.25 * min(sc, 4.0), day,
                                     f"주목 감지 {day.isoformat()} {r.get('cats')}: {str(r.get('reason') or '')[:70]}"))
    # 수급·특수 상황·정량 — 단서 장부(leads.csv: 시장·티커만 있다 → id로 바꾼다), 무효(void)는 뺀다
    void = set()
    ev = DISC / "leads_events.csv"
    if ev.exists():
        with ev.open(encoding="utf-8", newline="") as fh:
            void = {r["lead_id"] for r in csv.DictReader(fh) if r.get("event") == "void"}
    p = DISC / "leads.csv"
    if p.exists():
        with p.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                day = _d(r.get("date"))
                if not day or (today - day).days > int(c["lead_days"]) or r.get("lead_id") in void:
                    continue
                i = to_id(r.get("market"), r.get("ticker"))
                if not i:
                    continue
                ty = LEAD_TYPES.get(r.get("channel"), "Q3")
                try:
                    s = float(r.get("strength") or TYPES[ty][2])
                except ValueError:
                    s = TYPES[ty][2]
                mc = None
                try:
                    mc = float(r["mcap_usd"]) if r.get("mcap_usd") else None
                except ValueError:
                    pass
                out.append(_idea(i, r.get("name") or i, ty, s, day, f"단서 {r.get('channel')}/{r.get('kind')}: {str(r.get('signal') or '')[:80]}",
                                 feat={"mcap_usd": mc} if mc else None))
    # 조용한 매집(quiet.py) — 관문 미달(200일선 아래 등)은 강도를 깎는다
    qd = _jl(DISC / "quiet_latest.json") or {}
    for r in qd.get("rows") or []:
        if r.get("id") and r.get("score") is not None:
            s = float(r["score"]) - (1.5 if r.get("gate") else 0)
            out.append(_idea(r["id"], r.get("name") or r["id"], "F4", s, qd.get("date"),
                             f"조용한 매집 {r['score']}{(' · 관문 ' + '·'.join(r['gate'])) if r.get('gate') else ''}"))
    # 섹터 순환 스크린 — 행에 티커만 있다
    rd = _jl(DISC / "rotation_candidates.json") or {}
    for sec in (rd.get("sectors") or {}).values():
        for r in sec.get("rows") or []:
            i = to_id("us", r.get("ticker"))
            if not i:
                continue
            pc = lambda v: v / 100 if isinstance(v, (int, float)) else None
            out.append(_idea(i, r.get("name") or i, "Q1", 5.0 + (lin(r.get("score"), 0.0, 0.0, 2.0, 2.0) or 0), sec.get("as_of") or rd.get("as_of"),
                             f"섹터 순환 스크린 {r.get('industry') or ''} z {r.get('score')}",
                             feat={"mcap_usd": r.get("mcap_usd"), "g_rev": pc(r.get("rev_growth")), "opm": pc(r.get("op_margin")), "ev_rev": r.get("ev_sales"),
                                   "group": r.get("group")}))
    # 병목 공급사 스크린(enabler) — 행에 티커만 있다
    ed = _jl(DISC / "enabler_latest.json") or {}
    for r in ed.get("leads") or []:
        i = to_id("us", r.get("ticker")) if isinstance(r, dict) else None
        if i:
            out.append(_idea(i, r.get("name") or i, "Q2", min(8.0, float(r.get("strength") or 6.0)), ed.get("as_of"),
                             f"병목 공급사 스크린(반복 매출·수요 파도 {','.join((r.get('waves') or {}).keys())})"))
    # 리테일 관심(WSB 집계) — 관심은 위험 표지이기도 하다(감점은 심사표에서)
    rt = _jl(DISC / "retail_latest.json") or {}
    for tk in (rt.get("wsb_sentiment") or {}):
        i = to_id("us", tk)
        if i:
            out.append(_idea(i, i, "A2", 3.0, rt.get("date"), "리테일 관심(WSB 상위)", crowd=True))
    # 관심도 가속(attention.py)
    at = _jl(DISC / "attention_latest.json") or {}
    for i, r in (at.get("rows") or {}).items() if isinstance(at.get("rows"), dict) else []:
        acc = (r or {}).get("accel")
        if isinstance(acc, (int, float)) and acc >= 1.0:
            out.append(_idea(i, (r or {}).get("name") or i, "A1", 3.5 + min(acc, 3.0), at.get("date"), f"관심도 가속 {acc:.1f}배"))
    out += readacross(out, today)
    out += fill(today)
    return out


def readacross(base, today):
    """리드어크로스 — 같은 세부 산업(GICS) 대장주에 P0·P1 실적 알림이 나오면 아직 안 본 동종사를 후보로(셀사이드 'read-across')"""
    k = int(fcfg()["readacross_per_event"])
    t2s, s2t = _gics()
    out, done = [], set()
    for x in base:
        if x["type"] != "E1" or x.get("level") not in ("P0", "P1"):
            continue
        code = us_code(x["id"])
        sub = t2s.get(code or "")
        if not sub or (sub, x["id"]) in done:
            continue
        done.add((sub, x["id"]))
        n = 0
        for tk in s2t.get(sub) or []:
            if tk == code:
                continue
            i = to_id("us", tk)
            if not i:
                continue
            out.append(_idea(i, i, "T1", 5.0 if x.get("level") == "P0" else 4.5, x["date"], f"리드어크로스: {x['id']} 실적({x['why'][:50]}) → 같은 세부 산업 {sub}"))
            n += 1
            if n >= k * 3:   # 이미 본 종목이 앞에 많다 — 넉넉히 넣고 aggregate가 거른다
                break
    return out


def fill(today):
    """명부 순환(탐색) — GICS 세부 산업 구성 종목(기관 커버리지 수준)을 먼저, 그다음 글로벌 명부 미국 종목. 날짜 시드"""
    n = int(fcfg()["fill_pool"])
    t2s, s2t = _gics()
    pool = [tk for tks in s2t.values() for tk in tks]
    rnd = random.Random(today.toordinal())
    rnd.shuffle(pool)
    out = []
    for tk in pool[:n]:
        i = to_id("us", tk)
        if i:
            out.append(_idea(i, i, "Z1", 1.5, today, f"명부 순환(GICS {t2s.get(tk)})"))
    g = ROOT / "knowledge" / "models" / "universe" / "global.csv"
    if g.exists():
        with g.open(encoding="utf-8", newline="") as fh:
            us = [(r["id"], r["name"] or r["code"]) for r in csv.DictReader(fh) if r["market"] == "us" and r.get("name") and not dn._shell(r)]
        rnd.shuffle(us)
        out += [_idea(i, nm, "Z1", 1.0, today, "글로벌 명부 순환(미국)") for i, nm in us[:n]]
    return out


def _eff(x, today, c):
    """반감기 적용 강도 — 촉매(미래 날짜)는 30일 안이면 그대로"""
    fam = x["family"]
    d = _d(x.get("date"))
    if fam == "CAL":
        return x["strength"] if d and 0 <= (d - today).days <= 30 else 0.0
    if not d:
        return x["strength"] * 0.5
    age = max(0, (today - d).days)
    hl = float(c["half_life_days"].get(fam, 7))
    return round(x["strength"] * max(FLOOR.get(fam, 0.15), 0.5 ** (age / hl)), 2)


def aggregate(today, idea_list=None):
    """아이디어 → 종목(시장:티커 하나로 — co-·us- 짝은 한 종목). 이미 알파를 매겼거나 할당된 종목·비상장은 뺀다"""
    c = fcfg()
    seen = dn.seen_ids()
    seen_tk = {dn.ticker(x) for x in seen}
    agg, order = {}, []
    for x in idea_list if idea_list is not None else ideas(today):
        i = x["id"]
        if i in seen or dn.ticker(i) in seen_tk or not dn.listed(i):
            continue
        k = dn.ticker(i)
        if k not in agg:
            agg[k] = {"id": i, "name": name_of(i, x["name"]), "ideas": [], "feat": {}}
            order.append(k)
        a = agg[k]
        if a["id"].startswith("us-") and i.startswith("co-"):
            a["id"] = i
        if _idlike(a["name"]) and not _idlike(x["name"]):
            a["name"] = x["name"]
        y = dict(x)
        y["eff"] = _eff(x, today, c)
        a["ideas"].append(y)
        for kk, vv in (x.get("feat") or {}).items():
            if vv is not None:
                a["feat"].setdefault(kk, vv)
    return [agg[k] for k in order]


# ---------- 심사 자료(미국: Finnhub 무료 지표, 7일 캐시) ----------
def feat_from_raw(code, raw, today):
    m = ((raw.get("metric") or {}).get("metric") or {}) if isinstance(raw.get("metric"), dict) else {}
    p2 = raw.get("profile2") if isinstance(raw.get("profile2"), dict) else {}
    rec = sorted([r for r in raw.get("recommendation") or [] if isinstance(r, dict)], key=lambda r: r.get("period") or "", reverse=True)
    sur = sorted([r for r in raw.get("surprise") or [] if isinstance(r, dict)], key=lambda r: r.get("period") or "", reverse=True)
    mc = m.get("marketCapitalization") or p2.get("marketCapitalization")   # 백만 달러
    sh = p2.get("shareOutstanding")   # 백만 주
    price = (mc / sh) if mc and sh else None
    adv = m.get("10DayAverageTradingVolume")   # 백만 주

    def share(r):
        n = sum((r.get(k) or 0) for k in ("strongBuy", "buy", "hold", "sell", "strongSell"))
        return (((r.get("strongBuy") or 0) + (r.get("buy") or 0)) / n if n else None), n

    def net(r):
        n = sum((r.get(k) or 0) for k in ("strongBuy", "buy", "hold", "sell", "strongSell"))
        return ((r.get("strongBuy") or 0) + (r.get("buy") or 0) - (r.get("sell") or 0) - (r.get("strongSell") or 0)) / n if n else None

    s0, n0 = share(rec[0]) if rec else (None, None)
    s3 = share(rec[3])[0] if len(rec) > 3 else None
    pc = lambda v: v / 100 if isinstance(v, (int, float)) else None
    return {"code": code, "as_of": today.isoformat(), "src": "Finnhub 무료 지표",
            "mcap_usd": mc * 1e6 if mc else None, "price": round(price, 4) if price else None, "adv_usd": adv * 1e6 * price if adv and price else None,
            "fpe": m.get("forwardPE"), "fpeg": m.get("forwardPEG"), "pe": m.get("peTTM"), "ev_rev": m.get("evRevenueTTM"), "ev_ebitda": m.get("evEbitdaTTM"),
            "opm": pc(m.get("operatingMarginTTM")), "gm": pc(m.get("grossMarginTTM")), "roe": pc(m.get("roeTTM")),
            "g_rev": pc(m.get("revenueGrowthTTMYoy")), "g_rev_q": pc(m.get("revenueGrowthQuarterlyYoy")), "g_eps": pc(m.get("epsGrowthTTMYoy")),
            "hi52": m.get("52WeekHigh"), "lo52": m.get("52WeekLow"), "r13": pc(m.get("13WeekPriceReturnDaily")), "r26": pc(m.get("26WeekPriceReturnDaily")),
            "beta": m.get("beta"), "de": m.get("totalDebt/totalEquityQuarterly"), "industry": p2.get("finnhubIndustry"),
            "n_an": n0, "buy_share": s0, "buy_share_3m": s3, "rec_net": net(rec[0]) if rec else None, "rec_net_3m": net(rec[3]) if len(rec) > 3 else None,
            "pfcf": m.get("pfcfShareTTM"),
            "sur": [round(r["surprisePercent"], 1) for r in sur[:4] if isinstance(r.get("surprisePercent"), (int, float))],
            "sur_period": sur[0].get("period") if sur else None}


def load_feat(code, today, ttl=None):
    if not code:
        return None
    ttl = int(fcfg()["prefetch"]["ttl_days"]) if ttl is None else ttl
    d = _jl(TRIAGE / f"{code}.json")
    if d and _d(d.get("as_of")) and (today - _d(d["as_of"])).days <= ttl:
        return d
    return None


_FUND = None


def _fund_json():
    """비미국 보조 — screen.py가 Fiscal.ai로 채운 fundamentals.json(시가총액·성장·이익률·EV/매출·애널리스트 수)"""
    global _FUND
    if _FUND is None:
        _FUND = _jl(DISC / "fundamentals.json") or {}
    return _FUND


def features(a, today):
    code = us_code(a["id"])
    f = dict(load_feat(code, today) or {})
    fj = _fund_json().get(a["id"]) or {}
    for k_src, k in (("mcap_usd", "mcap_usd"), ("rev_growth", "g_rev"), ("op_margin", "opm"), ("ev_sales", "ev_rev"), ("n_analysts", "n_an")):
        if f.get(k) is None and fj.get(k_src) is not None:
            f[k] = fj[k_src]
    for k, v in (a.get("feat") or {}).items():
        if f.get(k) is None and v is not None:
            f[k] = v
    return f


def prefetch(today=None, budget_s=None, top_k=None, rows=None):
    """미국 상위 후보의 Finnhub 무료 지표를 미리 받는다(7일 캐시). 한도·속도 제한이면 멈춘다 — 받은 수"""
    today = today or common.now_kst().date()
    c = fcfg()["prefetch"]
    budget = float(c["budget_s"] if budget_s is None else budget_s)
    top_k = int(c["top_k"] if top_k is None else top_k)
    import fund_free
    TRIAGE.mkdir(parents=True, exist_ok=True)
    rows = rows if rows is not None else evaluate(today)[0]
    t0, n = time.time(), 0
    gap = 4 * 60.0 / float(c.get("calls_per_min", 48))   # 종목당 4회 — 분당 상한(55, 다른 기능과 나눔) 아래로 스스로 늦춘다
    for r in rows[:top_k]:
        code = us_code(r["id"])
        if r["market"] != "us" or not code or load_feat(code, today):
            continue
        if time.time() - t0 > budget:
            break
        t1 = time.time()
        raw, missing = {}, []
        for attempt in range(2):
            try:
                raw, missing = fund_free.fetch(code, parts=PARTS)
            except Exception as e:
                common.record_health("src-funnel-prefetch", False, f"{type(e).__name__}: {e}"[:200])
                return n
            if raw.get("metric") or not any(("상한" in m or "Limit" in m or "속도" in m) for m in missing):
                break
            if time.time() - t0 + 20 > budget:
                return n
            time.sleep(20)   # 분당 자리가 날 때까지 — 한 번만 더
        if not raw.get("metric") and any(("상한" in m or "Limit" in m) for m in missing):
            return n
        if raw.get("metric") or raw.get("profile2"):
            (TRIAGE / f"{code}.json").write_text(json.dumps(feat_from_raw(code, raw, today), ensure_ascii=False, indent=0), encoding="utf-8")
            n += 1
        time.sleep(max(0.0, gap - (time.time() - t1)))
    return n


# ---------- ③ 적신호 · ② 관문 ----------
def red_flags(a, f, c):
    """(탈락 사유 목록, 감점 [(이유, 점)])"""
    g = c["gate"]
    kills, pen = [], []
    text = " ".join(f"{x.get('why', '')} {x.get('text', '')}" for x in a["ideas"] if x["family"] in ("EVT", "SPEC", "ATT"))
    mc = f.get("mcap_usd")
    for m in re.finditer(KILL_RX, text, re.I):
        w = m.group(0)
        if w in ("증권 발행", "미등록 증권") and mc and mc >= float(g["dilution_kill_below_usd"]):
            pen.append(("미등록 증권 발행(대형 — 전환사채 등일 수 있음)", 1.0))
        else:
            kills.append(f"적신호: {w}")
        break
    for rx, pt, why in SOFT_RX:
        if re.search(rx, text, re.I):
            pen.append((why, pt))
    r13 = f.get("r13")
    news = any(x["family"] in ("EVT", "REV", "SPEC") for x in a["ideas"])   # 뉴스 뒤 움직임은 표류, 뉴스 없는 급등은 되돌림(Chan 2003·Da 외 2014)
    if isinstance(r13, (int, float)):
        if r13 > 1.0:
            pen.append(("13주 +100% 넘는 급등(복권형·추격)" + ("" if not news else " — 뉴스 동반"), 1.0 if news else 1.5))
        elif r13 > 0.6:
            pen.append(("13주 +60% 넘는 급등(추격 위험)" + ("" if not news else " — 뉴스 동반"), 0.5 if news else 1.0))
    st = surprise_streak(f.get("sur"))
    if st <= -2:
        pen.append((f"EPS 연속 하회 {-st}분기", 0.5))
    if isinstance(f.get("g_rev"), (int, float)) and isinstance(f.get("opm"), (int, float)) and f["g_rev"] < -0.10 and f["opm"] < 0:
        pen.append(("매출 역성장·영업적자", 1.0))
    if isinstance(f.get("de"), (int, float)) and f["de"] > 3:
        pen.append(("부채/자본 3배 초과", 0.5))
    if isinstance(f.get("beta"), (int, float)) and f["beta"] > 2.5:
        pen.append(("베타 2.5 초과", 0.5))
    if isinstance(f.get("price"), (int, float)) and f["price"] < 5:
        pen.append(("주가 $5 미만", 0.5))
    if any(x.get("crowd") for x in a["ideas"]):
        pen.append(("리테일 쏠림(WSB 상위)", 0.5))
    return kills, pen


MISMATCH_INDUSTRY = ("Real Estate", "Banking")   # 리츠·은행은 Fwd 이익 배수·DCF·어닝콜 틀 밖(12/13 명부 순환 규칙을 Finnhub 산업으로 넓힘 — 'BANCSHARES'가 이름에 없는 은행도)


def gates(a, f, fams, c):
    """투자 가능성·모델 적합 — 탈락 사유 목록(자료가 없으면 통과시키고 '미확인'으로 남긴다)"""
    g = c["gate"]
    out = []
    code = (dn.ticker(a["id"]).split(":", 1) + [""])[1] if ":" in dn.ticker(a["id"]) else ""
    if g.get("model_mismatch") and (dn._shell({"name": a["name"], "code": code}) or f.get("industry") in MISMATCH_INDUSTRY):
        out.append("모델 불일치(스팩·리츠·은행 지주·우선주·신탁·부동산)")
    mc, adv, px = f.get("mcap_usd"), f.get("adv_usd"), f.get("price")
    floor = float(g["mcap_min_conv_usd"] if len(fams) >= 2 else g["mcap_min_usd"])
    if isinstance(mc, (int, float)) and mc < floor:
        out.append(f"시가총액 ${mc / 1e6:,.0f}M < ${floor / 1e6:,.0f}M")
    if isinstance(adv, (int, float)) and adv < float(g["adv_min_usd"]):
        out.append(f"거래대금 ${adv / 1e6:,.1f}M/일 < ${float(g['adv_min_usd']) / 1e6:,.1f}M")
    if isinstance(px, (int, float)) and px < float(g["price_min"]):
        out.append(f"주가 ${px:.2f} < ${float(g['price_min']):.0f}")
    return out


# ---------- ④ 분류 심사표 ----------
DRIFT_DAYS = 105   # 분기 말 + 발표까지 약 45일 + 실적 발표 뒤 표류(PEAD) 약 60거래일 — 이보다 오래된 서프라이즈는 '바뀐 것'이 아니다


def sub_delta(a, f, today=None):
    """무엇이 바뀌었나 — 사건·의견·특수 상황 강도(수급·탑다운 0.8배, 정량·관심 0.6배), EPS 서프라이즈, 매수 의견 비중 변화 중 가장 큰 것.
    서프라이즈는 표류 창(분기 말 뒤 105일) 안일 때만, 상한 9, 지금 실적 사건(E1)이 없으면 0.8배(지난 발표의 여진)"""
    wt = {"EVT": 1.0, "REV": 1.0, "SPEC": 1.0, "FLOW": 0.8, "TOP": 0.8, "QNT": 0.6, "ATT": 0.6}
    parts = [max([x["eff"] * wt[x["family"]] for x in a["ideas"] if x["family"] in wt] or [None], key=lambda v: v or 0)]
    sp = _d(f.get("sur_period"))
    if f.get("sur") and (today is None or sp is None or (today - sp).days <= DRIFT_DAYS):
        st = surprise_streak(f["sur"])   # 크기가 아니라 연속성 — 같은 방향이 이어질 때만 표류가 크다(Loh·Warachka 2012)
        v = (6.0 + (min(st, 4) - 2) + min(1.0, max(0.0, f["sur"][0]) / 20)) if st >= 2 else 4.5 if st == 1 else 1.5 if st <= -2 else 3.0
        if not any(x["type"] == "E1" for x in a["ideas"]):
            v *= 0.8
        parts.append(v)
    rc = rec_change(f)
    if rc is not None:   # 의견 수준이 아니라 변화(Jegadeesh 외 2004) — 순매수 비중 3개월 변화
        parts.append(lin(rc * 100, -15, 2, 15, 9))
    parts = [p for p in parts if p is not None]
    return round(max(parts), 2) if parts else None


def surprise_streak(sur):
    """최근부터 같은 부호가 몇 분기 이어졌나(양수 +n, 음수 −n, 0·없음 0)"""
    if not sur or not isinstance(sur[0], (int, float)) or sur[0] == 0:
        return 0
    sign = 1 if sur[0] > 0 else -1
    n = 0
    for x in sur:
        if isinstance(x, (int, float)) and x * sign > 0:
            n += 1
        else:
            break
    return n * sign


def rec_change(f):
    """순매수 의견 비중(강력 매수+매수−매도−강력 매도)/전체의 3개월 변화. 옛 캐시는 매수 비중 변화로. 애널리스트 3명 미만이면 None"""
    if (f.get("n_an") or 0) < 3:
        return None
    if f.get("rec_net") is not None and f.get("rec_net_3m") is not None:
        return f["rec_net"] - f["rec_net_3m"]
    if f.get("buy_share") is not None and f.get("buy_share_3m") is not None:
        return f["buy_share"] - f["buy_share_3m"]
    return None


def sub_timing(a, today):
    """왜 지금 — 단서 나이(반감기 5일) × 단서 무게(강도 6 이상이면 온전히 — 임원 변동·일반 공시 같은 약한 사건은 '지금'의 근거가 덜하다)
    + 앞으로 30일 안 실적(촉매)"""
    ts = [10 * 0.5 ** (max(0, (today - _d(x["date"])).days) / 5.0) * min(1.0, x["strength"] / 6.0)
          for x in a["ideas"] if x["family"] not in ("CAL", "FILL") and _d(x.get("date"))]
    v = max(2.0, max(ts)) if ts else 2.0
    ahead = [(_d(x["date"]) - today).days for x in a["ideas"] if x["family"] == "CAL" and _d(x.get("date"))]
    ahead = [d for d in ahead if 0 <= d <= 30]
    if ahead:
        v += 2.0 if min(ahead) <= 14 else 1.0
    return round(min(10.0, v), 2)


def sub_expect(f, med_fpe):
    """가치(무엇이 반영됐나) — 높을수록 덜 반영. 섹터 대비 Fwd P/E(1), FCF 수익률(1), Fwd PEG(0.5 — 장기 성장 추정은 수익과 연결이 가장 약하다,
    Bradshaw 2004), Fwd P/E가 없으면 EV/매출 ÷ 매출 성장(1). 2026-12-15 조사 반영: 52주 고점 대비 하락은 여기서 빼고 '추세'로(고점 근접이 가점)"""
    parts = []
    if isinstance(f.get("fpe"), (int, float)) and f["fpe"] > 0 and med_fpe:
        parts.append((lin(f["fpe"] / med_fpe, 0.6, 9, 1.6, 2), 1.0))
    elif isinstance(f.get("ev_rev"), (int, float)) and isinstance(f.get("g_rev"), (int, float)) and f["ev_rev"] > 0:
        parts.append((lin(f["ev_rev"] / max(f["g_rev"] * 100, 5.0), 0.05, 9, 0.5, 2), 1.0))
    if isinstance(f.get("pfcf"), (int, float)) and f["pfcf"] > 0:
        parts.append((lin(1.0 / f["pfcf"], 0.0, 3, 0.08, 9), 1.0))
    if isinstance(f.get("fpeg"), (int, float)) and f["fpeg"] > 0:
        parts.append((lin(f["fpeg"], 0.5, 9, 3.0, 2), 0.5))
    if not parts:
        return None
    return round(sum(v * w for v, w in parts) / sum(w for _, w in parts), 2)


def sub_trend(f, market=None):
    """추세 — 52주 고점 근접(George·Hwang 2004: 고점 근접이 이후 수익을 예측, 장기 반전 없음) + 26주 수익.
    13주가 26주의 25~75%면 꾸준한 상승 +0.5(정보가 조금씩 들어온 모멘텀이 지속, Da·Gurun·Warachka 2014 — 구간은 Chiip 가정).
    일본은 모멘텀이 약해 5점 쪽으로 절반(Asness·Moskowitz·Pedersen 2013)"""
    hi, px, r26, r13 = f.get("hi52"), f.get("price"), f.get("r26"), f.get("r13")
    parts = []
    if isinstance(hi, (int, float)) and isinstance(px, (int, float)) and hi > 0:
        parts.append(lin(px / hi, 0.5, 2, 1.0, 9))
    if isinstance(r26, (int, float)):
        parts.append(lin(r26, -0.30, 2, 0.40, 9))
    v = _mean(parts)
    if v is None:
        return None
    if isinstance(r13, (int, float)) and isinstance(r26, (int, float)) and r26 > 0.10 and 0.25 <= r13 / r26 <= 0.75:
        v += 0.5
    if market == "jp":
        v = 5.0 + (v - 5.0) * 0.5
    return round(max(0.0, min(10.0, v)), 2)


def sub_quality(f):
    v = _mean([lin(f.get("opm"), -0.10, 1, 0.25, 10), lin(f.get("gm"), 0.15, 2, 0.60, 9), lin(f.get("roe"), -0.10, 1, 0.25, 10)])
    return round(v, 2) if v is not None else None


def sub_growth(f):
    g, ge = f.get("g_rev"), f.get("g_eps")
    v = _mean([lin(g, -0.10, 1, 0.40, 10), lin(ge, -0.20, 2, 0.50, 9) if isinstance(ge, (int, float)) and abs(ge) < 5 else None])
    if v is None:
        return None
    gq = f.get("g_rev_q")
    if isinstance(gq, (int, float)) and isinstance(g, (int, float)):
        v += 1.0 if gq - g >= 0.05 else -1.0 if gq - g <= -0.10 else 0.0   # 분기 성장 가속·감속
    return round(max(0.0, min(10.0, v)), 2)


def sub_edge(tier, f):
    """정보 우위 — 스크립트 제공(해석 우위의 재료) + 애널리스트 수(0명은 합의가 없어 알파를 못 잼, 1~8명은 덜 덮임, 30명 초과는 붐빔)"""
    v = {"A": 9.0, "U": 6.0, "B": 4.0, "N": 2.0}.get(tier, 6.0)
    n = f.get("n_an")
    if isinstance(n, (int, float)):
        v += -2.0 if n == 0 else 1.0 if n <= 8 else -1.0 if n > 30 else 0.0
    return round(max(0.0, min(10.0, v)), 2)


def sub_convergence(fams):
    return {0: 1.0, 1: 3.0, 2: 6.0, 3: 8.0}.get(len(fams), 10.0)


def _score_rate(p, base):
    if p is None or not base:
        return None
    return round(max(0.0, min(10.0, 5 + 2.5 * math.log2(max(p, 1e-3) / base))), 2)


def sub_investability(f):
    mc, adv = f.get("mcap_usd"), f.get("adv_usd")
    s_m = None if not isinstance(mc, (int, float)) else 2.0 if mc < 3e8 else 5.0 if mc < 1e9 else 8.0 if mc < 1e10 else 9.0 if mc < 1e11 else 7.0
    s_a = None if not isinstance(adv, (int, float)) else 2.0 if adv < 1e6 else 5.0 if adv < 5e6 else 7.0 if adv < 2e7 else 9.0
    v = _mean([s_m, s_a])
    return round(v, 2) if v is not None else None


# ---------- ⑧ 사전값(성적표) ----------
def legacy_type(why):
    """2026-12-13 판 장부의 이유 문자열 → 유형(성적표 소급용)"""
    w = str(why or "")
    if w.startswith("글로벌 명부") or w.startswith("명부 순환"):
        return "Z1"
    if w.startswith("주목 감지"):
        return "A1"
    if w.startswith("어닝 일정"):
        return "C1"
    if w.startswith("발굴 원천"):
        for k, ty in (("quiet", "F4"), ("rotation", "Q1"), ("enabler", "Q2"), ("insider", "F1"), ("retail", "A2"), ("asia", "Q3"), ("attention", "A1"),
                      ("leads", "F1")):
            if k in w:
                return ty
        return "Q3"
    if w.startswith("사건 대기열: 주목"):
        return "A1"
    if w.startswith(("사건 대기열", "Pulse")):
        return _best_type(event_types(w))
    return None


_PRI = None


def attrib(write=False, today=None):
    """성적표 — 신규 할당(daily_new.csv)·카드의 알파 결과를 유형·계열·등급·섹터·시장·시가총액 구간으로. 사전값은 베타 축소"""
    today = today or common.now_kst().date()
    c = fcfg()["prior"]
    p0, kt, ks = float(c["p0"]), float(c["k_type"]), float(c["k_sector"])
    rows = (_jl(ROOT / "knowledge" / "models" / "alpha" / "latest.json") or {}).get("rows") or {}
    cards = {}
    if CARDS.exists():
        for ln in CARDS.read_text(encoding="utf-8").splitlines():
            try:
                x = json.loads(ln)
                cards[(x["date"], x["id"])] = x
            except (ValueError, KeyError):
                continue
    log = []
    if dn.LOG.exists():
        with dn.LOG.open(encoding="utf-8", newline="") as fh:
            log = list(csv.DictReader(fh))
    buckets = {"types": {}, "families": {}, "tiers": {}, "markets": {}, "mcap": {}}
    brier, nb = 0.0, 0

    def put(kind, key, hit):
        b = buckets[kind].setdefault(key, {"n": 0, "hit": 0})
        b["n"] += 1
        b["hit"] += int(hit)

    for r in log:
        t = (rows.get(r["id"]) or {}).get("total")
        if t is None:
            continue
        hit = float(t) >= 5.0
        cd = cards.get((r["date"], r["id"]))
        types = (cd or {}).get("types") or ([legacy_type(r.get("why"))] if legacy_type(r.get("why")) else [])
        for ty in set(types):
            put("types", ty, hit)
        for fam in set(TYPES[ty][0] for ty in types if ty in TYPES):
            put("families", fam, hit)
        if cd:
            put("tiers", cd.get("conv") or "?", hit)
            put("markets", cd.get("market") or "?", hit)
            mc = cd.get("mcap_usd")
            put("mcap", "<1B" if mc and mc < 1e9 else "1-10B" if mc and mc < 1e10 else ">=10B" if mc else "미확인", hit)
            if cd.get("p_alpha5") is not None:
                brier += (float(cd["p_alpha5"]) - hit) ** 2
                nb += 1
    for kind in buckets:
        for b in buckets[kind].values():
            b["p"] = round((b["hit"] + p0 * kt) / (b["n"] + kt), 4)
            b["rate"] = round(b["hit"] / b["n"], 4) if b["n"] else None
    # 섹터 기저율 — 알파 판단 전체(감시 목록 포함)를 섹터 키로
    sec = {}
    scored = [(i, float(r["total"])) for i, r in rows.items() if r.get("total") is not None]
    p_all = sum(1 for _, t in scored if t >= 5.0) / len(scored) if scored else 0.14
    for i, t in scored:
        k = sector_key(i, load_feat(us_code(i), today, ttl=3650))
        if k:
            b = sec.setdefault(k, {"n": 0, "hit": 0})
            b["n"] += 1
            b["hit"] += int(t >= 5.0)
    for b in sec.values():
        b["p"] = round((b["hit"] + p_all * ks) / (b["n"] + ks), 4)
    out = {"as_of": today.isoformat(), "p0": p0, "p_all": round(p_all, 4), "n_scored_alloc": sum(b["n"] for b in buckets["types"].values()),
           **buckets, "sectors": sec, "brier": round(brier / nb, 4) if nb else None, "brier_n": nb,
           "note": "사전값 = (적중 + p0×k) / (n + k) 베타 축소. 섹터는 알파 판단 전체 기준(p_all로 축소). 브라이어는 카드의 P(알파≥5.0) 대비"}
    if write:
        PRIORS.parent.mkdir(parents=True, exist_ok=True)
        PRIORS.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    return out


def priors(today=None):
    global _PRI
    if _PRI is None:
        today = today or common.now_kst().date()
        d = _jl(PRIORS)
        if not d or not _d(d.get("as_of")) or (today - _d(d["as_of"])).days > int(fcfg()["prior"]["refresh_days"]):
            d = attrib(write=False, today=today)
        _PRI = d
    return _PRI


def sub_track(types, pri, p0):
    ps = [((pri.get("types") or {}).get(ty) or {}).get("p", p0) for ty in types if ty in TYPES]
    return _score_rate(max(ps), p0) if ps else None


def sub_sector(sec, pri):
    b = (pri.get("sectors") or {}).get(sec) if sec else None
    return _score_rate(b["p"], pri.get("p_all") or 0.14) if b and b.get("n", 0) >= 3 else None


# ---------- 평가 ----------
_MEDFPE = None


def _med_fpe(today):
    """섹터별 Fwd P/E 중앙값(심사 캐시, 5종목 이상) + 전체 중앙값"""
    global _MEDFPE
    if _MEDFPE is None:
        by, allv = {}, []
        if TRIAGE.exists():
            for p in TRIAGE.glob("*.json"):
                d = _jl(p) or {}
                v = d.get("fpe")
                if isinstance(v, (int, float)) and 0 < v < 200:
                    allv.append(v)
                    k = sector_key(to_id("us", d.get("code")) or "", d)
                    if k:
                        by.setdefault(k, []).append(v)
        med = lambda xs: sorted(xs)[len(xs) // 2] if xs else None
        _MEDFPE = ({k: med(v) for k, v in by.items() if len(v) >= 5}, med(allv) if len(allv) >= 10 else None)
    return _MEDFPE


def score_one(a, today, c=None, pri=None, cov=None, seed=None):
    c = c or fcfg()
    pri = pri or priors(today)
    p0 = float(c["prior"]["p0"])
    f = features(a, today)
    fams = sorted({x["family"] for x in a["ideas"] if x["family"] in INDEPENDENT and x["eff"] >= 3.0})
    # 데이터로 드러나는 '추천 분포 상향'(R2) — 소싱 단계에서 안 보이던 아이디어(순매수 비중 3개월 +10%p 이상)
    rc = rec_change(f)
    if rc is not None and rc >= 0.10:
        a["ideas"].append({**_idea(a["id"], a["name"], "R2", 6.0, today, f"순매수 의견 비중 3개월 {rc * 100:+.0f}%p(애널리스트 {f.get('n_an')}명)"), "eff": 6.0})
        fams = sorted(set(fams) | {"REV"})
    mkt = dn.market(a["id"])
    sec = sector_key(a["id"], f)
    tier = dn.tier(a["id"], cov, seed, today)
    medmap, medall = _med_fpe(today)
    types = sorted({x["type"] for x in a["ideas"]})
    subs = {"delta": sub_delta(a, f, today), "timing": sub_timing(a, today), "expectations": sub_expect(f, medmap.get(sec) or medall),
            "trend": sub_trend(f, mkt), "quality": sub_quality(f), "growth": sub_growth(f), "edge": sub_edge(tier, f), "convergence": sub_convergence(fams),
            "sector": sub_sector(sec, pri), "investability": sub_investability(f), "track": sub_track(types, pri, p0)}
    w = c["weights"]
    avail = {k: v for k, v in subs.items() if v is not None and float(w.get(k, 0)) > 0}
    comp = sum(float(w[k]) * v for k, v in avail.items()) / sum(float(w[k]) for k in avail) if avail else 0.0
    kills, pen = red_flags(a, f, c)
    kills += gates(a, f, fams, c)
    comp -= sum(p for _, p in pen)
    missing = [k for k in CORE if subs.get(k) is None]
    if len(missing) > int(c["missing_cap"]["max_missing"]):
        comp = min(comp, float(c["missing_cap"]["cap"]))
    comp = round(max(0.0, min(10.0, comp)), 2)
    pc = c["prior"]
    z = math.log(p0 / (1 - p0)) + float(pc["logit_slope"]) * (comp - float(pc["logit_center"]))
    p = round(1 / (1 + math.exp(-z)), 3)
    t = c["tiers"]
    pen_sum = sum(p_ for _, p_ in pen)
    if (comp >= float(t["high"]) and len(fams) >= int(t["high_min_families"]) and (subs["delta"] or 0) >= float(t["high_min_delta"])
            and pen_sum <= float(t["high_max_penalty"]) and len(missing) <= 1):
        conv = "H"
    elif comp >= float(t["core"]):
        conv = "C"
    else:
        conv = "X"
    best = max(a["ideas"], key=lambda x: (x["family"] not in ("CAL", "FILL"), x["eff"]))
    events = sorted({cat for x in a["ideas"] if x["family"] in ("EVT", "ATT") for cat in dn.event_cat(x.get("why", "") + " " + x.get("text", ""))})
    return {"id": a["id"], "name": a["name"], "market": mkt, "tier": tier, "conv": conv, "composite": comp, "score": comp,
            "archetypes": archetypes(a["ideas"], f, subs),
            "p_alpha5": p, "subs": subs, "penalties": pen, "kills": kills, "missing": missing, "families": fams, "types": types,
            "lead_family": best["family"], "best": best, "sector": sec, "ai": is_ai(sec), "feat": f, "why": best["why"], "events": events,
            "ideas": a["ideas"]}


def archetypes(ideas, f, subs):
    """투자 논리 유형 표지(모건스탠리 테마 태그를 옮김 — 역발상·점유율·구조적 성장·자구 노력·특수 상황 등). 점수에는 안 쓰고 카드에만 단다"""
    tys = {x["type"] for x in ideas}
    out = []
    if "E1" in tys or surprise_streak(f.get("sur")) >= 2:
        out.append("실적 모멘텀")
    if isinstance(f.get("g_rev"), (int, float)) and f["g_rev"] >= 0.20 and isinstance(f.get("gm"), (int, float)) and f["gm"] >= 0.40:
        out.append("구조적 성장")
    if isinstance(f.get("opm"), (int, float)) and f["opm"] >= 0.20 and isinstance(f.get("g_rev"), (int, float)) and f["g_rev"] >= 0.10:
        out.append("점유율·가격 결정력")
    if (subs.get("expectations") or 0) >= 7 and subs.get("trend") is not None and subs["trend"] <= 4:
        out.append("역발상")
    if tys & {"F1", "F2", "E5"}:
        out.append("자구 노력·내부자")
    if tys & {"S1", "E2"}:
        out.append("특수 상황")
    if tys & {"T1"}:
        out.append("리드어크로스")
    if not out and tys <= {"A1", "A2", "Z1", "C1"}:
        out.append("관심·탐색")
    return out


RANK = {"H": 0, "C": 1, "X": 2}
SRANK = {"A": 0, "U": 1, "B": 2, "N": 3}


def evaluate(today, idea_list=None):
    """(관문 통과 행 — 등급·점수 순, 탈락 행)"""
    c = fcfg()
    pri = priors(today)
    cov, seed = dn.cov_load(), dn.cov_seed()
    ok, out = [], []
    for a in aggregate(today, idea_list):
        r = score_one(a, today, c, pri, cov, seed)
        (out if r["kills"] else ok).append(r)
    ok.sort(key=lambda r: (RANK[r["conv"]], -r["composite"], SRANK.get(r["tier"], 1), -(r["subs"].get("timing") or 0)))
    out.sort(key=lambda r: -r["composite"])
    return ok, out


def ranked(today):
    """daily_new.ranked 자리 — 관문 통과 종목을 등급·점수 순으로"""
    return evaluate(today)[0]


# ---------- ⑥ 위원회 규칙 ----------
LAST = {}


def slate(today, n=None):
    """시장 할당 → 등급순 → 섹터·계열·초소형 상한 → 탐색 몫. 상한은 시장 할당만 끝까지 지키고, 모자라면 나머지 상한을 푼다"""
    c = fcfg()
    s = c["slate"]
    dc = dn.cfg()
    n = n or int(dc.get("n", dn.DAILY_N))
    q = dc.get("quota") or {}
    cap_m = {m: int((q.get(m) or {}).get("max", n if m == "us" else 0)) for m in ("us", "jp", "eu", "kr", "other")}
    cap_m["cn"] = 0
    rows, killed = evaluate(today)
    pri = priors(today)
    explore = min(int(s["explore_slots"]), n)
    fam_cap = max(1, math.ceil(n * float(s["family_max_share"])))
    picked, skipped = [], {}
    cnt_m, cnt_s, cnt_f = Counter(), Counter(), Counter()
    micro = [0]

    def fits(r, relax=False):
        if cnt_m[r["market"]] >= cap_m.get(r["market"], 0):
            return "시장 할당 초과"
        if relax:
            return None
        if r["sector"] and cnt_s[r["sector"]] >= int(s["per_sector_max"]):
            return f"섹터 상한({r['sector']} {s['per_sector_max']})"
        if cnt_f[r["lead_family"]] >= fam_cap:
            return f"계열 쏠림 상한({FAMILIES.get(r['lead_family'])} {fam_cap})"
        mc = r["feat"].get("mcap_usd")
        if isinstance(mc, (int, float)) and mc < float(s["micro_usd"]) and micro[0] >= int(s["micro_max"]):
            return f"초소형 상한({s['micro_max']})"
        return None

    def take(r, slot):
        r["slot"] = slot
        picked.append(r)
        cnt_m[r["market"]] += 1
        if r["sector"]:
            cnt_s[r["sector"]] += 1
        cnt_f[r["lead_family"]] += 1
        mc = r["feat"].get("mcap_usd")
        if isinstance(mc, (int, float)) and mc < float(s["micro_usd"]):
            micro[0] += 1

    for r in rows:   # 1차 — 확신·표준 등급, 탐색 몫을 남긴다
        if len(picked) >= n - explore:
            break
        if r["conv"] in ("H", "C"):
            why = fits(r)
            if why:
                skipped.setdefault(r["id"], why)
            else:
                take(r, "본선")
    ids = {r["id"] for r in picked}
    ns = lambda r: min(((pri.get("types") or {}).get(ty) or {}).get("n", 0) for ty in r["types"]) if r["types"] else 0
    rest = [r for r in rows if r["id"] not in ids]
    rest.sort(key=lambda r: (ns(r) >= int(s["explore_min_samples"]), RANK[r["conv"]], -r["composite"]))   # 표본이 적은 원천 먼저(배우는 자리)
    n_exp = 0
    for r in rest:   # 2차 — 탐색 몫(정확히 explore자리까지 — 1차가 상한에 걸려 모자란 자리는 3차 보충이 채운다)
        if len(picked) >= n or n_exp >= explore:
            break
        why = fits(r)
        if why:
            skipped.setdefault(r["id"], why)
        else:
            take(r, "탐색")
            n_exp += 1
    ids = {r["id"] for r in picked}
    for relax in (False, True):   # 3차 — 남는 자리(상한 지킴 → 시장 할당만 지킴)
        for r in rows:
            if len(picked) >= n:
                break
            if r["id"] in ids:
                continue
            why = fits(r, relax)
            if why:
                skipped.setdefault(r["id"], why)
            else:
                take(r, "보충" if not relax else "보충(상한 풂)")
                ids.add(r["id"])
    order = {id(r): k for k, r in enumerate(rows)}
    picked.sort(key=lambda r: order.get(id(r), 0))
    rejects = [{"id": r["id"], "name": r["name"], "stage": "관문·적신호", "reason": "; ".join(r["kills"]), "composite": r["composite"]} for r in killed[:25]]
    rejects += [{"id": r["id"], "name": r["name"], "stage": "위원회", "reason": skipped.get(r["id"], "순위 밖"), "composite": r["composite"]}
                for r in rows if r["id"] not in ids][:25]
    LAST.clear()
    LAST.update({"date": today.isoformat(), "picks": picked, "rejects": rejects,
                 "funnel": {"sourced": len(rows) + len(killed), "killed": len(killed), "passed": len(rows),
                            "tiers": dict(Counter(r["conv"] for r in rows)), "picked": len(picked),
                            "picked_tiers": dict(Counter(r["conv"] for r in picked)), "slots": dict(Counter(r["slot"] for r in picked)),
                            "markets": dict(Counter(r["market"] for r in picked)), "ai_share": round(sum(1 for r in picked if r["ai"]) / len(picked), 2) if picked else None}})
    return picked


# ---------- ⑦ 아이디어 장부 ----------
def card_text(r, today):
    f, b = r["feat"], r["best"]
    changed = [b["why"]]
    if f.get("sur"):
        st = surprise_streak(f["sur"])
        changed.append(f"EPS 서프라이즈 {f['sur'][0]:+.1f}%(" + (f"{abs(st)}분기 연속 {'상회' if st > 0 else '하회'}" if abs(st) >= 2 else "연속 아님") + ")")
    rc = rec_change(f)
    if rc is not None and abs(rc) >= 0.05:   # 5%p 미만 변화는 카드에 쓰지 않는다(잡음)
        changed.append(f"순매수 의견 비중 3개월 {rc * 100:+.0f}%p(애널리스트 {f['n_an']}명)")
    ages = [(today - _d(x["date"])).days for x in r["ideas"] if x["family"] not in ("CAL", "FILL") and _d(x.get("date"))]
    now = [f"단서 {min(ages)}일 전" if ages else "명부 순환(탐색)"]
    cal = sorted(_d(x["date"]) for x in r["ideas"] if x["family"] == "CAL" and _d(x.get("date")))
    if cal:
        now.append(f"실적 {cal[0].isoformat()}({(cal[0] - today).days}일 뒤)")
    priced = []
    if isinstance(f.get("fpe"), (int, float)) and f["fpe"] > 0:
        medmap, medall = _med_fpe(today)
        med = medmap.get(r["sector"]) or medall
        priced.append(f"Fwd P/E {f['fpe']:.1f}" + (f"(비교 중앙 {med:.1f})" if med else ""))
    if isinstance(f.get("pfcf"), (int, float)) and f["pfcf"] > 0:
        priced.append(f"FCF 수익률 {1 / f['pfcf']:.1%}")
    if isinstance(f.get("hi52"), (int, float)) and isinstance(f.get("price"), (int, float)) and f["hi52"] > 0:
        priced.append(f"52주 고점 대비 {f['price'] / f['hi52'] - 1:+.0%}")
    if isinstance(f.get("r26"), (int, float)):
        priced.append(f"26주 {f['r26']:+.0%}")
    if isinstance(f.get("r13"), (int, float)):
        priced.append(f"13주 {f['r13']:+.0%}")
    risk = [w for w, _ in r["penalties"]] or ["적신호 없음"]
    return {"changed": " · ".join(changed), "why_now": " · ".join(now), "priced_in": " · ".join(priced) or "미확인(자료 없음)", "risk": ", ".join(risk),
            "thesis": " / ".join(r.get("archetypes") or []) or "미분류"}   # 유형 이름 안에 '·'가 있어 ' / '로 나눈다


def record(today, picks=None, rejects=None):
    """카드 장부(jsonl)·기각 장부·슬레이트 문서(outputs/discovery/daily_new_<날짜>.md)"""
    picks = LAST.get("picks", []) if picks is None else picks
    rejects = LAST.get("rejects", []) if rejects is None else rejects
    DISC.mkdir(parents=True, exist_ok=True)
    with CARDS.open("a", encoding="utf-8") as fh:
        for r in picks:
            t = card_text(r, today)
            f = r["feat"]
            fh.write(json.dumps({"date": today.isoformat(), "id": r["id"], "name": r["name"], "market": r["market"], "conv": r["conv"],
                                 "composite": r["composite"], "p_alpha5": r["p_alpha5"], "slot": r.get("slot"), "types": r["types"], "families": r["families"],
                                 "subs": r["subs"], "penalties": r["penalties"], "missing": r["missing"], "sector": r["sector"], "script_tier": r["tier"],
                                 "mcap_usd": f.get("mcap_usd"), "adv_usd": f.get("adv_usd"), **t}, ensure_ascii=False) + "\n")
    with REJECTS.open("a", encoding="utf-8") as fh:
        for x in rejects:
            fh.write(json.dumps({"date": today.isoformat(), **x}, ensure_ascii=False) + "\n")
    OUTD.mkdir(parents=True, exist_ok=True)
    fn = LAST.get("funnel") or {}
    L = [f"# Chiip 신규 발굴 슬레이트 {today.isoformat()} — IB식 깔때기(ADR-055)", "",
         f"- 깔때기: 소싱 {fn.get('sourced')}종목 → 관문·적신호 탈락 {fn.get('killed')} → 통과 {fn.get('passed')}(등급 {fn.get('tiers')}) → 선정 {fn.get('picked')}",
         f"- 선정 등급 {fn.get('picked_tiers')} · 자리 {fn.get('slots')} · 시장 {fn.get('markets')} · AI 밸류체인 비중 {fn.get('ai_share')}",
         "- 등급: H 확신 · C 표준 · X 탐색. P(알파≥5.0)는 미보정 사전 확률(성적표가 보정). 점수는 발굴 순서용 판단 보조이며 매수 권유가 아님.", "",
         "| # | 종목 | 시장 | 등급 | 점수 | P(α≥5) | 계열 | 논리 유형 | 무엇이 바뀌었나 | 왜 지금 | 무엇이 반영됐나 | 위험 |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for k, r in enumerate(picks, 1):
        t = card_text(r, today)
        L.append(f"| {k} | {r['name']} ({r['id']}) | {r['market']} | {r['conv']} | {r['composite']} | {r['p_alpha5']:.0%} | "
                 f"{'·'.join(FAMILIES.get(x, x) for x in r['families']) or FAMILIES.get(r['lead_family'])} | {t['thesis']} | {t['changed'][:110]} | {t['why_now']} | {t['priced_in']} | {t['risk']} |")
    L += ["", f"## 심사표({len(SUBS)}항목, 0~10)", "", "| 종목 | " + " | ".join(SUB_KO[k] for k in SUBS) + " | 감점 |", "|---|" + "---|" * (len(SUBS) + 1)]
    for r in picks:
        L.append(f"| {r['name']} | " + " | ".join("—" if r["subs"].get(k) is None else f"{r['subs'][k]:.1f}" for k in SUBS)
                 + f" | {sum(p for _, p in r['penalties']):.1f} |")
    if rejects:
        L += ["", "## 기각 장부(상위)", "", "| 종목 | 단계 | 사유 | 점수 |", "|---|---|---|---|"]
        L += [f"| {x['name']} ({x['id']}) | {x['stage']} | {x['reason'][:80]} | {x['composite']} |" for x in rejects[:20]]
    (OUTD / f"daily_new_{today.strftime('%Y%m%d')}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    if not PRIORS.exists() or (today - (_d((_jl(PRIORS) or {}).get("as_of")) or date(2000, 1, 1))).days > int(fcfg()["prior"]["refresh_days"]):
        attrib(write=True, today=today)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    today = common.now_kst().date()
    if "--prefetch" in argv:
        print(f"심사 자료 {prefetch(today)}종목 받음")
    elif "--attrib" in argv:
        print(json.dumps(attrib(write="--write" in argv, today=today), ensure_ascii=False, indent=1)[:6000])
    elif "--card" in argv:
        i = argv[argv.index("--card") + 1]
        rows, killed = evaluate(today)
        for r in rows + killed:
            if r["id"] == i or dn.ticker(r["id"]) == dn.ticker(i):
                print(json.dumps({k: v for k, v in r.items() if k not in ("ideas", "best")} | {"card": card_text(r, today)}, ensure_ascii=False, indent=1, default=str))
                break
        else:
            print("후보에 없음(이미 알파를 매겼거나 원천에 없음)")
    else:
        n = int(argv[argv.index("--n") + 1]) if "--n" in argv else None
        picks = slate(today, n)
        print(json.dumps(LAST["funnel"], ensure_ascii=False))
        for k, r in enumerate(picks, 1):
            t = card_text(r, today)
            print(f"{k:2d} {r['conv']} {r['composite']:4.1f} {r['p_alpha5']:.0%} {r['market']} {r['tier']} {r['id']:<14} {r['name'][:28]:<28} "
                  f"[{'/'.join(r['families']) or r['lead_family']}] {r['slot']} · {t['changed'][:70]} · {t['risk'][:40]}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
