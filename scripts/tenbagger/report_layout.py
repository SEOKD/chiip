"""텐배거 리포트 양식 3 (마스터 지시 2026-10-31 — 구매 등급·대시보드·한눈에 보기·본론 순서 개편)

순서: 제목 → Chiip View → 대시보드 → 한 장 요약 → 한눈에 보기(그림 번호 없음) → 내러티브 → 포트폴리오 → 고객 → 수주·파이프라인 → 마진 구조 → 공급망 병목 → 생산능력 → 해자 →
      약세 논리 및 셀온 조건 → 어닝콜 변화 → 거시 지표 싱크로율 → P·Q 사이클 → 밸류에이션 → 매수 위치(일봉) → 애널리스트 토론 → 수급 → 체크리스트.
모델은 JSON에 title·subtitle·date·ticker·company·biz·verdict(view·alpha)·summary·sections(판단 시나리오·반대 검증·킬 조건(또는 셀온 조건)·체크리스트)만 쓴다.
숫자·순서·그래프는 이 파일이 만든다. 모르는 절이 있으면 멈춘다 — 본론 순서가 고정이기 때문이다.

datapack 새 재료(없으면 --merge가 멈춘다, 옛 리포트 정정은 --legacy):
  "moat": {"summary": "한 줄", "items": [{"kind": "이 회사의 해자 이름", "verdict": "강함|보통|약함", "claim": "무엇이 해자인가",
            "evidence": "1차 자료 숫자", "quant": "숫자(선택)", "falsifier": "깨지는 조건"}…]}   # 회사별로 독립적으로 찾는다, 2개 이상
  "leaders": scripts/tenbagger/leader_view.py 맨 위 — 창업자·회장·CEO 프로필과 네트워크 정량화
  "margin": scripts/tenbagger/margin_view.py 맨 위 — GPM·OPM 비용 요인과 핵심 제품·서비스 BOM 분해
  "assets": scripts/tenbagger/asset_roic_view.py 맨 위 — 유형·무형자산 항목별 가치·내용연수·분기 감가 비율·ROIC 분해(선택, 없으면 절이 빠진다, ADR-021)
  "supply": scripts/tenbagger/supply_view.py 맨 위 — 부품 공급망 업체와 공급 병목 10점
  "customers": scripts/tenbagger/customer_view.py 맨 위 — 고객사와 고객별 매출 믹스 추정
  "sync": scripts/tenbagger/sync_view.py 맨 위 — 무역·PPI·수출 지표와 매출·영업이익 싱크로율, 가이던스·컨센서스 비교
  "ma": scripts/tenbagger/ma_view.py 맨 위 — 인수 시너지 램프·가치 vs 웃돈·EPS 효과, 없으면 {"none": "이유"}
  "pq": scripts/tenbagger/pq_view.py 맨 위 — 매출의 가격·물량 분해, P·Q 사이클 국면·강도·전환 분기
  "quarters_hist": scripts/tenbagger/quarters.py — 분기 손익 20개(싱크로율·매출→GP 비용 다리)
  "debate": scripts/tenbagger/debate_view.py 맨 위 — 등급별 가상 애널리스트 5인 토론, 규칙 등급에서 debate.max_shift 단계까지 조율
  "capacity": scripts/tenbagger/capacity_view.py 맨 위 — 현재 생산능력, 확충 계획, CAPEX와 매출 대비. 시설 위성 판독은 scripts/tenbagger/site_view.py 맨 위
  "multiple_view": {"adj": -0.2, "why": "사이클·실행 할인 등 IB식 판단 한 줄"}   # 조정폭은 config/tenbagger.yaml multiple_select.judge_cap 안에서
  "target_view": {"adj": 0.1, "why": "요인에 안 잡히는 판단 한 줄"}   # 선택. 목표주가 위치 조정, target_price.judge_cap 안에서
  "guidance": {"next": {"period": "4Q26", "rev": 285, "rev_cons": 285, "eps": 0.95, "eps_cons": 1.0, "unit": "$M"}}   # 같은 기간 회사 가이던스 vs 컨센서스, 없는 지표는 뺀다
  "consensus": {"ratings": {"strong_buy": 6, "buy": 0, "hold": 5, "sell": 0, "strong_sell": 0, "as_of": "2026-10-20"}}   # Fiscal.ai company_analyst_ratings
  "next_event": {"date": "2027-02-03", "tag": "4Q26 실적(예상)"}   # 어닝·오퍼링·인베스터데이 중 가장 가까운 것
  "terms": {"Triton": "CPO 광 시험 장비"}   # 이 리포트의 제품명·정책명 풀이
  "currency_symbol": "NOK ", "unit": "BNOK", "unit_usd": 1.0e+8   # 달러가 아닌 종목만. 금액은 현지 통화로 쓴다
JSON '판단 시나리오' 절의 scenario 차트: cases마다 {"name", "prob", "eps" 또는 "ebitda", "why", "color"} — 멀티플·주가는 엔진이 정한다.
  사례 이익은 오늘 기준 다음 4개 분기 값으로 쓴다. 엔진이 컨센서스 이익 경로(Fwd 2Y ÷ Fwd 1Y)를 곱해 12개월 뒤 값으로 옮긴다(ADR-054).
"""
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import capacity_view  # noqa: E402
import site_view  # noqa: E402
import customer_view  # noqa: E402
import debate_view  # noqa: E402
import cost_bridge_view  # noqa: E402
import sync_view  # noqa: E402
import pq_view  # noqa: E402
import entry_view  # noqa: E402
import ma_view  # noqa: E402
import flow  # noqa: E402
import input_view  # noqa: E402
import leader_view  # noqa: E402
import lynch  # noqa: E402   # 피터 린치 6분류(마스터 지시 2026-11-19)
import levels  # noqa: E402
import margin_view  # noqa: E402
import narrative_view  # noqa: E402
import supply_view  # noqa: E402
import target_price  # noqa: E402

RATINGS = ("Strong Buy", "Buy", "Neutral", "Sell", "Strong Sell")
ANALYST = (("strong_buy", "Strong Buy"), ("buy", "Buy"), ("hold", "Neutral"), ("sell", "Sell"), ("strong_sell", "Strong Sell"))
MODEL_SECTIONS = ("판단 시나리오", "반대 검증", "킬 조건", "셀온 조건", "체크리스트", "재발행 기록", "정정 기록")
BANNED = ("DCF ÷ 시가총액", "주주가치 ÷ 시가총액", "배수 사다리", "컨빅션")
# 한눈에 보기 순서 — 모든 리포트가 이 순서 하나만 쓴다(마스터 지시 2026-10-31, 2026-11-02 "이 구조를 엔진 아키텍처에 영구적으로 설계하라", tests/test_report_layout.py가 고정)
GALLERY = ("일봉", "주봉", "월봉", "실적", "주가 변화 분석", "EPS 리비전", "멀티플 프리미엄", "합리적 멀티플", "시나리오", "주가별 업사이드", "포트폴리오", "고객 믹스", "공급 병목", "생산능력", "CAPEX", "위성 판독", "어닝콜 변화",
           "일별 거래량", "기관 자금", "몬테카를로")
# 맨 아래로 내리는 그림 — 본문에서 올라온 그림(마진·P·Q·싱크로율 등)보다도 뒤(마스터 지시 2026-11-08 "일별 거래량 분해와 기관 자금 흐름은, 몬테카를로는 맨 아래 순서로 내려라")
GALLERY_LAST = ("일별 거래량 분해", "기관 자금 흐름", "몬테카를로")
SHORT_TITLES = {"콜 변화": "어닝콜 변화별 주주가치 영향", "최근 4개 분기 주가": "최근 4개 분기 주가 변화 분석", "일별 거래량": "일별 거래량 분해", "기관 자금": "기관 자금 흐름"}


def sym(dp):
    """표시 통화 — 달러가 아닌 종목은 datapack currency_symbol(예 'NOK ')"""
    return (dp or {}).get("currency_symbol") or "$"


def config():
    return yaml.safe_load((ROOT / "config" / "tenbagger.yaml").read_text(encoding="utf-8"))


def rating(up, rr, dcf_up, cfg):
    """구매 등급(마스터 지시 2026-10-31) — 목표주가 업사이드(2026-11-01)·손익비·DCF 교차 확인으로 규칙이 고른다. 모델이 고르지 않는다. 개인 포지션을 읽지 않는다.
    dcf_up이 None이면(DCF 신뢰 점검 '산정 불가' — 적자 지속·시나리오 순서 깨짐, ADR-039) 교차 확인을 할 수 없다: Strong Buy는 주지 않고,
    Buy는 DCF 조건 없이 업사이드·손익비로만 고른다(예전에는 −2,550% 같은 무의미한 값이 Buy를 막거나 통과시켰다)"""
    r = cfg["rating"]
    if dcf_up is not None and up >= r["strong_buy"]["upside"] and rr >= r["strong_buy"]["rr"] and dcf_up >= r["strong_buy"]["dcf_min"]:
        return "Strong Buy"
    if up >= r["buy"]["upside"] and rr >= r["buy"]["rr"] and (dcf_up is None or dcf_up >= r["buy"]["dcf_min"]):
        return "Buy"
    if up >= r["neutral"]["upside"]:
        return "Neutral"
    return "Sell" if up >= r["sell"]["upside"] else "Strong Sell"


def reward_risk(price, bull, bear):
    """손익비 = 강세까지 오를 폭 ÷ 약세까지 내릴 폭"""
    return (bull - price) / (price - bear) if price > bear else None


