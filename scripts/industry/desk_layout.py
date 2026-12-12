"""Chiip Desk — Industry Indepth 대시보드 양식 (2026-12-12 마스터 지시 "리포트 양식 전반을 더 세분화된 대시보드로 나눠서 가독성을 높여라.
대시보드는 색이나 표기, 디자인을 달리해 가독성을 높여라. 글로벌 IB 리포트들의 양식을 참조해 독창적인 양식을 하나 제공해봐")

참조한 IB 관행과 Chiip식 변형:
  - 골드만·모건스탠리의 'Exhibit N' 번호 매김 → 표·그림마다 Exhibit 번호 + 패널 색 띠. 본문에서 번호로 가리킬 수 있다.
  - JP모건 'Key takeaways'·번스타인 블랙북의 절 첫머리 한 줄 → 패널마다 '이 패널의 한 줄'(첫 강조문 또는 첫 문장)을 머리띠에 올린다.
  - 모건스탠리 Risk-Reward·UBS Evidence Lab의 색 체계 → 절마다 역할 색을 고정한다(결론 금색, 수요 초록, 공급 청록, 가격·사이클 주황,
    가치사슬 보라, 밸류·시장 반영 하늘, 반대 검증 빨강, 체크포인트 호박). 색만 봐도 지금 어느 논리 단계인지 안다.
  - Chiip 고유: 증거 유형(확정사실·가이던스·추정·채널체크·자체추론) 배지 색, 등급(Attractive·In-Line·Cautious) 알약,
    그림은 두 칸 격자로 붙여 '표 → 그림' 쌍으로 읽히게, 서술 문단은 패널 옆주석(노트) 상자로.
렌더러(industry_html.render)가 절마다 panel()을 부른다. 숫자·내용은 바꾸지 않고 모양만 바꾼다.
"""
import re

_SUP = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")

# (키워드, 꼬리표, 색) — 앞에서부터 처음 맞는 것
ROLES = [
    (("결론",), "CALL", "#e0b84d"),
    (("왜 지금", "선정"), "WHY NOW", "#5ec8e5"),
    (("핵심 논쟁",), "DEBATE", "#7aa2ff"),
    (("수요", "시장 규모", "TAM"), "DEMAND", "#4cc38a"),
    (("공급", "캐파", "동인"), "SUPPLY", "#2fb8a6"),
    (("병목", "가격", "사이클"), "PRICING · CYCLE", "#f0954a"),
    (("가치사슬", "경쟁", "이익 풀"), "VALUE CHAIN", "#a98bf5"),
    (("시장 반영", "밸류", "노출", "수급", "포지셔닝", "스코어카드"), "VALUATION", "#56a8f0"),
    (("반대",), "BEAR CASE", "#f06a6a"),
    (("반증", "체크포인트", "종료", "확인할"), "WATCH", "#e8b23a"),
]
DEFAULT = ("NOTE", "#8a94a6")

# Analysis(텐배거) 리포트 역할표(2026-12-12 마스터 지시 — '한눈에 보기' 아래 세부 설명 구간도 같은 Desk 양식)
TB_ROLES = [
    (("내러티브",), "STORY", "#e0b84d"),
    (("포트폴리오", "고객", "수주", "파이프라인", "제품"), "BUSINESS", "#4cc38a"),
    (("마진", "자산", "ROIC", "운전자본", "섹터 핵심", "재무", "캐파"), "FINANCIALS", "#2fb8a6"),
    (("공급망", "해자"), "MOAT", "#a98bf5"),
    (("구루",), "GURU CHECK", "#f0954a"),
    (("경영진", "네트워크", "사람"), "PEOPLE", "#5ec8e5"),
    (("약세", "셀온"), "BEAR CASE", "#f06a6a"),
    (("어닝콜", "애널리스트", "커뮤니티", "시장 평가"), "STREET", "#7aa2ff"),
    (("밸류에이션", "매수 위치", "가격"), "VALUATION", "#56a8f0"),
    (("체크리스트", "체크", "반증"), "WATCH", "#e8b23a"),
]


