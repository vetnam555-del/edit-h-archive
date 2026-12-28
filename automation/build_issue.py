#!/usr/bin/env python3
"""content/YYYY-MM-DD.json → 뉴스레터·카드뉴스·manifest·index 한 번에 생성.

사용:
  python3 automation/build_issue.py 2026-09-24            # 전체 빌드
  python3 automation/build_issue.py 2026-09-24 --check    # 검증만(파일 안 씀)
  python3 automation/build_issue.py 2026-09-24 --no-cards # 카드 없이 뉴스레터만

실패하면 0이 아닌 코드로 끝나고, 무엇을 고쳐야 하는지 한국어로 알려준다.
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from edith import cards, content, newsletter, reel_frames, site, story_frames, style  # noqa: E402
from edith.common import AUTOMATION, INSTAGRAM_DIR, ROOT, card_height, image_size, load_config, send_time_on  # noqa: E402
import fetch_trends  # noqa: E402


def render_cards(d, out_dir):
    from edith.fonts import font_css

    page, files = cards.build(d, font_css())
    jpeg_dir = out_dir / "ig"  # 인스타그램 자동 게시용 JPEG(API 는 JPEG 만 받는다)
    jpeg_dir.mkdir(parents=True, exist_ok=True)
    for old in [*out_dir.glob(f"*_edit_h_{d['date']}_*.png"), *jpeg_dir.glob("*.jpg")]:
        old.unlink()
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "cards.html"
        html_path.write_text(page, encoding="utf-8")
        proc = subprocess.run(
            ["node", str(AUTOMATION / "render_cards.cjs"), str(html_path), str(out_dir), f"--jpeg-dir={jpeg_dir}", *files],
            capture_output=True, text=True,
        )
    if proc.returncode != 0:
        raise SystemExit(f"카드 렌더링 실패:\n{proc.stderr[-2000:]}")
    report = json.loads(proc.stdout.strip().splitlines()[-1])
    missing = {"Pretendard"} - set(report["fontsLoaded"])
    if missing:
        raise SystemExit(f"폰트가 로드되지 않았습니다: {missing} — 대체 글꼴로 찍혔을 수 있으니 확인하세요")
    return files, report["cards"]


def small_text_notes(card_report, date):
    """카드 v4(11/25~) 장마다 가장 작은 글자(render_cards.cjs minFont)가 cards.SMALL_TEXT_WARN 보다 작으면 알린다 —
    1080px 카드는 휴대폰에서 가로 390px 로 보여 24px 가 8.7px 다(운영자 피드백 장부 #2 '잘 안 보인다', 2026-11-24)."""
    if not cards.cards_v4(date):
        return []
    return [f"{c['file']}: 가장 작은 글자 {c['minFont']['px']:g}px '{c['minFont']['text']}' — 휴대폰에선 "
            f"{c['minFont']['px'] * 390 / 1080:.1f}px 로 보여요. {cards.SMALL_TEXT_WARN}px 아래 글자는 키우거나 빼세요"
            for c in card_report if (c.get("minFont") or {}).get("px", 99) < cards.SMALL_TEXT_WARN]


def make_mail_hero(d, out_dir):
    """메일 맨 위 표지 그림(12/03~, newsletter.NL_NOMASCOT_FROM) — 표지 사진을 가로(1080×640)로 잘라 instagram/{날짜}/mail_hero.jpg.
    세로 위치는 cards.cover.focus 의 % (없으면 30%). ffmpeg 가 없거나 실패하면 그림 없이 간다(메일은 그대로 나간다)."""
    import re as _re
    import shutil
    cov = (d.get("cards") or {}).get("cover") or {}
    photo = cov.get("photo")
    dst = out_dir / "mail_hero.jpg"
    if not (photo and str(d["date"]) >= newsletter.NL_NOMASCOT_FROM and shutil.which("ffmpeg") and (ROOT / photo).exists()):
        return None
    m = _re.search(r"(\d+)%\s*$", str(cov.get("focus") or ""))
    f = min(max(int(m.group(1)) / 100 if m else 0.3, 0), 1)
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ROOT / photo), "-vf",
                        f"crop=iw:'min(ih,iw*0.5926)':0:'(ih-min(ih,iw*0.5926))*{f}',scale=1080:640", "-q:v", "4", str(dst)],
                       capture_output=True, text=True)
    return dst if r.returncode == 0 and dst.exists() else None


