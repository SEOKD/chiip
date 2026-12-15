"""밸류에이션 v2 실행기 — 종목 drivers.yaml → 할인율·DCF·EP 검증·시나리오·몬테카를로·기대 역산·상승여력 블록

사용: py scripts/valuation/v2/run.py <entity_id> [--draws 5000] [--save]
출력: 비공개 카드(목표주가·투자의견 없음 — 모든 가치는 시가총액 대비 배수와 확률로만 표기)
저장(--save): knowledge/models/valuation/v2/<id>.json, outputs/invest/valuation_v2/YYYYMMDD_<id>.md
"""
import argparse
import json
import sys
from datetime import date
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
import baserates  # noqa: E402
import decision  # noqa: E402
import dcf  # noqa: E402
import montecarlo  # noqa: E402
import plus  # noqa: E402
import regime as regime_mod  # noqa: E402
import scenarios  # noqa: E402
import upside  # noqa: E402
import wacc as wacc_mod  # noqa: E402

DISCLAIMER = "공개 자료 기반 분석이며 투자 권유가 아님"


def resolve_market(co):
    """drivers의 시가와 무료 시세 파일(knowledge/models/valuation/prices/<code>.csv) 중 최신을 쓴다"""
    import csv
    m = dict(co["market"])
    code = co.get("code")
    if not code:
        val = yaml.safe_load((ROOT / "config" / "valuation.yaml").read_text(encoding="utf-8"))
        ew = yaml.safe_load((ROOT / "config" / "earnings_watch.yaml").read_text(encoding="utf-8"))
        code = next((u.get("code") for u in val.get("universe", []) + (ew.get("extra") or []) if u["id"] == co["id"]), None)
    p = ROOT / "knowledge" / "models" / "valuation" / "prices" / f"{code}.csv" if code else None
    pe = ROOT / "knowledge" / "models" / "valuation" / "prices" / f"{co['id']}.csv"   # 종목 id 파일(TradingView 일괄, radar/markets/prices_free.py --tv-put, ADR-041 후속)
    if pe.exists() and (not p or not p.exists() or pe.stat().st_mtime > p.stat().st_mtime):
        p = pe
    if p and p.exists():
        with p.open(encoding="utf-8", newline="") as fh:
            rows = [r for r in csv.DictReader(fh) if r.get("close")]
        if rows and rows[-1]["date"] > str(m.get("date", "")):
            m.update({"price": float(rows[-1]["close"]), "date": rows[-1]["date"], "source": rows[-1].get("source", "무료 시세")})
    return m


