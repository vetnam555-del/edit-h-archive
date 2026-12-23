"""카드뉴스(1080×1350, 4:5 — config.instagram.card_ratio_from 부터 1080×1440, 3:4) — VOL.092 '매거진 엔진'(로컬 templates/magazine/cards.js) 이식 + 2026-09-24 개선안(B).

Design M 카드뉴스 키트 '매거진 세트'(표지 24 → 본문 9 → 마무리 9) 규격을 재현한 것으로, 키트 원본
파일·이미지는 쓰지 않고 실측한 치수·색만 옮겼다. 키트의 핑크는 EDIT H 브랜드 버밀리언 계열로 바꿨다.

  01      표지     EDIT H. 워드마크(비스킷식) + 머리말 + 띠 제목 두 줄(뉴닉식) + 핵심어 대형 마커·다른 이슈 스티커 3개
                   또는 실사 사진 풀블리드(위·아래만 어둡게, 스티커 없음)
  02      요약     '오늘의 6가지 한눈에' — 번호·제목·숫자 목록(키트 본문 19·20 문법). 저장을 부르는 카드
  03~08   이슈 6장  말풍선 태그 → 형광 마커 숫자 → 보조 수치 상자 → 번호 배지 → 제목 → 짧은 본문 → '그래서 뭐가 달라져?' 대화
                   H PICK 1장은 검정 배경 + 윤곽 숫자 + 노란 '(H PICK · 오늘의 핵심)', compare형은 BEFORE/AFTER 상자
  09      관찰     H의 한 줄 관찰(마트 '시식후기'식 에디터 결론)
  10      마무리   오늘의 저장각 + 프로필 카드(10개 이슈 전문 · 6장 핵심 카드 · N호 누적 발행)

형식 2(5가지 + 한 줄 뉴스, 2026-09-26~): 01 표지 → 02 5가지 요약 → 03 H PICK → 04 심층 '왜 중요해?'(숫자 상자 + 요점) → 05~08 이슈 4장
  → 09 에디터 H 노트(안경 마크 + 한 줄, 금요일엔 투표 결과) → 10 마무리(월요일엔 A/B 투표)

개선안(B)을 고른 근거(A 현재·B·C 블랙 시안을 같은 내용으로 렌더링해 피드 390px·그리드 130px 크기로 측정):
표지 최대 글자가 그리드에서 10px→36px, 카드당 글자 127→90자, 피드 본문 10.5→11.9px, 출처 글자 대비 3.1→4.5:1 이상.

마크업: ==강조== = 형광 마커(검정 카드에서는 밝은 버밀리언 글자), **굵게**, \\n 줄바꿈.
넘치면 렌더러가 --k 배율로 글자를 최대 20%까지 줄인다(content.CARD_LIMITS 가 먼저 막는다).
"""
import base64
import mimetypes
import re

from .common import (PHOTO_TONE_FROM, ROOT, SENSE_FROM, card_height, dive_on, esc as _esc, latest_source_date, load_config, parse_date,
                     photo_tone_filter, plain_on, save_ab_day, send_time_ko, send_time_on)

W, H = 1080, 1350
TEXT, SUB, MUTED = "#282F38", "#555558", "#939393"
SRC_LIGHT = "#767676"  # 흰 배경 위 작은 글자 — WCAG AA 4.5:1 (#939393 은 3.1:1 이라 미달)
ACC_BG, ACC_INK, ACC_ON_DARK, ACC_FILL = "#FFDCCB", "#B23A0F", "#FF9466", "#FFC9AD"
CHIP_DARK, BOX = "#363636", "#F3F3F3"
INK, PAPER, ACC = "#0D0C0A", "#F5F1E8", "#FF5233"  # 브랜드 원색(프로필 마크)
SANS = "'Pretendard','Noto Sans KR',sans-serif"
WEEKDAY_FULL = {"월": "월요일", "화": "화요일", "수": "수요일", "목": "목요일", "금": "금요일", "토": "토요일", "일": "일요일"}

CSS = """
*{margin:0;padding:0;box-sizing:border-box;}
body{background:#777;width:1080px;}
.card{position:relative;width:1080px;height:1350px;overflow:hidden;font-family:%(sans)s;word-break:keep-all;
  -webkit-font-smoothing:antialiased;--k:1;}
.bal{text-wrap:balance;}
.body{position:absolute;inset:0;display:flex;flex-direction:column;overflow:hidden;}
""" % {"sans": SANS}

_BOLD = re.compile(r"\*\*(.+?)\*\*")
_MARK = re.compile(r"==(.+?)==")
# 따옴표로 묶은 짧은 말('이동 시간 대비 만족'을)은 중간에서 줄이 갈리면 뜻이 끊겨 보이므로 한 덩어리로 둔다
_QUOTE = re.compile(r"(?:&#x27;|&quot;|[‘“])[^<>*=\n]{1,14}?(?:&#x27;|&quot;|[’”])[가-힣]{0,2}")


def esc(s):
    # 가운뎃점(·) 앞뒤에서 줄이 끊기면 다음 줄이 '·'로 시작하므로 단어 결합자(U+2060)로 묶는다
    # '60.8%가'처럼 숫자·% 뒤 조사가 다음 줄로 떨어지지 않게도 묶는다
    s = re.sub(r"(?<=\S)·(?=\S)", "⁠·⁠", _esc(s))
    return re.sub(r"(?<=[%0-9])(?=[가-힣])", "⁠", s)


def plain(s):
    return esc(_MARK.sub(r"\1", _BOLD.sub(r"\1", str(s or ""))))


def mk(s, strong=TEXT, dark=False):
    hi = (f'<span style="color:{ACC_FILL};">\\1</span>' if dark
          else f'<span style="background:linear-gradient(180deg,transparent 58%,{ACC_FILL} 58%);">\\1</span>')
    out = _QUOTE.sub(lambda m: f'<span style="white-space:nowrap;">{m.group(0)}</span>', esc(s or ""))
    out = _BOLD.sub(f'<b style="font-weight:700;color:{strong};">\\1</b>', out)
    return _MARK.sub(hi, out).replace("\n", "<br>")


def fs(px):
    return f"calc({px}px*var(--k))"


