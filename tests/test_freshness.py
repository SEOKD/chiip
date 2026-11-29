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
