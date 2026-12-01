"""Chiip 글로벌 전 종목 명부 (마스터 지시 2026-12-01 "감시 목록에 제한을 두지 말라. TradingView에 있는 종목을 Chiip의 종목 발굴에
넣는 구조를 없애라. Chiip의 종목 발굴은 글로벌 주식 종목 전체를 보도록 하라. 그리고 Chiip이 TradingView Watchlist에만 넣도록 하라").

공식 상장 목록(robots·약관 확인된 것만)으로 전 종목을 모은다 — 주 1회(run_hourly 10080분).
  미국  SEC company_tickers_exchange.json(티커·CIK·이름·거래소, 식별 UA) — Nasdaq·NYSE·NYSE American·Cboe(OTC는 뺀다)
  일본  JPX 上場銘柄一覧 data_j.xlsx(robots 전체 허용) — 내국 주식(プライム·スタンダード·グロース)만, ETF·REIT 제외
  대만  TWSE OpenAPI t187ap03_L(상장)·TPEx mopsfin_t187ap03_O(상장 OTC) — 회사 기본 자료
  한국  OpenDART corpCode.xml(키 필요) — 종목코드가 있는 회사
  유럽·중국·홍콩: 무료 공식 전 종목 목록 없음(HKEX 약관 금지) — 기존 감시 목록·Fiscal.ai·easyconomics 스크리너가 보완한다.
id는 기존 엔티티와 종목코드로 맞춘다(notify._tickers) — 없으면 us-<티커>·jp-<코드>·tw-<코드>·kr-<코드>.
출력: knowledge/models/universe/global.csv(id, market, code, exchange, name, name_local) — 회사 이름·코드뿐인 공개 목록이라 커밋한다.
사용: py scripts/discovery/universe.py           # 다시 만들기
      py scripts/discovery/universe.py --stats   # 시장별 개수
"""
import csv
import io
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "radar"))
from pollers import common, sec_filings  # noqa: E402

OUT = ROOT / "knowledge" / "models" / "universe" / "global.csv"
COLS = ["id", "market", "code", "exchange", "name", "name_local"]
SEC = "https://www.sec.gov/files/company_tickers_exchange.json"
JPX = "https://www.jpx.co.jp/markets/statistics-equities/misc/tvdivq0000001vg2-att/data_j.xlsx"
TWSE = "https://openapi.twse.com.tw/v1/opendata/t187ap03_L"
TPEX = "https://www.tpex.org.tw/openapi/v1/mopsfin_t187ap03_O"
DART = "https://opendart.fss.or.kr/api/corpCode.xml"
US_EX = {"Nasdaq": "NASDAQ", "NYSE": "NYSE", "NYSE American": "AMEX", "NYSE Arca": "AMEX", "CBOE": "CBOE", "Cboe": "CBOE"}
JP_MKT = re.compile(r"プライム|スタンダード|グロース")


def us():
    d = json.loads(common.http_get(SEC, headers={"User-Agent": sec_filings._ua()}, timeout=60))
    f = d["fields"]
    out = []
    for row in d["data"]:
        r = dict(zip(f, row))
        ex = US_EX.get(r.get("exchange") or "")
        if ex and r.get("ticker"):
            out.append({"market": "us", "code": r["ticker"].upper(), "exchange": ex, "name": r["name"], "name_local": ""})
    return out


def _xlsx_rows(raw):
    """표준 라이브러리로 xlsx 첫 시트 읽기(새 패키지 없이)"""
    z = zipfile.ZipFile(io.BytesIO(raw))
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns):
            shared.append("".join(t.text or "" for t in si.iter("{%s}t" % ns["m"])))
    sheet = sorted(n for n in z.namelist() if n.startswith("xl/worksheets/sheet"))[0]
    for row in ET.fromstring(z.read(sheet)).iter("{%s}row" % ns["m"]):
        vals = {}
        for c in row.findall("m:c", ns):
            col = re.match(r"[A-Z]+", c.get("r")).group(0)
            v = c.find("m:v", ns)
            t = c.find("m:is/m:t", ns)
            s = shared[int(v.text)] if c.get("t") == "s" and v is not None else (t.text if t is not None else (v.text if v is not None else ""))
            vals[col] = s
        yield vals


