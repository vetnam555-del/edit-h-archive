#!/usr/bin/env python3
"""요즘 유행 모아 보기 — 릴스 소재를 고르기 전에 하루 한 번 (2026-12-29~)

운영자 12/29 '릴스 최신 트렌드로도 올려줘 밈이라던지 최근사람들에게 인기있는 트렌드라던지' ·
'옛날영상은 주 1회 올리고 나머지는 좀 최신 트렌드로 올려줘'.

  python3 automation/reel_trends.py            # 숏폼 유행 · 이번 주 밈 · 지금 뜨는 검색어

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


def main():
    print(f"{now_kst():%m/%d %H:%M} 요즘 유행 — 이름만 빌리고 영상·문구는 옮기지 않는다")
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