CSS = """<style>
.pn{--pc:#8a94a6;margin:26px 0;border:1px solid var(--line);border-radius:14px;background:var(--bg);overflow:hidden}
.pn .pnh{display:flex;align-items:stretch;border-bottom:1px solid var(--line);background:linear-gradient(90deg,color-mix(in srgb,var(--pc) 20%,transparent),transparent 70%)}
.pn .pnh .no{flex:none;width:58px;display:flex;flex-direction:column;justify-content:center;align-items:center;background:var(--pc);color:#fff;font-weight:800;font-size:20px;line-height:1}
.pn .pnh .no small{font-size:8.5px;letter-spacing:.08em;margin-top:3px;font-weight:700}
.pn .pnh .tt{padding:10px 14px;min-width:0}
.pn .pnh .tg{font-size:10.5px;letter-spacing:.12em;color:var(--pc);font-weight:800}
.pn .pnh h2{margin:2px 0 0;padding:0;border:0;font-size:18px;color:var(--fg)}
.pn .kr{margin:0;padding:10px 16px;font-size:14.5px;line-height:1.6;font-weight:600;color:var(--fg);border-bottom:1px dashed var(--line);background:color-mix(in srgb,var(--pc) 8%,transparent)}
.pn .kr::before{content:"한 줄";font-size:10.5px;letter-spacing:.1em;color:var(--pc);font-weight:800;margin-right:8px}
.pn .bd{padding:4px 16px 14px}
.pn .exh{margin:12px 0;border-left:3px solid var(--pc);padding-left:10px;min-width:0}
.pn .exh>.en{font-size:10.5px;letter-spacing:.1em;color:var(--pc);font-weight:800;margin-bottom:2px}
.pn .g2{display:grid;grid-template-columns:1fr 1fr;gap:12px}
.pn .g2>.exh{margin:6px 0}
.pn .nt{margin:10px 0;padding:9px 12px;border-radius:10px;background:var(--card);font-size:14px;line-height:1.7}
.pn .nt p{margin:6px 0}
.pn .hl{border-left:3px solid var(--pc)}
.pill{display:inline-block;padding:1px 9px;border-radius:999px;font-size:12px;font-weight:700;white-space:nowrap}
.pill.at{background:color-mix(in srgb,var(--b) 15%,transparent);color:var(--b);border:1px solid color-mix(in srgb,var(--b) 40%,transparent)}
.pill.il{background:var(--card);color:var(--mut);border:1px solid var(--line)}
.pill.ca{background:color-mix(in srgb,var(--c) 15%,transparent);color:var(--c);border:1px solid color-mix(in srgb,var(--c) 40%,transparent)}
.ev{display:inline-block;padding:0 7px;border-radius:5px;font-size:11.5px;font-weight:700;white-space:nowrap}
.ev.f{background:color-mix(in srgb,var(--d) 16%,transparent);color:var(--d)}
.ev.g{background:color-mix(in srgb,var(--c) 16%,transparent);color:var(--c)}
.ev.e{background:color-mix(in srgb,var(--e) 18%,transparent);color:var(--e)}
.ev.c{background:color-mix(in srgb,#8b6ad8 18%,transparent);color:#8b6ad8}
.ev.s{background:color-mix(in srgb,var(--b) 15%,transparent);color:var(--b)}
.toc a{border-left:4px solid var(--pc,#8a94a6);padding-left:6px}
.pn table.ct{width:100%;border-collapse:collapse;table-layout:auto;margin:6px 0}
.pn table.ct th,.pn table.ct td{padding:6px 6px;border-bottom:1px solid var(--line);vertical-align:top;overflow-wrap:anywhere}
.pn table.ct th{font-size:12px;color:var(--mut);font-weight:600;text-align:right}.pn table.ct td{text-align:right}
.pn table.ct th:first-child,.pn table.ct td:first-child{text-align:left;font-weight:600}
.pn .cap{font-weight:700;font-size:14.5px;margin:2px 0 6px;line-height:1.45}
.rcs{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,320px),1fr));gap:10px;margin:6px 0}
.rc{border:1px solid var(--line);border-radius:10px;background:var(--card);padding:10px 12px}
.rc .rh{font-weight:700;font-size:14.5px;line-height:1.45;margin-bottom:6px;color:var(--fg)}
.rc .rl{display:grid;grid-template-columns:6.2em minmax(0,1fr);gap:8px;padding:4px 0;border-top:1px dashed var(--line);font-size:13.5px;line-height:1.55}
.rc .rl b{font-weight:600;color:var(--mut);font-size:12px;padding-top:1px}
.rc .rl span{overflow-wrap:anywhere}
.pn details.more>summary{font-size:13px;color:var(--pc);font-weight:700;padding:6px 0}
.pn details.pnd{margin:0}.pn details.pnd>summary h2{display:block;margin:2px 0 0;padding:0;border:0;font-size:18px}.pn details.pnd>summary h2::after,.pn details.pnd>summary h2::before{content:none!important;display:none!important}.pn details.pnd>summary .kr{border-bottom:0}.pn details.pnd>summary{list-style:none;cursor:pointer;padding:0;color:var(--fg)}
.pn details.pnd>summary::-webkit-details-marker{display:none}
.pn details.pnd>summary .pnh{border-bottom:1px solid var(--line)}
.pn details.pnd>summary .op{display:block;padding:6px 16px;font-size:12px;font-weight:700;color:var(--pc)}
.pn details.pnd[open]>summary .op{display:none}
.pn .bx{border-color:var(--line)}.pn .bx .bt{border-left:3px solid var(--pc)}
.mb{display:none}
.pn,.pn *{min-width:0}
@media(max-width:700px){.pn .g2{grid-template-columns:1fr}.pn .pnh .no{width:46px;font-size:16px}}
/* 모바일(아이폰 15 프로 393pt 기준) — PC와 다른 배치 */
@media(max-width:600px){
 .pc{display:none}.mb{display:block}
 body{font-size:16px}
 .pn{margin:16px -4px;border-radius:12px}
 .pn .pnh .no{width:40px;font-size:15px}.pn .pnh .no small{display:none}
 .pn .pnh .tt{padding:8px 10px}.pn .pnh h2{font-size:16.5px;line-height:1.35}
 .pn .kr{padding:10px 12px;font-size:15px;line-height:1.65}
 .pn .kr::before{display:block;margin:0 0 2px}
 .pn .bd{padding:2px 12px 12px}
 .pn .exh{border-left-width:2px;padding-left:8px}
 .pn .nt{padding:8px 10px;font-size:15px;line-height:1.75}
 .rc{padding:10px}.rc .rh{font-size:15px}.rc .rl{grid-template-columns:5.4em minmax(0,1fr);font-size:14.5px}
 .pn table.ct{font-size:14px}
 .dc{padding:12px}.dc .qq{font-size:15.5px}.dc .side,.dc .why{font-size:14.5px}.dc .pp b{font-size:19px}.dc .pp{min-width:60px}
}
</style>"""

