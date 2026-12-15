"""Chiip IB Conference — IB 주최 투자자 콘퍼런스 일정·전사 팔로업 (마스터 지시 2026-12-04)

마스터: "IB Conference 콜도 어닝콜처럼 텔레그램 피드로 정리해 제공하고 텐배거 알파 점수를 매기고 텐배거 리포트를 작성할 때도 쓰도록 하라.
        모든 IB Conference를 팔로업하라. Fiscal.ai에 스크립트가 올라오는지 보고, 다양한 채널을 통해 어떤 IB Conference가 이뤄지고 있는지
        해당 Conference의 스케줄이 어떻게 되는지 보고 상장 기업들의 스크립트를 분석하는 방향으로 시스템을 설계하라"

결정론 스크립트는 MCP를 부를 수 없다(ADR-012) — 어닝콜 전사 감시(transcript_watch.py)처럼 '코드·목록 만들기 → 모델이 MCP 호출 → 결과 넣기'로 돈다.
  ① 일정: --cal-code(Fiscal.ai events_calendar 콘퍼런스, IB 주최만) → 모델 execute_code → --cal-put. 레이더 수집함 제목(참가 예고·'Presents at')도 합친다.
     → knowledge/models/conferences/ib_calendar.json(콘퍼런스별 날짜·참가 종목, 감시 종목 표시) — 모든 IB 콘퍼런스를 담는다.
  ② 전사 대기: 감시 종목(어닝 감시 전체 = transcript_watch 대응표)의 참가 건은 행사 뒤 wait_days까지 대기한다. 미국 종목은 Easyconomics
     company_ir_events(event_type=conferences)를 --check 목록대로 부르고 응답을 --put으로 넣는다(has_transcript면 '정리 대상').
     미국 밖은 TradingView 문서(transcripts)로 tier 0·1만. Fiscal.ai company_ir_events는 지금 실적만 — 주 1회 --fiscal-code로 콘퍼런스 전사 여부를 다시 본다.
  ③ 정리: 모델이 company_ir_transcript로 읽고(라이선스 자료 — 자기 말 요지, 인용 15단어 이하) 노트 knowledge/models/conferences/notes/<id>/<날짜>_<주최>.md를 쓰고
     ⑤ IB 콘퍼런스 피드(knowledge/methods/earnings_format.md ⑤)를 개인 봇으로 보낸 뒤 --done. 노트는 gather.py 원천 ib_conf(--about)로
     알파 산정·Analysis(텐배거) 리포트·Portfolio가 읽는다.
  ④ 주간 일정: --brief가 다음 7일 IB 콘퍼런스와 감시 종목 참가 명단을 월요일 아침 한 통(run_hourly).
사용: py radar/ib_conf.py                       # 상태(JSON)
      py radar/ib_conf.py --cal-code              # Fiscal.ai execute_code 본문
      py radar/ib_conf.py --cal-put <파일>         # execute_code 출력 → 일정·대기 건
      py radar/ib_conf.py --check                 # 이번 회차 Easyconomics company_ir_events 호출할 티커(JSON)
      py radar/ib_conf.py --put <파일>             # {티커: company_ir_events 응답} → 새 전사(정리 대상)
      py radar/ib_conf.py --done <티커> <event_id> <노트 경로> [--no-feed <이유>]
      py radar/ib_conf.py --alpha <id> "<이유>"     # 알파 동인이 바뀌었으면 '알파 산정' 대기열
      py radar/ib_conf.py --about <id> [티커]      # 종목의 콘퍼런스 노트·예정(gather 원천)
      py radar/ib_conf.py --brief [--send]        # 주간 일정 글
"""
import csv
import json
import re
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

STATE = "ib_conf"
CFG = "config/ib_conf.yaml"
TPL = common.ROOT / "scripts" / "fiscal" / "templates" / "ib_conf_calendar.js"
DIR = common.ROOT / "knowledge" / "models" / "conferences"
CAL = DIR / "ib_calendar.json"
NOTES = DIR / "notes"
LOG = DIR / "ib_log.csv"
INBOX = common.ROOT / "radar" / "inbox"
UTC = timezone.utc


def cfg():
    return common.load_yaml(CFG) or {}


def host_of(title, c=None):
    for name, pat in ((c or cfg()).get("hosts") or {}).items():
        if re.search(pat, title or ""):
            return name
    return None


