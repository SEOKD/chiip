"""Industry Report 논리 지도 — 화살표·도식만 따라 읽어도 투자 논리가 이해되게 (마스터 지시 2026-12-05
"Industry Report를 쭉 읽으면 굉장히 피로하다. 투자 논리가 화살표와 도식으로 전개되도록" → "조금 더 논리를 체계화하고 구체적으로 하라. IB 리서치 하우스들의 접근 방식을 참조하라").

구조(리서치 하우스 방법에서 가져온 것 — 형식만, 내용·도표는 가져오지 않는다):
  ① 결론(governing thought) — 피라미드 원칙(맨 위 한 문장, 그 아래 근거 기둥이 서로 겹치지 않고 빠짐없이 MECE)
  ② 근거 기둥 3개 — 셀사이드 산업 노트의 '투자 논리 기둥(thesis pillars)': 수요(얼마나 커지나) · 경쟁·이익(누가 가져가나) · 가격(얼마나 반영됐나)
     기둥마다 인과 사슬 2~4고리(동인 트리: 원인 → 결과, 고리마다 숫자 하나·증거 등급), 끝에 '시장 시각 ↔ 제 시각'(핵심 논쟁 Market vs Our view)
  ③ 가격 내포 기대(what's priced in) → 차이(variant perception) → 산업 판단 등급
  ④ 시나리오 가지(약세·기본·강세 확률 — 위험·보상 틀)
  ⑤ 촉매 시간표(signposts, 날짜·판가름 문턱) → 반증(이게 나오면 틀린 것)
datapack["logic"]["map"]:
  pillars [{title, claim, num, type, steps[{text, num, type, link}], market, mine}]   # 정확히 3개
  priced_in {text, num, source} · gap {text} · catalysts [{date, what, threshold}](2~4) · kill {text, date}
결론·등급·시나리오는 logic.bottom_line·ratings·logic.scenarios를 그대로 쓴다(두 번 적지 않는다).
"""
import html as H

TYPES = ("확정사실", "가이던스", "추정", "채널체크", "자체추론", "미확인")
BADGE = {"확정사실": "lf", "가이던스": "lg", "추정": "le", "채널체크": "le", "자체추론": "le", "미확인": "lu"}
LIM = {"title": 14, "claim": 34, "text": 34, "link": 14, "market": 40, "mine": 40, "num": 16}

CSS = """
.lm{margin:18px 0 26px;font-size:14px;line-height:1.45}
.lm .bx{border:1px solid var(--line);border-radius:10px;padding:9px 12px;background:var(--card)}
.lm .top{border:1.5px solid var(--fg);background:var(--bg);text-align:center;padding:12px 14px}
.lm .top .rt{display:inline-block;margin-top:6px;font-size:13px;font-weight:700}
.lm .lab{font-size:11.5px;color:var(--mut);letter-spacing:.02em;margin:0 0 3px}
.lm .nm{font-size:19px;font-weight:700;line-height:1.25;margin:2px 0}
.lm .bd{display:inline-block;font-size:10.5px;padding:0 6px;border-radius:6px;margin-left:5px;vertical-align:1px;border:1px solid}
.lm .lf{color:var(--d);border-color:var(--d)}.lm .lg{color:var(--c);border-color:var(--c)}.lm .le{color:var(--e);border-color:var(--e)}.lm .lu{color:var(--b);border-color:var(--b);border-style:dashed}
.lm .ar{text-align:center;color:var(--mut);font-size:11.5px;line-height:1.2;padding:3px 0}
.lm .ar b{display:block;font-size:16px;color:var(--fg);font-weight:400}
.lm .ar.dz b{color:var(--b)}
.lm .cols{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin-top:4px}
.lm .col{display:flex;flex-direction:column}
.lm .ph{border-top:3px solid var(--fg);background:var(--bg)}
.lm .vs{display:grid;grid-template-columns:minmax(0,1fr);gap:4px;margin-top:auto;padding-top:6px}
.lm .vs div{font-size:12.5px;border-left:3px solid var(--line);padding:2px 0 2px 8px}
.lm .vs .me{border-left-color:var(--fg)}
.lm .join{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));text-align:center;color:var(--mut);font-size:16px;margin:2px 0}
.lm .row3{display:grid;grid-template-columns:minmax(0,1fr) 28px minmax(0,1fr) 28px minmax(0,1fr);align-items:stretch}
.lm .row3 .ah{display:flex;align-items:center;justify-content:center;color:var(--mut)}
.lm .sc{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}
.lm .sc .bar{height:5px;border-radius:3px;background:var(--fg);margin:5px 0 4px}
.lm .tl{display:flex;flex-direction:column;gap:6px;border-left:2px solid var(--line);margin-left:6px;padding-left:12px}
.lm .tl div{position:relative}.lm .tl div:before{content:"";position:absolute;left:-18px;top:6px;width:10px;height:10px;border-radius:50%;background:var(--bg);border:2px solid var(--fg)}
.lm .kill{border:1.5px dashed var(--b);background:var(--bg)}
.lm .hd{font-size:12px;font-weight:700;margin:14px 0 6px;color:var(--mut)}
.lm .leg{font-size:11px;color:var(--mut);margin-top:8px}
@media (max-width:640px){.lm .cols,.lm .sc{grid-template-columns:minmax(0,1fr)}.lm .join{display:none}.lm .row3{grid-template-columns:minmax(0,1fr)}.lm .row3 .ah{transform:rotate(90deg);height:22px}}
"""


