"""IB 리서치 의사결정 체계 세분화(ADR-056, 마스터 지시 2026-12-15 "IB 리서치 하우스의 접근 방식과 사고 논리, 의사결정 체제를 참조해 고도화하라.
지금 알고리즘보다 더 세분화해라") — 기저율 칸·유형·배수 폭·교차 점검·6요인 세부·네 축·산업 다섯 축·주간 변화"""
import sys
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for sub in ("scripts/valuation/v2", "scripts/tenbagger", "scripts/industry", "scripts/weekly"):
    sys.path.insert(0, str(ROOT / sub))
import archetype  # noqa: E402
import baserates  # noqa: E402
import coverage_changes  # noqa: E402
import event_frame as E  # noqa: E402
import ib_rating  # noqa: E402
import playbook_view  # noqa: E402


def dp_base(**kw):
    d = {"ticker": "TST", "unit": "B$", "industry": "electronics", "tax": 0.2,
         "consensus": {"rev": {"FY2026": 1.0, "FY2027": 1.12}, "n_analysts": 8},
         "forward": {"ntm": {"eps": 2.0, "ebitda": 3e8, "revenue": 1.1e9}},
         "financials": {"rev_ttm": 1.0, "ebit_ttm": 0.15, "da_ttm": 0.05, "capex_ttm": 0.04, "invested_capital": 1.0},
         "profile": {"price": 50.0, "debt": 0.2, "cash": 0.1}}
    d.update(kw)
    return d


