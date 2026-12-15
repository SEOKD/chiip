"""알파 대상 전 섹터 확장(마스터 지시 2026-12-15 "알파 대상을 전(全) 섹터로 확장하라", ADR-056) — AI 밖 섹터는 병목 칸에 구조적 우위"""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for p in ("scripts/alpha", "scripts/sectors", "radar"):
    sys.path.insert(0, str(ROOT / p))
import score  # noqa: E402
import sector_map  # noqa: E402
import sector_shadow  # noqa: E402
import ib_conf  # noqa: E402

W = {"upside": 0.30, "gap": 0.30, "bottleneck": 0.20, "asymmetry": 0.20, "attention": 0.10}


class T(unittest.TestCase):
    def _run(self, rows, tags, judged):
        ix = {"by_id": tags, "by_ticker": {}}
        with mock.patch.object(sector_map, "index", return_value=ix), mock.patch.object(sector_map, "is_ai", side_effect=lambda s: s == "semicap"), \
                mock.patch.object(sector_shadow, "judged_edge", return_value=judged), \
                mock.patch.object(sector_shadow, "cfg", return_value={"edge_sources": ["card", "judgment", "bottleneck"]}):
            return score.sector_neutral(rows, {"weights": W})

    def test_non_ai_uses_edge_struct(self):
        rows = {"us-t": {"total": 3.0, "components": {"upside": 4, "gap": 4, "bottleneck": 1, "asymmetry": 2}},
                "us-amat": {"total": 6.0, "components": {"upside": 6, "gap": 6, "bottleneck": 6, "asymmetry": 6}}}
        out = self._run(rows, {"us-t": "comm", "us-amat": "semicap"}, {"us-t": 7.0})
        self.assertEqual(out["us-t"]["edge_src"], "judgment")
        self.assertEqual(out["us-t"]["total_v1"], 3.0)
        self.assertAlmostEqual(out["us-t"]["total"], round((0.3 * 4 + 0.3 * 4 + 0.2 * 7 + 0.2 * 2) / 1.0, 2))
        self.assertNotIn("total_v1", out["us-amat"])          # AI 밸류체인은 병목 그대로

    def test_no_edge_keeps_score(self):
        rows = {"us-x": {"total": 3.0, "components": {"upside": 4, "gap": 4, "bottleneck": 1, "asymmetry": 2}}}
        out = self._run(rows, {"us-x": "financials"}, {})
        self.assertEqual(out["us-x"]["total"], 3.0)            # 구조적 우위 판단이 없으면 병목 대체 — 점수 그대로

    def test_conf_feed_scope_line(self):
        txt = "AT&T 콘퍼런스\n\n☞ 알파 영향: 없음 — 알파 대상 아님(통신 서비스)"
        with mock.patch.object(ib_conf, "alpha", return_value={}) as m, mock.patch("ib_funnel.to_id", return_value="us-zz"):
            out = ib_conf.fix_alpha_scope(txt, "ZZ")
        self.assertNotIn("대상 아님", out)
        self.assertIn("알파 산정 대기", out)                   # 점수 없음 → 대기열
        self.assertTrue(m.called)
        self.assertEqual(ib_conf.fix_alpha_scope("☞ 알파 영향: 마진 동인 상향 — 알파 재산정 대기", "ZZ"), "☞ 알파 영향: 마진 동인 상향 — 알파 재산정 대기")


if __name__ == "__main__":
    unittest.main()
