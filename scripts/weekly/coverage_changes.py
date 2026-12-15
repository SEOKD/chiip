"""Weekly Review '커버리지에서 무엇이 바뀌었나' 절 (ADR-056, 마스터 지시 2026-12-15 "텐배거 리포트, 산업 인뎁스, 위클리 리뷰 등 리포트를 작성할 때 쓰는
… 투자 아이디어 디벨롭 알고리즘을 고도화하라. IB 리서치 하우스의 접근 방식과 사고 논리, 의사결정 체제를 참조해 고도화하라. 지금 알고리즘보다 더 세분화해라")

IB 주간 자료의 '이번 주 등급·목표주가 변경, 커버리지 개시, 산업 판단 변경, 다음 주 확인 사건'을 계산으로 만든다 — 모델이 쓰지 않는다.
  ① 종목: 등급 원장(knowledge/models/tenbagger/rating_ledger.csv) 이번 주 행 vs 같은 종목 직전 행 — 신규 커버·상향·하향·유지, 목표주가 변화,
     확신도·위험 등급·단기 촉매(ADR-056 칸이 있을 때)
  ② 산업: outputs/industry/<날짜>_weekly-<산업>.json의 사업군 등급 vs 같은 산업 직전 리포트
  ③ 다음 주: 커버리지 종목 datapack next_event·events 중 다음 주(월~일) 날짜
재료가 없으면 그 표를 뺀다(판정할 수 없는 항목은 빼는 Weekly 원칙). 상수 config/ib_framework.yaml weekly.
"""
import csv
import functools
import html
import json
import re
from datetime import date, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
LEDGER = ROOT / "knowledge" / "models" / "tenbagger" / "rating_ledger.csv"
IND = ROOT / "outputs" / "industry"
COS = ROOT / "knowledge" / "models" / "companies"
ORDER = ["Strong Sell", "Sell", "Neutral", "Buy", "Strong Buy"]
IORDER = ["Cautious", "In-Line", "Attractive"]


