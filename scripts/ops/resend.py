"""재발송 관문 (마스터 지시 2026-12-06 "앞으로 이런 실수가 반복되지 않아야 하는 게 핵심이다. 시스템에 명시하라")

사고: 미발송 판정을 제목 한 줄로만 해, 이미 다른 통 끝에 붙어 나간 '콜 인사이트' 조각 3통(SNOW·AGX·GCO)을 중복 발송했다.
규칙: 이미 쓴 파일을 텔레그램으로 '다시' 보내는 일은 이 스크립트로만 한다.
  1. 판정  발송 기록(radar/state/sent/*.jsonl, 최근 days일)과 제목 + 본문 줄('·'·'■'·'-' 다음 글 15자 이상)을 대조한다.
           하나라도 겹치면 '이미 발송' — 보내지 않는다.
  2. 기본은 미리보기(--dry가 기본). 실제 발송은 --send와 함께, 마스터가 채팅에서 그 목록을 승인한 뒤에만.
  3. 판정이 불확실(본문 줄이 없어 대조할 게 제목뿐)하면 '불확실'로 두고 보내지 않는다 — 중복은 누락보다 나쁘다.
사용: py scripts/ops/resend.py <파일 …>            # 미리보기: 파일마다 이미 발송/미발송/불확실 + 근거(언제 어떤 글)
      py scripts/ops/resend.py --send <파일 …>     # 미발송 판정만 보낸다(마스터 승인 뒤)
"""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "radar"))
SENT = ROOT / "radar" / "state" / "sent"
KST = timezone(timedelta(hours=9))


def keys(body):
    lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
    head = lines[0][:40] if lines else ""
    if head.startswith(("■", "·", "-")) or len(head) < 12:   # '■ 콜 인사이트' 같은 공통 머리는 다른 글과도 겹친다 — 제목으로 쓰지 않는다
        head = ""
    body_keys = [ln.lstrip("·■- ").strip()[:30] for ln in lines[1:] if ln.startswith(("·", "■", "- "))]
    return head, [k for k in body_keys if len(k) >= 15 and "콜 인사이트" not in k][:5]


def sent_texts(days=10, now=None):
    now = now or datetime.now(KST)
    out = []
    for i in range(days + 1):
        f = SENT / f"{(now - timedelta(days=i)).strftime('%Y%m%d')}.jsonl"
        if f.exists():
            for ln in f.read_text(encoding="utf-8").splitlines():
                try:
                    d = json.loads(ln)
                except ValueError:
                    continue
                out.append((d.get("at"), d.get("text") or ""))
    return out


def judge(path, texts=None):
    """(판정, 근거) — 판정 = 이미 발송 / 미발송 / 불확실"""
    import notify
    body = notify.brand(Path(path).read_text(encoding="utf-8"))
    head, ks = keys(body)
    texts = sent_texts() if texts is None else texts
    for at, t in texts:
        if head and t.lstrip().startswith(head):
            return "이미 발송", f"{at} 같은 제목"
        hit = next((k for k in ks if k in t), None)
        if hit:
            return "이미 발송", f"{at} 본문 줄 '{hit}'"
    if not ks:
        return "불확실", "본문 줄이 없어 제목으로만 대조 — 보내지 않는다"
    return "미발송", f"제목·본문 줄 {len(ks)}개 모두 발송 기록에 없음"


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    send = "--send" in argv
    files = [a for a in argv if not a.startswith("--")]
    texts = sent_texts()
    for f in files:
        verdict, why = judge(f, texts)
        line = f"{verdict:6} {f} — {why}"
        if send and verdict == "미발송":
            import notify
            ok = notify.send(Path(f).read_text(encoding="utf-8"), "PULSE")
            line += f" → 발송 {'성공' if ok else '실패'}"
        print(line)
    if not send:
        print("미리보기다. 마스터 승인 뒤 --send로 미발송 판정만 보낸다.")


if __name__ == "__main__":
    main(sys.argv[1:])
