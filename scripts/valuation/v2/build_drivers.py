"""데이터 묶음(datapack) → v2 동인(drivers.yaml) 자동 생성 (마스터 지시 2026-10-29 "텐배거 리포트 밸류에이션 모델링에서 easyconomics의
컨센서스·어닝콜 스크립트 등 기업 정보를 모두 취합해 변수로 활용하도록")

흐름: 모델이 Fiscal.ai(+SEC·IR, 2026-10-30부터 — 옛 묶음은 easyconomics)에서 모은 숫자를 knowledge/models/companies/<id>/datapack.json에 쓴다 →
이 스크립트가 정해진 규칙으로 동인을 만든다(어느 동인이 어느 자료에서 왔는지 provenance에 남김) → scripts/valuation/v2/run.py.
손으로 만든 drivers.yaml(auto 표시 없음)이 이미 있으면 덮어쓰지 않고 drivers.auto.yaml로 쓴다(비교용).

datapack.json (금액은 unit 하나로 통일 — 보통 B$, 비율은 소수):
{ "id","name","ticker","as_of","unit":"B$",
  "industry": "semiconductor|semicap|software|software_internet|computers|electronics|electrical_equipment|telecom_equipment|power_utility",
  "region_mix": {"US":1.0}, "tax": 0.21,
  "profile":   {"price", "shares_basic", "shares_date", "cash", "debt"(리스 포함), "customer_deposits"(선택 — 현금에 든 고객 선수금 몫, 현금 제외 순운전자본의 음수), "source"},
  "dilution":  {"potential_total" 또는 "options","rsu","warrants","converts_shares", "date"(= shares_date), "source",   # shares_basic과 같은 단위
                "converts": [{"name", "principal"(debt와 같은 단위), "conv_price"(주당, 가격과 같은 통화), "shares"(선택 — 없으면 원금 ÷ 전환가),
                              "settlement": "physical|net_share|cash", "in_debt": profile.debt에 원금이 들었나(기본 true)}]}   # 선택 — 있으면 엔진이 전환 여부를 판정(ADR-041)
  "financials":{"rev_ttm", "ebit_ttm", "invested_capital", "capex_ttm", "da_ttm", "sbc_ttm", "s2c"},
  "consensus": {"rev": {"FY2026": x, "FY2027": y, ...}, "ebit_margin": {"FY2026": m, ...}, "rev_basis": "core|gaap", "margin_basis": "gaap|non_gaap",
                "quarters_est": {...},
                "rev_low": {"FY2027": ...}, "rev_high": {"FY2027": ...}, "n_analysts", "revisions_90d": {"rev": +0.05}},
  "guidance":  {"rev_fy0": [lo, hi], "ebit_margin_fy0": m, "rev_basis", "margin_basis", "source"},
  "call":      {"date", "tone"(없으면 레이더로), "tone_score", "tone_delta", "guidance_direction": "raise|maintain|cut", "kpis": {...}, "risks": [...], "source"},
               # 리포트용(동인에는 쓰지 않음): "prev_date", "deltas", consensus.surprise·revisions·price_window, multiples_now — scripts/tenbagger/earnings_view.py 설명
  "peers_basis": "ttm|ntm", "peers_source": "…", "peers": [{"ticker","pe_fwd","ev_ebitda_fwd","ev_sales","growth","ebit_margin"}],   # 4곳 이상, 대상과 같은 기준. 선행 배수는 forward_multiples.js → adapter --forward-multiples
  "sbc_pct_rev": 0.06,                                                      # margin_basis가 non_gaap이면 필수 — 이익률에서 차감(SBC는 비용)
  "raw": {"retrieved_at", "fiscal_profile"(옛 easyconomics_profile), "quarters_gaap", "balance_…", "estimates_sales_m", "sec", …},   # 원자료 스냅숏 — datapack_check.py가 대조
  "scenario_probs": {"bear": 0.25, "base": 0.5, "bull": 0.25},             # 선택 — 없으면 규칙
  "overrides": {"growth_base": {...}, "margin_base": {...}, "s2c": x, "why": "…"}   # 선택 — 모델이 이유와 함께
  "leases": {"liab": L, "rate": 공시 가중평균 할인율, "in_debt": profile.debt에 리스가 들었나, "source"}   # 선택 — 없으면 raw.balance 리스 부채·엔진 금리. 엔진은 방식 A(리스 자본화, ADR-026, scripts/valuation/v2/leases.py)
}
사용: py scripts/valuation/v2/build_drivers.py <entity_id> [--force]
"""
import json
import sys
from datetime import date
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
TERMINAL = {"US": 0.035, "JP": 0.02, "KR": 0.03, "TW": 0.03, "EU": 0.03}
TONE_PROB = {"up": (0.20, 0.50, 0.30), "flat": (0.25, 0.50, 0.25), "down": (0.30, 0.50, 0.20)}   # (bear, base, bull)