def case_horizon(dp, base_case, key):
    """12개월 목표주가의 이익 시점(2026-12-14 마스터 승인 "All four now" — IB 관행 정렬, ADR-054).
    IB의 12개월 목표주가 = 목표 배수(지금의 Fwd 1Y) × 12개월 뒤 시점의 다음 4개 분기 이익(≈ 오늘 기준 Fwd 2Y 컨센서스). 할인하지 않는다.
    예전(ADR-041)에는 오늘의 다음 4개 분기 이익에 곱하거나(= 오늘 적정가, 최신 149건 중 98건), 2년 뒤 이익에 2년 뒤 배수를 곱하고 1년을 또 할인했다(이중 할인, 40건).
    → (h, roll, 설명). h = 모델이 쓴 기본 이익이 맞는 컨센서스 해, roll = Fwd 2Y 컨센서스 ÷ h해 컨센서스(사례 이익에 곱해 12개월 뒤 이익으로 옮긴다)"""
    fw = dp.get("forward") or {}
    ck = {"eps": "eps", "ebitda": "ebitda", "rev": "revenue"}[key]
    hz = {1: (fw.get("ntm") or {}).get(ck)}
    hz.update({int(h): (x or {}).get(ck) for h, x in (fw.get("horizons") or {}).items() if str(h).isdigit()})
    hz = {h: v for h, v in hz.items() if v and v > 0}
    val = base_case.get(key)
    if 1 not in hz or 2 not in hz or val is None or float(val) <= 0:
        return 1, 1.0, "12개월 뒤 이익 재료 없음(컨센서스 Fwd 1Y·2Y 중 빠짐 또는 적자) — 오늘 이익 기준이라 12개월 목표보다 낮게 나올 수 있다"
    import math as _m
    cfg_ = config().get("target_price") or {}
    scale = 1.0
    if key in ("ebitda", "rev"):
        scale = 1e9 if dp.get("unit", "B$") == "B$" else None   # 원화·엔화는 단위가 달라 해 맞춤을 하지 않고 1년차로 본다
    if scale is None:
        h = 1
    else:
        h = min(hz, key=lambda k: abs(_m.log(float(val) * scale / hz[k])))
        if abs(_m.log(float(val) * scale / hz[1])) <= _m.log(1.10):
            h = 1
    lo, hi = cfg_.get("roll_clip", [0.5, 3.0])
    roll_raw = hz[2] / hz[h]
    roll = max(lo, min(hi, roll_raw))
    clip_txt = f"(원값 {roll_raw:.2f}배를 {lo}~{hi}배로 자름)" if roll != roll_raw else ""
    name = {"eps": "EPS", "ebitda": "EBITDA", "rev": "매출"}[key]
    return h, roll, (f"12개월 목표주가 — 사례 {name}(오늘 기준 {'다음 4개 분기' if h == 1 else f'{h}년 뒤'} 컨센서스 해)에 컨센서스 이익 경로 ×{roll:.2f}{clip_txt}를 곱해 "
                     f"12개월 뒤 다음 4개 분기 {name}로 옮기고 Fwd 1Y 배수를 적용했다(IB 관행, 할인 없음)")


def scenario_build(d, dp, mm, sel, shares, co=None, ke=None, band=None):
    """모델이 쓴 cases(EPS·이유)에 엔진이 고른 멀티플을 곱한다. 주가 = 멀티플 × EPS, EBITDA 지표면 (멀티플 × EBITDA − 순차입) ÷ 주식 수.
    확률은 모델 값이 아니라 v2 동인의 근거 계산 확률(scenario_prob — 다음 해 매출 성장 분포, ADR-035, 마스터 지시 2026-11-14)로 바꾼다"""
    sec = next((s for s in d.get("sections") or [] if s.get("h2", "").startswith("판단 시나리오")), None)
    block = next((b for b in (sec or {}).get("blocks") or [] if (b.get("chart") or {}).get("kind") == "scenario"), None)
    if not block:
        raise SystemExit("리포트 JSON에 '판단 시나리오' 절의 scenario 차트가 없다")
    c = block["chart"]
    sp = (co or {}).get("scenario_prob") or {}
    if sp.get("status") == "계산":
        for k in c["cases"]:
            key = {"약세": "bear", "기본": "base", "강세": "bull"}.get(k["name"])
            if key:
                k["prob"] = sp["probs"][key]
        c["prob_why"] = sp["why"] + (f" · 모델 조정: {sp['judge']}" if sp.get("judge") else "")
    price = float(((co or {}).get("market") or {}).get("price") or dp["profile"]["price"])
    # EV 배수(Fiscal.ai EV = 시총 + 차입 + 리스 − 현금)를 지분으로 바꿀 때 리스 부채도 뺀다 — v2 동인 순차입(leases.apply)과 같게(2026-11-14 점검: LTH 리스 $2.81B, 주당 약 $12 과대)
    net_debt = ((co or {}).get("market") or {}).get("net_debt")
    if net_debt is None:
        net_debt = (dp["profile"].get("debt") or 0) - (dp["profile"].get("cash") or 0)
    if abs(sum(float(k.get("prob") or 0) for k in c["cases"]) - 1) > 0.01:
        raise SystemExit("판단 시나리오 확률 합이 1이 아니다")
    spread = config()["multiple_select"]["spread"]
    if band:   # 유형별 강세·약세 배수 폭(ADR-056, scripts/valuation/v2/archetype.band) — 자기 과거 범위·동종 사분위. 없으면 옛 일괄 ±25%
        spread = {"bear": float(band["bear"]), "base": 0.0, "bull": float(band["bull"])}
        c["band_why"] = band.get("why")
    ev_metric = sel["basis"] != "pe_fwd"
    rev_metric = sel["basis"] == "ev_sales"   # 선행 이익·EBITDA 모두 적자인 매출 전 기업(2026-11-15 OKLO) — EV/매출 × 매출이어야 한다. 예전엔 EV/매출에 ebitda를 곱했다
    base_case = next((k for k in c["cases"] if k["name"] == "기본"), {})
    key = "rev" if rev_metric else ("ebitda" if ev_metric else "eps")
    h, roll, h_why = case_horizon(dp, base_case, key)   # 12개월 뒤 이익으로 옮김(ADR-054) — 사례 이익(모델 값)은 그대로 두고 *_12m에 옮긴 값을 적는다(다시 돌려도 두 번 곱하지 않게)
    c["horizon_why"], c["roll"] = h_why, round(roll, 4)
    g2_gap = {}
    try:   # v2 동인 시나리오별 2년차 매출 성장(scenarios.growth_path) — 없으면 1
        import scenarios as _scn
        sc_ = (co or {}).get("scenarios") or {}
        g2 = {nm: _scn.growth_path(sc_[kk]["growth"], 2)[1] for nm, kk in (("약세", "bear"), ("기본", "base"), ("강세", "bull")) if kk in sc_}
        if "기본" in g2:
            g2_gap = {nm: max(0.7, min(1.3, (1 + g) / (1 + g2["기본"]))) for nm, g in g2.items()}
            c["path_why"] = "둘째 해 시나리오 경로: v2 동인 2년차 매출 성장 " + " · ".join(f"{nm} {g:+.1%}" for nm, g in g2.items())
    except Exception:
        g2_gap = {}
    for k in c["cases"]:
        name = k["name"]
        m = sel["value"] * (1 + spread[{"약세": "bear", "강세": "bull"}.get(name, "base")])
        if band and name == "약세":   # 약세 배수는 지금 배수에서도 같은 폭만큼 내려간다(ADR-056) — 싼 종목(지금 배수 < 선정 배수)의 약세가 지금 주가 위로 가던 것을 막는다(미리보기 HALO·HRB)
            cur_m = float((sel.get("now") or [0])[0] or 0)
            if 0 < cur_m * (1 + spread["bear"]) < m:
                m = cur_m * (1 + spread["bear"])
                c["band_why"] = (c.get("band_why") or "") + f" · 약세 배수는 지금 {cur_m:.1f}배에서 {spread['bear']:+.0%}"
        if k.get(key) is None:
            raise SystemExit(f"시나리오 {name}: " + {"rev": "기준이 EV/매출이라 rev(B$, 오늘 기준 다음 4개 분기 매출)가 필요하다",
                                                   "ebitda": "주요 지표가 EBITDA라 ebitda가 필요하다", "eps": "eps가 필요하다"}[key])
        x = float(k[key])
        # 시나리오 경로는 둘째 해에도 갈라진다 — 컨센서스 경로만 곱하면 약세도 컨센서스 성장을 누려 약세가 지금 주가 위로 올라갔다(2026-12-14 미리보기 NVDA·HPE 손익비 0).
        # v2 동인의 시나리오별 2년차 매출 성장(1 + g2_사례) ÷ (1 + g2_기본)을 곱한다 — DCF 시나리오와 같은 성장 경로
        gap = g2_gap.get(name, 1.0)
        x12 = x * roll * gap
        k[f"{key}_12m"] = round(x12, 4)
        k["value"] = round((m * x12 - net_debt) / shares, 2) if key in ("rev", "ebitda") else round(m * x12, 2)
        k["multiple"] = round(m, 1)
    c.update({"current": price, "unit": sym(dp).strip(), "title": "밸류에이션 주가 시나리오"})
    cases = {k["name"]: k for k in c["cases"]}
    for need in ("약세", "기본", "강세"):
        if need not in cases:
            raise SystemExit(f"판단 시나리오에 {need}가 없다")
    weighted = sum(float(k["prob"]) * k["value"] for k in c["cases"])
    return {"chart": c, "price": price, "bull": cases["강세"]["value"], "base": cases["기본"]["value"], "bear": cases["약세"]["value"], "weighted": weighted,
            "upside": weighted / price - 1, "downside": cases["약세"]["value"] / price - 1, "bull_up": cases["강세"]["value"] / price - 1,
            "rr": reward_risk(price, cases["강세"]["value"], cases["약세"]["value"]) or 0.0, "cases": c["cases"], "metric_name": "매출" if rev_metric else ("EBITDA" if ev_metric else "EPS"), "sym": sym(dp),
            "roll": roll, "metric_key": key}


FRAME = {"일봉": "일봉", "주봉": "주봉", "월봉": "월봉"}


def plain_level(src):
    """'주봉 피보 61.8%' → '주봉 피보나치 61.8% 되돌림 지지선', '일봉 200일선' → '200일 이동평균선 지지선'(마스터 지시 2026-11-01 "차트 기법상 무엇을 나타내는지 풀어 설명")"""
    s = str(src)
    m = re.search(r"피보\s*([\d.]+%)", s)
    frame = next((f for f in FRAME if s.startswith(f)), "")
    if m:
        return f"{frame} 피보나치 {m.group(1)} 되돌림 지지선".strip()
    m = re.search(r"(\d+)(일|주|개월|월)선", s)
    if m:
        unit = {"일": "일", "주": "주", "개월": "개월", "월": "개월"}[m.group(2)]
        return f"{m.group(1)}{unit} 이동평균선 지지선"
    if "스윙 저점" in s:
        return f"{frame} 직전 저점 지지선".strip()
    return s