EV = {"확정사실": "f", "가이던스": "g", "추정": "e", "채널체크": "c", "자체추론": "s", "필드인텔": "c"}
PILL = {"Attractive": "at", "In-Line": "il", "Cautious": "ca"}


def role(h2, roles=None):
    for keys, tag, col in roles or ROLES:
        if any(k in h2 for k in keys):
            return tag, col
    return DEFAULT


KR_MAX = 150   # '한 줄' 띠 글자 수 — 넘으면 첫 문장만 올리고 강조문 전체는 본문에 남긴다


def _first_sentence(s):
    s = str(s)
    m = re.search(r"(?<=[다음함])[.](?=\s|$)|(?<=\*\*)\s", s)
    return s[:m.end()].strip() if m and m.end() < len(s) else s


def _key_read(blocks, t):
    for b in blocks:
        if b.get("type") == "hl" and b.get("text"):
            x = str(b["text"])
            if len(x) <= KR_MAX:
                return t(x)
            f = _first_sentence(x)
            f = f if len(f) <= KR_MAX + 30 else f[:KR_MAX] + "…"
            if f.count("**") % 2:   # 첫 문장만 자르면 굵게 표시(**)가 짝을 잃는다 — 2026-12-12 HALO 커뮤니티 패널
                f = f.replace("**", "")
            return t(f)
    for b in blocks:
        if b.get("type") == "p" and b.get("text"):
            s = re.split(r"(?<=[다음함])\. ", str(b["text"]), maxsplit=1)[0]
            return t(s if len(s) <= 140 else s[:138] + "…")
    return ""