def render_reel_frames(d, out_dir):
    """세로 전용 릴스 프레임(1080×1920 JPEG) → instagram/{날짜}/reel_frames/. make_reel.py 가 있으면 이걸로 릴스를 만든다.
    형식 2(H PICK) 데일리 호만. 실패해도 발행은 막지 않는다(릴스는 예전 카드 방식으로 만들어진다)."""
    from edith.fonts import font_css

    frame_dir = out_dir / "reel_frames"
    if frame_dir.exists():
        for old in frame_dir.glob("*.jpg"):
            old.unlink()
    if d.get("format") != 2:
        return []
    frame_dir.mkdir(parents=True, exist_ok=True)
    page, files = reel_frames.build(d, font_css())
    with tempfile.TemporaryDirectory() as tmp:
        html_path = Path(tmp) / "reel.html"
        html_path.write_text(page, encoding="utf-8")
        proc = subprocess.run(
            ["node", str(AUTOMATION / "render_cards.cjs"), str(html_path), tmp, f"--jpeg-dir={frame_dir}", *files],
            capture_output=True, text=True,
        )
    if proc.returncode != 0:
        print(f"  ⚠ 세로 릴스 프레임을 만들지 못했습니다 — 릴스는 카드 방식으로 만듭니다\n{proc.stderr[-600:]}")
        for old in frame_dir.glob("*.jpg"):
            old.unlink()
        return []
    report = json.loads(proc.stdout.strip().splitlines()[-1])["cards"]
    bad = [c["file"] for c in report if c.get("overflow")]
    if bad:
        print(f"  ⚠ 세로 릴스 프레임 글자가 넘칩니다({', '.join(bad)}) — 제목·결론을 줄이거나, 릴스는 카드 방식으로 나갑니다")
        for old in frame_dir.glob("*.jpg"):
            old.unlink()
        return []
    return [f.replace(".png", ".jpg") for f in files]


def render_story_frames(d, out_dir, hook):
    """아침 스토리 화면(1080×1920 JPEG) → instagram/{날짜}/story/ (edith/story_frames.py, 2026-10-29 운영자).
    먼저 스토리 전용 브리핑(H PICK 요점·오늘의 소식 2개씩·관련 기사)을, 못 만들거나 글자가 넘치면 캐러셀 카드를 얹은 화면을 만든다.
    둘 다 실패해도 발행은 막지 않는다(post_instagram 이 예전처럼 훅 화면 한 장만 올린다)."""
    from edith.fonts import font_css

    story_dir = out_dir / "story"
    if story_dir.exists():
        for old in story_dir.glob("*.jpg"):
            old.unlink()
    card_files = sorted(f.name for f in (out_dir / "ig").glob("*.jpg"))
    css = font_css()
    for kind, (page, files) in (("브리핑", story_frames.build_briefing(d, hook, css)),
                                ("카드", story_frames.build_cards(out_dir / "ig", card_files, hook, css, card_height(d["date"])))):
        if not files:
            continue
        story_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as tmp:
            html_path = Path(tmp) / "story.html"
            html_path.write_text(page, encoding="utf-8")
            proc = subprocess.run(
                ["node", str(AUTOMATION / "render_cards.cjs"), str(html_path), tmp, f"--jpeg-dir={story_dir}", *files],
                capture_output=True, text=True,
            )
        bad = []
        if proc.returncode == 0:
            bad = [c["file"] for c in json.loads(proc.stdout.strip().splitlines()[-1])["cards"] if c.get("overflow")]
        if proc.returncode == 0 and not bad:
            return kind, [f.replace(".png", ".jpg") for f in files]
        for old in story_dir.glob("*.jpg"):
            old.unlink()
        print(f"  ⚠ 스토리 {kind} 화면을 만들지 못했습니다"
              + (f"(글자가 넘침: {', '.join(bad)} — 제목·body·takeaway 를 줄이면 브리핑으로 나갑니다)" if bad else f"\n{proc.stderr[-600:]}"))
    return None, []


def print_style(d):
    """문장 점검(토스 라이팅 원칙, edith/style.py) — 경고만. 고칠지는 제작 세션이 판단한다."""
    notes = style.lint(d)
    if notes:
        print("  ↘ 문장 점검(토스 라이팅 원칙 — RUNBOOK '짧고 세게') — 고칠 수 있으면 고쳐서 다시 빌드:")
        for n in notes:
            print(f"      {n}")


def print_format3(d):
    """형식 3(12/03~) 고르는 기준·할 일 경고 — 막지 않는다. 6단계 보고 '기준:' 줄에 옮긴다(RUNBOOK 1-4)."""
    notes = content.format3_notes(d)
    if notes:
        print("  ↘ 형식 3 점검(RUNBOOK 1-4 고르는 기준·2-3 할 일) — 고칠 수 있으면 고쳐서 다시 빌드, 아니면 보고에 한 줄:")
        for n in notes:
            print(f"      {n}")


