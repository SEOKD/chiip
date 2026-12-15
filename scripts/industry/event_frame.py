"""Industry Report '사건 때 심층' 엔진 (마스터 지시 2026-11-08)

마스터의 논리 구조를 고정된 여덟 단계로 계산한다(config/industry_event.yaml):
  ① 사건과 명목 해석 — 시장이 받아들인 해석을 사업군별 상대 수익으로 잰다
  ② 돈의 흐름 — 로비(LD)·PAC·슈퍼 PAC 숫자. 양당 모두에 간 돈을 반드시 확인한다(한쪽만 보면 가설을 확인만 하게 된다)
  ③ 지연 유인 vs 실행 압력 — 시간을 끌수록 자금줄이 이어지는 유인(지대 추출, McChesney 1987)과 결과물을 보여야 하는 압력
  ④ 실행 경로와 시계 — 주·연방 의회·연방 기관·행정부, 정책 단계(금지표: 발의 → 시행 아님), 선거 직후 창
  ⑤ 산업 영향 — 경로마다 실행 확률 p × 사업군 가치 영향(가정, %)
  ⑥ 시장 반영 vs Chiip — 기대 영향 Σp·영향 − 시장 상대 수익 = 갭 → 산업 판단 등급(규칙 계산, 토론은 한 단계까지)
  ⑦ 반대 검증 ⑧ 반증 조건·체크포인트(날짜·확률, predictions.csv에 등록)
datapack: knowledge/models/industries/events/<id>/datapack.json (구조는 build() 참고). 관문을 못 넘으면 SystemExit — 빈칸을 채우지 않는다.
사용: py scripts/industry/event_frame.py <id> [--predictions]   → outputs/industry/<날짜>_<id>.json, 렌더는 industry_html.py
"""
import argparse
import csv
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
CFG = ROOT / "config" / "industry_event.yaml"
EVENTS = ROOT / "knowledge" / "models" / "industries" / "events"
OUT = ROOT / "outputs" / "industry"
PRED = ROOT / "knowledge" / "predictions.csv"
STEPS = ["① 사건과 명목 해석", "② 돈의 흐름", "③ 지연 유인 vs 실행 압력", "④ 실행 경로와 시계", "⑤ 산업 영향", "⑥ 시장 반영 vs Chiip", "⑦ 반대 검증", "⑧ 반증 조건·체크포인트"]


def config():
    return yaml.safe_load(CFG.read_text(encoding="utf-8"))


def load(eid):
    return json.loads((EVENTS / eid / "datapack.json").read_text(encoding="utf-8"))


def gate(dp, cfg):
    """관문 — 빠진 것 목록(비면 통과)"""
    g, bad = cfg["gate"], []
    src = lambda x: bool(x.get("source") or x.get("url"))
    if len([r for r in (dp.get("reaction") or {}).get("items") or [] if r.get("rel") is not None]) < g["reaction_min"]:
        bad.append("① 시장 반응 측정값 없음")
    money = [m for m in dp.get("money") or [] if m.get("amount") is not None and src(m)]
    if len(money) < g["money_min"]:
        bad.append(f"② 출처 있는 돈의 흐름 숫자 {len(money)}개(최소 {g['money_min']})")
    if g.get("money_both_parties"):
        parties = {m.get("party") for m in money}
        if not ({"민주", "양당"} & parties and {"공화", "양당"} & parties):
            bad.append("② 양당 모두에 간 돈을 확인하지 않았다")
    inc = dp.get("incentives") or {}
    for k, need, name in (("delay", g["delay_min"], "지연 유인"), ("act", g["act_min"], "실행 압력")):
        if len([x for x in inc.get(k) or [] if src(x)]) < need:
            bad.append(f"③ {name} 근거 부족")
    stages, levels = set(cfg["stages"]), set(cfg["levels"])
    for c in dp.get("channels") or []:
        if c.get("stage") not in stages or c.get("level") not in levels:
            bad.append(f"④ 경로 {c.get('id')} 단계·수준 값 오류({c.get('level')}/{c.get('stage')})")
        if not 0 <= float(c.get("p", -1)) <= 1 or not src(c) or not c.get("window"):
            bad.append(f"④ 경로 {c.get('id')} 확률·시계·출처 누락")
    if not dp.get("channels"):
        bad.append("④ 실행 경로 없음")
    if len([x for x in dp.get("counter") or [] if src(x)]) < g["counter_min"]:
        bad.append("⑦ 반대 근거 부족")
    if len([x for x in dp.get("checkpoints") or [] if x.get("date") and x.get("p") is not None]) < g["checkpoint_min"]:
        bad.append("⑧ 날짜·확률 붙은 체크포인트 부족")
    import logic as LG   # 2026-11-09 이후 사건 심층도 IB 논리 층(결론·논쟁·기대·시나리오·인과 사슬) — ADR-020
    return bad + [f"논리: {b}" for b in LG.gate(dp, "event")]


