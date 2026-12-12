import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "valuation" / "v2"))
import coverage_fetch as c  # noqa: E402


class T(unittest.TestCase):
    def test_parse(self):
        p = c.parse_title("Rheinmetall Aktie: RBC kappt Kursziel auf 1.300 Euro - Börse Express", "Rheinmetall")
        self.assertEqual((p["firm"], p["target"], p["action"], p["currency"]), ("RBC", 1300.0, "하향", "EUR"))
        p = c.parse_title("Rheinmetall stock price target cut to €1,099 by Citi on guidance concerns - Investing.com", "Rheinmetall")
        self.assertEqual((p["firm"], p["target"]), ("Citi", 1099.0))

    def test_not_target(self):   # 퍼센트·변동폭·지수 이름 숫자는 목표가가 아니다
        self.assertIsNone(c.parse_title("Rheinmetall-Aktie EuroStoxx50 Gewinner: Plus 1,3 Prozent trotz Kurszielkürzung – warum Barclays - X", "Rheinmetall"))
        self.assertIsNone(c.parse_title("Rheinmetall Aktie: Barclays streicht 660 Euro vom Kursziel – und die Aktie steigt - X", "Rheinmetall"))
        self.assertIsNone(c.parse_title("Rheinmetall Climbs 3.3% as Traders Weigh Hamburg Guidance Against RBC's Trimmed Target - X", "Rheinmetall"))

    def test_fill_offline(self):
        xml = ("<rss><channel><item><title>Rheinmetall Aktie: Bernstein senkt Kursziel auf 950 Euro - B</title>"
               "<link>u</link><pubDate>Wed, 25 Nov 2026 08:00:00 GMT</pubDate><source>B</source></item></channel></rss>")
        from datetime import date
        rows = c.fill("zz-test", "Rheinmetall", dry=True, http=lambda u: xml, today=date(2026, 12, 12))
        self.assertEqual(rows[0]["firm"], "Bernstein")


if __name__ == "__main__":
    unittest.main()
