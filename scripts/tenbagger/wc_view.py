"""텐배거 리포트 '운전자본' 절 — 현금전환주기와 성장 효율
(마스터 지시 2026-12-04 "이 항목(재고 일수 그림)은 운전자본을 파악할 수 있는 항목으로 바꿔라. 운전자본을 늘려서 매출 및 이익이 어떻게
변화하는지도 넣도록 하라. IB 리서치 하우스 시니어 애널리스트라고 생각하고 최적의 지표로 구성해 직관적으로 파악할 수 있게 하라").

재료: datapack "assets"."hist"(분기말 잔액 bal: ar·inv·prepaid·ap·accrued·deferred_rev, 분기 rev·cogs·ebit — SEC 10-Q·10-K)와
      asset_roic_view.forecast(다음 4개 분기 — 컨센서스 손익 × 최근 4개 분기 회전 일수).
지표(셀사이드 운전자본 분석의 표준 묶음):
  ① 현금전환주기(CCC) = 매출채권 일수(DSO) + 재고 일수(DIO) − 매입채무 일수(DPO). 분기 잔액 ÷ 분기 매출(원가) × 91.25.
     물건을 사서 돈으로 돌아오기까지 회사 돈이 묶이는 날수. 어느 항목이 움직였는지로 원인을 가른다.
  ② 운전자본 집약도 = 순운전자본 ÷ TTM 매출. 순운전자본 = 매출채권 + 재고 + 선급 − 매입채무 − 미지급 − 선수수익(현금 제외, ROIC 투하자본과 같은 정의).
  ③ 성장 효율(전년 대비, TTM) = 운전자본 증가 vs 매출 증가 vs 영업이익 증가
       · 증분 운전자본 집약도 = Δ운전자본 ÷ Δ매출 — 매출 1달러를 늘리는 데 묶인 운전자본
       · 운전자본 1달러당 증분 영업이익 = Δ영업이익 ÷ Δ운전자본
       · 운전자본 흡수율 = Δ운전자본 ÷ Δ영업이익 — 늘어난 이익 중 현금이 되지 못하고 운전자본에 묶인 몫
  ④ 전망: 컨센서스 매출·이익을 지금 회전 일수로 굴린 다음 4개 분기 운전자본 증가(asset_roic_view.forecast와 같은 경로).
  ⑤ 재고 품질: 재고 일수가 1년 새 늘고 매출총이익률(TTM)이 내리면 '안 팔린 재고' 경고(2026-11-27 재고 일수 그림의 읽기를 잇는다).
숫자만 계산한다. 매매·비중 지시가 아니다.
사용: py scripts/tenbagger/wc_view.py --show <회사 id>
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import asset_roic_view as arv  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DAYS = arv.DAYS
DIO_WARN = 10      # 재고 일수 1년 증가가 이보다 크면(일) 재고 품질을 본다
SHOW_Q = 12        # 그림·표 분기 수


def _days(bal, flow):
    return bal / flow * DAYS if bal is not None and flow else None


def fill_cogs(H, dp):
    """assets.hist에 매출원가가 비면 quarters_hist에서 채운다 — 같은 분기 끝 날짜, 단위는 두 매출의 비율로 맞춘다
    (2026-12-05 MLI: hist cogs가 비어 재고·매입채무 일수와 현금전환주기가 없어 운전자본 절이 빠지고 옛 재고 그림이 나갔다. 59곳 중 9곳 같은 형태)"""
    if all(x.get("cogs") is not None for x in H):
        return H
    qh = {str(r.get("period"))[:10]: r for r in ((dp.get("quarters_hist") or {}).get("q") or []) if r.get("rev")}
    out = []
    for x in H:
        r = qh.get(str(x.get("end"))[:10])
        if x.get("cogs") is None and r and r.get("cogs") is not None and x.get("rev"):
            x = {**x, "cogs": r["cogs"] * x["rev"] / r["rev"] if r["cogs"] is not None else None, "cogs_from": "quarters_hist"}
        out.append(x)
    return out


def rows(dp):
    """분기별 운전자본 지표 — 실적 분기 뒤에 추정 분기(est)를 잇는다. 재료가 모자라면 []"""
    a = (dp or {}).get("assets") or {}
    H = a.get("hist") or []
    if a.get("none") or len(H) < 8 or not any((x.get("bal") or {}).get("ar") is not None for x in H[-4:]):
        return []
    try:
        F, drv = arv.forecast(a, dp)
    except Exception:   # 추정 재료가 모자라도 실적 분기는 그린다
        F, drv = [], None
    amort_q = (drv or {}).get("amort_q") or 0.0
    H = fill_cogs(H, dp)
    seq = [dict(x) for x in H] + [dict(x, ebit=(x["ebita"] - amort_q) if x.get("ebita") is not None else None) for x in F]
    out = []
    for i, x in enumerate(seq):
        b = x.get("bal") or {}
        nwc = arv.cap_of(x).get("nwc")
        r = {"q": x["q"], "est": bool(x.get("est")), "nwc": nwc,
             "dso": _days(b.get("ar"), x.get("rev")), "dio": _days(b.get("inv"), x.get("cogs")), "dpo": _days(b.get("ap"), x.get("cogs"))}
        r["ccc"] = None if r["dso"] is None or r["dpo"] is None else r["dso"] + (r["dio"] or 0.0) - r["dpo"]
        ttm = lambda k, j: sum(y[k] for y in seq[j - 3:j + 1]) if j >= 3 and all(y.get(k) is not None for y in seq[j - 3:j + 1]) else None
        rev4, ebit4, cogs4 = ttm("rev", i), ttm("ebit", i), ttm("cogs", i)
        r["rev4"], r["ebit4"] = rev4, ebit4
        r["gpm"] = 1 - cogs4 / rev4 if rev4 and cogs4 else None
        r["int"] = nwc / rev4 if nwc is not None and rev4 else None
        if i >= 7:
            p = out[i - 4]
            r["d_nwc"] = nwc - p["nwc"] if nwc is not None and p["nwc"] is not None else None
            r["d_rev"] = rev4 - p["rev4"] if rev4 is not None and p["rev4"] is not None else None
            r["d_ebit"] = ebit4 - p["ebit4"] if ebit4 is not None and p["ebit4"] is not None else None
        out.append(r)
    return out


def _ratio(a, b):
    return a / b if a is not None and b else None


def efficiency(r, M):
    """전년 대비 운전자본·매출·영업이익 증가의 읽기 한 문장"""
    dn, dr, de = r.get("d_nwc"), r.get("d_rev"), r.get("d_ebit")
    if dn is None or dr is None:
        return None
    if dn > 0 and dr > 0:
        s = f"최근 1년 운전자본에 {M(dn)}를 더 묶어 TTM 매출이 {M(dr)} 늘었다 — 매출 1달러를 늘리는 데 운전자본 {dn / dr:.2f}달러"
        if de is not None and de > 0:
            s += f", 운전자본 1달러당 영업이익 {de / dn:.2f}달러. " + (f"늘어난 영업이익({M(de)})의 {dn / de * 100:.0f}%가 현금이 되지 못하고 운전자본에 묶였다" if dn <= de else f"운전자본 증가가 늘어난 영업이익({M(de)})보다 {dn / de:.1f}배 커 성장분 이익이 모두 운전자본에 묶이고도 모자랐다")
        elif de is not None:
            s += f"인데 영업이익은 {M(de)}로 줄었다 — 운전자본을 넣고도 이익이 따라오지 않았다"
        return s
    if dn > 0:
        return f"TTM 매출이 {M(dr)} 변하는 동안 운전자본만 {M(dn)} 늘었다 — 매출 없이 채권·재고가 쌓이는 경고"
    if dr > 0:
        return (f"운전자본을 {M(-dn)} 줄이면서 TTM 매출이 {M(dr)} 늘었다 — 고객 선수금·공급사 신용으로 성장 자금을 댄다(성장이 현금을 낳는 구조)"
                + (f", 영업이익 {M(de)}" if de is not None else ""))
    return f"매출이 {M(-dr)} 줄면서 운전자본도 {M(-dn)} 회수했다 — 역성장기에 운전자본이 현금으로 풀린다"


def _driver(a, b):
    """CCC 변화의 가장 큰 항목"""
    parts = [("매출채권 일수", a["dso"], b["dso"], 1), ("재고 일수", a["dio"], b["dio"], 1), ("매입채무 일수", a["dpo"], b["dpo"], -1)]
    ch = [(n, (x - y) * s, x - y) for n, x, y, s in parts if x is not None and y is not None]
    return max(ch, key=lambda t: abs(t[1])) if ch else None


def section(dp):
    R = rows(dp)
    act = [r for r in R if not r["est"]]
    est = [r for r in R if r["est"]]
    if len(act) < 5 or act[-1]["nwc"] is None or act[-1]["int"] is None or abs(act[-1]["int"]) > 2:   # 매출이 거의 없는 회사(집약도 ±200% 초과)는 뜻이 없다   # CCC가 없어도(매입채무 미분리·원가 미공시) 집약도·성장 효율은 낸다(2026-12-05)
        return None
    cur = (dp.get("currency_symbol") or "$").strip() if dp.get("currency_symbol") else "$"
    unit = str((dp.get("assets") or {}).get("unit", "$M")).replace("$", "").strip() or "M"
    M = lambda v: arv._m(v, cur, unit)
    now, yago = act[-1], act[-5]
    if now["ccc"] is not None:
        head = [f"**현금전환주기 {now['ccc']:.0f}일({now['q']}) — 1년 전 {yago['ccc']:.0f}일에서 {now['ccc'] - yago['ccc']:+.0f}일**" if yago["ccc"] is not None
                else f"**현금전환주기 {now['ccc']:.0f}일({now['q']})**"]
        head[0] += (f"(매출채권 {now['dso']:.0f}일" + (f" + 재고 {now['dio']:.0f}일" if now["dio"] is not None else "") + f" − 매입채무 {now['dpo']:.0f}일)")
    else:
        why = "매출원가 자료가 없어" if now["dio"] is None and now["dpo"] is None else "매입채무를 따로 공시하지 않아(미지급비용에 합산)"
        bits = [f"매출채권 {now['dso']:.0f}일" if now["dso"] is not None else None, f"재고 {now['dio']:.0f}일" if now["dio"] is not None else None]
        head = [f"**순운전자본 {M(now['nwc'])}({now['q']}), TTM 매출의 {now['int'] * 100:.1f}%**" + (f"(1년 전 {yago['int'] * 100:.1f}%)" if yago["int"] is not None else "")
                + f" — 현금전환주기는 {why} 계산하지 않는다" + (f"({' · '.join(b for b in bits if b)})" if any(bits) else "")]
    drv = _driver(now, yago)
    if drv and abs(drv[1]) >= 1:
        head.append(f"가장 크게 움직인 항목은 {drv[0]}({drv[2]:+.0f}일)")
    if now["int"] is not None and now["ccc"] is not None:
        head.append(f"순운전자본 {M(now['nwc'])}는 TTM 매출의 {now['int'] * 100:.1f}%" + (f"(1년 전 {yago['int'] * 100:.1f}%)" if yago["int"] is not None else ""))
    e = efficiency(now, M)
    if e:
        head.append(e)
    if est and now.get("nwc") is not None and est[-1].get("nwc") is not None:
        dn = est[-1]["nwc"] - now["nwc"]
        dr = (est[-1]["rev4"] - now["rev4"]) if est[-1]["rev4"] and now["rev4"] else None
        de = (est[-1]["ebit4"] - now["ebit4"]) if est[-1]["ebit4"] is not None and now["ebit4"] is not None else None
        s = f"컨센서스대로 다음 {len(est)}개 분기({est[-1]['q']}까지) 가면 지금 회전 일수에서 운전자본이 {M(abs(dn))} {'늘어난다' if dn >= 0 else '줄어든다'}"
        if dr and dr > 0 and dn > 0:
            s += f" — 매출 증가분({M(dr)})의 {dn / dr * 100:.0f}%" + (f", 영업이익 증가분의 {dn / de * 100:.0f}%" if de and de > 0 else "")
        head.append(s)
    if now["dio"] is not None and yago["dio"] is not None and now["dio"] - yago["dio"] > DIO_WARN and now["gpm"] is not None and yago["gpm"] is not None:
        mg = (now["gpm"] - yago["gpm"]) * 100
        head.append(f"재고 일수가 1년 새 {now['dio'] - yago['dio']:+.0f}일 늘고 매출총이익률이 {mg:+.1f}%p — "
                    + ("안 팔린 재고 경고(할인·평가손 앞)" if mg < 0 else "마진이 버텨 수요에 대비한 재고일 가능성"))
    B = [{"type": "hl", "text": ". ".join(head) + "."}]
    w = act[-SHOW_Q:]
    lab = lambda r: r["q"]
    r1 = lambda v: None if v is None else round(v, 1)
    ser = [{"name": "현금전환주기(CCC)", "color": "c", "points": [[lab(r), r1(r["ccc"])] for r in w]},
           {"name": "매출채권 일수(DSO)", "color": "b", "points": [[lab(r), r1(r["dso"])] for r in w]}]
    if any(r["dio"] is not None for r in w):
        ser.append({"name": "재고 일수(DIO)", "color": "e", "points": [[lab(r), r1(r["dio"])] for r in w]})
    ser.append({"name": "매입채무 일수(DPO, 빼는 항목)", "color": "d", "dash": True, "points": [[lab(r), r1(r["dpo"])] for r in w]})
    B.append({"type": "chart", "chart": {"kind": "line", "unit": "일", "series": ser,
                                         "title": f"운전자본 회전 — 현금전환주기 = 매출채권 일수 + 재고 일수 − 매입채무 일수(최근 {len(w)}개 분기, 일)"}})
    g = [r for r in act if r.get("d_nwc") is not None][-8:] + [r for r in est if r.get("d_nwc") is not None]
    if g:
        vals = [abs(v) for r in g for v in (r.get("d_nwc"), r.get("d_rev"), r.get("d_ebit")) if v is not None]
        big = unit == "M" and vals and max(vals) >= 10000
        sc = (lambda v: None if v is None else round(v / 1000, 1)) if big else (lambda v: None if v is None else round(v))
        u = f"{cur}B" if big else f"{cur}{unit}"
        B.append({"type": "chart", "chart": {"kind": "bars", "unit": u,
                                             "title": f"운전자본 투자 → 매출·영업이익 — 전년 대비 증가분(TTM, {u}" + (", E = 컨센서스 추정" if est else "") + ")",
                                             "categories": [r["q"] + ("E" if r["est"] else "") for r in g],
                                             "series": [{"name": "운전자본 증가", "color": "e", "values": [sc(r.get("d_nwc")) for r in g]},
                                                        {"name": "TTM 매출 증가", "color": "c", "values": [sc(r.get("d_rev")) for r in g]},
                                                        {"name": "TTM 영업이익 증가", "color": "d", "values": [sc(r.get("d_ebit")) for r in g]}]}})
    d0 = lambda v: "-" if v is None else f"{v:.0f}"
    mm = lambda v: "-" if v is None else M(v)
    tb = []
    for r in act[-8:] + est:
        tb.append([r["q"] + (" (추정)" if r["est"] else ""), d0(r["dso"]), d0(r["dio"]), d0(r["dpo"]), d0(r["ccc"]), mm(r["nwc"]),
                   "-" if r["int"] is None else f"{r['int'] * 100:.1f}%", mm(r.get("d_nwc")), mm(r.get("d_rev")), mm(r.get("d_ebit")),
                   "-" if not (r.get("d_nwc") or 0) > 0 or r.get("d_ebit") is None else f"{r['d_ebit'] / r['d_nwc']:.2f}"])
    B.append({"type": "table", "title": "운전자본 — 회전 일수·집약도·성장 효율(분기별)",
              "headers": ["분기", "매출채권 일수", "재고 일수", "매입채무 일수", "현금전환주기", "순운전자본", "TTM 매출 대비", "운전자본 증가(1년)", "TTM 매출 증가", "TTM 영업이익 증가", "운전자본 1달러당 영업이익"],
              "rows": tb})
    B.append({"type": "p", "text": "읽는 법: 현금전환주기는 물건을 사서 팔고 돈을 받기까지 회사 돈이 묶이는 날수다(매출채권 일수 = 매출채권 ÷ 분기 매출 × 91.25, 재고·매입채무 일수는 분기 매출원가 기준). "
                                   "짧을수록, 음수면 고객·공급사 돈으로 사업을 돌린다. 순운전자본 = 매출채권 + 재고 + 선급 − 매입채무 − 미지급 − 선수수익(현금 제외, ROIC 투하자본과 같은 정의). "
                                   "성장 효율은 1년 동안 운전자본을 얼마나 더 묶어 매출·영업이익을 얼마나 늘렸는지다 — 운전자본 1달러당 영업이익이 클수록 성장이 현금을 덜 먹는다. "
                                   "추정 분기는 컨센서스 손익에 최근 4개 분기 평균 회전 일수를 곱한 것이라, 회전 일수가 바뀌면 먼저 틀린다."})
    return {"h2": "운전자본 — 현금전환주기와 성장 효율", "blocks": B}


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if len(argv) >= 2 and argv[0] == "--show":
        dp = json.loads((ROOT / "knowledge" / "models" / "companies" / argv[1] / "datapack.json").read_text(encoding="utf-8"))
        print(json.dumps(section(dp), ensure_ascii=False, indent=1))
        return 0
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