def market(dp):
    """사업군별 시장 반영 = 소속 종목 상대 수익(벤치마크 대비 %p) 평균"""
    out = {}
    for r in (dp.get("reaction") or {}).get("items") or []:
        if r.get("rel") is not None:
            out.setdefault(r["group"], []).append(float(r["rel"]))
    return {g: sum(v) / len(v) for g, v in out.items()}


def expected(dp, case=None):
    """사업군별 Chiip 기대 영향 = Σ 경로 확률 × 영향(%). case='worst'면 불리한 경로만 모두 실행, 'best'면 유리한 경로만 모두 실행"""
    out = {g["id"]: 0.0 for g in dp["groups"]}
    for c in dp["channels"]:
        for g, v in (c.get("impact") or {}).items():
            v = float(v)
            w = float(c["p"]) if case is None else (1.0 if (v < 0) == (case == "worst") else 0.0)
            out[g] = out.get(g, 0.0) + w * v
    return out


def confidence(dp, cfg):
    """확신도 — 그 사업군에 영향을 주는 경로의 서로 다른 출처 수(4개면 1.0), 교란이 있으면 깎는다"""
    conf = {}
    confound = bool((dp.get("reaction") or {}).get("confound"))
    for g in dp["groups"]:
        srcs = {c.get("source") or c.get("url") for c in dp["channels"] if (c.get("impact") or {}).get(g["id"])}
        v = min(1.0, len(srcs) / 4)
        conf[g["id"]] = max(0.0, v - (cfg["rating"]["confound_penalty"] if confound else 0))
    return conf


