"""IB Digest 전용 작업자 (2026-12-12 마스터 지시 "Notion IB Report에 올리는 pdf를 너무 늦게 읽고 기업·산업 자료를 모두 읽지 않는다")

전에는 Pulse 회차 안(주중 10분·주말 1시간, 회차당 15통)에서만 해설해서, 한꺼번에 올린 수백 건과 주말에 밀렸다.
이제 run_hourly가 10분마다 이 관문을 돌린다 — 읽을 산업·기업 PDF가 있고 작업자가 안 돌고 있으면 헤드리스 Claude를 하나 띄워
새로 올린 것부터 BATCH건을 한 건씩(읽기 → 문안 → --check → --send) 처리한다. 모델 없는 관문은 결정론이고, 판단만 모델(CLAUDE.md).
Pulse의 2-6 단계는 작업자가 최근 WORKER_STALE_MIN분 안에 돌았으면 건너뛴다(status()['worker_ok']).
사용: py radar/ib_digest_worker.py            # 관문(필요하면 작업자를 띄움)
      py radar/ib_digest_worker.py --worker   # 작업자 본체(관문이 띄운다)
      py radar/ib_digest_worker.py --dry      # 띄울지·무엇을 줄지만 출력
      py radar/ib_digest_worker.py --fast     # IB Report만 바로 색인·내려받고 작업자로 이어 간다(빠른 길이 띄운다)
+ 2026-12-15 마스터 지시 "IB Report 서브페이지에 pdf 파일이 올라오면 왜 해설하는 데 하루가 넘겨지니? 실시간으로 해설해 올리도록 하라.
  과거에 밀린 리포트 올리는 건 그만둬라": ① 오늘·어제 올린 PDF만(ib_digest_feed.FRESH_DAYS) ② 빠른 길 — run_poll(2분)이 IB Report 페이지
  수정 시각만 보고(API 1회), 바뀌면 이 파일 --fast를 띄워 IB Report만 곧바로 내려받는다(전: run_hourly 30분 색인, 회차당 40건·6분)
  ③ 작업자는 한 묶음 뒤 다시 내려받아 새 PDF가 없을 때까지 이어서 돈다(전: 한 묶음 끝나야 다음 PDF — 밀린 묶음이 새 PDF를 막았다)
  ④ 내려받은 지 60분이 지나도 안 나간 새 PDF가 있으면 health 'ib-digest-sla' 경고
"""
import json
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parent)]
from pollers import common  # noqa: E402
import ib_digest_feed as F  # noqa: E402

SOURCE_ID = "ib-digest-worker"
LOCK = common.ROOT / "radar" / "state" / "ib_digest_worker.lock"
PICKS = common.ROOT / "radar" / "inbox" / "ib_picks"
BATCH = 8               # 작업자 한 번에 처리할 PDF 수(한 건씩 끝까지 — 12-08 규칙)
LOCK_MIN = 75           # 작업자 최대 수명(분) — 이보다 오래된 잠금은 죽은 것으로 본다
TIMEOUT_S = 70 * 60
MODEL = "sonnet"

PROMPT = """Chiip IB Digest 작업자다. 노션 IB Report에 마스터가 올린 산업·기업 PDF를 아래 순서대로 한 건씩 끝까지 처리해 개인 텔레그램 피드로 보낸다.
명령은 Bash 도구로 `py radar/ib_digest_feed.py ...` 형태 그대로 실행한다(cd·파이프·리다이렉트 없이). 절차·양식은 docs/tasks/chiip-pulse.md 2-6(12-05·12-08·12-11 개정)과 같다. 한 건마다:
1) `py radar/ib_digest_feed.py --read <id>` 출력 전체를 읽는다(출력이 PNG 경로 목록이면 이미지 PDF — Read로 페이지 그림을 결론·요약·핵심 표가 있는 쪽까지 모두 본다).
2) 해석본 JSON을 radar/inbox/ib_picks/<id>.json 에 쓴다 — 원소 1개 배열 [{{id,title,date,why,conclusion,claims(3~6),numbers(2~6),logic,gap,weak,next}}].
   title='증권사 - 회사/업종(티커) - 리포트 제목(한국어)', date=PDF 본문에 적힌 발행일 YYYY-MM-DD. 전부 자기 말(한국어)로 — 원문 문장 복제 금지(라이선스).
   항목 260자 안, 전체 3,800자 안. 매매 지시 표현 금지(등급은 '증권사 등급: 매수(Buy)'처럼 전달만). 달러는 $25B·$340M. '테제' 대신 '투자 논리'. 견해는 1인칭.
   대만·홍콩 회사명은 한국어 표기. 필드 인텔·채널체크·Exclusive Source 내용은 넣지 않는다.
   **단일 기업 커버리지면 company 칸을 더한다**(2026-12-13 마스터 지시 — Analysis 후보): 한 회사를 주로 다루는 리포트(개시·등급/목표가 변경·실적 리뷰·기업 심층)면
   "company": {{"name": "회사 공식명", "ticker": "상장 티커(ADR이 있으면 미국 ADR 티커)", "market": "us|jp|kr|tw|hk|eu|uk|cn|기타", "kind": "개시|등급·목표가|실적 리뷰|심층", "rating": "증권사 등급 원문 영어(예: Overweight) 또는 미확인", "target": "목표가(통화 포함) 또는 미확인"}}.
   업종·여러 회사 비교·매크로 리포트면 넣지 않는다. 티커를 PDF에서 확인 못 하면 "ticker": "미확인".
3) `py radar/ib_digest_feed.py --check radar/inbox/ib_picks/<id>.json` → '통과'가 나올 때까지 고친다.
4) `py radar/ib_digest_feed.py --send radar/inbox/ib_picks/<id>.json`
매크로(금리·환율·경제·자산배분·원자재 시황 일일)라 해석할 가치가 없으면 `py radar/ib_digest_feed.py --done <id>`만.
다른 파일은 고치지 않는다. git 작업 금지. 끝나면 보낸 id만 한 줄로.

처리할 PDF(새로 올린 것부터):
{items}
"""