THEMES = [("technology", r"tech|tmt|technology"), ("ai", r"\bai\b"), ("media", r"media|communacopia|communicopia"), ("telecom", r"telecom"),
          ("industrials", r"industrial"), ("transportation", r"transport"), ("autos", r"auto"), ("materials", r"material|chemical"),
          ("healthcare", r"health|biotech|medtech|pharma"), ("consumer", r"consumer|retail"), ("energy", r"energy|power|utilit|oil|gas"),
          ("financials", r"financ|bank|insurance|fintech"), ("leveraged", r"leveraged"), ("real estate", r"real estate|reit"),
          ("semis", r"semiconductor"), ("software", r"software|saas"), ("internet", r"internet"), ("aerospace", r"aerospace|defen[cs]e"),
          ("mining", r"mining|metals"), ("gaming", r"gaming|lodging|leisure"), ("infrastructure", r"infrastructure"), ("growth", r"growth"),
          ("china", r"china|asia"), ("japan", r"japan"), ("europe", r"europe|london"), ("small cap", r"small|mid[- ]?cap"), ("crypto", r"crypto|digital asset")]
NOISE = [r"\s*transcript\b.*$", r"\s*-\s*(slideshow|seeking alpha).*$", r"^\s*\d{1,2}(:\d\d)?\s*[ap]\.?m\.?\s*\w*\s*:?\s*", r"^.*?\bappearance\s*[:—-]\s*",
         r"\s*[—-]\s*[^—-]*appearance.*$", r"\s*\((?:[^)]*)\)\s*$", r"\s*,\s*[A-Z][a-z]+(?:,? [A-Z]{2})?\s*$"]


def conf_name(title, company=""):
    """제목에서 회사 이름·'presents at'·전사 꼬리·시각·장소를 걷어 콘퍼런스 이름만"""
    t = str(title or "")
    for p in NOISE:
        t = re.sub(p, "", t, flags=re.I)
    if company and len(company) > 3 and t.lower().startswith(company.lower()[:12]):
        t = t[len(company):]
    m = re.search(r"(?i)\b(?:presents?|presenting|participates?|participating|to participate|to present|to host|fireside chat)\b\s+(?:at|in)?\s*(?:the\s+)?(.*)$", t)
    if m:
        t = m.group(1)
    m = re.search(r"(?i)\bat\s+(?:the\s+)?(.*\bconference.*)$", t)
    if m:
        t = m.group(1)
    return t.strip(" -—:,") or str(title)


EVENT_WORD = re.compile(r"(?i)conference|forum|summit|symposium|week|tour|field ?trip|investor day|showcase|seminar")


def themes(name):
    low = name.lower()
    return [k for k, p in THEMES if re.search(p, low)] or ["general"]


def conf_key(name, host, d):
    """같은 행사의 표기 흔들림(회차·연도·장소·전사 꼬리)을 묶는다 — 월 + 주최 + 주제어"""
    return f"{d[:7]}|{host}|{'+'.join(themes(name))}"


def _ids():
    try:
        import transcript_watch
        out = dict(transcript_watch._ids())
    except Exception:
        out = {}
    # 발굴 명부(마스터 TradingView 와치리스트·테마 universe)의 미국 종목도 추적한다 —
    # 2026-12-05 마스터 지시 "퀀티뉴엄 UBS Conference 콜은 왜 Pulse로 다루지 않았나": QNT가 실적 감시 목록에 없어 '일정만'이었다
    try:
        import re
        txt = (common.ROOT / "config" / "discovery.yaml").read_text(encoding="utf-8")
        for m in re.finditer(r'\{"id": "([^"]+)"[^{}]*?"market": "us", "code": "([A-Z.\-]+)"', txt):
            out.setdefault(m.group(2), m.group(1))
    except Exception:
        pass
    return out


def _tier(cid):
    try:
        import transcript_watch
        return transcript_watch._tier(cid)
    except Exception:
        return 2


def is_us(key, c=None):
    return str(key).split("_")[0].upper() in set((c or cfg()).get("us_exchanges") or [])


def ticker_of(key):
    return str(key).split("_", 1)[-1]


# ---------- ① 일정 ----------
def cal_code(now=None):
    c = cfg()
    today = (now or common.now_kst()).date()
    pat = "|".join(f"(?:{p})" for p in (c.get("hosts") or {}).values())
    return (TPL.read_text(encoding="utf-8").replace("__START__", (today - timedelta(days=c.get("calendar_back_days", 3))).isoformat())
            .replace("__END__", (today + timedelta(days=c.get("calendar_ahead_days", 28))).isoformat()).replace("__HOSTS__", json.dumps(pat)).replace("__OWN__", json.dumps(c.get("company_events") or "(?!)")))


