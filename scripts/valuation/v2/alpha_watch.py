"""핵심 루프 (마스터 지시 2026-10-28): 실시간 정보 → 알파 잠재력 ≥ 기준 감지 → v2 밸류에이션 → 3요인 텔레그램

감지(결정론, 모델 호출 없음):
  ① 텔레그램으로 나간 P0·P1 알림(radar/state/alerts.json — 실적·보도자료·공시·정책 등)의 종목이 알파 기준 이상
  ② 알파 점수가 새로 기준 이상으로 올라옴(첫 실행은 기준선만 저장 — 소급 알림 없음)
  ③ 알파 기준 이상 종목의 실적 발표일·다음 날(knowledge/models/earnings/upcoming.json)
  ④ 레이더 inbox의 실적·공시·보도자료(텔레그램 등급과 무관) — 알파 점수가 없는 감시 종목이면 '알파 산정' 대기열
처리: 종목 동인(knowledge/models/companies/<id>/drivers.yaml)이 있으면 v2 실행 → 3요인 텔레그램(⭐ 노션 버튼).
      동인이 없거나 오래됐거나(drivers_stale_days) 실적 뒤면 radar/state/v2_queue.json에 올려 예약 작업
      chiip-valuation-queue(모델)가 동인을 작성·갱신한 뒤 `--entity <id> --send`로 다시 부른다.
같은 종목은 하루 한 번(P0 알림은 예외). 투자자문 아님 — 지표·확률만 보낸다.
사용: py scripts/valuation/v2/alpha_watch.py [--dry]           # 감지만 출력
      py scripts/valuation/v2/alpha_watch.py --entity co-innio --send [--reason "..."]
"""
import argparse
import json
import re
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "radar"))
sys.path.insert(0, str(ROOT / "scripts" / "alpha"))
from pollers import common  # noqa: E402

STATE = "alpha_watch"
QUEUE = common.STATE / "v2_queue.json"
DISCLAIMER = "투자자문 아님 — 판단을 돕는 정량 지표이며 매수·매도 권유가 아님"
DISCLAIMER_SHORT = "투자자문 아님"


def cfg():
    return yaml.safe_load((ROOT / "config" / "valuation_v2.yaml").read_text(encoding="utf-8"))


def drivers_path(eid):
    return ROOT / "knowledge" / "models" / "companies" / eid / "drivers.yaml"


def front(text):
    """내러티브 파일 머리(--- 사이)를 읽는다. YAML이 깨졌으면(따옴표 안 닫힘 등) 줄 단위 'key: 값'으로 읽는다 —
    한 줄 오류로 알림에 '파일 형식 오류'만 남던 문제(2026-11-08 마스터 지시 "파일 형식 오류가 뭔지 알려주고 해결")"""
    parts = text.split("\n---")
    if not text.startswith("---") or len(parts) < 2:
        return None
    head = parts[0][3:]
    try:
        fm = yaml.safe_load(head)
        if isinstance(fm, dict):
            return fm
    except yaml.YAMLError:
        pass
    fm = {}
    for line in head.splitlines():
        k, sep, v = line.partition(":")
        if not sep or not k.strip().isidentifier():
            continue
        v = v.split("  #")[0].strip()
        try:
            val = yaml.safe_load(v)
        except yaml.YAMLError:
            val = None
        fm[k.strip()] = val if isinstance(val, (dict, list, int, float)) else v
    return fm or None


def check_front(text):
    """머리가 YAML로 바로 읽히는지 — narrative-premium 스킬이 저장 직후 부른다(오류 문구, 없으면 None)"""
    parts = text.split("\n---")
    if not text.startswith("---") or len(parts) < 2:
        return "머리(--- … ---)가 없다"
    try:
        fm = yaml.safe_load(parts[0][3:])
    except yaml.YAMLError as e:
        m = getattr(e, "problem_mark", None)
        return f"YAML 오류 {m.line + 2 if m else '?'}번째 줄 — 값에 따옴표·콜론이 섞이면 값 전체를 큰따옴표로 감싸고 안쪽 따옴표는 ‘ ’로 쓴다"
    return None if isinstance(fm, dict) and fm.get("summary") else "summary가 없다"


def narrative_line(eid, today=None, stale_days=30):
    """스킬 narrative-premium 결과(knowledge/narratives/companies/<id>.md) 한 줄 — 없거나 오래되면 그렇게 적는다"""
    p = ROOT / "knowledge" / "narratives" / "companies" / f"{eid}.md"
    if not p.exists():
        return "내러티브: 작성 대기 — chiip-valuation-queue 다음 회차(08:10·18:10)가 쓴다"
    fm = front(p.read_text(encoding="utf-8"))
    if not fm:
        return "내러티브: 머리말 없음 — chiip-valuation-queue 다음 회차가 다시 쓴다"
    as_of = str(fm.get("as_of") or "")
    try:
        age = ((today or date.today()) - date.fromisoformat(as_of)).days
    except ValueError:
        age = None
    eff = fm.get("alpha_effect") or {}
    tail = ""   # 알파 보정 제안(gap·upside)은 피드에서 뺀다(2026-11-09 마스터 지시) — 값은 머리말 alpha_effect에 남는다
    stale = f" — {age}일 전, 갱신 필요" if age is not None and age > stale_days else ""
    return f"내러티브({fm.get('stage', '미판정')}·과밀 {fm.get('crowding', '미상')}): {fm.get('summary', '')}{tail} [{as_of}{stale}]"


def _ts(s):
    try:
        return datetime.fromisoformat(str(s))
    except ValueError:
        return None


EVENT_TYPES = ("실적", "공시", "보도자료")
# 상대방 쪽 흔적 검색 결과는 그 종목의 1차 자료가 아니다(역방향 신호 S1·S2 — 주장이 아님). 2026-11-13: partner_trace가
# 'SK하이닉스 + 장비' 검색으로 찾은 Applied Materials 실적 발표 자료를 SK하이닉스 '새 보도자료'로 감지했다.
COUNTERPARTY_SOURCES = {"src-partner-trace", "src-job-boards", "src-semianalysis-jobs", "src-kr-foreign-hiring"}


def own_item(it):
    """감지 대상 종목 자신의 자료인가 — 상대방 흔적 검색(trace_query)·채용 흔적은 아니다"""
    return it.get("source_id") not in COUNTERPARTY_SOURCES and not it.get("trace_query")


