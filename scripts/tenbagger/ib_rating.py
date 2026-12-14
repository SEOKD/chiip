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
"""
import csv
import math
from datetime import date, timedelta
from pathlib import Path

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


def grade(s, dcf_up, dp, sel, bars, cfg=None, moat=None, today=None, cov=None):
    """s = scenario_build 결과(upside·rr·downside). → (등급, 상세 dict)"""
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
