"""소비 대시보드 즉시 갱신 표시 (마스터 지시 2026-12-13 "앞으로 새로운 리포트가 나올 때마다 대시보드에 업로드해")

공식 통계(미국 CPI·PPI·소매·PCE, 각국 CPI)가 새 달을 내면 수집기(radar/pollers/price_release.py·radar/cpi_world.py)가
mark()로 '올릴 것 있음'을 남긴다. 대시보드(Artifact) 업로드는 Artifact 도구가 있는 앱 예약 회차만 할 수 있어서,
다음 Pulse 회차가 펄스 파일의 consumer_dash.due를 보고 올린다(docs/tasks/chiip-pulse.md 2-7h). 올린 뒤 `py radar/consumer_dash.py --done`.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

STATE = "consumer_dash"
SLUG = "aa4ecae6-2ea6-4bb6-a183-e7f35f1284a5"   # Consumer Trends 대시보드(https://claude.ai/artifact/N2m2yXnCF1Us7owpj6Qcpk)
DATASETS = ["heat", "series", "discovery", "cpiworld"]


def mark(reason):
    st = common.load_state(STATE, {})
    st.setdefault("pending", [])
    if reason not in st["pending"]:
        st["pending"].append(reason)
    if not st.get("since"):   # --done이 since를 None으로 비우면 setdefault가 채우지 못했다(12/18 일본 CPI 대기 since=None)
        st["since"] = common.iso(common.now_kst())
    common.save_state(STATE, st)


def status(now=None):
    st = common.load_state(STATE, {})
    if not st.get("pending"):
        return {"due": False}
    return {"due": True, "reasons": st["pending"], "since": st.get("since"), "slug": SLUG, "datasets": DATASETS,
            "export": "py scripts/consumer/board_export.py <스크래치 폴더>", "done": "py radar/consumer_dash.py --done"}


def done():
    st = common.load_state(STATE, {})
    st["last_done"] = {"at": common.iso(common.now_kst()), "reasons": st.get("pending") or []}
    st["pending"], st["since"] = [], None
    common.save_state(STATE, st)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "--done" in sys.argv:
        done()
        print("대시보드 갱신 완료 기록")
    elif "--mark" in sys.argv:
        mark(sys.argv[sys.argv.index("--mark") + 1])
        print(status())
    else:
        print(status())
