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


if __name__ == "__main__":
    unittest.main()
