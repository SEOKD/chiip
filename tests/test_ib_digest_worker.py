import sys
import unittest
from pathlib import Path

sys.path[:0] = [str(Path(__file__).resolve().parents[1] / "radar")]
import ib_digest_feed as F  # noqa: E402


class T(unittest.TestCase):
    def test_newest_upload_first(self):
        rows = [{"id": "a", "name": "Citi - NVIDIA (NVDA) - Initiation.pdf", "cls": "IB 리포트", "status": "text", "entities": "co-nvidia", "added": "2026-12-05", "chars": 50000, "broker": "Citi"},
                {"id": "b", "name": "GS - Adobe (ADBE) - 4Q review.pdf", "cls": "IB 리포트", "status": "text", "entities": "", "added": "2026-12-12", "chars": 100, "broker": "GS"}]
        c, _ = F.candidates(rows=rows, st={"baseline": [], "done": []}, cfg={"themes": []})
        self.assertEqual([x["id"] for x in c], ["b", "a"])   # 점수는 a가 높아도 방금 올린 b가 먼저


if __name__ == "__main__":
    unittest.main()
