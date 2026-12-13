"""Consumer Trends 주간 게시 — 노션 기록 + 텔레그램 링크 피드 (마스터 지시 2026-12-07
"Consumer Trends는 왜 노션에도 기록이 안 돼 있고, html 링크를 텔레그램 피드로 안 보내 주는가?")

예약 작업 chiip-consumer-board(일 09:00)가 대시보드를 갱신한 뒤 부른다. 노션 쓰기는 모델이 노션 커넥터로 한다(스크립트는 본문을 준비하고 결과를 기록).
  1) py scripts/consumer/publish_trends.py --prep [YYYY-MM-DD]      → {title, body(노션 본문 md 경로), parent(Weekly 페이지), existing_page}
  2) 모델: 노션 커넥터로 Weekly 페이지 아래 하위 페이지를 만들거나(existing_page가 있으면 갱신) 본문을 넣는다
  3) py scripts/consumer/publish_trends.py --notion <페이지 URL> [날짜]   (실패면 --notion-fail "<이유>")
  4) py scripts/consumer/publish_trends.py --send [날짜]             → 개인 봇 한 통: 문턱 업종 요약 + 대시보드 링크 + 노션 링크
같은 날짜 판은 한 번만 보낸다(radar/state/consumer_publish.json).
"""
import json
import re
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "radar"))
from pollers import common  # noqa: E402

DASH = "https://claude.ai/artifact/N2m2yXnCF1Us7owpj6Qcpk"   # 소비 트렌드 보드(비공개, docs/tasks/chiip-consumer-board.md)
OUT = ROOT / "outputs" / "consumer"
STATE = "consumer_publish"
DISCLAIMER = "공개 자료 기반 분석이며 투자 권유가 아님"


def latest_day(d=None):
    if d:
        return d
    fs = sorted(f for f in OUT.glob("trends_*.md") if re.fullmatch(r"trends_\d{4}-\d{2}-\d{2}", f.stem))
    if not fs:
        raise SystemExit("outputs/consumer/trends_*.md 없음 — trends_board.py 먼저")
    return fs[-1].stem.split("_", 1)[1]


def md(day):
    return (OUT / f"trends_{day}.md").read_text(encoding="utf-8")


def section_rows(text, key):
    """보드 md에서 제목에 key가 든 절의 표 행 → [(업종, 3개월 YoY, 가속, 모자란 조건 또는 '')]"""
    parts = text.split("\n## ")
    sec = next((p for p in parts if p.startswith("■") and key in p.splitlines()[0]), "")
    out = []
    for line in sec.splitlines()[1:]:
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 5 and cells[0] not in ("업종", "") and not set(cells[0]) <= set("-: "):
            out.append((cells[0], cells[2], cells[3], cells[5] if len(cells) >= 7 else ""))
    return out


def threshold_rows(text):
    """두 조건을 다 넘은 업종(▲ 먼저, ▼ 뒤) — 옛 보드('■ 문턱을 넘은 업종')도 읽는다"""
    rows = section_rows(text, "상승 가속") + section_rows(text, "하락 가속")
    return rows or section_rows(text, "문턱을 넘은")


def title(day):
    t = md(day)
    up, nr = section_rows(t, "상승 가속"), section_rows(t, "상승 근접")
    head = ", ".join(r[0].lstrip("▲▼ ") for r in (up or nr)[:3]) or "상승 업종 없음"
    return f"Consumer Trends {day} — {'▲ ' if up else '근접 '}{head}"


def prep(day):
    text = md(day)
    body = "\n".join(text.splitlines()[1:]).strip()
    p = OUT / f"trends_{day}_notion.md"
    p.write_text(f"[대시보드 보기]({DASH})\n\n{body}\n\n{DISCLAIMER}\n", encoding="utf-8")
    pages = (common.load_yaml("config/notion.yaml") or {}).get("pages") or {}
    st = common.load_state(STATE, {})
    return {"title": title(day), "body": p.relative_to(ROOT).as_posix(), "parent": (pages.get("weekly") or {}).get("id"),
            "existing_page": (st.get(day) or {}).get("notion"), "dashboard": DASH}


def record_notion(day, page=None, fail=None):
    st = common.load_state(STATE, {})
    e = st.setdefault(day, {})
    if page:
        e["notion"] = page
        e.pop("notion_fail", None)
    else:
        e["notion_fail"] = (fail or "")[:200]
    common.save_state(STATE, st)
    return e


def message(day):
    """상승 먼저(2026-12-13 마스터 지시): ▲ 상승 가속(관심 후보) → ▲ 상승 근접 → ▼ 하락 가속(위험 점검)"""
    st = (common.load_state(STATE, {}).get(day) or {})
    t = md(day)
    up, nr, dn = section_rows(t, "상승 가속"), section_rows(t, "상승 근접"), section_rows(t, "하락 가속")
    if not (up or nr or dn):   # 옛 보드
        rows = section_rows(t, "문턱을 넘은")
        up, dn = [r for r in rows if r[0].startswith("▲")], [r for r in rows if r[0].startswith("▼")]
    L = [f"[Chiip Consumer Trends] {day}", ""]
    L.append(f"▲ 상승 가속(관심 후보) {len(up)}곳" if up else "▲ 상승 가속: 이번 주 없음")
    L += [f"· {n.lstrip('▲ ')} — 3개월 YoY {y}, 가속 {a}" for n, y, a, _ in up[:5]]
    if nr:
        L += ["", f"▲ 상승 근접(조건 하나만) {len(nr)}곳"]
        L += [f"· {n} — 3개월 YoY {y}, 가속 {a} · 모자람: {lk}" for n, y, a, lk in nr[:4]]
    if dn:
        L += ["", f"▼ 하락 가속(위험 점검) {len(dn)}곳"]
        L += [f"· {n.lstrip('▼ ')} — 3개월 YoY {y}, 가속 {a}" for n, y, a, _ in dn[:4]]
    L += ["", f"[대시보드 보기]({DASH})"]
    L.append(f"[노션]({st['notion']})" if st.get("notion") else "노션 기록 실패 — 다음 회차에 다시 올립니다")
    return "\n".join(L + ["", DISCLAIMER])


def send(day, dry=False):
    st = common.load_state(STATE, {})
    if (st.get(day) or {}).get("sent") and not dry:
        return {"skipped": "이번 판은 이미 보냈다"}
    text = message(day)
    if dry:
        return {"text": text}
    import notify
    ok = bool(notify.send(text, "WEEKLY", md=True))
    if ok:
        st.setdefault(day, {})["sent"] = common.iso(common.now_kst())
        common.save_state(STATE, st)
    return {"sent": ok, "text": text}


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    rest = [a for a in argv if re.fullmatch(r"\d{4}-\d{2}-\d{2}", a)]
    day = latest_day(rest[0] if rest else None)
    if "--prep" in argv:
        print(json.dumps(prep(day), ensure_ascii=False))
    elif "--notion" in argv:
        print(json.dumps(record_notion(day, page=argv[argv.index("--notion") + 1]), ensure_ascii=False))
    elif "--notion-fail" in argv:
        print(json.dumps(record_notion(day, fail=argv[argv.index("--notion-fail") + 1]), ensure_ascii=False))
    elif "--send" in argv:
        print(json.dumps(send(day, dry="--dry" in argv), ensure_ascii=False))
    else:
        print(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
