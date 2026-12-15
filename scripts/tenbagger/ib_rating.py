"""IB식 구매 등급 — 마스터 지시 2026-12-07 "Buy 문턱을 +15%로 고정하지 마라 … 글로벌 IB 리서치 하우스의 의사결정 방식을 참조하라",
"이 방식대로 구매등급을 매기도록 하라. Strong Sell, Sell, Neutral, Buy, Strong Buy 5가지 등급으로".

글로벌 IB 등급 결정 방식(마스터 승인 요약)을 여섯 요인으로 옮긴다 — 업사이드 한 숫자로 등급을 정하지 않는다.
  ① 상대 기대수익: 커버리지(최근 리포트 원장) 중앙 업사이드 대비 초과분 ÷ 연 변동성 — "같은 섹터·커버리지 다른 종목보다 낫다"
  ② 밸류에이션 교차: DCF가 목표주가와 같은 방향인지 + 선정 멀티플이 동종 중앙 대비 프리미엄일 때 해자로 설명되는지
  ③ 내러티브: 단계(태동·확산 가점, 과밀·소멸·붕괴 감점)와 과밀도
  ④ 거래량·수급: 20일 ÷ 120일 평균 거래량과 50일 이동평균 대비 가격 — 거래량이 붙은 상승은 가점, 거래량이 붙은 하락은 감점
  ⑤ 촉매·확신도: 12개월 안 확인 사건(next_event·events)과 컨센서스 목표가 대비 다른 시각(variant)
  ⑥ 위험: 손익비와 약세 다운사이드
종합 점수(−1~+1) → 5등급. 그 위에 바닥 조건(업사이드 음수·손익비 1.0 미만이면 Buy·Strong Buy 금지, 촉매 없으면 Strong Buy 금지·Buy는 Neutral,
다운사이드 −50% 이하면 한 칸 낮춤)과 등급 비율 관리(커버리지 Buy·Strong Buy 비중이 상한을 넘으면 기존 Buy 무리의 중앙 점수에 못 미치는 새 Buy는 Neutral).
상수는 config/tenbagger.yaml rating.ib(등록부 prm-tb-rate-ib-*, 사전값). 모델이 고르지 않는다.

2026-12-15 세분화(마스터 지시 "IB 리서치 하우스의 접근 방식과 사고 논리, 의사결정 체제를 참조해 고도화하라. 지금 알고리즘보다 더 세분화해라", ADR-056).
6요인 비중·문턱은 그대로 두고 요인마다 세부 요인으로 나눈다(grade(…, ctx=…)일 때 — ctx가 없으면 옛 계산 그대로):
  ① 상대 기대수익 = 같은 업종 무리(커버리지 클러스터) 중앙 대비 + 자기자본비용(절대 문턱) 대비. 기대 총수익 = 업사이드 + 배당수익률
  ② 밸류 교차 = DCF · 해자로 설명되는 배수 프리미엄 · 유형별 교차 점검(scripts/valuation/v2/archetype.py — 자기 과거 배수 위치·역DCF 기대·
     사이클 위치·Rule of 40·FCF 수익률·수주 잔고·성장 조정 배수)
  ⑤ 촉매·확신 = 가장 가까운 확인 사건의 시점 창(90·180·365일) + 목표가 변이 + 추정치 변이(z) + 추정치 수정
  ⑥ 위험 = 손익비·약세 깊이 + 위험 등급(A·B·C·S)
그리고 등급 옆에 세 축을 따로 낸다 — 위험 등급(BofA·Citi 위험 등급), 확신도(GS 확신 목록·JPM 집중 목록), 단기 촉매(90일, JPM·Citi 촉매 관찰).
위원회 점검: Strong Buy·Strong Sell은 확신도 높음일 때만, 투기(S) 등급은 Strong Buy 없음. 옛 계산 결과는 det['v1']에 그림자로 남겨 원장에서 성과를 비교한다.
세부 상수는 config/ib_framework.yaml(등록부 prm-ib-*, 사전값).
"""
import csv
import functools
import json
import math
import re
from datetime import date, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "knowledge" / "models" / "tenbagger" / "rating_ledger.csv"
SEATS = ("Strong Sell", "Sell", "Neutral", "Buy", "Strong Buy")

DEFAULT = {
    "weights": {"relative": 0.30, "valuation": 0.20, "narrative": 0.15, "volume": 0.10, "catalyst": 0.10, "risk": 0.15},
    "cuts": {"strong_buy": 0.45, "buy": 0.15, "neutral": -0.15, "sell": -0.45},
    "rel_z_full": 0.5,          # 초과 기대수익 ÷ 변동성이 이 값이면 요인 만점
    "vol_default": 0.45,        # 변동성을 못 잴 때
    "coverage_days": 180,       # 커버리지 비교 기간
    "coverage_min": 10,         # 이보다 적으면 커버리지 중앙 대신 0을 쓴다
    "narrative": {"태동": 0.5, "확산": 1.0, "컨센서스": 0.0, "과밀": -0.5, "소멸": -1.0, "붕괴": -1.0},
    "crowding": {"높음": -0.3, "보통": 0.0, "낮음": 0.1},
    "catalyst_days": 365,
    "min_rr": 1.0,
    "deep_downside": -0.5,
    "buy_share_cap": 0.40,
}


def _clip(x, lo=-1.0, hi=1.0):
    return max(lo, min(hi, x))


@functools.lru_cache(maxsize=1)
def fw():
    """세분화 상수(config/ib_framework.yaml, ADR-056)"""
    p = ROOT / "config" / "ib_framework.yaml"
    return (yaml.safe_load(p.read_text(encoding="utf-8")) or {}) if p.exists() else {}


