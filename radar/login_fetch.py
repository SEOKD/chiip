"""로그인이 필요한 IR 전사 사이트를 마스터 본인 세션으로 읽는다 (마스터 지시 2026-12-13 "… 내 구글 아이디 로그인해 자동 접근하는 시스템을 갖춰라.
애니칼라뿐 아니라 일본 상장종목 중에서 이런 접근을 요구하는 곳은 모두 같은 방식을 적용하라", config/login_sites.yaml)

원칙
  - 로그인은 마스터가 직접 한다(구글 계정·비밀번호를 에이전트가 입력하지 않는다). 마스터가 브라우저에서 로그인한 뒤 세션 쿠키 값을
    `py radar/login_fetch.py --set logmi`로 넣는다(입력은 화면에 보이지 않고 저장소 밖 D:\\local-only\\secrets\\cookies\\logmi.txt에만 저장).
  - 요청마다 쿠키 상자(MozillaCookieJar)를 쓰고 서버가 새 쿠키를 주면 그대로 저장한다(세션 갱신).
  - 쿠키가 있는데도 잠긴 구간이 보이면 세션 만료 — 상태에 남기고 개인 텔레그램으로 하루 한 번 "다시 로그인" 알림.
  - robots.txt·약관은 config/login_sites.yaml에 확인 기록. 원문은 git 제외 폴더에만(호출하는 수집기 몫).
사용: py radar/login_fetch.py --set logmi          # 세션 쿠키 입력(마스터)
      py radar/login_fetch.py --check logmi        # 시험 글이 열리는지(로그인·잠김 여부만 출력, 쿠키 값은 출력하지 않는다)
      py radar/login_fetch.py --status
"""
import getpass
import http.cookiejar
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pollers import common  # noqa: E402

JARS = common.LOCAL_ONLY / "secrets" / "cookies"
STATE = "login_sites"
_LAST = {}


def sites():
    return (common.load_yaml("config/login_sites.yaml") or {}).get("sites") or {}


def site_of(url):
    host = urllib.parse.urlparse(url).netloc.lower()
    return next((k for k, s in sites().items() if host == s["host"] or host.endswith("." + s["host"])), None)


def jar_path(site):
    return JARS / f"{site}.txt"


def load_jar(site):
    j = http.cookiejar.MozillaCookieJar(str(jar_path(site)))
    if jar_path(site).exists():
        try:
            j.load(ignore_discard=True, ignore_expires=True)
        except (OSError, http.cookiejar.LoadError):
            pass
    return j


def has_session(site, j=None):
    j = j if j is not None else load_jar(site)
    names = set(sites()[site].get("cookie_names") or [])
    return any(c.name in names and c.value for c in j)


def set_cookie(site, value, j=None):
    """세션 쿠키 저장 — 값은 출력·로그에 쓰지 않는다. 'name=value; …' 꼴이면 그대로 여러 개"""
    s = sites()[site]
    j = j if j is not None else load_jar(site)
    pairs = [p.strip().split("=", 1) for p in value.split(";") if "=" in p] if "=" in value else [[s["cookie_names"][0], value.strip()]]
    for name, val in pairs:
        c = http.cookiejar.Cookie(0, name.strip(), val.strip(), None, False, s["host"], True, False, "/", True, True,
                                  int(time.time()) + 365 * 86400, False, None, None, {})
        j.set_cookie(c)
    JARS.mkdir(parents=True, exist_ok=True)
    j.save(ignore_discard=True, ignore_expires=True)
    st = common.load_state(STATE, {})
    st.setdefault(site, {}).update({"set_at": common.iso(common.now_kst()), "expired_at": None})
    common.save_state(STATE, st)


def _alert(site, why):
    st = common.load_state(STATE, {})
    s = st.setdefault(site, {})
    today = common.now_kst().date().isoformat()
    s["expired_at"] = s.get("expired_at") or common.iso(common.now_kst())
    if s.get("alerted") == today:
        common.save_state(STATE, st)
        return
    s["alerted"] = today
    common.save_state(STATE, st)
    try:
        import notify
        nm = sites()[site]["name"]
        notify.send(f"[Chiip 로그인 필요] {nm} — {why}. 브라우저에서 {sites()[site]['login_url']} 에 로그인한 뒤 PowerShell에서 "
                    f"py radar/login_fetch.py --set {site} 로 세션 쿠키를 다시 넣어 주세요(그전까지 잠긴 구간은 요지 없이 '미수집'으로 남깁니다).", "P2")
    except Exception:
        pass


def get(url, timeout=30):
    """→ (html, info{site, session, locked, logged_in}). 등록 사이트가 아니면 쿠키 없이 받는다"""
    site = site_of(url)
    s = sites().get(site) or {}
    j = load_jar(site) if site else http.cookiejar.CookieJar()
    gap = float(s.get("delay_s", 1.0))
    if site and time.time() - _LAST.get(site, 0) < gap:
        time.sleep(gap - (time.time() - _LAST.get(site, 0)))
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(j))
    req = urllib.request.Request(url, headers={"User-Agent": common.UA, "Accept-Language": "ja"})
    with op.open(req, timeout=timeout) as r:
        raw = r.read()
    if site:
        _LAST[site] = time.time()
    html = raw.decode("utf-8", "ignore")
    sess = bool(site) and has_session(site, j)
    locked = bool(s.get("locked_re")) and bool(re.search(s["locked_re"], html))
    logged = bool(s.get("logged_in_re")) and bool(re.search(s["logged_in_re"], html, re.I))
    if site and sess:
        try:
            j.save(ignore_discard=True, ignore_expires=True)   # 서버가 준 새 세션 값을 남긴다
        except OSError:
            pass
        if locked and not logged:
            _alert(site, "세션이 만료됐거나 로그인되지 않은 쿠키")
        else:
            st = common.load_state(STATE, {})
            st.setdefault(site, {}).update({"ok_at": common.iso(common.now_kst()), "expired_at": None})
            common.save_state(STATE, st)
    return html, {"site": site, "session": sess, "locked": locked, "logged_in": logged}


def status():
    st = common.load_state(STATE, {})
    return {k: {"세션": has_session(k), **{x: st.get(k, {}).get(x) for x in ("set_at", "ok_at", "expired_at")}} for k in sites()}


def main(argv):
    sys.stdout.reconfigure(encoding="utf-8")
    if argv[:1] == ["--set"] and len(argv) > 1:
        site = argv[1]
        print(f"{sites()[site]['name']}: 브라우저에서 로그인한 뒤 개발자 도구(F12) → Application → Cookies → https://{sites()[site]['host']} 의 "
              f"{', '.join(sites()[site]['cookie_names'])} 값을 복사해 붙여 넣고 Enter(화면에 보이지 않습니다)")
        v = getpass.getpass("값: ").strip()
        if not v:
            print("입력 없음 — 바꾸지 않았다")
            return 1
        set_cookie(site, v)
        html, info = get(sites()[site]["test_url"])
        print("저장 완료 · 시험 글: " + ("열림(로그인 확인)" if info["logged_in"] and not info["locked"] else "아직 잠김 — 값이 맞는지 다시 확인"))
        return 0
    if argv[:1] == ["--check"] and len(argv) > 1:
        site = argv[1]
        html, info = get(argv[2] if len(argv) > 2 else sites()[site]["test_url"])
        print(f"{site}: 세션 {'있음' if info['session'] else '없음'} · 로그인 {'됨' if info['logged_in'] else '안 됨'} · 잠긴 구간 {'있음' if info['locked'] else '없음'}")
        return 0 if info["logged_in"] and not info["locked"] else 1
    import json
    print(json.dumps(status(), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
