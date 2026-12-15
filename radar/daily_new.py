"""Chiip 신규 발굴 할당 — 하루 20종목, 한 번도 알파를 매기지 않은 종목만 (마스터 지시 2026-12-07
"요새 보면 다루는 종목만 다룬다. 하루에 20종목씩 새로운 종목을 발굴하고 알파를 산정한 이후 알파 점수가 5.0점 이상인 경우 텐배거 리포트를 쓰고
포트폴리오 조건에 부합할 경우 와치리스트에 넣고, 공시든 커버리지든 프레스든 어닝이든 지속적으로 이벤트를 팔로우업하는 구조를 만들어라")

흐름(기존 사슬에 '신규' 할당을 붙인다):
  ① 여기: 알파 판단 이력(knowledge/models/alpha/judgments/*.csv·latest.json)·대기열에 한 번도 없던 종목 20개를 고른다.
     후보 순서 — 최근 7일 Spotlight 감지(주목 점수 순) → 발굴 원천 파일(leads·rotation·enabler·quiet·insider·retail·asia·attention)
     → 그래도 모자라면 글로벌 명부(knowledge/models/universe/global.csv) 미국 종목을 날짜 시드로 돌려 채운다(같은 종목이 다시 뽑히지 않는다).
  ② v2_queue '알파 산정'(reason '신규 발굴 …', spot 2.5로 처리 순서를 앞당김) → chiip-valuation-queue가 알파를 매긴다.
  ③ 알파 ≥ 5.0 → gate.extra_focus(알파 pass)로 공시·IB 커버리지·보도자료·실적 레이더 상시 추적 + TradingView 와치리스트(tv_sync)
     + Analysis 대기열(pick_report — 업사이드 10%·손익비 1.0 관문은 그대로) → 리포트 등급이 Portfolio 조건(config/watchlist.yaml)이면 관심 종목.
  ④ 이 파일은 신규 발굴 장부(knowledge/models/discovery/daily_new.csv)에 남기고, 알파 결과를 다음 날 채워 적중률(5.0 이상 비율)을 잰다.
사용: py radar/daily_new.py            # 오늘 할당(이미 했으면 건너뜀)
      py radar/daily_new.py --dry      # 고르기만
      py radar/daily_new.py --stats    # 지난 할당의 알파 5.0 이상 비율
run_hourly 60분 — 하루 한 번(08시 이후 첫 회차)만 실제로 넣는다.

2026-12-13 개편(마스터 지시 "Pulse의 신규 종목 발굴 체계가 더 타이트하고 적극적으로 … 하루 20개 … 미국 15개 이상·일본 2개 이하·유럽연합·영국 2개 이하·한국 1개 이하",
"Fiscal.ai에서 재무 지표와 어닝콜·콘퍼런스콜 스크립트를 제공하는 종목을 우선 … 또는 IR 채널에서 실적 결산 스크립트와 Q&A 스크립트를 제공하는 기업 위주", ADR-051):
  ⓐ 이벤트 원천 먼저 — Pulse P0~P2 알림(최근 event_days일)·대기열의 사건 항목(8-K 실적·IB 콘퍼런스·주목 감지)·실적 일정 → 그다음 발굴 원천 파일 → 명부 순환은 마지막
     사건 종류(어닝·프레스·콘퍼런스·MOU·M&A·내러티브·테마)를 표시하고, 여러 원천이 겹치면(수렴) 점수를 올린다.
  ⓑ 스크립트 제공 등급 — A(Fiscal 재무+전문 또는 회사 IR 실적 스크립트·Q&A) > U(미확인) > B(재무만) > N(없음). A·U 안에서 사건 종목 → 명부 순환.
     미확인 상위 종목은 하루 한 번 Pulse가 Fiscal.ai로 확인한다(--cov-code → execute_code → --cov-put), 마감(cov_deadline_hour)이 지나면 미확인인 채로 할당.
  ⓒ 시장 할당 — config/daily_new.yaml quota(미국 ≥15, 일본 ≤2, EU·영국 ≤2, 한국 ≤1, 그 밖 0). 본토 중국 A주는 넣지 않는다.
  ⓓ 대기열에만 있고 알파가 없는 사건 종목도 신규로 고를 수 있다(전에는 대기열에 있으면 빠졌다 — 8-K 실적 종목이 신규 할당에서 사라졌다).
사용 추가: py radar/daily_new.py --status      # 오늘 할당·확인 대기 상태(JSON)
          py radar/daily_new.py --cov-code    # 확인할 종목의 Fiscal.ai 코드(execute_code에 그대로)
          py radar/daily_new.py --cov-put <파일>   # 결과 저장 → 바로 할당
"""
import csv
import json
import random
import re
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

