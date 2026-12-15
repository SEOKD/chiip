"""IB식 발굴 깔때기(radar/ib_funnel.py, ADR-055, 2026-12-15 마스터 지시) — 소싱 유형·적신호·관문·심사표·확신 등급·위원회 규칙·성적표"""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "radar"))
import ib_funnel as F  # noqa: E402
import daily_new as dn  # noqa: E402

TODAY = date(2026, 12, 15)


def _cfg(**over):
    c = {k: (dict(v) if isinstance(v, dict) else v) for k, v in F.DEFAULT.items()}
    c["enabled"] = True
    for k, v in over.items():
        c[k] = {**c[k], **v} if isinstance(c.get(k), dict) else v
    return c


def _cand(i, ideas, feat=None):
    a = {"id": i, "name": i.upper(), "ideas": [], "feat": feat or {}}
    for typ, s, day, why in ideas:
        x = F._idea(i, i, typ, s, day, why)
        x["eff"] = F._eff(x, TODAY, _cfg())
        a["ideas"].append(x)
    return a


class TSourcing(unittest.TestCase):
    def test_event_types(self):
        self.assertEqual(F.event_types("실적: [SEC 8-K 실적·IR 자료] ACME"), {"E1", "E0"})
        self.assertEqual(F._best_type(F.event_types("공시: [SEC 8-K 인수·처분] ACME")), "E2")
        self.assertEqual(F._best_type(F.event_types("Baker Hughes Agreement to Sell Subsea Business to Expro")), "E2")
        self.assertIn("E5", F.event_types("ACME names new CEO"))
        self.assertEqual(F.event_types("Investing in learning and skills"), {"E0"})
        # 8-K 항목이 있으면 '중요 계약'만 E3 — 'IR 자료'의 프레스 분류로 E3가 붙지 않는다
        self.assertEqual(F.event_types("공시: [SEC 8-K IR 자료] ACME"), {"E0"})
        # 실적 '날짜 공지'는 촉매 일정(C1)이지 실적 사건이 아니다
        self.assertEqual(F.event_types("보도자료: [IR] NFLX: Netflix to Announce Fourth Quarter 2026 Financial Results"), {"C1"})
        self.assertEqual(F.event_types("ACME Sets Date for Third Quarter Earnings Call"), {"C1"})
        self.assertIn("E1", F.event_types("ACME Reports Record Fourth Quarter Results"))

    def test_decay(self):
        c = _cfg()
        x = F._idea("us-a", "A", "E1", 7.0, date(2026, 12, 12), "w")
        self.assertAlmostEqual(F._eff(x, TODAY, c), 3.5, places=2)                  # 사건 반감기 3일
        y = F._idea("us-a", "A", "F1", 7.0, date(2026, 9, 1), "w")
        self.assertAlmostEqual(F._eff(y, TODAY, c), 7.0 * 0.35, places=2)           # 수급은 바닥 0.35
        z = F._idea("us-a", "A", "C1", 4.0, date(2026, 12, 20), "w")
        self.assertEqual(F._eff(z, TODAY, c), 4.0)                                   # 30일 안 촉매는 그대로
        self.assertEqual(F._eff(F._idea("us-a", "A", "C1", 4.0, date(2027, 2, 1), "w"), TODAY, c), 0.0)

    def test_to_id_from_lead(self):
        with mock.patch.object(F, "_index", return_value=({("kr", "033230"): "kr-033230"}, {"us:MKSI": "co-mks"}, {})):
            self.assertEqual(F.to_id("us", "MKSI"), "co-mks")       # 감시 목록 id 우선
            self.assertEqual(F.to_id("us", "NASDAQ:ZZZ"), "us-zzz")
            self.assertEqual(F.to_id("kr", "033230"), "kr-033230")
            self.assertIsNone(F.to_id("tw", "9999"))


