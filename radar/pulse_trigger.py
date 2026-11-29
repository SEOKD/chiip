"""펄스 결정론 문턱 (ADR-013 H2, 마스터 승인 2026-10-31) — 새 자료가 있을 때만 모델을 띄운다

Windows 작업 chiip-pulse-trigger가 5분마다 부른다. 관문은 상태를 바꾸지 않고 들여다보기만 하고(peek),
실제 소비는 모델 회차의 0단계 `py radar/pulse.py`가 한다. 그래서 모델이 실패해도 자료를 잃지 않고 다음 회차가 다시 잡는다.
사용: py radar/pulse_trigger.py            # 문턱 1회
      py radar/pulse_trigger.py --peek     # 판정만 출력(모델 안 띄움)
"""
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402
import notify  # noqa: E402
import pulse  # noqa: E402
import model_budget  # noqa: E402
import run_ledger  # noqa: E402

STATE = "pulse_trigger"
CFG = common.ROOT / "config" / "harness.yaml"
HEADLESS = ("[헤드리스 회차] 환경은 이미 잡혀 있다. 아래 지시의 $env: 설정을 붙이지 말고, 명령은 `py ...`나 `python ...` 하나만 단독으로 쓴다"
            "(cd·세미콜론·파이프·리디렉션으로 잇지 않는다). 복합 명령은 권한에서 거부된다.\n\n")


def cfg():
    return yaml.safe_load(CFG.read_text(encoding="utf-8"))["pulse_trigger"]


def prompt(c):
    """예약 작업 지시문을 그대로 쓴다 — 없으면 저장소 지시서로"""
    p = Path.home() / ".claude" / "scheduled-tasks" / c["skill"] / "SKILL.md"
    if p.exists():
        text = p.read_text(encoding="utf-8")
        return HEADLESS + (text.split("---", 2)[2].strip() if text.startswith("---") else text)
    return HEADLESS + f"docs/tasks/{c['skill']}.md의 '## 지시문' 절을 읽고 그대로 수행한다."


def command(c, exe, text):
    cmd = [exe, "-p", text, "--output-format", "json", "--permission-mode", "dontAsk", "--permission-prompts", "none",
           "--max-budget-usd", str(c["max_budget_usd"]), "--allowedTools", ",".join(c["allowed_tools"])]
    if c.get("disallowed_tools"):
        cmd += ["--disallowedTools", ",".join(c["disallowed_tools"])]
    if c.get("model"):
        cmd += ["--model", c["model"]]
    return cmd


def gate_mark():
    """모델이 0단계 관문을 실제로 돌리면 바뀌는 값"""
    return common.load_state(pulse.STATE, {}).get("watermark")


def busy(now=None):
    """다른 펄스 회차(앱 예약 chiip-pulse)가 잠금을 쥐고 있나 — 그 회차가 자료를 소비하므로 이쪽은 양보한다"""
    lock = common.load_state(pulse.STATE, {}).get("lock")
    now = now or common.now_kst()
    return bool(lock) and datetime.fromisoformat(lock) > now - timedelta(minutes=pulse.LOCK_MIN)


def denial(d):
    """거부된 호출 — 도구와 명령 앞부분. 허용 목록을 고칠 근거다"""
    return f"{d.get('tool_name', '?')}: {str((d.get('tool_input') or {}).get('command', ''))[:80]}"


