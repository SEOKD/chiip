"""Bluesky 1단계 사용처(2026-12-19 마스터 승인) — 쏠림 원천별 백분위·급증 수렴·한 줄 표기"""
import csv
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "radar"))
import bluesky_view as B  # noqa: E402
import attention  # noqa: E402

T = date(2026, 12, 30)


def d(k):
    return (T - timedelta(days=k)).isoformat()


class View(unittest.TestCase):
    def ser(self, last, base, days=28):
        s = {d(k): base for k in range(7, days + 1, 7)}
        s[d(0)] = last
        return {"us-x": s}

    def test_line_change(self):
        self.assertEqual(B.line("us-x", self.ser(150, 100)), "Bluesky 7일 150건(4주 전 대비 +50%)")

    def test_line_baseline_building(self):
        self.assertIn("기준선 쌓는 중 0일", B.line("us-x", {"us-x": {d(0): 5}}))
        self.assertIsNone(B.line("kr-y", {}))

    def test_surge_needs_convergence(self):
        ser = self.ser(300, 100)
        conv = B.surges(ser, {"us-x": {"by_source": {"hn": {"accel": 2.0}, "bluesky": {"accel": 3.0}}}})
        self.assertEqual([r["id"] for r in conv["converge"]], ["us-x"])
        solo = B.surges(ser, {"us-x": {"by_source": {"hn": {"accel": 1.0}}}})
        self.assertEqual(solo["converge"], [])
        self.assertEqual(len(solo["solo"]), 1)

    def test_no_surge_before_baseline_or_small(self):
        self.assertEqual(B.surges(self.ser(300, 100, days=14), {})["converge"] + B.surges(self.ser(300, 100, days=14), {})["solo"], [])
        self.assertEqual(B.surges(self.ser(20, 5), {})["solo"], [])

    def test_series_reads_csv(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "a.csv"
            with p.open("w", encoding="utf-8", newline="") as f:
                w = csv.writer(f)
                w.writerow(["date", "id", "source", "count7d"])
                w.writerow([d(0), "us-x", "bluesky", 12])
                w.writerow([d(0), "us-x", "hn", 3])
            self.assertEqual(B.series(p), {"us-x": {d(0): 12.0}})


class Crowding(unittest.TestCase):
    def test_bluesky_scale_does_not_dominate(self):   # 원 수 합계면 B가 1위지만, 원천별 백분위 평균이면 HN·Lemmy 모두 높은 A가 앞선다
        rows = [(d(0), "A", "hn", 50), (d(0), "A", "lemmy", 20), (d(0), "A", "bluesky", 100),
                (d(0), "B", "hn", 1), (d(0), "B", "lemmy", 1), (d(0), "B", "bluesky", 20000),
                (d(0), "C", "hn", 5), (d(0), "C", "lemmy", 2), (d(0), "C", "bluesky", 500)]
        out = attention.summarize(rows, d(0))
        self.assertGreater(out["A"]["crowding_pct"], out["B"]["crowding_pct"])
        self.assertEqual(out["B"]["investor"], 2)          # 원 수 합계에서 Bluesky 제외
        self.assertNotIn("bluesky", out["B"]["saturated"])


if __name__ == "__main__":
    unittest.main()
