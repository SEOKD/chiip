"""오늘 텐배거 리포트 종목 고르기 (예약 작업 chiip-tenbagger-report, 매일 06·13·20시 — 2026-10-31 마스터 지시, 이전 하루 3건)
같은 날 앞 회차가 --done으로 기록한 종목은 30일 규칙으로 빠지므로 회차마다 다른 종목이 나온다.

우선순위(같은 종목은 30일 안에 다시 쓰지 않는다 — outputs/tenbagger/reports/log.csv):
  1. 마스터 요청 대기열 knowledge/models/tenbagger/report_queue.txt (한 줄에 티커 또는 id, 먼저 쓴 것부터)
     수동 지시는 '키 | new 또는 reissue | 메모'로 쓰고 30일 규칙을 넘는다. reissue의 메모는 기존 리포트 이름이다(2026-11-02 마스터 지시, docs/channels/tenbagger.md)
  1-2. 마스터 노션 Stocks — 오늘 ±7일 어닝콜 스크립트 + 컨센서스가 입력된 종목(콜 날짜가 가까운 순, 그 콜 이후 리포트가 없으면 30일 안이라도 다시 쓴다 — 2026-10-30 마스터 지시)
  2. 텐배거 추적 목록 watch.csv의 진행 중 후보 중 리포트가 없는 것
  3. 알파 잠재력 최신 점수(knowledge/models/alpha/latest.json) 5.0 이상, 점수 높은 순
  4. 마스터 보유 종목(config/portfolio.yaml) 중 오래 안 쓴 것
  5. 후보가 바닥나면(주 21건) 알파 5.0 미만 산정 종목, 그다음 알파 5.0 이상 중 7일 지난 종목
2026-12-14 마스터 지시: 회차당 2종목(PER_RUN), 신규 알파 5.0 이상은 알파 높은 순(ALPHA_TOP), 업사이드·등급과 무관하게 발행(ANY_GRADE — 사전 거름·발행 관문 끔)
사용: py scripts/tenbagger/pick_report.py            → JSON 한 줄(id·name·ticker·reason)
      py scripts/tenbagger/pick_report.py --n [2]    → 이번 회차 종목 목록(기록 없음, 미리 보기)
      py scripts/tenbagger/pick_report.py --done <id> <ticker> <html 경로> <치입 판단 한 줄>   → log.csv에 기록, 대기열에서 제거
      py scripts/tenbagger/pick_report.py --blocked <id> "<막힌 이유>"   → 이 종목을 BLOCK_HOURS 동안 건너뛴다(2026-11-18: ASML이 13·18·22시 세 회차 모두 같은 관문에서 멈췄다)
      py scripts/tenbagger/pick_report.py --unblock <id>
"""
import csv
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
LOG = ROOT / "outputs" / "tenbagger" / "reports" / "log.csv"
QUEUE = ROOT / "knowledge" / "models" / "tenbagger" / "report_queue.txt"
FIELDS = ["date", "id", "ticker", "html", "view"]
REPEAT_DAYS = 30
MIN_UPSIDE = 0.10    # 업사이드 +10% 미만 종목은 Analysis로 다루지 않는다(마스터 지시 2026-11-29 "업사이드가 +10% 이상인 종목만 다뤄라") — 마스터 요청 대기열은 예외
MIN_RR = 1.0        # 손익비 1.0 미만도 다루지 않는다(마스터 지시 2026-12-01 "업사이드가 10%에다가 손익비 1.0 이상인 종목을 Analysis 리포트로")
# 2026-12-07 마스터 지시 "Buy 문턱을 +15%로 고정하지 마라 … IB 리서치 하우스 방식" — 관문 = 리포트 IB식 등급(ib_rating.py) Buy·Strong Buy + 알파 5.0 이상 + 손익비 1.0 이상.
# 업사이드 숫자 문턱은 없다. 남은 숫자 조건은 바닥뿐(업사이드 음수·손익비 1.0 미만이면 Buy가 될 수 없다)
MIN_UPSIDE, MIN_RR = 0.0, 1.0
GRADES = ("Strong Buy", "Buy")
# 2026-12-14 마스터 지시 "요새 Analysis 리포트에 걸리는 종목이 너무 없다. 알파가 5.0점 넘는 종목 중에 알파 점수 최상위권 종목 두 개를
# 업사이드와 Neutral과 무관하게 쓰도록 하라. 신규 종목 위주로 다뤄라" — 같은 날 회차 8종목(CRWD·SpaceX·TDY·PSN·BLDR·HRB·INOD·AVT)이
# 리포트를 다 만든 뒤 IB식 Buy 관문에서 멈췄다. 되돌리려면 아래 둘을 False로(코드 삭제 금지라 끄는 방식)
ANY_GRADE = True     # 업사이드·등급 관문을 끈다: 사전 거름(low_upside·v2_fail), 업사이드·등급 막힘 기록, 발행 관문(v2_to_report --merge) — 등급은 리포트에 그대로 적는다
ALPHA_TOP = True     # 신규 후보 순서 = 알파 높은 순(같은 점수 안에서 스크립트 등급 → Pulse 언급 → 최근 산정). 끄면 2026-12-13 순서(스크립트 등급 먼저)
PER_RUN = 2          # 회차당 리포트 수 — `--n` 기본값
UPSIDE_DAYS = 120    # 등급 원장의 지난 업사이드를 이 기간까지 믿는다(그 뒤 종가로 다시 환산)
REPEAT_MIN_DAYS = 7    # 주중 매시간 회차에서 후보가 바닥났을 때만 — 이보다 짧으면 같은 내용 반복이다


def recent(today, days=REPEAT_DAYS):
    if not LOG.exists():
        return set()
    cut = (today - timedelta(days=days)).isoformat()
    with LOG.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["date"] >= cut]
    import report_request   # 마스터 요청 리포트(Pulse가 씀, 정기 순번에는 안 셈)도 30일 재선정 금지에는 넣는다(2026-11-15)
    return {r["id"] for r in rows} | {r["ticker"] for r in rows if r.get("ticker")} | report_request.recent_ids(cut)


def low_upside(today, uni):
    """지난 리포트 목표주가 기준 지금 업사이드가 MIN_UPSIDE 미만인 id·티커 — 고르기 전에 거른다(2026-11-29).
    목표주가 = 원장 가격 × (1 + 업사이드), 지금 가격 = knowledge/models/valuation/prices/<id>.csv 마지막 종가(없으면 원장 업사이드 그대로)"""
    led = ROOT / "knowledge" / "models" / "tenbagger" / "rating_ledger.csv"
    if not led.exists():
        return set()
    cut = (today - timedelta(days=UPSIDE_DAYS)).isoformat()
    last = {}
    with led.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("date", "") >= cut and r.get("upside") not in (None, ""):
                last[r["ticker"]] = r
    ids = {}
    for k, u in uni.items():
        ids.setdefault(str(u.get("ticker") or ""), k)
    out = set()
    for tk, r in last.items():
        up = float(r["upside"])
        eid = ids.get(tk)
        try:
            px0 = float(r.get("price") or 0)
            pf = ROOT / "knowledge" / "models" / "valuation" / "prices" / f"{eid}.csv"
            if px0 > 0 and eid and pf.exists():
                rows = [x for x in pf.read_text(encoding="utf-8").splitlines()[1:] if x.strip()]
                px = float(rows[-1].split(",")[1]) if rows else 0
                if px > 0:
                    up = px0 * (1 + up) / px - 1
        except (ValueError, IndexError):
            pass
        try:
            rr = float(r.get("rr") or "nan")
        except ValueError:
            rr = float("nan")
        if up < MIN_UPSIDE or rr < MIN_RR or r.get("rating") not in GRADES:
            out |= {tk} | ({eid} if eid else set())
    seen = set(last) | {ids.get(tk) for tk in last}
    out |= {k for k in v2_fail() if k not in seen}   # 리포트가 없는 종목은 v2 밸류에이션이 있으면 그것으로 미리 거른다(2026-12-01)
    return out