def _alive():
    if not LOCK.exists():
        return False
    try:
        at = datetime.fromisoformat(json.loads(LOCK.read_text(encoding="utf-8"))["at"])
        return common.now_kst() - at < timedelta(minutes=LOCK_MIN)
    except (ValueError, KeyError, OSError):
        return False


BATCH_MAX = 20          # 새로 올린 PDF가 많을 때 한 번에 늘리는 상한
MAX_TRIES = 2           # 같은 PDF를 작업자에 맡기는 최대 횟수(2026-12-15)
FRESH_DAYS = 1          # '새 PDF' = 오늘·어제 올린 것(색인 날짜 기준) — 2026-12-13 마스터 지시 "올라온 지 하루 안에 모두 해설"


def fresh(rows, today=None):
    from datetime import date
    t = today or common.now_kst().date()
    cut = (t - timedelta(days=FRESH_DAYS)).isoformat()
    return [r for r in rows if (r.get("added") or "")[:10] >= cut]


def todo(n=None):
    """새로 올린 것부터(F.candidates가 올린 날짜 최신순). 오늘·어제 올린 PDF가 BATCH보다 많으면 묶음을 BATCH_MAX까지 늘린다 —
    하루 상한(DAILY_MAX)·Pulse 회차 상한(MAX_SEND 15)과 무관하게 새 PDF가 다음 날로 밀리지 않게(2026-12-13 마스터 지시)"""
    st = F.status()
    if not st.get("due"):
        return []
    c, _ = F.candidates()
    tries = common.load_state("ib_digest_worker", {}).get("tries") or {}
    c = [x for x in c if not x["macro"] and int(tries.get(x["id"], 0)) < MAX_TRIES]   # 두 번 맡겨도 안 나간 PDF는 다시 띄우지 않는다(빠른 길이 2분마다 헛돌지 않게)
    if n is None:
        n = min(BATCH_MAX, max(BATCH, len(fresh(c))))
    return c[:n]


def overdue(today=None):
    """어제 올렸는데 아직 안 보낸 PDF 수 — 0이 아니면 health 경고(Proviser가 본다)"""
    t = today or common.now_kst().date()
    y = (t - timedelta(days=1)).isoformat()
    c, _ = F.candidates()
    return sum(1 for x in c if not x["macro"] and (x.get("added") or "")[:10] == y)


def _items(rows):
    return "\n".join(f"- {r['id']} | {r['name']} | 본문 {'이미지 PDF' if r.get('scanned') else '텍스트'}" for r in rows)


LOOP_MIN = 240          # 작업자 한 번의 최대 수명(분) — 묶음을 이어 돌 때(2026-12-15)


def _pull():
    """IB Report만 곧바로 색인·내려받기 — 실패해도 작업자는 이미 받은 PDF로 계속한다"""
    try:
        import notion_library as NL
        return NL.pull_ib()
    except Exception as exc:
        common.record_health("ib-digest-fast", False, f"내려받기 {type(exc).__name__}: {exc}"[:200])
        return None


