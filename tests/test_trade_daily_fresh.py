"""Chiip Trade는 새 달 통계가 나온 품목만 보낸다(마스터 지시 2026-12-09)."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
import trade_daily as t  # noqa: E402

KST = timezone(timedelta(hours=9))
NOW = datetime(2026, 12, 10, 8, 0, tzinfo=KST)


def rows(last):
    y, m = map(int, last.split("-"))
    out = {}
    for k in range(8):
        mm = m - k
        yy = y + (mm - 1) // 12
        mm = (mm - 1) % 12 + 1
        out[f"{yy}-{mm:02d}"] = (1.0, 2.0, 1.0)
    return out


class Fresh(unittest.TestCase):
    def _run(self, latest):
        items = [{"key": "a", "name": "A", "keywords": []}, {"key": "b", "name": "B", "keywords": []}]
        st = {"sent": {"a": {"date": "2026-12-01", "month": "2026-09"}, "b": {"date": "2026-12-02", "month": "2026-09"}}}
        with mock.patch.object(t, "cfg", return_value={"items": items, "window": [7, 10], "min_gap_days": 6}), \
             mock.patch.object(t, "state", return_value=st), \
             mock.patch.object(t, "fetch", side_effect=lambda it, c, d: rows(latest[it["key"]])), \
             mock.patch.object(t, "save"), mock.patch.object(t, "refresh_memory"), \
             mock.patch.object(t, "caption", return_value="cap"), mock.patch.object(t, "chart", return_value="x.png"), \
             mock.patch.object(t.common, "record_health"), mock.patch.object(t, "buzz", return_value=0):
            return t.run(dry=True, now=NOW)[0]

    def test_no_new_month_no_send(self):
        self.assertIn("skipped", self._run({"a": "2026-09", "b": "2026-09"}))

    def test_new_month_sends_that_item(self):
        r = self._run({"a": "2026-09", "b": "2026-10"})
        self.assertIn("dry", r)


if __name__ == "__main__":
    unittest.main()
