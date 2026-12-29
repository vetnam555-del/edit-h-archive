#!/usr/bin/env python3
"""요즘 유행 모아 보기 — 릴스 소재를 고르기 전에 하루 한 번 (2026-12-29~)

운영자 12/29 '릴스 최신 트렌드로도 올려줘 밈이라던지 최근사람들에게 인기있는 트렌드라던지' ·
'옛날영상은 주 1회 올리고 나머지는 좀 최신 트렌드로 올려줘'.

  python3 automation/reel_trends.py            # 밈(날짜·조회수) · 인스타 인기 릴스 · 숏폼 유행 · 지금 뜨는 검색어

이름·처음 오른 날·링크만 보여 준다(남의 설명글은 옮기지 않는다). 여기서는 무엇이 화제인지만 얻고,
영상은 쓸 수 있는 **최근** 원본에서 따로 찾는다(reels/PLAYBOOK.md 1-1). 고른 유행은 spec.json 의 topic.now 에 적는다.
"""
import html
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote, unquote
from xml.etree import ElementTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import now_kst  # noqa: E402

UA = "Mozilla/5.0 (compatible; edit-reader/1.0)"
CUT, RSS, YONG, FARM = "https://cutmarketing.app/ko/trends", "https://trends.google.com/trending/rss?geo=KR", "https://yongdev.dev", "https://gogumafarm.kr/"
MIM, HYPE = "https://www.mimmimlab.com/memes.html", "https://www.hypenow.io"     # 12/29~ 운영자 '레퍼런스나 경쟁사도 분석해서 조회수 높은것좀 찾아봐'


def get(url):
    r = subprocess.run(["curl", "-sL", "--max-time", "25", "-A", UA, url], capture_output=True)
    return r.stdout.decode("utf-8", "ignore")


def plain(t):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", t))).strip()


def shorts(md):
    """컷마케팅 숏폼 유행 — [(이름, 갈래, 처음 오른 날, 예시 주소)]"""
    out = []
    for name, kind, body in re.findall(r"(?ms)^### \d+\. (.+?) \(([^)]+)\)\s*$(.*?)(?=^### |\Z)", md):
        day = re.search(r"(\d+)월 (\d+)일에 처음", body)
        link = re.search(r"https://www\.youtube\.com/(?:watch\?v=|shorts/)[\w-]+", body)
        out.append((name.strip(), kind, f"{int(day[1])}/{int(day[2])}" if day else "?", link[0] if link else ""))
    return out


def searches(xml):
    """구글 급상승 검색어(한국) — [(검색어, 검색량, 관련 기사 제목, 매체, 주소)]"""
    ns = "{https://trends.google.com/trending/rss}"
    try:
        items = ElementTree.fromstring(xml).iter("item")
    except ElementTree.ParseError:
        return []
    out = []
    for it in items:
        n = it.find(ns + "news_item")
        f = lambda tag: (n.findtext(ns + tag) or "").strip() if n is not None else ""   # noqa: E731
        out.append(((it.findtext("title") or "").strip(), it.findtext(ns + "approx_traffic") or "", html.unescape(f("news_item_title")), f("news_item_source"), f("news_item_url")))
    return out


def weekly(home, read=get):
    """용데브 '이번 주 SNS 트렌드/밈 TOP 10' 가장 새 글 — (주소, [소제목])"""
    m = re.search(r'href="(/post/[^"]*sns-[^"]*top-10)"', unquote(home))
    if not m:
        return "", []
    url = YONG + quote(m[1])
    heads = [plain(h) for h in re.findall(r"(?s)<h[23][^>]*>(.*?)</h[23]>", read(url))]
    return url, [h for h in heads if re.match(r"\W*\d+[.위)]", h)][:10]


def articles(home):
    """고구마팜 새 글 제목 — [(제목, 주소)]"""
    out, seen = [], set()
    for url, t in re.findall(r'(?s)<a[^>]+href="(https://gogumafarm\.kr/[^"/]+/)"[^>]*>(.*?)</a>', home):
        t = plain(t)
        if len(t) > 12 and t not in seen:
            seen.add(t)
            out.append((t, url))
    return out[:8]


