"""어닝콜 전문 신규 게재 감시 (마스터 지시 2026-10-30 "어닝 콜이 막 끝나면 Fiscal.ai에 바로 올라오지 않고 스크립트가 올라오는 데 딜레이가 있다.
네가 탐지하는 종목군 중에 Fiscal.ai에 어닝콜 스크립트가 신규로 올라오는 게 있으면 이를 정리하도록 해라")

결정론 스크립트는 Fiscal.ai MCP를 직접 부를 수 없다(ADR-012) — 그래서 실적 일정처럼 '코드 만들기 → 모델이 execute_code → 결과 넣기'로 돈다.
  대상: Fiscal 실적 일정(knowledge/models/earnings/fiscal_calendar.json — 감시 종목 전체, 어제~)에서 콜이 끝난(예정 시각 + 1시간이 지난) 발표를
        상태 파일에 쌓아 두고(일정 파일은 매일 어제부터 새로 받으므로 지난 건은 여기서 보관), 발표 후 10일까지 전문을 기다린다.
  주기: 대기 건이 있을 때만, 마지막 확인 뒤 20분이 지나면 펄스(radar/pulse.py)가 'transcripts.due'로 회차를 연다 — 모델 폴링을 대기 건으로 묶어 둔다.
  우선순위: 보유 종목 > 레이더 테마·노션 Stocks·알파 5+ > 나머지. 한 회차에 정리는 2건까지(나머지는 다음 회차).
사용: py radar/transcript_watch.py                  # 상태 요약(JSON)
      py radar/transcript_watch.py --code           # 확인할 [{key, event}]를 채운 execute_code 본문(최대 36건)
      py radar/transcript_watch.py --put <파일>      # execute_code 출력 → 새로 올라온 전문 목록(정리 대상, 우선순위 순)
      py radar/transcript_watch.py --done <key> <event> [--no-feed <이유>]   # 정리를 마친 전문(④ 인사이트 피드 파일이 있어야 완료)
      py radar/transcript_watch.py --await <key> <event>  # 보도자료로 ②를 먼저 보낸 실적 — 전문이 오면 ②·③을 콜 기준으로 다시
한국 상장사(XKRX_)는 대기하지 않는다(마스터 지시 2026-10-30 "한국 상장회사들은 어닝콜 및 Q&A 스크립트를 공식 IR 사이트에 업로드하지 않으니") — 당기·직전 PT 경로 radar/pollers/kr_ir_docs.py.
  장부에는 남긴다(kr_ir_docs가 실적 구간 판단에 쓴다).
정리 범위: 보유·레이더 테마·노션 Stocks·알파 5+(tier 0·1)는 Dean's Ticker 3단(① 미발송이면 ①부터), 나머지(tier 2)는 ② 뉴팩트 한 통.
  + 어느 범위든 ④ 인사이트 피드 한 통(마스터 지시 2026-10-30 "뒤늦게 올라오면 뉴팩트 정리와 함께 인사이트 피드도") — 숫자는
  scripts/insight/call_feed.py(발표 반응 AR·β·게재까지 표류·Q&A 비교), 양식은 knowledge/methods/earnings_format.md ④. --done은 ④ 파일이 있어야 완료로 친다.
  이미 콜 기준 ②를 보낸 실적(②·③ 파일이 있고 --await 표시가 없음)은 '이미 정리'로 넘긴다.
"""
import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

