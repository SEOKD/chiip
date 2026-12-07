"""SEC 공시·실적 (BUILD_PROMPT §21.13) — 포커스 종목(미국 상장·ADR)의 새 EDGAR 제출 서류

data.sec.gov/submissions/CIK##########.json (키 불필요). 티커→CIK는 EDGAR 기업 검색으로 한 번 찾아 저장.
SEC 접속 규칙: 식별 가능한 User-Agent(SEC_USER_AGENT, .env), 초당 10회 이하.
실적 = 8-K Item 2.02(보도자료 Exhibit 99.1), 분기·연간 보고서 = 10-Q·10-K, 외국 발행사 = 6-K·20-F.
"""
import json
import time
from datetime import timedelta

from . import common, gate

SOURCE_ID = "src-sec-filings"
SUB = "https://data.sec.gov/submissions/CIK{cik:0>10}.json"
LOOKUP = "https://efts.sec.gov/LATEST/search-index"
FORMS = {"8-K", "8-K/A", "10-Q", "10-K", "6-K", "6-K/A", "20-F", "S-1", "S-1/A", "F-1", "F-1/A", "424B4", "DEF 14A", "SC 13D", "SCHEDULE 13D", "425",
         # 자금 조달(증자·전환사채·자동 일괄신고) — 2026-12-07 마스터 지적 "코어위브에 S-3ASR·예비 투자설명서 보충이 올라왔는데 왜 바로 팔로업하지 못했는가" (424B4만 있었다)
         "S-3", "S-3/A", "S-3ASR", "F-3", "F-3/A", "F-3ASR", "424B1", "424B2", "424B3", "424B5", "424B7", "FWP"}   # SCHEDULE 13D = EDGAR 새 서식명(2026-11-04 점검: SK하이닉스 13D 누락)
ITEM_LABEL = {"2.02": "실적", "1.01": "중요 계약", "1.02": "계약 해지", "2.01": "인수·처분", "2.05": "구조조정",
              "2.06": "손상", "5.02": "임원 변동", "7.01": "IR 자료", "8.01": "기타 중요 사항", "3.02": "증권 발행"}
FINANCING = {"S-3": "일괄신고", "S-3/A": "일괄신고", "S-3ASR": "자동 일괄신고", "F-3": "일괄신고", "F-3/A": "일괄신고", "F-3ASR": "자동 일괄신고",
             "424B1": "투자설명서", "424B2": "투자설명서 보충", "424B3": "투자설명서 보충", "424B5": "투자설명서 보충(증자·채권)", "424B7": "투자설명서 보충(매도 주주)", "FWP": "자유 서식 설명서"}
DOC_TYPE = {"S-1": "공시", "F-1": "공시", "424B4": "공시", "8-K": "공시", "10-Q": "실적", "10-K": "실적", "6-K": "공시", "20-F": "실적"}


def _ua():
    return common.load_env().get("SEC_USER_AGENT") or common.UA


def ticker_of(u):
    code = u.get("code") or ""
    if code.endswith(".US"):
        return code[:-3]
    return u.get("sec_ticker")  # 해외 본주 + 미국 ADR(TSMC→TSM 등)


def cik_for(ticker, state, name=None):
    """티커 → CIK. 티커 검색이 비면(예: GEV — 0건) 회사명으로 다시 찾고 티커 일치를 확인한다(2026-10-28 GEV 누락 수정).
    실패(None)는 하루 뒤 다시 시도한다"""
    ciks = state.setdefault("ciks", {})
    tried = state.setdefault("cik_miss", {})
    if ciks.get(ticker):
        return ciks[ticker]
    today = common.now_kst().date().isoformat()
    if tried.get(ticker) == today:
        return None
    cik = None
    for q in [ticker] + ([name] if name else []):
        data = json.loads(common.http_get(LOOKUP, {"keysTyped": q}, {"User-Agent": _ua()}))
        for h in data.get("hits", {}).get("hits", []):
            if ticker.upper() in str(h["_source"].get("tickers", "")).upper().split(", "):
                cik = h["_id"]
                break
        if cik:
            break
    if cik:
        ciks[ticker] = cik
        tried.pop(ticker, None)
    else:
        tried[ticker] = today
    return cik