def upside_chart(s, zones):
    """주가별 업사이드 — 현재가와 차트 기법 지지선마다 목표주가까지의 업사이드를 막대로(마스터 지시 2026-11-01)"""
    cur, w = s.get("sym", "$"), s.get("target") or s["weighted"]
    rows = [{"label": f"현재 {cur}{s['price']:,.2f}", "bars": [{"name": "현재가", "color": "e", "value": round((w / s["price"] - 1) * 100, 1)}]}]
    for z in zones:
        up = (w / z["mid"] - 1) * 100
        tag = plain_level(z["srcs"][0]) + (f" 외 {len(z['srcs']) - 1}" if len(z["srcs"]) > 1 else "")
        rows.append({"label": f"{cur}{z['mid']:,.2f} {tag}", "bars": [{"name": "지지선", "color": "d" if up >= 0 else "b", "value": round(up, 1)}]})
    return {"kind": "hbars", "w": 640, "label_w": 330, "title": "주가별 업사이드", "unit": "%", "rows": rows}


def _at(rows, idx):
    return rows[idx] if -len(rows) <= idx < len(rows) else None


def half_chart(dp):
    """반기 보고 회사(영국 AIM·유럽 일부) — 반기 매출·EPS 실적과 컨센서스(2026-11-21 IQE: 분기 값이 반기 ÷ 2로 만든 가짜라 같은 값이 두 번,
    EPS 실적은 비어 있었다). 실적 = datapack halves_hist[{period:'2026H1', end, rev(원 단위), eps}], 지난 반기 추정 = surprise 분기 추정 두 개의 합,
    앞으로 = 분기 컨센서스(quarters_est·eps_quarters_est)를 반기로 묶은 것(두 분기가 다 있을 때만). 파운드 EPS는 펜스(p)"""
    import re as _re
    H = sorted((dp.get("halves_hist") or []), key=lambda r: r["period"])[-4:]
    if len(H) < 2:
        return None
    cons = dp.get("consensus") or {}
    tag = sym(dp).strip()
    pence = tag == "£"
    half = lambda k: (f"{k[:4]}H{1 if int(k[5:7]) <= 6 else 2}" if _re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(k)) else
                      f"{str(k)[:4]}H{1 if str(k)[-1] in '12' else 2}" if _re.fullmatch(r"\d{4}Q[1-4]", str(k)) else None)
    def pairs(d):   # {분기 키: 값} → {반기: 합} — 두 분기가 다 있을 때만
        acc = {}
        for k, v in (d or {}).items():
            h = half(k)
            if h and v is not None:
                acc.setdefault(h, []).append(v)
        return {h: sum(v) for h, v in acc.items() if len(v) == 2}
    past_est = {"매출": pairs({r["period"]: r.get("est") for r in cons.get("surprise") or [] if r.get("metric") == "매출"}),
                "EPS": pairs({r["period"]: r.get("est") for r in cons.get("surprise") or [] if r.get("metric") == "EPS"})}
    fut = {"매출": pairs(cons.get("quarters_est")), "EPS": pairs(cons.get("eps_quarters_est"))}
    k_eps = 100.0 if pence else 1.0
    panels = []
    for metric, name, conv in (("매출", f"매출({tag} M)", lambda v: round(v / 1e6, 1)), ("EPS", "EPS(p)" if pence else f"EPS({tag})", lambda v: round(v * k_eps, 2))):
        key = "rev" if metric == "매출" else "eps"
        cats = [r["period"] for r in H]
        act = [None if r.get(key) is None else conv(r[key]) for r in H]
        est_unit = (lambda v: round(v * 1000, 1)) if metric == "매출" else (lambda v: round(v * k_eps, 2))   # 매출 추정은 B 단위
        est = [None if past_est[metric].get(c) is None else (round(past_est[metric][c], 1) if metric == "매출" else round(past_est[metric][c] * k_eps, 2)) for c in cats]
        for h, v in sorted(fut[metric].items()):
            if h > cats[-1] and len([c for c in cats if c > H[-1]["period"]]) < 3:
                cats.append(h)
                act.append(None)
                est.append(est_unit(v))
        panels.append({"name": name, "categories": cats, "actual": act, "est": est})
    both = panels[0]["categories"]
    panels = [{**p, "actual": [dict(zip(p["categories"], p["actual"])).get(c) for c in both], "est": [dict(zip(p["categories"], p["est"])).get(c) for c in both], "categories": both} for p in panels]
    return {"kind": "actest", "title": "반기 매출·EPS 실적과 컨센서스 — 반기 보고 회사라 분기 실적이 없다", "panels": panels}


def actest_chart(dp):
    """분기 매출·EPS 실적 vs 컨센서스 — 지난 4개 분기는 실적과 발표 직전 추정, 앞으로 3개 분기는 컨센서스만"""
    if dp.get("halves_hist"):   # 반기 보고 회사(2026-11-21 IQE)
        h = half_chart(dp)
        if h:
            return h
    cons = dp.get("consensus") or {}
    rows = list(cons.get("surprise") or [])
    import re as _re
    qk = lambda k: (f"{k[:4]}Q{(int(k[5:7]) - 1) // 3 + 1}" if _re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(k)) else k)   # '2026-12-31' → '2026Q4'(2026-11-19 KLA: 추정이 날짜 키라 분기 사이에 끼어 정렬됐다)
    # 매출 실적 행이 4개보다 적으면 분기 실적 이력(quarters_hist, 원 단위 → 백만)으로 채운다 — 지난 분기 컨센서스는 없으면 비워 둔다(KLA: 3Q26만 매출 행이 있었다)
    have = {r["period"] for r in rows if r.get("metric") == "매출"}
    eps_q = sorted({r["period"] for r in rows if r.get("metric") == "EPS"})
    hist = {qk(str(r.get("period"))[:10]): r.get("rev") for r in (dp.get("quarters_hist") or {}).get("q") or [] if r.get("rev")}
    for q in eps_q[-4:]:
        if q not in have and hist.get(q):
            rows.append({"period": q, "metric": "매출", "actual": round(hist[q] / 1e6, 1), "est": None, "unit": "M"})
    panels = []
    tag = sym(dp).strip()
    for metric, name, scale in (("매출", f"매출({tag}M)" if tag == "$" else f"매출({tag} M)", 1.0), ("EPS", f"EPS({tag})", 1.0)):
        past = sorted((r for r in rows if r.get("metric") == metric), key=lambda r: r["period"])[-4:]
        cats = [r["period"] for r in past]
        k = {"억 원": 100.0, "조 원": 1e6, "십억 원": 1000.0, "백만 원": 1.0}.get(str(past[0].get("unit")) if past else "", 1.0) if metric == "매출" else 1.0   # 실적 행 단위 → 패널 단위(₩ M). 2026-11-15 삼양식품: 억 원 실적 7,918과 십억 원×1000 추정 825,000이 한 칸에 섞였다
        act = [None if r.get("actual") is None else round(r["actual"] * (k if r.get("unit") == past[0].get("unit") else 1.0), 3) for r in past]
        est = [None if r.get("est") is None else round(r["est"] * (k if r.get("unit") == past[0].get("unit") else 1.0), 3) for r in past]
        if metric == "매출":
            fut = sorted((qk(k), v * 1000) for k, v in (cons.get("quarters_est") or {}).items())
        else:
            fut = sorted((r["period"], r["to"]) for r in ((cons.get("revisions") or {}).get("rows") or []) if r.get("metric") == "EPS")
            fut = sorted({**dict(fut), **{qk(k): v for k, v in (cons.get("eps_quarters_est") or {}).items()}}.items())   # Fiscal.ai 분기 추정이 있으면 그것을 먼저
        for k, v in [x for x in fut if x[0] not in cats][:3]:
            cats.append(k)
            act.append(None)
            est.append(round(v * scale, 3))
        panels.append({"name": name, "categories": cats, "actual": act, "est": est})
    # EPS 칸을 매출과 같은 분기로 맞춘다(마스터 지시 2026-11-01 "매출은 당기 전후 3개 분기의 실적·컨센서스가 있는데 EPS도 동일하게")
    base, other = panels[0]["categories"], panels[1]
    both = sorted(set(base) | set(other["categories"]))[:7] if len(base) < 7 else base
    panels = [{**p, "actual": [dict(zip(p["categories"], p["actual"])).get(c) for c in both], "est": [dict(zip(p["categories"], p["est"])).get(c) for c in both], "categories": both} for p in panels]
    return {"kind": "actest", "title": "분기 매출·EPS 실적과 컨센서스", "panels": panels}


def price_charts(entity):
    """일봉·주봉·월봉 — 차트 기법으로 찾은 지지선 + 이동평균선 2개(2026-11-08 마스터 지시로 다시 표기). 지지선 계산은 levels.supports"""
    daily = flow.load_ohlcv(entity)
    if len(daily) < 60:
        return [], []
    if flow.approx_daily(entity):   # 근사 봉은 캔들 모양이 틀린다 — TradingView 실측 일봉을 먼저 넣는다(마스터 지시 2026-11-08)
        raise SystemExit(f"{entity} 일봉이 Fiscal.ai 근사(고가·저가 없음)다 — mcp-tv-get-ohlcv(1D, count 760, format columns — 100주선용 약 3년) 응답을 파일로 저장 → py scripts/fiscal/adapter.py --ohlcv-tv {entity} <파일> <심볼>")
    sp = levels.supports(daily, flow.load_monthly(entity))
    price = sp["price"]
    fmt = (lambda v: f"{v:,.2f}") if price < 1000 else (lambda v: f"{v:,.0f}")
    out = []
    for title, tail in (("일봉", 120), ("주봉", 78), ("월봉", 60)):
        view = sp["bars"][title][-tail:]
        near = [x for x in sp["frames"][title] if x["price"] >= min(b["l"] for b in view) * 0.85][:4]
        marks = [{"y": x["price"], "label": f"{plain_level(x['src']).replace(title + ' ', '').replace(' 지지선', '')} {fmt(x['price'])}", "color": "d"} for x in near]
        # 이동평균선(마스터 지시 2026-11-08 "일봉·주봉·월봉에 이평선 지지선도 표기") — 지지선 엔진 기간(levels.MA_WINDOWS: 일 50·200, 주 20·50, 월 12·24) + 100
        allb = sp["bars"][title]
        ns, unit = levels.MA_WINDOWS[title]
        lines, legend = [], []
        for n, col in zip(sorted(set(ns) | {100}), ("e", "d", "c")):   # 100일·주·개월선 추가(마스터 지시 2026-11-08) — 봉이 모자라면 그 선은 빠진다
            pts = [[allb[i]["date"], sum(b["c"] for b in allb[i - n + 1:i + 1]) / n] for i in range(n - 1, len(allb))]
            pts = [x for x in pts if x[0] >= view[0]["date"]]
            if len(pts) > 1:
                cur = pts[-1][1]
                lines.append({"color": col, "points": pts})
                legend.append({"name": f"{n}{unit}선 {fmt(cur)}" + (" 지지" if cur < price else " 저항"), "color": col})
        # 피보나치 되돌림 전체(23.6~78.6%, 마스터 지시 2026-11-09 "이동평균선뿐 아니라 피보나치도 함께") — 그 봉의 기준 스윙(levels.zones), 보이는 가격대 ±10% 안만.
        # 현재가 아래는 지지(초록), 위는 저항(빨강). 스윙 저점 등 다른 지지선은 피보나치와 겹치지 않는 것만 남긴다
        sw = (sp.get("swings") or {}).get(title) or {}
        lo_v, hi_v = min(b["l"] for b in view), max(b["h"] for b in view)
        fib = [{"y": v, "label": f"피보 {k} {fmt(v)}", "color": "d" if v < price else "b"} for k, v in (sw.get("ret") or {}).items() if lo_v * 0.9 <= v <= hi_v * 1.1]
        marks = fib + [m for m in marks if "피보" not in m["label"] and all(abs(m["y"] - f["y"]) / price > 0.005 for f in fib)]
        if fib:
            legend.append({"name": f"피보나치 되돌림({'상승' if sw.get('up') else '하락'} 스윙 {fmt(sw['low'])}↔{fmt(sw['high'])})", "color": "d"})
        out.append({"kind": "candle", "w": 480, "title": title, "unit": "$", "bars": [[x["date"], x["o"], x["h"], x["l"], x["c"]] for x in view], "hlines": marks,
                    "lines": lines, "legend": legend, "levels": [[plain_level(x["src"]), x["price"]] for x in near]})
    return out, sp["zones"]