ROOT = common.ROOT
DAILY_N = 20
SPOT = 2.5          # 대기열 처리 순서 — Spotlight 문턱(1.5)보다 위, 실적 단독(2.0)보다 위
STATE = "daily_new"
LOG = ROOT / "knowledge" / "models" / "discovery" / "daily_new.csv"
DISC = ROOT / "knowledge" / "models" / "discovery"
JUDG = ROOT / "knowledge" / "models" / "alpha" / "judgments"
QUEUE_IS_SEEN = False
SOURCES = ["leads.csv", "rotation_candidates.json", "enabler_latest.json", "quiet_latest.json", "insider_latest.json",
           "retail_latest.json", "asia_candidates.json", "attention_latest.json"]


def seen_ids():
    """알파를 한 번이라도 매겼거나 대기 중이거나 신규 할당을 받은 종목"""
    s = set()
    for f in JUDG.glob("*.csv"):
        with f.open(encoding="utf-8", newline="") as fh:
            s |= {r["id"] for r in csv.DictReader(fh) if r.get("id")}
    try:
        s |= set((json.loads((ROOT / "knowledge" / "models" / "alpha" / "latest.json").read_text(encoding="utf-8")).get("rows") or {}))
    except (OSError, ValueError):
        pass
    if QUEUE_IS_SEEN:   # 2026-12-13: 꺼 둔다 — 대기열의 사건 종목(알파 미산정)도 신규 발굴로 고른다(ⓓ)
        try:
            s |= {x["id"] for x in json.loads((common.STATE / "v2_queue.json").read_text(encoding="utf-8"))}
        except (OSError, ValueError):
            pass
    if LOG.exists():
        with LOG.open(encoding="utf-8", newline="") as fh:
            s |= {r["id"] for r in csv.DictReader(fh)}
    return s


def _ids_in(obj, out):
    """JSON 어디에 있든 'id' 값(회사 id 모양)을 순서대로"""
    if isinstance(obj, dict):
        v = obj.get("id") or obj.get("cand_id")
        if isinstance(v, str) and "-" in v and len(v) < 40:
            out.append((v, obj.get("name") or obj.get("company") or v))
        for x in obj.values():
            _ids_in(x, out)
    elif isinstance(obj, list):
        for x in obj:
            _ids_in(x, out)