def _utc(d, utc):
    if utc:
        return datetime.fromisoformat(str(utc).replace("Z", "+00:00")).astimezone(UTC)
    return datetime.fromisoformat(d).replace(tzinfo=UTC) + timedelta(hours=22)   # 시각 미정이면 그날 미국 장 마감 무렵


OWN_HOST = "회사 IR 행사"


def own_event(title, c=None):
    """회사 자체 IR 행사(Investor Day·Capital Markets Day·Quantum Day 등) — 마스터 지시 2026-12-09"""
    pat = (c or cfg()).get("company_events")
    return bool(pat and re.search(pat, title or "", re.I))


def add_event(st, key, name, d, utc, title, src, ids=None, c=None, sector=None, own=False):
    c = c or cfg()
    host = host_of(title, c) or (OWN_HOST if own or own_event(title, c) else None)
    if not host or not d:
        return None
    cname = conf_name(title, name or "")
    if src.startswith("inbox"):
        name = None   # 수집함 제목의 회사 이름은 믿지 않는다(티커 'A'가 글자를 지웠다)
    ck = conf_key(cname, host, d)
    rid = f"{key}|{d}|{host}"
    ev = st.setdefault("events", {})
    if rid in ev:
        r = ev[rid]
        r.setdefault("src", [])
        if src not in r["src"]:
            r["src"].append(src)
        if utc and not r.get("utc_known"):
            r.update(utc=_utc(d, utc).isoformat(), utc_known=True)
        return r
    cid = (ids or {}).get(key) or (ids or {}).get(ticker_of(key))
    ev[rid] = {"key": key, "ticker": ticker_of(key), "name": name, "id": cid, "date": d, "utc": _utc(d, utc).isoformat(), "utc_known": bool(utc),
               "title": title, "conf": cname, "conf_key": ck, "host": host, "sector": sector, "src": [src],
               "tracked": bool(cid), "status": "scheduled" if cid else "listed"}
    return ev[rid]


def cal_put(path, now=None):
    now = now or datetime.now(UTC)
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    cols = doc.get("cols") or ["key", "name", "date", "utc", "title", "sector", "status"]
    st, c, ids = common.load_state(STATE, {}), cfg(), _ids()
    n = 0
    for row in doc.get("events") or []:
        r = dict(zip(cols, row)) if isinstance(row, list) else row
        if add_event(st, r["key"], r.get("name"), str(r.get("date") or "")[:10], r.get("utc"), r.get("title"), "fiscal", ids, c, r.get("sector"),
                     own=r.get("type") in ("investor_day", "company_update_call")):
            n += 1
    n_in = scan_inbox(st, ids, c, now)
    st["cal_at"] = now.isoformat()
    roll(st, now, c)
    write_calendar(st, now)
    common.save_state(STATE, st)
    return {"fiscal_rows": len(doc.get("events") or []), "ib_events": n, "inbox_hints": n_in, "tracked_pending": sum(r["status"] == "wait" for r in st["events"].values())}


INBOX_PAT = re.compile(r"(?i)\b(to (?:participate|present|host)|presents? at|participat\w* in|fireside chat)\b.*\bconference\b")


def scan_inbox(st, ids, c, now, days=4):
    """레이더 수집함 제목 — 회사 IR 보도자료 '참가 예고', Seeking Alpha 'Presents at …'(행사 직후 전사 게재 신호)"""
    n, cut = 0, (now - timedelta(days=days)).astimezone(UTC)
    rev = {v: k for k, v in ids.items()}
    for d in sorted(INBOX.glob("20*"))[-days - 1:]:
        for f in d.glob("*.json"):
            try:
                it = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            title = re.sub(r"^\[IR\]\s*\w+:\s*", "", str(it.get("title") or ""))
            if not ((INBOX_PAT.search(title) and host_of(title, c)) or own_event(title, c)):
                continue
            tk = it.get("ticker") or (re.search(r"\(([A-Z]{1,5})\)", title) or [None, None])[1]
            ent = [e for e in re.findall(r"'([\w\-.]+)'", str(it.get("entities_matched") or "")) if e in rev]
            key = rev.get(ent[0]) if ent else next((k for k in ids if ticker_of(k) == tk), None) if tk else None
            if not key:
                continue
            pub = str(it.get("published_at") or it.get("saved_at") or "")[:10]
            if not pub or datetime.fromisoformat(pub).replace(tzinfo=UTC) < cut - timedelta(days=1):
                continue
            past = re.search(r"(?i)presents? at|transcript", title)
            if add_event(st, key, it.get("ticker") or tk, pub, None, title, "inbox_sa" if past else "inbox_ir", ids, c):
                n += 1
    return n


