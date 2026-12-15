"""멀티플 엔진 — 과거 레인지 → 동종 레인지 → 펀더멘털 내재 멀티플(ROIC·성장·이익률) → 할인·프리미엄 분해 → 합리적 멀티플
(마스터 지시 2026-10-29 "멀티플 산정은 과거 레인지 참조를 넘어 주요 동종업계 레인지를 비교하고, 멀티플 할인이 시장 예상대로 적용됐는지
파악하고, ROIC 등 핵심 실적 지표에 비례해 멀티플을 합리적으로 산정하라. 맥킨지 밸류에이션이나 최신 기법 논문을 참고").

멀티플 기준(마스터 지시 2026-10-30 "EV/매출 말고 Fwd 1Y P/E나 Fwd 1Y EV/EBITDA 등 이익 지표로. EPS가 주요 지표면 P/E, EBITDA가 주요 지표면 EV/EBITDA"):
  choose_basis가 회사마다 하나를 고른다 — EPS가 주요 지표면 Fwd 1Y P/E, EBITDA가 주요 지표면 Fwd 1Y EV/EBITDA. 선행 이익이 적자이거나 재료가 없을 때만 EV/매출(이유를 본문에 적는다).
  재료: 본보기 scripts/fiscal/templates/forward_multiples.js → adapter --forward-multiples → datapack multiples_now·forward·peers·history.
  세 분류(같은 날 마스터 지시 "Fwd 1Y, Fwd 2Y, Fwd 3Y로 세 분류로 나눠서 그림을 보여줘"): 다음 4개 분기 · 5~8번째 · 9~12번째 분기 이익 기준. 기준 키 pe_fwd·pe_fwd2·pe_fwd3(EV/EBITDA도 같다).
  시장÷내재는 EV끼리 재므로 세 분류가 같은 값을 쓰고, 분해·합리적 가치는 Fwd 1Y 기준으로 한 번만 적는다. 과거 레인지는 Fwd 1Y만 있다(2·3년 앞 추정 이력이 없다).

방법(knowledge/methods/multiples.md에 문헌·한계):
  1) 자기 과거 레인지 — datapack history.<기준>(날짜별) 분위.
  2) 동종 레인지 — 같은 기준의 25·50·75분위와 대상의 위치.
  3) 펀더멘털 내재 멀티플(McKinsey 가치 동인) — 회사마다 같은 WACC·계속가치 규칙(RONIC = WACC)으로 자기 성장 경로·이익률·
     자본 회전율(매출÷투하자본 = ROIC ÷ 세후 이익률)을 자본화한 EV. 동종은 '향후 12개월 이익률 유지 + 성장 감속', 대상은 v2 기본 시나리오.
     시장÷내재는 EV끼리 잰다(차입이 큰 동종에서 주주가치끼리 재면 배율이 폭주한다 — 2026-10-30 UCTT 재렌더링에서 확인). 내재 멀티플 = 시장 멀티플 ÷ 그 배율.
  4) 시장 ÷ 내재 = 섹터 심리 배율(동종 중앙값) — 시장이 펀더멘털 이상으로 얹어 주는 몫.
  5) 분해(Rhodes-Kropf·Robinson·Viswanathan 2005의 정신): ln(대상 시장 배수 ÷ 동종 중앙 시장 배수)
       = ln(대상 내재 ÷ 동종 중앙 내재)  [펀더멘털 차이로 정당한 할인·프리미엄]
       + ln(섹터 심리 배율)이 대상에 똑같이 적용됐다고 볼 때의 나머지 [기업 고유 — 시장이 따로 얹은 기대 또는 할인]
  6) 합리적 멀티플 = 대상 내재 × 동종 심리 배율(중앙, 25~75분위 범위) → 가치 ÷ 시가총액.
  7) ROIC 비례 표 — 정상 상태 EV/NOPAT = (1 − g/ROIC)/(WACC − g), EV/EBIT = 그 × (1 − 세율), EV/매출 = 그 × 세후 영업이익률.
"""
import math

import dcf
import scenarios

BASES = {"pe_fwd": "Fwd 1Y P/E", "ev_ebitda_fwd": "Fwd 1Y EV/EBITDA", "ev_sales": "EV/매출"}
HORIZONS = ((1, "Fwd 1Y"), (2, "Fwd 2Y"), (3, "Fwd 3Y"))
DA_SHARE = 0.5     # 선행 EBITDA에서 감가상각이 이 비중 이상이면 순이익이 설비 상각에 가려진다 → EBITDA가 주요 지표
MIN_PEERS = 3      # 동종 배수가 이보다 적으면 그 기준으로 비교하지 않는다


def main_metric(dp):
    """주요 지표 → ('eps'|'ebitda', 이유). datapack main_metric이 있으면 그대로(이유는 main_metric_why).
    규칙: 선행 EPS 적자 → EBITDA / 감가상각 비중 DA_SHARE 이상 → EBITDA / 회사가 EBITDA만 가이던스 → EBITDA / 그 밖 EPS"""
    if dp.get("main_metric"):
        return dp["main_metric"], dp.get("main_metric_why") or "회사가 실적의 기준으로 제시하는 지표"
    fw = dp.get("forward") or {}
    ntm, guided = fw.get("ntm") or {}, fw.get("guided") or {}
    eps, ebitda, ebit = ntm.get("eps"), ntm.get("ebitda"), ntm.get("ebit")
    if ebitda and ebitda > 0:
        if eps is not None and eps <= 0:
            return "ebitda", "향후 12개월 EPS가 적자라 EBITDA로 본다"
        if ebit is not None and 1 - ebit / ebitda >= DA_SHARE:
            return "ebitda", f"향후 12개월 EBITDA의 {1 - ebit / ebitda:.0%}가 감가상각이라 순이익이 설비 상각에 가려진다"
        if guided.get("ebitda") and not guided.get("eps"):
            return "ebitda", "회사가 EPS가 아니라 EBITDA로 가이던스를 낸다"
    parts = (["회사가 EPS로 가이던스를 내고"] if guided.get("eps") else []) + ([f"향후 12개월 EBITDA 중 감가상각이 {1 - ebit / ebitda:.0%}뿐이라"] if ebitda and ebit is not None else [])
    return "eps", (" ".join(parts) + " 순이익이 실적을 가장 잘 나타낸다") if parts else "EPS를 주요 지표로 본다"


def horizon_key(basis, h):
    return basis if h == 1 else f"{basis}{h}"


