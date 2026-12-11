"""src-bbc-business — 일반 매체 직접 RSS는 감시 기업이 잡힌 글만 남긴다(2026-12-11 마스터 지시, NHS–Palantir 보도 누락)"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "radar"))

from pollers import rss  # noqa: E402


class RequireEntity(unittest.TestCase):
    def _run(self, require):
        src = {"id": "src-bbc-business", "feed_url": "https://x/rss.xml", "doc_type": "기사", "language": "en",
               "publisher": "BBC News", "require_entity": require}
        entries = [{"link": "https://bbc/1", "title": "NHS contract with Palantir to cost three times original estimate", "date": "", "desc": ""},
                   {"link": "https://bbc/2", "title": "Why packaging is becoming collectable", "date": "", "desc": ""}]
        with mock.patch.object(rss, "parse_feed", return_value=entries), mock.patch.object(rss.common, "http_get", return_value=""):
            return rss.poll_source(src)

    def test_only_entity_items_kept(self):
        items = self._run(True)
        self.assertEqual([i["url"] for i in items], ["https://bbc/1"])
        self.assertIn("co-palantir", items[0]["entities_matched"])
        self.assertEqual(items[0]["publisher"], "BBC News")

    def test_off_keeps_all(self):
        self.assertEqual(len(self._run(False)), 2)


class NaoClass(unittest.TestCase):
    def test_nao_is_government_class(self):
        import pulse
        self.assertEqual(pulse.class_of("src-uk-nao"), "정부")


if __name__ == "__main__":
    unittest.main()