def load_company(entity):
    """drivers.yaml + 리스 일관 처리(방식 A, ADR-026) — 리스 부채를 순차입에, 리스 내재 이자를 마진에(scenarios.drivers가 더한다)"""
    co = yaml.safe_load((ROOT / "knowledge" / "models" / "companies" / entity / "drivers.yaml").read_text(encoding="utf-8"))
    import leases
    try:   # 옛 일괄 장기 이익률 15%가 그대로 남은 동인은 업종 값으로(Damodaran 2026-01, 2026-12-14 — build_drivers가 새로 만들면 처음부터 업종 값). 모델이 덮어쓴 값은 그대로
        import industry_lr
        dp0 = leases.load_datapack(entity) or {}
        bm = ((co.get("scenarios") or {}).get("base") or {}).get("margin")
        sbc0 = dp0.get("sbc_pct_rev") if ((dp0.get("consensus") or {}).get("margin_basis") == "non_gaap") else None
        ilr = industry_lr.effective(co.get("industry"), bm.get("target") if isinstance(bm, dict) else None, sbc0)
        hit = [k for k, sc in (co.get("scenarios") or {}).items() if isinstance(sc.get("margin"), dict) and sc["margin"].get("lr") == industry_lr.LEGACY_LR]
        if hit and abs(ilr["lr"] - industry_lr.LEGACY_LR) > 1e-9:
            for k in hit:
                co["scenarios"][k]["margin"]["lr"] = round(ilr["lr"], 4)
            co["lr_why"] = ilr["why"] + " (옛 일괄 15%를 바꿈)"
    except Exception as exc:
        co["lr_why"] = f"업종 장기 이익률 적용 실패 {type(exc).__name__}"
    reg = regime_mod.load() or {}
    cfg = yaml.safe_load((ROOT / "config" / "valuation_v2.yaml").read_text(encoding="utf-8"))
    dp = leases.load_datapack(entity)
    if co.get("start_growth") is None:   # 기저율 칸의 출발 성장(ADR-056) — 지난 12개월 매출 성장, 없으면 기본 시나리오 1년차 성장(예상치로 대신)
        sg = ((dp or {}).get("financials") or {}).get("rev_growth_ttm")
        co["start_growth_src"] = "지난 12개월 매출 성장" if sg is not None else None
        if sg is None:
            g1 = ((co.get("scenarios") or {}).get("base") or {}).get("growth")
            sg = _start(g1) if g1 is not None else None
            co["start_growth_src"] = "기본 시나리오 1년차 성장(지난 12개월 성장 없음)" if sg is not None else None
        try:
            co["start_growth"] = float(sg) if sg is not None else None
        except (TypeError, ValueError):
            co["start_growth"] = None
    leases.apply(co, dp, co.get("rf_local") or reg.get("rf_us"), cfg["defaults"]["pretax_cost_of_debt_spread"])
    if "ronic_spread" not in co and co.get("moat_score") is None and dp:   # 계속가치 RONIC ← 리포트 해자 판정(ADR-040, 마스터 승인 2026-11-15)
        import plus
        ms = plus.moat_score(dp)
        co["moat"] = ms
        if ms["n"]:
            co["moat_score"] = ms["score"]
    try:   # 할인 시점을 평가일 기준으로(ADR-039) — rev0가 진행 중인 회계연도면 그해 남은 몫을 세고 1년차를 제때 할인한다
        import fiscal
        co["market"] = resolve_market(co)
        fiscal.apply(co, dp)
    except Exception as exc:
        co["fy_timing"] = {"offset": None, "why": f"계산 실패 {type(exc).__name__}: {exc}"[:160]}
    try:   # 시나리오 확률은 근거로 계산(마스터 지시 2026-11-14, ADR-035) — DCF 시나리오·몬테카를로·리포트가 같은 확률을 쓴다
        import scenario_prob
        scenario_prob.apply(co, dp)
    except Exception as exc:
        co["scenario_prob"] = {"status": "계산 실패", "why": f"{type(exc).__name__}: {exc}"[:160]}
    return co


def _start(spec):
    return spec["start"] if isinstance(spec, dict) else (spec[0] if spec else None)


def _mtarget(spec):
    return spec.get("target") if isinstance(spec, dict) else (sum(spec) / len(spec) if spec else None)