def price_stats(entity, price):
    """(52주 고점 대비, 1년 변화) — 일봉 종가 기준"""
    px = flow.load_ohlcv(entity)
    if not px:
        return None, None
    last = px[-252:]
    high = max(b["c"] for b in last)
    return price / high - 1, price / last[0]["c"] - 1


def _money_m(v, unit="$M"):
    if unit == "$M" and abs(v) >= 1000:   # $1,000M 이상은 $B로(prepublish_check '금액 표기', 2026-11-22)
        return f"${v / 1000:.2f}B"
    return f"${v:,.0f}M" if unit == "$M" else f"{v}"


def dashboard(dp, s, mm, alpha, grade, mcap, unit, entity):
    """대시보드 8칸(마스터 지시 2026-10-31): 주가·시가총액·업사이드·구매등급·멀티플·가이던스·알파·이벤트"""
    prof, cons = dp["profile"], dp.get("consensus") or {}
    from_high, yr = price_stats(entity, s["price"])
    ev = mcap + (prof.get("debt") or 0) - (prof.get("cash") or 0)
    cur = sym(dp)
    money = lambda x: f"₩{x / 1000:,.0f}T" if cur == "₩" and x >= 1000 else f"{cur}{x:,.2f}B"
    # 1년이 안 된 상장주는 '1년 변화'가 없다 — 첫 봉 대비로 쓴다(Proviser 2026-11-02, EROC)
    since = "상장 첫날 종가 대비" if len(flow.load_ohlcv(entity) or []) < 240 else "1년"
    decimals = 0 if cur in ("₩", "¥") else 2
    tiles = [{"k": "주가", "v": f"{cur}{s['price']:,.{decimals}f}", "sub": f"고점 대비 {from_high:+.0%} · {since} {yr:+.0%}" if from_high is not None else "미확인", "tone": "red" if (from_high or 0) < -0.3 else ""},
             # v2 시가총액은 완전 희석 주식 기준 — 본문의 기본 주식 시총과 섞이지 않게 기준을 적는다(Proviser 2026-11-03, ACMR·MPWR)
             {"k": "시가총액", "v": money(mcap), "sub": f"완전 희석 기준 · EV {money(ev)}"},
             {"k": "업사이드", "v": f"{s['upside']:+.0%}", "sub": f"목표주가 {price_fmt(cur, s['target'], s['price'])} · 다운사이드 {s['downside']:+.0%} · 손익비(강세÷약세) {s['rr']:.1f}", "tone": "red" if s["upside"] > 0 else "blue"}]
    ra = cons.get("ratings") or {}
    counts = " · ".join(f"{name} {ra.get(k, 0)}" for k, name in ANALYST)
    tiles.append({"k": "구매등급", "v": grade, "sub": f"애널리스트 {sum(ra.get(k, 0) for k, _ in ANALYST)}명: {counts}" if ra else "애널리스트 등급 미확인",
                  "tone": "red" if "Buy" in grade else ("blue" if "Sell" in grade else ""), "second": ra.get("source") in ("easyconomics", "yfinance")})
    tiles.append({"k": "멀티플", "v": f"{mm['label_short']} {mm['current']:.1f}배", "sub": f"동종 중앙값 {mm['peer_p50']:.1f}배"})
    g = (dp.get("guidance") or {}).get("next") or {}
    if g:
        # EBITDA만 가이던스로 내는 회사(2026-11-04 AESI)는 ebitda·ebitda_cons($M)로 쓴다
        mm_ = lambda v: f"{cur}{v / 1000:.2f}B" if abs(v) >= 1000 else f"{cur}{v:,.0f}M"   # 1,000M 이상은 B로(prepublish_check '금액 표기', 2026-11-22)
        head = " · ".join(x for x in (mm_(g["rev"]) if g.get("rev") is not None else "", f"{cur}{g['eps']:.2f}" if g.get("eps") is not None else "",
                                      f"EBITDA {mm_(g['ebitda'])}" if g.get("ebitda") is not None else "") if x)
        vs = " · ".join(x for x in (mm_(g["rev_cons"]) if g.get("rev_cons") is not None else "", f"{cur}{g['eps_cons']:.2f}" if g.get("eps_cons") is not None else "",
                                    f"EBITDA {mm_(g['ebitda_cons'])}" if g.get("ebitda_cons") is not None else "") if x)
        # 회사가 숫자 가이던스를 내지 않고 컨센서스만 있을 때 빈 타일이 되지 않게(2026-12-01 PUMP — prepublish '타일' 실패)
        tiles.append({"k": f"가이던스 {g.get('period', '')}".strip(), "v": head or "숫자 가이던스 없음", "sub": f"컨센서스 {vs}" if vs else "컨센서스 미확인"})
    else:
        tiles.append({"k": "가이던스", "v": "없음", "sub": "회사가 숫자를 내지 않았다"})
    tiles.append({"k": "알파", "v": f"{alpha}/10", "sub": "텐배거 가능성 점수"})
    ne = dp.get("next_event") or {}
    tiles.append({"k": "이벤트", "v": str(ne.get("tag") or "미확인"), "sub": str(ne.get("date") or "")})
    return tiles


def moat_section(dp):
    """해자는 회사별로 따로 찾는다 — 정해진 항목이 없다(마스터 지시 2026-11-01 "내가 제시한 명제를 기본 틀로 삼지 말고 기업별로 각각 독립적으로")"""
    m = dp.get("moat") or {}
    items = [x for x in m.get("items") or [] if x.get("kind") and x.get("claim") and x.get("evidence")]
    if len(items) < 2:
        raise SystemExit("datapack moat.items에 이 회사의 해자 2개 이상이 필요하다(kind·claim·evidence·verdict) — report_layout.py 맨 위")
    B = [{"type": "hl", "text": m["summary"]}] if m.get("summary") else []
    B.append({"type": "boxes", "items": [{"title": x["kind"], "tag": x.get("verdict"), "lines": [["해자", x.get("claim")], ["근거", x.get("evidence")], ["숫자", x.get("quant")], ["깨지는 조건", x.get("falsifier")]]}
                                         for x in items]})
    return {"h2": "해자", "blocks": B}


def _pick(blocks, *prefix, typ=None):
    return next((b for b in blocks if (typ is None or b.get("type") == typ) and any(str(b.get("title") or (b.get("chart") or {}).get("title") or "").startswith(p) for p in prefix)), None)


def earnings_blocks(esec):
    """어닝콜 변화 — 표와 해석만, 그래프는 한눈에 보기로"""
    B = (esec or {}).get("blocks") or []
    out = [b for b in (_pick(B, "직전 콜 대비", typ="table"), _pick(B, "사건별 EPS 리비전", typ="table")) if b]   # 실적 vs 컨센서스는 한눈에 보기 그림으로만(마스터 지시 2026-11-01)
    for b in out:
        b["title"] = str(b["title"]).split(" — ")[0].split(" (")[0]
    read = next((b for b in B if b.get("type") == "p" and str(b.get("text")).startswith("**해석:**")), None)
    # 추정치 수정 폭·실적 발표 예상 변동폭(마스터 지시 2026-11-14, ADR-033) — 문단과 표를 함께 싣는다
    for head in ("추정치 수정 폭", "실적 발표 예상 변동폭"):
        out += [b for b in B if b.get("type") == "p" and str(b.get("text", "")).startswith(f"**{head}:**")] + [b for b in [_pick(B, head, typ="table")] if b]
    return out + ([read] if read else [])


def earnings_view_reason(dp):
    import earnings_view
    return earnings_view.trend_gap_reason(dp) if hasattr(earnings_view, "trend_gap_reason") else None


