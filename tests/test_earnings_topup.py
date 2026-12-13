"""미국 실적 일정 Finnhub 보충(2026-12-13, ADR-053) — Fiscal 행이 있으면 넣지 않고, 지난 보충 행은 새 값으로 바꾼다"""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
from markets import earnings_calendar as ec  # noqa: E402

WL = [{"id": "us-aaa", "code": "AAA.US", "region": "US"}, {"id": "us-bbb", "code": "BBB.US", "region": "US"}]


class T(unittest.TestCase):
    def test_et_utc_dst(self):
        self.assertEqual(ec._et_utc(date(2026, 12, 16), (16, 30)).hour, 21)   # 겨울 EST
        self.assertEqual(ec._et_utc(date(2026, 7, 16), (16, 30)).hour, 20)    # 여름 EDT

    def test_topup(self):
        data = {"events": [{"key": "NASDAQ_AAA", "ticker": "AAA", "date": "2026-12-16", "period": "Q1 2027", "q": "us"},
                           {"key": "NASDAQ_BBB", "ticker": "BBB", "date": "2026-12-18", "period": "Q4 2026", "q": "us", "src": "finnhub"}]}
        rows = [{"symbol": "AAA", "date": "2026-12-17", "hour": "amc", "quarter": 1, "year": 2027},
                {"symbol": "BBB", "date": "2026-12-19", "hour": "bmo", "quarter": 4, "year": 2026},
                {"symbol": "ZZZ", "date": "2026-12-19", "hour": "bmo", "quarter": 4, "year": 2026}]
        with mock.patch.object(ec, "_us_key", side_effect=lambda t, w: f"NASDAQ_{t}"), mock.patch.object(ec, "FISCAL", Path(tempfile.mkdtemp()) / "cal.json"):
            n = ec.finnhub_topup(rows=rows, data=data, wl=WL)
        self.assertEqual(n, 1)   # AAA는 Fiscal 행이 있어 건너뜀, ZZZ는 감시 밖
        b = [e for e in data["events"] if e["ticker"] == "BBB"]
        self.assertEqual((len(b), b[0]["date"], b[0]["session"], b[0]["utc"]), (1, "2026-12-19", "before_open", "2026-12-19T13:30:00Z"))


if __name__ == "__main__":
    unittest.main()