def decorate(html_s):
    """표 칸의 등급 낱말·증거 유형을 알약·배지로."""
    html_s = re.sub(r"<td>(Attractive|In-Line|Cautious)</td>", lambda m: f'<td><span class="pill {PILL[m[1]]}">{m[1]}</span></td>', html_s)
    return re.sub(r"<td>(확정사실|가이던스|추정|채널체크|자체추론|필드인텔)</td>", lambda m: f'<td><span class="ev {EV[m[1]]}">{m[1]}</span></td>', html_s)


_TAG = re.compile(r"<[^>]+>")


def _plain(x):
    return _TAG.sub("", str(x if x is not None else "")).strip()


def table_modes(b):
    """표를 그대로 둘지 행 카드로 바꿀지 — PC·모바일 따로(2026-12-12 마스터 지시 "옆으로 스크롤을 옮겨 행을 보는 것 자체가 불편하다.
    텍스트 수가 많다면 표 말고 다른 양식을 써라 · PC 양식과 모바일 양식을 따로").
    글이 긴 표(칸 하나라도 40자 초과 또는 평균 22자 초과)는 어디서나 카드. 짧은 숫자 표는 PC 7열·한 줄 폭 합 110자까지 표,
    모바일(393pt)은 3열·폭 합 34자까지만 표, 넘으면 카드."""
    hs = b.get("headers") or []
    rows = [r for r in b.get("rows") or [] if r]
    n = max([len(hs)] + [len(r) for r in rows]) if (hs or rows) else 0
    cells = [len(_plain(c)) for r in rows for c in r]
    if not cells:
        return "table", "table"
    mx, avg = max(cells), sum(cells) / len(cells)
    width = sum(max([len(_plain(r[j])) for r in rows if j < len(r)] + [len(_plain(hs[j])) if j < len(hs) else 0]) for j in range(n))
    if mx > 40 or avg > 22:
        return "cards", "cards"
    pc = "table" if n <= 7 and width <= 110 else "cards"
    mb = "table" if n <= 3 and width <= 34 else "cards"
    return pc, mb


def _fold(items, joiner, keep=6):
    head = joiner(items[:keep])
    if len(items) <= keep:
        return head
    return head + f'<details class="more"><summary>나머지 {len(items) - keep}행 펼치기</summary>{joiner(items[keep:])}</details>'


def _cell(v, t):
    v = _plain(v)
    if v in PILL:
        return f'<span class="pill {PILL[v]}">{v}</span>'
    if v in EV:
        return f'<span class="ev {EV[v]}">{v}</span>'
    return t(v)


def as_table(b, t):
    hs = b.get("headers") or []
    rows = b.get("rows") or []
    head = "<tr>" + "".join(f"<th>{t(h)}</th>" for h in hs) + "</tr>"
    trs = ["<tr>" + "".join(f"<td>{_cell(c, t)}</td>" for c in r) + "</tr>" for r in rows]
    first = [True]

    def tbl(xs):   # 머리줄은 처음 보이는 표에만
        h, first[0] = (head if first[0] else ""), False
        return f'<table class="ct">{h}{"".join(xs)}</table>'
    return _fold(trs, tbl)