def recent_items(since, now):
    """radar/inbox의 오늘·어제 폴더에서 since 이후 수집된 실적·공시·보도자료 항목"""
    out = []
    for k in range(2):
        day = common.INBOX / (now - timedelta(days=k)).strftime("%Y%m%d")
        if not day.exists():
            continue
        for f in day.glob("*.json"):
            try:
                it = json.loads(f.read_text(encoding="utf-8"))
            except ValueError:
                continue
            t = _ts(it.get("saved_at") or it.get("detected_at"))   # 저장 시각 기준(2026-11-01 Pulse와 같은 누락)
            if t and t > since and it.get("doc_type") in EVENT_TYPES and own_item(it):
                out.append(it)
    return out


def detect(now, st, passed, alerts, events, c, items=None, refs=None):
    """{id: [이유...]} 와 P0 포함 종목 집합. items: 실적·공시·보도자료 수집 항목(텔레그램 등급과 무관하게 직접 감지).
    refs(선택): {(id, 이유): 원 항목} — 메시지의 자료별 한 줄 풀이(item_notes)가 쓴다"""
    out, p0 = {}, set()
    refs = {} if refs is None else refs
    since = _ts(st.get("last_run")) or (now - timedelta(hours=c["lookback_hours"]))
    for it in items or []:
        if not own_item(it):
            continue
        for e in it.get("entities_matched") or []:
            if e in passed:
                why = f"{it['doc_type']}: {it.get('title', '')[:90]}"
                out.setdefault(e, []).append(why)
                refs[(e, why)] = it
    for a in alerts.values():
        t = _ts(a.get("sent_at"))
        if not t or t <= since or a.get("level") not in c["levels"]:
            continue
        for e in a.get("entities") or []:
            if e in passed:
                what = (a.get("what") or a.get("title") or "").replace("\n", " ")
                why = f"{a['level']} {a.get('doc_type') or ''}: {what[:90]}"
                out.setdefault(e, []).append(why)
                refs[(e, why)] = {"item_id": a.get("item_id") or "", "url": a.get("url", ""), "title": a.get("title") or what,
                                  "source_id": a.get("source_id", ""), "published_at": a.get("sent_at"), "impact": a.get("impact")}
                if a["level"] == "P0":
                    p0.add(e)
    seen = st.get("alpha_seen")
    if seen is not None:
        for e, total in passed.items():
            if e not in seen:
                out.setdefault(e, []).append(f"알파 {total:.1f} 기준 진입")
    today = now.date()
    window = {(today - timedelta(days=k)).isoformat() for k in range(c["earnings_days_after"] + 1)}
    for ev in events:
        if ev["id"] in passed and ev["date"] in window:
            out.setdefault(ev["id"], []).append(f"실적 발표({ev['date']} {ev.get('time_kst') or ''})".strip())
    return out, p0


def load_queue():
    return json.loads(QUEUE.read_text(encoding="utf-8")) if QUEUE.exists() else []


EVENT_RE = re.compile(r"실적|공시|가이던스|上方修正|下方修正|業績予想|決算|설비투자|수주|8-K|이벤트 재산정|M&A|인수|합병|매각|어닝")   # 이벤트 재산정(프레스/M&A 등)도 사건 — 빠져서 PANW 인수 발표가 41번째로 밀렸다(2026-12-18 마스터 지시 "M&A 같은 이벤트들은 보고 알파 점수를 재산정하라")


REF_KEYS = ("item_id", "url", "link", "title", "source_id", "doc_type", "published_at", "saved_at", "impact", "entities_matched", "ticker", "sec_items", "language")


def slim_ref(it):
    """대기열에 남길 원 항목 연결(본문 열람·풀이에 필요한 필드만) — 대기열을 거쳐 보낼 때 '본문 미확인'이 되던 구멍(2026-11-14 Ichor)"""
    return {k: it[k] for k in REF_KEYS if it.get(k) not in (None, "", [])}


def enqueue(eid, name, reason, kind, refs=None):
    """refs: {이유 조각: 원 항목} — '--entity --reason'으로 보낼 때 이유 조각마다 원문을 다시 연다"""
    q = load_queue()
    refs = {k: slim_ref(v) for k, v in (refs or {}).items() if v}
    for x in q:
        if x["id"] == eid and x["kind"] == kind:   # 이미 있으면 새 사건 이유만 덧붙이고 사건 시각을 새로 — 우선순위가 올라간다(2026-11-08 닛토보)
            if refs:
                x["refs"] = {**(x.get("refs") or {}), **refs}
            if reason and reason not in x["reason"]:
                x["reason"] = f"{reason} / {x['reason']}"[:400]
                if EVENT_RE.search(reason):
                    x["event_at"] = common.iso(common.now_kst())
            if refs or (reason and reason in x["reason"]):
                QUEUE.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
            return False
    row = {"id": eid, "name": name, "kind": kind, "reason": reason, "added": common.iso(common.now_kst())}
    if refs:
        row["refs"] = refs
    if EVENT_RE.search(reason or ""):
        row["event_at"] = row["added"]
    q.append(row)
    QUEUE.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
    return True


def event_weight(reason):
    """사건 가산 비중 — 어닝·M&A는 전부, MOU·수주는 3/4, 일반 보도자료(프레스)만이면 절반(제품 소개·행사 글이 M&A를 앞지르지 않게, 2026-12-18)"""
    r = str(reason or "")
    if re.search(r"M&A|어닝|실적|가이던스|인수|합병|매각|上方修正|下方修正|業績予想|決算|8-K|공시", r):
        return 1.0
    if "이벤트 재산정(프레스/MOU)" in r:
        return 0.75
    if "이벤트 재산정(프레스)" in r:
        return 0.5
    return 1.0


def priority(x, alpha, now, c=None):
    """대기열 우선순위(높을수록 먼저) — 먼저 온 순이면 적체 때 새 사건 종목이 열흘 넘게 밀린다(2026-11-08: 50건 적체, 닛토보 최고익 상향·증설 공시가 3일째 대기).
    알파 점수 + 최근 사건 가산(event_bonus, event_days일에 걸쳐 0으로) + 대기 일수 가산(age_per_day, 오래 묵은 것도 결국 나온다)"""
    q = (c or cfg()).get("queue") or {}
    s = float(alpha.get(x["id"]) or 0)
    ev = x.get("event_at") or (x.get("added") if EVENT_RE.search(str(x.get("reason") or "")) else None)   # 옛 항목은 사건 시각 대신 들어온 시각
    if ev:
        days = (now - datetime.fromisoformat(ev)).total_seconds() / 86400
        s += q.get("event_bonus", 2.0) * event_weight(x.get("reason")) * max(0.0, 1 - days / q.get("event_days", 5))
    s += q.get("age_per_day", 0.05) * (now - datetime.fromisoformat(x["added"])).total_seconds() / 86400
    s += q.get("spot_weight", 1.0) * float(x.get("spot") or 0)   # 주목 점수(radar/spotlight.py, 2026-12-01) — 알파가 없는 새 종목도 사건이 겹치면 앞으로
    return round(s, 2)