class TFlagsGates(unittest.TestCase):
    def test_dilution_kill_small_soft_large(self):
        a = _cand("us-x", [("E3", 5.0, TODAY, "사건 대기열: 공시: [SEC 8-K 중요 계약·증권 발행] X")])
        kills, pen = F.red_flags(a, {"mcap_usd": 4e8}, _cfg())
        self.assertTrue(kills and "증권 발행" in kills[0])
        kills, pen = F.red_flags(a, {"mcap_usd": 5e9}, _cfg())
        self.assertFalse(kills)
        self.assertTrue(any("미등록 증권" in w for w, _ in pen))

    def test_soft_penalties(self):
        a = _cand("us-x", [("E1", 7.0, TODAY, "Pulse P1 실적")])
        _k, pen = F.red_flags(a, {"r13": 1.2, "g_rev": -0.2, "opm": -0.05, "beta": 3.0}, _cfg())
        names = " ".join(w for w, _ in pen)
        self.assertIn("100%", names)
        self.assertIn("역성장", names)
        self.assertIn("베타", names)
        # 뉴스 없는 급등은 무겁게(되돌림), 뉴스 동반은 가볍게(표류)
        q = _cand("us-q", [("Q1", 5.5, TODAY, "screen")])
        pq = dict(F.red_flags(q, {"r13": 1.2}, _cfg())[1])
        pe = dict(F.red_flags(a, {"r13": 1.2}, _cfg())[1])
        self.assertGreater(max(pq.values()), max(pe.values()))

    def test_gates(self):
        c = _cfg()
        a = _cand("us-x", [("E1", 7.0, TODAY, "w")])
        with mock.patch.object(dn, "ticker", return_value="us:X"):
            self.assertTrue(any("시가총액" in g for g in F.gates(a, {"mcap_usd": 2e8}, ["EVT"], c)))
            self.assertFalse(F.gates(a, {"mcap_usd": 2e8, "adv_usd": 3e6, "price": 10}, ["EVT", "FLOW"], c))   # 수렴하면 하한을 낮춘다
            self.assertTrue(any("거래대금" in g for g in F.gates(a, {"mcap_usd": 5e9, "adv_usd": 5e5}, ["EVT"], c)))
            self.assertFalse(F.gates(a, {}, ["EVT"], c))   # 자료 없으면 통과(핵심 빈칸으로 점수 상한)
            b = {**a, "name": "BLUE SKY ACQUISITION CORP"}
            self.assertTrue(any("모델 불일치" in g for g in F.gates(b, {}, ["EVT"], c)))
            self.assertTrue(any("모델 불일치" in g for g in F.gates(a, {"industry": "Real Estate"}, ["EVT"], c)))
            self.assertTrue(any("모델 불일치" in g for g in F.gates(a, {"industry": "Banking"}, ["EVT"], c)))


