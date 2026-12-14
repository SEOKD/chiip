"""리포트 대기열 수동 지시 (마스터 지시 2026-11-02)"""
import csv
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "tenbagger"))
import pick_report as pr  # noqa: E402


class TestQueue(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        self.queue, self.log = d / "q.txt", d / "log.csv"
        with self.log.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=pr.FIELDS)
            w.writeheader()
            w.writerow({"date": "2026-10-30", "id": "co-ttm", "ticker": "TTMI", "html": "x", "view": "v"})
        for name, value in (("QUEUE", self.queue), ("LOG", self.log)):
            p = mock.patch.object(pr, name, value)
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(pr, "_universe", lambda: {"co-ttm": {"id": "co-ttm", "name": "TTM", "ticker": "TTMI"}})
        p.start()
        self.addCleanup(p.stop)

    def pick(self, text):
        self.queue.write_text(text, encoding="utf-8")
        return pr.pick(date(2026, 11, 2))

    def test_forced_line_passes_repeat_rule(self):
        got = self.pick("TTMI | reissue | 20261030_TTMI\n")
        self.assertEqual((got["id"], got["mode"], got["note"]), ("co-ttm", "reissue", "20261030_TTMI"))

    def test_plain_line_keeps_repeat_rule(self):
        got = self.pick("TTMI\nco-new\n")
        self.assertEqual(got["id"], "co-new")
        self.assertNotIn("mode", got)

    def test_unknown_ticker_gets_us_id(self):
        got = self.pick("SDRL | new | \n")
        self.assertEqual((got["id"], got["ticker"]), ("us-sdrl", "SDRL"))

    def test_done_removes_forced_line(self):
        self.queue.write_text("TTMI | reissue | 20261030_TTMI\nORCL | new | 메모\n", encoding="utf-8")
        pr.done("co-ttm", "TTMI", "x.html", "판단", date(2026, 11, 2))
        self.assertEqual(self.queue.read_text(encoding="utf-8"), "ORCL | new | 메모\n")


class TestReportedBefore(unittest.TestCase):
    """ADR id와 본주 id를 한 회사로 — us-asx는 co-ase(ASX)를 쓴 적 있으면 신규가 아니다(2026-12-13)"""
    def test_adr_pair(self):
        m = {"co-ase": {"ticker": "ASX"}}
        self.assertTrue(pr.reported_before("us-asx", "ASX", {"co-ase", "ASX"}, m))
        self.assertTrue(pr.reported_before("us-asx", "", {"co-ase"}, m))
        self.assertFalse(pr.reported_before("us-geo", "GEO", {"co-ase", "ASX"}, m))