def as_cards(b, t):
    hs = b.get("headers") or []
    cards = []
    numbered = bool(hs) and _plain(hs[0]) in ("#", "", "No", "순위")
    for r in b.get("rows") or []:
        start = 1
        first = _cell(r[0], t) if r else ""
        if numbered and len(r) > 1:   # '#' 열은 카드 제목 앞 번호로 — 번호만 있는 제목 줄을 만들지 않는다
            first, start = f"{_plain(r[0])}. {_cell(r[1], t)}", 2
        lines = "".join(f'<div class="rl"><b>{t(hs[j]) if j < len(hs) else ""}</b><span>{_cell(c, t)}</span></div>'
                        for j, c in enumerate(r[start:], start) if _plain(c) not in ("", "-", "—"))
        cards.append(f'<div class="rc"><div class="rh">{first}</div>{lines}</div>')
    return _fold(cards, lambda xs: '<div class="rcs">' + "".join(xs) + "</div>")


def table_view(b, t):
    pc, mb = table_modes(b)
    cap = f'<div class="cap">{t(b["title"])}</div>' if b.get("title") else ""
    draw = {"table": as_table, "cards": as_cards}
    if pc == mb:
        return cap + draw[pc](b, t)
    return cap + f'<div class="pc">{draw[pc](b, t)}</div><div class="mb">{draw[mb](b, t)}</div>'


def panel(i, s, render_block, t, counter, roles=None, fold=False):
    """절 하나 → 패널. counter = [다음 Exhibit 번호] (리포트 전체에서 이어진다)."""
    h2 = str(s.get("h2") or "")
    tag, col = role(h2, roles)
    blocks = s.get("blocks") or []
    kr = _key_read(blocks, t)
    used_hl = False
    body, charts = [], []

    def flush():
        if charts:
            body.append(('<div class="g2">' if len(charts) > 1 else "") + "".join(charts) + ("</div>" if len(charts) > 1 else ""))
            charts.clear()

    for b in blocks:
        k = b.get("type")
        if k == "hl" and not used_hl and kr:
            used_hl = True   # 머리띠 '한 줄'로 올렸다 — 길어서 첫 문장만 올렸으면 전체는 본문에 둔다
            if len(str(b.get("text") or "")) <= KR_MAX:
                continue
        h = table_view(b, t) if k == "table" else render_block(b)
        if k in ("table", "chart", "debates"):
            n = counter[0]
            counter[0] += 1
            ex = f'<div class="exh"><div class="en">EXHIBIT {n}</div>{decorate(h)}</div>'
            if k == "chart":
                charts.append(ex)
                continue
            flush()
            body.append(ex)
        else:
            flush()
            body.append(f'<div class="nt">{h}</div>' if k in ("p", "ul") else h)
    flush()
    num = f"{i + 1:02d}"
    head = (f'<div class="pnh"><div class="no">{num}<small>{tag.split(" ")[0]}</small></div>'
            f'<div class="tt"><div class="tg">{tag}</div><h2>{t(h2)}</h2></div></div>' + (f'<p class="kr">{kr}</p>' if kr else ""))
    bd = f'<div class="bd">{"".join(body)}</div>'
    if fold:   # 세부 설명은 접어 둔다(텐배거 2026-11-08 마스터 지시) — 머리띠·한 줄은 늘 보이고 누르면 펼쳐진다
        return f'<section id="s{i}" class="pn" style="--pc:{col}"><details class="sec pnd"><summary>{head}<span class="op">세부 펼치기</span></summary>{bd}</details></section>'
    return f'<section id="s{i}" class="pn" style="--pc:{col}">{head}{bd}</section>'


def toc(sections, t, roles=None):
    return '<nav class="toc">' + "".join(f'<a href="#s{i}" style="--pc:{role(str(s.get("h2")), roles)[1]}">{t(s.get("h2"))}</a>' for i, s in enumerate(sections)) + "</nav>"


# 데이터 원천(파이프라인) 이름은 본문에 쓰지 않는다(2026-12-12 마스터 지시 "TradingView, Easyconomics 같은 출처는 본문에서 빼라")
DATA_SRC = re.compile(r"TradingView|트레이딩뷰|Easyconomics|이지코노믹스|yfinance|Fiscal\.ai|Fiscal|피스컬|Zacks|Quantral|Alpha Vantage|FINRA 집계", re.I)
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
        return str(notes.index(x) + 1).translate(_SUP) if x else ""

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