class TScorecard(unittest.TestCase):
    def test_subscores(self):
        self.assertGreater(F.sub_expect({"fpe": 12, "pfcf": 12.5, "fpeg": 0.6}, 20.0), 8.0)      # 섹터보다 싸고 FCF 8% = 덜 반영
        self.assertLess(F.sub_expect({"fpe": 40, "pfcf": 80, "fpeg": 3.0}, 20.0), 3.5)            # 섹터 두 배·FCF 1% = 많이 반영
        self.assertIsNone(F.sub_expect({"hi52": 100, "price": 20}, None))                          # 52주 위치는 가치가 아니라 추세(2026-12-15 조사 반영)
        # 추세 — 52주 고점 근접이 가점(George·Hwang 2004), 꾸준한 상승 +0.5, 일본은 절반
        self.assertGreater(F.sub_trend({"hi52": 100, "price": 95, "r26": 0.3, "r13": 0.12}), F.sub_trend({"hi52": 100, "price": 55, "r26": -0.2}))
        self.assertEqual(F.sub_trend({"hi52": 100, "price": 95, "r26": 0.3, "r13": 0.12}) - F.sub_trend({"hi52": 100, "price": 95, "r26": 0.3, "r13": 0.29}), 0.5)
        self.assertLess(abs(F.sub_trend({"hi52": 100, "price": 100, "r26": 0.4}, "jp") - 5.0), abs(F.sub_trend({"hi52": 100, "price": 100, "r26": 0.4}) - 5.0))
        self.assertGreater(F.sub_quality({"opm": 0.25, "gm": 0.6, "roe": 0.25}), 9.5)
        self.assertGreater(F.sub_growth({"g_rev": 0.3, "g_rev_q": 0.45}), F.sub_growth({"g_rev": 0.3, "g_rev_q": 0.1}))   # 가속 가점
        self.assertEqual(F.sub_edge("A", {"n_an": 5}), 10.0)
        self.assertEqual(F.sub_edge("U", {"n_an": 0}), 4.0)
        self.assertEqual([F.sub_convergence(["EVT"] * k) for k in (1, 2, 3, 4)], [3.0, 6.0, 8.0, 10.0])
        self.assertIsNone(F.sub_quality({}))

    def test_delta_uses_surprise_and_revisions(self):
        a = _cand("us-x", [("Q1", 5.5, TODAY, "screen")])
        d0 = F.sub_delta(a, {})
        d1 = F.sub_delta(a, {"sur": [22.0, 8.0, 5.0, 3.0]})
        self.assertGreater(d1, d0)
        d2 = F.sub_delta(a, {"n_an": 10, "buy_share": 0.8, "buy_share_3m": 0.6})
        self.assertGreater(d2, d0)
        d3 = F.sub_delta(a, {"n_an": 10, "rec_net": 0.7, "rec_net_3m": 0.4, "buy_share": 0.5, "buy_share_3m": 0.5})
        self.assertGreater(d3, d0)                                              # 순매수 비중 변화가 있으면 그것을 쓴다

    def test_surprise_streak_not_size(self):
        """같은 방향이 이어질 때만 표류가 크다(Loh·Warachka 2012) — 큰 서프라이즈라도 연속을 깨면 낮다"""
        self.assertEqual(F.surprise_streak([12.0, 8.0, -3.0]), 2)
        self.assertEqual(F.surprise_streak([-5.0, -2.0, 4.0]), -2)
        self.assertEqual(F.surprise_streak([30.0, -8.0, -5.0]), 1)
        e1 = _cand("us-x", [("E1", 3.0, TODAY, "실적")])
        self.assertGreater(F.sub_delta(e1, {"sur": [6.0, 5.0, 4.0]}), F.sub_delta(e1, {"sur": [40.0, -8.0, -5.0]}))
        _k, pen = F.red_flags(e1, {"sur": [-6.0, -3.0, 2.0]}, _cfg())
        self.assertTrue(any("연속 하회" in w for w, _ in pen))

    def _score(self, a, feat, tier="A", sec="semicap", pri=None):
        pri = pri or {"types": {}, "sectors": {"semicap": {"n": 34, "hit": 16, "p": 0.45}}, "p_all": 0.14}
        with mock.patch.object(F, "features", return_value=feat), mock.patch.object(dn, "tier", return_value=tier), \
                mock.patch.object(dn, "market", return_value="us"), mock.patch.object(F, "sector_key", return_value=sec), \
                mock.patch.object(F, "_med_fpe", return_value=({}, 20.0)), mock.patch.object(dn, "ticker", return_value="us:X"):
            return F.score_one(a, TODAY, _cfg(), pri, {}, {})

    def test_high_tier_and_missing_cap(self):
        feat = {"mcap_usd": 8e9, "adv_usd": 6e7, "price": 88, "hi52": 100, "fpe": 14, "fpeg": 0.6, "pfcf": 18, "opm": 0.22, "gm": 0.55, "roe": 0.22,
                "g_rev": 0.35, "g_rev_q": 0.45, "g_eps": 0.4, "n_an": 12, "sur": [15.0, 9.0, 6.0, 4.0], "r13": 0.1, "r26": 0.25}
        a = _cand("us-x", [("E1", 7.0, TODAY, "Pulse P1 실적"), ("F1", 7.0, TODAY, "단서 insider")])
        r = self._score(a, feat)
        self.assertEqual(r["conv"], "H", r)
        self.assertGreaterEqual(r["composite"], 7.0)
        self.assertGreater(r["p_alpha5"], 0.3)
        self.assertIn("실적 모멘텀", r["archetypes"])
        self.assertIn("구조적 성장", r["archetypes"])
        self.assertIsNotNone(r["subs"]["trend"])
        b = _cand("us-y", [("E1", 7.0, TODAY, "Pulse P1 실적"), ("F1", 7.0, TODAY, "단서 insider")])
        r2 = self._score(b, {})   # 자료 없음 — 핵심 빈칸 5개 > 2 → 상한 5.9, H 불가
        self.assertLessEqual(r2["composite"], 5.9)
        self.assertNotEqual(r2["conv"], "H")

    def test_r2_from_data(self):
        a = _cand("us-x", [("Q1", 5.5, TODAY, "screen")])
        r = self._score(a, {"n_an": 10, "buy_share": 0.8, "buy_share_3m": 0.6})
        self.assertIn("R2", r["types"])
        self.assertIn("REV", r["families"])


def _row(i, market="us", conv="C", comp=6.0, sector="s1", fam="EVT", mcap=5e9, types=("E1",)):
    return {"id": i, "name": i, "market": market, "conv": conv, "composite": comp, "sector": sector, "lead_family": fam, "ai": False,
            "feat": {"mcap_usd": mcap}, "types": list(types), "tier": "A", "subs": {}, "kills": []}


