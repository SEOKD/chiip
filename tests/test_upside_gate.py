"""Analysis 업사이드 +10% 관문(마스터 지시 2026-11-29 "업사이드가 +10% 이상인 종목만 다뤄라")"""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "tenbagger"))
import pick_report as pr  # noqa: E402


class TestLowUpside(unittest.TestCase):
    def test_ledger_upside_and_price_rescale(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            led = root / "knowledge" / "models" / "tenbagger"
            led.mkdir(parents=True)
            (led / "rating_ledger.csv").write_text(
                "date,ticker,rating,rule_rating,price,upside,rr\n"
                "2026-11-20,AAA,Neutral,Neutral,,-0.05,1\n"        # 가격 없음 → 원장 업사이드 그대로(미달)
                "2026-11-20,BBB,Buy,Buy,100,0.30,2\n"              # 지금 125 → 130/125-1 = +4%(미달)
                "2026-11-20,CCC,Buy,Buy,100,0.30,2\n"              # 가격 파일 없음 → +30%(통과)
                "2026-05-01,DDD,Sell,Sell,,-0.40,1\n", encoding="utf-8")   # 120일 넘음 → 거르지 않는다
            pf = root / "knowledge" / "models" / "valuation" / "prices"
            pf.mkdir(parents=True)
            (pf / "us-bbb.csv").write_text("date,close,volume\n2026-11-28,125,0\n", encoding="utf-8")
            uni = {"us-aaa": {"ticker": "AAA"}, "us-bbb": {"ticker": "BBB"}, "us-ccc": {"ticker": "CCC"}, "us-ddd": {"ticker": "DDD"}}
            with mock.patch.object(pr, "ROOT", root):
                low = pr.low_upside(date(2026, 11, 29), uni)
        self.assertEqual(low, {"AAA", "us-aaa", "BBB", "us-bbb"})

    def test_upside_block_is_two_weeks(self):
        self.assertEqual(pr._hours("업사이드 -3.0% < +10%"), 24 * 14)
        self.assertEqual(pr.MIN_UPSIDE, 0.10)

    def test_low_upside_is_reported_and_text_repaired(self):
        bad = "업사이드 -18.5% < +10%".encode("utf-8").decode("utf-8", "surrogateescape")
        with tempfile.TemporaryDirectory() as t, mock.patch.object(pr, "BLOCKED", Path(t) / "b.json"),                 mock.patch.object(pr, "report_low") as rep:
            pr.block("co-x", bad)
            saved = (Path(t) / "b.json").read_text(encoding="utf-8")
        rep.assert_called_once_with("co-x", "업사이드 -18.5% < +10%")
        self.assertIn("업사이드 -18.5%", saved)


if __name__ == "__main__":
    unittest.main()