def fit_size(text, max_px):
    units = sum(1 if re.match(r"[가-힣]", ch) else 0.62 if ch.isdigit() else 0.86 if ch == "%"
                else 1 if ch in "→←↑↓" else 0.6 for ch in str(text))
    return min(max_px, int(860 // max(units, 1)))


def chip_row(items, size=36):
    cells = "".join(
        f'<div style="height:{round(size * 1.85)}px;padding:0 {round(size * 0.45)}px;display:flex;align-items:center;'
        f'background:{CHIP_DARK if dark else ACC_BG};color:{ACC_ON_DARK if dark else ACC_INK};font-weight:700;'
        f'font-size:{size}px;line-height:1;letter-spacing:-0.5px;white-space:nowrap;box-shadow:0 2px 5px rgba(0,0,0,.14);">'
        f'{esc(text)}</div>'
        for text, dark in items)
    return f'<div style="display:flex;justify-content:center;gap:12px;">{cells}</div>'


def bubble(text):
    """표지 18 말풍선 — 이슈 태그."""
    return (f'<div style="position:relative;display:inline-block;margin-bottom:38px;">'
            f'<div style="background:#FFFFFF;border:2px solid #000000;border-radius:50%;padding:22px 40px;font-weight:500;'
            f'font-size:{fs(30)};line-height:1;color:#111111;white-space:nowrap;">{esc(text)}</div>'
            f'<svg width="30" height="26" viewBox="0 0 30 26" style="position:absolute;right:22%;bottom:-21px;overflow:visible;">'
            f'<path d="M2 -4 L24 22 L18 -4 Z" fill="#FFFFFF"/>'
            f'<path d="M2 -1 L24 22 L18 -1" fill="none" stroke="#000000" stroke-width="2" stroke-linejoin="round"/></svg></div>')


def marked_number(text):
    """본문 10 — 진한 숫자 + 버밀리언 형광 마커."""
    size = fit_size(text, 150)
    return (f'<div style="display:inline-block;padding:0 .08em;font-weight:800;font-size:{fs(size)};line-height:1.08;'
            f'letter-spacing:-3px;color:{TEXT};white-space:nowrap;'
            f'background:linear-gradient(180deg,transparent 60%,{ACC_FILL} 60%);">{esc(text)}</div>')


def outlined(text, line="#FFFFFF"):
    """표지 18 색 채움 + 윤곽 글자 — H PICK 한 장에만."""
    size = fit_size(text, 172)
    stroke = max(10, round(size / 12))
    base = f"font-weight:800;font-size:{fs(size)};line-height:1.1;letter-spacing:-2px;white-space:nowrap;"
    return (f'<div style="position:relative;display:inline-block;">'
            f'<div style="{base}color:{line};-webkit-text-stroke:{stroke}px {line};">{esc(text)}</div>'
            f'<div style="{base}position:absolute;left:0;top:0;color:{ACC_FILL};">{esc(text)}</div></div>')


def compare_box(cmp, dark, big=False):
    """compare형 — 이전/이후를 한 덩어리 숫자로 뭉개지 않고 2단 상자로 나눈다. 상자 머리는 기본 BEFORE/AFTER, 원고 tag 가 있으면 그 말
    (예상 → 실제처럼 '전·후'가 아닌 비교 — 2026-11-18 운영자 분석: '시장 예상치 → 실제 매출'에 BEFORE/AFTER 가 붙었다)."""
    arrow = ACC_ON_DARK if dark else ACC_INK

    def box(label, value, sub, accent):
        bg = ACC_FILL if accent else ("#1E1E21" if dark else BOX)
        return (f'<div style="flex:1;min-width:0;background:{bg};border-radius:26px;padding:26px 24px;text-align:left;">'
                f'<div style="font-weight:700;font-size:{25 if big else 19}px;letter-spacing:{1 if big else 2}px;color:{ACC_INK if accent else MUTED};">{label}</div>'
                f'<div style="font-weight:800;font-size:{fs(54 if big else 40)};line-height:1.15;letter-spacing:-1px;'
                f'color:{TEXT if accent or not dark else "#FFFFFF"};margin-top:8px;">{esc(value)}</div>'
                f'<div style="font-weight:400;font-size:{fs(27 if big else 20)};line-height:1.35;'
                f'color:{"#5A2A10" if accent else ("#BDBDBD" if dark else SUB)};margin-top:6px;">{esc(sub)}</div></div>')

    return (f'<div style="display:flex;align-items:stretch;gap:14px;width:100%;">'
            f'{box(esc(cmp["from"].get("tag") or "BEFORE"), cmp["from"]["value"], cmp["from"]["label"], False)}'
            f'<div style="flex:none;display:flex;align-items:center;font-weight:800;font-size:34px;color:{arrow};">→</div>'
            f'{box(esc(cmp["to"].get("tag") or "AFTER"), cmp["to"]["value"], cmp["to"]["label"], True)}</div>')


def _frame(inner, bg="#FFFFFF", mark=True):
    """카드 한 장. 표지 밖의 모든 장에 작은 EDIT H. 워드마크를 단다(마트식 — 한 장만 캡처돼 공유돼도 브랜드가 보이게)."""
    wm = ""
    if mark:
        fg = "#FFFFFF" if bg == "#000000" else TEXT
        wm = (f'<div style="position:absolute;left:56px;top:46px;z-index:2;font-weight:900;font-size:26px;line-height:1;'
              f'letter-spacing:-.5px;color:{fg};">EDIT H<span style="color:{ACC};">.</span></div>')
    return f'<section class="card" style="background:{bg};">{wm}{inner}</section>'


def _photo_uri(path):
    p = ROOT / path
    mime = mimetypes.guess_type(p.name)[0] or "image/jpeg"
    return f"data:{mime};base64,{base64.b64encode(p.read_bytes()).decode()}"


def _strip(text, bg, size=74):
    """뉴닉식 띠 제목 — 줄마다 테두리 상자. 그리드 썸네일에서도 제목이 읽히게 한다."""
    return (f'<div style="display:inline-block;background:{bg};border:4px solid {TEXT};padding:10px 22px 12px;'
            f'font-weight:800;font-size:{fs(size)};line-height:1.15;letter-spacing:-1.5px;color:{TEXT};white-space:nowrap;">{plain(text)}</div>')


def _sticker(text, rotate):
    return (f'<div style="display:inline-block;transform:rotate({rotate}deg);background:#FFFFFF;border:3px solid {TEXT};'
            f'padding:10px 18px;font-weight:700;font-size:30px;line-height:1;color:{TEXT};white-space:nowrap;'
            f'box-shadow:0 3px 8px rgba(0,0,0,.14);">{esc(text)}</div>')


# 2026-11-01 운영자 "캐러셀 만들 때 문구만 만들지 마 — 이미지를 쓰거나 캐릭터를 쓴 이미지로. 문구만으로는 들어오고 싶은 마음이 없다".
# 사진 없는 표지(10/31 '급락'·주간 특집 'TOP5')가 글자뿐이었다 → 사진이 없으면 마스코트 H 가 반응하는 표지, 안쪽 이슈 카드엔 H 가 '그래서 뭐가 달라져?'를 묻는다.
MASCOT_CARDS_FROM = "2026-11-02"   # 11/01 호는 이 변경 머지(09:00 뒤) 전에 만들어져 08:30 에 나간다
MASCOT_DIR = ROOT / "assets" / "mascot"
_POSE_SHOCK = re.compile(r"급락|폭락|하락|떨어|빠졌|유출|해킹|사고|적자|감소|경고|위기|급등|폭등|사이드카|과징금|제재|파산|연체")
_POSE_GOOD = re.compile(r"혜택|지원금|할인|무료|환급|돌파|흑자|역대|출시|오픈|당첨|최대")
_POSE_DATE = re.compile(r"마감|시행|신청|접수|일정|D-\d|부터")


ON_DARK = "filter:" + " ".join(f"drop-shadow({x}px {y}px 0 #FFFFFF)" for x, y in ((2, 0), (-2, 0), (0, 2), (0, -2))) + ";"


def mascot_on(d):
    return str(d.get("date") or "")[:10] >= MASCOT_CARDS_FROM


# 2026-11-22 운영자 '캐릭터 더 개선할 부분 — 다 진행해 줘': 9장 중 8장이 같은 웃는 얼굴이라 급락·가격 인상·유출에도 H 가 웃고 있었다.
# 11/23 호부터 반응 표정 6개(식은땀·시무룩·버럭·휴~·졸림·윙크)와 빨간 펜(편집자 소품)을 소식 글자로 고른다(assets/mascot/README '성격').
# 지난 호 카드는 다시 만들어도 예전 그대로(기록). 순서가 중요하다 — 앞에서 걸리면 끝('가계빚 최대'는 축하가 아니라 식은땀).
POSE_V2_FROM = "2026-11-23"
_POSE_V2 = [
    ("angry", re.compile(r"유출|해킹|사기|피싱|담합|과징금|제재|횡령|먹튀|갑질|위반")),
    ("sweat", re.compile(r"급락|폭락|하락|떨어|빠졌|적자|손실|연체|파산|위기|경고|사이드카|빚|부채|감소|줄어|역성장")),
    ("sulky", re.compile(r"인상|요금|수수료|세금|부담|비싸|값\s?올|가격\s?올|오른다|품절|중단|종료|폐지")),
    ("surprised", re.compile(r"급등|폭등|사상\s?첫|처음|최초|깜짝")),
    ("relief", re.compile(r"동결|유지|안정|면제|완화|회복|반등|피했|막았|연장")),
    ("celebrate", re.compile(r"혜택|지원금|당첨|흑자|돌파|오픈|출시|역대")),
    ("wink", re.compile(r"할인|무료|환급|절약|아끼|꿀팁|챙기|돌려받|공짜|쿠폰")),
    ("calendar", _POSE_DATE),
]


def mascot_pose(text, default="thinking", date=None):
    """소식 글자로 H 의 자세를 고른다. 11/23 호~(date 가 POSE_V2_FROM 뒤)는 _POSE_V2 순서대로 반응 표정,
    그 전 호는 예전 그대로 — 놀라운 소식 surprised, 좋은 소식 celebrate, 날짜·마감 calendar, 그 밖엔 default."""
    t = plain(str(text or ""))
    if date and str(date)[:10] >= POSE_V2_FROM:
        return next((pose for pose, rx in _POSE_V2 if rx.search(t)), default)
    if _POSE_SHOCK.search(t):
        return "surprised"
    if _POSE_GOOD.search(t):
        return "celebrate"
    if _POSE_DATE.search(t):
        return "calendar"
    return default


# 2026-11-22 운영자 '3D 캐릭터가 더 좋지 않아?' → '말한 대로': 크게 보이는 표지(사진 없는 표지·주간 특집 표지)는 3D H,
# 작게 보이는 곳(소식 카드 속 H·프로필·뉴스레터 얼굴)은 2D 그대로 — 3D 그림자·광택은 60px 아래에서 뭉개진다.
# 3D 자세가 없는 날(달력·체크리스트 등)은 2D 로. 지난 호 표지는 다시 만들어도 2D(기록). 판정 E28(references).
MASCOT_3D_FROM = "2026-11-23"
MASCOT_3D_DIR = MASCOT_DIR / "3d"


def mascot_3d_on(d):
    return str((d or {}).get("date") or "")[:10] >= MASCOT_3D_FROM


def mascot_img(pose, size, style="", d3=False):
    f = MASCOT_3D_DIR / f"h-{pose}.png" if d3 else None
    if not (f and f.exists()):
        f = MASCOT_DIR / f"h-{pose}.png"
    if not f.exists():
        f = MASCOT_DIR / "h-hello.png"
    return (f'<img src="{_photo_uri(f.relative_to(ROOT))}" alt="" '
            f'style="display:block;width:{size}px;height:{size}px;object-fit:contain;{style}">')


def _mascot_hero(d, cov, l1, l2, height):
    """사진 없는 표지 — 왼쪽에 크게 H(소식에 맞는 자세), 오른쪽 위에 H 가 외치는 핵심어 말풍선."""
    kw = cov.get("keyword") or ""
    pose = cov.get("mascot") or mascot_pose(f"{kw} {l1} {l2}", "redpen" if str(d.get("date", ""))[:10] >= POSE_V2_FROM else "point", d.get("date"))
    said = str(cov.get("say") or "").strip()
    if said and mascot_say_on(d):
        return _mascot_say(d, kw, said, pose, height)
    size = min(128, fit_size(kw, 860) * 600 // 860) if kw else 0   # 핵심어 5자 이하 — 말풍선이 오른쪽 절반 안에
    say = (f'<div style="position:absolute;right:0;top:10px;z-index:2;background:#FFFFFF;border:5px solid {TEXT};'
           f'border-radius:44px;padding:10px 36px 16px;font-weight:900;font-size:{size}px;line-height:1.1;letter-spacing:-3px;color:{TEXT};'
           f'white-space:nowrap;box-shadow:0 8px 0 {ACC_FILL};">{esc(kw)}'
           f'<div style="position:absolute;left:46px;bottom:-24px;width:38px;height:38px;background:#FFFFFF;'
           f'border-right:5px solid {TEXT};border-bottom:5px solid {TEXT};transform:rotate(45deg);"></div></div>') if kw else ""
    body = min(height + 40, 600)
    return (say + f'<div style="position:absolute;left:30px;bottom:-30px;z-index:1;">{mascot_img(pose, body, d3=mascot_3d_on(d))}</div>')


# 사진 없는 표지도 큰 말풍선은 H 혼잣말(2026-11-24~ — 운영자 피드백 장부 #1, 11/23 호 '증안펀드'처럼 어려운 용어가 가장 큰 글자였다).
# 용어를 외치면 모르는 사람은 멈추지 않는다 — 독자가 속으로 할 말(cards.cover.say)을 크게, 용어는 말풍선 아래 작은 노란 스티커로.
MASCOT_SAY_FROM = "2026-11-24"
MASCOT_SAY_SPOTS = [("right:10px;top:330px;", 2), ("right:70px;top:430px;", -2), ("right:0;top:530px;", 1.5)]   # 말풍선·용어 스티커 아래로


def mascot_say_on(d):
    return str((d or {}).get("date") or "")[:10] >= MASCOT_SAY_FROM


def _mascot_say(d, kw, said, pose, height):
    size, wide = (60, 600) if len(said) <= 11 else (54, 500)   # 12자 넘으면 두 줄 — 좁게 잡아 H 머리를 덜 가린다
    term = (f'<div style="margin-top:30px;display:inline-block;transform:rotate(-2deg);background:{ACC_FILL};border:3px solid {TEXT};'
            f'padding:8px 16px 10px;font-weight:800;font-size:30px;line-height:1;color:{TEXT};white-space:nowrap;">오늘의 말 · {esc(kw)}</div>') if kw else ""
    bubble_html = (f'<div style="position:relative;max-width:{wide}px;background:#FFFFFF;border:5px solid {TEXT};border-radius:44px;'
                   f'padding:16px 34px 20px;font-weight:900;font-size:{size}px;line-height:1.15;letter-spacing:-2px;color:{TEXT};'
                   f'text-align:left;word-break:keep-all;box-shadow:0 8px 0 {ACC_FILL};">{esc(said)}'
                   f'<div style="position:absolute;left:46px;bottom:-24px;width:38px;height:38px;background:#FFFFFF;'
                   f'border-right:5px solid {TEXT};border-bottom:5px solid {TEXT};transform:rotate(45deg);"></div></div>')
    body = min(height + 40, 600)
    return (f'<div style="position:absolute;right:0;top:10px;z-index:2;display:flex;flex-direction:column;align-items:flex-end;">'
            f'{bubble_html}{term}</div>'
            f'<div style="position:absolute;left:30px;bottom:-30px;z-index:1;">{mascot_img(pose, body, d3=mascot_3d_on(d))}</div>')


# 사진 표지에 3D H 가 반응한다(2026-11-23~ — 11/23 01시 운영자 '오늘자 제발 재미있게, 후킹'으로 하루 당김. 운영자 11/22 '매일1보 카드뉴스 참고해 봐'). 매일1보 표지는 사람 얼굴·표정과 짧은 혼잣말
# 말풍선('이것 뭐에요~???')으로 멈춰 세우는데, 우리 사진 표지는 금괴·동전·청진기 같은 사물뿐이라 감정이 없었다(11/14~11/22 9장 중 9장).
# 보도사진·초상권 때문에 실제 얼굴은 못 쓰니 우리 캐릭터가 그 자리를 맡는다 — cards.cover.say(혼잣말 ≤14자), pose(없으면 제목으로 고름).
COVER_H_FROM = "2026-11-23"
COVER_SAY_MAX = 14
_COVER_H_POSES = ("surprised", "sweat", "sulky", "thinking", "point", "celebrate", "wink", "redpen")


def cover_h_on(d):
    return str((d or {}).get("date") or "")[:10] >= COVER_H_FROM


# 사진 표지 H 자세가 어제 호와 같으면 빌드가 막는다(2026-11-30 호~). 11/26·11/27·11/28 세 호 모두 'sweat'(식은땀·두 손 모음) —
# 같은 자리·같은 표정이라 인스타 피드에서 세 장이 한 장처럼 보였다(14:10 휴대폰 화면 점검, 운영자 피드백 장부 #1 '재미·후킹').
COVER_POSE_ROTATE_FROM = "2026-12-02"   # PR #241 — 머지가 12/01 로 늦어 11/29~12/01 호는 이 규칙 없이 나갔다


def cover_h_pose(cov, date, hero_title=""):
    """사진 표지 3D H 의 자세 — 원고 pose, 없으면 표지 제목 글자로(_cover_h 와 같은 판단)."""
    l1, *rest = str(cov.get("title") or hero_title or "").split("\n")
    pose = cov.get("pose") or mascot_pose(f"{l1} {' '.join(rest)}", "surprised", date)
    return pose if pose in _COVER_H_POSES else "surprised"


def _cover_h(d, cov, l1, l2):
    """사진 표지 오른쪽 아래 3D H + 혼잣말 말풍선(say 가 있을 때). 출처 줄·넘김 안내를 가리지 않게 아래 96px 위에 둔다."""
    pose = cover_h_pose({**cov, "title": f"{l1}\n{l2}"}, d["date"])
    say = str(cov.get("say") or "").strip()
    bubble_html = ""
    if say:
        bubble_html = (f'<div style="position:absolute;right:380px;bottom:{480 + (card_height(d["date"]) - H) // 4}px;z-index:3;max-width:520px;'
                       f'background:#FFFFFF;border:4px solid {TEXT};border-radius:30px;padding:14px 26px 16px;font-weight:800;font-size:36px;'
                       f'line-height:1.25;letter-spacing:-1px;color:{TEXT};box-shadow:0 6px 0 {ACC_FILL};word-break:keep-all;">{esc(say)}'
                       f'<div style="position:absolute;right:-20px;bottom:26px;width:30px;height:30px;background:#FFFFFF;'
                       f'border-right:4px solid {TEXT};border-top:4px solid {TEXT};transform:rotate(45deg);"></div></div>')
    return (bubble_html + f'<div style="position:absolute;right:6px;bottom:84px;z-index:2;filter:drop-shadow(0 10px 18px rgba(0,0,0,.45));">'
            f'{mascot_img(pose, 460, d3=True)}</div>')


def cover(d, kicker=None, foot=None, tag=None):
    """머리말 → (딥다이브 날 이름표) → 띠 제목 두 줄 → (사진 또는 핵심어 대형 마커) + 오늘의 다른 이슈 스티커 3개."""
    cov = d["cards"]["cover"]
    photo = cov.get("photo")
    l1, *rest = str(cov.get("title") or d["hero_title"]).split("\n")
    l2 = " ".join(rest)
    issues = d["card_issues"]
    stickers = [f'{it["tag"]} {hero_value(it)}' for it in issues[1:4]]
    spots = [("left:10px;top:0;", -3), ("right:0;top:230px;", 2), ("left:40px;top:430px;", -1.5)]
    sticker_html = "".join(f'<div style="position:absolute;{pos}">{_sticker(t, r)}</div>' for t, (pos, r) in zip(stickers, spots))
    if not kicker and d.get("series"):   # 고정 연재 날(수요일 'H의 장부'): 이름·회차를 표지 머리말에 — '다음 편'을 기다리게
        kicker = f"#{d['vol']} 매주 {d['weekday']}요일 연재 · {d['series']['label']}"
    kicker = kicker or f"#{d['vol']} {WEEKDAY_FULL[d['weekday']]}의 트렌드 브리프 | 오늘의 {len(issues)}가지"
    foot = foot or f"밀어서 {len(issues)}가지 보기 →"
    bg = ""
    if photo:
        # 뉴닉식 풀블리드: 사진을 끝까지 보여주고, 위(워드마크·머리말)와 아래(넘김 안내)만 어둡게 받친다.
        # 띠 제목은 자체 상자라 어떤 사진 위에서도 읽힌다. 스티커는 사진을 가리므로 사진 표지에서는 뺀다.
        bg = (f'<div style="position:absolute;inset:0;background:url(\'{_photo_uri(photo)}\') {cov.get("focus") or "center"}/cover no-repeat;"></div>'
              '<div style="position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.62) 0%,rgba(0,0,0,.35) 22%,'
              'rgba(0,0,0,0) 42%,rgba(0,0,0,0) 72%,rgba(0,0,0,.55) 100%);"></div>')
        hero, sticker_html = "", ""
        if cover_h_on(d):
            bg += _cover_h(d, cov, l1, l2)
    elif mascot_on(d):
        hero = _mascot_hero(d, cov, l1, l2, 560 + (card_height(d["date"]) - H) // 2)
        spots = [("right:10px;top:250px;", 2), ("right:60px;top:360px;", -2), ("right:0;top:470px;", 1.5)]   # H 오른쪽 아래로
        if mascot_say_on(d) and str(cov.get("say") or "").strip():
            spots = MASCOT_SAY_SPOTS
        sticker_html = "".join(f'<div style="position:absolute;z-index:3;{pos}">{_sticker(t, r)}</div>' for t, (pos, r) in zip(stickers, spots))
    else:
        kw = cov["keyword"]
        size = fit_size(kw, 380)
        hero = (f'<div style="position:absolute;left:0;right:0;top:40px;text-align:center;"><span style="display:inline-block;'
                f'padding:0 .06em;font-weight:800;font-size:{fs(size)};line-height:1;letter-spacing:-{round(size / 30)}px;color:{TEXT};'
                f'background:linear-gradient(180deg,transparent 62%,{ACC_FILL} 62%);">{esc(kw)}</span></div>')
    shadow = "text-shadow:0 1px 4px rgba(0,0,0,.55);" if photo else ""
    extra = card_height(d["date"]) - H   # 3:4 카드(1440)면 늘어난 90px 을 핵심어·스티커 자리에 나눠 준다(아래가 비지 않게)
    foot_color = "#FFFFFF" if photo else MUTED
    head_color, kick_color = ("#FFFFFF", "rgba(255,255,255,.92)") if photo else (TEXT, "#5A5A5E")
    pill = f'\n  <div style="flex:none;margin-top:20px;">{persona_pill(tag, d.get("date"))}</div>' if tag else ""   # 딥다이브 날 이름표(지난 호 HTML 은 그대로)
    credit = (f'<div style="position:absolute;right:40px;bottom:24px;font-size:19px;color:rgba(255,255,255,.85);{shadow}">'
              f'{esc(cov["credit"])}</div>') if photo and cov.get("credit") else ""
    return _frame(f"""{bg}
<div class="body" style="padding:64px 60px 0;align-items:center;text-align:center;">
  <div style="font-weight:900;font-size:34px;line-height:1;letter-spacing:-1px;color:{head_color};{shadow}">EDIT H<span style="color:{ACC};">.</span></div>
  <div style="margin-top:22px;font-weight:700;font-size:28px;color:{kick_color};{shadow}">{esc(kicker)}</div>{pill}
  <div style="flex:none;margin-top:26px;display:flex;flex-direction:column;align-items:center;gap:14px;">{_strip(l1, "#FFFFFF")}{_strip(l2, ACC_FILL)}</div>
  <div style="flex:none;position:relative;margin-top:{70 + extra // 2 - (74 if tag else 0)}px;width:100%;height:{560 + extra // 2}px;">{hero}{sticker_html}</div>
</div>
<div style="position:absolute;left:0;right:0;bottom:60px;text-align:center;font-weight:700;font-size:26px;color:{foot_color};{shadow}">{esc(foot)}</div>{credit}""", mark=False)


# 금요일 주간 특집 퀴즈형(2026-11-27~, 운영자 11/22 '이 표지 전혀 클릭하고 싶지 않다' → 시안 A, drafts/weekly_quiz_cover.py).
# 표지에 답을 쓰면 넘길 이유가 없다 — 답 자리를 ?? 로 가린 스티커 + '몇 개 맞힐까요?', 02 장은 문제 5개, 03~07 소식 카드에 정답 칩.
def _bubble_say(text, size):
    return (f'<div style="position:absolute;right:0;top:10px;z-index:2;background:#FFFFFF;border:5px solid {TEXT};'
            f'border-radius:44px;padding:10px 36px 16px;font-weight:900;font-size:{size}px;line-height:1.1;letter-spacing:-3px;color:{TEXT};'
            f'white-space:nowrap;box-shadow:0 8px 0 {ACC_FILL};">{esc(text)}'
            f'<div style="position:absolute;left:46px;bottom:-24px;width:38px;height:38px;background:#FFFFFF;'
            f'border-right:5px solid {TEXT};border-bottom:5px solid {TEXT};transform:rotate(45deg);"></div></div>')


def _blank_sticker(text):
    html = esc(text).replace("??", f'<span style="background:{ACC_FILL};padding:0 8px;">??</span>')
    return (f'<div style="display:inline-block;background:#FFFFFF;border:3px solid {TEXT};padding:10px 18px;font-weight:700;'
            f'font-size:38px;line-height:1;color:{TEXT};white-space:nowrap;box-shadow:0 3px 8px rgba(0,0,0,.14);">{html}</div>')


def quiz_cover(d, kicker, foot):
    l1, *rest = str(d["cards"]["cover"]["title"]).split("\n")
    l2 = " ".join(rest)
    blanks = [r["blank"] for r in d["quiz"] if r.get("blank")][:3]
    spots = [("right:0;top:260px;", 2), ("right:30px;top:385px;", -2), ("right:0;top:510px;", 1.5)]
    st = "".join(f'<div style="position:absolute;z-index:3;{pos}transform:rotate({r}deg);">{_blank_sticker(b)}</div>'
                 for b, (pos, r) in zip(blanks, spots))
    extra = card_height(d["date"]) - H
    hero = _bubble_say("?", 150) + f'<div style="position:absolute;left:30px;bottom:-30px;z-index:1;">{mascot_img("thinking", 640, d3=mascot_3d_on({"date": str(d["date"])[:10]}))}</div>'
    return _frame(f"""
<div class="body" style="padding:64px 60px 0;align-items:center;text-align:center;">
  <div style="font-weight:900;font-size:34px;line-height:1;letter-spacing:-1px;color:{TEXT};">EDIT H<span style="color:{ACC};">.</span></div>
  <div style="margin-top:22px;font-weight:700;font-size:28px;color:#5A5A5E;">{esc(kicker)}</div>
  <div style="flex:none;margin-top:26px;display:flex;flex-direction:column;align-items:center;gap:14px;">{_strip(l1, "#FFFFFF")}{_strip(l2, ACC_FILL)}</div>
  <div style="flex:none;position:relative;margin-top:{70 + extra // 2 - 45}px;width:100%;height:{590 + extra}px;">{hero}{st}</div>
</div>
<div style="position:absolute;left:0;right:0;bottom:60px;text-align:center;font-weight:700;font-size:30px;color:{TEXT};">{esc(foot)}</div>""", mark=False)


def quiz_card(d):
    rows = "".join(
        f'<div style="padding:30px 0;border-bottom:2px solid #EAEAEA;">'
        f'<div style="display:flex;align-items:center;gap:20px;">'
        f'<div style="flex:none;width:58px;height:58px;border-radius:13px;background:{TEXT};color:#FFFFFF;display:flex;align-items:center;'
        f'justify-content:center;font-weight:700;font-size:28px;">Q{i}</div>'
        f'<div style="font-weight:800;font-size:{fs(42)};line-height:1.25;color:{TEXT};">{esc(plain(r["q"]))}</div></div>'
        f'<div style="margin:14px 0 0 78px;display:flex;gap:12px;">'
        + "".join(f'<div style="border:2.5px solid {TEXT};border-radius:30px;padding:8px 22px;font-weight:700;font-size:31px;color:{TEXT};'
                  f'white-space:nowrap;">{"①②③"[k]} {esc(plain(o))}</div>' for k, o in enumerate(r["options"]))
        + '</div></div>' for i, r in enumerate(d["quiz"], 1))
    return _frame(f"""
<div class="body" style="padding:120px 60px 0;">
  <div style="font-weight:700;font-size:28px;color:{ACC};">{esc(d["week_label"])} 주말 퀴즈</div>
  <div style="margin-top:12px;font-weight:800;font-size:56px;line-height:1.2;letter-spacing:-1.5px;color:{TEXT};">먼저 풀어 보세요 — 정답은 다음 장부터</div>
  <div style="margin-top:18px;">{rows}</div>
</div>
<div style="position:absolute;left:0;right:0;bottom:60px;text-align:center;font-weight:700;font-size:28px;color:{MUTED};">몇 개 맞혔는지 댓글로 남겨 주세요 · 밀어서 정답 →</div>""")


def with_answer(card_html, n, row):
    """소식 카드 오른쪽 위에 'Q1 정답 ② 1조원' 칩 — 문제 장과 소식 장을 잇는다."""
    chip = (f'<div style="position:absolute;right:56px;top:36px;z-index:5;background:{ACC_FILL};border:3px solid {TEXT};border-radius:30px;'
            f'padding:6px 18px;font-weight:800;font-size:28px;line-height:1.2;color:{TEXT};white-space:nowrap;">'
            f'Q{n} 정답 {"①②③"[row["answer"] - 1]} {esc(plain(row["options"][row["answer"] - 1]))}</div>')
    head, sep, rest = card_html.partition(">")
    return head + sep + chip + rest


def hero_value(it):
    return it["compare"]["to"]["value"] if it.get("compare") else it["number"]


def summary(d, period="오늘의"):
    """키트 본문 19·20(번호 목록) 문법 — 오늘의 6가지를 한 장에. 저장해두고 다시 볼 이유를 만든다."""
    rows = "".join(
        f'<div style="display:flex;align-items:center;gap:26px;padding:31px 0;border-bottom:2px solid #EAEAEA;">'
        f'<div style="flex:none;width:58px;height:58px;border-radius:13px;background:{"#000000" if it.get("accent") else TEXT};color:#FFFFFF;'
        f'display:flex;align-items:center;justify-content:center;font-weight:600;font-size:30px;">{i}</div>'
        f'<div style="flex:1;min-width:0;font-weight:700;font-size:{fs(39)};line-height:1.3;color:{TEXT};">{plain(it["headline"])}</div>'
        f'<div style="flex:none;font-weight:800;font-size:{fs(38)};color:{TEXT};white-space:nowrap;'
        f'background:linear-gradient(180deg,transparent 58%,{ACC_FILL} 58%);">{esc(hero_value(it))}</div></div>'
        for i, it in enumerate(d["card_issues"], 1))
    n = len(d["card_issues"])
    return _frame(f"""
<div class="body" style="padding:110px 76px 100px;justify-content:center;">
  <div style="text-align:center;font-weight:700;font-size:30px;color:#5A5A5E;">저장해두고 두고두고 보세요</div>
  <div style="text-align:center;margin-top:22px;font-weight:700;font-size:{fs(72)};letter-spacing:-1px;color:{TEXT};">{period} <span style="background:linear-gradient(180deg,transparent 58%,{ACC_FILL} 58%);">{n}가지</span> 한눈에</div>
  <div style="flex:none;margin-top:52px;border-top:3px solid {TEXT};">{rows}</div>
</div>""")


def stat_tiles(metrics, dark):
    """큰 숫자를 받쳐주는 보조 수치(최대 2개) — compare 상자와 같은 회색 상자 문법."""
    tiles = "".join(
        f'<div style="flex:1;min-width:0;background:{"#1E1E21" if dark else BOX};border-radius:24px;padding:22px 20px;text-align:center;">'
        f'<div style="font-weight:800;font-size:{fs(46)};line-height:1.1;letter-spacing:-1px;color:{"#FFFFFF" if dark else TEXT};white-space:nowrap;">{esc(m["value"])}</div>'
        f'<div style="font-weight:500;font-size:{fs(22)};line-height:1.35;margin-top:8px;color:{"#BDBDBD" if dark else SUB};">{esc(m["label"])}</div></div>'
        for m in metrics)
    return f'<div style="flex:none;display:flex;gap:14px;width:100%;margin-top:30px;">{tiles}</div>'


def dialogue(take, dark, pose=None, big=False):
    """대화 — 흰 질문 말풍선 '그래서 뭐가 달라져?' → 복숭아색 답 말풍선(이 뉴스로 바뀌는 것, 누구나 읽을 수 있게). 키트 본문 21(Q&A) 문법과도 맞다.
    답이 'A — B' 꼴이면 줄표 뒤에서 줄을 바꿔 두 마디로 읽히게 하고, 렌더러(.shrink)가 말풍선 폭을 가장 긴 줄에 맞춘다."""
    q_bg, q_fg = ("#1E1E21", "#FFFFFF") if dark else ("#FFFFFF", TEXT)
    line = "#FFFFFF" if dark else TEXT
    ask = (f'<div style="background:{q_bg};border:3px solid {line};border-radius:22px 22px 22px 6px;'
           f'padding:14px 24px;font-weight:600;font-size:{fs(34 if big else 28)};line-height:1.2;color:{q_fg};">그래서 뭐가 달라져?</div>')
    if pose:   # H 가 독자 대신 묻는다(11/01~) — 말풍선 왼쪽에 작은 H. 검정 카드에선 검은 팔다리가 묻히지 않게 흰 테두리
        ask = (f'<div style="align-self:flex-start;display:flex;align-items:flex-end;gap:6px;margin-left:-14px;">'
               f'{mascot_img(pose, 180, "margin:-44px 0 -16px;" + (ON_DARK if dark else ""))}{ask}</div>')
    else:
        ask = ask.replace('<div style="', '<div style="align-self:flex-start;', 1)
    return (f'<div style="flex:none;width:100%;margin-top:26px;display:flex;flex-direction:column;gap:10px;">'
            f'{ask}'
            f'<div class="bal shrink" style="align-self:flex-end;max-width:92%;background:{ACC_FILL};border:3px solid {line};'
            f'border-radius:22px 22px 6px 22px;padding:16px 26px;text-align:left;font-weight:700;font-size:{fs(31)};'
            f'line-height:1.45;color:{TEXT};">{mk(take, TEXT).replace(" — ", " —<br>")}</div></div>')


# 2026-11-18 운영자 '뉴스레터·카드 개선할 부분 없어? → 먼저 보여 줘 → 최종 버전으로 개선해 줘' — 이 날짜 호부터(지난 호는 예전 그대로 다시 만들어진다).
# 근거: 인스타가 비팔로워에게 퍼뜨릴 때 '보내기(DM 공유)'를 조금 더 본다(모세리 2025-01) · 저장은 4~6번째 장의 체크리스트·비교표에서 난다(국내 카드뉴스 글) ·
# 머니그라피 딥다이브는 장마다 표·그래프 하나(reviews/2026-11-01-moneygraphy.md). 그래서 ① 02~05 이슈 장을 [번호·태그] 칩 → 큰 숫자 → 숫자 설명 한 줄 →
# (맞는 날만) 숫자 그림 → 제목 → 본문 → 대화 순서로 ② '보내 주세요' 한 줄은 하루 한 장에만(행동 요청은 하나씩 — 4장에 다 넣은 시안은 버렸다)
# ③ 체크리스트가 든 '에디터 H 노트'를 9번째 → 4번째 장으로, '5가지 한눈에'를 4번째 → 9번째 장으로.
CARDS_V3_FROM = "2026-11-19"
CARD_NAMES_3 = ["cover", "pick", "deep", "note", "issue2", "issue3", "issue4", "issue5", "summary", "cta"]
VISUAL_KINDS = ("calendar", "dots", "bars")


def cards_v3(date):
    return str(date or "") >= CARDS_V3_FROM


def _visual_panel(inner, caption):
    cap = (f'<div style="margin-top:16px;font-weight:500;font-size:{fs(26)};line-height:1.35;color:{SUB};text-align:center;">{caption}</div>'
           if caption else "")
    return f'<div style="flex:none;width:100%;margin-top:26px;background:{BOX};border-radius:30px;padding:28px 36px 24px;">{inner}{cap}</div>'


def visual_calendar(v, date):
    """달력 한 달 — 그날(days)을 주황으로, 호 날짜가 같은 달이면 '오늘'을 테두리로. 하루뿐이고 아직 안 온 날이면 D-N 을 붙인다."""
    import calendar as _cal
    import datetime as _dt
    y, m = (int(x) for x in str(v["month"]).split("-"))
    days = [int(x) for x in v["days"]]
    try:
        today = _dt.date.fromisoformat(str(date)[:10])
    except ValueError:
        today = None
    now = today.day if today and (today.year, today.month) == (y, m) and today.day not in days else None
    head = "".join(f'<div style="font-size:22px;font-weight:700;line-height:30px;color:{MUTED};">{w}</div>' for w in "일월화수목금토")
    cells = []
    for week in _cal.Calendar(firstweekday=6).monthdayscalendar(y, m):
        for day in week:
            if not day:
                cells.append("<div></div>")
            elif day in days:
                cells.append(f'<div style="height:46px;line-height:46px;border-radius:23px;font-size:24px;font-weight:800;background:{ACC};color:#FFFFFF;">{day}</div>')
            elif day == now:
                cells.append(f'<div style="height:46px;line-height:40px;border-radius:23px;font-size:24px;font-weight:800;border:3px solid {TEXT};color:{TEXT};">{day}</div>')
            else:
                cells.append(f'<div style="height:46px;line-height:46px;font-size:24px;color:{SUB};">{day}</div>')
    legend = f'<b style="color:{ACC};">●</b> {esc(v["caption"])}'
    if now:
        legend += f' · <b style="color:{TEXT};">○</b> 오늘'
    if today and len(days) == 1 and (gap := (_dt.date(y, m, days[0]) - today).days) > 0:
        legend += f' — <b style="color:{TEXT};">D-{gap}</b>'
    return _visual_panel(
        f'<div style="font-size:24px;font-weight:800;line-height:1.2;color:{TEXT};text-align:left;margin-bottom:10px;">{y}년 {m}월</div>'
        f'<div style="display:grid;grid-template-columns:repeat(7,1fr);gap:6px 10px;text-align:center;">{head}{"".join(cells)}</div>', legend)


def visual_dots(v):
    """100개 가운데 N개 — 비율(%)을 '100명 중 N명'으로 보여 준다."""
    n = int(v["value"])
    cells = "".join(f'<div style="width:30px;height:30px;border-radius:15px;background:{ACC if i < n else "#D9D9D9"};"></div>' for i in range(100))
    return _visual_panel(f'<div style="display:grid;grid-template-columns:repeat(20,30px);gap:10px 12px;justify-content:center;">{cells}</div>',
                         mk(v["caption"]))


def visual_bars(v):
    """가로 막대 2~3개 — 같은 잣대의 두세 값을 견준다(전·후, 우리·평균). 강조 막대(highlight, 기본 마지막)만 주황."""
    rows = v["rows"]
    top = max(float(r["value"]) for r in rows) or 1
    hi = v.get("highlight", len(rows) - 1)
    out = "".join(
        f'<div style="display:flex;align-items:center;gap:18px;margin:{0 if i == 0 else 14}px 0 0;">'
        f'<div style="flex:none;width:220px;text-align:left;font-weight:700;font-size:{fs(26)};line-height:1.25;color:{TEXT};">{esc(r["label"])}</div>'
        f'<div style="flex:1;min-width:0;height:54px;background:#E4E4E4;border-radius:12px;overflow:hidden;">'
        f'<div style="width:{max(round(float(r["value"]) / top * 100, 1), 2)}%;height:100%;border-radius:12px;background:{ACC if i == hi else "#9A9A9A"};"></div></div>'
        f'<div style="flex:none;width:150px;text-align:right;font-weight:800;font-size:{fs(28)};line-height:1.1;white-space:nowrap;color:{ACC_INK if i == hi else TEXT};">{esc(r["text"])}</div></div>'
        for i, r in enumerate(rows))
    return _visual_panel(out, mk(v["caption"]))


def visual_box(v, date=None):
    kind = v.get("type")
    return visual_calendar(v, date) if kind == "calendar" else visual_dots(v) if kind == "dots" else visual_bars(v)


_PLANE = ('<svg width="34" height="34" viewBox="0 0 24 24" style="flex:none;"><path d="M3 11.5 21 3l-6.5 18-3.2-7.3L3 11.5Z" fill="none" '
          f'stroke="{ACC_INK}" stroke-width="2" stroke-linejoin="round"/><path d="m11.3 13.7 4.2-4.2" stroke="{ACC_INK}" stroke-width="2" stroke-linecap="round"/></svg>')


def send_pill(to):
    """'○○에게 보내 주세요' — 누구에게 보낼지 콕 집는 한 줄(하루 한 장에만, content 가 막는다)."""
    return (f'<div style="flex:none;margin-top:24px;display:inline-flex;align-items:center;gap:12px;border:3px solid {ACC_INK};border-radius:40px;'
            f'padding:13px 30px;font-weight:700;font-size:{fs(28)};line-height:1.2;color:{ACC_INK};">{_PLANE}{esc(to)} 보내 주세요</div>')


def issue_card_v3(it, n, date=None):
    """11/19~ 02~05 이슈 장(흰 카드). [번호·태그] 칩 → 큰 숫자 → 숫자 설명(number_label) → 숫자 그림(visual, 맞는 날만) 또는 보조 수치 상자
    → 제목 → 본문 → '그래서 뭐가 달라져?' 대화 → (하루 한 장) 보내기 줄. 그림이 있는 장은 자리가 모자라 작은 H 를 뺀다."""
    cmp, vis = it.get("compare"), it.get("visual")
    hero = compare_box(cmp, False) if cmp else marked_number(it["number"])
    label = (f'<div style="flex:none;margin-top:6px;font-weight:700;font-size:{fs(30)};line-height:1.3;color:{SUB};">{esc(it["number_label"])}</div>'
             if it.get("number_label") and not cmp else "")
    side = [m for m in it.get("metrics") or [] if m["value"] != hero_value(it)][:2]
    mid = visual_box(vis, date) if vis else stat_tiles(side, False) if side else ""
    pose = None if vis or not mascot_on({"date": date}) else mascot_pose(f'{it.get("tag", "")} {it.get("headline", "")}', date=date)
    chip = (f'<div style="flex:none;display:inline-flex;align-items:center;gap:12px;margin-bottom:{22 if cmp else 14}px;">'
            f'<div style="width:48px;height:48px;border-radius:12px;background:{TEXT};color:#FFFFFF;font-weight:700;font-size:27px;line-height:48px;">{n}</div>'
            f'<div style="background:{ACC_BG};color:{ACC_INK};font-weight:700;font-size:{fs(27)};line-height:1;padding:11px 18px;border-radius:10px;white-space:nowrap;">'
            f'{esc(it["tag"])}</div></div>')
    return _frame(f"""
<div class="body" style="padding:96px 76px 130px;justify-content:center;align-items:center;text-align:center;">
  {chip}
  {hero}
  {label}
  {mid}
  <div class="bal" style="margin-top:{30 if mid else 40}px;font-weight:700;font-size:{fs(58)};line-height:1.3;letter-spacing:-1px;color:{TEXT};">{mk(it["headline"], TEXT)}</div>
  <div class="bal" style="margin-top:16px;font-weight:400;font-size:{fs(36)};line-height:1.5;color:{SUB};">{mk(it["body"], TEXT)}</div>
  {dialogue(it["takeaway"], False, pose)}
  {send_pill(it["send_to"]) if it.get("send_to") else ""}
</div>
<div style="position:absolute;left:60px;right:60px;bottom:56px;text-align:center;font-size:24px;line-height:1.4;color:{SRC_LIGHT};">출처 · {esc(it["source"])}</div>""")


# H PICK 장을 흰 바탕 + 위 주황 띠로(2026-11-24~, 운영자 11/23 '검은색이어서 잘 안 보이는 것 같은데' → 남색·주황 시안도 '전부 잘 안 보여' → 흰 바탕 시안 '좋네, 이렇게 해 줘').
# 인스타 다크 모드에선 검정(#000000) 카드가 배경과 섞여 카드 경계가 사라지고 회색 글자가 묻혔다. 'H PICK' 은 맨 위 띠가 알리고, 글자를 키운다.
PICK_LIGHT_FROM = "2026-11-24"


def pick_light_on(date):
    return str(date or "")[:10] >= PICK_LIGHT_FROM


def _pick_band(it):
    return (f'<div style="position:absolute;left:0;right:0;top:0;height:120px;z-index:3;background:{ACC};display:flex;align-items:center;'
            f'justify-content:center;gap:14px;font-weight:900;font-size:42px;letter-spacing:-1px;color:#FFFFFF;">H PICK'
            f'<span style="font-weight:600;font-size:32px;opacity:.92;">· {esc(it.get("series_label") or "오늘의 핵심")}</span></div>')


def issue_card(it, n, date=None):
    is_pick = bool(it.get("accent"))
    light = is_pick and pick_light_on(date)   # 흰 H PICK(11/24~) — 색은 흰 카드, 글자는 크게
    dark = is_pick and not light
    pose = (("point" if is_pick else mascot_pose(f'{it.get("tag", "")} {it.get("headline", "")}', date=date))
            if mascot_on({"date": date}) else None)
    fg = "#FFFFFF" if dark else TEXT
    cmp = it.get("compare")
    if cmp:
        hero = compare_box(cmp, dark, big=light)
    elif dark:
        hero = outlined(it["number"])
    else:
        hero = marked_number(it["number"])
    side = [m for m in it.get("metrics") or [] if m["value"] != hero_value(it)][:2]
    tiles = stat_tiles(side, dark) if side else ""
    badge = (f'<div style="flex:none;width:60px;height:60px;border-radius:14px;background:{"#FFFFFF" if dark else TEXT};'
             f'color:{"#000000" if dark else "#FFFFFF"};display:flex;align-items:center;justify-content:center;'
             f'font-weight:600;font-size:32px;line-height:1;">{n}</div>')
    # 검은 H PICK 카드는 '(H PICK · …)' 줄만큼 길어 9/29~10/4 5호 중 4호가 3% 자동 축소됐다 — 간격을 줄여 원래 크기로
    pick = (f'<div style="margin-top:18px;font-weight:500;font-size:30px;line-height:1;color:#F5C84C;">'
            f'(H PICK · {esc(it.get("series_label") or "오늘의 핵심")})</div>') if dark else ""
    if light:
        pick = ""
    body_pad = "padding:170px 70px 170px;justify-content:center" if light else "padding:0 80px 190px;justify-content:flex-end"
    return _frame(f"""{_pick_band(it) if light else ""}
<div class="body" style="{body_pad};align-items:center;text-align:center;">
  {bubble(it.get("ask") or it["tag"])}
  {hero}
  {tiles}
  <div style="flex:none;height:{20 if dark else 38}px;"></div>
  {badge}
  {pick}
  <div class="bal" style="margin-top:{22 if dark else 32}px;font-weight:700;font-size:{fs(66 if light else 56)};line-height:1.34;letter-spacing:-1px;color:{fg};">{mk(it["headline"], fg, dark)}</div>
  <div class="bal" style="margin-top:22px;font-weight:400;font-size:{fs(38 if light else 33)};line-height:1.55;color:{"#BDBDBD" if dark else SUB};">{mk(it["body"], fg, dark)}</div>
  {dialogue(it["takeaway"], dark, pose, big=light)}
</div>
<div style="position:absolute;left:60px;right:60px;bottom:80px;text-align:center;font-size:{27 if light else 24}px;line-height:1.4;color:{MUTED if dark else SRC_LIGHT};">출처 · {esc(it["source"])}</div>""",
                  "#000000" if dark else "#FFFFFF")


# 카드 v4(2026-11-25~, 운영자 11/23 '카드뉴스 소스 퀄리티가 낮다' → '클로드로만 실행은 못 해?' → '글 압축도·밀집도는? 두 번째에 소식모음집' → '이대로 진행해 줘').
# 11/23 호 10장 모두 글자 + 작은 H 뿐(문서처럼 보였다)이고 카드 한 장에 글 덩어리 6~7개(큰 숫자·설명·제목·본문·질문·답·출처), 같은 숫자를 세 번 되풀이했다.
# 최근 2주 캐러셀 도달 4~15·저장 0(릴스는 100~1,200). 그래서 ① 2번째 장 = '오늘의 5가지 한눈에'(표지 약속을 바로 지키고, 첫 장을 넘기지 않은 사람에게
# 인스타가 다시 보여 주는 두 번째 표지) ② H PICK 3장 → 2장(심층 + 오늘 챙길 것을 한 장으로) ③ 소식 장은 3D 아이콘 장면(Fluent Emoji 3D, MIT — assets/icons3d)
# + 우리 3D H, 그 아래 큰 숫자·제목·답 한 줄만(본문·'그래서 뭐가 달라져?' 질문은 캡션·뉴스레터로). 10장 → 9장. 힉스필드 크레딧은 쓰지 않는다.
CARDS_V4_FROM = "2026-11-25"
# H PICK 장 큰 숫자 밑 '무엇의 숫자인지' 한 줄(number_label, 2026-11-30 호~ — 매일, 빠지면 빌드가 막는다). v4 소식 장 2~5 는 11/19~ 매일 썼는데
# H PICK 은 '검정 카드에 자리가 없다'던 옛 규칙에 막혀 11/25~11/28 네 호 모두 '4278억원'·'67곳'·'3.25%'·'4601원'만 덩그러니 나갔다
# — 하루 중 가장 중요한 장의 숫자가 1초 안에 무슨 숫자인지 안 읽혔다(14:10 휴대폰 화면 점검, 운영자 피드백 장부 #2 '잘 안 보인다').
PICK_LABEL_FROM = "2026-12-02"   # 머지가 늦어 12/01 호까지는 이 규칙 없이 나갔다(#241)
# 2026-11-26 운영자 '카드뉴스도 중복 없는지 체크해 줘' — 11/26 호 9장을 다시 보니 ① 4번째 장 '오늘 챙길 것' 3줄 중 2줄이 바로 앞 H PICK 장·다음 장의
# '그래서 나는?' 답과 같은 말(홈플러스 장 볼 곳·변동금리 변경일 — 메일과 같은 겹침) ② 마무리 장 숫자 줄 '5개 이슈 전문 · 5장 핵심 카드 · 155호 누적 발행'은
# 표지 '#155'와 같은 말에 카드 수는 틀림(9장), 아래 줄 '이슈 5개 전문＋출처는 매일 아침 뉴스레터로'는 바로 위 소개 문장('매일 아침 8시…5가지')과 같은 말.
# 이 날짜 호부터: ① 소식 장 답과 핵심어 2개 이상 겹치는 할 일 줄은 빼고(다 빠지면 상자 없음) ② 숫자 줄 빼고 아래 줄은 '출처·전문은 뉴스레터로'만. 지난 호는 그대로.
CARDS_DEDUPE_FROM = "2026-11-27"


def cards_dedupe(date):
    return str(date or "")[:10] >= CARDS_DEDUPE_FROM


def card_todo(d):
    """마무리 앞 '오늘 챙길 것' 줄 — 11/27~ 소식 장 '그래서 나는?' 답과 같은 할 일은 뺀다(카드는 한 묶음이라 두 번 읽힌다)."""
    todo = [x for x in d.get("todo") or [] if str(x).strip()][:3]
    if not cards_dedupe(d.get("date")):
        return todo
    from .newsletter import _toks
    answers = [_toks(it.get("takeaway")) | _toks(it.get("headline")) for it in d.get("card_issues") or []]   # 그 소식 장이 이미 답을 준 이야기
    return [x for x in todo if not any(len(_toks(x) & a) >= 2 for a in answers)]
# 작은 글자 바닥(11/25~, 운영자 피드백 장부 #2 '잘 안 보인다') — 1080px 카드가 휴대폰에선 가로 390px(×0.36)로 보여 24px 글자가 8.7px 가 된다.
# v4 장의 라벨·번호·자료 줄은 이 값 아래로 두지 않고, 렌더러가 장마다 가장 작은 글자(minFont)를 재 빌드가 이보다 작으면 경고한다(build_issue).
SMALL_TEXT_MIN = 28
SMALL_TEXT_WARN = 24   # 렌더러 자동 축소(--k 0.8)까지 감안한 경고선 — 출처 한 줄(24~26px)은 여기 걸리지 않는다
CARD_NAMES_4 = ["cover", "summary", "pick", "deep", "issue2", "issue3", "issue4", "issue5", "cta"]
ICON_DIR = ROOT / "assets" / "icons3d"
SCENE_BG = ("#FFE9DF", "#E4EEFF", "#E3F6EE", "#FFF4D6", "#EFE8FF")
_ICON_SLOTS = ((5, 10, 300, -8), (63, 8, 230, 10), (68, 50, 190, -8))   # 왼쪽%, 위%, 크기(높이 600 기준), 기울기


def cards_v4(date):
    return str(date or "")[:10] >= CARDS_V4_FROM


def icon_names():
    import json as _json
    return _json.loads((ICON_DIR / "index.json").read_text(encoding="utf-8"))


def _icon_uri(name):
    return _photo_uri((ICON_DIR / f"{name}_3d.png").relative_to(ROOT))


_SCENE_POSE_CYCLE = ("point", "surprised", "thinking", "sweat", "wink")   # 소식 글로 못 고르면 장마다 다르게(11/25 시안: 네 장 모두 놀란 H 였다)


def scene_pose(it, date, n=1):
    pose = it.get("pose") or ("point" if it.get("accent") else mascot_pose(f'{it.get("tag", "")} {it.get("headline", "")}', None, date))
    if pose not in _COVER_H_POSES:
        pose = _SCENE_POSE_CYCLE[(n - 1) % len(_SCENE_POSE_CYCLE)]
    return pose


def icon_scene(it, n, top, ph, date):
    """소식 장면 — 옅은 색 바탕 + 아이콘 2~3개(첫째가 가장 크게) + 가운데 아래 3D H. 아래 100px 는 흰색으로 녹여 글과 이어진다."""
    bg = SCENE_BG[(n - 1) % len(SCENE_BG)]
    parts = [f'<div style="position:absolute;left:0;right:0;top:{top}px;height:{ph}px;z-index:1;overflow:hidden;'
             f'background:radial-gradient(circle at 50% 62%,#FFFFFF 0%,{bg} 72%);">']
    for name, (x, y, size, rot) in zip(it.get("icons") or [], _ICON_SLOTS):
        parts.append(f'<img src="{_icon_uri(name)}" alt="" style="position:absolute;left:{x}%;top:{y}%;width:{size * ph // 600}px;'
                     f'transform:rotate({rot}deg);filter:drop-shadow(0 14px 18px rgba(0,0,0,.18));">')
    hs = int(ph * 0.92)
    parts.append(f'<div style="position:absolute;left:50%;bottom:-{ph // 14}px;transform:translateX(-50%);filter:drop-shadow(0 16px 20px rgba(0,0,0,.2));">'
                 f'{mascot_img(scene_pose(it, date, n), hs, d3=True)}</div>')
    parts.append(f'</div><div style="position:absolute;left:0;right:0;top:{top + ph - 100}px;height:100px;z-index:1;'
                 f'background:linear-gradient(180deg,rgba(255,255,255,0),#FFFFFF);"></div>')
    return "".join(parts)


def _answer(take):
    """'그래서 뭐가 달라져?'의 답만 — 질문 말풍선은 빼고(다섯 장 모두 같은 말이었다), 복숭아색 상자 하나."""
    return (f'<div class="bal shrink" style="flex:none;margin-top:30px;max-width:94%;background:{ACC_FILL};border:3px solid {TEXT};'
            f'border-radius:22px;padding:18px 28px;text-align:left;font-weight:700;font-size:{fs(34)};line-height:1.45;color:{TEXT};">'
            f'<span style="font-weight:800;color:{ACC_INK};">그래서 나는?</span> {mk(take, TEXT).replace(" — ", " —<br>")}</div>')


def issue_card_v4(it, n, date):
    """11/25~ 소식 장(H PICK 포함) — 위 장면 → [번호·태그] → 큰 숫자(또는 비교 상자) → 숫자 설명 → 제목 → 답 한 줄 → (하루 한 장) 보내기 줄."""
    pick = bool(it.get("accent"))
    top, ph = (120, 440) if pick else (0, 600)
    cmp = it.get("compare")
    hero = compare_box(cmp, False, big=pick) if cmp else marked_number(it["number"])
    label = (f'<div style="flex:none;margin-top:6px;font-weight:700;font-size:{fs(36 if pick else 30)};line-height:1.3;color:{SUB};">{esc(it["number_label"])}</div>'
             if it.get("number_label") and not cmp else "")
    chip = ("" if pick else
            f'<div style="flex:none;display:inline-flex;align-items:center;gap:12px;margin-bottom:{22 if cmp else 12}px;">'
            f'<div style="width:48px;height:48px;border-radius:12px;background:{TEXT};color:#FFFFFF;font-weight:700;font-size:27px;line-height:48px;">{n}</div>'
            f'<div style="background:{ACC_BG};color:{ACC_INK};font-weight:700;font-size:{fs(27)};line-height:1;padding:11px 18px;border-radius:10px;white-space:nowrap;">'
            f'{esc(it["tag"])}</div></div>')
    return _frame(f"""{_pick_band(it) if pick else ""}{icon_scene(it, n, top, ph, date)}
<div class="body" style="position:relative;z-index:2;padding:{top + ph - 10}px 70px 120px;justify-content:flex-start;align-items:center;text-align:center;">
  {chip}
  {hero}
  {label}
  <div class="bal" style="margin-top:{26 if pick else 30}px;font-weight:700;font-size:{fs(62)};line-height:1.3;letter-spacing:-1px;color:{TEXT};">{mk(it["headline"], TEXT)}</div>
  {_answer(it["takeaway"])}
  {send_pill(it["send_to"]) if it.get("send_to") else ""}
</div>
<div style="position:absolute;left:60px;right:60px;bottom:52px;text-align:center;font-size:26px;line-height:1.4;color:{SRC_LIGHT};">출처 · {esc(it["source"])}</div>""")


def summary_v4(d):
    """11/25~ 두 번째 장 '오늘의 5가지 한눈에' — 줄마다 그 소식의 첫 아이콘 + 제목 + 숫자. 표지('오늘의 5가지')의 약속을 바로 지킨다."""
    rows = "".join(
        f'<div style="display:flex;align-items:center;gap:24px;padding:32px 0;border-bottom:2px solid #EAEAEA;">'
        f'<div style="flex:none;position:relative;width:104px;height:104px;">'
        f'<img src="{_icon_uri((it.get("icons") or ["pushpin"])[0])}" alt="" style="width:104px;height:104px;">'
        f'<div style="position:absolute;left:-10px;top:-8px;width:46px;height:46px;border-radius:12px;background:{ACC if it.get("accent") else TEXT};'
        f'color:#FFFFFF;font-weight:800;font-size:{SMALL_TEXT_MIN}px;line-height:46px;text-align:center;">{i}</div></div>'
        f'<div style="flex:1;min-width:0;font-weight:700;font-size:{fs(44)};line-height:1.3;color:{TEXT};">{plain(it["headline"])}</div>'
        f'<div style="flex:none;font-weight:800;font-size:{fs(42)};color:{TEXT};white-space:nowrap;'
        f'background:linear-gradient(180deg,transparent 58%,{ACC_FILL} 58%);">{esc(hero_value(it))}</div></div>'
        for i, it in enumerate(d["card_issues"], 1))
    n = len(d["card_issues"])
    return _frame(f"""
<div class="body" style="padding:110px 70px 100px;justify-content:center;">
  <div style="text-align:center;font-weight:700;font-size:30px;color:#5A5A5E;">넘기기 전에, 오늘은 이것만</div>
  <div style="text-align:center;margin-top:22px;font-weight:800;font-size:{fs(74)};letter-spacing:-1.5px;color:{TEXT};">오늘의 <span style="background:linear-gradient(180deg,transparent 58%,{ACC_FILL} 58%);">{n}가지</span> 한눈에</div>
  <div style="flex:none;margin-top:46px;border-top:3px solid {TEXT};">{rows}</div>
  <div style="margin-top:34px;text-align:center;font-weight:600;font-size:28px;color:{SUB};">하나씩 넘겨 보세요 →</div>
</div>""")


# 심층 장 요점 되살리기(2026-11-30 호~, 11/29 14:10 휴대폰 화면 점검) — 11/28·11/29 호 4번째 장이 제목 한 줄 + 숫자 상자 3개뿐이라 화면의 약 60% 가 비었다.
# v4 가 '오늘 챙길 것' 상자로 아래를 채우게 했는데, 11/27~ 중복 줄이기(CARDS_DEDUPE_FROM)가 소식 장 답과 겹친 할 일을 빼면서 이틀 모두 상자가 통째로 빠졌고,
# 제작이 매일 쓰는 `cards.deep.points`('왜 중요한지' 요점 2~3개 — v3 까지 이 장에 있었다)는 v4 에서 그리지 않았다. 숫자 상자 라벨 25px(휴대폰 9px)도 작은 글자 바닥(28px) 아래였다.
# 이 날짜 호부터: 숫자 상자(또는 차트) 아래에 요점 2~3줄(`A — B` 의 A 를 굵게)을 늘 넣고, 숫자 상자 라벨은 SMALL_TEXT_MIN. 할 일 상자가 있으면 요점은 2줄까지(한 장에 넘치지 않게). 지난 호는 그대로.
DEEP_POINTS_FROM = "2026-12-02"


def deep_points_on(date):
    return str(date or "")[:10] >= DEEP_POINTS_FROM


def deep_points_v4(points):
    rows = []
    for pt in points:
        head, sep, rest = str(pt).partition(" — ")
        text = (f'<span style="font-weight:800;color:{ACC_INK};">{esc(head)}</span> {mk(rest)}' if sep else mk(pt))
        rows.append(f'<div style="display:flex;gap:20px;align-items:flex-start;padding:26px 0;border-bottom:2px solid #EAEAEA;">'
                    f'<div style="flex:none;margin-top:14px;width:16px;height:16px;border-radius:50%;background:{ACC_INK};"></div>'
                    f'<div class="bal" style="font-weight:600;font-size:{fs(40)};line-height:1.45;color:{TEXT};text-align:left;">{text}</div></div>')
    return f'<div style="flex:none;margin-top:36px;width:100%;border-top:3px solid {TEXT};">{"".join(rows)}</div>' if rows else ""


def deep_card_v4(d):
    """11/25~ H PICK 두 번째 장 — 심층(제목 + 숫자 상자 또는 차트) + 오늘 챙길 것(체크리스트)을 한 장에. 예전 '심층'·'에디터 H 노트' 두 장을 합쳤다.
    11/30 호~(DEEP_POINTS_FROM) 숫자 상자 아래 요점 2~3줄."""
    b, deep = d["big_issue"], d["cards"]["deep"]
    chart = deep.get("chart") if _on(d, "chart_card_from") else None
    with_points = deep_points_on(d.get("date"))
    tiles = "".join(
        f'<div style="flex:1;min-width:0;background:{BOX};border-radius:24px;padding:24px 14px;text-align:center;">'
        f'<div style="font-weight:800;font-size:{fs(52)};line-height:1.1;letter-spacing:-1px;color:{TEXT};white-space:nowrap;">{esc(n["value"])}</div>'
        f'<div style="font-weight:500;font-size:{fs(SMALL_TEXT_MIN if with_points else 25)};line-height:1.35;margin-top:10px;color:{SUB};">{esc(n["label"])}</div></div>'
        for n in b["numbers"])
    todo = card_todo(d)
    checks = "".join(
        f'<div style="display:flex;gap:18px;align-items:flex-start;margin-top:{0 if i == 0 else 20}px;">'
        f'<div style="flex:none;margin-top:5px;width:38px;height:38px;border:3px solid {TEXT};border-radius:8px;"></div>'
        f'<div class="bal" style="font-weight:600;font-size:{fs(38)};line-height:1.4;color:{TEXT};text-align:left;">{mk(x)}</div></div>'
        for i, x in enumerate(todo))
    box = (f'<div style="flex:none;margin-top:44px;padding:32px 36px;border-radius:24px;background:#FFF3EC;border:3px solid {ACC_FILL};">'
           f'<div style="display:flex;align-items:center;gap:14px;margin-bottom:26px;">{avatar(56, d.get("date"))}'
           f'<div style="font-weight:800;font-size:{fs(32)};line-height:1;color:{ACC_INK};">오늘 챙길 것 · 저장해 두고 체크</div></div>{checks}</div>'
           if todo else "")
    src = d["card_issues"][0]["source"]
    points = deep_points_v4([p for p in deep.get("points") or [] if str(p).strip()][:2 if (todo or chart) else 3]) if with_points else ""
    return _frame(f"""
<div class="body" style="padding:110px 70px 130px;justify-content:center;">
  <div style="text-align:center;">{bubble(deep.get("ask") or "왜 중요해?")}</div>
  <div class="bal" style="text-align:center;font-weight:800;font-size:{fs(70)};line-height:1.3;letter-spacing:-1.5px;color:{TEXT};">{mk(deep["headline"])}</div>
  {chart_box(chart, big=True) if chart else f'<div style="flex:none;display:flex;gap:14px;width:100%;margin-top:40px;">{tiles}</div>'}
  {points}
  {box}
</div>
<div style="position:absolute;left:60px;right:60px;bottom:60px;text-align:center;font-size:26px;line-height:1.4;color:{SRC_LIGHT};">H PICK 심층 · 출처 · {esc(src)}</div>""")


def observation(d):
    """마트 '시식후기'식 마무리 전 장 — 오늘 6가지를 한 줄로 꿰는 에디터 H 의 관찰(뉴스레터 'H의 한 줄 관찰'과 같은 문장).
    ' — ' 뒤의 결론 부분에 형광 마커를 칠한다."""
    text = str(d["observation"])
    head, sep, tail = text.partition(" — ")
    body = f"{mk(head)} — <span style=\"background:linear-gradient(180deg,transparent 58%,{ACC_FILL} 58%);font-weight:800;color:{TEXT};\">{mk(tail)}</span>" if sep else mk(text)
    return _frame(f"""
<div class="body" style="padding:110px 90px 110px;justify-content:center;">
  <div style="display:flex;align-items:center;gap:16px;font-weight:700;font-size:32px;color:{TEXT};">
    <div style="width:24px;height:24px;background:{ACC};"></div>H의 한 줄 관찰</div>
  <div style="margin-top:34px;font-weight:900;font-size:150px;line-height:.7;height:70px;color:{ACC_FILL};">“</div>
  <div class="bal" style="margin-top:6px;font-weight:600;font-size:{fs(62)};line-height:1.55;letter-spacing:-1.5px;color:{TEXT};">{body}</div>
  <div style="margin-top:56px;text-align:right;font-weight:500;font-size:30px;color:{SUB};">— 에디터 H</div>
</div>""")


def _on(d, key):
    """config.instagram[key] 날짜부터 켜는 카드 요소인가(2026-10-31 경쟁 비교 후속 — 실험 표본이 겹치지 않게 날짜로 켠다)."""
    start = (load_config().get("instagram") or {}).get(key)
    return bool(start) and str(d["date"])[:10] >= str(start)


def chart_box(ch, bg=BOX, show_source=True, frame="", big=False):
    """숫자 비교·추이 막대 차트 — 주장 하나, 출처는 그림 안에(Chartr·Visual Capitalist, 2026-10-31 경쟁 비교 '자기만의 재료').
    ch: {'title', 'points': [{'label', 'value', 'text'?}] 3~6개, 'unit'?, 'highlight'?(기본 마지막), 'source'}. 값은 0 이상.
    딥다이브 장은 흰 바탕·테두리(frame)로, 출처는 장 아래 '자료 ·' 한 줄에 모은다(show_source=False).
    big: 카드 v4 심층 장(11/25~) — 휴대폰(가로 390px)에서 막대 라벨 24px·자료 21px 가 8px 안팎으로 보여 키운다(SMALL_TEXT_MIN)."""
    pts = ch["points"]
    top = max(float(p["value"]) for p in pts) or 1
    hi = ch.get("highlight", len(pts) - 1)
    unit = ch.get("unit", "")
    shown = [p.get("text") or f"{float(p['value']):g}{unit}" for p in pts]   # 막대 위 숫자 — text 가 있으면 그대로(예: 1.2조)
    bars = "".join(
        f'<div style="flex:1;min-width:0;display:flex;flex-direction:column;align-items:center;justify-content:flex-end;height:100%;">'
        f'<div style="font-weight:800;font-size:{fs(30)};line-height:1.1;white-space:nowrap;color:{TEXT if i == hi else SUB};">'
        f'{esc(shown[i])}</div>'
        f'<div style="margin-top:10px;width:72%;height:{max(round(float(p["value"]) / top * 100), 2)}%;border-radius:12px 12px 0 0;'
        f'background:{ACC if i == hi else "#D9D9D9"};"></div></div>'
        for i, p in enumerate(pts))
    labels = "".join(
        f'<div style="flex:1;min-width:0;text-align:center;font-weight:{700 if i == hi else 500};font-size:{fs(SMALL_TEXT_MIN if big else 24)};line-height:1.25;'
        f'color:{TEXT if i == hi else SUB};">{esc(p["label"])}</div>' for i, p in enumerate(pts))
    src = (f'<div style="margin-top:{10 if big else 14}px;font-weight:500;font-size:{fs(26 if big else 21)};line-height:1.35;color:{SRC_LIGHT};text-align:right;">'
           f'자료 · {esc(ch["source"])}</div>') if show_source else ""
    return (f'<div style="flex:none;width:100%;margin-top:40px;background:{bg};border-radius:24px;padding:28px 28px 22px;{frame}">'
            f'<div style="font-weight:800;font-size:{fs(32)};line-height:1.3;color:{TEXT};">{mk(ch["title"])}</div>'
            f'<div style="margin-top:18px;height:250px;display:flex;gap:12px;align-items:flex-end;border-bottom:3px solid {TEXT};">{bars}</div>'
            f'<div style="margin-top:12px;display:flex;gap:12px;">{labels}</div>'
            f'{src}</div>')


def deep_card(d):
    """형식 2 — H PICK 심층 '왜 중요해?'. 검정 H PICK 카드 바로 뒤에 붙어 한 이슈를 두 장으로 읽게 한다.
    차트 날(config.instagram.chart_card_from~, cards.deep.chart 가 있을 때)은 숫자 상자 대신 막대 차트 — 카드 수(10장)는 그대로."""
    b, deep = d["big_issue"], d["cards"]["deep"]
    chart = deep.get("chart") if _on(d, "chart_card_from") else None
    tiles = "".join(
        f'<div style="flex:1;min-width:0;background:{BOX};border-radius:24px;padding:24px 14px;text-align:center;">'
        f'<div style="font-weight:800;font-size:{fs(54)};line-height:1.1;letter-spacing:-1px;color:{TEXT};white-space:nowrap;">{esc(n["value"])}</div>'
        f'<div style="font-weight:500;font-size:{fs(24)};line-height:1.35;margin-top:10px;color:{SUB};">{esc(n["label"])}</div></div>'
        for n in b["numbers"])
    points = "".join(
        f'<div style="display:flex;gap:22px;align-items:flex-start;padding:32px 0;border-bottom:2px solid #EAEAEA;">'
        f'<div style="flex:none;width:54px;height:54px;border-radius:12px;background:{TEXT};color:#FFFFFF;display:flex;'
        f'align-items:center;justify-content:center;font-weight:700;font-size:28px;">{i}</div>'
        f'<div class="bal" style="font-weight:600;font-size:{fs(40)};line-height:1.45;color:{TEXT};padding-top:1px;text-align:left;">{mk(pt)}</div></div>'
        for i, pt in enumerate(deep["points"], 1))
    src = d["card_issues"][0]["source"]
    return _frame(f"""
<div class="body" style="padding:110px 70px 140px;justify-content:center;">
  <div style="text-align:center;">{bubble(deep.get("ask") or "왜 중요해?")}</div>
  <div class="bal" style="text-align:center;font-weight:800;font-size:{fs(74)};line-height:1.3;letter-spacing:-1.5px;color:{TEXT};">{mk(deep["headline"])}</div>
  {chart_box(chart) if chart else f'<div style="flex:none;display:flex;gap:14px;width:100%;margin-top:46px;">{tiles}</div>'}
  <div style="flex:none;margin-top:40px;border-top:3px solid {TEXT};">{points}</div>
</div>
<div style="position:absolute;left:60px;right:60px;bottom:70px;text-align:center;font-size:24px;line-height:1.4;color:{SRC_LIGHT};">H PICK 심층 · 출처 · {esc(src)}</div>""")


def note_card(d):
    """형식 2 — 에디터 H 노트(고정 코너). 안경 마크로 에디터를 캐릭터로 세운다. 투표 결과가 있는 날은 결과를 싣는다."""
    head = (f'<div style="display:flex;align-items:center;gap:22px;">{avatar(96, d.get("date"))}'
            f'<div><div style="font-weight:800;font-size:38px;line-height:1.1;color:{TEXT};">에디터 H 노트</div>'
            f'<div style="font-weight:500;font-size:24px;line-height:1;margin-top:10px;color:{SUB};letter-spacing:1px;">EDITOR H&#39;S NOTE</div></div></div>')
    r = d.get("poll_result")
    if r:
        t = r["tally"]
        lead = max(t["votes"], key=lambda k: t["votes"][k])
        bars = "".join(
            f'<div style="margin-top:{34 if i else 40}px;">'
            f'<div style="display:flex;justify-content:space-between;font-weight:700;font-size:{fs(36)};color:{TEXT};">'
            f'<span>{key} · {esc(t["options"][i])}</span><span>{t["pct"].get(key, 0)}%</span></div>'
            f'<div style="margin-top:14px;height:34px;border-radius:17px;background:{BOX};overflow:hidden;">'
            f'<div style="width:{max(t["pct"].get(key, 0), 3)}%;height:100%;border-radius:17px;background:{ACC_FILL if key == lead else "#D9D9D9"};"></div></div></div>'
            for i, key in enumerate("AB"))
        body = (f'<div style="margin-top:56px;display:inline-block;align-self:flex-start;background:{CHIP_DARK};color:{ACC_ON_DARK};'
                f'font-weight:700;font-size:28px;padding:12px 18px;">지난 투표 결과 · {t["total"]}명 참여</div>'
                f'<div class="bal" style="margin-top:28px;font-weight:800;font-size:{fs(54)};line-height:1.35;letter-spacing:-1px;color:{TEXT};">{mk(t["question"])}</div>'
                f'{bars}'
                + (f'<div class="bal" style="margin-top:48px;font-weight:500;font-size:{fs(34)};line-height:1.55;color:{SUB};">{mk(r["comment"])}</div>'
                   if r.get("comment") else ""))
    else:
        text = str(d["observation"])
        h, sep, tail = text.partition(" — ")
        quote = (f"{mk(h)} — <span style=\"background:linear-gradient(180deg,transparent 58%,{ACC_FILL} 58%);font-weight:800;color:{TEXT};\">{mk(tail)}</span>"
                 if sep else mk(text))
        # 오늘 챙길 것(config.instagram.todo_card_from~) — 메일 첫 화면의 체크리스트를 카드에도. 저장해 두고 쓰는 장(2026-10-31 경쟁 비교)
        todo = [x for x in d.get("todo") or [] if str(x).strip()][:3] if _on(d, "todo_card_from") else []
        checks = "".join(
            f'<div style="display:flex;gap:18px;align-items:flex-start;margin-top:{0 if i == 0 else 18}px;">'
            f'<div style="flex:none;margin-top:4px;width:36px;height:36px;border:3px solid {TEXT};border-radius:8px;"></div>'
            f'<div class="bal" style="font-weight:600;font-size:{fs(36)};line-height:1.4;color:{TEXT};">{mk(x)}</div></div>'
            for i, x in enumerate(todo))
        body = (f'<div style="margin-top:{40 if todo else 50}px;font-weight:900;font-size:{120 if todo else 150}px;line-height:.7;height:{56 if todo else 70}px;color:{ACC_FILL};">“</div>'
                f'<div class="bal" style="margin-top:6px;font-weight:600;font-size:{fs(50 if todo else 60)};line-height:1.5;letter-spacing:-1.5px;color:{TEXT};">{quote}</div>'
                + (f'<div style="flex:none;margin-top:44px;padding:30px 34px;border-radius:24px;background:{BOX};">'
                   f'<div style="font-weight:800;font-size:{fs(30)};line-height:1;margin-bottom:24px;color:{ACC_INK};">오늘 챙길 것 · 저장해 두고 체크</div>'
                   f'{checks}</div>' if todo else ""))
    return _frame(f"""
<div class="body" style="padding:120px 90px 110px;justify-content:center;">
  {head}
  {body}
  <div style="margin-top:56px;text-align:right;font-weight:500;font-size:30px;color:{SUB};">— 에디터 H</div>
</div>""")


def list_card(label, title, rows):
    """라벨 + 굵은 제목 + 번호 목록 — 주간 특집 '이번 주를 한 줄로' 등."""
    items = "".join(
        f'<div style="display:flex;gap:24px;align-items:flex-start;padding:36px 0;border-bottom:2px solid #EAEAEA;">'
        f'<div style="flex:none;width:58px;height:58px;border-radius:13px;background:{TEXT};color:#FFFFFF;display:flex;'
        f'align-items:center;justify-content:center;font-weight:700;font-size:30px;">{i}</div>'
        f'<div class="bal" style="font-weight:500;font-size:{fs(40)};line-height:1.45;color:{TEXT};padding-top:2px;">{mk(r)}</div></div>'
        for i, r in enumerate(rows, 1))
    return _frame(f"""
<div class="body" style="padding:110px 84px 110px;justify-content:center;">
  <div style="display:flex;align-items:center;gap:16px;font-weight:700;font-size:32px;color:{TEXT};">
    <div style="width:24px;height:24px;background:{ACC};"></div>{esc(label)}</div>
  <div class="bal" style="margin-top:34px;font-weight:800;font-size:{fs(68)};line-height:1.3;letter-spacing:-1.5px;color:{TEXT};">{mk(title, dark=False)}</div>
  <div style="flex:none;margin-top:44px;border-top:3px solid {TEXT};">{items}</div>
</div>""")


def calendar_card(label, title, rows):
    """달력에 적어 둘 날짜 — 주간 특집 저장각 장(E13, 2026-11-06~). rows: [{'month', 'day', 'weekday', 'what', 'todo', 'from'}].
    날짜 칸(월·일·요일) + 무슨 날 + 할 일 + '○/○ 호' — 저장해 두었다가 그날 꺼내 보는 참고 자료(2026-10-31 경쟁 비교: 두고 쓰는 자료)."""
    items = "".join(
        f'<div style="display:flex;gap:30px;align-items:center;padding:22px 0;border-bottom:2px solid #EAEAEA;">'
        f'<div style="flex:none;width:124px;padding:14px 0 12px;border-radius:20px;background:{TEXT};color:#FFFFFF;text-align:center;">'
        f'<div style="font-weight:700;font-size:26px;line-height:1;opacity:.75;">{r["month"]}월</div>'
        f'<div style="margin-top:6px;font-weight:900;font-size:50px;line-height:1;letter-spacing:-1px;">{r["day"]}</div>'
        f'<div style="margin-top:8px;font-weight:700;font-size:24px;line-height:1;color:{ACC_ON_DARK};">{esc(r["weekday"])}</div></div>'
        f'<div style="min-width:0;">'
        f'<div class="bal" style="font-weight:800;font-size:{fs(40)};line-height:1.28;letter-spacing:-1px;color:{TEXT};">{mk(r["what"])}</div>'
        f'<div class="bal" style="margin-top:6px;font-weight:600;font-size:{fs(31)};line-height:1.38;color:{ACC_INK};">→ {esc(r["todo"])}</div>'
        f'<div style="margin-top:4px;font-weight:500;font-size:{fs(24)};line-height:1.3;color:{SRC_LIGHT};">{esc(r["from"])}</div></div></div>'
        for r in rows)
    return _frame(f"""
<div class="body" style="padding:100px 84px 90px;justify-content:center;">
  <div style="display:flex;align-items:center;gap:16px;font-weight:700;font-size:32px;color:{TEXT};">
    <div style="width:24px;height:24px;background:{ACC};"></div>{esc(label)}</div>
  <div class="bal" style="margin-top:26px;font-weight:800;font-size:{fs(60)};line-height:1.3;letter-spacing:-1.5px;color:{TEXT};">{mk(title, dark=False)}</div>
  <div style="flex:none;margin-top:30px;border-top:3px solid {TEXT};">{items}</div>
  <div style="margin-top:22px;font-weight:600;font-size:{fs(27)};line-height:1.4;color:{SUB};">저장해 두면 그날 바로 꺼내 볼 수 있어요</div>
</div>""")


# 2026-11-03 운영자(팔로우 카드 캡처) '여기 캐릭터 로고가 좀 이상하다' — 카드의 도형 마크는 안경만 원 한가운데에 있고 미소가 없어
# 프로필 사진(assets/mascot/profile.png — 안경은 위쪽 절반, 아래 미소)과 다른 얼굴로 보였다. 뉴스레터는 11/03 호부터 프로필 그림을 싣는다
# (newsletter.MARK_IMG_FROM). 카드도 11/04 호부터 같은 그림 — 팔로우 카드·에디터 H 노트·딥다이브 이름표. 지난 호 카드는 다시 만들어도 예전 그대로(기록).
AVATAR_IMG_FROM = "2026-11-04"
AVATAR_IMG = ROOT / "assets" / "mascot" / "avatar-192.png"


def avatar(size=148, day=None):
    """@edit.h.kr 프로필 마크 — 11/04 호부터 프로필과 같은 그림(주황 원 + 안경 + 미소), 그 전은 버밀리언 원 + 안경(렌즈 2개) 도형."""
    if day and str(day)[:10] >= AVATAR_IMG_FROM and AVATAR_IMG.exists():
        return (f'<img src="{_photo_uri(AVATAR_IMG.relative_to(ROOT))}" alt="" '
                f'style="flex:none;display:block;width:{size}px;height:{size}px;border-radius:50%;background:{ACC};">')
    s = size / 58
    lens = (f'<div style="width:{round(21 * s)}px;height:{round(21 * s)}px;border-radius:50%;border:{round(3 * s)}px solid {INK};'
            f'background:{PAPER};display:flex;justify-content:center;">'
            f'<div style="width:{round(6 * s)}px;height:{round(6 * s)}px;border-radius:50%;background:{INK};margin-top:{round(4 * s)}px;"></div></div>')
    bridge = f'<div style="width:{round(5 * s)}px;height:{round(3 * s)}px;background:{INK};"></div>'
    return (f'<div style="flex:none;width:{size}px;height:{size}px;border-radius:50%;background:{ACC};display:flex;'
            f'align-items:center;justify-content:center;">{lens}{bridge}{lens}</div>')


def cta(d):
    c = d["cards"]["cta"]
    poll = d.get("poll")
    stats = [(f"{len(d['all_items'])}개", "이슈 전문"), (f"{len(d['card_issues'])}장", "핵심 카드"), (f"{int(d['vol'])}호", "누적 발행")]
    stat_html = "".join(
        f'<div><div style="font-weight:700;font-size:36px;line-height:1;color:#1B1B1E;">{v}</div>'
        f'<div style="font-weight:400;font-size:25px;line-height:1;color:#6B6E75;margin-top:12px;">{lbl}</div></div>'
        for v, lbl in stats)
    link = re.sub(r"^[^0-9A-Za-z가-힣]+\s*", "", c.get("pill", "팔로우 + 저장해두기"))
    tail = f"이슈 {len(d['all_items'])}개 전문＋출처는 매일 아침 뉴스레터로\n→ **프로필 링크**에서 받아보세요"
    if poll:
        # 월요일 투표 — 댓글 A/B 로 받는다(tally_poll.py 가 세고, 금요일 호에 결과를 싣는다)
        pill = lambda key, text, bg: (  # noqa: E731
            f'<div style="flex:1;min-width:0;background:{bg};border:4px solid {TEXT};border-radius:26px;padding:26px 18px;text-align:center;">'
            f'<div style="font-weight:900;font-size:56px;line-height:1;color:{TEXT};">{key}</div>'
            f'<div class="bal" style="margin-top:14px;font-weight:700;font-size:{fs(34)};line-height:1.3;color:{TEXT};">{esc(text)}</div></div>')
        top = (f'<div style="text-align:center;font-weight:700;font-size:28px;line-height:1;color:#5A5A5E;">이번 주 투표 · 금요일에 결과 공개</div>'
               f'<div class="bal" style="margin-top:30px;text-align:center;font-weight:800;font-size:{fs(54)};line-height:1.35;letter-spacing:-1px;color:{TEXT};">{mk(poll["question"])}</div>'
               f'<div style="flex:none;margin-top:36px;display:flex;gap:18px;">{pill("A", poll["options"][0], "#FFFFFF")}{pill("B", poll["options"][1], ACC_FILL)}</div>'
               f'<div style="margin-top:24px;text-align:center;font-weight:700;font-size:{fs(32)};color:{ACC_INK};">댓글로 A 또는 B 남겨주세요</div>')
    else:
        top = (f'<div style="text-align:center;font-weight:700;font-size:28px;line-height:1;color:#5A5A5E;">{esc(c["kick"])}</div>'
               f'<div class="bal" style="margin-top:34px;text-align:center;font-weight:700;font-size:{fs(52)};line-height:1.4;letter-spacing:-1px;color:{TEXT};">{mk(c["headline"])}</div>'
               f'<div class="bal" style="margin-top:22px;text-align:center;font-weight:400;font-size:{fs(32)};line-height:1.5;color:{SUB};">{mk(c["sub"])}</div>')
    return _frame(f"""
<div class="body" style="padding:60px 78px;justify-content:center;">
  {top}
  <div style="flex:none;margin-top:{40 if poll else 50}px;background:#FFFFFF;border:1.5px solid #EAEAEA;border-radius:34px;box-shadow:0 4px 10px rgba(0,0,0,.10);padding:36px 40px;display:flex;align-items:center;gap:40px;">
    {avatar(148, d.get('date'))}
    <div style="flex:1;">
      <div style="font-weight:500;font-size:31px;line-height:1;color:{TEXT};">edit.h.kr</div>
      <div style="display:grid;grid-template-columns:repeat(3,1fr);margin-top:26px;">{stat_html}</div>
    </div>
  </div>
  <div style="margin-top:26px;text-align:right;font-weight:400;font-size:30px;line-height:1;color:{SRC_LIGHT};">{esc(link)}&gt;</div>
  <div class="bal" style="margin-top:{40 if poll else 64}px;text-align:center;font-weight:400;font-size:27px;line-height:1.6;color:{SUB};">{mk(tail)}</div>
</div>""")


def follow_on(d):
    """마지막 장을 '팔로우 카드'로 내는 날인가 — config.instagram.follow_card_from 부터(투표 날은 예전 마무리)."""
    start = (load_config().get("instagram") or {}).get("follow_card_from")
    return bool(start and str(d["date"])[:10] >= start and not d.get("poll"))


# 팔로우 카드 소개 줄 — 11/01 운영자 "꼭 직장인보다는 2030 마케팅, 트렌드, 경제 등 폭넓게"(automation/reviews/2026-11-01-copy.md).
# E11(팔로우 카드) 표본 10/31~11/06 은 예전 줄 그대로 두고 그다음 날부터 바꾼다. 지난 호 카드는 다시 만들어도 예전 그대로(기록).
FOLLOW_LINE_V2_FROM = "2026-11-07"
FOLLOW_LINE_V3_FROM = "2026-11-23"   # 11/22 운영자 '꼭 2030이 아니더라도 다 포괄적으로' — '2030이' → '꼭'


def follow_line(d, when, n):
    if str(d["date"])[:10] >= FOLLOW_LINE_V3_FROM:
        return f"매일 아침 {when}, 경제부터 트렌드까지 꼭 알아야 할 소식 {n}가지"
    if str(d["date"])[:10] >= FOLLOW_LINE_V2_FROM:
        return f"매일 아침 {when}, 경제부터 트렌드까지 2030이 알아야 할 소식 {n}가지"
    return f"매일 아침 {when}, 2030 직장인의 돈·일·소비 뉴스 {n}가지"


def cta_follow(d):
    """마무리 — 팔로우 카드(2026-10-30 운영자 '슬라이드투티켓 템플릿 ver.3' 엔딩: 이미지·계정명 중심, '어떤 계정인지·앞으로 무엇을
    만날지' 한 문장, 팔로우 버튼). 예전 마무리는 '팔로우 + 저장해두기>'가 옅은 글자 링크라 캐러셀을 보고 팔로우 0·프로필 방문 2
    (10/29 성과표, 최근 14일 13개 게시물 합)였다 — 인스타 화면과 같은 검은 버튼으로 할 일을 하나로 또렷하게. 저장 질문(오늘의 저장각)은 위에 그대로."""
    c = d["cards"]["cta"]
    when = send_time_ko(d.get("send_time_kst") or send_time_on(str(d.get("date", ""))[:10])).replace("오전 ", "")   # 빌드가 넣는 그 호 시각, 없으면 그날 시각(예전 기본값 08:30 은 11/14~ 와 달랐다)
    n = len(d["card_issues"])
    stats = [(f"{len(d['all_items'])}개", "이슈 전문"), (f"{n}장", "핵심 카드"), (f"{int(d['vol'])}호", "누적 발행")]
    stat_html = "".join(
        f'<div><div style="font-weight:700;font-size:{fs(32)};line-height:1;color:#1B1B1E;">{v}</div>'
        f'<div style="font-weight:400;font-size:{fs(SMALL_TEXT_MIN if cards_v4(d.get("date")) else 22)};line-height:1;color:#6B6E75;margin-top:10px;">{lbl}</div></div>'
        for v, lbl in stats)
    tail = f"이슈 {len(d['all_items'])}개 전문＋출처는 매일 아침 뉴스레터로\n→ **프로필 링크**에서 받아보세요"
    if cards_dedupe(d.get("date")):   # 11/27~ 숫자 줄(표지 #호수와 같은 말·틀린 장 수) 빼고, 아래 줄은 위 소개 문장과 겹치지 않게
        stat_html = ""
        tail = "출처·전문은 뉴스레터로 → **프로필 링크**"
    return _frame(f"""
<div class="body" style="padding:60px 78px;justify-content:center;">
  <div style="text-align:center;font-weight:700;font-size:28px;line-height:1;color:#5A5A5E;">{esc(c["kick"])}</div>
  <div class="bal" style="margin-top:30px;text-align:center;font-weight:700;font-size:{fs(50)};line-height:1.4;letter-spacing:-1px;color:{TEXT};">{mk(c["headline"])}</div>
  <div class="bal" style="margin-top:18px;text-align:center;font-weight:400;font-size:{fs(30)};line-height:1.5;color:{SUB};">{mk(c["sub"])}</div>
  <div style="flex:none;margin-top:46px;background:#FFFFFF;border:1.5px solid #EAEAEA;border-radius:36px;box-shadow:0 6px 16px rgba(0,0,0,.10);
    padding:44px 48px 40px;display:flex;flex-direction:column;align-items:center;text-align:center;">
    {avatar(132, d.get('date'))}
    <div style="margin-top:22px;font-weight:800;font-size:{fs(40)};line-height:1;color:{TEXT};">edit.h.kr</div>
    <div class="bal" style="margin-top:16px;font-weight:500;font-size:{fs(30)};line-height:1.45;color:{SUB};">{follow_line(d, when, n)}</div>
    {f'<div style="flex:none;width:100%;display:grid;grid-template-columns:repeat(3,1fr);margin-top:28px;">{stat_html}</div>' if stat_html else ""}
    <div style="flex:none;margin-top:32px;width:100%;background:#000000;color:#FFFFFF;border-radius:999px;padding:26px 0;
      font-weight:800;font-size:{fs(36)};line-height:1;">팔로우하고 내일 아침에 받기</div>
  </div>
  <div class="bal" style="margin-top:40px;text-align:center;font-weight:400;font-size:27px;line-height:1.6;color:{SUB};">{mk(tail)}</div>
</div>""")


# ── 딥다이브 카드(config.instagram.dive_card_from~ 연재 날, content.cards.dive 가 있을 때) ─────────────────────────────
# 2026-11-01 운영자 '딥다이브 카드 지금 바로 만들어줘'. 머니그라피 인스타 딥다이브 캐러셀(reviews/2026-11-01-moneygraphy.md '인스타 화면' A)을
# 우리 숫자로 옮겼다: 표지 이름표('H가 숫자로 읽어 주는') → H PICK → 질문 장 3~5(장마다 질문 제목 + 표·선 그래프·막대·큰 숫자·요점 중 하나 +
# H 의 해석 한두 줄, 어려운 개념은 상자 하나, 다른 업종 비유 한 장) → H의 판정 → 5가지 한눈에 → 마무리.
# 16.6만 계정에서도 리캡(소식 모음)은 댓글 0·리포스트 2, 질문 하나를 이름 있는 목소리가 숫자로 푼 편은 댓글 8·리포스트 6이었다.
# 바탕은 「H의 장부」 이름에 맞춘 장부 종이(옅은 가로줄 + 왼쪽 붉은 여백선).
DIVE_BY = "H가 숫자로 읽어 주는"
LEDGER, LEDGER_RULE, LEDGER_EDGE, LEDGER_SRC, LEDGER_BOX = "#FBF8F1", "rgba(40,47,56,.07)", "#E6E0D3", "#66625B", "#F1EBDD"
DIVE_STEP_POSES = ("point", "thinking", "newspaper", "point", "thinking")   # 질문 장 H 자세(장마다 바뀌게, 원고 pose 가 먼저)
LINE_W, LINE_H, LINE_SIDE, LINE_TOP, LINE_BOTTOM, LINE_ROOM = 932, 350, 84, 78, 16, 88   # 선 그래프 그림 크기 — 글자는 HTML 로 얹어 늘어나지 않게


def persona_pill(text, day=None):
    """딥다이브 표지 이름표 — 머니그라피 '이재용 회계사가 읽어주는'. 안경 마크(에디터 H) + 글자, 어떤 사진 위에서도 읽히게 흰 상자."""
    return (f'<div style="display:inline-flex;align-items:center;gap:14px;background:#FFFFFF;border:3px solid {TEXT};border-radius:999px;'
            f'padding:8px 30px 8px 10px;box-shadow:0 5px 0 {ACC_FILL};">{avatar(50, day)}'
            f'<span style="font-weight:800;font-size:30px;line-height:1;letter-spacing:-.5px;color:{TEXT};white-space:nowrap;">{esc(text)}</span></div>')


def _ledger(inner, d):
    """장부 종이 카드 — 옅은 가로줄 + 왼쪽 붉은 여백선, 오른쪽 위에 연재 이름표(한 장만 공유돼도 어떤 연재인지 보이게)."""
    tag = (d.get("series") or {}).get("label") or "H PICK 딥다이브"
    paper = (f'<div style="position:absolute;inset:0;background:repeating-linear-gradient(180deg,transparent 0 63px,{LEDGER_RULE} 63px 64px);"></div>'
             f'<div style="position:absolute;top:0;bottom:0;left:38px;width:3px;background:rgba(255,82,51,.32);"></div>'
             f'<div style="position:absolute;right:56px;top:36px;z-index:2;background:{ACC_BG};color:{ACC_INK};font-weight:800;font-size:24px;'
             f'line-height:1;padding:10px 16px;border-radius:10px;white-space:nowrap;">{esc(tag)}</div>')
    return _frame(paper + inner, LEDGER)


def _panel(inner, pad="24px 30px", top=0):
    """흰 종이 상자(표·그래프·요점). class fitw — 안의 표가 옆으로 넘치면 렌더러가 글자를 줄이고, 그래도 넘치면 넘침으로 알린다."""
    return (f'<div class="fitw" style="flex:none;width:100%;margin-top:{top}px;background:#FFFFFF;border:2px solid {LEDGER_EDGE};border-radius:26px;'
            f'padding:{pad};box-shadow:0 6px 0 rgba(40,47,56,.05);">{inner}</div>')


def dive_table(tb):
    """표 하나 — 첫 열(이름)은 왼쪽, 숫자 열은 오른쪽 정렬. highlight 줄은 복숭아색(우리가 보는 회사·기간)."""
    head, rows, hi = tb["head"], tb["rows"], tb.get("highlight")
    size = {2: 48, 3: 44}.get(len(head), 38)   # 열이 많을수록 작게 — 4열 × 10자 칸도 한 줄에
    th = "".join(
        f'<th style="padding:4px 10px 16px;text-align:{"left" if j == 0 else "right"};font-weight:700;font-size:{fs(27)};line-height:1.2;'
        f'color:{SUB};white-space:nowrap;">{esc(h)}</th>' for j, h in enumerate(head))
    trs = "".join(
        f'<tr style="border-top:2px solid #ECE6D9;{f"background:{ACC_FILL};" if i == hi else ""}">' + "".join(
            f'<td style="padding:{fs(28 if len(rows) <= 3 else 24)} 10px;text-align:{"left" if j == 0 else "right"};font-weight:{800 if i == hi else (700 if j == 0 else 600)};'
            f'font-size:{fs(size - 6 if j == 0 else size)};line-height:1.2;color:{TEXT};white-space:nowrap;font-variant-numeric:tabular-nums;">{esc(str(c))}</td>'
            for j, c in enumerate(row)) + '</tr>'
        for i, row in enumerate(rows))
    return _panel(f'<table style="width:100%;border-collapse:collapse;"><thead><tr style="border-bottom:3px solid {TEXT};">{th}</tr></thead>'
                  f'<tbody>{trs}</tbody></table>', "22px 26px 10px")


def line_chart(ln):
    """선 그래프 — 꼭대기·마지막 값에 이름표(머니그라피 '136,000원 → 39,400원'). 꼭대기가 마지막이면 처음·마지막에 단다.
    이름표는 이웃 점보다 높은 점이면 위에, 낮은 점이면 아래에 — 선을 가리지 않게(가장 낮은 값 아래에 LINE_ROOM 만큼 자리를 둔다).
    두 점이면 사이를 점선으로(재지 않은 구간). 그림(SVG)은 정해진 크기로 그리고 숫자·칸 이름은 HTML 로 얹는다 — 글자가 늘어나거나 찌그러지지 않게."""
    pts = ln["points"]
    n, unit = len(pts), ln.get("unit", "")
    vals = [float(p["value"]) for p in pts]
    shown = [p.get("text") or f"{v:g}{unit}" for p, v in zip(pts, vals)]
    lo, top = min(vals), max(vals)
    base = LINE_H - LINE_BOTTOM
    y_lo = base - LINE_ROOM
    xs = [LINE_SIDE + i * (LINE_W - 2 * LINE_SIDE) / (n - 1) for i in range(n)]
    ys = [(LINE_TOP + y_lo) / 2 if top == lo else LINE_TOP + (top - v) / (top - lo) * (y_lo - LINE_TOP) for v in vals]
    peak, last = vals.index(top), n - 1
    marks = {0: "first", last: "last"} if peak == last else {peak: "peak", last: "last"}

    def above(i):
        near = [ys[j] for j in (i - 1, i + 1) if 0 <= j < n]
        return marks.get(i) == "peak" or all(ys[i] <= y + 1 for y in near)

    if peak == last - 1 and above(last) and abs(ys[peak] - ys[last]) < 64:   # 꼭대기가 바로 앞 칸이고 높이가 비슷하면 이름표가 겹친다 — 마지막만
        marks = {last: "last"}
    path = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(zip(xs, ys)))
    dash = ' stroke-dasharray="22 16"' if n == 2 else ""
    dots = "".join(
        f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{11 if i in marks else 7}" fill="{ACC if i == last else "#FFFFFF"}" '
        f'stroke="{"#FFFFFF" if i == last else ACC}" stroke-width="{5 if i == last else 4}"/>'
        for i, (x, y) in enumerate(zip(xs, ys)))
    svg = (f'<svg width="{LINE_W}" height="{LINE_H}" viewBox="0 0 {LINE_W} {LINE_H}" style="display:block;overflow:visible;">'
           f'<defs><linearGradient id="dive-area" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{ACC}" stop-opacity=".18"/>'
           f'<stop offset="1" stop-color="{ACC}" stop-opacity="0"/></linearGradient></defs>'
           f'<path d="{path} L{xs[-1]:.1f},{base} L{xs[0]:.1f},{base} Z" fill="url(#dive-area)"/>'
           f'<line x1="0" y1="{base}" x2="{LINE_W}" y2="{base}" stroke="{TEXT}" stroke-width="3"/>'
           f'<path d="{path}" fill="none" stroke="{ACC}" stroke-width="7" stroke-linejoin="round" stroke-linecap="round"{dash}/>{dots}</svg>')

    def tag(i, kind):
        x_shift = "-30px" if i == 0 else ("calc(-100% + 30px)" if i == last else "-50%")
        up = above(i)
        look = (f"background:{ACC};color:#FFFFFF;border:3px solid {ACC};" if kind == "last"
                else f"background:#FFFFFF;color:{TEXT};border:3px solid {TEXT};")
        word = '<span style="font-weight:600;opacity:.7;">최고 </span>' if kind == "peak" else ""
        return (f'<div style="position:absolute;left:{xs[i]:.0f}px;top:{ys[i] + (-22 if up else 22):.0f}px;'
                f'transform:translate({x_shift},{"-100%" if up else "0"});{look}'
                f'border-radius:14px;padding:9px 15px;font-weight:800;font-size:{fs(30)};line-height:1;white-space:nowrap;">{word}{esc(shown[i])}</div>')

    labels = "".join(
        f'<div style="position:absolute;left:{x:.0f}px;top:0;transform:translateX(-50%);font-weight:{700 if i in marks else 500};'
        f'font-size:{fs(23)};line-height:1.2;color:{TEXT if i in marks else SUB};white-space:nowrap;">{esc(p["label"])}</div>'
        for i, (x, p) in enumerate(zip(xs, pts)))
    title = (f'<div style="padding:0 30px;font-weight:800;font-size:{fs(30)};line-height:1.3;color:{TEXT};margin-bottom:4px;">{mk(ln["title"])}</div>'
             if ln.get("title") else "")
    return _panel(f'{title}<div style="position:relative;width:{LINE_W}px;height:{LINE_H}px;">{svg}'
                  f'{"".join(tag(i, k) for i, k in marks.items())}</div>'
                  f'<div style="position:relative;width:{LINE_W}px;height:32px;margin-top:10px;">{labels}</div>', "22px 0 16px")


def dive_stat(stat):
    return (f'<div style="flex:none;width:100%;text-align:center;">{marked_number(stat["value"])}'
            f'<div class="bal" style="margin-top:18px;font-weight:600;font-size:{fs(33)};line-height:1.4;color:{SUB};">{mk(stat["label"])}</div></div>')


def dive_points(points):
    rows = "".join(
        f'<div style="display:flex;gap:20px;align-items:flex-start;padding:{fs(24)} 0;{"border-top:2px solid #ECE6D9;" if i > 1 else ""}">'
        f'<div style="flex:none;margin-top:4px;width:52px;height:52px;border-radius:12px;background:{TEXT};color:#FFFFFF;display:flex;align-items:center;'
        f'justify-content:center;font-weight:700;font-size:27px;">{i}</div>'
        f'<div class="bal" style="font-weight:600;font-size:{fs(40)};line-height:1.45;color:{TEXT};">{mk(pt)}</div></div>'
        for i, pt in enumerate(points, 1))
    return _panel(rows, "6px 30px")


def dive_box(box):
    """어려운 개념은 상자 하나로(머니그라피 '기업가치/현금창출능력 = 5~6')."""
    return (f'<div style="flex:none;width:100%;margin-top:24px;display:flex;gap:18px;background:{LEDGER_BOX};border-radius:20px;padding:20px 26px;">'
            f'<div style="flex:none;width:10px;border-radius:5px;background:{ACC};"></div>'
            f'<div style="min-width:0;"><div style="font-weight:800;font-size:{fs(26)};line-height:1.2;color:{ACC_INK};">{esc(box["title"])}</div>'
            f'<div class="bal" style="margin-top:8px;font-weight:600;font-size:{fs(31)};line-height:1.45;color:{TEXT};">{mk(box["text"])}</div></div></div>')


def dive_say(text, pose):
    """H 의 해석 한두 줄 — 작은 H 가 말풍선으로 읽어 준다(이름 있는 목소리)."""
    return (f'<div style="flex:none;width:100%;margin-top:28px;display:flex;align-items:flex-end;">'
            f'{mascot_img(pose, 168, "flex:none;margin:0 -10px -20px -28px;")}'
            f'<div class="bal" style="flex:1;min-width:0;background:{ACC_FILL};border:3px solid {TEXT};border-radius:26px 26px 26px 6px;'
            f'padding:18px 26px;font-weight:700;font-size:{fs(33)};line-height:1.45;color:{TEXT};">{mk(text)}</div></div>')


def dive_step(d, st, n):
    """질문 장 — 머리표(Q1·비유로 보면) + 질문 제목 → 그림 하나 → (개념 상자) → H 의 해석 → 자료 출처.
    질문은 늘 같은 자리(위) — 넘겨 볼 때 눈이 같은 곳에서 시작하게. 그림·상자·H 의 해석은 한 덩어리로 그 아래 가운데에."""
    kind = next(k for k in ("table", "line", "chart", "stat", "points") if st.get(k))
    if kind == "chart":
        visual = chart_box(st["chart"], "#FFFFFF", False, f"border:2px solid {LEDGER_EDGE};margin-top:0;")
    else:
        visual = {"table": dive_table, "line": line_chart, "stat": dive_stat, "points": dive_points}[kind](st[kind])
    label = st.get("label") or f"Q{n}"
    head = (f'<div style="flex:none;display:inline-flex;align-self:flex-start;align-items:center;height:58px;padding:0 20px;border-radius:16px;'
            f'background:{ACC};color:#FFFFFF;font-weight:900;font-size:30px;line-height:1;letter-spacing:-.5px;white-space:nowrap;">{esc(label)}</div>'
            f'<div class="bal" style="flex:none;margin-top:22px;font-weight:800;font-size:{fs(72)};line-height:1.26;letter-spacing:-2px;color:{TEXT};">{mk(st["q"])}</div>')
    pose = st.get("pose") or DIVE_STEP_POSES[(n - 1) % len(DIVE_STEP_POSES)]
    return _ledger(f"""
<div class="body" style="padding:132px 72px 116px;">
  {head}
  <div style="flex:1;display:flex;flex-direction:column;justify-content:center;padding-top:28px;">
    {visual}
    {dive_box(st["box"]) if st.get("box") else ""}
    {dive_say(st["say"], pose)}
  </div>
</div>
<div style="position:absolute;left:72px;right:72px;bottom:54px;font-size:23px;line-height:1.35;color:{LEDGER_SRC};">자료 · {esc(st["source"])}</div>""", d)


def dive_verdict(d, vd):
    """H의 판정 — 머니그라피 마지막 장(결론 + 진행자 얼굴). ' — ' 뒤 결론에 형광 마커, 오른쪽 아래 큰 H, 맨 아래 '다음 편' 예고.
    오늘 챙길 것(todo_card_from~)이 있으면 판정 아래에 체크리스트(노트 카드 대신 이 장이 H 의 마지막 말이라)."""
    text = str(vd["text"])
    h, sep, tail = text.partition(" — ")
    body = (f"{mk(h)} — <span style=\"background:linear-gradient(180deg,transparent 58%,{ACC_FILL} 58%);font-weight:800;color:{TEXT};\">{mk(tail)}</span>"
            if sep else mk(text))
    todo = [x for x in d.get("todo") or [] if str(x).strip()][:3] if _on(d, "todo_card_from") else []
    checks = "".join(
        f'<div style="display:flex;gap:16px;align-items:flex-start;margin-top:{0 if i == 0 else 14}px;">'
        f'<div style="flex:none;margin-top:4px;width:32px;height:32px;border:3px solid {TEXT};border-radius:8px;background:#FFFFFF;"></div>'
        f'<div class="bal" style="font-weight:600;font-size:{fs(32)};line-height:1.4;color:{TEXT};">{mk(x)}</div></div>'
        for i, x in enumerate(todo))
    todo_box = (f'<div style="flex:none;margin-top:34px;padding:26px 30px;border-radius:22px;background:{LEDGER_BOX};">'
                f'<div style="font-weight:800;font-size:{fs(27)};line-height:1;margin-bottom:20px;color:{ACC_INK};">오늘 챙길 것 · 저장해 두고 체크</div>'
                f'{checks}</div>') if todo else ""
    s = d.get("series") or {}
    nxt = (f'다음 편 · 다음 주 {WEEKDAY_FULL[d["weekday"]]} 「{s["name"]}」 #{int(s["no"]) + 1}'
           if s.get("name") and str(s.get("no", "")).isdigit() else "")
    size = 250 if todo else 420
    return _ledger(f"""
<div class="body" style="padding:130px 80px {150 if nxt else 110}px;justify-content:center;">
  <div style="flex:none;display:flex;align-items:center;gap:16px;font-weight:800;font-size:34px;color:{TEXT};">
    <div style="width:26px;height:26px;background:{ACC};"></div>H의 판정</div>
  <div style="flex:none;margin-top:30px;font-weight:900;font-size:140px;line-height:.7;height:64px;color:{ACC_FILL};">“</div>
  <div class="bal" style="flex:none;font-weight:700;font-size:{fs(58 if todo else 70)};line-height:1.45;letter-spacing:-1.5px;color:{TEXT};">{body}</div>
  {todo_box}
  <div style="flex:none;display:flex;align-items:flex-end;justify-content:space-between;margin-top:{20 if todo else 26}px;">
    <div style="padding-bottom:{30 if todo else 60}px;font-weight:600;font-size:30px;color:{SUB};">— 에디터 H</div>
    {mascot_img(vd.get("pose") or "point", size, "margin:0 -24px -24px 0;")}
  </div>
</div>
{f'<div style="position:absolute;left:80px;right:80px;bottom:58px;padding-top:22px;border-top:3px dashed {LEDGER_EDGE};font-weight:700;font-size:28px;line-height:1.3;color:{ACC_INK};">{esc(nxt)} →</div>' if nxt else ""}""", d)


def dive_cards(d):
    """(카드 목록, 이름 목록) — 딥다이브 날: 표지(이름표) → H PICK → 질문 장 3~5 → H의 판정 → 5가지 한눈에 → 마무리(최대 10장).
    'pick'·'summary'·'cta' 이름은 그대로라 스토리 카드 화면(story_frames.ROLES)·카드 릴스(make_reel.REEL_PARTS)가 같은 장을 고른다."""
    dv, issues = d["cards"]["dive"], d["card_issues"]
    steps = dv["steps"]
    out = ([cover(d, foot="밀어서 숫자로 읽기 →", tag=dv.get("by") or DIVE_BY), issue_card(issues[0], 1, d["date"])]
           + [dive_step(d, st, n) for n, st in enumerate(steps, 1)]
           + [dive_verdict(d, dv["verdict"]), summary(d), cta_follow(d) if follow_on(d) else cta(d)])
    return out, ["cover", "pick"] + [f"dive{n}" for n in range(1, len(steps) + 1)] + ["verdict", "summary", "cta"]


CARD_NAMES = ["cover", "summary", "issue1", "issue2", "issue3", "issue4", "issue5", "issue6", "observation", "cta"]
CARD_NAMES_2 = ["cover", "summary", "pick", "deep", "issue2", "issue3", "issue4", "issue5", "note", "cta"]
# 2026-10-06~ (성장 검토 실험 2): 두 번째 장에 가장 센 숫자(H PICK) — 2장까지 넘긴 사람은 대개 끝까지 본다.
# 요약(오늘의 5가지)은 심층 뒤로 옮겨 '나머지 4가지' 예고 역할을 한다.
PICK_FIRST_FROM = "2026-10-06"
CARD_NAMES_2B = ["cover", "pick", "deep", "summary", "issue2", "issue3", "issue4", "issue5", "note", "cta"]


def height_css(date):
    """카드 세로 길이 CSS — 3:4 날(card_ratio_from~)이면 .card 를 1440px 로. 4:5 날은 빈 문자열(CSS 의 1350 그대로)."""
    h = card_height(date)
    return f".card{{height:{h}px;}}" if h != H else ""


def build(d, font_css):
    """(html 문자열, 파일명 목록)을 돌려준다. 카드 순서 = 파일명 순서."""
    issues = d["card_issues"]
    extra_css = ""
    if plain_on(d):
        from . import plain_cards   # 12/24~ '사진과 글' 양식(운영자 12/23 'AI스러운 디자인')
        cards, names = plain_cards.build(d)
        extra_css = V5_CSS + plain_cards.PLAIN_CSS
    elif cards_v5(d):
        # 12/02~ 형식 3: 캐릭터 없는 카드 v5 9장(CARDS_V5_FROM 설명)
        cards, names = build_v5(d)
        extra_css = V5_CSS
    elif dive_on(d) and d["date"] >= PICK_FIRST_FROM:
        cards, names = dive_cards(d)
    elif d.get("format") == 2 and cards_v4(d["date"]) and not d.get("rewind"):
        # 11/25~: 2번째 '5가지 한눈에' · H PICK 2장 · 소식 장은 3D 아이콘 장면 + 숫자·제목·답만(CARDS_V4_FROM 설명)
        cards = ([cover(d), summary_v4(d), issue_card_v4(issues[0], 1, d["date"]), deep_card_v4(d)]
                 + [issue_card_v4(it, i, d["date"]) for i, it in enumerate(issues[1:], 2)]
                 + [cta_follow(d) if follow_on(d) else cta(d)])
        names = CARD_NAMES_4
    elif d.get("format") == 2 and cards_v3(d["date"]) and not d.get("rewind"):
        # 11/19~: 저장할 장(체크리스트)을 4번째로 당기고, '5가지 한눈에'는 마무리 앞에서 다시 훑는 장으로(CARDS_V3_FROM 설명)
        cards = ([cover(d), issue_card(issues[0], 1, d["date"]), deep_card(d), note_card(d)]
                 + [issue_card_v3(it, i, d["date"]) for i, it in enumerate(issues[1:], 2)]
                 + [summary(d), cta_follow(d) if follow_on(d) else cta(d)])
        names = CARD_NAMES_3
    elif d.get("format") == 2 and d["date"] >= PICK_FIRST_FROM and not d.get("rewind"):
        cards = ([cover(d), issue_card(issues[0], 1, d["date"]), deep_card(d), summary(d)]
                 + [issue_card(it, i, d["date"]) for i, it in enumerate(issues[1:], 2)] + [note_card(d), cta_follow(d) if follow_on(d) else cta(d)])
        names = CARD_NAMES_2B
    elif d.get("format") == 2:
        cards = ([cover(d), summary(d), issue_card(issues[0], 1), deep_card(d)]
                 + [issue_card(it, i) for i, it in enumerate(issues[1:], 2)] + [note_card(d), cta(d)])
        names = CARD_NAMES_2
    else:
        cards = [cover(d), summary(d)] + [issue_card(it, i) for i, it in enumerate(issues, 1)] + [observation(d), cta(d)]
        names = CARD_NAMES
    sections = cards
    files = [f"{i:02d}_edit_h_{d['date']}_{name}.png" for i, name in enumerate(names, 1)]
    page = f"""<!DOCTYPE html><html lang="ko"><head><meta charset="UTF-8">
<style>{font_css}
{CSS}
{height_css(d["date"])}
{extra_css}</style></head><body>
{''.join(sections)}
</body></html>"""
    return page, files


# ── 카드 v5(형식 3, 2026-12-02 호~) ─────────────────────────────────────────────────────────────────────────────
# 운영자 12/01 '카드뉴스는 캐릭터 들어가니까 유치한 것 같아' + 레퍼런스(매일일보·머니그라피·캐릿) → 캐러셀에서 H 캐릭터를 뺀다.
# 시안 비교 뒤(automation/reviews/2026-12-01-redesign — v7 표지 A-1·소식 A-2/B-2) 9장:
#   01 표지 D-1(사진 가득 + 가운데 두 줄 띠 제목) → 02 오늘의 10가지(검정 목록, 01 PICK 주황) → 03 H PICK(D-2) → 04 심층(검정: 요점 + 숫자/그래프)
#   → 05~08 소식 02~05(D-2: 사진 가득 + 왼쪽 띠 제목 + 큰 숫자 + 요점 2~3줄 + 결론 한 문장) → 09 마무리(워드마크·내일 예고·프로필 링크).
# 운영자 12/01 오후 '그냥 D안이 좋을 것 같다'(mockups/d_cover·d_story — A-1·A-2·B-2·듀오톤은 쓰지 않음), 고정 이름표('왜 중요해?' 등)도 빼고 결론은 주황 줄 + 굵은 글.
# 카드 HTML 에 마스코트 이미지(assets/mascot)를 넣지 않는다(selftest 가 본다). '저장' 권유 문구도 쓰지 않는다.
CARDS_V5_FROM = "2026-12-02"   # 운영자 12/02 0시 "오늘부터 적용해 줘"
CARD_NAMES_5 = ["cover", "today", "pick", "deep", "issue2", "issue3", "issue4", "issue5", "follow"]
V5_M, V5_SUB, V5_GRAY = 64, "#8C877D", "#6B665E"
V5_CSS = """
.v5{letter-spacing:-0.035em;}
.v5 .a{position:absolute;}
.v5 .bar{display:inline-block;padding:6px 22px 10px;line-height:1.12;font-weight:900;margin-top:10px;letter-spacing:-0.045em;}
.v5 .credit{font-weight:500;letter-spacing:0;}
"""


def cards_v5(d):
    """카드 v5 날인가 — 형식 3 정규 호(content.prepare 가 format3 을 켠다)."""
    return bool(d.get("format3")) and str(d.get("date", ""))[:10] >= CARDS_V5_FROM


def _units(text):
    """한 줄 글자 폭(글자 크기 1 기준 대략) — 한글 0.95, 숫자·영문 0.6, 공백·문장부호 0.32."""
    n = 0.0
    for ch in str(text):
        n += (0.95 if re.match(r"[가-힣]", ch) else 0.62 if ch.isdigit() else 0.9 if ch in "%~" else 0.66 if ch.isupper()
              else 0.55 if ch.isalpha() else 0.32 if ch in " ,.·'\"!?()" else 0.8)
    return max(n, 1)


def _fit(text, max_px, width, min_px=24):
    return max(min_px, min(max_px, int(width / _units(text))))


def _v5_date(d):
    from .common import WEEKDAYS_EN
    day = str(d["date"])[:10]
    return f"No.{int(d['vol'])} · {day.replace('-', '.')} {WEEKDAYS_EN[parse_date(day).weekday()]}"


def _v5_masthead(d, page, color="#FFFFFF", rule="rgba(255,255,255,.45)", pcolor=None):
    dot = ACC if color != "#FFFFFF" else "#FFFFFF"
    return (f'<div class="a" style="left:{V5_M}px;right:{V5_M}px;top:52px;display:flex;justify-content:space-between;align-items:baseline;color:{color};z-index:3;">'
            f'<span style="font-weight:900;font-size:40px;letter-spacing:-0.01em;">EDIT H<span style="color:{dot};">.</span></span>'
            f'<span style="font-weight:700;font-size:26px;letter-spacing:0.02em;">{esc(_v5_date(d))}</span></div>'
            f'<div class="a" style="left:{V5_M}px;right:{V5_M}px;top:112px;height:2px;background:{rule};z-index:3;"></div>'
            f'<div class="a" style="right:{V5_M}px;bottom:52px;font-weight:700;font-size:26px;color:{pcolor or color};opacity:.8;letter-spacing:0.04em;z-index:3;">'
            f'{page:02d}/{len(CARD_NAMES_5):02d}</div>')


def _v5_kicker(text, color="#FFFFFF", dot=ACC, size=30):
    return (f'<div style="font-weight:800;font-size:{fs(size)};line-height:1.2;letter-spacing:0.04em;color:{color};">'
            f'<span style="display:inline-block;width:16px;height:16px;border-radius:50%;background:{dot};margin-right:12px;vertical-align:3px;"></span>'
            f'{esc(text)}</div>')


def _lines(text):
    """'첫 줄,\\n==둘째 줄==' → ['첫 줄,', '둘째 줄'] (마크 없이)."""
    raw = str(text or "").replace("**", "")
    rows = [re.sub(r"==", "", ln).strip() for ln in raw.split("\n") if ln.strip()]
    return rows or [""]


def _v5_bars(text, styles, max_px, width=952):
    """띠 제목 — 줄마다 띠. styles = [(배경, 글자색), ...] 줄 순서대로(모자라면 마지막 것)."""
    rows = _lines(text)
    size = min(_fit(r, max_px, width - 50, 48) for r in rows)
    out = []
    for i, r in enumerate(rows):
        bg, fg = styles[min(i, len(styles) - 1)] if len(rows) > 1 else styles[-1]
        out.append(f'<span class="bar" style="background:{bg};color:{fg};font-size:{fs(size)};">{esc(r)}</span>')
    return "<br>".join(out)


def _v5_marked(text, max_px, width=952, color=INK, mark=None, dark=False):
    """형광펜·강조 제목(B-2·심층) — ==둘째 줄== 은 형광펜(종이) 또는 주황 글자(검정 바탕)."""
    rows = _lines(text)
    size = min(_fit(r, max_px, width, 48) for r in rows)
    marked = re.findall(r"==(.+?)==", str(text or ""))
    html_rows = []
    for i, r in enumerate(rows):
        hit = any(m.strip() and m.strip() in r for m in marked) or (not marked and i == len(rows) - 1 and len(rows) > 1)
        if hit and dark:
            html_rows.append(f'<span style="color:{ACC};">{esc(r)}</span>')
        elif hit:
            html_rows.append(f'<span style="background:linear-gradient(180deg,transparent 60%,{mark or ACC + "5C"} 60%);">{esc(r)}</span>')
        else:
            html_rows.append(esc(r))
    return (f'<div style="font-weight:900;font-size:{fs(size)};line-height:1.1;letter-spacing:-0.05em;color:{color};">'
            + "<br>".join(html_rows) + "</div>")


def _v5_photo(path, focus=None, extra=""):
    """사진 칸 — 제 색 그대로(운영자 12/01 D 시안은 원색 사진, 듀오톤 쓰지 않음)."""
    return f'<div class="a" style="inset:0;background:url(\'{_photo_uri(path)}\') {focus or "center"}/cover no-repeat;{extra}"></div>'


def _story(d, it):
    return next((x for x in d.get("all_items") or [] if int(x["no"]) == int(it["no"])), None)


def _v5_sources(d, it):
    """'출처 · 고용노동부 · 연합뉴스 11.30' — 이름의 '보도자료'·괄호는 줄여 한 줄에 들게."""
    story = _story(d, it) or {}
    names, used = [], []
    for s in story.get("sources") or []:
        n = str(s.get("name") or "").strip()
        m = re.search(r"\(([^)]+)\)", n)
        n = (m.group(1) if m and ("정책브리핑" in n or "보도자료" in n) else re.sub(r"\s*\([^)]*\)", "", n))
        n = re.sub(r"\s*(보도자료|공식 발표|뉴스룸)$", "", n).strip()
        if n and n not in names:
            names.append(n)
        if n in names[:3]:
            used.append(s)
    date = ((story.get("sources") or [{}])[-1] or {}).get("date", "")
    if str(d["date"])[:10] >= SENSE_FROM:   # 보이는 매체의 날짜만 — 12/23 심층 장은 11.05 기사 셋 옆에 넷째 매체의 12.22 를 붙였다
        date = latest_source_date(used, d["date"])
    return "출처 · " + " · ".join(names[:3]) + (f" {date}" if date else "")


def _v5_why(d, it):
    """('todo', 할 일) 또는 ('insight', 결론 한 문장) — 이름표 없이 나간다(운영자 12/01 '그래서 나는?·왜 중요해? 이것도 짜치지 않아?')."""
    story = _story(d, it) or {}
    tk = it.get("takeaway") or story.get("takeaway")
    if tk:
        return "todo", str(tk)
    return "insight", str(it.get("insight") or story.get("insight") or "")


def _v5_hero(it):
    """(큰 숫자, 설명, 둘째 상자 (값, 설명) 또는 None)."""
    cmp = it.get("compare")
    if cmp:
        return cmp["to"]["value"], cmp["to"].get("label", ""), (cmp["from"]["value"], cmp["from"].get("label", ""))
    val = str(it.get("number") or "")
    second = next(((m["value"], m["label"]) for m in it.get("metrics") or [] if m.get("value") and m["value"] != val), None)
    return val, it.get("number_label") or "", second


def _credit(text, color="rgba(255,255,255,.75)", style=""):
    # 운영자 12/23 '하단에 이미지생성ai 제외해줘' — AI 장면 출처 줄('이미지 = AI 생성(…)')은 카드에 찍지 않는다.
    # 원고의 credit 은 사진 검사(build_issue.higgsfield_photo_problem)가 쓰므로 지우지 않고 여기서만 감춘다.
    if not text or "AI 생성" in str(text):
        return ""
    return (f'<div class="a credit" style="font-size:18px;line-height:1.2;color:{color};text-shadow:0 1px 3px rgba(0,0,0,.35);z-index:3;{style}">'
            f'{(plain(text))}</div>')


COVER_TARGET_FROM = "2026-12-04"   # 운영자 12/03 공유 자료(hannnalap '인스타 치트키 3대장' ① 훅 = 타겟 + 고민·상황) — 표지 제목 위 한 줄


def _cover_target(d, cov):
    """표지 훅의 '누구 이야기인지' 한 줄(cards.cover.target, 예 '주담대 있는 직장인이라면') — 알고리즘이 카드 글자로도 타겟을 읽는다."""
    t = plain(str(cov.get("target") or "")).strip()
    if not t or str(d.get("date", ""))[:10] < COVER_TARGET_FROM:
        return ""
    return (f'<div style="margin-bottom:22px;font-weight:800;font-size:{fs(40)};line-height:1.3;color:#FFFFFF;text-shadow:0 2px 10px rgba(0,0,0,.6);">'
            f'<span style="color:{ACC};">●</span> {esc(t)}</div>')


def _v5_cover_shade(d):
    """표지 그늘 — PHOTO_TONE_FROM 호부터 사진 가운데는 걷고 위(머리말)·아래(띠 제목) 글씨 뒤에만(시안 2026-12-04-photo-tone)."""
    if str(d.get("date", ""))[:10] < PHOTO_TONE_FROM:
        return "linear-gradient(180deg,rgba(13,12,10,.55) 0%,rgba(13,12,10,.15) 28%,rgba(13,12,10,.3) 52%,rgba(13,12,10,.88) 100%)"
    return "linear-gradient(180deg,rgba(13,12,10,.5) 0%,rgba(13,12,10,0) 18%,rgba(13,12,10,0) 46%,rgba(13,12,10,.55) 66%,rgba(13,12,10,.9) 100%)"


def v5_cover(d):
    """01 표지 D-1 — 사진 가득(제 색) + 위·아래 그늘 + 가운데 'EDIT H.'·날짜 + 가운데 두 줄 띠 제목 + 한 줄 설명."""
    cov = d["cards"]["cover"]
    first = d["card_issues"][0]
    date = parse_date(str(d["date"])[:10])
    sub = plain(str(cov.get("sub") or first.get("body") or ""))
    rows = _lines(cov.get("title") or d.get("hero_title"))
    marked = re.findall(r"==(.+?)==", str(cov.get("title") or d.get("hero_title") or ""))
    size = min(_fit(r, 92, 900, 56) for r in rows)
    bars = []
    for i, r in enumerate(rows):
        first_row = i == 0 and len(rows) > 1
        txt = esc(r)
        for m in marked:   # 둘째 줄의 ==강조== 는 주황 글자(시안 d_cover)
            if not first_row and m.strip() and esc(m.strip()) in txt:
                txt = txt.replace(esc(m.strip()), f'<span style="color:{ACC};">{esc(m.strip())}</span>', 1)
        bg, fg = (INK, "#FFFFFF") if first_row else ("#FFFFFF", INK)
        bars.append(f'<span class="bar" style="background:{bg};color:{fg};font-size:{fs(size)};">{txt}</span>')
    head = f"{d['series']['label']} · 오늘의 10가지" if d.get("series") else f"{date.month}월 {date.day}일 {WEEKDAY_FULL.get(d['weekday'], d['weekday'])} · 오늘의 10가지"
    return f"""<section class="card v5" style="background:{INK};">
{_v5_photo(cov["photo"], cov.get("focus"), photo_tone_filter(cov["photo"], d["date"]))}
<div class="a" style="inset:0;background:{_v5_cover_shade(d)};"></div>
<div class="a" style="left:0;right:0;top:56px;text-align:center;font-weight:900;font-size:40px;color:#FFFFFF;z-index:3;">EDIT H<span style="color:{ACC};">.</span></div>
<div class="a" style="left:0;right:0;top:112px;text-align:center;font-weight:700;font-size:28px;color:rgba(255,255,255,.88);z-index:3;">{esc(head)}</div>
<div class="body" style="justify-content:flex-end;align-items:center;text-align:center;padding:0 60px 170px;z-index:2;">
  {_cover_target(d, cov)}<div>{"<br>".join(bars)}</div>
  <div class="bal" style="margin-top:30px;font-weight:700;font-size:{fs(36)};line-height:1.42;color:#FFFFFF;text-shadow:0 2px 8px rgba(0,0,0,.5);">{sub}</div>
</div>
<div class="a" style="left:0;right:0;bottom:62px;text-align:center;font-weight:800;font-size:32px;color:#FFFFFF;z-index:3;">넘겨서 10가지 보기 →</div>
{_credit(cov.get("credit"), style=f"right:{V5_M}px;bottom:22px;text-align:right;")}
</section>"""


def v5_today(d):
    """02 오늘의 10가지 — 검정 바탕 목록(번호·꼬리표·한 줄), 01 PICK 은 주황."""
    rows = []
    for r in d.get("today10") or []:
        pick = r["pick"]
        tag = "PICK" if pick else r["tag"]
        rows.append(
            f'<div style="display:grid;grid-template-columns:84px 196px 1fr;align-items:center;height:{fs(90)};border-bottom:1px solid rgba(255,255,255,.14);">'
            f'<div style="font-weight:900;font-size:{fs(46)};color:{ACC if pick else "rgba(255,255,255,.35)"};letter-spacing:-0.03em;font-variant-numeric:tabular-nums;">{r["no"]}</div>'
            f'<div style="font-weight:700;font-size:{fs(_fit(tag, 26, 186, 20))};color:{ACC if pick else "rgba(255,255,255,.6)"};letter-spacing:0.01em;white-space:nowrap;">{esc(tag)}</div>'
            f'<div style="font-weight:{800 if pick else 600};font-size:{fs(_fit(r["title"], 38 if pick else 35, 660, 24))};color:#FFFFFF;white-space:nowrap;">{esc(r["title"])}</div></div>')
    date = parse_date(str(d["date"])[:10])
    return f"""<section class="card v5" style="background:{INK};">
{_v5_masthead(d, 2)}
<div class="body" style="padding:160px {V5_M}px 110px;">
  {_v5_kicker("TODAY'S 10")}
  <div style="margin-top:18px;font-weight:900;font-size:{fs(100)};line-height:1;letter-spacing:-0.05em;color:#FFFFFF;">오늘의 <span style="color:{ACC};">10</span>가지</div>
  <div style="margin-top:20px;font-weight:600;font-size:{fs(30)};color:rgba(255,255,255,.6);">{date.month}월 {date.day}일 {d["weekday"]}요일 · 하나씩 넘겨 보세요</div>
  <div style="margin-top:{fs(34)};border-top:2px solid rgba(255,255,255,.45);">{"".join(rows)}</div>
</div>
</section>"""


def _v5_points(it):
    """요점 2~3줄 — cards.issues[].points, 없으면 body 를 문장으로 나눈다."""
    pts = it.get("points")
    if pts:
        return [str(p) for p in pts]
    return [s for s in re.split(r"(?<=[.!?])\s+", plain(str(it.get("body") or "")).strip()) if s.strip()][:3]


def _v5_end(d, it, size=34):
    """결론 한 문장(insight) — 이름표 없이 주황 짧은 줄 + 굵은 흰 글자. 할 일이 있는 장은 '날짜 — 할 일' 한 줄."""
    kind, text = _v5_why(d, it)
    if not text:
        return ""
    if kind == "todo":
        return (f'<div style="border:3px solid #FFFFFF;padding:16px 22px;font-weight:800;font-size:{fs(size - 2)};line-height:1.45;color:#FFFFFF;">'
                f'<span style="color:{ACC};">→</span> {plain(text)}</div>')
    return (f'<div style="width:64px;height:6px;background:{ACC};"></div>'
            f'<div class="bal" style="margin-top:16px;font-weight:800;font-size:{fs(size)};line-height:1.45;color:#FFFFFF;">{plain(text)}</div>')


def v5_d2(d, it, page, tag=None):
    """H PICK·소식 D-2 — 사진 가득(제 색) + 위·아래 그늘 + 오른쪽 위 꼬리표 상자 + 왼쪽 띠 제목 + 큰 숫자·설명(있으면) + 요점 2~3줄 + 결론 한 문장 + 출처."""
    val, label, _ = _v5_hero(it)
    pts = "".join(f'<div style="margin-top:{fs(8)};font-weight:700;font-size:{fs(34)};line-height:1.45;color:#FFFFFF;">· {plain(p)}</div>'
                  for p in _v5_points(it))
    num = (f'<div style="margin-top:{fs(26)};display:flex;align-items:flex-end;gap:24px;">'
           f'<div style="flex:none;font-weight:900;font-size:{fs(_fit(val, 104, 520, 64))};color:{ACC};letter-spacing:-0.05em;line-height:.9;white-space:nowrap;">{esc(val)}</div>'
           f'<div class="bal" style="font-weight:700;font-size:{fs(30)};line-height:1.3;color:rgba(255,255,255,.9);">{plain(label)}</div></div>') if val else ""
    return f"""<section class="card v5" style="background:{INK};">
{_v5_photo(it["photo"], it.get("focus"))}
<div class="a" style="inset:0;background:linear-gradient(180deg,rgba(13,12,10,.5) 0%,rgba(13,12,10,0) 22%,rgba(13,12,10,.25) 40%,rgba(13,12,10,.9) 66%,rgba(13,12,10,.94) 100%);"></div>
<div class="a" style="left:{V5_M}px;top:56px;font-weight:900;font-size:40px;color:#FFFFFF;z-index:3;">EDIT H<span style="color:{ACC};">.</span></div>
<div class="a" style="right:{V5_M}px;top:56px;background:{ACC};color:#FFFFFF;font-weight:800;font-size:30px;padding:8px 18px;z-index:3;">{esc(tag or f"{int(it['no']):02d} · {it['tag']}")}</div>
<div class="a" style="right:{V5_M}px;bottom:52px;font-weight:700;font-size:26px;color:rgba(255,255,255,.75);letter-spacing:0.04em;z-index:3;">{page:02d}/{len(CARD_NAMES_5):02d}</div>
<div class="body" style="justify-content:flex-end;padding:0 {V5_M}px 120px;z-index:2;">
  <div>{_v5_bars(it["headline"], [("#FFFFFF", INK), (ACC, "#FFFFFF")], 80)}</div>
  {num}
  <div style="margin-top:{fs(26)};">{pts}</div>
  <div style="margin-top:{fs(34)};">{_v5_end(d, it)}</div>
</div>
<div class="a" style="left:{V5_M}px;bottom:52px;font-weight:600;font-size:24px;color:rgba(255,255,255,.7);z-index:3;">{esc(_v5_sources(d, it))}</div>
{_credit(it.get("credit"), style=f"right:{V5_M}px;bottom:24px;text-align:right;")}
</section>"""


def v5_chart(ch):
    """0부터 그린 가로 막대(검정 바탕) — 가장 큰 값이 한 줄을 다 쓴다. highlight 줄은 주황."""
    pts = ch["points"]
    top = max(float(p["value"]) for p in pts) or 1
    hi = ch.get("highlight")
    rows = []
    for i, p in enumerate(pts):
        strong = i == hi if hi is not None else i == 0
        txt = p.get("text") or format(p["value"], ",g")
        rows.append(
            f'<div style="margin-top:{fs(22)};"><div style="display:flex;justify-content:space-between;align-items:baseline;">'
            f'<span style="font-weight:{800 if strong else 600};font-size:{fs(30)};color:{"#FFFFFF" if strong else "rgba(255,255,255,.75)"};">{esc(p["label"])}</span>'
            f'<span style="font-weight:900;font-size:{fs(44 if strong else 36)};color:{ACC if strong else "#FFFFFF"};font-variant-numeric:tabular-nums;">{esc(txt)}</span></div>'
            f'<div style="height:{fs(26 if strong else 20)};margin-top:10px;background:rgba(255,255,255,.10);">'
            f'<div style="height:100%;width:{float(p["value"]) / top * 100:.1f}%;background:{ACC if strong else "#E9E4DA"};"></div></div></div>')
    return (f'<div style="font-weight:700;font-size:{fs(28)};color:rgba(255,255,255,.6);">{(plain(ch["title"]))}</div>{"".join(rows)}'
            f'<div style="margin-top:10px;font-weight:600;font-size:22px;color:rgba(255,255,255,.45);">0부터 그린 막대 · 자료 {(plain(ch.get("source") or ""))}</div>')


DEEP_PLAIN_FROM = "2026-12-20"   # 운영자 12/19 No.176 4/9 '하단에 AI스러운 디자인' → 다음 호부터: '앞으로' 상자·세로줄 없이 한 문장,
                                 # 숫자 3칸 대신 가장 센 숫자 하나만 크게, 요점의 긴 줄표(—) 없이 두 줄. 지난 호는 그대로(기록)
_DASH = re.compile(r"\s*[—–]\s*")


def _deep_plain(d):
    return str(d.get("date", ""))[:10] >= DEEP_PLAIN_FROM


def _deep_point_html(p):
    """12/20 호~ 요점 'A — B' 를 줄표 없이 — A 는 위에 작은 회색 한 줄, B 는 아래 본문. 줄표가 없으면 그대로 한 줄."""
    parts = [x.strip() for x in _DASH.split(plain(str(p)), maxsplit=1) if x.strip()]
    if len(parts) < 2:
        return f'<span style="font-weight:700;font-size:{fs(40)};line-height:1.42;color:#FFFFFF;">{plain(str(p))}</span>'
    return (f'<span style="display:block;"><span style="display:block;font-weight:700;font-size:{fs(28)};line-height:1.3;color:rgba(255,255,255,.6);">{parts[0]}</span>'
            f'<span style="display:block;margin-top:6px;font-weight:700;font-size:{fs(40)};line-height:1.42;color:#FFFFFF;">{parts[1]}</span></span>')


def _num_key(v):
    return re.sub(r"[\s,]", "", str(v or ""))


def deep_lead_number(d):
    """12/20 호~ 심층 장의 숫자 하나 — 바로 앞 H PICK 장(3장)에 크게 나온 숫자는 건너뛰고 첫 번째. 없으면 None."""
    nums = [n for n in (d.get("big_issue") or {}).get("numbers") or [] if str(n.get("value") or "").strip()]
    if not nums:
        return None
    shown = _num_key(_v5_hero(d["card_issues"][0])[0]) if d.get("card_issues") else ""
    return next((n for n in nums if _num_key(n["value"]) != shown), nums[0])


DEEP_NEXT_FROM = "2026-12-05"   # 12/04 14:10 화면 점검 — 12/03·04 심층 장 아래 약 30% 빈칸(장부 #5) → '앞으로' 한 줄


def _v5_next_text(d):
    """'앞으로' 줄에 실제로 보이는 문장 — big_issue.next 첫 문장, 괄호 출처 뺌(없거나 90자 넘으면 빈 문자열)."""
    nxt = plain(str((d.get("big_issue") or {}).get("next") or "")).strip()
    nxt = re.sub(r"\s*\([^()]*\)", "", nxt)
    nxt = (re.split(r"(?<=[.!?])\s+", nxt) or [""])[0].strip()
    return "" if len(nxt) > 90 else nxt


def _v5_next(d):
    """심층 장 맨 아래 '앞으로' 한 줄 — big_issue.next 첫 문장에서 괄호 출처를 뺀 것(없거나 너무 길면 빈 문자열)."""
    if str(d.get("date", ""))[:10] < DEEP_NEXT_FROM:
        return ""
    nxt = _v5_next_text(d)
    if not nxt:
        return ""
    if _deep_plain(d):   # 12/20 호~ 상자·세로줄 없이 한 문장(운영자 12/19 'AI스러운 디자인')
        return (f'<div class="bal" style="margin-top:{fs(56)};font-weight:700;font-size:{fs(34)};line-height:1.5;color:rgba(255,255,255,.88);">'
                f'<span style="font-weight:900;color:{ACC};">앞으로</span> {nxt}</div>')
    return (f'<div style="margin-top:{fs(56)};background:rgba(255,255,255,.08);border-left:6px solid {ACC};padding:{fs(22)} {fs(26)};">'
            f'<div style="font-weight:800;font-size:{fs(28)};color:{ACC};">앞으로</div>'
            f'<div class="bal" style="margin-top:8px;font-weight:700;font-size:{fs(32)};line-height:1.45;color:#FFFFFF;">{nxt}</div></div>')


DEEP_NEXT_DEDUPE_FROM = "2026-12-06"   # 12/05 14:10 화면 점검 — 12/05 호 요점 03 '다음 주 — 美 물가·금리 회의(FOMC)'를 바로 아래 '앞으로' 줄이 되풀이(장부 #5)
_NEXT_STOP = {"있어요", "있다는", "있대요", "있어", "AI", "AI가", "AI의", "나와요", "전망이에요", "이어질"}
_NEXT_LABELS = ("앞으로", "숙제", "다음", "전망", "관건")


def deep_points_without_next(d, points):
    """'앞으로' 줄과 같은 말을 하는 요점 하나를 뺀다(12/06 호~) — 그 줄이 더 자세하니 요점 쪽을 뺀다.
    요점 낱말(2자 이상) 중 '앞으로' 원문에도 있는 것이 3개 이상이거나, 꼬리표가 앞으로·숙제·다음…이고 2개 이상이면 겹침.
    요점이 2개 아래로 줄면 빼지 않는다."""
    if str(d.get("date", ""))[:10] < DEEP_NEXT_DEDUPE_FROM or len(points) < 3:
        return points
    nxt = _v5_next_text(d)   # 화면에 보이는 문장과만 비교(뒷문장과 겹친다고 빼면 정보가 사라진다 — PR #248 리뷰)
    if not nxt:
        return points
    best, best_score = None, 0
    for i, p in enumerate(points):
        text = plain(str(p))
        hits = {t for t in re.findall(r"[가-힣A-Za-z0-9]{2,}", text) if t not in _NEXT_STOP and t in nxt}
        label = text.split("—")[0].strip()
        score = len(hits)
        if (score >= 3 or (score >= 2 and label.startswith(_NEXT_LABELS))) and score > best_score:
            best, best_score = i, score
    return points if best is None else [p for i, p in enumerate(points) if i != best]


def v5_deep(d):
    """04 심층 — 검정 바탕: 꼬리표 + 강조 제목 + 요점(번호) + 그래프(있으면) 또는 숫자 상자 + 출처."""
    deep, big = d["cards"]["deep"], d["big_issue"]
    plain_ = _deep_plain(d)
    nxt_html = "" if deep.get("chart") else _v5_next(d)
    points = deep_points_without_next(d, list(deep["points"])) if nxt_html else deep["points"]
    pts = "".join(
        f'<div style="display:flex;gap:22px;align-items:baseline;padding:{fs(26)} 0;border-bottom:1px solid rgba(255,255,255,.14);">'
        f'<span style="flex:none;font-weight:900;font-size:{fs(40)};color:{ACC};font-variant-numeric:tabular-nums;">{i:02d}</span>'
        + (_deep_point_html(p) if plain_ else f'<span style="font-weight:700;font-size:{fs(40)};line-height:1.42;color:#FFFFFF;">{(plain(p))}</span>')
        + '</div>'
        for i, p in enumerate(points, 1))
    lead = deep_lead_number(d) if plain_ and not deep.get("chart") else None
    if deep.get("chart"):
        lower = v5_chart(deep["chart"])
    elif lead:   # 12/20 호~ 가장 센 숫자 하나만 크게(위 가는 선·세 칸 없이)
        lower = (f'<div style="display:flex;align-items:flex-end;gap:28px;">'
                 f'<div style="flex:none;font-weight:900;font-size:{fs(_fit(lead["value"], 150, 560, 80))};color:{ACC};letter-spacing:-0.05em;line-height:.9;white-space:nowrap;">{esc(lead["value"])}</div>'
                 f'<div class="bal" style="font-weight:700;font-size:{fs(32)};line-height:1.35;color:rgba(255,255,255,.85);">{plain(lead["label"])}</div></div>')
    else:
        nums = big.get("numbers") or []
        # 세 칸 숫자를 같은 크기로(12/02 첫 호 — '1000P' 만 커서 들쭉날쭉) — 가장 긴 값에 맞춘다
        num_px = min((_fit(n["value"], 84, 860 // max(len(nums), 1), 40) for n in nums), default=84)
        same = str(d.get("date", ""))[:10] >= "2026-12-03"   # 12/02 호(기록)는 칸마다 따로 맞춘 그대로
        lower = (f'<div style="display:grid;grid-template-columns:repeat({len(nums)},1fr);gap:28px;">' + "".join(
            f'<div style="border-top:3px solid {ACC if i == 0 else "rgba(255,255,255,.35)"};padding-top:20px;min-width:0;">'
            f'<div style="font-weight:900;font-size:{fs(num_px if same else _fit(n["value"], 84, 860 // max(len(nums), 1), 40))};color:#FFFFFF;letter-spacing:-0.04em;white-space:nowrap;">{esc(n["value"])}</div>'
            f'<div style="font-weight:600;font-size:{fs(28)};line-height:1.35;color:rgba(255,255,255,.7);margin-top:10px;">{(plain(n["label"]))}</div></div>'
            for i, n in enumerate(nums)) + "</div>")
    first = d["card_issues"][0]
    kick = f"01 · {deep.get('ask') or '한 걸음 더'}"
    return f"""<section class="card v5" style="background:{INK};">
{_v5_masthead(d, 4)}
<div class="body" style="justify-content:center;padding:150px {V5_M}px 120px;">
  {_v5_kicker(kick)}
  <div style="margin-top:28px;">{_v5_marked(deep["headline"], 100, dark=True, color="#FFFFFF")}</div>
  <div style="margin-top:{fs(44)};border-top:2px solid rgba(255,255,255,.45);">{pts}</div>
  <div style="margin-top:{fs(64)};">{lower}</div>
  {nxt_html}
</div>
<div class="a" style="left:{V5_M}px;bottom:52px;font-weight:600;font-size:24px;color:rgba(255,255,255,.5);">{esc(_v5_sources(d, first))}</div>
</section>"""


def _tomorrow_line(d):
    """내일 예고 — 이번 주 일정(week_ahead)에 내일 줄이 있으면 그것, 아니면 cards.cta.next, 없으면 빈 문자열."""
    import datetime as _dt
    nxt = str((d["cards"].get("cta") or {}).get("next") or "").strip()
    if nxt:
        return nxt
    tmr = parse_date(str(d["date"])[:10]) + _dt.timedelta(days=1)
    for w in d.get("week_ahead") or []:
        if str(w.get("day", "")).startswith(f"{tmr.month}/{tmr.day}("):
            return str(w["text"])
    return ""


def _v5_e36_summary(d):
    """E36 '오늘의 3줄 요약' — 12/24~ [('text', H PICK 제목), ('text', 두 번째 소식), ('text', 세 번째 소식)] 서로 다른 소식 셋.
    12/23 호만 [('num', 오늘의 숫자, 설명), ('text', H PICK 제목, ''), ('text', 두 번째 소식, '')]."""
    it = d["card_issues"][0]
    if str(d["date"])[:10] >= SENSE_FROM:   # 12/23 첫 장은 1줄(큰 숫자)·2줄(H PICK 제목)이 같은 소식이었다 — 12/24~ 서로 다른 소식 셋
        rows = [("text", plain(str(d["big_issue"].get("title") or " ".join(_lines(it.get("headline") or "")))).strip(), "")]
        for r in (d.get("today10") or [])[1:]:
            t = str(r.get("title") or "").strip()
            if t and t not in [x[1] for x in rows]:
                rows.append(("text", t, ""))
            if len(rows) == 3:
                break
        return rows
    val, label, _ = _v5_hero(it)
    val, label = str(val or "").strip(), str(label or "").strip()
    if not val:
        val = plain(str(d["big_issue"].get("short") or d["big_issue"].get("title") or "")).strip()
    rows = [("num", val, label)]
    seen = {val}
    pick = " ".join(_lines(it.get("headline") or "")).strip()
    if pick and pick not in seen:
        rows.append(("text", pick, ""))
        seen.add(pick)
    for r in (d.get("today10") or [])[1:]:
        t = str(r.get("title") or "").strip()
        if t and t not in seen:
            rows.append(("text", t, ""))
            seen.add(t)
        if len(rows) == 3:
            break
    return rows[:3]


def _v5_e36_checklist(d):
    """E36 '이번 주 챙길 것' — 오늘 챙길 것(todo) → 주간 일정(week_ahead) → 소식별 할 일(takeaway) 순, 겹치는 말은 뺀 3줄까지."""
    cand = [str(t) for t in (d.get("todo") or [])]
    for w in d.get("week_ahead") or []:
        day, text = str(w.get("day") or "").strip(), str(w.get("text") or "").strip()
        if text:
            cand.append(f"{day} — {text}" if day else text)
    cand += [str(it.get("takeaway")) for it in (d.get("all_items") or []) if str(it.get("takeaway") or "").strip()]
    out = []
    for t in cand:
        t = " ".join(plain(t).split())
        if not t or any(t == o or t in o or o in t for o in out):
            continue
        out.append(t)
        if len(out) == 3:
            break
    return out


def _v5_e36_follow(d):
    """E36 월·수·금 09 마무리 '저장각' — 오늘의 3줄 요약 + 이번 주 챙길 것 + '다시 보려면 저장' 한 줄.
    2026-12-23~2027-01-05 월·수·금 발행 호만(운영자 12/23 승인, references.md E36). 댓글 질문·팔로우 버튼·프로필 링크는 그대로."""
    q = plain(str((d.get("question") or {}).get("text") or "").replace("\n", " "))
    summary = _v5_e36_summary(d)
    check = _v5_e36_checklist(d)
    rows = ""
    for i, (kind, text, label) in enumerate(summary, 1):
        tail = f' <span style="color:rgba(255,255,255,.8);font-weight:700;">{esc(label)}</span>' if label else ""
        head = f'<span style="color:{ACC};font-weight:900;">{esc(text)}</span>' if kind == "num" else esc(text)
        rows += (f'<div style="display:flex;gap:18px;align-items:baseline;padding:{fs(15)} 0;border-top:1px solid rgba(255,255,255,.18);">'
                 f'<span style="flex:none;font-weight:900;font-size:{fs(28)};line-height:1;color:{ACC};font-variant-numeric:tabular-nums;">{i:02d}</span>'
                 f'<span class="bal" style="font-weight:800;font-size:{fs(34)};line-height:1.38;color:#FFFFFF;">{head}{tail}</span></div>')
    checks = "".join(
        f'<div style="display:flex;gap:14px;align-items:flex-start;margin-top:{fs(12)};">'
        f'<span style="flex:none;width:{fs(28)};height:{fs(28)};border:3px solid {ACC};border-radius:6px;margin-top:{fs(4)};"></span>'
        f'<span class="bal" style="font-weight:700;font-size:{fs(29)};line-height:1.42;color:rgba(255,255,255,.92);">{t}</span></div>'
        for t in check)
    check_block = f'<div style="margin-top:{fs(34)};">{_v5_kicker("이번 주 챙길 것")}{checks}</div>' if check else ""
    return f"""<section class="card v5" style="background:{INK};">
{_v5_masthead(d, 9)}
<div class="body" style="justify-content:center;padding:150px {V5_M}px 120px;color:#FFFFFF;">
  <div style="display:flex;justify-content:space-between;align-items:baseline;gap:16px;">
    {_v5_kicker("오늘의 저장각")}
    <div style="flex:none;font-weight:700;font-size:{fs(24)};color:rgba(255,255,255,.55);">바쁜 아침을 편집합니다</div>
  </div>
  <div style="margin-top:{fs(12)};font-weight:900;font-size:{fs(60)};line-height:1.08;letter-spacing:-0.05em;">오늘의 3줄 요약</div>
  <div style="margin-top:{fs(20)};border-top:2px solid rgba(255,255,255,.45);">{rows}</div>
  {check_block}
  <div style="margin-top:{fs(34)};background:{ACC};color:{INK};border-radius:18px;padding:{fs(20)} {fs(24)};text-align:center;font-weight:900;font-size:{fs(32)};line-height:1.2;">필요할 때 다시 보려면 저장해 두세요</div>
  {f'<div style="margin-top:{fs(24)};border-top:1px solid rgba(255,255,255,.2);padding-top:{fs(20)};"><div style="font-weight:800;font-size:{fs(26)};letter-spacing:0.04em;color:{ACC};">오늘의 질문</div><div class="bal" style="margin-top:8px;font-weight:700;font-size:{fs(28)};line-height:1.42;">{q} <span style="font-weight:500;color:rgba(255,255,255,.65);">댓글로 들려주세요</span></div></div>' if q else ""}
  <div style="flex:none;margin-top:{fs(24)};background:#FFFFFF;color:{INK};border-radius:999px;padding:{fs(22)} 0;text-align:center;font-weight:900;font-size:{fs(34)};line-height:1;">팔로우하고 내일 아침에 받기</div>
  <div style="margin-top:{fs(14)};text-align:center;font-weight:600;font-size:{fs(25)};color:rgba(255,255,255,.7);">10가지 전문·원문 링크는 프로필 링크 → 뉴스레터</div>
</div>
</section>"""


def v5_follow(d):
    """09 마무리 — 캐릭터 없이 'EDIT H.' 워드마크 + 대표 한 줄 + 내일 예고 + 오늘의 질문 + 팔로우 버튼 + 프로필 링크.
    E36 월·수·금(2026-12-23~2027-01-05)은 저장각(3줄 요약·이번 주 챙길 것·저장 한 줄)으로 바뀐다."""
    if save_ab_day(d.get("date")):
        return _v5_e36_follow(d)
    when = send_time_ko(d.get("send_time_kst") or send_time_on(str(d.get("date", ""))[:10])).replace("오전 ", "")
    nxt = _tomorrow_line(d)
    q = plain(str((d.get("question") or {}).get("text") or "").replace("\n", " "))
    return f"""<section class="card v5" style="background:{INK};">
{_v5_masthead(d, 9)}
<div class="body" style="justify-content:center;padding:150px {V5_M}px 130px;color:#FFFFFF;">
  <div style="font-weight:900;font-size:{fs(176)};line-height:1;letter-spacing:-0.04em;">EDIT H<span style="color:{ACC};">.</span></div>
  <div style="margin-top:22px;font-weight:800;font-size:{fs(46)};line-height:1.3;">바쁜 아침을 편집합니다</div>
  <div class="bal" style="margin-top:16px;font-weight:600;font-size:{fs(32)};line-height:1.45;color:rgba(255,255,255,.7);">{esc(follow_line(d, when, 10))}</div>
  <div style="margin-top:{fs(54)};border-top:2px solid rgba(255,255,255,.45);padding-top:{fs(30)};">
    <div style="font-weight:800;font-size:{fs(28)};letter-spacing:0.04em;color:{ACC};">내일 아침 {esc(when)}</div>
    <div class="bal" style="margin-top:12px;font-weight:700;font-size:{fs(36)};line-height:1.4;">{plain(nxt) if nxt else "또 10가지를 골라 둘게요 — 출근길에 넘겨 보세요"}</div>
  </div>
  {f'<div style="margin-top:{fs(34)};border-top:1px solid rgba(255,255,255,.2);padding-top:{fs(26)};"><div style="font-weight:800;font-size:{fs(28)};letter-spacing:0.04em;color:{ACC};">오늘의 질문</div><div class="bal" style="margin-top:12px;font-weight:700;font-size:{fs(34)};line-height:1.4;">{q} <span style="font-weight:500;color:rgba(255,255,255,.65);">댓글로 들려주세요</span></div></div>' if q else ""}
  <div style="flex:none;margin-top:{fs(50)};background:#FFFFFF;color:{INK};border-radius:999px;padding:28px 0;text-align:center;font-weight:900;font-size:{fs(38)};line-height:1;">팔로우하고 내일 아침에 받기</div>
  <div style="margin-top:22px;text-align:center;font-weight:600;font-size:{fs(28)};color:rgba(255,255,255,.7);">10가지 전문·원문 링크는 프로필 링크 → 뉴스레터</div>
</div>
</section>"""


def build_v5(d):
    """(카드 HTML 목록, 이름 목록) — 형식 3 카드 9장(D 풀사진형 — 운영자 12/01 '그냥 D안이 좋을 것 같다')."""
    issues = d["card_issues"]
    pick = issues[0]
    cards = [v5_cover(d), v5_today(d), v5_d2(d, pick, 3, tag=f"PICK · {pick['tag']}"), v5_deep(d)]
    cards += [v5_d2(d, it, 5 + i) for i, it in enumerate(issues[1:])]
    cards.append(v5_follow(d))
    return cards, CARD_NAMES_5