RUN_N, NEW_SLOTS = 25, 10   # chiip-valuation-queue 한 회차 처리 수·그중 신규 발굴 몫


def ordered(now=None, c=None):
    """대기열을 우선순위 순으로 — chiip-valuation-queue가 이 순서로 처리한다(`--queue-order`)"""
    import score as alpha_mod
    _, rows = alpha_mod.load_latest()
    alpha = {k: v.get("total") for k, v in rows.items()}
    now = now or common.now_kst()
    q = sorted(load_queue(), key=lambda x: -priority(x, alpha, now, c))
    # 신규 발굴 예약 자리(마스터 지시 2026-12-08 "유입 넓혀") — 한 회차 25종목 중 16~25번째 10자리는 '신규 발굴' 몫.
    # 사건 항목(SEC 공시 174건 등)에 밀려 하루 20종목 할당이 이틀에 1종목만 알파를 받았다(12/7~12/8)
    new = [x for x in q if str(x.get("reason") or "").startswith("신규 발굴")][:NEW_SLOTS]
    if not new:
        return q
    ids = {id(x) for x in new}
    rest = [x for x in q if id(x) not in ids]
    return rest[:RUN_N - NEW_SLOTS] + new + rest[RUN_N - NEW_SLOTS:]


def prune(c, today):
    """동인이 이미 새 '작성'·'갱신' 건을 대기열에서 뺀다(리포트 회차가 동인을 먼저 쓴 경우, 2026-11-02 41건 적체). (남은 수, 뺀 수)"""
    q = load_queue()
    keep = [x for x in q if x["kind"] not in ("작성", "갱신") or needs_update(x["id"], [], c, today)]
    if len(keep) != len(q):
        QUEUE.write_text(json.dumps(keep, ensure_ascii=False, indent=1), encoding="utf-8")
    return len(keep), len(q) - len(keep)


def needs_update(eid, reasons, c, today):
    """(작성 필요 종류 또는 None). 동인 없음 → '작성', 오래됨·실적 뒤 → '갱신'"""
    p = drivers_path(eid)
    if not p.exists():
        return "작성"
    co = yaml.safe_load(p.read_text(encoding="utf-8"))
    as_of = str(co.get("as_of", ""))
    try:
        age = (today - date.fromisoformat(as_of)).days
    except ValueError:
        return "갱신"
    if age > c["drivers_stale_days"]:
        return "갱신"
    if any(r.startswith("실적 발표") for r in reasons):
        ev_dates = [r.split("(")[1][:10] for r in reasons if r.startswith("실적 발표")]
        if any(d >= as_of for d in ev_dates):
            return "갱신"
    return None


def biz_line(eid):
    """(기업 설명 1줄, 충분한가). config/company_lines.yaml·방위 지도에 있으면 충분 — 감시 목록 역할·업종 대체('— 경쟁사' 등)는 빈약"""
    import notify
    line = notify.company_line([eid]) if eid else None
    notify.company_line(["_"])   # 캐시 채우기
    good = bool(eid and (notify._LINES["lines"].get(eid) or notify._LINES["def"].get(eid)))
    return line, good


def reason_label(x):
    """감지 근거 줄의 머리 — 'P1 보도자료: …' → '보도자료(실시간 알림 P1): …'"""
    m = re.match(r"(P0|P1) (\S*): (.*)", x)
    if m:
        return f"{m[2] or '소식'}(실시간 알림 {m[1]}): {m[3]}"
    m = re.match(r"알파 ([\d.]+) 기준 진입", x)
    if m:
        return f"알파 {m[1]} — 기준 5.0 첫 통과"
    return x


JUDG = ROOT / "knowledge" / "models" / "alpha" / "judgments"
COMP_KO = {"upside": "상방 여지", "gap": "기대 괴리", "bottleneck": "병목 노출", "asymmetry": "비대칭", "attention": "관심 급증", "edge_struct": "구조적 우위"}
# 판단 이유·근거 문구 → 원인 분류(처음 맞는 것). 마스터 지시 2026-11-15 — 컨센서스·IB 커버리지·실적·보도자료·모델 변화를 밝힌다
CAUSES = [("Fiscal.ai 컨센서스·주가 스냅숏 갱신", r"규칙 보조|snapshots/\S*fiscal"),
          ("판단 틀 변경(IB 종합 렌즈)", r"\bIB\d"),   # 2026-12-11 마스터 지시 — 글로벌 IB 하우스·SA 종합
          ("판단 틀 변경(SemiAnalysis 렌즈, 2026-12-11 이전)", r"SA L\d"),
          ("IB 커버리지", r"목표가 (상향|하향|변경)|커버리지 개시|분석 개시|Overweight|Neutral 개시|Outperform|Underweight|ib_actions"),
          ("실적", r"8-K|EX-99|10-Q|가이던스|어닝콜|EPS 서프라이즈|분기 실적"),
          ("보도자료", r"보도자료|Business Wire|PR Newswire|GlobeNewswire"),
          ("컨센서스 변화", r"컨센서스|추정 (상향|하향|변화)|Zacks"),
          ("주가 변화", r"주가|고점|낙폭|52주")]


