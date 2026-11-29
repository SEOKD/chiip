"""삼성 웨이퍼 가격 추적(2026-11-29)"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
import wafer_price as w  # noqa: E402

PAGE = ('{\\"node\\":\\"3nm\\",\\"foundry\\":\\"Samsung 3GAE\\",\\"avgPrice\\":\\"$$15,000\\",\\"priceRange\\":\\"$$13,000 - $17,000\\",\\"confidence\\":\\"medium\\"}'
        '{\\"node\\":\\"Samsung 7/8nm (SF7)\\",\\"maskSetCost\\":\\"$$3M\\",\\"totalNre\\":\\"$$4.8M\\"}')


def r(d, f, a):
    return {"date": d, "foundry": f, "node": "", "avg": str(a), "low": "", "high": ""}


class T(unittest.TestCase):
    def test_parse_skips_mask_table(self):
        got = w.parse(PAGE)
        self.assertEqual([(g["foundry"], g["avg"], g["low"], g["high"]) for g in got], [("Samsung 3GAE", 15000.0, 13000.0, 17000.0)])

    def test_change_any_node(self):
        rs = [r("2026-11-01", "Samsung SF7", 8000), r("2026-11-02", "Samsung SF7", 8500), r("2026-11-01", "Samsung 3GAE", 15000), r("2026-11-02", "Samsung 3GAE", 15000)]
        self.assertEqual([n for n, _, _ in w.changes(rs)], ["SF7"])

    def test_5nm_not_tsmc(self):
        self.assertFalse(w._match(r("d", "TSMC N5/N4", 1), "Samsung 5nm"))
        self.assertTrue(w._match(r("d", "Samsung 5nm", 1), "Samsung 5nm"))


if __name__ == "__main__":
    unittest.main()
