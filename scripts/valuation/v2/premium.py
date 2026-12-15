"""텐배거 프리미엄 자격 — 동종 레인지·중앙값을 벗어나는 목표 배수를 자격으로 인정한다
(마스터 지시 2026-12-15 "난 피어그룹 레인지든 중앙값이든 이를 벗어나는 멀티플을 부여받는 게 텐배거 종목으로서 자격이 있다는 생각이다.
내 생각을 더 세분화해 이미 반영한 시스템에 더 체계화하라", ADR-056 후속)

지금까지 select_multiple은 선정 배수를 동종 최저 ~ 동종 최고 × 1.15로 자르고 펀더멘털 가점을 ±20%로 묶었다 — 동종보다 빠르게 크고 더 잘 버는
회사도 동종 최고의 1.15배를 넘을 수 없었다. 여기서 '동종을 넘는 배수를 받을 자격'을 7가지 근거로 나눠 잰다:
  C1 성장 우위   다음 해 성장(매출 또는 EPS)이 동종 중앙보다 growth_gap 이상 높다 — 필수
  C2 자본수익률  ROIC ≥ roic_min이거나 동종 중앙 ROIC 위
  C3 해자        리포트 해자 판정 점수(근거 있는 항목) ≥ 좁은 해자
  C4 내러티브    단계 태동·확산·컨센서스이고 과밀 높음이 아니다(과밀·소멸·붕괴면 미달, 자격 등급 상한 1)
  C5 추정치 상향 90일 EPS 추정 수정이 +
  C6 가시성      반복 매출 또는 수주 잔고 커버리지 ≥ visibility_min
  C7 구루 교차   datapack guru 여섯 관점 통과 ≥ guru_min
자격 등급 0~3(통과 수와 필수 근거) → 동종 최고 위로 열어 주는 폭(headroom)과, 정당화 배수 쪽으로 끌어올리는 비중(pull).

반대 검증(마스터 가설도 같은 강도로 — CLAUDE.md): 동종을 넘는 배수 자체는 10배 주식의 원인이 아니라 결과일 수 있다. 멀티배거 표본에서 매수 시점
FCF/P·B/M(싼 쪽)이 가장 강한 변수였고 성장은 비유의였다(Yartseva 2025, config/tenbagger.yaml factors 원문 확인). 그래서 자격이 있어도
① 정당화 배수 = 성장 조정 동등선(동종 중앙 PEG × 자기 성장 × (1 + peg_tol)) 또는 신뢰할 수 있는 합리적 멀티플 75분위 — 이 위로는 주지 않는다
② 정당화 배수를 잴 수 없으면 옛 폭(동종 최고 × 1.15)만. 자격은 '목표 배수를 어디까지 허용하나'이지 '싸다'는 뜻이 아니다.
상수 config/ib_framework.yaml premium(등록부 prm-ib-premium, 사전값).
"""
import functools
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
NAMES = {"growth": "C1 성장 우위", "roic": "C2 자본수익률", "moat": "C3 해자", "narrative": "C4 내러티브", "revisions": "C5 추정치 상향",
         "visibility": "C6 가시성", "guru": "C7 구루 교차"}


