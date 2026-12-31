#!/usr/bin/env python3
"""릴스에 쓸 실제 영상 찾기 — 낱말 하나로 '써도 되는' 소스를 한꺼번에 뒤진다.
(2026-12-26~, 운영자 12/25 '영상 소스범위를 최대한이아니라 완전 넓혀서 해줘'. 조건표는 RUNBOOK_NEWS_CLIP '쓸 수 있는 영상'.)

  python3 automation/find_clips.py "TikTok" --ko 틱톡          모든 소스에서 찾기(영어 낱말, 한국어 낱말은 직접 열어 볼 링크에)
  python3 automation/find_clips.py "supermarket" --only archive,loc --limit 10
  python3 automation/find_clips.py --new                       낱말 없이 — VOA 한국어·CCC·NASA·유럽연합·미국 상원의 최근 영상
  python3 automation/find_clips.py get voa:8237240             VOA 한국어 기사 번호(주소의 끝 숫자)로 1080p 주소
  python3 automation/find_clips.py words ccc:40c3-2813-youre-telling-me-a-qr-coded-this --find "logo"
  python3 automation/find_clips.py words nasa:<번호> --find christmas          NASA 영상 자막에서 그 말이 나온 시각
  python3 automation/find_clips.py get eu:I-299749             받을 주소(1080p, 원래 목소리)와 출처 문구
  python3 automation/find_clips.py get eu:I-299749 --from 182 --sec 15 OUT.mp4     그 대목만 잘라 받기(몇 초면 된다. --from 을 빼면 전체)
  python3 automation/find_clips.py "yawning animal" --only paper                    공개 논문에 붙은 영상(CC BY) — 받기는 get paper:PMC….1/파일이름
  python3 automation/find_clips.py words <상원 청문회 페이지> --find cookie          공식 영어 자막에서 그 말이 나온 시각

찾은 주소는 spec.json 의 src(또는 구간의 src)에 그대로 넣으면 된다 — 파일을 통째로 받지 않아도 된다.

지키는 것
  · 조건이 걸린 영상(일부만 허용·비상업·교육용·모든 권리 보유)은 목록에서 빼고 몇 건 뺐는지만 알린다. 동일조건(BY-SA)도 뺀다.
  · 그래도 화면 속 남의 것(방송 로고·영화 장면·노래)과 일반인 얼굴은 여기서 못 거른다 — 눈으로 보고 뺀다(기자·방청객 얼굴은 목소리만).
  · robots 나 로그인으로 자동 검색을 막은 곳(유튜브·나누리·공유마당·Coverr)은 두드리지 않고 사람이 열 링크만 준다.
    VOA 는 검색(/s?k=)과 지난 목록만 막아 두어, 코너 첫 장(/z/번호)과 기사(/a/번호)만 읽는다(2026-12-29 robots 확인).
"""
import argparse
import html
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date

UA = "Mozilla/5.0 (compatible; clip-finder/1.0)"
EU_API = "https://8hwk2cyeyb.execute-api.eu-west-1.amazonaws.com/parrotfish-prod/media/search"
ARCHIVE_COL = ("prelinger", "universal_newsreels", "FedFlix", "usgovfilms")   # 올린 사람이 붙인 'CC BY' 는 못 믿는다(영화 예고편·70년대 TV 광고에도 붙어 있다) — 관리되는 모음만
SENATE = {   # 위원회: (청문회 목록, 날짜가 제목 뒤에 오나)
    "법사위": ("https://www.judiciary.senate.gov/committee-activity/hearings", True),
    "상무위": ("https://www.commerce.senate.gov/hearings", True),
    "은행위": ("https://www.banking.senate.gov/hearings", False),
    "보건·교육·노동위": ("https://www.help.senate.gov/hearings", True),
    "국토안보위": ("https://www.hsgac.senate.gov/hearings/", True),
    "재무위": ("https://www.finance.senate.gov/hearings", True),
}
# senate.gov/isvp 가 쓰는 표(위원회 → 스트림 번호·이름, 2026-12-26 확인)
ISVP = {"aging": ("2036801", "aging"), "approps": ("2036802", "appropriations"), "armed": ("2036800", "armedservices"),
        "banking": ("2036799", "banking"), "budget": ("2036798", "budget"), "commerce": ("2036779", "commerce"),
        "energy": ("2036797", "energy"), "epw": ("2036783", "environment"), "finance": ("2036795", "finance_finance"),
        "foreign": ("2036794", "foreignrelations"), "govtaff": ("2036792", "hsgac"), "help": ("2036793", "help"),
        "judiciary": ("2036788", "judiciary"), "rules": ("2036787", "rules"), "smbiz": ("2036786", "smallbusiness"),
        "ag": ("2036803", "agriculture"), "jec": ("2036789", "jointeconomic")}
MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
# --new 에서 위로 올릴 소재 — 플랫폼·브랜드·소비·AI 서비스·돈(운영자가 정한 소재 순서, RUNBOOK_NEWS_CLIP '소재 고르기')
LIKE = re.compile(r"\b(digital|tech|AI|artificial|online|platforms?|social media|TikTok|Meta|Facebook|Instagram|Google|YouTube|Apple|Amazon|Microsoft|OpenAI|X|Roblox|Snap|"
                  r"Shein|Temu|AliExpress|IKEA|Netflix|consumers?|privacy|data|surveillance|prices?|pricing|ads?|advertis\w+|brands?|retail\w*|food|airlines?|tickets?|streaming|"
                  r"gaming|scams?|fraud|competition|antitrust|monopol\w+|crypto\w*|credit cards?|fees?|fashion|cosmetics|tourism|jobs?|wages?)\b", re.I)