def jp():
    rows = list(_xlsx_rows(common.http_get(JPX, timeout=60)))
    out = []
    for r in rows[1:]:   # 日付, コード, 銘柄名, 市場・商品区分, 33業種コード, ...
        code, name, mkt = (r.get("B") or "").strip(), (r.get("C") or "").strip(), r.get("D") or ""
        if code and JP_MKT.search(mkt) and "内国株式" in mkt:
            out.append({"market": "jp", "code": code.split(".")[0], "exchange": "TSE", "name": "", "name_local": name})
    return out


def tw():
    out = []
    for url, ex, kc, kn, ke in ((TWSE, "TWSE", "公司代號", "公司簡稱", "英文簡稱"), (TPEX, "TPEX", "SecuritiesCompanyCode", "CompanyAbbreviation", "Symbol")):
        for r in json.loads(common.http_get(url, timeout=60)):
            code = str(r.get(kc) or "").strip()
            if code:
                out.append({"market": "tw", "code": code, "exchange": ex, "name": str(r.get(ke) or "").strip(), "name_local": str(r.get(kn) or "").strip()})
    return out


def kr():
    key = common.load_env().get("DART_API_KEY") or common.load_env().get("OPENDART_API_KEY")
    if not key:
        print("[명부] 한국: DART 키 없음 — 건너뜀")
        return []
    raw = common.http_get(DART, {"crtfc_key": key}, timeout=90)
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        xml = z.read(z.namelist()[0])
    out = []
    for el in ET.fromstring(xml).iter("list"):
        stock = (el.findtext("stock_code") or "").strip()
        if stock:
            out.append({"market": "kr", "code": stock, "exchange": "KRX", "name": (el.findtext("corp_eng_name") or "").strip(), "name_local": (el.findtext("corp_name") or "").strip()})
    return out


def _known():
    """기존 엔티티 (시장, 코드) → id — 같은 회사에 새 id를 만들지 않는다"""
    import notify
    out = {}
    for eid, (name, code) in notify._tickers().items():
        if not code or not eid:
            continue
        c = str(code).upper().split(".")[0]
        m = "us" if eid.startswith("us-") or re.fullmatch(r"[A-Z][A-Z.\-]{0,5}", c) else "kr" if re.fullmatch(r"\d{6}", c) else "jp" if re.fullmatch(r"\d{3}[0-9A-Z]", c) else "tw" if re.fullmatch(r"\d{4,6}", c) else ""
        out.setdefault((m, c), eid)
    return out


def build():
    known, rows, errs = _known(), [], []
    for name, fn in (("미국", us), ("일본", jp), ("대만", tw), ("한국", kr)):
        try:
            got = fn()
            rows += got
            print(f"[명부] {name} {len(got)}")
        except Exception as exc:
            errs.append(f"{name} {type(exc).__name__}")
            print(f"[명부] {name} 실패 {type(exc).__name__}: {exc}"[:200])
    if not rows:
        raise SystemExit("[명부] 전부 실패 — 이전 명부를 그대로 둔다")
    old = {(r["market"], r["code"]) for r in read()}   # 한 시장이 실패하면 그 시장의 이전 행을 살린다
    failed = {m for m, n in (("us", "미국"), ("jp", "일본"), ("tw", "대만"), ("kr", "한국")) if any(e.startswith(n) for e in errs)}
    keep = [r for r in read() if r["market"] in failed]
    seen, out = set(), []
    for r in rows + keep:
        k = (r["market"], r["code"].upper())
        if k in seen:
            continue
        seen.add(k)
        r["id"] = r.get("id") or known.get(k) or f"{r['market']}-{re.sub(r'[^a-z0-9]', '', r['code'].lower())}"
        out.append(r)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with OUT.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(sorted(out, key=lambda r: (r["market"], r["code"])))
    return len(out), errs, len(old)


def read():
    if not OUT.exists():
        return []
    with OUT.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def run():
    """run_hourly용(주 1회)"""
    n, errs, old = build()
    common.record_health("src-global-universe", not errs, "; ".join(errs) or None)
    return f"글로벌 명부 {n}종목(이전 {old})" + (f" · 실패 {', '.join(errs)}" if errs else "")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if sys.argv[1:2] == ["--stats"]:
        from collections import Counter
        print(Counter(r["market"] for r in read()))
    else:
        print(run())