@functools.lru_cache(maxsize=1)
def ticker_industry():
    """datapack 티커 → 업종(커버리지 무리 판정용). 파일 머리만 읽는다 — id·이름·티커·업종이 앞에 있다"""
    out = {}
    for p in (ROOT / "knowledge" / "models" / "companies").glob("*/datapack.json"):
        try:
            head = p.read_text(encoding="utf-8")[:6000]
        except OSError:
            continue
        t = re.search(r'"ticker":\s*"([^"]+)"', head)
        i = re.search(r'"industry":\s*"([^"]*)"', head)
        if t:
            out[t.group(1)] = i.group(1) if i else None
    return out


def cluster_of(industry, c=None):
    for name, inds in (((c or fw()).get("clusters") or {}).get("map") or {}).items():
        if industry in (inds or []):
            return name
    return None


def coverage(today=None, days=180, legacy_roll=None, min_new=None):
    """최근 리포트 원장 종목별 마지막 행 — [(ticker, rating, upside, ib)].
    ADR-054(2026-12-14)부터 목표주가가 12개월 뒤 이익 기준(pt=12m)이라 옛 행(오늘 이익 기준)과 업사이드 눈금이 다르다:
    새 기준 행이 min_new곳 이상이면 새 기준 행만, 아니면 옛 행의 업사이드를 (1 + up) × (1 + legacy_roll) − 1로 옮겨 섞는다(legacy_roll = 측정한 다음 해 이익 성장 중앙값)"""
    if not LEDGER.exists():
        return []
    cut = ((today or date.today()) - timedelta(days=days)).isoformat()
    last = {}
    with LEDGER.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r.get("date", "") >= cut:
                last[r["ticker"]] = r
    out = []
    n_new = sum(1 for r in last.values() if r.get("pt") == "12m")
    only_new = min_new is not None and n_new >= min_new
    for tk, r in last.items():
        try:
            up = float(r.get("upside") or "nan")
        except ValueError:
            continue
        if r.get("pt") != "12m":
            if only_new:
                continue
            if legacy_roll:
                up = (1 + up) * (1 + legacy_roll) - 1
        try:
            ib = float(r.get("ib") or "nan")
        except ValueError:
            ib = float("nan")
        out.append((tk, r.get("rating", ""), up, ib))
    return out


def _median(xs):
    xs = sorted(x for x in xs if x == x)
    if not xs:
        return None
    n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def ann_vol(bars, window=252):
    c = [b["c"] for b in bars][-window - 1:]
    r = [math.log(b / a) for a, b in zip(c, c[1:]) if a > 0 and b > 0]
    if len(r) < 20:
        return None
    m = sum(r) / len(r)
    return (sum((x - m) ** 2 for x in r) / (len(r) - 1)) ** 0.5 * 252 ** 0.5


def volume_score(bars):
    """거래량이 붙은 방향 — (점수, 설명)"""
    if len(bars) < 120:
        return 0.0, "일봉 120일 미만 — 거래량 판단 없음"
    v20 = sum(b["v"] for b in bars[-20:]) / 20
    v120 = sum(b["v"] for b in bars[-120:]) / 120
    ma50 = sum(b["c"] for b in bars[-50:]) / 50
    px = bars[-1]["c"]
    if not v120 or not ma50:
        return 0.0, "거래량 자료 없음"
    vr, tr = v20 / v120, px / ma50 - 1
    s = _clip(tr / 0.15) * _clip((vr - 0.8) / 0.6, 0.0, 1.0)
    return round(s, 3), f"20일/120일 거래량 {vr:.2f}배, 50일선 대비 {tr:+.0%}"


def catalyst_score(dp, upside, today=None):
    """12개월 안 확인 사건 + 컨센서스 목표가와 다른 시각 — (점수, 촉매 있음, 설명)"""
    today = today or date.today()
    horizon = (today + timedelta(days=DEFAULT["catalyst_days"])).isoformat()
    t0 = today.isoformat()
    ev = []
    ne = (dp or {}).get("next_event") or {}
    if ne.get("date") and t0 <= str(ne["date"])[:10] <= horizon:
        ev.append(str(ne.get("tag") or ne["date"]))
    for e in (dp or {}).get("events") or []:
        if t0 <= str(e.get("date") or "")[:10] <= horizon:
            ev.append(str(e.get("tag") or e.get("date")))
    has = bool(ev)
    s = 0.5 if has else -0.5
    tm = (((dp or {}).get("consensus") or {}).get("ratings") or {}).get("target_mean")
    px = ((dp or {}).get("profile") or {}).get("price")
    why = f"12개월 안 확인 사건 {len(ev)}건" if has else "12개월 안 확인 사건 없음"
    try:
        if tm and px and upside is not None:
            cu = float(tm) / float(px) - 1
            gap = upside - cu
            s += _clip(gap / 0.3, -0.5, 0.5)
            why += f", 컨센서스 목표가 업사이드 {cu:+.0%} 대비 {gap:+.0%}p"
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    return round(_clip(s), 3), has, why


def valuation_score(dcf_up, upside, sel, moat):
    parts, why = [], []
    if dcf_up is None:
        why.append("DCF 산정 불가")
    else:
        same = (dcf_up >= 0) == (upside >= 0)
        parts.append(_clip(dcf_up / 0.3) * (1.0 if same else 0.7))
        why.append(f"DCF {dcf_up:+.0%}({'같은 방향' if same else '반대 방향'})")
    try:
        prem = float(sel.get("anchor") or sel["value"]) / float(sel["peer_p50"]) - 1   # 배수 괴리 지속(ADR-054) 전 앵커 — 요인 뜻을 그대로 둔다
        just = (moat or 0) * 5   # 해자 점수 0.04 = 강함 1개 → 프리미엄 20%까지 설명
        parts.append(_clip((just - prem) / 0.3))
        why.append(f"선정 배수 동종 중앙 대비 {prem:+.0%}, 해자로 설명되는 폭 {just:+.0%}")
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        pass
    return round(sum(parts) / len(parts), 3) if parts else 0.0, " · ".join(why)


