"""밸류에이션 유형(archetype) — 회사마다 같은 잣대로 재지 않는다
(마스터 지시 2026-12-15 "밸류에이션 모델링과 투자 아이디어 디벨롭 알고리즘을 고도화하라. IB 리서치 하우스의 접근 방식과 사고 논리,
의사결정 체제를 참조해 고도화하라. 지금 알고리즘보다 더 세분화해라", ADR-056)

IB 커버리지 애널리스트는 회사의 생애 단계(Damodaran 기업 생애 주기)와 사업 모델(경기순환·반복 매출·수주 잔고)에 따라
① 강세·약세 배수를 어디서 가져올지(자기 과거 범위·동종 사분위), ② 어떤 교차 점검으로 목표 배수를 의심할지를 다르게 고른다.
지금까지 엔진은 강세·약세 배수를 모든 종목에 ±25%로 두고, 교차 점검은 DCF 하나였다.

유형(primary) — 위에서부터 처음 맞는 것 하나:
  early      매출 전·적자 성장 — 다음 4개 분기 EPS·EBITDA가 모두 적자이거나 매출 전
  cyclical   경기순환 — 업종 목록(config/ib_framework.yaml archetype.cyclical_industries), drivers cyclical, 정상화 피어
  hyper      고성장 흑자 — 다음 해 매출 성장 ≥ hyper_growth
  recurring  반복 매출형 — 이미 반복 단계인 매출 비중 ≥ recurring_share
  backlog    수주 잔고형 — 잔고가 다음 회계연도 매출의 backlog_cover 이상
  growth     성숙 성장 — growth_min ≤ 성장 < hyper_growth
  mature     성숙 안정 — 0 ≤ 성장 < growth_min
  decline    역성장 — 성장 < 0(경기순환 아님)
깃발(flags)은 겹칠 수 있다(반복 매출 고성장주는 hyper이면서 recurring 깃발 — Rule of 40도 본다).
상수는 config/ib_framework.yaml(등록부 prm-ib-*, 사전값). 재료가 없는 점검은 빼고 이유를 남긴다 — 모르는 것을 0점으로 채우지 않는다.
"""
import functools
import math
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
LABELS = {"early": "매출 전·적자 성장", "cyclical": "경기순환", "hyper": "고성장 흑자", "recurring": "반복 매출형", "backlog": "수주 잔고형",
          "growth": "성숙 성장", "mature": "성숙 안정", "decline": "역성장"}


@functools.lru_cache(maxsize=1)
def cfg():
    return yaml.safe_load((ROOT / "config" / "ib_framework.yaml").read_text(encoding="utf-8")) or {}


def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def _clip(x, lo=-1.0, hi=1.0):
    return max(lo, min(hi, x))


def quantile(xs, q):
    """선형 보간 분위수(정렬하지 않은 목록 가능)"""
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * q
    i = int(math.floor(k))
    j = min(i + 1, len(xs) - 1)
    return xs[i] + (xs[j] - xs[i]) * (k - i)


def next_growth(dp):
    """다음 회계연도 매출 성장 — 컨센서스 FY0→FY1, 없으면 다음 4개 분기 ÷ 지난 12개월, 없으면 multiples_now.growth, 없으면 지난 12개월 성장"""
    cons = (dp or {}).get("consensus") or {}
    rev = cons.get("rev") or {}
    ks = sorted(rev)
    if len(ks) >= 2 and _f(rev[ks[0]]) and _f(rev[ks[1]]) and float(rev[ks[0]]) > 0:
        return float(rev[ks[1]]) / float(rev[ks[0]]) - 1, f"컨센서스 매출 {ks[0]}→{ks[1]}"
    ntm = ((dp or {}).get("forward") or {}).get("ntm") or {}
    if _f(ntm.get("revenue")) and _f(ntm.get("rev_ttm")) and float(ntm["rev_ttm"]) > 0:
        return float(ntm["revenue"]) / float(ntm["rev_ttm"]) - 1, "다음 4개 분기 매출 ÷ 지난 12개월"
    g = _f(((dp or {}).get("multiples_now") or {}).get("growth"))
    if g is not None:
        return g, "multiples_now.growth"
    g = _f(((dp or {}).get("financials") or {}).get("rev_growth_ttm"))
    if g is not None:
        return g, "지난 12개월 매출 성장(선행 재료 없음)"
    return None, "성장 재료 없음"


def _recurring_share(dp):
    rec = (dp or {}).get("recurring") or {}
    sh, yr = _f(rec.get("share")), _f(rec.get("years_to_recurring"))
    return sh if sh is not None and (yr is None or yr <= 1) else None