def gallery(price, actest, ev_chart, s, esec, mm, flow_sec, sec, zones=None, portfolio=None, supply=None, capacity=(None, None), customers=None, site=None, gap_reason=None):
    """한눈에 보기 — 그림을 모은 뒤 GALLERY 순서로 낸다. 순서를 바꾸려면 GALLERY만 고친다"""
    E = [b for b in (esec or {}).get("blocks") or [] if b.get("type") == "chart"]
    get = lambda blocks, key: next((dict(b["chart"]) for b in blocks if key in str((b.get("chart") or {}).get("title"))), None)
    parts = {c["title"]: c for c in price}
    parts.update({"실적": actest, "시나리오": s["chart"], "주가별 업사이드": upside_chart(s, zones or []), "포트폴리오": portfolio, "고객 믹스": customers, "공급 병목": supply, "위성 판독": site, "생산능력": capacity[0], "CAPEX": capacity[1], "합리적 멀티플": ev_chart})
    rev = next((dict(b["chart"]) for b in E if b["chart"].get("kind") == "revision"), None)
    if rev:
        rev["title"] = "EPS 리비전"
        parts["EPS 리비전"] = rev
    call = get(E, "콜 변화")
    if call:
        call["title"] = SHORT_TITLES["콜 변화"]
        parts["어닝콜 변화"] = call
    dec = get(E, "최근 4개 분기 주가")
    if dec:
        dec["title"] = SHORT_TITLES["최근 4개 분기 주가"]
        parts["주가 변화 분석"] = dec
    want = "EV/EBITDA" if mm["basis"] != "pe_fwd" else "P/E"
    trend = next((dict(b["chart"]) for b in E if "멀티플 프리미엄 추이" in str(b["chart"].get("title")) and (want in str(b["chart"].get("metric")) or "후행" in str(b["chart"].get("metric")))), None)   # 후행 P/E 추이 = 대상 선행 이력이 없을 때 어떤 기준 배수에도(2026-11-19 BELFB)
    prem = None if trend else get(E, "멀티플 프리미엄")   # 최근 4개 분기 추이가 있으면 그것을(마스터 지시 2026-11-06)
    if trend:
        trend["title"] = f"멀티플 프리미엄({trend['metric']}, 최근 4개 분기말 절대값 — 대상 vs 동종 중앙값)"
        trend["trend"] = False   # 막대 위 붉은 추세선 두 개는 뺀다(마스터 지시 2026-11-27)
        parts["멀티플 프리미엄"] = trend
    if prem:
        want = "EV/EBITDA" if mm["basis"] != "pe_fwd" else "P/E"
        idx = [i for i, c in enumerate(prem["categories"]) if want in c and "1Y" in c] or [i for i, c in enumerate(prem["categories"]) if want in c]   # 기준 Fwd 1Y만(2026-11-15 LBRT: 1Y·2Y·3Y 현재값이 나란히 나와 기준이 바뀐 것처럼 보였다)
        series = [{**x, "values": [x["values"][i] for i in idx]} for x in prem["series"]]
        # 분기 추이 재료(자기 월말 배수·동종사 분기말 배수)가 없으면 현재값만 — 이유를 제목에 밝힌다(2026-11-07 삼성전자: Fiscal.ai 미수록 종목)
        why = ("최근 4개 분기 추이 없음: " + gap_reason) if gap_reason else "최근 4개 분기 추이 재료 없음(동종 분기말 배수 또는 대상 월말 배수)"   # 구체적 이유(2026-11-21 IQE)
        prem.update({"title": f"멀티플 프리미엄({prem['categories'][idx[0]] if idx else want} 현재값 — {why})", "categories": [prem["categories"][i] for i in idx], "series": [x for x in series if any(v is not None for v in x["values"])]})
        parts["멀티플 프리미엄"] = prem
    F = [b for b in (flow_sec or {}).get("blocks") or [] if b.get("type") == "chart"]
    for key, name in (("일별 거래량", SHORT_TITLES["일별 거래량"]), ("기관 자금", SHORT_TITLES["기관 자금"])):
        c = get(F, key)
        if c:
            c["title"] = name
            parts[key] = c
    mc = get(sec.get("blocks") or [], "몬테카를로")
    if mc:
        mc["title"] = "몬테카를로"
        mc["categories"] = [f"{(float(x) - 1) * 100:+.0f}%" for x in mc["categories"]]
        mc["conclusion"] = [x for x in mc.get("conclusion") or [] if x.startswith("해석")]
        parts["몬테카를로"] = mc
    return [parts[k] for k in GALLERY if parts.get(k)]


def rational_chart(view):
    """합리적 멀티플 — Fwd 1Y만(마스터 지시 2026-10-31)"""
    n = view["label"]
    bars = [{"label": "현재", "bars": [{"name": n, "color": "e", "value": round(view["current"], 1)}]}]
    if view.get("history"):
        bars.append({"label": "자기 과거 중앙", "bars": [{"name": n, "color": "a", "value": round(view["history"]["p50"], 1)}]})
    bars.append({"label": "동종 중앙", "bars": [{"name": n, "color": "b", "value": round(view["peer_range"]["p50"], 1)}]})
    if view.get("rational"):
        bars.append({"label": "합리적 멀티플", "bars": [{"name": n, "color": "d", "value": round(view["rational"]["p50"], 1)}]})
    return {"kind": "hbars", "w": 480, "label_w": 130, "title": "합리적 멀티플", "unit": "배", "rows": bars}


def _metric_txt(k, cur, roll=None):
    """사례 가정의 이익 표기 — 12개월 뒤 값(오늘 값 × 경로)"""
    if k.get("eps") is not None:
        x, x0 = k.get("eps_12m", k["eps"]), k["eps"]
        t, t0 = f"{cur}{x:.2f}", f"{cur}{x0:.2f}"
    elif k.get("rev") is not None and k.get("ebitda") is None:
        x, x0 = k.get("rev_12m", k["rev"]), k["rev"]
        t, t0 = f"{cur}{x * 1000:,.0f}M", f"{cur}{x0 * 1000:,.0f}M"
    else:
        x, x0 = k.get("ebitda_12m", k["ebitda"]), k["ebitda"]
        t, t0 = f"{cur}{x:,.2f}B", f"{cur}{x0:,.2f}B"
    if not roll or not x0 or abs(x / x0 - 1) < 1e-6:
        return t
    return t + (f"(오늘 기준 {t0} × 이익 경로 {roll:.2f}" + (f" × 시나리오 2년차 성장 차이 {x / x0 / roll:.2f}" if abs(x / x0 / roll - 1) > 1e-3 else "") + ")")


def valuation_section(s, sel, mm, r, co, sec, name, decision_line, pt, dp=None):
    """밸류에이션 — 계산은 엔진이 체계적으로, 글은 짧게(마스터 지시 2026-10-31)"""
    mcap = r["mcap"]
    base, bull, bear = r["scenarios"]["base"], r["scenarios"]["bull"], r["scenarios"]["bear"]
    cur = s["sym"]
    dq = r.get("dcf_quality") or {"usable": True, "flags": [], "warns": []}   # DCF 신뢰 점검(ADR-039)
    dcf_txt = (f"DCF 기준 업사이드는 기본 {base['v0'] - 1:+.0%}, 강세 {bull['v0'] - 1:+.0%}, 약세 {bear['v0'] - 1:+.0%}다(WACC {r['coc']['wacc']:.1%})." if dq["usable"]
               else f"DCF는 목표주가와 등급에 쓰지 않았다 — {' · '.join(dq['flags'])}.")
    if dq["usable"] and dq.get("warns"):
        dcf_txt += f" DCF 주의: {' · '.join(dq['warns'])}."
    pf_ = lambda x: price_fmt(cur, x, s["price"])   # 2026-11-20 MVIS: $1 미만 주가가 '$0'으로 반올림되던 문제 — 아래 상방 문장과 같은 형식
    B = [{"type": "hl", "text": f"**목표주가 {pf_(pt['target'])}, 업사이드 {s['upside']:+.0%}.** 자리는 {pt['place']}이고 도달 확률은 약 {pt['reach']:.0%}다. 기본 {pf_(s['base'])}, 강세 {pf_(s['bull'])}({s['bull_up']:+.0%}), 약세 {pf_(s['bear'])}({s['downside']:+.0%}). "
                                + dcf_txt}]
    B.append({"type": "chart", "chart": target_price.chart(pt, s)})
    B.append({"type": "boxes", "items": [{"title": f"{k['name']} {pf_(k['value'])} ({k['value'] / s['price'] - 1:+.0%})", "tag": f"확률 {k['prob']:.0%}",
                                          "lines": [["가정", f"{k['multiple']:.1f}배 × 12개월 뒤 {s['metric_name']} " + _metric_txt(k, cur, s.get("roll"))], ["근거", k.get("why", "")]]} for k in s["cases"]]})
    B.append({"type": "table", "title": f"멀티플 선정 — {sel['label']}", "headers": ["단계", "조정", "근거"], "rows": sel["rows"]})
    peers = [[x["ticker"]] + [("-" if x.get(k) is None else f"{x[k]:.1f}") for k in sel["keys"]] + [f"{x['growth']:.0%}", f"{x['ebit_margin']:.0%}", "-" if x.get("roic") is None else f"{x['roic']:.0%}"] for x in mm["peers"]]
    B.append({"type": "table", "title": "동종 레인지", "headers": ["회사"] + sel["labels"] + ["성장", "영업이익률", "ROIC"], "rows": peers + [[f"**{name}**"] + [f"{v:.1f}" for v in sel["now"]] + ["", "", ""]]})
    import peg_view   # 성장주는 PEG도(마스터 지시 2026-11-08)
    B.extend(peg_view.blocks(dp, name))
    u = r["upside"]
    tail = f"몬테카를로 중앙값 업사이드 {u['v0_p50'] - 1:+.0%}"
    if u.get("implied_cagr") is not None:
        tail = f"지금 주가가 요구하는 5년 매출 CAGR {u['implied_cagr']:.0%}, 기본 시나리오 {u['base_cagr']:.0%}. " + tail
    B.append({"type": "p", "text": tail + "."})
    if decision_line:
        B.append({"type": "hl", "text": decision_line})
    return {"h2": "밸류에이션", "blocks": B}


def flow_blocks(flow_sec, price_list, cur="$"):
    B = [b for b in (flow_sec or {}).get("blocks") or [] if b.get("type") != "chart" and not str(b.get("text", "")).startswith("**읽는 법")]
    rows = [[c["title"], " · ".join(f"{t} {cur}{v:,.2f}" for t, v in c.get("levels") or []) or "-"] for c in price_list]
    if rows:
        B.append({"type": "table", "title": "지지선", "headers": ["봉", "지지선"], "rows": rows})
    return B


def unglossed(d, dp):
    """풀이 없는 전문 약자 — 금융 용어(plain_ok)·티커가 아니면 report_glossary.yaml 또는 datapack terms에 넣게 한다. 대문자 약자만 잡는다(제품명은 모델이 terms에 쓴다)"""
    g = yaml.safe_load((ROOT / "config" / "report_glossary.yaml").read_text(encoding="utf-8"))
    known = set(g["terms"]) | set(g.get("no_gloss") or {}) | set(g.get("names") or {}) | set(g.get("plain_ok") or []) | set(dp.get("terms") or {}) | set(dp.get("names") or [])
    names = " ".join(known)
    tick = {str(p.get("ticker")) for p in dp.get("peers") or []} | {str(d.get("ticker"))}
    text = []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                if k not in ("sources", "gallery", "bars", "points"):
                    walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
        elif isinstance(o, str):
            text.append(re.sub(r"https?://\S+", "", o))
    walk({k: d.get(k) for k in ("verdict", "summary", "sections")})
    found = set(re.findall(r"(?<![A-Za-z0-9/&.\-])[A-Z][A-Z0-9]{1,6}(?![A-Za-z0-9\-])|(?<![A-Za-z0-9])[A-Z][a-z]?[A-Z][A-Za-z0-9]{0,6}(?![A-Za-z0-9\-])", " ".join(text)))
    miss = {x for x in found if x not in known and x not in tick and not re.fullmatch(r"\d?Q\d+|FY\d+|CY\d+|[A-Z]\d+", x)}
    # 제품·사업명은 대문자 약자가 아니어도 풀이가 있어야 한다(마스터 지시 2026-11-01)
    for p in ((dp.get("narrative") or {}).get("lead") or {}).get("products") or []:
        for w in re.findall(r"[A-Za-z][A-Za-z0-9\-]{2,}", str(p.get("name"))):
            if w not in names:
                miss.add(w)
    return sorted(miss)


