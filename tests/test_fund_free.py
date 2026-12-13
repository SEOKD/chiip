"""무료 키 API 펀더멘털 채널(2026-12-13, ADR-052) — Finnhub만 열린 중소형주도 펀더멘털 한 줄이 나온다, FMP 402는 종목만 건너뛴다"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "radar"))
import fund_free as F  # noqa: E402

FH = {"recommendation": [{"period": "2026-12-01", "strongBuy": 4, "buy": 10, "hold": 2, "sell": 0, "strongSell": 0}],
      "surprise": [{"period": "2026-09-30", "actual": 0.55, "estimate": 0.49, "surprisePercent": 12.34}],
      "metric": {"metric": {"forwardPE": 16.6, "evEbitdaTTM": 11.3, "evRevenueTTM": 1.88, "operatingMarginTTM": 14.48, "revenueGrowthTTMYoy": 29.07,
                            "marketCapitalization": 2674.4, "enterpriseValue": 2132.6, "revenuePerShareTTM": 15.43, "epsTTM": 1.63, "52WeekHigh": 127.2}},
      "profile2": {"shareOutstanding": 69.65, "finnhubIndustry": "Semiconductors"}, "fh_quote": {"c": 38.2}}


class T(unittest.TestCase):
    def test_finnhub_only_summary(self):
        d = F.summarize("ACMR", FH, [], "2026-12-13")
        self.assertEqual((d["price"], d["pe_fwd"], d["ev_ebitda"], d["n_analysts"]), (38.2, 16.6, 11.3, 16))
        self.assertAlmostEqual(d["op_margin"], 0.1448)
        self.assertAlmostEqual(d["rev_ttm"] / 1e6, 15.43 * 69.65, places=3)
        self.assertEqual(d["surprises"], [12.3])
        self.assertIsNone(d["target_mean"])   # 목표가는 Finnhub 무료 범위 밖 — 지어 채우지 않는다
        line = F.fund_line(d)
        self.assertEqual(line["key"], "ACMR")
        self.assertIn("src", line)

    def test_fmp_402_skips_ticker_not_source(self):
        tmp = Path(tempfile.mkdtemp())

        def get(url):
            if "financialmodelingprep" in url:
                raise Exception("HTTP Error 402: Payment Required")
            return {}
        with mock.patch.object(F, "CACHE", tmp), mock.patch.object(F, "FMP_NO", tmp / "no.json"), \
                mock.patch.object(F.md, "_ok", return_value=True), mock.patch.object(F.md, "_pace", return_value=True), \
                mock.patch.object(F.md, "_spend"), mock.patch.object(F.md, "_off") as off:
            raw, missing = F.fetch("ZZZQ", get=get, env={"FMP_API_KEY": "x", "FINNHUB_API_KEY": "y"})
        off.assert_not_called()
        self.assertIn("ZZZQ", (tmp / "no.json").read_text(encoding="utf-8"))
        self.assertEqual(missing, [])
        self.assertIn("metric", raw)


if __name__ == "__main__":
    unittest.main()
