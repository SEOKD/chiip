import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "portfolio"))
import tenbagger_gate as g  # noqa: E402

C = dict(g.DEFAULT)


def rows():
    mk = lambda i, ok, why="": {"id": i, "ticker": i.upper(), "ok": ok, "why": why, "alpha": 6.0, "upside": 0.3, "rr": 2.0}
    return {"a": mk("a", True), "b": mk("b", False, "업사이드 +10% < 20%"), "c": mk("c", True)}


def test_adds_only_passing_and_new():
    hold = [{"id": "c", "ticker": "C", "status": "관심"}]
    adds, drops = g.decide(hold, rows(), C, {}, "2026-11-29")
    assert [x["id"] for x in adds] == ["a"] and drops == []


def test_drop_own_after_two_days_not_master():
    hold = [{"id": "b", "ticker": "B", "status": "관심", "added_by": g.TAG}, {"id": "x", "ticker": "X", "status": "관심", "added_by": "master"}]
    st = {}
    assert g.decide(hold, rows(), C, st, "2026-11-29")[1] == []
    assert [i for i, _ in g.decide(hold, rows(), C, st, "2026-11-30")[1]] == ["b"]


def test_master_removed_not_readded():
    hold = [{"id": "a", "ticker": "A", "status": "종료", "added_by": "master"}]
    assert g.decide(hold, rows(), C, {}, "2026-11-29")[0][0]["id"] == "c"
