"""Non-AI 밸류체인 팔로업(2026-12-17 마스터 지시 "Non-AI 밸류체인도 잘 팔로업하라") — 매체 질의 명단·Pulse 섹터 어휘"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "radar"))

from pollers import rss  # noqa: E402
import pulse  # noqa: E402


class NonAiFollow(unittest.TestCase):
    def test_short_news_names(self):
        edge = [{"id": "us-roku", "name": "Roku, Inc.", "aliases": ["Roku, Inc.", "Roku"], "code": "ROKU.US"},
                {"id": "us-lyv", "name": "Live Nation Entertainment", "aliases": ["Live Nation Entertainment", "Live Nation", "Ticketmaster"], "code": "LYV.US"},
                {"id": "us-sn", "name": "SharkNinja", "aliases": ["Shark"], "code": "SN.US"}]
        defense = [{"id": "de-rheinmetall", "name": "Rheinmetall", "aliases": ["Rheinmetall AG"], "listed": True},
                   {"id": "de-diehl", "name": "Diehl", "listed": False}]
        consumer = [{"id": "jp-capcom", "name": "カプコン", "aliases": ["Capcom"]}, {"id": "kr-x", "name": "삼양식품"}]
        with mock.patch.object(rss.common, "edge_watch_entries", return_value=edge), \
             mock.patch.object(rss.common, "defense_companies", return_value=defense), \
             mock.patch.object(rss.common, "consumer_companies", return_value=consumer):
            got = {u["id"]: u["aliases"][0] for u in rss.non_ai_follow()}
        self.assertEqual(got, {"us-roku": "Roku", "us-lyv": "Live Nation", "de-rheinmetall": "Rheinmetall", "jp-capcom": "Capcom"})

    def test_extra_names_bypass_focus(self):
        with mock.patch.object(rss, "non_ai_follow", return_value=[{"id": "us-dkng", "name": "DraftKings", "aliases": ["DraftKings"]}]), \
             mock.patch("pollers.gate.focus_state", return_value=(set(), "")):
            names = [n for _, ch in rss.focus7_urls({}) for n in ch]
        self.assertEqual(names, ["DraftKings"])

    def test_media_sector_events(self):
        it = {"title": "Live Nation (NYSE: LYV) reports record ticket sales for 2027 stadium tour", "snippet": "", "entities_matched": []}
        self.assertEqual(pulse.sector_hit(it), "media_ent")


if __name__ == "__main__":
    unittest.main()
