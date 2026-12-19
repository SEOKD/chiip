"""2차 보도가 회사 원문보다 먼저 들어온 건 찾기 → 그 회사 IR 채널을 바로 읽어 원문 승격 (마스터 지시 2026-12-19
"IREN 원문이 나온 지 한참 지났는데 원문도 안 가져오고 2차 보도를 가져왔다. 상장 기업들의 Press와 IR 채널에 무엇이 올라오면 즉시 가져올 수 있도록")

① 감지: 오늘·어제 inbox에서 원문이 아닌 원천(매체·Google News 색인·정책 묶음)의 글 중 제목이 '<회사> announces/says/confirms…' 꼴이고
   감시 미국 종목(ir_press 대상)이 매칭된 글.
② 대조: 같은 회사의 원문(회사 IR·통신사·공시·회사 사이트)이 그 글보다 48시간 이내 앞뒤로 inbox에 있는가.
③ 없으면: ir_press.fetch_one으로 그 회사 IR 채널(피드가 없으면 그 자리에서 다시 찾기)을 읽어 48시간 안의 새 글을 원문(src-ir-press)으로 낸다.
④ 기록: evals/press_miss.csv — 채널 유형(rss·page·gn·none)과 원문 찾음 여부. 주간 Proviser가 '원문 누락률'로 본다.
모델을 부르지 않는다. 회사당 하루 1번만 다시 찾는다.
사용: py radar/press_miss.py [--days N] [--dry]   (run_poll src-press-miss 10분)
"""
import csv
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common, ir_press   # noqa: E402

LOG = common.ROOT / "evals" / "press_miss.csv"
STATE = "press_miss"
WINDOW_H = 48
# 회사 원문 원천 — 회사 IR·통신사 보도자료·공시·회사 사이트·뉴스룸
ORIGINAL = re.compile(r"^src-(?:ir-press|prn|bw|press-fast|company-sites|newsroom|defense-newsroom|product-docs|uk-ir|jp-disclosure|jp-ir|tw-disclosure|tw-hk-ir|"
                      r"cn-hk-disclosure|cn-ir|kr-ir|dart|sec|edgar|8k|earnings|yt-ir)", re.I)
ANNOUNCE = re.compile(r"\b(announces?|announced|says|said|confirms?|confirmed|reports?|reported|unveils?|launch(?:es|ed)?|signs?|signed|completes?|"
                      r"completed|agrees? to|to acquire|acquires?|acquired|wins?|won|secures|secured|awarded|prices (?:offering|\$)|priced|raises?|raised|"
                      r"expands?|partners? with|selects?|selected|appoints?|names|guides?|withdraws?|files? for|included|inclusion)\b", re.I)


def _items(days):
    out = []
    now = common.now_kst()
    for d in range(days + 1):
        folder = common.INBOX / (now - timedelta(days=d)).strftime("%Y%m%d")
        for f in folder.glob("*.json") if folder.exists() else []:
            try:
                it = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            if isinstance(it, dict) and it.get("source_id"):
                out.append(it)
    return out


def _ts(it):
    for k in ("detected_at", "published_at"):
        try:
            dt = datetime.fromisoformat((it.get(k) or "").replace("Z", "+00:00"))
            return dt if dt.tzinfo else dt.replace(tzinfo=common.KST)
        except ValueError:
            continue
    return None


NOISE = re.compile(r",\s*[A-Z][\w.&' ]{1,25}\s+(?:reports|says)\s*$|historical prices|stock price|sign on bonus|\bjobs?\b|career|hiring|engineer\b.*\bsenior|\(f/m/d\)", re.I)


def _name_hit(title, t):
    """그 회사 이름·티커가 발표 동사보다 앞(주어 자리, 첫 60자 안)에 나오는가 — 'John Ternus says … Apple' 같은 지나가는 언급 제외.
    티커는 원 제목에서 대문자 그대로일 때만(PM·ON 같은 일반어 오탐)"""
    m = ANNOUNCE.search(title)
    if not m or NOISE.search(title):
        return False
    subj = title[:min(m.start(), 60)]
    words = re.findall(r"[a-z0-9]+", ir_press.CORP.sub(" ", ir_press.NAMES.get(t, "")).lower())
    low = re.sub(r"[^a-z0-9 ]+", " ", subj.lower())
    keys = ([words[0]] if words and len(words[0]) > 2 else []) + ([" ".join(words[:2])] if len(words) > 1 else [])
    tk = t.split(":")[-1]
    return any(re.search(r"\b" + re.escape(k) + r"\b", low) for k in keys) or re.search(r"\b" + re.escape(tk) + r"\b", subj) is not None


