"""Fiscal.ai·Easyconomics 장부·캐시·속도 훅과 한도 초기화 시각(2026-12-13, ADR-052)"""
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".claude" / "hooks"))
import connector_budget as B  # noqa: E402
import connector_watch as W  # noqa: E402

FISCAL = "mcp__4056a804-908b-4b7a-b720-ace3a2bcabc9__execute_code"
EASY = "mcp__easyconomics__company_profile"
CFG = {"budgets": {"fiscal": {"weekly": 10000, "daily": 3000, "calib": 1.0, "deny_over": 1.25, "share": {"chiip-pulse": 0.3, "other": 0.1}},
                   "easyconomics": {"daily": 3}},
       "cache_ttl_min": {"fiscal": {"execute_code": 120}, "easyconomics": {"company_profile": 360, "default": 0}}}


class T(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        for k, v in (("CACHE", d / "c"), ("DOWN", d / "down.json"), ("STATE", d / "u.json")):
            p = mock.patch.object(B, k, v)
            p.start()
            self.addCleanup(p.stop)
        self.d = d
        self.now = datetime(2026, 12, 16, 3, 0, tzinfo=timezone.utc)   # 수요일

    def pre(self, tool, args, task=None, st=None):
        with mock.patch.object(B, "task_of", return_value=task):
            return B.check_pre({"tool_name": tool, "tool_input": args}, self.now, CFG, st if st is not None else {})

    def test_estimate(self):
        code = 'const K=["NYSE_A","NASDAQ_B","NYSE_C"]; codemode.company_profile({companyKey:k}); codemode.company_estimates({companyKey:k})'
        self.assertEqual(B.est_requests("fiscal", FISCAL, {"code": code}), 6)
        self.assertEqual(B.est_requests("easyconomics", EASY, {"ticker": "A"}), 1)

    def test_cache_hit_and_nocache(self):
        B.post({"tool_name": EASY, "tool_input": {"ticker": "NVDA"}, "tool_response": {"ok": 1}}, self.now, CFG)
        self.assertIn("다시 부르지 말고", self.pre(EASY, {"ticker": "NVDA"}) or "")
        B.post({"tool_name": FISCAL, "tool_input": {"code": "// nocache\ncodemode.x()"}, "tool_response": {"ok": 1}}, self.now, CFG)
        self.assertIsNone(self.pre(FISCAL, {"code": "// nocache\ncodemode.x()"}))

    def test_down_blocks_until_reset(self):
        self.d.joinpath("down.json").write_text(json.dumps({"fiscal": "2026-12-21T09:01:00+09:00"}), encoding="utf-8")
        self.assertIn("한도 막힘", self.pre(FISCAL, {"code": "codemode.x()"}))

    def test_pace_denies_task_over_share_only(self):
        st = {}
        B.roll(st, "fiscal", self.now)
        st["fiscal"].update({"w_est": 9000, "w_by_task": {"chiip-pulse": 4000}})
        self.assertIn("속도 초과", self.pre(FISCAL, {"code": "codemode.x()"}, task="chiip-pulse", st=st))
        self.assertIsNone(self.pre(FISCAL, {"code": "codemode.x()"}, task=None, st=st))   # 사람 세션은 막지 않는다

    def test_easy_daily(self):
        st = {}
        for _ in range(3):
            self.assertIsNone(self.pre(EASY, {"ticker": f"T{_}"}, task="chiip-pulse", st=st))
        self.assertIn("하루 예산", self.pre(EASY, {"ticker": "T9"}, task="chiip-pulse", st=st))

    def test_reset_times(self):
        now = datetime(2026, 12, 12, 18, 11, tzinfo=W.KST)   # 토요일
        u = W.down_until("fiscal", "Weekly request limit exceeded ... reset at Monday 00:00 UTC", now)
        self.assertEqual(u.isoformat(timespec="minutes"), "2026-12-14T09:01+09:00")
        u = W.down_until("fiscal", "Daily request limit exceeded ... reset at midnight UTC", now)
        self.assertEqual(u.isoformat(timespec="minutes"), "2026-12-13T09:01+09:00")
        self.assertEqual((W.down_until("fiscal", "allows 500 requests per minute", now) - now).seconds, 120)


if __name__ == "__main__":
    unittest.main()
