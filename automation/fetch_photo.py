#!/usr/bin/env python3
"""카드뉴스 표지 사진 — 위키미디어 커먼즈에서 재사용 가능한 사진을 찾아 내려받는다.

뉴스 보도사진은 라이선스 없이 쓸 수 없으므로, 출처 표기만 하면 되는 사진(CC0·퍼블릭 도메인·CC BY)만 고른다.
CC BY-SA 는 글자를 얹은 표지 이미지까지 같은 라이선스로 공개해야 할 수 있어 기본에서 뺐다(--allow-sa 로만 허용).
해상도: 표지(1080×1350)를 꽉 채울 때 10% 넘게 늘려야 하는 사진은 흐려지므로 후보에서 뺀다
(가로로 아주 긴 파노라마도 여기서 빠진다 — 4:5 로 자르면 대부분이 잘려 나가 어차피 맞지 않는다).
내려받을 때는 1280px 또는 1920px 폭 중 표지를 채우는 가장 작은 쪽을 받는다(용량 절약).
키 없이 쓸 수 있는 공개 API 라서 클라우드 환경의 네트워크 허용 목록에
*.wikimedia.org(검색 commons · 원본 upload · 썸네일 thumb)만 있으면 된다. 막혀 있으면 코드 2로 끝나고,
그날은 사진 없이(핵심어 표지) 발행하면 된다.

사용
  python3 automation/fetch_photo.py "fresh vegetables market"            # 후보 목록(번호·라이선스·작가·설명)
  python3 automation/fetch_photo.py "fresh vegetables market" --pick 3 --date 2026-09-28
      → assets/photos/2026-09-28.jpg 저장 + content JSON 에 넣을 cards.cover 조각 출력

고른 사진은 반드시 Read 도구로 눈으로 보고 쓴다(인물 얼굴·브랜드 로고·특정 매장 오인·사건 현장 사진 금지).

대체 사진(2026-10-08 — 10/5 호가 사진 없이 핵심어 표지로 나가 캐러셀 도달 10, 실사 평균 14): 접속이 막혔거나(코드 2) 맞는 사진이
없으면 핵심어 표지로 가기 전에, 이미 발행한 호에서 검수·출처 표기를 마친 사진(assets/photos/library.json)을 주제어로 골라 다시 쓴다.
목록엔 개선 루틴이 미리 눈으로 검수한 아직 안 쓴 사진(assets/photos/lib-*.jpg — credit·photo_source 를 목록에 적는다)도 있다(2026-10-19~).
  python3 automation/fetch_photo.py --library "대출 금리"                          # 주제어가 맞는 순 · 최근에 안 쓴 순
  python3 automation/fetch_photo.py --library "대출 금리" --use 1 --date 2026-10-09  # cards.cover 조각 출력(파일은 복사하지 않음)
"""
import argparse
import html
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = "https://commons.wikimedia.org/w/api.php"
UA = "EDIT-H-newsletter/1.0 (https://vetnam555-del.github.io/edit-h-archive/)"
OK_LICENSE = re.compile(r"^(cc0|pd|public domain|cc-by-\d|cc by \d)", re.I)
SA_LICENSE = re.compile(r"^(cc-by-sa-\d|cc by-sa \d)", re.I)
CARD_W, MAX_UPSCALE = 1080, 1.1  # content.py 의 표지 사진 검사와 같은 기준(세로는 그날 카드 크기 — common.card_height)
THUMB_WIDTHS = (1280, 1920)  # 위키미디어 표준 썸네일 폭


def fetch_width(w, h, card_h=None):
    """표지를 채우는 데 충분한 가장 작은 표준 썸네일 폭. 없으면 None.
    원본 파일은 위키미디어가 봇 요청을 제한(429)하므로 원본보다 작은 표준 썸네일만 쓴다."""
    if not card_h:
        from edith.common import card_height
        card_h = card_height()
    for tw in [x for x in THUMB_WIDTHS if x < w]:
        if max(CARD_W / tw, card_h / (h * tw / w)) <= MAX_UPSCALE:
            return tw
    return None


