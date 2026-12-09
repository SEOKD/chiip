"""Spot 현물가 추이는 월요일 13~18시(KST) 갱신 때만 주 1회 보낸다(마스터 지시 2026-12-09)."""
import sys
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
import spot_report as s  # noqa: E402

KST = timezone(timedelta(hours=9))


class Window(unittest.TestCase):
    def _due(self, now, sent_week=None):
        st = {k: {"tf": "old", "dx": "old", "week": sent_week} for k in s.SPEC}
        with mock.patch.object(s.common, "now_kst", return_value=now), \
             mock.patch.object(s.common, "load_state", return_value=st), \
             mock.patch.object(s.common, "http_get", side_effect=OSError("x")), \
             mock.patch.object(s.common, "record_health"), \
             mock.patch.object(s, "keys", return_value={"tf": "new", "dx": "new"}), \
             mock.patch.object(s, "chart", return_value=("x.png", {})), \
             mock.patch.dict(sys.modules, {"memory_spot": mock.MagicMock(), "rdimm_spot": mock.MagicMock()}), \
             mock.patch("time.sleep"):
            out = s.status()
        return [k for k in s.SPEC if out[k]["due"]]

    def test_tuesday_update_not_sent(self):
        self.assertEqual(self._due(datetime(2026, 12, 8, 10, 0, tzinfo=KST)), [])

    def test_monday_morning_not_sent(self):
        self.assertEqual(self._due(datetime(2026, 12, 14, 11, 0, tzinfo=KST)), [])

    def test_monday_window_sent_once(self):
        mon = datetime(2026, 12, 14, 14, 0, tzinfo=KST)
        self.assertEqual(sorted(self._due(mon)), sorted(s.SPEC))
        self.assertEqual(self._due(mon, sent_week="2026-12-14"), [])

    def test_monday_after_18_not_sent(self):
        self.assertEqual(self._due(datetime(2026, 12, 14, 18, 5, tzinfo=KST)), [])


if __name__ == "__main__":
    unittest.main()