STATE = "transcripts"
CAL = common.ROOT / "knowledge" / "models" / "earnings" / "fiscal_calendar.json"
TPL = common.ROOT / "scripts" / "fiscal" / "templates" / "transcript_check.js"
EARN = common.ROOT / "outputs" / "article" / "earnings"
WAIT_DAYS = 7         # 발표 뒤 이 기간까지 전문을 기다린다(2026-12-13 10→7 — 실측 최장 156시간 = 6.5일)
CALL_LAG_H = 1        # 예정 시각 + 이 시간이 지나야 콜이 끝난 것으로 본다
EVERY_MIN = 20        # 대기 건이 있을 때 확인 간격 — 콜이 끝난 지 24시간 안(STEPS 첫 칸)
# 2026-11-24 점검 D2(docs/audit/20261124_pipeline_audit.md): 찾은 전문 121건의 게재 지연은 중앙 8.1시간·90% 11.9시간·99% 24시간 안, 48시간 넘은 건 0건.
# 그런데 대기는 10일(WAIT_DAYS)이고 20분마다 확인해, 오래된 대기 건이 Pulse 모델 회차를 계속 열었다(11/22~24 회차 204번 중 93번이 이 확인).
# 콜 종료 뒤 경과로 간격을 늘린다: 24시간 안 20분 · 48시간 안 2시간 · 그 뒤 12시간(10일까지 기다리는 것은 그대로)
STEPS = ((24, 20), (48, 120), (None, 720))
# 2026-12-13 마스터 지시 "Pulse가 사용하는 Fiscal.ai 호출 비중을 절반으로 줄이도록"(ADR-053): Pulse Fiscal 사용의 42%가 이 확인이었다.
# ① 건별 간격 — 전에는 가장 짧은 간격(20분)이 되면 대기 건 전부(최대 36건)를 확인해, 닷새 지난 건도 20분마다 물었다. 이제 건마다 last_checked와 간격을 본다.
# ② 등급별 간격 — 게재 지연 실측(169건): 10% 2.6시간·25% 3.4·중앙 8.8·75% 11.0·90% 16.5시간, 48시간 넘은 건 3건(51.9·122·156시간).
#    tier 0·1(보유·테마·노션 Stocks·알파 5+ — 3단 정리)은 촘촘히, tier 2(② 뉴팩트 한 통)는 성기게. 한 건당 확인 수 약 52회·24회(전 100회 이상).
TIER_STEPS = {0: ((4, 30), (16, 40), (48, 120), (None, 720)), 1: ((4, 30), (16, 40), (48, 120), (None, 720)),
              2: ((16, 90), (48, 240), (None, 1440))}
MAX_CHECK = 36        # 한 번에 확인하는 건수(execute_code 60초 안)
PT_ONLY = ("XKRX_",)  # 전문을 기다리지 않는 시장 — 당기·직전 PT로 정리한다


def event_key(period):
    """'Q1 2027' → 'q1-2027'(Fiscal 이벤트 키). 연간 실적('FY 2026'·'Q4')은 q4"""
    m = re.search(r"Q([1-4])\D*(\d{4})", str(period or ""), re.I)
    if m:
        return f"q{m.group(1)}-{m.group(2)}"
    m = re.search(r"(?:FY|H2|Annual)\D*(\d{4})", str(period or ""), re.I)
    return f"q4-{m.group(1)}" if m else None


def _utc(e):
    s = e.get("utc")
    if s:
        return datetime.fromisoformat(s.replace("Z", "+00:00"))
    d = datetime.fromisoformat(e["date"]).replace(tzinfo=timezone.utc)
    return d + timedelta(hours=23)   # 시각 미정이면 그날 끝


def _ids():
    """회사 키 → 감시 id(우선순위 계산용). 실적 일정 모듈의 대응표를 그대로 쓴다"""
    from markets import earnings_calendar as ec
    us, keys = ec.fiscal_targets(ec.watch())
    out = dict(keys)
    for t, i in us.items():
        out.setdefault(t, i)
    return out


def _tier(cid):
    from pollers import gate
    if cid in gate.portfolio_ids():
        return 0
    return 1 if cid in gate.extra_focus() else 2


def refresh(st, now, cal=None):
    """일정 파일의 발표 건을 상태에 쌓고, 기한이 지난 대기 건은 '만료'로"""
    if cal is None:
        cal = json.loads(CAL.read_text(encoding="utf-8")) if CAL.exists() else {"events": []}
    ev = st.setdefault("events", {})
    idmap = None
    for e in cal.get("events") or []:
        k = event_key(e.get("period"))
        if not k or not e.get("key"):
            continue
        rid = f"{e['key']}|{k}"
        if rid in ev:
            continue
        if idmap is None:
            try:
                idmap = _ids()
            except Exception:
                idmap = {}
        cid = idmap.get(e["key"]) or idmap.get(e.get("ticker") or "")
        ev[rid] = {"key": e["key"], "event": k, "ticker": e.get("ticker"), "name": e.get("name"), "date": e["date"],
                   "utc": _utc(e).isoformat(), "id": cid, "status": "wait", **({"src": e["src"]} if e.get("src") else {})}
    cut = now - timedelta(days=WAIT_DAYS)
    for r in ev.values():
        if r["status"] == "wait" and datetime.fromisoformat(r["utc"]) < cut:
            r["status"] = "expired"
    for r in ev.values():   # Finnhub로 보충한 미국 일정(earnings_calendar.finnhub_topup)은 같은 회사의 Fiscal 일정(±5일)이 들어오면 물러난다 — 이벤트 키가 어긋나면 헛확인이 된다
        if r["status"] == "wait" and r.get("src") == "finnhub":
            d0 = datetime.fromisoformat(r["utc"])
            if any(o is not r and o["key"] == r["key"] and o.get("src") != "finnhub" and abs((datetime.fromisoformat(o["utc"]) - d0).days) <= 5 for o in ev.values()):
                r["status"] = "superseded"
    # 오래된 기록은 정리(60일)
    old = (now - timedelta(days=60)).isoformat()
    st["events"] = {k: v for k, v in ev.items() if v["utc"] >= old}
    return st