def why_changed(eid, alpha_row=None, n=2):
    """점수를 움직인 요소 n개와 원인 — '기대 괴리 5→6(주가 변화: 52주 고점의 92%…)'. 바뀐 요소가 없으면 모델 가중치 변화로 본다"""
    if not eid or not JUDG.exists():
        return ""
    import csv as _csv
    hist = {}
    for f in sorted(JUDG.glob("*.csv")):
        try:
            with f.open(encoding="utf-8", newline="") as fh:
                for r in _csv.DictReader(fh):
                    if r.get("id") != eid or not r.get("component"):
                        continue
                    try:
                        v = float(r["score"])
                    except (TypeError, ValueError):
                        continue
                    h = hist.setdefault(r["component"], [])
                    if not h or h[-1]["v"] != v:
                        h.append({"v": v, "why": r.get("reason") or "", "ev": r.get("evidence") or "", "day": f.stem[:8]})
        except OSError:
            continue
    w = {"upside": 0.30, "gap": 0.30, "bottleneck": 0.20, "asymmetry": 0.20, "attention": 0.10}
    moved = [(k, h[-2], h[-1]) for k, h in hist.items() if len(h) >= 2 and k in w]
    if not moved:
        return "판단 요소는 그대로 — 모델(가중치·요소 구성) 변경" if hist else ""
    moved.sort(key=lambda m: -abs(m[2]["v"] - m[1]["v"]) * w.get(m[0], 0.1))
    out = []
    for k, a, b in moved[:n]:
        text = f"{b['why']} {b['ev']}" if re.search(r"규칙 보조|snapshots", b["ev"] + b["why"]) else b["why"]   # 근거 칸의 옛 출처 이름(예: '실적표')에 끌려가지 않게
        cause = next((c for c, pat in CAUSES if re.search(pat, text)), "모델 재판단(새 자료 표시 없음)")
        gist = re.sub(r"^1차 판정\([^)]*\):\s*", "", b["why"]).split(" — ")[0].split(". ")[0][:40]
        out.append(f"{COMP_KO.get(k, k)} {a['v']:g}→{b['v']:g}({cause}: {gist})")
    return " · ".join(out)


def reason_note(x, name, ref, alpha_row, use_model):
    """근거 줄 아래 '→ …' 풀이. 자료면 item_notes(본문을 읽고 모델 40자), 알파 진입·실적일은 결정론 문구"""
    if x.startswith("알파 ") and "기준 진입" in x:
        # 마스터 지시 2026-11-15 "문구 고쳐줘" — '판단 파일 재산정'이 내부 용어라 무슨 일인지 바로 읽히게
        # + "왜 점수 변화가 생겼는지도(컨센서스·IB 커버리지·실적·보도자료·모델 변화) 명시" → why_changed()
        d = str((alpha_row or {}).get("scored_on") or "")[:8]
        when = f"({int(d[4:6])}/{int(d[6:8])})" if len(d) == 8 and d.isdigit() else ""
        tot = (alpha_row or {}).get("total")
        if isinstance(tot, (int, float)):
            to = f" 점수가 {tot:.1f}점으로 올라 기준 5.0을 처음 넘었다" if tot >= 5.0 else f" 점수가 {tot:.1f}점으로 바뀌었다(기준 5.0 아래)"
        else:
            to = " 점수가 바뀌었다"
        why = why_changed((alpha_row or {}).get("id"), alpha_row)
        return f"→ 주간 알파 재채점{when}에서{to} — 새 뉴스·공시가 아니라 점수 변화." + (f" 왜: {why}" if why else "")
    m = re.match(r"실적 발표\((.*)\)", x)
    if m:
        return f"→ 실적 발표일({m[1]}) — 숫자가 동인(매출·이익 가정)을 바꿀 수 있어 다시 계산"
    if ref is None:
        return "→ 본문 미확인 — 제목만 확인"
    if ref.get("impact"):   # 실시간 알림은 판정 모델이 본문을 읽고 쓴 영향 한 줄이 이미 있다
        return f"→ {str(ref['impact']).strip()[:70]}"
    import item_notes
    return item_notes.note(ref, name, alpha_row, use_model=use_model)


def implied_line(u):
    if u.get("implied_cagr") is None:
        return "주가 내포 5년 매출 성장: 역산 불가"
    pct = (u.get("implied_pct") or (None,))[0]
    head = f"주가 내포 5년 매출 성장 연 {u['implied_cagr']:+.0%}"
    if pct is None:
        return head
    if pct < 50:   # '상위 100%'는 거꾸로 읽힌다(2026-11-13 SK하이닉스)
        return head + f"(같은 규모 과거 기업의 {100 - pct:.0f}%가 이보다 높게 성장)"
    return head + f"(같은 규모 과거 기업 상위 {100 - pct:.0f}% 수준)"


def narrative_core(eid, today=None, stale_days=30):
    """내러티브 핵심 한두 문장 — 머리말 summary(없으면 작성 대기 문구)"""
    p = ROOT / "knowledge" / "narratives" / "companies" / f"{eid}.md"
    fm = front(p.read_text(encoding="utf-8")) if p.exists() else None
    if not fm:
        return "내러티브: " + narrative_line(eid, today, stale_days).split(": ", 1)[-1]
    text = " ".join(re.split(r"(?<=[.다])\s+", str(fm.get("summary") or "").replace("**", "").strip())[:2])
    as_of = str(fm.get("as_of") or "")
    try:
        age = ((today or date.today()) - date.fromisoformat(as_of)).days
    except ValueError:
        age = None
    stale = f" [{as_of}, {age}일 전 — 갱신 필요]" if age is not None and age > stale_days else ""
    return f"내러티브: {text}{stale}"


def coverage_lines(eid, n=3, name=None):
    """IB 목표가·의견 변경 최근 n건(knowledge/models/estimates/ib_actions.csv).
    장부에 최근 90일 기록이 없으면 웹 기사 제목(investing.com·MarketScreener·finanzen 등, Google News 색인)으로 먼저 채운다
    (2026-12-12 마스터 지시 "'최근 기록 없음' 대신 최근 커버리지를 반드시 찾아 명시하라")"""
    import ib_actions
    if name and "unittest" not in sys.modules:   # 시험은 네트워크를 타지 않는다
        try:
            import coverage_fetch
            coverage_fetch.fill(eid, name)
        except Exception:
            pass
    rows = ib_actions.recent(eid, n)
    if not rows:
        return ["최근 커버리지: 기록 없음 — 다음 동인·내러티브 회차가 IB 장부를 채운다"]
    return ["최근 커버리지"] + [f"· {ib_actions.fmt(x)}" for x in rows]


def _strip_src(t):
    """끝의 출처 괄호 '(2026-11-10 3Q 8-K)' 제거 — 머리표 양식에서는 회사 설명만"""
    return re.sub(r"\s*\([^()]*(?:\d{4}-\d{2}-\d{2}|10-K|10-Q|8-K|20-F|회사 개요|IR)[^()]*\)\s*$", "", (t or "").strip())


