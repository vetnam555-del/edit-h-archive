#!/usr/bin/env python3
"""회사 소식의 원문 찾기 — 그 회사가 직접 낸 발표(뉴스룸·보도자료)를 이름과 핵심어로 찾는다(RUNBOOK 1-1b, 2026-12-27).

최근 정규 7호(12/18~12/27) H PICK 가운데 원문을 단 것은 2호뿐이었다. 나머지 다섯은 '뉴스룸에서 찾지 못해'라고 적었지만 다시 찾아보니
넷은 공개돼 있었다 — 신세계 강남점 4조(12/18, 신세계그룹 뉴스룸), 카톡 선물하기(12/19, 카카오 보도자료 12233), 무신사 편집숍(12/25, 무신사 뉴스룸 1807),
오픈AI 채용(12/26, 오픈AI 채용 공고). 회사마다 주소와 읽는 법이 달라 제작 시간 안에 못 찾은 것이라, 확인한 주소를 newsrooms.json 에 모았다.

  python3 automation/find_original.py 카카오 선물하기          # 회사 + 제목에 있을 낱말(여러 개면 모두 들어간 것부터)
  python3 automation/find_original.py 오픈AI marketing         # 해외 회사는 영어 낱말로
  python3 automation/find_original.py --read https://corp.musinsa.com/newsroom/press/detail/1807   # 본문
  python3 automation/find_original.py --list                   # 등록된 회사
찾은 글은 본문을 읽고 숫자를 맞춘 뒤 출처 1건으로 넣는다(이름은 출력된 그대로 — '뉴스룸'·'보도자료'가 들어가야 성과표가 원문으로 센다).
상장사 실적·투자·합병은 fetch_disclosure.py, 정부·기관 발표는 fetch_releases.py 가 먼저다. 종료 코드: 0 = 찾음, 1 = 못 찾음.
"""
import argparse
import datetime as dt
import html
import json
import re
import sys
import urllib.error
import urllib.parse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import read_article  # noqa: E402
from edith.common import now_kst  # noqa: E402

ROOMS = Path(__file__).resolve().parent / "newsrooms.json"
MIN_TITLE = 8


def rooms():
    return json.loads(ROOMS.read_text(encoding="utf-8"))["rooms"]


# 짧은 이름이 다른 말 안에서 걸리지 않게 — '이삭토스트'(토스), '메타버스'(메타)
_NOT = {"토스": "트|터", "메타": "버스|분석", "당근": "주스|케이크", "애플": "파이|망고", "기아": "문제"}


def known(text):
    """글(제목·원고)에 이름이 나온 회사 — 긴 이름부터 맞춘다('KT' 가 'SKT' 안에서 걸리지 않게)."""
    text, out = str(text or ""), []
    for name, room in sorted(((n, r) for r in rooms() for n in r["names"]), key=lambda x: -len(x[0])):
        if re.fullmatch(r"[A-Za-z0-9+]+", name):
            rx = rf"(?<![A-Za-z]){re.escape(name)}(?![A-Za-z])"
        else:
            rx = ("(?<![가-힣])" if len(name) <= 2 else "") + re.escape(name) + (f"(?!{_NOT[name]})" if name in _NOT else "")
        if re.search(rx, text, re.I):
            text = re.sub(rx, " ", text, flags=re.I)
            if room not in out:
                out.append(room)
    return out


def _plain(x):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x or ""))).strip()


