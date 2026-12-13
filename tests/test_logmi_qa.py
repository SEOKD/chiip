"""ログミー 로그인 세션 수집(2026-12-13 마스터 지시) — 목록·글 파싱, 잠김 판정, 쿠키 저장(값 출력 없음)"""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "radar"))
import login_fetch as LF  # noqa: E402
from pollers import logmi_qa as L  # noqa: E402

IDX = ('<a href="https://finance.logmi.jp/companies/1365"><span>ANYCOLOR株式会社</span><span>(</span><span>5032</span><span>)</span>'
       '<span>東証プライム</span><span>2026/12/09</span></a><a href="https://finance.logmi.jp/companies/77"><span>X社</span>(<span>1234</span>)<span>2026/11/01</span></a>')
COMP = ('<a href="https://finance.logmi.jp/articles/386678"> <span>開催日: 2026.12.09</span> ANYCOLOR、2Q 決算説明</a>'
        '<a href="https://finance.logmi.jp/articles/385827"> 開催日: 2026.09.09 ANYCOLOR、1Q</a>')


class T(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(L.parse_index(IDX)[0], ("1365", "5032", "ANYCOLOR株式会社", "2026-12-09"))
        a = L.parse_company(COMP)
        self.assertEqual([(x[0], x[1]) for x in a], [("386678", "2026-12-09"), ("385827", "2026-09-09")])
        self.assertNotIn("href", a[0][2])

    def test_poll_new_article_only(self):
        pages = {"https://finance.logmi.jp/companies": IDX, "https://finance.logmi.jp/companies/1365": COMP,
                 "https://finance.logmi.jp/articles/386678": "<p>開催日 2026/12/09</p><p>質疑応答 質問者：…</p><div class='LockForm_container'></div>"}
        get = lambda u: (pages.get(u, ""), {"site": "logmi", "session": False, "locked": "LockForm_container" in pages.get(u, ""), "logged_in": False})
        st = {"seen": ["385827"], "ids": {}, "last_index": "2026-12-01"}
        tmp = Path(tempfile.mkdtemp())
        with mock.patch.object(L.common, "load_state", return_value=st), mock.patch.object(L.common, "save_state"), \
                mock.patch.object(L, "tracked", return_value={"5032": "jp-5032"}), \
                mock.patch("pollers.jp_ir_qa.CACHE", tmp), mock.patch.object(L.common, "now_kst", return_value=L.datetime(2026, 12, 13, 10, tzinfo=L.common.KST)):
            items = L.poll(get=get)
        self.assertEqual(len(items), 1)
        it = items[0]
        self.assertTrue(it["partial"] if "partial" in it else it.get("extra", {}).get("partial", True))

    def test_set_cookie_and_session(self):
        tmp = Path(tempfile.mkdtemp())
        with mock.patch.object(LF, "JARS", tmp), mock.patch.object(LF.common, "save_state"), mock.patch.object(LF.common, "load_state", return_value={}):
            LF.set_cookie("logmi", "abc123")
            self.assertTrue(LF.has_session("logmi"))
            self.assertIn("finance_session_id", (tmp / "logmi.txt").read_text(encoding="utf-8"))
        self.assertEqual(LF.site_of("https://finance.logmi.jp/articles/1"), "logmi")
        self.assertIsNone(LF.site_of("https://www.tel.co.jp/ir/"))


if __name__ == "__main__":
    unittest.main()