def detect_text(x, name, ref, alpha_row, use_model):
    """'▶ 알파 감지' 한 줄 — 풀이가 있으면 풀이, 본문을 못 읽었으면 자료 제목 + (본문 미확인)"""
    n = reason_note(x, name, ref, alpha_row, use_model).lstrip("→ ").strip()
    if n.startswith("본문 미확인"):
        return f"{reason_label(x)} (본문 미확인 — 제목만)"
    return re.sub(r"^(\d{1,2}/\d{1,2} [^:：—]{1,20})[:：]\s*", r"\1. ", n)


def narrative_parts(eid, today=None, stale_days=30):
    """(내러티브, 최근 실적) — summary를 ' — '에서 나눈다(앞: 이야기 1순위, 뒤: 최근 실적·주가 반응). 오래됐으면 내러티브 끝에 [갱신 필요]"""
    t = narrative_core(eid, today, stale_days).split(": ", 1)[-1]
    stale = ""
    m = re.search(r"\s*(\[[^\]]*갱신 필요\])$", t)
    if m:
        t, stale = t[:m.start()], " " + m[1]
    head, _, tail = t.partition(" — ")
    return head.strip() + stale, tail.strip() or None


def message(r, name, alpha_total, reasons, update_note=None, refs=None, alpha_row=None, use_model=False, refresh_note=None):
    """2026-11-14 마스터 지시 머리표 양식(AAON 예시): 제목 · ▶ 뭐하는 회사 · ▶ 알파 감지 · ▶ 주가 전망(* 기대수익·내포 성장·안전마진·비관 가치) ·
    ▶ 내러티브 · ▶ 최근 실적 · ▶ 커버리지 (+ ▶ 리포트 갱신 대기열). 요구수익률 대비·넘을 확률·위험 예산·5년 상방·단계·과밀은
    뺀다 — 밸류 카드(outputs/invest/valuation_v2)·리포트에는 그대로 있다"""
    import decision
    eid = r.get("entity") or ""
    L = [f"[알파 감지] {name} — 알파 {alpha_total:.1f}" if alpha_total is not None else f"[알파 감지] {name}", ""]
    biz, _ = biz_line(eid)
    L += [f"▶ 뭐하는 회사 : {_strip_src(biz) if biz else '미확인'}", ""]
    # 피터 린치 분류 줄은 빼었다(2026-11-20 마스터 지시 "이 표현은 어렵다. 제외하라") — 텐배거 리포트 '피터 린치 분류' 절에만 남는다
    det = [detect_text(x, name, (refs or {}).get((eid, x)), alpha_row, use_model) for x in reasons[:3]]
    # 주가 전망처럼 머리표 아래 * 목록(2026-11-15 마스터 지시, ASM International) — 한 근거 안의 '— 왜:'·' · '도 줄을 나눈다
    L += ["▶ 알파 감지 :"] + [f"* {y.strip()}" for x in det for y in re.split(r"(?:\s—\s|\.\s)?왜:\s| · ", x) if y.strip()]
    L += ["", "▶ 주가 전망 :"]   # 머리표 바로 아래 목록(2026-11-14 마스터 지시 2차)
    d = r.get("decision")
    u = r.get("upside") or {}
    if d:
        L.append(f"* 연 기대수익 {d['attractiveness']['exp_return']:+.1%}")
    L.append(f"* 주가 내포 5년 매출 성장 연 {u['implied_cagr']:+.0%}" if u.get("implied_cagr") is not None else "* 주가 내포 5년 매출 성장 역산 불가")
    if d:
        ratio = d["attractiveness"]["margin_of_safety"]
        md = decision.mos_discount(ratio)
        if md is None:
            L.append("* 안전마진 산정 불가")
        elif md <= 0:
            L += ["* 안전마진 없음", f"* 비관적인 경우 가치가 시총의 {ratio:.0%}"]
        else:
            L += [f"* 안전마진 {md:.0%}", f"* 비관적인 경우 가치가 시총의 {ratio:.2f}배"]
    nar, recent = narrative_parts(eid)
    L += ["", f"▶ 내러티브 : {nar}"]   # ▶ 절마다 빈 줄 하나(2026-11-14 마스터 지시 2차)
    if recent:
        L += ["", f"▶ 최근 실적 : {recent}"]
    cov = coverage_lines(eid, name=name)
    L += [""] + (["▶ 커버리지 : 최근 90일 IB 목표가·의견 변경 보도 못 찾음(장부·웹 제목 검색)"] if len(cov) == 1 else ["▶ 커버리지 :"] + [x.replace("· ", "* ", 1) for x in cov[1:]])
    if refresh_note:
        L += ["", f"▶ {refresh_note}"]
    # 끝의 '투자자문 아님'·** 표기 제외(2026-11-12 마스터 지시 — 텔레그램은 일반 글이라 **가 그대로 보인다)
    return "\n".join(L)


def explain_reason(x):
    """감지 근거 한 줄을 풀어 쓴다 — 무엇이 나왔고 왜 알파 감지로 이어졌는지"""
    import re
    m = re.match(r"알파 ([\d.]+) 기준 진입", x)
    if m:
        return (f"알파 잠재력 점수가 {m[1]}점으로 기준(5.0)을 처음 넘었다 — 시장 관심도·내러티브 매력·펀더멘털 상하방 여지·"
                "멀티플 프리미엄을 합친 10점 만점 점수다")
    m = re.match(r"실적 발표\((.*)\)", x)
    if m:
        return f"실적 발표 직후({m[1]}) — 발표 숫자가 동인(매출·이익 가정)을 바꿀 수 있어 3요인을 다시 계산했다"
    m = re.match(r"(P0|P1) (\S*): (.*)", x)
    if m:
        lvl = "가장 중요한 실시간 알림(P0)" if m[1] == "P0" else "중요 실시간 알림(P1)"
        return f"{lvl}으로 나간 {m[2] or '소식'}: {m[3]} — 사건이 가치 입력을 바꿀 수 있어 다시 계산했다"
    m = re.match(r"(\S+): (.*)", x)
    if m:
        return f"새 {m[1]} 자료: {m[2]}"
    return x


def factor_lines(d):
    """3요인을 수치만(설명 없이) — decision.lines는 리포트용 풀어 쓴 판으로 그대로 둔다"""
    a, rb, u, h = d["attractiveness"], d["risk_budget"], d["upside"], d["horizon"]
    budget = 0 if rb.get("gated") else rb["budget"]
    return [f"① 매수 매력: 연 기대수익 {a['exp_return']:+.1%} · 요구수익률 {a['ke']:.1%} 대비 {a['excess']:+.1%}p · 넘을 확률 {a['p_beat_ke']:.0%} · 안전마진 {a['margin_of_safety']:.0%}",
            f"② 위험 예산: {budget:.1%} · 하위 10% {rb['p10_loss']:+.0%} · −30% 이상 확률 {rb['p_loss_30']:.0%}",
            f"③ 상방({h}년): 평균 {u['exp_multiple']:.2f}배 · 2배↑ {u['p2']:.0%} · 3배↑ {u['p3']:.0%} · 10배↑ {u['p10']:.0%} · 상위 10% {u['p90_multiple']:.2f}배"]


