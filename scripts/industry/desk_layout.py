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

CSS = """<style>
.pn{--pc:#8a94a6;margin:26px 0;border:1px solid var(--line);border-radius:14px;background:var(--bg);overflow:hidden}
.pn>.pnh{display:flex;align-items:stretch;border-bottom:1px solid var(--line);background:linear-gradient(90deg,color-mix(in srgb,var(--pc) 20%,transparent),transparent 70%)}
.pn>.pnh .no{flex:none;width:58px;display:flex;flex-direction:column;justify-content:center;align-items:center;background:var(--pc);color:#fff;font-weight:800;font-size:20px;line-height:1}
.pn>.pnh .no small{font-size:8.5px;letter-spacing:.08em;margin-top:3px;font-weight:700}
.pn>.pnh .tt{padding:10px 14px;min-width:0}
.pn>.pnh .tg{font-size:10.5px;letter-spacing:.12em;color:var(--pc);font-weight:800}
.pn>.pnh h2{margin:2px 0 0;padding:0;border:0;font-size:18px;color:var(--fg)}
.pn>.kr{margin:0;padding:10px 16px;font-size:14.5px;line-height:1.6;font-weight:600;color:var(--fg);border-bottom:1px dashed var(--line);background:color-mix(in srgb,var(--pc) 8%,transparent)}
.pn>.kr::before{content:"한 줄";font-size:10.5px;letter-spacing:.1em;color:var(--pc);font-weight:800;margin-right:8px}
.pn>.bd{padding:4px 16px 14px}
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
@media(max-width:700px){.pn .g2{grid-template-columns:1fr}.pn>.pnh .no{width:46px;font-size:16px}}
</style>"""

EV = {"확정사실": "f", "가이던스": "g", "추정": "e", "채널체크": "c", "자체추론": "s", "필드인텔": "c"}
PILL = {"Attractive": "at", "In-Line": "il", "Cautious": "ca"}


def role(h2):
    for keys, tag, col in ROLES:
        if any(k in h2 for k in keys):
            return tag, col
    return DEFAULT


def _key_read(blocks, t):
    for b in blocks:
        if b.get("type") == "hl" and b.get("text"):
            return t(b["text"])
    for b in blocks:
        if b.get("type") == "p" and b.get("text"):
            s = re.split(r"(?<=[다음함])\. ", str(b["text"]), maxsplit=1)[0]
            return t(s if len(s) <= 140 else s[:138] + "…")
    return ""


def decorate(html_s):
    """표 칸의 등급 낱말·증거 유형을 알약·배지로."""
    html_s = re.sub(r"<td>(Attractive|In-Line|Cautious)</td>", lambda m: f'<td><span class="pill {PILL[m[1]]}">{m[1]}</span></td>', html_s)
    return re.sub(r"<td>(확정사실|가이던스|추정|채널체크|자체추론|필드인텔)</td>", lambda m: f'<td><span class="ev {EV[m[1]]}">{m[1]}</span></td>', html_s)


def panel(i, s, render_block, t, counter):
    """절 하나 → 패널. counter = [다음 Exhibit 번호] (리포트 전체에서 이어진다)."""
    h2 = str(s.get("h2") or "")
    tag, col = role(h2)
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
            used_hl = True   # 머리띠 '한 줄'로 올렸다
            continue
        h = render_block(b)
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
    return (f'<section id="s{i}" class="pn" style="--pc:{col}"><div class="pnh"><div class="no">{num}<small>{tag.split(" ")[0]}</small></div>'
            f'<div class="tt"><div class="tg">{tag}</div><h2>{t(h2)}</h2></div></div>'
            + (f'<p class="kr">{kr}</p>' if kr else "") + f'<div class="bd">{"".join(body)}</div></section>')


def toc(sections, t):
    return '<nav class="toc">' + "".join(f'<a href="#s{i}" style="--pc:{role(str(s.get("h2")))[1]}">{t(s.get("h2"))}</a>' for i, s in enumerate(sections)) + "</nav>"
