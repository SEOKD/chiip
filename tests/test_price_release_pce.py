"""소비·물가 지표 발표 즉시 대시보드 갱신 — PCE 추가(2026-12-18 마스터 지시)"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "radar"))
from pollers import common, price_release as P  # noqa: E402
import consumer_dash  # noqa: E402


class PceRelease(unittest.TestCase):
    def test_series_watch_pce(self):
        self.assertEqual(P.SERIES.get("PCE"), "PCEPI")
        for sid in ("CPIAUCSL", "PPIFIS", "RSAFS"):
            self.assertIn(sid, P.SERIES.values())

    def test_message_has_pce_lines(self):
        series = {"us-pce-price": {"month": "2026-11", "yoy1": 0.03, "yoy3": 0.031, "accel_pp": 0.1},
                  "us-pce-core": {"month": "2026-11", "yoy1": 0.028, "yoy3": 0.029}}
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "m.json"
            f.write_text(json.dumps({"series": series}), encoding="utf-8")
            with mock.patch.object(P, "LATEST", f):
                msg = P.message([("PCE", "2026-11")])
        self.assertIn("미국 PCE 2026-11 반영", msg)
        self.assertIn("PCE 물가 2026-11", msg)
        self.assertIn("PCE 근원 2026-11", msg)

    def test_new_release_marks_dashboard(self):
        mem = {"price_release": {"CPIAUCSL": {"end": "2026-11"}, "PPIFIS": {"end": "2026-11"}, "RSAFS": {"end": "2026-11"}, "PCEPI": {"end": "2026-10"}},
               "consumer_dash": {"pending": [], "since": None}}
        ends = {"CPIAUCSL": "2026-11", "PPIFIS": "2026-11", "RSAFS": "2026-11", "PCEPI": "2026-11"}
        with mock.patch.object(common, "load_state", side_effect=lambda n, d=None: mem.get(n, d)), \
             mock.patch.object(common, "save_state", side_effect=lambda n, v: mem.__setitem__(n, v)), \
             mock.patch.object(P, "_end", side_effect=lambda sid, key: (ends[sid], "x")), \
             mock.patch("consumer_macro.run", return_value="ok"), mock.patch.object(P.subprocess, "run"), \
             mock.patch("notify.send") as send:
            P.poll({"FRED_API_KEY": "k"})
        self.assertEqual(mem["consumer_dash"]["pending"], ["미국 PCE 2026-11"])
        self.assertTrue(mem["consumer_dash"]["since"])   # --done 뒤 since=None이어도 다시 채운다
        send.assert_called_once()


if __name__ == "__main__":
    unittest.main()