MISJUDGE = re.compile(r"시장이[^.。\n]{0,40}(간과|오판|반만|절반만|믿지 않|과소평가|과대평가)")


def price_fmt(cur, x, ref):
    """주가 표기 — $20 미만이면 소수 둘째 자리(ADR-041: LPTH 목표 $4.3이 '$4(−43%)'로 찍혀 −47%처럼 읽혔다)"""
    return f"{cur}{x:,.2f}" if min(ref, x) < 20 else f"{cur}{x:,.0f}"   # 2026-11-29 LASR: 주가 ≥ $20인데 목표 $18.8이 '$19'로 찍혀 prepublish 타일 점검과 어긋났다 — 목표가 $20 미만이어도 소수


def text_checks(d, r, s):
    """모델 글 점검(ADR-041) → 막을 것 목록. ① '시장이 간과·오판·반만 믿는다' 류는 같은 문장에 숫자가 있어야 하고, 시장이 기본보다 더 기대하는데
    (내포 성장 > 기본 성장 또는 DCF < 0) '시장이 비관'이라 쓰면 막는다(PRIM 제목) ② 글 속 시가총액이 엔진(완전 희석) 값과 5% 넘게 다르면 '기본 주식 기준'을 같은 문장에 적어야 한다"""
    v = d.get("verdict") or {}
    texts = [d.get("title") or "", d.get("subtitle") or "", v.get("view") or ""] + [str(x.get("a") or "") for x in d.get("summary") or []]
    u = r.get("upside") or {}
    pessim = (u.get("implied_cagr") is not None and u.get("base_cagr") is not None and u["implied_cagr"] > u["base_cagr"]) or r["scenarios"]["base"]["v0"] < 1
    out = []
    for t in texts:
        for sent in re.split(r"(?<=[.。!?])\s+|\n", t):
            m = MISJUDGE.search(sent)
            if not m:
                continue
            if not re.search(r"\d", sent):
                out.append(f"'{sent[:40]}…' — 시장 판단을 말하려면 같은 문장에 컨센서스·가격 내포 숫자가 있어야 한다(CLAUDE.md 금지표)")
            elif m.group(1) in ("반만", "절반만", "믿지 않", "과소평가") and pessim:
                out.append(f"'{sent[:40]}…' — 엔진은 시장이 기본보다 더 기대한다고 본다(내포 5년 CAGR {u.get('implied_cagr') or 0:.0%} > 기본 {u.get('base_cagr') or 0:.0%}, DCF {r['scenarios']['base']['v0'] - 1:+.0%})")
        for m in re.finditer(r"시가총액\s*(?:은|는|이|)\s*[$₩¥€£]?\s?([\d,.]+)\s*([BT])", t):
            val = float(m.group(1).replace(",", "")) * (1000 if m.group(2) == "T" else 1)
            mc = r.get("mcap")
            sent = t[max(0, m.start() - 60):m.end() + 60]
            if mc and r.get("unit") == "B$" and abs(val / mc - 1) > 0.05 and "기본 주식" not in sent:
                out.append(f"글 속 시가총액 {m.group(0)}이 엔진 완전 희석 시가총액 {mc:,.2f}B와 {val / mc - 1:+.0%} 다르다 — 같은 값을 쓰거나 '기본 주식 기준'을 적는다")
    return out


