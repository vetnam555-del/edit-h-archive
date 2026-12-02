#!/usr/bin/env python3
"""트렌드·업계지 소스 — 포털 '많이 본'·안장출근길 말고 다른 곳에서 오늘의 트렌드 소재를 찾는다(RUNBOOK 1-1d).

2026-11-30 운영자: "트렌드한 소식 좀 해 줘, 맨날 같은 소스로 하지 말고, 안장출근길보다 우수해야 해".
진단: 11/25~11/28 메인 출처가 모두 네이버 뉴스의 종합·경제지(서울경제·아시아경제·뉴시스…)였고, 안장출근길이 업계지
(디지털투데이·서울경제TV·뉴데일리)에서 찾은 유통·콘텐츠·AI 서비스 소재('피클' AI 비서, 어필리에이트 커머스)는 우리에게 없었다.

  python3 automation/fetch_trends.py                    # 최근 36시간, 갈래별 업계지·트렌드 매체 제목 + 구글 급상승 검색어
  python3 automation/fetch_trends.py --hours 24 --grep AI 편의점
  python3 automation/fetch_trends.py --save             # automation/trends/{날짜}.json 에도 남긴다(회고·비교용)

출력은 '단서'다. 소재를 고른 뒤 원 기사(업계지 주소)를 read_article.py 로 읽고, 숫자는 다른 매체 1곳 이상과 맞춘다(RUNBOOK 1-3).
RSS 는 각 매체가 공개한 구독용 주소만 읽는다. 종료 코드: 0 = 한 곳 이상 읽음, 2 = 모두 접속 실패.
"""
import argparse
import email.utils
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, now_kst  # noqa: E402

UA = "Mozilla/5.0 (EDIT H newsletter source check)"
KST = timezone(timedelta(hours=9))
GOOGLE = ("구글 급상승 검색어", "https://trends.google.com/trending/rss?geo=KR", "검색 트렌드")
# (매체, RSS 주소, 갈래) — 2026-12-01 이 실행 환경에서 열리는 것만(플래텀·바이라인·마케팅 일부는 막혀 뺐다)
FEEDS = [
    ("매드타임스", "https://www.madtimes.org/rss/allArticle.xml", "광고·마케팅"),
    ("모비인사이드", "https://www.mobiinside.co.kr/feed/", "광고·마케팅"),
    ("오픈서베이", "https://blog.opensurvey.co.kr/feed/", "소비자 조사"),
    ("식품외식경제", "https://www.foodbank.co.kr/rss/allArticle.xml", "식품·외식"),
    ("싱크푸드", "https://www.thinkfood.co.kr/rss/allArticle.xml", "식품·외식"),
    ("디지털투데이", "https://www.digitaltoday.co.kr/rss/allArticle.xml", "IT·유통"),
    ("블로터", "https://www.bloter.net/rss/allArticle.xml", "IT·플랫폼"),
    ("지디넷코리아", "https://zdnet.co.kr/feed", "IT·플랫폼"),
    ("벤처스퀘어", "https://www.venturesquare.net/feed", "스타트업"),
    ("한국경제 라이프", "https://www.hankyung.com/feed/life", "생활·문화"),
    # 2026-12-02 운영자 '절대 안장출근길과 비교했을 때 부족하거나 지면 안 된다' — 안장이 자주 고르는 IT·마케팅 전문지를 더한다(이 환경에서 열리는 것만)
    ("더피알", "https://www.the-pr.co.kr/rss/allArticle.xml", "광고·마케팅"),
    ("전자신문", "https://rss.etnews.com/Section901.xml", "IT·유통"),
    ("아이뉴스24", "https://rss.inews24.com/rss/news_it.xml", "IT·플랫폼"),
    ("테크M", "https://www.techm.kr/rss/allArticle.xml", "IT·플랫폼"),
    ("이코노믹리뷰", "https://www.econovill.com/rss/allArticle.xml", "산업·유통"),
]
HT = "{https://trends.google.com/trending/rss}"


def _get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read()


def _when(text):
    """RSS 날짜(RFC 822 또는 ISO) → KST datetime. 못 읽으면 None."""
    text = (text or "").strip()
    if not text:
        return None
    try:
        d = email.utils.parsedate_to_datetime(text)
    except (TypeError, ValueError):
        try:
            d = datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=KST)
    return d.astimezone(KST)


def _clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


def parse_feed(raw, name, kind):
    """RSS/Atom 바이트 → [{source, kind, title, url, at}] (주소·제목이 있는 것만)."""
    root = ET.fromstring(raw)
    out = []
    for it in root.iter("item"):
        title, link = _clean(it.findtext("title")), (it.findtext("link") or "").strip()
        when = _when(it.findtext("pubDate") or it.findtext("{http://purl.org/dc/elements/1.1/}date"))
        if title and link:
            out.append({"source": name, "kind": kind, "title": title, "url": link, "at": when.isoformat() if when else ""})
    return out


def parse_google(raw):
    """구글 트렌드 급상승 검색어 RSS → [{keyword, traffic, at, news:[{title, url, source}]}]."""
    root = ET.fromstring(raw)
    out = []
    for it in root.iter("item"):
        news = [{"title": _clean(n.findtext(f"{HT}news_item_title")), "url": (n.findtext(f"{HT}news_item_url") or "").strip(),
                 "source": _clean(n.findtext(f"{HT}news_item_source"))} for n in it.iter(f"{HT}news_item")]
        when = _when(it.findtext("pubDate"))
        out.append({"keyword": _clean(it.findtext("title")), "traffic": _clean(it.findtext(f"{HT}approx_traffic")),
                    "at": when.isoformat() if when else "", "news": [n for n in news if n["title"] and n["url"]]})
    return out