class TestBaseRateCells(unittest.TestCase):
    def test_cell_then_fallback(self):
        sample = [(5e8, 0.6, 0.20)] * 40 + [(5e8, 0.05, 0.03)] * 40 + [(5e9, 0.6, 0.07)] * 5
        with mock.patch.object(baserates, "windows_cond", return_value=sample):
            xs, cell = baserates.cond_sample(5e8, 0.6, 5)
            self.assertEqual(len(xs), 40)
            self.assertIn("50% 이상", cell)
            self.assertAlmostEqual(xs[len(xs) // 2], 0.20)
            xs2, why = baserates.cond_sample(5e9, 0.6, 5)   # 칸 표본 5개 < 30 → None(호출부가 규모 구간으로)
            self.assertIsNone(xs2)
            self.assertIn("표본 5개", why)
            self.assertEqual(baserates.cond_sample(5e8, None, 5)[0], None)

    def test_growth_bucket_edges(self):
        self.assertEqual(baserates.growth_bucket(-0.2)[2], "역성장")
        self.assertEqual(baserates.growth_bucket(0.25)[2], "20~30%")
        self.assertEqual(baserates.growth_bucket(3.0)[2], "50% 이상")


class TestArchetype(unittest.TestCase):
    def test_types(self):
        self.assertEqual(archetype.classify(dp_base())["key"], "growth")   # 12%
        self.assertEqual(archetype.classify(dp_base(consensus={"rev": {"FY2026": 1.0, "FY2027": 1.4}}))["key"], "hyper")
        self.assertEqual(archetype.classify(dp_base(consensus={"rev": {"FY2026": 1.0, "FY2027": 1.03}}))["key"], "mature")
        self.assertEqual(archetype.classify(dp_base(consensus={"rev": {"FY2026": 1.0, "FY2027": 0.9}}))["key"], "decline")
        self.assertEqual(archetype.classify(dp_base(industry="semicap"))["key"], "cyclical")
        self.assertEqual(archetype.classify(dp_base(forward={"ntm": {"eps": -1.0, "ebitda": -2e8}}))["key"], "early")
        self.assertEqual(archetype.classify(dp_base(recurring={"share": 0.8, "years_to_recurring": 0}))["key"], "recurring")
        self.assertEqual(archetype.classify(dp_base(backlog={"coverage_next_fy": 0.9}))["key"], "backlog")
        a = archetype.classify(dp_base(consensus={}, forward={"ntm": {"eps": 2.0}}, financials={}, multiples_now={}))
        self.assertEqual(a["key"], "growth")   # 성장 재료가 없으면 가운데 유형
        self.assertIn("성장 재료 없음", a["why"])

    def test_band_from_history_and_peers(self):
        hist = [{"value": v} for v in [10 + i * 0.5 for i in range(36)]]   # 10 ~ 27.5배
        peers = [{"pe_fwd": v} for v in (12.0, 15.0, 18.0, 21.0, 24.0)]
        dp = dp_base(history={"pe_fwd": hist})
        b = archetype.band(dp, {"key": "pe_fwd"}, peers, {"key": "growth"})
        self.assertEqual(b["src"], "range")
        self.assertLess(b["bear"], -0.15 + 1e-9)
        self.assertGreater(b["bull"], 0.15 - 1e-9)
        self.assertGreaterEqual(b["bear"], -0.40)
        self.assertLessEqual(b["bull"], 0.35)

    def test_band_fallback(self):
        b = archetype.band(dp_base(), {"key": "pe_fwd"}, [], {"key": "growth"})
        self.assertEqual((b["bear"], b["bull"], b["src"]), (-0.25, 0.25, "fallback"))

    def test_cross_checks_by_type(self):
        hist = [{"value": 20.0}] * 30
        dp = dp_base(history={"pe_fwd": hist})
        r = {"upside": {"implied_cagr": 0.20, "implied_pct": (90.0, 500, "칸", "")}, "mcap": 5.0, "market": {"net_debt": 0.1},
             "coc": {"wacc": 0.09}, "g_term": 0.03}
        xc, sk = archetype.cross_checks(dp, {"key": "growth", "flags": [], "growth": 0.12}, r, {"key": "pe_fwd", "now": [15.0]})
        keys = {x["key"]: x for x in xc}
        self.assertEqual(set(keys), {"hist_pct", "expectations"})   # 성장주에는 FCF 수익률 점검을 쓰지 않는다
        self.assertGreater(keys["hist_pct"]["signal"], 0)            # 15배 < 자기 범위 20배 → 싸다
        self.assertLess(keys["expectations"]["signal"], 0)           # 기저율 90분위 기대 → −
        xc2, _ = archetype.cross_checks(dp, {"key": "mature", "flags": [], "growth": 0.03}, r, {"key": "pe_fwd", "now": [15.0]})
        self.assertIn("fcf_yield", {x["key"] for x in xc2})

    def test_rule40_uses_ebitda_margin(self):
        dp = dp_base(forward={"ntm": {"eps": 1.0, "ebitda": 3.3e8, "revenue": 1e9}}, financials={"rev_ttm": 1.0, "ebit_ttm": -0.05, "da_ttm": 0.02, "capex_ttm": 0.03})
        xc, _ = archetype.cross_checks(dp, {"key": "recurring", "flags": ["recurring"], "growth": 0.24}, {}, {"key": "pe_fwd", "now": [50.0]})
        r40 = next(x for x in xc if x["key"] == "rule40")
        self.assertIn("57", r40["value"])   # 24% + EBITDA 이익률 33% — GAAP EBIT 근사(음수)가 아니다
        self.assertGreater(r40["signal"], 0.8)


class TestRating(unittest.TestCase):
    def test_relative_uses_cluster(self):
        cov = [(f"S{i}", "Neutral", 0.30, 0.1) for i in range(9)] + [(f"H{i}", "Neutral", -0.10, 0.1) for i in range(9)]
        ti = {**{f"S{i}": "semiconductor" for i in range(9)}, **{f"H{i}": "electronics" for i in range(9)}}
        c = {**ib_rating.DEFAULT}
        with mock.patch.object(ib_rating, "ticker_industry", return_value=ti):
            sc, med, why, parts = ib_rating.relative_score2(0.20, None, cov, 0.5, 0.10, {"industry": "semiconductor", "ticker": "X"}, c)
            self.assertEqual(parts["cluster"], "semis")
            self.assertAlmostEqual(med, 0.30)
            sc2, med2, _, _ = ib_rating.relative_score2(0.20, None, cov, 0.5, 0.10, {"industry": "electronics", "ticker": "X"}, c)
            self.assertAlmostEqual(med2, -0.10)
            self.assertGreater(sc2, sc)   # 같은 업사이드라도 무리 중앙이 낮으면 상대 점수가 높다
            sc3, _, _, _ = ib_rating.relative_score2(0.20, None, cov, 0.5, 0.10, {"industry": "electronics", "ticker": "X"}, c, hurdle_add=0.10)
            self.assertLess(sc3, sc2)   # 위험 등급 가산은 절대 문턱을 올린다

    def test_risk_tier(self):
        arch = {"key": "growth", "flags": []}
        t, _ = ib_rating.risk_tier(dp_base(), 0.95, arch, 1.0e9)   # 고변동(C) + 소형(+1) → 흑자라 C에서 멈춘다
        self.assertEqual(t, "C")
        t2, _ = ib_rating.risk_tier(dp_base(), 0.95, {"key": "early", "flags": ["loss"]}, 1.0e9)
        self.assertEqual(t2, "S")
        t3, why = ib_rating.risk_tier(dp_base(recurring={"share": 0.9, "years_to_recurring": 0}), 0.70, arch, 5e10)
        self.assertEqual(t3, "A")   # 중간(B) − 가시성 → A
        self.assertTrue(any("가시성" in w for w in why))

    def test_committee_and_conviction(self):
        self.assertEqual(ib_rating.committee("Strong Buy", "보통", "B")[0], "Buy")
        self.assertEqual(ib_rating.committee("Strong Sell", "낮음", "B")[0], "Sell")
        self.assertEqual(ib_rating.committee("Strong Buy", "높음", "S")[0], "Buy")
        self.assertEqual(ib_rating.committee("Strong Buy", "높음", "B")[0], "Strong Buy")
        det = {"variant": {"z": 2.0}, "parts": {"catalyst": {"nearest": (30, "실적")}}}
        dp = dp_base(history={"pe_fwd": [{"value": 10}] * 30}, debate={"final": {"votes": {"a": "Buy", "b": "Buy", "c": "Buy", "d": "Neutral", "e": "Buy"}}})
        lab, sc, parts = ib_rating.conviction("Buy", det, {"rr": 3.5}, 0.3, [{"signal": 0.6}, {"signal": 0.4}], dp, True, 6)
        self.assertEqual(lab, "높음")
        lab2, sc2, _ = ib_rating.conviction("Buy", {"variant": {"z": -1.0}, "parts": {"catalyst": {"nearest": None}}}, {"rr": 1.0}, -0.3, [{"signal": -0.5}], dp_base(), False, 2)
        self.assertEqual(lab2, "낮음")

    def test_tactical(self):
        today = date(2026, 12, 15)
        self.assertEqual(ib_rating.tactical(dp_base(), {}, today)[0], "90일 안 확인 사건 없음")
        dp = dp_base(next_event={"date": (today + timedelta(days=30)).isoformat(), "tag": "4Q 실적"}, call={"tone": "up"},
                     consensus={"revisions_90d": {"eps_fy2027": 0.12}, "surprise": [{"actual": 2, "est": 1}] * 4})
        lab, sc, why = ib_rating.tactical(dp, {"variant": {"z": 1.0}}, today)
        self.assertTrue(lab.startswith("긍정"))
        self.assertGreater(sc, 0.4)

    def test_catalyst_windows(self):
        today = date(2026, 12, 15)
        s = {"cases": [{"name": "기본", "eps": 2.0}], "metric_key": "eps"}
        near = dp_base(next_event={"date": (today + timedelta(days=40)).isoformat(), "tag": "실적"})
        far = dp_base(next_event={"date": (today + timedelta(days=300)).isoformat(), "tag": "실적"})
        a = ib_rating.catalyst_score2(near, 0.1, s, today)
        b = ib_rating.catalyst_score2(far, 0.1, s, today)
        c = ib_rating.catalyst_score2(dp_base(), 0.1, s, today)
        self.assertGreater(a[0], b[0])
        self.assertGreater(b[0], c[0])
        self.assertFalse(c[1])

    def test_grade_with_ctx_keeps_v1_shadow(self):
        bars = [{"c": 100 + (i % 5), "v": 1000} for i in range(260)]
        s = {"upside": 0.2, "rr": 2.0, "downside": -0.2, "cases": [{"name": "기본", "eps": 2.0}], "metric_key": "eps"}
        sel = {"value": 20.0, "anchor": 20.0, "peer_p50": 20.0}
        with mock.patch.object(ib_rating, "coverage", return_value=[]):
            g, det = ib_rating.grade(s, 0.1, dp_base(), sel, bars, None, 0.05, date(2026, 12, 15), [], ctx={"ke": 0.10, "arch": {"key": "growth", "flags": []}, "checks": [], "mcap_usd": 5e9})
        self.assertEqual(det["version"], 2)
        self.assertIn("v1", det)
        self.assertIn(det["risk_tier"], "ABCS")
        g1, d1 = ib_rating.grade(s, 0.1, dp_base(), sel, bars, None, 0.05, date(2026, 12, 15), [])
        self.assertNotIn("version", d1)   # ctx 없으면 옛 계산 그대로


class TestIndustryAxes(unittest.TestCase):
    def setUp(self):
        self.cfg = E.config()

    def test_gap_only_matches_old_rule(self):
        for gap in (-12.0, -5.0, -4.9, 0.0, 4.9, 5.0, 12.0):
            for conf in (0.4, 0.5, 0.7):
                old = E.rate(gap, conf, self.cfg)
                new = E.rate_multi(gap, conf, self.cfg, 0, {}, "x")
                self.assertEqual(old, new[:2], (gap, conf))

    def test_pillars_move_score(self):
        dp = {"logic": {"revisions": [{"metric": "EPS", "window": "30일", "up": 9, "down": 1}],
                        "estimates": [{"chiip": 11.0, "street": 10.0, "period": "FY27", "source": "s", "segment": "a"}],
                        "cycle": [{"name": "B2B", "kind": "선행", "signal": "+1", "read": "개선"}],
                        "valuation_history": [{"name": "X", "multiple": "Fwd P/E", "now": 12, "low": 10, "high": 30, "avg": 18},
                                              {"name": "Y", "multiple": "주가 52주 밴드", "now": 29, "low": 10, "high": 30, "avg": 18}]}}
        p, why = E.pillars(dp, "a")
        self.assertEqual(set(p), {"revisions", "variant", "cycle", "valuation"})
        self.assertGreater(p["valuation"], 0.5)   # 주가 밴드 줄은 빼고 멀티플 밴드만 — 저점 근처
        p_b, _ = E.pillars(dp, "b")
        self.assertNotIn("variant", p_b)          # segment 'a' 전용 추정은 다른 사업군에 쓰지 않는다
        r = E.rate_multi(2.0, 0.6, self.cfg, 0, dp, "a")
        self.assertEqual(r[0], "Attractive")       # 갭만으로는 In-Line(±5%p 미만)이지만 축들이 받쳐 준다
        self.assertEqual(E.rate(2.0, 0.6, self.cfg)[0], "In-Line")
        blocks = E.axes_blocks([{"name": "A", "rule": r[0], "axes": r[2]}])
        self.assertEqual(blocks[0]["type"], "table")


class TestWeeklyCoverage(unittest.TestCase):
    def test_stock_changes(self):
        rows = [{"date": "2026-12-01", "ticker": "AAA", "rating": "Neutral", "price": "10", "upside": "0.1"},
                {"date": "2026-12-15", "ticker": "AAA", "rating": "Buy", "price": "10", "upside": "0.3", "conv": "높음", "tier": "B", "tact": "긍정"},
                {"date": "2026-12-16", "ticker": "BBB", "rating": "Sell", "price": "5", "upside": "-0.2"},
                {"date": "2026-12-10", "ticker": "CCC", "rating": "Buy", "price": "20", "upside": "0.2"},
                {"date": "2026-12-17", "ticker": "CCC", "rating": "Neutral", "price": "20", "upside": "0.05"}]
        out = coverage_changes.stock_changes("2026-W51", rows)
        kinds = {x["ticker"]: x["kind"] for x in out}
        self.assertEqual(kinds, {"AAA": "상향", "BBB": "신규 커버", "CCC": "하향"})
        aaa = next(x for x in out if x["ticker"] == "AAA")
        self.assertAlmostEqual(aaa["prev_pt"], 11.0)
        self.assertAlmostEqual(aaa["pt"], 13.0)
        self.assertEqual(out[0]["kind"], "하향")   # 하향을 먼저 보여 준다
        self.assertIn("13", "\n".join(coverage_changes.md_lines({"_coverage": {"stocks": out, "industries": [], "next": []}})))

    def test_bounds(self):
        self.assertEqual(coverage_changes.bounds("2026-W51"), (date(2026, 12, 14), date(2026, 12, 20)))


class TestThesisTracker(unittest.TestCase):
    def pb(self, extra):
        pts = [{"title": f"P{i}", "claim": "c", "evidence": "e", "variant": "v", **extra} for i in range(3)]
        return {"points": pts, "momentum": [{"status": "완료"}, {"status": "완료"}, {"status": "예정", "check": "x"}, {"status": "예정", "check": "y"}],
                "trade": {"confirm": "a", "invalid": "b"}}

    def test_required_from_gate(self):
        old = {"as_of": "2026-12-15", "playbook": self.pb({})}
        self.assertEqual(playbook_view.check(old), [])
        new = {"as_of": playbook_view.PILLAR_FROM, "playbook": self.pb({})}
        self.assertTrue(any("투자 논리 추적" in e for e in playbook_view.check(new)))
        ok = {"as_of": playbook_view.PILLAR_FROM, "playbook": self.pb({"kvd": "이익률", "kpi": "GPM", "threshold": "45% 이상", "by": "4Q26"})}
        self.assertEqual(playbook_view.check(ok), [])
        bad_kvd = {"as_of": playbook_view.PILLAR_FROM, "playbook": self.pb({"kvd": "기타", "kpi": "GPM", "threshold": "45%", "by": "4Q26"})}
        self.assertTrue(playbook_view.check(bad_kvd))


class TestRationalClip(unittest.TestCase):
    """합리적 멀티플이 동종 중앙의 3배를 넘어도 0으로 끄지 않고 3배에서 자른다(2026-12-15 마스터 지시 "고쳐" — STRL 불연속)"""
    def fund(self, ratio):
        import multiples
        import report_layout
        m = {"basis": "pe_fwd", "sentiment": {"n": 5}, "peers": [{"pe_fwd": v} for v in (8.0, 9.0, 10.0, 11.0, 12.0)],
             "horizons": [{"h": 1, "key": "pe_fwd", "label": "Fwd 1Y P/E", "current": 10.0, "peer_range": {"p50": 10.0}, "rational": {"p50": 10.0 * ratio}}]}
        sel = multiples.select_multiple(m, {}, report_layout.config()["multiple_select"])
        return float(sel["rows"][1][1].rstrip("%")) / 100, sel["rows"][1][2]

    def test_monotone_through_band_edge(self):
        f25, _ = self.fund(2.5)
        f4, why = self.fund(4.0)
        self.assertGreaterEqual(f4, f25)        # 예전엔 3배 밖이면 0 — DCF가 좋아질수록 목표가가 내려갔다
        self.assertGreater(f4, 0.15)
        self.assertIn("잘라 인정", why)
        f_low, why_low = self.fund(0.1)
        self.assertLess(f_low, -0.15)
        self.assertIn("1/3배", why_low)


class TestPremiumEligibility(unittest.TestCase):
    """텐배거 프리미엄 자격(2026-12-15 마스터 지시 "피어그룹 레인지든 중앙값이든 이를 벗어나는 멀티플을 부여받는 게 텐배거 종목으로서 자격")"""
    def dp(self, **kw):
        d = {"multiples_now": {"pe_fwd": 20.0, "pe_fwd2": 14.0, "pe_fwd3": 10.0}, "tax": 0.2,
             "financials": {"ebit_ttm": 0.3, "invested_capital": 1.0},
             "moat": {"items": [{"kind": "a", "verdict": "강함", "evidence": "10-K"}, {"kind": "b", "verdict": "강함", "evidence": "콜"}]},
             "narrative": {"stage": "확산", "crowding": "보통"}, "consensus": {"revisions_90d": {"eps_fy2027": 0.1}},
             "recurring": {"share": 0.7, "years_to_recurring": 0}, "guru": {"views": {k: {"verdict": "pass"} for k in "abcde"}}}
        d.update(kw)
        return d

    peers = [{"pe_fwd": v, "pe_fwd2": v / 1.1, "roic": 0.1} for v in (12.0, 14.0, 16.0, 18.0, 20.0)]

    def test_tiers_and_mandatory_growth(self):
        import premium
        cr = premium.criteria(self.dp(), "pe_fwd", self.peers)
        self.assertTrue(cr["growth"][0])
        self.assertEqual(premium.tier(cr)[0], 3)
        slow = self.dp(multiples_now={"pe_fwd": 20.0, "pe_fwd2": 19.0})
        self.assertEqual(premium.tier(premium.criteria(slow, "pe_fwd", self.peers))[0], 0)   # 성장 우위 없으면 다른 근거가 다 있어도 0
        crowded = self.dp(narrative={"stage": "과밀", "crowding": "높음"})
        self.assertLessEqual(premium.tier(premium.criteria(crowded, "pe_fwd", self.peers))[0], 1)

    def test_apply_opens_upper_but_capped(self):
        import premium
        v, row, det = premium.apply(30.0, 16.0, 20.0, 0.15, self.dp(), "pe_fwd", self.peers, {"p75": 200.0}, 5)
        self.assertGreater(v, 20.0 * 1.15)                 # 동종 최고 × 1.15를 넘을 수 있다
        self.assertLessEqual(v, 16.0 * 3.0 + 1e-9)         # 정당화 배수는 동종 중앙 3배를 넘지 않는다
        self.assertLessEqual(v, 20.0 * (1 + 1.20) + 1e-9)
        v0, row0, det0 = premium.apply(30.0, 16.0, 20.0, 0.15, self.dp(multiples_now={"pe_fwd": 20.0, "pe_fwd2": 19.0}), "pe_fwd", self.peers, None, 5)
        self.assertAlmostEqual(v0, 23.0)                   # 자격 없으면 옛 폭


if __name__ == "__main__":
    unittest.main()
