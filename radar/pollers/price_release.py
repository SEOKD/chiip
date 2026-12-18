"""미국 물가(CPI·PPI)·소매판매·PCE 발표 즉시 반영 (마스터 지시 2026-12-13 "US BLS의 2611 CPI가 업데이트됐는데 왜 이 지표는 반영하지 않은 거야?
물가(CPI, PPI) 지표가 뜨면 바로 반영하도록 시스템을 설계하라")

run_poll이 10분마다 부른다(config/source_registry.yaml src-price-release). 모델 없음.
1) FRED series 메타(observation_end)로 CPI 전체(CPIAUCSL)·PPI 최종수요(PPIFIS)의 최신 달이 바뀌었는지 본다 — 호출 2번.
2) 바뀌었으면 즉시: radar/consumer_macro.run()(소비 통계 전부 다시 받기·계산) → scripts/consumer/trends_board.py(보드 md·board.json)
   → 마스터 개인 텔레그램 한 통(전체·근원 1개월 YoY와 업종 물가 3개월 YoY 상·하위).
   대시보드(Artifact) 자료 파일 교체는 모델 몫이라 다음 chiip-consumer-board 회차가 한다.
처음 실행은 기준만 잡는다(보내지 않는다). 발표 시각: CPI·PPI 모두 08:30 ET(한국 22:30, 서머타임 21:30) — FRED 반영은 보통 수 분 뒤.
"""
import json
import subprocess
import sys
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "radar"))
from pollers import common  # noqa: E402

STATE = "price_release"
SERIES = {"CPI": "CPIAUCSL", "PPI": "PPIFIS", "소매판매": "RSAFS", "PCE": "PCEPI"}   # 소매(Census) 추가 — 2026-12-13 마스터 지시 "새로운 리포트가 나올 때마다 대시보드에 업로드"
# PCE(BEA 개인소득·지출 — 물가·지출이 한 발표) 추가 — 2026-12-18 마스터 지시 "CPI, PPI, Retail Sales, PCE 등 지표가 업데이트되는 즉시 대시보드에 업데이트"
FRED = "https://api.stlouisfed.org/fred/series"
LATEST = ROOT / "knowledge" / "models" / "consumer_trends" / "macro_latest.json"


def _end(sid, key):
    q = urllib.parse.urlencode({"series_id": sid, "api_key": key, "file_type": "json"})
    js = json.loads(common.http_get(f"{FRED}?{q}", timeout=30))
    s = js["seriess"][0]
    return s["observation_end"][:7], s.get("last_updated")


def _pct(v):
    return "—" if v is None else f"{v * 100:+.1f}%"


def message(changed):
    d = json.loads(LATEST.read_text(encoding="utf-8")).get("series", {})
    def g(i):
        return d.get(i) or {}
    L = ["[Chiip 소비·물가 지표 발표] " + " · ".join(f"미국 {n} {m} 반영" for n, m in changed), ""]
    for i, lab in (("us-cpi-all", "CPI 전체"), ("us-cpi-core", "CPI 근원"), ("us-ppi-final", "PPI 최종수요"), ("us-ppi-core", "PPI 근원"),
                   ("us-pce-price", "PCE 물가"), ("us-pce-core", "PCE 근원"), ("us-total", "소매+외식 판매"), ("us-pce", "개인소비지출(명목)")):
        r = g(i)
        if r:
            L.append(f"· {lab} {r.get('latest', r.get('month'))}: 전년 대비 {_pct(r.get('yoy1'))} · 3개월 YoY {_pct(r.get('yoy3'))}"
                     + (f"(가속 {r['accel_pp']:+.1f}%p)" if r.get("accel_pp") is not None else ""))
    cat = sorted(((k, v) for k, v in d.items() if k.startswith("us-cpi-") and k not in ("us-cpi-all", "us-cpi-core") and v.get("yoy3") is not None),
                 key=lambda kv: kv[1]["yoy3"], reverse=True)
    if cat:
        L += ["", "업종 물가(3개월 YoY) — 가격 결정력·관세 전가"]
        L += [f"· {v.get('name', k).replace('물가 ', '')} {_pct(v['yoy3'])}" + (f" · z {v['z']:+.1f}" if v.get("z") is not None else "") for k, v in cat[:3]]
        if len(cat) > 3:
            L.append("… 하위: " + ", ".join(f"{v.get('name', k).replace('물가 ', '')} {_pct(v['yoy3'])}" for k, v in cat[-2:]))
    imp = sorted({m for v in d.values() for m in (v.get("imputed") or []) if v.get("family") == "us"})
    if imp:
        L.append(f"\n※ 비교 기준의 빈 달 {', '.join(imp)}은 앞뒤 달 평균으로 메움(미공표 달)")
    L += ["", "소비 트렌드 보드 숫자는 갱신됨 — 대시보드 화면은 다음 Pulse 회차(10분 안팎)에 바뀝니다.", "공개 자료 기반 분석이며 투자 권유가 아님"]
    return "\n".join(L)


def poll(env):
    key = env.get("FRED_API_KEY")
    if not key:
        return []
    st = common.load_state(STATE, {})
    first = not st
    changed = []
    for name, sid in SERIES.items():
        try:
            end, lu = _end(sid, key)
        except Exception as exc:
            common.record_health("price-release", False, f"{sid}: {type(exc).__name__}")
            continue
        prev = (st.get(sid) or {}).get("end")
        if prev != end:
            if prev is not None:
                changed.append((name, end))
            st[sid] = {"end": end, "last_updated": lu, "seen": common.iso(common.now_kst())}
    common.save_state(STATE, st)
    if first or not changed:
        return []
    import consumer_macro
    note = consumer_macro.run()
    subprocess.run([sys.executable, str(ROOT / "scripts" / "consumer" / "trends_board.py")], cwd=str(ROOT), timeout=600,
                   env={**__import__("os").environ, "PYTHONIOENCODING": "utf-8"}, capture_output=True)
    import consumer_dash   # 다음 Pulse 회차가 대시보드 자료를 올린다(2026-12-13)
    consumer_dash.mark("미국 " + "·".join(f"{n} {m}" for n, m in changed))
    import notify
    notify.send(message(changed), "P1")
    st["last_release"] = {"what": changed, "at": common.iso(common.now_kst()), "macro": note}
    common.save_state(STATE, st)
    return []