def assemble(d, dp, co, r, mm, sel, sec, esec, xs, entity):
    """모델 JSON + 엔진 재료 → 양식 3 리포트 JSON"""
    nb, nw = narrative_view.audit(dp)   # 내러티브 점검(ADR-041)
    if nb:
        raise SystemExit("내러티브 점검 — " + " / ".join(nb))
    for w in nw:
        print(f"[내러티브 경고] {w}")
    from datetime import date as _d   # 가격 신선도(ADR-041 — 77/96곳이 시세 파일 없이 데이터팩 스냅숏 가격을 썼고 15곳은 10일 넘게 묵었다)
    md = str((r.get("market") or {}).get("date") or "")[:10]
    if md:
        age = (_d.today() - _d.fromisoformat(md)).days
        if age > 14:
            raise SystemExit(f"평가 가격이 {md}({age}일 전)다 — 시세를 새로 받아 datapack profile.price·날짜를 고친다(14일 넘으면 발행하지 않는다)")
        if age > 7:
            print(f"[가격 경고] 평가 가격 {md}({age}일 전)")
    for s0 in d.get("sections") or []:
        if not s0.get("h2", "").startswith(MODEL_SECTIONS):
            raise SystemExit(f"양식 3 본론에 없는 절: {s0.get('h2')} — 쓸 수 있는 절은 {MODEL_SECTIONS}. 내용은 datapack narrative·moat로 옮긴다")
    input_view.check(dp)
    margin_sec, supply_sec, capacity_sec, customer_sec = margin_view.section(dp), supply_view.section(dp), capacity_view.section(dp), customer_view.section(dp)   # 재료가 없으면 여기서 멈춘다
    shares = r["market"]["shares"]   # v2와 같은 완전 희석 주식 수 — 시총 ÷ datapack 가격으로 되짚으면 시세 파일이 더 새로울 때 주식 수가 틀렸다(2026-11-14 점검)
    try:   # 밸류에이션 유형·강세·약세 배수 폭(ADR-056, 마스터 지시 2026-12-15 "더 세분화해라") — 실패하면 옛 일괄 ±25%
        import archetype as _arch
        arch = _arch.classify(dp, co)
        band = _arch.band(dp, sel, mm.get("peers") or [], arch)
    except Exception as exc:
        _arch, arch, band = None, {"key": "growth", "label": "미확인", "flags": [], "growth": None, "why": f"유형 판정 실패 {type(exc).__name__}"}, None
    s = scenario_build(d, dp, mm, sel, shares, co, r["coc"]["ke"], band=band)
    tc = text_checks(d, r, s)
    if tc:
        raise SystemExit("글 점검 — " + " / ".join(tc))
    dq = r.get("dcf_quality") or {"usable": True, "flags": [], "warns": [], "status": "정상"}   # DCF 신뢰 점검(ADR-039)
    dcf_up = r["scenarios"]["base"]["v0"] - 1 if dq["usable"] else None
    cfg = config()
    prof = dp["profile"]
    pt = target_price.build(s, r["scenarios"]["base"]["v0"] if dq["usable"] else None, r["coc"]["ke"], (dp.get("narrative") or {}).get("stage"), dp.get("target_view"), flow.load_ohlcv(entity),
                            r["market"].get("net_debt", (prof.get("debt") or 0) - (prof.get("cash") or 0)), shares, cfg["target_price"], ((dp.get("consensus") or {}).get("ratings") or {}).get("target_mean"))
    s.update({"weighted_up": s["upside"], "target": pt["target"], "upside": pt["upside"]})
    s["chart"].update({"target": pt["target"]})
    import ib_rating, rating_ledger   # IB식 종합 등급(마스터 지시 2026-12-07 — 업사이드 고정 문턱 대신 상대 기대수익·밸류 교차·내러티브·거래량·촉매·위험, scripts/tenbagger/ib_rating.py)
    checks, skipped = [], []
    if _arch is not None:   # 유형별 교차 점검(ADR-056) — 점검 하나가 실패해도 조립은 계속
        try:
            checks, skipped = _arch.cross_checks(dp, arch, r, sel)
        except Exception as exc:
            skipped = [f"교차 점검: 계산 실패 {type(exc).__name__}"]
    try:
        mcap_usd = float(r["mcap"]) * float(co.get("unit_usd") or (1e9 if str(r.get("unit") or "B$") == "B$" else 0)) or None
    except (TypeError, ValueError):
        mcap_usd = None
    ctx = {"ke": r["coc"]["ke"], "arch": arch, "checks": checks, "mcap_usd": mcap_usd}   # 6요인 세분화 재료(ADR-056)
    ib_grade, ib = ib_rating.grade(s, dcf_up, dp, sel, flow.load_ohlcv(entity), cfg["rating"].get("ib"), moat=rating_ledger.moat_score(dp.get("ticker")) or 0, ctx=ctx)
    grade, deb = debate_view.decide(dp, ib_grade)   # IB식 등급 → 가상 애널리스트 5인 토론으로 조율(2026-11-03 마스터 지시)
    grade, fl = ib_rating.floor(grade, s["upside"], s["rr"], cfg["rating"].get("ib"))   # 업사이드 음수·손익비 1.0 미만이면 토론이 올려도 Buy 없음(2026-12-07)
    if fl:
        deb = {**deb, "final": grade, "capped": True}
        ib["caps"] = ib["caps"] + ["토론 뒤 " + x for x in fl]
    # 네 축(ADR-056): 확신도 → 위원회 점검(Strong 등급은 확신도 높음일 때만·투기 등급 Strong Buy 없음) → 단기 촉매(90일, 등급과 별개)
    conv_label, conv_score, conv_parts = ib_rating.conviction(grade, ib, s, dcf_up, checks, dp, dq["usable"], len(mm.get("peers") or []))
    grade_c, ccaps = ib_rating.committee(grade, conv_label, ib.get("risk_tier"))
    if ccaps:
        grade = grade_c
        deb = {**deb, "final": grade, "capped": True}
        ib["caps"] = ib["caps"] + ["위원회 " + x for x in ccaps]
    tact = ib_rating.tactical(dp, ib)
    import ib_view
    ib.update({"conviction": conv_label, "conviction_score": conv_score, "conviction_parts": conv_parts, "conviction_parts_ko": ib_view.ko_parts(conv_parts),
               "tactical": tact[0], "tactical_score": tact[1], "tactical_why": tact[2],
               "archetype": arch.get("key"), "archetype_label": arch.get("label"), "archetype_why": arch.get("why"), "band": band,
               "checks": checks, "checks_skipped": skipped, "premium": sel.get("premium")})
    try:   # 요인 프로필(커버리지 대비 백분위, 참고 — ADR-056)
        ib["profile"] = ib_rating.factor_profile(dp)
    except Exception as exc:
        ib["profile"] = {"why": f"계산 실패 {type(exc).__name__}"}
    ib["threshold_rule"] = rating(s["upside"], s["rr"], dcf_up, cfg)   # 옛 고정 문턱 규칙 — 비교용 기록만
    v = d.setdefault("verdict", {})
    alpha = v.get("insight") if v.get("insight") is not None else v.get("alpha")
    cur = sym(dp)
    v.update({"rating": grade, "rule_rating": deb["rule"], "upside": round(s["upside"], 4), "downside": round(s["downside"], 4), "rr": round(s["rr"], 3), "price": s["price"], "bear": s["bear"], "bull": s["bull"], "dcf_up": round(dcf_up, 4) if dcf_up is not None else None, "dcf_status": dq["status"], "dcf_flags": dq["flags"] + dq["warns"], "target": pt["target"], "target_text": price_fmt(cur, pt["target"], s["price"]), "narrative_warns": nw, "target_place": pt["place"], "target_reach": round(pt["reach"], 3),
              "weighted_upside": round(s["weighted_up"], 4), "upside_basis": f"목표주가 {price_fmt(cur, pt['target'], s['price'])}", "ib_rating": ib,
              "pt_basis": "12m", "roll": round(s.get("roll") or 1.0, 4),
              "conviction": ib.get("conviction"), "risk_tier": ib.get("risk_tier"), "tactical": ib.get("tactical"), "archetype": ib.get("archetype_label")})   # 네 축(ADR-056)   # 12개월 뒤 이익 기준 목표주가(ADR-054) — 등급 원장 pt 칸·커버리지 눈금 구분
    v.pop("confidence", None)
    m_short = {"label_short": sel["label"], "current": sel["now"][0], "peer_p50": sel["peer_p50"], "basis": sel["basis"]}
    d["tiles"] = dashboard(dp, s, m_short, alpha, grade, r["mcap"], r["unit"], entity)
    pf_ = lambda x: price_fmt(cur, x, s["price"])
    rr_txt = f"손익비 {s['rr']:.1f}" if s["bull"] > s["price"] and s["price"] - s["bear"] >= 0.05 * s["price"] else "손익비 의미 없음(강세가 지금 주가 아래거나 약세가 5% 안)"   # ADR-041: CRWV 143.2·CBRS −0.6
    upline = f"**목표주가 {pf_(pt['target'])}({s['upside']:+.0%}), {pt['place']}다.** 강세 {pf_(s['bull'])}({s['bull_up']:+.0%})는 {sel['label']} {s['cases'][-1]['multiple']:.1f}배를 강세 {s['metric_name']}에 적용한 값이다. 기본 {pf_(s['base'])}, 약세 {pf_(s['bear'])}. {rr_txt}, " + (f"DCF 기준 업사이드 {dcf_up:+.0%}." if dcf_up is not None else f"DCF는 산정하지 않았다({dq['flags'][0]}).")
    if s["chart"].get("horizon_why"):
        upline += f" {s['chart']['horizon_why']}."
    keep = [x for x in d.get("summary") or [] if not x.get("auto")]
    auto = [{"q": "기업가치를 결정하는 내러티브", "a": ((dp.get("narrative") or {}).get("lead") or {}).get("summary", ""), "auto": True},
            {"q": "밸류에이션 모델로 본 주가 상방은 어디까지인가?", "a": upline, "auto": True}]
    if xs.get("pipeline"):
        import pipeline_view
        auto.append(pipeline_view.summary_item(dp))
    if customer_sec:
        auto.append(customer_view.summary_item(dp))
    auto.append(supply_view.summary_item(dp))
    if capacity_sec:
        auto.append(capacity_view.summary_item(dp))
    # 피터 린치 분류는 구루 교차 점검 줄·절 안으로 옮겼다(마스터 지시 2026-11-27 "피터린치 항목을 구루들 평가 항목에 넣어라") — guru_view가 lynch를 부른다
    import guru_view   # 구루 교차 점검 — 여섯 관점(마스터 지시 2026-11-22 "넣어라", ADR-050). guru_view.GATE_FROM 이후 리포트는 datapack guru가 없으면 멈춘다
    if (dp or {}).get("guru"):
        if guru_view.check(dp):
            raise SystemExit("datapack guru 재료가 모자란다(scripts/tenbagger/guru_view.py 맨 위): " + " · ".join(guru_view.check(dp)))
    elif str(d.get("date") or "") >= guru_view.GATE_FROM:
        raise SystemExit("구루 교차 점검 재료가 없다(마스터 지시 2026-11-22) — datapack guru에 여섯 관점 판정·가장 약한 관점·투자 논리 지표를 쓴다"
                         f"(scripts/tenbagger/guru_view.py 맨 위, 숫자는 py scripts/tenbagger/playbook.py {entity})")
    # 미확인 추적 관문(2026-12-12 마스터 지시 "미확인 요소는 반드시 찾을 수 있도록 하라") — Industry와 같은 규칙: datapack의 미확인마다 unknown_hunt(원천 3곳 이상)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "industry"))
    import logic as _ilg
    _ub = _ilg.unknown_gate(dict(dp or {}, date=d.get("date")), {"unknown_hunt_from": "2026-12-13"})
    if _ub:
        raise SystemExit("[미확인 추적] " + " / ".join(_ub) + " — 찾으면 datapack을 고치고, 3곳 넘게 찾아도 없을 때만 unknown_hunt[{item, tried, found: \"없음\"}]로 남긴다")
    guru_wacc = (r.get("coc") or {}).get("wacc")
    auto.append(guru_view.summary_item(dp, entity, guru_wacc))
    d["summary"] = auto + keep
    price, zones = price_charts(entity)
    for c in price:   # 한눈에 보기 첫 일봉에 목표주가 선(마스터 지시 2026-11-19 — 본문 '일봉 지지·저항과 목표주가' 그림을 빼고 여기로)
        if c["title"] == "일봉" and pt.get("target"):
            hi_v = max(b[2] for b in c["bars"])
            if pt["target"] <= hi_v * 1.6:
                c["hlines"] = list(c.get("hlines") or []) + [{"y": pt["target"], "label": f"목표주가 {pt['target']:,.2f}", "color": "c"}]
                c.setdefault("legend", []).append({"name": f"목표주가 {pt['target']:,.2f}", "color": "c"})
    # 투자 포인트·모멘텀 타임라인·언제 사서 언제 팔아야 할까(마스터 지시 2026-11-16, scripts/tenbagger/playbook_view.py) — 2026-11-16 이후 리포트는 재료가 없으면 멈춘다
    import playbook_view
    pb_v = {"price": s["price"], "bear": s["bear"], "base": s["base"], "bull": s["bull"], "target": pt["target"]}
    if (dp or {}).get("playbook"):
        S = d["summary"]
        at = lambda key: next((i for i, x in enumerate(S) if key in str(x.get("q"))), None)
        S.insert((at("기업가치를 결정하는 내러티브") or 0) + 1, playbook_view.summary_points(dp))
        S.insert((at("주가 상방") if at("주가 상방") is not None else len(S) - 1) + 1, playbook_view.summary_momentum(dp))
        k = next((i for i, x in enumerate(S) if "판단이 달라" in str(x.get("q")) or "판단이 바뀌" in str(x.get("q")) or "판단 변화" in str(x.get("q"))), None)
        S.insert(len(S) if k is None else k + 1, playbook_view.summary_trade(dp, pb_v, zones, pf_))
    elif str(d.get("date") or "") >= "2026-11-16":
        raise SystemExit("투자 포인트·모멘텀 타임라인·매매 가격 틀 재료가 없다(마스터 지시 2026-11-16) — datapack playbook을 쓴다(scripts/tenbagger/playbook_view.py 맨 위): " + " · ".join(playbook_view.check(dp)))
    if (dp or {}).get("playbook") and playbook_view.check(dp) and str(d.get("date") or "") >= "2026-11-16":
        raise SystemExit("datapack playbook 재료가 모자란다: " + " · ".join(playbook_view.check(dp)))
    view = next((h for h in mm.get("horizons") or [] if h["h"] == 1), None)
    pchart = narrative_view.portfolio_chart(dp)
    d["gallery"] = gallery(price, actest_chart(dp), rational_chart(view) if view else None, s, esec, mm, xs.get("flow"), sec, zones, pchart, supply_view.chart(dp), capacity_view.charts(dp), customer_view.chart(dp), site_view.chart(dp), gap_reason=earnings_view_reason(dp))
    model = d.get("sections") or []
    find = lambda *keys: [x for x in model if x.get("h2", "").startswith(keys)]
    bear_blocks = [b for x in find("반대 검증") for b in x.get("blocks") or []]
    sell = [i for x in find("킬 조건", "셀온 조건") for b in x.get("blocks") or [] for i in b.get("items") or []]
    if sell:
        bear_blocks.append({"type": "boxes", "items": [{"title": "셀온 조건", "lines": [[f"조건 {i}", t] for i, t in enumerate(sell, 1)]}]})
    scen_text = [b for x in find("판단 시나리오") for b in x.get("blocks") or [] if b.get("type") != "chart"]
    val = valuation_section(s, sel, mm, r, co, sec, co.get("name", d.get("company")), (sec.get("blocks") or [{}])[-1].get("text") if (sec.get("blocks") or [{}])[-1].get("type") == "hl" else None, pt, dp)
    val["blocks"].extend(ib_view.blocks(v, ib, (cfg["rating"].get("ib") or {}).get("weights")))   # IB식 의사결정 네 블록(ADR-056)
    val["blocks"][1:1] = scen_text
    if s["chart"].get("prob_why"):   # 시나리오 확률의 근거 한 줄(ADR-035)
        val["blocks"].insert(1 + len(scen_text), {"type": "p", "text": "시나리오 확률: " + s["chart"]["prob_why"]})
    pressure_line = input_view.valuation_line(dp)
    if pressure_line:
        val["blocks"].append(pressure_line)
    out = [narrative_view.section3(dp, mm), narrative_view.portfolio3(dp)]
    try:   # 제품·서비스 이미지 = 내러티브 절, 분해도 + BOM = 공급망 병목 첫머리(마스터 지시 2026-11-08, image_view)
        import image_view
        imgs = image_view.company_blocks(entity)
    except Exception as exc:   # 이미지 단계가 실패해도 리포트는 멈추지 않는다
        imgs = {"narrative": [{"type": "p", "text": f"이미지 없음({type(exc).__name__})"}], "supply": []}
    # 제품·분해도 사진은 한눈에 보기의 제품·서비스 포트폴리오 바로 다음에(마스터 지시 2026-11-08). 본문에는 BOM 표·'이미지 없음' 줄만 남긴다
    photos = [b for b in imgs["narrative"] + imgs["supply"] if b.get("type") == "image"]
    imgs = {k: [b for b in v if b.get("type") != "image"] for k, v in imgs.items()}
    if photos:
        at = next((i for i, c in enumerate(d["gallery"]) if c is pchart), None)
        at = len([c for c in d["gallery"] if c.get("title") in GALLERY[:GALLERY.index("포트폴리오")]]) if at is None else at + 1
        d["gallery"][at:at] = [{"kind": "image_block", "title": f"사진 {b.get('photo')}. {b.get('title')}", "block": b} for b in photos]
        d["gallery_images"] = photos   # 마크다운·노션 판도 같은 사진을 쓴다
    out[0]["blocks"] = list(out[0].get("blocks") or []) + imgs["narrative"]
    if (dp or {}).get("playbook"):   # 내러티브 절 끝 — 세 항목 세부(2026-11-16)
        out[0]["blocks"] += playbook_view.blocks(dp, pb_v, zones, pf_)
    if customer_sec:
        d["sources"] = list(dict.fromkeys((d.get("sources") or []) + customer_sec.pop("_sources")))
        out.append(customer_sec)
    if xs.get("pipeline"):
        import pipeline_view
        d["sources"] = list(dict.fromkeys((d.get("sources") or []) + (xs["pipeline"].pop("_sources", None) or [])))
        out.append(pipeline_view.section3(dp))
    margin_sec["blocks"][1:1] = cost_bridge_view.blocks(dp)   # 매출 → 매출총이익 비용 다리·강도(2026-11-03 마스터 지시)
    margin_sec["blocks"] += input_view.margin_blocks(dp)
    if supply_sec:
        supply_sec["blocks"] += input_view.supply_blocks(dp)
        supply_sec["blocks"][0:0] = imgs["supply"]
    elif imgs["supply"]:
        out.append({"h2": "공급망 병목", "blocks": imgs["supply"]})
    import asset_roic_view   # 자산 구성 → ROIC — datapack assets가 있을 때만, 마진 구조 바로 다음(마스터 지시 2026-11-13, ADR-021 · 2026-11-14 두 절로 분리)
    asset_sec = asset_roic_view.section(dp, (r.get("coc") or {}).get("wacc"))
    roic_sec = asset_roic_view.roic_section(dp, (r.get("coc") or {}).get("wacc"))
    for part in (margin_sec, asset_sec, roic_sec, supply_sec, capacity_sec):
        if part:
            d["sources"] = list(dict.fromkeys((d.get("sources") or []) + part.pop("_sources")))
            out.append(part)
    money = lambda x: f"{cur}{x:,.2f}B"
    out += [x for x in [ma_view.section(dp)] if x]   # M&A 시너지(2026-11-03 마스터 지시)
    guru_sec = guru_view.section(dp, entity, guru_wacc)   # 구루 교차 점검 — 피터 린치 분류를 안에 품는다(2026-11-22, 2026-11-27)
    for w in guru_sec.pop("_warnings"):
        print(f"[구루 점검 경고] {w}")
    d["sources"] = list(dict.fromkeys((d.get("sources") or []) + guru_sec.pop("_sources")))
    out.append(guru_sec)
    out += [moat_section(dp), leader_view.report_section(dp, r, money), {"h2": "약세 논리 및 셀온 조건", "blocks": bear_blocks}, {"h2": "어닝콜 변화", "blocks": earnings_blocks(esec)}] + [x for x in [sync_view.section(dp), pq_view.section(dp)] if x] + [val] + [x for x in [entry_view.section(flow.load_ohlcv(entity), pt["target"], (dp or {}).get("currency_symbol") or "$")] if x] + [debate_view.section(dp, deb)]   # 매수 위치(일봉, 2026-11-03)   # 거시 지표 싱크로율(2026-11-03 마스터 지시)
    d["support"] = next((f"{cur}{v:,.2f} {t}" for c in price if c["title"] == "일봉" for t, v in (c.get("levels") or [])[:1]), "")   # 수급은 한눈에 보기 그림만(마스터 지시 2026-11-01)
    import social_view   # 커뮤니티 내러티브(Quantral, 2026-11-07 마스터 지시) — 그래프는 아래에서 한눈에 보기로 옮긴다
    out += [x for x in [social_view.section(dp, entity)] if x]
    import ops_view   # 수주·출하·재고 사이클(마스터 지시 2026-11-14, ADR-033) — 재고가 있는 회사만, 그림은 한눈에 보기로
    import wc_view   # 운전자본(현금전환주기·성장 효율) — 수주 자료가 없으면 재고 일수 그림을 대신한다(마스터 지시 2026-12-04)
    cyc, wc = ops_view.cycle_section(dp or {}), wc_view.section(dp or {})
    if wc and cyc and not any(str((b.get("chart") or {}).get("title", "")).startswith("수주/출하 비율") for b in cyc["blocks"]):
        cyc = None
    out += [x for x in [cyc, wc] if x]
    import sector_view   # 섹터 핵심 지표 — AI 밖 종목, datapack sector_kpis가 있을 때만(마스터 지시 2026-11-13 종목 범위 확대 4단계, ADR-029)
    sk_sec = sector_view.section(dp, entity)
    if sk_sec:
        d["sources"] = list(dict.fromkeys((d.get("sources") or []) + sk_sec.pop("_sources")))
        out.append(sk_sec)
    import sotp_view   # 사업부 가치 합산(ADR-016, 2026-11-07 마스터 지시) — 폭포 그림은 한눈에 보기로
    out += [x for x in [sotp_view.section(entity)] if x]
    market = narrative_view.market_section(dp)   # 셀사이드·바이사이드·언론은 체크리스트 바로 앞(마스터 지시 2026-11-01)
    if market:
        out.append(market)
    out += [{**x, "h2": "체크리스트"} for x in find("체크리스트")] + find("재발행 기록", "정정 기록")
    # 본문의 그래프·사진을 모두 한눈에 보기로 올린다(마스터 지시 2026-11-07 "모든 시각물은 한 눈에 보기에 몰아놔 — 거시 지표 싱크로율, 마진 구조, 제품 사진 등")
    have = {c.get("title") for c in d["gallery"]}
    d["gallery_photos"] = []
    for part in out:
        keep = []
        for b in part.get("blocks") or []:
            if b.get("type") == "chart" and b.get("chart"):
                if b["chart"].get("title") not in have:
                    d["gallery"].append(b["chart"])
                    have.add(b["chart"].get("title"))
            elif b.get("type") == "photos":
                d["gallery_photos"].append(b)
            else:
                keep.append(b)
        part["blocks"] = keep
    last = [c for k in GALLERY_LAST for c in d["gallery"] if c.get("title") == k]
    d["gallery"] = [c for c in d["gallery"] if c.get("title") not in GALLERY_LAST] + last
    # 다음 분기 매출 — 지표 추세 vs 가이던스·컨센서스(싱크로율)는 '분기 매출·EPS 실적과 컨센서스' 바로 아래(마스터 지시 2026-11-08)
    nq = [c for c in d["gallery"] if "지표 추세 vs 가이던스" in str(c.get("title"))]
    at = next((i for i, c in enumerate(d["gallery"]) if c.get("kind") == "actest"), None)
    if nq and at is not None:
        d["gallery"] = [c for c in d["gallery"] if c not in nq]
        d["gallery"][at + 1:at + 1] = nq
    # 분기 감가 비율 그림은 빼다(마스터 지시 2026-11-19 "이 그래프는 빼자") — 값은 본문 자산 절의 표에 남는다
    d["gallery"] = [c for c in d["gallery"] if not str(c.get("title", "")).startswith("분기 감가 비율")]
    # 수주/출하 비율 × 재고 일수는 수주·파이프라인 확실성 사다리 바로 아래(마스터 지시 2026-11-15)
    bb = [c for c in d["gallery"] if str(c.get("title", "")).startswith("수주/출하 비율")]
    lad = next((i for i, c in enumerate(d["gallery"]) if c.get("kind") == "pipeline"), None)
    if bb and lad is not None:
        d["gallery"] = [c for c in d["gallery"] if c not in bb]
        lad = next(i for i, c in enumerate(d["gallery"]) if c.get("kind") == "pipeline")
        d["gallery"][lad + 1:lad + 1] = bb
    # 재고 일수 그림은 'BOM 항목 가격 +10% 시 OPM 변화'와 '자산 구성' 사이(마스터 지시 2026-11-27) — 둘 중 하나만 있으면 그 옆, 둘 다 없으면 그대로
    inv = [c for c in d["gallery"] if str(c.get("title", "")).startswith(("재고 일수", "운전자본"))]   # 운전자본 그림도 같은 자리(2026-12-04)
    if inv:
        rest = [c for c in d["gallery"] if c not in inv]
        opm = next((i for i, c in enumerate(rest) if str(c.get("title", "")).startswith("BOM 항목 가격")), None)
        ast = next((i for i, c in enumerate(rest) if str(c.get("title", "")).startswith("자산 구성")), None)
        at = opm + 1 if opm is not None else ast
        if at is not None:
            d["gallery"] = rest[:at] + inv + rest[at:]
    out[:] = [x for x in out if x.get("blocks")]
    d.update({"format": 3, "sections": out, "terms": dp.get("terms") or {}, "names": dp.get("names") or []})

    def zero(o):
        if isinstance(o, dict):
            return {k: zero(x) if k not in ("gallery", "bars") else x for k, x in o.items()}
        if isinstance(o, list):
            return [zero(x) for x in o]
        return re.sub(r"(?<![\d.])-0%", "0%", o) if isinstance(o, str) else o
    d.update({k: zero(d[k]) for k in ("tiles", "summary", "sections")})
    body = str({k: d.get(k) for k in ("verdict", "summary", "sections", "tiles")})
    left = [w for w in BANNED if w in body]
    if left:
        raise SystemExit(f"양식 3에서 쓰지 않는 표기: {left}")
    bad = unglossed(d, dp)
    if bad:
        raise SystemExit(f"풀이 없는 전문 약자: {bad} — 기술·제품·프로젝트·유형자산이면 config/report_glossary.yaml terms 또는 datapack terms, 회사명·티커면 datapack names(풀이하지 않는다), 금융 용어면 plain_ok")
    return d
