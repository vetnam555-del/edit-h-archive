#!/usr/bin/env python3
"""구독 길 방문 수 — 첫 화면·구독 페이지에 몇 명이 들어와, 이메일 칸을 누르고, 신청까지 갔나(2026-12-23 운영자 '구독 페이지 고치기').

구독자가 45일째 13명인데 '안 들어오는지' '들어와서 안 하는지'를 가를 숫자가 없었다. 무료 집계 서비스 GoatCounter 에
페이지가 숫자만 보낸다(assets/visit.js — 쿠키·이메일·이름 없음). 계정은 운영자가 만든다(OWNER_TODO). 사이트 코드는 비밀이 아니다(페이지에 그대로 보인다).

  python3 automation/visit_counter.py                 # 지금 상태(켜졌나, 숫자가 읽히나)
  python3 automation/visit_counter.py on 사이트코드    # config 와 두 페이지에 코드를 넣어 켠다
  python3 automation/visit_counter.py off
수집은 collect_metrics.py 가 매일 하고(최근 7일), 성과표 '한눈에'에 한 줄로 보인다.
"""
import datetime as dt
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, ROOT, load_config, now_kst  # noqa: E402

PAGES = {"sub": ("subscribe.html", "구독 페이지"), "home": ("index.html", "첫 화면")}
CHANNELS = {"ig": "인스타", "littly": "리틀리", "letter": "뉴스레터", "share": "공유", "gift": "선물·퀴즈", "search": "검색",
            "threads": "스레드", "web": "지난 호", "direct": "직접", "etc": "그 밖"}   # assets/visit.js 의 channel() 과 같은 이름
CODE = re.compile(r"[a-z0-9-]{2,50}")
META = re.compile(r'<meta name="visit-counter" content="([^"]*)">')
DAYS = 7


def site_code(cfg=None):
    code = str(((cfg or load_config()).get("visit_counter") or {}).get("goatcounter") or "").strip()
    return code if CODE.fullmatch(code) else ""


def _count(code, path, start, get=None):
    """그 길의 방문 수. 아직 한 번도 없던 길은 404 → 0. 공개 설정이 꺼져 있으면 403(PermissionError)."""
    url = f"https://{code}.goatcounter.com/counter/{path}.json?start={start}"
    if get:
        return get(url)
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "edit-h-metrics"}), timeout=15) as r:
            return int(re.sub(r"\D", "", str(json.loads(r.read().decode())["count"])) or 0)
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return 0
        if e.code in (401, 403):
            raise PermissionError("GoatCounter 설정에서 'Allow adding visitor counts on your website' 를 켜야 숫자를 읽는다") from None
        raise


def collect(cfg=None, today=None, get=None, pause=0.3):
    """최근 7일 {'days', 'sub': {'visit': {길: n}, 'start', 'done'}, 'home': {…}}. 집계를 켜지 않았으면 None."""
    code = site_code(cfg)
    if not code:
        return None
    start = ((today or now_kst().date()) - dt.timedelta(days=DAYS - 1)).isoformat()
    out = {"days": DAYS}
    for page in PAGES:
        def one(path):
            time.sleep(0 if get else pause)   # GoatCounter 는 1초에 네 번까지
            return _count(code, path, start, get)
        visit = {ch: n for ch in CHANNELS if (n := one(f"/{page}/visit/{ch}"))}
        out[page] = {"visit": visit, "start": one(f"/{page}/start"), "done": one(f"/{page}/done")}
    return out


def line(v):
    """성과표 '한눈에' 한 줄 — 방문 → 이메일 칸 → 신청, 그리고 들어온 길."""
    if not v:
        return "- 구독 페이지 방문 수: **아직 재지 않음** — 집계 코드가 비어 있다(`OWNER_TODO.md` '방문 수 재기', 1분)"
    pages = [v.get(p) or {} for p in PAGES]
    seen = [sum(p["visit"].values()) if p.get("visit") is not None else None for p in pages]

    def total(xs):   # 한 페이지라도 칸이 없으면 합계를 말하지 않는다 — 빠진 값은 0 이 아니다
        return "미측정" if None in xs else f"**{sum(xs)}**"
    by = {}
    for p in pages:
        for ch, n in (p.get("visit") or {}).items():
            by[ch] = by.get(ch, 0) + n
    road = " · ".join(f"{CHANNELS.get(ch, ch)} {n}" for ch, n in sorted(by.items(), key=lambda kv: -kv[1]))
    where = " · ".join(f"{name} {'미측정' if n is None else n}" for (_, name), n in zip(PAGES.values(), seen))
    start, done = (total([p.get(k) for p in pages]) for k in ("start", "done"))
    return (f"- 구독 길(최근 {v.get('days', DAYS)}일): 방문 {total(seen)}({where}) → 이메일 칸 누름 {start} → 신청 {done}"
            + (f" · 들어온 길: {road}" if road else ""))


def switch(code):
    """config 와 두 페이지의 코드를 함께 바꾼다(selftest 가 셋이 같은지 본다)."""
    if code and not CODE.fullmatch(code):
        sys.exit(f"✗ 사이트 코드는 영문 소문자·숫자·- 만이다: {code!r} (https://<코드>.goatcounter.com 의 그 부분)")
    path = AUTOMATION / "config.json"
    text = path.read_text(encoding="utf-8")
    new, n = re.subn(r'("visit_counter":\s*\{\s*"goatcounter":\s*")[^"]*(")', lambda m: m[1] + code + m[2], text)
    if n != 1:
        sys.exit("✗ config.json 에 visit_counter.goatcounter 칸이 없다")
    path.write_text(new, encoding="utf-8")
    for name, _ in PAGES.values():
        page = ROOT / name
        html, n = META.subn(f'<meta name="visit-counter" content="{code}">', page.read_text(encoding="utf-8"))
        if n != 1:
            sys.exit(f"✗ {name} 에 visit-counter 칸이 {n}개다")
        page.write_text(html, encoding="utf-8")


def main():
    args = sys.argv[1:]
    if args[:1] == ["on"] and len(args) == 2:
        switch(args[1].strip().lower())
    elif args == ["off"]:
        switch("")
    elif args:
        sys.exit(__doc__)
    code = site_code()
    print(f"방문 집계: {'켜짐 — ' + code + '.goatcounter.com' if code else '꺼짐'}")
    if code:
        try:
            print(line(collect()))
        except (PermissionError, OSError, ValueError, KeyError) as e:
            print(f"⚠ 숫자를 아직 못 읽는다: {e}")


if __name__ == "__main__":
    main()