def narrative_block(eid, today=None):
    """내러티브를 풀어 쓴다 — 요약 + 단계·과밀 뜻 + 프리미엄·디스카운트 요인 + 확인할 지표(knowledge/narratives/companies/<id>.md)"""
    import re
    head = narrative_line(eid, today)
    p = ROOT / "knowledge" / "narratives" / "companies" / f"{eid}.md"
    fm = front(p.read_text(encoding="utf-8")) if p.exists() else None
    if not fm:
        return ["내러티브", head.split(": ", 1)[-1]]
    body = p.read_text(encoding="utf-8").split("---", 2)[-1]
    stage = {"초기": "아직 소수만 말하는 이야기", "확산": "커뮤니티·IB로 퍼지는 중", "컨센서스": "시장 다수가 이미 믿는 이야기",
             "과열": "기대가 숫자를 앞선 상태", "소멸": "힘을 잃는 중"}.get(str(fm.get("stage")), "")
    crowd = {"낮음": "아직 붐비지 않음", "중간": "어느 정도 알려짐", "높음": "이미 많이 알려져 가격 반영 가능성 큼"}.get(str(fm.get("crowding")), "")
    out = ["내러티브", str(fm.get("summary") or "").replace("**", ""),
           f"· 단계 {fm.get('stage', '미판정')}" + (f"({stage})" if stage else "") + f" · 과밀 {fm.get('crowding', '미상')}" + (f"({crowd})" if crowd else "")]

    def items(label):
        m = re.search(r"\*\*" + label + r"\*\*\s*\n((?:\s*\d+\..*\n?)+)", body)
        return [re.sub(r"^\s*\d+\.\s*", "", x).strip() for x in m[1].strip().splitlines()][:2] if m else []
    for lab, word in (("프리미엄 요인", "＋"), ("디스카운트 요인", "－")):
        out += [f"{word} {x}".replace("**", "") for x in items(lab)]
    k = re.search(r"## 반증 조건·확인할 KPI\s*\n-\s*(.+)", body)
    if k:
        out.append(f"· 확인할 것: {k[1].strip()}".replace("**", ""))
    if "갱신 필요" in head:
        out.append("· " + head.rsplit("— ", 1)[-1].rstrip("]"))
    return out


REPORT_DELTA = 0.5   # 2026-11-19 마스터 지시 "알파 감지 보고가 너무 잦다. 알파 변화가 크게(±0.5 이상) 발생할 경우만 보고하도록"


def should_report(eid, alpha_total, st=None):
    """직전에 보고한 알파 대비 ±REPORT_DELTA 이상 움직였을 때만 보고. 처음 보고하는 종목(기록 없음)은 보고한다. 점수가 없으면 보고하지 않는다"""
    if alpha_total is None:
        return False
    last = (st if st is not None else common.load_state("alpha_reported", {})).get(eid)
    return last is None or abs(float(alpha_total) - float(last["alpha"])) >= REPORT_DELTA - 1e-9


def mark_reported(eid, alpha_total):
    st = common.load_state("alpha_reported", {})
    st[eid] = {"alpha": round(float(alpha_total), 2), "at": common.iso(common.now_kst())}
    common.save_state("alpha_reported", st)


def evaluate_and_send(eid, reasons, alpha_total, send, c_all, update_note=None, refs=None, alpha_row=None):
    if send and not should_report(eid, alpha_total):
        print(f"[알파 감지 보고 생략] {eid}: 알파 {alpha_total} — 직전 보고 대비 ±{REPORT_DELTA} 미만")
        return None, False
    if alpha_row is not None:
        alpha_row = {**alpha_row, "id": eid}   # 점수 변화 원인 풀이(why_changed)용
    import run as v2run
    r = v2run.evaluate(eid, c_all["decision"]["watch_draws"])
    biz, good = biz_line(eid)
    if not good and send:   # '— 경쟁사'처럼 빈약하면 모델 회차가 company_lines.yaml에 제대로 쓰게 한다(2026-11-13 Micron)
        enqueue(eid, r.get("name") or eid, f"기업 설명 보강 — 현재 '{biz or '없음'}'", "보강")
    refresh_note = None
    try:
        sys.path.insert(0, str(ROOT / "scripts" / "tenbagger"))
        import alpha_refresh
        refresh_note = alpha_refresh.alert_line(eid)
    except Exception as exc:
        print(f"[리포트 갱신 확인 건너뜀] {eid}: {type(exc).__name__}: {exc}")
    if not (ROOT / "knowledge" / "narratives" / "companies" / f"{eid}.md").exists():   # 내러티브가 없으면 작성 일을 대기열에 올린다(2026-11-07 — 대기만 표시되고 아무도 쓰지 않던 구멍)
        enqueue(eid, r.get("name") or eid, "내러티브 미작성 — 알파 감지 3요인 발송 뒤", "내러티브")
    text = message(r, r["name"], alpha_total, reasons, update_note, refs=refs, alpha_row=alpha_row, use_model=send, refresh_note=refresh_note)
    if send:   # 알파 감지 목록에 처음 오르면 리포트 이미지를 일괄로 미리 주문(가격 절반, 마스터 지시 2026-11-08) — 실패해도 알림은 간다
        try:
            sys.path.insert(0, str(ROOT / "scripts" / "tenbagger"))
            import product_images as PI
            if PI.cfg().get("batch_supported", True) and (PI.company_dir(eid) / "datapack.json").exists():   # Vertex는 버킷 전까지 일괄 불가 — 리포트 때 즉시 생성
                todo = [t for t in PI.targets_company(eid) if not PI.cached(t) and PI.budget_ok(t, True)[0]]
                if todo:
                    PI.order_batch(todo)
        except Exception as exc:
            print(f"[이미지 선주문 건너뜀] {eid}: {type(exc).__name__}")
    od = ROOT / "outputs" / "invest" / "valuation_v2"
    od.mkdir(parents=True, exist_ok=True)
    (od / f"{common.now_kst().strftime('%Y%m%d')}_{eid}.md").write_text(v2run.render(r), encoding="utf-8")
    sent = False
    if send:
        import notify
        item = {"item_id": f"v2:{eid}:{common.now_kst().strftime('%Y%m%d%H')}", "title": f"[알파 감지] {r['name']}",
                "url": "", "doc_type": "밸류에이션", "entities_matched": [eid], "source_id": "src-alpha-watch",
                "published_at": common.iso(common.now_kst())}
        ref = notify.remember_alert(item, "ALPHA", what=f"{r['name']} 알파 감지 3요인", impact=" / ".join(reasons[:2]))
        sent = notify.send(text, "ALPHA", ref=ref)
        if sent:
            mark_reported(eid, alpha_total)
    return text, sent


