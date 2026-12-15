"""IB 콘퍼런스·회사 IR 행사 전사 전용 작업자 (마스터 지적 2026-12-13 "55th Annual Nasdaq Investor Conference가 열렸는데 어닝콜 스크립트를 가져오지 않는 이유는?
주간 한도 상황을 차치하고 이 시스템이 가동하지 않는 이유가 뭔가? 문제를 해결하라")

원인: 일정·전사 확인·정리(radar/ib_conf.py)가 Pulse 모델 회차의 한 단계(docs/tasks/chiip-pulse.md 1-1c)뿐이었다. Pulse 파일은 매 회차 ib_conf.due=true를
넘겼지만, 회차가 IB Digest·어닝콜 전문·뉴스로 꽉 차 12/11 12:37 KST 뒤 이 단계를 한 번도 돌지 않았다(일정 갱신은 12/04가 마지막, 정리 대기 19건).
→ IB Digest 작업자(radar/ib_digest_worker.py)처럼 run_hourly 10분 관문이 따로 헤드리스 Claude를 띄운다. 모델 없는 관문은 결정론, 판단만 모델(CLAUDE.md).
헤드리스 CLI에 Fiscal.ai·Easyconomics·TradingView MCP가 연결돼 있다(claude mcp list, 2026-12-13 확인).
Pulse 1-1c는 작업자가 최근 WORKER_STALE_MIN분 안에 돌았으면 건너뛴다(radar/pulse.py가 ib_conf.worker_ok를 넘긴다).
사용: py radar/ib_conf_worker.py            # 관문(필요하면 작업자를 띄움)
      py radar/ib_conf_worker.py --worker   # 작업자 본체(관문이 띄운다)
      py radar/ib_conf_worker.py --dry      # 띄울지·무엇을 줄지만
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]
from pollers import common  # noqa: E402
import ib_conf  # noqa: E402

SOURCE_ID = "ib-conf-worker"
STATE = "ib_conf_worker"
LOCK = common.ROOT / "radar" / "state" / "ib_conf_worker.lock"
LOCK_MIN = 55
TIMEOUT_S = 50 * 60
GAP_MIN = 30            # 작업자 사이 최소 간격(분) — 확인 간격(check_steps 최소 60분)보다 짧게
WORKER_STALE_MIN = 90   # Pulse 1-1c가 건너뛰어도 되는 기준
MODEL = "sonnet"
TOOLS = ",".join([
    "Read", "Glob", "Grep", "Write", "Edit",
    "Bash(py radar/ib_conf.py:*)", "Bash(py radar/*)", "Bash(py scripts/tenbagger/gather.py:*)",
    "PowerShell(py radar/ib_conf.py:*)", "PowerShell(py radar/*)",
    "mcp__claude_ai_Fiscal_ai__execute_code", "mcp__claude_ai_Fiscal_ai__api_docs",
    "mcp__easyconomics__company_ir_events", "mcp__easyconomics__company_ir_transcript",
    "mcp__easyconomics__earnings_call_transcript", "mcp__easyconomics__earnings_summary",
    "mcp__claude_ai_TradingView__mcp-tv-get-documents", "mcp__claude_ai_TradingView__mcp-tv-get-document-view",
])

PROMPT = """Chiip IB Conference 작업자다. IB 주최 투자자 콘퍼런스·회사 자체 IR 행사의 일정·전사를 확인하고, 올라온 전사를 정리해 개인 텔레그램 피드로 보낸다.
절차·양식은 docs/tasks/chiip-pulse.md 1-1c(a~f)와 knowledge/methods/earnings_format.md ⑥을 먼저 Read로 읽고 그대로 따른다. 명령은 Bash 도구로 `py radar/ib_conf.py ...` 형태 그대로(cd·파이프·리다이렉트 없이).
지금 상태(py radar/ib_conf.py 출력): {status}
이번 회차 할 일:
a. calendar가 true면 `py radar/ib_conf.py --cal-code` 출력을 Fiscal.ai execute_code로 돌리고, 결과 JSON을 radar/inbox/ib_conf_cal.json 에 Write한 뒤 `py radar/ib_conf.py --cal-put radar/inbox/ib_conf_cal.json`.
b. `py radar/ib_conf.py --check` 목록의 티커마다: route easyconomics면 Easyconomics company_ir_events(ticker, event_type="conferences"), route tradingview면 mcp-tv-get-documents(category transcripts).
   응답을 {{티커: [[event_id, report_date, label, has_transcript], …]}}(최근 30일 행, 아무 행 없으면 빈 목록)로 radar/inbox/ib_conf_put.json 에 Write → `py radar/ib_conf.py --put radar/inbox/ib_conf_put.json`. 빈 목록도 꼭 넣는다(확인 시각이 기록돼야 다음 종목으로 넘어간다).