VOA = "https://www.voakorea.com"
VOA_ZONES = {"8567": "오늘의 바이브", "8547": "알고 나면 달라지는 오늘", "8545": "구석구석 USA", "6632": "비디오 리포트", "8562": "인물 포커스"}   # 앞 코너일수록 우리 소재(거리의 유행·생활)
VOA_NO = re.compile(r"북한|탈북|미군|주한|대북|핵|미사일|공습|제재|안보|동맹|의회|의원|대통령|대사|외교|군사|인권|전쟁|쿠바|이란|러시아|우크라|재난|참사")   # 정치·군사는 우리 소재가 아니다
CCC = "https://api.media.ccc.de/public"
NASA_API, NASA_NEW = "https://images-api.nasa.gov/search", "https://images-assets.nasa.gov/recent.json"   # 뒤의 것은 영상 도서관 첫 화면의 '새로 올라온 것'(사진과 섞여 있다)
SRC_KO = {"voa": "미국의소리(VOA) 한국어 — 서울 거리에서 찍은 요즘 유행", "ccc": "독일 CCC 기술 발표(무대·시연)", "eu": "유럽연합(집행위·의회·법원)", "senate": "미국 상원 청문회", "archive": "옛 광고·교육 영화·뉴스릴(인터넷 아카이브)",
          "loc": "미국 의회도서관 옛 극장 광고·필름", "nasa": "NASA(우주정거장 생활·실험·우주유영·로켓)", "commons": "위키미디어 공용",
          "paper": "공개 논문에 붙은 영상(동물·사람 행동·착시·로봇)"}


def fetch(url, timeout=22, again=0, where=False):
    """again: 429·503 이면 그만큼 쉬었다가 한 번만 더(의회도서관·위키미디어는 잠깐씩 막힌다). where: (글, 옮겨 간 주소)를 돌려준다."""
    q = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(q, timeout=timeout) as r:
            text = r.read().decode("utf-8", "replace")
            return (text, r.geturl()) if where else text
    except urllib.error.HTTPError as e:
        if again and e.code in (429, 503, 520):
            time.sleep(again)
            return fetch(url, timeout, where=where)
        raise


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(str(s or ""))))).strip()


def mmss(sec):
    try:
        sec = int(float(sec))
    except (TypeError, ValueError):
        return str(sec or "")
    return f"{sec // 60}:{sec % 60:02d}" if sec else ""


# ── 유럽연합 시청각 포털 ─────────────────────────────────────────────
def eu_file(files):
    """1080p 가운데 원래 목소리(qaa·INT). 480p·720p 는 소리가 없고 eng·fre 는 통역 소리라 쓰지 않는다."""
    mp4 = [f for f in files or [] if str(f.get("type", "")).startswith("H264_1080")]
    mp4.sort(key=lambda f: ("qaa" not in f["url"], f.get("language") != "INT"))
    return mp4[0]["url"].split("?")[0] if mp4 else ""


def eu_parse(d):
    out, cut = [], 0
    for x in d.get("items") or []:
        c = x.get("copyright") or {}
        own = any("Europe" in h.get("content", "") or "Europä" in h.get("content", "") for h in c.get("holders") or [])
        if c.get("scopes") or not own or not x.get("isDownloadable") or str(x.get("embargo") or "").strip():
            cut += 1
            continue
        lang = lambda xs: next((clean(t["content"]) for t in xs or [] if t.get("language") == "EN"), clean((xs or [{}])[0].get("content")))
        t, s = lang(x.get("titles")), lang(x.get("summaries"))
        who = ", ".join(p.get("title", "") for p in (x.get("personalities") or [])[:3])
        ref = x["reference"]
        out.append({"id": f"eu:{ref}", "date": str(x.get("startDateTime") or "")[:10], "len": mmss(x.get("duration")),
                    "title": (f"{s} ({t})" if s and re.search(r"briefing|Point de presse|EP News", t) else f"{t} · {s}" if s else t) + (f" · {who}" if who else ""),
                    "cond": "CC BY 4.0", "page": f"https://audiovisual.ec.europa.eu/en/media/video/{ref}", "file": eu_file(x.get("solrVideoFiles")),
                    "credit": f"영상: © European Union, {c.get('year') or str(x.get('startDateTime'))[:4]}, CC BY 4.0({ref}) · 편집·번역 EDIT H"})
    return out, cut


def eu(q, n):
    p = {"mediaType": "VIDEO", "sortField": "search_date", "sortFieldDirection": "desc", "offset": 1, "limit": max(20, n * 2)}
    if q:
        p["keywords"] = q
    return eu_parse(json.loads(fetch(EU_API + "?" + urllib.parse.urlencode(p))))