def v2_fail(d=None):
    """v2 밸류에이션(knowledge/models/valuation/v2/<id>.json)의 시나리오로 미리 잰 업사이드·손익비가 관문 미달인 id
    업사이드 = Σ 확률 × v0 − 1(v0 = 내재가치 ÷ 시가), 손익비 = (강세 v0 − 1) ÷ (1 − 약세 v0). 약세 v0 ≥ 1이면 하방 없음(통과)"""
    d = d or ROOT / "knowledge" / "models" / "valuation" / "v2"
    out = set()
    for f in Path(d).glob("*.json"):
        try:
            v = json.loads(f.read_text(encoding="utf-8"))
            if str(v.get("as_of") or "")[:10] < (date.today() - timedelta(days=45)).isoformat():
                continue   # 45일 넘은 평가는 시가가 달라 쓰지 않는다
            sc = v.get("scenarios") or {}
            up = sum(float(v["prob"]) * float(v["v0"]) for v in sc.values()) - 1
            bull, bear = float(sc["bull"]["v0"]), float(sc["bear"]["v0"])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        rr = (bull - 1) / (1 - bear) if bear < 1 else float("inf")
        if up < MIN_UPSIDE or rr < MIN_RR:
            out.add(f.stem)
    return out


def _universe():
    out = {}
    for p in ("config/valuation.yaml", "config/earnings_watch.yaml"):
        d = yaml.safe_load((ROOT / p).read_text(encoding="utf-8")) or {}
        for u in (d.get("universe") or []) + (d.get("extra") or []):
            code = u.get("code") or u.get("jp_code") or ""
            out.setdefault(u["id"], {"id": u["id"], "name": u.get("name"), "ticker": code.replace(".US", "") if code else None})
    disc = yaml.safe_load((ROOT / "config" / "discovery.yaml").read_text(encoding="utf-8")) if (ROOT / "config" / "discovery.yaml").exists() else {}
    for t in (disc or {}).get("themes") or []:   # Chiip Ten-bagger Discovery 후보(일본·대만·한국 포함, 2026-10-29)
        for c in t.get("candidates") or []:
            out.setdefault(c["id"], {"id": c["id"], "name": c["name"], "ticker": str(c.get("code")), "market": c.get("market")})
    rc = ROOT / "knowledge" / "models" / "discovery" / "rotation_candidates.json"   # 섹터 순환 후보(2026-11-13) — 알파가 붙으면 티커로 리포트를 쓸 수 있게
    if rc.exists():
        for v in (json.loads(rc.read_text(encoding="utf-8")).get("sectors") or {}).values():
            for r in v.get("rows") or []:
                cid = "us-" + "".join(ch for ch in str(r.get("ticker", "")).lower() if ch.isalnum())
                out.setdefault(cid, {"id": cid, "name": r.get("name"), "ticker": r.get("ticker"), "market": "us"})
    for k, v in adr_map().items():   # ADR 우선 — 리포트 티커·시장은 미국 ADR, 본주 코드는 local_code로만(2026-12-12)
        if k in out:
            out[k] = {**out[k], "local_code": out[k].get("ticker"), "ticker": v["ticker"], "market": "us", "adr_ratio": v.get("ratio")}
    return out


def adr_map():
    """비미국 본주 id → 미국 ADR 정보(2026-12-12 마스터 지시 "ADR 종목은 본주보다 ADR 중심으로 봐라(미국 증시가 중심)").
    기본 = config/valuation.yaml에서 region이 US가 아니고 sec_ticker가 있는 종목, config/adr.yaml이 비율·추가 종목을 덧붙인다"""
    m = {}
    d = yaml.safe_load((ROOT / "config" / "valuation.yaml").read_text(encoding="utf-8")) or {}
    for u in (d.get("universe") or []) + (d.get("extra") or []):
        if u.get("sec_ticker") and str(u.get("region") or "").upper() != "US":
            m[u["id"]] = {"ticker": str(u["sec_ticker"]).upper(), "ratio": None}
    a = ROOT / "config" / "adr.yaml"
    for k, v in ((yaml.safe_load(a.read_text(encoding="utf-8")) or {}).get("adr") or {} if a.exists() else {}).items():
        m[k] = {**m.get(k, {}), **v, "ticker": str(v.get("ticker") or m.get(k, {}).get("ticker")).upper()}
    return m


def canon(eid, _m=None):
    """같은 회사의 ADR id(us-asx)와 본주 id(co-ase)를 본주 id 하나로 — 중복·건너뜀·작성 기록을 한 회사로 센다"""
    m = adr_map() if _m is None else _m
    for k, v in m.items():
        if eid == k or eid == "us-" + v["ticker"].lower() or str(eid).upper() == v["ticker"]:
            return k
    return eid


def ever_reported():
    """한 번이라도 Analysis를 쓴 id·티커(log.csv 전체)"""
    if not LOG.exists():
        return set()
    with LOG.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    return {r["id"] for r in rows} | {(r.get("ticker") or "").upper() for r in rows if r.get("ticker")}


PULSE_DAYS = 7


def pulse_hits(today):
    """최근 PULSE_DAYS일 Pulse P0·P1 알림에 나온 종목 → 건수(radar/state/alerts.json)"""
    f = ROOT / "radar" / "state" / "alerts.json"
    if not f.exists():
        return {}
    cut = (today - timedelta(days=PULSE_DAYS)).isoformat()
    out = {}
    for a in json.loads(f.read_text(encoding="utf-8")).values():
        if a.get("level") in ("P0", "P1") and str(a.get("published_at") or "")[:10] >= cut:
            for e in a.get("entities") or []:
                out[e] = out.get(e, 0) + 1
    return out


