"""신규 레이더 항목 → 모델 판정 (BUILD_PROMPT §10.5)

- 관련성 없는 항목(기업·키워드 매칭 0)은 모델 없이 P3 보관.
- 나머지는 헤드리스 Claude Code(`claude -p "/radar-triage …"`, 소형 모델)로 일괄 판정.
- P0: 즉시 알림 + impact-card(상위 모델) / P1: 즉시 알림(§21.13 실시간 전달) / P2: 대기열 → 하루 1통 요약(p2_digest) / P3: 보관
- 규칙 상향(promote.py, 2026-10-29): 모델이 P2·P3로 둔 AI 밸류체인 대형 거래·프런티어 AI 상장·주요 매체 단독·보유 종목 관련 사건은 P1
- claude CLI가 없거나 로그인 전이면 전부 브리프 대기열(미판정)로 보내고 헬스에 기록.

사용: py radar/run_triage.py [--dry-run]
"""
import argparse
import json
import shutil
import subprocess
from datetime import timedelta
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common, gate  # noqa: E402
import notify  # noqa: E402
import origin  # noqa: E402
import promote  # noqa: E402

BATCH = common.STATE / "triage_batch.json"
BRIEF_QUEUE = common.STATE / "brief_queue.jsonl"
BATCH_SIZE = 25
RANK = {"P0": 3, "P1": 2, "P2": 1, "P3": 0}
SCHEMA = {
    "type": "object",
    "properties": {"results": {"type": "array", "items": {
        "type": "object",
        "properties": {
            "item_id": {"type": "string"},
            "level": {"type": "string", "enum": ["P0", "P1", "P2", "P3"]},
            "event_type": {"type": "string"},
            "what": {"type": "string"},
            "impact": {"type": "string"},
            "reason": {"type": "string"},
            "biz": {"type": "string"},
            "points": {"type": "array", "items": {"type": "string"}},
            "profile": {"type": "array", "items": {"type": "string"}},
            "synergy": {"type": "string"},
            "title_ko": {"type": "string"},
            "card_path": {"type": "string"}},
        "required": ["item_id", "level", "reason"]}}},
    "required": ["results"]}


STALE_H = 6   # 판정은 수집 직후 돈다 — 6시간 넘은 항목은 Pulse가 이미 다뤘다


def pending_items():
    done = set(common.load_state("triaged", {"ids": []})["ids"])
    out = []
    # 오늘·어제 폴더만 — 6시간(STALE_H) 넘은 항목은 어차피 판정 없이 닫는다. 14일 보관 inbox(3.4만 건)가 판정 기록 상한(3만 id)을
    # 넘자 밀려난 옛 id 수천 건이 매 회차 '미판정'으로 되살아나 다시 닫히며 판정이 느려졌다(2026-12-18 점검)
    keep = {(common.now_kst() - timedelta(days=d)).strftime("%Y%m%d") for d in (0, 1)}
    for f in sorted(p for p in common.INBOX.glob("[0-9]" * 8 + "/*.json") if p.parent.name in keep):   # 날짜 폴더의 항목만 — 하위 자료 폴더(jp_qa·notion_files·ir_audio 등)의 JSON에서 KeyError로 판정 전체가 멈췄다(2026-10-31~11-10)
        try:
            it = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(it, dict) and it.get("item_id") and it["item_id"] not in done:
            out.append(it)
    return out


def mark_triaged(ids):
    s = common.load_state("triaged", {"ids": []})
    s["ids"] = (s["ids"] + list(ids))[-30000:]
    common.save_state("triaged", s)


def to_brief(item, level, note=""):
    BRIEF_QUEUE.parent.mkdir(parents=True, exist_ok=True)
    with BRIEF_QUEUE.open("a", encoding="utf-8") as f:
        f.write(json.dumps({"level": level, "item_id": item["item_id"], "title": item["title"], "url": item["url"],
                            "entities": item.get("entities_matched", []), "note": note,
                            "at": common.iso(common.now_kst())}, ensure_ascii=False) + "\n")


def calls_today(add=0, kind=None):
    s = common.load_state("model_calls")
    day = common.now_kst().strftime("%Y-%m-%d")
    s[day] = s.get(day, 0) + add
    out = {day: s[day]}
    kinds = s.get("kinds") if s.get("kinds_day") == day else {}   # 호출 종류별(누가 상한을 쓰나 — 2026-12-18 점검)
    if add and kind:
        kinds[kind] = kinds.get(kind, 0) + add
    if kinds:
        out.update(kinds=kinds, kinds_day=day)
    common.save_state("model_calls", out)
    return s[day]


def optional_blocked():
    """부가 호출(번역·헤드라인·풀이·IPO)을 멈출 때인가 — 판정 몫을 남긴다(config/alert_rules.yaml caps.optional_share)"""
    caps = (common.load_yaml("config/alert_rules.yaml") or {}).get("caps", {})
    return calls_today() >= caps.get("daily_model_calls", 200) * float(caps.get("optional_share", 0.5))