# ── 미국 상원 위원회 ────────────────────────────────────────────────
def us_date(text, last=True, today=None):
    """청문회 목록의 날짜 → YYYY-MM-DD. 12/16/26 · 09/30/2026 · 09.24.2026 · Tuesday, December 15(연도 없음) · …-11-10-2026"""
    today = today or date.today()
    hit = []
    for m in re.finditer(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})[/.-](20\d\d|\d\d)(?!\d)|\b([A-Z][a-z]{2})[a-z]*\.? (\d{1,2})(?:, (20\d\d))?\b", text):
        if m.group(1):
            mo, dd, yy = int(m.group(1)), int(m.group(2)), int(m.group(3))
        else:
            mo, dd, yy = MONTHS.get(m.group(4).lower(), 0), int(m.group(5)), int(m.group(6) or 0)
            yy = yy or (today.year - 1 if mo > today.month + 1 else today.year)
        if 1 <= mo <= 12 and 1 <= dd <= 31:
            hit.append(f"{yy if yy > 99 else 2000 + yy}-{mo:02d}-{dd:02d}")
    return (hit[-1] if last else hit[0]) if hit else ""


def senate_parse(s, name, after=False, today=None):
    out, seen = [], set()
    for m in re.finditer(r'<a[^>]+href="((?:https?://[a-z.]+senate\.gov)?/(?:committee-activity/hearings|hearings|meetings)/[^"#?]{12,})"[^>]*>(.*?)</a>', s, re.S):
        url = m.group(1)
        t = re.sub(r"^(?:(?:TIME|LOCATION|DATE) CHANGE|CONTINUATION|RESCHEDULED): |^\d{1,2}:\d\d [AP]M · (?:(?:Full Committee|Subcommittee) )?Hearing (?=\S)", "", clean(m.group(2)))
        if len(t) < 14 or url in seen or re.search(r"witness|business-meeting|executive-(session|business)|markup|nominat", url + t.lower()):
            continue
        seen.add(url)
        text = lambda x: re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>?", " ", x)))
        d = us_date(re.sub(r"[/-]+$", "", url)[-10:], today=today) or (us_date(text(s[m.end():m.end() + 6000]), last=False, today=today) if after else us_date(text(s[max(0, m.start() - 6000):m.start()]), today=today))
        out.append({"id": f"senate:{url}", "date": d, "len": "", "title": f"{t} ({name})", "cond": "미국 정부 저작물(상원 공식 중계)", "page": url, "file": "",
                    "credit": f"영상: 미국 상원 {name} 공식 중계({d}, 미국 정부 저작물) · 번역 EDIT H"})
    return out


def senate_sure(x, page=None, today=None):
    """보여 줄 청문회만 — 페이지를 열어 날짜(영상 파일 이름의 월일년)와 영상 주소를 확정한다. 목록의 날짜는 위아래 줄과 섞일 수 있다."""
    try:
        h = fetch(x["page"]) if page is None else page
    except Exception:
        return x
    x["file"] = isvp(h)
    m = re.search(r"/[a-z]+(\d\d)(\d\d)(\d\d)[a-z]?\d?/master", x["file"])
    d = f"20{m.group(3)}-{m.group(1)}-{m.group(2)}" if m else us_date(" ".join(re.findall(r"Date:?\s*(?:[A-Z][a-z]+day, )?([A-Z][a-z]+ \d{1,2}, 20\d\d)", clean(h))[:1]), today=today)
    if d:
        x["credit"], x["date"] = x["credit"].replace(f"({x['date']},", f"({d},"), d
    if not x["file"]:
        x["cond"] += " · 영상 주소는 페이지에서 직접"
    return x


def senate(q, n):
    def one(it):
        name, (u, after) = it
        try:
            base = re.match(r"https://[^/]+", u).group(0)
            got = senate_parse(fetch(u), name, after)
            for g in got:
                if g["page"].startswith("/"):
                    g["page"] = base + g["page"]
                    g["id"] = "senate:" + g["page"]
            return got
        except Exception:
            return []
    with ThreadPoolExecutor(6) as ex:
        every = [x for r in ex.map(one, SENATE.items()) for x in r]
    today = date.today().isoformat()
    every = [x for x in every if not x["date"] or x["date"] <= today]
    words = [w.lower() for w in re.findall(r"[A-Za-z]{2,}", q or "")]
    got = [x for x in every if not words or any(re.search(rf"\b{re.escape(w)}", x["title"].lower()) for w in words)]
    note = "" if got or not words else f"최근 청문회 {len(every)}건의 제목에는 그 말이 없어요. --new 로 제목을 훑고, 고른 청문회는 words 로 자막에서 찾아요"
    return sorted(got, key=lambda x: x["date"], reverse=True), 0, note


def isvp(page_html):
    """청문회 페이지 → 스트림 주소(m3u8). 못 찾으면 ''."""
    m = re.search(r"senate\.gov/isvp/?\?([^\"'\s]+)", html.unescape(page_html))
    p = urllib.parse.parse_qs(html.unescape(m.group(1))) if m else {}
    comm, fn = (p.get("comm") or [""])[0], (p.get("filename") or [""])[0]
    if comm not in ISVP or not re.fullmatch(r"[A-Za-z0-9_-]+", fn):
        return ""
    return "https://www-senate-gov-media-srs.akamaized.net/hls/live/{}/{}/{}/master.m3u8".format(*ISVP[comm], fn)