def _is_orig(it):
    """원문 원천이거나 source_class가 '…(1차)'인 글. '1차 확인 필요'(정책 묶음의 매체 보도)는 원문이 아니다 — IREN 건이 여기서 원문으로 잘못 셌다"""
    return bool(ORIGINAL.search(it["source_id"]) or re.search(r"1차(?! 확인)", str(it.get("source_class", ""))))


def scan(items, tmap):
    """→ [(티커, 2차 글)] 원문이 없는 회사 발표 2차 보도(회사당 가장 이른 1건)"""
    by_id = {v: k for k, v in tmap.items()}
    orig = {}
    for it in items:
        if _is_orig(it):
            for e in it.get("entities_matched") or []:
                orig.setdefault(e, []).append(_ts(it))
    out = {}
    for it in items:
        if _is_orig(it) or not ANNOUNCE.search(it.get("title") or ""):
            continue
        ts = _ts(it)
        for e in it.get("entities_matched") or []:
            t = by_id.get(e)
            if not t or not ts or not _name_hit(re.sub(r"^\[[^\]]*\]\s*", "", it["title"]), t):
                continue
            if any(o and abs((o - ts).total_seconds()) < WINDOW_H * 3600 for o in orig.get(e, [])):
                continue
            if t not in out or _ts(out[t]) > ts:
                out[t] = it
    return sorted(out.items(), key=lambda x: _ts(x[1]))


def _log(rows):
    LOG.parent.mkdir(parents=True, exist_ok=True)
    new = not LOG.exists()
    with LOG.open("a", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["checked_at", "ticker", "entity_id", "secondary_source", "secondary_at", "title", "channel", "original_found", "original_title"])
        w.writerows(rows)


def poll(env=None, days=1, dry=False):
    tmap = ir_press.targets()
    st = common.load_state(STATE, {})
    done = st.setdefault("done", {})   # 'ticker|2차 item_id' → 처리 시각
    today = common.now_kst().strftime("%Y%m%d")
    tried_today = st.setdefault("tried", {})
    if st.get("day") != today:
        st["day"], tried_today = today, {}
        st["tried"] = tried_today
    misses = [(t, it) for t, it in scan(_items(days), tmap) if f"{t}|{it['item_id']}" not in done]
    found, rows = [], []
    for t, it in misses:
        info = (common.load_state(ir_press.STATE, {}).get("feeds") or {}).get(t) or {}
        chan = (info.get("feed") or "none").split(":")[0] if info.get("feed") else "none"
        chan = "rss" if chan in ("http", "https") else chan
        got = []
        if not dry and t not in tried_today:
            tried_today[t] = common.iso(common.now_kst())
            got = ir_press.fetch_one(t, tmap[t], force_find=not info.get("feed"))
            if got is None:   # 회사 사이트 읽기 실패 — 기록·처리 표시 없이 다음 회차(10분)에 다시
                tried_today.pop(t, None)
                continue
            found += got
        rows.append([common.iso(common.now_kst()), t, tmap[t], it["source_id"], it.get("detected_at") or it.get("published_at"),
                     re.sub(r"\s+", " ", it["title"])[:160], chan, "y" if got else "n", got[0]["title"][:120] if got else ""])
        done[f"{t}|{it['item_id']}"] = common.iso(common.now_kst())
    if dry:
        for r in rows:
            print(r)
        return []
    st["done"] = dict(list(done.items())[-3000:])
    common.save_state(STATE, st)
    if rows:
        _log(rows)
    print(f"press_miss: 원문 없는 회사 발표 2차 보도 {len(rows)}건 · 원문 승격 {len(found)}건")
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    n = int(sys.argv[sys.argv.index("--days") + 1]) if "--days" in sys.argv else 1
    its = poll(days=n, dry="--dry" in sys.argv)
    if its:
        common.save_new_items(its)