def claude_exe():
    return shutil.which("claude")


def run_claude(prompt, model, schema=None, timeout=900, optional=False, kind=None):
    """optional=True: 부가 호출 — 판정 몫(caps.optional_share)을 넘으면 띄우지 않고 RuntimeError"""
    if optional and optional_blocked():
        raise RuntimeError("부가 모델 호출 몫 소진 — 판정 몫 보존")
    import model_budget   # 사용 한도 대기 중이면 띄우지 않는다 — Hold(RuntimeError)를 던진다(2026-11-24 점검 D1)
    model_budget.guard()
    cmd = [claude_exe(), "-p", prompt, "--model", model, "--output-format", "json",
           "--allowedTools", "Read,Glob,Grep,Write,Edit,Bash(py scripts/*)",
           "--permission-mode", "dontAsk", "--permission-prompts", "none"]
    if schema:
        cmd += ["--json-schema", json.dumps(schema, ensure_ascii=False)]
    # 작업 스케줄러(pyw, 창 없음)에서 콘솔 프로그램을 띄우면 Windows가 새 콘솔 창을 연다 → 숨김 콘솔로 실행
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.run(cmd, cwd=common.ROOT, capture_output=True, text=True, encoding="utf-8",
                          stdin=subprocess.DEVNULL, timeout=timeout, creationflags=flags, env=common.claude_env())
    calls_today(1, kind or ("optional" if optional else prompt.split()[0][:30]))
    out = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {}
    if proc.returncode != 0 or out.get("is_error"):
        model_budget.check_failure(str(out.get("result", proc.stderr)), "run_claude")   # 한도 문구면 Hold
        raise RuntimeError(f"claude 실패({proc.returncode}): {str(out.get('result', proc.stderr))[:200]}")
    return out


