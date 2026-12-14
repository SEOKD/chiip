"""업사이드 모델 IB 12개월 관행 정렬(ADR-054, 2026-12-14 마스터 승인 "All four now") — 배수 괴리 지속·판단 조정 근거·기본 시나리오 목표·가시성·커버리지 전환"""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for sub in ("scripts/valuation/v2", "scripts/tenbagger"):
    sys.path.insert(0, str(ROOT / sub))
import ib_rating  # noqa: E402
import multiples  # noqa: E402
import report_layout  # noqa: E402
import scenario_prob  # noqa: E402
import target_price  # noqa: E402

CFG = report_layout.config()["multiple_select"]


def mm(cur1, cur2=None, peers=(18.0, 20.0, 22.0)):
    hz = [{"h": 1, "key": "pe_fwd", "label": "Fwd 1Y P/E", "current": cur1, "peer_range": {"p50": 20.0}}]
    if cur2:
        hz.append({"h": 2, "key": "pe_fwd2", "label": "Fwd 2Y P/E", "current": cur2, "peer_range": {"p50": 18.0}})
    return {"basis": "pe_fwd", "horizons": hz, "peers": [{"ticker": f"P{i}", "pe_fwd": v} for i, v in enumerate(peers)]}


class TestReversion(unittest.TestCase):
    def test_premium_half_persists(self):   # 재평가 없을 때 12개월 뒤 배수 = Fwd 2Y 30 × 1.1 = 33 → 앵커 20과의 괴리 절반
        sel = multiples.select_multiple(mm(40.0, 30.0), {}, CFG)
        self.assertAlmostEqual(sel["anchor"], 20.0, places=4)
        self.assertAlmostEqual(sel["value"], 20.0 * (33.0 / 20.0) ** 0.5, places=3)
        self.assertTrue(any("배수 괴리 지속" in r[0] for r in sel["rows"]))

    def test_discount_half_persists(self):   # 싼 종목도 절반만 올라간다
        sel = multiples.select_multiple(mm(10.0, 9.0), {}, CFG)
        self.assertLess(sel["value"], 20.0)
        self.assertGreater(sel["value"], 9.0 * 1.1)

    def test_growth_premium_not_double_counted(self):   # 고성장주: Fwd 1Y 39배라도 Fwd 2Y 19배면 12개월 뒤 기준은 20.9배
        sel = multiples.select_multiple(mm(38.9, 18.9), {}, CFG)
        self.assertLess(sel["value"], 21.0)

    def test_distorted_multiple_skipped(self):   # 이익 왜곡 구간(P/E 100 위)은 괴리 지속을 하지 않는다
        sel = multiples.select_multiple(mm(150.0, 120.0), {}, CFG)
        self.assertAlmostEqual(sel["value"], sel["anchor"])

    def test_fallback_to_own_ratio(self):   # 동종 2년 뒤 배수가 모자라 분류가 없으면 대상 Fwd 2Y ÷ Fwd 1Y 비율
        sel = multiples.select_multiple(mm(40.0), {"multiples_now": {"pe_fwd": 40.0, "pe_fwd2": 30.0}}, CFG)
        self.assertAlmostEqual(sel["value"], 20.0 * (33.0 / 20.0) ** 0.5, places=3)


class TestJudge(unittest.TestCase):
    def test_no_evidence_no_judge(self):
        sel = multiples.select_multiple(mm(20.0, 18.0), {"multiple_view": {"adj": -0.1, "why": "실행 할인"}}, CFG)
        row = next(r for r in sel["rows"] if r[0] == "사이클·실행 판단")
        self.assertEqual(row[1], "+0%")
        self.assertIn("근거(evidence)", row[2])

    def test_evidence_capped(self):
        sel = multiples.select_multiple(mm(20.0, 18.0), {"multiple_view": {"adj": -0.3, "why": "가격 인하", "evidence": "4Q ASP −12%(10-Q)"}}, CFG)
        row = next(r for r in sel["rows"] if r[0] == "사이클·실행 판단")
        self.assertEqual(row[1], "-10%")


class TestTarget(unittest.TestCase):
    S = {"price": 100.0, "base": 120.0, "bull": 160.0, "bear": 70.0, "sym": "$",
         "cases": [{"name": "약세", "prob": 0.4, "multiple": 15, "eps": 4.0}, {"name": "기본", "prob": 0.4, "multiple": 20, "eps": 6.0}, {"name": "강세", "prob": 0.2, "multiple": 25, "eps": 6.4}]}

    def test_target_is_base(self):
        cfg = dict(report_layout.config()["target_price"], anchor="base")
        pt = target_price.build(self.S, None, 0.1, "컨센서스", None, [], 0.0, 1.0, cfg)
        self.assertEqual(pt["target"], 120.0)
        self.assertLess(pt["weighted_mod"], 120.0)
        self.assertIn("기본 시나리오", pt["place"])

    def test_weighted_mode_kept(self):
        cfg = dict(report_layout.config()["target_price"], anchor="weighted")
        pt = target_price.build(self.S, None, 0.1, "컨센서스", None, [], 0.0, 1.0, cfg)
        self.assertNotEqual(pt["target"], 120.0)


class TestVisibility(unittest.TestCase):
    def test_recurring_and_backlog(self):
        v, why = scenario_prob.visibility({"recurring": {"share": 0.95, "years_to_recurring": 0}, "backlog": {"coverage_next_fy": 0.7}})
        self.assertAlmostEqual(v, 0.95)
        self.assertIn("반복 매출", why)

    def test_backlog_months_half(self):
        v, _ = scenario_prob.visibility({"recurring": {"none": "프로젝트"}, "backlog": {"conversion_months": 12}})
        self.assertAlmostEqual(v, 0.5)

    def test_none(self):
        self.assertEqual(scenario_prob.visibility({})[0], 0.0)


class TestCoverage(unittest.TestCase):
    def _ledger(self, rows):
        f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8", newline="")
        w = csv.DictWriter(f, ["date", "ticker", "rating", "upside", "ib", "pt"])
        w.writeheader()
        w.writerows(rows)
        f.close()
        return Path(f.name)

    def test_legacy_rows_rolled(self):
        old = ib_rating.LEDGER
        try:
            ib_rating.LEDGER = self._ledger([{"date": "2099-01-01", "ticker": "A", "rating": "Neutral", "upside": "0.0", "ib": "0", "pt": ""},
                                             {"date": "2099-01-01", "ticker": "B", "rating": "Buy", "upside": "0.3", "ib": "0.3", "pt": "12m"}])
            cov = dict((t, u) for t, _, u, _ in ib_rating.coverage(__import__("datetime").date(2099, 1, 2), 180, 0.22, 10))
            self.assertAlmostEqual(cov["A"], 0.22)
            self.assertAlmostEqual(cov["B"], 0.3)
            only = ib_rating.coverage(__import__("datetime").date(2099, 1, 2), 180, 0.22, 1)   # 새 기준 행이 충분하면 옛 행은 뺀다
            self.assertEqual([x[0] for x in only], ["B"])
        finally:
            ib_rating.LEDGER = old


if __name__ == "__main__":
    unittest.main()