def print_read_through(d):
    """카드마다 '제목 → 그래서 나는?'(2026-11-06~) — 11/05 운영자 '소식과 그 결과로 적합한지 전체적으로 검토한 거 맞아?'.
    제목에 없는 기관·생활 팁은 content 가 막고, 그 밖의 어긋남은 제작이 이 줄을 읽고 고친다(RUNBOOK 3단계)."""
    lines = content.read_through(d)
    if lines:
        print("  ↘ 이어 읽기 — 카드 제목에서 '그래서 나는?'으로 '그래서'가 바로 이어지나요? 본문 곁가지·늘 맞는 팁이면 고쳐서 다시 빌드"
              "(RUNBOOK 4단계 cards.issues):")
        for ln in lines:
            print(f"      {ln}")


# 2026-11-03 운영자 '안장출근길 소스가 너무 좋다' — 10/15~11/02 평일 13일 중 안장을 제대로 쓴 날은 7일이었고, 2일(10/15·10/29)은
# 안장 글(평일 07:29~07:40)이 올라오기 전에 먼저 만들어 겹침 0~1/10 이었다. 평일 07:30 전(2026-11-14~ 발송 08:00 — 그 전에는 07:55) fallback 빌드는 오늘 안장 글을 확인한
# 기록(fetch_anjang.py — 글 있음 또는 접속 실패)이 있을 때만 한다. 그 시각이 지나면(안장이 쉬는 날 포함) 그대로 — 막다가 예비 호가 나가면 더 나쁘다.
ANJANG_WAIT_UNTIL = (7, 30)


def anjang_wait_problem(d, now=None, state_dir=None):
    """평일 정규 호가 오늘 안장출근길 글을 보기 전에 fallback 으로 빌드되려 하면 → 사유(문자열), 아니면 None.
    selftest 의 다시 빌드처럼 지난 호를 다시 만드는 실행은 EDITH_SKIP_ANJANG_WAIT=1 로 건너뛴다."""
    import datetime as _dt
    import os
    from edith.common import now_kst
    if os.environ.get("EDITH_SKIP_ANJANG_WAIT"):
        return None
    now = now or now_kst()
    day = _dt.date.fromisoformat(str(d.get("date"))[:10])
    if day != now.date() or day.weekday() >= 5 or d.get("rewind") or d.get("source_mode") != "fallback":
        return None
    if (now.hour, now.minute) >= ANJANG_WAIT_UNTIL:
        return None
    rec = Path(state_dir or (AUTOMATION / ".state")) / f"anjang-{day.isoformat()}.json"
    try:
        r = json.loads(rec.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        r = {}
    if r.get("found_today") or r.get("code") == 2:   # 오늘 글을 봤거나(그래도 fallback 은 편집 판단) 접속이 안 된다
        return None
    since = "{recent_issues 의 마지막 발행일}"
    return (f"평일({day}) {now:%H:%M} — 안장출근길 오늘 글을 아직 확인하지 않았는데 source_mode 가 fallback 이에요. "
            f"안장 글은 평일 07:29~07:40 에 올라와요. python3 automation/fetch_anjang.py --since {since} --wait-until 07:30 으로 "
            "기다려 주제를 다시 고른 뒤 빌드하세요(07:30 이 지나면 이 검사는 넘어가요 — RUNBOOK 1-1)")


def source_check_problem(d, now=None, cache=None):
    """새 호(오늘, 2026-11-05~, 예비 호 아님)의 숫자가 원 기사 한 곳에만 있으면 → (막을 줄 목록, 알림 줄 목록).
    check_sources.py 가 읽어 둔 기사(.state/articles)로 네트워크 없이 다시 대조한다 — content 를 고친 뒤 빌드해도 다시 본다(edith/twosource.py).
    읽어 둔 기사가 하나도 없으면 알림만(발행을 멈추지 않는다), 못 읽은 기사도 알림만. selftest 의 다시 빌드는 EDITH_SKIP_SOURCE_CHECK=1."""
    import os
    import check_sources
    from edith import twosource
    from edith.common import now_kst
    if os.environ.get("EDITH_SKIP_SOURCE_CHECK"):
        return [], []
    day = str(d.get("date"))[:10]
    if day != (now or now_kst()).date().isoformat() or day < twosource.FROM or d.get("rewind") or d.get("format") != 2:
        return [], []
    arts = check_sources.articles_for(d, offline=True, cache=cache)
    if not any(arts.values()):
        return [], ["숫자 2곳 대조를 아직 안 돌렸어요 — python3 automation/check_sources.py (RUNBOOK 3단계). 원 기사 한 곳에만 있는 숫자는 빌드가 막아요"]
    res = twosource.check(d, arts)
    return res["blocked"], res["warnings"] + [ln.strip(" ↘") for ln in check_sources.cause_lines(d, arts)]


def record_auto_photos(d):
    """형식 3: 빌드가 자동으로 고른 표지·소식 장 사진을 원고(content/{날짜}.json)에 적어 둔다 — 다시 빌드해도 같은 사진이고,
    다음 호가 '최근 7일 안에 쓴 사진'을 원고로 센다(fetch_photo.story_used). 손으로 넣은 사진은 건드리지 않는다."""
    path = content.CONTENT_DIR / f"{d['date']}.json"
    raw = json.loads(path.read_text(encoding="utf-8"))
    cards_raw = raw.setdefault("cards", {})
    picked = []
    cov, cov_raw = d["cards"]["cover"], cards_raw.setdefault("cover", {})
    if cov.get("photo_auto") and not cov_raw.get("photo"):
        cov_raw.update({k: cov[k] for k in ("photo", "credit", "focus", "photo_auto") if cov.get(k)})
        picked.append(f"표지 {cov['photo']}")
    by_no = {int(ci.get("no", 0)): ci for ci in cards_raw.get("issues") or []}
    for ci in d["card_issues"]:
        tgt = by_no.get(int(ci["no"]))
        if ci.get("photo_auto") and tgt is not None and not tgt.get("photo"):
            tgt.update({k: ci[k] for k in ("photo", "credit", "focus", "photo_auto") if ci.get(k)})
            picked.append(f"{int(ci['no']):02d} {ci['photo']}")
    if picked:
        path.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  사진 자동 고름(원고에 적어 둠 — 바꾸려면 photo·credit 을 직접 쓰고 다시 빌드): {' · '.join(picked)}")


def market_for(date):
    """뉴스레터 맨 위 시세판(2026-11-22~) — automation/market/{날짜}.json, 없으면 네이버 증권에서 받아 저장한다.
    받지 못하면 None(시세판만 빠지고 빌드는 계속 — 틀린 숫자를 싣느니 비운다). 한 번 받은 파일은 다시 빌드해도 그대로 쓴다(기록)."""
    import fetch_market
    path = fetch_market.MARKET_DIR / f"{date}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    try:
        data = fetch_market.fetch(date)
    except Exception as e:  # noqa: BLE001 — 시세판은 덤이다
        print(f"  ⚠ 시세판을 받지 못해 빼고 만든다({type(e).__name__}: {e}) — 나중에 python3 automation/fetch_market.py {date} 뒤 다시 빌드")
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"  시세판  automation/market/{date}.json ({data['asof']})")
    return data


