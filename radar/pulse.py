"""30분 펄스 (마스터 지시 2026-10-28 "30분마다 ① 기사 거리 원본 찾기 ② 텐배거 발굴 → 알파 레이더, 영어권·미국 주식 중심")

AI 파이낸싱(2026-10-29 마스터 지시 "AI 밸류체인 투자자라면 파이낸싱 시장 파악이 중요"): config/financing_watch.yaml 발행사의
  SEC 자금 조달 서류(424B·FWP·S-3ASR·8-K 2.03·3.02 등) + inbox의 자금 조달 제목(보도자료·공시·9개 매체 기사) — 보도 여부와 무관.
결정론 관문 — 모델(예약 작업 chiip-pulse)은 이 스크립트가 새 원본을 내놓을 때만 판단한다(CLAUDE.md '모델로 고빈도 폴링하지 않는다'의
마스터 지시 예외를 좁히는 장치). 기사가 아니라 **원본**만 모은다:
  논문     arXiv cs.AR(inbox) + cs.ET·physics.app-ph(여기서 6시간마다 직접, 기술 키워드 통과분) — Nature 계열은 robots.txt가 Claude 차단
  보도자료 PR Newswire·Business Wire·기업 뉴스룸(inbox, 영어판만)
  공시     SEC 8-K — 감시 목록은 sec_filings(inbox), 목록 밖은 여기서 EDGAR 전문검색으로 Item 1.01(중요 계약)·7.01·8.01
           × AI·반도체·데이터센터 전력 업종(SIC) × 유통주식 가치 1.5억 달러 이상 = 3자 보도자료·계약의 1차 흔적
  정부     백악관·미국 연방·주 정책 원천(inbox)
뉴스 기사(Google News·9개 매체)·리서치 블로그·중국·일본 정책 원천은 넣지 않는다.
출력: radar/pulse/YYYYMMDD_HHMM.json(git 제외) — sources(점수순)·candidates(감시 목록 밖 미국 상장 티커)·queue(알파 산정 대기)
사용: py radar/pulse.py                 # 수집·출력. 새 원본도 대기열도 없으면 '종료' 줄
      py radar/pulse.py --end            # 회차 끝(잠금 해제)
      py radar/pulse.py --enqueue <id> "<이름 (티커)>" "<이유>"   # 발굴 종목을 '알파 산정' 대기열에
"""
import json
import re
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common, rss, sec_earnings_all as sea  # noqa: E402
from pollers.press_wire import NON_EN_RE  # noqa: E402
import run_ledger  # noqa: E402

OUT = common.ROOT / "radar" / "pulse"
STATE = "pulse"
LOCK_MIN = 9           # 이전 회차가 이 시간 안에 시작돼 아직 안 끝났으면 건너뜀(회차 겹침 방지) — 5분 주기(2026-10-30 마스터 지시)에선 긴 회차가 다음 회차를 건너뛰게 하고, --end 없이 멈춘 잠금만 9분 뒤 풀린다
LAST_PEEK = []        # 마지막 peek의 원본 목록(상태를 바꾸지 않는다)
DELIVER_MAX = 10      # 한 회차에 보내는 소식 상한 — 접한 소식이 10건이면 10건 모두(2026-11-03 마스터 지시)
TOP = {"해외 법인": 6, "무역 비중": 4, "데이터센터 접속": 4, "WSJ 주요": 6, "닛케이 주요": 6, "전력 정책": 6, "SemiAnalysis": 2, "리서치 기관": 4, "발굴 채널": 5, "섹터 확장": 4, "시의성 뉴스": 6, "포지션": 1, "주가 급변": 6, "SPAC": 6, "실적": 5, "속보 판단": 10, "텔레그램": 12, "IR 질의응답": 4, "IR 자료": 6, "소비재": 6, "숏 리포트": 8, "제품 문서": 4, "신규 상장": 8, "파이낸싱": 12, "방위": 8, "원자력·위성": 6, "공시": 15, "보도자료": 15, "논문": 12, "정부": 8}   # 유형별 상한 — 공시가 많은 날 논문이 밀려나지 않게
EARNINGS_MAX = 5      # 같은 회차에 겹친 실적 발표는 유형 상한과 별개로 5건까지 넘긴다(2026-11-03 마스터 지시)
# 적극성 5배(2026-12-08 마스터 지시 "더 적극적으로 찾도록 하라. 적극성을 5배 올려라") — 회차당 발송 상한·유형별 상한·실적 상한을 5배로.
# 옛 값은 위에 그대로 두고 여기서 곱한다(되돌릴 때 AGGR = 1)
AGGR = 5
DELIVER_MAX = DELIVER_MAX * AGGR
EARNINGS_MAX = EARNINGS_MAX * AGGR
TOP = {k: v * AGGR for k, v in TOP.items()}
EARNINGS_RE = re.compile(r"earnings|quarterly results|(first|second|third|fourth|1st|2nd|3rd|4th)[- ]quarter|fiscal (year|20\d\d)|\bQ[1-4]\b|決算|業績|실적|財報|營收", re.I)
PAPER_FEEDS = {"src-arxiv-cset": "https://rss.arxiv.org/rss/cs.ET", "src-arxiv-appph": "https://rss.arxiv.org/rss/physics.app-ph"}
PAPER_EVERY_H = 6      # arXiv는 하루 한 번 갱신·robots Crawl-delay 15 — 6시간마다면 충분
DEAL_ITEMS = {"1.01": "중요 계약", "7.01": "공정공시(FD)", "8.01": "기타 중요 사건"}
# 원본 분류(소스 id 접두) — 여기 없는 소스는 넣지 않는다
CLASSES = [("WSJ 주요", ("src-wsj-main",)),   # WSJ 섹션별 주요 기사 중 종목·산업 관련(Google News 색인, 2026-11-19 마스터 지시 — Patriot 레이온 기사처럼 감시 종목명이 없는 산업 기사)
           ("닛케이 주요", ("src-nikkei-main", "src-nikkei-asia")),   # 니혼게이자이 산업·상장기업 기사(Google News 색인, 2026-11-19 마스터 지시)
           ("전력 정책", ("src-power-policy",)),   # 전력 입법·FERC·주 규제 추적 장부(radar/power_policy.py, 2026-11-20 마스터 지시)
           ("숏 리포트", ("src-short-sites", "src-company-sites")),   # 운용사 원문 사이트·대상 회사 사이트(2026-11-09 시의성 점검 — 둘 다 분류표에 없어 Pulse가 집지 않았다)
           ("포지션", ("src-cftc",)),
           ("채용 공고", ("src-semianalysis-jobs", "src-job-boards", "src-kr-foreign-hiring")),   # 해외 반도체 한국 채용(2026-11-11)
           ("블로그 단신", ("src-gamma-blog",)),   # 감마의 하드웨어정보 단신(2차 출처·루머, 2026-11-11 마스터 지시)
           ("딜 추적", ("src-deal-watch",)),   # 소문난 딜의 미국 1차 문서 흔적(시의회 녹취·주 페이지·관보·SEC, config/deal_watch.yaml, 2026-11-12 마스터 지시)
           ("신규 상장", ("src-ipo-watch",)),   # 대형 비상장사 상장 서류(S-1·S-1/A·424B4·DRS, config/ipo_watch.yaml, 2026-11-13 마스터 지시)
           ("협업 흔적", ("src-partner-trace",)),   # 협업사 공식 자료·블로그 미확인 주장의 공개 근거(2026-11-11 마스터 지시)   # src-job-boards = 협업사 공개 채용의 삼성·SK하이닉스 과제 문구(2026-11-11)
           ("관심도 가속", ("src-tickertrends",)),   # TickerTrends 소비·검색·소셜 관심 가속(유료·내부용 — 수치를 공개 산출물에 옮기지 않는다, 2026-11-12 마스터 지시)
           ("실적 일정", ("src-alphavantage",)),   # 감시 종목 실적 일정 신규·변경(Alpha Vantage, 2026-11-11 마스터 지시)   # SemiAnalysis Memory Analyst(한국) 공고(2026-11-11 마스터 지시, radar/semianalysis_jobs.py)
           ("주가 급변", ("src-price-move",)),   # 감시 종목 ±7% — 원인 사건 특정(2026-11-10 GEV·SBG 급락 원인 누락, radar/move_watch.py)   # CFTC COT 주간 극단(2026-11-09) — 배경 신호
           ("IR 질의응답", ("src-jp-ir-qa", "src-kr-ir-qa", "src-tw-hk-ir-qa", "src-cn-ir-qa", "src-ir-audio")),   # src-ir-audio = 설명회 음성 자체 전사(D등급, 2026-11-09)   # 일본 IR 질의응답 원문(2026-10-29 마스터 지시 — easyconomics에 일본 어닝콜 없음)
           ("IR 자료", ("src-jp-ir-docs", "src-kr-ir-docs", "src-tw-hk-ir-docs", "src-cn-ir-docs", "src-fiscal-ir-docs", "src-yt-ir")),   # src-yt-ir = YouTube 공식 IR 채널 결산 영상 게시(2026-11-09)   # src-fiscal-ir-docs = 유럽 등 IR 수집기 없는 종목의 PT·보도자료(Fiscal.ai IR 이벤트, 2026-11-08 AT&S)   # 일본 決算説明会資料(PT)·決算短信·補足 — 실적 보도 뒤 늦게 올라온다(2026-10-30 마스터 지시)
           ("원자력·위성", ("src-nuclear-", "src-space-", "src-nrc-aps")),   # NRC·에너지부·우주개발청 등(2026-10-31 마스터 지시, knowledge/methods/nuclear_space_lens.md)
           ("방위", ("src-defense-",)),   # 각국 국방 조달·예산·방위 기업 뉴스룸(2026-10-29 마스터 지시, config/defense.yaml)
           ("논문", ("src-arxiv-", "src-openalex")),
           ("제품 문서", ("src-product-docs",)),   # 팔로업 기업 공식 사이트 제품·기술 문서 새 글(radar/pollers/product_docs.py, 2026-12-16 마스터 지시)
           ("보도자료", ("src-prn", "src-bw", "src-ir-press", "src-newsroom-", "src-assoc-", "src-gpu-rental", "src-trendforce-pr", "src-uk-ir")),   # GPU 렌털료 변화·TrendForce 가격 보도자료(2026-11-10)
           ("공시", ("src-sec-filings", "src-sec-self", "src-sec-deals", "src-edgar-fts", "src-dart", "src-tw-revenue-surge", "src-cn-hk-disclosure", "src-edinet")),   # 대만 월매출 급증·중국·홍콩 원문 공시(2026-11-09 대만·중국 발굴 보완)   # src-dart = SK하이닉스만(2026-11-06 마스터 지시 "SK하이닉스만 켜")
           ("정부", ("src-eia", "src-whitehouse", "src-policy-us-", "src-fedreg", "src-uk-nao")),   # src-uk-nao = 영국 감사원 보고서(2026-12-11 마스터 지시 — NHS–Palantir 계약 비용 3.5배, BBC보다 약 14시간 앞)
           ("지표 발표", ("src-ppi-release", "src-cpi-release", "src-kr-exports", "src-consumer-macro"))]   # src-consumer-macro = 미·일·유럽·영국 소비 통계 새 달에 문턱 넘은 업종(radar/consumer_macro.py, 2026-11-14)   # BLS PPI 발표 직후 한두 문장(radar/ppi_release.py, 2026-11-13 마스터 지시)