def big(text):
    """글에 적힌 조회수 가운데 가장 큰 것(만 회) — '826만 회 이상 재생' · '1,400만 뷰' · '53만 7,500회'"""
    n = [float(a.replace(",", "")) + (float(b.replace(",", "")) / 10000 if b else 0) for a, b in re.findall(r"([\d,]+(?:\.\d+)?)만(?: ?([\d,]{3,5}))? ?(?:회|뷰)", text)]
    return max(n, default=0)


def memes(page, today=None, days=45):
    """밈밈 연구소 — 올해 밈 가운데 유래에 최근 날짜가 적힌 것만 [(가장 새 날짜, 이름, 조회수(만), 주소)], 새 것부터"""
    today = today or now_kst().date()
    out = []
    for slug, year, body in re.findall(r'(?s)<article id="(meme-[\w-]+)" class="meme"[^>]*?data-year="(\d{4})"[^>]*>(.*?)</article>', page):
        name = plain(re.sub(r'(?s)<span class="rom">.*?</span>', "", (re.search(r'(?s)<h3 class="meme-title">(.*?)</h3>', body) or ["", ""])[1]))
        text, y, at = plain(body), today.year, []
        for yy, m, d in re.findall(r"(?:(20\d\d)년 )?(\d{1,2})월 (\d{1,2})일", text):
            y = int(yy) if yy else y
            try:
                at.append(today.replace(year=y, month=int(m), day=int(d)))
            except ValueError:
                pass
        at = [d for d in at if d <= today]
        if name and at and (today - max(at)).days <= days:
            out.append((max(at), name, big(text), f"{MIM}#{slug}"))
    return sorted(out, key=lambda r: (r[0], r[2]), reverse=True)


def hot_reels(home, read=get):
    """하이프나우 인스타 인기 릴스 보고서 가운데 가장 새 것 — (주소, [(조회수(만), 평소의 몇 배, 무엇)]) 조회수 큰 순서"""
    days = sorted(set(re.findall(r"/contents/(20\d\d-\d\d-\d\d_20\d\d-\d\d-\d\d)/analysis-report", home)))
    if not days:
        return "", []
    url, out = f"{HYPE}/contents/{days[-1]}/analysis-report", []
    for title, body in re.findall(r"(?s)<article><h3>(.*?)</h3>(.*?)</article>", read(url)):
        text = plain(body)
        views, times = re.search(r"조회수? ([\d,]{3,})", text), re.search(r"최근 \d+개 평균[^배]*?대비는? (?:약 )?([\d.,]+)배", text)
        if views:
            out.append((int(views[1].replace(",", "")) / 10000, float(times[1].strip(".,").replace(",", "")) if times else 0, plain(title)))
    return url, sorted(out, reverse=True)


def main():
    print(f"{now_kst():%m/%d %H:%M} 요즘 유행 — 이름만 빌리고 영상·문구는 옮기지 않는다")
    print(f"\n요즘 밈 — 최근 45일 안에 새 소식이 있는 것 ({MIM})")
    for day, name, views, link in memes(get(MIM)):
        print(f"  {day:%m/%d} | {name}" + (f" | 가장 많이 본 것 {views:,.1f}만 회" if views else "") + f" | {link}")
    url, rows = hot_reels(get(HYPE + "/contents"))
    print(f"\n인스타에서 실제로 많이 본 릴스 ({url or '못 읽음'}) — 무엇이 먹혔는지만 본다")
    for views, times, what in rows[:15]:
        print(f"  {views:6.1f}만" + (f" 평소의 {times:g}배" if times else "") + f" | {what[:90]}")
    rows = shorts(get(CUT + ".md"))
    print(f"\n숏폼에서 여러 사람이 따라 하는 것 {len(rows)}개 ({CUT})")
    for name, kind, day, link in rows:
        print(f"  {day:>5}부터 | {kind} | {name} | {link}")
    url, heads = weekly(get(YONG + "/"))
    print(f"\n이번 주 밈 TOP 10 ({url or '못 읽음'})")
    for h in heads:
        print(f"  {h}")
    print("\n지금 뜨는 검색어(구글 한국)")
    for q, n, t, src, link in searches(get(RSS))[:15]:
        print(f"  {q} {n} | {t[:60]} | {src} | {link}")
    print(f"\n마케팅 쪽 유행 글 ({FARM})")
    for t, link in articles(get(FARM)):
        print(f"  {t[:70]} | {unquote(link)[:110]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
