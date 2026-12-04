"""목록형 datapack 제품 BOM 정규화(2026-12-04 NVDA·ORCL — 제품 그림이 리포트에서 '이미지 없음(AttributeError)')"""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "tenbagger"))
sys.path.insert(0, str(ROOT / "radar"))
import product_images as P  # noqa: E402

LIST_BOM = [{"part": "GPU 다이", "supplier": "TSMC", "status": "보도"},
            {"part": "HBM", "supplier": "메모리 3사", "status": "회사 발표"},
            {"part": "랙", "status": "확인", "this_company": True}]


class TestBomShape(unittest.TestCase):
    def test_list_to_items(self):
        b = P.as_bom(LIST_BOM)
        self.assertEqual([x["no"] for x in b["items"]], [1, 2, 3])
        self.assertEqual([x["confidence"] for x in b["items"]], ["보도", "확인", "확인"])   # 보도는 이름표에 올리지 않는다

    def test_confirmed_accepts_list(self):
        self.assertEqual([x["part"] for x in P.ordered(LIST_BOM)], ["HBM", "랙"])
        self.assertFalse(P.others_only(LIST_BOM))

    def test_dict_and_empty_pass_through(self):
        d = {"items": [{"no": 1, "part": "x", "confidence": "확인"}]}
        self.assertIs(P.as_bom(d), d)
        self.assertIsNone(P.as_bom([]))
        self.assertIsNone(P.as_bom(None))


if __name__ == "__main__":
    unittest.main()