NEWS_MIN = 4   # 시의성 뉴스 문턱 — 막힌 P1·P0, 미판정·P2는 주요 매체+보유·T0가 겹칠 때(하루 2~3건, 2026-11-12 분포)(p2_digest.score)
CLASS_W = {"해외 법인": 8, "무역 비중": 6, "데이터센터 접속": 6, "WSJ 주요": 7, "닛케이 주요": 7, "전력 정책": 8, "SemiAnalysis": 6, "리서치 기관": 6, "발굴 채널": 6, "지표 발표": 7, "섹터 확장": 5, "관심도 가속": 4, "딜 추적": 9, "시의성 뉴스": 5, "포지션": 3, "채용 공고": 7, "블로그 단신": 6, "협업 흔적": 6, "실적 일정": 4, "주가 급변": 8, "SPAC": 6, "실적": 9, "속보 판단": 8, "텔레그램": 2, "IR 질의응답": 6, "IR 자료": 6, "소비재": 5, "숏 리포트": 6, "제품 문서": 6, "신규 상장": 4, "파이낸싱": 4, "방위": 3, "원자력·위성": 3, "공시": 3, "보도자료": 2, "논문": 2, "정부": 1}
NS_WORD_RE = re.compile(r"contract|award|order|tranche|launch|license|permit|approval|offtake|supply agreement|HALEU|selected|backlog", re.I)
DEF_WORD_RE = re.compile(r"contract|award|order|procure|DSCA|Foreign Military|backlog|framework|Rahmenvertrag|Auftrag|commande|contrat|contrato|契約|受注", re.I)
TECH_RE = re.compile(
    r"HBM|DRAM|NAND|SRAM|memory|chiplet|hybrid bond|advanced packaging|CoWoS|interposer|substrate|EUV|lithograph|photoresist|"
    r"wafer|foundry|semiconductor|transistor|GAA|nanosheet|backside power|3D.?(IC|stack|integration)|TSV|interconnect|photonic|"
    r"co-packaged|\bCPO\b|optical (transceiver|interconnect|module)|SerDes|PCIe|\bCXL\b|NVLink|UALink|Ethernet switch|"
    r"\bGPUs?\b|\bTPU\b|\bASICs?\b|accelerator|inference|data ?cent(er|re)|power delivery|voltage regulat|\bGaN\b|\bSiC\b|"
    r"power (semiconductor|electronics|module)|liquid cool|immersion cool|transformer|power grid|gas turbine|fuel cell|"
    r"small modular reactor|\bSMR\b|superconduct|\bPCB\b|circuit board|AI (chip|server|infrastructure|factory|cluster)", re.I)
US_TICKER_RE = re.compile(r"\((?:NASDAQ|Nasdaq|NYSE|NYSE American|NYSE Arca|Cboe)\s*:\s*([A-Z][A-Z0-9.\-]{0,6})\)")
# AI 파이낸싱(마스터 지시 2026-10-29) — config/financing_watch.yaml. 보도 여부와 무관하게 모은다(기사도 9개 매체면 포함)
FIN_FORMS = {"424B2", "424B3", "424B5", "FWP", "S-3ASR", "S-3", "S-1", "F-1", "SC 13D", "SCHEDULE 13D"}
FIN_8K_ITEMS = {"1.01": "중요 계약", "2.03": "금융 채무 발생", "3.02": "미등록 증권 발행", "7.01": "공정공시", "8.01": "기타 중요 사건"}
# Chiip Consumer(마스터 지시 2026-10-30 — 비AI 급성장 소비재·게임·콘텐츠IP): config/consumer.yaml 지도 종목의 실적·업적 수정·월차(적시공시 미러·SEC·보도자료)
# + radar/consumer_attention.py의 수요 관심 급가속(IP·브랜드 위키 조회·스팀 추천) — 렌즈 knowledge/methods/consumer_lens.md
CONSUMER_EVENT_RE = re.compile(r"決算|業績|上方修正|下方修正|月次|増配|株式分割|最高益|earnings|results|guidance|quarter|outlook|raises|record", re.I)
CONSUMER_LATEST = common.ROOT / "knowledge" / "models" / "consumer" / "attention_latest.json"
TRENDS_LATEST = common.ROOT / "knowledge" / "models" / "consumer_trends" / "discovery_latest.json"   # 한국 외 소비 트렌드 발굴(radar/consumer_discovery.py, 2026-11-14)
CHANNEL_ALERTS = common.ROOT / "knowledge" / "models" / "discovery" / "channel_alerts.json"   # 발굴 채널 경보(scripts/discovery/channels.py, 2026-11-15 ADR-043)



def _spot_due(rdm):
    """현물가 보고는 종류별(dram·nand)로 due가 들어 있다 — 회차를 여는 조건에 빠져 DRAM 11-30·12-07 보고가 일주일 동안 나가지 않았다
    (2026-12-07 마스터 지적 "DRAMeXchange가 … 12월 7일에도 업데이트됐다. 그런데 왜 … 안 보내는가?")"""
    return isinstance(rdm, dict) and any(isinstance(v, dict) and k in ("dram", "nand") and v.get("due") for k, v in rdm.items())

def sector_hit(it):
    """AI 밸류체인 밖 섹터 지도 종목의 1차 사건 → 섹터 id, 아니면 None (2026-11-13 종목 범위 확대 1단계, config/sector_map.yaml pulse, ADR-025).
    감시 이름 사전(entities)·기술 키워드에 안 걸려 버려지던 보도자료·공시만 살린다. 종목은 '(NYSE: XYZ)' 표기 또는 일치한 엔티티로 잇는다"""
    try:
        sys.path.insert(0, str(common.ROOT / "scripts" / "sectors"))
        import sector_map
    except Exception:  # noqa: BLE001
        return None
    pc = sector_map.cfg().get("pulse") or {}
    title = it.get("title", "")
    keys = [(None, t) for t in US_TICKER_RE.findall(f"{title} {it.get('snippet', '')}")] + [(e, None) for e in it.get("entities_matched") or []]
    if it.get("ticker"):
        keys.append((None, it["ticker"]))
    for cid, tk in keys:
        g = sector_map.tag(cid, tk)
        if not g or sector_map.is_ai(g):
            continue
        pat = pc.get("general_events", "") + ("|" + pc["sector_events"][g] if g in (pc.get("sector_events") or {}) else "")
        if pat and re.search(pat, title, re.I):
            return g
    return None
QUEUE_BUSY = [((8, 5), (8, 45)), ((18, 5), (18, 45))]   # chiip-valuation-queue 실행 창 — 이때 펄스는 알파 산정을 건너뜀


def _fin_cfg():
    c = common.load_yaml("config/financing_watch.yaml") or {}
    c["_terms"] = re.compile(c.get("terms") or r"$^", re.I)
    c["_orgs"] = re.compile("|".join(r"\b" + re.escape(n) + r"\b" for n in c.get("org_names") or []) or r"$^", re.I)
    return c


def _allowed_publishers():
    rule = (common.load_yaml("config/alert_rules.yaml") or {}).get("telegram_filter") or {}
    return {p.lower() for p in rule.get("allowed_publishers", [])}


def is_financing(it, fin, pubs):
    """inbox 항목 중 AI 밸류체인 자금 조달 — 보도자료·공시는 그대로, 기사는 9개 매체만(국내·한국어 제외)"""
    title = it.get("title") or ""
    if it.get("source_id", "").endswith("-ko") or re.search(r"[가-힣]", title):
        return False
    if not fin["_terms"].search(title):
        return False
    if not (it.get("entities_matched") or fin["_orgs"].search(title)):
        return False
    if it.get("doc_type") == "기사":
        pub = (it.get("publisher") or (title.rsplit(" - ", 1)[1] if " - " in title else "")).strip().lower()
        return pub in pubs
    return True


def defense_hits(ents, title):
    from promote import defense_hits as hits   # 방위 지도 기업(not_titles 제외) — 판정 상향과 같은 기준
    return hits(ents, title)


def consumer_hits(ents, _c={}):
    if "ids" not in _c:
        _c["ids"] = {c["id"] for c in common.consumer_companies()}
    return [e for e in ents if e in _c["ids"]]


def class_of(source_id):
    for name, prefixes in CLASSES:
        if source_id.startswith(prefixes) and not source_id.endswith("-ko"):
            return name
    return None


def score(it, cls):
    text = f"{it.get('title', '')} {it.get('snippet', '')}"
    s = CLASS_W.get(cls, 0) + min(len(TECH_RE.findall(text)), 4)
    s += 3 if it.get("entities_matched") else 0
    s += 2 if US_TICKER_RE.search(text) else 0
    s += 2 if any(k in str(it.get("sec_items", "")) for k in ("1.01", "8.01")) else 0
    s -= 2 if re.search(r"\b10-[QK]\b|\b425\b", it.get("title", "")) else 0   # 정기 보고서·합병 서류는 기사 원본으로 약함
    return s


def relevant(it, cls):
    text = f"{it.get('title', '')} {it.get('snippet', '')}"
    if cls in ("IR 질의응답", "IR 자료"):   # 일본어·한국어 원문이 정상 — 언어 필터 예외
        return True
    if cls == "방위":   # 독·프·이·스·일 국방부 원문이 정상 — 언어 필터 예외(원천에서 조달어로 이미 거름)
        return True
    if cls == "원자력·위성":   # 정부 문서는 회사명이 없어도 인허가·계약이면 본다(원천에서 이미 거름)
        return True
    if it.get("source_id") in ("src-short-sites", "src-company-sites", "src-cftc"):   # 숏 운용사·대상 회사 원문은 원천에서 이미 좁혔다(2026-11-09)
        return True
    if it.get("source_id") in ("src-ppi-release", "src-cpi-release", "src-kr-exports", "src-consumer-macro"):   # 지표 발표 — 수집기가 새 달일 때만 한 건 넣는다(2026-11-13)
        return True
    if it.get("source_id") in ("src-tw-revenue-surge", "src-cn-hk-disclosure", "src-price-move"):   # 중문 원문·지도 밖 후보 — 수집기가 업종·중요 공시로 이미 거름(2026-11-09)
        return True
    if it.get("source_id") in ("src-semianalysis-jobs", "src-job-boards", "src-partner-trace", "src-gamma-blog", "src-kr-foreign-hiring", "src-deal-watch", "src-tickertrends", "src-ipo-watch"):   # 수집기가 메모리·한국 공고만 넣는다(2026-11-11)
        return True
    if cls == "전력 정책":   # 장부 항목 정규식으로 이미 거름(2026-11-20)
        return True
    if cls == "닛케이 주요":   # 원천이 산업·기업 어휘로 이미 거름, 일본어 원문이 정상(2026-11-19)
        return True
    if cls == "WSJ 주요":   # 원천(src-wsj-main)이 종목·산업 어휘로 이미 거름(2026-11-19)
        return True
    if cls == "제품 문서":   # 팔로업 기업 공식 사이트 원문 — 한국어 원문이 정상(삼성전기 Component Center), 원천에서 이미 좁혔다
        return True
    if cls == "SemiAnalysis":   # 원천에서 SemiAnalysis 피드만 골랐다
        return True
    if cls == "리서치 기관":   # IDC·Counterpoint·Dell'Oro·TechInsights — 영어 글만(IDC 피드엔 중·일 글이 섞인다)
        return it.get("language") in (None, "en")
    if it.get("source_id") == "src-dart":   # 한국어 공시 원문이 정상 — 언어 필터 예외(2026-11-06)
        return True
    if cls == "소비재":   # 일본 적시공시 미러·한국어 원문 포함 — 지도 종목 + 실적·업적 문구로 이미 거름
        return True
    if it.get("language") not in (None, "en") or NON_EN_RE.search(it.get("title", "")):
        return False
    if cls == "공시" or it.get("entities_matched"):
        return True
    return bool(TECH_RE.search(text))