def launch(c):
    """모델 회차 1회. (성공 여부, 장부 필드)"""
    exe = shutil.which("claude")
    if not exe:
        return False, {"error": "claude CLI 없음"}
    start = time.time()
    before = gate_mark()
    try:
        proc = subprocess.run(command(c, exe, prompt(c)), cwd=common.ROOT, capture_output=True, text=True, encoding="utf-8", stdin=subprocess.DEVNULL,
                              env=common.claude_env({"PYTHONIOENCODING": "utf-8", "CHIIP_PULSE_VIA": "trigger-model"}), timeout=c["timeout_min"] * 60, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return False, {"error": "시간 초과", "seconds": round(time.time() - start)}
    out = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {}
    ran = gate_mark() != before   # 종료 코드만으로는 모른다 — 권한 거부로 아무 일도 안 하고 정상 종료한 회차가 있었다
    yielded = not ran and busy()  # 앱 예약 회차가 먼저 잠금을 잡아 관문이 '진행 중 → 종료'로 비켜선 경우 — 실패가 아니다(2026-11-05 06:52·07:26 오경보)
    ok = proc.returncode == 0 and not out.get("is_error") and (ran or yielded)
    usage = out.get("usage") or {}
    denied = [denial(d) for d in out.get("permission_denials") or []]
    error, hold = None, None
    if not ok:   # 실패 문구를 남긴다 — 사용 한도면 재개 시각까지 다시 띄우지 않는다(2026-11-24 점검 D1, radar/model_budget.py)
        detail = str(out.get("result") or proc.stderr or proc.stdout or "")[:300]
        hold = model_budget.note(detail, "pulse_trigger")
        error = (f"사용 한도({hold.get('kind')}) · {model_budget.when(hold)} 재개" if hold
                 else f"종료 코드 {proc.returncode}" + ("" if ran else " · 관문 미실행") + (f" · {detail[:120]}" if detail.strip() else ""))
    return ok, {"seconds": round(time.time() - start), "cost_usd": out.get("total_cost_usd"), "turns": out.get("num_turns"), "ran": ran, "yielded": yielded, "denied": denied[:8],
                "models": sorted(out.get("modelUsage") or {}),
                "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
                "error": error, "budget_hold": bool(hold)}


def urgent(c, now=None):
    """긴급 문턱(마스터 지시 2026-11-04 "실시간급 속도") — 앱 예약(10분)을 기다리지 않고 바로 띄울 만한 1차 원본이 있나.
    유형·점수·게재 후 경과가 config/harness.yaml pulse_trigger.urgent를 모두 넘을 때만. 없으면 앱 예약 회차가 평소대로 잡는다"""
    u = c.get("urgent") or {}
    if not u.get("enabled"):
        return True   # 긴급 모드가 아니면 예전처럼 새 자료면 띄운다
    now = now or common.now_kst()
    for s in pulse.LAST_PEEK:
        try:
            age = (now - datetime.fromisoformat(s.get("published_at") or s.get("detected_at"))).total_seconds() / 60
        except (TypeError, ValueError):
            continue
        if s.get("source_class") in u["classes"] and s.get("score", 0) >= u["min_score"] and age <= u["max_age_min"]:
            return True
    return False


def app_stalled(c, now=None):
    """앱 예약(chiip-pulse·chiip-pulse-weekend)이 멈췄나 — 마지막 실제 관문 시각(watermark)이 주중 stall_min.weekday·주말 weekend분보다 오래면
    그 시각 문자열, 아니면 None. 2026-11-10(월) 07:30~13:33·14:29~20:56 앱 예약이 돌지 않았는데, 문턱은 '급한 자료'만 띄워 12시간 넘게 회차가 없었다"""
    s = c.get("stall_min") or {}
    if not s:
        return None
    now = now or common.now_kst()
    app = [r["ts"] for r in run_ledger.rows(2) if r.get("kind") == "gate" and r.get("task") == "chiip-pulse" and not r.get("via")]
    if not app:
        return None
    mark = max(app)   # 앱 예약 회차의 마지막 관문(새 자료가 없어 '종료'한 회차도 센다)
    # 한도는 마지막 회차가 속한 예약의 주기로 — 일요일 23시대(주말 1시간 주기) 회차 뒤 월요일 0시에 주중 20분을 대면 오경보(2026-11-30)
    lim = s.get("weekend" if datetime.fromisoformat(mark).weekday() >= 5 else "weekday", 30)
    return mark if datetime.fromisoformat(mark) < now - timedelta(minutes=lim) else None


def alert(text):
    notify.send(f"[Chiip Pulse 문턱] {text}", "SYSTEM")


def main(argv):
    common.stay_awake()
    if sys.stdout:   # 작업 스케줄러의 pyw에는 표준 출력이 없다
        sys.stdout.reconfigure(encoding="utf-8")
    c, st = cfg(), common.load_state(STATE, {})
    if not c.get("enabled"):
        return 0
    now = common.now_kst()
    st["heartbeat"] = common.iso(now)
    material, msg = pulse.run(peek=True)
    print(msg)
    if "--peek" in argv:
        return 0
    if not material:
        run_ledger.record("gate", "chiip-pulse", outcome="종료", via="trigger")
        common.save_state(STATE, st)
        return 0
    if model_budget.blocked(now):   # 사용 한도 — 재개 전에는 띄워도 4초 만에 실패한다(2026-11-24 점검 D1). 상한을 세지 않고 정지 알림 대신 한도 알림 한 번
        model_budget.alert_once(now)
        common.save_state(STATE, st)
        return 0
    stalled = app_stalled(c, now)
    if stalled and st.get("stall_alert") != stalled:   # 정지 구간마다 한 번만
        st["stall_alert"] = stalled
        alert(f"앱 예약 Pulse가 {stalled[11:16]} 이후 돌지 않아 문턱이 대신 회차를 띄웁니다. Claude 앱이 켜져 있는지 확인이 필요합니다.")
    if not stalled and not urgent(c, now):   # 급하지 않은 자료는 앱 예약 회차 몫 — 장부도 남기지 않는다(빈 회차 비용 0)
        common.save_state(STATE, st)
        return 0
    if busy(now):   # 앱 예약 회차가 지금 돌고 있다 — 같은 자료를 두 번 띄우지 않는다
        common.save_state(STATE, st)
        return 0
    day = now.strftime("%Y%m%d")
    count = st.get("count", {}).get(day, 0)
    if count >= c["daily_model_cap"]:
        if st.get("cap_alert") != day:
            st["cap_alert"] = day
            alert(f"오늘 문턱의 비상 모델 회차 상한 {c['daily_model_cap']}회에 닿아 비상 경로만 멈췄습니다. 수집과 앱 예약 Pulse는 계속되고, "
                  "남은 자료는 앱 예약 회차(없으면 다음 날 비상 회차)가 잡습니다.")
        common.save_state(STATE, st)
        return 0
    st["count"] = {day: count + 1}
    common.save_state(STATE, st)   # 모델이 도는 동안에도 맥박이 남게 먼저 저장한다
    ok, fields = launch(c)
    run_ledger.record("model", "chiip-pulse", ok=ok, **fields)
    st = common.load_state(STATE, {})
    st["heartbeat"] = common.iso(common.now_kst())
    if fields.get("budget_hold"):   # 한도 실패는 상한에서 돌려주고 연속 실패로 세지 않는다 — 한도 알림 한 번으로 갈음
        st["count"] = {day: max(0, (st.get("count") or {}).get(day, 1) - 1)}
        model_budget.alert_once()
        common.save_state(STATE, st)
        return 1
    st["fails"] = 0 if ok else st.get("fails", 0) + 1
    if st["fails"] == c["fail_alert_after"]:
        alert(f"모델 회차가 {st['fails']}번 연속 실패했습니다({fields.get('error')}). 자료는 남아 있어 다음 회차가 다시 시도합니다.")
    common.save_state(STATE, st)
    return 0 if ok else 1


def run():
    """run_hourly용 — 문턱이 멈췄으면 모델 없이 알린다"""
    c, st = cfg(), common.load_state(STATE, {})
    if not c.get("enabled"):
        return 0, []
    last = st.get("heartbeat") or ""
    now = common.now_kst()
    stale = not last or datetime.fromisoformat(last) < now - timedelta(minutes=c["heartbeat_stale_min"])
    if stale and st.get("stale_alert", "-") != last:
        st["stale_alert"] = last
        common.save_state(STATE, st)
        alert(f"문턱이 {last[11:16] + ' 이후' if last else '한 번도'} 돌지 않았습니다. Windows 작업 chiip-pulse-trigger를 확인해야 합니다.")
    return 0, []


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
