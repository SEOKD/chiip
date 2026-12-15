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
                mock.patch.object(D, "ticker", side_effect=lambda i: {"co-bbb": "us:BBB"}.get(i, "us:" + i[3:].upper())), \
                mock.patch.object(D, "_funnel_on", return_value=False):   # 12/13 판 시험 — 2026-12-15 IB식 깔때기(ADR-055)가 켜져 있어도
            got = [r["id"] for r in D.pick(date(2026, 12, 7), n=5)]
        self.assertEqual(got, ["us-ccc"])


# ---------- 2026-12-13 개편(ADR-051): 시장 할당·스크립트 제공 우선·사건 수렴 ----------
CFG = {"n": 6, "quota": {"us": {"min": 3, "max": 6}, "jp": {"max": 1}, "eu": {"max": 1}, "kr": {"max": 1}, "other": {"max": 0}}}


def _run(cands, seen=(), cov=None, n=5, cfg=None):
    tk = lambda i: i.split("-")[0] + ":" + i.split("-", 1)[1].upper()
    with mock.patch.object(D, "candidates", return_value=cands), mock.patch.object(D, "seen_ids", return_value=set(seen)), \
            mock.patch.object(D, "ticker", side_effect=tk), mock.patch.object(D, "listed", return_value=True), \
            mock.patch.object(D, "cov_load", return_value=cov or {}), mock.patch.object(D, "cov_seed", return_value={}), \
            mock.patch.object(D, "cfg", return_value=cfg or CFG), mock.patch.object(D, "_regions", return_value={}):
        return D.pick(date(2026, 12, 13), n=n)


class T2(unittest.TestCase):
    def test_market_caps(self):
        cands = [(f"jp-{i}", "J", "Pulse P1 실적", 3.0) for i in range(3)] + [(f"kr-{i}", "K", "Pulse P1 실적", 3.0) for i in range(2)] + \
                [(f"tw-{i}", "T", "Pulse P1 실적", 3.0) for i in range(2)] + [(f"cn-{i}", "C", "Pulse P1", 3.0) for i in range(2)] + \
                [(f"de-x{i}", "E", "Pulse P1", 3.0) for i in range(2)] + [(f"us-u{i}", "U", "글로벌 명부 순환(미국)", 0.0) for i in range(8)]
        m = [r["market"] for r in _run(cands, n=6)]
        self.assertEqual((m.count("jp"), m.count("kr"), m.count("eu"), m.count("other"), m.count("cn")), (1, 1, 1, 0, 0))
        self.assertEqual(m.count("us"), 3)

    def test_script_tier_first(self):
        cands = [("us-ev1", "E1", "Pulse P1 보도자료", 2.5), ("us-ev2", "E2", "사건 대기열: 실적", 1.5), ("us-rot", "R", "글로벌 명부 순환(미국)", 0.0)]
        cov = {"us-ev1": {"id": "us-ev1", "fin": "0", "call": "0", "ir": "", "checked": "2026-12-13"},
               "us-rot": {"id": "us-rot", "fin": "1", "call": "1", "ir": "", "checked": "2026-12-13"}}
        self.assertEqual([r["id"] for r in _run(cands, cov=cov, n=3)], ["us-ev2", "us-rot", "us-ev1"])   # A·U 안에서 사건 → 순환, 그다음 B·N(사건이어도)
        self.assertEqual(D.event_cat("SEC 8-K 실적·IR 자료"), ["어닝", "프레스"])

    def test_convergence_raises_score(self):
        cands = [("us-one", "O", "Pulse P2 기사", 1.5), ("us-two", "W", "발굴 원천 leads.csv", 1.0), ("us-two", "W", "주목 감지", 1.0),
                 ("us-two", "W", "사건 대기열: 수주 계약", 1.5)]
        self.assertEqual(_run(cands, n=2)[0]["id"], "us-two")


class TRescoreFilter(unittest.TestCase):
    """2026-12-14 마스터 "고쳐라" — 잡문서가 재산정 몫을 먼저 쓰고, 사업 매각이 M&A로 안 잡히던 것"""
    def test_divest_is_ma(self):
        t = "Baker Hughes Advances Portfolio Transformation with $3.5 Billion Agreement to Sell Subsea & Surface Pressure Systems Business to Expro"
        self.assertIn("M&A", D.event_cat(t))
        self.assertIn("M&A", D.event_cat("Expro to Buy Baker Hughes' Subsea Business"))
        self.assertNotIn("M&A", D.event_cat("Sell-side analysts upbeat on margins"))
        self.assertIn("어닝", D.event_cat("halma-plc-trading-update-september-2025.pdf"))

    def test_junk(self):
        for t in ("tld4030-12es-firmware-user-manual-myicp-usermanual", "Healthcare finance case study - Siemens",
                  "Electrical Engineer in Clearfield, Utah", "Testing your defences against SQL injection"):
            self.assertTrue(D.is_junk(t), t)
        self.assertFalse(D.is_junk("Baker Hughes to Sell Subsea Business to Expro"))
        self.assertGreater(D.event_weight("보도자료 Agreement to Sell Subsea Business for $3.5 Billion"),
                           D.event_weight("보도자료 Airbus A350 cabin story"))

    def test_rescore_order_and_cap(self):
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "valuation" / "v2"))
        import alpha_watch as A
        items = [{"doc_type": "보도자료", "title": "Infineon firmware user manual", "entities_matched": ["co-a"], "published_at": "2026-12-14"},
                 {"doc_type": "보도자료", "title": "Siemens newsroom story", "entities_matched": ["co-b", "eu-b"], "published_at": "2026-12-14"},
                 {"doc_type": "보도자료", "title": "BKR to Sell Subsea Business for $3.5 Billion", "entities_matched": ["co-c"], "published_at": "2026-12-14"}]
        rows = {k: {"total": 4.0, "scored_on": "20261107"} for k in ("co-a", "co-b", "eu-b", "co-c")}
        q, st = [], {}
        with mock.patch("gate_ids.watch", return_value=set(rows)), \
                mock.patch.object(A, "enqueue", side_effect=lambda e, *a, **k: q.append(e) or True), \
                mock.patch.object(A.common, "load_yaml", return_value={"rescore_daily_max": 2}), \
                mock.patch.object(A.common, "load_state", return_value={}), \
                mock.patch.object(A.common, "save_state", side_effect=lambda n, v: st.update(v)), \
                mock.patch.object(A, "RESCORE_LOG", Path(__import__("tempfile").mkdtemp()) / "r.csv"):
            from datetime import datetime
            A.event_rescore(items, rows, datetime(2026, 12, 14, 10))
        self.assertEqual(q, ["co-c", "co-b", "eu-b"])   # 매각 먼저, 설명서 제외, 짝 id는 몫 1개
        self.assertEqual(st["n"], 2)


if __name__ == "__main__":
    unittest.main()