def _fw():
    """산업 판단 다섯 축 상수(config/ib_framework.yaml industry_view, ADR-056)"""
    p = ROOT / "config" / "ib_framework.yaml"
    return ((yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("industry_view") or {}) if p.exists() else {}


def _n(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def _clip(x, lo=-1.0, hi=1.0):
    return max(lo, min(hi, x))


AXES = {"gap": "기대 갭", "variant": "추정 vs 컨센서스", "revisions": "추정치 수정 폭", "valuation": "역사적 멀티플 위치", "cycle": "사이클 지표"}


def pillars(dp, seg_id=None, iv=None):
    """사업군 하나의 재료 축 신호(−1 약세 ~ +1 강세) — logic 층에서(ADR-056). 항목에 segment가 있으면 그 사업군에만, 없으면 리포트 전체에 쓴다.
    ① 추정 vs 컨센서스: Chiip ÷ 컨센서스 − 1 평균 ② 수정 폭: (상향 − 하향) ÷ (상향 + 하향) 평균 ③ 멀티플 위치: (지금 − 저점) ÷ (고점 − 저점) — 주가 밴드는 밸류가 아니라 빼고
    ④ 사이클: 항목 signal(+1 좋아짐·0·−1 나빠짐)을 선행 1.0·동행 0.6·후행 0.3으로 가중. signal이 없으면 그 축을 쓰지 않는다(글 '읽기'를 기계가 추측하지 않는다)"""
    iv = iv if iv is not None else _fw()
    L = (dp or {}).get("logic") or {}

    def mine(xs):
        return [x for x in xs or [] if isinstance(x, dict) and (not x.get("segment") or x.get("segment") == seg_id)]
    out, why = {}, {}
    est = [x for x in mine(L.get("estimates")) if _n(x.get("chiip")) is not None and (_n(x.get("street")) or 0) > 0 and _n(x.get("chiip")) > 0]
    if est:
        d = [_n(x["chiip"]) / _n(x["street"]) - 1 for x in est]
        m = sum(d) / len(d)
        out["variant"] = _clip(m / float(iv.get("variant_scale", 0.10)))
        why["variant"] = f"Chiip ÷ 컨센서스 − 1 평균 {m:+.1%}({len(d)}줄)"
    rv = [x for x in mine(L.get("revisions")) if isinstance(x.get("up"), int) and isinstance(x.get("down"), int) and x["up"] + x["down"] > 0]
    if rv:
        net = sum((x["up"] - x["down"]) / (x["up"] + x["down"]) for x in rv) / len(rv)
        out["revisions"] = _clip(net / float(iv.get("revisions_scale", 0.5)))
        why["revisions"] = f"순 수정 비율 평균 {net:+.2f}({len(rv)}줄)"
    vh = [x for x in mine(L.get("valuation_history")) if all(_n(x.get(k)) is not None for k in ("now", "low", "high")) and _n(x["high"]) > _n(x["low"])
          and "주가" not in str(x.get("multiple") or "")]
    if vh:
        pos = sum((_n(x["now"]) - _n(x["low"])) / (_n(x["high"]) - _n(x["low"])) for x in vh) / len(vh)
        out["valuation"] = _clip((0.5 - pos) * 2)
        why["valuation"] = f"멀티플 밴드 위치 평균 {pos:.0%}({len(vh)}줄, 0% 저점·100% 고점)"
    kw = iv.get("cycle_kind_w") or {"선행": 1.0, "동행": 0.6, "후행": 0.3}
    cy = []
    for x in mine(L.get("cycle")):
        sg = _n(x.get("signal"))
        if sg is not None and sg in (-1.0, 0.0, 1.0):
            cy.append((float(kw.get(x.get("kind"), 0.6)), sg))
    if cy:
        out["cycle"] = sum(w * v for w, v in cy) / sum(w for w, _ in cy)
        why["cycle"] = f"사이클 지표 {len(cy)}개 가중(선행 1.0·동행 0.6·후행 0.3) {out['cycle']:+.2f}"
    return out, why


def rate_multi(gap, conf, cfg, adjust=0, dp=None, seg_id=None):
    """산업 판단 다섯 축(ADR-056, 마스터 지시 2026-12-15 "더 세분화해라") → (규칙 등급, 최종 등급, 세부).
    종합 = Σ 비중 × 신호(재료 있는 축만, 비중 다시 맞춤). 갭 신호 = 갭 ÷ (gap_band ÷ cut) — 갭만 있으면 옛 규칙(±gap_band%p)과 같은 등급.
    확신도: 재료 축이 없으면 모델 확신도 그대로(옛 규칙), 있으면 (1 − conf_mix)·모델 + conf_mix·(0.4 + 0.6 × 재료 축 비율) × (0.5 + 0.5 × 근거 사슬 평균 강도/5).
    최약 고리 대신 평균을 쓴다 — 거의 모든 사슬에 자체추론(강도 2) 고리가 하나는 있어 최약 고리로는 모든 사업군이 In-Line으로 묶였다(2026-12-15 미리보기)
    토론은 한 단계까지(옛 규칙 그대로)"""
    iv = _fw()
    r = cfg["rating"]
    labels = r["labels"]
    cut = float(iv.get("cut", 0.30))
    w = iv.get("w") or {"gap": 0.35, "variant": 0.15, "revisions": 0.20, "valuation": 0.15, "cycle": 0.15}
    sig = {} if gap is None else {"gap": _clip(gap / (r["gap_band"] / cut))}
    p, why = pillars(dp or {}, seg_id, iv) if dp else ({}, {})
    sig.update(p)
    tot = sum(float(w.get(k, 0)) for k in sig)
    score = sum(float(w.get(k, 0)) * v for k, v in sig.items()) / tot if tot else 0.0
    conf_model = float(conf or 0)
    conf_used, chain_s = conf_model, None
    if p:
        try:
            import logic
            ch = ((dp or {}).get("logic") or {}).get("chain") or []
            chain_s = (sum(logic.STRENGTH.get(x.get("type"), 0) for x in ch) / len(ch) / 5) if ch else None
        except Exception:
            chain_s = None
        calc = (0.4 + 0.6 * len(p) / 4) * ((0.5 + 0.5 * chain_s) if chain_s is not None else 1.0)
        mix = float(iv.get("conf_mix", 0.5))
        conf_used = (1 - mix) * conf_model + mix * calc
    i = 1
    if gap is not None and conf_used >= r["min_confidence"]:
        i = 0 if score >= cut else (2 if score <= -cut else 1)
    step = max(-r["debate_max_steps"], min(r["debate_max_steps"], int(adjust or 0)))
    det = {"score": round(score, 3), "signals": {k: round(v, 3) for k, v in sig.items()}, "why": why, "conf": round(conf_used, 3), "conf_model": conf_model,
           "chain": chain_s, "cut": cut}
    return labels[i], labels[max(0, min(2, i - step))], det


def axes_table(rows):
    """사업군별 다섯 축 신호 표 — rows는 rate_multi 세부(axes)가 붙은 사업군 행"""
    rs = [r for r in rows if r.get("axes")]
    if not rs:
        return None
    keys = [k for k in AXES if any(k in (r["axes"].get("signals") or {}) for r in rs)]
    body = []
    for r in rs:
        sg = r["axes"].get("signals") or {}
        body.append([r.get("name", "")] + [("—" if k not in sg else f"{sg[k]:+.2f}") for k in keys] + [f"{r['axes']['score']:+.2f}", f"{r['axes']['conf']:.2f}", r.get("rule", "")])
    notes = sorted({f"{AXES[k]}: {t}" for r in rs for k, t in (r["axes"].get("why") or {}).items()})
    cut = rs[0]["axes"].get("cut", 0.3)
    return {"type": "table", "title": f"산업 판단 다섯 축 — 종합 ±{cut:.2f} 넘으면 Attractive·Cautious(신호 −1 ~ +1, 재료 없는 축은 —)",
            "headers": ["사업군"] + [AXES[k] for k in keys] + ["종합", "확신도", "규칙"], "rows": body, "notes": notes}


def axes_blocks(rows):
    """다섯 축 표 + 축별 근거 문단(재료가 없으면 빈 목록)"""
    t = axes_table(rows)
    if not t:
        return []
    notes = t.pop("notes", [])
    return [t] + ([{"type": "p", "text": "다섯 축 근거 — " + " · ".join(notes)}] if notes else [])


def rate(gap, conf, cfg, adjust=0):
    r = cfg["rating"]
    labels = r["labels"]
    i = 1
    if conf >= r["min_confidence"]:
        i = 0 if gap >= r["gap_band"] else (2 if gap <= -r["gap_band"] else 1)
    step = max(-r["debate_max_steps"], min(r["debate_max_steps"], int(adjust or 0)))
    return labels[i], labels[max(0, min(2, i - step))]   # adjust +1 = 한 단계 우호 쪽


def compute(dp, cfg=None):
    cfg = cfg or config()
    m, e, conf = market(dp), expected(dp), confidence(dp, cfg)
    lo, hi = expected(dp, "worst"), expected(dp, "best")
    rows = []
    for g in dp["groups"]:
        gid = g["id"]
        mk = m.get(gid)
        gap = None if mk is None else e[gid] - mk
        rule, final, ax = rate_multi(gap, conf[gid] if gap is not None else 0.0, cfg, ((dp.get("debate") or {}).get(gid) or {}).get("adjust", 0), dp, gid)   # 다섯 축(ADR-056)
        rows.append({"id": gid, "name": g["name"], "market": mk, "expected": e[gid], "gap": gap, "conf": ax["conf"], "rule": rule, "rating": final,
                     "worst": lo[gid], "best": hi[gid], "why": ((dp.get("debate") or {}).get(gid) or {}).get("reason"), "axes": ax})
    return rows


def pct(x, d=1, unit="%"):
    return "미확인" if x is None else f"{x:+.{d}f}{unit}"


def build(dp, cfg=None):
    """datapack → 리포트 JSON(industry_html이 그린다). 글은 datapack narrative, 숫자·표·그림은 여기서"""
    cfg = cfg or config()
    bad = gate(dp, cfg)
    if bad:
        raise SystemExit("사건 심층 관문 미통과 — " + " · ".join(bad))
    rows = compute(dp, cfg)
    nar = dp.get("narrative") or {}
    grp = {g["id"]: g["name"] for g in dp["groups"]}
    rx = dp["reaction"]
    sec = []
    # ① 명목 해석
    B = [{"type": "hl", "text": nar.get("nominal", "")},
         {"type": "table", "title": f"사업군별 시장 반응 — {rx['window']}, {rx['benchmark']} 대비", "headers": ["사업군", "종목", "수익률", "상대(%p)"],
          "rows": [[grp.get(r["group"], r["group"]), r["name"], pct(r.get("ret")), pct(r.get("rel"), unit="%p")] for r in rx["items"]]}]
    if rx.get("etf"):
        B.append({"type": "table", "title": "업종 ETF 선거 뒤 비정상 누적 수익(CAR, 시장 모형)", "headers": ["ETF", "CAR", "t"],
                  "rows": [[x["name"], pct(x["car"]), f"{x['t']:+.2f}"] for x in rx["etf"]]})
    if rx.get("confound"):
        B.append({"type": "p", "text": "교란: " + rx["confound"]})
    sec.append({"h2": STEPS[0], "blocks": B})
    # ② 돈의 흐름
    money = dp["money"]
    B = [{"type": "hl", "text": nar.get("money", "")},
         {"type": "table", "title": "규제산업의 정치 자금 — 로비(LD)·PAC·슈퍼 PAC", "headers": ["종류", "누가", "금액", "어느 쪽", "기간", "출처"],
          "rows": [[m["kind"], m["who"], m.get("amount_text") or f"${m['amount']:,.0f}", m["party"], m.get("period", ""), m.get("source", "")] for m in money]}]
    sec.append({"h2": STEPS[1], "blocks": B})
    # ③ 지연 vs 실행
    inc = dp["incentives"]
    n = max(len(inc["delay"]), len(inc["act"]))
    cell = lambda xs, i: f"{xs[i]['text']} ({xs[i].get('source', '')})" if i < len(xs) else ""
    sec.append({"h2": STEPS[2], "blocks": [{"type": "hl", "text": nar.get("incentives", "")},
                                         {"type": "table", "title": "시간을 끌 유인 vs 결과물을 보여야 할 압력", "headers": ["지연 유인", "실행 압력"],
                                          "rows": [[cell(inc["delay"], i), cell(inc["act"], i)] for i in range(n)]}]})
    # ④ 경로와 시계
    B = [{"type": "hl", "text": nar.get("channels", "")},
         {"type": "table", "title": "실행 경로 — 누가, 어느 단계에서, 언제", "headers": ["경로", "수준", "현재 단계", "주체", "창", "12개월 실행 확률", "근거"],
          "rows": [[c["name"], c["level"], c["stage"], c.get("actor", ""), c["window"], f"{float(c['p']):.0%}", c.get("source", "")] for c in dp["channels"]]},
         {"type": "table", "title": "실행 시계 — 선거 직후 창", "headers": ["날짜", "무엇", "의미"], "rows": [[x["date"], x["what"], x.get("why", "")] for x in dp.get("clock") or []]}]
    if dp.get("analog"):
        B.append({"type": "table", "title": "선례 — 집권 직후 실행 속도", "headers": ["선례", "숫자", "출처"], "rows": [[a["what"], a["number"], a.get("source", "")] for a in dp["analog"]]})
    sec.append({"h2": STEPS[3], "blocks": B})
    # ⑤ 영향 행렬
    gids = [g["id"] for g in dp["groups"]]
    sec.append({"h2": STEPS[4], "blocks": [{"type": "hl", "text": nar.get("impact", "")},
                                         {"type": "table", "title": "경로별 사업군 가치 영향(실행 시, %, 가정) × 확률", "headers": ["경로", "확률"] + [grp[g] for g in gids],
                                          "rows": [[c["name"], f"{float(c['p']):.0%}"] + [pct((c.get("impact") or {}).get(g)) if (c.get("impact") or {}).get(g) is not None else "-" for g in gids]
                                                   for c in dp["channels"]]}]})
    # ⑥ 시장 vs Chiip
    B = [{"type": "hl", "text": nar.get("gap", "")},
         {"type": "table", "title": "산업 판단 등급 — 규칙 계산(갭 ±" + f"{cfg['rating']['gap_band']:.0f}%p, 확신도 {cfg['rating']['min_confidence']:.1f} 이상)",
          "headers": ["사업군", "시장 반영(SPY 대비)", "Chiip 기대 영향", "갭", "확신도", "규칙 등급", "최종", "최악(불리한 경로 전부)", "최선(유리한 경로 전부)"],
          "rows": [[r["name"], pct(r["market"], unit="%p"), pct(r["expected"]), pct(r["gap"], unit="%p"), f"{r['conf']:.2f}", r["rule"], r["rating"], pct(r["worst"]), pct(r["best"])] for r in rows]}]
    B.extend(axes_blocks(rows))   # 다섯 축(ADR-056)
    adj = [f"{r['name']}: {r['rule']} → {r['rating']} — {r['why']}" for r in rows if r["rule"] != r["rating"] and r.get("why")]
    if adj:
        B.append({"type": "ul", "items": adj})
    sec.append({"h2": STEPS[5], "blocks": B})
    sec.append({"h2": STEPS[6], "blocks": [{"type": "hl", "text": nar.get("counter", "")}, {"type": "ul", "items": [f"{x['text']} ({x.get('source', '')})" for x in dp["counter"]]}]})
    sec.append({"h2": STEPS[7], "blocks": [{"type": "table", "title": "확인할 사건 — 날짜·Chiip 확률(predictions.csv 등록)", "headers": ["기한", "무엇", "잴 것", "확률", "맞으면"],
                                          "rows": [[x["date"], x["what"], x.get("metric", ""), f"{float(x['p']):.0%}", x.get("confirms", "")] for x in dp["checkpoints"]]},
                                         {"type": "p", "text": nar.get("kill", "")}]})
    sec.append({"h2": "종료 상태", "blocks": [{"type": "p", "text": nar.get("status", "")}]})
    import logic as LG
    LS = LG.sections(dp, "event")
    if LS:
        out = [{"h2": "결론", "blocks": LS["bottom"] + LS.get("takeaways", [])}]
        for x in sec:
            if x["h2"] == STEPS[5]:
                x["blocks"] = (LS.get("estimates", []) + LS.get("valuation_history", []) + LS.get("expectations", []) + x["blocks"]
                               + LS.get("sensitivity", []) + LS.get("scenarios", []) + LS.get("exposure", []) + LS.get("positioning", []))
            if x["h2"] == STEPS[6] and LS.get("debates"):
                out.append({"h2": "핵심 논쟁", "blocks": LS["debates"]})
            out.append(x)
            if x["h2"] == STEPS[4]:
                out += [{"h2": h, "blocks": LS[k]} for k, h in (("drivers", "동인 분해"), ("cycle", "사이클 지표판"), ("profit_pool", "이익 풀 이동")) if LS.get(k)]
        sec = out
    image_plan = place_images(dp, sec, cfg)
    gallery = charts(dp, rows)
    return {"kind": "industry_event", "id": dp["id"], "title": dp["title"], "subtitle": dp.get("subtitle", ""), "date": dp["date"], "industry": dp["industry"],
            "event": dp["event"]["name"], "value_add": dp.get("value_add", []), "verdict": {"view": nar.get("view", "")}, "logic_map": __import__("logic_map").payload(dp),
            "ratings": [{"name": r["name"], "rating": r["rating"]} for r in rows],
            "tiles": dp.get("tiles") or [], "summary": [{"q": q, "a": a} for q, a in nar.get("summary", [])], "gallery": gallery, "sections": sec,
            "sources": dp.get("sources") or [], "terms": dp.get("terms") or {}, "names": dp.get("names") or [], "image_plan": image_plan}


IMG_CONDITIONS = ("구조", "병목 위치", "세대 비교", "생소한 제품", "공급사 지도")   # 산업 이미지 지시서 1절 — 하나라도 해당해야 넣는다


def place_images(dp, sec, cfg=None):
    """datapack images[{section, product, condition, view?}] → 그 절 첫머리에 제품·분해도·BOM 블록(마스터 지시 2026-11-08 산업판 1·5절).
    리포트당 최대 3장(분해도 2). 조건이 표에 없거나 절이 없으면 넣지 않는다. 판정 기록(절·조건·종류·재사용·예상 비용)을 돌려준다"""
    plan = []
    want = dp.get("images") or []
    if not want:
        return plan
    sys.path.insert(0, str(ROOT / "scripts" / "tenbagger"))
    import image_view
    import product_images as PI
    k = 0
    c = PI.cfg()
    lim = c["per_industry_report_max"]
    for w in want[:lim["total"]]:
        target = next((s for s in sec if s["h2"].startswith(w["section"])), None)
        if not target or w.get("condition") not in IMG_CONDITIONS:
            plan.append({"section": w.get("section"), "condition": w.get("condition"), "kind": None, "reuse": None, "usd": 0, "why": "절 없음" if not target else "조건 표 밖"})
            continue
        try:
            blocks, k = image_view.product_blocks(w["product"], k, w.get("view"), c)
        except (OSError, ValueError, KeyError) as exc:
            plan.append({"section": w["section"], "condition": w["condition"], "kind": None, "reuse": None, "usd": 0, "why": f"BOM 없음({type(exc).__name__})"})
            continue
        target["blocks"][0:0] = blocks
        for t in PI.targets_product(w["product"], w.get("view"), c):
            hit = PI.cached(t, c)
            plan.append({"section": w["section"], "condition": w["condition"], "kind": t["kind"], "product": w["product"], "reuse": bool(hit), "usd": 0 if hit else PI.est_cost(t, True, c)})
    return plan


def charts(dp, rows):
    out = [{"kind": "hbars", "w": 560, "label_w": 170, "title": "시장 반영 vs Chiip 기대 영향(사업군, %p)", "unit": "%p",
            "rows": [{"label": r["name"], "bars": [{"name": "시장 반영", "color": "b", "value": round(r["market"], 1)},
                                                    {"name": "Chiip 기대", "color": "c", "value": round(r["expected"], 1)}]} for r in rows if r["market"] is not None]}]
    money = [m for m in dp["money"] if m["kind"] == "로비(LD)" and m.get("amount")]
    if money:
        out.append({"kind": "bars", "title": "분기 로비 지출(하원 LD, $M)", "unit": "", "categories": [m["who"] for m in money],
                    "series": [{"name": m.get("period", ""), "color": "c", "values": [round(x["amount"] / 1e6, 2) for x in money]} for m in money[:1]]})
    pac = [m for m in dp["money"] if m["kind"] == "PAC 기부" and m.get("split")]
    if pac:
        out.append({"kind": "bars", "stack": True, "title": "기업 PAC 기부 — 정당별($K, FEC 상위 기부 기준)", "unit": "", "categories": [m["who"] for m in pac],
                    "series": [{"name": "민주", "color": "c", "values": [round(m["split"]["민주"] / 1e3) for m in pac]},
                               {"name": "공화", "color": "b", "values": [round(m["split"]["공화"] / 1e3) for m in pac]}]})
    if dp.get("pipeline"):
        out.append({"kind": "hbars", "w": 560, "label_w": 170, "title": dp["pipeline"]["title"], "unit": "",
                    "rows": [{"label": x["label"], "bars": [{"name": "GW", "color": "d" if x.get("dem") else "e", "value": x["gw"]}]} for x in dp["pipeline"]["rows"]]})
    if (dp.get("reaction") or {}).get("paths"):
        out.append({"kind": "line", "title": "업종 ETF 일별 비정상 수익 누적(선거일 = 0)", "unit": "%", "series": dp["reaction"]["paths"]})
    return out


def register(dp, made_on, tag="IND", origin="industry_event", basis="Industry Report 사건 심층"):
    """⑧ 체크포인트를 예측 장부에 올린다. id에 리포트 id를 넣어 같은 날 다른 리포트와 겹치지 않게 하고(2026-12-05 — 같은 날 두 번째
    리포트의 예측이 id가 겹쳐 빠졌다), 같은 리포트를 다시 내면 아직 판정 안 된 이전 행을 새 행으로 덮는다(마스터 지시 2026-12-05
    "리포트를 업데이트하면 이전 것은 덮어버려라"). 판정이 끝난 행은 그대로 둔다."""
    with PRED.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        rows, fields = list(reader), reader.fieldnames
    if any(r["thesis_id"] == dp["id"] and not r.get("outcome") for r in rows):   # 원래 줄을 그대로 다시 쓴다(열 수가 다른 옛 행 보존)
        with PRED.open(encoding="utf-8", newline="") as f:
            raw = list(csv.reader(f))
        ti, oi = raw[0].index("thesis_id"), raw[0].index("outcome")
        raw = [raw[0]] + [x for x in raw[1:] if not (len(x) > oi and x[ti] == dp["id"] and not x[oi])]
        with PRED.open("w", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator=chr(10)).writerows(raw)
        rows = [r for r in rows if not (r["thesis_id"] == dp["id"] and not r.get("outcome"))]
    have = {r["pred_id"] for r in rows}
    add = []
    for i, x in enumerate(dp["checkpoints"], 1):
        pid = f"P-{made_on.replace('-', '')}-{tag}{i}-{dp['id']}"
        if pid in have:
            continue
        add.append({**{k: "" for k in fields}, "pred_id": pid, "made_on": made_on, "thesis_id": dp["id"], "statement": x["what"], "metric": x.get("metric", ""),
                    "target": x.get("target", ""), "deadline": x["date"], "probability": x["p"], "basis": x.get("basis", basis), "owner": "Chiip", "origin": origin})
    if add:
        with PRED.open("a", encoding="utf-8", newline="") as f:
            csv.DictWriter(f, fieldnames=fields).writerows(add)
    return len(add)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("id")
    ap.add_argument("--predictions", action="store_true")
    a = ap.parse_args(argv)
    dp = load(a.id)
    if dp.get("industry_key"):   # 노션 IB 자료 요지·인용(마스터 지시 2026-11-08) — 사건 심층은 industry가 자유 글이라 industry_key(산업 키)를 적은 경우만
        import weekly_frame
        dp = {**weekly_frame.notion_ref({**dp, "industry": dp["industry_key"]}), "industry": dp["industry"]}
    d = build(dp)
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / f"{dp['date'].replace('-', '')}_{dp['id']}.json"
    p.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"[사건 심층] {p}")
    for r in d["ratings"]:
        print(f"  {r['name']}: {r['rating']}")
    if a.predictions:
        print(f"  예측 장부 {register(dp, dp['date'])}행 추가")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