def deep_analysis(result, item):
    """P0: impact-card 완성(상위 모델). 실패해도 알림은 이미 나감."""
    caps = (common.load_yaml("config/alert_rules.yaml") or {}).get("caps", {})
    s = common.load_state("p0_deep")
    day = common.now_kst().strftime("%Y-%m-%d")
    if s.get(day, 0) >= caps.get("daily_p0_deep_analysis", 10):
        return
    try:
        run_claude(f"/impact-card {result.get('card_path') or item['item_id']}", "sonnet", timeout=1500)
        s = {day: s.get(day, 0) + 1}
        common.save_state("p0_deep", s)
    except Exception as exc:
        common.record_health("impact-card", False, exc)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    items = pending_items()
    if not items:
        print("판정할 항목 없음")
        return 0
    cutoff = common.iso(common.now_kst() - timedelta(hours=STALE_H))   # 멈췄던 동안 쌓인 옛 항목은 판정·발송하지 않고 닫는다(2026-11-10 복구 — 7,188건 적체)
    stale = [it for it in items if (it.get("saved_at") or it.get("detected_at") or "") < cutoff]
    mark_triaged(it["item_id"] for it in stale)
    items = [it for it in items if it not in stale]
    if stale:
        print(f"오래된 항목 {len(stale)}건 판정 없이 닫음({STALE_H}시간 초과)")
    relevant, archived = [], []
    for it in items:
        (relevant if it.get("entities_matched") or it.get("keywords_matched") else archived).append(it)
    mark_triaged(it["item_id"] for it in archived)
    print(f"신규 {len(items)} (관련 {len(relevant)}, 무관 보관 {len(archived)})")
    if not relevant or args.dry_run:
        return 0

    caps = (common.load_yaml("config/alert_rules.yaml") or {}).get("caps", {})
    rule_sent = set(common.load_state("rule_p0", {"ids": []})["ids"])
    fast_sent = set(common.load_state("rule_fast", {"ids": []})["ids"])   # run_poll 규칙 빠른 길로 이미 보낸 건
    exe = claude_exe()
    for i in range(0, len(relevant), BATCH_SIZE):
        batch = relevant[i:i + BATCH_SIZE]
        if not exe or calls_today() >= caps.get("daily_model_calls", 200):
            why = "claude CLI 없음" if not exe else "일일 모델 호출 상한"
            for it in batch:
                to_brief(it, "미판정", why)
            mark_triaged(it["item_id"] for it in batch)
            common.record_health("triage", False, why)
            continue
        try:   # 카드 전에 원문을 실제로 연다(마스터 지시 2026-11-13) — 판정 모델은 fulltext(숫자 문장·발췌·실패 사유)를 읽고 쓴다
            import fulltext
            fulltext.enrich(batch)
            for it in batch:
                if (it.get("fulltext") or {}).get("excerpt"):
                    it["fulltext"] = {**it["fulltext"], "excerpt": it["fulltext"]["excerpt"][:1500]}
        except Exception as exc:
            common.record_health("src-fulltext", False, f"{type(exc).__name__}: {exc}"[:200])
        BATCH.write_text(json.dumps(batch, ensure_ascii=False, indent=1), encoding="utf-8")
        try:
            out = run_claude(f"/radar-triage {BATCH.relative_to(common.ROOT).as_posix()}", "haiku", SCHEMA)
            results = (out.get("structured_output") or {}).get("results", [])
            common.record_health("triage", True)
        except Exception as exc:
            common.record_health("triage", False, exc)
            for it in batch:
                to_brief(it, "미판정", "판정 실패")
            mark_triaged(it["item_id"] for it in batch)
            continue
        by_id = {it["item_id"]: it for it in batch}
        for r in results:
            it = by_id.get(r["item_id"])
            if not it:
                continue
            lvl = r["level"]
            why_up = None
            if lvl in ("P1", "P2", "P3"):   # 규칙 상향(radar/promote.py) — T0 중심 판정이 낮춘 AI 밸류체인 사건·보유 종목
                why_up = promote.check(it, record=False)   # 서명은 보낼 때만(promote.check 설명)
                new = promote.level_for(it, why_up) if why_up else None
                if new and RANK[new] > RANK[lvl]:
                    lvl, r["reason"] = new, f"{why_up} (모델 {r['level']}: {r.get('reason', '')})"
                    r["what"] = f"[{why_up}] {r.get('what') or it['title']}"
            if lvl in ("P0", "P1"):   # 재인용 기사는 원보도로(2026-11-02 마스터 지시)
                it = origin.apply(it)
            if lvl in ("P0", "P1") and not why_up:   # 규칙 상향 건은 서명으로 이미 중복을 막는다
                if lvl == "P1" and promote.noise(it):   # 콜 녹취 전재·영상·브리핑·시세 페이지 — 새 사실 아님(2026-10-29). P0는 내리지 않는다
                    lvl, r["reason"] = "P2", f"잡음 하향(모델 {r['level']}): {r.get('reason', '')}"
                else:
                    dup = promote.duplicate_of(it)
                    if dup:
                        lvl, r["reason"] = "P2", f"중복 하향(이미 보냄: {dup[:60]})"
            ev_prefix = ""
            if lvl in ("P0", "P1"):   # 원문 중심·사건당 한 번(2026-10-29 마스터 지시)
                go, ev_prefix, why_ev = promote.event_gate(it, lvl)
                if not go:
                    lvl, r["reason"] = "P2", f"{why_ev} (모델 {r['level']})"
                elif why_up:
                    promote.commit(it)
            card = Path(r.get("card_path") or "").stem or None
            if lvl in ("P0", "P1") and r.get("profile"):   # 회사 설명 3줄 저장(30일) — 다음 알림은 다시 묻지 않는다
                notify.remember_profile(it.get("entities_matched"), r["profile"])
            if r.get("title_ko"):
                it["title_ko"] = r["title_ko"]   # 한국어 제목(마스터 지시 2026-11-29)
            # 보낼 등급만 글을 만든다 — format_item이 외국어 제목마다 번역 모델을 부른다(title_ko). P2·P3까지 만들다
            # 2026-12-18 하루 172회 번역 호출로 일일 모델 상한(200)이 새벽 6시에 차서 그 뒤 판정·실시간 알림이 멈췄다
            msg = notify.format_item(lvl, it, r.get("what"), r.get("impact"), card, r.get("biz"), r.get("points"), r.get("profile"), r.get("synergy")) if lvl in ("P0", "P1") else None
            ok, why = notify.telegram_allowed(it)
            if ok and lvl in ("P0", "P1"):   # 재색인된 옛 기사(마스터 지적 2026-11-29)
                import freshness
                fs = freshness.stale_of(it)
                if fs:
                    ok, why = False, f"옛 기사 재색인(첫 색인 {fs[:10]})"
            if ok and not gate.is_fresh(it, "alert"):  # 판정 사이 시간이 지나 오래된 자료는 보내지 않음
                ok, why = False, f"오래됨(공개 {str(it.get('published_at', ''))[:16]})"
            if lvl in ("P0", "P1") and not ok:
                to_brief(it, lvl, why)
                if lvl == "P0":
                    deep_analysis(r, it)
                continue
            if it["item_id"] in fast_sent:   # 규칙 빠른 길로 이미 발송 — 다시 보내지 않고 P0 심층 분석만
                if lvl == "P0":
                    deep_analysis(r, it)
                continue
            if lvl in ("P0", "P1"):  # 실시간 전달: P1도 묶지 않고 건별 즉시(§21.13)
                ref = notify.remember_alert(it, lvl, r.get("what"), r.get("impact"), card)
                notify.send(msg, lvl, ref=ref, html_mode=True)   # 한 줄 양식(2026-10-29) — 머리말·등급 코드 없음
                if lvl == "P0":
                    deep_analysis(r, it)
            elif lvl == "P2":
                to_brief(it, "P2", r.get("reason", ""))
        mark_triaged(by_id.keys())
    return 0


if __name__ == "__main__":
    sys.exit(main())