def _fy_sorted(d):
    return [d[k] for k in sorted(d or {})]


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def convert_terms(converts, price):
    """전환사채 판정(ADR-041 — 전환 주식과 원금 차입을 둘 다 세던 이중 반영 방지) → (더할 주식, 차입에서 뺄 원금, 설명).
    내가격(가격 ≥ 전환가)일 때만 주식이 된다. physical = 전환 주식 전부·원금은 차입에서 뺌 · net_share = 원금은 현금으로 갚고 초과분만 주식
    (전환 주식 × (1 − 전환가/가격)) · cash = 주식 없음. 외가격이면 차입으로 남는다(주식 0)"""
    add = out = 0.0
    why = []
    for c in converts or []:
        cp, pr = c.get("conv_price"), c.get("principal")
        sh = c.get("shares") if c.get("shares") is not None else (pr / cp if pr and cp else None)
        if not cp or sh is None:
            why.append(f"{c.get('name', '전환사채')} 전환가·주식 수 없음 — 판정 못 함")
            continue
        if price < cp:
            why.append(f"{c.get('name', '전환사채')} 외가격(전환가 {cp} > 가격 {price}) — 차입")
            continue
        st = c.get("settlement", "physical")
        if st == "net_share":
            add += sh * (1 - cp / price)
            why.append(f"{c.get('name', '전환사채')} 내가격·순주식 결제 — 초과분 {sh * (1 - cp / price):.4f} 주식")
        elif st == "cash":
            why.append(f"{c.get('name', '전환사채')} 내가격·현금 결제 — 주식 없음")
        else:
            add += sh
            out += (pr or 0) if c.get("in_debt", True) else 0.0
            why.append(f"{c.get('name', '전환사채')} 내가격 — 주식 {sh:.4f}, 원금 {pr} 차입에서 뺌")
    return add, out, " · ".join(why)