def fresh_pick(today, uni, done, alpha_rows, th):
    """신규 발굴 — 한 번도 Analysis로 다루지 않은 종목을 먼저(마스터 지시 2026-12-02 "Analysis가 계속 다뤘던 종목만 다룬다. Pulse, Ten-bagger와 연동해 새로운 종목을 발굴해라").
    ① Ten-bagger 알파 5.0 이상인데 리포트가 없던 종목(Pulse 언급 많은 순, 같으면 알파 순)
    ② Pulse P0·P1에 최근 7일 나왔는데 알파 점수가 없는 종목 → needs_alpha: 알파를 먼저 산정하고 5.0 이상일 때만 쓴다"""
    ever = ever_reported()
    hits = pulse_hits(today)

    m = adr_map()

    def new(k, tk):
        tk = tk or (k[3:].upper() if k.startswith("us-") else "")
        return (not reported_before(k, tk, ever, m) and k not in done and str(tk or "") not in done and canon(k, m) not in done
                and not kr_no_script(k, uni))
    a = [(k, v) for k, v in alpha_rows.items() if (v.get("total") or 0) >= th and new(k, (uni.get(k) or {}).get("ticker"))]
    tiers = script_tiers(today, [k for k, _ in a])   # 2026-12-13: 스크립트 제공(Fiscal 재무+전문 또는 IR 실적 스크립트·Q&A) 먼저 — ADR-051
    tier_n = lambda k: {"A": 0, "U": 1, "B": 2, "N": 3}.get(tiers.get(k, "U"), 1)
    week = lambda v: -(v.get("scored_on") and int(v["scored_on"]) or 0) // 7
    if ALPHA_TOP:   # 2026-12-14 마스터 지시 "알파 점수 최상위권 종목 두 개" — 알파가 먼저, 스크립트 등급은 같은 점수 안에서만
        a.sort(key=lambda kv: (-round(kv[1].get("total") or 0, 2), tier_n(kv[0]), -hits.get(kv[0], 0), week(kv[1])))
    else:
        a.sort(key=lambda kv: (tier_n(kv[0]), -hits.get(kv[0], 0), week(kv[1]), -(kv[1].get("total") or 0)))
    if a:
        k, v = a[0]
        u = uni.get(k, {})
        return {"id": k, "name": v.get("name") or u.get("name"), "ticker": u.get("ticker"), "script": tiers.get(k, "U"),
                "reason": f"신규 발굴 — 알파 {v.get('total')}" + (f"(신규 알파 5.0 이상 {len(a)}종목 중 최고)" if ALPHA_TOP else "")
                          + f", 첫 Analysis, 스크립트 {SCRIPT_TXT.get(tiers.get(k, 'U'))}" + (f", Pulse 최근 {PULSE_DAYS}일 {hits[k]}건" if hits.get(k) else "")}
    b = [(k, n) for k, n in hits.items() if k not in alpha_rows and new(k, (uni.get(k) or {}).get("ticker"))]
    b.sort(key=lambda kn: -kn[1])
    if b:
        k, n = b[0]
        u = uni.get(k, {})
        tk = u.get("ticker") or (k.split("-")[-1] if k.startswith("asia-") else None)   # asia-tw-8299 → 8299(대만), 이름은 알림 원문으로 확인
        return {"id": k, "name": u.get("name") or k, "ticker": tk, "needs_alpha": True,
                "reason": f"신규 발굴 — Pulse 최근 {PULSE_DAYS}일 P0·P1 {n}건, 알파 미산정(먼저 산정 → 5.0 이상일 때만)"}
    return None


EVENT_LOG = ROOT / "knowledge" / "models" / "discovery" / "event_rescore.csv"
SCRIPT_TXT = {"A": "제공(Fiscal 재무+전문 또는 IR 스크립트)", "U": "미확인", "B": "재무만", "N": "없음"}


def script_tiers(today, ids):
    """radar/daily_new.tier — A·U·B·N(ADR-051). 실패하면 전부 U"""
    try:
        sys.path.insert(0, str(ROOT / "radar"))
        import daily_new
        cov, seed = daily_new.cov_load(), daily_new.cov_seed()
        return {i: daily_new.tier(i, cov, seed, today) for i in ids}
    except Exception:
        return {}


def event_pick(today, uni, done, alpha_rows, th):
    """기존 종목 이벤트 — Analysis를 쓴 적 있는 종목에 사건이 떠 알파를 다시 매겼고(event_rescore.csv) 그 점수가 5.0 이상이며
    재산정이 지난 리포트보다 뒤인 종목(마스터 지시 2026-12-13 "기존 리스트에 있는 종목의 이벤트 … 알파 점수를 산정하고 5.0점 이상인 종목 중에 하나"). 신규 발굴 다음 순위"""
    f = EVENT_LOG
    if not f.exists():
        return None
    last = {}
    if LOG.exists():
        with LOG.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                last[r["id"]] = max(last.get(r["id"], ""), r["date"])
    with f.open(encoding="utf-8", newline="") as fh:
        ev = [r for r in csv.DictReader(fh) if r.get("date", "") >= (today - timedelta(days=14)).isoformat()]
    best = None
    for r in sorted(ev, key=lambda r: r["date"], reverse=True):
        k = r["id"]
        v = alpha_rows.get(k) or {}
        tk = (uni.get(k) or {}).get("ticker")
        if k in done or str(tk or "") in done or (v.get("total") or 0) < th or kr_no_script(k, uni):
            continue
        if str(v.get("scored_on") or "") < r["date"].replace("-", "") or last.get(k, "") >= r["date"]:
            continue   # 아직 재산정 전이거나, 그 사건 뒤에 이미 리포트를 썼다
        if best is None or (v.get("total") or 0) > (alpha_rows.get(best[0]) or {}).get("total", 0):
            best = (k, r)
    if not best:
        return None
    k, r = best
    v, u = alpha_rows.get(k) or {}, uni.get(k) or {}
    return {"id": k, "name": v.get("name") or u.get("name"), "ticker": u.get("ticker"),
            "reason": f"기존 종목 이벤트({r['events']}) — 재산정 알파 {v.get('total')}(전 {r.get('alpha_before')}), 지난 리포트 {last.get(k) or '없음'}"}


IB_COV = ROOT / "knowledge" / "models" / "tenbagger" / "ib_coverage_queue.csv"
IB_COV_DAILY = 2      # 하루 Analysis 3회차 중 IB 커버리지 몫 상한 — 나머지는 Pulse 발굴·이벤트 몫(ADR-051). 바꾸려면 여기
IB_COV_DAYS = 45      # 올라온 지 이만큼 지난 커버리지는 꺼내지 않는다(리포트가 낡는다)