def risk_score(rr, downside):
    if rr is None or rr != rr:
        return -0.5, "손익비 없음"
    s = _clip((rr - 1.0) / 2.0) if rr >= 1 else _clip(rr - 1.0)
    if downside is not None and downside <= -0.5:
        s -= 0.3
    return round(_clip(s), 3), f"손익비 {rr:.1f}, 약세 다운사이드 {downside:+.0%}" if downside is not None else f"손익비 {rr:.1f}"


def grade(s, dcf_up, dp, sel, bars, cfg=None, moat=None, today=None, cov=None, ctx=None):
    """s = scenario_build 결과(upside·rr·downside). → (등급, 상세 dict).
    ctx(ADR-056 세분화 재료: ke·arch·checks·mcap_usd·dy)가 있으면 세부 요인으로 계산하고, 옛 계산은 det['v1']에 그림자로 남긴다"""
    if ctx is not None:
        return grade2(s, dcf_up, dp, sel, bars, cfg, moat, today, cov, ctx)
    c = {**DEFAULT, **(cfg or {})}
    w, cuts = c["weights"], c["cuts"]
    up, rr, dn = float(s["upside"]), s.get("rr"), s.get("downside")
    cov = coverage(today, c["coverage_days"], c.get("coverage_legacy_roll"), c["coverage_min"]) if cov is None else cov
    med = _median([x[2] for x in cov]) if len(cov) >= c["coverage_min"] else 0.0
    vol = ann_vol(bars) or c["vol_default"]
    rel = _clip((up - med) / vol / c["rel_z_full"])
    val, val_why = valuation_score(dcf_up, up, sel, moat)
    nar = (dp or {}).get("narrative") or {}
    ns = _clip(c["narrative"].get(nar.get("stage"), 0.0) + c["crowding"].get(nar.get("crowding"), 0.0))
    vs, vs_why = volume_score(bars)
    cs, has_cat, cs_why = catalyst_score(dp, up, today)
    rs, rs_why = risk_score(rr, dn)
    f = {"relative": rel, "valuation": val, "narrative": ns, "volume": vs, "catalyst": cs, "risk": rs}
    score = round(sum(w[k] * f[k] for k in w), 3)
    g = ("Strong Buy" if score >= cuts["strong_buy"] else "Buy" if score >= cuts["buy"] else
         "Neutral" if score >= cuts["neutral"] else "Sell" if score >= cuts["sell"] else "Strong Sell")
    caps = []
    if g == "Strong Buy" and not has_cat:
        g = "Buy"; caps.append("촉매 없으면 Strong Buy 없음")
    if g in ("Strong Buy", "Buy") and dn is not None and dn <= c["deep_downside"]:
        g = SEATS[SEATS.index(g) - 1]; caps.append(f"다운사이드 {dn:+.0%} — 한 칸 낮춤")
    if g == "Buy" and not has_cat:
        g = "Neutral"; caps.append("촉매 없으면 싸도 Neutral")
    g, fl = floor(g, up, rr, c)
    caps += fl
    if g in ("Strong Buy", "Buy"):
        bs = [x for x in cov if x[1] in ("Strong Buy", "Buy")]
        share = len(bs) / len(cov) if cov else 0.0
        bmed = _median([x[3] for x in bs])
        if share >= c["buy_share_cap"] and bmed is not None and score < bmed:
            g = "Neutral"; caps.append(f"커버리지 Buy 비중 {share:.0%} ≥ {c['buy_share_cap']:.0%}, 점수 {score:.2f} < Buy 무리 중앙 {bmed:.2f}")
    det = {"score": score, "factors": {k: round(v, 3) for k, v in f.items()}, "coverage_median_upside": round(med, 4), "vol": round(vol, 4),
           "why": {"relative": f"업사이드 {up:+.0%} vs 커버리지 중앙 {med:+.0%}, 변동성 {vol:.0%}", "valuation": val_why,
                   "narrative": f"{nar.get('stage') or '미확인'}·과밀 {nar.get('crowding') or '미확인'}", "volume": vs_why, "catalyst": cs_why, "risk": rs_why},
           "caps": caps}
    return g, det


def floor(g, up, rr, cfg=None):
    """바닥 조건 — 토론 조율 뒤에도 다시 건다. 업사이드 음수·손익비 1.0 미만이면 Buy·Strong Buy 없음(2026-12-07)"""
    c = {**DEFAULT, **(cfg or {})}
    caps = []
    if g in ("Strong Buy", "Buy"):
        if up < 0:
            g = "Neutral"; caps.append(f"업사이드 {up:+.0%} 음수 — Buy 없음")
        elif rr is None or rr != rr or rr < c["min_rr"]:
            g = "Neutral"; caps.append(f"손익비 {rr} < {c['min_rr']} — Buy 없음")
    return g, caps


# ───────────────────────── 세분화(ADR-056, 2026-12-15) ─────────────────────────

def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def dividend_yield(dp):
    """배당수익률(소수) — datapack profile·dividend 칸. 없으면 None(기대 총수익 = 업사이드만)"""
    pr = (dp or {}).get("profile") or {}
    for k in ("dividend_yield", "div_yield"):
        v = _f(pr.get(k))
        if v is not None:
            return v / 100 if v > 1 else v
    v = _f(((dp or {}).get("dividend") or {}).get("yield"))
    return (v / 100 if v and v > 1 else v) if v is not None else None