def _backlog_cover(dp):
    return _f(((dp or {}).get("backlog") or {}).get("coverage_next_fy"))


def classify(dp, co=None, c=None):
    """→ {key, label, flags, growth, why}. co(drivers)가 있으면 cyclical 정상화 피어도 본다"""
    c = (c or cfg()).get("archetype") or {}
    g, g_src = next_growth(dp)
    ntm = ((dp or {}).get("forward") or {}).get("ntm") or {}
    eps, ebitda = _f(ntm.get("eps")), _f(ntm.get("ebitda"))
    rev_ttm = _f(((dp or {}).get("financials") or {}).get("rev_ttm"))
    pre_rev = rev_ttm is not None and rev_ttm <= float(c.get("pre_revenue_max", 0.02)) and (dp or {}).get("unit", "B$") == "B$"
    loss = (eps is not None and eps <= 0) and (ebitda is None or ebitda <= 0)
    ind = str((dp or {}).get("industry") or "")
    cyc = ind in set(c.get("cyclical_industries") or []) or bool((dp or {}).get("cyclical"))
    if not cyc and co:
        try:
            import plus
            cyc = bool(plus.cyclical_spec(co))
        except Exception:
            pass
    rec = _recurring_share(dp)
    bk = _backlog_cover(dp)
    fin = (dp or {}).get("financials") or {}
    cap_t = _f(fin.get("capex_ttm"))
    asset_heavy = bool(cap_t is not None and rev_ttm and rev_ttm > 0 and cap_t / rev_ttm >= float(c.get("asset_heavy_capex", 0.10)))   # 설비투자 ÷ 매출 — 감가상각 ÷ EBITDA는 SBC로 GAAP 이익이 작은 소프트웨어를 설비 집약으로 잘못 읽었다
    flags = [k for k, on in (("loss", loss or pre_rev), ("cyclical", cyc), ("recurring", rec is not None and rec >= float(c.get("recurring_share", 0.5))),
                             ("backlog", bk is not None and bk >= float(c.get("backlog_cover", 0.5))), ("asset_heavy", asset_heavy)) if on]
    hyper, gmin = float(c.get("hyper_growth", 0.25)), float(c.get("growth_min", 0.08))
    if pre_rev or loss:
        key = "early"
    elif cyc:
        key = "cyclical"
    elif g is not None and g >= hyper:
        key = "hyper"
    elif "recurring" in flags:
        key = "recurring"
    elif "backlog" in flags:
        key = "backlog"
    elif g is None:
        key = "growth"   # 성장 재료가 없으면 가운데 유형(배수 폭·교차 점검이 극단으로 가지 않게)
    elif g >= gmin:
        key = "growth"
    elif g >= 0:
        key = "mature"
    else:
        key = "decline"
    why = [f"다음 해 매출 성장 {g:+.0%}({g_src})" if g is not None else g_src]
    if pre_rev:
        why.append("매출 전")
    elif loss:
        why.append("다음 4개 분기 EPS·EBITDA 적자")
    if cyc:
        why.append(f"경기순환({ind or 'drivers cyclical'})")
    if rec is not None:
        why.append(f"반복 매출 {rec:.0%}")
    if bk is not None:
        why.append(f"잔고 커버리지 {bk:.2f}")
    if asset_heavy:
        why.append(f"설비투자가 매출의 {cap_t / rev_ttm:.0%}")
    if g is None:
        why.append("성장 재료 없음 — 성숙 성장으로 본다")
    return {"key": key, "label": LABELS[key], "flags": flags, "growth": g, "why": " · ".join(why)}