# ── 옛 필름 ─────────────────────────────────────────────────────────
def archive_parse(d):
    out, cut = [], 0
    for x in (d.get("response") or {}).get("docs") or []:
        lic = str(x.get("licenseurl") or "")
        if lic and "publicdomain" not in lic and not re.search(r"/by/\d", lic):
            cut += 1
            continue
        first = lambda v: v[0] if isinstance(v, list) and v else v or ""
        who = first(x.get("sponsor"))
        out.append({"id": f"archive:{x['identifier']}", "date": str(x.get("year") or first(x.get("date")))[:4], "len": str(first(x.get("runtime"))),
                    "title": first(x.get("title")) + (f" · 만든 곳 {who}" if who else ""), "cond": "퍼블릭 도메인" if "publicdomain" in lic else "조건 표시 없음 — 페이지에서 확인",
                    "page": f"https://archive.org/details/{x['identifier']}", "file": "",
                    "credit": f"영상: ‘{first(x.get('title'))}’({str(x.get('year') or '')}), 인터넷 아카이브(퍼블릭 도메인) · 번역 EDIT H"})
    return out, cut


def archive(q, n):
    col = " OR ".join(f"collection:{c}" for c in ARCHIVE_COL)
    p = [("q", f"({q or 'advertising'}) AND mediatype:movies AND ({col})"), ("sort[]", "downloads desc"), ("rows", str(n * 2)), ("output", "json")]
    p += [("fl[]", f) for f in ("identifier", "title", "date", "year", "licenseurl", "runtime", "sponsor")]
    return archive_parse(json.loads(fetch("https://archive.org/advancedsearch.php?" + urllib.parse.urlencode(p))))


def loc_parse(d):
    out = []
    for x in d.get("results") or []:
        m = re.search(r"/item/([\w-]+)", str(x.get("id")))
        if not m or "video" not in str(x.get("online_format")):
            continue
        desc = x.get("description")
        out.append({"id": f"loc:{m.group(1)}", "date": str(x.get("date") or "")[:4], "len": "", "title": clean(x.get("title")) + " · " + clean(desc[0] if isinstance(desc, list) and desc else desc)[:150],
                    "cond": "의회도서관 ‘자유롭게 쓸 수 있음’ 모음 — 항목의 Rights 한 번 확인", "page": f"https://www.loc.gov/item/{m.group(1)}/", "file": "",
                    "credit": f"영상: ‘{clean(x.get('title'))[:60]}’({str(x.get('date') or '')[:4]}), 미국 의회도서관 · 번역 EDIT H"})
    return out, 0


def loc(q, n):   # robots 가 5초에 한 번을 부탁한다 — 한 번만 부른다. 가끔 503 이라 한 번 더는 사람이
    return loc_parse(json.loads(fetch(f"https://www.loc.gov/collections/national-screening-room/?q={urllib.parse.quote(q or 'advertising')}&fo=json&c={n}", 25, again=6)))


def nasa_parse(d):
    out = []
    for i in (d.get("collection") or {}).get("items") or []:
        x = i["data"][0]
        out.append({"id": f"nasa:{x['nasa_id']}", "date": str(x.get("date_created"))[:10], "len": "", "title": clean(x.get("title")), "cond": "미국 정부 저작물(NASA 로고로 광고처럼 쓰지 않기)",
                    "page": f"https://images.nasa.gov/details/{urllib.parse.quote(x['nasa_id'])}", "file": "", "credit": f"영상: NASA({str(x.get('date_created'))[:4]})"})
    return out, 0


def nasa_new(*got, today=None):
    """'새로 올라온 것' + 올해 우주비행사 영상 → 최근 것부터. 사진과, 날짜를 앞날로 잘못 적은 것은 뺀다."""
    today, rows = str(today or date.today()), {}
    for d in got:
        items = [i for i in (d.get("collection") or d).get("items") or [] if i["data"][0].get("media_type") == "video"]
        for x in nasa_parse({"collection": {"items": items}})[0]:
            if x["date"] <= today:
                rows.setdefault(x["id"], x)
    return sorted(rows.values(), key=lambda x: x["date"], reverse=True)


def nasa(q, n):
    if q:
        return nasa_parse(json.loads(fetch(f"{NASA_API}?q={urllib.parse.quote(q)}&media_type=video&page_size={n}")))
    with ThreadPoolExecutor(2) as ex:   # 낱말이 없으면 최근 영상
        return nasa_new(*ex.map(lambda u: json.loads(fetch(u, 40)), (NASA_NEW, f"{NASA_API}?q=astronauts&media_type=video&year_start={date.today().year}&page_size=100"))), 0


def commons_parse(d):
    out, cut = [], 0
    for x in ((d.get("query") or {}).get("pages") or {}).values():
        v = (x.get("videoinfo") or [{}])[0]
        meta = v.get("extmetadata") or {}
        lic = clean((meta.get("LicenseShortName") or {}).get("value"))
        if not re.match(r"(cc0|public domain|pd|cc by \d)", lic, re.I) or (v.get("height") or 0) < 480:
            cut += 1
            continue
        who = clean((meta.get("Artist") or {}).get("value"))[:50]
        name = x["title"].split(":", 1)[-1]
        out.append({"id": f"commons:{name}", "date": clean((meta.get("DateTimeOriginal") or {}).get("value"))[:10] or str(v.get("timestamp"))[:10], "len": mmss(v.get("duration")),
                    "title": re.sub(r"\.\w+$", "", name) + f" · {who}", "cond": lic, "page": v.get("descriptionurl", ""), "file": v.get("url", ""), "credit": f"영상: {who}, {lic}(위키미디어 공용)"})
    return out, cut