def relative_score2(up, dy, cov, vol, ke, dp, c, today=None, hurdle_add=0.0):
    """① 상대 기대수익 — 같은 업종 무리 중앙 대비(무리 표본이 모자라면 전체) + 자기자본비용(+ 위험 등급 가산) 대비.
    위험 등급은 문턱을 올린다(Citi 고위험 Buy 문턱 15% → 25%, UBS 변동성 50% 넘으면 띠 ±6 → ±15·25%p — 등급 척도는 그대로)"""
    f = fw()
    rc = (f.get("rating") or {}).get("relative") or {}
    tr = up + (dy or 0.0)
    med_all = _median([x[2] for x in cov]) if len(cov) >= c["coverage_min"] else 0.0
    ind = (dp or {}).get("industry")
    cl = cluster_of(ind, f)
    ti = ticker_industry() if cl else {}
    cov_c = [x for x in cov if cluster_of(ti.get(x[0]), f) == cl and x[0] != (dp or {}).get("ticker")] if cl else []
    min_n = int((f.get("clusters") or {}).get("min_n", 8))
    if cl and len(cov_c) >= min_n:
        med, src = _median([x[2] for x in cov_c]), f"{cl} 무리 {len(cov_c)}곳 중앙"
    else:
        med, src = med_all, ("전체 커버리지 중앙" + (f"({cl} 무리 {len(cov_c)}곳 < {min_n})" if cl else "(무리 미지정 업종)"))
    rel_c = _clip((tr - med) / vol / c["rel_z_full"])
    rel_a = _clip((tr - ke - hurdle_add) / vol / c["rel_z_full"]) if ke is not None else None
    wc, wa = float(rc.get("w_cluster", 0.6)), float(rc.get("w_abs", 0.4))
    score = (wc * rel_c + wa * rel_a) / (wc + wa) if rel_a is not None else rel_c
    why = (f"기대 총수익 {tr:+.0%}" + (f"(배당 {dy:.1%} 포함)" if dy else "") + f" vs {src} {med:+.0%}" +
           (f" · 문턱 {ke + hurdle_add:.1%}(자기자본비용 {ke:.1%}" + (f" + 위험 가산 {hurdle_add:.0%}" if hurdle_add else "") + f") 대비 {tr - ke - hurdle_add:+.0%}" if ke is not None else "") + f", 변동성 {vol:.0%}")
    return round(score, 3), med, why, {"cluster": cl, "cluster_n": len(cov_c), "rel_cluster": round(rel_c, 3), "rel_abs": None if rel_a is None else round(rel_a, 3), "total_return": round(tr, 4)}


def valuation_score2(dcf_up, up, sel, moat, checks):
    """② 밸류 교차 = DCF · 해자로 설명되는 프리미엄 · 유형별 교차 점검 평균"""
    vc = (fw().get("rating") or {}).get("valuation") or {}
    parts, why = [], []
    if dcf_up is not None:
        same = (dcf_up >= 0) == (up >= 0)
        parts.append((float(vc.get("w_dcf", 0.35)), _clip(dcf_up / 0.3) * (1.0 if same else 0.7)))
        why.append(f"DCF {dcf_up:+.0%}({'같은 방향' if same else '반대 방향'})")
    else:
        why.append("DCF 산정 불가")
    try:
        prem = float(sel.get("anchor") or sel["value"]) / float(sel["peer_p50"]) - 1
        just = (moat or 0) * 5
        pr = sel.get("premium") or {}
        if pr.get("tier") and pr.get("justified"):   # 텐배거 프리미엄 자격(ADR-056 후속) — 자격이 정당화한 폭까지는 벌점이 아니다
            just = max(just, float(pr["justified"]) / float(sel["peer_p50"]) - 1)
        parts.append((float(vc.get("w_premium", 0.25)), _clip((just - prem) / 0.3)))
        why.append(f"선정 배수 동종 중앙 대비 {prem:+.0%}, " + (f"자격 {pr['tier']}등급·해자로 설명되는 폭 {just:+.0%}" if pr.get("tier") else f"해자로 설명되는 폭 {just:+.0%}"))
    except (KeyError, TypeError, ValueError, ZeroDivisionError):
        pass
    xs = [x["signal"] for x in checks or [] if x.get("signal") is not None]
    if xs:
        parts.append((float(vc.get("w_cross", 0.40)), sum(xs) / len(xs)))
        why.append("교차 점검 " + " · ".join(f"{x['name']} {x['signal']:+.2f}" for x in checks))
    if not parts:
        return 0.0, " · ".join(why)
    t = sum(w for w, _ in parts)
    return round(sum(w * v for w, v in parts) / t, 3), " · ".join(why)


def _events(dp, today):
    """오늘 이후 확인 사건 [(날 수, 이름)] — next_event·events"""
    t0 = today.isoformat()
    out = []
    ne = (dp or {}).get("next_event") or {}
    if ne.get("date") and str(ne["date"])[:10] >= t0:
        out.append(((date.fromisoformat(str(ne["date"])[:10]) - today).days, str(ne.get("tag") or ne["date"])))
    for e in (dp or {}).get("events") or []:
        d = str(e.get("date") or "")[:10]
        if len(d) == 10 and d >= t0:
            try:
                out.append(((date.fromisoformat(d) - today).days, str(e.get("tag") or d)))
            except ValueError:
                pass
    return sorted(set(out))