def quality(scen, base, exit_warn, cfg=None, specs=None):
    """DCF를 리포트 판단(목표주가 요인·등급 교차 확인·합리적 멀티플)에 써도 되는가(ADR-039, 마스터 지시 2026-11-14 '신뢰성').
    산정 불가(usable False): 시나리오 입력 순서(1년차 성장·목표 이익률이 약세 ≤ 기본 ≤ 강세)가 깨졌다 — 동인 버그 · 계속가치 해 NOPAT ≤ 0
    (적자가 끝나지 않는 가정) · 기본 지분가치 ≤ 0.
    주의(쓰되 표시): 입력은 바른데 가치 순서가 뒤집혔다(ROIC < WACC면 성장이 가치를 깎는다 — 경제적으로 맞을 수 있다) · 계속가치가 기업가치의
    cv_warn 이상(1~10년 현금흐름 합이 크게 음수). 내포 출구 배수 경고(업종 지금 배수보다 높음, ADR-040)는 exit로 따로 둔다(리포트 본문에는 싣지 않는다).
    11/14 점검: 122종목 중 12종목이 입력 순서가 깨진 채(브로드컴 기본 2.92배·강세 0.25배), 적자 종목은 −2,550% 같은 값이 목표주가·등급에 그대로 들어갔다"""
    c = (cfg or {}).get("dcf_quality") or {}
    flags, warns = [], []
    sp = specs or {}
    if all(k in sp for k in ("bear", "base", "bull")):
        g = {k: _start(sp[k].get("growth")) for k in ("bear", "base", "bull")}
        m = {k: _mtarget(sp[k].get("margin")) for k in ("bear", "base", "bull")}
        for name, x in (("1년차 성장", g), ("목표 이익률", m)):
            if None not in x.values() and not (x["bear"] <= x["base"] <= x["bull"]):
                flags.append(f"시나리오 입력 순서가 깨졌다 — {name} 약세 {x['bear']:.1%} · 기본 {x['base']:.1%} · 강세 {x['bull']:.1%}(동인 재생성 필요)")
    v = {k: x["v0"] for k, x in scen.items()}
    if not flags and all(k in v for k in ("bear", "base", "bull")) and not (v["bear"] <= v["base"] <= v["bull"]):
        warns.append(f"가치 순서가 입력과 다르다(약세 {v['bear']:.2f} · 기본 {v['base']:.2f} · 강세 {v['bull']:.2f}배) — 투하자본수익률이 자본비용보다 낮으면 성장이 가치를 깎는다")
    last = base["rows"][-1]
    if last["nopat"] <= 0:
        flags.append(f"{last['t']}년차 NOPAT ≤ 0 — 적자가 끝나지 않는 가정이라 계속가치를 정의할 수 없다")
    if base["equity"] <= 0:
        flags.append("기본 시나리오 지분가치 ≤ 0")
    if (base.get("cv_share") or 0) > c.get("cv_warn", 1.5):
        warns.append(f"계속가치가 기업가치의 {base['cv_share']:.0%} — 1~10년 현금흐름 합이 크게 음수라 먼 미래 가정에 민감하다")
    return {"status": "산정 불가" if flags else ("주의" if warns else "정상"), "usable": not flags, "flags": flags, "warns": warns, "exit": exit_warn}


def sync_warns(co):
    """손으로 만든 동인(auto 아님)이 datapack과 어긋나면 경고(ADR-042 — 수기 동인 5곳이 datapack 갱신을 따라가지 않았다: AMAT 순차입 −6.76 vs −2.01).
    시세는 resolve_market이 따로 새로 하므로 주식 수·순차입만 본다. market.why가 있으면 이유가 적힌 것으로 본다"""
    if co.get("auto") or (co.get("market") or {}).get("why"):
        return []
    p = ROOT / "knowledge" / "models" / "companies" / co["id"] / "datapack.json"
    try:
        dp = json.loads(p.read_text(encoding="utf-8"))
        import build_drivers
        with __import__("contextlib").redirect_stdout(__import__("io").StringIO()):
            auto = build_drivers.build(dp)
    except Exception:
        return []
    out = []
    m, a = co.get("market") or {}, auto.get("market") or {}
    if m.get("shares") and a.get("shares") and abs(m["shares"] / a["shares"] - 1) > 0.01:
        out.append(f"수기 동인 주식 수 {m['shares']:.4f} ≠ datapack {a['shares']:.4f}")
    nd0 = m.get("net_debt", 0) - ((co.get("lease") or {}).get("net_debt_added") or 0)   # 리스 자본화로 더한 몫은 빼고 비교
    if a.get("net_debt") is not None and abs(nd0 - a["net_debt"]) > 0.01 * max(abs(m.get("price", 0) * m.get("shares", 0)), 1e-9):
        out.append(f"수기 동인 순차입 {nd0:.3f} ≠ datapack {a['net_debt']:.3f}(시총의 1% 넘게) — market.why에 이유를 적거나 동인을 고친다")
    return out