def commons(q, n):
    p = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": 6, "gsrlimit": n * 3, "gsrsearch": f"filetype:video {q or 'market'}",
         "prop": "videoinfo", "viprop": "url|extmetadata|size|mime|timestamp"}
    return commons_parse(json.loads(fetch("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(p), again=6)))


def voa_parse(page, zone):
    """코너 첫 장 → 기사들. 정치·군사 소식은 뺀다."""
    out, cut = [], 0
    for li in re.findall(r"<li\b.*?</li>", page, re.S):
        a, d = re.search(r'href="/a/(?:[^"/]+/)?(\d+)\.html"', li), re.search(r"(\d{4})\D+(\d{1,2})\D+(\d{1,2})", html.unescape(clean((re.search(r'<span class="date[^>]*>(.*?)</span>', li, re.S) or ["", ""])[1])))
        t = re.search(r'<h4[^>]*title="([^"]*)"', li)
        if not (a and d and t) or any(x["id"] == f"voa:{a.group(1)}" for x in out):
            continue
        title = clean(html.unescape(t.group(1)))
        if VOA_NO.search(title):
            cut += 1
            continue
        day = "%s-%02d-%02d" % (d.group(1), int(d.group(2)), int(d.group(3)))
        out.append({"id": f"voa:{a.group(1)}", "date": day, "len": "", "title": f"{title} ({zone})", "cond": "퍼블릭 도메인 — VOA 가 직접 찍은 화면만('출처: 인스타그램'·지도·AP·AFP·로이터 화면과 방송 배경음악은 빼기)",
                    "page": f"{VOA}/a/{a.group(1)}.html", "file": "", "credit": f"영상: 미국의소리(VOA) 한국어, {day}(퍼블릭 도메인)"})
    return out, cut


def voa(q, n):   # 낱말 검색은 robots 가 막아서 코너 첫 장의 제목에서만 고른다
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(lambda z: voa_parse(fetch(f"{VOA}/z/{z}"), VOA_ZONES[z]), VOA_ZONES))
    rows = [x for r, _ in got for x in r]
    return [x for x in rows if not q or re.search(re.escape(q), x["title"], re.I)], sum(c for _, c in got)


def ccc_parse(d, today=None):
    out = []
    for x in d.get("events") or []:
        who = ", ".join(x.get("persons") or [])
        out.append({"id": f"ccc:{x['slug']}", "date": str(x.get("date") or x.get("release_date") or "")[:10], "len": mmss(x.get("duration") or x.get("length")), "title": f"{clean(x['title'])} · {who} · {x.get('view_count') or 0:,}회 ({x.get('original_language')})",
                    "views": x.get("view_count") or 0, "cond": "CC BY 4.0 이 많다 — get 이 발표마다 표시를 확인한다", "page": x.get("frontend_link") or f"https://media.ccc.de/v/{x['slug']}", "file": "",
                    "credit": f"영상: {who} ‘{clean(x['title'])}’, media.ccc.de"})
    return sorted(out, key=lambda r: -r["views"]), 0


def ccc(q, n):
    return ccc_parse(json.loads(fetch(f"{CCC}/events/search?q={urllib.parse.quote(q)}" if q else f"{CCC}/events/recent")))


PMC = "https://pmc-oa-opendata.s3.amazonaws.com/"   # 미국 국립의학도서관이 연 공개 논문 저장소 — 논문 화면(pmc…/bin/)은 로봇 확인이 떠서 두드리지 않는다


def paper_parse(d, files):
    """공개 논문 검색 결과 + files(논문 번호 → [(키, 크기)]) → 영상이 딸린 것만. 비상업·변경 금지·동일조건은 뺀다."""
    out, cut = [], 0
    for x in (d.get("resultList") or {}).get("result") or []:
        num = str(x.get("pmcid") or "")
        if (x.get("license") or "").lower() not in ("cc by", "cc0"):
            cut += 1
            continue
        clips = [(k, b) for k, b in files(num) if re.search(r"\.(mp4|mov|avi|m4v|mpg|wmv)$", k, re.I)] if num else []
        who = clean(x.get("authorString")).rstrip(".")
        who = who.split(",")[0] + (" 외" if "," in who else "")
        for k, b in clips[:4]:
            out.append({"id": f"paper:{k}", "date": str(x.get("firstPublicationDate") or x.get("pubYear") or ""), "len": f"{b / 1e6:.0f}MB", "title": f"{clean(x.get('title'))} · {who}",
                        "cond": f"{x['license'].upper()} — 찍은 해는 논문 본문(Methods)에서. 실험에 참가한 사람 얼굴은 쓰지 않는다", "page": f"https://pmc.ncbi.nlm.nih.gov/articles/{num}/", "file": PMC + urllib.parse.quote(k), "credit": f"영상: {who}({x.get('pubYear')}), {x['license'].upper()}"})
    return out, cut


def paper_files(num):
    s = fetch(f"{PMC}?list-type=2&prefix={num}.", 15)
    got = {}
    for a, b in re.findall(r"<Key>(.*?)</Key>.*?<Size>(\d+)</Size>", s, re.S):   # 고쳐 낸 논문은 판(.1 .2)마다 같은 파일이 있다 — 새 판만
        a = html.unescape(a)
        v, name = int((re.match(r"PMC\d+\.(\d+)/", a) or [0, 0])[1]), a.split("/", 1)[-1]
        if v >= got.get(name, (-1,))[0]:
            got[name] = (v, a, int(b))
    return [(a, b) for _, a, b in got.values()]


def paper(q, n):   # 동물·사람 행동·착시·로봇 — 연구자가 찍어 논문에 붙인 영상
    ask = f'({q}) AND (video OR movie) AND OPEN_ACCESS:y AND LICENSE:"cc by" AND HAS_SUPPL:y'
    d = json.loads(fetch("https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode({"query": ask, "format": "json", "resultType": "core", "pageSize": 24})))
    nums = [str(x.get("pmcid")) for x in (d.get("resultList") or {}).get("result") or [] if x.get("pmcid")]

    def safe(num):
        try:
            return paper_files(num)
        except Exception:
            return []
    with ThreadPoolExecutor(6) as ex:
        got = dict(zip(nums, ex.map(safe, nums)))
    return paper_parse(d, lambda num: got.get(num, []))


FIND = {"voa": voa, "ccc": ccc, "paper": paper, "eu": eu, "senate": senate, "archive": archive, "loc": loc, "nasa": nasa, "commons": commons}


def by_hand(q, ko):
    """자동 검색을 막았거나 로그인이 필요한 곳 — 사람(또는 어사이드)이 열어 볼 링크."""
    e, k = urllib.parse.quote(q or ko or ""), urllib.parse.quote(ko or q or "")
    return [("유튜브 — ‘크리에이티브 커먼즈’만 걸러 보기(영상 설명에 CC BY 표시가 있는지 한 번 더)", f"https://www.youtube.com/results?search_query={e}&sp=EgIwAQ%253D%253D"),
            ("KTV 나누리 — 정부 행사·인터뷰(로그인 뒤 받기, 제1유형만)", f"https://nanuri.ktv.go.kr/collection/contentCollectionList.do?searchKeyword={k}"),
            ("공유마당 — 저작권이 끝났거나 기증된 우리 영상(만료·CC BY·기증)", f"https://gongu.copyright.or.kr/gongu/wrt/wrtCl/listWrtVideo.do?menuNo=200026&searchWrd={k}"),
            ("미국의 소리(VOA) 한국어 지난 영상 — 기사 주소 끝 번호를 get voa:번호 에(VOA 가 직접 찍은 것만)", f"https://www.voakorea.com/s?k={k}"),
            ("Coverr — 장면 채우기(사람 말 없음, AI 로 만든 것은 빼기)", f"https://coverr.co/s?q={e}")]


# ── 받기 ───────────────────────────────────────────────────────────
def resolve(ref):
    """소스:번호(또는 상원 청문회 페이지 주소) → (영상 주소, 출처 문구)."""
    if ref.startswith("http") and "senate.gov" in ref:
        ref = "senate:" + ref
    src, _, key = ref.partition(":")
    if src == "voa":
        page = fetch(f"{VOA}/a/{key}.html")
        u = next((m for t in ("1080p", "720p") for m in re.findall(r'https://voa-video-ns\.akamaized\.net/[^"?&]+_%s\.mp4' % t, page)), "")
        day = (re.search(r'datePublished"\s*:\s*"(\d{4}-\d\d-\d\d)', page) or ["", ""])[1]
        if not u:
            raise SystemExit(f"✗ {VOA}/a/{key}.html 에 내려받을 영상이 없어요")
        return u, f"영상: 미국의소리(VOA) 한국어, {day}(퍼블릭 도메인)"
    if src == "ccc":
        x = json.loads(fetch(f"{CCC}/events/{urllib.parse.quote(key)}"))
        if not re.search(r"creativecommons\.org/licenses/by/\d", x.get("description") or ""):
            raise SystemExit("✗ 발표 설명에 CC BY 표시가 없어요 — 쓰지 않아요")
        own = str(x.get("original_language") or "")
        mp4 = [r for r in x.get("recordings") or [] if r.get("mime_type") == "video/mp4"]
        mp4.sort(key=lambda r: (r.get("language") != own, -(r.get("width") or 0)))   # 통역 없이 원래 말만 든 파일부터
        return mp4[0]["recording_url"], f"영상: {', '.join(x.get('persons') or [])} ‘{clean(x['title'])}’({x.get('conference_title')}, media.ccc.de), CC BY 4.0 · 번역·편집 EDIT H"
    if src == "eu":
        got, _ = eu_parse(json.loads(fetch(EU_API + "?" + urllib.parse.urlencode({"mediaType": "VIDEO", "references": key, "offset": 1, "limit": 3}))))
        if got and got[0]["file"]:
            return got[0]["file"], got[0]["credit"]
        raise SystemExit(f"✗ {key} 를 못 찾았거나 이용 조건이 걸린 영상이에요 — https://audiovisual.ec.europa.eu/en/media/video/{key} 에서 확인")
    if src == "senate":
        u = isvp(fetch(key))
        if not u:
            raise SystemExit("✗ 페이지에 상원 재생기 주소가 없어요 — 브라우저로 열어 재생기 주소의 comm·filename 을 보고 RUNBOOK_NEWS_CLIP 의 주소 틀에 넣어요")
        return u, "영상: 미국 상원 공식 중계(미국 정부 저작물) · 번역 EDIT H"
    if src == "archive":
        fs = json.loads(fetch(f"https://archive.org/metadata/{urllib.parse.quote(key)}/files"))["result"]
        size = lambda f: (int(f.get("width") or 0) * int(f.get("height") or 0), f.get("format") == "h.264", int(f.get("size") or 0))   # 파일이 큰 'edit' 판이 오히려 320×240 인 항목이 있다
        mp4 = sorted((f for f in fs if f["name"].lower().endswith(".mp4")), key=size, reverse=True)
        if not mp4:
            raise SystemExit("✗ mp4 가 없는 항목이에요")
        return f"https://archive.org/download/{key}/{urllib.parse.quote(mp4[0]['name'])}", f"영상: 인터넷 아카이브 ‘{key}’(퍼블릭 도메인) · 번역 EDIT H"
    if src == "loc":
        d = json.loads(fetch(f"https://www.loc.gov/item/{key}/?fo=json", 40))
        u = next((r["video"] for r in d.get("resources") or [] if r.get("video")), "")
        rights = clean(str((d.get("item") or {}).get("rights") or ""))[:300]
        if rights:
            print("  권리 안내:", rights)
        return u, "영상: 미국 의회도서관 · 번역 EDIT H"
    if src == "paper":
        num = key.split(".")[0]
        d = json.loads(fetch("https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode({"query": f"PMCID:{num}", "format": "json", "resultType": "core"})))
        got, _ = paper_parse(d, lambda _: [(key, 0)])
        if not got:
            raise SystemExit(f"✗ {num} 의 이용 조건이 CC BY·CC0 가 아니거나 영상이 아니에요 — 쓰지 않아요")
        return got[0]["file"], got[0]["credit"]
    if src == "nasa":
        fs = json.loads(fetch(f"https://images-assets.nasa.gov/video/{urllib.parse.quote(key)}/collection.json"))
        mp4 = [f for f in fs if f.endswith(".mp4")]
        u = next((f for t in ("~orig", "~large", "~medium") for f in mp4 if t in f), mp4[0] if mp4 else "")
        return urllib.parse.quote(u.replace("http://", "https://"), safe=":/~%"), "영상: NASA"
    if src == "commons":
        d = json.loads(fetch("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode({"action": "query", "format": "json", "titles": "File:" + key, "prop": "videoinfo", "viprop": "url|extmetadata|size|timestamp"})))
        got, _ = commons_parse(d)
        if got:
            return got[0]["file"], got[0]["credit"]
    raise SystemExit(f"✗ 모르는 소스이거나 못 찾았어요: {ref} — 소스는 {', '.join(FIND)}")


def get(ref, out=None, start=None, sec=None):
    url, credit = resolve(ref)
    print(f"주소  {url}\n출처  {credit}")
    if not out:
        return url
    cut = (["-ss", str(start)] if start is not None else []) + ["-i", url] + (["-t", str(sec)] if sec else [])
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *cut, "-c", "copy", "-movflags", "+faststart", out], check=True, timeout=1500)
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration", "-of", "json", out], capture_output=True, text=True).stdout
    j = json.loads(r)
    v = next((s for s in j["streams"] if s["codec_type"] == "video"), {})
    sound = any(s["codec_type"] == "audio" for s in j["streams"])
    print(f"받음  {out} · {v.get('width')}×{v.get('height')} · {float(j['format']['duration']):.1f}초 · 소리 {'있음' if sound else '없음 — 다른 파일을 골라요'}")
    return url


# ── 상원 공식 자막 ──────────────────────────────────────────────────
def vtt_lines(text, base=0.0):
    """vtt → [(초, 글)]. 굴러가며 되풀이되는 줄은 한 번만."""
    out = []
    for m in re.finditer(r"(?:(\d+):)?(\d\d):(\d\d)\.(\d{3}) --> [^\n]*\n(.*?)(?:\n\n|\Z)", text.replace("\r", ""), re.S):
        t = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3)) + int(m.group(4)) / 1000 + base
        for ln in m.group(5).split("\n"):
            ln = clean(ln)
            if ln and all(ln != x for _, x in out[-4:]):
                out.append((t, ln))
    return out


def show(lines, find, around=2):
    rx, last = re.compile(find, re.I), -9
    for i, (t, ln) in enumerate(lines):
        if rx.search(ln) and i > last + around:
            last = i
            print(f"\n[{t:.1f}초]", " / ".join(x for _, x in lines[max(0, i - around):i + around + 1]))


def words(ref, find=None, around=2):
    if ref.startswith("ccc:"):
        x = json.loads(fetch(f"{CCC}/events/{urllib.parse.quote(ref[4:])}"))
        u = next((r["recording_url"] for r in x.get("recordings") or [] if r.get("mime_type") == "text/vtt"), "")
        if not u:
            raise SystemExit("✗ 자막이 없는 발표예요 — 소리를 받아써서(reel_kit.py hear) 찾아요")
        lines = vtt_lines(fetch(u.replace("//cdn.media.ccc.de/", "//static.media.ccc.de/media/")))
        print(f"자막 {len(lines)}줄 · {x.get('frontend_link')}")
        if find:
            show(lines, find, around)
        return lines
    if ref.startswith("nasa:"):
        key = ref[5:]
        u = next((f for t in (".vtt", ".srt") for f in json.loads(fetch(f"https://images-assets.nasa.gov/video/{urllib.parse.quote(key)}/collection.json")) if f.endswith(t)), "")
        if not u:
            raise SystemExit("✗ 자막이 없는 영상이에요 — 소리를 받아써서(reel_kit.py hear) 찾아요")
        lines = vtt_lines(re.sub(r"(\d\d),(\d{3})", r"\1.\2", fetch(urllib.parse.quote(u.replace("http://", "https://"), safe=":/~%"))))   # srt 는 소수점이 쉼표다
        print(f"자막 {len(lines)}줄 · https://images.nasa.gov/details/{urllib.parse.quote(key)}")
        if find:
            show(lines, find, around)
        return lines
    url, _ = resolve(ref)
    head, url = fetch(url, where=True)   # 끝난 청문회는 보관 서버로 넘어간다 — 자막 주소는 넘어간 곳 기준
    m = re.search(r'TYPE=SUBTITLES[^\n]*URI="([^"]+)"', head)
    if not m:
        raise SystemExit("✗ 공식 자막이 없는 영상이에요 — 소리를 받아써서(faster-whisper) 찾아요")
    tr = urllib.parse.urljoin(url, m.group(1))
    segs = [urllib.parse.urljoin(tr, x) for x in fetch(tr).splitlines() if x and not x.startswith("#")]
    with ThreadPoolExecutor(8) as ex:
        parts = list(ex.map(lambda u: fetch(u), segs))
    lines = []
    for p in parts:
        for t, ln in vtt_lines(p):
            if all(ln != x for _, x in lines[-4:]):
                lines.append((t, ln))
    print(f"자막 {len(lines)}줄 · {url}")
    if not find:
        return lines
    show(lines, find, around)
    return lines


def search(q, ko="", only=None, n=6):
    names = [s for s in FIND if not only or s in only]
    if not q:
        names = [s for s in names if s in ("voa", "ccc", "nasa", "eu", "senate")]

    def one(s):
        try:
            rows, cut, *note = FIND[s](ko if s == "voa" else q, n if q else max(n, 40))
            if not q and s not in ("voa", "ccc", "nasa"):   # 최근 영상 — 우리 독자가 볼 만한 것부터(날짜 순서는 그 안에서 그대로)
                rows = sorted(rows, key=lambda x: not LIKE.search(re.sub(r" \([^()]*\)( ·.*)?$", "", x["title"])))
            if s == "senate":
                with ThreadPoolExecutor(6) as ex:
                    rows[:n] = list(ex.map(senate_sure, rows[:n]))
            return s, (rows, cut), note[0] if note else None
        except urllib.error.HTTPError as e:
            return s, ([], 0), f"지금 막힘({e.code})"
        except Exception as e:
            return s, ([], 0), f"열리지 않음({type(e).__name__})"
    with ThreadPoolExecutor(len(names) or 1) as ex:
        got = list(ex.map(one, names))
    for s, (rows, cut), err in got:
        print(f"\n■ {SRC_KO[s]} — " + (err or f"{len(rows)}건" + (f"(조건이 걸려 뺀 것 {cut}건)" if cut else "")))
        for x in rows[:n]:
            print(f"  [{x['id']}] {' · '.join(v for v in (x['date'], x['len']) if v)}\n      {x['title'][:200]}\n      {x['cond']} · {x['page']}")
    if q or ko:
        print("\n■ 직접 열어 볼 곳(자동 검색을 막았거나 로그인이 필요해요)")
        for name, u in by_hand(q, ko):
            print(f"  {name}\n      {u}")
    print("\n받기: python3 automation/find_clips.py get <대괄호 안 번호> --from 초 --sec 초 OUT.mp4   ·   화면 속 남의 영상·노래와 일반인 얼굴은 눈으로 보고 빼요")
    return got


def main(argv=None):
    ap = argparse.ArgumentParser(description="써도 되는 실제 영상 찾기")
    ap.add_argument("what", nargs="*", help='찾을 영어 낱말 · 또는 get <번호> [OUT.mp4] · 또는 words <청문회 페이지>')
    ap.add_argument("--ko", default="", help="한국어 낱말(직접 열어 볼 링크에)")
    ap.add_argument("--only", default="", help=f"쉼표로: {','.join(FIND)}")
    ap.add_argument("--limit", type=int, default=6)
    ap.add_argument("--new", action="store_true", help="낱말 없이 최근 영상")
    ap.add_argument("--from", dest="start", type=float)
    ap.add_argument("--sec", type=float)
    ap.add_argument("--find", default="", help="words: 자막에서 찾을 말(정규식)")
    a = ap.parse_intermixed_args(argv)
    if a.what[:1] == ["get"] and len(a.what) > 1:
        return 0 if get(a.what[1], a.what[2] if len(a.what) > 2 else None, a.start, a.sec) else 1
    if a.what[:1] == ["words"] and len(a.what) > 1:
        words(a.what[1], a.find)
        return 0
    if not a.what and not a.new:
        ap.print_help()
        return 2
    only = [x.strip() for x in a.only.split(",") if x.strip()]
    if any(x not in FIND for x in only):
        ap.error(f"--only 에는 {', '.join(FIND)} 만")
    search(" ".join(a.what), a.ko, only, a.limit)
    return 0


if __name__ == "__main__":
    sys.exit(main())