def event_candidates(today):
    """ⓐ 이벤트 원천 — (id, 이름, 이유, 가중치). Pulse 알림 → 대기열 사건 항목 → 실적 일정"""
    out = []
    days = int(cfg().get("event_days", 3))
    since = (today - timedelta(days=days)).isoformat()
    try:
        alerts = json.loads((common.STATE / "alerts.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        alerts = {}
    lv = {"P0": 3.0, "P1": 2.5, "P2": 1.5}
    for a in alerts.values():
        if a.get("level") not in lv or str(a.get("published_at") or a.get("sent_at") or "")[:10] < since:
            continue
        ents = a.get("entities") or []
        if isinstance(ents, str):   # "['co-skhynix']" 꼴로 저장된 것도 있다
            ents = re.findall(r"[a-z]{2,5}-[\w.\-]+", ents)
        why = f"Pulse {a['level']} {a.get('doc_type') or ''}: {str(a.get('title') or '')[:70]}"
        for e in ents:
            out.append((e, e, why, lv[a["level"]] + (0.5 if event_cat(why + str(a.get("what") or "")) else 0)))
    try:
        q = json.loads((common.STATE / "v2_queue.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        q = []
    for x in q:
        r = str(x.get("reason") or "")
        if x.get("kind") == "알파 산정" and not r.startswith("신규 발굴") and str(x.get("event_at") or x.get("added") or "")[:10] >= since:
            if re.search(r"Acquisition Corp|Acquisition Co\b|SPAC|Blank Check", r, re.I):
                continue   # 기업 인수 목적 회사 — 사업·어닝콜이 없다
            out.append((x["id"], x.get("name") or x["id"], f"사건 대기열: {r[:80]}", 1.5 + 0.25 * len(event_cat(r))))
    try:
        ev = json.loads((ROOT / "knowledge" / "models" / "earnings" / "upcoming.json").read_text(encoding="utf-8")).get("events") or []
    except (OSError, ValueError):
        ev = []
    for e in ev:
        if e.get("id"):
            out.append((e["id"], e.get("name") or e["id"], f"어닝 일정 {e.get('date_kst') or e.get('date')}: {e.get('title') or ''}", 1.5))
    return out


def candidates(today):
    out = list(event_candidates(today))   # ⓐ 이벤트 원천 먼저(2026-12-13)
    p = DISC / "spotlight_log.csv"   # ① 최근 7일 주목 감지
    if p.exists():
        since = (today - timedelta(days=7)).isoformat()
        with p.open(encoding="utf-8", newline="") as fh:
            rows = [r for r in csv.DictReader(fh) if r.get("date", "") >= since and r.get("id")]
        rows.sort(key=lambda r: -float(r.get("score") or 0))
        out += [(r["id"], r.get("name") or r["id"], f"주목 감지 {r.get('date')} {r.get('cats')}", 2.0) for r in rows]
    for name in SOURCES:   # ② 발굴 원천 파일
        f = DISC / name
        if not f.exists():
            continue
        found = []
        try:
            if f.suffix == ".csv":
                with f.open(encoding="utf-8", newline="") as fh:
                    for r in csv.DictReader(fh):
                        i = r.get("id") or r.get("cand_id")
                        if i:
                            found.append((i, r.get("name") or r.get("company") or i))
            else:
                _ids_in(json.loads(f.read_text(encoding="utf-8")), found)
        except (OSError, ValueError):
            continue
        out += [(i, n, f"발굴 원천 {name}", 1.0) for i, n in found]
    g = ROOT / "knowledge" / "models" / "universe" / "global.csv"   # ③ 명부 순환(미국, 날짜 시드)
    if g.exists():
        with g.open(encoding="utf-8", newline="") as fh:
            us = [(r["id"], r["name"] or r["code"]) for r in csv.DictReader(fh) if r["market"] == "us" and r.get("name") and not _shell(r)]
        random.Random(today.toordinal()).shuffle(us)
        out += [(i, n, "글로벌 명부 순환(미국)", 0.0) for i, n in us]
    return out


_SHELL = ("ACQUISITION", " TRUST", " FUND", "WARRANT", " UNITS", " ETF", "PREFERRED", " NOTES", "CAPITAL CORP",
          " REIT", "BANCORP", "BANCSHARES")   # 2026-12-13 추가: 리츠·은행 지주(Fwd 이익 배수·어닝콜 기준 밖)·'… AC'(SPAC) — 순환 표본만, 사건 종목은 거르지 않는다


def _shell(r):
    """명부 순환에서 뺄 것 — 기업 인수 목적 회사(SPAC)·신탁·펀드·워런트·우선주·채권형(2026-12-08: 순환 표본에 이런 이름이 섞여 알파 산정 몫을 낭비)"""
    n = f" {str(r.get('name') or '').upper()}"
    c = str(r.get("code") or "").upper()
    return (any(s in n for s in _SHELL) or any(n.rstrip().endswith(x) for x in (" AC", " REIT")) or "-" in c or "." in c
            or (len(c) == 5 and c[-1] in "UWRP"))   # 5자 끝 P = 우선주(2026-12-12 BWBBP·ONBPP)   # 5자 끝 U·W·R = SPAC 유닛·워런트·권리


_TK = None


def ticker(i):
    """id → 시장:티커 — 같은 회사의 다른 id(co-onto·us-onto)를 한 종목으로 본다"""
    global _TK
    if _TK is None:
        _TK = {}
        g = ROOT / "knowledge" / "models" / "universe" / "global.csv"
        if g.exists():
            with g.open(encoding="utf-8", newline="") as fh:
                for r in csv.DictReader(fh):
                    _TK[r["id"]] = f"{r['market']}:{r['code'].upper()}"
        for path in ("config/valuation.yaml", "config/earnings_watch.yaml"):
            y = common.load_yaml(path) or {}
            for u in (y.get("universe") or []) + (y.get("extra") or []):
                c = str(u.get("code") or "").upper()
                if c.endswith(".US"):
                    _TK[u["id"]] = "us:" + c[:-3]
    if i in _TK:
        return _TK[i]
    if i.startswith("us-"):
        return "us:" + i[3:].upper()
    return i


def pick_v1(today, n=DAILY_N):
    """2026-12-07 판(순서대로 20개) — 2026-12-13 pick()으로 바뀜, 코드 삭제 금지라 남긴다"""
    seen, got, ids = seen_ids(), [], set()
    seen_tk = {ticker(x) for x in seen}
    for i, name, why in candidates(today):
        if i in seen or i in ids or ticker(i) in seen_tk:
            continue
        ids.add(i)
        seen_tk.add(ticker(i))
        got.append({"id": i, "name": name, "why": why})
        if len(got) >= n:
            break
    return got


# ---------- 2026-12-13 개편(ADR-051) ----------
def cfg():
    return common.load_yaml("config/daily_new.yaml") or {}


def _funnel_on():
    """IB식 발굴 깔때기(radar/ib_funnel.py, ADR-055, 2026-12-15) — config/daily_new.yaml funnel.enabled"""
    return bool((cfg().get("funnel") or {}).get("enabled"))


EVENT_CATS = [   # 마스터가 든 사건 종류(2026-12-13 "어닝, 프레스, 콘퍼런스, MOU, M&A, 내러티브, 테마")
    ("어닝", r"실적|어닝|earnings|決算|業績|가이던스|guidance|上方修正|下方修正|results|trading.?update|pre.?close|interim|half.?year|full.?year|잠정"),   # 8-K 자체는 어닝이 아니다(항목 2.02만 '실적')
    ("프레스", r"보도자료|press|newsroom|IR 자료"),   # 8-K 항목 7.01(공정 공시 자료)은 프레스로 센다
    ("콘퍼런스", r"콘퍼런스|conference|investor day|IR 질의응답|説明会|summit|fireside"),
    ("MOU", r"MOU|양해각서|협약|제휴|partnership|공급 계약|중요 계약|contract|수주|award|합작"),
    ("M&A", r"인수|합병|M&A|acqui|merger|매각|divest|spin.?off|분할|carve.?out|takeover|tender offer|공개매수|買収|売却|譲渡|"
            r"\bsale of\b|\bto (buy|sell)\b|\bbuys?\b|\bsell(s|ing)?\b.{0,60}\b(business|unit|division|stake|segment|operations|assets)\b"),   # 2026-12-14 BKR 'Sell … Business'가 프레스로만 잡힘
    ("내러티브", r"내러티브|narrative|SNS|커뮤니티|retail|관심|주목|숏 리포트"),
    ("테마", r"테마|theme|정책|규제|policy|관세|tariff|보조금"),
]


def event_cat(text):
    t = str(text or "")
    return [k for k, rx in EVENT_CATS if re.search(rx, t, re.I)]


# 알파 재산정 대상에서 뺄 잡문서 — IR 자료실·뉴스룸 수집이 실적과 무관한 설명서·사례·채용·블로그를 '보도자료'로 넣는다
# (2026-12-14 마스터 지시 "고쳐라": 인피니언 펌웨어 설명서·지멘스 사례 문서·BAE 보안 블로그가 하루 재산정 몫을 먼저 씀)
JUNK_RX = (r"manual|user.?guide|datasheet|data sheet|application note|case stud|brochure|white.?paper|webinar|podcast|"
           r"\bblog\b|\bcareers?\b|\bjobs?\b|\bvacanc|\b(engineer|technician|specialist|intern|manager|analyst) in [A-Z]|"
           r"\bhow (does|do|to|can)\b|testing your|\btips\b|\bstudents?\b|learning and skills|cookie|privacy|terms of use|"
           r"compliance conference|sustainability report|esg report|code of conduct|\[인터뷰\]|채용|사례 연구|사용 설명서")
# 사건 무게 — 같은 날 몫(rescore_daily_max)을 무게 큰 사건부터 쓴다. '프레스'만 걸린 일반 보도자료는 맨 뒤
CAT_WEIGHT = {"어닝": 3, "M&A": 3, "MOU": 2, "콘퍼런스": 1, "테마": 1, "내러티브": 1, "프레스": 0}
MATERIAL_RX = (r"\$\s?[\d.,]+\s?(billion|million|bn|mn|[BM])\b|£\s?[\d.,]+|€\s?[\d.,]+|억|조 원|approv|clearance|FDA|launch|"
               r"agreement|order|wins?\b|record|guidance|dividend|buyback|자사주|배당|승인|출시|수주")


def is_junk(text):
    return bool(re.search(JUNK_RX, str(text or ""), re.I))


def event_weight(text, cats=None):
    """재산정 순서용 무게: 사건 종류 최댓값 + 금액·승인·수주 같은 실질 단어 1"""
    cats = event_cat(text) if cats is None else cats
    return max([CAT_WEIGHT.get(c, 0) for c in cats] or [0]) + (1 if re.search(MATERIAL_RX, str(text or ""), re.I) else 0)


EU = {"eu", "de", "fr", "it", "es", "nl", "be", "at", "ie", "pt", "fi", "se", "dk", "gr", "cz", "pl", "hu", "lu", "ro", "sk", "si",
      "ee", "lv", "lt", "hr", "bg", "cy", "mt", "uk", "gb"}
_REG = None


def _regions():
    """co- id → 지역(config/valuation.yaml·earnings_watch.yaml region, ADR 명단은 미국)"""
    global _REG
    if _REG is None:
        _REG = {}
        for path in ("config/valuation.yaml", "config/earnings_watch.yaml"):
            y = common.load_yaml(path) or {}
            for u in (y.get("universe") or []) + (y.get("extra") or []):
                if u.get("id") and u.get("region"):
                    _REG[u["id"]] = str(u["region"]).lower()
                if u.get("id") and u.get("sec_ticker"):
                    _REG[u["id"]] = "us"
        for k in ((common.load_yaml("config/adr.yaml") or {}).get("adr") or {}):
            _REG[k] = "us"
    return _REG


_LISTED = None


def listed(i):
    """상장 확인 — 글로벌 명부·Fiscal 키·감시 목록(코드 있음)에 있는 id만. 비상장(eu-mbda 등 알림 엔티티)은 넣지 않는다"""
    global _LISTED
    if _LISTED is None:
        ticker("x")
        _LISTED = set(_TK or {})
        _LISTED |= set(((common.load_yaml("config/fiscal_keys.yaml") or {}).get("keys") or {}))
        for path in ("config/valuation.yaml", "config/earnings_watch.yaml"):
            y = common.load_yaml(path) or {}
            _LISTED |= {u["id"] for u in (y.get("universe") or []) + (y.get("extra") or []) if u.get("id") and u.get("code")}
    return i in _LISTED or ticker(i) in {ticker(x) for x in ()} or (i.startswith("us-") and _gexch().get(i) is not None)


def market(i):
    """할당 시장 — us·jp·eu(EU+영국)·kr·cn(본토, 제외)·other"""
    t = ticker(i)
    p = t.split(":")[0] if ":" in t else i.split("-")[0]
    if p == "asia":
        p = (i.split("-") + ["", ""])[1]
    if p == "co":
        p = _regions().get(i, "other")
    p = {"ko": "kr", "kq": "kr", "ks": "kr", "jpx": "jp", "t": "jp", "gb": "eu", "uk": "eu"}.get(p, p)
    if p in ("us", "jp", "kr", "cn"):
        return p
    return "eu" if p in EU else "other"


COV = DISC / "script_cov.csv"
COV_F = ["id", "key", "fin", "call", "ir", "via", "checked"]
_GX = None


def _gexch():
    global _GX
    if _GX is None:
        _GX = {}
        g = ROOT / "knowledge" / "models" / "universe" / "global.csv"
        if g.exists():
            with g.open(encoding="utf-8", newline="") as fh:
                for r in csv.DictReader(fh):
                    if r["market"] == "us" and r.get("exchange") in ("NYSE", "NASDAQ"):
                        _GX[r["id"]] = f"{r['exchange']}_{r['code'].upper()}"
                        _GX["us:" + r["code"].upper()] = _GX[r["id"]]
    return _GX


def fiscal_key(i):
    k = (((common.load_yaml("config/fiscal_keys.yaml") or {}).get("keys") or {}).get(i) or {}).get("key")
    return k or _gexch().get(i) or _gexch().get(ticker(i))


def cov_load():
    d = {}
    if COV.exists():
        with COV.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                d[r["id"]] = r
    return d


def cov_seed():
    """이미 아는 스크립트 제공 — Fiscal 전문 게재 기록(transcripts.json)·일본 IR 질의응답 수집(jp_ir_qa.json)"""
    out = {}
    try:
        for e in (json.loads((common.STATE / "transcripts.json").read_text(encoding="utf-8")).get("events") or {}).values():
            if e.get("id") and (e.get("paragraphs") or 0) > 0:
                out[e["id"]] = {"fin": "1", "call": "1", "via": "fiscal 전문 기록"}
    except (OSError, ValueError):
        pass
    try:
        for k, v in (json.loads((common.STATE / "jp_ir_qa.json").read_text(encoding="utf-8")).get("companies") or {}).items():
            if v.get("seen"):
                out.setdefault(k, {})["ir"] = "1"
                out[k]["via"] = (out[k].get("via", "") + " IR Q&A").strip()
    except (OSError, ValueError):
        pass
    return out


def tier(i, cov=None, seed=None, today=None):
    """A = Fiscal 재무+전문 또는 IR 스크립트 · U = 미확인 · B = 재무만 · N = 없음"""
    cov = cov_load() if cov is None else cov
    seed = cov_seed() if seed is None else seed
    r = {**(seed.get(i) or {}), **{k: v for k, v in (cov.get(i) or {}).items() if v not in ("", None)}}
    if today and r.get("checked") and r["checked"] < (today - timedelta(days=int(cfg().get("cov_ttl_days", 90)))).isoformat():
        r = seed.get(i) or {}
    if r.get("ir") == "1" or (r.get("fin") == "1" and r.get("call") == "1"):
        return "A"
    if r.get("fin") == "1":
        return "B"
    if r.get("fin") == "0" and r.get("call") == "0" and r.get("ir") != "1":
        return "N"
    return "U"


def ranked(today):
    """사건 수렴·가중치로 묶고 → (A·U 먼저, 사건 → 명부 순환, 등급, 점수) 순서. 이미 알파를 매겼거나 할당된 종목은 뺀다"""
    if _funnel_on():   # 2026-12-15 IB식 깔때기(ADR-055) — 아래 2026-12-13 판은 funnel.enabled: false일 때
        import ib_funnel
        return ib_funnel.ranked(today)
    seen = seen_ids()
    seen_tk = {ticker(x) for x in seen}
    agg, order = {}, []
    for c in candidates(today):
        i, name, why = c[0], c[1], c[2]
        w = c[3] if len(c) > 3 else 0.0
        if i in seen or ticker(i) in seen_tk or not listed(i):
            continue
        key = ticker(i)
        if key not in agg:
            agg[key] = {"id": i, "name": name, "why": why, "w": w, "n": 0, "ev": set(), "idx": len(order), "rot": why.startswith("글로벌 명부")}
            order.append(key)
        a = agg[key]
        a["n"] += 1
        a["ev"] |= set(event_cat(why)) if not why.startswith("글로벌 명부") else set()
        if w > a["w"]:
            a["w"], a["why"] = w, why
        if a["name"] == a["id"] and name != i:
            a["name"] = name
        if not why.startswith("글로벌 명부"):
            a["rot"] = False
    cov, seed = cov_load(), cov_seed()
    rk = {"A": 0, "U": 1, "B": 2, "N": 3}
    rows = []
    for k in order:
        a = agg[k]
        t = tier(a["id"], cov, seed, today)
        score = a["w"] + 0.5 * (a["n"] - 1) + 0.3 * len(a["ev"])
        rows.append({"id": a["id"], "name": a["name"], "why": a["why"], "market": market(a["id"]), "tier": t, "events": sorted(a["ev"]),
                     "score": round(score, 2), "_k": (rk[t] >= 2, a["rot"], rk[t], -score, a["idx"])})
    rows.sort(key=lambda r: r["_k"])
    return rows


def pick(today, n=None):
    """하루 n종목 — 시장 할당(config/daily_new.yaml quota) 안에서 순위대로. 본토 중국은 넣지 않는다"""
    if _funnel_on():   # 2026-12-15 IB식 깔때기 — 위원회 규칙(시장 할당·등급·섹터·계열·초소형 상한·탐색 몫)
        import ib_funnel
        return [{k: v for k, v in r.items() if k not in ("ideas", "best", "feat", "subs", "penalties", "kills")} for r in ib_funnel.slate(today, n)]
    c = cfg()
    n = n or int(c.get("n", DAILY_N))
    q = c.get("quota") or {}
    cap = {m: int((q.get(m) or {}).get("max", n if m == "us" else 0)) for m in ("us", "jp", "eu", "kr", "other")}
    cap["cn"] = 0
    cnt, got = {}, []
    for r in ranked(today):
        m = r["market"]
        if cnt.get(m, 0) >= cap.get(m, 0):
            continue
        cnt[m] = cnt.get(m, 0) + 1
        got.append({k: v for k, v in r.items() if k != "_k"})
        if len(got) >= n:
            break
    return got


def cov_pending(today):
    """할당 순위 상위에서 스크립트 제공 미확인(U) + Fiscal 키를 아는 종목 — 하루 cov_check_max개"""
    c = cfg()
    mx = int(c.get("cov_check_max", 40))
    st = common.load_state(STATE, {})
    if st.get("cov_done") == today.isoformat():
        return []
    out = []
    for r in ranked(today)[: mx * 3]:
        if r["tier"] == "U" and r["market"] != "cn":
            k = fiscal_key(r["id"])
            if k:
                out.append({"id": r["id"], "key": k})
        if len(out) >= mx:
            break
    return out


COV_JS = """async () => {
  // Pulse 신규 발굴 스크립트 제공 확인(radar/daily_new.py --cov-code, ADR-051) — 종목당 2회: 분기 손익 + IR 이벤트(전문 목록). 본문은 받지 않는다.
  const ITEMS = __ITEMS__, FIN_MIN = __FIN__, out = [];
  const one = async it => {
    const r = { id: it.id, key: it.key, fin: null, call: null, last_call: null, err: null };
    try {
      const f = await codemode.company_financials_standardized({ statementType: "income-statement", companyKey: it.key, periodType: "quarterly" });
      r.fin = (((f && f.data) || []).length >= FIN_MIN) ? 1 : 0;
    } catch (e) { const m = String(e && e.message || e); if (/not found|invalid|no data/i.test(m)) r.fin = 0; else r.err = m.slice(0, 90); }
    try {
      const ev = await codemode.company_ir_events({ companyKey: it.key });
      const tr = (Array.isArray(ev) ? ev : []).filter(x => x.resourceType === "transcript");
      r.call = tr.length ? 1 : 0; r.last_call = tr.length ? (tr[0].eventDate || null) : null;
    } catch (e) { const m = String(e && e.message || e); if (/not found|invalid|no data/i.test(m)) r.call = 0; else r.err = (r.err ? r.err + " | " : "") + m.slice(0, 90); }
    out.push(r);
  };
  for (let i = 0; i < ITEMS.length; i += 6) await Promise.all(ITEMS.slice(i, i + 6).map(one));
  console.log(JSON.stringify({ checked: out.length, rows: out }));
}"""


def cov_code(today=None):
    today = today or common.now_kst().date()
    st = common.load_state(STATE, {})
    items = st.get("cov_keys") if st.get("cov_pending") == today.isoformat() and st.get("cov_keys") else cov_pending(today)
    return COV_JS.replace("__ITEMS__", json.dumps(items)).replace("__FIN__", str(int(cfg().get("fin_min_quarters", 4)))), len(items)


def cov_put(path, today=None):
    """execute_code 출력 → script_cov.csv. 한도·네트워크 오류(err, fin·call 둘 다 null)는 적지 않는다(미확인 유지)"""
    today = today or common.now_kst().date()
    raw = Path(path).read_text(encoding="utf-8")
    m = re.search(r"\{.*\}", raw, re.S)
    d = json.loads(m.group(0)) if m else {}
    maxage = (today - timedelta(days=int(cfg().get("call_max_age_days", 400)))).isoformat()
    cov = cov_load()
    n = 0
    for r in d.get("rows") or []:
        if r.get("fin") is None and r.get("call") is None:
            continue
        call = r.get("call")
        if call == 1 and r.get("last_call") and str(r["last_call"])[:10] < maxage:
            call = 0   # 전문이 오래됐다 — 지금은 콜을 안 하거나 Fiscal이 안 올린다
        old = cov.get(r["id"]) or {}
        cov[r["id"]] = {"id": r["id"], "key": r.get("key") or "", "fin": "" if r.get("fin") is None else str(r["fin"]),
                        "call": "" if call is None else str(call), "ir": old.get("ir", ""), "via": "fiscal 확인", "checked": today.isoformat()}
        n += 1
    COV.parent.mkdir(parents=True, exist_ok=True)
    with COV.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COV_F)
        w.writeheader()
        for r in cov.values():
            w.writerow({k: r.get(k, "") for k in COV_F})
    if n == 0 and any(r.get("err") for r in d.get("rows") or []):
        return -1   # 전부 한도·오류(예: Fiscal 주간 한도, 월 09:00 KST 초기화) — 확인 대기를 남겨 다음 회차가 다시 한다(마감이 지나면 미확인인 채로 할당)
    st = common.load_state(STATE, {})
    st.update({"cov_done": today.isoformat(), "cov_pending": None, "cov_keys": []})
    common.save_state(STATE, st)
    return n


def status(today=None):
    today = today or common.now_kst().date()
    st = common.load_state(STATE, {})
    return {"today": today.isoformat(), "allocated": st.get("date") == today.isoformat(), "n": st.get("n") if st.get("date") == today.isoformat() else 0,
            "markets": st.get("markets"), "tiers": st.get("tiers"),
            "cov_pending": len(st.get("cov_keys") or []) if st.get("cov_pending") == today.isoformat() else 0,
            "deadline_hour": int(cfg().get("cov_deadline_hour", 11)), "funnel": _funnel_on(), "conv": st.get("conv") if st.get("date") == today.isoformat() else None}


def run(today=None, dry=False, force=False):
    today = today or common.now_kst().date()
    st = common.load_state(STATE, {})
    if st.get("date") == today.isoformat() and not dry:
        return ("오늘 할당 끝", 0)
    if _funnel_on() and not dry:   # IB식 깔때기 — 할당 전 회차마다 미국 상위 후보 심사 자료(Finnhub 무료 지표)를 시간 예산 안에서 미리 받는다
        try:
            import ib_funnel
            if common.now_kst().hour >= int(ib_funnel.fcfg()["prefetch"]["from_hour"]):
                ib_funnel.prefetch(today)
        except Exception as exc:
            common.record_health("src-funnel-prefetch", False, f"{type(exc).__name__}: {exc}"[:200])
    if common.now_kst().hour < 8 and not dry:
        return ("08시 전", 0)
    if not dry and not force:   # ⓑ 스크립트 제공 확인 대기 — 마감 전이면 Pulse가 확인할 때까지 기다린다
        need = cov_pending(today)
        if need and common.now_kst().hour < int(cfg().get("cov_deadline_hour", 11)):
            st.update({"cov_pending": today.isoformat(), "cov_keys": need})
            common.save_state(STATE, st)
            return (f"스크립트 제공 확인 대기 {len(need)}종목(Pulse --cov-code)", 0)
    rows = pick(today)
    if dry:
        return (rows, 0)
    sys.path.insert(0, str(ROOT / "scripts" / "valuation" / "v2"))
    import alpha_watch
    q_new = 0
    for r in rows:
        q_new += bool(alpha_watch.enqueue(r["id"], r["name"], f"신규 발굴 {today.isoformat()}: {r['why']}"[:380], "알파 산정"))
    q = alpha_watch.load_queue()
    pick_ids = {r["id"] for r in rows}
    for x in q:
        if x["id"] in pick_ids and x["kind"] == "알파 산정":
            x["spot"] = max(float(x.get("spot") or 0), SPOT)
    alpha_watch.QUEUE.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    new_file = not LOG.exists()
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=["date", "id", "name", "why"])
        if new_file:
            w.writeheader()
        for r in rows:
            tag = f" [{r.get('market', '')}·{r.get('tier', '')}{('·' + r['conv'] + ' ' + str(r.get('composite'))) if r.get('conv') else ''}{('·' + '/'.join(r['events'])) if r.get('events') else ''}]" if r.get("market") else ""
            w.writerow({"date": today.isoformat(), "id": r["id"], "name": r["name"], "why": (r["why"] + tag)[:300]})
    mk = {}
    for r in rows:
        mk[r.get("market", "?")] = mk.get(r.get("market", "?"), 0) + 1
    st.update({"date": today.isoformat(), "n": len(rows), "markets": mk, "tiers": {t: sum(1 for r in rows if r.get("tier") == t) for t in "AUBN"},
               "cov_pending": None, "cov_keys": []})
    if _funnel_on():   # 피치 카드·기각 장부·슬레이트 문서·사전값(7일마다)
        try:
            import ib_funnel
            ib_funnel.record(today)
            st["conv"] = dict(ib_funnel.LAST.get("funnel", {}).get("picked_tiers") or {})
        except Exception as exc:
            common.record_health("src-funnel-record", False, f"{type(exc).__name__}: {exc}"[:200])
    common.save_state(STATE, st)
    return (f"신규 {len(rows)}종목 할당 · 시장 {mk} · 대기열 {q_new}", 0)


def stats():
    if not LOG.exists():
        return {}
    try:
        rows = (json.loads((ROOT / "knowledge" / "models" / "alpha" / "latest.json").read_text(encoding="utf-8")).get("rows") or {})
    except (OSError, ValueError):
        rows = {}
    with LOG.open(encoding="utf-8", newline="") as fh:
        log = list(csv.DictReader(fh))
    scored = [r for r in log if r["id"] in rows and rows[r["id"]].get("total") is not None]
    hit = [r for r in scored if float(rows[r["id"]]["total"]) >= 5.0]
    return {"할당": len(log), "알파 산정 완료": len(scored), "5.0 이상": len(hit), "5.0 이상 종목": [r["id"] for r in hit][-20:]}


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if "--status" in argv:
        print(json.dumps(status(), ensure_ascii=False))
    elif "--cov-code" in argv:
        code, n = cov_code()
        print(code if n else "// 확인할 종목 없음")
    elif "--cov-put" in argv:
        n = cov_put(argv[argv.index("--cov-put") + 1])
        if n < 0:
            print("스크립트 제공 확인 실패(한도·오류) — 다음 Pulse 회차에 다시, 마감 뒤엔 미확인인 채로 할당: " + run()[0])
        else:
            print(f"스크립트 제공 확인 {n}종목 저장 · " + run(force=True)[0])
    elif "--stats" in argv:
        print(json.dumps(stats(), ensure_ascii=False, indent=1))
    elif "--dry" in argv:
        for r in run(dry=True)[0]:
            print(r["id"], r.get("market", ""), r.get("tier", ""), "/".join(r.get("events") or []), r["name"], "·", r["why"])
    else:
        print(run()[0])
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