def ib_cov_pick(today, uni, done, alpha_rows):
    """노션 IB Report에 올라온 단일 기업 커버리지 중 Analysis를 한 번도 쓰지 않은 종목 — 마스터 지시 2026-12-13
    "Notion의 IB Report에도 텐배거 리포트로 안 다룬 종목의 커버리지 리포트가 올라오면 텐배거 리포트로 쓰도록".
    radar/ib_digest_feed.cov_register가 장부를 채운다. 새로 올린 것부터. 마스터가 올린 자료라 알파 5.0 문턱으로 거르지 않는다(알파는 산정해 기록) —
    발행 관문(IB식 등급 Buy 이상)은 그대로. 하루 IB_COV_DAILY건까지"""
    if not IB_COV.exists():
        return None
    with IB_COV.open(encoding="utf-8", newline="") as fh:
        q = list(csv.DictReader(fh))
    ids = {x["id"] for x in q}
    today_n = 0
    if LOG.exists():
        with LOG.open(encoding="utf-8", newline="") as fh:
            today_n = sum(1 for r in csv.DictReader(fh) if r["date"] == today.isoformat() and r["id"] in ids)
    if today_n >= IB_COV_DAILY:
        return None
    ever = ever_reported()
    cut = (today - timedelta(days=IB_COV_DAYS)).isoformat()
    q = [x for x in q if x.get("status", "pending") == "pending" and x.get("added", "") >= cut]
    q.sort(key=lambda x: (x.get("added", ""), x.get("doc_date", "")), reverse=True)
    for x in q:
        k, tk = x["id"], (x.get("ticker") or "").upper()
        if k in ever or (tk and tk in ever) or k in done or (tk and tk in done) or kr_no_script(k, uni):
            continue
        u = uni.get(k) or {}
        a = (alpha_rows.get(k) or {}).get("total")
        return {"id": k, "name": x.get("name") or u.get("name"), "ticker": tk or u.get("ticker"), "ib_cov": True, "needs_alpha": a is None,
                "reason": f"IB 커버리지(노션 IB Report {x.get('added')}) — {x.get('broker') or '증권사 미확인'} {x.get('kind') or ''}"
                          f"{(' · ' + x['rating']) if x.get('rating') else ''}{(' · 목표가 ' + x['target']) if x.get('target') else ''}, 첫 Analysis"
                          + (f", 알파 {a}" if a is not None else ", 알파 미산정(산정해 기록, 문턱으로 거르지 않음)")}
    return None


def new_alpha(today=None):
    """알파 5.0 이상인데 Analysis를 한 번도 쓰지 않은 종목 id — 막힘·30일·한국 스크립트 없음은 뺀다.
    이게 남아 있으면 이미 쓴 종목(재작성·알파 상승 갱신·기존 종목 이벤트·노션 Stocks 재작성)보다 먼저 쓴다(마스터 지시 2026-12-13)"""
    today = today or date.today()
    uni = _universe()
    done = recent(today) | blocked_ids()
    al = ROOT / "knowledge" / "models" / "alpha" / "latest.json"
    d = json.loads(al.read_text(encoding="utf-8")) if al.exists() else {}
    th = float(d.get("threshold", 5.0))
    ever = ever_reported()
    m = adr_map()
    out = []
    for k, v in (d.get("rows") or {}).items():
        tk = str((uni.get(k) or {}).get("ticker") or (k[3:].upper() if k.startswith("us-") else ""))
        if (v.get("total") or 0) >= th and not reported_before(k, tk, ever, m) and k not in done and tk not in done and canon(k, m) not in done \
                and not kr_no_script(k, uni):
            out.append(k)
    return out


def reported_before(k, tk, ever=None, m=None):
    """id·티커·ADR 짝(us-asx ↔ co-ase) 어느 것으로든 Analysis를 쓴 적 있으면 True"""
    ever = ever_reported() if ever is None else ever
    m = adr_map() if m is None else m
    c = canon(k, m)
    adr_tk = str((m.get(c) or {}).get("ticker") or "").upper()
    return k in ever or c in ever or (tk and tk.upper() in ever) or (adr_tk and adr_tk in ever)


def notion_pick(today, uni):
    """마스터 노션 Stocks — 오늘 ±7일 안의 어닝콜 스크립트 + 컨센서스가 입력된 종목(scripts/tenbagger/notion_stocks.py 색인, 마스터 지시 2026-10-30).
    30일 재작성 금지 대신 '그 콜 날짜 이후에 이미 쓴 리포트가 없을 것' — 새 실적이 나왔으면 30일 안이라도 다시 쓴다"""
    import notion_stocks
    rows = []
    if LOG.exists():
        with LOG.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
    for p in notion_stocks.eligible(today):
        tk = p["ticker"].upper()
        u = next((x for x in uni.values() if (x.get("ticker") or "").upper() == tk), None)
        eid = (u or {}).get("id") or (f"us-{tk.lower()}" if not tk.isdigit() else tk)
        if any(r["date"] >= p["call_date"] and (r["id"] == eid or (r.get("ticker") or "").upper() == tk) for r in rows):
            continue
        return {"id": eid, "name": (u or {}).get("name") or p.get("company"), "ticker": tk,
                "reason": f"노션 Stocks — 어닝콜 {p['call_date']}({p.get('date_basis')})·컨센서스 입력" + (" · IB 내용 있음" if p.get("has_ib") else ""),
                "notion_page": p.get("page_id")}
    return None


def queue_lines():
    if not QUEUE.exists():
        return []
    rows = [[x.strip() for x in line.split("|")] + ["", ""] for line in QUEUE.read_text(encoding="utf-8").splitlines() if line.strip()]
    return [{"key": r[0], "mode": r[1], "note": r[2]} for r in rows]


def non_ai_turn(today):
    """최근 analysis_window_days일 리포트 중 AI 밸류체인 밖 비율이 non_ai_min 아래면 'AI 밖만 통과' 판정 함수, 아니면 None
    (2026-11-13 종목 범위 확대 1단계, config/sector_map.yaml quota, ADR-025)"""
    try:
        sys.path.insert(0, str(ROOT / "scripts" / "sectors"))
        import sector_map
    except Exception:  # noqa: BLE001
        return None
    q = sector_map.cfg().get("quota") or {}
    if not LOG.exists():
        return None
    cut = (today - timedelta(days=q.get("analysis_window_days", 7))).isoformat()
    with LOG.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["date"] >= cut]
    tags = [sector_map.tag(r["id"], r.get("ticker")) for r in rows]
    known = [t for t in tags if t]
    if not known or sum(1 for t in known if not sector_map.is_ai(t)) / len(known) >= q.get("non_ai_min", 0.4):
        return None
    return lambda cid, ticker: (lambda t: bool(t) and not sector_map.is_ai(t))(sector_map.tag(cid, ticker))


BLOCKED = ROOT / "outputs" / "tenbagger" / "reports" / "blocked.json"
BLOCK_HOURS = 20   # 막힌 종목은 이만큼 건너뛰고 다음 후보로 — 같은 날 남은 회차가 같은 종목에서 다시 멈추지 않게
# 다음 실적 시즌 전에는 풀리지 않는 사유는 길게 건너뛴다(2026-11-19 22시: 이오테크닉스가 11/16·11/19 두 번 '어닝콜 스크립트 없음'으로 회차를 날렸다)
BLOCK_LONG = {"업사이드": 24 * 14, "< 5.0": 24 * 14, "어닝콜 스크립트": 24 * 45, "Fiscal.ai에 없": 24 * 45, "Company not found": 24 * 45}   # Fiscal 미수록(OTC 등)도 다음 시즌까지(2026-11-20 Netlist)


def kr_no_script(k, uni):
    """한국 종목인데 datapack에 어닝콜 스크립트가 없으면 True — 고르기 전에 거른다(2026-11-20: 22시·재실행 두 회차가 한국 종목 3곳에서 0건).
    스크립트를 입수하면 datapack call.script{kind, source, date}를 채우면 다시 후보가 된다. 마스터 요청 대기열은 거르지 않는다"""
    u = uni.get(k) or {}
    tk = str(u.get("ticker") or "")
    if not (tk.endswith((".KO", ".KQ")) or (tk[:6].isdigit() and len(tk.split(".")[0]) == 6)):
        return False
    dp = ROOT / "knowledge" / "models" / "companies" / k / "datapack.json"
    try:
        sc = ((json.loads(dp.read_text(encoding="utf-8")).get("call") or {}).get("script") or {}) if dp.exists() else {}
    except ValueError:
        sc = {}
    return not (sc.get("source") and sc.get("kind") and sc.get("date"))