def horizon_views(dp, basis, peers, sentiment, ratio_t, history):
    """Fwd 1Y·2Y·3Y 그림 재료 — 대상 배수와 동종 MIN_PEERS곳이 있는 분류만. 내재 = 시장 배수 ÷ 시장÷내재(EV끼리, 세 분류 공통)"""
    if basis == "ev_sales" or not ratio_t:
        return []
    now, name, out = dp.get("multiples_now") or {}, BASES[basis].split(" ", 2)[2], []
    for h, head in HORIZONS:
        k = horizon_key(basis, h)
        acts = [x[k] for x in peers if (x.get(k) or 0) > 0]
        if (now.get(k) or 0) <= 0 or len(acts) < MIN_PEERS:
            continue
        tw = now[k] / ratio_t
        out.append({"h": h, "key": k, "label": f"{head} {name}", "current": now[k], "target_warranted": tw, "history": history if h == 1 else None,
                    "peer_range": {q: pct(acts, v) for q, v in (("p25", 0.25), ("p50", 0.5), ("p75", 0.75))},
                    "rational": {q: tw * sentiment[q] for q in ("p25", "p50", "p75") if sentiment.get(q)}})
    return out


def choose_basis(dp):
    """(기준 키, 이유). 주요 지표의 배수 → 다른 이익 배수 → EV/매출 순. 대상 배수와 동종 MIN_PEERS곳이 있어야 쓴다"""
    metric, why = main_metric(dp)
    now, peers = dp.get("multiples_now") or {}, dp.get("peers") or []
    for k in ("pe_fwd", "ev_ebitda_fwd") if metric == "eps" else ("ev_ebitda_fwd", "pe_fwd"):
        if (now.get(k) or 0) > 0 and sum(1 for p in peers if (p.get(k) or 0) > 0) >= MIN_PEERS:
            return k, why
    return "ev_sales", "선행 이익 배수를 쓸 재료가 없어 EV/매출로 본다"



OUTLIER = {"pe_fwd": 100.0, "ev_ebitda_fwd": 60.0, "ev_sales": 40.0}   # 이 위의 배수는 이익이 0 가까운 동종이라 비교에서 뺀다(ADR-041)
OUTLIER_BAND = 3.0   # 기준별 동종 중앙값의 1/3~3배 밖도 뺀다(ADR-041 — FWONK MSGS 369.9배가 p75를 73.3배로 끌었다)


def trim_peers(peers):
    """동종 배수 이상치를 비운다(행은 남긴다) → (정리된 동종, 뺀 목록). 기준 키마다 따로 — 1·2·3년 뒤 배수 모두"""
    keys = sorted({k for p in peers for k in p if k.split("2")[0].split("3")[0] in OUTLIER and isinstance(p.get(k), (int, float))})
    out, cut = [dict(p) for p in peers], []
    for k in keys:
        base = k.rstrip("23")
        vals = [p[k] for p in out if isinstance(p.get(k), (int, float)) and p[k] > 0]
        if len(vals) < 3:
            continue
        med = pct(vals, 0.5)
        for p in out:
            v = p.get(k)
            if isinstance(v, (int, float)) and v > 0 and (v > OUTLIER[base] or v > med * OUTLIER_BAND or v < med / OUTLIER_BAND):
                cut.append(f"{p.get('ticker')} {k} {v:.1f}")
                p[k] = None
    return out, cut


def refresh_now(dp, price, ev):
    """'지금' 배수를 엔진 가격으로 다시 잰다(ADR-041 — Fiscal 스냅숏 배수와 오늘 가격이 섞여 내재 배수가 그만큼 치우쳤다: DELL 0.77배 등).
    P/E = 가격 ÷ 선행 EPS(1·2·3년), EV/EBITDA = (시총 + 순차입) ÷ 선행 EBITDA(B$ 단위 종목만). 10% 넘게 다르면 바꾸고 기록"""
    now = dict(dp.get("multiples_now") or {})
    fw = dp.get("forward") or {}
    hz = {"1": fw.get("ntm") or {}, **(fw.get("horizons") or {})}
    notes = []
    for h, x in hz.items():
        suf = "" if h == "1" else h
        cand = {}
        if price and (x.get("eps") or 0) > 0:
            cand["pe_fwd" + suf] = price / x["eps"]
        if ev and (x.get("ebitda") or 0) > 0 and dp.get("unit", "B$") == "B$":
            cand["ev_ebitda_fwd" + suf] = ev / (x["ebitda"] / 1e9)
        for k, v in cand.items():
            old = now.get(k)
            if old and old > 0 and abs(math.log(v / old)) > 0.10:
                notes.append(f"{k} {old:.1f} → {v:.1f}")
                now[k] = round(v, 2)
    return now, notes


