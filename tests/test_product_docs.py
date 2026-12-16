"""팔로업 기업 제품·기술 문서 감시(2026-12-16 마스터 지시) — 목록·사이트맵 파싱, 기준선, Pulse 분류·양식"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "radar"))

from pollers import product_docs as pd  # noqa: E402
import pulse  # noqa: E402
import pulse_feed  # noqa: E402

LIST_HTML = """<ul><li>
  <a href="javascript:goView(3993)">
      <div class="txt_area">
          <h3>삼성전기, Keysight ADS 시뮬레이션을 위한 MLCC 라이브러리 기능 개선</h3>
          <span>2026.12.14</span>
      </div></a></li><li>
  <a href="javascript:goView(3989)">
      <div class="txt_area">
          <h3>고성능 Package 반도체를 위한 Low ESL MLCC(3단자, 4단자) 소개</h3>
          <span>2026.12.11</span>
      </div></a></li></ul>"""
VIEW_HTML = """<html><nav>메뉴 제품 검색</nav><div class="view_content_box_inner"><p>AI 서버용 CPU, GPU, ASIC 등 고성능 반도체의
전원 무결성 요구가 높아지면서 Low ESL MLCC 채용이 확대되고 있습니다. 4단자 MLCC는 2Q27 출시 예정입니다.</p></div></html>"""
SEMCO = {"id": "co-semco", "name": "삼성전기 Component Center", "language": "ko", "mode": "list",
         "lists": [{"url": "https://product.samsungsem.com/product-news/list.do?language=kr", "section": "product-news", "kind": "제품 뉴스"}],
         "item_rx": r'goView\((?P<id>\d+)\)">\s*<div class="txt_area">\s*<h3>(?P<title>.*?)</h3>\s*<span>(?P<date>[\d.]+)</span>',
         "view": "https://product.samsungsem.com/{section}/view.do?idx={id}&language=kr", "body_marker": 'class="view_content_box_inner"'}


class TParse(unittest.TestCase):
    def test_list_items(self):
        with mock.patch.object(pd.common, "http_get", return_value=LIST_HTML.encode()):
            rows = pd.list_items(SEMCO, SEMCO["lists"][0])
        self.assertEqual([r[0] for r in rows], ["3993", "3989"])
        self.assertIn("Low ESL", rows[1][1])
        self.assertEqual(rows[1][2], "2026.12.11")
        self.assertTrue(rows[1][3].endswith("view.do?idx=3989&language=kr"))

    def test_text_of_marker_skips_menu(self):
        t = pd.text_of(VIEW_HTML.encode(), marker=SEMCO["body_marker"])
        self.assertTrue(t.startswith("AI 서버용"))
        self.assertNotIn("메뉴", t)

    def test_locs_wrong_namespace(self):
        xml = b'<?xml version="1.0"?><urlset xmlns="https://www.w3.org/2001/XMLSchema-instance"><url><loc>https://x.com/resource-library/white-papers/a</loc></url></urlset>'
        with mock.patch.object(pd.common, "http_get", return_value=xml):
            self.assertEqual(pd.locs("https://x.com/sitemap.xml"), ["https://x.com/resource-library/white-papers/a"])


class TFeedNested(unittest.TestCase):
    def test_feed_items_filter(self):
        atom = b"""<feed><entry><title>Manage Liquid-Cooled AI Factories</title><link rel="alternate" href="https://d/blog/a/"/></entry>
        <entry><title>Speed Up Image Generation</title><link href="https://d/blog/b/"/></entry></feed>"""
        with mock.patch.object(pd.common, "http_get", return_value=atom):
            rows = pd.feed_items({"feed": "https://d/feed", "title_rx": "liquid.cool"})
        self.assertEqual([r[0] for r in rows], ["https://d/blog/a/"])

    def test_locs_urlset_of_sitemaps(self):
        top = b"<urlset><url><loc>https://b.com/products/sitemap.xml</loc></url><url><loc>https://b.com/blog/sitemap.xml</loc></url></urlset>"
        child = b"<urlset><url><loc>https://b.com/blog/x</loc></url></urlset>"
        with mock.patch.object(pd.common, "http_get", side_effect=lambda u, timeout=30: top if u.endswith("/sitemap.xml") and u.count("/") == 3 else child):
            self.assertEqual(pd.locs("https://b.com/sitemap.xml"), ["https://b.com/blog/x", "https://b.com/blog/x"])


class TLinks(unittest.TestCase):
    def test_link_items_longest_text(self):
        page = b"""<a href="?module=Html&amp;action=SiteProduct&amp;sSubNo=2&amp;sNo=6">TC BONDER 4.5 GRIFFIN</a>
        <a href="?module=Html&amp;action=SiteProduct&amp;sSubNo=2&amp;sNo=6"><img/></a><a href="/company/">Company</a>"""
        with mock.patch.object(pd.common, "http_get", return_value=page):
            rows = pd.link_items({"pages": ["https://www.hanmisemi.com"], "link_rx": r"action=SiteProduct&sSubNo=\d+&sNo=\d+"})
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0][1], "TC BONDER 4.5 GRIFFIN")
        self.assertTrue(rows[0][0].startswith("https://www.hanmisemi.com"))


class TPoll(unittest.TestCase):
    def run_poll(self, state, list_html):
        saved = {}

        def get(url, timeout=25):
            return list_html.encode() if "list.do" in url else VIEW_HTML.encode()
        with mock.patch.object(pd.common, "load_yaml", return_value={"sites": [SEMCO]}), \
             mock.patch.object(pd.common, "load_state", return_value=state), \
             mock.patch.object(pd.common, "save_state", side_effect=lambda n, d: saved.update(d)), \
             mock.patch.object(pd.common, "http_get", side_effect=get), \
             mock.patch.object(pd, "_robots_ok", return_value=True):
            return pd.poll(), saved

    def test_baseline_then_new(self):
        items, st = self.run_poll({"seen": {}}, LIST_HTML)
        self.assertEqual(items, [])   # 첫 회차는 기준선만
        st["seen"]["co-semco"].remove("product-news:3989")
        items, _ = self.run_poll(st, LIST_HTML)
        self.assertEqual(len(items), 1)
        it = items[0]
        self.assertEqual(it["source_id"], "src-product-docs")
        self.assertIn("Low ESL", it["title"])
        self.assertTrue(it["published_at"].startswith("2026-12-11"))
        self.assertIn("2Q27", it["snippet"])

    def test_bulk_guard(self):
        many = "".join(f'<a href="javascript:goView({i})">\n<div class="txt_area">\n<h3>t{i}</h3>\n<span>2026.12.01</span>' for i in range(40))
        items, st = self.run_poll({"seen": {"co-semco": []}}, many)
        self.assertEqual(items, [])   # 한꺼번에 40개 = 개편 → 내지 않고 기준선만
        self.assertEqual(len(st["seen"]["co-semco"]), 40)


class TPulse(unittest.TestCase):
    def test_is_product_doc(self):
        self.assertTrue(pulse.is_product_doc({"title": "XENSIV PAS CO2 sensor firmware user guide", "url": ""}))
        self.assertTrue(pulse.is_product_doc({"title": "Application note: 48V power delivery", "url": ""}))
        self.assertFalse(pulse.is_product_doc({"title": "Company announces Q3 results", "url": ""}))
        self.assertFalse(pulse.is_product_doc({"title": "Careers: datasheet engineer", "url": ""}))

    def test_class_and_relevant(self):
        self.assertEqual(pulse.class_of("src-product-docs"), "제품 문서")
        self.assertTrue(pulse.relevant({"title": "한국어 제목", "language": "ko"}, "제품 문서"))

    def test_feed_renders_need_new(self):
        x = {"icon": "🧾", "name": "삼성전기", "code": "009150", "event": "4단자 Low ESL MLCC 2Q27 출시", "biz": "MLCC·기판·카메라모듈",
             "need": ["AI 패키지 전류 밀도↑ — 수백 MHz 대역 노이즈"], "new": ["4단자: 전원·그라운드 경로 2개씩, 2Q27 출시"],
             "view": "패키지 전원 무결성 부품 단가 상승 경로", "insight": 5, "why": ["회사 제품 뉴스 12/11"], "links": [["원문", "https://x"]]}
        txt = pulse_feed.block(0, x)
        self.assertLess(txt.index("■요구 조건"), txt.index("■새로 나온 것"))
        self.assertLess(txt.index("■새로 나온 것"), txt.index("■결론"))
        self.assertEqual(pulse_feed.wordy({"items": [dict(x, new=["가" * 60])]})[0][1], "new")


if __name__ == "__main__":
    unittest.main()
