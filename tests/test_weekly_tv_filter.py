"""Weekly 유럽·일본·한국 주간 상승률 — TradingView 한 번 호출 + 스크립트 거르기(2026-12-19 마스터 지시)"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar" / "markets"))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
import weekly_movers as W  # noqa: E402

CFG = {"fx_fallback_per_usd": {"GBX": 78, "KRW": 1400, "JPY": 150},
       "tradingview": {"min_turnover_usd": {"EU": 3_000_000, "KR": 5_000_000, "JP": 5_000_000}, "min_price": {"GBX": 50, "KRW": 1000, "JPY": 100}},
       "regions": [{"key": "EU", "count": 2}, {"key": "JP", "count": 2}, {"key": "KR", "count": 2}]}


def row(sym, pct, px, vol, cur, name="X"):
    return {"symbol": sym, "change|1W": pct, "close": px, "average_volume_30d_calc": vol, "currency": cur, "description": name}


class TvFilter(unittest.TestCase):
    def test_eu_turnover_and_price_floor(self):
        rows = [row("LSE:PNY", 90, 30, 9e7, "GBX"),            # 30펜스 — 주가 하한
                row("LSE:TINY", 80, 500, 1000, "GBX"),          # 거래대금 미달
                row("LSE:RSW", 18, 5630, 102548, "GBX", "Renishaw plc"),
                row("LSE:CCC", 13, 4970, 257718, "GBX", "Computacenter Plc"),
                row("LSE:SPAC", 50, 1000, 1e6, "GBX", "Foo Acquisition Corp")]
        out = W.tv_filter(rows, "EU", CFG)
        self.assertEqual([r["ticker"] for r in out], ["RSW", "CCC"])
        self.assertEqual(out[0]["rank"], 1)

    def test_jp_topix_size(self):
        rows = [row("TSE:6721", 61, 166, 5.9e6, "JPY"), row("TSE:9984", 27, 4229, 8.7e7, "JPY"), row("TSE:6857", 14, 29285, 2.2e7, "JPY")]
        out = W.tv_filter(rows, "JP", CFG, sizes={"6721": "-", "9984": "1", "6857": "2"})
        self.assertEqual([r["ticker"] for r in out], ["9984", "6857"])

    def test_kr_turnover(self):
        rows = [row("KRX:000700", 103, 12840, 211734, "KRW"), row("KRX:053800", 51, 325000, 863732, "KRW", "AhnLab, Inc.")]
        self.assertEqual([r["ticker"] for r in W.tv_filter(rows, "KR", CFG)], ["053800"])


if __name__ == "__main__":
    unittest.main()
