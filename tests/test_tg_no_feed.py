"""텔레그램 채널 글은 피드 원천이 아니다(2026-12-08 마스터 지시 — 리포트·알파 참고용만)"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
import pulse  # noqa: E402


class T(unittest.TestCase):
    def test_fetch_telegram_never_feeds(self):
        st = {"tg_mark": "2026-12-08T09:00:00+09:00", "tg_other": [{"channel": "merITz_tech"}]}
        self.assertEqual(pulse.fetch_telegram(st), [])
        self.assertNotIn("tg_other", st)


if __name__ == "__main__":
    unittest.main()
