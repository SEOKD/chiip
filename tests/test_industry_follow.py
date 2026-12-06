"""산업 리포트 종목 실적 팔로우(2026-12-06 마스터 지시)"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
import industry_follow as F  # noqa: E402


class T(unittest.TestCase):
    def test_names_in(self):
        dp = {"coverage": [{"name": "SEALSQ"}], "value_chain": [{"who": "PQShield(비상장), Rambus(PQC IP), Thales(HSM)"}],
              "segments": [{"name": "순수 PQC 소형주 — SEALSQ·Arqit·BTQ"}]}
        n = F.names_in(dp)
        self.assertIn("Arqit", n)
        self.assertIn("Thales(HSM)", n)
        self.assertNotIn("PQShield(비상장)", n)
        self.assertEqual(n.count("SEALSQ"), 1)

    def test_manual(self):
        self.assertEqual(F.resolve("Arqit", {"Arqit": "us-arqq"}), ["us-arqq"])

    def test_pqc_followed(self):   # 마스터 예시 종목
        ids = F.follow_ids()
        if not ids:
            self.skipTest("follow.json 없음")
        for i in ("us-arqq", "us-btq", "us-laes", "co-ibm", "fr-thales"):
            self.assertIn(i, ids)


if __name__ == "__main__":
    unittest.main()