def evaluate(entity, draws=None, reg=None, cfg=None):
    cfg = cfg or yaml.safe_load((ROOT / "config" / "valuation_v2.yaml").read_text(encoding="utf-8"))
    reg = reg or regime_mod.load() or regime_mod.build()
    co = load_company(entity)
    co["market"] = resolve_market(co)
    m = co["market"]
    mcap = m["price"] * m["shares"]
    if co.get("rf_local"):   # 현금흐름 통화의 10년 국채 금리(미국 금리를 쓰면 엔화 현금흐름에 금리 차가 이중으로 들어간다, 2026-11-02 7867)
        reg = {**reg, "rf_us": co["rf_local"]}
    coc = wacc_mod.cost_of_capital(reg, co["industry"], co["region_mix"], mcap, m["net_debt"], co["tax"],
                                   co.get("pretax_kd"), cfg["defaults"]["pretax_cost_of_debt_spread"])
    co["kd_debt"] = coc["kd"] * (1 - co["tax"])   # 기존 차입은 세후 차입금리로 굴린다(equity_at, 2026-11-14 점검)
    region = max(co["region_mix"], key=co["region_mix"].get)
    g_term = co.get("g_term", cfg["defaults"]["g_term"].get(region, 0.03))
    base_d = scenarios.drivers(co, co["scenarios"]["base"], coc["wacc"], g_term)
    base = dcf.value(base_d)
    pc = plus.cfg()
    exit_mult, exit_rng, exit_warn = plus.exit_check(base, base_d, co["industry"], pc)   # D5
    nm, nm_src = plus.normal_margin(plus.cyclical_spec(co))   # D3
    scen = {}
    for name, sc in co["scenarios"].items():
        d = scenarios.drivers(co, sc, coc["wacc"], g_term)
        scen[name] = {"prob": sc.get("prob"), "v0": dcf.value(d)["equity"] / mcap, "v5": dcf.equity_at(d, 5) / mcap,
                      "cagr5": __import__("pie").cagr(d, 5)}
    mc = montecarlo.simulate(co, coc["wacc"], g_term, cfg["upside"]["horizon_years"],
                             draws or cfg["defaults"]["mc_draws"], cfg["defaults"]["mc_seed"])
    sample = baserates.windows(5)
    blk = upside.block(co, base_d, mc, mcap, cfg["upside"], sample)
    rs = dcf.rate_sensitivity(base_d)
    dec = decision.compute(mc, mcap, coc["ke"], coc["rf"], cfg["decision"], cfg["upside"]["horizon_years"])
    dq = quality(scen, base, exit_warn, cfg, co.get("scenarios"))
    sw = sync_warns(co)
    dq["warns"] += sw
    if sw and dq["status"] == "정상":
        dq["status"] = "주의"
    return {"decision": dec, "drivers_as_of": str(co.get("as_of", "")), "ronic_spread": co.get("ronic_spread", 0.0), "entity": entity, "name": co["name"], "as_of": date.today().isoformat(), "market": m, "mcap": mcap, "coc": coc,
            "g_term": g_term, "base": {"v0": base["equity"] / mcap, "cv_share": base["cv_share"], "ep_gap": base["ep_gap"],
                                       "roic_y1": base["rows"][0]["roic"], "roic_y5": base["rows"][4]["roic"],
                                       "exit_ev_ebit": exit_mult, "exit_range": exit_rng, "exit_warn": exit_warn,
                                       "ronic": base.get("ronic"), "ronic_src": ("동인 ronic_spread" if co.get("ronic_spread") else (co.get("moat") or {}).get("label") if co.get("moat_score") else None),
                                       "moat": co.get("moat"), "normal_margin": nm, "normal_margin_src": nm_src,
                                       "outside_median": scenarios._median(co), "outside_cell": scenarios.median_cell(co), "start_growth": co.get("start_growth")},
            "scenarios": scen, "upside": blk, "rate_50bp": rs, "regime": {"rf": reg["rf_us"], "erp": reg["erp"], "as_of": reg["as_of"]},
            "unit": co.get("unit", ""), "evidence": co.get("evidence", []), "notes": co.get("notes", []), "lease": co.get("lease"),
            "dcf_quality": dq, "fy_timing": co.get("fy_timing")}