class TestEventPick(unittest.TestCase):
    """기존 종목 이벤트 → 재산정 알파 5.0 이상 → 리포트 후보(2026-12-13, ADR-051)"""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        d = Path(self.tmp.name)
        self.log, self.ev = d / "log.csv", d / "ev.csv"
        with self.log.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=pr.FIELDS)
            w.writeheader()
            w.writerow({"date": "2026-12-01", "id": "co-old", "ticker": "OLD", "html": "x", "view": "v"})
            w.writerow({"date": "2026-12-12", "id": "co-fresh", "ticker": "FRS", "html": "x", "view": "v"})
        with self.ev.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["date", "id", "events", "alpha_before", "reason"])
            w.writeheader()
            w.writerow({"date": "2026-12-10", "id": "co-old", "events": "어닝", "alpha_before": "4.6", "reason": "r"})
            w.writerow({"date": "2026-12-10", "id": "co-fresh", "events": "M&A", "alpha_before": "5.5", "reason": "r"})
            w.writerow({"date": "2026-12-11", "id": "co-wait", "events": "MOU", "alpha_before": "5.0", "reason": "r"})
        for name, value in (("LOG", self.log), ("EVENT_LOG", self.ev)):
            p = mock.patch.object(pr, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_rescored_after_event_and_after_last_report(self):
        rows = {"co-old": {"total": 5.6, "scored_on": "20261211"}, "co-fresh": {"total": 6.0, "scored_on": "20261211"},
                "co-wait": {"total": 6.5, "scored_on": "20261101"}}
        hit = pr.event_pick(date(2026, 12, 13), {}, set(), rows, 5.0)
        self.assertEqual(hit["id"], "co-old")   # co-fresh는 사건 뒤 이미 리포트, co-wait는 아직 재산정 전
        self.assertIn("기존 종목 이벤트", hit["reason"])
        self.assertIsNone(pr.event_pick(date(2026, 12, 13), {}, {"co-old"}, rows, 5.0))


class TestAnyGrade(unittest.TestCase):
    """2026-12-14 마스터 지시 "알파 점수 최상위권 종목 두 개를 업사이드와 Neutral과 무관하게 … 신규 종목 위주로" """
    def test_gate_block_reasons(self):
        self.assertTrue(pr.gate_block("IB식 등급 Neutral(종합 -0.3, 업사이드 -23.4%, 손익비 0.6)"))
        self.assertTrue(pr.gate_block("업사이드 사전 관문 — Fwd 1Y P/E 20.7배 vs 동종 6곳 중앙 21.7배"))
        self.assertTrue(pr.gate_block("업사이드 -27.9% < +10%"))
        self.assertFalse(pr.gate_block("업사이드 사전 관문 — 매출·선행 이익이 없는 개발 단계 회사라 Fwd 1Y 이익 배수가 없다"))   # 데이터 문제
        self.assertFalse(pr.gate_block("TradingView 일일 한도"))
        self.assertFalse(pr.gate_block("알파 4.6 < 5.0"))

    def test_blocked_ids_skip_gate_blocks(self):
        import json
        from datetime import datetime
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "blocked.json"
            at = datetime.now().isoformat(timespec="minutes")
            f.write_text(json.dumps({"us-neu": {"at": at, "why": "IB식 등급 Neutral(종합 0.1)"},
                                     "us-dat": {"at": at, "why": "데이터: Fiscal.ai 주간 한도"}}, ensure_ascii=False), encoding="utf-8")
            with mock.patch.object(pr, "BLOCKED", f):
                with mock.patch.object(pr, "ANY_GRADE", True):
                    self.assertEqual(pr.blocked_ids(), {"us-dat"})
                with mock.patch.object(pr, "ANY_GRADE", False):
                    self.assertEqual(pr.blocked_ids(), {"us-neu", "us-dat"})

    def _fresh(self, alpha_top):
        rows = {"us-aaa": {"total": 5.2, "scored_on": "20261213"}, "us-bbb": {"total": 6.4, "scored_on": "20261202"}}
        with mock.patch.object(pr, "ALPHA_TOP", alpha_top), \
                mock.patch.object(pr, "script_tiers", lambda today, ids: {"us-aaa": "A", "us-bbb": "N"}), \
                mock.patch.object(pr, "ever_reported", lambda: set()), \
                mock.patch.object(pr, "pulse_hits", lambda today: {}), \
                mock.patch.object(pr, "adr_map", lambda: {}):
            return pr.fresh_pick(date(2026, 12, 14), {}, set(), rows, 5.0)

    def test_alpha_first(self):
        hit = self._fresh(True)
        self.assertEqual(hit["id"], "us-bbb")   # 스크립트 등급 N이어도 알파 6.4가 5.2보다 먼저
        self.assertIn("2종목 중 최고", hit["reason"])
        self.assertEqual(self._fresh(False)["id"], "us-aaa")   # 옛 순서는 스크립트 A 먼저

    def test_n_lists_distinct_picks(self):
        import io
        import json
        pool = [{"id": "us-aaa", "ticker": "AAA"}, {"id": "us-bbb", "ticker": "BBB"}, {"id": "us-ccc", "ticker": "CCC"}]

        def fake(today=None, exclude=()):
            return next((p for p in pool if p["id"] not in exclude), {"id": None})
        buf = io.StringIO()
        with mock.patch.object(pr, "pick", fake), mock.patch.object(sys, "stdout", buf):
            buf.reconfigure = lambda **k: None
            pr.main(["--n"])
        self.assertEqual([x["id"] for x in json.loads(buf.getvalue())], ["us-aaa", "us-bbb"])   # PER_RUN = 2


if __name__ == "__main__":
    unittest.main()
