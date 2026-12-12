"""Chiip Industry Report 렌더 (마스터 지시 2026-11-08) — 블록·그림·용어 풀이·금액 표기는 텐배거 렌더러(report_html)를 그대로 쓴다

순서: 제목 → 산업 판단 등급 → Chiip View → 대시보드 → 한 장 요약 → 한눈에 보기 → 본론(event_frame 여덟 단계) → 출처·면책.
사용: py scripts/industry/industry_html.py <리포트 json>   → 같은 이름 .html과 _artifact.html
"""
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tenbagger"))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "radar"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import report_html as rh  # noqa: E402

DISCLAIMER = ("산업 판단 등급(Attractive·In-Line·Cautious)은 규칙이 계산한 산업 판단이며 개별 종목 매매·비중·금액 지시가 아니다 · "
              "정치·정책 판단은 공개 자료 기반 가설이고 법률 판단이 아니다 · 공개 자료 기반 분석이며 투자 권유가 아님 · Chiip Industry Report")
TONE = {"Attractive": "red", "Cautious": "blue", "In-Line": ""}


# 주기별 머리 표기(2026-11-15 점검 — 주간 리포트에 '사건 때 심층'이 찍히던 결함)
CYCLE = {"weekly": "주간 산업", "quarterly": "분기 결산"}


SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")
SRC_HINT = re.compile(r"요지|콜|공시|보도|자료|리포트|장부|전사본|보고서|발표|IR|10-[KQ]|8-K|Fiscal|\d{4}-\d{2}")


def _tail_paren(s):
    """문장 끝 괄호(중첩 허용) — (본문, 괄호 속) 또는 None"""
    s = s.rstrip()
    if not s.endswith(")"):
        return None
    depth = 0
    for i in range(len(s) - 1, -1, -1):
        depth += {")": 1, "(": -1}.get(s[i], 0)
        if depth == 0:
            inner, body = s[i + 1:-1], s[:i].rstrip()
            return (body, inner) if body and SRC_HINT.search(inner) else None
    return None


def footnotes(d):
    """본문 끝 출처 괄호를 각주로 뺀다(2026-11-26 마스터 지시 "출처 괄호 표시를 하지 마라. 각주로 빼서 맨 아래 소형 폰트로")
    대상: 본문 블록 text·items, 한 장 요약 답. 같은 출처는 같은 번호."""
    notes = []

    def cut(s):
        if not isinstance(s, str):
            return s
        m = _tail_paren(s)
        if not m:
            return s
        body, src = m
        if src not in notes:
            notes.append(src)
        return body + str(notes.index(src) + 1).translate(SUP)

    for s in d.get("summary") or []:
        s["a"] = cut(s.get("a"))
    for sec in d.get("sections") or []:
        for b in sec.get("blocks") or []:
            if "text" in b:
                b["text"] = cut(b["text"])
            if isinstance(b.get("items"), list):
                b["items"] = [cut(x) for x in b["items"]]
            if b.get("type") == "table":   # 표의 출처 열은 빼고 각주로(2026-12-06 마스터 지시 "표마다 출처를 기재하지 말고 최하단에 작은 글씨로 다 넣어라")
                b["title"] = cut(b.get("title") or "") if b.get("title") else b.get("title")
                hs = b.get("headers") or []
                for j, h in enumerate(hs):   # '시장 견해(출처)'처럼 내용 열에 붙은 출처는 칸 끝 괄호만 각주로
                    if "출처" in str(h) and str(h).strip() not in ("출처", "근거·출처", "출처·근거"):
                        hs[j] = re.sub(r"\s*\(출처\)|·?출처", "", str(h)).strip() or h
                        for r in b.get("rows") or []:
                            if j < len(r):
                                r[j] = cut(str(r[j]))
                ix = [i for i, h in enumerate(hs) if str(h).strip() in ("출처", "근거·출처", "출처·근거")]
                if ix:
                    marks = []
                    for r in b.get("rows") or []:
                        for i in ix:
                            v = str(r[i]).strip() if i < len(r) else ""
                            if v and v not in ("—", "-", "미확인"):
                                if v not in notes:
                                    notes.append(v)
                                n = notes.index(v) + 1
                                if n not in marks:
                                    marks.append(n)
                    b["headers"] = [h for i, h in enumerate(hs) if i not in ix]
                    b["rows"] = [[c for i, c in enumerate(r) if i not in ix] for r in b.get("rows") or []]
                    if marks and b.get("title"):
                        b["title"] = str(b["title"]) + "".join(("," if k else "") + str(n).translate(SUP) for k, n in enumerate(sorted(marks)[:12]))
    return notes