def _hours(why):
    return next((h for k, h in BLOCK_LONG.items() if k in str(why or "")), BLOCK_HOURS)


GATE_DATA = ("배수가 없", "선행 이익 없", "선행 이익이 없", "산정 불가")   # 관문 사유처럼 보여도 실은 데이터 문제(선행 이익이 없어 배수를 못 잼). '적자'만으로는 넣지 않는다(MXL: GAAP 적자지만 Fwd P/E 12.7배로 잴 수 있다)


def gate_block(why):
    """업사이드·등급 관문으로 막힌 기록인가 — ANY_GRADE(2026-12-14)면 이 막힘은 무시하고 다시 후보로 둔다.
    선행 이익이 없어 배수를 못 잰 기록은 데이터 문제라 그대로 막는다(다시 골라도 같은 이유로 멈춘다)"""
    w = str(why or "")
    return (w.startswith(("IB식 등급", "업사이드")) or "사전 관문" in w) and not any(h in w for h in GATE_DATA)


def blocked_ids(now=None):
    from datetime import datetime, timedelta as _td
    if not BLOCKED.exists():
        return set()
    now = now or datetime.now()
    d = json.loads(BLOCKED.read_text(encoding="utf-8"))
    return {k for k, v in d.items() if datetime.fromisoformat(v["at"]) + _td(hours=_hours(v.get("why"))) > now
            and not (ANY_GRADE and gate_block(v.get("why")))}


def _fix(t):
    """Windows 명령줄 인자가 깨져 들어온 한글(서로게이트) 복구 — 11/30 blocked.json 사유가 깨져 저장됐다"""
    try:
        return str(t).encode("utf-8", "surrogateescape").decode("utf-8", "replace")
    except UnicodeError:
        return str(t)


def report_low(eid, why):
    """업사이드 미달 종목을 개인 텔레그램 피드로 보고(마스터 지시 2026-11-30 "미달 종목도 텔레그램 피드로 보고하라")"""
    try:
        u = _universe().get(eid) or {}
        sys.path.insert(0, str(ROOT / "radar"))
        import notify
        nm, tk = u.get("name") or eid, u.get("ticker") or ""
        line = notify.company_line([eid]) if hasattr(notify, "company_line") else ""
        parts = ["Chiip Analysis — 업사이드 미달로 건너뜀", nm + (f"({tk})" if tk else ""), line or "",
                 f"사유: {why}", f"기준: IB식 등급 Buy 이상(상대 기대수익·밸류 교차·내러티브·거래량·촉매·위험 종합)·알파 5.0 이상·손익비 {MIN_RR} 이상만 리포트(14일 뒤 다시 후보)"]
        txt = "\n".join(x for x in parts if x)
        notify.send(txt, level="P2")
    except Exception as e:   # 보고 실패가 회차를 멈추지 않게
        print(f"[미달 보고 실패] {type(e).__name__}: {e}")


def slate_guard(eid, why, today=None):
    """슬레이트에서 고른 종목은 '업사이드 사전 관문'으로 막지 않는다(2026-12-12 — LGN·ASX가 --choose로 뽑힌 뒤 옛 사전 관문
    '선정 ÷ 현재 1.3~1.4배'로 다시 걸러져 리포트 0건). 사전 업사이드는 --slate-set에서 한 번만 재고, 뽑힌 뒤의 판정은
    전체 리포트의 IB식 등급(v2_to_report 관문)이 한다. 사전 업사이드가 틀렸으면 --slate-set <id> upside=<값>으로 고치고 --choose"""
    if "사전 관문" not in why:
        return None
    # 옛 사전 관문(Fwd 배수가 동종 중앙의 1.3배 이내)은 폐지(2026-12-12 마스터 지시 "옛 사전 관문 … 제외하라") — 어떤 종목도 이 사유로 막지 않는다
    return (f"사전 관문은 폐지됐다 — {eid}는 전체 리포트를 쓰고 v2_to_report 등급 관문(업사이드 0% 이상·알파 5.0·IB식 Buy 이상)에 맡긴다. "
            f"슬레이트 사전 업사이드가 틀렸으면 --slate-set {eid} upside=<소수> note=<근거> 뒤 --choose")


def block(eid, why):
    from datetime import datetime
    why = _fix(why)
    if "업사이드" in why:
        report_low(eid, why)
    d = json.loads(BLOCKED.read_text(encoding="utf-8")) if BLOCKED.exists() else {}
    d[eid] = {"at": datetime.now().isoformat(timespec="minutes"), "why": why}
    BLOCKED.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")


MOVE_MIN = 0.15   # 재작성 허용 — 지난 리포트 가격 대비 종가 변화(2026-12-08)


def moved(eid, ticker):
    """지난 리포트(등급 원장) 가격 대비 지금 종가 변화율 — ±MOVE_MIN 이상이면 그 값, 아니면 None(새 사건 없음)"""
    led = ROOT / "knowledge" / "models" / "tenbagger" / "rating_ledger.csv"
    pf = ROOT / "knowledge" / "models" / "valuation" / "prices" / f"{eid}.csv"
    if not led.exists() or not pf.exists():
        return None
    px0 = None
    with led.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("ticker") == ticker and r.get("price"):
                px0 = float(r["price"])
    rows = [x for x in pf.read_text(encoding="utf-8").splitlines()[1:] if x.strip()]
    try:
        px = float(rows[-1].split(",")[1])
    except (IndexError, ValueError):
        return None
    if not px0 or px <= 0:
        return None
    ch = px / px0 - 1
    return ch if abs(ch) >= MOVE_MIN else None


def new_unscored(today, n=10):
    """신규 발굴 장부(radar/daily_new.py)에 올랐는데 아직 알파가 없는 종목 — 최근 할당부터 n개"""
    log = ROOT / "knowledge" / "models" / "discovery" / "daily_new.csv"
    al = ROOT / "knowledge" / "models" / "alpha" / "latest.json"
    if not log.exists():
        return []
    rows = (json.loads(al.read_text(encoding="utf-8")).get("rows") or {}) if al.exists() else {}
    with log.open(encoding="utf-8", newline="") as f:
        ids = [r["id"] for r in csv.DictReader(f) if r.get("id")]
    return [i for i in reversed(ids) if i not in rows][:n]