def worker():
    """묶음(BATCH~BATCH_MAX건)을 한 번 돌고, IB Report를 다시 내려받아 새 PDF가 남아 있으면 이어서 돈다(2026-12-15 — 실시간)"""
    if _alive():
        return 0
    t0, total, tried = common.now_kst(), 0, set()
    while True:
        rows = todo()
        rows = [r for r in rows if r["id"] not in tried]   # 한 번 맡겼는데 남은 것(관문 실패 등)은 이번 작업자에서 다시 잡지 않는다
        if not rows or common.now_kst() - t0 > timedelta(minutes=LOOP_MIN):
            return total
        tried |= {r["id"] for r in rows}
        ok = _batch(rows)
        total += len(rows)
        if not ok:   # 실패(사용 한도 등) — 같은 회차에서 다시 띄우지 않는다
            return total
        _pull()      # 묶음 도는 동안 새로 올린 PDF


def _batch(rows):
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    LOCK.write_text(json.dumps({"at": common.iso(common.now_kst()), "ids": [r["id"] for r in rows]}), encoding="utf-8")
    PICKS.mkdir(parents=True, exist_ok=True)
    ok = False
    try:
        import shutil
        import model_budget
        model_budget.guard()   # 사용 한도 대기 중이면 띄우지 않는다
        exe = shutil.which("claude")
        if not exe:
            raise RuntimeError("claude CLI 없음")
        cmd = [exe, "-p", PROMPT.format(items=_items(rows)), "--model", MODEL, "--output-format", "json",
               "--allowedTools", "Read,Glob,Grep,Write,Edit,Bash(py radar/ib_digest_feed.py:*),Bash(py radar/*),PowerShell(py radar/ib_digest_feed.py:*),PowerShell(py radar/*)",
               "--permission-mode", "dontAsk", "--permission-prompts", "none"]
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        proc = subprocess.run(cmd, cwd=common.ROOT, capture_output=True, text=True, encoding="utf-8",
                              stdin=subprocess.DEVNULL, timeout=TIMEOUT_S, creationflags=flags, env=common.claude_env())
        out = json.loads(proc.stdout) if proc.stdout.strip().startswith("{") else {}
        ok = proc.returncode == 0 and not out.get("is_error")
        if not ok:
            model_budget.check_failure(str(out.get("result", proc.stderr)), SOURCE_ID)
        common.record_health(SOURCE_ID, ok, "" if ok else str(out.get("result", proc.stderr))[:200])
        st = common.load_state("ib_digest_worker", {})
        st["last_done"] = common.iso(common.now_kst())
        st["last_result"] = str(out.get("result") or proc.stderr or proc.stdout)[-600:]
        st["last_turns"] = out.get("num_turns")
        tries = st.get("tries") or {}
        for r in rows:
            tries[r["id"]] = int(tries.get(r["id"], 0)) + 1
        st["tries"] = dict(list(tries.items())[-400:])
        common.save_state("ib_digest_worker", st)
    finally:
        try:
            LOCK.write_text(json.dumps({"at": "2000-01-01T00:00:00+09:00"}), encoding="utf-8")   # 잠금 해제(파일 삭제 대신 만료값)
        except OSError:
            pass
    return ok


def spawn():
    if _alive():
        return False
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--worker"], cwd=common.ROOT,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    st = common.load_state("ib_digest_worker", {})
    st["last_spawn"] = common.iso(common.now_kst())
    common.save_state("ib_digest_worker", st)
    return True


def recent(minutes):
    """Pulse 2-6이 건너뛰어도 되나 — 작업자가 최근 minutes분 안에 떴거나 돌고 있다"""
    if _alive():
        return True
    st = common.load_state("ib_digest_worker", {})
    for k in ("last_spawn", "last_done"):
        try:
            if common.now_kst() - datetime.fromisoformat(st[k]) < timedelta(minutes=minutes):
                return True
        except (KeyError, ValueError):
            pass
    return False


SLA_MIN = 60            # 내려받은 뒤 이 시간 안에 나가야 한다(2026-12-15 "실시간")


def late(minutes=SLA_MIN):
    """내려받은 지 minutes분이 지났는데 아직 안 나간 새 PDF 수(본문 파일 시각 = 내려받은 시각)"""
    c, _ = F.candidates()
    now = datetime.now().timestamp()
    n = 0
    for x in c:
        if x["macro"]:
            continue
        f = common.ROOT / x["text"]
        if f.exists() and now - f.stat().st_mtime > minutes * 60:
            n += 1
    return n


def run():
    """run_hourly용 관문 — 모델 없음"""
    if todo(1):
        spawn()
    try:   # 실시간 발송 점검(2026-12-15) — 내려받은 지 60분 넘은 새 PDF가 남아 있으면 경고(전: 18시 뒤 어제분)
        n = late()
        common.record_health("ib-digest-sla", n == 0, f"내려받은 지 {SLA_MIN}분 넘은 IB PDF {n}건 미발송" if n else None)
    except Exception:
        pass
    return 0