def revision_rate(dp):
    """추정치 수정(소수) — consensus.revisions_90d의 EPS 칸 평균, 없으면 revisions 행 합계(narrative_view.revision_pct와 같은 식)"""
    cons = (dp or {}).get("consensus") or {}
    r90 = cons.get("revisions_90d") or {}
    xs = [_f(v) for k, v in r90.items() if str(k).startswith("eps") and _f(v) is not None]
    if xs:
        return sum(xs) / len(xs), "90일 EPS 추정 수정 평균"
    rows = [r for r in (cons.get("revisions") or {}).get("rows") or [] if r.get("metric") == "EPS" and _f(r.get("from")) is not None and _f(r.get("to")) is not None]
    if rows:
        f, t = sum(float(r["from"]) for r in rows), sum(float(r["to"]) for r in rows)
        absf = sum(abs(float(r["from"])) for r in rows)
        if absf:
            return ((t / f - 1) if f > 0.2 * absf else (t - f) / absf), f"{(cons.get('revisions') or {}).get('from_label') or '기간'} EPS 추정 수정 합계"
    return None, "추정치 수정 재료 없음"


def variant_est(s, dp):
    """추정치 변이 — 우리 기본 시나리오 이익(오늘 기준 다음 4개 분기) vs 컨센서스 다음 4개 분기, z = 차이 ÷ 추정 흩어짐(최고·최저 범위 ÷ d2(n)).
    흩어짐을 모르면 None(z 없이 차이만)"""
    ntm = ((dp or {}).get("forward") or {}).get("ntm") or {}
    base = next((k for k in (s or {}).get("cases") or [] if k.get("name") == "기본"), {})
    key = (s or {}).get("metric_key") or "eps"
    ours, street, metric = None, None, None
    if key == "eps" and _f(base.get("eps")) and _f(ntm.get("eps")) and float(ntm["eps"]) > 0:
        ours, street, metric = float(base["eps"]), float(ntm["eps"]), "EPS"
    elif key == "rev" and _f(base.get("rev")) and _f(ntm.get("revenue")) and (dp or {}).get("unit", "B$") == "B$":
        ours, street, metric = float(base["rev"]) * 1e9, float(ntm["revenue"]), "매출"
    elif key == "ebitda" and _f(base.get("ebitda")) and _f(ntm.get("ebitda")) and (dp or {}).get("unit", "B$") == "B$" and float(ntm["ebitda"]) > 0:
        ours, street, metric = float(base["ebitda"]) * 1e9, float(ntm["ebitda"]), "EBITDA"
    if ours is None:
        return None
    gap = ours / street - 1
    cons = (dp or {}).get("consensus") or {}
    n = _f(cons.get("n_analysts"))
    sig = None
    ey = cons.get("eps_year") or {}
    ks = sorted(ey)
    if metric == "EPS" and ks:
        row = ey[ks[1]] if len(ks) > 1 else ey[ks[0]]
        if isinstance(row, list) and len(row) >= 3 and all(_f(v) for v in row[:3]) and float(row[0]) > 0:
            sig = (float(row[2]) - float(row[1])) / float(row[0])
    if sig is None:
        rk = sorted(cons.get("rev") or {})
        nxt = rk[1] if len(rk) > 1 else (rk[0] if rk else None)
        lo, hi, mid = _f((cons.get("rev_low") or {}).get(nxt)), _f((cons.get("rev_high") or {}).get(nxt)), _f((cons.get("rev") or {}).get(nxt))
        if lo and hi and mid and hi > lo:
            sig = (hi - lo) / mid
    z = None
    if sig and n and n >= 2:
        sys_path = str(ROOT / "scripts" / "valuation" / "v2")
        import sys as _s
        if sys_path not in _s.path:
            _s.path.insert(0, sys_path)
        import scenario_prob
        d = scenario_prob.d2(int(n))
        if d and sig / d > 0:
            z = gap / (sig / d)
    return {"metric": metric, "ours": ours, "street": street, "gap": round(gap, 4), "z": None if z is None else round(z, 2),
            "why": f"기본 시나리오 {metric}가 컨센서스보다 {gap:+.1%}" + (f"(추정 흩어짐 대비 z {z:+.1f})" if z is not None else "(추정 흩어짐 모름)")}


def catalyst_score2(dp, up, s, today=None):
    """⑤ 촉매·확신 = 시점 창 + 목표가 변이 + 추정치 변이 + 추정치 수정 → (점수, 촉매 있음, 설명, 세부)"""
    today = today or date.today()
    cc = (fw().get("rating") or {}).get("catalyst") or {}
    ev = [e for e in _events(dp, today) if e[0] <= 365]
    timing, near = float(cc.get("none", -0.5)), None
    if ev:
        near = ev[0]
        for days, pts in cc.get("windows") or [[90, 0.5], [180, 0.3], [365, 0.1]]:
            if near[0] <= days:
                timing = float(pts)
                break
    w, sc = cc.get("w") or {}, cc.get("scale") or {}
    parts, why = {"timing": timing}, [f"가장 가까운 확인 사건 {near[0]}일 뒤({near[1][:30]})" if near else "12개월 안 확인 사건 없음"]
    tm = _f((((dp or {}).get("consensus") or {}).get("ratings") or {}).get("target_mean"))
    px = _f(((dp or {}).get("profile") or {}).get("price"))
    if tm and px:
        cu = tm / px - 1
        parts["variant_pt"] = _clip((up - cu) / float(sc.get("variant_pt", 0.6)))
        why.append(f"목표가 변이 {up - cu:+.0%}p(컨센서스 목표가 업사이드 {cu:+.0%})")
    ve = variant_est(s, dp)
    if ve and ve.get("z") is not None:
        parts["variant_est"] = _clip(ve["z"] / float(sc.get("variant_est_z", 2.0)))
        why.append(ve["why"])
    rv, rv_src = revision_rate(dp)
    if rv is not None:
        parts["revisions"] = _clip(rv / float(sc.get("revisions", 0.15)))
        why.append(f"{rv_src} {rv:+.1%}")
    score = timing + sum(float(w.get(k, 0)) * v for k, v in parts.items() if k != "timing")
    return round(_clip(score), 3), bool(ev), " · ".join(why), {**{k: round(v, 3) for k, v in parts.items()}, "variant": ve, "revision": rv, "nearest": near}


