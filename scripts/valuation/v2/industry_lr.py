"""업종별 DCF 장기 수렴 영업이익률·매출/투하자본(config/industry_margins.yaml, Damodaran 2026-01 미국 업종 표) — 2026-12-14 마스터 승인, ADR-054 후속.
예전에는 모든 업종이 장기 이익률 15%로 수렴했다(build_drivers 기본값)."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[3]
LEGACY_LR = 0.15   # 옛 일괄 기본값 — drivers.yaml에 이 값이 그대로 있으면 업종 값으로 바꾼다(run.load_company)
_C = {}


def cfg():
    if not _C:
        _C.update(yaml.safe_load((ROOT / "config" / "industry_margins.yaml").read_text(encoding="utf-8")) or {})
    return _C


def lookup(industry):
    """→ {"lr", "s2c", "why"} — 표에 없으면 default(15%)"""
    c = cfg()
    row = (c.get("industries") or {}).get(str(industry or "").split("#")[0].strip())
    if not row:
        d = c.get("default") or {"lr": LEGACY_LR}
        return {"lr": d["lr"], "s2c": d.get("s2c"), "why": f"장기 이익률 {d['lr']:.0%}({d.get('row', '기본값')})"}
    lr, why = float(row["lr"]), f"Damodaran {c.get('source_date', '')} '{row['row']}' {float(row['lr']):.1%}"
    fl = c.get("floor") or {}
    if row.get("distorted") and fl.get("lr") and lr < fl["lr"]:
        lr, why = float(fl["lr"]), why + f" — 적자 기업이 많은 업종 총합이라 하한 {fl['row']}"
    return {"lr": lr, "s2c": row.get("s2c"), "why": "장기 이익률 " + why}


def effective(industry, target, sbc=None):
    """회사 장기 수렴 이익률 → {"lr", "s2c", "why"}. 업종 이익률로 수렴하되 회사가 보여준 수준(SBC 전 컨센서스 목표 이익률 = target + sbc)에서
    band(±5%p) 넘게 멀어지지 않는다 — 같은 업종 키라도 하위 업종 이익률이 다르다(ASX 같은 패키징·테스트는 반도체 업종 총합 35%에 못 간다).
    SBC를 더하는 까닭: SBC가 큰 성장기 소프트웨어는 GAAP 이익률이 눌려 있고 규모가 커지면 SBC 비중이 준다(CRWD SBC 매출의 23%)"""
    base = lookup(industry)
    band = float(cfg().get("band", 0.05))
    if target is None:
        return base
    pre = float(target) + float(sbc or 0)
    lo, hi = pre - band, pre + band
    lr = min(max(base["lr"], lo), hi)
    why = base["why"] + (f" → 회사 SBC 전 목표 이익률 {pre:.1%} ±{band:.0%}p 안으로 {lr:.1%}" if abs(lr - base["lr"]) > 1e-9 else "")
    return {"lr": lr, "s2c": base["s2c"], "why": why}