def pending(st, now):
    """콜이 끝났고 아직 전문이 없는 건 — 우선순위·발표일 순"""
    ready = [r for r in st.get("events", {}).values() if r["status"] == "wait" and not r["key"].startswith(PT_ONLY)
             and datetime.fromisoformat(r["utc"]) + timedelta(hours=CALL_LAG_H) <= now]
    for r in ready:
        r.setdefault("tier", _tier(r.get("id")) if r.get("id") else 2)
    return sorted(ready, key=lambda r: (r["tier"], r["utc"]))


def to_summarize(st):
    return sorted([r for r in st.get("events", {}).values() if r["status"] == "found"], key=lambda r: (r.get("tier", 2), r["utc"]))


def interval_min(r, now):
    """이 대기 건의 확인 간격(분) — 콜이 끝난 뒤 경과 시간과 등급으로 TIER_STEPS에서 고른다(2026-12-13, 전 STEPS)"""
    try:
        age = (now - datetime.fromisoformat(r["utc"])).total_seconds() / 3600 - CALL_LAG_H
    except (KeyError, TypeError, ValueError):
        return EVERY_MIN
    for lim, every in TIER_STEPS.get(r.get("tier", 2), TIER_STEPS[2]):
        if lim is None or age <= lim:
            return every
    return EVERY_MIN


def item_due(r, now):
    """이 건을 지금 확인할 차례인가 — 건별 마지막 확인 뒤 간격이 지났으면"""
    last = r.get("last_checked")
    return not last or datetime.fromisoformat(last) + timedelta(minutes=interval_min(r, now)) <= now


def due(now=None, st=None):
    """펄스 관문용 — 확인할 대기 건이 있고 마지막 확인 뒤 간격(대기 건 중 가장 짧은 것, STEPS)이 지났거나, 정리할 전문이 남았으면 True"""
    now = now or datetime.now(timezone.utc)
    st = refresh(st if st is not None else common.load_state(STATE, {}), now)
    last = st.get("last_check")
    waiting = pending(st, now)
    every = min((interval_min(r, now) for r in waiting), default=EVERY_MIN)
    check = any(item_due(r, now) for r in waiting)   # 건별(2026-12-13) — 전: 마지막 확인 뒤 가장 짧은 간격
    cal = calendar_stale(now)
    return {"due": check or bool(to_summarize(st)) or bool(cal), "check": check, "waiting": len(waiting), "to_summarize": len(to_summarize(st)),
            "calendar": cal, "every_min": every}


WATCH = common.ROOT / "config" / "earnings_watch.yaml"
CAL_MAX_H = 24  # 실적 일정이 이보다 오래되면 다시 받는다 — 2026-12-13 6→24(ADR-053, Pulse Fiscal의 23%). 그 사이 미국 일정은
                # radar/markets/earnings_calendar.py finnhub_topup(무료 키, run_hourly 6시간)이 보충한다


def calendar_stale(now=None):
    """실적 일정을 다시 받아야 하나 — 감시 목록이 일정보다 나중에 바뀌었거나(2026-11-19 PANW: 07:48 일정 뒤 편입돼 어닝콜 대기에서 빠짐)
    일정이 CAL_MAX_H시간보다 오래됐으면 이유 문자열, 아니면 None. 그동안 일정은 Portfolio 아침 회차에서만 받았다"""
    now = now or datetime.now(timezone.utc)
    if not CAL.exists():
        return "일정 파일 없음"
    try:
        fetched = datetime.fromisoformat(json.loads(CAL.read_text(encoding="utf-8")).get("fetched"))
    except (TypeError, ValueError):
        return "일정 받은 시각 없음"
    if WATCH.exists() and datetime.fromtimestamp(WATCH.stat().st_mtime, timezone.utc) > fetched and _new_non_us():
        return "감시 목록에 비미국 종목이 일정 뒤에 들어옴"   # 미국 종목만 늘었으면 Finnhub 보충이 맡는다(2026-12-13)
    if now - fetched > timedelta(hours=CAL_MAX_H):
        return f"일정이 {CAL_MAX_H}시간 넘음"
    return None