def poll(env=None, days=3):
    focus, _ = gate.focus_state()
    uni = list((common.load_yaml("config/valuation.yaml") or {}).get("universe", []))
    uni += (common.load_yaml("config/earnings_watch.yaml") or {}).get("extra") or []   # 어닝 감시 확장 종목도(2026-10-28 GEV 누락 수정)
    have = {str(u.get("code", "")).upper() for u in uni}
    uni += [u for u in common.edge_watch_entries() if u["code"].upper() not in have]   # 조용한 매집형 상승 watch·마스터 지정 관측(2026-10-29 Nova 등)
    always = (common.load_yaml("config/sec_always.yaml") or {}).get("always") or []   # 상시 감시 — 포커스 관문 예외(2026-11-10 앤트로픽 S-1/A 누락)
    have = {str(u.get("code", "")).upper() for u in uni}
    uni = [dict(u, always=True) for u in always] + [u for u in uni if str(u.get("code", "")).upper() not in {str(a.get("code", "")).upper() for a in always}]
    watch = gate.watch_ids()
    state = common.load_state("sec_filings", {})
    since = (common.now_kst() - timedelta(days=days)).date().isoformat()
    items = []
    for u in uni:
        if focus is not None and u["id"] not in focus and u["id"] not in watch and not u.get("always"):
            continue
        tk = ticker_of(u)
        if not tk:
            continue
        cik = u.get("cik") or cik_for(tk, state, (u.get("aliases") or [u.get("name")])[0])
        time.sleep(0.15)
        if not cik:
            continue
        d = json.loads(common.http_get(SUB.format(cik=cik), headers={"User-Agent": _ua()}))
        time.sleep(0.15)
        r = d.get("filings", {}).get("recent", {})
        for i, form in enumerate(r.get("form", [])):
            if r["filingDate"][i] < since:
                break
            if form not in FORMS:
                continue
            items_s = r.get("items", [""] * len(r["form"]))[i] or ""
            labels = [ITEM_LABEL[x] for x in items_s.split(",") if x in ITEM_LABEL]
            if form.startswith("8-K") and not labels:
                continue  # 항목 없는 8-K(규정 공시 등)는 건너뜀
            acc = r["accessionNumber"][i]
            url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{r['primaryDocument'][i]}"
            tag = "·".join(labels) if labels else (f"{FINANCING[form]} — 자금 조달" if form in FINANCING else form)
            items.append(common.make_item(
                SOURCE_ID, acc, url, f"[SEC {form} {tag}] {d.get('name', u['name'])}",
                r.get("acceptanceDateTime", [""] * len(r["form"]))[i] or r["filingDate"][i],
                "실적" if "실적" in labels else DOC_TYPE.get(form.split("/")[0], "공시"), "en",
                f"{u['name']} {form} {items_s} {r.get('primaryDocDescription', [''] * len(r['form']))[i]}",
                extra={"entities_matched": [u["id"]], "report_nm": form, "sec_items": items_s, "tier": "글로벌", "sec_always": bool(u.get("always"))}))
    try:
        items += poll_expanded({str(ticker_of(u) or "").upper() for u in uni})
    except Exception as exc:
        print("확장 감시 8-K 건너뜀:", type(exc).__name__, exc)
    common.save_state("sec_filings", state)
    return items


def poll_expanded(covered, days=1):
    """확장 감시 종목(글로벌 명부·산업 리포트 팔로우 등 gate.watch_ids)의 중요 8-K — 종목마다 제출 목록을 부르지 않고
    EDGAR 전문검색으로 최근 8-K 전체를 한 번에 받아 거른다(2026-12-07 마스터 지적 "테슬라가 스페이스X와의 합병 논의가 최종 결렬됐다는 공시가 나왔는데
    왜 즉각 가져오지 못하나?" — us-tsla는 감시 목록에 있었지만 이 수집기는 valuation·earnings_watch 종목만 돌았다).
    covered = 위 본 루프가 이미 본 티커. 항목 없는 8-K는 건너뛴다. 실적(2.02)도 함께 낸다."""
    from . import sec_earnings_all as A
    watch = gate.watch_ids()
    today = common.now_kst().date()
    out = []
    for adsh, s in A.fetch_hits(today - timedelta(days=days), today, max_pages=6) + A.fetch_hits(today - timedelta(days=days), today, max_pages=3, forms="S-3ASR,S-3,F-3ASR,424B5,424B2,424B7"):
        name, tk, cik = A.parse_name((s.get("display_names") or [""])[0])
        if not tk or tk.upper() in covered:
            continue
        eid = "us-" + "".join(ch for ch in tk.lower() if ch.isalnum())
        if eid not in watch:
            continue
        its = s.get("items") or []
        labels = [ITEM_LABEL[x] for x in its if x in ITEM_LABEL]
        fm = str((s.get("root_forms") or s.get("forms") or [""])[0] if isinstance(s.get("root_forms") or s.get("forms"), list) else s.get("form") or "")
        if not labels and fm in FINANCING:
            labels = [f"{FINANCING[fm]} — 자금 조달"]
        if not labels:
            continue
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{adsh.replace('-', '')}/" + str(s.get("_id", "").split(":", 1)[-1] if ":" in str(s.get("_id", "")) else "")
        form = (s.get("root_forms") or s.get("forms") or ["8-K"])[0] if isinstance(s.get("root_forms") or s.get("forms"), list) else "8-K"
        out.append(common.make_item(
            SOURCE_ID, adsh, url, f"[SEC {form} {'·'.join(labels)}] {name}",
            s.get("file_date") or today.isoformat(), "실적" if "실적" in labels else "공시", "en",
            f"{name} {form} {','.join(its)}",
            extra={"entities_matched": [eid], "report_nm": form, "sec_items": ",".join(its), "tier": "글로벌", "sec_expanded": True}))
    return out


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    its = poll(days=int(sys.argv[1]) if len(sys.argv) > 1 else 3)
    print(f"SEC 공시 {len(its)}건")
    for it in its[:20]:
        print("-", it["published_at"][:16], it["title"], it["url"])
