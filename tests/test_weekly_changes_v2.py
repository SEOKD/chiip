"""Weekly '이번 주 바뀐 것' 전 섹터 10건 관문(2026-12-06 마스터 지시)"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "weekly"))
import render as R  # noqa: E402

SECS = ["에너지", "금융", "헬스케어", "정보기술", "산업재", "필수소비재", "유틸리티", "정보기술", "매크로·크로스에셋", "경기소비재"]
KINDS = ["이벤트", "내러티브", "수급"] * 4


def report(n=10, secs=SECS, kinds=KINDS):
    ch = [{"title": f"변화 {i}", "what": "무엇", "why": "왜", "winners": "유리", "losers": "불리", "next": "다음", "sector": secs[i % len(secs)], "kind": kinds[i]} for i in range(n)]
    return {"_week": "2026-W50", "headline": "결론", "bullets": ["a", "b", "c"], "changes": ch, "_sectors": [1], "sectors": [], "next": [{"date": "d", "what": "w", "watch": "x", "means": "m"}] * 4,
            "risks": ["r1", "r2"], "indices": [], "leadtime": {}}


class T(unittest.TestCase):
    def test_passes_ten_across_sectors(self):
        R.check(report(), R.cfg())

    def test_too_few(self):
        with self.assertRaises(ValueError):
            R.check(report(n=4), R.cfg())

    def test_ai_only_blocked(self):
        with self.assertRaises(ValueError):
            R.check(report(secs=["정보기술"] * 10), R.cfg())

    def test_kind_mix_required(self):
        with self.assertRaises(ValueError):
            R.check(report(kinds=["이벤트"] * 12), R.cfg())

    def test_old_week_keeps_old_limits(self):
        d = report(n=4)
        d["_week"] = "2026-W49"
        R.check(d, R.cfg())


if __name__ == "__main__":
    unittest.main()