RESCORE_LOG = ROOT / "knowledge" / "models" / "discovery" / "event_rescore.csv"
RESCORE_TYPES = ("실적", "보도자료", "공시", "IR 질의응답", "IR 자료", "회사 원문", "속보", "숏 리포트")


def event_rescore(items, rows, now):
    """기존 목록 종목에 사건(어닝·프레스·콘퍼런스·MOU·M&A·내러티브·테마)이 뜨면 알파를 다시 매긴다 — 마스터 지시 2026-12-13
    "기존 리스트에 있는 종목의 이벤트(어닝, 프레스, 콘퍼런스, MOU, M&A, 내러티브, 테마 등)가 뜨면 알파 점수를 산정하고 알파 점수가 5.0점 이상인 종목 중에 하나를 골라 텐배거 리포트".
    알파가 사건보다 옛날(scored_on < 사건일)일 때만, 하루 rescore_daily_max개(config/daily_new.yaml, 모델 부담 상한).
    기록은 event_rescore.csv — pick_report가 '기존 종목 이벤트' 후보로 읽는다(재산정 뒤 5.0 이상이고 지난 리포트보다 새 사건)"""
    import csv as _csv
    import gate_ids
    sys.path.insert(0, str(ROOT / "radar"))
    import daily_new
    cap = int((common.load_yaml("config/daily_new.yaml") or {}).get("rescore_daily_max", 15))
    st = common.load_state("event_rescore", {})
    day = now.date().isoformat()
    if st.get("day") != day:
        st = {"day": day, "n": 0, "ids": []}
    added, log = 0, []
    watch = gate_ids.watch()
    cand = []   # 잡문서(설명서·사례·채용·블로그)는 빼고, 무게 큰 사건(어닝·M&A > MOU > 기타 > 일반 프레스)부터 — 2026-12-14
    for it in items:
        text = f"{it.get('doc_type', '')} {it.get('title', '')} {it.get('impact', '')}"
        cats = daily_new.event_cat(text)
        if it.get("doc_type") not in RESCORE_TYPES or not cats or daily_new.is_junk(f"{it.get('title', '')} {it.get('url', '')}"):
            continue
        cand.append((daily_new.event_weight(text, cats), it, cats))
    cand.sort(key=lambda x: -x[0])
    for _w, it, cats in cand:
        if st["n"] >= cap:
            break
        used = False
        ev_day = str(it.get("published_at") or it.get("saved_at") or day)[:10].replace("-", "")
        for e in it.get("entities_matched") or []:
            r = rows.get(e) or {}
            if e not in watch or r.get("total") is None or e in st["ids"] or str(r.get("scored_on") or "") >= ev_day:
                continue
            why = f"이벤트 재산정({'/'.join(cats)}) — {it.get('doc_type')}: {str(it.get('title', ''))[:90]}"
            if enqueue(e, r.get("name") or e, why, "알파 산정", refs={why: it}):
                added += 1
            used = True   # 같은 사건의 짝 id(co-·eu- 등)는 몫 1개로 센다
            st["ids"].append(e)
            log.append({"date": day, "id": e, "events": "/".join(cats), "alpha_before": r.get("total"), "reason": why[:200]})
        st["n"] += 1 if used else 0
    if log:
        new = not RESCORE_LOG.exists()
        RESCORE_LOG.parent.mkdir(parents=True, exist_ok=True)
        with RESCORE_LOG.open("a", encoding="utf-8", newline="") as fh:
            w = _csv.DictWriter(fh, fieldnames=["date", "id", "events", "alpha_before", "reason"])
            if new:
                w.writeheader()
            w.writerows(log)
    common.save_state("event_rescore", st)
    return added


def run(send=True, now=None):
    """run_hourly용 — (감지 수, 발송 수, 대기열 추가 수)"""
    import score as alpha
    c_all = cfg()
    c = c_all["alpha_watch"]
    now = now or common.now_kst()
    prune(c, now.date())
    st = common.load_state(STATE, {})
    passed, rows = alpha.load_latest(now.date())
    alerts = common.load_state("alerts", {})
    up = ROOT / "knowledge" / "models" / "earnings" / "upcoming.json"
    events = json.loads(up.read_text(encoding="utf-8"))["events"] if up.exists() else []
    since = _ts(st.get("last_run")) or (now - timedelta(hours=c["lookback_hours"]))
    items = recent_items(since, now)
    refs = {}
    found, p0 = detect(now, st, passed, alerts, events, c, items, refs)
    evaluated = st.get("evaluated", {})
    if send:
        try:   # 리포트 갱신 대기열(마스터 지시 2026-11-13, ADR-022) — 알파가 마지막 리포트 때보다 +1.0 이상
            sys.path.insert(0, str(ROOT / "scripts" / "tenbagger"))
            import alpha_refresh
            alpha_refresh.scan(now)
        except Exception as exc:
            common.record_health("src-alpha-refresh", False, f"{type(exc).__name__}: {exc}"[:200])
    n_sent = n_q = 0
    # 알파 점수가 없는 감시 종목에 실적·공시가 나오면 점수부터(모델) — 점수가 5 이상이면 그다음 동인·3요인
    import gate_ids
    for it in items:
        for e in it.get("entities_matched") or []:
            if e in gate_ids.watch() and (rows.get(e) or {}).get("total") is None:
                why = f"{it['doc_type']}: {it.get('title', '')[:90]}"
                n_q += enqueue(e, e, why, "알파 산정", refs={why: it})
    n_q += event_rescore(items, rows, now)   # 기존 목록 종목 이벤트 → 알파 재산정(2026-12-13, ADR-051)
    for eid, reasons in found.items():
        if evaluated.get(eid) == now.date().isoformat() and eid not in p0:
            continue
        name = (rows.get(eid) or {}).get("name", eid)
        kind = needs_update(eid, reasons, c, now.date())
        why_refs = {w: refs[(eid, w)] for w in reasons if (eid, w) in refs}
        if kind == "작성":
            n_q += enqueue(eid, name, " / ".join(reasons), "작성", refs=why_refs)
            continue
        note = None
        if kind == "갱신":
            n_q += enqueue(eid, name, " / ".join(reasons), "갱신", refs=why_refs)
            note = "※ 동인이 이번 정보 이전 가정 — 모델이 갱신 후 다시 보냄"
        try:
            _, sent = evaluate_and_send(eid, reasons, passed.get(eid), send, c_all, note, refs=refs, alpha_row=rows.get(eid))
            n_sent += bool(sent)
            evaluated[eid] = now.date().isoformat()
        except Exception as exc:
            common.record_health("src-alpha-watch", False, f"{eid}: {type(exc).__name__}: {exc}")
    st.update({"last_run": common.iso(now), "alpha_seen": {k: v for k, v in passed.items()},
               "evaluated": {k: v for k, v in evaluated.items() if v >= (now.date() - timedelta(days=7)).isoformat()}})
    common.save_state(STATE, st)
    common.record_health("src-alpha-watch", True, None)
    return len(found), n_sent, n_q


