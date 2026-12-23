"""경로·설정·날짜·인라인 마크업 등 모든 모듈이 같이 쓰는 것들."""
import datetime as dt
import html
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AUTOMATION = ROOT / "automation"
CONTENT_DIR = ROOT / "content"
INSTAGRAM_DIR = ROOT / "instagram"
MANIFEST = ROOT / "manifest.json"
INDEX = ROOT / "index.html"

KST = dt.timezone(dt.timedelta(hours=9))
WEEKDAYS = "월화수목금토일"
WEEKDAYS_EN = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]


def image_size(path):
    """JPEG·PNG 의 (가로, 세로) 픽셀 — 이미지 라이브러리 없이 파일 머리만 읽는다. 모르는 형식이면 None."""
    b = Path(path).read_bytes()
    if b[:8] == b"\x89PNG\r\n\x1a\n":
        return int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")
    if b[:2] != b"\xff\xd8":
        return None
    i = 2
    while i + 9 < len(b):
        if b[i] != 0xFF:
            i += 1
            continue
        marker = b[i + 1]
        if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
            return int.from_bytes(b[i + 7:i + 9], "big"), int.from_bytes(b[i + 5:i + 7], "big")
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
            i += 2
            continue
        i += 2 + int.from_bytes(b[i + 2:i + 4], "big")
    return None


CARD_W, CARD_H_45, CARD_H_34 = 1080, 1350, 1440


def card_height(date=None):
    """카드 세로 길이 — 4:5(1350), config.instagram.card_ratio_from 날짜부터 3:4(1440).
    2026-10-30 운영자 '슬라이드투티켓 템플릿 ver.3 참고'(automation/reviews/2026-10-30-template-v3.md): 인스타 프로필 격자가
    2025-01 부터 3:4 라 4:5 카드는 격자에서 좌우가 잘리고, 3:4 게시는 2025-05 부터 된다. 날짜로 나눠 지난 호는 그때 크기로 다시 만든다."""
    start = (load_config().get("instagram") or {}).get("card_ratio_from")
    day = str(date or now_kst().date())[:10]
    return CARD_H_34 if start and day >= start else CARD_H_45


def dive_on(d):
    """딥다이브 카드 날인가 — 형식 2 정규 호에 cards.dive 가 있고 config.instagram.dive_card_from 날짜부터.
    2026-11-01 운영자 '딥다이브 카드 지금 바로 만들어줘'(reviews/2026-11-01-moneygraphy.md '인스타 화면' A). 끄려면 dive_card_from 을 null."""
    start = (load_config().get("instagram") or {}).get("dive_card_from")
    return bool(start and str(d.get("date") or "")[:10] >= str(start) and d.get("format") == 2 and not d.get("rewind")
                and (d.get("cards") or {}).get("dive"))


# 표지(썸네일) 사진 톤 — 2026-12-04 운영자 '전체적으로 사진들이 채도가 낮네? 어두운 곳 같기도' · '유입 후킹이라 썸네일이 가장 중요'.
# 시안 automation/reviews/2026-12-04-photo-tone/mock2.jpg. 이 날짜 호(저녁 게시는 이 날짜 저녁)부터:
#  ① 표지의 검은 막을 글씨 뒤(아래쪽)에만 남기고 사진 가운데는 걷는다 ② 어둡거나 색이 빠진 사진만 살짝 밝게·진하게 보정한다
#  (이미 밝고 색이 진한 사진은 그대로 — 다 똑같이 세게 걸면 금빛이 주황으로 뜨고 사람·음식 색이 부자연스럽다).
PHOTO_TONE_FROM = "2026-12-24"   # 처음 12/05 → 12/11 로 냈으나 PR 이 머지되지 않아, 이미 나간 호는 그대로 두려고 12/24 로
PHOTO_DARK = 35        # 밝기(HSV V 평균, %) 이보다 낮으면 밝게
PHOTO_DULL = 40        # 채도(HSV S 평균, %) 이보다 낮으면 진하게
PHOTO_TOO_DARK = 30    # 고를 때 경고 — 보정으로도 피드에서 묻힌다(12/04 저녁 밤 장면 19%)


