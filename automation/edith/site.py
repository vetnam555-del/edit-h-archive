"""manifest.json · index.html · 카드뉴스 갤러리 페이지 갱신."""
import json
import re

from .common import plain_on, card_height, daily_word, dive_on, load_config, INDEX, MANIFEST, ROOT, SENSE_FROM, esc, plain, save_ab_day, send_time_ko, send_time_on
from .gift import PROMO_FROM, active_gift


def update_manifest(d, site, n_cards, publish_time):
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    sources = {s["url"] for it in d["all_items"] for s in it["sources"]}
    entry = {
        "vol": d["vol"],
        "date": d["date"],
        "weekday": d["weekday"],
        "emoji": d["emoji"],
        "title": plain(d["title"]),
        "subtitle": plain(d["subtitle"]),
        "filename": f"{d['date']}.html",
        "type": "daily",
        "key_keywords": d["keywords"][:5],
        "source_count": len(sources),
        "source_mode": d.get("source_mode", "fallback"),
        # 예비 호는 원고에 실제로 만든 시각(08:05 뒤)이 있다 — manifest·RSS pubDate 도 그 시각으로(Codex 리뷰)
        "published_at_kst": d.get("published_at_kst") or f"{d['date']}T{publish_time}:00+09:00",
        "public_url": f"{site}/{d['date']}.html",
        "card_count": n_cards,
        "cards_url": f"{site}/instagram/{d['date']}/" if n_cards else None,
    }
    issues = [i for i in manifest["issues"] if i["date"] != d["date"]]
    issues.append(entry)
    issues.sort(key=lambda i: i["date"])
    manifest["issues"] = issues
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


REWIND = "rewind"   # 예비 호(지난 이야기 다시 보기) — manifest source_mode


def _index_item(i):
    badge = '<span class="badge">다시 보기</span>' if i.get("source_mode") == REWIND else ""
    return (
        f'  <a href="{i["filename"]}" class="item">\n'
        f'    <div class="meta"><span class="vol">VOL.{i["vol"]}</span><span>{i["date"]} ({i["weekday"]})</span>{badge}</div>\n'
        f'    <div class="title"><span class="ico">{i.get("emoji", "🧭")}</span> {esc(i["title"])}</div>\n'
        f'    <div class="subtitle">{esc(i["subtitle"])}</div>\n'
        f"  </a>\n"
    )


def _index_items(issues):
    """최신 호부터, 달이 바뀌면 '2026년 10월' 머리를 넣는다(지난 호가 130호를 넘어 길어져서)."""
    out, month = [], None
    for i in issues:
        ym = i["date"][:7]
        if ym != month:
            month = ym
            out.append(f'  <h3 class="month">{int(ym[:4])}년 {int(ym[5:])}월</h3>\n')
        out.append(_index_item(i))
    return "\n".join(out)


def _latest_card(i):
    """첫 화면 '구독 전에, 최근 호 먼저 보기' — 예비 호가 아닌 가장 최근 호."""
    chips = "".join(f"<span>{esc(k)}</span>" for k in (i.get("key_keywords") or [])[:5])
    return (
        f'    <a class="latest" href="{i["filename"]}">\n'
        f'      <div class="latest-top"><span class="pill">최근 호</span><span>VOL.{i["vol"]} · {i["date"]} ({i["weekday"]})</span></div>\n'
        f'      <div class="latest-title">{i.get("emoji", "🧭")} {esc(i["title"])}</div>\n'
        f'      <div class="latest-sub">{esc(i["subtitle"])}</div>\n'
        + (f'      <div class="chips">{chips}</div>\n' if chips else "")
        + '      <div class="latest-go">이 호 읽어 보기 →</div>\n'
        f"    </a>\n"
    )


def _replace_between(html, start, end, body):
    s = html.index(start) + len(start)
    e = html.index(end, s)
    return html[:s] + "\n" + body + html[e:]


def regenerate_index(manifest):
    """첫 화면(index.html)의 생성 부분만 manifest 로 다시 쓴다 — 지난 호 목록(ISSUES)·최근 호 카드(LATEST)·호 수(data-issue-count).
    나머지(머리·구독 칸·소개·바닥)는 손으로 고친 그대로 둔다(2026-11-01 첫 화면 구독 개편)."""
    html = INDEX.read_text(encoding="utf-8")
    issues = list(reversed(manifest["issues"]))
    html = _replace_between(html, "<!-- ISSUES:START -->", "<!-- ISSUES:END -->", _index_items(issues))
    latest = next((i for i in issues if i.get("source_mode") != REWIND), issues[0] if issues else None)
    if latest:
        html = _replace_between(html, "<!-- LATEST:START -->", "<!-- LATEST:END -->", _latest_card(latest))
    count = max((int(i["vol"]) for i in issues if str(i.get("vol", "")).isdigit()), default=len(issues))
    html = re.sub(r"(<span data-issue-count>)\d+(</span>)", lambda m: f"{m.group(1)}{count}{m.group(2)}", html)
    INDEX.write_text(html, encoding="utf-8")