def risk_tier(dp, vol, arch, mcap_usd, cov=None):
    """위험 등급 A(낮음)·B(중간)·C(높음)·S(투기) → (등급, 이유 목록)"""
    rt = fw().get("risk_tier") or {}
    cuts = list(rt.get("vol_cuts") or [0.63, 0.88])
    if rt.get("dynamic") and cov:
        try:
            vols = sorted(float(r["vol"]) for r in _ledger_rows() if r.get("vol"))
            if len(vols) >= 30:
                cuts = [vols[int(len(vols) / 3)], vols[int(2 * len(vols) / 3)]]
        except Exception:
            pass
    idx = 0 if vol < cuts[0] else (1 if vol < cuts[1] else 2)
    why = [f"연 변동성 {vol:.0%}(커버리지 3분위 {cuts[0]:.0%}·{cuts[1]:.0%})"]
    flags = set((arch or {}).get("flags") or [])
    fin, pr = (dp or {}).get("financials") or {}, (dp or {}).get("profile") or {}
    rev_ttm = _f(fin.get("rev_ttm"))
    if (arch or {}).get("key") == "early" and rev_ttm is not None and rev_ttm <= 0.02 and (dp or {}).get("unit", "B$") == "B$":
        return "S", why + ["매출 전 — 투기"]
    if "loss" in flags:
        idx += int(rt.get("loss_up", 1))
        why.append("다음 4개 분기 적자")
    ntm = ((dp or {}).get("forward") or {}).get("ntm") or {}
    eb = _f(ntm.get("ebitda"))
    nd = None
    if _f(pr.get("debt")) is not None and _f(pr.get("cash")) is not None and (dp or {}).get("unit", "B$") == "B$":
        nd = (float(pr["debt"]) - float(pr["cash"])) * 1e9
    if nd is not None and nd > 0:
        if eb is not None and eb <= 0:
            idx += 1
            why.append("순차입이 있는데 EBITDA 적자")
        elif eb and nd / eb >= float(rt.get("leverage_ndebitda", 3.0)):
            idx += 1
            why.append(f"순차입 ÷ 다음 4개 분기 EBITDA {nd / eb:.1f}배")
    if mcap_usd is not None and mcap_usd < float(rt.get("small_mcap_usd", 2e9)):
        idx += 1
        why.append(f"시가총액 ${mcap_usd / 1e9:.1f}B")
    try:
        import sys as _s
        sp = str(ROOT / "scripts" / "valuation" / "v2")
        if sp not in _s.path:
            _s.path.insert(0, sp)
        import scenario_prob
        vis, vwhy = scenario_prob.visibility(dp)
    except Exception:
        vis, vwhy = 0.0, ""
    if vis >= float(rt.get("visibility_down", 0.6)):
        idx -= 1
        why.append(f"다음 해 매출 가시성 {vis:.2f}({vwhy})")
    top = 3 if ("loss" in flags or not rt.get("s_needs_loss", True)) else 2   # 흑자 회사는 C에서 멈춘다(투기는 매출 전·적자)
    return "ABCS"[max(0, min(top, idx))], why


_LEDGER_CACHE = {}


def _ledger_rows():
    if "rows" not in _LEDGER_CACHE:
        with LEDGER.open(encoding="utf-8", newline="") as f:
            _LEDGER_CACHE["rows"] = list(csv.DictReader(f))
    return _LEDGER_CACHE["rows"]