c. fiscal_recheck가 true면 `py radar/ib_conf.py --fiscal-code`를 execute_code → 결과를 radar/inbox/ib_conf_fiscal.json 에 Write → `--fiscal-put radar/inbox/ib_conf_fiscal.json`.
d. 정리: `py radar/ib_conf.py` 출력의 summarize 앞에서부터 최대 {n}건. Easyconomics company_ir_transcript(ticker, event_id — next_offset으로 끝까지)로 읽고 직전 어닝콜과 대조해
   노트 knowledge/models/conferences/notes/<회사 id>/<YYYY-MM-DD>_<주최>.md 를 쓰고, 피드 본문을 outputs/article/earnings/<YYYYMMDD>_<티커>_conf.txt 에 Write → `py radar/ib_conf.py --feed <그 파일>`.
   새 사실이 없으면 노트만 쓰고 피드는 보내지 않는다. 알파 동인이 바뀌면 `py radar/ib_conf.py --alpha <id> "<한 줄>"`. 전 섹터가 알파 대상이다(2026-12-15 마스터 지시) — 섹터를 이유로 "알파 대상 아님"이라 쓰지 말고 현재 알파 점수(knowledge/models/alpha/latest.json)를 적는다. 점수가 없거나 14일보다 오래됐으면 --alpha로 대기열에 넣고 "알파 산정 대기"로 쓴다.
   끝나면 `py radar/ib_conf.py --done <티커> <event_id> <노트 경로>`(피드 안 보냈으면 끝에 --no-feed "<이유>").