def _pct(t):
    if not t or t[0] is None:
        return f"백분위 미산정({t[3] if t else ''})"
    if t[0] < 50:   # '상위 100%'는 거꾸로 읽힌다(2026-11-13 SK하이닉스 내포 −14%) — 낮은 쪽은 하위로 적는다
        return f"기저율 하위 {t[0]:.0f}% — 과거 기업의 {100 - t[0]:.0f}%가 이보다 높게 성장 (n={t[1]}, {t[2]})"
    return f"기저율 상위 {100 - t[0]:.0f}% (n={t[1]}, {t[2]})"


def render(r):
    u, c, b = r["upside"], r["coc"], r["base"]
    L = [f"[모드: invest / 범위: {r['name']} 밸류에이션 v2 정량 블록(1단계 시험) / 기준시각: {r['as_of']} KST]", "",
         f"## {r['name']} — 가치 분포와 필요 가정 (시가총액 {r['mcap']:.1f}{r['unit']} 대비 배수)",
         f"- 할인율: WACC {c['wacc']:.2%} = 무위험 {c['rf']:.2%}(미 10년) + 베타 {c['beta']:.2f} × ERP {c['erp']:.2%} + 국가위험 {c['crp']:.2%} · 부채비중 {c['debt_weight']:.0%} · 영구성장 {r['g_term']:.1%}",
         f"- 기본 시나리오: 내재가치 {b['v0']:.2f}배 · 계속가치 비중 {b['cv_share']:.0%} · ROIC 1년차 {b['roic_y1']:.0%} → 5년차 {b['roic_y5']:.0%} · EP 항등 오차 {b['ep_gap']:.1e}",
         f"- 보강(ADR-016): 계속가치 내포 EV/EBIT {b['exit_ev_ebit']:.1f}배" + (f" ⚠ {b['exit_warn']}" if b.get("exit_warn") else f"(바닥 {b['exit_range'][0]}배 · 업종 지금 {b['exit_range'][1]}배)") if b.get("exit_ev_ebit") else f"- 보강(ADR-016): {b.get('exit_warn') or '출구 배수 점검 불가'}",
         f"- 외부 관점: 3년차 이후 성장을 기저율 중앙값 {b['outside_median']:.1%}({b.get('outside_cell') or '규모 구간'}) 쪽으로 혼합" + (f" · 정상화 마진 {b['normal_margin']:.1%}({b['normal_margin_src']})" if b.get("normal_margin") is not None else "") + (f" · 계속가치 RONIC {b['ronic']:.1%}" if b.get("ronic") else " · 계속가치 RONIC = WACC") if b.get("outside_median") is not None else "- 외부 관점: 기저율 표본 없음",
         *([f"- {__import__('leases').line(r['lease'], r['unit'])}"] if r.get("lease") else []),
         *([f"- {__import__('fiscal').line(r['fy_timing'])}"] if r.get("fy_timing") else []),
         f"- 계속가치 RONIC {b['ronic']:.1%}(WACC {c['wacc']:.1%}" + (f" + 해자 {b['ronic'] - c['wacc']:+.1%}p — {b['ronic_src']}" if b.get("ronic_src") and b['ronic'] > c['wacc'] + 1e-9 else " — 11년차 이후 성장은 가치를 더하지 않는다") + ")"
         + (f" · 리포트 해자 판정 {b['moat']['n']}건: {', '.join(b['moat']['items'][:4])}" if (b.get("moat") or {}).get("n") else ""),
         *([f"- DCF 신뢰 점검: {r['dcf_quality']['status']}" + "".join(f" · {x}" for x in r["dcf_quality"]["flags"] + r["dcf_quality"]["warns"]) + (f" · 참고: {r['dcf_quality']['exit']}" if r["dcf_quality"].get("exit") else "")] if r.get("dcf_quality") else []),
         "", "| 시나리오 | 확률 | 지금 가치/시총 | 5년 뒤 가치/시총 | 5년 매출 CAGR |", "|---|---|---|---|---|"]
    for n, s in r["scenarios"].items():
        L.append(f"| {n} | {s['prob']:.0%} | {s['v0']:.2f} | {s['v5']:.2f} | {s['cagr5']:.1%} |")
    if u.get("v0_p50") is not None:
        ph = " · ".join(f"≥{k:g}배 {p:.0%}" for k, p in u["p_h"].items())
        L += ["", f"**몬테카를로 {u['n']:,}회**(제외 {u['dropped']}): 지금 가치/시총 P10 {u['v0_p10']:.2f} · P50 {u['v0_p50']:.2f} · P90 {u['v0_p90']:.2f} · 기대 {u['v0_mean']:.2f}",
              f"- 5년 뒤 가치가 현재 시총의 {ph}",
              f"- 지금 30% 이상 고평가일 확률 {u['p_over_30pct_overvalued']:.0%} · 비대칭(5년 기대 상방/하방) {u['asymmetry']:.2f}",
              f"- 시장 내포 5년 매출 CAGR {u['implied_cagr']:.1%} → {_pct(u['implied_pct'])}" if u.get("implied_cagr") is not None else "- 시장 내포 CAGR: 역산 불가",
              f"- 우리 기본 시나리오 5년 CAGR {u['base_cagr']:.1%} → {_pct(u['base_pct'])}"]
        for mult, (rc, pt) in u["required"].items():
            L.append(f"- 5년 뒤 {mult}배에 필요한 매출 CAGR(기본 마진 유지) {rc:.1%} → {_pct(pt)}" if rc is not None else f"- {mult}배 필요 CAGR: 역산 불가(마진·재투자 가정으로 도달 불가)")
        L.append(f"- 금리 민감도: 할인율 +50bp → 가치 {r['rate_50bp']['chg']:+.1%} (듀레이션 약 {r['rate_50bp']['duration']:.0f}년)")
        L.append(f"- 알파 정량 제안(병목 제외): " + ", ".join(f"{k} {v}" for k, v in u["alpha"].items()))
    if r.get("decision"):
        L += ["", "**의사결정 보조 3요인**(투자자문 아님 — 판단을 돕는 지표, 가치 수렴 가정)"] + [f"- {x}" for x in decision.lines(r["decision"])]
    if r["notes"]:
        L += ["", "**가정 메모**"] + [f"- {x}" for x in r["notes"]]
    if r["evidence"]:
        L += ["", "**근거**"] + [f"- {x}" for x in r["evidence"]]
    L += ["", f"시장 체제: 미 10년 {r['regime']['rf']:.2%}, ERP {r['regime']['erp']:.2%} ({r['regime']['as_of']}). 시가·주식수 출처: {r['market'].get('source', '')}",
          "", DISCLAIMER]
    return "\n".join(L)


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("entity")
    ap.add_argument("--draws", type=int)
    ap.add_argument("--save", action="store_true")
    a = ap.parse_args(argv)
    r = evaluate(a.entity, a.draws)
    text = render(r)
    print(text)
    if a.save:
        jd = ROOT / "knowledge" / "models" / "valuation" / "v2"
        jd.mkdir(parents=True, exist_ok=True)
        (jd / f"{a.entity}.json").write_text(json.dumps(r, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
        od = ROOT / "outputs" / "invest" / "valuation_v2"
        od.mkdir(parents=True, exist_ok=True)
        (od / f"{date.today().strftime('%Y%m%d')}_{a.entity}.md").write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