def recent(rows, hours, now):
    """hours 시간 안의 것만(날짜가 없는 글은 남긴다 — 매체가 날짜를 안 주는 경우)."""
    cut = now - timedelta(hours=hours)
    return [r for r in rows if not r["at"] or datetime.fromisoformat(r["at"]) >= cut]


def collect(hours=36, get=_get, now=None):
    now = now or now_kst()
    feeds, failed = [], []
    for name, url, kind in FEEDS:
        try:
            feeds += recent(parse_feed(get(url), name, kind), hours, now)
        except Exception as e:   # noqa: BLE001 — 한 매체가 막혀도 나머지는 읽는다
            failed.append(f"{name}: {type(e).__name__}")
    try:
        google = parse_google(get(GOOGLE[1]))
    except Exception as e:   # noqa: BLE001
        google, failed = [], failed + [f"{GOOGLE[0]}: {type(e).__name__}"]
    seen, uniq = set(), []
    for r in feeds:
        key = re.sub(r"\W", "", r["title"])[:40]
        if key not in seen:
            seen.add(key)
            uniq.append(r)
    return {"date": now.date().isoformat(), "hours": hours, "google": google, "feeds": uniq, "failed": failed}


TREND_FROM = "2026-12-01"   # 이 날 호부터 빌드가 '업계지·트렌드 매체 소재'와 '한 매체 쏠림'을 센다(경고)
TRADE_HOSTS = ("the-pr.co.kr", "etnews.com", "inews24.com", "techm.kr", "econovill.com", "madtimes.org", "madtimes.co.kr", "mobiinside.co.kr", "opensurvey.co.kr", "foodbank.co.kr", "thinkfood.co.kr",
               "digitaltoday.co.kr", "bloter.net", "zdnet.co.kr", "venturesquare.net")
TRADE_NAMES = ("더피알", "전자신문", "아이뉴스24", "테크M", "이코노믹리뷰", "매드타임스", "모비인사이드", "오픈서베이", "식품외식경제", "싱크푸드", "식품음료신문", "디지털투데이", "블로터",
               "지디넷", "ZDNet", "벤처스퀘어")


def is_trade(src):
    """출처 하나({name, url})가 업계지·트렌드 매체인가 — 주소 또는 이름으로(네이버 뉴스 주소로 단 업계지 기사도 센다)."""
    host = re.sub(r"^https?://([^/]+).*", r"\1", str(src.get("url") or "")).lower()
    name = str(src.get("name") or "")
    return any(host == h or host.endswith("." + h) for h in TRADE_HOSTS) or any(n.lower() in name.lower() for n in TRADE_NAMES)


def source_mix(d):
    """메인 5가지(H PICK + 아이템)의 출처 섞임 — (업계지 소재 수, 소식 수, 가장 많이 나온 매체, 그 매체가 나온 소식 수)."""
    stories = [d.get("big_issue") or {}] + list(d.get("items") or [])
    trade = sum(1 for s in stories if any(is_trade(x) for x in s.get("sources") or []))
    count = {}
    for s in stories:
        for name in {str(x.get("name") or "").strip() for x in s.get("sources") or []} - {""}:
            count[name] = count.get(name, 0) + 1
    top = max(count.items(), key=lambda kv: kv[1]) if count else ("", 0)
    return trade, len(stories), top[0], top[1]


def main(argv=None):
    ap = argparse.ArgumentParser(description="트렌드·업계지 소스(RSS) + 구글 급상승 검색어")
    ap.add_argument("--hours", type=int, default=36)
    ap.add_argument("--per", type=int, default=8, help="매체마다 보여 줄 제목 수")
    ap.add_argument("--grep", nargs="*", default=[], help="제목에 이 말이 든 것만")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    data = collect(a.hours)
    if a.grep:
        data["feeds"] = [r for r in data["feeds"] if any(g.lower() in r["title"].lower() for g in a.grep)]
    if a.save:
        p = AUTOMATION / "trends" / f"{data['date']}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.json:
        print(json.dumps(data, ensure_ascii=False, indent=1))
    else:
        print(f"■ 구글 급상승 검색어(한국) — {len(data['google'])}개")
        for g in data["google"][:12]:
            top = g["news"][0] if g["news"] else {}
            print(f"  · {g['keyword']} ({g['traffic']}) — {top.get('title', '')} [{top.get('source', '')}]")
        by = {}
        for r in data["feeds"]:
            by.setdefault((r["kind"], r["source"]), []).append(r)
        for (kind, src), rows in by.items():
            print(f"\n■ {kind} — {src} ({len(rows)}건, 최근 {a.hours}시간)")
            for r in rows[:a.per]:
                print(f"  · {r['at'][5:16].replace('T', ' ')} {r['title']}\n      {r['url']}")
        if data["failed"]:
            print("\n(못 읽음: " + " · ".join(data["failed"]) + ")")
    return 0 if (data["feeds"] or data["google"]) else 2


if __name__ == "__main__":
    sys.exit(main())