# 데이터 원천(파이프라인) 이름은 본문에 쓰지 않는다(2026-12-12 마스터 지시 "TradingView, Easyconomics 같은 출처는 본문에서 빼라")
DATA_SRC = re.compile(r"TradingView|트레이딩뷰|Easyconomics|이지코노믹스|yfinance|Fiscal\.ai|Fiscal|피스컬|Zacks|Quantral|FINRA 집계", re.I)
_SENT = re.compile(r"(?<=[다음함요])[.]\s+|(?<=[.!?])\s+(?=[가-힣A-Z])")


def _paren_spans(s):
    out, st = [], []
    for i, ch in enumerate(s):
        if ch == "(":
            st.append(i)
        elif ch == ")" and st:
            a = st.pop()
            if not st:
                out.append((a, i + 1))
    return out


def scrub_sources(d, notes):
    """본문 글(문단·강조·목록·표 칸·요약·View·논쟁 카드·논리 지도)에서 데이터 원천 이름을 뺀다.
    괄호 안이면 괄호째 각주로, 괄호 밖 문장이면 그 문장을 각주로 옮긴다(운영 메모 — '한도 소진'·'막힘' 같은 수집 사정도 본문에서 빠진다)."""
    def note(x):
        x = x.strip(" ·,—-")
        if x and x not in notes:
            notes.append(x)
        return str(notes.index(x) + 1).translate(SUP) if x else ""

    def clean(s):
        if isinstance(s, str):   # 가정·판단 문장 속 '야후파이낸스 집계'는 문장을 지우지 않고 일반어로
            s = re.sub(r"(야후\s?파이낸스|Yahoo\s?Finance|yfinance)\s*집계", "공개 컨센서스 집계", s, flags=re.I)
        if not isinstance(s, str) or not DATA_SRC.search(s):
            return s
        for a, b in reversed(_paren_spans(s)):
            if DATA_SRC.search(s[a:b]):
                s = s[:a].rstrip() + note(s[a + 1:b - 1]) + s[b:]
        if not DATA_SRC.search(s):
            return s
        parts = _SENT.split(s)
        keep, marks = [], ""
        for p in parts:
            if DATA_SRC.search(p):
                marks += note(p)
            else:
                keep.append(p)
        body = ". ".join(x.rstrip(". ") for x in keep if x.strip())
        if body and not body.endswith((".", "다", "음", "함")):
            body += "."
        return (body + marks) if body else (marks and "—" + marks)

    def walk(o):
        if isinstance(o, dict):
            return {k: (o[k] if k in ("type", "kind", "src") else walk(o[k])) for k in o}
        if isinstance(o, list):
            return [walk(x) for x in o]
        return clean(o)

    for key in ("sections", "summary", "verdict", "tiles", "logic_map"):
        if d.get(key):
            d[key] = walk(d[key])


DEB_CSS = """<style>
.deb{display:grid;gap:14px;margin:10px 0 18px}
.dc{border:1px solid var(--line);border-radius:12px;padding:14px 16px;background:var(--bg);color:var(--fg)}
.dc .hd{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:10px}
.dc .qq{font-size:16px;font-weight:700;line-height:1.45}
.dc .pp{flex:none;text-align:center;min-width:74px}
.dc .pp b{display:block;font-size:22px;color:var(--c)}
.dc .pp i{display:block;height:6px;border-radius:3px;background:var(--line);margin-top:4px;overflow:hidden}
.dc .pp i span{display:block;height:100%;background:var(--c)}
.dc .pp small{font-size:11px;color:var(--mut)}
.dc .vs{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.dc .side{border-radius:10px;padding:10px 12px;font-size:13.5px;line-height:1.6}
.dc .mk{background:var(--card);border-left:3px solid var(--mut)}
.dc .me{background:color-mix(in srgb,var(--c) 9%,var(--bg));border-left:3px solid var(--c)}
.dc .lb{font-size:11px;letter-spacing:.04em;color:var(--mut);margin-bottom:4px}
.dc .num{font-size:13px;font-weight:700;margin-top:6px;color:var(--fg)}
.dc .why{margin-top:10px;font-size:13.5px;line-height:1.6;padding:8px 12px;border-radius:8px;background:var(--card)}
.dc .sg{margin-top:10px;display:flex;flex-wrap:wrap;gap:6px;align-items:center;font-size:12.5px}
.dc .sg span{border:1px solid var(--line);border-radius:999px;padding:3px 10px;background:var(--card)}
.dc .sg .dt{border-color:var(--c);color:var(--c);font-weight:700}
@media(max-width:640px){.dc .vs{grid-template-columns:1fr}}
</style>"""


