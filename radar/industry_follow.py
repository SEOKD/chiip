"""산업 리포트 종목 실적 팔로우 (마스터 지시 2026-12-06 "산업 리포트로 다룬 섹터에 있는 종목은 실적이 나오면 적극적으로 다뤄라.
예를 들어 PQC 리포트를 적었으면 Thales, IBM, Arqit, BTQ, SEALSQ 등 종목은 앞으로 실적을 계속 팔로우하라")

Industry Report datapack(knowledge/models/industries/{weekly,quarterly,events}/*/datapack.json)의
coverage·value_chain.who·segments.name에 나온 회사명을 종목 id로 바꿔 knowledge/models/industries/follow.json에 쌓는다.
- 이름 → id: ① 실체 사전(common.match_entities) ② 글로벌 명부(knowledge/models/universe/global.csv) 영문·현지명 일치
  ③ config/industry_follow.yaml names(수동 대응) — 못 찾은 이름은 unresolved로 남긴다(빈칸을 추정으로 채우지 않는다).
- '(비상장)' 표시 이름·기관(NIST 등)은 명부에 없으니 자연히 빠진다.
- 기한 없음: 한 번 다룬 섹터의 종목은 계속 팔로우한다. 빼려면 config/industry_follow.yaml exclude.
쓰임: radar/pollers/gate.extra_focus()가 이 id들을 더한다 → 레이더 추적 + 실적·전문 정리 tier 1(Dean's Ticker 3단, transcript_watch).
사용: py radar/industry_follow.py            # 다시 만들고 요약 출력
      py radar/industry_follow.py --unresolved
"""
import csv
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

IND = common.ROOT / "knowledge" / "models" / "industries"
OUT = IND / "follow.json"
GLOBAL = common.ROOT / "knowledge" / "models" / "universe" / "global.csv"
CFG = "config/industry_follow.yaml"
SKIP = re.compile(r"비상장|무료|\bNIST\b|\bIETF\b|표준|프로그램|정부|망 운영$")
SUFFIX = re.compile(r"\b(inc|corp|corporation|co|ltd|plc|sa|ag|nv|se|holdings?|group|technologies|technology|the)\b\.?", re.I)


def _norm(s):
    return re.sub(r"[^0-9a-z가-힣ぁ-んァ-ン一-龥]", "", SUFFIX.sub("", str(s or "").lower()))


def names_in(dp):
    """datapack에서 회사명 후보"""
    out = [c.get("name") for c in dp.get("coverage") or []]
    for v in dp.get("value_chain") or []:
        out += re.split(r"[,，、·]\s*", str(v.get("who") or ""))
    for s in dp.get("segments") or []:
        tail = str(s.get("name") or "").split("—")[-1] if "—" in str(s.get("name") or "") else ""
        out += re.split(r"[,，、·]\s*", tail)
    res = []
    for n in out:
        n = str(n or "").strip()
        if n and not SKIP.search(n) and n not in res:
            res.append(n)
    return res


_G = None


def _global():
    global _G
    if _G is None:
        _G = {}
        if GLOBAL.exists():
            with GLOBAL.open(encoding="utf-8", newline="") as f:
                for r in csv.DictReader(f):
                    for k in (r.get("name"), r.get("name_local")):
                        k = _norm(k)
                        if len(k) >= 3:
                            _G.setdefault(k, r["id"])
    return _G


def resolve(name, manual=None):
    manual = manual or {}
    if name in manual:
        v = manual[name]
        return [v] if isinstance(v, str) else list(v or [])
    parts = [name] + re.findall(r"\(([^)]*)\)", name) + [re.sub(r"\(.*?\)", "", name).strip()]
    for p in parts:
        p = re.sub(r"\s*\(.*?\)", "", p).strip() if p != name else p
        if not p:
            continue
        hits = common.match_entities(p)
        if hits:
            return hits
    g = _global()
    for p in parts:
        k = _norm(re.sub(r"\(.*?\)", "", p))
        if len(k) >= 3 and k in g:
            return [g[k]]
    return []


def build():
    cfg = common.load_yaml(CFG) or {}
    manual, exclude = cfg.get("names") or {}, set(cfg.get("exclude") or [])
    ids, unresolved = {}, {}
    for f in sorted(IND.glob("*/*/datapack.json")):
        try:
            dp = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        rep = f.parent.relative_to(IND).as_posix()
        for n in names_in(dp):
            hit = [i for i in resolve(n, manual) if i not in exclude]
            if not hit:
                unresolved.setdefault(n, rep)
            for i in hit:
                e = ids.setdefault(i, {"name": n, "reports": []})
                if rep not in e["reports"]:
                    e["reports"].append(rep)
    for rep, extra in (cfg.get("extra") or {}).items():   # 리포트 본문엔 있으나 datapack 이름에 없는 종목(마스터 예시 IBM 등)
        for i in extra or []:
            e = ids.setdefault(i, {"name": i, "reports": []})
            if rep not in e["reports"]:
                e["reports"].append(rep)
    doc = {"as_of": common.iso(common.now_kst()), "ids": ids, "unresolved": unresolved}
    OUT.write_text(json.dumps(doc, ensure_ascii=False, indent=1), encoding="utf-8")
    return doc


def follow_ids():
    """팔로우 id 집합 — 읽기만 한다(만들기는 1~2분 걸려 수집 관문에서 하지 않는다. run_hourly가 datapack이 새로우면 다시 만든다)"""
    try:
        return set(json.loads(OUT.read_text(encoding="utf-8")).get("ids") or {})
    except (OSError, ValueError):
        return set()


def run():
    """run_hourly 작업 — datapack이 follow.json보다 새로우면 다시 만든다. (요약, 새 레이더 항목 없음)"""
    newest = max((f.stat().st_mtime for f in IND.glob("*/*/datapack.json")), default=0)
    if OUT.exists() and OUT.stat().st_mtime >= newest:
        return ("그대로", 0)
    d = build()
    return (f"팔로우 {len(d['ids'])}종목", 0)


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    d = build()
    if "--unresolved" in argv:
        for n, r in d["unresolved"].items():
            print(f"{n}\t{r}")
        return 0
    print(f"팔로우 {len(d['ids'])}종목 · 미대응 이름 {len(d['unresolved'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
