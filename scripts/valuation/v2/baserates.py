"""M2-2 기저율(외부 관점) — 실제 기업들이 달성한 매출 CAGR 분포에서 가정의 백분위를 잰다

1단계 표본: SEC XBRL로 받은 미국 상장·ADR 종목(knowledge/models/fundamentals/us/) — 생존 종목·AI 수혜 대형주
위주라 고성장 쪽으로 치우친다(편향 표시 필수). EODHD 연결 후 전 상장사 10년+ 이력으로 교체(3단계).
문헌 사전값: 장기 성장의 지속성은 우연 수준(Chan·Karceski·Lakonishok 2003), 10년 연 20%+ 성장은 드묾(Mauboussin 2016).
"""
import bisect
from pathlib import Path

import reorg

BUCKETS = [(0, 1e9, "<10억$"), (1e9, 1e10, "10~100억$"), (1e10, 5e10, "100~500억$"), (5e10, float("inf"), ">500억$")]
BIAS_NOTE = "표본: SEC XBRL 미국 상장 AI 밸류체인 생존 종목 — 고성장 쪽 편향"


BULK = Path(__file__).resolve().parents[3] / "knowledge" / "models" / "baserates" / "us_revenue_annual.csv"
BULK_NOTE = "표본: SEC 일괄 데이터 미국 전 상장사(XBRL 이후 연간 매출) — 상장 폐지 기업 일부 포함"


def windows(years=5):
    """[(출발 매출(달러), CAGR)] 겹치는 years년 구간 전부. SEC 일괄 표본(sec_bulk.py)이 있으면 그것을 쓴다"""
    out = []
    if BULK.exists():
        import csv
        series = {}
        with BULK.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                series.setdefault(r["cik"], {})[int(r["year"])] = float(r["revenue"])
        for rev in series.values():
            for y in rev:
                if y + years in rev and rev[y] > 0:
                    out.append((rev[y], (rev[y + years] / rev[y]) ** (1 / years) - 1))
        return out
    for f in sorted(reorg.FUND.glob("*.csv")):
        rev = {y: v["revenue"] for y, v in reorg.annual(f.stem).items() if v.get("revenue")}
        for y in rev:
            if y + years in rev and rev[y] > 0 and rev[y + years] > 0:
                out.append((rev[y], (rev[y + years] / rev[y]) ** (1 / years) - 1))
    return out


def bucket_of(start_rev):
    for lo, hi, name in BUCKETS:
        if lo <= start_rev < hi:
            return lo, hi, name
    return BUCKETS[-1]


# 출발 성장 구간 — 같은 규모라도 출발 성장이 다르면 이후 성장 분포가 다르다(ADR-056, 마스터 지시 2026-12-15 "더 세분화해라").
# SEC 일괄 표본(8만 행) 5년 CAGR 중앙값: 매출 10억$ 미만은 역성장 출발 +4.5% ~ 50% 이상 출발 +16.2%, 10~100억$는 +3.4% ~ +8.6%,
# 100~500억$는 +2.3% ~ +5.5%(큰 회사일수록 고성장 지속이 약하다 — Chan·Karceski·Lakonishok 2003과 같은 방향)
GROWTH_BUCKETS = [(float("-inf"), 0.0, "역성장"), (0.0, 0.10, "0~10%"), (0.10, 0.20, "10~20%"), (0.20, 0.30, "20~30%"),
                  (0.30, 0.50, "30~50%"), (0.50, float("inf"), "50% 이상")]
_COND = {}


def growth_bucket(g):
    for lo, hi, name in GROWTH_BUCKETS:
        if lo <= g < hi:
            return lo, hi, name
    return GROWTH_BUCKETS[-1]


def windows_cond(years=5):
    """[(출발 매출(달러), 출발 해 1년 성장률, 이후 years년 CAGR)] — SEC 일괄 표본만(생존 종목 표본은 쓰지 않는다). 프로세스 안에서 한 번만 읽는다"""
    if years in _COND:
        return _COND[years]
    out = []
    if BULK.exists():
        import csv
        series = {}
        with BULK.open(encoding="utf-8", newline="") as fh:
            for r in csv.DictReader(fh):
                series.setdefault(r["cik"], {})[int(r["year"])] = float(r["revenue"])
        for rev in series.values():
            for y in rev:
                if y - 1 in rev and y + years in rev and rev[y] > 0 and rev[y - 1] > 0:
                    out.append((rev[y], rev[y] / rev[y - 1] - 1, (rev[y + years] / rev[y]) ** (1 / years) - 1))
    _COND[years] = out
    return out


def cond_sample(start_rev, start_growth, years=5, min_n=30):
    """같은 규모 × 같은 출발 성장 칸의 CAGR(정렬)과 칸 이름. 출발 성장을 모르거나 칸 표본이 min_n 미만이면 (None, 사유) — 호출부가 규모 구간으로 돌아간다"""
    if start_growth is None or start_rev is None:
        return None, "출발 성장 모름"
    sample = windows_cond(years)
    if not sample:
        return None, "SEC 일괄 표본 없음"
    lo, hi, sname = bucket_of(start_rev)
    glo, ghi, gname = growth_bucket(float(start_growth))
    xs = sorted(c for r, g, c in sample if lo <= r < hi and glo <= g < ghi)
    if len(xs) < min_n:
        return None, f"{sname} × 출발 성장 {gname} 표본 {len(xs)}개(<{min_n})"
    return xs, f"{sname} × 출발 성장 {gname}"


def percentile(cagr, start_rev, years=5, min_n=30, sample=None, start_growth=None):
    """(백분위 0~100, 표본 수, 구간 이름, 비고). 같은 규모 구간 표본이 min_n 미만이면 전체 표본으로.
    start_growth(출발 해 1년 매출 성장률)를 주면 규모 × 출발 성장 칸에서 잰다(ADR-056) — 칸 표본이 모자라면 규모 구간"""
    if start_growth is not None:
        xs, cell = cond_sample(start_rev, start_growth, years, min_n)
        if xs:
            return 100.0 * bisect.bisect_left(xs, cagr) / len(xs), len(xs), cell, BULK_NOTE + " · 규모 × 출발 성장 칸"
    sample = sample if sample is not None else windows(years)
    lo, hi, name = bucket_of(start_rev)
    xs = sorted(c for r, c in sample if lo <= r < hi)
    note = BULK_NOTE if BULK.exists() else BIAS_NOTE
    if len(xs) < min_n:
        xs = sorted(c for _, c in sample)
        name, note = "전체", note + " · 규모 구간 표본 부족으로 전체 사용"
    if len(xs) < min_n:
        return None, len(xs), name, "표본 부족"
    pct = 100.0 * bisect.bisect_left(xs, cagr) / len(xs)
    return pct, len(xs), name, note