def roll(st, now, c=None):
    """예정 → 행사 뒤 대기 → 기한 만료, 오래된 기록 정리"""
    c = c or cfg()
    ids = None
    for r in st.get("events", {}).values():
        t = datetime.fromisoformat(r["utc"])
        if r["status"] == "listed":   # 감시 대응표가 넓어지면(발굴 명부 등) 이미 '일정만'인 건도 추적으로 올린다(2026-12-05)
            ids = _ids() if ids is None else ids
            cid = ids.get(r["key"]) or ids.get(r["ticker"])
            if cid:
                r.update(id=cid, tracked=True, status="scheduled")
        if r["status"] == "scheduled" and t + timedelta(hours=1) <= now:
            r["status"] = "wait"
        if r["status"] == "wait" and t + timedelta(days=c.get("wait_days", 14)) < now:
            r["status"] = "expired"
    old = (now - timedelta(days=90)).isoformat()
    st["events"] = {k: v for k, v in st.get("events", {}).items() if v["utc"] >= old or v["status"] in ("found",)}


def write_calendar(st, now):
    confs = {}
    for r in st.get("events", {}).values():
        r["conf"] = conf_name(r["title"], r.get("name") if "fiscal" in (r.get("src") or []) else "")   # 정규화 규칙이 바뀌면 다시 묶는다
        r["host"] = host_of(r["title"]) or r["host"]
        r["conf_key"] = conf_key(r["conf"], r["host"], r["date"])
        g = confs.setdefault(r["conf_key"], {"conf": r["conf"], "host": r["host"], "dates": [], "companies": [], "names": {}})
        g["names"][r["conf"]] = g["names"].get(r["conf"], 0) + (0 if "inbox" in "".join(r.get("src") or []) else 1)
        g["dates"].append(r["date"])
        g["companies"].append({"ticker": r["ticker"], "name": r["name"], "id": r.get("id"), "date": r["date"], "status": r["status"]})
    out = []
    for g in confs.values():
        g["start"], g["end"] = min(g["dates"]), max(g["dates"])
        g["conf"] = max(g.pop("names").items(), key=lambda kv: (bool(EVENT_WORD.search(kv[0])), kv[1], -len(kv[0])))[0]   # 행사 이름다운 표기 먼저
        g.pop("dates")
        g["n"] = len(g["companies"])
        g["tracked"] = sorted({x["id"] for x in g["companies"] if x["id"]})
        out.append(g)
    out.sort(key=lambda g: (g["start"], -len(g["tracked"]), -g["n"]))
    DIR.mkdir(parents=True, exist_ok=True)
    asof = now.astimezone(timezone(timedelta(hours=9))).isoformat(timespec="minutes")
    body = ",\n".join(json.dumps(g, ensure_ascii=False) for g in out)   # 콘퍼런스 한 줄씩 — 매일 갱신해도 diff가 작다
    CAL.write_text('{"as_of": "' + asof + '", "conferences": [\n' + body + "\n]}\n", encoding="utf-8", newline="\n")


# ---------- ② 전사 대기 ----------
def interval_min(r, now, c=None):
    age = (now - datetime.fromisoformat(r["utc"])).total_seconds() / 3600
    for lim, every in (c or cfg()).get("check_steps") or [[None, 180]]:
        if lim is None or age <= lim:
            return every
    return 180