def _new_non_us():
    """지난 Fiscal 일정 조회(targets) 뒤 감시 목록에 들어온 비미국 회사 키가 있나 — targets가 없는 옛 파일이면 True(전처럼)"""
    try:
        data = json.loads(CAL.read_text(encoding="utf-8"))
        if "targets" not in data:
            return True
        from markets import earnings_calendar as ec
        _, keys = ec.fiscal_targets(ec.watch())
        return bool(set(keys) - set(data.get("targets") or []))
    except Exception:
        return True


def _rel(p):
    return p.relative_to(common.ROOT).as_posix() if p.is_relative_to(common.ROOT) else str(p)


def feed_path(r, now=None):
    """④ 인사이트 피드 파일 — 전문을 찾은 날(KST) 이름"""
    at = datetime.fromisoformat(r["found_at"]) if r.get("found_at") else (now or datetime.now(timezone.utc))
    day = (at + timedelta(hours=9)).strftime("%Y%m%d")
    return EARN / f"{day}_{(r.get('ticker') or '').upper()}_4.txt"


def earnings_files(r):
    """이미 보낸 Dean's Ticker 파일(발표일·다음 날·전문 발견일 KST 파일명, ④ = 인사이트 피드)"""
    t = (r.get("ticker") or "").upper()
    d = datetime.fromisoformat(r["date"])
    days = [d, d + timedelta(days=1)]
    if r.get("found_at"):
        days.append(datetime.fromisoformat(r["found_at"]) + timedelta(hours=9))
    out = {}
    for day in days:
        for n in (1, 2, 3, 4):
            p = EARN / f"{day.strftime('%Y%m%d')}_{t}_{n}.txt"
            if p.exists():
                out[n] = _rel(p)
    return out


def written_before_transcript(rel, prev_check):
    """② 파일이 직전 전문 확인보다 먼저 쓰였나 — 표시(--await)를 빠뜨려도 재분석이 빠지지 않게 시각으로 가른다"""
    if not prev_check:
        return False
    return datetime.fromtimestamp((common.ROOT / rel).stat().st_mtime, timezone.utc) < datetime.fromisoformat(prev_check)


def code(now=None):
    now = now or datetime.now(timezone.utc)
    st = refresh(common.load_state(STATE, {}), now)
    items = [{"key": r["key"], "event": r["event"]} for r in pending(st, now) if item_due(r, now)][:MAX_CHECK]   # 차례가 된 건만(2026-12-13)
    common.save_state(STATE, st)
    return TPL.read_text(encoding="utf-8").replace("__ITEMS__", json.dumps(items)), len(items)


def put(path, now=None):
    now = now or datetime.now(timezone.utc)
    text = Path(path).read_text(encoding="utf-8")
    data = json.loads(text[text.index("{"):text.rindex("}") + 1])
    st = refresh(common.load_state(STATE, {}), now)
    ev = st["events"]
    prev_check = st.get("last_check")
    for x in [f"{f['key']}|{f['event']}" for f in data.get("found") or []] + [m for m in data.get("missing") or [] if isinstance(m, str)]:
        if x in ev:   # 건별 마지막 확인 시각(오류 건은 남기지 않는다 — 다음 회차가 다시 묻는다)
            ev[x]["last_checked"] = now.isoformat()
    for f in data.get("found") or []:
        r = ev.get(f"{f['key']}|{f['event']}")
        if r and r["status"] == "wait":
            r.setdefault("tier", _tier(r.get("id")) if r.get("id") else 2)
            r.update({"status": "found", "found_at": now.isoformat(), "paragraphs": f.get("paragraphs"), "qa": f.get("qa"),
                      "lag_h": round((now - datetime.fromisoformat(r["utc"])).total_seconds() / 3600, 1)})
            files = earnings_files(r)
            if 2 in files and 3 in files and not r.get("await"):
                if written_before_transcript(files[2], prev_check):   # 직전 확인 때 전문이 없었으니 그 전에 쓴 ②는 보도자료 기준 — 콜 기준으로 다시(2026-10-30 재점검)
                    r["await"] = True
                else:   # 콜 기준 ②·③을 이미 보냈다
                    r.update({"status": "done", "done_at": now.isoformat(), "note": "이미 정리(②·③ 파일 있음)"})
    st["last_check"] = now.isoformat()
    st["last_errors"] = (data.get("errors") or [])[:10]
    common.save_state(STATE, st)
    return [dict(r, files=earnings_files(r), scope="3단" if r.get("tier", 2) < 2 else "② 뉴팩트",
                 feed={"file": _rel(feed_path(r)), "code": f"py scripts/insight/call_feed.py code {r['key']} {r['event']}"})
            for r in to_summarize(st)]