# ---------- 빠른 길(2026-12-15 마스터 지시 "실시간으로 해설해 올리도록 하라") ----------
IB_ROOT = "40bb5d1e-0998-8064-ba1e-fd1d57bb67e3"   # config/notion_library.yaml roots 'IB Report'
FAST_LOCK = common.ROOT / "radar" / "state" / "ib_digest_fast.lock"
FAST_EVERY_MIN = 2


def _edited(token):
    """IB Report 페이지 마지막 수정 시각 — PDF를 올리면 바뀐다(API 1회, 10초 제한)"""
    import urllib.request
    req = urllib.request.Request(f"https://api.notion.com/v1/pages/{IB_ROOT}",
                                 headers={"Authorization": f"Bearer {token}", "Notion-Version": "2022-06-28"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode("utf-8")).get("last_edited_time")


def _fast_alive():
    try:
        at = datetime.fromisoformat(json.loads(FAST_LOCK.read_text(encoding="utf-8"))["at"])
        return common.now_kst() - at < timedelta(minutes=30)
    except (OSError, ValueError, KeyError):
        return False


def _pending():
    """색인만 되고 아직 못 내려받은 오늘·어제 IB PDF가 있나(한 번에 다 못 받았을 때)"""
    import notion_library as NL
    cut = F.fresh_cut()
    return any(r["cls"] == "IB 리포트" and r["status"] in ("new", "failed") and (r.get("added") or "") >= cut for r in NL.read())


def fast():
    """run_poll(2분)용 — 모델 없음. IB Report 페이지가 바뀌었거나 덜 받은 PDF가 있으면 --fast를 띄우고,
    새 PDF가 있는데 작업자가 없으면 작업자를 띄운다"""
    if not common.is_due("ib-digest-fast", FAST_EVERY_MIN):
        return 0
    common.mark_run("ib-digest-fast")
    token = common.load_env().get("NOTION_TOKEN")
    if not token:
        return 0
    try:
        edited = _edited(token)
    except Exception as exc:
        common.record_health("ib-digest-fast", False, f"{type(exc).__name__}: {exc}"[:200])
        return 0
    st = common.load_state("ib_digest_worker", {})
    if (edited and edited != st.get("ib_root_edited")) or _pending():
        if not _fast_alive():
            flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--fast", edited or ""], cwd=common.ROOT,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
            return 1
    elif todo(1) and not _alive():
        spawn()
    common.record_health("ib-digest-fast", True)
    return 0


def fast_run(edited=""):
    """--fast 본체: IB Report만 곧바로 색인·내려받기 → 새 PDF가 있으면 같은 프로세스에서 작업자로 이어 간다"""
    if _fast_alive():
        return 0
    FAST_LOCK.parent.mkdir(parents=True, exist_ok=True)
    FAST_LOCK.write_text(json.dumps({"at": common.iso(common.now_kst())}), encoding="utf-8")
    try:
        r = _pull()
        if r is not None and edited:   # 받았으면 이 수정 시각은 처리한 것으로(다른 색인이 돌아 건너뛰었으면 다음 2분에 다시)
            st = common.load_state("ib_digest_worker", {})
            st["ib_root_edited"] = edited
            st["last_fast"] = common.iso(common.now_kst())
            st["last_fast_result"] = f"새 첨부 {r[0]}건, 텍스트 {r[1]}건, 실패 {len(r[2])}건"
            common.save_state("ib_digest_worker", st)
            common.record_health("ib-digest-fast", True)
    finally:
        try:
            FAST_LOCK.write_text(json.dumps({"at": "2000-01-01T00:00:00+09:00"}), encoding="utf-8")
        except OSError:
            pass
    if todo(1) and not _alive():
        st = common.load_state("ib_digest_worker", {})
        st["last_spawn"] = common.iso(common.now_kst())
        common.save_state("ib_digest_worker", st)
        worker()
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--worker" in sys.argv:
        worker()
    elif "--fast" in sys.argv:
        i = sys.argv.index("--fast")
        fast_run(sys.argv[i + 1] if len(sys.argv) > i + 1 else "")
    elif "--dry" in sys.argv:
        r = todo()
        print(f"작업자 {'도는 중' if _alive() else '없음'} · 다음 묶음 {len(r)}건")
        print(_items(r))
    else:
        print("작업자 띄움" if todo(1) and spawn() else "띄울 것 없음/도는 중")
