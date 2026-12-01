"""run_hourly 연결 — 글로벌 전 종목 명부 주 1회 갱신(scripts/discovery/universe.py, 마스터 지시 2026-12-01)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "discovery"))


def run():
    import universe
    return universe.run()
