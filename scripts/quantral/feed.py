"""Chiip Quantral 텔레그램 피드 (마스터 지시 2026-12-12 — 주간 리포트 피드를 '관심 종목 10 + 내러티브' 양식으로)

양식:
  미국 개인투자자 관심 종목 & 내러티브
  Sourced by Quantral (https://app.quantral.com/)
  ① 한글명 $TICKER … ⑩
  ➡️내러티브
  <짧은 제목>
  <한 문단 — 무슨 일이 있었고, 강세 쪽에서는 "…", 약세 쪽에서는 "…">

순위는 <주차>_data.json(결정론 순위) 상위 10. 한글명·내러티브는 모델 몫으로 <주차>_report.json의 "feed" 블록에 쓴다:
  "feed": {"names": {"NVDA": "엔비디아", ...},
           "narratives": [{"title": "조롱거리가 된 엔비디아", "body": "… 강세 쪽에서는 … 약세 쪽에서는 …"}, ...]}
관문: 상위 10 한글명 전부, 내러티브 2~3개, 제목 ≤24자, 본문 ≤230자, 본문마다 '강세'와 '약세', 전체 ≤1,024자(텔레그램 캡션 한도).
2026-12-12 마스터 지시 "HTML 파일과 관심종목 & 내러티브 글을 텔레그램 피드 한 개에 같이 보내라" — 글은 HTML 파일의 캡션.
내러티브는 읽은 글(report.json themes·notes)에 있는 논지만 자기 말로 — 직접 인용·작성자 이름 금지, 수치는 커뮤니티 주장.

사용: py scripts/quantral/feed.py <YYYY-Www>          # 미리보기
      py scripts/quantral/feed.py <YYYY-Www> --send   # HTML 파일 + 이 글을 캡션으로, 마스터 개인 봇 1통
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "outputs" / "quantral"
NUM = "①②③④⑤⑥⑦⑧⑨⑩"
HEAD = "미국 개인투자자 관심 종목 & 내러티브\n\nSourced by Quantral (https://app.quantral.com/)"


def gate(rows, feed):
    errs = []
    names = feed.get("names") or {}
    errs += [f"한글명 없음: {r['ticker']}" for r in rows if not names.get(r["ticker"])]
    nar = feed.get("narratives") or []
    if not 2 <= len(nar) <= 3:
        errs.append(f"내러티브 {len(nar)}개 — 2~3개")
    for i, n in enumerate(nar, 1):
        t, b = n.get("title", ""), n.get("body", "")
        if not t or len(t) > 24:
            errs.append(f"내러티브 {i} 제목 {len(t)}자 — 1~24자")
        if not b or len(b) > 230:
            errs.append(f"내러티브 {i} 본문 {len(b)}자 — 1~230자")
        if "강세" not in b or "약세" not in b:
            errs.append(f"내러티브 {i} 본문에 강세·약세 양쪽이 없다")
    return errs


def build(week):
    d = json.loads((OUT / f"{week}_data.json").read_text(encoding="utf-8"))
    r = json.loads((OUT / f"{week}_report.json").read_text(encoding="utf-8"))
    rows = d["rows"][:10]
    feed = r.get("feed") or {}
    errs = gate(rows, feed)
    if errs:
        raise SystemExit("[Quantral 피드 관문] " + " / ".join(errs))
    lines = [HEAD, ""]
    lines += [f"{NUM[i]} {feed['names'][x['ticker']]} ${x['ticker']}" for i, x in enumerate(rows)]
    lines += ["", "➡️내러티브"]
    for n in feed["narratives"]:
        lines += ["", n["title"], n["body"]]
    text = "\n".join(lines)
    if len(text) > 1024:
        raise SystemExit(f"[Quantral 피드 관문] 전체 {len(text)}자 — 캡션 한도 1,024자")
    return text


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if not argv:
        print(__doc__)
        return 0
    text = build(argv[0])
    print(text)
    if "--send" in argv:
        sys.path.insert(0, str(ROOT / "radar"))
        import notify
        print("발송:", notify.send_document(str(OUT / f"{argv[0]}.html"), caption=text, level="REPORT"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
