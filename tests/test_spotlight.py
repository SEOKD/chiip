"""radar/spotlight.py — 주목 감지 점수·모델 입력 파싱·관문(2026-12-01)"""
import json
import sys
import tempfile
import unittest
from datetime import timedelta
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "radar"))
sys.path.insert(0, str(ROOT / "scripts" / "tenbagger"))
import spotlight as sp  # noqa: E402
from pollers import common  # noqa: E402


def _put(tmp, kind, rows, market=""):
    f = tmp / f"in_{kind}_{market}.json"
    f.write_text(json.dumps({"rows": rows}), encoding="utf-8")
    return sp.put(kind, f, market)


class TestSpotlight(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.tmp = Path(self._td.name)
        self._p = patch.object(sp, "SDIR", self.tmp / "spot")
        self._p.start()

    def tearDown(self):
        self._p.stop()
        self._td.cleanup()

    def test_vol_points(self):
        vc = {"rvol_min": 2.5, "move_min": 5.0, "move_only": 10.0}
        assert sp.vol_points(6.0, 3.0, vc)[0] > 0.75
        assert sp.vol_points(3.0, 5.0, vc)[0] == 0          # 거래량만 크고 등락이 작다
        assert sp.vol_points(-12.0, None, vc)[0] == 0.75    # 거래량 없이 등락만
        assert sp.vol_points(1.0, None, vc)[0] == 0

    def test_puts_score_and_threshold(self):
        _put(self.tmp, "ratings", [{"ticker": "ZZZQ", "action": "upgrade", "analyst": "Stifel", "rating_to": "Buy", "pt_to": 80.0},
                                   {"ticker": "YYYQ", "action": "downgrade", "analyst": "BofA", "rating_to": "Underperform"}])
        _put(self.tmp, "tv", [{"symbol": "HKEX:9999", "description": "Test HK Co", "change": 8.0, "relative_volume_10d_calc": 4.0},
                              {"symbol": "LSE:ZZQ", "change": 2.0, "relative_volume_10d_calc": 9.0}], "hongkong")
        _put(self.tmp, "screener", [{"ticker": "ZZZQ", "change": "+7.5%", "rel_volume": 3.2}], "us")
        b = sp.Board(sp.cfg()["caps"])
        sp.from_puts(b, sp.cfg(), common.now_kst())
        z = b.rows["us-zzzq"]
        assert set(z["cats"]) == {"ib", "volume"} and z["cats"]["ib"] == 1.0
        hk = b.rows["hk-9999"]
        assert hk["market"] == "hk" and hk["name"] == "Test HK Co" and "volume" in hk["cats"]
        assert "uk-zzq" not in b.rows                       # 등락 2%는 거래량만으로 통과하지 못한다
        assert b.rows["us-yyyq"]["cats"]["ib"] == 0.5
        rows = [r for r in b.scored() if r["score"] >= 1.5 and (len(r["cats"]) >= 2 or "earnings" in r["cats"])]
        assert [r["id"] for r in rows] == ["us-zzzq"]       # IB 상향 + 거래량 = 두 범주 수렴

    def test_put_keeps_only_flat_fields(self):
        n, out = _put(self.tmp, "ratings", [{"ticker": "A", "action": "upgrade", "nested": {"author": "x"}, "list": [1]}])
        d = json.loads(out.read_text(encoding="utf-8"))
        assert n == 1 and "nested" not in d["rows"][0] and "list" not in d["rows"][0]

    def test_old_puts_ignored(self):
        _, out = _put(self.tmp, "ratings", [{"ticker": "ZZZQ", "action": "upgrade"}])
        d = json.loads(out.read_text(encoding="utf-8"))
        d["at"] = common.iso(common.now_kst() - timedelta(hours=100))
        out.write_text(json.dumps(d), encoding="utf-8")
        b = sp.Board(sp.cfg()["caps"])
        sp.from_puts(b, sp.cfg(), common.now_kst())
        assert not b.rows

    def test_roll_detects_volume_spike(self):
        vc = {"rvol_min": 2.5, "move_min": 5.0, "move_only": 10.0}
        for i in range(8):
            assert sp.roll("tw", {"1234": (f"2026-11-{10 + i:02d}", 100.0, 1000.0)}, vc, 0, "tw") == []
        hits = sp.roll("tw", {"1234": ("2026-11-20", 108.0, 5000.0)}, vc, 0, "tw")
        assert hits and hits[0][0] == "1234" and hits[0][2] == 5.0

    def test_report_gate_v2(self):
        import pick_report
        from datetime import date
        def w(name, bull, base, bear):
            (self.tmp / f"{name}.json").write_text(json.dumps({"as_of": date.today().isoformat(), "scenarios": {
                "bull": {"prob": 0.2, "v0": bull}, "base": {"prob": 0.5, "v0": base}, "bear": {"prob": 0.3, "v0": bear}}}), encoding="utf-8")
        w("ok", 1.8, 1.25, 0.9)       # 업사이드 +26.5%, 손익비 8
        w("low_up", 1.2, 1.0, 0.9)    # 업사이드 +1%
        w("low_rr", 1.3, 1.25, 0.5)   # 업사이드 +7.5% … 둘 다 미달
        w("rr_only", 1.25, 1.4, 0.7)  # 업사이드 +16%, 손익비 0.83
        assert pick_report.v2_fail(self.tmp) == {"low_up", "low_rr", "rr_only"}


if __name__ == "__main__":
    unittest.main()