def to_check(st, now, c=None):
    """확인 차례인 대기 건(미국 = Easyconomics) — 종목 단위로 묶어 tier·행사일 순"""
    c = c or cfg()
    last = st.get("checked", {})
    out = {}
    for r in st.get("events", {}).values():
        if r["status"] != "wait":
            continue
        tk = r["ticker"]
        lt = last.get(tk)
        if lt and datetime.fromisoformat(lt) + timedelta(minutes=interval_min(r, now, c)) > now:
            continue
        r.setdefault("tier", _tier(r["id"]))
        route = "easyconomics" if is_us(r["key"], c) else ("tradingview" if r["tier"] < 2 else None)
        if route and tk not in out:
            out[tk] = {"ticker": tk, "key": r["key"], "id": r["id"], "route": route, "tier": r["tier"], "date": r["date"], "conf": r["conf"], "utc": r["utc"]}
    # 한 번도 안 본 종목 먼저(2026-12-06 마스터 지적 "Snowflake도 UBS Conference에 참석했는데 왜 안 다루나" — 대기 140건에 회차당 8건,
    # tier·행사일 순이라 tier 2 SNOW가 사흘 동안 한 번도 조회되지 않았다), 그다음 가장 오래 안 본 순
    # 미국(Easyconomics) 먼저(2026-12-13 — 미국 밖 tradingview 건이 한 번도 확인되지 않아 매 회차 앞자리를 차지해 Nasdaq 콘퍼런스 CSCO·APP·AMKR가 목록에 못 들었다),
    # 그 안에서 행사 뒤 48시간 안(확인 간격 짧은 건) → 한 번도 안 본 종목 → 최근 행사 먼저 → tier
    rows = sorted(out.values(), key=lambda x: (x["route"] != "easyconomics", interval_min(x, now, c) > 60,
                                             x["ticker"] in last, -date.fromisoformat(x["date"]).toordinal(), x["tier"], last.get(x["ticker"], "")))
    return rows[: c.get("check_per_round", 8)]


def to_summarize(st):
    return sorted([r for r in st.get("events", {}).values() if r["status"] == "found"], key=lambda r: (r.get("tier", 2), r["utc"]))


def put(path, now=None):
    """{티커: Easyconomics company_ir_events 응답(dict 또는 data 목록)} → 대기 건과 맞춘다(같은 주최 ±3일 또는 이름이 겹치면)"""
    now = now or datetime.now(UTC)
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    st, c = common.load_state(STATE, {}), cfg()
    roll(st, now, c)   # 2026-12-08 마스터 지적(웰스파고 TMT 12-07 누락) — 롤이 저장되지 않아 행사 뒤에도 'scheduled'로 남아 전사를 못 맞췄다
    found = []
    for tk, resp in doc.items():
        st.setdefault("checked", {})[tk] = now.isoformat()
        rows = resp.get("data") if isinstance(resp, dict) else resp
        rows = [dict(zip(("event_id", "report_date", "label", "has_transcript"), x)) if isinstance(x, list) else x for x in rows or []]   # 압축형 [id, 날짜, 이름, 전사]
        for x in rows:
            if not x.get("has_transcript"):
                continue
            rd, label = str(x.get("report_date") or "")[:10], x.get("label") or ""
            for r in st.get("events", {}).values():
                if r["ticker"] != tk or r["status"] != "wait" or not rd:
                    continue
                near = abs((date.fromisoformat(rd) - date.fromisoformat(r["date"])).days) <= 3
                same = host_of(label, c) == r["host"] or conf_key(conf_name(label), r["host"], r["date"]) == r["conf_key"]
                if near and same:
                    r.update(status="found", event_id=str(x.get("event_id")), label=label, conf=conf_name(label), found_at=now.isoformat(), qna=x.get("qna_timestamp"))
                    found.append(r)
                    break
            else:   # 일정에 없던 IB 콘퍼런스 전사(Fiscal 일정 누락) — 감시 종목이고 기다리는 기간 안이면 새로 올린다
                if not rd or not host_of(label, c) or date.fromisoformat(rd) < (now - timedelta(days=c.get("wait_days", 14))).date():
                    continue
                if any(r["ticker"] == tk and str(r.get("event_id")) == str(x.get("event_id")) for r in st.get("events", {}).values()):
                    continue
                key = next((r["key"] for r in st.get("events", {}).values() if r["ticker"] == tk), None)
                r = add_event(st, key, None, rd, None, label, "easyconomics", _ids(), c) if key else None
                if r and r["status"] in ("scheduled", "wait", "listed") and r.get("id"):
                    r.update(status="found", event_id=str(x.get("event_id")), label=label, found_at=now.isoformat(), tier=_tier(r["id"]))
                    found.append(r)
    common.save_state(STATE, st)
    return [dict(r, scope="⑤ 피드 + 노트") for r in sorted(found, key=lambda r: (r.get("tier", 2), r["utc"]))]