def build(p):
    prov = {}
    region = max(p.get("region_mix") or {"US": 1.0}, key=(p.get("region_mix") or {"US": 1.0}).get)
    end = TERMINAL.get(region, 0.03)
    cons, fin, gd, call = p.get("consensus") or {}, p.get("financials") or {}, p.get("guidance") or {}, p.get("call") or {}
    revs = _fy_sorted(cons.get("rev"))

    # 매출 기준점: 가이던스 중간값(회사) > 컨센서스 당해 > TTM
    if gd.get("rev_fy0"):
        rev0 = sum(gd["rev_fy0"]) / 2
        prov["rev0"] = f"회사 가이던스 중간값 {gd['rev_fy0']} ({gd.get('source', '어닝콜·보도자료')})"
        c0 = revs[0] if revs else None
        if c0 and abs(rev0 / c0 - 1) > 0.05 and not gd.get("basis_note"):   # 가이던스 해·기준이 컨센서스 첫 해와 다를 수 있다(ADR-042 — CBRS 0.95 vs 0.885, MTD FY2025 키)
            prov["rev0"] += f" ⚠ 컨센서스 첫 해 {sorted(cons['rev'])[0]} {c0}와 {rev0 / c0 - 1:+.0%} 다름 — 같은 해·같은 기준(core·GAAP)인지 guidance.basis_note에 적는다"
    elif revs:
        rev0 = revs[0]
        prov["rev0"] = f"컨센서스 {sorted(cons['rev'])[0]} {rev0}"
    else:
        rev0 = fin["rev_ttm"]
        prov["rev0"] = "TTM 매출(컨센서스 없음)"

    # 성장: 컨센서스 1·2년차 성장 → 지수 감속으로 영구성장에 수렴
    g1 = revs[1] / rev0 - 1 if len(revs) >= 2 else None
    g2 = revs[2] / revs[1] - 1 if len(revs) >= 3 else None
    if g1 is None:
        g1 = 0.10
        prov["growth"] = "컨센서스 없음 — 기본 10% 가정(약함)"
    else:
        prov["growth"] = f"컨센서스 1년차 {g1:.1%}" + (f", 2년차 {g2:.1%}" if g2 is not None else "")
    if g2 is not None and g1 - end > 0.005:
        decay = clamp((g2 - end) / (g1 - end), 0.3, 0.9)
    else:   # 2년차 추정이 없으면: 초고성장(50%+)은 빨리 식는다(매출 성장 기저율 — 고성장 지속 확률이 낮음)
        decay = 0.45 if g1 > 0.5 else 0.7
    growth_base = {"start": round(g1, 4), "end": end, "decay": round(decay, 3)}

    # 이익률: 가이던스 > 컨센서스 당해 > TTM, 목표는 컨센서스 가장 먼 해 > 동종 중앙값 > 현재
    # 기준 맞추기(2026-10-29 CBRS 점검): 비GAAP 이익률(가이던스·EPS 컨센서스)은 SBC를 빼 GAAP과 같은 기준으로 — SBC는 실제 비용(맥킨지)
    sbc = p.get("sbc_pct_rev") if cons.get("margin_basis") == "non_gaap" else None
    margins = {k: v - (sbc or 0) for k, v in (cons.get("ebit_margin") or {}).items()}
    g_basis_ok = gd.get("margin_basis", cons.get("margin_basis")) == cons.get("margin_basis")
    if gd.get("ebit_margin_fy0") is not None and g_basis_ok:
        m0, src = gd["ebit_margin_fy0"] - (sbc or 0), "회사 가이던스"
    elif margins:
        m0, src = margins[sorted(margins)[0]], f"컨센서스 {sorted(margins)[0]}"
    else:
        m0, src = (fin["ebit_ttm"] / fin["rev_ttm"]) if fin.get("rev_ttm") else 0.10, "TTM EBIT 이익률"
    peer_m = sorted(x["ebit_margin"] for x in p.get("peers") or [] if x.get("ebit_margin") is not None)
    if len(margins) >= 2:
        target, tsrc, yt = margins[sorted(margins)[-1]], f"컨센서스 {sorted(margins)[-1]}", clamp(len(margins) - 1, 1, 5)
    elif peer_m:
        target, tsrc, yt = peer_m[len(peer_m) // 2], f"동종 {len(peer_m)}사 중앙값", 4
    else:
        target, tsrc, yt = m0, "현재 유지", 3
    import industry_lr   # 업종별 장기 이익률(Damodaran 2026-01, 2026-12-14) — 예전엔 모든 업종 15%
    ilr = industry_lr.effective(p.get("industry"), target, sbc)
    margin_base = {"m0": round(m0, 4), "target": round(target, 4), "year_target": int(yt), "lr": round(ilr["lr"], 4), "lam": 0.35}
    prov["margin"] = f"출발 {src} {m0:.1%} → 목표 {tsrc} {target:.1%}({int(yt)}년) → {ilr['why']}" + (f" · 비GAAP → SBC {sbc:.0%} 차감" if sbc else "")
    if gd.get("ebit_margin_fy0") is not None and not g_basis_ok:
        prov["margin"] += " · 가이던스 이익률은 기준이 달라 비교 불가로 제외"

    # 재투자 효율(매출/투하자본 증분)
    if fin.get("s2c"):
        s2c, ssrc = fin["s2c"], "재무 재구성 증분 매출/투하자본"
    elif fin.get("invested_capital") and fin.get("rev_ttm"):
        s2c, ssrc = fin["rev_ttm"] / fin["invested_capital"], "TTM 매출 ÷ 투하자본(평균 근사)"
    elif ilr.get("s2c"):
        s2c, ssrc = float(ilr["s2c"]), "업종 매출/투하자본(Damodaran 2026-01)"
    else:
        s2c, ssrc = 2.0, "기본값(자료 없음)"
    s2c = round(clamp(s2c, 0.5, 6.0), 3)
    prov["s2c"] = f"{ssrc} {s2c}"

    # 성장 덮어쓰기는 강세·약세·확률보다 먼저 — 뒤에 바꾸면 강세 < 기본이 된다(2026-11-14 점검: jp-towa 강세 14% vs 기본 22%)
    ov = p.get("overrides") or {}
    if ov.get("growth_base"):
        gb = ov["growth_base"]
        g_ov = gb[0] if isinstance(gb, list) else gb.get("start", g1)
        prov["growth"] += f" → 덮어쓰기 1년차 {g_ov:.1%}"
        g1_cons, g1 = g1, g_ov
    else:
        g1_cons = g1
    # 강세·약세: 컨센서스 고·저 추정의 다음 해 성장 폭, 없으면 ±40%
    # 최저·최고는 같은 회계연도 키로 찾는다 — 목록 위치로 찾으면 rev_low가 다른 해부터 있을 때 2년치 성장을 1년치로 썼다(2026-11-14 점검: Amkor 강세 50%)
    nxt = sorted(cons["rev"])[1] if len(revs) >= 2 else (sorted(cons["rev"])[0] if revs else None)
    lo_v, hi_v = (cons.get("rev_low") or {}).get(nxt), (cons.get("rev_high") or {}).get(nxt)
    shift = g1 - g1_cons   # 덮어쓰기면 컨센서스 폭을 그대로 옮긴다
    if lo_v and hi_v and lo_v / rev0 - 1 < g1_cons < hi_v / rev0 - 1:
        g_bear, g_bull = lo_v / rev0 - 1 + shift, hi_v / rev0 - 1 + shift
        prov["range"] = f"컨센서스 최저·최고 추정({nxt}) → 1년차 성장 {g_bear:.1%}~{g_bull:.1%}" + (" (덮어쓰기만큼 이동)" if shift else "")
    else:
        if g1 > 1.0:   # 초고성장: 약세는 램프 지연(성장의 40%), 강세는 +25%
            g_bear, g_bull = g1 * 0.4, g1 * 1.25
            prov["range"] = "고·저 추정 없음 — 초고성장 규칙(약세 ×0.4·강세 ×1.25)"
        else:
            g_bear, g_bull = g1 * 0.6, g1 * 1.4
            prov["range"] = "고·저 추정 없음 — 1년차 성장 ±40%"
    if not g_bear < g1 < g_bull:   # 약세 < 기본 < 강세가 깨지면 확률·몬테카를로가 뒤집힌다 — 1년차 성장 ±40%로 되돌린다
        g_bear, g_bull = (g1 * 0.6, g1 * 1.4) if g1 > 0 else (g1 - 0.1, g1 + 0.1)
        prov["range"] += f" → 순서 깨짐, ±40%로 {g_bear:.1%}~{g_bull:.1%}"
    if not call.get("tone"):   # 어닝콜 톤은 실적 변화 레이더(가이던스 방향·톤 변화)에서 — 2026-10-29 CBRS는 상향인데 flat으로 적혀 있었다
        import datapack_check
        call = {**call, "tone": datapack_check.derived_tone(call) or "flat"}
    tone = call["tone"]
    probs = p.get("scenario_probs") or dict(zip(("bear", "base", "bull"), TONE_PROB.get(tone, TONE_PROB["flat"])))
    prov["probs"] = ("데이터 묶음 지정" if p.get("scenario_probs") else f"어닝콜 톤 '{tone}' 규칙") + f" {probs}"
    try:   # 근거 계산 확률(마스터 지시 2026-11-14, ADR-035) — 다음 해 매출 성장 분포를 시나리오 중간점에서 자른다. 모델 지정은 ±judge_cap 조정만
        import scenario_prob
        r = scenario_prob.compute(g1, g_bear, g_bull, rev0, *((rev0 * (1 + g_bear), rev0 * (1 + g_bull)) if lo_v and hi_v else (None, None)),
                                  cons.get("n_analysts"), rev0 * (1e9 if p.get("unit", "B$") == "B$" else float(p.get("unit_usd") or 1e9)))
        if r:
            probs, mwhy = scenario_prob.judged(r, p.get("scenario_probs"), p.get("scenario_probs_why"))
            eng = {k2: round(r[k2], 2) for k2 in ("bear", "base", "bull") if k2 in r}
            prov["probs"] = (f"근거 계산 {eng} → 모델 조정 {probs}({mwhy})" if mwhy else f"근거 계산 {probs}") + f" — {r['why']}"   # 조정값을 '근거 계산'으로 적지 않는다(2026-11-14)
    except Exception as exc:
        prov["probs"] += f" (근거 계산 실패 {type(exc).__name__})"
    spread = clamp(abs(target - m0) * 0.5, 0.02, 0.08)   # 강세·약세 목표 이익률 폭 — 최대 ±8%p

    if ov:
        prov["overrides"] = ov.get("why", "이유 미기재")
    growth_base = ov.get("growth_base", growth_base)
    margin_base = {**margin_base, **(ov.get("margin_base") or {})}   # 덮어쓰기는 준 항목만 바꾼다(출발점 m0 등은 자료 그대로)
    s2c = ov.get("s2c", s2c)
    if len(margins) >= 2 and "anchors" not in margin_base:   # 컨센서스가 있는 해(기준연도 다음 해부터)는 덮어쓰기와 무관하게 고정
        margin_base["anchors"] = [round(margins[k], 4) for k in sorted(margins)[1:]]
        margin_base["year_target"] = max(int(margin_base.get("year_target", 3)), len(margin_base["anchors"]) + 1)
    if "margin_base" in ov or margin_base.get("anchors"):   # 출처 표가 덮어쓰기 뒤의 실제 경로를 말하게
        k = len(margin_base.get("anchors") or [])
        head = (f"{'1' if k == 1 else f'1~{k}'}년차 컨센서스 {', '.join(f'{m:.1%}' for m in margin_base['anchors'])} 고정 → ") if k else f"출발 {margin_base['m0']:.0%} → "
        prov["margin"] = head + f"목표 {margin_base['target']:.0%}({margin_base['year_target']}년차{', 덮어쓰기' if 'margin_base' in ov else ''}) → 장기 수렴 {margin_base.get('lr', 0.15):.0%}"
    if "s2c" in ov:
        prov["s2c"] += f" → 덮어쓰기 {s2c}"

    pf, dl = p["profile"], p.get("dilution") or {}
    pot = dl["potential_total"] if dl.get("potential_total") is not None else sum(dl.get(k) or 0 for k in ("options", "rsu", "warrants", "converts_shares"))
    conv_sh, conv_debt, conv_why = convert_terms(dl.get("converts"), pf["price"])
    if dl.get("converts"):   # 구조화한 전환사채가 있으면 잠재 주식에서 옛 전환 몫을 빼고 엔진 판정으로 바꾼다
        pot = pot - (dl.get("converts_shares") or 0) + conv_sh
    shares = pf["shares_basic"] + pot
    prov["shares"] = f"완전 희석 = 기본 {pf['shares_basic']}({pf.get('shares_date', '날짜 미기재')}) + 옵션·RSU·워런트·전환 {pot:.4f}" + (f" — {dl['source'][:60]}" if dl.get("source") else "") + (f" · 전환사채 판정: {conv_why}" if conv_why else "")
    net_debt = (pf.get("debt") or 0) - conv_debt - (pf.get("cash") or 0) + (pf.get("customer_deposits") or 0)   # 납품으로 소진될 고객 선수금은 순현금에서 뺀다(2026-10-31 EROC) · 주식으로 바뀌는 전환사채 원금은 차입에서 뺀다(ADR-041)
    ic0 = fin.get("invested_capital") or max(0.1, rev0 / s2c)

    drivers = {
        "auto": True, "id": p["id"], "name": p["name"], "ticker": p.get("ticker"), "unit": p.get("unit", "B$"),
        "unit_usd": 1e9 if p.get("unit", "B$") == "B$" else p.get("unit_usd"), "industry": p["industry"], "region_mix": p.get("region_mix") or {"US": 1.0},
        "tax": p.get("tax", 0.21), "horizon": 10, "as_of": p.get("as_of") or date.today().isoformat(),
        "market": {"date": p.get("as_of"), "price": pf["price"], "shares": round(shares, 6), "net_debt": round(net_debt, 6), "source": pf.get("source", "Fiscal.ai")},
        "rev0": round(rev0, 6), "ic0": round(ic0, 6),
        "scenarios": {
            "base": {"prob": probs["base"], "growth": growth_base, "margin": margin_base, "s2c": s2c},
            "bull": {"prob": probs["bull"], "growth": {"start": round(g_bull, 4), "end": end + 0.005, "decay": min(0.9, growth_base["decay"] + 0.05)},
                     "margin": {**margin_base, "target": round(margin_base["target"] + spread, 4), "lam": 0.25}, "s2c": round(s2c * 1.15, 3)},
            "bear": {"prob": probs["bear"], "growth": {"start": round(g_bear, 4), "end": end - 0.005, "decay": max(0.3, growth_base["decay"] - 0.1)},
                     "margin": {**margin_base, "target": round(margin_base["target"] - spread, 4), "lam": 0.5}, "s2c": round(s2c * 0.85, 3)}},
        "mc": {"sigma_growth": round(clamp((g_bull - g_bear) / 4, 0.03, 0.12), 4), "sigma_margin": 0.02, "sigma_s2c": 0.2, "sigma_wacc": 0.005},
        "provenance": prov,
        "notes": [f"자동 생성(build_drivers) {date.today().isoformat()} — 데이터 묶음 {p.get('as_of')}"] + ([f"어닝콜 위험: {r}" for r in call.get("risks") or []][:3]),
        "evidence": p.get("sources") or [],
    }
    return json.loads(json.dumps(drivers))   # 시나리오끼리 같은 목록을 공유하면 YAML 별칭(&id)이 생긴다


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    eid = argv[0]
    folder = ROOT / "knowledge" / "models" / "companies" / eid
    p = json.loads((folder / "datapack.json").read_text(encoding="utf-8"))
    d = build(p)
    target = folder / "drivers.yaml"
    if target.exists() and "--force" not in argv:
        cur = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
        if not cur.get("auto"):
            target = folder / "drivers.auto.yaml"   # 손으로 만든 동인은 보존
    target.write_text(yaml.safe_dump(d, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"[동인] {target.relative_to(ROOT).as_posix()}")
    for k, v in d["provenance"].items():
        print(f"  - {k}: {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
