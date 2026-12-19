"""run_poll 연결용 — 본체는 radar/press_miss.py(원문 누락 감지·승격, 2026-12-19 마스터 지시)"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from press_miss import poll  # noqa: E402,F401