class TSlate(unittest.TestCase):
    def _slate(self, rows, n, quota, slate=None, pri=None):
        c = _cfg(slate=slate or {})
        with mock.patch.object(F, "evaluate", return_value=(rows, [])), mock.patch.object(F, "fcfg", return_value=c), \
                mock.patch.object(F, "priors", return_value=pri or {"types": {}}), \
                mock.patch.object(dn, "cfg", return_value={"n": n, "quota": quota}):
            return F.slate(TODAY, n)

    def test_quota_sector_family_caps(self):
        rows = [_row(f"us-{k}", sector="semicap") for k in range(6)] + [_row("jp-1", market="jp"), _row("jp-2", market="jp"), _row("jp-3", market="jp")] \
            + [_row(f"us-o{k}", sector=f"s{k}", fam="FLOW") for k in range(6)]
        got = self._slate(rows, 10, {"us": {"max": 10}, "jp": {"max": 2}}, slate={"explore_slots": 0, "per_sector_max": 3, "family_max_share": 0.6})
        mk = [r["market"] for r in got]
        self.assertEqual(len(got), 10)
        self.assertLessEqual(mk.count("jp"), 2)
        self.assertLessEqual(sum(1 for r in got if r["sector"] == "semicap"), 3)
        self.assertLessEqual(sum(1 for r in got if r["lead_family"] == "EVT"), 6)

    def test_explore_slots_prefer_unlearned_sources(self):
        rows = [_row(f"us-h{k}", conv="H", comp=8.0, sector=f"h{k}") for k in range(8)] \
            + [_row("us-z", conv="X", comp=3.0, sector="z", fam="FILL", types=("Z1",)), _row("us-q", conv="X", comp=2.5, sector="q", fam="QNT", types=("Q1",))]
        pri = {"types": {"Z1": {"n": 112}, "Q1": {"n": 2}, "E1": {"n": 40}}}
        got = self._slate(rows, 8, {"us": {"max": 8}}, slate={"explore_slots": 1}, pri=pri)
        self.assertIn("us-q", [r["id"] for r in got])          # 표본 적은 원천이 탐색 자리
        self.assertEqual(sum(1 for r in got if r.get("slot") == "탐색"), 1)

    def test_relax_fills_when_caps_bind(self):
        rows = [_row(f"us-{k}", sector="same") for k in range(5)]
        got = self._slate(rows, 5, {"us": {"max": 5}}, slate={"explore_slots": 0, "per_sector_max": 2})
        self.assertEqual(len(got), 5)                           # 시장 할당만 끝까지 지키고 나머지 상한은 푼다
        self.assertTrue(any(r["slot"] == "보충(상한 풂)" for r in got))

    def test_micro_cap(self):
        rows = [_row(f"us-{k}", sector=f"s{k}", mcap=5e8) for k in range(6)] + [_row(f"us-b{k}", sector=f"b{k}", comp=5.0) for k in range(4)]
        got = self._slate(rows, 8, {"us": {"max": 8}}, slate={"explore_slots": 0, "micro_max": 4})
        self.assertLessEqual(sum(1 for r in got[:8] if r["feat"]["mcap_usd"] < 1e9 and r["slot"] != "보충(상한 풂)"), 4)


class TAttribution(unittest.TestCase):
    def test_legacy_types(self):
        self.assertEqual(F.legacy_type("글로벌 명부 순환(미국)"), "Z1")
        self.assertEqual(F.legacy_type("발굴 원천 quiet_latest.json"), "F4")
        self.assertEqual(F.legacy_type("사건 대기열: 실적: [SEC 8-K 실적] X"), "E1")
        self.assertEqual(F.legacy_type("주목 감지 2026-12-14 ib|volume"), "A1")

    def test_attrib_shrinkage(self):
        d = Path(tempfile.mkdtemp())
        log = d / "daily_new.csv"
        log.write_text("date,id,name,why\n" + "".join(f"2026-12-0{1 + k % 5},us-q{k},Q,발굴 원천 quiet_latest.json\n" for k in range(10))
                       + "".join(f"2026-12-07,us-z{k},Z,글로벌 명부 순환(미국)\n" for k in range(30)), encoding="utf-8")
        rows = {**{f"us-q{k}": {"total": 6.0 if k < 4 else 3.0} for k in range(10)}, **{f"us-z{k}": {"total": 2.0} for k in range(30)}}
        with mock.patch.object(dn, "LOG", log), mock.patch.object(F, "CARDS", d / "none.jsonl"), mock.patch.object(F, "_jl", return_value={"rows": rows}), \
                mock.patch.object(F, "sector_key", return_value=None), mock.patch.object(F, "fcfg", return_value=_cfg()):
            a = F.attrib(write=False, today=TODAY)
        q, z = a["types"]["F4"], a["types"]["Z1"]
        self.assertEqual((q["n"], q["hit"]), (10, 4))
        self.assertAlmostEqual(q["p"], (4 + 0.08 * 20) / (10 + 20), places=4)      # 베타 축소
        self.assertLess(z["p"], q["p"])
        self.assertGreater(F.sub_track(["F4"], a, 0.08), F.sub_track(["Z1"], a, 0.08))


class TDailyNewHook(unittest.TestCase):
    def test_pick_uses_funnel_when_enabled(self):
        r = {**_row("us-a"), "ideas": [], "best": {}, "penalties": [], "why": "w", "events": []}
        with mock.patch.object(dn, "cfg", return_value={"funnel": {"enabled": True}}), mock.patch.object(F, "slate", return_value=[r]):
            got = dn.pick(TODAY, 1)
        self.assertEqual(got[0]["id"], "us-a")
        self.assertNotIn("ideas", got[0])
        self.assertNotIn("feat", got[0])


if __name__ == "__main__":
    unittest.main()