def photo_tone(rel_path):
    """사진의 (채도 %, 밝기 %) — Pillow 가 없거나 못 읽으면 None(그때는 보정 없이 그대로 쓴다)."""
    try:
        from PIL import Image, ImageStat
        path = Path(rel_path)
        im = Image.open(path if path.is_absolute() else ROOT / path).convert("RGB")
        im.thumbnail((128, 128))
        _, s, v = ImageStat.Stat(im.convert("HSV")).mean
        return s / 2.55, v / 2.55
    except Exception:   # noqa: BLE001
        return None


def photo_tone_filter(rel_path, date):
    """표지 사진에 걸 CSS filter — PHOTO_TONE_FROM 전 호이거나 보정이 필요 없으면 ''."""
    if str(date)[:10] < PHOTO_TONE_FROM:
        return ""
    tone = photo_tone(rel_path)
    if not tone:
        return ""
    sat, val = tone
    parts = (["brightness(1.22)"] if val < PHOTO_DARK else []) + (["saturate(1.25)"] if sat < PHOTO_DULL else [])
    return ("filter:" + " ".join(parts + ["contrast(1.05)"]) + ";") if parts else ""


def photo_tone_warning(rel_path):
    """고를 때 볼 경고 한 줄 — 너무 어두우면 다른 사진(밝은 장면)을 고르라고. 괜찮으면 None."""
    tone = photo_tone(rel_path)
    if tone and tone[1] < PHOTO_TOO_DARK:
        return (f"{rel_path}: 밝기 {tone[1]:.0f}% — 피드 썸네일에서 묻힙니다(보정해도 한계). "
                f"밝은 장면 사진으로 바꾸는 게 좋아요({PHOTO_TOO_DARK}% 이상)")
    return None


def cover_photo_problem(rel_path, height=CARD_H_45):
    """표지 사진이 1080×height(카드 크기)를 꽉 채울 때 10% 넘게 늘어나면(흐려지면) 이유를 돌려준다. 문제 없으면 None."""
    size = image_size(ROOT / rel_path)
    if not size:
        return f"{rel_path}: JPEG·PNG 가 아니거나 크기를 읽을 수 없습니다"
    w, h = size
    scale = max(CARD_W / w, height / h)
    if scale > 1.1:
        return (f"{rel_path}: {w}×{h} 라서 표지(1080×{height})를 채우려면 {scale:.2f}배로 늘려야 해 흐려집니다 — "
                f"세로 {height}px·가로 1080px 이상인 사진을 쓰세요(fetch_photo.py 는 이 기준으로 고릅니다)")
    return None


def load_config():
    return json.loads((AUTOMATION / "config.json").read_text(encoding="utf-8"))


# 발송 시각이 바뀐 날들 — (이 날짜 전 호, 그때 발송 시각), 날짜순. 마지막 날짜부터는 config.send_time_kst.
# ~10/15 08:00 → 10/16~11/13 08:30(안장출근길을 기다리려고) → 2026-11-14~ 08:00(11/13 운영자 '발행은 8시로 변경해줘')
SEND_TIME_HISTORY = (("2026-10-16", "08:00"), ("2026-11-14", "08:30"))


def send_time_on(date, cfg=None):
    """그 호가 실제로 나간(나갈) 발송 시각 — 지난 호를 다시 빌드해도 발행 시각·구조화 데이터·문구가 바뀌지 않게."""
    for before, t in SEND_TIME_HISTORY:
        if str(date) < before:
            return t
    return (cfg or load_config())["send_time_kst"]


def send_time_ko(t):
    """'09:00' → '오전 9시', '08:30' → '오전 8시 30분' (뉴스레터·카드 문구용)."""
    h, m = map(int, t.split(":"))
    ampm, h12 = ("오전", h) if h < 12 else ("오후", h - 12 if h > 12 else 12)
    return f"{ampm} {h12}시" + (f" {m}분" if m else "")


def now_kst():
    return dt.datetime.now(KST)


def parse_date(s):
    return dt.date.fromisoformat(s)


def weekday_ko(d):
    return WEEKDAYS[d.weekday()]


