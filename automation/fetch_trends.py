#!/usr/bin/env python3
"""트렌드·업계지 소스 — 포털 '많이 본'·안장출근길 말고 다른 곳에서 오늘의 트렌드 소재를 찾는다(RUNBOOK 1-1d).

2026-11-30 운영자: "트렌드한 소식 좀 해 줘, 맨날 같은 소스로 하지 말고, 안장출근길보다 우수해야 해".
진단: 11/25~11/28 메인 출처가 모두 네이버 뉴스의 종합·경제지(서울경제·아시아경제·뉴시스…)였고, 안장출근길이 업계지
(디지털투데이·서울경제TV·뉴데일리)에서 찾은 유통·콘텐츠·AI 서비스 소재('피클' AI 비서, 어필리에이트 커머스)는 우리에게 없었다.

  python3 automation/fetch_trends.py                    # 최근 36시간, 갈래별 업계지·트렌드 매체 제목 + 구글 급상승 검색어
  python3 automation/fetch_trends.py --hours 24 --grep AI 편의점
  python3 automation/fetch_trends.py --save             # automation/trends/{날짜}.json 에도 남긴다(회고·비교용)
  python3 automation/fetch_trends.py --pool             # 지금 RSS 를 '수집 창고'(automation/trends/pool.json, 48시간)에 더한다 — trends-pool.yml 이 13:17·21:17 KST

2026-12-17 운영자 '수집 구멍과 주제 비율': 바쁜 매체(디지털투데이·블로터·이코노믹리뷰·전자신문 등)는 RSS 가 최신 30~50건만 줘서
'최근 36시간'이라 해도 실제로는 12~17시간치만 보였다(12/17 아침 디지털투데이는 전날 18:53 이후만). 안장 12/16 호의 디지털투데이·이코노믹리뷰
전날 낮 기사가 우리 목록에 없었다. 그래서 낮·밤에 미리 모아 둔 창고를 아침 목록에 합치고, 화면 맨 위에 마케터 갈래·저장형 후보를 따로 보여 준다.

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
from concurrent.futures import ThreadPoolExecutor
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
# 종합지·경제지의 공개 RSS(2026-12-24 호~, 운영자 12/23 '비교하고 고치기') — 안장 12/23 호 10개 중 7개가 우리 수집 목록에 없었다(무신사 환승 마케팅·
# 멤버십 축소·머랭롤 등 유통·소비 기사). 위 업계지엔 없는 갈래라 더한다. 글이 많아 제목에 유통·소비·플랫폼 말이 든 것만 남긴다(wide_keep).
# 네이버 분야별 목록·구글 뉴스 검색은 robots.txt 가 자동 수집을 막아 쓰지 않는다. 뉴스1·쿠키뉴스 RSS 는 이 환경에서 403.
WIDE = "유통·소비(종합지)"
WIDE_FEEDS = [
    ("조선비즈", "https://biz.chosun.com/arc/outboundfeeds/rss/category/distribution/?outputType=xml", WIDE),
    ("서울신문", "https://www.seoul.co.kr/xml/rss/rss_economy.xml", WIDE),
    ("뉴시스", "https://www.newsis.com/RSS/industry.xml", WIDE),
    ("뉴시스", "https://www.newsis.com/RSS/economy.xml", WIDE),
    ("파이낸셜뉴스", "https://www.fnnews.com/rss/r20/fn_realnews_circulation.xml", WIDE),
    ("매일경제", "https://www.mk.co.kr/rss/50100032/", WIDE),
    ("한국경제", "https://www.hankyung.com/feed/economy", WIDE),
    ("헤럴드경제", "https://biz.heraldcorp.com/rss/google/industry", WIDE),
    ("아시아경제", "https://www.asiae.co.kr/rss/industry-IT.htm", WIDE),
    ("연합뉴스", "https://www.yna.co.kr/rss/industry.xml", WIDE),
    ("국민일보", "https://www.kmib.co.kr/rss/data/kmibEcoRss.xml", WIDE),
    ("투데이코리아", "https://www.todaykorea.co.kr/rss/allArticle.xml", WIDE),
    ("한스경제", "https://www.hansbiz.co.kr/rss/allArticle.xml", WIDE),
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


POOL = AUTOMATION / "trends" / "pool.json"
POOL_HOURS = 48
POOL_KEYS = ("source", "kind", "title", "url", "at")


def load_pool(path=POOL):
    """수집 창고의 글 목록. 없거나 못 읽으면 빈 목록."""
    try:
        return [r for r in json.loads(Path(path).read_text(encoding="utf-8")).get("feeds", []) if r.get("url") and r.get("title")]
    except (OSError, ValueError, AttributeError):
        return []


def update_pool(rows, now, path=POOL):
    """rows 를 창고에 더하고 48시간 지난 것·날짜 없는 것은 버린다(주소로 중복 제거). 남은 수를 돌려준다."""
    by = {}
    for r in load_pool(path) + list(rows):
        if r.get("url") and r.get("title") and r.get("at"):
            by[r["url"]] = {k: r.get(k, "") for k in POOL_KEYS}
    keep = sorted(recent(list(by.values()), POOL_HOURS, now), key=lambda r: r["at"], reverse=True)
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps({"updated": now.isoformat(timespec="minutes"), "hours": POOL_HOURS, "feeds": keep},
                                     ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    return len(keep)


def collect(hours=36, get=_get, now=None, pool=None):
    """pool=None 이면 수집 창고(POOL)를 읽어 합친다 — 바쁜 매체의 RSS 가 덮지 못하는 시간대를 메운다. pool=[] 이면 지금 RSS 만."""
    now = now or now_kst()
    feeds, failed = [], []
    sources = FEEDS + WIDE_FEEDS
    with ThreadPoolExecutor(6) as ex:   # 매체가 28곳으로 늘어(12/24~) 한 곳씩 읽으면 1분 가까이 걸린다 — 함께 읽고 결과는 적힌 순서대로
        jobs = [ex.submit(get, url) for _, url, _ in sources]
    for (name, url, kind), job in zip(sources, jobs):
        try:
            got = recent(parse_feed(job.result(), name, kind), hours, now)
            feeds += [r for r in got if wide_keep(r["title"])] if kind == WIDE else got
        except Exception as e:   # noqa: BLE001 — 한 매체가 막혀도 나머지는 읽는다
            failed.append(f"{name}: {type(e).__name__}")
    live = {r["url"] for r in feeds}
    pooled = [r for r in recent(load_pool() if pool is None else pool, hours, now) if r.get("at") and r["url"] not in live]
    feeds = sorted(feeds + pooled, key=lambda r: r.get("at") or "", reverse=True)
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
    return {"date": now.date().isoformat(), "hours": hours, "google": google, "feeds": uniq, "failed": failed, "from_pool": len(pooled)}


# 화면 맨 위 두 묶음(2026-12-18 호~) — 매체마다 최신 몇 건만 보면 전날 낮의 마케팅·플랫폼 소식이 묻힌다.
SAVE_WORDS = re.compile(r"리포트|보고서|백서|전망|조사|설문|분석 결과|분석해|분석했|연말결산|결산 |1년|돌아보|순위|랭킹|데이터로|통계")
NOISE_WORDS = re.compile(r"\[인사\]|\[부고\]|\[포토\]|\[게시판\]|\[프로필\]|인사이동|임원인사|부음|시상|수상|협약|MOU|맞손|기부|봉사|배당|기준일|인증 획득")


MKT_WORDS = re.compile(r"마케팅|마케터|광고|브랜드|커머스|쇼핑|유통|소비|매장|리테일|편의점|백화점|(?<!스)마트|팝업|굿즈|구독|결제|크리에이터|인플루언서|트렌드|MZ|고객|"
                       r"매출|판매|출시|가격|할인|프로모션|캠페인|협업|콜라보|이모티콘|캐릭터|앱|체류|이용자|회원|가입자")
PLATFORM_WORDS = re.compile(r"카카오|카톡|네이버|쿠팡|배민|토스|유튜브|메타|인스타|틱톡|넷플릭스|무신사|올리브영|컬리|당근|구글|애플|아마존|오픈AI|챗GPT|SNS")
# (낱말, 최대 수, 한 매체 최대) — 위 갈래일수록 먼저·많이. 한 매체 상한으로 디지털투데이처럼 많이 쓰는 곳이 목록을 덮지 않게.
LANE_TIERS = (("광고·커머스·소비", MKT_WORDS, 45, 10), ("플랫폼", PLATFORM_WORDS, 15, 4), ("AI", None, 12, 3))


# 종합지에서 남길 제목 — 유통·소비·플랫폼·크리에이터 이야기. 증시·정책·인사·지역 행정은 뺀다.
WIDE_WORDS = re.compile(r"마케팅|마케터|광고|브랜드|커머스|쇼핑|유통|소비자|소비 |팝업|굿즈|구독|멤버십|적립|포인트|쿠폰|크리에이터|인플루언서|트렌드|MZ|2030|1020|Z세대|"
                        r"편의점|(?<!스)마트|백화점|면세점|매장|프랜차이즈|디저트|신메뉴|간식|카페|커피|치킨|뷰티|화장품|패션|콜라보|협업|프로모션|캠페인|오픈런|품절|완판|"
                        r"줄 ?섰|배송|택배|새벽배송|캐릭터|이모티콘|숏폼|밈|AI 에이전트|AI 비서|앱 이용자|재방문|선물세트")
WIDE_DROP = re.compile(r"주가|증시|코스피|코스닥|목표가|상한가|특징주|배당|공시|실적 전망|기준금리|환율|국회|장관|도지사|시장 후보|구청|군청|시의회|지자체|"
                       r"수출|관세|원전|방산|조선업|반도체|배터리|철강|수소|LNG|재건축|분양|아파트|보험료|대출|펀드|ETF")


def wide_keep(title):
    """종합지 제목을 남길까 — 유통·소비·플랫폼 말이 있거나 누구나 쓰는 서비스 이름이 있고, 증시·정책·중공업 말이 없을 때."""
    return bool((WIDE_WORDS.search(title) or PLATFORM_WORDS.search(title)) and not WIDE_DROP.search(title) and not NOISE_WORDS.search(title))


def lane_rows(rows, limit=None):
    """마케터 갈래 후보를 [(갈래, [글…])] 로 — RUNBOOK 1-4 '마케터 갈래 7개 이상'의 후보. 같은 글은 위 갈래 하나에만."""
    from edith.content import AI_WORDS
    rows = [r for r in rows if not NOISE_WORDS.search(r["title"])]
    used, out = set(), []
    for name, rx, cap, per in LANE_TIERS:
        cand = [r for r in rows if r["url"] not in used and (rx.search(r["title"]) if rx else AI_WORDS.search(r["title"]))]
        got, count = [], {}
        for r in cand:   # rows 는 최신순
            if count.get(r["source"], 0) < per:
                got.append(r)
                count[r["source"]] = count.get(r["source"], 0) + 1
            if len(got) >= (cap if limit is None else min(cap, limit)):
                break
        used |= {r["url"] for r in got}
        out.append((name, got))
    return out


def save_rows(rows, per=3):
    """저장형(리포트·전망·조사·1년 뒤) 제목 — 하루 하나 넣을 후보(한 매체 per 건까지, 최신순)."""
    out, count = [], {}
    for r in rows:
        if not NOISE_WORDS.search(r["title"]) and SAVE_WORDS.search(r["title"]) and count.get(r["source"], 0) < per:
            out.append(r)
            count[r["source"]] = count.get(r["source"], 0) + 1
    return out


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
    ap.add_argument("--per", type=int, default=6, help="매체마다 보여 줄 제목 수")
    ap.add_argument("--pool", action="store_true", help="지금 RSS 를 수집 창고에 더하고 끝낸다(trends-pool.yml)")
    ap.add_argument("--grep", nargs="*", default=[], help="제목에 이 말이 든 것만")
    ap.add_argument("--save", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    if a.pool:
        now = now_kst()
        got = collect(POOL_HOURS, now=now, pool=[])
        n = update_pool(got["feeds"], now)
        print(f"수집 창고: 지금 {len(got['feeds'])}건 읽음 → 창고 {n}건(최근 {POOL_HOURS}시간)" + (f" · 못 읽음 {got['failed']}" if got["failed"] else ""))
        return 0 if got["feeds"] else 2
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
        tiers = lane_rows(data["feeds"])
        total = sum(len(g) for _, g in tiers)
        print(f"\n■ 마케터 갈래 후보 {total}건 — 광고·커머스·소비 먼저, 한 매체 상한, 최신순"
              f"{' · 수집 창고(낮·밤에 모아 둔 것)에서 ' + str(data.get('from_pool', 0)) + '건 합침' if data.get('from_pool') else ''}")
        for name, got in tiers:
            print(f"  ▸ {name} {len(got)}건")
            for r in got:
                print(f"  · {r['at'][5:16].replace('T', ' ')} [{r['source']}] {r['title']}  {r['url']}")
        keep = save_rows(data["feeds"])
        print(f"\n■ 저장형 후보(리포트·전망·조사·1년 뒤) — {len(keep)}건 중 {min(len(keep), 12)}건")
        for r in keep[:12]:
            print(f"  · {r['at'][5:16].replace('T', ' ')} [{r['source']}] {r['title']}  {r['url']}")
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
