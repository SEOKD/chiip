"""Chiip IB Conference — 일정 정규화·전사 대기 매칭 시험(마스터 지시 2026-12-04)"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "radar"))
import ib_conf as I  # noqa: E402

NOW = datetime(2026, 12, 4, 12, 0, tzinfo=timezone.utc)


class TestNames(unittest.TestCase):
    def test_host_and_grouping(self):
        a = "Ceva at UBS Global Technology and AI Conference (Scottsdale, AZ)"
        b = "30th Annual UBS Global Technology and AI Conference Transcript - Seeking Alpha"
        c = "Seagate Technology Holdings plc (STX) Presents at 30th Annual UBS Global Technology and AI Conference"
        self.assertEqual({I.host_of(x) for x in (a, b, c)}, {"UBS"})
        keys = {I.conf_key(I.conf_name(x, "Ceva"), "UBS", "2026-12-02") for x in (a, b, c)}
        self.assertEqual(len(keys), 1)                    # 표기가 달라도 같은 행사
        self.assertNotEqual(I.conf_key(I.conf_name("UBS Global Industrials and Transportation Conference"), "UBS", "2026-12-02"), keys.pop())
        self.assertIsNone(I.host_of("AWS re:Invent 2026 (Las Vegas)"))
        self.assertIsNone(I.host_of("Investor Day 2026"))

    def test_ticker_A_does_not_eat_letters(self):   # 2026-12-04 — 수집함 티커 'A'가 제목의 a를 지웠다
        self.assertIn("Evercore", I.conf_name("Agilent Technologies, Inc. (A) Presents at 9th Annual Evercore ISI HealthCONx Conference Transcript", ""))


class TestFlow(unittest.TestCase):
    def setUp(self):
        self.st = {}
        self.p = [mock.patch.object(I.common, "load_state", side_effect=lambda *a, **k: self.st),
                  mock.patch.object(I.common, "save_state", side_effect=lambda n, d: self.st.update(d)),
                  mock.patch.object(I, "_tier", return_value=0)]
        for x in self.p:
            x.start()

    def tearDown(self):
        for x in self.p:
            x.stop()

    def test_wait_then_found(self):
        ids = {"NASDAQ_SNDK": "co-sandisk"}
        I.add_event(self.st, "NASDAQ_SNDK", "Sandisk", "2026-12-02", "2026-12-02T17:15:00Z", "UBS 30th Annual Global Technology and AI Conference", "fiscal", ids)
        I.add_event(self.st, "NASDAQ_XYZ", "Xyz", "2026-12-02", None, "UBS Global Technology and AI Conference", "fiscal", ids)   # 감시 밖 = 일정만
        I.roll(self.st, NOW)
        ev = self.st["events"]
        self.assertEqual(ev["NASDAQ_SNDK|2026-12-02|UBS"]["status"], "wait")
        self.assertEqual(ev["NASDAQ_XYZ|2026-12-02|UBS"]["status"], "listed")
        self.assertEqual([x["ticker"] for x in I.to_check(self.st, NOW)], ["SNDK"])
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "p.json"
            f.write_text(json.dumps({"SNDK": [["803755", "2026-12-02", "30th Annual UBS Global Technology and AI Conference", True],
                                              ["766208", "2026-11-17", "AGM 2026", True]]}), encoding="utf-8")
            got = I.put(f, NOW)
        self.assertEqual([(r["ticker"], r["event_id"]) for r in got], [("SNDK", "803755")])
        self.assertEqual(I.to_check(self.st, NOW), [])

    def test_unscheduled_ib_transcript_is_picked_up(self):
        ids = {"NASDAQ_TTMI": "co-ttm"}
        I.add_event(self.st, "NASDAQ_TTMI", "TTM", "2026-12-02", None, "UBS Global Technology and AI Conference 2026", "fiscal", ids)
        I.roll(self.st, NOW)
        with mock.patch.object(I, "_ids", return_value=ids), tempfile.TemporaryDirectory() as d:
            f = Path(d) / "p.json"
            f.write_text(json.dumps({"TTMI": [["821823", "2026-12-01", "The BofA Securities Leveraged Finance Conference", True]]}), encoding="utf-8")
            got = I.put(f, NOW)
        self.assertEqual([(r["host"], r["event_id"]) for r in got], [("Bank of America", "821823")])


if __name__ == "__main__":
    unittest.main()