# 2026-12-13 호~ 카드 사진은 모두 힉스필드 AI 장면(운영자 12/12 "이미지가 중요하니 뉴스발행할때 힉스필드써 기본이미지 쓰니까 너무 구려보이잖아").
# 사진 목록 자동 고르기·실사·핵심어 표지로 나가지 않게 빌드가 막는다 — 힉스필드가 안 되면 발행을 멈추고 운영자에게 알린다.
HF_PHOTOS_FROM = "2026-12-13"
HF_CREDIT = "Higgsfield"
# 2026-12-17~12-18 힉스필드 쉼(운영자 12/17 "내일까지는 힉스필드 쓰지 말고" → 대신 "기사 사진으로"). 이 날짜 호는 카드마다 그 소식 기사에 실린 사진
# (`read_article.py <주소> --photo`, 출처 '사진 = ○○ 기사 사진')만 쓴다 — 사진 목록 자동 고르기·기본 사진은 그대로 막는다. 12/19 호부터 다시 힉스필드.
HF_PAUSE = ("2026-12-17", "2026-12-18")
ARTICLE_CREDIT = "기사 사진"
# 2026-12-18~ 운영 주체가 어사이드(자비스)로 바뀜(운영자 12/18 '클로드코드는 중지하고 너가 매일 8시에 발행'). 어사이드 환경엔 힉스필드 도구가 없어
# AI 장면은 어사이드 이미지 생성으로도 만든다 — 출처 줄 '이미지 = AI 생성(○○)' 이면 힉스필드와 같이 통과. 실사·목록 자동 사진은 그대로 막는다.
AI_CREDIT = "AI 생성"
# 12/18 운영자 '사진 퀄리티가 해상도 낮고' — AI 도구가 막힌 날 기사 썸네일(600×400 등)을 1080×1440 카드에 2배 넘게 늘려 흐려졌다.
# 그런 날은 무료 사진(Unsplash·Pexels 라이선스, 고해상도)도 쓸 수 있게 하고, 1.1배 넘게 늘려야 하는 사진은 12/19 호~ 막는다.
STOCK_CREDITS = ("Unsplash", "Pexels")
PHOTO_RES_FROM = "2026-12-19"
# AI 이미지 도구가 모두 막힌 날(한도·로그인)은 예비 호로 넘기지 않고, 운영자가 12/17 승인한 '기사 사진'으로 낸다 — 원고 `photo_fallback` 에 이유 한 줄이 있을 때만.