def gate(m):
    """논리 지도 관문 — 빠진 칸·긴 문구를 이름으로(비면 통과)"""
    bad = []
    if not m:
        return ["logic.map(논리 지도) 없음 — 2026-12-05부터 필수(scripts/industry/logic_map.py 맨 위)"]
    ps = m.get("pillars") or []
    if len(ps) != 3:
        bad.append(f"근거 기둥 {len(ps)}개 — 정확히 3개(수요·경쟁/이익·가격)")
    for i, p in enumerate(ps, 1):
        for k in ("title", "claim", "num", "type", "market", "mine"):
            if not p.get(k):
                bad.append(f"기둥 {i}: {k} 없음")
        st = p.get("steps") or []
        if not 2 <= len(st) <= 4:
            bad.append(f"기둥 {i}: 인과 고리 {len(st)}개 — 2~4개")
        for x in [p] + st:
            if x.get("type") and x["type"] not in TYPES:
                bad.append(f"기둥 {i}: 증거 등급 '{x['type']}' — {'/'.join(TYPES)}")
        for s in st:
            if not s.get("type"):
                bad.append(f"기둥 {i}: 고리 '{str(s.get('text'))[:12]}' 증거 등급 없음")
        for k, n in LIM.items():
            for x in [p] + st:
                v = str(x.get(k) or "")
                if len(v) > n:
                    bad.append(f"기둥 {i} {k} {len(v)}자 — {n}자 이내: {v[:16]}…")
    for k in ("priced_in", "gap", "kill"):
        if not (m.get(k) or {}).get("text"):
            bad.append(f"map.{k}.text 없음")
    if not (m.get("priced_in") or {}).get("source"):
        bad.append("map.priced_in.source(시장 기대 출처) 없음")
    cs = m.get("catalysts") or []
    if not 2 <= len(cs) <= 4 or any(not (c.get("date") and c.get("what") and c.get("threshold")) for c in cs):
        bad.append("map.catalysts 2~4개, 각 date·what·threshold")
    return bad


def payload(dp):
    """조립기 → 리포트 JSON에 옮길 몫(지도·결론·시나리오). 지도가 없으면 None"""
    L = dp.get("logic") or {}
    if not L.get("map"):
        return None
    return {"map": L["map"], "call": (L.get("bottom_line") or {}).get("call", ""), "scenarios": L.get("scenarios") or []}


def _e(s):
    return H.escape(str(s or ""))


def _badge(tp):
    return f'<span class="bd {BADGE.get(tp, "le")}">{_e(tp)}</span>' if tp else ""


def _arrow(link, dashed=False):
    return f'<div class="ar{" dz" if dashed else ""}"><b>{"⇣" if dashed else "↓"}</b>{_e(link)}</div>'