def grade2(s, dcf_up, dp, sel, bars, cfg, moat, today, cov, ctx):
    c = {**DEFAULT, **(cfg or {})}
    today = today or date.today()
    w, cuts = c["weights"], c["cuts"]
    up, rr, dn = float(s["upside"]), s.get("rr"), s.get("downside")
    cov = coverage(today, c["coverage_days"], c.get("coverage_legacy_roll"), c["coverage_min"]) if cov is None else cov
    vol = ann_vol(bars) or c["vol_default"]
    v1_grade, v1 = grade(s, dcf_up, dp, sel, bars, cfg, moat, today, cov)   # 옛 계산 — 그림자(ADR-056)
    dy = ctx.get("dy") if ctx.get("dy") is not None else dividend_yield(dp)
    tier, tier_why = risk_tier(dp, vol, ctx.get("arch"), ctx.get("mcap_usd"), cov)
    hadd = float(((fw().get("risk_tier") or {}).get("hurdle_add") or {}).get(tier, 0.0))
    rel, med, rel_why, rel_parts = relative_score2(up, dy, cov, vol, ctx.get("ke"), dp, c, today, hadd)
    val, val_why = valuation_score2(dcf_up, up, sel, moat, ctx.get("checks"))
    nar = (dp or {}).get("narrative") or {}
    ns = _clip(c["narrative"].get(nar.get("stage"), 0.0) + c["crowding"].get(nar.get("crowding"), 0.0))
    vs, vs_why = volume_score(bars)
    cs, has_cat, cs_why, cs_parts = catalyst_score2(dp, up, s, today)
    rs, rs_why = risk_score(rr, dn)   # 위험 등급은 ① 문턱 가산으로만(두 번 세지 않는다)
    f = {"relative": rel, "valuation": val, "narrative": ns, "volume": vs, "catalyst": cs, "risk": rs}
    score = round(sum(w[k] * f[k] for k in w), 3)
    g = ("Strong Buy" if score >= cuts["strong_buy"] else "Buy" if score >= cuts["buy"] else
         "Neutral" if score >= cuts["neutral"] else "Sell" if score >= cuts["sell"] else "Strong Sell")
    caps = []
    if g == "Strong Buy" and not has_cat:
        g = "Buy"; caps.append("촉매 없으면 Strong Buy 없음")
    if g in ("Strong Buy", "Buy") and dn is not None and dn <= c["deep_downside"]:
        g = SEATS[SEATS.index(g) - 1]; caps.append(f"다운사이드 {dn:+.0%} — 한 칸 낮춤")
    if g == "Buy" and not has_cat:
        g = "Neutral"; caps.append("촉매 없으면 싸도 Neutral")
    g, fl = floor(g, up, rr, c)
    caps += fl
    if g in ("Strong Buy", "Buy"):
        bs = [x for x in cov if x[1] in ("Strong Buy", "Buy")]
        share = len(bs) / len(cov) if cov else 0.0
        bmed = _median([x[3] for x in bs])
        if share >= c["buy_share_cap"] and bmed is not None and score < bmed:
            g = "Neutral"; caps.append(f"커버리지 Buy 비중 {share:.0%} ≥ {c['buy_share_cap']:.0%}, 점수 {score:.2f} < Buy 무리 중앙 {bmed:.2f}")
    det = {"score": score, "factors": {k: round(v, 3) for k, v in f.items()}, "coverage_median_upside": round(med, 4), "vol": round(vol, 4),
           "why": {"relative": rel_why, "valuation": val_why, "narrative": f"{nar.get('stage') or '미확인'}·과밀 {nar.get('crowding') or '미확인'}",
                   "volume": vs_why, "catalyst": cs_why, "risk": rs_why + f" · 위험 등급 {tier}(① 문턱 +{hadd:.0%})"},
           "caps": caps, "version": 2, "parts": {"relative": rel_parts, "catalyst": {k: v for k, v in cs_parts.items() if k not in ("variant",)}},
           "variant": cs_parts.get("variant"), "risk_tier": tier, "risk_tier_why": tier_why, "has_catalyst": has_cat,
           "v1": {"rating": v1_grade, "score": v1["score"], "factors": v1["factors"]}}
    return g, det


def conviction(g, det, s, dcf_up, checks, dp, dq_usable=True, peers_n=None):
    """확신도 높음·보통·낮음 — 같은 등급 안의 확신을 여섯 재료로(GS 확신 목록·JPM 집중 목록 관행). → (라벨, 점수, 세부)"""
    cc = fw().get("conviction") or {}
    w = cc.get("w") or {}
    d = 1 if g in ("Strong Buy", "Buy") else (-1 if g in ("Strong Sell", "Sell") else 0)
    sig = ([_clip(dcf_up / 0.3)] if dcf_up is not None else []) + [x["signal"] for x in checks or [] if x.get("signal") is not None]
    if sig:
        agree = (sum(1 for x in sig if x * d > 0.05) / len(sig)) if d else (1 - sum(abs(x) for x in sig) / len(sig))
    else:
        agree = 0.5
    ve = det.get("variant") or {}
    z = ve.get("z")
    zf = float(cc.get("variant_z_full", 1.5))
    variant = (min(1.0, max(0.0, z * d) / zf) if d else 1 - min(1.0, abs(z) / zf)) if z is not None else 0.3
    near = ((det.get("parts") or {}).get("catalyst") or {}).get("nearest")
    cat = 0.0 if not near else (1.0 if near[0] <= 90 else 0.6 if near[0] <= 180 else 0.3)
    rr = s.get("rr") or 0.0
    full = float(cc.get("skew_full_rr", 3.0))
    if d > 0:
        skew = max(0.0, min(1.0, (rr - 1) / (full - 1)))
    elif d < 0:
        inv = (1 / rr) if rr and rr > 0 else full
        skew = max(0.0, min(1.0, (inv - 1) / (full - 1)))
    else:
        skew = 0.5
    cons = (dp or {}).get("consensus") or {}
    hist_n = max((len(v) for v in ((dp or {}).get("history") or {}).values() if isinstance(v, list)), default=0)
    data_parts = [1.0 if dq_usable else 0.0, 1.0 if (peers_n or 0) >= 5 else 0.5 if (peers_n or 0) >= 3 else 0.0,
                  1.0 if (_f(cons.get("n_analysts")) or 0) >= 5 else 0.5 if (_f(cons.get("n_analysts")) or 0) >= 2 else 0.0, 1.0 if hist_n >= 24 else 0.0]
    data = sum(data_parts) / len(data_parts)
    fin = (((dp or {}).get("debate") or {}).get("final") or {})
    votes = list((fin.get("votes") or {}).values())
    debate = (sum(1 for v in votes if v == g) / len(votes)) if votes else 0.5
    parts = {"agree": agree, "variant": variant, "catalyst": cat, "skew": skew, "data": data, "debate": debate}
    tot = sum(float(w.get(k, 0)) for k in parts) or 1.0
    sc = sum(float(w.get(k, 0)) * v for k, v in parts.items()) / tot
    cut = cc.get("cuts") or {"high": 0.65, "mid": 0.45}
    label = "높음" if sc >= cut["high"] else ("보통" if sc >= cut["mid"] else "낮음")
    return label, round(sc, 3), {k: round(v, 3) for k, v in parts.items()}


