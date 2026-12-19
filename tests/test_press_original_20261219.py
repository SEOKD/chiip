"""IR 목록 페이지 비교·원문 누락 감지 시험 (마스터 지시 2026-12-19 — IREN 원문 대신 2차 보도를 가져왔다)"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
from pollers import ir_press  # noqa: E402
import press_miss  # noqa: E402

IREN_HTML = """<html><body><h1>News Releases</h1>
<div><span>News</span><p class="x">Dec 18, 2026</p><h2 class="t">IREN Confirms 3.2GW of Texas Projects Included in ERCOT Batch Zero Base Load</h2>
<div><a href="https://iren.gcs-web.com/static-files/aaa" title="Download"><span>Download</span></a></div></div>
<div><span>News</span><p class="x">Dec 17, 2026</p><h2 class="t">IREN Brings First Managed Services Capacity Online at Mackenzie</h2>
<div><a href="https://iren.gcs-web.com/static-files/bbb">Download</a></div></div>
<div><h2>Our mission is to power the future of computing</h2><a href="/company">About us and our team</a></div>
<script>var x = "<h2>IREN Fake Script Heading That Should Not Count</h2>";</script>
</body></html>"""

ANCHOR_HTML = """<ul>
<li><span>November 5, 2026</span> <a href="/news-releases/news-release-details/acme-reports-third-quarter-results">Acme Reports Third Quarter 2026 Results</a></li>
<li><span>2026-10-01</span> <a href="https://investors.acme.com/news/acme-signs-supply-agreement">Acme Signs Multi-Year Supply Agreement With Partner</a></li>
<li><a href="https://other.com/news/2026/unrelated-story-elsewhere">Unrelated story on another site entirely here</a></li>
</ul>"""


class PageLinks(unittest.TestCase):
    def test_heading_list_with_download_links(self):
        es = ir_press.page_links("https://iren.com/investors/news", IREN_HTML)
        titles = [e["title"] for e in es]
        self.assertEqual(titles[0], "IREN Confirms 3.2GW of Texas Projects Included in ERCOT Batch Zero Base Load")
        self.assertEqual(es[0]["link"], "https://iren.gcs-web.com/static-files/aaa")
        self.assertTrue(es[0]["date"].startswith("2026-12-18"))
        self.assertEqual(len(es), 2)   # 날짜 없는 홍보 머리글·스크립트 안 글자는 빠진다

    def test_anchor_list_same_domain_only(self):
        es = ir_press.page_links("https://investors.acme.com/news-releases", ANCHOR_HTML)
        self.assertEqual([e["title"][:12] for e in es], ["Acme Reports", "Acme Signs M"])
        self.assertTrue(es[0]["date"].startswith("2026-11-05"))

    def test_date_glued_to_label(self):
        self.assertTrue(ir_press._date_iso("Sept 3, 2026").startswith("2026-09-03"))
        es = ir_press.page_links("https://iren.com/x", '<span>News</span><p>Dec 1, 2026</p><h3>IREN Announces Something Quite Important Today</h3><a href="/n/1">Read</a>')
        self.assertEqual(len(es), 1)


class SameCompany(unittest.TestCase):
    def test_namesake_sites_rejected(self):
        ir_press.NAMES.update({"ROG": "Rogers Corp", "FTI": "TechnipFMC plc", "INTC": "Intel", "UNH": "UnitedHealth Group Incorporated"})
        self.assertFalse(ir_press.same_company("<title>Rogers</title><p>Rogers Communications wireless plans</p>", "ROG"))
        self.assertFalse(ir_press.same_company("<p>FTI Consulting experts</p>", "FTI"))
        self.assertTrue(ir_press.same_company("<p>Investor news (NYSE: FTI)</p>", "FTI"))
        self.assertTrue(ir_press.same_company("<p>Intel Foundry news</p>", "INTC"))
        self.assertTrue(ir_press.same_company("<p>UnitedHealth Group careers</p>", "UNH"))


def _it(sid, title, ents, at, sc=""):
    return {"item_id": f"{sid}:{abs(hash(title))}", "source_id": sid, "title": title, "entities_matched": ents,
            "detected_at": at, "source_class": sc}


class PressMiss(unittest.TestCase):
    def setUp(self):
        ir_press.NAMES.update({"IREN": "IREN Ltd", "AAPL": "Apple Inc.", "PM": "Philip Morris International Inc."})
        self.tmap = {"IREN": "us-iren", "AAPL": "co-apple", "PM": "us-pm"}

    def test_secondary_without_original_flagged(self):
        items = [_it("src-power-policy", "[전력 정책] IREN says 3.2 GW of Texas data center projects made ERCOT's Batch Zero", ["us-iren"],
                     "2026-12-18T21:38:20+09:00", "정책 보도(1차 확인 필요)")]
        self.assertEqual([t for t, _ in press_miss.scan(items, self.tmap)], ["IREN"])

    def test_original_nearby_clears(self):
        items = [_it("src-wsj-main", "IREN Confirms 3.2GW in ERCOT Batch Zero - WSJ", ["us-iren"], "2026-12-18T21:00:00+09:00"),
                 _it("src-ir-press", "[IR] IREN: IREN Confirms 3.2GW", ["us-iren"], "2026-12-18T19:00:00+09:00", "회사 IR 보도자료(1차)")]
        self.assertEqual(press_miss.scan(items, self.tmap), [])

    def test_noise_and_passing_mentions(self):
        items = [_it("src-wsj-main", "Apple Inc. (AAPL) Historical Prices - WSJ", ["co-apple"], "2026-12-18T10:00:00+09:00"),
                 _it("src-bi-direct", "John Ternus says he consulted his wife before accepting the Apple CEO job", ["co-apple"], "2026-12-18T10:00:00+09:00"),
                 _it("src-bbc-business", "'Judge me on the cost of living' says PM", ["us-pm"], "2026-12-18T10:00:00+09:00"),
                 _it("src-bbg-direct", "Nvidia Lets Apple Delay Chip Payments for a Year, FT Reports", ["co-apple"], "2026-12-18T10:00:00+09:00")]
        self.assertEqual(press_miss.scan(items, self.tmap), [])


if __name__ == "__main__":
    unittest.main()