@functools.lru_cache(maxsize=1)
def cfg():
    p = ROOT / "config" / "ib_framework.yaml"
    return ((yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("weekly") or {}) if p.exists() else {}


def bounds(week):
    """'2026-W51' → (월요일, 일요일)"""
    y, w = week.split("-W")
    mon = date.fromisocalendar(int(y), int(w), 1)
    return mon, mon + timedelta(days=6)


def _f(x):
    try:
        v = float(x)
        return v if v == v else None
    except (TypeError, ValueError):
        return None


def _pt(r):
    p, u = _f(r.get("price")), _f(r.get("upside"))
    return p * (1 + u) if p is not None and u is not None else None


def stock_changes(week, rows=None):
    """이번 주 원장 행 → [{ticker, kind, rating, prev, pt, prev_pt, conv, tier, tact}]"""
    mon, sun = bounds(week)
    if rows is None:
        if not LEDGER.exists():
            return []
        with LEDGER.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
    rows = sorted(rows, key=lambda r: r.get("date", ""))
    out, last = [], {}
    for r in rows:
        d = r.get("date", "")
        tk = r.get("ticker")
        if mon.isoformat() <= d <= sun.isoformat():
            p = last.get(tk)
            if p is None:
                kind = "신규 커버"
            elif r.get("rating") in ORDER and p.get("rating") in ORDER and ORDER.index(r["rating"]) != ORDER.index(p["rating"]):
                kind = "상향" if ORDER.index(r["rating"]) > ORDER.index(p["rating"]) else "하향"
            else:
                kind = "유지"
            out.append({"date": d, "ticker": tk, "kind": kind, "rating": r.get("rating", ""), "prev": (p or {}).get("rating", ""),
                        "pt": _pt(r), "prev_pt": _pt(p) if p else None, "upside": _f(r.get("upside")),
                        "conv": r.get("conv", ""), "tier": r.get("tier", ""), "tact": r.get("tact", "")})
        last[tk] = r
    rank = {"하향": 0, "상향": 1, "신규 커버": 2, "유지": 3}
    return sorted(out, key=lambda x: (rank.get(x["kind"], 9), x["date"]))


def industry_changes(week):
    """이번 주 산업 리포트 사업군 등급 vs 같은 산업 직전 리포트"""
    mon, sun = bounds(week)
    files = sorted(IND.glob("2*_weekly-*.json")) + sorted(IND.glob("2*_quarterly-*.json"))
    by_ind = {}
    for p in sorted(files):
        m = re.match(r"(\d{8})_(weekly|quarterly)-(.+)\.json$", p.name)
        if not m:
            continue
        by_ind.setdefault((m.group(2), m.group(3)), []).append((m.group(1), p))
    out = []
    for (kind, ind), xs in by_ind.items():
        xs.sort()
        for i, (d8, p) in enumerate(xs):
            d = f"{d8[:4]}-{d8[4:6]}-{d8[6:]}"
            if not (mon.isoformat() <= d <= sun.isoformat()):
                continue
            try:
                cur = {x["name"]: x["rating"] for x in (json.loads(p.read_text(encoding="utf-8")).get("ratings") or [])}
            except Exception:
                continue
            prev = {}
            if i > 0:
                try:
                    prev = {x["name"]: x["rating"] for x in (json.loads(xs[i - 1][1].read_text(encoding="utf-8")).get("ratings") or [])}
                except Exception:
                    prev = {}
            for name, rt in cur.items():
                pv = prev.get(name)
                if pv is None:
                    k = "첫 판단"
                elif pv in IORDER and rt in IORDER and pv != rt:
                    k = "상향" if IORDER.index(rt) > IORDER.index(pv) else "하향"
                else:
                    k = "유지"
                out.append({"date": d, "industry": ind, "segment": name, "rating": rt, "prev": pv or "", "kind": k})
    return out


def next_events(week, tickers):
    """다음 주(월~일) 커버리지 종목 확인 사건 — datapack next_event·events"""
    mon, sun = bounds(week)
    a, b = (mon + timedelta(days=7)).isoformat(), (sun + timedelta(days=7)).isoformat()
    want, out = set(tickers), []
    for p in COS.glob("*/datapack.json"):
        try:
            head = p.read_text(encoding="utf-8")
        except OSError:
            continue
        t = re.search(r'"ticker":\s*"([^"]+)"', head[:6000])
        if not t or t.group(1) not in want:
            continue
        try:
            dp = json.loads(head)
        except Exception:
            continue
        seen = set()
        for e in [dp.get("next_event") or {}] + list(dp.get("events") or []):
            d = str(e.get("date") or "")[:10]
            if a <= d <= b and (d, e.get("tag")) not in seen:
                seen.add((d, e.get("tag")))
                out.append({"date": d, "ticker": t.group(1), "name": dp.get("name") or t.group(1), "what": str(e.get("tag") or "")[:60]})
    return sorted(out, key=lambda x: (x["date"], x["ticker"]))


def load(week):
    try:
        st = stock_changes(week)
        ind = industry_changes(week)
        cov = []
        if LEDGER.exists():
            with LEDGER.open(encoding="utf-8", newline="") as f:
                cut = (bounds(week)[1] - timedelta(days=180)).isoformat()
                cov = sorted({r["ticker"] for r in csv.DictReader(f) if r.get("date", "") >= cut})
        nx = next_events(week, cov)
    except Exception:   # 표 하나가 Weekly 렌더를 막지 않게
        return None
    if not (st or ind or nx):
        return None
    return {"stocks": st, "industries": ind, "next": nx, "week": week}


def _money(x):
    return "—" if x is None else (f"{x:,.2f}" if x < 20 else f"{x:,.0f}")


def _pt_txt(x):
    if x["pt"] is None:
        return "—"
    if x["prev_pt"]:
        return f"{_money(x['prev_pt'])} → {_money(x['pt'])}({x['pt'] / x['prev_pt'] - 1:+.0%})"
    return _money(x["pt"])


def _axes(x):
    parts = [f"확신도 {x['conv']}" if x.get("conv") else "", f"위험 {x['tier']}" if x.get("tier") else "", f"단기 {x['tact']}" if x.get("tact") else ""]
    return " · ".join(p for p in parts if p) or "—"


HEAD = "이번 주 Analysis 등급·목표주가·커버리지 변화와 산업 판단 변화를 원장에서 계산했다 — 매매·비중 지시가 아니다"


def md_lines(d):
    s = d.get("_coverage")
    if not s:
        return []
    n = int(cfg().get("max_rows", 12))
    L = ["", "## 커버리지에서 무엇이 바뀌었나", "", HEAD, ""]
    if s["stocks"]:
        L += ["| 종목 | 변화 | 등급 | 목표주가 | 네 축 |", "|---|---|---|---|---|"]
        L += [f"| {x['ticker']} | {x['kind']} | {(x['prev'] + ' → ') if x['prev'] and x['prev'] != x['rating'] else ''}{x['rating']} | {_pt_txt(x)} | {_axes(x)} |" for x in s["stocks"][:n]]
        if len(s["stocks"]) > n:
            L.append(f"| 외 {len(s['stocks']) - n}종목 | | | | |")
    if s["industries"]:
        L += ["", "| 산업 · 사업군 | 변화 | 판단 |", "|---|---|---|"]
        L += [f"| {x['industry']} · {x['segment']} | {x['kind']} | {(x['prev'] + ' → ') if x['prev'] and x['prev'] != x['rating'] else ''}{x['rating']} |" for x in s["industries"][:n]]
    if s["next"]:
        L += ["", "| 다음 주 | 종목 | 확인 사건 |", "|---|---|---|"]
        L += [f"| {x['date']} | {x['name']}({x['ticker']}) | {x['what']} |" for x in s["next"][:n]]
    return L


def html_section(d):
    s = d.get("_coverage")
    if not s:
        return ""
    e = lambda t: html.escape(str(t))
    n = int(cfg().get("max_rows", 12))
    parts = [f'<section><h2>커버리지에서 무엇이 바뀌었나</h2><p class="k">{e(HEAD)}</p>']
    if s["stocks"]:
        rows = "".join(f"<tr><td>{e(x['ticker'])}</td><td>{e(x['kind'])}</td><td>{e((x['prev'] + ' → ') if x['prev'] and x['prev'] != x['rating'] else '')}{e(x['rating'])}</td><td>{e(_pt_txt(x))}</td><td>{e(_axes(x))}</td></tr>" for x in s["stocks"][:n])
        parts.append(f'<div class="tw"><table><tr><th>종목</th><th>변화</th><th>등급</th><th>목표주가</th><th>네 축</th></tr>{rows}</table></div>')
    if s["industries"]:
        rows = "".join(f"<tr><td>{e(x['industry'])} · {e(x['segment'])}</td><td>{e(x['kind'])}</td><td>{e((x['prev'] + ' → ') if x['prev'] and x['prev'] != x['rating'] else '')}{e(x['rating'])}</td></tr>" for x in s["industries"][:n])
        parts.append(f'<div class="tw" style="margin-top:12px"><table><tr><th>산업 · 사업군</th><th>변화</th><th>판단</th></tr>{rows}</table></div>')
    if s["next"]:
        rows = "".join(f"<tr><td>{e(x['date'])}</td><td>{e(x['name'])}({e(x['ticker'])})</td><td>{e(x['what'])}</td></tr>" for x in s["next"][:n])
        parts.append(f'<div class="tw" style="margin-top:12px"><table><tr><th>다음 주</th><th>종목</th><th>확인 사건</th></tr>{rows}</table></div>')
    parts.append("</section>")
    return "".join(parts)