def _day(x):
    """글에 적힌 날짜 → 'YYYY-MM-DD', 없으면 ''."""
    m = re.search(r"(20\d{2})[-./]\s?(\d{1,2})[-./]\s?(\d{1,2})", str(x or ""))
    if m:
        return f"{m[1]}-{int(m[2]):02d}-{int(m[3]):02d}"
    m = re.search(r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\w* (20\d{2})", str(x or ""))
    return f"{m[3]}-{'JanFebMarAprMayJunJulAugSepOctNovDec'.index(m[2]) // 3 + 1:02d}-{int(m[1]):02d}" if m else ""


def ascii_url(url):
    """주소 속 한글(당근 보도자료)을 %부호로 — 그대로 넣으면 접속이 안 된다."""
    return urllib.parse.quote(url, safe="%/:=&?~#+!$,;'@()*[]")


def parse_feed(text):
    out = []
    for block in re.findall(r"<(?:item|entry)\b.*?</(?:item|entry)>", text, re.S):
        def tag(name):
            m = re.search(rf"<{name}\b[^>]*>(.*?)</{name}>", block, re.S)
            return re.sub(r"^\s*<!\[CDATA\[|\]\]>\s*$", "", m.group(1)) if m else ""
        link = _plain(tag("link")) or next(iter(re.findall(r'<link\b[^>]*href="([^"]+)"', block)), "")
        out.append({"title": _plain(tag("title")), "url": html.unescape(link), "date": _day(tag("pubDate") or tag("published") or tag("updated")), "text": _plain(tag("description"))})
    return [x for x in out if x["title"] and x["url"]]


def parse_page(text, base):
    """목록·검색 화면의 링크 — 같은 사이트의 글 제목만."""
    text = re.sub(r"<(script|style|header|footer|nav)\b.*?</\1>", " ", text, flags=re.S)
    host, seen, out = urllib.parse.urlsplit(base).netloc.removeprefix("www."), set(), []
    for attrs, inner in re.findall(r"<a\b([^>]*)>(.*?)</a>", text, re.S):
        m = re.search(r'href="([^"#]+)"', attrs)
        if not m:
            continue
        url = ascii_url(urllib.parse.urljoin(base, html.unescape(m.group(1))))
        label = _plain(inner) or _plain((re.search(r'(?:title|aria-label)="([^"]+)"', attrs) or [None, ""])[1])
        label = re.sub(r"^Read the story titled ", "", label)
        if urllib.parse.urlsplit(url).netloc.removeprefix("www.") != host or len(label) < MIN_TITLE or " " not in label or url.rstrip("/") == base.rstrip("/"):
            continue   # 다른 사이트·메뉴(한 낱말)·자기 자신
        if url in seen:   # 그림 링크와 제목 링크가 따로 있으면 더 긴 글을 남긴다
            row = next(x for x in out if x["url"] == url)
            if len(label) > len(row["title"]):
                row["title"] = label
            continue
        seen.add(url)
        out.append({"title": label, "url": url, "date": _day(label) or _day(url), "text": ""})
    return out


def parse_json(text, room):
    data = json.loads(text)
    for k in room["items"].split("."):
        data = (data or {}).get(k)
    return [{"title": _plain(str(x.get(room["title"]) or "")), "url": room["page"].format(id=x.get(room["id"])), "date": _day(x.get(room["date"])),
             "text": _plain(str(x.get("content") or ""))} for x in data or []]


def fetch(room, words, get=None, pages=2):
    """그 뉴스룸의 글 목록 [{title, url, date, text}]."""
    get = get or read_article.get
    if room["kind"] == "screen":
        return []
    if room["kind"] == "json":
        return [x for p in range(1, pages + 1) for x in parse_json(get(room["url"].format(p=p)), room)]
    if room["kind"] == "search":
        return parse_page(get(room["url"].format(q=urllib.parse.quote(" ".join(words)))), room["home"])
    text = get(room["url"])
    return parse_feed(text) if room["kind"] == "rss" else parse_page(text, room["url"])


def match(items, words, since=""):
    """낱말이 많이 들어간 순서, 같으면 새 글부터 — 제목이 먼저, 요약·본문은 그다음. since 보다 오래된 글과 하나도 안 맞는 글은 뺀다."""
    def score(x):
        title, body = x["title"].lower().replace(" ", ""), x["text"].lower().replace(" ", "")
        return sum(2 * (w in title) + (w in body) for w in (w.lower().replace(" ", "") for w in words))
    fresh = [x for x in items if not x["date"] or x["date"] >= since]   # 날짜를 못 읽은 글은 남긴다
    return [x for s, _, _, x in sorted(((score(x), x["date"], -i, x) for i, x in enumerate(fresh)), key=lambda t: t[:3], reverse=True) if s > 0]


def read(url, get=None):
    """본문 — 화면을 브라우저가 그리는 뉴스룸(무신사)은 그 화면이 쓰는 공개 주소로, 나머지는 read_article 로."""
    get, url = get or read_article.get, ascii_url(url)
    for room in rooms():
        if not room.get("read"):
            continue
        m = re.fullmatch(re.escape(room["page"]).replace(re.escape("{id}"), r"(\w+)") + r"/?", url.split("?")[0])
        if m:
            data = json.loads(get(room["read"].format(id=m.group(1)))).get("data") or {}
            body = "\n".join(read_article._clean(str(data.get(k) or "")) for k in room["body"][1:] if data.get(k))
            return {"url": url, "title": _plain(str(data.get(room["body"][0]) or "")), "press": room["label"], "date": str(data.get(room["date"]) or "")[:10], "body": body, "description": ""}
    return read_article.read(url)


def can_read(url):
    return any(r.get("read") and url.startswith(r["page"].split("{id}")[0]) for r in rooms())


def hint(room, words):
    host = urllib.parse.urlsplit(room["home"]).netloc.removeprefix("www.")
    return f"웹 검색: site:{host} {' '.join(words)}" + (f" · {room['also']}" if room.get("also") else "")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("company", nargs="?")
    ap.add_argument("words", nargs="*")
    ap.add_argument("--read", metavar="URL")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--n", type=int, default=5)
    ap.add_argument("--days", type=int, default=45, help="이보다 오래된 글은 뺀다(기본 45일)")
    args = ap.parse_args()
    if args.list:
        for r in rooms():
            print(f"{r['label']} ({'브라우저로만' if r['kind'] == 'screen' else '바로 읽힘'}) — {', '.join(r['names'])}\n  {r['home']}")
        return
    if args.read:
        try:
            a = read(args.read)
        except (OSError, ValueError, urllib.error.URLError) as e:
            sys.exit(f"✗ 읽지 못했습니다: {e}")
        print(f"{a['title']}\n{a['press']} {a['date']}\n\n{a['body'][:4000]}")
        return
    if not args.company:
        ap.error("회사 이름이 필요합니다(--list 로 목록)")
    found = known(args.company)
    if not found:
        print(f"'{args.company}' 는 newsrooms.json 에 없습니다 — 웹 검색 '{args.company} 뉴스룸 보도자료 {' '.join(args.words)}'. 상장사 실적은 fetch_disclosure.py, 정부·기관은 fetch_releases.py")
        sys.exit(1)
    ok, since = False, (now_kst().date() - dt.timedelta(days=args.days)).isoformat()
    for room in found:
        print(f"■ {room['label']}  {room['home']}")
        if room["kind"] == "screen":
            print(f"  목록이 브라우저에서만 보입니다. {hint(room, args.words)}")
            continue
        if room.get("en") and args.words and all(re.search(r"[가-힣]", w) for w in args.words):
            print("  ※ 영어로 올라오는 곳입니다 — 영어 낱말로 찾으세요")
        words = [args.company, *args.words] if room.get("group") and args.words else args.words
        try:
            items = fetch(room, words)
        except (OSError, ValueError, KeyError, urllib.error.URLError) as e:
            print(f"  접속하지 못했습니다({e}). {hint(room, args.words)}")
            continue
        hits = match(items, words, since) if words else sorted(items, key=lambda x: x["date"], reverse=True)
        for x in (hits or sorted(items, key=lambda x: x["date"], reverse=True))[:args.n]:
            print(f"  {x['date'] or '날짜 모름 '}  {x['title'][:90]}\n              {x['url']}")
        if hits:
            ok = True
            print(f"  → 본문: python3 automation/find_original.py --read <주소> · 출처 이름: {room['label']}")
        else:
            print(f"  ↑ 최근 {args.days}일 글에 '{' '.join(args.words)}' 가 없어 새 글을 보여 드려요. {hint(room, args.words)}")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