def _get(url, tries=4):
    """클라우드 공용 IP 는 위키미디어가 요청 수를 제한한다(429 + Retry-After). 알려준 시간만큼 기다렸다가 다시 시도한다."""
    for attempt in range(tries):
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            if e.code not in (429, 503) or attempt == tries - 1:
                raise
            wait = min(int(e.headers.get("Retry-After") or 0) or 10 * (attempt + 1), 60)
            print(f"… 위키미디어 요청 제한({e.code}) — {wait}초 뒤 다시 시도합니다", file=sys.stderr)
            time.sleep(wait)


def _text(v):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", "", v or ""))).strip()


def search(query, limit=15, allow_sa=False):
    params = {
        "action": "query", "format": "json", "generator": "search", "gsrnamespace": 6,
        "gsrsearch": f"{query} filetype:bitmap", "gsrlimit": limit,
        "prop": "imageinfo", "iiprop": "url|extmetadata|size|mime", "iiurlwidth": 1280,
    }
    data = json.loads(_get(f"{API}?{urllib.parse.urlencode(params)}"))
    out, skipped = [], {"라이선스": 0, "해상도": 0}
    for page in sorted((data.get("query") or {}).get("pages", {}).values(), key=lambda p: p.get("index", 0)):
        info = (page.get("imageinfo") or [{}])[0]
        meta = info.get("extmetadata") or {}
        lic = _text((meta.get("LicenseShortName") or {}).get("value")) or _text((meta.get("License") or {}).get("value"))
        if not (OK_LICENSE.match(lic) or (allow_sa and SA_LICENSE.match(lic))) or info.get("mime") not in ("image/jpeg", "image/png"):
            skipped["라이선스"] += 1
            continue  # NC·ND·공정 이용 등 재사용 조건이 맞지 않는 사진은 뺀다
        tw = fetch_width(info.get("width") or 1, info.get("height") or 1)
        if not tw:
            skipped["해상도"] += 1
            continue  # 표지를 채우려면 늘려야 해서 흐려지는 사진
        out.append({
            "title": page["title"], "license": lic,
            "artist": _text((meta.get("Artist") or {}).get("value"))[:80] or "작가 미상",
            "description": _text((meta.get("ImageDescription") or {}).get("value"))[:160],
            "thumb": info.get("thumburl") or info.get("url"), "page": info.get("descriptionurl"),
            "size": f"{info.get('width')}×{info.get('height')}", "fetch_width": tw,
            "original": info.get("url"), "original_width": info.get("width"),
        })
    search.skipped = skipped
    return out


def download_url(c):
    """고른 표준 폭의 썸네일 주소(thumb.wikimedia.org)."""
    params = {"action": "query", "format": "json", "titles": c["title"], "prop": "imageinfo",
              "iiprop": "url", "iiurlwidth": c["fetch_width"]}
    data = json.loads(_get(f"{API}?{urllib.parse.urlencode(params)}"))
    page = next(iter(data["query"]["pages"].values()))
    return page["imageinfo"][0].get("thumburl") or page["imageinfo"][0]["url"]


LIBRARY = ROOT / "assets" / "photos" / "library.json"
# 이 날수 안에 쓴 사진은 대체 후보에서 뺀다. 3일 → 30일(2026-10-22 운영자 '이미지도 중복되는 거 아니야?'): 사흘만 막으니 10/2 사진이
# 10/2·10/14·10/22, 10/3 동전이 10/3·10/10·10/18 에 나가 피드 격자에서 같은 표지가 1~2주 간격으로 보였다(30일 안 재게시를 '독창성' 감점으로 본다는 분석도).
RECENT_DAYS = 30