def _first_line(text):
    return next((ln.strip() for ln in text.splitlines() if ln.strip()), "")


def was_sent(path, r=None):
    """발송 여부 — 판정은 재발송 관문 scripts/ops/resend.py 하나로(2026-12-06 마스터 지시 "시스템에 명시하라"). '미발송'이 아니면(이미 발송·불확실) 보낸 것으로 친다"""
    sys.path.insert(0, str(common.ROOT / "scripts" / "ops"))
    import resend
    return resend.judge(path)[0] != "미발송"


def unsent(days=7, now=None):
    """완료로 표시됐지만 ④ 파일이 발송 기록에 없는 건 — Pulse 회차가 다시 보낸다"""
    now = now or datetime.now(timezone.utc)
    out = []
    for r in (common.load_state(STATE, {}).get("events") or {}).values():
        if r.get("status") != "done" or r.get("no_feed") or not r.get("done_at"):
            continue
        if now - datetime.fromisoformat(r["done_at"]) > timedelta(days=days):
            continue
        f = earnings_files(r).get(4)
        if f and not was_sent(common.ROOT / f, r):
            out.append({"key": r["key"], "event": r["event"], "ticker": r.get("ticker"), "file": f})
    return out


def done(key, event, no_feed=None, now=None):
    """정리 완료 — ④ 인사이트 피드 파일이 없으면 완료로 치지 않는다(다음 회차가 다시 잡는다). 피드를 못 쓰는 사유가 있으면 no_feed로 남긴다"""
    st = common.load_state(STATE, {})
    r = st.get("events", {}).get(f"{key}|{event}")
    if not r:
        return "해당 건 없음"
    if 4 not in earnings_files(r) and not no_feed:
        return f"미완료 — 인사이트 피드 파일 없음({_rel(feed_path(r))}). 보낸 뒤 다시, 못 쓰면 --no-feed <이유>"
    if 4 in earnings_files(r) and not no_feed and not was_sent(common.ROOT / earnings_files(r)[4], r):
        # 파일만 쓰고 텔레그램 발송이 빠진 채 완료 처리되던 구멍(2026-12-06 마스터 지적 — 세일즈포스 12/3 콜 반영 ②가 09:19 파일만 남고 안 나감)
        return f"미완료 — {earnings_files(r)[4]}을 쓰고 아직 보내지 않았다. notify.send(본문, 'PULSE')로 보낸 뒤 다시 --done"
    r.update({"status": "done", "done_at": (now or datetime.now(timezone.utc)).isoformat()})
    if no_feed:
        r["no_feed"] = no_feed
    common.save_state(STATE, st)
    return "완료"


def mark_await(key, event, now=None):
    """보도자료로 ②를 먼저 보낸 실적 — 전문이 오면 ②·③을 콜 기준으로 다시 쓴다(earnings_format.md)"""
    now = now or datetime.now(timezone.utc)
    st = refresh(common.load_state(STATE, {}), now)
    r = st["events"].get(f"{key}|{event}")
    if not r:
        return False
    r["await"] = True
    common.save_state(STATE, st)
    return True


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if "--code" in argv:
        body, n = code()
        print(body)
        print(f"// 확인 대상 {n}건", file=sys.stderr)
        return 0
    if "--put" in argv:
        print(json.dumps(put(argv[argv.index("--put") + 1]), ensure_ascii=False, indent=1))
        return 0
    if "--await" in argv:
        i = argv.index("--await")
        print("표시" if mark_await(argv[i + 1], argv[i + 2]) else "해당 건 없음(일정에 없는 실적)")
        return 0
    if "--done" in argv:
        i = argv.index("--done")
        nf = " ".join(argv[argv.index("--no-feed") + 1:]) if "--no-feed" in argv else None
        print(done(argv[i + 1], argv[i + 2], nf))
        return 0
    print(json.dumps(due(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
