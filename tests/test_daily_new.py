"""신규 발굴 할당(2026-12-07 마스터 지시) — 알파 이력 있는 종목·같은 티커 다른 id는 고르지 않는다"""
import sys
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
import daily_new as D  # noqa: E402


class T(unittest.TestCase):
    def test_pick_skips_seen(self):
        cands = [("us-aaa", "A", "x"), ("co-bbb", "B", "x"), ("us-bbb", "B2", "x"), ("us-ccc", "C", "x")]
        with mock.patch.object(D, "candidates", return_value=cands), mock.patch.object(D, "seen_ids", return_value={"us-aaa", "co-bbb"}), \
                mock.patch.object(D, "ticker", side_effect=lambda i: {"co-bbb": "us:BBB"}.get(i, "us:" + i[3:].upper())):
            got = [r["id"] for r in D.pick(date(2026, 12, 7), n=5)]
        self.assertEqual(got, ["us-ccc"])


if __name__ == "__main__":
    unittest.main()