FEED = ROOT / "feed.xml"
SITEMAP = ROOT / "sitemap.xml"
FEED_ITEMS = 30


def _pub(i):
    return i.get("published_at_kst") or f"{i['date']}T08:00:00+09:00"


def write_feeds(manifest, site):
    """feed.xml(RSS 2.0, 최근 30호)·sitemap.xml(아카이브·구독 페이지·모든 호). 빌드할 때마다 manifest 로 다시 쓴다.
    RSS 로 받아보거나 검색에 잡히게 하려는 것 — 공개 저장소에 이미 있는 제목·부제·주소만 쓴다."""
    import datetime as dt
    from email.utils import format_datetime
    issues = sorted(manifest["issues"], key=lambda i: i["date"])
    # RSS 는 실제 발행 시각 순 — 지난 날짜로 늦게 낸 예비 호도 새 글로 맨 위에(Codex 리뷰). 사이트맵은 날짜 순 그대로
    by_pub = sorted(manifest["issues"], key=lambda i: dt.datetime.fromisoformat(_pub(i)))
    now = format_datetime(dt.datetime.fromisoformat(_pub(by_pub[-1]))) if by_pub else ""
    items = []
    for i in reversed(by_pub[-FEED_ITEMS:]):
        url = i.get("public_url") or f"{site}/{i['filename']}"
        title = f"VOL.{i['vol']} {plain(i['title'])}"
        items.append(
            "  <item>\n"
            f"    <title>{esc(title)}</title>\n"
            f"    <link>{esc(url)}</link>\n"
            f"    <guid isPermaLink=\"true\">{esc(url)}</guid>\n"
            f"    <pubDate>{format_datetime(dt.datetime.fromisoformat(_pub(i)))}</pubDate>\n"
            f"    <description>{esc(plain(i.get('subtitle', '')))}</description>\n"
            "  </item>")
    FEED.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">\n<channel>\n'
        "  <title>EDIT H — 바쁜 아침을 편집합니다</title>\n"
        f"  <link>{site}/</link>\n"
        f'  <atom:link href="{site}/feed.xml" rel="self" type="application/rss+xml"/>\n'
        f"  <description>{send_time_ko(load_config()['send_time_kst']).replace('오전', '아침')}, 경제부터 트렌드까지 꼭 알아야 할 소식을 확인된 숫자로</description>\n"
        "  <language>ko</language>\n"
        f"  <lastBuildDate>{now}</lastBuildDate>\n"
        + "\n".join(items) + "\n</channel>\n</rss>\n", encoding="utf-8")

    urls = [(f"{site}/", issues[-1]["date"] if issues else None), (f"{site}/subscribe.html", None)]
    urls += [(i.get("public_url") or f"{site}/{i['filename']}", i["date"]) for i in reversed(issues)]
    rows = "\n".join(f"  <url><loc>{esc(u)}</loc>" + (f"<lastmod>{d}</lastmod>" if d else "") + "</url>" for u, d in urls)
    SITEMAP.write_text('<?xml version="1.0" encoding="UTF-8"?>\n'
                       '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + rows + "\n</urlset>\n",
                       encoding="utf-8")


def gallery_figures(card_files):
    """카드 모음의 그림들 — 표지는 PNG, 나머지는 게시용 JPG(ig/). 카드 PNG 원본은 공개 사이트에 올리지 않는다(_config.yml, 2026-12-28 운영자 '카드 그림 빼기').
    게시용 JPG 는 14일 뒤 지워진다(post_instagram.prune) — 그때는 깨진 그림 대신 표지만 남기고 안내 한 줄을 보인다."""
    out = ['<p class="meta" id="old" hidden>지난 카드는 표지만 남겨 두었어요. 나머지는 인스타그램에서 볼 수 있어요.</p>']
    gone = """ onerror="this.closest('figure').remove();document.getElementById('old').hidden=false\""""
    for n, f in enumerate(card_files, 1):
        cover = n == 1
        src = f if cover else "ig/" + re.sub(r"\.png$", ".jpg", f)
        out.append(f'<figure><a href="{src}" download><img src="{src}" alt="카드 {n:02d}/{len(card_files):02d}" loading="lazy"{"" if cover else gone}></a>'
                   f'<figcaption>{n:02d} / {len(card_files):02d} · <a href="{src}" download>저장</a></figcaption></figure>')
    return "\n".join(out)


