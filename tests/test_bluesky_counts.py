"""Bluesky 언급 수 집계(2026-12-19 마스터 승인 "Connect, counts only") — 키 없으면 건너뜀, 수만 센다"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
import retail_channels as R  # noqa: E402

NOW = 1_766_000_000   # 고정 시각(초)


def iso(sec_ago):
    from datetime import datetime, timezone
    return datetime.fromtimestamp(NOW - sec_ago, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


class Bluesky(unittest.TestCase):
    def test_no_key_no_session(self):
        self.assertIsNone(R.bsky_session(env={}))

    def test_session_uses_app_password(self):
        seen = {}
        def post(url, body):
            seen["url"], seen["body"] = url, json.loads(body)
            return {"accessJwt": "t"}
        self.assertEqual(R.bsky_session(env={"BLUESKY_HANDLE": "h.bsky.social", "BLUESKY_APP_PASSWORD": "p"}, post=post), "t")
        self.assertTrue(seen["url"].endswith("com.atproto.server.createSession"))
        self.assertEqual(seen["body"]["identifier"], "h.bsky.social")

    def test_counts_within_window_only(self):
        page = {"posts": [{"indexedAt": iso(3600), "record": {"text": "x"}}, {"indexedAt": iso(8 * 86400)}], "cursor": "c"}
        self.assertEqual(R.bsky_count("Micron", "t", fetch=lambda u: json.dumps(page), now=NOW), 1)

    def test_estimate_when_pages_run_out(self):   # 3쪽 300건이 1일만 덮으면 7일 ≈ 2,100
        page = {"posts": [{"indexedAt": iso(86400 * i / 100)} for i in range(1, 101)], "cursor": "c"}
        n = R.bsky_count("Nvidia", "t", fetch=lambda u: json.dumps(page), now=NOW)
        self.assertTrue(2000 <= n <= 2200, n)

    def test_failure_is_none(self):
        def bad(u):
            raise OSError
        self.assertIsNone(R.bsky_count("X", "t", fetch=bad, now=NOW))


if __name__ == "__main__":
    unittest.main()