def done(tk, event_id, note, no_feed=None, now=None):
    now = now or datetime.now(UTC)
    if not (common.ROOT / note).exists() and not Path(note).exists():
        raise SystemExit(f"노트가 없다: {note} — 노트를 먼저 쓴다(gather 원천 ib_conf가 읽는다)")
    st = common.load_state(STATE, {})
    hit = [r for r in st.get("events", {}).values() if r["ticker"] == tk and str(r.get("event_id")) == str(event_id)]
    for r in hit:
        r.update(status="done", note=str(note), done_at=now.isoformat(), feed=not no_feed, no_feed=no_feed)
    common.save_state(STATE, st)
    new = not LOG.exists()
    with LOG.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        if new:
            w.writerow(["done_at", "id", "ticker", "date", "host", "conf", "event_id", "note", "feed"])
        for r in hit:
            w.writerow([now.astimezone(timezone(timedelta(hours=9))).isoformat(timespec="minutes"), r.get("id"), tk, r["date"], r["host"], r["conf"], event_id, note, "" if no_feed else "Y"])
    return {"done": len(hit)}


def due(now=None, st=None):
    """펄스 회차를 열지 — 일정이 오래됐거나, 확인 차례 대기 건·정리할 전사가 있으면"""
    now = now or datetime.now(UTC)
    st = st if st is not None else common.load_state(STATE, {})
    c = cfg()
    roll(st, now, c)
    common.save_state(STATE, st)   # 롤 결과를 남긴다(예정 → 대기)
    cal_old = not st.get("cal_at") or datetime.fromisoformat(st["cal_at"]) + timedelta(hours=c.get("calendar_every_h", 20)) <= now
    chk, summ = to_check(st, now, c), to_summarize(st)
    fis = not st.get("fiscal_at") or datetime.fromisoformat(st["fiscal_at"]) + timedelta(days=c.get("fiscal_recheck_days", 7)) <= now
    waiting = sum(r["status"] == "wait" for r in st.get("events", {}).values())
    return {"due": bool(cal_old or chk or summ), "calendar": cal_old, "check": [x["ticker"] for x in chk], "waiting": waiting,
            "to_summarize": len(summ), "fiscal_recheck": fis, "worker_ok": _worker_ok()}


def _worker_ok():
    """전용 작업자(radar/ib_conf_worker.py, 2026-12-13)가 최근 돌았으면 Pulse 1-1c는 건너뛴다"""
    try:
        import ib_conf_worker
        return ib_conf_worker.recent()
    except Exception:
        return False


def fiscal_code(st=None):
    """Fiscal.ai company_ir_events에 콘퍼런스 전사가 생겼는지(문서상 실적만) — 최근 정리한 종목 3곳의 eventType 목록"""
    st = st if st is not None else common.load_state(STATE, {})
    keys = list(dict.fromkeys(r["key"] for r in st.get("events", {}).values() if r["status"] in ("found", "done")))[:3] or ["NASDAQ_AMAT"]
    return ("async () => { const out = {}; for (const k of " + json.dumps(keys) + ") { try { const r = await codemode.company_ir_events({ companyKey: k });"
            " out[k] = [...new Set(r.map(x => x.eventType))]; } catch (e) { out[k] = String(e.message || e).slice(0, 80); } } console.log(JSON.stringify(out)); }")


def fiscal_put(path, now=None):
    now = now or datetime.now(UTC)
    doc = json.loads(Path(path).read_text(encoding="utf-8"))
    st = common.load_state(STATE, {})
    types = sorted({t for v in doc.values() if isinstance(v, list) for t in v})
    st.update(fiscal_at=now.isoformat(), fiscal_types=types)
    common.save_state(STATE, st)
    return {"fiscal_event_types": types, "conference_on_fiscal": any(t != "earnings" for t in types)}


def alpha(cid, reason):
    sys.path.insert(0, str(common.ROOT / "scripts" / "valuation" / "v2"))
    import alpha_watch
    st = common.load_state(STATE, {})
    name = next((r.get("name") or r["ticker"] for r in st.get("events", {}).values() if r.get("id") == cid), cid)
    alpha_watch.enqueue(cid, name, f"IB 콘퍼런스: {reason}", "알파 산정")
    return {"enqueued": cid, "reason": reason}