def tactical(dp, det, today=None):
    """단기 촉매 판단(90일) — 12개월 등급과 별개. → (라벨, 방향 점수, 설명)"""
    tc = fw().get("tactical") or {}
    today = today or date.today()
    days = int(tc.get("days", 90))
    ev = [e for e in _events(dp, today) if e[0] <= days]
    if not ev:
        return "90일 안 확인 사건 없음", None, ""
    w = tc.get("w") or {}
    parts = {}
    z = (det.get("variant") or {}).get("z")
    if z is not None:
        parts["variant_est"] = _clip(z)
    rv, _ = revision_rate(dp)
    if rv is not None:
        parts["revisions"] = _clip(rv / 0.10)
    tone = str(((dp or {}).get("call") or {}).get("tone") or "")
    if tone in ("up", "flat", "down"):
        parts["tone"] = {"up": 1.0, "flat": 0.0, "down": -1.0}[tone]
    sur = [x for x in ((dp or {}).get("consensus") or {}).get("surprise") or [] if _f(x.get("actual")) is not None and _f(x.get("est")) is not None][-4:]
    if sur:
        parts["surprise"] = 2 * sum(1 for x in sur if float(x["actual"]) >= float(x["est"])) / len(sur) - 1
    if not parts:
        return f"{ev[0][0]}일 뒤 {ev[0][1][:24]} — 방향 재료 없음", None, ""
    tot = sum(float(w.get(k, 0.25)) for k in parts)
    dscore = sum(float(w.get(k, 0.25)) * v for k, v in parts.items()) / tot
    cut = float(tc.get("cut", 0.4))
    lab = "긍정" if dscore >= cut else ("부정" if dscore <= -cut else "중립")
    names = {"variant_est": "추정치 변이", "revisions": "추정치 수정", "tone": "콜 톤", "surprise": "최근 4분기 서프라이즈"}
    return f"{lab} — {ev[0][0]}일 뒤 {ev[0][1][:24]}", round(dscore, 3), " · ".join(f"{names[k]} {v:+.2f}" for k, v in parts.items())


def committee(g, conv_label, tier):
    """위원회 점검(ADR-056) — Strong 등급은 확신도 높음일 때만, 투기(S) 등급은 Strong Buy 없음 → (등급, 걸린 점검)"""
    cc, cm = fw().get("conviction") or {}, fw().get("committee") or {}
    caps = []
    if cc.get("strong_needs_high", True) and g in ("Strong Buy", "Strong Sell") and conv_label != "높음":
        g = "Buy" if g == "Strong Buy" else "Sell"
        caps.append(f"확신도 {conv_label} — Strong 등급은 확신도 높음일 때만(IB 확신 목록 관행)")
    if cm.get("speculative_no_strong_buy", True) and g == "Strong Buy" and tier == "S":
        g = "Buy"
        caps.append("위험 등급 S(투기) — Strong Buy 없음")
    return g, caps


@functools.lru_cache(maxsize=1)
def _profile_universe():
    """커버리지 datapack 요인 재료 [(티커, 다음 해 매출 성장, ROIC, Fwd P/E, Fwd EV/EBITDA)] — 프로세스 안에서 한 번만 읽는다"""
    import sys as _s
    sp = str(ROOT / "scripts" / "valuation" / "v2")
    if sp not in _s.path:
        _s.path.insert(0, sp)
    import archetype
    out = []
    for p in (ROOT / "knowledge" / "models" / "companies").glob("*/datapack.json"):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            continue
        out.append((d.get("ticker"),) + _profile_row(d, archetype))
    return out


def _profile_row(d, archetype):
    g, _ = archetype.next_growth(d)
    fin = d.get("financials") or {}
    ebit, ic, tax = _f(fin.get("ebit_ttm")), _f(fin.get("invested_capital")), _f(d.get("tax"))
    roic = ebit * (1 - (tax if tax is not None else 0.21)) / ic if ebit is not None and ic and ic > 0 else None
    mn = d.get("multiples_now") or {}
    pe, ev = _f(mn.get("pe_fwd")), _f(mn.get("ev_ebitda_fwd"))
    return g, roic, (pe if pe and pe > 0 else None), (ev if ev and ev > 0 else None)


def factor_profile(dp):
    """요인 프로필(GS Factor Profile 방식 — 커버리지 전체 대비 백분위, ADR-056): 성장 · 자본수익률(ROIC) · 배수(높을수록 비쌈) ·
    종합 = 평균(성장, 수익률, 100 − 배수). 재료 없는 칸은 None. 등급에 쓰지 않는 참고 표시"""
    import bisect
    import sys as _s
    sp = str(ROOT / "scripts" / "valuation" / "v2")
    if sp not in _s.path:
        _s.path.insert(0, sp)
    import archetype
    U = [u for u in _profile_universe() if u[0] != (dp or {}).get("ticker")]
    g, roic, pe, ev = _profile_row(dp or {}, archetype)

    def pct(i, x):
        xs = sorted(u[i] for u in U if u[i] is not None)
        return None if x is None or len(xs) < 20 else round(100.0 * bisect.bisect_left(xs, x) / len(xs), 0)
    gp, rp = pct(1, g), pct(2, roic)
    mp, mname = (pct(3, pe), "Fwd P/E") if pe else ((pct(4, ev), "Fwd EV/EBITDA") if ev else (None, None))
    parts = [x for x in (gp, rp, (100 - mp) if mp is not None else None) if x is not None]
    return {"growth": gp, "returns": rp, "multiple": mp, "multiple_name": mname, "integrated": round(sum(parts) / len(parts), 0) if parts else None, "n": len(U)}