def _photo_too_small(photo, date):
    """카드(1080×1440 가득)에 1.1배 넘게 늘려야 하는 사진이면 이유 한 줄. 파일을 못 읽으면 막지 않는다."""
    if not photo or str(date) < PHOTO_RES_FROM:
        return ""
    try:
        size = image_size(ROOT / photo)
    except OSError:
        return ""
    if not size:   # 2026-12-23: PIL 로 재다가 PIL 이 없는 클라우드 세션에서 검사가 조용히 통과하고 있어 표준 라이브러리로 바꿨다
        return ""
    w, h = size
    k = max(1080 / w, 1440 / h)
    return f"사진이 작아 흐려짐({photo} {w}×{h} — {k:.1f}배로 늘려야 함, 1.1배까지)" if k > 1.1 else ""


def higgsfield_photo_problem(d):
    """표지·소식 장 사진 중 힉스필드 AI 장면이 아닌 것. 빈 목록이면 통과."""
    # 예비 호(rewind)는 지난 호 사진을 다시 쓰므로 검사하지 않는다 — 12/16 예비 호가 이 검사(exit 6)에 막혀 발행·발송이 모두 빠졌다.
    if d.get("rewind") or str(d.get("date")) < HF_PHOTOS_FROM or str(d.get("date")) == "2026-12-17":   # 12/17 호는 힉스필드로 이미 나갔다(다시 빌드해도 막지 않게)
        return []
    if str(d.get("date")) in HF_PAUSE:
        needs, what = (ARTICLE_CREDIT,), "기사 사진"
    elif str(d.get("photo_fallback") or "").strip():
        needs, what = (HF_CREDIT, AI_CREDIT, ARTICLE_CREDIT, *STOCK_CREDITS), "AI 장면·무료 사진·기사 사진"
    else:
        needs, what = (HF_CREDIT, AI_CREDIT), "AI 장면"
    cards = d.get("cards") or {}
    slots = [("표지", cards.get("cover") or {})]
    slots += [(f"소식 {c.get('no', i + 1):02d}" if isinstance(c.get("no", i + 1), int) else f"소식 {i + 1}", c)
              for i, c in enumerate(d.get("card_issues") or cards.get("issues") or [])]
    if (cards.get("deep") or {}).get("photo"):
        slots.append(("04 장", cards["deep"]))
    bad = []
    for name, c in slots:
        small = _photo_too_small(c.get("photo"), d.get("date"))
        if small:
            bad.append(f"{name}: {small}")
        if not c.get("photo"):
            bad.append(f"{name}: 사진 없음")
        elif c.get("photo_auto"):
            bad.append(f"{name}: 사진 목록에서 자동으로 고름({c['photo']})")
        elif not any(n in str(c.get("credit") or "") for n in needs):
            bad.append(f"{name}: {what} 아님({c['photo']} · {c.get('credit') or '출처 없음'})")
    return bad


def mail_photos(d):
    """메일용 작은 사진(가로 1080, `-m.jpg`) — 원본은 장당 0.4~1MB 라 메일에 여섯 장 넣으면 무겁다. 표지는 세로로 길어 제목 뒤 글이 밀리므로 위쪽만 자른다.
    ffmpeg 가 없는 환경이면 만들지 않는다 — 메일이 원본을 쓴다(plain_mail.photo)."""
    import shutil
    import subprocess
    from edith.common import plain_on
    from edith.plain_mail import mail_photo_path
    if not plain_on(d) or not shutil.which("ffmpeg"):
        return []
    cov, made = (d.get("cards") or {}).get("cover") or {}, []
    for i, c in enumerate([cov, *(d.get("card_issues") or [])]):
        rel = str(c.get("photo") or "")
        if not rel or not (ROOT / rel).exists():
            continue
        crop = "crop=iw:min(ih\\,iw*0.86):0:(ih-oh)*0.18," if i == 0 else ""
        out = ROOT / mail_photo_path(rel)
        r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(ROOT / rel), "-vf", f"{crop}scale=1080:-2", "-q:v", "5", str(out)], capture_output=True, text=True)
        if r.returncode:
            print(f"  ↘ 메일용 작은 사진을 못 만들어 원본을 씁니다({rel}): {r.stderr.strip()[-120:]}")
            out.unlink(missing_ok=True)
        else:
            made.append(out)
    return made