def debate_cards(b, notes):
    """핵심 논쟁 대시보드 — 논쟁 1건 = 카드 1장: 질문·제 확률 게이지 → 시장 견해 | 제 견해 → 왜 다른가 → 판가름 신호 칩(날짜·지표·문턱).
    시장 견해 출처는 카드에 쓰지 않고 맨 아래 각주로(2026-12-06 표 출처 규칙과 같다)."""
    t = rh.t
    out = [DEB_CSS, f'<h3>{t(b.get("title", "핵심 논쟁"))}</h3><div class="deb">']
    for x in b.get("items") or []:
        mark = ""
        if x.get("src"):
            notes.append(x["src"])
            mark = str(len(notes)).translate(SUP)
        p = max(0.0, min(1.0, float(x.get("p") or 0)))
        out.append(
            f'<div class="dc"><div class="hd"><div class="qq">{t(x["q"])}</div>'
            f'<div class="pp"><small>제 확률</small><b>{p:.0%}</b><i><span style="width:{p * 100:.0f}%"></span></i></div></div>'
            f'<div class="vs"><div class="side mk"><div class="lb">시장 견해</div>{t(x["market"])}{mark}'
            + (f'<div class="num">{t(x["market_num"])}</div>' if x.get("market_num") else "") + "</div>"
            f'<div class="side me"><div class="lb">제 견해</div>{t(x["mine"])}'
            + (f'<div class="num">{t(x["mine_num"])}</div>' if x.get("mine_num") else "") + "</div></div>"
            f'<div class="why"><span class="lb">왜 다른가 </span>{t(x["why"])}</div>'
            f'<div class="sg"><span class="lb" style="border:0;background:none;padding:0">판가름 신호</span>'
            f'<span class="dt">{t(x["date"])}</span><span>{t(x["metric"])}</span><span>{t(x["threshold"])}</span></div></div>')
    return "".join(out) + "</div>"


def _block(b, notes):
    return debate_cards(b, notes) if b.get("type") == "debates" else rh.block(b)


