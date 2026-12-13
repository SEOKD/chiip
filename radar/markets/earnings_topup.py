"""미국 실적 일정 Finnhub 보충 — run_hourly 진입점(2026-12-13 마스터 지시 "Pulse가 사용하는 Fiscal.ai 호출 비중을 절반으로", ADR-053)
Fiscal 일정 갱신을 24시간 주기로 늘린 사이(radar/transcript_watch.py CAL_MAX_H) 미국 감시 종목의 새 일정·시각 변경을 무료 키(Finnhub)로 채운다.
본체는 radar/markets/earnings_calendar.py finnhub_topup·run_topup(6시간마다). 사용: py radar/markets/earnings_topup.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from markets import earnings_calendar as ec  # noqa: E402


def run():
    return ec.run_topup()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(run()[0])