def pct(xs, q):
    xs = sorted(x for x in xs if x is not None)
    if not xs:
        return None
    k = (len(xs) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def peer_fundamentals(p, tax=0.21):
    """동종 1곳 → (ROIC 영업권 포함, ROIC 영업권 제외, 매출÷투하자본(영업권 제외), 투하자본(영업권 제외)).
    투하자본 = 자기자본(시가총액 ÷ PBR) + 차입 − 현금. 맥킨지: 영업권 포함 ROIC는 인수 대가까지 낸 주주의 수익률, 영업권 제외 ROIC가
    사업 자체의 경제성이자 새 투자 수익률(RONIC)의 근거 — 2026-10-29 CBRS 점검에서 AMD(자일링스)·MRVL(인파이) 영업권 때문에 내재 멀티플이 음수가 됐다"""
    eq = p["mcap"] / p["pb"] if p.get("pb") else None
    ic = (eq or 0) + (p.get("debt") or 0) - (p.get("cash") or 0) if eq else None
    if not ic or ic <= 0:
        return None, None, None, ic
    ic_ex = ic - (p.get("goodwill") or 0) - (p.get("intangibles") or 0)
    nopat = p["rev"] * p["ebit_margin"] * (1 - tax)
    if ic_ex <= 0:
        ic_ex = None
    return nopat / ic, (nopat / ic_ex if ic_ex else None), (p["rev"] / ic_ex if ic_ex else p["rev"] / ic), (ic_ex or ic)


def warranted_ev_sales(rev, growth, margin, s2c, ic, wacc, g_term, tax=0.21, years=10):
    """같은 엔진(dcf.value)으로 '현재 수익성 유지 + 성장 감속' 기업을 자본화한 EV ÷ 매출. 이익률이 0 이하이면 None"""
    if margin <= 0 or not s2c:
        return None
    d = {"rev0": rev, "growth": scenarios.growth_path({"start": growth, "end": g_term, "decay": 0.45 if growth > 0.5 else 0.7}, years),
         "margin": [margin] * years, "tax": tax, "s2c": s2c, "ic0": ic, "wacc": wacc, "g_term": g_term, "net_debt": 0.0, "shares": 1.0}
    return dcf.value(d)["ev"] / rev


def steady_state_table(wacc, g, tax=0.21, roics=(0.10, 0.15, 0.20, 0.30, 0.50), margins=(0.15, 0.22, 0.30, 0.40)):
    """McKinsey 핵심 가치 동인 공식 — 정상 상태 EV/NOPAT(다음 해)와 EV/매출"""
    rows = []
    for r in roics:
        ev_nopat = (1 - g / r) / (wacc - g)
        rows.append({"roic": r, "ev_nopat": ev_nopat, "ev_ebit": ev_nopat * (1 - tax), "ev_sales": {m: ev_nopat * m * (1 - tax) for m in margins}})
    return rows


def analyze(dp, base_drivers, mcap, wacc, g_term, dcf_ok=True):
    """datapack + v2 기본 시나리오 → 멀티플 분석 dict. dcf_ok False면(DCF 신뢰 점검 '산정 불가', ADR-039) DCF 내재 배수·합리적 멀티플을 내지 않는다
    — 적자 지속 종목의 DCF로 만든 '합리적 멀티플'이 멀티플 선정(펀더멘털 조정)에 들어가던 문제"""
    tax = dp.get("tax", 0.21)
    fin = dp.get("financials") or {}
    # 시장 EV도 DCF EV와 같은 순차입(리스 포함, run.load_company → leases.apply)으로 — 리스를 한쪽만 넣으면 내재 배수가 부풀었다(2026-11-14 점검: LTH 0.26배 시총)
    net_debt = base_drivers.get("net_debt") if base_drivers.get("net_debt") is not None else (dp["profile"].get("debt") or 0) - (dp["profile"].get("cash") or 0)
    ev = mcap + net_debt
    rev = fin.get("rev_ttm")
    peers_in, trimmed = trim_peers(dp.get("peers") or [])
    now_fix, now_notes = refresh_now(dp, mcap / base_drivers["shares"] if base_drivers.get("shares") else None, ev)
    dp = {**dp, "peers": peers_in, "multiples_now": now_fix}   # 이 함수 안에서만 — 원본 datapack은 그대로
    basis, why = choose_basis(dp)
    cur = (ev / rev if rev else None) if basis == "ev_sales" else dp["multiples_now"][basis]
    peers = []
    for p in dp.get("peers") or []:
        if p.get(basis) is None or p[basis] <= 0:
            continue
        if not all(p.get(k) is not None for k in ("rev", "ebit_margin", "mcap", "pb", "growth")):   # 펀더멘털이 없는 동종(자본잠식 등)도 시장 레인지에는 남기고 심리 배율에서만 뺀다(2026-11-14 점검: LTH 8곳 → 4곳)
            peers.append({**p, "market": p[basis], "roic": None, "roic_ex": None, "s2c": None, "warranted": None, "ratio": None})
            continue
        if basis != "ev_sales" and p.get("ntm_ebit_margin") is not None:   # 선행 멀티플은 선행 이익률·성장으로 잰다(GAAP 후행 이익률이면 내재가 낮게 나온다)
            p = {**p, "ebit_margin": p["ntm_ebit_margin"], "growth": p["ntm_growth"] if p.get("ntm_growth") is not None else p["growth"]}
        roic, roic_ex, s2c, ic = peer_fundamentals(p, tax)
        w = warranted_ev_sales(p["rev"], p["growth"], p["ebit_margin"], s2c, ic, wacc, g_term, tax) if roic is not None else None
        ratio = None
        if w and w > 0:   # 이익률·ROIC가 음수면 내재 멀티플을 정의할 수 없다 — 심리 배율에서 뺀다
            ratio = (p["mcap"] + (p.get("debt") or 0) - (p.get("cash") or 0)) / (w * p["rev"]) if basis != "ev_sales" else p[basis] / w
        peers.append({**p, "market": p[basis], "roic": roic, "roic_ex": roic_ex, "s2c": s2c, "warranted": p[basis] / ratio if ratio else None, "ratio": ratio})
    # 해자를 뺀 DCF(RONIC = WACC)로 잰다 — 동종 내재 배수(warranted_ev_sales)도 RONIC = WACC라 같은 기준이고, 해자는 select_multiple의 해자 프리미엄으로
    # 한 번만 들어간다. DCF에 해자 RONIC을 넣은 뒤로 펀더멘털 조정(합리적 멀티플)에 해자가 두 번 들어가는 것을 막는다(ADR-040)
    ev_dcf = dcf.value(dict(base_drivers, ronic=None, ronic_cap=False))["ev"]
    # 대상 내재 = 시장 멀티플 ÷ (시장 값 ÷ v2 기본 시나리오 값). P/E는 지분끼리(시총 ÷ DCF 지분가치), EV 배수는 EV끼리 — P/E에 EV 비율을 쓰면 차입이 큰 종목에서 틀린다(2026-11-14 점검)
    eq_dcf = ev_dcf - net_debt
    mkt_ratio = (mcap / eq_dcf if eq_dcf > 0 else None) if basis == "pe_fwd" else (ev / ev_dcf if ev_dcf > 0 else None)
    if not dcf_ok:
        mkt_ratio = None
    tw = cur / mkt_ratio if cur and mkt_ratio else None
    ratios = [x["ratio"] for x in peers if x["ratio"]]
    acts, warrs = [x["market"] for x in peers], [x["warranted"] for x in peers if x["warranted"]]
    med_act, med_w, med_r = pct(acts, 0.5), pct(warrs, 0.5), pct(ratios, 0.5)
    out = {"basis": basis, "label": BASES[basis], "why": why, "tax": tax, "current": cur, "ev": ev, "rev": rev, "peers": peers, "target_warranted": tw,
           "trimmed": trimmed, "now_refreshed": now_notes,
           "peer_range": {"p25": pct(acts, 0.25), "p50": med_act, "p75": pct(acts, 0.75)},
           "sentiment": {"p25": pct(ratios, 0.25), "p50": med_r, "p75": pct(ratios, 0.75), "n": len(ratios)},
           "steady": steady_state_table(wacc, g_term, tax)}
    hist = [h["value"] for h in ((dp.get("history") or {}).get(basis) or []) if h.get("value")]
    if hist:
        out["history"] = {"p10": pct(hist, 0.1), "p50": pct(hist, 0.5), "p90": pct(hist, 0.9), "n": len(hist),
                          "basis": (dp.get("history") or {}).get("basis", "")}
    out["horizons"] = horizon_views(dp, basis, peers, out["sentiment"], mkt_ratio, out.get("history"))
    out["ext"] = max((((dp.get("forward") or {}).get("horizons") or {}).get(str(h["h"])) or {}).get("ext") or 0 for h in out["horizons"]) if out["horizons"] else 0
    if cur and med_act and tw and med_w and med_r and tw > 0:
        total = math.log(cur / med_act)
        firm = math.log((cur / tw) / med_r)            # 대상의 시장÷내재 배율이 동종 중앙보다 얼마나 높은가(기업 고유)
        out["decomp"] = {"total": total, "fundamental": total - firm, "firm": firm,   # 두 몫의 곱 = 전체(정확히 맞아떨어짐)
                         "fund_only": math.log(tw / med_w)}                         # 참고: 심리를 빼고 펀더멘털만 비교
        out["rational"] = {k: tw * out["sentiment"][k] for k in ("p25", "p50", "p75") if out["sentiment"][k]}
        out["rational_value_x"] = {k: (eq_dcf * out["sentiment"][k] if basis == "pe_fwd" else ev_dcf * out["sentiment"][k] - net_debt) / mcap for k in out["rational"]}
    # 정상 상태(5년차) 멀티플을 지금으로 할인한 교차 확인 — 5년차 이익률·ROIC는 v2 기본 시나리오에서
    rows, _ = dcf.project(base_drivers)
    if len(rows) >= 6 and rows[5]["roic"] and rows[5]["roic"] > g_term:
        r5, m5, rev5 = rows[5]["roic"], rows[4]["margin"], rows[4]["rev"]
        evn = (1 - g_term / r5) / (wacc - g_term)
        ev5 = evn * rows[5]["nopat"]
        pv_mid = sum(x["fcff"] / (1 + wacc) ** x["t"] for x in rows[:5])
        out["forward"] = {"roic5": r5, "margin5": m5, "ev_nopat": evn, "ev_sales5": ev5 / rev5,
                          "value_x": (ev5 / (1 + wacc) ** 5 + pv_mid - net_debt) / mcap}
    if len([x for x in peers if x["warranted"]]) >= 3:
        pts = [(x["warranted"], x["market"]) for x in peers if x["warranted"]]
        n = len(pts)
        mx, my = sum(a for a, _ in pts) / n, sum(b for _, b in pts) / n
        sxx = sum((a - mx) ** 2 for a, _ in pts) or 1e-9
        b = sum((a - mx) * (c - my) for a, c in pts) / sxx
        a0 = my - b * mx
        ss_res = sum((c - (a0 + b * a)) ** 2 for a, c in pts)
        ss_tot = sum((c - my) ** 2 for _, c in pts) or 1e-9
        out["regression"] = {"a": a0, "b": b, "r2": 1 - ss_res / ss_tot, "n": n, "implied": (a0 + b * tw) if tw else None}
    return out


def recurring_premium(dp, cfg):
    """반복 매출 프리미엄(마스터 지시 2026-11-04 "User base·Installation base에 따른 Recurring Revenue가 있는지 파악해 멀티플 프리미엄 요인으로,
    반복 매출 단계까지 걸리는 시간도 반영"). 이익의 지속성이 높을수록 같은 이익에 더 높은 배수가 붙는다(Kormendi & Lipe 1987 이익 지속성↔반응 계수).
    datapack recurring = {"share": 반복 매출 비중 0~1, "peer_share": 동종 중앙 비중(없으면 cfg 기본), "kind": 구독|소모품|서비스·유지보수|사용량,
                          "base": "설치·사용자 기반 설명", "base_growth": 기반 성장률, "retention": 순매출 유지율(NRR·갱신율, 1.0=100%),
                          "years_to_recurring": 첫 판매 뒤 반복 매출이 본격화하기까지 남은 햇수(이미 반복 단계면 0), "source": "…"}
    프리미엄 = (비중 − 동종 비중) × per_share × 유지율 계수 × 시간 할인(반감기 halflife년) ± 기반 성장 가산, ±cap"""
    r = dp.get("recurring") or {}
    c = cfg.get("recurring") or {}
    if r.get("share") is None or not c:
        return 0.0, "재료 없음"
    gap = float(r["share"]) - float(r.get("peer_share", c["peer_share_default"]))
    ret = r.get("retention")
    q = 1.0 if ret is None else max(c["retention_floor"], min(c["retention_cap"], 1 + c["retention_slope"] * (float(ret) - 1)))
    yrs = max(0.0, float(r.get("years_to_recurring") or 0))
    t = 0.5 ** (yrs / c["halflife_years"])
    g = c["base_growth_slope"] * max(-0.1, min(0.3, float(r.get("base_growth") or 0))) if gap > 0 else 0.0
    v = max(-c["cap"], min(c["cap"], gap * c["per_share"] * q * t + g * t))
    why = (f"반복 매출 {float(r['share']):.0%}(동종 {float(r.get('peer_share', c['peer_share_default'])):.0%}) · {r.get('kind') or '유형 미확인'}"
           + (f" · 유지율 {float(ret):.0%}" if ret is not None else "") + (f" · 반복 단계까지 {yrs:g}년(할인 ×{t:.2f})" if yrs else " · 이미 반복 단계")
           + (f" · 기반 {r['base']}" if r.get("base") else ""))
    return v, why


def backlog_premium(dp, cfg):
    """수주 전환·가시성 프리미엄(마스터 지시 2026-11-04 "수주 기반이면 수주를 얼마나 빨리 매출로 전환하는지, 미래 수주 가시성이 얼마나 뚜렷한지 —
    book-to-bill·RPO·ACV 참조"). 수주잔고는 미래 이익을 예측하는데 시장이 덜 반영한다(Rajgopal, Shevlin & Venkatachalam 2003, RAST 8).
    datapack backlog = {"conversion_months": 수주→매출 평균 개월(잔고 ÷ 월매출 또는 회사 공시), "peer_conversion_months": 동종(없으면 cfg 기본),
                        "coverage_next_fy": 잔고 중 다음 회계연도 매출로 인식될 몫 ÷ 다음 연도 매출 추정(0~1+), "book_to_bill": 최근 4분기 수주÷매출,
                        "rpo_12m_share": RPO 중 12개월 안 인식 비중(ASC 606 주석), "rpo_growth": RPO(또는 ACV) 성장률, "revenue_growth": 매출 성장률,
                        "cancel_rate": 취소·조정 비율, "top_customer_share": 최대 고객 비중, "source": "…"}
    전환 프리미엄 = conv_slope × (1 − 개월/동종 개월), ±conv_cap. 가시성 = 항목별 0~1 점수의 평균(있는 것만) − 감점 → (가시성 − 0.5) × 2 × vis_cap"""
    b = dp.get("backlog") or {}
    c = cfg.get("backlog") or {}
    if not b or not c:
        return 0.0, 0.0, "재료 없음"
    conv = 0.0
    if b.get("conversion_months"):
        pm = float(b.get("peer_conversion_months") or c["peer_conversion_months_default"])
        conv = max(-c["conv_cap"], min(c["conv_cap"], c["conv_slope"] * (1 - float(b["conversion_months"]) / pm)))
    lin = lambda x, lo, hi: max(0.0, min(1.0, (x - lo) / (hi - lo)))
    parts = {}
    if b.get("coverage_next_fy") is not None:
        parts["잔고 커버리지"] = lin(float(b["coverage_next_fy"]), *c["coverage_range"])
    if b.get("book_to_bill") is not None:
        parts["book-to-bill"] = lin(float(b["book_to_bill"]), *c["btb_range"])
    if b.get("rpo_12m_share") is not None:
        parts["RPO 12개월"] = lin(float(b["rpo_12m_share"]), *c["rpo12_range"])
    if b.get("rpo_growth") is not None:
        parts["RPO·ACV 성장 − 매출 성장"] = lin(float(b["rpo_growth"]) - float(b.get("revenue_growth") or 0), *c["rpo_vs_rev_range"])
    if not parts:
        return conv, 0.0, "가시성 재료 없음"
    vis = sum(parts.values()) / len(parts)
    pen = c["cancel_penalty"] * float(b.get("cancel_rate") or 0) + c["concentration_penalty"] * max(0.0, float(b.get("top_customer_share") or 0) - c["concentration_free"])
    vis = max(0.0, vis - pen)
    vprem = max(-c["vis_cap"], min(c["vis_cap"], (vis - 0.5) * 2 * c["vis_cap"]))
    why = " · ".join(f"{k} {v:.2f}" for k, v in parts.items()) + f" → 가시성 {vis:.2f}" + (f"(감점 {pen:.2f})" if pen else "") \
        + (f" · 전환 {float(b['conversion_months']):g}개월(동종 {float(b.get('peer_conversion_months') or c['peer_conversion_months_default']):g})" if b.get("conversion_months") else "")
    return conv, vprem, why


def select_multiple(m, dp, cfg):
    """IB식 목표 멀티플 선정(마스터 지시 2026-10-31 "피어그룹 레인지를 참조하고 해당 종목의 내러티브와 구조적 기업 체질 변화 등을 정량적으로 반영해 합리적인 수준으로").
    동종 중앙값에서 출발 → 펀더멘털 프리미엄(합리적 멀티플과의 차이, 절반만 인정) → 해자 → 내러티브 단계 → 사이클·실행 판단 → 동종 레인지 안으로.
    상수는 config/tenbagger.yaml multiple_select(등록부 prm-tb-mult-*). 판단 조정은 모델이 이유와 함께 datapack multiple_view에 쓴다"""
    views = m.get("horizons") or []
    v = next((h for h in views if h["h"] == 1), None)
    if not v:
        raise ValueError("Fwd 1Y 멀티플 재료가 없다")
    acts = [x[v["key"]] for x in m["peers"] if (x.get(v["key"]) or 0) > 0]
    p50, low, high = v["peer_range"]["p50"], min(acts), max(acts)
    clip = lambda x, c: max(-c, min(c, x))
    pct = lambda x: f"{x:+.0%}"
    rational = (v.get("rational") or {}).get("p50")
    n_sent = (m.get("sentiment") or {}).get("n") or 0
    # 심리 배율 표본 4곳 미만이면 재료 불신(ADR-041). 합리적/중앙값이 1/3~3배 밖이면 예전엔 0으로 껐다 — DCF가 좋아질수록 목표가가 내려가는
    # 불연속(2026-12-15 STRL +20% → 0, ADR-056)이라 마스터 지시 "고쳐"로 경계에서 자른다(rational_band). tanh라 경계에서 상한 근처로 포화한다
    band_r = float(cfg.get("rational_band", 3.0))
    ok_r = bool(rational) and n_sent >= 4
    r_ratio = max(1 / band_r, min(band_r, rational / p50)) if ok_r else None
    fund = cfg["fund_cap"] * math.tanh(cfg["fund_weight"] * math.log(r_ratio) / cfg["fund_cap"]) if ok_r else 0.0
    items = (dp.get("moat") or {}).get("items") or []
    import plus   # 같은 뜻 다른 표기(중간·약점·약화 중)를 점수표 이름으로 — DCF 해자 점수와 같은 규칙(ADR-040)
    moat_raw = sum(cfg["moat_points"].get(plus.verdict(x), 0) for x in items)
    moat = clip(moat_raw - cfg.get("moat_baseline", 0.0), cfg["moat_cap"]) if items else 0.0   # 동종 대비(ADR-042 — 75곳 모두 0 이상, 중앙 +5.5%로 위로만 기울었다)
    n = dp.get("narrative") or {}
    narr = cfg["stage"].get(n.get("stage"), 0.0)
    mv = dp.get("multiple_view") or {}
    judge_raw = float(mv.get("adj") or 0)
    judge_ok = bool(mv.get("evidence")) or not cfg.get("judge_needs_evidence")   # ADR-054: 숫자·출처 근거(evidence) 없는 판단 조정은 쓰지 않는다 — 위험은 약세 시나리오·확률에(평균 −6%, 60%가 감점으로만 쓰였다)
    judge = clip(judge_raw, cfg["judge_cap"]) if judge_ok else 0.0
    rec, rec_why = recurring_premium(dp, cfg)                 # 반복 매출(2026-11-04)
    conv, vis, bk_why = backlog_premium(dp, cfg)              # 수주 전환·가시성(2026-11-04)
    struct = clip(moat + rec + conv + vis, cfg.get("structure_cap", 1.0)) - moat   # 해자와 겹치는 몫(전환 비용 등)을 합쳐서 상한 — 이중 계산 방지
    raw = p50 * (1 + fund + moat + struct + narr + judge)
    prem_row, prem = None, None
    try:   # 텐배거 프리미엄 자격(마스터 지시 2026-12-15 "피어그룹 레인지든 중앙값이든 이를 벗어나는 멀티플을 부여받는 게 텐배거 종목으로서 자격", ADR-056 후속) — 자격 등급만큼 동종 최고 위를 연다
        import premium
        v_p, prem_row, prem = premium.apply(raw, p50, high, cfg["over_peer"], dp, v["key"], m.get("peers") or [], v.get("rational"), n_sent)
        value = max(low, v_p)
    except Exception as exc:
        value = max(low, min(high * (1 + cfg["over_peer"]), raw))
        prem_row = ["텐배거 프리미엄 자격", "+0%", f"계산 실패 {type(exc).__name__} — 옛 폭(동종 최고 × {1 + cfg['over_peer']:.2f})"]
    # 배수 괴리 지속 — 12개월 안에 동종 앵커로 완전히 돌아간다고 보지 않는다(ADR-054: 동종 1.5배 넘는 32곳 중 88%가 업사이드 음수, 중앙 −31%).
    # 앵커와 '재평가 없을 때 12개월 뒤 배수'의 로그 괴리가 반감기(revert_halflife_years)로 줄어 12개월 뒤 0.5^(1/반감기)가 남는다.
    # 재평가 없을 때 12개월 뒤 배수 = 지금 Fwd 2Y 배수 × (1 + 자기자본비용 근사) — 오늘 가격이 2년 뒤 이익을 사는 값에 1년 요구수익만 붙인다.
    # 지금 Fwd 1Y 배수를 쓰면 고성장주는 성장 프리미엄을 이익 경로(12개월 뒤 이익)와 배수에 두 번 넣는다(SpaceX 38.9배 vs Fwd 2Y 18.9배).
    # 이익이 0 가까워 배수가 왜곡되면(OUTLIER 위) 하지 않는다
    anchor, rev_row = value, None
    hl = cfg.get("revert_halflife_years")
    if hl and (prem or {}).get("tier"):   # 프리미엄 자격 종목은 동종과의 배수 괴리가 더 오래 남는다(자격 등급별 반감기 배수, ADR-056 후속)
        hm = (premium.cfg().get("halflife_mult") or {})
        hl = float(hl) * float(hm.get(prem["tier"], hm.get(str(prem["tier"]), 1.0)))
    v2 = next((h for h in views if h["h"] == 2), None)
    drift = float(cfg.get("revert_drift", 0.10))
    now_ = dp.get("multiples_now") or {}
    k2 = v["key"] + "2"
    if v2 and (v2.get("current") or 0) > 0:
        c2 = float(v2["current"])
    elif (now_.get(k2) or 0) > 0 and (now_.get(v["key"]) or 0) > 0 and (v.get("current") or 0) > 0:   # 동종 2년 뒤 배수가 모자라 분류가 없어도 대상 비율로(같은 스냅숏의 Fwd 2Y ÷ Fwd 1Y)
        c2 = float(v["current"]) * now_[k2] / now_[v["key"]]
    else:
        c2 = None
    cur_m = c2 * (1 + drift) if c2 else float(v.get("current") or 0)
    cur_txt = (f"재평가 없을 때 12개월 뒤 배수 {cur_m:.1f}배(지금 Fwd 2Y {c2:.1f}배 × {1 + drift:.2f})" if c2
               else f"지금 {cur_m:.1f}배(Fwd 2Y 배수 없음)")
    # 이익 왜곡 판정(2026-12-14 고침): 배수가 OUTLIER 위이고, 그 까닭이 이익 왜곡일 때만 — 다음 4개 분기 이익률이 revert_min_margin(5%) 밑이거나
    # 다음 해 이익이 50% 넘게 뛰는(지금 이익이 눌린) 경우. CRWD P/E 148배는 비GAAP 순이익률 23%·성장 27%의 진짜 프리미엄이라 괴리 지속을 한다.
    # 저마진 업종(EMS 순이익률 3%대)은 배수가 OUTLIER 밑이면 왜곡으로 보지 않는다. 이익률을 잴 수 없으면 배수 기준만
    ntm_, prof_ = (dp.get("forward") or {}).get("ntm") or {}, dp.get("profile") or {}
    rev_, mg_ = ntm_.get("revenue"), None
    try:
        if rev_ and rev_ > 0 and dp.get("unit", "B$") == "B$":
            if v["key"].startswith("pe") and ntm_.get("eps") is not None and prof_.get("shares_basic"):
                mg_ = float(ntm_["eps"]) * float(prof_["shares_basic"]) * 1e9 / float(rev_)
            elif v["key"].startswith("ev_ebitda") and ntm_.get("ebitda") is not None:
                mg_ = float(ntm_["ebitda"]) / float(rev_)
    except (TypeError, ValueError):
        mg_ = None
    min_m = float(cfg.get("revert_min_margin", 0.05))
    k1_ = "eps" if v["key"].startswith("pe") else "ebitda"
    h2_ = (((dp.get("forward") or {}).get("horizons") or {}).get("2") or {}).get(k1_)
    jump_ = (float(h2_) / float(ntm_[k1_]) - 1) if (h2_ and ntm_.get(k1_) and float(ntm_[k1_]) > 0) else None
    distorted = cur_m > OUTLIER.get(v["key"], float("inf")) and (mg_ is None or mg_ < min_m or (jump_ is not None and jump_ > 0.5))
    if hl and value > 0 and cur_m > 0:
        if distorted:
            rev_row = ["배수 괴리 지속(12개월 부분 회귀)", "+0%", f"{cur_txt}가 {OUTLIER[v['key']]:.0f}배 위이고 " + (
                f"다음 4개 분기 이익률 {mg_:.1%}가 {min_m:.0%} 밑" if mg_ is not None and mg_ < min_m else (f"다음 해 이익 {jump_:+.0%}로 지금 이익이 눌려" if jump_ is not None and jump_ > 0.5 else "이익률을 잴 수 없어"))
                + " 배수가 이익 왜곡으로 부풀었다고 보고 계산하지 않음 — 앵커 그대로"]
        else:
            keep = 0.5 ** (1.0 / float(hl))
            lo_r, hi_r = cfg.get("revert_clip", [1 / 3, 3.0])
            ratio = max(lo_r, min(hi_r, cur_m / value))
            value = anchor * ratio ** keep
            rev_row = ["배수 괴리 지속(12개월 부분 회귀)", pct(value / anchor - 1), f"앵커 {anchor:.1f}배와 {cur_txt}의 괴리가 반감기 {float(hl):g}년으로 줄어 12개월 뒤 {keep:.0%}가 남는다고 본다(괴리는 {lo_r:.2g}~{hi_r:g}배로 자름, ADR-054)"]
    rows = [["동종 중앙값", f"{p50:.1f}배", f"범위 {low:.1f}~{high:.1f}배, {len(acts)}곳" + (f" · 이상치 제외 {', '.join(m['trimmed'][:4])}" if m.get("trimmed") else "")
             + (f" · 지금 배수를 오늘 가격으로 다시 잼({', '.join(m['now_refreshed'][:3])})" if m.get("now_refreshed") else "")],
            ["펀더멘털", pct(fund), (f"성장·이익률·ROIC로 본 합리적 멀티플 {rational:.1f}배와의 차이의 일부만 인정(로그 차이 × {cfg['fund_weight']}, 상한 ±{cfg['fund_cap']:.0%}에 부드럽게 수렴)"
                                   + (f" — 동종 중앙값의 {rational / p50:.2f}배라 {'1/' + format(band_r, 'g') if r_ratio < 1 else format(band_r, 'g')}배로 잘라 인정" if abs(r_ratio - rational / p50) > 1e-9 else "") if ok_r
                                   else (f"합리적 멀티플 {rational:.1f}배는 쓰지 않음 — 심리 배율 표본 {n_sent}곳·동종 중앙값의 {rational / p50:.1f}배" if rational else "재료 없음"))],
            ["해자", pct(moat), (" · ".join(f"{str(x.get('kind')).split('에 따른')[0]} {x.get('verdict')}" for x in items) + (f" — 점수 {moat_raw:.1%}에서 동종 기준 {cfg.get('moat_baseline', 0.0):.1%}를 뺌" if cfg.get("moat_baseline") else "")) if items else "재료 없음"],
            ["반복 매출", pct(rec), rec_why],
            ["수주 전환·가시성", pct(conv + vis), bk_why],
            *([["구조 상한 조정", pct(struct - rec - conv - vis), f"해자+반복+수주 합 {cfg.get('structure_cap', 1.0):.0%} 상한"]] if abs(struct - rec - conv - vis) > 1e-9 else []),
            ["내러티브", pct(narr), f"단계 {n.get('stage') or '미확인'}"],
            ["사이클·실행 판단", pct(judge), (str(mv.get("why") or "조정 없음") + (f" — 근거: {mv['evidence']}" if judge_ok and mv.get("evidence") and judge else "")
                                           + (f" — 숫자·출처 근거(evidence)가 없어 {judge_raw:+.0%}를 쓰지 않음(위험은 약세 시나리오·확률에, ADR-054)" if judge_raw and not judge_ok else ""))],
            *([prem_row] if prem_row else []),
            *([rev_row] if rev_row else []),
            ["**선정**", f"**{value:.1f}배**", f"지금 {v['current']:.1f}배"]]
    keys, labels = [h["key"] for h in views], [h["label"] for h in views]
    return {"basis": m["basis"], "key": v["key"], "label": v["label"], "value": value, "anchor": anchor, "peer_p50": p50, "rows": rows, "keys": keys, "premium": prem, "labels": labels, "now": [h["current"] for h in views]}


def report_blocks(m, unit, mcap, name="대상"):
    """리포트 절 블록 — 굵게만 쓰고 HTML은 쓰지 않는다(report_html 규칙)"""
    B = []
    f = lambda x, d=1: "-" if x is None else f"{x:.{d}f}"
    lb, earn = m["label"], m["basis"] != "ev_sales"
    views = m.get("horizons") or []
    names = " · ".join(v["label"] for v in views) or lb
    extra = f" Fwd 1Y는 다음 4개 분기, Fwd 2Y는 5~8번째, Fwd 3Y는 9~12번째 분기 이익 기준이다." if views else ""
    if m.get("ext"):
        extra += f" Fwd 3Y는 추정이 끝난 뒤 최대 {m['ext']}개 분기를 마지막 회계연도 추정 성장률로 연장했다."
    if any(v["h"] > 1 for v in views):
        extra += " 과거 레인지는 Fwd 1Y만 있다."
    B.append({"type": "p", "text": f"**기준 멀티플은 {names}이다.** {m['why']}.{extra}"})
    cols = [(v["key"], v["label"]) for v in views] or [("market", lb)]
    rows = [[x["ticker"]] + [f(x.get(k)) for k, _ in cols] + [f"{x['growth']:.0%}", f"{x['ebit_margin']:.0%}",
             ("-" if x["roic"] is None else f"{x['roic']:.0%}") + " / " + ("-" if x.get("roic_ex") is None else f"{x['roic_ex']:.0%}"),
             f(x["s2c"], 2), f(x["warranted"]), f(x["ratio"], 2)] for x in m["peers"]]
    pr, s = m["peer_range"], m["sentiment"]
    rows.append(["**동종 중앙**"] + [f(v["peer_range"]["p50"]) for v in views or [{"peer_range": pr}]] + ["", "", "", "", "", f(s["p50"], 2)])
    rows.append([f"**{name}**"] + [f(v["current"]) for v in views or [{"current": m["current"]}]] + ["", "", "", "", f(m["target_warranted"]), f(m["current"] / m["target_warranted"], 2) if m.get("target_warranted") and m["target_warranted"] > 0 else "-"])
    B.append({"type": "table", "title": f"동종 레인지와 펀더멘털 내재 멀티플 ({names if views else lb + ', 최근 12개월'}{' 추정 기준' if views else ''})",
              "headers": ["회사"] + [c for _, c in cols] + ["성장", "영업이익률", "ROIC 영업권 포함/제외", "매출÷투하자본(영업권 제외)", f"펀더멘털 내재({lb})", "시장÷내재"], "rows": rows})
    for v in views or [{"label": lb, "current": m["current"], "history": m.get("history"), "peer_range": pr, "target_warranted": m.get("target_warranted"), "rational": m.get("rational")}]:
        n = v["label"]
        bars = [{"label": "현재", "bars": [{"name": n, "color": "e", "value": round(v["current"], 1)}]}]
        if v.get("history"):
            h = v["history"]
            bars.append({"label": f"자기 과거 중앙(10~90분위 {h['p10']:.0f}~{h['p90']:.0f})", "bars": [{"name": n, "color": "a", "value": round(h["p50"], 1)}]})
        vr = v["peer_range"]
        bars.append({"label": f"동종 중앙(25~75분위 {vr['p25']:.0f}~{vr['p75']:.0f})", "bars": [{"name": n, "color": "b", "value": round(vr["p50"], 1)}]})
        if v.get("target_warranted"):
            bars.append({"label": "펀더멘털 내재(v2 기본)", "bars": [{"name": n, "color": "c", "value": round(v["target_warranted"], 1)}]})
        if v.get("rational"):
            r = v["rational"]
            bars.append({"label": f"합리적(내재 × 섹터 심리, {r.get('p25', 0):.0f}~{r.get('p75', 0):.0f})", "bars": [{"name": n, "color": "d", "value": round(r["p50"], 1)}]})
        B.append({"type": "chart", "chart": {"kind": "hbars", "w": 480, "label_w": 215, "title": f"{n} — 과거·동종·펀더멘털·합리적 멀티플 (배)", "unit": "배", "rows": bars,
                  "note": "펀더멘털 내재 = 같은 WACC·계속가치 규칙으로 각 회사의 성장·이익률·자본 회전율을 자본화한 가치 ÷ 같은 분모. 섹터 심리 = 동종의 시장 ÷ 내재 배율"}})
    if m.get("decomp"):
        d = m["decomp"]
        pc = lambda x: f"{math.exp(x) - 1:+.0%}"
        B.append({"type": "p", "text": f"**할인·프리미엄 분해:** {name}의 {lb}는 동종 중앙 대비 **{pc(d['total'])}** = 동종과 같은 섹터 심리를 받는다면 펀더멘털(성장·이익률·ROIC)로 정당한 몫 {pc(d['fundamental'])} × "
                  f"{name}에만 얹힌 기업 고유 몫 **{pc(d['firm'])}**(두 몫을 곱하면 전체). 심리를 빼고 펀더멘털만 비교하면 동종 중앙 내재 대비 {pc(d['fund_only'])}. "
                  "기업 고유 몫이 양(+)이면 시장이 동종보다 더 큰 기대를 얹은 것(할인이 덜 됐다), 음(−)이면 더 할인한 것이다."})
    if m.get("rational_value_x"):
        rv = m["rational_value_x"]
        B.append({"type": "p", "text": f"**합리적 멀티플:** {m['rational']['p50']:.1f}배(섹터 심리 25~75분위 {m['rational'].get('p25', 0):.1f}~{m['rational'].get('p75', 0):.1f}배) → 주주가치 ÷ 시가총액 "
                  f"**{rv['p50']:.2f}배**({rv.get('p25', 0):.2f}~{rv.get('p75', 0):.2f}배). 현재 {m['current']:.1f}배와의 차이는 " + ("시장이 동종보다 더 얹은 기대다." if m["current"] > m["rational"]["p50"] else "시장이 동종만큼의 기대를 주지 않는 몫이다.")})
    heavy = [x["ticker"] for x in m["peers"] if (x.get("goodwill") or 0) + (x.get("intangibles") or 0) > 0.3 * (x["mcap"] / x["pb"] if x.get("pb") else 1e9)]
    if heavy:
        B.append({"type": "p", "text": f"한계: 동종 영업이익률은 GAAP(인수 무형자산 상각 포함)이라 인수가 큰 {', '.join(heavy)}는 내재 멀티플이 낮게·심리 배율이 높게 나온다 → 합리적 멀티플이 위로 치우칠 수 있다(상각 전 이익 EBITA로 바꾸면 낮아질 가능성). 동종 성장은 최근 분기 전년 대비, 표본 {len(m['peers'])}곳 — 방향 판단용."})
    if m.get("regression") and m["regression"]["b"] > 0:
        g = m["regression"]
        B.append({"type": "p", "text": f"동종 {g['n']}사 회귀(시장 {lb} = {g['a']:.1f} + {g['b']:.2f} × 펀더멘털 내재, R² {g['r2']:.2f}) — 펀더멘털로 정당화되는 멀티플. "
                  + (f"{name}에 대입하면 {g['implied']:.1f}배." if g.get("implied") is not None else "") + (" 표본이 작아 참고용." if g["n"] < 6 else "")})
    st = m["steady"]
    ms = list(st[0]["ev_sales"])
    title = "ROIC에 비례하는 정상 상태 멀티플 (맥킨지 가치 동인: EV/NOPAT = (1 − g/ROIC) ÷ (WACC − g))"
    if earn:   # NOPAT = 세후 영업이익 — 차입이 없으면 EV/NOPAT가 곧 P/E다
        B.append({"type": "table", "title": title, "headers": ["ROIC", "EV/NOPAT", "EV/EBIT"], "rows": [[f"{r['roic']:.0%}", f"{r['ev_nopat']:.1f}", f"{r['ev_ebit']:.1f}"] for r in st]})
    else:
        B.append({"type": "table", "title": title, "headers": ["ROIC", "EV/NOPAT"] + [f"EV/매출 @영업이익률 {x:.0%}" for x in ms],
                  "rows": [[f"{r['roic']:.0%}", f"{r['ev_nopat']:.1f}"] + [f"{r['ev_sales'][x]:.1f}" for x in ms] for r in st]})
    if m.get("forward"):
        fw = m["forward"]
        B.append({"type": "p", "text": f"정상 상태 교차 확인: v2 기본 시나리오의 5년차 ROIC {fw['roic5']:.0%}·영업이익률 {fw['margin5']:.0%}이면 정상 상태 EV/NOPAT {fw['ev_nopat']:.1f}배" + ("" if earn else f"(5년차 EV/매출 {fw['ev_sales5']:.1f}배)") + ". "
                  f"이를 지금으로 할인하면 주주가치 ÷ 시가총액 {fw['value_x']:.2f}배 — 고성장 기업은 현재 멀티플이 아니라 정상 상태 멀티플을 할인해 비교한다."})
    return B