def band(dp, sel, peers, arch, c=None):
    """강세·약세 배수 폭 — 자기 과거 범위(분위)와 동종 사분위의 비율을 로그 평균해 선정 배수에 곱한다.
    IB 관행: 강세·약세 배수는 그 종목이 실제로 거래된 범위(지난 사이클 고점·저점)와 동종 분포에서 가져온다 — 모든 종목 ±25%가 아니다.
    → {bear, base, bull, src, why}. 재료가 없으면 multiple_select.spread(±25%)로 돌아간다"""
    c = c or cfg()
    bc = c.get("band") or {}
    spec = {**(bc.get("default") or {}), **((bc.get("by_type") or {}).get(arch["key"]) or {})}
    fb = bc.get("fallback") or {"bear": -0.25, "bull": 0.25}
    key = sel.get("key")
    hist = [_f(x.get("value")) for x in (((dp or {}).get("history") or {}).get(key) or []) if _f(x.get("value")) and float(x["value"]) > 0]
    pv = [float(x[key]) for x in peers or [] if _f(x.get(key)) and float(x[key]) > 0]
    parts, why = {"lo": [], "hi": []}, []
    oq = spec.get("own_q") or [0.25, 0.75]
    if len(hist) >= int(bc.get("min_hist", 24)):
        h50 = quantile(hist, 0.5)
        lo, hi = quantile(hist, oq[0]), quantile(hist, oq[1])
        if h50 and lo and hi:
            parts["lo"].append((float(spec.get("w_own", 0.5)), lo / h50))
            parts["hi"].append((float(spec.get("w_own", 0.5)), hi / h50))
            why.append(f"자기 {len(hist)}개월 범위 {oq[0] * 100:.0f}·{oq[1] * 100:.0f}분위 {lo:.1f}·{hi:.1f}배(중앙 {h50:.1f}배)")
    pq = spec.get("peer_q") or [0.25, 0.75]
    if len(pv) >= int(bc.get("min_peers", 4)):
        p50 = quantile(pv, 0.5)
        lo, hi = quantile(pv, pq[0]), quantile(pv, pq[1])
        if p50 and lo and hi:
            w = 1.0 - float(spec.get("w_own", 0.5)) if parts["lo"] else 1.0
            parts["lo"].append((w, lo / p50))
            parts["hi"].append((w, hi / p50))
            why.append(f"동종 {len(pv)}곳 {pq[0] * 100:.0f}·{pq[1] * 100:.0f}분위 {lo:.1f}·{hi:.1f}배(중앙 {p50:.1f}배)")
    if not parts["lo"]:
        return {"bear": float(fb["bear"]), "base": 0.0, "bull": float(fb["bull"]), "src": "fallback",
                "why": f"자기 과거 배수 {len(hist)}개월·동종 {len(pv)}곳으로 범위를 잴 수 없어 ±{abs(float(fb['bull'])):.0%}(옛 일괄값)"}

    def mix(xs):
        t = sum(w for w, _ in xs)
        return math.exp(sum(w * math.log(r) for w, r in xs) / t)
    cb, cu = spec.get("clip_bear") or [-0.45, -0.10], spec.get("clip_bull") or [0.10, 0.45]
    bear_raw, bull_raw = mix(parts["lo"]) - 1, mix(parts["hi"]) - 1
    bear, bull = _clip(bear_raw, cb[0], cb[1]), _clip(bull_raw, cu[0], cu[1])
    clipped = " · 자른 값" if (abs(bear - bear_raw) > 1e-9 or abs(bull - bull_raw) > 1e-9) else ""
    return {"bear": round(bear, 4), "base": 0.0, "bull": round(bull, 4), "src": "range",
            "why": f"{LABELS[arch['key']]} — " + " · ".join(why) + f" → 약세 {bear:+.0%} · 강세 {bull:+.0%}(유형별 상하한 {cb[0]:+.0%}~{cb[1]:+.0%} · {cu[0]:+.0%}~{cu[1]:+.0%}{clipped})"}


def _fcf_ttm(dp):
    """지난 12개월 FCF 근사 = EBIT × (1 − 세율) + 감가상각 − 설비투자(운전자본 변화 없음 — 근사, 단위 = datapack unit)"""
    fin = (dp or {}).get("financials") or {}
    ebit, da, cap, tax = _f(fin.get("ebit_ttm")), _f(fin.get("da_ttm")), _f(fin.get("capex_ttm")), _f((dp or {}).get("tax"))
    if ebit is None or da is None or cap is None:
        return None
    return ebit * (1 - (tax if tax is not None else 0.21)) + da - cap


def _profit_margin(dp):
    """Rule of 40의 이익률 — 다음 4개 분기 EBITDA 이익률, 없으면 컨센서스 다음 해 영업이익률, 없으면 지난 12개월 FCF 근사 이익률.
    GAAP EBIT로 만든 FCF 근사는 SBC·선수금이 큰 소프트웨어에서 실제 FCF보다 크게 낮다(CRWD −5% vs 실제 20%대) — 마지막 대안으로만"""
    ntm = ((dp or {}).get("forward") or {}).get("ntm") or {}
    eb, rv = _f(ntm.get("ebitda")), _f(ntm.get("revenue"))
    if eb is not None and rv and rv > 0 and abs(eb / rv) < 1.5:
        return eb / rv, "다음 4개 분기 EBITDA 이익률"
    em = ((dp or {}).get("consensus") or {}).get("ebit_margin") or {}
    ks = sorted(em)
    if ks:
        v = _f(em[ks[1]] if len(ks) > 1 else em[ks[0]])
        if v is not None:
            return v, "다음 해 영업이익률(컨센서스)"
    fcf, rev = _fcf_ttm(dp), _f(((dp or {}).get("financials") or {}).get("rev_ttm"))
    if fcf is not None and rev:
        return fcf / rev, "FCF 근사 이익률"
    return None, None