# ---------- ③ gather 원천 ----------
def about(cid, tk=None, days=180):
    st = common.load_state(STATE, {})
    lines = []
    d = NOTES / cid
    if d.exists():
        cut = (date.today() - timedelta(days=days)).isoformat()
        for f in sorted(d.glob("*.md"), reverse=True)[:4]:
            if f.name[:10] >= cut:
                lines += [f"## {f.name}", f.read_text(encoding="utf-8")[:5000]]
    up = [r for r in st.get("events", {}).values() if (r.get("id") == cid or (tk and r["ticker"] == tk)) and r["status"] in ("scheduled", "wait", "found")]
    for r in sorted(up, key=lambda r: r["date"]):
        lines.append(f"- {r['date']} {r['conf']} ({r['host']}) — {'예정' if r['status'] == 'scheduled' else '전사 대기' if r['status'] == 'wait' else '전사 있음, 정리 전'}")
    return lines or ["해당 없음(이 종목의 IB 콘퍼런스 노트·일정 없음)"]


# ---------- ④ 주간 일정 ----------
def brief(now=None):
    now = now or datetime.now(UTC)
    if not CAL.exists():
        return ""
    cal = json.loads(CAL.read_text(encoding="utf-8"))
    k = now.astimezone(timezone(timedelta(hours=9))).date()
    end = (k + timedelta(days=7)).isoformat()
    rows = []
    for g in cal["conferences"]:   # 이번 주(오늘~7일)에 참가하는 회사만 남긴다 — 이미 끝난 날짜는 빼고 묶음 기간도 다시 잰다
        cs = [x for x in g["companies"] if k.isoformat() <= x["date"] <= end]
        if cs and EVENT_WORD.search(g["conf"]):
            rows.append(dict(g, companies=cs, n=len(cs), start=min(x["date"] for x in cs), end=max(x["date"] for x in cs),
                             tracked=sorted({x["id"] for x in cs if x["id"]})))
    rows.sort(key=lambda g: (-len(g["tracked"]), g["start"], -g["n"]))
    if not rows:
        return ""
    out = [f"[Chiip IB Conference] 이번 주 IB 콘퍼런스 일정 — {k.isoformat()}~{end}"]
    for g in rows[:25]:
        span = g["start"][5:] if g["start"] == g["end"] else f"{g['start'][5:]}~{g['end'][5:]}"
        out += ["", f"➡️{g['conf']} ({g['host']}) {span}", f"참가 {g['n']}곳" + (f" · 감시 {len(g['tracked'])}곳" if g["tracked"] else "")]
        tick = list(dict.fromkeys(x["ticker"] for x in g["companies"] if x["id"]))
        if tick:
            out.append("감시 종목: " + ", ".join(tick[:12]) + (f" 외 {len(tick) - 12}" if len(tick) > 12 else ""))
    out += ["", "감시 종목은 행사 뒤 전사가 올라오면 요약 피드로 보냅니다."]
    return "\n".join(out)


def run():
    """run_hourly — 월요일 07시 KST 뒤 주 1회 일정 글"""
    now = datetime.now(UTC)
    k = now.astimezone(timezone(timedelta(hours=9)))
    st = common.load_state(STATE, {})
    wk = f"{k.isocalendar()[0]}-W{k.isocalendar()[1]}"
    if k.weekday() != 0 or k.hour < 7 or st.get("brief_week") == wk:
        return {"brief": "차례 아님"}
    text = brief(now)
    if text:
        import notify
        notify.send(text, "PULSE")
    st["brief_week"] = wk
    common.save_state(STATE, st)
    return {"brief": "보냄" if text else "일정 없음"}


SCOPE_RX = r"대상\s*(아님|아니|밖|외)|대상이\s*아니|비대상"


