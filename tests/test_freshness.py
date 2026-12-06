"""재색인된 옛 기사 거르기(2026-11-29)"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
import freshness  # noqa: E402

XML = ("<rss><channel><item><title>INTC Stock's Next Boost Could Be Here: Report Says Intel May Land Korea's SK Hynix As Major Customer - Stocktwits</title>"
       "<link>https://news.google.com/a</link><pubDate>Sun, 30 Aug 2026 07:00:00 GMT</pubDate></item>"
       "<item><title>Other story - X</title><link>https://news.google.com/b</link><pubDate>Sun, 30 Aug 2026 07:00:00 GMT</pubDate></item></channel></rss>")
T = "[협업 흔적] INTC Stock’s Next Boost Could Be Here: Report Says Intel May Land Korea's SK Hynix As Major Customer - Stocktwits"


class T1(unittest.TestCase):
    def test_old_found(self):
        self.assertTrue(freshness.first_seen(T, "2026-11-28T12:50:22+00:00", get=lambda: XML).startswith("2026-08-30"))

    def test_new_story(self):
        self.assertIsNone(freshness.first_seen("Brand new thing happens - Reuters", "2026-11-28T00:00:00+00:00", get=lambda: XML))

    def test_non_gn_untouched(self):
        self.assertIsNone(freshness.stale_of({"url": "https://sec.gov/x", "title": T, "published_at": "2026-11-28T00:00:00+00:00"}))


if __name__ == "__main__":
    unittest.main()


class TestContentDate(unittest.TestCase):   # 2026-12-06 마스터 지시 "시의성을 준수하도록 하라"
    def test_url_date_overrides_fake_published(self):
        import sys as _s
        from pathlib import Path as _P
        _s.path.insert(0, str(_P(__file__).resolve().parents[1] / "radar"))
        from pollers import gate as G
        it = {"url": "https://x.com/news/2026/05/20/old", "title": "t", "published_at": G.common.iso(G.common.now_kst()),
              "detected_at": G.common.iso(G.common.now_kst()), "doc_type": "보도자료", "snippet": ""}
        self.assertFalse(G.is_fresh(it, "collect"))
        it2 = dict(it, url="https://x.com/news/new-post")
        G.content_date = (lambda item, fetch=False: None) if False else G.content_date
        self.assertTrue(G.is_fresh(dict(it2, detected_at="2000-01-01T00:00:00+09:00"), "collect"))
