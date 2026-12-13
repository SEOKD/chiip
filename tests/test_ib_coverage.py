"""노션 IB Report 커버리지 → Analysis 후보(2026-12-13 마스터 지시)"""
import csv
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "radar"))
sys.path.insert(0, str(ROOT / "scripts" / "tenbagger"))
import ib_digest_feed as F  # noqa: E402
import pick_report as pr  # noqa: E402


class TestRegister(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()) / "q.csv"
        p = mock.patch.object(F, "COV_Q", self.tmp)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(pr, "ever_reported", return_value={"us-done", "DONE"})
        p.start()
        self.addCleanup(p.stop)

    def reg(self, picks):
        return F.cov_register(picks, rows=[{"id": x["id"], "name": "x.pdf", "broker": "GS", "entities": "", "doc_date": ""} for x in picks],
                              today="2026-12-13")

    def test_company_field_and_skips(self):
        picks = [{"id": "f1", "title": "GS - 에이(AAA) - 개시", "company": {"name": "A Corp", "ticker": "ZZZQ", "market": "us", "kind": "개시"}},
                 {"id": "f2", "title": "GS - 던(DONE) - 리뷰", "company": {"name": "Done", "ticker": "DONE", "market": "us"}},
                 {"id": "f3", "title": "GS - 본토(600000) - 리뷰", "company": {"name": "CN", "ticker": "600000", "market": "cn"}}]
        got = self.reg(picks)
        self.assertEqual([x["ticker"] for x in got], ["ZZZQ"])   # 이미 다룬 종목·본토 A주 제외

    def test_title_fallback_rejects_groups(self):
        picks = [{"id": "g1", "title": "골드만삭스 - 미국 생활소비재(CPG) - 2027 전망"},
                 {"id": "g2", "title": "씨티 - 인공지능(AI) 주간 지표 - 추론"},
                 {"id": "g3", "title": "번스타인 - 소이텍(SOI.FP) 등 유럽 반도체 - 방문"},
                 {"id": "g4", "title": "골드만삭스 - 인디텍스(ITX.MC) - 3분기"}]
        got = self.reg(picks)
        self.assertEqual([(x["id"], x["ticker"]) for x in got], [("eu-itx", "ITX.MC")])


class TestPick(unittest.TestCase):
    def setUp(self):
        d = Path(tempfile.mkdtemp())
        self.q, self.log = d / "q.csv", d / "log.csv"
        with self.q.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=F.COV_QF)
            w.writeheader()
            w.writerow({"added": "2026-12-12", "id": "us-old", "ticker": "OLD", "status": "pending", "broker": "GS"})
            w.writerow({"added": "2026-12-13", "id": "us-new", "ticker": "NEW", "status": "pending", "broker": "JPM", "rating": "Overweight"})
        with self.log.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=pr.FIELDS)
            w.writeheader()
        for k, v in (("IB_COV", self.q), ("LOG", self.log)):
            p = mock.patch.object(pr, k, v)
            p.start()
            self.addCleanup(p.stop)

    def test_newest_first_and_daily_cap(self):
        hit = pr.ib_cov_pick(date(2026, 12, 13), {}, set(), {})
        self.assertEqual(hit["id"], "us-new")
        self.assertTrue(hit["needs_alpha"] and hit["ib_cov"])
        with self.log.open("a", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=pr.FIELDS)
            for i in ("us-new", "us-old"):
                w.writerow({"date": "2026-12-13", "id": i, "ticker": "", "html": "", "view": ""})
        self.assertIsNone(pr.ib_cov_pick(date(2026, 12, 13), {}, set(), {}))   # 하루 2건 상한


if __name__ == "__main__":
    unittest.main()