def pick(today=None, exclude=()):
    """exclude = 이번 회차에 이미 고른 id·티커(`--n`이 두 번째 종목을 미리 볼 때)"""
    today = today or date.today()
    excl = {str(x) for x in exclude if x}
    done = recent(today) | blocked_ids() | excl   # 막힌 종목은 다음 후보로(2026-11-18)
    uni = _universe()
    for q in queue_lines():
        key = q["key"]
        if key in excl:
            continue
        if q["mode"] or key not in done:
            hit = uni.get(key) or next((u for u in uni.values() if (u.get("ticker") or "").upper() == key.upper()), None)
            base = hit or {"id": f"us-{key.lower()}" if key.isalpha() and q["mode"] else key, "name": key, "ticker": key}
            return {**base, "reason": "마스터 요청 대기열", **({"mode": q["mode"], "note": q["note"]} if q["mode"] else {})}
    if not ANY_GRADE:   # 2026-12-14 마스터 지시 "업사이드와 Neutral과 무관하게" — 끈다
        done = done | low_upside(today, uni)   # Buy 등급 문턱(업사이드·손익비) 미달은 대기열 밖에서 고르지 않는다(2026-11-29 → 2026-12-07 Buy 문턱)
    al = ROOT / "knowledge" / "models" / "alpha" / "latest.json"
    d = json.loads(al.read_text(encoding="utf-8")) if al.exists() else {}
    th = float(d.get("threshold", 5.0))
    tk2id = {str(u.get("ticker") or "").upper(): k for k, u in uni.items()}

    def alpha_ok(k, tk=None):
        """알파 5.0 이상만 대기열 밖에서 고른다(마스터 지시 2026-11-30 "Chiip Ten-bagger 시스템에서 알파 점수 5.0 이상 받는 종목이어야 한다")"""
        row = (d.get("rows") or {}).get(k) or (d.get("rows") or {}).get(tk2id.get(str(tk or "").upper()), {})
        return (row.get("total") or 0) >= th
    hit = ib_cov_pick(today, uni, done, d.get("rows") or {})   # 노션 IB Report 커버리지 신규 종목(2026-12-13)
    if hit:
        return hit
    hit = fresh_pick(today, uni, done, d.get("rows") or {}, th)   # 신규 발굴 먼저(2026-12-02)
    if hit:
        return hit
    hit = notion_pick(today, uni)
    if hit and alpha_ok(hit["id"], hit.get("ticker")) and hit["id"] not in excl and str(hit.get("ticker") or "") not in excl:
        return hit
    hit = event_pick(today, uni, done, d.get("rows") or {}, th)   # 기존 종목 이벤트 → 재산정 알파 5.0 이상(2026-12-13)
    if hit:
        return hit
    tb = ROOT / "knowledge" / "models" / "tenbagger" / "watch.csv"
    if tb.exists():
        with tb.open(encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                if r.get("status") != "종료" and r.get("cand_id") and r["cand_id"] not in done and (r.get("ticker") or "") not in done and alpha_ok(r["cand_id"], r.get("ticker")):   # 후보 번호(TB-…)와 티커 둘 다로 중복 확인(2026-10-30 INIO 재선택 버그)
                    return {"id": r["cand_id"], "name": r.get("company"), "ticker": r.get("ticker"), "reason": "텐배거 추적 후보"}
    cov = yaml.safe_load((ROOT / "config" / "coverage.yaml").read_text(encoding="utf-8")) if (ROOT / "config" / "coverage.yaml").exists() else {}
    for c in (cov or {}).get("companies") or []:   # 발굴 위원회 통과(커버리지 focus) — 아직 리포트가 없으면 우선
        if c.get("stage", "focus") == "focus" and c["id"] not in done and alpha_ok(c["id"], c.get("code")):
            return {"id": c["id"], "name": c.get("name"), "ticker": str(c.get("code")), "market": c.get("market"), "reason": "Chiip Ten-bagger 커버리지"}
    if al.exists():
        rows = sorted(((k, v) for k, v in (d.get("rows") or {}).items() if (v.get("total") or 0) >= float(d.get("threshold", 5.0))),
                      key=lambda kv: -(kv[1].get("total") or 0))
        bal = non_ai_turn(today)
        rows = [(k, v) for k, v in rows if not kr_no_script(k, uni)]
        for k, v in rows:
            if k not in done and (not bal or bal(k, uni.get(k, {}).get("ticker"))):
                u = uni.get(k, {})
                return {"id": k, "name": v.get("name") or u.get("name"), "ticker": u.get("ticker"),
                        "reason": f"알파 {v.get('total')}(최고 순" + (", 섹터 균형 — 최근 7일 AI 밖 리포트 부족)" if bal else ")")}
        for k, v in rows:   # AI 밖 후보가 없으면 원래대로
            if k not in done:
                u = uni.get(k, {})
                return {"id": k, "name": v.get("name") or u.get("name"), "ticker": u.get("ticker"), "reason": f"알파 {v.get('total')}(최고 순)"}
    pf = yaml.safe_load((ROOT / "config" / "portfolio.yaml").read_text(encoding="utf-8")) or {}
    for h in pf.get("holdings") or []:
        if h.get("status", "보유") == "보유" and h["id"] not in done and h["ticker"] not in done and alpha_ok(h["id"], h["ticker"]):
            return {"id": h["id"], "name": h["name"], "ticker": h["ticker"], "reason": "보유 종목"}
    if al.exists():
        scored = sorted(((k, v) for k, v in (d.get("rows") or {}).items() if v.get("total") is not None and (uni.get(k) or {}).get("ticker")), key=lambda kv: -kv[1]["total"])
        for k, v in scored:
            if False and v["total"] < th and k not in done and uni[k]["ticker"] not in done:   # 알파 5.0 미만은 고르지 않는다(2026-11-30) — 코드 삭제 금지라 끈다
                return {"id": k, "name": v.get("name") or uni[k].get("name"), "ticker": uni[k]["ticker"], "reason": f"알파 {v['total']}(5.0 이상 후보 소진)"}
        soon = recent(today, REPEAT_MIN_DAYS) | blocked_ids() | excl | (set() if ANY_GRADE else low_upside(today, uni))   # 막힌 종목·원장 업사이드 +10% 미만도 재작성에서 뺀다(2026-12-01 — AXTI·WDC가 관문 미달인데 다시 뽑혔다)
        for k, v in scored:   # 재작성은 지난 리포트 뒤 새 사건(주가 ±15%)이 있을 때만(마스터 지시 2026-12-08 "왤케 한 번 다뤘던 종목만 리포트로 쓰나?" → "유입 넓혀")
            if v["total"] >= th and k not in soon and uni[k]["ticker"] not in soon and moved(k, uni[k]["ticker"]):
                return {"id": k, "name": v.get("name") or uni[k].get("name"), "ticker": uni[k]["ticker"], "reason": f"알파 {v['total']}(후보 소진, 지난 리포트 뒤 주가 {moved(k, uni[k]['ticker']):+.0%} — 재작성)"}
    new = new_unscored(today)
    if new:   # 후보가 없으면 같은 종목을 되풀이하지 않고 신규 발굴 종목에 알파를 먼저 매긴다 — 지시문 docs/tasks/chiip-tenbagger-report.md '후보 소진'
        return {"id": None, "action": "score_new", "ids": new, "reason": f"후보 소진 — 신규 발굴 {len(new)}종목 알파 산정 후 다시 고른다"}
    return {"id": None, "reason": f"후보 없음(알파 5.0 이상·업사이드 관문 통과 후보 소진 — 시장 전체 스크리너로)"}


# ---------- 회차 슬레이트(마스터 지시 2026-12-11) ----------
# "Analysis 태스크 한 번 가동할 때 20개의 종목을 발굴하고 그 중 알파 점수와 업사이드 %가 가장 높으면서 구매등급이 Buy 이상인 종목을 두 개 정해 리포트를 써라.
#  두 개 종목 가운데 하나 이상은 반드시 신규 종목이어야 한다. 발굴하는 20개 종목 가운데 신규 종목 비중이 80% 이상(16개 이상)이어야 한다."
# 신규 = Analysis 리포트를 한 번도 쓰지 않은 종목(log.csv 전체 id·티커에 없음).
SLATE_N, SLATE_NEW_MIN, SLATE_PICK = 50, 40, 2   # 2026-12-12 마스터 재지시 "50개의 종목을 발굴 … 신규 종목 비중이 80% 이상(40개 이상)" (같은 날 30·24, 12-11의 20·16에서)
SLATE_US_MIN = 20   # 2026-12-12 마스터 지시 "발굴하는 30개 종목 가운데 미국주식이 20개 이상이어야 한다" — 50종목으로 늘린 뒤에도 20개 하한 그대로(새 지시 없음)
SLATE_DIR = ROOT / "outputs" / "tenbagger" / "reports" / "slates"


def _slate_path(today=None):
    return SLATE_DIR / f"{(today or date.today()).isoformat()}.json"


def slate_load(today=None):
    p = _slate_path(today)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def slate_save(s, today=None):
    SLATE_DIR.mkdir(parents=True, exist_ok=True)
    _slate_path(today).write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


def build_slate(today=None):
    """50종목(신규 40개 이상·미국 20개 이상) — 신규: 리포트 없는 알파 5.0 이상 → Pulse P0·P1 미산정 → 신규 발굴 장부 미산정 → 발굴 원천·명부 순환.
    기존(최대 10개): 알파 5.0 이상 리포트 종목 중 지난 리포트 뒤 주가 ±15%. 같은 날 앞 회차 슬레이트에 있던 종목은 다시 넣지 않는다"""
    today = today or date.today()
    uni = _universe()
    ever = ever_reported()
    prev = slate_load(today) or {"runs": []}
    used = {c["id"] for r in prev["runs"] for c in r["cands"]}
    am = adr_map()
    skip = {canon(x, am) for x in recent(today) | blocked_ids() | used} | recent(today) | blocked_ids() | used
    al = ROOT / "knowledge" / "models" / "alpha" / "latest.json"
    d = json.loads(al.read_text(encoding="utf-8")) if al.exists() else {}
    rows, th = d.get("rows") or {}, float(d.get("threshold", 5.0))
    for k, v in am.items():   # ADR id(us-asx)의 알파는 본주 id(co-ase)로 모은다 — 둘 다 있으면 최신 산정일 쪽
        u = "us-" + v["ticker"].lower()
        if u in rows:
            a_, b_ = rows.pop(u), rows.get(k)
            rows[k] = a_ if not b_ or str(a_.get("date") or a_.get("as_of") or "") >= str(b_.get("date") or b_.get("as_of") or "") else b_
    tk = lambda k: str((uni.get(k) or {}).get("ticker") or "")
    try:
        sys.path.insert(0, str(ROOT / "radar"))
        import daily_new as dn
        ticker_of = dn.ticker
    except Exception:
        dn, ticker_of = None, (lambda i: i)
    seen_tk = set()

    def ok(k):
        t = ticker_of(k)
        if k in skip or tk(k) in skip or t in seen_tk or kr_no_script(k, uni) or k.startswith("cn-"):   # 중국 본토 A주 제외(마스터 메모)
            return False
        seen_tk.add(t)
        return True

    def is_new(k):
        al_ = {k, canon(k, am)} | ({"us-" + am[canon(k, am)]["ticker"].lower(), am[canon(k, am)]["ticker"]} if canon(k, am) in am else set())
        return not (al_ & ever) and tk(k).upper() not in ever and not any(x.upper() in ever for x in al_)

    def is_us(k):
        m = (uni.get(k) or {}).get("market")
        return str(ticker_of(k)).startswith("us:") or m == "us" or (not m and k.startswith("us-"))

    new, old = [], []
    hits = pulse_hits(today)
    a = sorted(((k, v) for k, v in rows.items() if (v.get("total") or 0) >= th and is_new(k)), key=lambda kv: (-hits.get(kv[0], 0), -(kv[1].get("total") or 0)))
    src = [(k, "신규 — 알파 %.1f, 첫 Analysis" % (v.get("total") or 0)) for k, v in a]
    src += [(k, f"신규 — Pulse 최근 {PULSE_DAYS}일 P0·P1 {n}건, 알파 미산정") for k, n in sorted(hits.items(), key=lambda kn: -kn[1]) if k not in rows]
    src += [(k, "신규 — 신규 발굴 장부, 알파 미산정") for k in new_unscored(today, 200)]
    if dn:
        src += [(i, f"신규 — {why}") for i, _, why in dn.candidates(today)]
    src = [(canon(k, am), why) for k, why in src]
    for k, why in src:   # 미국 20개 이상을 맞출 수 있게 미국·비미국을 각각 넉넉히 모은 뒤 고른다
        if sum(c["us"] for c in new) >= SLATE_N and sum(not c["us"] for c in new) >= SLATE_N - SLATE_US_MIN:
            break
        if is_new(k) and not (k in rows and (rows[k].get("total") or 0) < th) and ok(k):   # 이미 매겨 5.0 미만인 종목은 자리를 차지하지 않는다
            new.append({"id": k, "ticker": tk(k) or None, "name": (rows.get(k) or {}).get("name") or (uni.get(k) or {}).get("name") or k, "new": True,
                        "alpha": (rows.get(k) or {}).get("total"), "why": why, "us": is_us(k)})
    soon = recent(today, REPEAT_MIN_DAYS) | low_upside(today, uni)
    for k, v in sorted(rows.items(), key=lambda kv: -(kv[1].get("total") or 0)):
        if len(old) >= SLATE_N - SLATE_NEW_MIN:
            break
        if (v.get("total") or 0) >= th and not is_new(k) and k not in soon and tk(k) not in soon and moved(k, tk(k)) and ok(k):
            old.append({"id": k, "ticker": tk(k), "name": v.get("name") or k, "new": False, "alpha": v.get("total"), "us": is_us(k),
                        "why": f"기존 — 알파 {v.get('total')}, 지난 리포트 뒤 주가 {moved(k, tk(k)):+.0%}"})
    cands, room = list(old), SLATE_N - SLATE_US_MIN - sum(not c["us"] for c in old)   # 비미국 자리 = 50 − 20 − 기존 몫 비미국
    for c in new:   # 원천 우선순위는 지키되 비미국은 남은 자리까지만
        if len(cands) >= SLATE_N:
            break
        if not c["us"]:
            if room <= 0:
                continue
            room -= 1
        cands.append(c)
    n_new, n_us = sum(c["new"] for c in cands), sum(c["us"] for c in cands)
    run = {"at": datetime.now().isoformat(timespec="minutes"), "cands": cands, "n_new": n_new, "n_us": n_us,
           "ok": len(cands) >= SLATE_N and n_new >= SLATE_NEW_MIN and n_us >= SLATE_US_MIN}
    prev["runs"].append(run)
    slate_save(prev, today)
    return run


def slate_set(eid, alpha=None, upside=None, note="", today=None):
    """회차 슬레이트 종목에 알파·사전 업사이드(애널리스트 목표가 또는 선정 ÷ 현재 배수 추정)를 적는다"""
    s = slate_load(today)
    if not s or not s["runs"]:
        raise SystemExit("오늘 슬레이트가 없다 — 먼저 --slate")
    for c in s["runs"][-1]["cands"]:
        if c["id"] == eid or (c.get("ticker") or "").upper() == eid.upper():
            if alpha is not None:
                c["alpha"] = float(alpha)
            if upside is not None:
                c["upside_est"] = float(upside)
            if note:
                c["note"] = note
            slate_save(s, today)
            return c
    raise SystemExit(f"{eid}는 이번 회차 슬레이트에 없다")


def _pct_rank(xs):
    o = sorted(xs)
    return [(o.index(x) + 0.5 * (o.count(x) - 1)) / max(len(o) - 1, 1) for x in xs]


def slate_choose(today=None):
    """알파 5.0 이상·사전 업사이드 0% 이상 후보를 알파·업사이드 백분위 평균으로 순위 → 리포트 2종목(신규 1개 이상).
    이미 쓰거나(--done) 막힌(--blocked — IB식 등급 Buy 미만 포함) 종목은 빼고 다음 순위로 채운다"""
    s = slate_load(today)
    if not s or not s["runs"]:
        raise SystemExit("오늘 슬레이트가 없다 — 먼저 --slate")
    run = s["runs"][-1]
    gone = blocked_ids() | {r for r in recent(today or date.today(), 1)}
    gone |= {canon(x) for x in gone}   # ADR id로 막힌 종목은 본주 id로도 빠진다(2026-12-12)
    el = [c for c in run["cands"] if (c.get("alpha") or 0) >= 5.0 and c.get("upside_est") is not None and c["upside_est"] >= 0 and c["id"] not in gone]   # 업사이드 0% 이상(2026-12-12 마스터 지시)
    wait = [c["id"] for c in run["cands"] if c.get("alpha") is None or c.get("upside_est") is None]
    if not el:
        return {"pick": [], "ranked": [], "unfilled": wait, "reason": "알파 5.0 이상·업사이드 양수 후보 없음" + (f" — 알파·업사이드 미기입 {len(wait)}종목" if wait else "")}
    ra, ru = _pct_rank([c["alpha"] for c in el]), _pct_rank([c["upside_est"] for c in el])
    for c, x, y in zip(el, ra, ru):
        c["rank_score"] = round((x + y) / 2, 3)
    el.sort(key=lambda c: (-c["rank_score"], -c["alpha"], -c["upside_est"]))
    done_today = [c for c in run["cands"] if c["id"] in recent(today or date.today(), 1)]
    need = SLATE_PICK - len(done_today)
    pick = el[:max(need, 0)]
    have_new = any(c["new"] for c in pick + done_today)
    if need > 0 and not have_new:
        nw = next((c for c in el if c["new"]), None)
        if nw:
            pick = pick[:-1] + [nw]
    run["picked"] = sorted(set(run.get("picked") or []) | {c["id"] for c in pick})
    slate_save(s, today)
    return {"pick": pick, "ranked": [{k: c.get(k) for k in ("id", "ticker", "new", "alpha", "upside_est", "rank_score")} for c in el],
            "unfilled": wait, "done": [c["id"] for c in done_today]}


def done(eid, ticker, html_path, view, today=None):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    new = not LOG.exists()
    with LOG.open("a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new:
            w.writeheader()
        w.writerow({"date": (today or date.today()).isoformat(), "id": eid, "ticker": ticker, "html": html_path, "view": view})
    if QUEUE.exists():
        keep = [l for l in QUEUE.read_text(encoding="utf-8").splitlines() if l.strip() and l.split("|")[0].strip() not in (eid, ticker)]
        QUEUE.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if argv and argv[0] == "--blocked":
        g = None if "--force" in argv else slate_guard(argv[1], " ".join(argv[2:]))
        if g:
            print(f"[텐배거 리포트] 막지 않음 — {g}")
            return 2
        argv = [x for x in argv if x != "--force"]
        block(argv[1], argv[2] if len(argv) > 2 else "막힘")
        print(f"[텐배거 리포트] {argv[1]} {_hours(' '.join(argv[2:]))}시간 건너뜀 — 다시 고르면 다음 후보")
        return 0
    if argv and argv[0] == "--unblock":
        d = json.loads(BLOCKED.read_text(encoding="utf-8")) if BLOCKED.exists() else {}
        d.pop(argv[1], None)
        BLOCKED.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
        return 0
    if argv and argv[0] in ("--slate", "--choose") and "--force" not in argv:   # 2026-12-13 마스터 지시 "Analysis를 기존 시스템으로 되돌리자" — 슬레이트 흐름 중단(ADR-051)
        print(json.dumps({"stopped": True, "why": "2026-12-13 슬레이트 흐름 중단 — Pulse 발굴·이벤트 → 알파 5.0 이상 → 한 종목(신규 우선). "
                          "`py scripts/tenbagger/pick_report.py`(인자 없음)를 쓴다. 굳이 돌리려면 --force"}, ensure_ascii=False))
        return 3
    argv = [x for x in argv if x != "--force"] if argv and argv[0] in ("--slate", "--choose") else argv
    if argv and argv[0] == "--slate":   # 회차 50종목 발굴(신규 40개 이상·미국 20개 이상, 2026-12-12)
        print(json.dumps(build_slate(), ensure_ascii=False, indent=1))
        return 0
    if argv and argv[0] == "--slate-set":   # --slate-set <id> alpha=6.1 upside=0.22 note=…
        kv = dict(x.split("=", 1) for x in argv[2:])
        print(json.dumps(slate_set(argv[1], kv.get("alpha"), kv.get("upside"), kv.get("note", "")), ensure_ascii=False))
        return 0
    if argv and argv[0] == "--choose":   # 알파·업사이드 순위 → 리포트 2종목(신규 1개 이상)
        print(json.dumps(slate_choose(), ensure_ascii=False, indent=1))
        return 0
    if argv and argv[0] == "--done":
        done(*argv[1:5])
        print("[텐배거 리포트] 기록 완료")
        return 0
    if argv and argv[0] == "--n":   # 회차 PER_RUN종목을 한 번에 본다(2026-12-14) — 기록하지 않는다. 쓰는 것은 한 종목씩, 끝나면 --done
        out, ex = [], set()
        for _ in range(int(argv[1]) if len(argv) > 1 else PER_RUN):
            h = pick(exclude=ex)
            out.append(h)
            if not h.get("id"):
                break
            ex |= {h["id"]} | ({str(h["ticker"])} if h.get("ticker") else set())
        print(json.dumps(out, ensure_ascii=False))
        return 0
    print(json.dumps(pick(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