def fix_alpha_scope(text, ticker=None):
    """'알파 영향' 줄이 섹터를 이유로 '알파 대상 아님'이라 쓰면 현재 알파로 바꾼다 — 전 섹터가 알파 대상(마스터 지시 2026-12-15
    "알파 대상을 전(全) 섹터로 확장하라", 12/15 AT&T 피드 '알파 대상 아님(통신 서비스)'). 점수가 없거나 14일보다 오래됐으면 알파 산정 대기열에 넣는다"""
    out = []
    for ln in text.splitlines():
        if "알파 영향" in ln and re.search(SCOPE_RX, ln):
            cid, tot, day = None, None, None
            try:
                import ib_funnel
                cid = ib_funnel.to_id("us", ticker) if ticker else None
                r = ((json.loads((common.ROOT / "knowledge" / "models" / "alpha" / "latest.json").read_text(encoding="utf-8")).get("rows") or {}).get(cid) or {})
                tot, day = r.get("total"), r.get("scored_on")
            except Exception:  # noqa: BLE001
                pass
            fresh = tot is not None and day and (datetime.now(UTC).date() - datetime.strptime(str(day), "%Y%m%d").date()).days <= 14
            if fresh:
                ln = f"☞ 알파 영향: 동인 변화 없음 — 현재 알파 {tot:.2f}"
            else:
                if cid:
                    try:
                        alpha(cid, "IB 콘퍼런스 정리 — 알파 미산정·오래됨(전 섹터 대상, 2026-12-15)")
                    except Exception:  # noqa: BLE001
                        pass
                ln = "☞ 알파 영향: 알파 산정 대기" + (f"(직전 {tot:.2f})" if tot is not None else "")
        out.append(ln)
    return "\n".join(out)


def layout(text):
    """콘퍼런스 피드 문단(마스터 지시 2026-12-14 NTAP 예시): 제목 / 빈 줄 / ☞ 사업 + 행사 줄 / 빈 줄 / ■ 항목(사이 빈 줄 없음) /
    빈 줄 / ☞ Q&A 초점 / 빈 줄 / ☞ 알파 영향 / 빈 줄 / 고지"""
    L = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not L:
        return ""
    head, biz, items, tail = L[0], [], [], []
    for ln in L[1:]:
        s = ln.lstrip("☞").strip()
        if ln.startswith("■"):
            items.append(ln)
        elif s.startswith(("Q&A", "알파 영향")):
            tail.append("☞ " + s)
        elif s.startswith("행사:"):
            biz.append(s)
        elif not items and not tail:
            biz.append("☞ " + s if not biz else s)
        else:
            tail.append(ln)
    blocks = [head, "\n".join(biz), "\n".join(items)] + tail
    return "\n\n".join(b for b in blocks if b)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    g = lambda f: argv[argv.index(f) + 1]
    if "--cal-code" in argv:
        print(cal_code())
    elif "--cal-put" in argv:
        print(json.dumps(cal_put(g("--cal-put")), ensure_ascii=False))
    elif "--check" in argv:
        now = datetime.now(UTC)
        st = common.load_state(STATE, {})
        roll(st, now)
        print(json.dumps(to_check(st, now), ensure_ascii=False))
    elif "--put" in argv:
        print(json.dumps(put(g("--put")), ensure_ascii=False, indent=1))
    elif "--done" in argv:
        i = argv.index("--done")
        print(json.dumps(done(argv[i + 1], argv[i + 2], argv[i + 3], g("--no-feed") if "--no-feed" in argv else None), ensure_ascii=False))
    elif "--alpha" in argv:   # 콘퍼런스 발언이 알파 동인을 바꿨을 때 '알파 산정' 대기열
        i = argv.index("--alpha")
        print(json.dumps(alpha(argv[i + 1], argv[i + 2]), ensure_ascii=False))
    elif "--feed" in argv:   # 정리 피드 한 통(전용 작업자 — 2026-12-13)
        import notify
        fp = Path(g("--feed"))
        tk = (re.match(r"\d{8}_([A-Za-z0-9.\-]+)_conf", fp.stem) or [None, None])[1]
        print(notify.send(layout(fix_alpha_scope(fp.read_text(encoding="utf-8"), tk)), "PULSE"))
    elif "--fiscal-code" in argv:
        print(fiscal_code())
    elif "--fiscal-put" in argv:
        print(json.dumps(fiscal_put(g("--fiscal-put")), ensure_ascii=False))
    elif "--about" in argv:
        i = argv.index("--about")
        print("\n".join(about(argv[i + 1], argv[i + 2] if len(argv) > i + 2 and not argv[i + 2].startswith("--") else None)))
    elif "--brief" in argv:
        t = brief()
        print(t or "일정 없음")
        if t and "--send" in argv:
            import notify
            notify.send(t, "PULSE")
    else:
        st = common.load_state(STATE, {})
        print(json.dumps(dict(due(st=st), summarize=[{k: r.get(k) for k in ("ticker", "id", "date", "conf", "event_id")} for r in to_summarize(st)]), ensure_ascii=False))


if __name__ == "__main__":
    main(sys.argv[1:])