def inbox_items(since):
    out = []
    today = common.now_kst()
    fin, pubs = _fin_cfg(), _allowed_publishers()
    for day in {today.strftime("%Y%m%d"), (today - timedelta(days=1)).strftime("%Y%m%d")}:
        folder = common.ROOT / "radar" / "inbox" / day
        if not folder.exists():
            continue
        for f in folder.glob("src-*.json"):
            try:
                it = json.loads(f.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            if (it.get("saved_at") or it.get("detected_at") or "") <= since:   # 저장 시각으로 본다 — detected_at은 수집 시작 쪽이라 회차가 먼저 지나가면 사라진다
                continue
            if str(it.get("status") or "").startswith("제외"):   # 사람이 걸러 낸 항목(2026-11-12)
                continue
            if is_financing(it, fin, pubs):
                out.append(dict(it, source_class="파이낸싱"))
                continue
            cls = "IR 질의응답" if it.get("ir_event") else class_of(it.get("source_id", ""))
            if it.get("source_id") == "src-research-feeds" and "semianalysis.com" in (it.get("url") or it.get("link") or ""):
                cls = "SemiAnalysis"   # 새 글 단신 — 의견·추정(사실 아님), 공개 요약만(마스터 지시 2026-11-16 "Pulse에 넣어라")   # 대만 法說會 공고(2026-10-30) — 중문 원문이라 언어 필터 예외
            elif it.get("source_id") == "src-research-feeds" and it.get("research_pulse"):
                cls = "리서치 기관"   # 시장조사 기관 발간 자료(마스터 지시 2026-11-28) — 기관 추정·의견, 공개 요약만
            # IR 보도자료·뉴스룸에 섞여 오는 제품 설명서·데이터시트·응용 노트·백서는 '제품 문서'로 따로 해설한다(2026-12-16 마스터 지시)
            if cls == "보도자료" and it.get("entities_matched") and is_product_doc(it):
                cls = "제품 문서"
            # 방위 지도 기업의 수주·계약 보도자료·공시(보도자료 배포처·SEC)도 방위로 모은다
            if cls in ("보도자료", "공시") and defense_hits(it.get("entities_matched") or [], it.get("title", "")) and DEF_WORD_RE.search(it.get("title", "")):
                cls = "방위"
            # 원자력·위성 지도 종목의 계약·인허가 보도자료·공시도 같이 모은다(방위와 겹치면 방위 분류)
            if cls in ("보도자료", "공시") and set(it.get("entities_matched") or []) & common.watch_theme_ids() and NS_WORD_RE.search(it.get("title", "")):
                cls = "원자력·위성"
            # 소비재 지도 종목의 실적·업적 수정·월차(일본 적시공시 미러 포함) — 기사는 제외(원문만)
            if cls in (None, "보도자료", "공시") and consumer_hits(it.get("entities_matched") or []) and CONSUMER_EVENT_RE.search(it.get("title", ""))                     and (it.get("doc_type") in ("공시", "실적", "보도자료") or "適時開示" in it.get("title", "")):
                cls = "소비재"
            if cls in ("보도자료", "공시") and not relevant(it, cls):   # AI 밖 섹터 지도 종목의 1차 사건(2026-11-13)
                g = sector_hit(it)
                if g:
                    out.append(dict(it, source_class="섹터 확장", sector=g))
                    continue
            if not cls or not relevant(it, cls):
                continue
            if cls != "채용 공고" and is_job_post(it):   # 방위 뉴스룸·IR·협회 색인에 섞인 채용 공고(2026-11-14 점검: 방위 240건 중 71건)
                continue
            out.append(dict(it, source_class=cls))
    return out


# 채용 공고 제목 — 'Mission Engineer in Sterling, Virginia, United States | … - BAE Systems', '… - RQ227923 - General Dynamics',
# '[IR] EU:SAAB-B: Head of Systems Design - Saab'. 채용 신호는 '채용 공고' 유형(전용 수집기)이 따로 본다
JOB_TITLE_RE = re.compile(
    r"\bRQ\d{5,}\b|\bR\d{6,}\b|\bREQ[-\s]?\d{4,}\b|"
    r"\bin [A-Z][\w .'-]+, [A-Z][\w .'-]+, (?:United States|USA|US|United Kingdom|UK|Germany|Sweden|Australia|Canada)\b|"
    r"^(?:\[IR\] \S+: )?(?:Senior |Sr\.? |Principal |Lead |Staff |Junior |Chief |Head of )?[\w/&,.\- ]{0,40}"
    r"\b(?:Engineer|Technician|Worker|Specialist|Integrator|Coordinator|Scientist|Operator|Administrator|Intern(?:ship)?|Planner|"
    r"Buyer|Machinist|Inspector|Mechanic|Electrician|Assembler|Recruiter|Architect|Developer|Designer|Head of [\w ]+|FSR)\b"
    r"(?:\s*[–-]\s*[\w /&]+)?\s*(?:[|–-]|\bin\b|$)", re.I)
JOB_URL_RE = re.compile(r"//(?:careers?|jobs?|recruit(?:ing)?)\.|/(?:careers?|jobs?|job-details|stellenangebote|lediga-jobb)/", re.I)
NOT_JOB_RE = re.compile(r"\b(?:contract|award|order|launch|deliver|unveil|announce|appoint|names|results|earnings|acquire|partner|selects?)\w*\b", re.I)


# 제품·기술 문서 — IR 자료실·뉴스룸이 '보도자료'로 넣는 설명서·데이터시트·응용 노트·백서·제품 소개(2026-12-16 마스터 지시
# "팔로업하는 기업의 공식 웹사이트의 세일즈 매뉴얼이나 설명서, 제품 설명서 관련 내용도 업데이트되면 해설해 텔레그램 피드로. 아니면 기사 소재로")
PRODUCT_DOC_RE = re.compile(
    r"\bmanual\b|user.?guide|data.?sheet|application note|\bapp.?note|white.?paper|product (brief|overview|guide|introduction)|"
    r"reference design|design guide|selection guide|technical (article|note|paper|brief)|tech.?blog|solution brief|\bcatalog(ue)?\b|"
    r"설명서|기술 문서|제품 소개|제품 뉴스|데이터시트|응용 노트|백서|カタログ|技術資料|アプリケーションノート|データシート", re.I)
NOT_PRODUCT_DOC_RE = re.compile(r"cookie|privacy|terms of use|code of conduct|sustainability|esg|annual report|proxy|careers?|\bjobs?\b", re.I)


def is_product_doc(it):
    t = f"{it.get('title') or ''} {it.get('url') or ''}"
    return bool(PRODUCT_DOC_RE.search(t)) and not NOT_PRODUCT_DOC_RE.search(t)


def is_job_post(it):
    """채용 공고면 True — 제목 모양·채용 주소. 계약·발표 같은 사건 단어가 있으면 기사로 본다('… names new Chief Engineer')"""
    t = (it.get("title") or "").strip()
    if NOT_JOB_RE.search(t):
        return False
    return bool(JOB_URL_RE.search(it.get("url") or "") or JOB_TITLE_RE.search(t))


def fetch_papers(st):
    """cs.ET·physics.app-ph — 6시간마다, 기술 키워드 통과 + 처음 본 것만"""
    last = st.get("paper_fetch") or ""
    if last and datetime.fromisoformat(last) > common.now_kst() - timedelta(hours=PAPER_EVERY_H):
        return []
    seen, out = set(st.get("papers_seen", [])), []
    for sid, url in PAPER_FEEDS.items():
        try:
            entries = rss.parse_feed(common.http_get(url, timeout=30))
        except Exception:
            continue
        for e in entries:
            title, desc = common.strip_tags(e["title"]), common.strip_tags(e["desc"])
            if e["link"] in seen or not TECH_RE.search(f"{title} {desc}"):
                continue
            seen.add(e["link"])
            out.append({"source_id": sid, "source_class": "논문", "url": e["link"], "title": title, "published_at": rss.to_iso(e["date"]),
                        "detected_at": common.iso(common.now_kst()), "snippet": desc[:300], "language": "en", "entities_matched": []})
        time.sleep(1)
    st["paper_fetch"] = common.iso(common.now_kst())
    st["papers_seen"] = sorted(seen)[-3000:]
    return out


def fetch_deals(st, days=2):
    """감시 목록 밖 AI·전력 업종 8-K의 1.01·7.01·8.01 — 계약·3자 발표의 1차 흔적"""
    today = common.now_kst().date()
    watch = sea.watch_tickers()
    seen, floats, out = set(st.get("deals_seen", [])), st.get("float_cache", {}), []
    for adsh, s in sea.fetch_hits(today - timedelta(days=days), today):
        items = [i for i in (s.get("items") or []) if i in DEAL_ITEMS]
        if not items or adsh in seen:
            continue
        seen.add(adsh)
        sic = (s.get("sics") or [""])[0]
        name, ticker, cik = sea.parse_name((s.get("display_names") or [""])[0])
        if not ticker or ticker.upper() in watch or not sea.relevant(sic):
            continue
        cached = floats.get(cik)
        if cached and cached[1] >= str(today - timedelta(days=30)):
            fl = cached[0]
        else:
            fl = sea.public_float(cik)
            floats[cik] = [fl, str(today)]
            time.sleep(0.15)
        if fl is not None and fl < sea.MIN_FLOAT:
            continue
        url = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{adsh.replace('-', '')}/"
        label = "·".join(f"{i} {DEAL_ITEMS[i]}" for i in items)
        out.append({"source_id": "src-sec-deals", "source_class": "공시", "url": url, "title": f"[SEC 8-K {label}] {name} ({ticker})",
                    "published_at": s.get("file_date"), "detected_at": common.iso(common.now_kst()), "language": "en",
                    "snippet": f"SIC {sic} {sea.relevant(sic)} · 유통주식 가치 {('%.1f억$' % (fl / 1e8)) if fl else '미상'}",
                    "sec_items": ",".join(items), "ticker": ticker, "entities_matched": []})
    st["deals_seen"] = sorted(seen)[-5000:]
    st["float_cache"] = floats
    return out


def fetch_financing(st, days=3):
    """발행사 SEC 제출 중 자금 조달 서류(424B·FWP·S-3ASR·8-K 2.03·3.02 등). FWP는 회사·날짜당 1건으로 묶는다"""
    from pollers import sec_filings as sec
    ua = {"User-Agent": sec._ua()}
    tickers = [t for ts in (_fin_cfg().get("issuers") or {}).values() for t in ts or []]
    since = (common.now_kst() - timedelta(days=days)).date().isoformat()
    cikst = st.setdefault("fin_ciks", {})
    seen, out, fwp_day = set(st.get("fin_seen", [])), [], set()
    for tk in tickers:
        cik = sec.cik_for(tk, cikst)
        time.sleep(0.12)
        if not cik:
            continue
        try:
            d = json.loads(common.http_get(sec.SUB.format(cik=cik), headers=ua))
        except Exception:
            continue
        time.sleep(0.12)
        r = d.get("filings", {}).get("recent", {})
        for i, form in enumerate(r.get("form", [])):
            if r["filingDate"][i] < since:
                break
            acc = r["accessionNumber"][i]
            if acc in seen:
                continue
            items = [x for x in ((r.get("items") or [""] * len(r["form"]))[i] or "").split(",") if x in FIN_8K_ITEMS]
            if not (form in FIN_FORMS or (form.startswith("8-K") and items)):
                continue
            seen.add(acc)
            if form == "FWP":
                if (tk, r["filingDate"][i]) in fwp_day:
                    continue
                fwp_day.add((tk, r["filingDate"][i]))
            if form.startswith("8-K") and set(items) <= {"7.01", "8.01"} and "2.02" in str((r.get("items") or [""])[i]):
                continue   # 실적 8-K의 부수 항목은 파이낸싱이 아니다
            label = "·".join(f"{x} {FIN_8K_ITEMS[x]}" for x in items) if items else form
            out.append({"source_id": "src-sec-financing", "source_class": "파이낸싱",
                        "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/{r['primaryDocument'][i]}",
                        "title": f"[SEC {form} {label}] {d.get('name', tk)} ({tk})", "published_at": (r.get("acceptanceDateTime") or [""] * len(r["form"]))[i] or r["filingDate"][i],
                        "detected_at": common.iso(common.now_kst()), "language": "en", "ticker": tk, "entities_matched": [],
                        "snippet": f"{form} {(r.get('primaryDocDescription') or [''] * len(r['form']))[i]} · 색인 https://www.sec.gov/Archives/edgar/data/{int(cik)}/{acc.replace('-', '')}/",
                        "sec_items": ",".join(items)})
    st["fin_seen"] = sorted(seen)[-5000:]
    return out


def _short_cfg():
    c = common.load_yaml("config/short_watch.yaml") or {}
    c["_firms"] = re.compile("|".join(r"\b" + re.escape(n) + r"\b" for n in (c.get("firms") or []) + (c.get("firm_short") or [])) or r"$^", re.I)
    c["_terms"] = re.compile(c.get("terms") or r"$^", re.I)
    return c


def fetch_shorts(st, days=2):
    """숏 리포트(2026-10-29 마스터 지시 — Culper의 Cerebras 리포트 누락 뒤): Google News 색인 제목에서 숏 운용사 이름 또는
    숏 문구 + AI 밸류체인 이름. 운용사 이름은 8개씩 묶어 묻는다(포화 방지). 국내 언론 제외, 매체 제한 없음(숏 리포트 첫 보도는 업계지가 많다)"""
    from pollers import rss as prss
    import urllib.parse
    sc, fin = _short_cfg(), _fin_cfg()
    firms = sc.get("firms") or []
    queries = [" OR ".join(f'"{n}"' for n in firms[i:i + 8]) for i in range(0, len(firms), 8)]
    queries.append('("short report" OR "short seller" OR "we are short" OR "short position") (AI OR chip OR semiconductor OR "data center" OR GPU OR power OR optical)')
    seen, out = set(st.get("shorts_seen", [])), []
    for q in queries:
        url = prss.GNEWS.format(q=urllib.parse.quote(f"({q}) when:{days}d"), hl="en-US", gl="US")
        try:
            entries = prss.parse_feed(common.http_get(url, timeout=30))
        except Exception:
            continue
        for e in entries:
            title = common.strip_tags(e["title"])
            key = re.sub(r"\W+", " ", title.rsplit(" - ", 1)[0].lower()).strip()[:90]
            if key in seen or re.search(r"[가-힣]", title):
                continue
            firm = sc["_firms"].search(title)
            short = sc["_terms"].search(title) or re.search(r"\bshort", title, re.I)
            org = fin["_orgs"].search(title)
            tk = US_TICKER_RE.search(title) or re.search(r"\((?:NASDAQ|NYSE)?:?\s*([A-Z]{2,5})\)", title)
            if not ((firm and (short or org or tk or re.search(r"alleg|report|says|shares (fall|drop|slide|sink|tumble)", title, re.I)))
                    or (short and (org or tk))):
                continue    # 운용사 이름만 걸린 다른 글(다큐·소송 기사 등)·대상 불명 숏 문구는 버린다
            seen.add(key)
            out.append({"source_id": "src-short-reports", "source_class": "숏 리포트", "url": e["link"], "title": title,
                        "published_at": prss.to_iso(e["date"]), "detected_at": common.iso(common.now_kst()), "language": "en",
                        "publisher": e.get("publisher"), "entities_matched": [],
                        "snippet": f"운용사 {firm.group(0) if firm else '미상'} · 대상 {org.group(0) if org else (tk.group(1) if tk else '미상')}"})
        time.sleep(0.5)
    st["shorts_seen"] = sorted(seen)[-3000:]
    return out


def fetch_spac(st):
    """테마가 맞은 스팩의 생애 단계 전환(마스터 지시 2026-11-04 SPAC 2단계) — radar/pollers/spac_watch.py(단계)·spac_theme.py(테마)의 결과.
    transitions.csv는 덧붙이기만 하므로 처리한 줄 수를 st["spac_idx"]에 둔다. 테마 판정 전인 줄에서 멈춰 다음 회차에 다시 본다.
    처음 켤 때는 지금까지의 줄을 '본 것'으로 친다(과거 수백 건을 한꺼번에 보내지 않게)"""
    import csv
    d = common.ROOT / "knowledge" / "models" / "spac"
    if not (d / "transitions.csv").exists():
        return []
    with (d / "transitions.csv").open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if "spac_idx" not in st:
        st["spac_idx"] = len(rows)
        return []
    themes = {}
    if (d / "themes.csv").exists():
        with (d / "themes.csv").open(encoding="utf-8", newline="") as f:
            themes = {r["cik"]: r for r in csv.DictReader(f)}
    stages = set((common.load_yaml("config/spac.yaml") or {}).get("alert_stages") or [])
    label = {"S2": "확정 계약", "S3": "등록", "S4": "주총", "S5": "종결"}
    out, i = [], st["spac_idx"]
    while i < len(rows):
        r = rows[i]
        if r["to"] in stages and r["cik"] not in themes:
            break   # 테마 판정 대기
        th = themes.get(r["cik"]) or {}
        old = (r.get("filed") or "") < (common.now_kst().date() - timedelta(days=7)).isoformat()   # 후속 추적이 늦게 찾은 옛 서류는 알리지 않는다
        if r["to"] in stages and th.get("theme") and not old:
            tk = (r["tickers"] or "").split(",")[0]
            out.append({"source_id": "src-spac", "source_class": "SPAC", "url": r["url"],
                        "title": f"[SPAC {label.get(r['to'], r['to'])}] {r['name']}" + (f" {tk}" if tk else "") + f" — {th.get('target') or '피인수 기업 미확인'} · {th['theme']}",
                        "published_at": r["filed"], "detected_at": common.iso(common.now_kst()), "language": "en", "ticker": tk, "entities_matched": [],
                        "snippet": f"{r['from'] or '신규'}→{r['to']} · {r['form']} · 테마 어휘 {th.get('terms', '')} ({th.get('hits')}회) · 거래 서류 {th.get('doc', '')}"})
        i += 1
    st["spac_idx"] = i
    return out


def fetch_new_listings(st, days=3):
    """신규 상장(424B4·S-1) 중 AI·반도체·데이터센터 전력 업종(SIC)·감시 목록 밖 — Cerebras(2026-05 상장)가 감시 목록에 없던 구멍 보완"""
    today = common.now_kst().date()
    watch = sea.watch_tickers()
    seen, out = set(st.get("ipo_seen", [])), []
    for form in ("424B4", "S-1"):
        for adsh, s in sea.fetch_hits(today - timedelta(days=days), today, max_pages=3, forms=form):
            if adsh in seen:
                continue
            seen.add(adsh)
            sic = (s.get("sics") or [""])[0]
            name, ticker, cik = sea.parse_name((s.get("display_names") or [""])[0])
            cik = cik or (s.get("ciks") or [None])[0]   # 표시명에 CIK가 없는 건 — 없으면 건너뜀(2026-11-11 TypeError)
            if not cik or not sea.relevant(sic) or (ticker and ticker.upper() in watch):
                continue
            out.append({"source_id": "src-sec-ipo", "source_class": "신규 상장",
                        "url": f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{adsh.replace('-', '')}/",
                        "title": f"[SEC {form} 신규 상장] {name}" + (f" ({ticker})" if ticker else ""), "published_at": s.get("file_date"),
                        "detected_at": common.iso(common.now_kst()), "language": "en", "ticker": ticker, "entities_matched": [],
                        "snippet": f"SIC {sic} {sea.relevant(sic)}"})
    st["ipo_seen"] = sorted(seen)[-3000:]
    return out


def is_earnings(x):
    """실적 발표 건 — 8-K 2.02 또는 제목·요약의 실적 문구"""
    return "2.02" in str(x.get("sec_items") or "") or bool(EARNINGS_RE.search(f"{x.get('title') or ''} {x.get('snippet') or ''}"))


def _sector_cap(rows, n):
    """섹터 확장 원본 — 같은 섹터 per_sector_max건까지(config/sector_map.yaml pulse)"""
    try:
        sys.path.insert(0, str(common.ROOT / "scripts" / "sectors"))
        import sector_map
        per = (sector_map.cfg().get("pulse") or {}).get("per_sector_max", 2)
    except Exception:  # noqa: BLE001
        per = 2
    out, cnt = [], {}
    for r in rows:
        if cnt.get(r.get("sector"), 0) < per:
            out.append(r)
            cnt[r.get("sector")] = cnt.get(r.get("sector"), 0) + 1
        if len(out) >= n:
            break
    return out


def select(sources):
    """유형별 상한대로 고르고, 상한에 밀린 실적 발표 건은 회차 실적 합계가 EARNINGS_MAX가 될 때까지 더한다"""
    picked = [s for c, n in TOP.items() for s in (_sector_cap([x for x in sources if x["source_class"] == c], n) if c == "섹터 확장"
                                                  else [x for x in sources if x["source_class"] == c][:n])]
    room = EARNINGS_MAX - sum(1 for s in picked if is_earnings(s))
    ids = {id(s) for s in picked}
    extra = [s for s in sources if id(s) not in ids and s["source_class"] in TOP and is_earnings(s)]
    return picked + extra[:max(room, 0)]


def earnings_universe():
    """실적 즉시 보고 대상 미국 티커 → 회사 id(2026-11-03 마스터 지시 "레이더 망 종목과 TradingView 와치리스트 종목 중 어닝이 나오면 즉시 보고").
    감시 목록·발굴 watch 테마(TradingView 동기화 테마 포함)·소비재·조용한 상승·보유·와치리스트·TradingView 심볼 표"""
    import csv
    u = dict(sea.watch_tickers())
    for e in common.edge_watch_entries():
        code = e.get("code") or ""
        if code.endswith(".US"):
            u.setdefault(code[:-3].upper(), e["id"])
    for h in (common.load_yaml("config/portfolio.yaml") or {}).get("holdings") or []:
        if h.get("status") in ("보유", "관심") and h.get("ticker"):
            u.setdefault(h["ticker"].upper(), h["id"])
    f = common.ROOT / "config" / "tradingview_symbols.csv"
    if f.exists():
        for r in csv.reader(f.read_text(encoding="utf-8").splitlines()):
            if len(r) >= 4 and r[1] in ("NASDAQ", "NYSE", "AMEX", "NYSEARCA", "NYSEAMERICAN") and r[2]:
                u.setdefault(r[2].upper(), r[3])
    return u


def fetch_earnings(st, days=1):
    """레이더·와치리스트 종목의 8-K Item 2.02(실적)를 회차마다 SEC 전문 검색으로 찾는다 — 실적은 펄스 회차에서 바로 Dean's Ticker 3단으로"""
    from pollers import sec_filings as sec
    uni = earnings_universe()
    today = common.now_kst().date()
    first = "earn_seen" not in st   # 처음 켤 때는 이미 나온 실적을 다시 보내지 않는다
    seen, out = set(st.get("earn_seen", [])), []
    for adsh, s in sea.fetch_hits(today - timedelta(days=days), today):
        if first and adsh:
            seen.add(adsh)
            continue
        if not adsh or adsh in seen or "2.02" not in (s.get("items") or []):
            continue
        hit = None
        for name in s.get("display_names") or []:
            m = sea.NAME_RE.match(name)
            if m:
                for tk in re.split(r"[ ,]+", m.group(2)):
                    if tk.upper() in uni:
                        hit = (tk.upper(), m.group(1), m.group(3))
                        break
            if hit:
                break
        if not hit:
            continue
        seen.add(adsh)
        tk, name, cik = hit
        folder = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{adsh.replace('-', '')}/"
        out.append({"source_id": "src-sec-earnings-now", "source_class": "실적", "url": folder, "title": f"[SEC 8-K 2.02 실적] {name} ({tk})",
                    "published_at": s.get("file_date"), "detected_at": common.iso(common.now_kst()), "language": "en", "ticker": tk,
                    "entities_matched": [uni[tk]], "snippet": f"8-K {','.join(s.get('items') or [])} · 실적 보도자료는 색인의 Ex.99.1", "sec_items": ",".join(s.get("items") or [])})
    try:
        out += atom_earnings(uni, seen, st)
    except Exception as exc:   # 실시간 목록이 막혀도 전문 검색 경로는 그대로 간다
        common.record_health("src-sec-earnings-atom", False, f"{type(exc).__name__}: {exc}")
    st["earn_seen"] = sorted(seen)[-3000:]
    return out


ATOM_URL = "https://www.sec.gov/cgi-bin/browse-edgar"
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
ATOM_ENTRY_RE = re.compile(r"<entry>(.*?)</entry>", re.S)


def _cik_tickers(st):
    """CIK → 티커(SEC company_tickers.json, 하루 한 번)"""
    from pollers.sec_filings import _ua
    day = common.now_kst().date().isoformat()
    if st.get("cik_tk_day") != day or not st.get("cik_tk"):
        d = json.loads(common.http_get(TICKERS_URL, {}, {"User-Agent": _ua()}, timeout=30))
        st["cik_tk"] = {str(v["cik_str"]): v["ticker"].upper() for v in d.values()}
        st["cik_tk_day"] = day
    return st["cik_tk"]


def et_to_kst(stamp):
    """SEC 접수 시각 'YYYYMMDDHHMMSS'(미국 동부) → KST ISO. 이 PC에는 tzdata가 없어 미국 서머타임(3월 둘째 일요일 ~ 11월 첫째 일요일, 02시)을 직접 센다"""
    from datetime import timezone
    t = datetime.strptime(stamp, "%Y%m%d%H%M%S")
    def nth_sunday(y, mo, n):
        d = datetime(y, mo, 1)
        return d + timedelta(days=(6 - d.weekday()) % 7 + 7 * (n - 1), hours=2)
    dst = nth_sunday(t.year, 3, 2) <= t < nth_sunday(t.year, 11, 1)
    return t.replace(tzinfo=timezone(timedelta(hours=-4 if dst else -5))).astimezone(common.KST).isoformat(timespec="minutes")


def atom_earnings(uni, seen, st):
    """실적 8-K를 EDGAR '최신 제출' Atom에서 바로 잡는다(2026-11-14 점검 — 전문 검색 색인이 늦어 KULR 3시간·FAC·KOPN·SATL 2시간 늦게 잡혔다).
    감시 티커의 8-K만 index-headers로 Item 2.02(Results of Operations)를 확인한다. published_at = SEC 접수 시각(ACCEPTANCE-DATETIME, ET)"""
    from pollers.sec_filings import _ua
    tk_of = _cik_tickers(st)
    xml = ""
    for start in (0, 100):   # 실적 몰리는 16:00~16:30 ET에는 5분에 8-K가 100건을 넘는다 — 두 쪽(200건)
        xml += common.http_get(ATOM_URL, {"action": "getcurrent", "type": "8-K", "start": start, "count": 100, "output": "atom"},
                               {"User-Agent": _ua()}, timeout=20).decode("utf-8", "replace")
    out = []
    for e in ATOM_ENTRY_RE.findall(xml):
        link = re.search(r'<link[^>]*href="([^"]+)"', e)
        m = re.search(r"\((\d{6,10})\)", e)
        if not (link and m):
            continue
        cik = m[1].lstrip("0")
        tk = tk_of.get(cik)
        a = re.search(r"/(\d{10}-\d{2}-\d{6})-index", link[1])
        if not (tk and tk in uni and a) or a[1] in seen:
            continue
        adsh = a[1]
        head = common.http_get(link[1].replace("-index.htm", "-index-headers.html"), {}, {"User-Agent": _ua()}, timeout=20).decode("latin1", "replace")
        if "Results of Operations and Financial Condition" not in head:
            seen.add(adsh)   # 실적이 아닌 8-K — 다시 열지 않는다
            continue
        seen.add(adsh)
        acc = re.search(r"ACCEPTANCE-DATETIME>(\d{14})", head)
        pub = et_to_kst(acc[1]) if acc else None
        name = re.search(r"COMPANY CONFORMED NAME:\s*(.+)", head)
        items = re.findall(r"ITEM INFORMATION:\s*(.+)", head)
        out.append({"source_id": "src-sec-earnings-now", "source_class": "실적", "url": link[1].rsplit("/", 1)[0] + "/",
                    "title": f"[SEC 8-K 2.02 실적] {(name[1].strip() if name else tk)} ({tk})", "published_at": pub,
                    "detected_at": common.iso(common.now_kst()), "language": "en", "ticker": tk, "entities_matched": [uni[tk]],
                    "snippet": "8-K · " + " · ".join(i.strip() for i in items)[:200] + " · 실적 보도자료는 색인의 Ex.99.1", "sec_items": "2.02", "via": "atom"})
        time.sleep(0.15)
    common.record_health("src-sec-earnings-atom", True)
    return out


def _sent_recent(now):
    try:
        import story_ledger
        return story_ledger.brief_list(now)
    except Exception:
        return []


def fetch_alerts(st, since=None):
    """속보 판단(2026-10-29 마스터 지시 "단순 정보 전달이 아니라 밸류 판단과 인사이트가 핵심"): 실시간 레이더가 지난 회차 이후 보낸
    P0·P1(radar/state/alerts.json) 중 아직 판단하지 않은 것 — 펄스가 인사이트 판단 틀(knowledge/methods/insight_framework.md)로 깊게 본다.
    P0 먼저, 같은 등급은 최근 순. 회차당 TOP['속보 판단']건, 나머지는 다음 회차로(판단한 것만 judged에 남는다 — 모델이 --judged로 표시)"""
    judged = set(st.get("judged", []))
    out = []
    for ref, a in common.load_state("alerts", {}).items():
        if ref in judged or a.get("level") not in ("P0", "P1"):
            continue
        if since and (a.get("sent_at") or "") <= (st.get("alerts_floor") or ""):
            continue
        out.append({"source_id": "src-alerts", "source_class": "속보 판단", "url": a.get("url"), "title": a.get("title"),
                    "published_at": a.get("published_at"), "detected_at": a.get("sent_at"), "language": "en",
                    "entities_matched": a.get("entities") or [], "snippet": f"{a.get('level')} · {a.get('what') or ''}"[:300],
                    "alert_ref": ref, "level": a.get("level"), "relay": a.get("relay")})
    out.sort(key=lambda x: (x["level"] != "P0", x["detected_at"] or ""), reverse=False)
    p0 = [x for x in out if x["level"] == "P0"]
    p1 = sorted([x for x in out if x["level"] == "P1"], key=lambda x: x["detected_at"] or "", reverse=True)
    return p0 + p1


def fetch_news(st):
    """시의성 뉴스(2026-11-12 마스터 지시 "Chiip News Digest는 제공 안 해도 된다. 시의성 있는 자료와 뉴스, 정보를 개별로 Pulse를 통해 해설하며 올려라").
    run_triage가 P2·막힌 P0/P1·미판정으로 대기열(brief_queue.jsonl)에 적은 기사 중 p2_digest 점수 NEWS_MIN 이상만 한 건씩 Pulse로.
    같은 제목 묶음은 한 번만, 국내 언론 제외. 회차당 TOP['시의성 뉴스']건 — 넘친 건 다음 회차(커서는 실은 건까지만 민다)"""
    import p2_digest as pd
    floor = st.get("news_floor") or common.iso(common.now_kst() - timedelta(hours=6))
    seen = set(st.get("news_keys") or [])
    pubs, held_ids, name_re, wl = pd._context()
    out = []
    for e in sorted(pd.load(datetime.fromisoformat(floor)), key=lambda e: e.get("at", "")):
        title = e.get("title") or ""
        k = pd._key(title)
        if not k or k in seen or pd.HANGUL.search(title):
            continue
        sc = pd.score(e, pubs, held_ids, name_re, wl)
        if sc < NEWS_MIN:
            continue
        seen.add(k)
        out.append({"source_id": "src-news-queue", "source_class": "시의성 뉴스", "url": e.get("url"), "title": title,
                    "published_at": e.get("at"), "detected_at": e.get("at"), "language": "en", "entities_matched": e.get("entities") or [],
                    "snippet": f"{e.get('level')} · 대기열 점수 {sc} · {(e.get('note') or '')[:80]}", "level": e.get("level"), "news_score": sc})
    out.sort(key=lambda x: -x["news_score"])
    keep = out[:TOP["시의성 뉴스"]]
    if keep:
        st["news_floor"] = max(x["detected_at"] for x in keep)
    elif not out:
        st["news_floor"] = common.iso(common.now_kst())
    st["news_keys"] = sorted(seen)[-3000:]
    return keep


def fetch_consumer_spikes(st):
    """수요 관심 급가속(하루 1회 갱신) — 새 관측일 때만, 상위 5건"""
    if not CONSUMER_LATEST.exists():
        return []
    d = json.loads(CONSUMER_LATEST.read_text(encoding="utf-8"))
    if (d.get("as_of") or "") <= st.get("consumer_spikes_at", ""):
        return []
    st["consumer_spikes_at"] = d.get("as_of") or ""
    out = []
    for s in (d.get("spikes") or [])[:5]:
        what = (f"위키 '{s['key'].split(':', 1)[-1]}' 7일 조회 {s.get('views7')}" if s["source"] == "wiki"
                else f"애플 앱 평점 수({s['key'].upper()} 상점) 7일 +{s.get('gain7'):,}" if s["source"] == "apple_ratings"   # 다운로드 증가의 대용(2026-11-12)
                else f"스팀 앱 {s['key']} 7일 추천 +{s.get('gain7')}")
        out.append({"source_id": "consumer-attention", "source_class": "소비재", "url": "", "title": f"{s['name']} 수요 관심 급가속 ×{s['accel']} — {what}",
                    "published_at": d.get("as_of"), "detected_at": common.iso(common.now_kst()), "snippet": "radar/consumer_attention.py", "language": "ko",
                    "entities_matched": [s["id"]], "consumer_spike": s})
    return out


def fetch_consumer_trends(st):
    """한국 외 소비 트렌드 경보(하루 1회 갱신) — 상장사에 매핑된 앱·게임 순위 진입, 위키 조회 급증, 급상승 검색. 새 관측일 때만"""
    if not TRENDS_LATEST.exists():
        return []
    d = json.loads(TRENDS_LATEST.read_text(encoding="utf-8"))
    if (d.get("as_of") or "") <= st.get("consumer_trends_at", ""):
        return []
    st["consumer_trends_at"] = d.get("as_of") or ""
    out = []
    for a in (d.get("alerts") or [])[:6]:
        tk = ((a.get("issuer") or a.get("brand") or {}).get("ticker")) or ""
        out.append({"source_id": "consumer-trends", "source_class": "소비재", "url": "", "title": f"소비 트렌드 — {a['headline']}",
                    "published_at": d.get("as_of"), "detected_at": common.iso(common.now_kst()), "snippet": "radar/consumer_discovery.py(단서 — 관심 증가는 매출이 아니다)",
                    "language": "ko", "entities_matched": [tk] if tk else [], "consumer_trend": a})
    return out


def fetch_discovery_channels(st):
    """발굴 채널 경보(마스터 지시 2026-11-15 '다양한 종목 발굴 채널', ADR-043) — 행동주의 지분 신고·위임장 대결·구루 지분·구루 겹침·공개매수·분할 등
    채널 등록부(config/discovery_channels.yaml) alert 규칙을 넘은 단서만. lead_id로 한 번만 보낸다. 처음 켤 때는 지금 목록을 '본 것'으로만 친다"""
    if not CHANNEL_ALERTS.exists():
        return []
    d = json.loads(CHANNEL_ALERTS.read_text(encoding="utf-8"))
    al = d.get("alerts") or []
    seen = set(st.get("channel_seen") or [])
    if "channel_seen" not in st:
        st["channel_seen"] = sorted({a["lead_id"] for a in al})[-2000:]
        return []
    out = []
    for a in al:
        if a["lead_id"] in seen:
            continue
        seen.add(a["lead_id"])
        tk = a.get("ticker") or ""
        out.append({"source_id": "src-discovery-channels", "source_class": "발굴 채널", "url": a.get("url") or "",
                    "title": f"[{a['channel_name']}·{a['kind_name']}] {a['name']}" + (f"({tk})" if tk else "") + f" — {a['signal']}",
                    "published_at": a["date"], "detected_at": common.iso(common.now_kst()), "language": "ko", "ticker": tk if a.get("market") == "us" else "",
                    "entities_matched": [], "snippet": f"채널 강도 {a.get('strength')} · 시장 {a.get('market')} · 발굴 단서(1차 판정, 미검증 — 채널 신호는 경쟁우위·매출이 아니다)",
                    "channel_lead": a})
    st["channel_seen"] = sorted(seen)[-2000:]
    return out


def fetch_peeringdb(st):
    """PeeringDB 의미 있는 변화(2026-11-20 마스터 지시, ADR-049) — 하이퍼스케일러·AI 클라우드의 새 시설·IX 접속, 시설 입주 네트워크 수 급증.
    radar/pollers/peeringdb.py가 쓴 changes.json에서 아직 안 보낸 것만. 원표는 싣지 않는다(공개 채널 금지)"""
    p = common.ROOT / "knowledge" / "models" / "peeringdb" / "changes.json"
    if not p.exists():
        return []
    ch = json.loads(p.read_text(encoding="utf-8"))
    key = lambda x: json.dumps(x, sort_keys=True, ensure_ascii=False)   # noqa: E731
    seen = set(st.get("peeringdb_seen") or [])
    out = []
    for x in ch:
        k = key(x)
        if k in seen:
            continue
        seen.add(k)
        if x["type"] == "fac_net_jump":
            title = f"[데이터센터 접속] {x['fac']} 입주 네트워크 {x['from']} → {x['to']}"
        else:
            title = f"[데이터센터 접속] {x['net']}({x['kind']}) 새 {'시설' if x['type'] == 'new_fac' else 'IX'} 접속 — PeeringDB {x.get('fac_id') or x.get('ix_id')}번"
        out.append({"source_id": "src-peeringdb", "source_class": "데이터센터 접속", "url": "https://www.peeringdb.com/", "title": title,
                    "published_at": x["date"], "detected_at": common.iso(common.now_kst()), "language": "ko", "ticker": "", "entities_matched": [],
                    "snippet": "PeeringDB 자가 등록 정보(1차 판정, 미검증 — 접속 등록은 용량·매출이 아니다)"})
    st["peeringdb_seen"] = sorted(seen)[-2000:]
    return out


def fetch_trade_share(st):
    """미국 수입 나라별 비중 급변(2026-11-21 마스터 지시, radar/trade_share.py) — 주목 나라 비중 전월 대비 급변·수입액 전년 대비 급변, 한 번만"""
    p = common.ROOT / "knowledge" / "models" / "consumer" / "trade_share_changes.json"
    if not p.exists():
        return []
    seen = set(st.get("trade_share_seen") or [])
    out = []
    for x in json.loads(p.read_text(encoding="utf-8")):
        k = f"{x['month']}|{x['hts']}|{x['partner']}|{x['type']}"
        if k in seen:
            continue
        seen.add(k)
        if x["type"] == "share_move":
            what = f"비중 {x['prev_share']:.1%} → {x['share']:.1%}"
        else:
            what = f"수입액 전년 대비 {x['yoy']:+.0%}(비중 {x['share']:.1%})"
        out.append({"source_id": "src-trade-share", "source_class": "무역 비중", "url": "https://www.census.gov/foreign-trade/data/",
                    "title": f"[미국 수입 비중] {x['name']} {x['partner']} {x['month']} — {what}", "published_at": x["month"] + "-01",
                    "detected_at": common.iso(common.now_kst()), "language": "ko", "ticker": "", "entities_matched": x.get("ids") or [],
                    "snippet": f"HTS {x['hts']} · ${x['usd'] / 1e6:.1f}M · 나라·품목 합계(1차 판정, 미검증 — 회사 매출이 아니고 미국 현지 생산분은 빠진다)"})
    st["trade_share_seen"] = sorted(seen)[-1000:]
    return out


def candidates(sources, watch):
    """원본에 나온 미국 상장 티커 중 감시 목록 밖 — 텐배거 발굴 재료(결정은 모델)"""
    c = {}
    for it in sources:
        tks = set(US_TICKER_RE.findall(f"{it.get('title', '')} {it.get('snippet', '')}"))
        if it.get("ticker") and it.get("source_id") in ("src-sec-deals", "src-sec-ipo"):
            tks.add(it["ticker"])
        for tk in tks:
            if tk.upper() in watch:
                continue
            c.setdefault(tk, {"ticker": tk, "id": "us-" + re.sub(r"[^a-z0-9]", "", tk.lower()), "urls": []})
            if len(c[tk]["urls"]) < 3:
                c[tk]["urls"].append(it["url"])
    return sorted(c.values(), key=lambda x: -len(x["urls"]))


def queue_busy(now):
    hm = (now.hour, now.minute)
    return any(a <= hm <= b for a, b in QUEUE_BUSY)


def alpha_queue():
    p = common.STATE / "v2_queue.json"
    q = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
    return [x for x in q if x.get("kind") == "알파 산정"]


def fetch_research_mentions(st):
    """Omdia·Gartner 발표의 언론 2차 인용(마스터 지시 2026-11-28 — radar/research_mentions.py)"""
    import research_mentions
    sub = st.setdefault("research_mentions", {})
    now = common.iso(common.now_kst())
    mark = sub.get("mark") or common.iso(common.now_kst() - timedelta(hours=2))
    out = research_mentions.scan(mark, sub, feeds="unittest" not in sys.modules)
    sub["mark"] = now
    return out[:TOP["리서치 기관"]]


def fetch_overseas_subs(st):
    """국내 전자 기업 해외 법인 소식(마스터 지시 2026-11-26 — radar/overseas_subs.py). 수집함·텔레그램·딘스티커·해외 현지 언론 RSS"""
    import overseas_subs
    sub = st.setdefault("overseas_subs", {})
    now = common.iso(common.now_kst())
    mark = sub.get("mark") or common.iso(common.now_kst() - timedelta(hours=2))
    out = overseas_subs.scan(mark, sub, feeds="unittest" not in sys.modules)
    sub["mark"] = now
    return out[:TOP["해외 법인"]]


def fetch_telegram(st):
    """공개 텔레그램 채널(마스터 지시 2026-11-01). 걸린 글은 원본으로, 나머지는 st['tg_other']에 모아 회차가 열릴 때 넘긴다"""
    from pollers import tg_channels as tg
    if "unittest" not in sys.modules:   # 시험이 실제 채널을 읽지 않게 한다
        tg.poll_if_stale()
    now = common.iso(common.now_kst())
    mark = st.get("tg_mark")
    st["tg_mark"] = now
    st.setdefault("tg_start", mark or now)
    if not mark:   # 처음 켤 때는 지금 이후 글만
        return []
    # 텔레그램 채널 글은 피드 원천이 아니다(마스터 지시 2026-12-08 "메리츠증권 텔레그램 채널을 팔로우하되 이를 정리해 텔레그램 피드로 제공하지는 마라. 다른 채널도 마찬가지다. 정보를 수집해 리포트 작성과 알파 산정에 참고하는 데만 써라").
    # 수집(radar/inbox/tg_channels/*.jsonl)은 계속하고, 리포트·알파는 데이터 허브(gather.py tg_channels)로 읽는다. Pulse 회차를 열지도, 모델에 넘기지도 않는다
    st.pop("tg_other", None)
    return []
    cfg, out, other = tg.config(), [], st.setdefault("tg_other", [])
    wrap = re.compile(cfg["skip_market_wrap"]) if cfg.get("skip_market_wrap") else None
    for r in tg.dedupe(tg.since(mark)):
        text = r["text"]
        if wrap and wrap.search(text[:300]):   # 코스피 시황은 보내지 않는다(2026-11-25 마스터 지시) — tg_other에도 넣지 않는다
            continue
        if not tg.relevant(r, cfg, TECH_RE):
            if text or r.get("image"):
                other.append({"channel": r["channel"], "at": r["at"][:16], "text": text[:100] or "[사진]", "url": r["url"], "image": r.get("image") or "", "image_files": r.get("image_files") or []})
            continue
        out.append({"source_id": f"src-tg-{r['channel']}", "source_class": "텔레그램", "url": r["url"], "title": text.split(chr(10))[0][:120], "published_at": r["at"], "detected_at": r.get("seen"),
                    "snippet": text[:600], "entities_matched": common.match_entities(text), "publisher": r["channel"], "also": r.get("also"), "forwarded_from": r.get("forwarded_from"), "link": r.get("link"),
                    "image_files": r.get("image_files") or []})   # 차트·표 사진은 수집 때 내려받은 파일을 Read로 본다(2026-11-15)
    out.sort(key=lambda x: -len(x["entities_matched"]))
    for x in out[TOP["텔레그램"]:]:   # 회차 상한을 넘은 글도 버리지 않고 목록으로 넘긴다
        other.append({"channel": x["publisher"], "at": x["published_at"][:16], "text": x["snippet"][:100], "url": x["url"]})
    st["tg_other"] = other[-150:]
    return out[:TOP["텔레그램"]]


def _earnings_unsent():
    try:
        import transcript_watch
        return transcript_watch.unsent(days=2)
    except Exception as exc:
        return [{"error": f"{type(exc).__name__}: {exc}"[:120]}]


def run(now=None, peek=False):
    """peek=True면 판정만 하고 상태·자료 파일을 건드리지 않는다(결정론 문턱, ADR-013 H2)"""
    now = now or common.now_kst()
    st = common.load_state(STATE, {})
    lock = st.get("lock")
    if lock and datetime.fromisoformat(lock) > now - timedelta(minutes=LOCK_MIN):
        return None, f"[펄스] 이전 회차 진행 중({lock[11:16]} 시작) → 종료"
    since = st.get("watermark") or common.iso(now - timedelta(hours=2))
    sources, errors = inbox_items(since), []
    if "alerts_floor" not in st:   # 처음 켤 때는 지금 이후 알림만(과거 알림 수백 건을 한꺼번에 판단하지 않게)
        st["alerts_floor"] = common.iso(now - timedelta(hours=6))
    try:
        sources += fetch_alerts(st, since)
    except Exception as exc:
        errors.append(f"속보 판단: {type(exc).__name__}")
    for key, fn in (("실적", fetch_earnings), ("텔레그램", fetch_telegram), ("논문", fetch_papers), ("공시", fetch_deals), ("파이낸싱", fetch_financing), ("숏 리포트", fetch_shorts), ("신규 상장", fetch_new_listings), ("SPAC", fetch_spac), ("소비재", fetch_consumer_spikes), ("소비 트렌드", fetch_consumer_trends), ("발굴 채널", fetch_discovery_channels), ("데이터센터 접속", fetch_peeringdb), ("무역 비중", fetch_trade_share), ("시의성 뉴스", fetch_news), ("해외 법인", fetch_overseas_subs), ("리서치 기관", fetch_research_mentions)):
        try:
            sources += fn(st)
        except Exception as exc:
            errors.append(f"{key}: {type(exc).__name__}")
    for it in sources:
        it["score"] = score(it, it["source_class"])
    try:   # 핵심 팔로우 알파 순(2026-12-07 마스터 지시 "알파가 높은 순으로 소식을 가져와") — 같은 점수 띠(0.5 단위) 안에서 알파 순위가 앞선 종목 먼저
        import core_follow
        rk = core_follow.rank()
    except Exception:
        rk = {}

    def _rank(x):
        ids = list(x.get("entities_matched") or []) + list(x.get("entity_ids") or [])
        return min((rk.get(i, 10 ** 6) for i in ids), default=10 ** 6)
    for it in sources:
        r = _rank(it)
        if r < 10 ** 6:
            it["follow_rank"] = r
    sources.sort(key=lambda x: (-round(x["score"] * 2) / 2, _rank(x), -x["score"]))
    try:   # 이미 보낸 원문(실시간 알림·이전 Pulse)은 모델에 다시 넘기지 않는다(2026-11-22 마스터 지시 "Pulse가 중복된 정보를 여러 번 …", radar/story_ledger.py).
        import story_ledger   # IR 질의응답·실적은 제 장부가 따로 있어 그대로 둔다. 속보 판단(이미 보낸 알림)도 다시 싣지 않는다(2026-11-24 마스터 지시 "Pulse로 중복된 소식을 전달하지 마라")
        sent = story_ledger.recent(now)
        sent_urls = {u for e in sent for u in e.get("urls") or []}
        # 속보 판단은 실시간 알림 자신의 주소라 알림 장부로 거르면 12시간(HOURS) 뒤에야 판단된다 — 이전 Pulse가 이미 판단·발송한 주소만 거른다
        # (2026-12-18 마스터 승인 "적용하라": 판단은 새 소식이 아니라 해석이므로 11-24 중복 금지와 부딪히지 않는다, TODO_MASTER 속보 판단 지연)
        pulse_urls = {u for e in sent if e.get("ch") == "pulse" for u in e.get("urls") or []}
        sources = [s for s in sources if s.get("source_class") in ("IR 질의응답", "실적")
                   or story_ledger.norm_url(s.get("url")) not in (pulse_urls if s.get("source_class") == "속보 판단" else sent_urls)]
    except Exception as exc:
        errors.append(f"보낸 사건 장부: {type(exc).__name__}")
    try:   # 오리지널 소스만(2026-11-24 마스터 지시 "소식은 오리지널 소스만 가져오도록 하라", radar/source_origin.py) — 재인용·요약·사본 매체 원천은 모델에 넘기지 않는다
        import source_origin as origin
        sources = [s for s in sources if not origin.is_relay(s.get("url"), s.get("title"), s.get("publisher") or origin.publisher_of(s.get("title")))]
    except Exception as exc:
        errors.append(f"원출처 판정: {type(exc).__name__}")
    import ir_ledger   # 당기 전문·Q&A는 처리 기록이 남을 때까지 다시 싣는다(2026-11-01 마스터 지시)
    if not peek:
        ir_ledger.track(sources, now)
    waiting = [dict(d["item"]) for d in ir_ledger.due(now)]
    urls = {w.get("url") for w in waiting}
    sources = waiting + [s for s in sources if s.get("url") not in urls]
    q = alpha_queue()
    busy = queue_busy(now)
    st["watermark"] = common.iso(now)
    try:   # 어닝콜 전문 신규 게재(마스터 지시 2026-10-30) — 대기 건이 있고 20분이 지났거나 정리할 전문이 남았으면 회차를 연다
        import transcript_watch
        tw = transcript_watch.due()
    except Exception as exc:
        tw = {"due": False, "error": type(exc).__name__}
    try:   # IB 콘퍼런스 일정·전사(마스터 지시 2026-12-04 "IB Conference 콜도 어닝콜처럼 텔레그램 피드로") — 일정 갱신·확인 차례·정리할 전사가 있으면 회차를 연다
        import ib_conf
        ibc = ib_conf.due()
    except Exception as exc:
        ibc = {"due": False, "error": type(exc).__name__}
    try:   # 일본 어닝콜 전사(TradingView 문서, 2026-11-02 마스터 지시)
        import jp_tv_docs
        jp = jp_tv_docs.status(now)
    except Exception as exc:
        jp = {"due": False, "error": type(exc).__name__}
    try:   # Exclusive Source 단서의 공개 근거 후보(2026-11-02 마스터 지시)
        import exclusive_leads
        ex = exclusive_leads.status(now)
    except Exception as exc:
        ex = {"due": False, "error": type(exc).__name__}
    try:   # 자동 재시도로 안 풀린 수집 채널(2026-11-02 마스터 지시)
        import self_heal
        heal = self_heal.status(now)
    except Exception as exc:
        heal = {"due": False, "error": type(exc).__name__}
    try:   # 커뮤니티 관심 급증(Quantral, 2026-11-07 마스터 지시) — 받을 종목이 있으면 회차를 연다(1시간 간격)
        import social_surge
        soc = social_surge.status(now)
    except Exception as exc:
        soc = {"due": False, "error": type(exc).__name__}
    try:   # Fiscal.ai IR 문서(PT·보도자료) — 유럽 등 회사 IR 수집기가 없는 종목(2026-11-08 마스터 지시 "AT&S 실적 발표 프레젠테이션을 가져오고 있는지")
        import fiscal_ir_docs
        fdocs = fiscal_ir_docs.status(now)
    except Exception as exc:
        fdocs = {"due": False, "error": type(exc).__name__}
    try:   # GitHub 사용량 95% 경보(2026-11-08 마스터 지시) — 월말 한 번, 모델 없이 결정론으로 보낸다
        import github_usage
        if github_usage.due(now):
            github_usage.check(now, send=True)
    except Exception as exc:
        common.record_health("github-usage", False, type(exc).__name__)
    iq = {"due": False, "moved": "chiip-industry-weekly"}   # 분기 결산 산업 리포트는 2026-11-08 마스터 지시로 Industry Indepth 작업(매일 07:00)이 연다 — Pulse는 깨우지 않는다
    try:   # 13F 시즌 기관 매입·매도 순위(2026-11-08 마스터 지시) — 마감 기준 잠정·주·확정 차례에 회차를 연다
        import thirteenf
        i13 = thirteenf.status(now)
    except Exception as exc:
        i13 = {"due": False, "error": type(exc).__name__}
    try:   # 사건 인뎁스(2026-11-08 마스터 지시 "주기가 아니라 Pulse에서 이벤트를 탐지하고 산업 전반의 큰 변화면 실행") — 결정론 후보, 판단은 모델
        sys.path.insert(0, str(common.ROOT / "scripts" / "industry"))
        import event_gate
        iev = event_gate.check(now)
    except Exception as exc:
        iev = {"due": False, "error": type(exc).__name__}
    try:   # Chiip IB Digest(2026-11-08 마스터 지시 "IB Report에 새 PDF가 올라오면 밸류가 높은 몇 개를 골라 요약해 텔레그램") — 새 PDF가 있을 때만
        import ib_digest_feed
        ibd = ib_digest_feed.status(now)
    except Exception as exc:
        ibd = {"due": False, "error": type(exc).__name__}
    try:   # 신규 발굴 스크립트 제공 확인(2026-12-13 ADR-051) — 하루 한 번, radar/daily_new.py가 확인 대기를 걸면 모델이 Fiscal.ai로 확인(2-0)
        import daily_new
        dnw = daily_new.status(now.date())
        dnw["due"] = bool(dnw.get("cov_pending")) and not dnw.get("allocated")
    except Exception as exc:
        dnw = {"due": False, "error": type(exc).__name__}
    try:   # Chiip Memory Channel Check(2026-11-18 마스터 지시 "업로드되는 모든 pdf를 모두 읽고 풀이 및 해설해 텔레그램으로") — 새 PDF가 있을 때만
        import channel_check_feed
        mcc = channel_check_feed.status(now)
    except Exception as exc:
        mcc = {"due": False, "error": type(exc).__name__}
    try:   # GPU 렌털료 주간 점검(2026-11-14 마스터 지시 — Weekly에서 이관, 매주 월요일 06:00 이후 첫 회차)
        import gpu_weekly
        gpu = gpu_weekly.status(now)
    except Exception as exc:
        gpu = {"due": False, "error": type(exc).__name__}
    try:   # LLM 토큰 가격 지수 주간(2026-11-22 마스터 지시 "Token Price Index도 수집해봐. 매주 일요일 오후 6시에 보내줘." — 일요일 18:00 이후 첫 회차)
        import token_index
        tki = token_index.status(now)
    except Exception as exc:
        tki = {"due": False, "error": type(exc).__name__}
    try:   # DRAM·NAND 현물가격 추정 그래프(2026-11-19 마스터 지시 — 평일 10~11시 첫 회차, radar/memory_spot.py)
        import memory_spot
        mspot = memory_spot.status(now)
    except Exception as exc:
        mspot = {"due": False, "error": type(exc).__name__}
    try:   # DRAM·NAND 현물가 보고(2026-11-23 마스터 지시 — radar/spot_report.py)
        import spot_report   # 2026-11-23 마스터 지시 — Badonions는 소스로 쓰지 않는다. TrendForce(위)·DRAMeXchange(아래) 두 칸 양식, DRAM·NAND 각각 새 값이 올 때마다
        rdm = spot_report.status()
        mspot = {"due": False, "superseded": "spot_report"}   # 옛 합친 현물 그래프(평일 10~11시)는 새 양식이 대신한다
    except Exception as exc:
        rdm = {"due": False, "error": type(exc).__name__}
    try:   # 시장 폭 경보(2026-11-26 마스터 지시 "경보형으로 구축" — radar/breadth.py). 미국 장 마감 뒤 첫 회차에 계산, 문턱을 새로 넘은 날만 발송
        import breadth
        brd = breadth.status(now)
    except Exception as exc:
        brd = {"error": type(exc).__name__}
    try:   # GPU 렌털비 일일 추이 그래프(2026-11-19 마스터 지시 — 매일 10~11시 첫 회차, H100·H200·B200·B300 × Nebius·CoreWeave·AWS, radar/gpu_daily.py)
        import gpu_daily
        gday = gpu_daily.status(now)
    except Exception as exc:
        gday = {"due": False, "error": type(exc).__name__}
    try:   # 마스터 요청 리포트(2026-11-15 "Pulse가 이를 수행하라. Analysis 주기에 카운트하지마라") — scripts/tenbagger/report_request.py
        sys.path.insert(0, str(common.ROOT / "scripts" / "tenbagger"))
        import report_request
        rreq = report_request.status(now)
    except Exception as exc:
        rreq = {"due": False, "error": type(exc).__name__}
    try:   # Bluesky 관심 급증(2026-12-19 마스터 승인 — radar/bluesky_view.py): 4주 기준선 대비 2배 이상이고 다른 투자자 원천과 수렴한 종목만
        import bluesky_view
        bsky = bluesky_view.surges().get("converge") or []
    except Exception as exc:
        bsky = [{"error": type(exc).__name__}]
    try:   # 소비 대시보드 즉시 갱신(2026-12-13 마스터 지시 — radar/consumer_dash.py, 공식 통계 새 달)
        import consumer_dash
        cdash = consumer_dash.status(now)
    except Exception as exc:
        cdash = {"due": False, "error": type(exc).__name__}
    try:   # 본문 확인 보류 건(2026-11-14 마스터 지시) — 빠른 길이 못 읽은 건을 모델이 WebSearch로 다른 사본을 찾아 읽는다
        import fulltext
        body_hold = fulltext.for_model()
    except Exception as exc:
        body_hold = []
        errors.append(f"본문 보류: {type(exc).__name__}")
    if not sources and not body_hold and (not q or busy) and not tw.get("due") and not ibc.get("due") and not jp.get("due") and not ex.get("due") and not heal.get("due") and not soc.get("due") and not i13.get("due") and not fdocs.get("due") and not iq.get("due") and not iev.get("due") and not ibd.get("due") and not dnw.get("due") and not gpu.get("due") and not tki.get("due") and not mspot.get("due") and not gday.get("due") and not rreq.get("due") and not cdash.get("due") and not _spot_due(rdm):
        if not peek:
            common.save_state(STATE, st)
        return None, (f"[펄스] 새 원본 없음 · 알파 산정 대기 {len(q)}{'(valuation-queue 실행 창)' if busy and q else ''}"
                      f" · 어닝콜 전문 대기 {tw.get('waiting', 0)} → 종료")
    if peek:
        global LAST_PEEK
        LAST_PEEK = sources   # 긴급 문턱(pulse_trigger urgent)이 점수·게재 시각을 본다
        return True, f"[펄스] 새 자료 {len(sources)}건 · 알파 산정 대기 {len(q)} · 어닝콜 전문 {'있음' if tw.get('due') else '없음'} → 모델 회차"
    counts = {c: sum(1 for s in sources if s["source_class"] == c) for c in TOP}
    watch = sea.watch_tickers()
    keep = ("source_id", "source_class", "score", "url", "title", "published_at", "detected_at", "snippet", "entities_matched", "sec_items", "ticker", "publisher", "alert_ref", "level", "local_text", "chars",
            "also", "forwarded_from", "link", "kind", "period", "doc_date", "local_pdf", "prev_text", "prev_url", "prev_period", "grade", "tier", "fallback", "material", "consumer_spike", "consumer_trend", "channel_lead", "relay")   # IR 자료·Q&A·소비재 필드(2026-10-30)
    keep = keep + ("fulltext",)
    picked = select(sources)
    try:   # 재색인된 옛 기사 거르기(마스터 지적 2026-11-29 — 8/30 기사가 11/28 날짜로 들어옴) — Google News 건만 같은 제목을 이전 날짜로 재검색
        import freshness
        picked, stale = freshness.drop_stale(picked, errors)
        if stale:
            errors.append("옛 기사 제외: " + "; ".join(f"{s.get('title', '')[:60]} (첫 색인 {s['stale_first_seen'][:10]})" for s in stale[:5]))
    except Exception as exc:
        errors.append(f"옛 기사 확인: {type(exc).__name__}")
    try:   # 원문 열람(마스터 지시 2026-11-13) — 실적·공시·보도자료는 본문·첨부(EX-99.1)를 읽어 숫자 문장을 붙인다. 실패면 사유·재시도
        import fulltext
        fulltext.enrich(picked, now, all_types=True)   # 보낼 수 있는 건은 유형과 무관하게 연다(2026-11-14)
    except Exception as exc:
        errors.append(f"원문 열람: {type(exc).__name__}")
    import origin   # 재인용 기사는 원보도로 바꿔 모델에 넘긴다(2026-11-02 마스터 지시)
    data = {"run_at": common.iso(now), "since": since, "counts": counts, "errors": errors,
            "sources": [{k: origin.apply(s, now).get(k) for k in keep} for s in picked],
            "sent_recent": _sent_recent(now),   # 지난 24시간 보낸 사건 — 같은 사건은 새 사실이 있을 때만 "update"로(pulse_feed 중복 관문)
            "earnings_unsent": _earnings_unsent(),   # 콜 반영 정리 파일을 쓰고 안 보낸 건(2일 안) — 이 회차에 보내고 --done(2026-12-06 세일즈포스 누락)
            "candidates": candidates(sources, watch)[:20],
            "queue": {"alpha": [{"id": x["id"], "name": x.get("name"), "reason": x.get("reason")} for x in q], "busy": busy},
            "transcripts": tw, "consumer_dash": cdash, "bluesky_surge": bsky, "ib_conf": ibc, "jp_transcripts": jp, "exclusive": ex, "repair": heal, "social": soc, "inst13f": i13, "fiscal_ir_docs": fdocs, "industry_quarter": iq, "industry_event": iev, "ib_digest": ibd, "daily_new": dnw, "channel_check": mcc, "gpu_weekly": gpu, "token_index": tki, "memory_spot": mspot, "spot_report": rdm, "breadth": brd, "gpu_daily": gday, "report_requests": rreq, "body_hold": body_hold, "tg_other": st.pop("tg_other", []), "deliver_max": DELIVER_MAX, "earnings_max": EARNINGS_MAX}
    ir_ledger.offered([s["url"] for s in data["sources"] if s.get("source_class") == ir_ledger.CLASS], now)
    if body_hold:
        fulltext.offered([h["item"]["item_id"] for h in body_hold], now)
    if ex.get("due"):
        exclusive_leads.offered(now)
    if heal.get("due"):
        self_heal.offered(now)
    if soc.get("due"):
        social_surge.offered(now)
    OUT.mkdir(parents=True, exist_ok=True)
    path = OUT / f"{now.strftime('%Y%m%d_%H%M')}.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    st["lock"] = common.iso(now)
    common.save_state(STATE, st)
    rel = path.relative_to(common.ROOT).as_posix()
    msg = (f"[펄스] 원본 {len(sources)}(" + "·".join(f"{c} {n}" for c, n in counts.items()) + f") · 후보 티커 {len(data['candidates'])}"
           f" · 알파 산정 대기 {len(q)}{'(valuation-queue 실행 창 — 이번엔 건너뜀)' if busy else ''}"
           f" · 어닝콜 전문 {'확인 차례' if tw.get('check') else '대기'} {tw.get('waiting', 0)}·정리 {tw.get('to_summarize', 0)} → {rel}" + (f" · 실패 {errors}" if errors else ""))
    return path, msg


def mark_judged(refs):
    st = common.load_state(STATE, {})
    st["judged"] = (st.get("judged", []) + [r for r in refs if r])[-3000:]
    common.save_state(STATE, st)


def end():
    st = common.load_state(STATE, {})
    st.pop("lock", None)
    common.save_state(STATE, st)


def main(argv):
    if "--end" in argv:
        end()
        print("[펄스] 회차 종료")
        return 0
    if "--judged" in argv:   # 모델이 속보 판단을 마친 알림 ref를 표시
        refs = argv[argv.index("--judged") + 1:]
        mark_judged(refs)
        print(f"[펄스] 속보 판단 완료 표시 {len(refs)}건")
        return 0
    if "--enqueue" in argv:
        i = argv.index("--enqueue")
        eid, name, reason = argv[i + 1:i + 4]
        added = sea.enqueue(eid, name, reason)
        print(f"[펄스] 알파 산정 대기열 {'추가' if added else '이미 있음'}: {eid}")
        return 0
    _, msg = run()
    print(msg)
    import os   # 문턱이 띄운 모델 회차는 via=trigger-model — 앱 예약 정지 판정(pulse_trigger.app_stalled)이 앱 회차만 센다
    via = os.environ.get("CHIIP_PULSE_VIA")
    run_ledger.record("gate", "chiip-pulse", outcome="종료" if msg.rstrip().endswith("종료") else "진행", **({"via": via} if via else {}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
