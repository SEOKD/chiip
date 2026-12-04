"""운전자본 절 — 현금전환주기·집약도·성장 효율(마스터 지시 2026-12-04)"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "tenbagger"))
import wc_view as wv  # noqa: E402

QS = ["1Q24", "2Q24", "3Q24", "4Q24", "1Q25", "2Q25", "3Q25", "4Q25", "1Q26", "2Q26", "3Q26", "4Q26"]


def dp(grow=True, nwc_up=True):
    H = []
    for i, q in enumerate(QS):
        rev = 100 + (10 * i if grow else -3 * i)
        ar = rev * (0.5 + (0.02 * i if nwc_up else 0))   # 매출채권 일수가 늘거나 그대로
        H.append({"q": q, "rev": rev, "cogs": rev * 0.5, "ebit": rev * 0.3,
                  "bal": {"ar": ar if nwc_up else (90 - 8 * i), "inv": rev * 0.5 * 1.0, "ap": rev * 0.5 * 0.5}})
    return {"assets": {"hist": H, "unit": "$M"}}


class TestWC(unittest.TestCase):
    def setUp(self):
        self.p = mock.patch.object(wv.arv, "forecast", return_value=([], None))
        self.p.start()

    def tearDown(self):
        self.p.stop()

    def test_ccc_identity(self):
        r = wv.rows(dp())[-1]
        self.assertAlmostEqual(r["ccc"], r["dso"] + r["dio"] - r["dpo"])
        self.assertAlmostEqual(r["dio"], 91.25)   # 재고 = 분기 원가 1배
        self.assertAlmostEqual(r["dpo"], 45.625)

    def test_growth_efficiency(self):
        r = wv.rows(dp())[-1]
        self.assertGreater(r["d_nwc"], 0)
        s = wv.efficiency(r, lambda v: f"{v:.0f}")
        self.assertIn("운전자본 1달러당 영업이익", s)

    def test_self_funded_growth(self):
        r = wv.rows(dp(nwc_up=False))[-1]
        self.assertLess(r["d_nwc"], 0)
        self.assertIn("성장 자금", wv.efficiency(r, lambda v: f"{v:.0f}"))

    def test_section_charts(self):
        s = wv.section(dp())
        titles = [b["chart"]["title"] for b in s["blocks"] if b["type"] == "chart"]
        self.assertTrue(all(t.startswith("운전자본") for t in titles))   # 한눈에 보기 자리 규칙(report_layout)
        self.assertEqual(len(titles), 2)

    def test_no_data(self):
        self.assertIsNone(wv.section({"assets": {"hist": []}}))


if __name__ == "__main__":
    unittest.main()
