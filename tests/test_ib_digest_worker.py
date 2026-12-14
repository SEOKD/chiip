import sys
import unittest
from datetime import date
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "radar")]
import ib_digest_feed as F  # noqa: E402


class T(unittest.TestCase):
    def test_newest_upload_first(self):
        rows = [{"id": "a", "name": "Citi - NVIDIA (NVDA) - Initiation.pdf", "cls": "IB 리포트", "status": "text", "entities": "co-nvidia", "added": "2026-12-05", "chars": 50000, "broker": "Citi"},
                {"id": "b", "name": "GS - Adobe (ADBE) - 4Q review.pdf", "cls": "IB 리포트", "status": "text", "entities": "", "added": "2026-12-12", "chars": 100, "broker": "GS"}]
        rows[0]["added"] = "2026-12-11"
        c, _ = F.candidates(rows=rows, st={"baseline": [], "done": []}, cfg={"themes": []}, today=date(2026, 12, 12))
        self.assertEqual([x["id"] for x in c], ["b", "a"])   # 점수는 a가 높아도 방금 올린 b가 먼저

    def test_backlog_dropped(self):   # 2026-12-15 마스터 지시 "과거에 밀린 리포트 올리는 건 그만둬라" — 오늘·어제 올린 것만
        rows = [{"id": i, "name": f"GS - Co{i} (C{i}) - Review.pdf", "cls": "IB 리포트", "status": "text", "entities": "", "added": d, "chars": 100, "broker": "GS"}
                for i, d in (("old", "2026-12-11"), ("y", "2026-12-14"), ("t", "2026-12-15"))]
        c, _ = F.candidates(rows=rows, st={"baseline": [], "done": []}, cfg={"themes": []}, today=date(2026, 12, 15))
        self.assertEqual([x["id"] for x in c], ["t", "y"])

    def test_industry_not_macro(self):   # 12/14분 번스타인 트럭 운임·씨티 귀금속 광업이 매크로로 빠졌다
        self.assertFalse(F.is_macro("Bernstein - US Trucking - How Is Truck Capacity Actually Leaving the Market and What It Means for Rates.pdf"))
        self.assertFalse(F.is_macro("Citi - Global Precious Metals & Mining - Forecast Update.pdf"))
        self.assertTrue(F.is_macro("Citi - Global Credit Derivatives Strategy 2027 Outlook - Stay Alert.pdf"))
        self.assertTrue(F.is_macro("JPM - US Rates Outlook.pdf"))


if __name__ == "__main__":
    unittest.main()
