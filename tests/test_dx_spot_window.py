"""dx_spot 웨이퍼 그림도 월요일 13~18시(KST) 갱신 때 주 1회만(마스터 지시 2026-12-10)."""
import sys
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
import dx_spot as d  # noqa: E402

KST = timezone(timedelta(hours=9))


class Window(unittest.TestCase):
    def _run(self, now, st):
        tab = next(v for v in d.TABLES.values() if v[0] == "wafer")
        rows = [{"table": tab[1], "item": "512Gb TLC", "updated": str(now)}]
        notify = mock.MagicMock()
        with mock.patch.object(d.common, "now_kst", return_value=now), \
             mock.patch.object(d.common, "http_get", return_value=b""), \
             mock.patch.object(d, "live", return_value=rows), mock.patch.object(d.T, "merge"), \
             mock.patch.object(d.common, "load_state", return_value=st), mock.patch.object(d.common, "save_state"), \
             mock.patch.object(d, "chart", return_value=("x.png", {})), mock.patch.object(d, "caption", return_value="c"), \
             mock.patch.dict(sys.modules, {"notify": notify}):
            d.run()
        return notify.send_photo.call_count

    def test_thursday_not_sent(self):
        self.assertEqual(self._run(datetime(2026, 12, 10, 9, 0, tzinfo=KST), {"primed": True, "updated": {}}), 0)

    def test_monday_window_once(self):
        st = {"primed": True, "updated": {}}
        self.assertEqual(self._run(datetime(2026, 12, 14, 14, 0, tzinfo=KST), st), 1)
        self.assertEqual(self._run(datetime(2026, 12, 14, 15, 0, tzinfo=KST), st), 0)


if __name__ == "__main__":
    unittest.main()