def cross_checks(dp, arch, r=None, sel=None, c=None):
    """유형별 교차 점검 → [{key, name, value, signal(−1 약세 ~ +1 강세), why}]. 재료가 없는 점검은 빼고 skipped에 이유.
    r = v2 evaluate 결과(내포 기대·정상화 마진·WACC·시총), sel = select_multiple 결과(지금 배수)"""
    c = c or cfg()
    xc = c.get("cross_checks") or {}
    want = list((xc.get("by_type") or {}).get(arch["key"]) or [])
    for fl in arch.get("flags") or []:
        want += list((xc.get("by_flag") or {}).get(fl) or [])
    want = list(dict.fromkeys(want))
    out, skipped = [], []
    r = r or {}
    for k in want:
        try:
            x = _check(k, dp, arch, r, sel, xc)
        except Exception as exc:   # 점검 하나가 리포트 조립을 멈추지 않게
            x = {"skip": f"계산 실패 {type(exc).__name__}"}
        if x.get("skip"):
            skipped.append(f"{xc.get('names', {}).get(k, k)}: {x['skip']}")
        else:
            out.append({"key": k, "name": xc.get("names", {}).get(k, k), **x})
    return out, skipped


def _check(k, dp, arch, r, sel, xc):
    sc = xc.get("scale") or {}
    if k == "hist_pct":
        key = (sel or {}).get("key")
        now = _f(((sel or {}).get("now") or [None])[0])
        hist = [_f(x.get("value")) for x in (((dp or {}).get("history") or {}).get(key) or []) if _f(x.get("value"))]
        if not now or len(hist) < int(xc.get("min_hist", 24)):
            return {"skip": f"자기 과거 배수 {len(hist)}개월"}
        p = sum(1 for h in hist if h < now) / len(hist)
        return {"value": f"지금 {now:.1f}배 = 자기 {len(hist)}개월 범위의 {p * 100:.0f}분위", "signal": round(_clip((0.5 - p) * 2), 3),
                "why": "자기 과거 범위보다 싸면 +, 비싸면 −(경기순환주는 이익 정점에서 배수가 낮아 보여 이 점검 대신 사이클 위치를 본다)"}
    if k == "expectations":
        ip = (((r.get("upside") or {}).get("implied_pct")) or [None])
        ic = (r.get("upside") or {}).get("implied_cagr")
        if ip[0] is None or ic is None:
            return {"skip": "내포 성장 역산 불가"}
        return {"value": f"지금 주가가 요구하는 5년 매출 CAGR {ic:.0%} = 기저율 {ip[0]:.0f}분위({ip[2] if len(ip) > 2 else ''})",
                "signal": round(_clip((50 - ip[0]) / float(sc.get("expectations_pct", 40))), 3),
                "why": "가격에 든 기대가 같은 처지 기업의 실제 성장 분포에서 높을수록 −(기대 투자 — Mauboussin·Rappaport)"}
    if k == "cycle":
        nm, nm_src = _f((r.get("base") or {}).get("normal_margin")), "정상화 피어"
        if nm is None:   # 정상화 피어가 없는 경기순환주 — 자기 SEC 10-K 영업이익률 10년 평균(5년 이상일 때)
            try:
                import plus
                m, ys = plus.cycle_margin(str((dp or {}).get("ticker") or ""), 10)
                if m is not None and len(ys) >= 5:
                    nm, nm_src = m, f"자기 10-K {ys[0]}~{ys[-1]} 평균"
            except Exception:
                pass
        cons = (dp or {}).get("consensus") or {}
        em = cons.get("ebit_margin") or {}
        ks = sorted(em)
        cur = _f(em[ks[1]]) if len(ks) > 1 else (_f(em[ks[0]]) if ks else None)
        adj = ""
        if cur is not None and cons.get("margin_basis") == "non_gaap":   # 평균은 GAAP — 비GAAP 이익률은 SBC만큼 빼서 맞춘다(무형 상각 차이는 남는다)
            sbc = _f((dp or {}).get("sbc_pct_rev")) or 0.0
            cur, adj = cur - sbc, f"(비GAAP − SBC {sbc:.1%})"
        if nm is None or cur is None or nm <= 0:
            return {"skip": "정상화 이익률 또는 다음 해 이익률 없음"}
        pos = cur / nm - 1
        return {"value": f"다음 해 영업이익률 {cur:.1%}{adj} vs 한 사이클 평균 {nm:.1%}({nm_src}, {pos:+.0%})", "signal": round(_clip(-pos / float(sc.get("cycle_pos", 0.5))), 3),
                "why": "이익률이 사이클 평균보다 높을수록 이익 정점 쪽 — 낮은 배수가 싼 것이 아니다(경기순환주 관행: 정점 이익에는 낮은 배수, 저점 이익에는 높은 배수)"}
    if k == "rule40":
        g = arch.get("growth")
        m, src = _profit_margin(dp)
        if g is None or m is None:
            return {"skip": "성장·이익률 재료 없음"}
        r40 = g + m
        return {"value": f"Rule of 40 = 성장 {g:.0%} + {src} {m:.0%} = {r40 * 100:.0f}", "signal": round(_clip((r40 - 0.40) / float(sc.get("rule40", 0.20))), 3),
                "why": "반복 매출 소프트웨어 관행 — 40 이상이면 성장과 수익성의 균형이 좋다(이익률은 다음 4개 분기 EBITDA 이익률 → 다음 해 영업이익률 → FCF 근사 순)"}
    if k == "fcf_yield":
        fcf = _fcf_ttm(dp)
        mcap, nd = _f(r.get("mcap")), _f((r.get("market") or {}).get("net_debt"))
        wacc, gt = _f((r.get("coc") or {}).get("wacc")), _f(r.get("g_term"))
        if fcf is None or not mcap or nd is None or wacc is None or gt is None or mcap + nd <= 0:
            return {"skip": "FCF·기업가치·WACC 재료 없음"}
        fy, hurdle = fcf / (mcap + nd), wacc - gt
        return {"value": f"지난 12개월 FCF 수익률 {fy:.1%} vs 요구 {hurdle:.1%}(WACC − 영구성장)", "signal": round(_clip((fy - hurdle) / float(sc.get("fcf_yield", 0.03))), 3),
                "why": "성장이 멈춰도 지금 현금흐름이 자본비용을 버는가 — FCF는 근사(EBIT 세후 + 감가상각 − 설비투자)"}
    if k == "backlog_cover":
        bk = _backlog_cover(dp)
        if bk is None:
            return {"skip": "잔고 커버리지 없음"}
        return {"value": f"잔고 = 다음 회계연도 매출의 {bk:.0%}", "signal": round(_clip((bk - 0.6) / float(sc.get("backlog_cover", 0.4))), 3),
                "why": "수주 잔고형 — 다음 해 매출이 이미 계약으로 얼마나 덮였나"}
    if k == "growth_adj":
        try:
            import sys
            sys.path.insert(0, str(ROOT / "scripts" / "tenbagger"))
            import peg_view
            pg = peg_view.compute(dp)
        except Exception:
            pg = {}
        if pg.get("is_growth") and pg.get("peg") and pg.get("peer_median"):
            ratio = pg["peg"] / pg["peer_median"]
            return {"value": f"PEG {pg['peg']:.2f} vs 동종 중앙 {pg['peer_median']:.2f}", "signal": round(_clip(-math.log(ratio) / float(sc.get("growth_adj", 0.5))), 3),
                    "why": "성장으로 나눈 배수가 동종보다 낮으면 +"}
        mn = (dp or {}).get("multiples_now") or {}
        g = arch.get("growth")
        evs = _f(mn.get("ev_sales"))
        rows = [(_f(p.get("ev_sales")), _f(p.get("growth"))) for p in (dp or {}).get("peers") or []]
        rows = [a / (b * 100) for a, b in rows if a and b and b > 0.02]
        if evs and g and g > 0.02 and len(rows) >= 3:
            me, med = evs / (g * 100), quantile(rows, 0.5)
            return {"value": f"EV/매출 ÷ 성장 {me:.2f} vs 동종 중앙 {med:.2f}", "signal": round(_clip(-math.log(me / med) / float(sc.get("growth_adj", 0.5))), 3),
                    "why": "적자·고성장 — 성장으로 나눈 EV/매출이 동종보다 낮으면 +"}
        return {"skip": "성장 조정 배수 재료 없음"}
    return {"skip": "알 수 없는 점검"}


def blend(checks):
    """교차 점검 신호 평균(같은 비중) — 재료 있는 점검만"""
    xs = [x["signal"] for x in checks if x.get("signal") is not None]
    return (sum(xs) / len(xs)) if xs else None