규칙: 전사는 라이선스 자료 — 자기 말 요지, 인용 15단어 이하. 매매·비중·금액 지시 금지. 달러는 $25B·$340M. '테제' 대신 '투자 논리'. 견해는 1인칭. 대만·홍콩 회사명은 한국어 표기.
Fiscal.ai가 한도로 막혀 있으면(훅이 거부) a·c는 건너뛰고 b·d만 한다(다음 작업자가 다시 본다).
필드 인텔·Exclusive Source 내용은 넣지 않는다. D:\\local-only는 읽지 않는다. 다른 파일은 고치지 않는다. git 작업 금지. 끝나면 한 일을 한 줄로(일정·확인 n·정리 티커).
"""


def _alive():
    if not LOCK.exists():
        return False
    try:
        at = datetime.fromisoformat(json.loads(LOCK.read_text(encoding="utf-8"))["at"])
        return common.now_kst() - at < timedelta(minutes=LOCK_MIN)
    except (ValueError, KeyError, OSError):
        return False


def _since(key):
    try:
        return common.now_kst() - datetime.fromisoformat(common.load_state(STATE, {})[key])
    except (KeyError, ValueError, TypeError):
        return None


def _down():
    """한도로 막힌 채널(radar/state/channel_down.json — {채널: 해제 시각})"""
    try:
        cd = json.loads((common.ROOT / "radar" / "state" / "channel_down.json").read_text(encoding="utf-8"))
        return {k for k, v in cd.items() if datetime.fromisoformat(v) > common.now_kst()}
    except (OSError, ValueError, TypeError):
        return set()


def needed():
    """할 일이 있고, 그 일을 할 채널이 열려 있을 때만 — Easyconomics(확인·정리)가 막혔으면 Fiscal 일정 갱신만 남을 때만 띄운다
    (2026-12-13 첫 회차: Easyconomics 한도로 정리 0건)"""
    d = ib_conf.due()
    if not d.get("due"):
        return None
    down = _down()
    if "easyconomics" in down and not ((d.get("calendar") or d.get("fiscal_recheck")) and "fiscal" not in down):
        return None
    return d


def worker():
    d = needed()
    if not d or _alive():
        return 0
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(json.dumps({"at": common.iso(common.now_kst())}), encoding="utf-8")
    try:
        import shutil
        import model_budget
        model_budget.guard()
        exe = shutil.which("claude")
        if not exe:
            raise RuntimeError("claude CLI 없음")
        n = (ib_conf.cfg().get("summarize_per_round") or 2) + 1
        prompt = PROMPT.format(status=json.dumps(d, ensure_ascii=False), n=n)
        cmd = [exe, "-p", prompt, "--model", MODEL, "--output-format", "json", "--allowedTools", TOOLS,
               "--permission-mode", "dontAsk", "--permission-prompts", "none"]
        proc = subprocess.run(cmd, cwd=common.ROOT, capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL,
                              timeout=TIMEOUT_S, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0), env=common.claude_env())
        out = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {}
        ok = proc.returncode == 0 and not out.get("is_error")
        if not ok:
            model_budget.check_failure(str(out.get("result", proc.stderr)), SOURCE_ID)
        common.record_health(SOURCE_ID, ok, "" if ok else str(out.get("result", proc.stderr))[:200])
        st = common.load_state(STATE, {})
        st.update(last_done=common.iso(common.now_kst()), last_result=str(out.get("result") or proc.stderr or proc.stdout)[-600:], last_turns=out.get("num_turns"))
        common.save_state(STATE, st)
    finally:
        try:
            LOCK.write_text(json.dumps({"at": "2000-01-01T00:00:00+09:00"}), encoding="utf-8")
        except OSError:
            pass
    return 1


def spawn():
    if _alive():
        return False
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--worker"], cwd=common.ROOT, stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0))
    st = common.load_state(STATE, {})
    st["last_spawn"] = common.iso(common.now_kst())
    common.save_state(STATE, st)
    return True


def recent(minutes=WORKER_STALE_MIN):
    if _alive():
        return True
    return any((s := _since(k)) is not None and s < timedelta(minutes=minutes) for k in ("last_spawn", "last_done"))


def run():
    """run_hourly용 관문 — 모델 없음. 할 일이 있고, 도는 작업자가 없고, 마지막으로 띄운 지 GAP_MIN분이 지났으면 띄운다"""
    if needed() and not _alive() and not recent(GAP_MIN):
        spawn()
    try:   # 정리 대기가 하루 넘게 쌓이면 경고(Proviser가 본다)
        st = ib_conf.common.load_state(ib_conf.STATE, {})
        old = [r for r in st.get("events", {}).values() if r.get("status") == "found" and r.get("found_at")
               and datetime.fromisoformat(r["found_at"]) < datetime.now(ib_conf.UTC) - timedelta(days=1)]
        common.record_health("ib-conf-sla", not old, f"전사 정리 대기 하루 넘김 {len(old)}건" if old else None)
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--worker" in sys.argv:
        worker()
    elif "--dry" in sys.argv:
        print(f"작업자 {'도는 중' if _alive() else '없음'} · 최근 {recent(GAP_MIN)} · 할 일 {json.dumps(needed(), ensure_ascii=False)}")
    else:
        print("작업자 띄움" if needed() and not recent(GAP_MIN) and spawn() else "띄울 것 없음/도는 중")