def find_inbox_item(eid, doc_type, title90, days=21):
    """수집함(radar/inbox/YYYYMMDD) 최근 days일에서 같은 종목·유형·제목 앞 90자 항목 — 대기열에 오래 머문 건(Ichor 11/03 8-K → 11/14 발송)"""
    now = common.now_kst()
    for k in range(days):
        folder = ROOT / "radar" / "inbox" / (now - timedelta(days=k)).strftime("%Y%m%d")
        if not folder.exists():
            continue
        for f in folder.glob("src-*.json"):
            try:
                it = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            if it.get("doc_type") == doc_type and it.get("title", "")[:90] == title90 and eid in (it.get("entities_matched") or []):
                return it
    return None


def queued_reasons(eid, reason):
    """'--reason "<대기열 reason>"'을 이유 조각으로 나누고 대기열에 남긴 원 항목을 되찾는다 → (이유 목록, {(id, 조각): 항목}).
    2026-11-14 Ichor: 'A / B'가 한 줄로 합쳐져 원 항목 연결이 끊겨 8-K 본문이 있는데도 '본문 미확인 — 제목만'으로 나갔다"""
    parts = [x.strip() for x in str(reason or "").split(" / ") if x.strip()] or [reason]
    stored = {}
    for x in load_queue():
        if x["id"] == eid:
            stored.update(x.get("refs") or {})
    refs = {}
    for w in parts:
        it = stored.get(w)
        if it is None:   # 예전 대기열(refs 없음) — 최근 수집함에서 같은 제목을 찾는다
            m = re.match(r"([^:]+): (.+)$", w)
            if m:
                it = find_inbox_item(eid, m[1], m[2])
        if it:
            refs[(eid, w)] = it
    return parts, refs


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--entity")
    ap.add_argument("--reason", default="수동 실행")
    ap.add_argument("--send", action="store_true")
    ap.add_argument("--dry", action="store_true", help="감지만 출력(상태 저장·발송 없음)")
    ap.add_argument("--check-narrative", nargs="*", metavar="ID", help="내러티브 파일 머리 점검(id 없으면 전부)")
    ap.add_argument("--queue-order", action="store_true", help="동인 대기열을 우선순위 순으로 출력")
    a = ap.parse_args(argv)
    if a.queue_order:
        import score as alpha_mod
        _, rows = alpha_mod.load_latest()
        alpha = {k: v.get("total") for k, v in rows.items()}
        now = common.now_kst()
        for x in ordered(now):
            print(f"{priority(x, alpha, now):5.2f}  {x['kind']}  {x['id']}  {x['reason'][:70]}")
        return 0
    if a.check_narrative is not None:
        d = ROOT / "knowledge" / "narratives" / "companies"
        bad = 0
        for p in sorted(d.glob("*.md")) if not a.check_narrative else [d / f"{x}.md" for x in a.check_narrative]:
            err = check_front(p.read_text(encoding="utf-8")) if p.exists() else "파일 없음"
            if err:
                bad += 1
                print(f"[내러티브 머리] {p.stem}: {err}")
        print(f"[내러티브 머리] 오류 {bad}건")
        return 1 if bad else 0
    if a.entity:
        import score as alpha
        passed, rows = alpha.load_latest()
        total = (rows.get(a.entity) or {}).get("total")
        reasons, refs = queued_reasons(a.entity, a.reason)
        text, sent = evaluate_and_send(a.entity, reasons, total, a.send, cfg(), refs=refs, alpha_row=rows.get(a.entity))
        print(text)
        print("발송" if sent else "(발송 안 함)")
        if a.send:   # 대기열에서 처리 완료로 제거 + 오늘 처리함으로 기록(매시간 루프의 같은 날 중복 발송 방지)
            q = [x for x in load_queue() if x["id"] != a.entity]
            QUEUE.write_text(json.dumps(q, ensure_ascii=False, indent=1), encoding="utf-8")
            st = common.load_state(STATE, {})
            st.setdefault("evaluated", {})[a.entity] = common.now_kst().date().isoformat()
            if total is not None and total >= 5.0:
                st.setdefault("alpha_seen", {})[a.entity] = total
            common.save_state(STATE, st)
        return 0
    if a.dry:
        import score as alpha
        now = common.now_kst()
        st = common.load_state(STATE, {})
        passed, _ = alpha.load_latest(now.date())
        up = ROOT / "knowledge" / "models" / "earnings" / "upcoming.json"
        events = json.loads(up.read_text(encoding="utf-8"))["events"] if up.exists() else []
        cw = cfg()["alpha_watch"]
        since = _ts(st.get("last_run")) or (now - timedelta(hours=cw["lookback_hours"]))
        found, p0 = detect(now, st, passed, common.load_state("alerts", {}), events, cw, recent_items(since, now))
        print(f"[알파 감지(시험)] 알파 기준 이상 {len(passed)}종목 · 감지 {len(found)}")
        for e, rs in found.items():
            print(f"- {e}: {' / '.join(rs)} · 동인 {'있음' if drivers_path(e).exists() else '없음'}")
        return 0
    n, s, q = run(send=a.send)
    print(f"[알파 감지] 감지 {n} · 발송 {s} · 동인 대기열 추가 {q}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
