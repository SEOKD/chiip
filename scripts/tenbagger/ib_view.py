"""Analysis 리포트 'IB식 의사결정' 블록 — 밸류에이션 절 끝에 붙인다(ADR-056, 마스터 지시 2026-12-15 "IB 리서치 하우스의 접근 방식과 사고 논리,
의사결정 체제를 참조해 고도화하라. 지금 알고리즘보다 더 세분화해라")

① 유형과 배수 폭: 회사가 어떤 유형인지(archetype.classify)와 강세·약세 배수를 어디서 가져왔는지(archetype.band)
② 유형별 교차 점검: 목표 배수를 의심하는 점검들(archetype.cross_checks) — 신호 −1 약세 ~ +1 강세
③ 등급 네 축: 12개월 등급 · 확신도 · 위험 등급 · 단기 촉매(90일)
④ 6요인 세부 점수: 요인마다 점수·비중·근거(ib_rating.grade2)
실존 증권사 이름은 본문에 쓰지 않는다(방법의 출처는 ADR-056에).
"""

FACTOR_NAMES = {"relative": "① 상대 기대수익", "valuation": "② 밸류 교차", "narrative": "③ 내러티브", "volume": "④ 거래량·수급", "catalyst": "⑤ 촉매·확신", "risk": "⑥ 위험"}
TIER_NAMES = {"A": "A(낮음)", "B": "B(중간)", "C": "C(높음)", "S": "S(투기)"}


def _sg(x):
    return "—" if x is None else f"{x:+.2f}"


def blocks(v, ib, weights=None):
    """v = verdict, ib = verdict.ib_rating(grade2 결과 + 네 축). 세분화 재료가 없으면(옛 리포트) 빈 목록"""
    if not ib or ib.get("version") != 2:
        return []
    out = []
    band = ib.get("band") or {}
    head = f"**밸류에이션 유형: {ib.get('archetype_label') or '미확인'}.** {ib.get('archetype_why') or ''}."
    if band.get("why"):
        head += f" 강세·약세 배수 폭: {band['why']}."
    out.append({"type": "p", "text": head})
    ck = ib.get("checks") or []
    if ck or ib.get("checks_skipped"):
        rows = [[x["name"], x.get("value", ""), _sg(x.get("signal")), x.get("why", "")] for x in ck]
        rows += [[s.split(":")[0], "재료 없음", "—", s.split(":", 1)[1].strip() if ":" in s else s] for s in ib.get("checks_skipped") or []]
        out.append({"type": "table", "title": f"유형별 교차 점검 — {ib.get('archetype_label') or ''}(신호 −1 약세 ~ +1 강세)", "headers": ["점검", "값", "신호", "뜻"], "rows": rows})
    pm = ib.get("premium") or {}
    if pm.get("criteria"):   # 텐배거 프리미엄 자격(ADR-056 후속) — 동종 레인지·중앙값을 넘는 배수를 받을 자격
        mark = {True: "통과", False: "미달", None: "미확인"}
        names = {"growth": "C1 성장 우위(필수)", "roic": "C2 자본수익률", "moat": "C3 해자", "narrative": "C4 내러티브", "revisions": "C5 추정치 상향", "visibility": "C6 가시성", "guru": "C7 구루 교차"}
        rows = [[names.get(k, k), mark.get(x.get("ok")), x.get("why", "")] for k, x in pm["criteria"].items()]
        rows.append(["**자격 등급**", f"**{pm.get('tier', 0)}등급**", (pm.get("why_tier") or "") + (f" · 정당화 배수 {pm['justified']:.1f}배 — {pm.get('why_justified', '')}" if pm.get("justified") else f" · {pm.get('why_justified', '')}")])
        out.append({"type": "table", "title": "텐배거 프리미엄 자격 — 동종 레인지·중앙값을 넘는 배수를 받을 근거(등급만큼 상한을 열고 배수 괴리를 더 오래 인정한다)", "headers": ["근거", "판정", "숫자"], "rows": rows})
    caps = ib.get("caps") or []
    ax = [["12개월 등급", f"**{v.get('rating')}**", f"종합 점수 {ib.get('score', 0):+.2f}(6요인 가중)" + (" · 걸린 점검: " + "; ".join(caps) if caps else "")],
          ["확신도", ib.get("conviction") or "미확인", f"점수 {ib.get('conviction_score', 0):.2f} — " + " · ".join(f"{k} {x:.2f}" for k, x in (ib.get("conviction_parts_ko") or {}).items())],
          ["위험 등급", TIER_NAMES.get(ib.get("risk_tier"), ib.get("risk_tier") or "미확인"), " · ".join(ib.get("risk_tier_why") or [])],
          ["단기 촉매(90일)", ib.get("tactical") or "미확인", ib.get("tactical_why") or "12개월 등급과 따로 본다"]]
    out.append({"type": "table", "title": "등급 네 축 — 등급 하나로 끝내지 않는다", "headers": ["축", "판단", "근거"], "rows": ax})
    pf = ib.get("profile") or {}
    if pf.get("integrated") is not None:   # 요인 프로필(커버리지 대비 백분위) — 등급에 쓰지 않는 참고
        f = lambda x: "—" if x is None else f"{x:.0f}"
        out.append({"type": "table", "title": f"요인 프로필 — 커버리지 {pf.get('n')}곳 대비 백분위(배수는 높을수록 비쌈, 종합 = 평균(성장·수익률·100 − 배수))",
                    "headers": ["성장(다음 해 매출)", "자본수익률(ROIC)", f"배수({pf.get('multiple_name') or '—'})", "종합"],
                    "rows": [[f(pf.get("growth")), f(pf.get("returns")), f(pf.get("multiple")), f(pf.get("integrated"))]]})
    w = weights or {}
    fr = [[FACTOR_NAMES.get(k, k), f"{w.get(k, 0):.0%}" if w else "-", f"{x:+.2f}", (ib.get("why") or {}).get(k, "")] for k, x in (ib.get("factors") or {}).items()]
    v1 = ib.get("v1") or {}
    if v1:
        fr.append(["(참고) 세분화 전 계산", "", f"{v1.get('score', 0):+.2f}", f"옛 6요인 계산이면 {v1.get('rating')} — 성과 비교용 그림자, 등급에 쓰지 않는다"])
    out.append({"type": "table", "title": "6요인 세부 점수(−1 ~ +1)", "headers": ["요인", "비중", "점수", "근거"], "rows": fr})
    return out


CONV_KO = {"agree": "방법 일치", "variant": "변이 관점", "catalyst": "촉매 시점", "skew": "비대칭", "data": "재료 충실도", "debate": "토론 합의"}


def ko_parts(parts):
    return {CONV_KO.get(k, k): x for k, x in (parts or {}).items()}