def render(m, call="", ratings=None, scenarios=None):
    """논리 지도 HTML 조각 — 렌더러(industry_html)가 Chiip View 자리에 넣는다"""
    if not m:
        return ""
    groups = {}   # 등급별로 묶고 사업군 이름은 ' — ' 앞 짧은 이름만(구성 종목은 본문 표에)
    for r in ratings or []:
        groups.setdefault(r.get("rating"), []).append(str(r.get("name") or "").split(" — ")[0])
    mean = {"Attractive": "유리", "In-Line": "중립", "Cautious": "신중"}
    rt = "<br>".join(f'{_e(k)}({mean.get(k, "")}) — {_e(" · ".join(v))}' for k, v in groups.items())
    out = [f'<style>{CSS}</style><div class="lm" role="figure" aria-label="투자 논리 지도">',
           f'<div class="bx top"><div class="lab">결론</div><div style="font-size:16px;font-weight:700">{_e(call)}</div>'
           + (f'<div class="rt">{rt}</div>' if rt else "") + "</div>",
           '<div class="join"><span>↙</span><span>↓</span><span>↘</span></div>',
           '<div class="hd" style="margin-top:2px">근거 기둥 — 원인에서 결과로 ↓</div><div class="cols">']
    for i, p in enumerate(m.get("pillars") or [], 1):
        c = [f'<div class="col"><div class="bx ph"><div class="lab">기둥 {i} · {_e(p.get("title"))}</div>'
             f'<div style="font-weight:700">{_e(p.get("claim"))}{_badge(p.get("type"))}</div><div class="nm">{_e(p.get("num"))}</div></div>']
        for s in p.get("steps") or []:
            c.append(_arrow(s.get("link"), s.get("type") == "미확인"))
            c.append(f'<div class="bx">{_e(s.get("text"))}{_badge(s.get("type"))}'
                     + (f'<div class="nm" style="font-size:16px">{_e(s.get("num"))}</div>' if s.get("num") else "") + "</div>")
        c.append(f'<div class="vs"><div><span class="lab">시장 시각</span><br>{_e(p.get("market"))}</div>'
                 f'<div class="me"><span class="lab">제 시각</span><br>{_e(p.get("mine"))}</div></div></div>')
        out.append("".join(c))
    out.append('</div><div class="join"><span>↘</span><span>↓</span><span>↙</span></div>')
    pi, gp = m.get("priced_in") or {}, m.get("gap") or {}
    out.append('<div class="row3">'
               f'<div class="bx"><div class="lab">가격에 들어간 기대</div>{_e(pi.get("text"))}<div class="nm" style="font-size:16px">{_e(pi.get("num"))}</div></div>'
               '<div class="ah">→</div>'
               f'<div class="bx"><div class="lab">차이(제 시각과 갈리는 곳)</div>{_e(gp.get("text"))}</div>'
               '<div class="ah">→</div>'
               f'<div class="bx top" style="text-align:left"><div class="lab">산업 판단</div>{rt or "—"}</div></div>')
    sc = [s for s in scenarios or [] if s.get("case")]
    if sc:
        out.append('<div class="hd">갈림길 — 시나리오 확률</div><div class="sc">' + "".join(
            f'<div class="bx"><div class="lab">{_e(s["case"])} · {round(float(s.get("p") or 0) * 100)}%</div>'
            f'<div class="bar" style="width:{max(4, round(float(s.get("p") or 0) * 100))}%"></div>{_e(s.get("assume"))}</div>' for s in sc) + "</div>")
    cs = sorted(m.get("catalysts") or [], key=lambda x: str(x.get("date")))
    if cs:
        out.append('<div class="hd">다음 확인 — 날짜순</div><div class="tl">' + "".join(
            f'<div><b>{_e(c["date"])}</b> {_e(c["what"])} <span style="color:var(--mut)">— 판가름: {_e(c["threshold"])}</span></div>' for c in cs) + "</div>")
    k = m.get("kill") or {}
    if k.get("text"):
        out.append(_arrow("이게 나오면 틀린 것", True)
                   + f'<div class="bx kill"><div class="lab">반증{(" · " + _e(k.get("date"))) if k.get("date") else ""}</div>{_e(k["text"])}</div>')
    out.append('<div class="leg">증거 등급: <span class="bd lf">확정사실</span><span class="bd lg">가이던스</span>'
               '<span class="bd le">추정·채널체크·자체추론</span><span class="bd lu">미확인</span> · 점선 화살표 = 확인되지 않은 연결</div></div>')
    return "".join(out)