def gallery_page(d, site, card_files, caption, comment=""):
    """instagram/YYYY-MM-DD/index.html — 휴대폰에서 카드 저장·캡션 복사 후 바로 업로드할 수 있는 페이지."""
    imgs = gallery_figures(card_files)
    title = plain(d["title"])
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="robots" content="noindex">
<title>EDIT H 카드뉴스 VOL.{d['vol']}</title>
<meta property="og:title" content="[EDIT H 카드뉴스] {esc(title)}">
<meta property="og:image" content="{site}/instagram/{d['date']}/{card_files[0]}">
<style>
  :root {{ --ink:#282F38; --paper:#F3F3F3; --acc:#B23A0F; --muted:#6B6E75; }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--paper); color:var(--ink); font-family:'Pretendard','Apple SD Gothic Neo','Malgun Gothic',sans-serif; }}
  main {{ max-width:560px; margin:0 auto; padding:28px 16px 60px; }}
  .kicker {{ font-size:12px; font-weight:800; letter-spacing:2px; color:var(--acc); }}
  h1 {{ font-size:24px; line-height:1.4; margin:8px 0 4px; word-break:keep-all; }}
  .meta {{ font-size:13px; color:var(--muted); }}
  figure {{ margin:22px 0 0; }}
  figure img {{ width:100%; height:auto; display:block; border-radius:4px; box-shadow:0 2px 10px rgba(0,0,0,.10); }}
  figcaption {{ font-size:12px; color:var(--muted); margin-top:6px; text-align:right; }}
  figcaption a, .links a {{ color:var(--acc); font-weight:700; }}
  .caption {{ margin-top:30px; background:#fff; border:1px solid #EAEAEA; border-radius:12px; padding:16px; }}
  .caption pre {{ white-space:pre-wrap; word-break:keep-all; font-family:inherit; font-size:14px; line-height:1.7; margin:10px 0 0; }}
  button {{ font:inherit; font-size:14px; font-weight:800; background:var(--ink); color:#fff; border:0; border-radius:100px; padding:10px 18px; cursor:pointer; }}
  button:focus-visible, a:focus-visible {{ outline:3px solid #2563EB; outline-offset:2px; }}
  .links {{ margin-top:18px; font-size:14px; }}
</style>
</head>
<body>
<main>
  <div class="kicker">EDIT H · CARD NEWS · VOL.{d['vol']}</div>
  <h1>{esc(title)}</h1>
  <div class="meta">{d['date']} ({d['weekday']}) · {len(card_files)}장 · 1080×{card_height(d['date'])}</div>
  <div class="links"><a href="../../{d['date']}.html">뉴스레터 전문 읽기 →</a></div>
  {imgs}
  <section class="caption">
    <button type="button" class="copy" data-target="cap">캡션 복사</button>
    <pre id="cap">{esc(caption)}</pre>
  </section>
  <section class="caption">
    <button type="button" class="copy" data-target="cmt">첫 댓글 복사</button> <span class="meta">올린 직후 계정으로 달고 고정하세요</span>
    <pre id="cmt">{esc(comment)}</pre>
  </section>
</main>
<script>
document.querySelectorAll('button.copy').forEach((btn) => btn.addEventListener('click', async (e) => {{
  const el = document.getElementById(btn.dataset.target);
  try {{ await navigator.clipboard.writeText(el.innerText); e.target.textContent = '복사됨 ✓'; }}
  catch (_) {{ const r = document.createRange(); r.selectNodeContents(el);
    const s = getSelection(); s.removeAllRanges(); s.addRange(r); e.target.textContent = '길게 눌러 복사하세요'; }}
}}));
</script>
</body>
</html>
"""


# 캡션이 날마다 같은 틀·같은 문장이면 사람이 쓴 글로 보이지 않는다(2026-09-25 사용자 피드백: 'AI 티').
# 그래서 고정 문구는 줄이고, 남는 몇 줄은 날짜에 따라 돌려 쓴다. 이모지로 줄을 시작하는 안내 줄·권유 문구·자기 계정 태그는 쓰지 않는다.
_LIST_HEAD = ["오늘 카드에 담은 이야기", "오늘 넘겨볼 {n}가지", "오늘은 이 {n}가지를 골랐어요"]
# 계정 주제어 '경제 뉴스레터'를 문장 안에 한 번(2026-10-09 운영자 자료: 인스타 검색은 캡션 글을 읽는다 — 해시태그 대신 문장으로)
_LETTER = [
    "출처랑 더 긴 이야기는 {when} 경제 뉴스레터에 있어요. 구독은 프로필 링크에서요.",
    "{when}마다 경제 뉴스레터로도 보내드려요. 출처까지 다 담아서요. (프로필 링크)",
    "경제 뉴스레터로 받아보시면 출처와 뒷이야기까지 볼 수 있어요. 매일 {when}, 프로필 링크에서 구독할 수 있어요.",
]
# 짧게 읽는 소식(옛 한 줄 뉴스)이 있는 날(메인 5가지 + 짧게 5 = 10개 주제)은 메일에만 있는 짧은 소식을 구독 이유로 알린다.
_LETTER_GIFT = [
    "구독 선물: '{title}'({n}가지) — 프로필 링크에서 경제 뉴스레터를 구독하면 환영 메일로 보내드려요.",
    "프로필 링크에서 구독하면 '{title}'({n}가지)부터 보내드려요. 경제 뉴스레터는 매일 {when}.",
    "경제 뉴스레터 구독 선물로 '{title}'({n}가지)를 준비했어요. 프로필 링크에서요.",
]
_LETTER_BRIEFS_OLD = [   # 2026-10-15 까지 호(다시 빌드해도 게시된 캡션과 같게 — Codex 리뷰)
    "경제 뉴스레터로 받아보시면 한 줄 뉴스 {n}개가 더 있어요. 매일 {when}, 구독은 프로필 링크에서요.",
    "경제 뉴스레터에는 한 줄 뉴스 {n}개와 출처까지 담았어요. {when}마다 보내드려요. (프로필 링크)",
    "출처랑 한 줄 뉴스 {n}개는 {when} 경제 뉴스레터에 있어요. 구독은 프로필 링크에서요.",
]
_LETTER_BRIEFS = [
    "경제 뉴스레터로 받아보시면 짧게 읽는 소식 {n}개가 더 있어요. 매일 {when}, 구독은 프로필 링크에서요.",
    "경제 뉴스레터에는 짧게 읽는 소식 {n}개와 출처까지 담았어요. {when}마다 보내드려요. (프로필 링크)",
    "출처랑 짧게 읽는 소식 {n}개는 {when} 경제 뉴스레터에 있어요. 구독은 프로필 링크에서요.",
]
# 오늘 호 바로 보기(2026-11-22 운영자 '프로필 링크 안내 넣어 줘'): 프로필 링크가 리틀리(litt.ly/edit.h)로 바뀌고 거기에
# '오늘 아침 소식 바로 보기'(latest.html — 그날 호로 바로) 단추가 생겼다. 성과표: 최근 14일 캐러셀을 보고 프로필에 온 사람 0 —
# 캡션 끝에서 '프로필에 가면 오늘 호 전문이 있다'를 알린다. 캐러셀 캡션은 만들 때(instagram_caption), 릴스 캡션은 올릴 때
# (post_instagram.reel_caption → with_today_link — 손으로 쓰는 AI 릴스 캡션·qa 를 건드리지 않게) 해시태그 줄 바로 앞에 붙인다.
TODAY_LINK_FROM = "2026-11-23"
_TODAY_LINK = [
    "오늘 호 전문은 프로필 링크 → '오늘 아침 소식 바로 보기'에서 바로 읽을 수 있어요.",
    "메일로 간 오늘 호 전문은 프로필 링크에서 바로 볼 수 있어요('오늘 아침 소식 바로 보기').",
    "오늘 호를 지금 다 읽고 싶다면 프로필 링크 → '오늘 아침 소식 바로 보기'.",
]


# 2026-11-26 운영자 '인스타 캡션도 중복 없는지 체크해 줘' — 11/23~26 캡션을 보니 ① 목록 1번이 바로 위 훅·요약과 같은 소식(H PICK)을 또 말하고
# (11/26: 훅 '내일부터 동네 홈플러스에 불이 꺼진대요' → 요약 '홈플러스 휴업이 27일부터' → 1번 '내일부터 홈플러스 마트 전 점포 휴업') ② 끝 두 줄이 모두
# '프로필 링크'(구독 선물 줄 + 오늘 호 전문 줄). 이 날짜 호부터: 목록은 2번부터 '…가지 더'로, 끝은 한 줄로 합친다. 지난 호는 그대로.
CAPTION_DEDUPE_FROM = "2026-11-27"
_LIST_HEAD_REST = ["그리고 카드에 담은 {n}가지 더", "함께 넘겨볼 {n}가지 더", "이 {n}가지도 골랐어요"]
_LIST_HEAD_REST_10 = ["그리고 오늘 고른 {n}가지 더", "함께 넘겨볼 {n}가지 더", "이 {n}가지도 골랐어요"]   # 형식 3(12/02~) — 카드 목록 장과 같은 10가지
_TODAY_LINK_SHORT = ["오늘 호 전문도 같은 링크에서 바로 볼 수 있어요.", "오늘 호 전문도 그 링크에 있어요.",
                     "같은 링크에서 오늘 호 전문도 바로 읽을 수 있어요."]


def caption_dedupe(day):
    return str(day)[:10] >= CAPTION_DEDUPE_FROM


def today_link(day):
    """캡션 끝 '오늘 호 전문은 프로필 링크' 한 줄 — TODAY_LINK_FROM 부터의 데일리 호만(지난 호를 다시 빌드해도 그대로). 아니면 None."""
    day = str(day)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or day < TODAY_LINK_FROM:
        return None
    return _pick(_TODAY_LINK, {"date": day})


def with_today_link(text, day):
    """이미 쓴 캡션에 today_link 줄을 맨 끝 해시태그 줄 바로 앞에 넣는다(해시태그 줄이 없으면 맨 끝). 이미 있거나 날짜 전이면 그대로."""
    line = today_link(day)
    if not line or line in text:
        return text
    rows = text.rstrip().split("\n")
    at = len(rows)
    while at > 0 and rows[at - 1].lstrip().startswith("#"):
        at -= 1
    if at == 0:   # 해시태그만 있는 캡션은 없지만, 있으면 맨 끝에
        at = len(rows)
    return "\n".join(rows[:at] + [line] + rows[at:])


_REEL_TAIL = ["넘겨보는 카드는 피드에 올려뒀어요.", "카드 전체는 피드 게시물에 있어요.", "자세한 숫자는 피드 카드에서 볼 수 있어요."]
# 릴스·웹툰 캡션 끝의 '구독하면 받는 것' 한 줄(2026-11-05 구독 길 점검: 릴스는 비팔로워에게 주 2,800번 닿는데 캡션엔 구독 안내가 없고
# '아침 카드'로만 보냈다 — 14일 신청 0·프로필 방문 2). 이 날짜 호부터 카드 릴스 캡션에 붙이고, AI 릴스·웹툰 캡션도 같은 줄을 쓴다(qa 가 숫자 검사에서 뺀다).
REEL_LETTER_FROM = PROMO_FROM
# '구독하면 받는 것' 줄을 캡션 둘째 줄(첫 줄 바로 다음)로 — 2026-11-08 주간 루틴: 릴스 탭·피드는 캡션 첫 1~2줄만 보이는데
# 11/06~ 이 줄은 소식 줄 뒤(끝)에 있어 '더 보기'를 눌러야 보였다. AI 릴스 한 편이 비팔로워 약 180명에게 닿는데(11/02~11/06)
# 신청은 0 — 약속을 보이는 자리에 둔다. AI 릴스·웹툰 캡션(손으로 쓰는 것)은 pilots/ai_reel/qa.py 가 같은 자리를 본다.
LETTER_TOP_FROM = "2026-11-09"
_REEL_LETTER_GIFT = [
    "프로필 링크에서 경제 뉴스레터를 구독하면 '{title}'({n}가지)부터 보내드려요.",
    "구독 선물은 '{title}'({n}가지) — 프로필 링크에서 경제 뉴스레터를 구독하면 환영 메일로 와요.",
    "경제 뉴스레터 구독 선물, '{title}'({n}가지). 구독은 프로필 링크에서요.",
]
_REEL_LETTER = ["매일 {when} 경제 뉴스레터로도 보내드려요. 구독은 프로필 링크에서요.",
                "출처까지 담은 경제 뉴스레터는 매일 {when}, 프로필 링크에서 구독할 수 있어요."]
# 저녁 릴스(config.instagram.reel_evening_from~): 짧은 영상 → 아침 카드 → 뉴스레터로 이어지게(머니그라피의 숏폼 → 본편 고리)
_REEL_TAIL_EVENING = ["나머지 {n}가지는 아침에 올린 카드에 있어요.", "같은 날 아침 카드 게시물에 {n}가지가 더 있어요.",
                      "아침에 올린 카드에서 나머지 {n}가지도 볼 수 있어요."]
# 2026-12-23 운영자: 19:30 저녁 릴스 캡션의 '아침에 올린 카드' → '오늘 아침 카드'(그날 올라간 카드라는 말이 더 분명하다)
REEL_EVENING_TODAY_FROM = "2026-12-23"
_REEL_TAIL_EVENING_TODAY = ["나머지 {n}가지는 오늘 아침 카드에 있어요.", "오늘 아침 카드 게시물에 {n}가지가 더 있어요.",
                            "오늘 아침 카드에서 나머지 {n}가지도 볼 수 있어요."]
# E36 월·수·금 저장 A/B(2026-12-23~2027-01-05) — 저녁 릴스 캡션도 해시태그 바로 앞에 저장·보내기 1줄(화·목·토·일 호는 없음)
_REEL_SAVE_AB = [
    "필요할 때 다시 보려면 저장해 두고, 같이 보면 좋을 동료에게 보내 두세요.",
    "다시 볼 때 찾기 쉽게 저장해 두고, 동료에게도 보내 두세요.",
    "오늘의 3줄 요약은 오늘 아침 카드에 — 저장해 두고 같이 볼 동료에게 보내 두세요.",
]
_SERIES_LINE = ["매주 {wd}요일은 「{name}」 — 다음 편도 {wd}요일 아침에 올려요.", "「{name}」 매주 {wd}요일 연재 — 다음 편도 {wd}요일 아침에요.",
                "{wd}요일마다 「{name}」 한 편씩 — 다음 편은 다음 주 {wd}요일이에요."]
# 누구나 붙이는 넓은 태그는 스팸처럼 보여 뺀다. 주제 태그 위주로 4개 + 브랜드 태그.
_GENERIC_TAGS = {"트렌드", "트렌드뉴스", "뉴스브리핑", "경제뉴스", "소비트렌드", "카드뉴스", "뉴스", "이슈", "시사", "정보", "꿀팁",
                 "주간트렌드", "오늘의뉴스", "데일리뉴스"}


def _pick(options, d):
    """날짜마다 다른 문구를 고른다(같은 날은 늘 같은 문구)."""
    y, m, dd = (int(x) for x in d["date"][:10].split("-"))   # 주간 특집 키('…-weekly')도 날짜 부분만
    return options[(y * 372 + m * 31 + dd) % len(options)]


def _when(d):
    return send_time_ko(d["send_time_kst"]).replace("오전", "아침")   # '아침 8시'


def _tags(d, spec_tags, limit=4):
    tags, seen = [], set()
    for t in list(spec_tags or []) + list(d.get("keywords") or []):
        t = re.sub(r"\s+", "", plain(t).lstrip("#"))
        if t and t not in _GENERIC_TAGS and t.upper() != "EDITH" and t not in seen:
            seen.add(t)
            tags.append(t)
    return " ".join("#" + t for t in tags[:limit] + ["EDITH"])


# E6(2026-10-10~): 이 소식이 필요한 사람에게 보내 달라는 한 줄 — 인스타는 DM 공유(도달당 보내기)를 비팔로워 확산의 가장 큰 신호로 본다.
# 9/25~10/8 14호 내내 공유·저장 0. 누구에게 보낼지(content instagram.share_to)를 콕 집어야 '공유해 주세요' 같은 빈말이 안 된다.
# 판정(2026-10-20 개선 루틴): 정규 8호(10/11·10/12·10/15~10/20) 공유 0 — 그 전 14호와 같다. 권유 한 줄은 원칙 7(캡션은 사람이 말하듯)과도
# 어긋나 SHARE_UNTIL 뒤 호엔 붙이지 않는다(지난 호를 다시 빌드해도 그대로). share_to 를 적어도 무시한다.
_SHARE = ["{who}에게 이 글 보내 주세요.", "{who}한테 보내 주면 도움이 될 거예요.", "주변에 {who} 있으면 보내 주세요."]
SHARE_UNTIL = "2026-10-20"


def _share(d):
    if str(d.get("date", ""))[:10] > SHARE_UNTIL:
        return []
    who = plain((d.get("instagram") or {}).get("share_to") or "").strip()
    return [_pick(_SHARE, d).format(who=who)] if who else []


_SAVE_AB = [   # E36 월·수·금 저장 A/B(2026-12-23~2027-01-05) — 캡션 끝 해시태그 바로 앞 1줄, 그 외 호는 안 붙임
    "오늘의 3줄 요약과 이번 주 챙길 것은 09번 카드에 — 필요할 때 다시 보려면 저장해 두세요.",
    "이번 주 챙길 것까지 09번 카드에 정리했어요. 필요할 때 다시 보려면 저장해 두세요.",
    "필요할 때 다시 보려면 저장해 두세요 — 오늘의 3줄 요약은 09번 카드에 있어요.",
]


def _ask(d):
    """독자에게 건네는 질문 한 줄. 투표가 있으면 투표 안내(댓글 A/B 를 tally_poll.py 가 센다)."""
    if d.get("poll"):
        q = d["poll"]
        return [f"이번 주 투표도 있어요. {plain(q['question'])}",
                f"A. {plain(q['options'][0])}", f"B. {plain(q['options'][1])}",
                "댓글에 A나 B만 남겨주셔도 돼요. 결과는 금요일에 알려드릴게요."]
    ig = d.get("instagram") or {}
    text = plain(ig.get("ask") or (d.get("question") or {}).get("text") or "").strip()
    return [text] if text else []


def instagram_caption(d, site):
    """에디터가 직접 쓴 듯한 캡션: 훅 + 대화체 요약(content) → 오늘의 N가지 → 독자에게 한 질문 → 뉴스레터 한 줄 → 서명 → 해시태그.

    content 의 instagram.caption 에는 '첫 줄 훅 + 2~3문장 요약'만 쓴다(RUNBOOK '캡션 문체'). 나머지는 여기서 붙인다.
    """
    ig = d.get("instagram", {})
    issues = d["card_issues"]
    head = (ig.get("caption") or "").strip() or f"{plain(d['title'])}\n\n{plain(d['lead'])}"
    cta_up = _cta_up(d)
    if d.get("format3") and d.get("today10"):   # 12/02~ 형식 3: 오늘의 10가지(1번 H PICK 은 위 훅·요약이 말했다 — 2번부터 9가지)
        rest = d["today10"][1:]
        lines = [head, *(["", cta_up] if cta_up else []), "", _pick(_LIST_HEAD_REST_10, d).format(n=len(rest))]
        lines += [f"{int(r['no'])}. {r['title']}" for r in rest]
    elif caption_dedupe(d["date"]) and len(issues) > 1 and not d.get("rewind"):   # 1번(H PICK)은 위 훅·요약이 이미 말했다(예비 호 도입부는 일반 안내라 목록 전부 — PR #231 리뷰)
        lines = [head, "", _pick(_LIST_HEAD_REST, d).format(n=len(issues) - 1)]
        lines += [f"{i}. {plain(it['headline'])}" for i, it in enumerate(issues[1:], 2)]
    else:
        lines = [head, "", _pick(_LIST_HEAD, d).format(n=len(issues))]
        lines += [f"{i}. {plain(it['headline'])}" for i, it in enumerate(issues, 1)]
    ask = _ask(d) + _share(d)
    if ask:
        lines += ["", *ask]
    if dm_line(d["date"]):
        lines += ["", dm_line(d["date"])]
    # 표지 사진·음악 출처는 캡션에 쓰지 않는다(2026-09-25 요청) — 사진 출처는 표지 카드 안에, 음악 출처는 릴스 영상 안에 있다.
    n_briefs = len(d.get("briefs") or [])
    from .content import BRIEFS_FROM
    letter = (_pick(_LETTER_BRIEFS if str(d.get("date", "")) >= BRIEFS_FROM else _LETTER_BRIEFS_OLD, d).format(n=n_briefs, when=_when(d)) if n_briefs
              else _pick(_LETTER, d).format(when=_when(d)))
    gift = active_gift(d["date"])
    if gift:   # 구독 선물(E5) 기간엔 뉴스레터 한 줄 대신 선물 안내 — 구독할 '지금 당장의 이유'
        letter = _pick(_LETTER_GIFT, d).replace("({n}가지)", gift["count_text"]).format(title=gift["title"], when=_when(d))
    if d.get("series") and str(d["date"]) < ((load_config().get("series") or {}).get("until") or "9999"):   # 고정 연재 날: 다음 편 예고. 마지막 편에는 쓰지 않는다
        lines += ["", _pick(_SERIES_LINE, d).format(wd=d["weekday"], name=d["series"]["name"])]
    if caption_dedupe(d["date"]) and today_link(d["date"]) and "프로필 링크" in letter:   # '프로필 링크' 두 줄 → 한 줄
        tail = [f"{letter} {_pick(_TODAY_LINK_SHORT, d)}"]
    else:
        tail = [letter, *([today_link(d["date"])] if today_link(d["date"]) else [])]
    if cta_up:   # 12/04~ 구독 안내는 훅 바로 아래 한 줄 — 끝에는 서명만(같은 안내 두 번 X)
        tail = []
    lines += ["", *tail, "— 에디터 H"]
    if save_ab_day(d["date"]):   # E36 월·수·금 저장 A/B — 해시태그 바로 앞 저장 안내 1줄(화·목·토·일 호는 없음)
        lines += ["", _pick(_SAVE_AB, d)]
    if plain_on(d):   # 12/24~ 고정 안내 줄의 긴 줄표를 없앤다(운영자 12/23 'ai스러운 문체')
        lines = ["에디터 H" if x == "— 에디터 H" else re.sub(r"(\S)\s+[—–]\s+", lambda m: m[1] + (". " if m[1] in "요죠다" else ", "), x) for x in lines]
    lines += ["", _tags(d, ig.get("hashtags"))]
    return "\n".join(lines)


CTA_UP_FROM = "2026-12-04"   # 운영자 12/03 '전부 다 적용해 줘' — 캡션 맨 끝 두 줄짜리 구독 안내(14일 신규 구독 0)를 훅 바로 아래 한 줄로
_CTA_UP = [
    "매일 아침 8시, 이 10가지를 메일로 받아 보세요 — 프로필 링크에서 구독(선물: {gift})",
    "이 10가지는 매일 아침 8시 메일로도 와요 — 구독은 프로필 링크, 지금 구독하면 {gift} 선물",
]
_CTA_UP_PLAIN = [
    "매일 아침 8시, 이 10가지를 메일로 받아 보세요 — 구독은 프로필 링크에서",
    "이 10가지는 매일 아침 8시 메일로도 와요 — 구독은 프로필 링크에서",
]


def _cta_up(d):
    """훅 아래 구독 한 줄(형식 3 정규 호, 12/04~). 선물 기간엔 짧은 선물 이름을 붙인다."""
    if not (d.get("format3") and str(d.get("date", ""))[:10] >= CTA_UP_FROM and not d.get("rewind")):
        return ""
    gift = active_gift(d["date"])
    if gift:
        line = _pick(_CTA_UP, d).format(gift=gift.get("short") or gift["title"])
    else:
        line = _pick(_CTA_UP_PLAIN, d)
    return line.replace("매일 ", daily_word(d["date"]), 1)


def _evening_reel(d):
    """이 호의 릴스를 저녁에 따로 올리는가(ig_plan.evening_reel 과 같은 기준 — 아침 카드가 먼저 올라가 있다)."""
    ig = load_config().get("instagram") or {}
    start = ig.get("reel_evening_from")
    return bool(ig.get("reel_time_kst") and start and str(d["date"])[:10] >= start and "weekly" not in str(d["date"]))


def reel_caption(d):
    """릴스 캡션(음악 출처는 게시할 때 post_instagram.py 가 해시태그 앞에 넣는다). 훅 + 요약 첫 문장 + 피드 안내."""
    ig = d.get("instagram", {})
    head = (ig.get("caption") or "").strip() or f"{plain(d['title'])}\n\n{plain(d['lead'])}"
    parts = [p.strip() for p in head.split("\n\n") if p.strip()]
    hook = parts[0].splitlines()[0]
    teaser = ""
    if len(parts) > 1:
        m = re.match(r"(.+?[.?!])(\s|$)", parts[1].replace("\n", " "))
        teaser = (m.group(1) if m else parts[1]).strip()
    tail = (_pick(_REEL_TAIL_EVENING_TODAY if str(d["date"])[:10] >= REEL_EVENING_TODAY_FROM else _REEL_TAIL_EVENING, d)
            .format(n=(len(d["today10"]) if d.get("today10") and str(d["date"])[:10] >= SENSE_FROM else len(d["card_issues"])) - 1)
            if _evening_reel(d) else _pick(_REEL_TAIL, d))
    letter = [reel_letter(d["date"])] if str(d["date"])[:10] >= REEL_LETTER_FROM else []
    if letter and str(d["date"])[:10] >= LETTER_TOP_FROM:   # 둘째 줄 — 릴스 탭·피드는 캡션 첫 1~2줄만 보인다
        lines = [hook, letter[0], ""] + ([teaser] if teaser else []) + [tail, *_share(d), _tags(d, ig.get("hashtags"), limit=3)]
    else:
        lines = [hook, ""] + ([teaser] if teaser else []) + [tail, *letter, *_share(d), _tags(d, ig.get("hashtags"), limit=3)]
    if save_ab_day(d["date"]):   # E36 월·수·금 저장 A/B — 해시태그 바로 앞 저장·보내기 1줄
        lines = lines[:-1] + ["", _pick(_REEL_SAVE_AB, d), lines[-1]]
    return "\n".join(lines)


def reel_letter(day):
    """릴스·웹툰 캡션 끝 '구독하면 받는 것' 한 줄 — 선물 기간이면 선물 이름·아직 안 지난 가짓수(edith/gift), 아니면 뉴스레터 시간.
    같은 날은 늘 같은 줄(AI 릴스·웹툰 캡션에 그대로 붙이고 qa 가 이 줄만 숫자 검사에서 뺀다)."""
    day = str(day)[:10]
    gift = active_gift(day)
    if gift:
        return _pick(_REEL_LETTER_GIFT, {"date": day}).replace("({n}가지)", gift["count_text"]).format(title=gift["title"])
    return _pick(_REEL_LETTER, {"date": day}).format(when=send_time_ko(send_time_on(day)).replace("오전", "아침"))


ALT_MAX = 1000   # 인스타 API alt_text 한도


def alt_texts(report):
    """캐러셀 장마다 인스타 대체 텍스트(alt_text) {jpg 파일명: 글} — 카드에 적힌 글자 그대로(render_cards.cjs 의 text).
    화면 낭독기와 인스타 검색이 그림 속 글자를 읽게 한다. 꾸밈 글자(로고·장 번호·되풀이된 큰 숫자·줄바꿈 방지 문자)는 뺀다."""
    out = {}
    for i, c in enumerate(report, 1):
        lines = []
        for ln in (c.get("text") or "").replace("\u2060", "").splitlines():
            ln = " ".join(ln.split())
            if not ln or ln in ("EDIT H.", "“", "”") or ln.isdigit() or ln in lines:
                continue
            lines.append(ln)
        if lines and c.get("file"):
            head = f"EDIT H 경제 뉴스 카드 {i}/{len(report)} — "
            out[c["file"].replace(".png", ".jpg")] = (head + " ".join(lines))[:ALT_MAX]
    return out


def dm_line(day, short=False):
    """'댓글 남기면 DM' 안내. 자동 답장(comment_dm.py)이 실제로 DM 을 보낸 뒤 켠 날짜(config.instagram.dm_auto_reply_from)부터
    끈 날짜(dm_auto_reply_until, 있으면)까지의 호에만 약속하고, 아니면 None — 날짜로 가르니 지난 호를 다시 빌드해도 캡션이 그대로다."""
    ig = load_config().get("instagram") or {}
    kw, since, until = ig.get("dm_keyword"), ig.get("dm_auto_reply_from"), ig.get("dm_auto_reply_until")
    if not (kw and since and since <= str(day)[:10] <= (until or "9999-12-31")):
        return None
    return (f"📩 '{kw}' 댓글 남기면 뉴스레터 구독 링크를 DM으로 보내드려요" if short
            else f"📩 댓글에 '{kw}' 남기면 뉴스레터 구독 링크를 DM으로 보내드려요")


def first_comment(d):
    """올린 직후 계정으로 다는 첫 댓글 — 카드에 쓴 자료의 출처 모음(홍보 문구 대신 쓸모 있는 정보).
    주소(URL)는 인스타 댓글에서 눌리지 않아 매체 이름·날짜만 적는다. 원문 링크는 뉴스레터에 있다."""
    rows = []
    for i, it in enumerate(d.get("card_issues") or [], 1):
        src = plain(it.get("source") or "").replace("\u2060", "").strip()
        if src:
            rows.append(f"{i}. {src}")
    if dive_on(d):   # 딥다이브 날: 질문 장마다 쓴 자료(공시·IR·통계)도 — 1번(H PICK) 뒤에 한 줄로
        steps = [plain(st.get("source") or "").replace("\u2060", "").strip() for st in d["cards"]["dive"]["steps"]]
        extra = list(dict.fromkeys(x for x in steps if x))
        if extra and rows:
            rows.insert(1, "↳ 딥다이브 장 · " + " / ".join(extra))
    if not rows:
        return dm_line(d["date"], short=True) or ""
    return "\n".join([_pick(["카드에 쓴 자료 출처 모아둘게요", "오늘 카드 출처예요", "출처는 여기 정리해둘게요"], d), *rows])