def registered(photo):
    """대체 사진 목록에 제대로 올라 있나 — subject 와 tags(비지 않은 목록)가 있어야 후보로 쓸 수 있다."""
    meta = json.loads(LIBRARY.read_text(encoding="utf-8")).get(photo)
    return (isinstance(meta, dict) and isinstance(meta.get("subject"), str) and meta["subject"].strip()
            and isinstance(meta.get("tags"), list) and any(isinstance(g, str) and g.strip() for g in meta["tags"]))


_HANGUL = re.compile(r"[가-힣]")


def _tokens(text):
    """낱말 — 영문·숫자와 한글 경계에서도 나눈다('AI가' → AI·가, 'IT업계' → IT·업계)."""
    return re.findall(r"[0-9A-Za-z]+|[가-힣]+", text or "")


def library(day, words="", skip=None, any_size=False, recent_days=RECENT_DAYS):
    """대체 표지 후보 [{photo, credit, focus, subject, tags, last, score}] — 주제어가 많이 맞는 순, 같으면 오래전에 쓴 순(아직 안 쓴 사진이 먼저).
    library.json 에 있고, 발행한 일반 호가 실제로 표지로 쓴 사진(출처·초점은 그 호의 content JSON) 또는 개선 루틴이 미리 눈으로 검수해
    출처(credit·photo_source)를 목록에 적어 둔 아직 안 쓴 사진(2026-10-19 — 돈 사진이 하나뿐이라 10/18 에 쓰자 10/19 '예금' 호가 핵심어 표지로 나갔다).
    최근 사용은 예비 호까지 센다.
    day 는 독자가 이 표지를 보는 날(그날까지 쓴 것을 센다), skip 은 만드는 호의 날짜(그 파일 자신은 뺀다, 기본 day).
    그 호의 카드 크기(common.card_height — 2026-11-07~ 3:4, 1080×1440)를 채우려면 10% 넘게 늘려야 하는 사진은 뺀다 — 빌드의 표지 검사가
    어차피 막는다(2026-11-11: 예비 호가 1920×1275 사진을 골라 7번 모두 표지 검사에 걸렸고 그날은 호가 없었다). any_size=True 는 목록 검사용."""
    import datetime as dt
    from edith.common import card_height, cover_photo_problem
    height = card_height(skip or day)
    lib = {k: v for k, v in json.loads(LIBRARY.read_text(encoding="utf-8")).items() if not k.startswith("_")}
    today = dt.date.fromisoformat(day)
    used = {}
    for f in sorted((ROOT / "content").glob("20*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        shown = (d.get("published_at_kst") or f.stem)[:10]   # 지난 날짜로 늦게 낸 예비 호는 실제로 낸 날(Codex 리뷰)
        if f.stem == (skip or day) or shown > day:
            continue
        # 표지 + 형식 3(12/03~) 소식 장 사진(사람이 고른 것 — 자동으로 고른 photo_auto 는 이미 목록 사진)
        cards = d.get("cards") or {}
        shots = [cards.get("cover") or {}] + [ci for ci in cards.get("issues") or [] if ci.get("photo") and not ci.get("photo_auto")]
        for cov in shots:
            if cov.get("photo") not in lib:
                continue
            u = used.setdefault(cov["photo"], {"credit": None, "focus": None, "last": shown})
            if not d.get("rewind") and not u["credit"]:   # 출처·초점은 처음 쓴 일반 호에서(예비 호는 그걸 다시 쓴 것)
                u["credit"], u["focus"] = cov.get("credit"), cov.get("focus")
            u["last"] = max(u["last"], shown)   # 예비 호도 '쓴 날'로 센다(연달아 같은 표지 막기, Codex 리뷰)
    toks = [t.lower() for t in _tokens(words)]   # 'ai'·'it' 도 AI·IT 태그에 맞게(Codex 리뷰)
    out = []
    for photo, meta in lib.items():
        u = used.get(photo)
        if meta.get("credit") and meta.get("photo_source") and not (u or {}).get("credit"):
            # 미리 검수한 사진 — 일반 호가 아직 안 썼으면(예비 호가 먼저 써도) 출처·초점은 목록에 적힌 것, 출처 주소가 없으면 받지 않는다
            u = {"last": None, **(u or {}), "credit": meta["credit"], "focus": (u or {}).get("focus") or meta.get("focus")}
        if not u or not u.get("credit") or not (ROOT / photo).exists():
            continue
        if not any_size and cover_photo_problem(str(ROOT / photo), height):   # 이 호의 표지 크기엔 작다(흐려진다)
            continue
        ago = (today - dt.date.fromisoformat(u["last"])).days if u["last"] else None
        if recent_days is not None and ago is not None and ago <= recent_days:   # 'RECENT_DAYS 안에 쓴 사진은 뺀다' — 그날 전 사진까지 뺀다(Codex 리뷰)
            continue
        tags = meta.get("tags", [])
        low = [g.lower() for g in tags]
        # 같은 낱말 2점, 조사·합성어로 붙은 한글 낱말 1점 — 한 글자 태그('일'·'설')는 '내일'·'시설'에, 영문 태그('ai')는 'mail' 에
        # 걸리므로 그대로 같을 때만(Codex 리뷰)
        score = sum(2 if t in low else 1 for t in toks
                    if t in low or (len(t) > 1 and _HANGUL.search(t)
                                    and any(len(g) > 1 and _HANGUL.search(g) and (t in g or g in t) for g in low)))
        out.append({"photo": photo, "credit": u["credit"], "focus": u.get("focus"), "subject": meta.get("subject", ""),
                    "tags": tags, "last": u["last"], "ago": ago, "score": score, "photo_source": meta.get("photo_source"),
                    "neutral": bool(meta.get("neutral")), "ai": bool(meta.get("ai"))})
    # 점수가 같으면 중립 사진(도시·출근길처럼 어느 주제에나 맞는 장면, library.json "neutral") 먼저 — 주제어가 하나도 안 맞을 때
    # 핵심어 표지 대신 쓰는 마지막 대안(2026-10-25 — 6일 사이 세 번 핵심어 표지, 10/23·10/24 회고).
    # 점수가 같으면 실사 사진을 AI 생성 사진(ai-*.jpg, 2026-11-01~ — 10/31 회고 '대체 사진이 바닥')보다 먼저 — 진짜 사진이 기본이다
    return sorted(out, key=lambda c: (-c["score"], c["ai"], not c["neutral"], -(c["ago"] if c["ago"] is not None else 10 ** 6)))


# 형식 3(2026-12-03~) 소식 장 사진(카드 v5 03·05~08) — 원고 cards.issues[].photo 가 비면 빌드가 이 목록에서 고른다(SPEC 3-3).
# 목록이 41장뿐이라 표지처럼 30일을 막으면 하루 다섯 장을 못 채운다 → 소식 장은 최근 7일 안에 쓴 사진만 피하고(표지·소식 장 모두 센다),
# 같은 호 안에서 겹치지 않게, 표지와 같은 사진은 쓰지 않는다. 맞는 사진이 없으면 중립 사진. 카드(1080×1440)를 10% 넘게 늘려야 하는 사진은 뺀다(D 풀사진 — 12/01 오후).
STORY_RECENT_DAYS = 7
STORY_PHOTO_H = 1440   # 카드 v5 D-2 는 사진이 카드 가득(1080×1440) — 표지와 같은 해상도 검사


def story_used(day):
    """{사진: day 전 STORY_RECENT_DAYS 일 안에 소식 장·표지로 마지막으로 쓴 날} — 원고(content)에 적힌 것만 센다."""
    import datetime as dt
    today = dt.date.fromisoformat(day)
    out = {}
    for f in sorted((ROOT / "content").glob("20*.json")):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", f.stem) or f.stem >= day:
            continue
        if (today - dt.date.fromisoformat(f.stem)).days > STORY_RECENT_DAYS:
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        cards = d.get("cards") or {}
        for p in [(cards.get("cover") or {}).get("photo")] + [ci.get("photo") for ci in cards.get("issues") or []]:
            if p:
                out[p] = max(out.get(p, ""), f.stem)
    return out


def story_photo(day, words="", taken=()):
    """소식 장 사진 하나 {photo, credit, focus, subject, score} — 없으면 None. taken = 이 호에서 이미 쓴 사진(표지 포함)."""
    from edith.common import cover_photo_problem
    recent = story_used(day)
    cands = [c for c in library(day, words, any_size=True, recent_days=None)
             if c["photo"] not in set(taken) and not cover_photo_problem(str(ROOT / c["photo"]), STORY_PHOTO_H)]
    if not cands:
        return None
    def rank(c):   # 맞는 사진 → 중립 사진 → (최근 7일 안) 맞는 사진 → 중립 → 주제와 상관없는 사진 — 풀사진이라 엉뚱한 사진(친환경 소식에 송편)이 가장 나쁘다
        old = c["photo"] not in recent
        return (0 if c["score"] and old else 1 if c["neutral"] and old else 2 if c["score"] else 3 if c["neutral"] else 4)
    cands.sort(key=lambda c: (rank(c), -c["score"], c["ai"], -(c["ago"] if c["ago"] is not None else 10 ** 6)))
    return cands[0]


def last_used(photo, day):
    """이 사진을 day 전에 표지로 쓴 가장 최근 날(예비 호 포함, 실제로 낸 날 기준) — 없으면 None. 빌드의 '표지 재사용' 경고용."""
    last = None
    for f in sorted((ROOT / "content").glob("20*.json")):
        if f.stem == day:
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        shown = (d.get("published_at_kst") or f.stem)[:10]
        if ((d.get("cards") or {}).get("cover") or {}).get("photo") == photo and shown <= day and (last is None or shown > last):
            last = shown
    return last


def cmd_library(words, use=None, day=None):
    # 07:00 KST 제작은 UTC 서버에선 아직 어제다 — 목록과 --use 가 같은 날짜로 계산돼야 번호가 같은 사진을 가리킨다(Codex 리뷰)
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from edith.common import now_kst
    day = day or now_kst().date().isoformat()
    cands = library(day, words)
    if not cands:
        print("✗ 대체 사진 후보가 없습니다 — 핵심어 표지로 진행하고 6단계 보고 '표지:' 줄에 사유를 적으세요.")
        return 1
    if use is None:
        for i, c in enumerate(cands, 1):
            when = f"마지막 사용 {c['last']}({c['ago']}일 전)" if c["last"] else "아직 안 쓴 사진(미리 검수)"
            print(f"[{i}] {c['photo']} — {c['subject']}{' ★중립' if c['neutral'] else ''}{' · AI 생성' if c['ai'] else ''} · 맞은 주제어 {c['score']} · {when}")
        if not cands[0]["score"]:
            print("  (주제어가 맞는 사진이 없습니다 — ★중립 사진(어느 주제에나 맞는 도시·출근길 장면)을 쓰세요. 중립 사진도 없을 때만"
                  " 핵심어 표지로 가고 보고 '표지:' 줄에 사유를 적으세요)")
        print("고른 번호를 --use N --date YYYY-MM-DD 로 다시 실행하면 cards.cover 조각이 나옵니다. 표지 PNG 를 원본 크기로 보고 확인하세요.")
        return 0
    if not 1 <= use <= len(cands):
        print(f"✗ --use 는 1~{len(cands)} 사이 번호여야 합니다(받은 값 {use})")
        return 2
    c = cands[use - 1]
    snippet = {"photo": c["photo"], "credit": c["credit"]}
    if c.get("focus"):
        snippet["focus"] = c["focus"]
    if c.get("photo_source"):
        snippet["photo_source"] = c["photo_source"]
    print(f"✓ 대체 사진: {c['photo']} — {c['subject']} ({c['last'] + ' 호에 쓴 사진' if c['last'] else '아직 안 쓴 사진 — 미리 검수'})")
    print(json.dumps(snippet, ensure_ascii=False))
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("query", nargs="?", default="", help="영어 검색어가 결과가 많다 (예: 'shopping mall crowd', 'delivery scooter')")
    ap.add_argument("--pick", type=int, help="내려받을 후보 번호")
    ap.add_argument("--date", help="YYYY-MM-DD — 저장 파일명")
    ap.add_argument("--slot", help="소식 장 번호(01~05) — 형식 3(12/03~) 사진 5장: 저장 파일명이 assets/photos/{날짜}-{번호}.jpg (표지는 빼고 그대로 {날짜}.jpg)")
    ap.add_argument("--allow-sa", action="store_true", help="CC BY-SA 사진도 후보에 넣는다(표지도 같은 라이선스가 될 수 있음)")
    ap.add_argument("--library", metavar="주제어", help="대체 사진 — 지난 호에서 검수한 사진을 한국어 주제어로 고른다")
    ap.add_argument("--use", type=int, help="--library 후보 번호")
    args = ap.parse_args()
    if args.library is not None:
        sys.exit(cmd_library(args.library, args.use, args.date))
    if not args.query:
        ap.error("검색어(query) 또는 --library 가 필요합니다")
    try:
        cands = search(args.query, allow_sa=args.allow_sa)
    except OSError as e:
        print(f"✗ 위키미디어 커먼즈에 접속하지 못했습니다({type(e).__name__}) — 네트워크 허용 목록에 "
              "*.wikimedia.org(commons·upload·thumb)가 있는지 확인하세요. 대체 사진: --library \"한국어 주제어\"")
        sys.exit(2)
    if not cands:
        why = ", ".join(f"{k} {v}장" for k, v in getattr(search, "skipped", {}).items() if v) or "검색 결과 없음"
        print(f"✗ 재사용 가능한 후보가 없습니다({why} 제외) — 더 일반적인 영어 검색어로 바꾸거나 대체 사진(--library \"한국어 주제어\")을 쓰세요.")
        sys.exit(1)
    if args.pick is None:
        for i, c in enumerate(cands, 1):
            print(f"[{i}] {c['title']} · {c['license']} · {c['artist']} · {c['size']}\n     {c['description']}\n     {c['page']}")
        return
    if not args.date:
        sys.exit("--pick 에는 --date 가 필요합니다")
    c = cands[args.pick - 1]
    try:
        url = download_url(c)
        data = _get(url)
    except OSError as e:
        # 위키미디어는 봇의 원본 요청을 막고 표준 크기 썸네일(thumb.wikimedia.org)만 허용한다
        print(f"✗ 사진을 내려받지 못했습니다({e}) — 네트워크 허용 목록에 thumb.wikimedia.org 가 있는지 확인하세요. "
              "대체 사진: --library \"한국어 주제어\"")
        sys.exit(2)
    ext = ".png" if urllib.parse.urlsplit(url).path.lower().endswith(".png") else ".jpg"
    dest = ROOT / "assets" / "photos" / (f"{args.date}-{int(args.slot):02d}{ext}" if args.slot else f"{args.date}{ext}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    credit = f"사진 = {c['artist']} / Wikimedia Commons ({c['license']})"
    print(f"✓ {dest.relative_to(ROOT)} 저장 ({dest.stat().st_size // 1024}KB) — Read 도구로 사진을 직접 보고 쓸지 결정하세요")
    print(json.dumps({"photo": str(dest.relative_to(ROOT)), "credit": credit, "photo_source": c["page"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
