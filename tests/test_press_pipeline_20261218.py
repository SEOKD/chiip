"""보도자료 즉시 파악 점검(2026-12-18 마스터 지시 — PANW Clutch Security 인수): 판정 상한 누수·판정 대상 폴더·사건 가산"""
import json
import sys
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "radar"))
sys.path.insert(0, str(ROOT / "scripts" / "valuation" / "v2"))
sys.path.insert(0, str(ROOT / "scripts" / "alpha"))
from pollers import common  # noqa: E402
import run_triage  # noqa: E402
import alpha_watch  # noqa: E402


class PendingFolders(unittest.TestCase):
    def test_only_today_and_yesterday(self):
        with tempfile.TemporaryDirectory() as d:
            inbox = Path(d)
            now = common.now_kst()
            for days, iid in ((0, "a"), (1, "b"), (3, "c")):
                f = inbox / (now - timedelta(days=days)).strftime("%Y%m%d")
                f.mkdir()
                (f / f"{iid}.json").write_text(json.dumps({"item_id": iid}), encoding="utf-8")
            with mock.patch.object(common, "INBOX", inbox), mock.patch.object(common, "load_state", return_value={"ids": []}):
                got = sorted(x["item_id"] for x in run_triage.pending_items())
        self.assertEqual(got, ["a", "b"])


class EventPriority(unittest.TestCase):
    def test_weights(self):
        self.assertEqual(alpha_watch.event_weight("이벤트 재산정(프레스/M&A) — 보도자료: X to Acquire Y"), 1.0)
        self.assertEqual(alpha_watch.event_weight("이벤트 재산정(프레스/MOU) — 보도자료"), 0.75)
        self.assertEqual(alpha_watch.event_weight("이벤트 재산정(프레스) — 보도자료: 제품 소개"), 0.5)

    def test_ma_event_gets_bonus_without_event_at(self):
        now = common.now_kst()
        x = {"id": "us-panw", "kind": "알파 산정", "reason": "이벤트 재산정(프레스/M&A) — 보도자료: Palo Alto Networks to Acquire Clutch Security",
             "added": common.iso(now)}
        c = {"queue": {"event_bonus": 2.0, "event_days": 5, "age_per_day": 0.05, "spot_weight": 1.0}}
        self.assertAlmostEqual(alpha_watch.priority(x, {"us-panw": 3.25}, now, c), 5.25, places=2)


class OptionalShare(unittest.TestCase):
    def test_optional_calls_stop_at_share(self):   # 부가 호출은 상한의 절반까지 — 판정 몫 보존
        mem = {"model_calls": {common.now_kst().strftime("%Y-%m-%d"): 100}}
        with mock.patch.object(common, "load_state", side_effect=lambda n, d=None: dict(mem.get(n) or {})), \
             mock.patch.object(common, "save_state", side_effect=lambda n, v: mem.__setitem__(n, v)), \
             mock.patch.object(common, "load_yaml", return_value={"caps": {"daily_model_calls": 200, "optional_share": 0.5}}):
            self.assertTrue(run_triage.optional_blocked())
            with self.assertRaises(RuntimeError):
                run_triage.run_claude("x", "haiku", optional=True)
            run_triage.calls_today(1, "title_ko")
            self.assertEqual(mem["model_calls"]["kinds"], {"title_ko": 1})


class FormatOnlyWhenSending(unittest.TestCase):
    def test_source_has_guard(self):   # P2·P3 판정 건에 글(번역 모델 호출)을 만들지 않는다
        src = (ROOT / "radar" / "run_triage.py").read_text(encoding="utf-8")
        self.assertIn('r.get("synergy")) if lvl in ("P0", "P1") else None', src)


if __name__ == "__main__":
    unittest.main()