def stop_if_not_higgsfield(d):
    bad = higgsfield_photo_problem(d)
    if bad:
        if str(d.get("date")) in HF_PAUSE:
            print("✗ 12/17~12/18 호 카드 사진은 모두 그 소식 기사에 실린 사진이어야 합니다(운영자 12/17 '기사 사진으로'). 사진 목록·기본 사진으로 발행하지 않고 멈춥니다:")
            for b in bad:
                print(f"    {b}")
            print("  → 카드마다 `python3 automation/read_article.py <그 소식 기사 주소> --photo assets/photos/{날짜}-0N.jpg` 로 받아 photo·credit 을 넣고 다시 빌드하세요. 힉스필드는 쓰지 않습니다.")
            sys.exit(6)
        print("✗ 카드 사진은 모두 AI 장면(출처 '이미지 = AI 생성(…)')이고 1080×1440 을 채울 만큼 커야 합니다(2026-12-13~ 운영자 12/12, 해상도 12/18). 멈춥니다:")
        for b in bad:
            print(f"    {b}")
        print("  → RUNBOOK '사진 7장'대로 AI 장면으로 다시 만드세요. AI 도구가 모두 막혔으면 원고에 photo_fallback 이유 한 줄을 넣고 큰 무료 사진(Unsplash·Pexels, 출처 '사진 = Unsplash · 작가명')이나 큰 기사 사진으로 바꾸세요.")
        sys.exit(6)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("date", help="YYYY-MM-DD (KST)")
    ap.add_argument("--check", action="store_true", help="검증만 하고 파일은 쓰지 않음")
    ap.add_argument("--no-cards", action="store_true")
    ap.add_argument("--site-url", help="미리보기 전용: 이미지·링크 기준 URL 덮어쓰기(커밋할 빌드에는 쓰지 않는다)")
    args = ap.parse_args()

    cfg = load_config()
    try:
        d = content.load(args.date)
    except content.ContentError as e:
        raise SystemExit(f"✗ 콘텐츠 검증 실패\n{e}")
    stop_if_not_higgsfield(d)
    if args.check:
        print(f"✓ content/{args.date}.json 검증 통과 (VOL.{d['vol']}, 아이템 {len(d['all_items'])}개{', 형식 3' if d.get('format3') else ''})")
        print_style(d)
        print_read_through(d)
        print_format3(d)
        return

    wait = anjang_wait_problem(d)
    if wait:
        print(f"✗ {wait}")
        sys.exit(4)
    # 숫자 2곳 대조(2026-11-05~, 원칙 2) — 11/03·11/04 호에 원 기사 한 곳에만 있는 숫자가 2~4개씩 나갔다
    single, notes = source_check_problem(d)
    for n in notes:
        print(f"  ↘ {n}")
    if single:
        print("✗ 숫자 2곳 대조 — 원 기사 한 곳에만 있는 숫자(원칙 2). content 를 고친 뒤 다시 빌드하세요:")
        for b in single:
            print(f"    {b}")
        sys.exit(5)

    stop_if_not_higgsfield(d)   # 사진 목록 자동 고르기를 원고에 적기 전에 막는다
    site_url = args.site_url or cfg["site_url"]
    if d.get("format3"):
        record_auto_photos(d)
    if args.date >= newsletter.NL_PLUS_FROM:
        d["market"] = market_for(args.date)
    rep = newsletter.repeated_numbers(d) if args.date >= newsletter.H_VOICE_FROM else []
    if rep:
        print("  ⚠ 같은 숫자 되풀이 — 그래프는 새 비교로(RUNBOOK cards.deep.chart): "
              + " · ".join(f"그래프 '{lab}' {v} = {where}" for lab, v, where in rep))
    if args.date >= newsletter.H_VOICE_FROM and not d.get("rewind") and not d.get("format3") and not ((d.get("cards") or {}).get("deep") or {}).get("chart"):
        print("  ⚠ 오늘의 그래프(cards.deep.chart)가 없다 — 2026-11-22~ 매일 넣는 칸(RUNBOOK). H PICK·다른 4가지에서 같은 잣대 숫자 3개를 찾아 보기")
    for line in (newsletter.todo_repeats(d) if args.date >= newsletter.H_VOICE_FROM else []):
        print(f"  ⚠ '오늘 챙길 것'이 '그래서 뭐가 달라져?'와 거의 같은 말 — 더 구체적인 행동·날짜로 바꾸기(RUNBOOK todo): {line}")
    pick = (d.get("card_issues") or [{}])[0]
    if args.date >= content.BIG_DATE_WARN_FROM and not d.get("rewind") and content.card_number_is_date(pick):
        print(f"  ⚠ H PICK 큰 숫자가 날짜·기간 '{pick.get('number')}' — 독자 몫(금액·비율·사람 수)을 큰 숫자로, 날짜는 number_label·제목으로"
              "(12/01·12/04·12/08·12/12 네 번 — 2026-12-13 주간 루틴)")
    if newsletter.pick_title_repeats(d):
        print("  ⚠ H PICK 제목이 표지 제목과 같은 말 — big_issue.title 에 더 구체적인 제목(날짜·범위·숫자)을 따로 쓰기(RUNBOOK cards·big_issue)")
    if args.date >= fetch_trends.TREND_FROM and not d.get("rewind"):
        trade, total, top, top_n = fetch_trends.source_mix(d)
        if not trade:
            print(f"  ⚠ 업계지·트렌드 매체 소재 0/{total} — 메인 1개 이상은 fetch_trends.py 의 업계지 소재로(RUNBOOK 1-1d, 운영자 11/30 '맨날 같은 소스로 하지 말고')")
        if top_n > 3:
            print(f"  ⚠ 한 매체가 메인 {top_n}개 소식 출처에 나옴({top}) — 출처 매체를 넓히기(RUNBOOK 1-1d)")
    for line in content.box_notes(d):
        print(f"  {line}")
    for line in newsletter.closing_repeats_todo(d):
        print(f"  ⚠ 맺음말이 '오늘 챙길 것'을 되풀이 — 맺음말은 H 의 느낌·내일 약속만(RUNBOOK question.closing): {line}")
    d["send_time_kst"] = send_time_on(d["date"], cfg)  # 뉴스레터 푸터·카드 하단·캡션의 발송 시각 문구(지난 호는 그때 시각)
    files, card_report = [], []
    if not args.no_cards:
        out_dir = INSTAGRAM_DIR / args.date
        files, card_report = render_cards(d, out_dir)
        frames = []
        if not d.get("rewind"):   # 예비 호는 릴스를 올리지 않는다
            frames = render_reel_frames(d, out_dir)
            if frames:
                print(f"  세로 릴스  instagram/{args.date}/reel_frames/ ({len(frames)}장)")
        kind, story = render_story_frames(d, out_dir, hook=bool(frames))
        if story:
            print(f"  아침 스토리  instagram/{args.date}/story/ ({kind} {len(story)}장{' + 훅 화면' if frames else ''})")
        caption = site.instagram_caption(d, site_url)
        (out_dir / "caption.txt").write_text(caption + "\n", encoding="utf-8")
        comment = site.first_comment(d)
        (out_dir / "first_comment.txt").write_text(comment + "\n", encoding="utf-8")
        (out_dir / "reel_caption.txt").write_text(site.reel_caption(d) + "\n", encoding="utf-8")
        (out_dir / "alt_text.json").write_text(json.dumps(site.alt_texts(card_report), ensure_ascii=False, indent=1) + "\n",
                                              encoding="utf-8")   # 캐러셀 장마다 대체 텍스트(post_instagram.py)
        (out_dir / "index.html").write_text(site.gallery_page(d, site_url, files, caption, comment), encoding="utf-8")

    # 뉴스레터 프로필의 'N장 카드뉴스'는 이슈 카드 수(표지·마무리 제외, VOL.092 와 같은 기준)
    n_issue_cards = len(d["card_issues"]) if files else 0
    if not args.no_cards and make_mail_hero(d, ROOT / "instagram" / args.date):
        print(f"  메일 표지 그림 instagram/{args.date}/mail_hero.jpg")
    mail_photos(d)
    (ROOT / f"{args.date}.html").write_text(newsletter.render(d, site_url, n_issue_cards), encoding="utf-8")
    if d.get("quiz"):   # 금요일 '이번 주 퀴즈' 웹 화면(메일 1번 문제 버튼이 여기로 온다)
        from edith import quiz as quiz_mod
        (ROOT / "quiz").mkdir(exist_ok=True)
        (ROOT / "quiz" / f"{args.date}.html").write_text(quiz_mod.page(d, site_url), encoding="utf-8")
        print(f"  금요일 퀴즈  quiz/{args.date}.html ({len(d['quiz']['questions'])}문제)")
    manifest = site.update_manifest(d, site_url, len(files), send_time_on(d["date"], cfg))
    site.regenerate_index(manifest)
    site.write_feeds(manifest, site_url)   # feed.xml(RSS)·sitemap.xml

    print(f"✓ VOL.{d['vol']} {args.date} 빌드 완료")
    print(f"  뉴스레터  {args.date}.html")
    if files:
        print(f"  카드뉴스  instagram/{args.date}/ ({len(files)}장)")
    overflow = [c for c in card_report if c["overflow"]]
    shrunk = [c for c in card_report if c["k"] < 1 and not c["overflow"]]
    for c in shrunk:
        print(f"  ↘ {c['file']}: 글자 {round((1 - c['k']) * 100)}% 자동 축소 — 가능하면 문장을 줄이세요")
    for n in small_text_notes(card_report, d["date"]):
        print(f"  ↘ {n}")
    if files and not d.get("rewind"):   # 빈 띠 검사(12/17~ — 12/12 회고, edith/blank.py). 예비 호는 옛 양식이라 뺀다
        from edith.blank import blank_band_notes
        for n in blank_band_notes(sorted((INSTAGRAM_DIR / args.date / "ig").glob(f"*_edit_h_{args.date}_*.jpg"))):
            print(f"  ↘ {n}")
    print_style(d)
    print_read_through(d)
    print_format3(d)
    if (d.get("format") == 2 and not d.get("rewind") and len(d["briefs"]) < content.BRIEFS_TARGET
            and str(d["date"]) < content.BRIEFS_FROM):   # 10/16~ 는 style.brief_check 가 알린다(주말·공휴일 3개 허용 — Codex 리뷰)
        # 2026-10-03 회고: '괜찮아요'라고 알려 줘서 10/2·10/3 이틀 연속 3개로 나갔다 — 원칙 1(5개)을 분명히 한다
        print(f"  ↘ 한 줄 뉴스 {len(d['briefs'])}개 — 원칙 1은 {content.BRIEFS_TARGET}개(메인 5 + 한 줄 뉴스 5 = 10개 주제)."
              " RUNBOOK 1-2 보강 소스(정부 보도자료·생활 제도 변경·교통·가격)로 한 번 더 찾고, 그래도 확인된 소식이 없으면"
              " 6단계 보고 '한 줄 뉴스:' 줄에 사유를 적으세요")
    thin = [f"{x.get('no', '?')} {str(x.get('title', ''))[:16]}" for x in d.get("all_items") or []
            if len(x.get("sources") or []) < 2]
    if d.get("format") == 2 and not d.get("rewind") and thin:
        print(f"  ↘ 출처 1건뿐인 이야기: {', '.join(thin)} — 원칙 2(원 기사 2건 이상). 두 번째 원 기사를 찾아 sources 에 더하세요")
    cover = (d.get("cards") or {}).get("cover") or {}
    if d.get("format") == 2 and not d.get("rewind") and not d.get("format3") and files and not cover.get("photo"):
        # 2026-10-05 호가 이 경고에도 사진 없이 나갔다(캐러셀 도달 10, 실사 평균 14) — 바로 쓸 대체 사진을 함께 알려 준다
        import fetch_photo
        words = " ".join(str(x) for x in (d.get("title"), cover.get("title"), cover.get("keyword"), d.get("hero_title")) if x)
        cands = fetch_photo.library(d["date"], words)
        alt = [c for c in cands if c["score"]][:2] or [c for c in cands if c.get("neutral")][:1]   # 맞는 게 없으면 중립 사진(2026-10-25)
        print("  ↘ 표지 사진 없음(핵심어 표지) — 원칙 9(표지는 실사 사진). 위키미디어 검색어를 3개 이상 시도했고 그래도 없으면"
              " 지난 호에서 검수한 대체 사진을 쓰세요: python3 automation/fetch_photo.py --library \"주제어\""
              + (" — 지금 쓸 수 있는 후보: " + ", ".join(f"{c['photo']}({c['subject']}{', 중립' if not c['score'] else ''})" for c in alt) if alt else "")
              + ". 그래도 못 썼다면 6단계 보고 '표지:' 줄에 사유를 적으세요")
    elif d.get("format") == 2 and not d.get("rewind") and cover.get("photo"):
        import fetch_photo
        import datetime as _dt
        last = fetch_photo.last_used(cover["photo"], d["date"])
        if last and (_dt.date.fromisoformat(d["date"]) - _dt.date.fromisoformat(last)).days <= fetch_photo.RECENT_DAYS:
            # 2026-10-22 운영자: 같은 표지가 1~2주 간격으로 반복됐다 — 30일 안에 쓴 사진이면 알린다
            print(f"  ↘ 표지 사진 {cover['photo']} 을 {last} 호에도 썼어요 — {fetch_photo.RECENT_DAYS}일 안에 같은 표지는 피드에서 반복으로 보인다."
                  " 위키미디어에서 새 사진을 찾거나 --library 가 주는 다른 후보를 쓰세요")
        # 힉스필드 그림은 그날 소식 전용이라 library.json 에 넣지 않는다(RUNBOOK '사진 7장') — 12/12·12/13 호에 넣으라는 경고가 거꾸로 떴다
        if not fetch_photo.registered(cover["photo"]) and "higgsfield" not in str(cover.get("credit") or "").lower():
            print(f"  ↘ 새 표지 사진 {cover['photo']} — 대체 사진 목록(assets/photos/library.json)에 subject·tags 한 줄을 더해 두세요")
    if overflow:
        print("✗ 넘친 카드(20% 축소로도 안 들어감) — 해당 카드 문장을 줄인 뒤 다시 빌드하세요:")
        for c in overflow:
            print(f"    {c['file']}")
        sys.exit(3)


if __name__ == "__main__":
    main()