# E36 월·수·금 저장 A/B(2026-12-23~2027-01-05) — 운영자 12/23 승인('RUNBOOK 저장 권유 금지 규칙 풀고 월수금 A/B 테스트로 바꾸자!').
# 월·수·금 발행 호만 09 마무리(저장각: 오늘의 3줄 요약 + 이번 주 챙길 것 + '다시 보려면 저장' 한 줄)와 캡션 저장 안내 1줄을 붙인다.
# 화·목·토·일 호는 기존 그대로(댓글 질문 하나, 저장 권유 없음) — A/B 통제군(references.md E36).
SAVE_AB_FROM, SAVE_AB_UNTIL = "2026-12-23", "2027-01-05"
SAVE_AB_WEEKDAYS = (0, 2, 4)   # 월·수·금


def save_ab_day(day):
    """E36 저장 A/B 치료군(월·수·금, 2026-12-23~2027-01-05)인가 — 날짜로 가르니 지난 호를 다시 빌드해도 그대로다."""
    s = str(day or "")[:10]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return False
    return SAVE_AB_FROM <= s <= SAVE_AB_UNTIL and parse_date(s).weekday() in SAVE_AB_WEEKDAYS


def esc(s):
    return html.escape(str(s), quote=True)


_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ACCENT = re.compile(r"==(.+?)==")


def md(text, bold_style="", accent_style=""):
    """본문용 최소 마크업: **굵게**, ==강조색==, 줄바꿈(\\n).

    HTML 은 먼저 이스케이프하므로 JSON 에 태그를 직접 넣어도 그대로 글자로 보인다.
    """
    out = esc(text)
    b_attr = f' style="{bold_style}"' if bold_style else ""
    a_attr = f' style="{accent_style}"' if accent_style else ""
    out = _BOLD.sub(lambda m: f"<b{b_attr}>{m.group(1)}</b>", out)
    out = _ACCENT.sub(lambda m: f"<span{a_attr}>{m.group(1)}</span>", out)
    return out.replace("\n", "<br>")


def plain(text):
    """마크업 기호를 떼어낸 순수 텍스트(메타 태그·캡션용)."""
    text = _BOLD.sub(r"\1", str(text))
    text = _ACCENT.sub(r"\1", text)
    return text.replace("\n", " ")


# 2026-12-24 호~ 문장·숫자 검사(운영자 12/23 '네 가지 모두 진행' — 12/23 호 점검에서 나온 것들): 카드 심층 장 제목 숫자는 메일 H PICK 본문에 있어야,
# H PICK 길이·숫자 수, 똑같은 끝맺음, 09 장 3줄 요약은 서로 다른 소식 셋, 출처 줄 날짜는 보이는 매체의 날짜, 읽는 시간은 글자 수로, 메일 제목은 휴대폰 두 줄.
SENSE_FROM = "2026-12-24"
# 2026-12-24 호~ '사진과 글' 양식(운영자 12/23 'ai스러운 문체, 디자인이 보이는데 개선해줘') — 카드·스토리 `plain_cards`, 메일 `plain_mail`, 문체 `voice`
PLAIN_FROM = "2026-12-24"


def plain_on(d):
    """새 양식 날인가 — 형식 3 정규 호만(예비 호·지난 호는 나간 그대로 다시 만들어진다)."""
    return bool(d.get("format3")) and not d.get("rewind") and str(d.get("date", ""))[:10] >= PLAIN_FROM


def latest_source_date(sources, issue_date):
    """'MM.DD' 출처 날짜 가운데 발행일에 가장 가까운 것 — 해를 넘긴 12.30 이 01.02 보다 뒤로 가지 않게 발행 달보다 큰 달은 지난해로 본다."""
    month = int(str(issue_date)[5:7])
    best = ""
    for s in sources:
        m = re.fullmatch(r"\s*(\d{1,2})\.(\d{1,2})\s*", str(s.get("date") or ""))
        if m:
            key = (0 if int(m.group(1)) > month else 1, int(m.group(1)), int(m.group(2)))
            if not best or key > best[0]:
                best = (key, s["date"].strip())
    return best[1] if best else ""


def source_label(sources):
    """'세계일보·올리브영 09.14' 형태. 날짜는 마지막 출처 기준."""
    names = "⁠·⁠".join(s["name"] for s in sources)
    date = sources[-1].get("date", "") if sources else ""
    return f"{names} {date}".strip()