@functools.lru_cache(maxsize=1)
def cfg():
    p = ROOT / "config" / "ib_framework.yaml"
    return ((yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("premium") or {}) if p.exists() else {}


def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def _med(xs):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def _g(pe1, pe2):
    pe1, pe2 = _f(pe1), _f(pe2)
    return pe1 / pe2 - 1 if pe1 and pe2 and pe1 > 0 and pe2 > 0 else None


def own_growth(dp, key):
    """다음 해 성장 — P/E 기준이면 EPS 성장(Fwd 1Y ÷ Fwd 2Y P/E 역산), 아니면 매출 성장"""
    mn = (dp or {}).get("multiples_now") or {}
    if str(key).startswith("pe"):
        g1, g2 = _g(mn.get("pe_fwd"), mn.get("pe_fwd2")), _g(mn.get("pe_fwd2"), mn.get("pe_fwd3"))
        if g1 is not None:   # 2년 평균 — 흑자 전환·일회성 반등의 한 해 급증이 정당화 배수를 부풀리지 않게
            g = (g1 + g2) / 2 if g2 is not None else g1
            cap = float(cfg().get("growth_cap", 0.40))
            return min(g, cap), ("2년 평균 EPS 성장(P/E 역산)" if g2 is not None else "다음 해 EPS 성장(P/E 역산)") + (f", {cap:.0%}에서 자름" if g > cap else "")
    import archetype
    g, src = archetype.next_growth(dp)
    return g, src


def peer_growth(peers, key):
    if str(key).startswith("pe"):
        gs = [_g(p.get("pe_fwd"), p.get("pe_fwd2")) for p in peers or []]
        gs = [x for x in gs if x is not None]
        if len(gs) >= 3:
            return _med(gs), "동종 다음 해 EPS 성장 중앙"
    gs = [_f(p.get("growth")) for p in peers or []]
    gs = [x for x in gs if x is not None]
    return (_med(gs), "동종 매출 성장 중앙") if len(gs) >= 3 else (None, "동종 성장 재료 없음")


def criteria(dp, key, peers, c=None):
    """→ {키: (판정 True/False/None, 설명)}"""
    c = c or cfg()
    out = {}
    g, gsrc = own_growth(dp, key)
    pg, psrc = peer_growth(peers, key)
    if g is None or pg is None:
        out["growth"] = (None, f"{gsrc} · {psrc}")
    else:
        out["growth"] = (g - pg >= float(c.get("growth_gap", 0.10)), f"{gsrc} {g:+.0%} vs {psrc} {pg:+.0%}")
    fin = (dp or {}).get("financials") or {}
    ebit, ic, tax = _f(fin.get("ebit_ttm")), _f(fin.get("invested_capital")), _f((dp or {}).get("tax"))
    roic = ebit * (1 - (tax if tax is not None else 0.21)) / ic if ebit is not None and ic and ic > 0 else None
    proic = _med([_f(p.get("roic")) for p in peers or []])
    if roic is None:
        out["roic"] = (None, "ROIC 재료 없음")
    else:
        ok = roic >= float(c.get("roic_min", 0.15)) or (proic is not None and roic > proic)
        out["roic"] = (ok, f"ROIC {roic:.0%}" + (f" vs 동종 중앙 {proic:.0%}" if proic is not None else ""))
    try:
        import plus
        ms = plus.moat_score(dp)
        out["moat"] = ((ms["score"] >= 1 / 3) if ms["n"] else None, f"{ms['label']}(근거 항목 {ms['n']}개)")
    except Exception:
        out["moat"] = (None, "해자 판정 없음")
    n = (dp or {}).get("narrative") or {}
    st, cr = n.get("stage"), n.get("crowding")
    out["narrative"] = ((st in ("태동", "확산", "컨센서스") and cr != "높음") if st else None, f"단계 {st or '미확인'}·과밀 {cr or '미확인'}")   # 컨센서스 = 이미 인정된 이야기(프리미엄의 근거), 과밀·소멸·붕괴는 미달
    r90 = ((dp or {}).get("consensus") or {}).get("revisions_90d") or {}
    xs = [_f(v) for k, v in r90.items() if str(k).startswith("eps") and _f(v) is not None]
    out["revisions"] = ((sum(xs) / len(xs) > 0) if xs else None, f"90일 EPS 추정 수정 {sum(xs) / len(xs):+.1%}" if xs else "추정 수정 재료 없음")
    rec, bk = (dp or {}).get("recurring") or {}, (dp or {}).get("backlog") or {}
    vis = max([v for v in (_f(rec.get("share")) if (_f(rec.get("years_to_recurring")) or 0) <= 1 else None, _f(bk.get("coverage_next_fy"))) if v is not None] or [None]) \
        if (rec or bk) else None
    out["visibility"] = ((vis >= float(c.get("visibility_min", 0.5))) if vis is not None else None, f"반복 매출·잔고 가시성 {vis:.2f}" if vis is not None else "가시성 재료 없음")
    views = ((dp or {}).get("guru") or {}).get("views") or {}
    if views:
        k = sum(1 for v in views.values() if (v or {}).get("verdict") == "pass")
        out["guru"] = (k >= int(c.get("guru_min", 4)), f"구루 여섯 관점 통과 {k}개")
    else:
        out["guru"] = (None, "구루 교차 점검 없음")
    return out


def tier(cr, c=None):
    """자격 등급 0~3 — 통과 수 + 필수 근거(C1 성장 우위, 등급 3은 C3 해자도). 과밀·소멸이면 상한 1"""
    c = c or cfg()
    passed = {k for k, (ok, _) in cr.items() if ok is True}
    if "growth" not in passed:
        return 0, "C1 성장 우위가 없어 자격 없음"
    need = c.get("tier_pass") or {3: 6, 2: 5, 1: 4}
    t = 0
    for lv in (3, 2, 1):
        if len(passed) >= int(need.get(lv, need.get(str(lv), 9))) and (lv < 3 or "moat" in passed):
            t = lv
            break
    if t > 1 and cr.get("narrative", (None,))[0] is False:
        t = 1
    return t, f"통과 {len(passed)}개({', '.join(NAMES[k].split(' ', 1)[0] for k in NAMES if k in passed)})"


def justified(dp, key, peers, rational, n_sent, c=None):
    """정당화 배수 — 성장 조정 동등선(동종 중앙 PEG × 자기 성장 × (1 + peg_tol))과 신뢰할 수 있는 합리적 멀티플 75분위(DCF) 중 낮은 값.
    PEG는 높은 성장이 오래 간다고 보는 함정이 있어(성장 지속은 약하다 — Base Rate Book, Chan·Karceski·Lakonishok 2003) DCF 쪽이 있으면 그것으로 누른다. → (배수, 설명)"""
    c = c or cfg()
    r75 = _f((rational or {}).get("p75")) if n_sent >= 4 else None
    j, why = _peg_parity(dp, key, peers, c)
    if j and r75:
        return (min(j, r75), why + f"과 합리적 멀티플 75분위 {r75:.1f}배 중 낮은 값") if r75 < j else (j, why + f"(합리적 멀티플 75분위 {r75:.1f}배보다 낮음)")
    if j:
        return j, why
    if r75:
        return r75, "합리적 멀티플 75분위"
    return None, "정당화 배수를 잴 재료 없음 — 옛 폭만"


def _peg_parity(dp, key, peers, c):
    g, _ = own_growth(dp, key)
    if g is not None:   # 성장 지속은 약하다 — 기저율 쪽으로 반 당긴다(Base Rate Book 1년 자기상관 0.30, 3년 0.17)
        w, a = float(c.get("growth_shrink", 0.5)), float(c.get("growth_anchor", 0.08))
        g = (1 - w) * g + w * a
    if str(key).startswith("pe") and g and g > 0.02:
        pegs = []
        for p in peers or []:
            pg = _g(p.get("pe_fwd"), p.get("pe_fwd2"))
            if pg and pg > 0.02 and _f(p.get("pe_fwd")):
                pegs.append(float(p["pe_fwd"]) / (pg * 100))
        if len(pegs) >= 3:
            j = _med(pegs) * g * 100 * (1 + float(c.get("peg_tol", 0.25)))
            return j, f"성장 조정 동등선 {j:.1f}배(동종 중앙 PEG {_med(pegs):.2f} × 기저율 쪽으로 당긴 성장 {g:.0%} × {1 + float(c.get('peg_tol', 0.25)):.2f})"
    return None, ""


def apply(raw, p50, high, over_peer, dp, key, peers, rational, n_sent, c=None):
    """→ (선정 배수, 표 행 또는 None, 세부). 자격 등급만큼 동종 최고 위를 열고, 정당화 배수 쪽으로 끌어올린다(정당화 배수 위로는 안 간다)"""
    c = c or cfg()
    base_upper = high * (1 + over_peer)
    cr = criteria(dp, key, peers, c)
    t, why_t = tier(cr, c)
    j, why_j = justified(dp, key, peers, rational, n_sent, c)
    jx = float(c.get("j_cap_x", 3.0))
    if j and p50 and j > p50 * jx:   # 정당화 배수도 동종 중앙의 3배(합리적 멀티플 경계 rational_band와 같은 값)를 넘지 않는다
        why_j += f", 동종 중앙 {p50:.1f}배의 {jx:g}배 {p50 * jx:.1f}배에서 자름"
        j = p50 * jx
    det = {"tier": t, "criteria": {k: {"ok": v[0], "why": v[1]} for k, v in cr.items()}, "justified": j, "why_tier": why_t, "why_justified": why_j}
    if t == 0 or not j:
        det["upper"] = base_upper
        return min(base_upper, raw), (["텐배거 프리미엄 자격", "+0%", f"자격 {t}등급 — {why_t}" + ("" if j else f" · {why_j}")] if t else None), det
    head = float((c.get("headroom") or {}).get(t, (c.get("headroom") or {}).get(str(t), 0.15)))
    pull = float((c.get("pull") or {}).get(t, (c.get("pull") or {}).get(str(t), 0.0)))
    upper = max(base_upper, min(high * (1 + head), j))
    v = raw * (j / raw) ** pull if j > raw else raw
    v = min(upper, v)
    det["upper"] = upper
    row = ["텐배거 프리미엄 자격", f"{(min(upper, v) / min(base_upper, raw) - 1):+.0%}",
           f"자격 {t}등급 — {why_t}. 상한을 동종 최고 {high:.1f}배의 {1 + over_peer:.2f}배에서 {upper:.1f}배로(동종 최고 × {1 + head:.2f}, 정당화 배수 {j:.1f}배 중 낮은 값 — {why_j}), "
           f"정당화 배수 쪽으로 {pull:.0%} 끌어올림. 자격은 목표 배수를 어디까지 허용하나이지 싸다는 뜻이 아니다"]
    return v, row, det