def render(d):
    d = json.loads(json.dumps(d, ensure_ascii=False))
    notes = footnotes(d)
    scrub_sources(d, notes)
    for key in ("title", "date", "industry", "event"):
        if not d.get(key):
            raise ValueError(f"필수 항목 없음: {key}")
    if d.get("cycle") == "weekly":   # 주간 산업 리포트는 IB 자료 출처를 리포트 제목만으로(2026-11-22 마스터 지시 — radar/notion_library.py title_cites)
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "radar"))
        import notion_library
        d = notion_library.title_cites_obj(d)
    d = rh.scrub(json.loads(rh.plain(json.dumps(d, ensure_ascii=False))))
    t = rh.t
    parts = [f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
             f'<title>Chiip Industry Report</title><style>{rh.CSS}</style></head><body><div class="w">',
             f'<h1>{t(d["title"])}' + (f'<br><span style="font-size:16px">{t(d["subtitle"])}</span>' if d.get("subtitle") else "") + "</h1>",
             f'<p class="lead">{t(d["date"])} · Chiip Industry Report · {CYCLE.get(d.get("cycle"), "사건 때 심층")} · 산업: {t(d["industry"])} · {"사건" if d.get("cycle") not in CYCLE else "주제"}: {t(d["event"])}'
             + (f' · 부가가치: {t(" · ".join(d["value_add"]))}' if d.get("value_add") else "") + "</p>"]
    if d.get("ratings"):
        parts.append('<div class="dash">' + "".join(
            f'<div><div class="k">{t(r["name"])}</div><div class="v {TONE.get(r["rating"], "")}">{t(r["rating"])}</div><div class="s">산업 판단 등급</div></div>' for r in d["ratings"]) + "</div>")
    lm = d.get("logic_map")
    if lm:   # 논리 지도가 첫 화면 — 서술형 View는 지도 아래로 접는다(2026-12-05 마스터 지시)
        import logic_map
        parts.append("<h2>투자 논리 지도</h2>" + logic_map.render(lm["map"], lm.get("call"), d.get("ratings"), lm.get("scenarios")))
        parts.append(f'<details class="verdict"><summary><b>Chiip View</b> — 서술로 읽기</summary>{t((d.get("verdict") or {}).get("view"))}</details>')
    else:
        parts.append(f'<div class="verdict"><b>Chiip View</b><br>{t((d.get("verdict") or {}).get("view"))}</div>')
    if d.get("tiles"):
        parts.append('<div class="dash">' + "".join(
            f'<div><div class="k">{t(x.get("k"))}</div><div class="v {x.get("tone", "")}">{t(x.get("v"))}</div><div class="s">{t(x.get("sub"))}</div></div>' for x in d["tiles"]) + "</div>")
    if d.get("summary"):
        parts.append("<h2>한 장 요약</h2><div class=\"ans\">" + "".join(f'<div><b class="q">{t(s.get("q"))}</b>{t(s.get("a"))}</div>' for s in d["summary"]) + "</div>")
    figs = [c for c in d.get("gallery") or [] if rh.CHARTS.get(c.get("kind"))]
    if figs:
        parts.append("<h2>한눈에 보기</h2><div class=\"gal\">" + "".join(f"<div>{rh.block({'type': 'chart', 'chart': c})}</div>" for c in figs) + "</div>")
    # Chiip Desk 패널 양식(2026-12-12 마스터 지시 — 절마다 역할 색·번호·'한 줄'·Exhibit 번호, desk_layout.py)
    import desk_layout as DL
    parts.insert(1, DL.CSS)
    parts.append(DL.toc(d.get("sections") or [], t))
    ctr = [1]
    for i, s in enumerate(d.get("sections") or []):
        parts.append(DL.panel(i, s, lambda b: _block(b, notes), t, ctr))
    if notes:
        parts.append('<div class="foot" style="font-size:11px;line-height:1.5"><b>각주</b><br>'
                     + "<br>".join(f"{str(i).translate(SUP)} {t(n)}" for i, n in enumerate(notes, 1)) + "</div>")
    src = "; ".join(t(x) for x in d.get("sources") or [])
    parts.append(f'<div class="foot">출처: {src or "미기재"}<br>{DISCLAIMER}</div></div>{rh.FIT_JS}</body></html>')
    return rh.money_units(rh.fx_units(rh.chiip_name("".join(parts).replace("치입 판단", "Chiip View"))))


def artifact_html(d):
    full = render(d)
    style = re.search(r"<style>.*?</style>", full, re.S).group(0)
    body = re.search(r"<body>(.*)</body>", full, re.S).group(1)
    name = f"Chiip Industry {str(d['date'])[5:].replace('-', '·')}"
    return f'<title>{html.escape(name)}</title>\n<meta name="claude:viewport-fit-sides" content="cover">\n{style}\n{body}\n'


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    p = Path(argv[0])
    d = json.loads(p.read_text(encoding="utf-8"))
    p.with_suffix(".html").write_text(render(d), encoding="utf-8")
    a = p.with_name(p.stem + "_artifact.html")
    a.write_text(artifact_html(d), encoding="utf-8")
    print(f"[Industry Report] {p.with_suffix('.html')} · {a}")
    # 시각물 하한(2026-11-22 마스터 지시 "시각물이 부족하다. 시각물을 많이 만들어 가독성을 높여라") — 11·22 주간은 표 25개·그래프 0개였다
    import auto_charts as AC
    n = AC.count(d)
    if n < AC.MIN_CHARTS:
        print(f"[시각물 부족] 그래프 {n}개 < {AC.MIN_CHARTS}개 — 데이터팩 charts에 본문 숫자로 그래프를 더하고 다시 조립한다(scripts/industry/auto_charts.py)")
    if not d.get("tiles"):
        print("[시각물 부족] 머리 수치 타일(tiles)이 없다 — 데이터팩 tiles에 핵심 숫자 4~5개")
    try:   # 노션 IB 요지를 최대한 본문에(2026-12-05 마스터 지시) — 막지 않고 목록만
        import notion_library as NL
        un = NL.unused_digests(d)
        if un:
            print(f"[노션 IB] 출처에 붙었지만 본문에 안 쓴 요지 {len(un)}건 — 관련 있으면 수요·반대 검증·증권사 반응 절에 넣고 다시 조립:")
            for r in un[:15]:
                print(f"  - {r.get('doc_date') or r.get('added')} {r.get('broker')} {r['name'][:70]} (knowledge/notion/digests/{r['id']}.md)")
    except Exception as exc:  # noqa: BLE001
        print(f"[노션 IB] 점검 건너뜀({type(exc).__name__})")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
