#!/usr/bin/env python3
"""뉴스 클립 릴스 만들기 (RUNBOOK_NEWS_CLIP.md '화면 — 꽉 찬 화면').

공개 원본 영상(미국 정부 저작물·국회 영상회의록 등)의 구간을 잘라 화면을 꽉 채우고 제목·출처·자막을 얹은 뒤
끝 화면(2.5초)을 붙여 1080×1920 릴스 한 편과 확인 그림을 만든다. 첫 3초에는 구독하면 받는 것 한 줄이 뜬다.

  python3 automation/news_clip.py spec.json OUT_DIR          만들기 + 검수
  python3 automation/news_clip.py spec.json OUT_DIR --check  원고만 점검(영상은 만들지 않음)

spec.json:
{
  "src": "https://…/video.mp4",           # mp4·m3u8 주소나 파일
  "title": "평균 자산 5.9억,<br><span class=a>우리 집은?</span>",
  "title2": {"html": "…", "at": 6.0, "fade": 3.0},   # 안 써도 된다. 영상 시작에서 at 초부터 fade 초 동안 제목이 서서히 이걸로 바뀐다(관찰 놀이 — 바뀌는 때는 한 구간 안에)
  "source": "국회 영상회의록 · 2026.12.3 기획재정위원회 · 편집 EDIT H",
  "promo": "…",                           # 안 쓰면 기본 문구(PROMO), ""이면 표시 자체를 뺀다(2027-01-02)
  "mark": "출처 : KTV",                   # 그림 오른쪽 아래에 끝까지 띄우는 출처 — KTV 영상은 꼭(나누리 규칙: 화면 오른쪽 아래 5초 이상)
  "segs": [{"ss": 52.4, "du": 9.2,
            "src": "https://…/other.mp4",   # 이 구간만 다른 영상에서(12/26~ — '일주일 전 청문회 → 오늘 브리핑'처럼 두 영상을 잇는다). 안 쓰면 맨 위 src
            "frame": "one", "fx": 0.45,
            "subs": [{"who": "국가데이터처", "html": "가구 평균 자산<br><span class=a>5억 9,478만 원</span>", "a": 0, "z": 9.2}]}],
  "end": {"big": "…", "small": "…"},      # "clip": {"src": "….mp4", "w": 533, "y": 700} 을 더 쓰면 끝 화면 가운데에 움직이는 그림을 얹는다(12/31 — 움직이는 QR).
                                          # 그 자리만큼 small 끝에 <div style='height:533px'></div> 로 비워 두고 frames.jpg 로 겹치지 않는지 본다
  "cover": {"seg": 1, "at": 2.5, "fx": 0.5}   # 프로필 격자에 남는 표지 — seg 번째 구간의 at 초 장면(표정·손짓이 가장 센 곳), fx 는 얼굴 자리
}                                              # 안 쓰면 첫 'one' 구간의 가운데 장면. "ss": 292.1 을 쓰면 구간 밖이라도 원본의 그 시각 장면을 쓴다
자막 html 의 줄은 직접 <br> 로 나누고, 붙어야 할 말은 &nbsp; 로 묶는다(RUNBOOK_NEWS_CLIP).

frame — 가로 영상을 세로 화면에 채우는 법. 말하는 사람이 잘리면 안 된다(운영자 12/07 '중앙에 다 잘려 가지고'):
  "one"   한 사람이 말하는 화면. fx = 원본에서 그 사람 얼굴의 가로 자리(왼쪽 끝 0 ~ 오른쪽 끝 1). frames.jpg 를 보고 적는다.
  "mid"   손에 든 물건이나 나란히 선 두 사람 — 자막이 그림을 가리지 않게 그림 아래로, 제목은 그림 위로 뺀다(1080×860, stack 과 같은 자리라 섞어 써도 흔들리지 않는다). fx·w·cy·fx2 는 one 과 같다.
          원본 아래쪽에 박힌 글씨 띠(방송 자막·문자 안내)를 잘라 낼 때도 이것: 띠 위까지만 담기게 w 를 줄이고 cy 를 올린다(12/27 팀 쿡 편).
  "two"   좌우로 나뉜 화면(질의자 | 답변자). 두 사람을 위아래로 쌓는다. fy = 위에서 얼마나 내려서 자를지(기본 0.02).
  "stack" 한 화면의 두 곳을 골라 위아래로 쌓는다(예: 위 = 들고 있는 판, 아래 = 읽는 사람). boxes 두 개 —
          {"cx":0.36,"cy":0.23,"w":0.41,"h":500} : 원본에서 가운데(cx·cy)와 너비(w)는 0~1, h 는 화면에서 차지할 높이(px, 둘을 더해 860).
          "ss" 를 쓰면 그 칸의 그림만 같은 영상의 다른 시각에서 가져온다(같은 판을 가까이 찍은 장면 — 말하는 입이 보이는 칸에는 쓰지 않는다).
          "blur": [[x,y,w,h], …] 원본 기준 0~1 — 일반인의 이름·사진을 가린다.
  "film"  옛날 4:3 영상(1950년대 광고·대한뉴스). 자르지 않고 화면 너비에 꽉 채운다. 화면이 스스로 자주 바뀌어도 된다.
  "wide"  자르면 안 되는 화면(여러 사람·자료). 원본 전체를 가운데 두고 둘레는 같은 영상을 흐리게 채운다. frame 을 안 쓰면 이것.

구간 안에 끼우기(12/18~, 운영자 '영상 소스를 가져와서 풍부하게') — 말소리는 원본 그대로 이어지고 그림만 바뀐다
(소리를 끊거나 정지 화면을 넣으면 check_reel 이 막는다):
  "cuts":  [{"src": "https://…/broll.mp4", "ss": 3.0, "a": 4.0, "z": 7.5, "credit": "영상: Pexels · 작가명"}]
           a~z 동안 그림을 다른 영상(B-roll·CC BY 유튜브 등)으로 바꾼다. src 는 mp4 주소나 파일, ss 는 그 영상의 시작 초.
           "fx"·"cy"(가운데 자리 0~1)·"w"(너비 0~1)를 쓰면 그 자리만 잘라 채운다 — 넓은 화면에서 사람 쪽만 당길 때(12/26~). 안 쓰면 한가운데.
           "fx2" 를 더 쓰면 그 시간 동안 fx 에서 fx2 로 천천히 따라간다(움직이는 물건·걷는 사람). "slow": 0.5 는 절반 속도로 다시보기(0.25~1).
           fx2·w·cy 는 frame "one" 구간과 cover 에도 쓴다(cover 에는 fx2 없이).
  "snd":   {"src": "https://…/podcast.mp3", "ss": 812.35}
           이 구간의 말소리만 다른 원본에서(12/26~ — 팟캐스트처럼 얼굴 영상이 없는 녹음). 그림은 그 말이 가리키는 장면을 cuts 로 깐다.
           다른 날 말하는 얼굴을 길게 깔면 그 자리에서 한 말처럼 보인다 — 입을 다문 장면만 짧게, credit 에 언제 찍은 화면인지 적는다.
           같은 영상에서도 쓴다 — 소리는 문장 첫머리부터, 그림은 주인공이 화면에 들어온 순간부터 시작하고 싶을 때(얼굴이 안 보이는 해설만).
  "out":   0.08  구간 끝에서 소리를 줄이는 시간(기본 0.2초) — 끝말 바로 뒤에 다음 사람 말이 붙어 있을 때 짧게.
  맨 위 "lift": 26  영상이 둘 이상일 때 작은 소리를 키우는 한도(dB, 기본 10). 잡음이 없는 방송끼리 크기 차이가 클 때만 — 만들 때 남은 차이를 알려 준다.
  구간 "up": 2.5    같은 영상 안에서 이 대사만 작을 때 그 구간만 키운다(0~10dB).
  "cards": [{"html": "<span class=a>5억 9,478만</span><br>가구 평균 자산", "a": 10.0, "z": 12.5}]
           a~z 동안 그림 위에 숫자를 반투명으로 얹는다(밑 영상이 비쳐 움직임이 남는다). 3초 안쪽 권장.
           "full": true 는 시간이 건너뛴 자리('9분 뒤')에 — 그림 전체를 고르게 어둡게 하고 큰 글자 한마디. 1.2초 안쪽.
퀴즈·비교 꼴(12/29~, '정답은 몇 번?') — 중간부터 본 사람도 지금 몇 번째인지, 맞았는지 틀렸는지 알게:
  "tags":   [{"html": "1번", "a": 0, "z": 3.8}]                       그림 왼쪽 위의 작은 번호표
           "big": true 는 세어 보는 목록('몇 개 해 봤어요?', 12/29~)에 — 빈 네모와 이름을 크게(9자까지). 소리가 없어도 무엇을 세는지 읽힌다.
  "stamps": [{"html": "땡!", "a": 2.3, "z": 3.2, "snd": "땡"}]         그 아래 크게 찍히는 판정. snd 는 "땡"·"딩동댕" 둘뿐(실로폰 소리를 우리가 만든다 — 음원 저작권 없음).
           말이 끝난 자리에 찍는다 — 대사 위에 겹치면 둘 다 안 들린다.
예능 자막(12/29~, 밈 말투를 얹을 때) — 자막 하나에 "show": true. 굵은 테두리 큰 글씨가 톡 튀어나온다. 누가 한 말이 아니라 우리가 붙인 말이라
           who 를 쓰지 않는다. 강조는 <span class=y>노랑</span>. "snd": "두둥" 을 쓰면 뜨는 순간 북소리가 난다(말이 없는 자리에만).
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import wave
from array import array
from pathlib import Path

# GitHub Actions(news-clip.yml)에서는 EDITH_CLIP_FONT 로 받은 글꼴 경로를 준다(12/18~ 릴스 빌드를 Actions 로 옮김).
_FONT_CACHE = Path(os.environ.get("EDITH_FONT_CACHE", Path.home() / ".cache" / "edit-h-fonts"))      # edith/fonts.py 가 받아 두는 곳
FONT = "file://" + (os.environ.get("EDITH_CLIP_FONT") or str(_FONT_CACHE / "PretendardVariable.woff2"))
BG = "#0D0C0A"
ACC = "#FF5233"
# 배치(1080×1920) — 2026-12-24~ 꽉 찬 화면(운영자 12/23 '릴스도 고치기'). 그 전엔 가로 영상을 검정 바탕 가운데에 두어 화면의 38%만 썼다.
# 인스타가 덮는 자리 — 2026-12-25 운영자 아이폰 캡처에서 잰 값(영상 좌표). 위: '릴스 · 친구' 메뉴 y 187~238 · 오른쪽: 버튼 x 910~997, y 1189부터 ·
# 아래: 계정 줄 y 1730부터 · 좌우: 휴대폰에서 51px 씩 잘린다. 위는 메타 릴스 가이드(위 14% = 269px)까지 비운다 — 12/07 운영자 '위에 글씨도 가이드에서
# 벗어났고'로 정했는데 12/24 새 화면에서 214 로 올려 다시 가렸다. 글자는 모두 이 안에 — build() 가 만들기 전에 재서 벗어나면 멈춘다(covered)
SAFE_TOP, SAFE_BOTTOM, SAFE_X, BTN_X, BTN_Y = 269, 1700, 60, 900, 1180
TOP = 386                                   # 그림이 시작하는 y. 그 위는 같은 영상을 흐리게 깔고 제목을 얹는다(얼굴이 제목에 안 가리게)
BOX = {"one": (1080, 1534), "mid": (1080, 860), "two": (1080, 1040), "stack": (1080, 860), "wide": (1080, 608), "film": (1080, 810)}   # 그림 크기
BOX_Y = {"one": TOP, "mid": 566, "two": TOP, "stack": 566, "wide": 616, "film": 586}   # stack 은 하얀 판이 올 때가 많아 제목 아래에서 시작한다
SUB_Y = {"one": 1310, "mid": 1428, "two": 1428, "stack": 1428, "wide": 1264, "film": 1424}      # 자막 칸(높이 270) 위쪽 — 인스타 계정 줄 위에서 끝난다
CHIP_Y, TITLE_Y, SRC_Y = 270, 340, 522      # 12/25 까지는 214·284·466 — 첫 3초 안내 띠가 '릴스 · 친구' 메뉴에 가렸다(운영자 '릴스 위에 가리는것같아')
PROMO = "이런 소식, 아침 8시에 메일로 보내드려요"      # 첫 3초 — 끝까지 보는 사람이 적어(평균 시청 중간값 12초) 구독 안내를 앞에도 둔다
PROMO_SEC = 3.0
CARD_Y = 616                                # 숫자(cards) 칸(높이 620) 위쪽
TAG_Y, STAMP_Y = 610, 690                   # 번호표(높이 76)·판정(높이 230) 위쪽 — 제목·출처 아래, 그림 왼쪽 위 구석
TAG_BIG = 112                               # 세어 보는 목록의 큰 번호표(big) 높이
CHIME = {"땡": [(523.25, 0.0)], "딩동댕": [(523.25, 0.0), (659.26, 0.17), (783.99, 0.34)],   # 실로폰 — (음 높이 Hz, 치는 때 초)
         "두둥": [(98.0, 0.0), (82.41, 0.24)]}                                               # 북 — 낮은 음 둘
END_SEC = 2.5
# 옛 필름은 낟알 때문에 27초가 25MB 였다(7.3Mbps). 인스타가 다시 압축하니 4Mbps 를 넘기지 않는다 — 공개 사이트가 1GB 를 넘어 배포 경고가 떴다(12/28)
ENC = ("-c:v", "libx264", "-preset", "medium", "-crf", "20", "-maxrate", "4M", "-bufsize", "8M")
MARK_RIGHT = 190                            # 출처 표시의 오른쪽 여백 — 인스타 버튼 줄(x 910부터)에 가리지 않게

HEAD = ("<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
        "@font-face{font-family:'Pretendard';font-weight:45 920;src:url('%s') format('woff2-variations');}"
        "*{margin:0;box-sizing:border-box}html,body{background:transparent;font-family:Pretendard,sans-serif;"
        "color:#fff;letter-spacing:-0.02em;-webkit-font-smoothing:antialiased}.a{color:%s}.y{color:#FFD93B}"
        "body{width:1080px;height:%dpx;position:relative;background:%s}</style></head><body>%s</body></html>")


def ensure_font():
    """글꼴 파일이 없으면 받고, 그래도 없으면 굽지 않는다 — 12/31 13:05 작업이 새 컴퓨터에서 글꼴 없이 구워 1/3 두 편의 글씨가 말없이 기본 글씨로 바뀌었다."""
    f = Path(FONT.removeprefix("file://"))
    if not f.exists() and not os.environ.get("EDITH_CLIP_FONT"):
        try:
            sys.path.insert(0, str(Path(__file__).resolve().parent))
            from edith.fonts import _ensure_pretendard
            _ensure_pretendard()
        except Exception as e:  # noqa: BLE001 — 까닭은 아래 한 줄로 알린다
            print(f"  · 글꼴을 받지 못했다: {type(e).__name__} {str(e)[:120]}")
    if not f.exists():
        raise SystemExit(f"✗ 글꼴이 없다({f}) — 이대로 구우면 글씨가 기본 글씨로 나온다. npm 이 되는지 보고 다시")


def page(h, body, bg="transparent"):
    return HEAD % (FONT, ACC, h, bg, body)


def run(cmd):
    subprocess.run(cmd, check=True)


def ff(*a):
    run(["ffmpeg", "-loglevel", "error", "-y", *a])


def render(jobs, tmp):
    """jobs: [(html, height, out_png)] — Playwright 로 투명 PNG."""
    spec = tmp / "render.json"
    files = []
    for i, (html, h, out) in enumerate(jobs):
        f = tmp / f"r{i}.html"
        f.write_text(html, encoding="utf-8")
        files.append({"html": str(f), "h": h, "out": str(out)})
    spec.write_text(json.dumps(files))
    js = """
const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1080,height:1920}});
for(const j of JSON.parse(fs.readFileSync(process.argv[2]))){await p.setViewportSize({width:1080,height:j.h});
await p.goto('file://'+j.html);await p.evaluate(()=>document.fonts.ready);
if(await p.evaluate(()=>[...document.fonts].some(f=>f.status==='error')))throw new Error('글꼴을 읽지 못했다 — 기본 글씨로 굽지 않고 멈춘다');
await p.screenshot({path:j.out,omitBackground:true,clip:{x:0,y:0,width:1080,height:j.h}});}
await b.close();})();"""
    jf = tmp / "render.js"
    jf.write_text(js)
    run(["node", str(jf), str(spec)])


def frame_of(sg):
    f = sg.get("frame") or "wide"
    return f if f in BOX else "wide"


def _cut_crop(c, w, h, du=0):
    """고른 자리만 자르기 — fx·cy·w 를 적었을 때만. 화면 비율대로 자르고 원본 밖으로 나가지 않는다.
    fx2 를 적으면 du 초 동안 fx 에서 fx2 로 따라간다(exact: 색 해상도 때문에 두 칸씩 튀지 않게)."""
    if not any(k in c for k in ("fx", "cy", "w")):
        return ""
    cw, fx = f"min(iw*{float(c.get('w', 1))},ih*{w}/{h})", f"{float(c.get('fx', 0.5))}"
    if "fx2" in c and du:
        fx = f"({fx}+{float(c['fx2']) - float(fx):.5f}*min(t/{float(du):.3f},1))"
    return (f"crop='{cw}':'{cw}*{h}/{w}':'min(max(iw*{fx}-ow/2,0),iw-ow)':"
            f"'min(max(ih*{float(c.get('cy', 0.5))}-oh/2,0),ih-oh)':exact=1,")


def _slow(rate):
    """느린 다시보기 — 움직임을 읽어 사이 장면을 만든다. 앞뒤를 섞으면(blend) 돌아가는 상표 글씨가 두 겹으로 보였다(12/26 누텔라 편)."""
    return f"setpts=(PTS-STARTPTS)/{rate},minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1," if rate < 1 else ""


def src_of(spec, sg):
    """이 구간의 원본 — 구간에 src 를 적었으면 그것, 아니면 spec 의 src."""
    return sg.get("src") or spec["src"]


def cut_src(spec, sg, c):
    """그림만 바꾸는 대목(cuts)의 원본 — 안 적으면 그 구간의 원본(12/28 원고에 빠뜨려 만들다 멈췄다)."""
    return str(c.get("src") or src_of(spec, sg))


def snd_of(spec, sg):
    """이 구간의 말소리 (원본, 시작 초) — snd 를 적었으면 그 녹음, 아니면 그림과 같은 원본."""
    return (sg["snd"]["src"], float(sg["snd"]["ss"])) if sg.get("snd") else (src_of(spec, sg), float(sg["ss"]))


def _mark_y(f):
    return min(BOX_Y[f] + BOX[f][1], SUB_Y[f]) - 56


def plain(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", str(html or "")).replace("&nbsp;", " ")).strip()


def promo_of(spec):
    """제목 위 작은 표시(첫 3초). 안 적으면 기본 문구, "" 이면 없음."""
    return PROMO if spec.get("promo") is None else spec["promo"]


def title_width(t):
    """제목 한 줄의 너비 — 한글 한 자를 1로. 숫자·영문은 0.62, 빈칸·마침표는 0.35(Pretendard 900 에서 잰 값에 가깝다, 2027-01-02).
    글자 수로만 세면 '로켓이 6.4km 가는 데'(14자, 너비 9.7)가 막히고 더 넓은 한글 13자는 지나갔다."""
    return sum(1 if ord(c) > 0x2E80 else .35 if c in " .,·'!" else .62 for c in t)


def check_spec(spec, caption=""):
    """(막는 것, 알려만 주는 것) — 만들기 전에. 자막은 실제 발언의 번역·받아쓰기라 문체를 보지 않는다."""
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from edith import voice
    bad, tip = [], []
    segs = spec.get("segs") or []
    if not segs:
        bad.append("segs 가 비었어요")
    for title in (spec.get("title", ""), (spec.get("title2") or {}).get("html", "")):
        if len(re.split(r"<br\s*/?>", title)) > 2:
            bad.append("제목은 두 줄까지예요")
        for x in re.split(r"<br\s*/?>", title):
            if title_width(plain(x)) > 13:
                bad.append(f"제목 한 줄이 13자를 넘어요: {plain(x)}")
    if spec.get("title2"):
        try:
            mixes = [m for m in (title_at(spec, i) for i in range(len(segs))) if isinstance(m, tuple)]
        except (KeyError, TypeError, ValueError):
            mixes = []
        if len(mixes) != 1 or mixes[0][0] < 0 or not spec["title2"].get("html"):
            bad.append("바뀌는 제목(title2)에는 html · at(시작 초) · fade(바뀌는 데 걸리는 초)를 적고, 바뀌는 동안이 한 구간 안에 들어가야 해요")
    if len(promo_of(spec)) > 24:
        bad.append(f"첫 3초 안내(promo)가 24자를 넘어요: {spec['promo']}")
    for i, sg in enumerate(segs, 1):
        if not (sg.get("src") or spec.get("src")):
            bad.append(f"{i}번 구간: 원본(src)이 없어요 — 맨 위나 구간에 적어요")
        f = sg.get("frame")
        if f in ("one", "mid") and not (isinstance(sg.get("fx"), (int, float)) and 0 <= sg["fx"] <= 1):
            bad.append(f"{i}번 구간: frame '{f}' 에는 fx(얼굴의 가로 자리 0~1)를 적어요 — 없으면 말하는 사람이 잘려요")
        elif f and f not in BOX:
            bad.append(f"{i}번 구간: frame 은 one·mid·two·stack·wide·film 중 하나예요(지금 {f})")
        elif f == "stack":
            bx = sg.get("boxes") or []
            if len(bx) != 2 or sum(int(b.get("h", 0)) for b in bx) != BOX["stack"][1] or not all(0 < b.get("w", 0) <= 1 and 0 <= b.get("cx", -1) <= 1 and 0 <= b.get("cy", -1) <= 1 for b in bx):
                bad.append(f"{i}번 구간: stack 에는 boxes 두 개(cx·cy·w 는 0~1, h 는 더해서 {BOX['stack'][1]})가 필요해요")
        elif not f:
            tip.append(f"{i}번 구간에 frame 이 없어 원본 전체(wide)로 넣어요 — 한 사람이 말하면 one + fx, 좌우로 나뉜 화면이면 two")
        if sg.get("snd") is not None and not (isinstance(sg["snd"], dict) and sg["snd"].get("src") and isinstance(sg["snd"].get("ss"), (int, float))):
            bad.append(f"{i}번 구간: snd 에는 src(녹음 주소)와 ss(시작 초)를 적어요")
        if not 0 <= float(sg.get("up", 0)) <= 10:
            bad.append(f"{i}번 구간: 소리 키우기(up)는 0~10dB 사이예요")
        for c in sg.get("cuts") or []:
            if not 0.25 <= float(c.get("slow", 1)) <= 1:
                bad.append(f"{i}번 구간: 다시보기 속도(slow)는 0.25~1 사이예요 — 더 느리면 멈춘 화면처럼 보여요")
        for c in sg.get("cards") or []:
            if c.get("full") and (float(c["z"]) - float(c["a"]) > 1.5 or len(plain(c["html"])) > 6):
                bad.append(f"{i}번 구간: 화면을 덮는 글자(full) '{plain(c['html'])}' 는 6자·1.5초 안쪽이에요 — 길면 말하는 사람이 안 보여요")
        for name, small in (("tags", 6), ("stamps", 5)):
            for c in sg.get(name) or []:
                most = 9 if name == "tags" and c.get("big") else small
                if len(plain(c["html"])) > most or not 0 <= float(c["a"]) < float(c["z"]) <= float(sg["du"]) + 0.01:
                    bad.append(f"{i}번 구간: {name} '{plain(c['html'])}' 은 {most}자 안쪽, a·z 는 구간 길이 안이어야 해요")
                if c.get("snd") and c["snd"] not in CHIME:
                    bad.append(f"{i}번 구간: 판정 소리(snd)는 {'·'.join(CHIME)} 뿐이에요 — 다른 소리는 저작권을 알 수 없어요")
        for c in sg.get("subs") or []:
            if c.get("snd") and (not c.get("show") or c["snd"] not in CHIME):
                bad.append(f"{i}번 구간: 자막 소리(snd)는 예능 자막(show)에만, {'·'.join(CHIME)} 가운데서 골라요")
            if c.get("show") and c.get("who"):
                bad.append(f"{i}번 구간: 예능 자막 '{plain(c['html'])}' 에는 who 를 쓰지 않아요 — 그 사람이 한 말로 읽혀요")
            if c.get("show") and max(len(re.sub(r"<[^>]+>", "", x)) for x in re.split(r"<br\s*/?>", c["html"])) > 15:
                bad.append(f"{i}번 구간: 예능 자막은 한 줄 15자까지예요: {plain(c['html'])}")
        subs = sorted(sg.get("subs") or [], key=lambda x: x["a"])
        for x, y in zip(subs, subs[1:]):
            if y["a"] < x["z"] - 0.01:
                bad.append(f"{i}번 구간: 자막 '{plain(x['html'])}' 과 '{plain(y['html'])}' 이 겹쳐요")
    if segs and (not segs[0].get("subs") or min(x["a"] for x in segs[0]["subs"]) > 0.3):
        bad.append("첫 자막이 0.3초 안에 떠야 해요(가장 센 한마디로 시작)")
    c = spec.get("cover") or {}
    if segs and "ss" not in c and c.get("seg") and not (1 <= int(c["seg"]) <= len(segs) and 0 <= float(c.get("at", 0)) < float(segs[int(c["seg"]) - 1]["du"])):
        bad.append("표지(cover): seg 는 1부터 구간 수까지, at 은 그 구간 길이 안이어야 해요")
    elif segs and not c:
        tip.append("표지(cover)를 안 적어 첫 구간 가운데 장면을 써요 — 표정·손짓이 가장 센 장면을 seg·at 으로 고르면 프로필 격자가 살아나요")
    end = spec.get("end") or {}
    clip = end.get("clip")
    if clip and not (clip.get("src") and SAFE_TOP <= int(clip.get("y", 0)) and 100 <= int(clip.get("w", 0)) <= 960):
        bad.append(f"끝 화면의 움직이는 그림(end.clip)에는 src · w(너비 100~960px) · y(위쪽 자리, {SAFE_TOP}px 아래)를 적어요")
    words = [("제목", plain(spec.get("title"))), ("바뀐 제목", plain((spec.get("title2") or {}).get("html"))), ("끝 화면", plain(end.get("big"))), ("끝 화면 설명", plain(end.get("small"))), ("첫 3초 안내", spec.get("promo") or ""), ("캡션", caption)]
    for name, rx in (("긴 줄표(—)", voice.DASH), ("'A가 아니라 B'", voice.CONTRAST), ("틀에 박힌 말", voice.STOCK)):
        hit = [f"{w}: {m.group(0).strip()}" for w, t in words for m in rx.finditer(t)]
        if hit:
            bad.append(f"{name} — {' / '.join(hit[:4])}")
    dur = sum(float(x["du"]) for x in segs) + END_SEC
    if dur > 40:
        tip.append(f"{dur:.0f}초예요 — 40초를 넘긴 두 편은 9%·27%만 보고 나갔어요(30초 안팎 세 편은 40%·48%·82%). 새 이야기가 끝까지 이어질 때만 길게 두고(reels/PLAYBOOK.md 3절), 아니면 가장 센 대목만 남겨요")
    return bad, tip


def title_at(spec, si):
    """si 번째 구간에 띄울 제목: "a"(처음 제목) · "b"(title2 로 다 바뀐 뒤) · (구간 안에서 바뀌기 시작하는 초, 걸리는 초)."""
    t2 = spec.get("title2")
    if not t2:
        return "a"
    t0 = sum(float(x["du"]) for x in spec["segs"][:si])
    t1, a, z = t0 + float(spec["segs"][si]["du"]), float(t2["at"]), float(t2["at"]) + float(t2["fade"])
    if t1 <= a + 1e-6:
        return "a"
    return "b" if t0 >= z - 1e-6 else (round(a - t0, 3) if z <= t1 + 1e-6 else -1.0, z - a)


def _gift(day):
    """끝 화면 '지금 구독하면 …도 드려요' 의 선물 이름. 릴스는 올린 뒤 며칠 동안 보이므로 사흘 안에 끝나는 선물은 적지 않는다
    (12/29~ — 12/31 에 올릴 편에 그날 끝나는 선물이 찍혀 나왔다)."""
    try:
        import datetime as dt
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from edith.gift import active_gift, now_kst
        day = str(day or now_kst().date().isoformat())[:10]
        g, later = (active_gift(d) for d in (day, (dt.date.fromisoformat(day) + dt.timedelta(days=3)).isoformat()))
        return g["short"] if g and later and later["slug"] == g["slug"] else ""
    except Exception as e:  # noqa: BLE001 — 선물 줄이 없어도 릴스는 나가야 한다
        print(f"  (선물 줄 생략: {type(e).__name__})")
        return ""


def ink(png, w=1080):
    """투명 PNG 에서 글자·띠가 실제로 찍힌 자리 (왼쪽, 위, 오른쪽, 아래). 옅은 그림자는 뺀다. 비었으면 None."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(png), "-vf", "alphaextract,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
    raw = raw.translate(bytes(0 if v < 200 else 1 for v in range(256)))
    rows = [(y, raw[y * w:(y + 1) * w]) for y in range(len(raw) // w)]
    rows = [(y, r) for y, r in rows if 1 in r]
    return (min(r.index(1) for _, r in rows), rows[0][0], max(r.rindex(1) for _, r in rows), rows[-1][0]) if rows else None


def covered(name, box, y, tall=None):
    """그 글자가 인스타 화면에 가려지는 곳들. box 는 ink() 값, y 는 얹는 자리, tall 은 글자 칸 높이(넘치면 잘린다)."""
    if not box:
        return []
    x0, y0, x1, y1 = box[0], box[1] + y, box[2], box[3] + y
    out = []
    if y0 < SAFE_TOP:
        out.append(f"{name}: 위쪽 '릴스 · 친구' 메뉴에 가려요({SAFE_TOP - y0}px 내려야 해요)")
    if y1 > SAFE_BOTTOM:
        out.append(f"{name}: 아래 계정 줄에 가려요({y1 - SAFE_BOTTOM}px 올리거나 줄을 줄여요)")
    if x1 > BTN_X and y1 > BTN_Y:
        out.append(f"{name}: 오른쪽 하트·댓글 버튼에 가려요({x1 - BTN_X}px) — 줄을 나누거나 줄여요")
    if x0 < SAFE_X or x1 > 1080 - SAFE_X:
        out.append(f"{name}: 휴대폰에서 좌우가 잘려요 — 줄을 나누거나 줄여요")
    if tall and box[3] >= tall - 1:
        out.append(f"{name}: 글자가 칸을 넘쳐 잘려요 — 줄을 줄여요")
    return out


def _shot(sg, src, other=None):
    """원본 → 그림 칸(BOX) 크기로. 말하는 사람이 가운데 오게 자른다. other = {boxes 번호: 다른 시각에서 연 입력 이름}."""
    f = frame_of(sg)
    w, h = BOX[f]
    sharp = "unsharp=5:5:0.5:5:5:0"          # 720p 원본을 키우면 흐려져 살짝만 또렷하게
    if f in ("one", "mid") and any(k in sg for k in ("w", "cy", "fx2")):
        return f"[{src}]{_cut_crop(sg, w, h, float(sg.get('du', 0)))}scale={w}:{h}:flags=lanczos,{sharp},setsar=1[shot]"
    if f in ("one", "mid"):
        fx = float(sg["fx"])
        return (f"[{src}]crop='min(iw,ih*{w}/{h})':ih:'min(max(iw*{fx}-ow/2,0),iw-ow)':0,scale={w}:{h}:flags=lanczos,{sharp}[shot]")
    if f == "stack":
        other, parts, base = other or {}, [], [n for n in (0, 1) if n not in (other or {})]
        head = f"[{src}]split={len(base)}" + "".join(f"[q{n}]" for n in base) if base else f"[{src}]nullsink"
        for n, b in enumerate(sg["boxes"]):
            hide = ""
            for k, (x, y, bw, bh) in enumerate(b.get("blur") or []):   # 일반인 이름·사진 가리기 — 그 자리만 떼어 흐린 뒤 되붙인다
                hide += (f"split[m{n}{k}][c{n}{k}];[c{n}{k}]crop=iw*{bw}:ih*{bh}:iw*{x}:ih*{y},gblur=sigma=12[d{n}{k}];"
                         f"[m{n}{k}][d{n}{k}]overlay=W*{x}:H*{y},")
            r = f"{b['h']}/{w}"
            parts.append(f"[{other.get(n, f'q{n}')}]setsar=1,{hide}crop=iw*{b['w']}:'min(ih,iw*{b['w']}*{r})':'min(max(iw*{b['cx']}-ow/2,0),iw-ow)':"
                         f"'min(max(ih*{b['cy']}-oh/2,0),ih-oh)',scale={w}:{b['h']}:flags=lanczos,{sharp},setsar=1[p{n}]")
        return ";".join([head, *parts, "[p0][p1]vstack[shot]"])
    if f == "two":
        fy, hh = float(sg.get("fy", 0.02)), h // 2
        half = f"crop=iw/2:'iw/2*{hh}/{w}':{{x}}:'min(ih*{fy},ih-oh)',scale={w}:{hh}:flags=lanczos,{sharp}"
        return f"[{src}]split[l][r];[l]{half.format(x='0')}[lt];[r]{half.format(x='iw/2')}[rt];[lt][rt]vstack[shot]"
    return f"[{src}]scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}[shot]"


def last_week(key, root=None, posted=None):
    """이 릴스(키 2026-12-26-news2) 앞 7일부터 예약된 것까지 뉴스 릴스 [(키, 제목, 올렸나)]. 만들기 전에 눈으로 견준다 — 같은 사람·행사·이야기면 고르지 않는다.
    낱말 겹침으로는 못 가린다(12/26 — '인스타는 마약이야'와 '무한 스크롤에 과징금'이 겹친 말 4개로 다른 편들과 비슷했다)."""
    from datetime import date, timedelta
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", key)
    if not m:
        return []
    day = date(*map(int, m.groups()))
    out, repo = [], Path(__file__).resolve().parents[1]
    posted = Path(posted) if posted else repo / "automation" / "ig_posted"
    for f in sorted((Path(root) if root else repo / "instagram").glob("*-news*/spec.json")):
        d = re.match(r"(\d{4})-(\d\d)-(\d\d)", f.parent.name)
        if f.parent.name != key and d and day - timedelta(days=7) <= date(*map(int, d.groups())):   # 뒤 날짜 = 승인받고 예약된 것
            x = json.loads(f.read_text(encoding="utf-8"))
            out.append((f.parent.name, plain(x.get("title")),   # hold: 운영자가 안 올리기로 한 편(까닭 한 줄) — 예약으로 잘못 알고 올리지 않게
                        "올림" if (posted / f"{f.parent.name}.json").exists() else "안 올리기로 함" if x.get("hold") else "아직 안 올림"))
    return out


def cover_at(spec):
    """표지로 쓸 장면 (구간 번호 0부터, 구간 안 초, 얼굴 가로 자리)."""
    c, segs = spec.get("cover") or {}, spec["segs"]
    si = int(c["seg"]) - 1 if c.get("seg") else next((i for i, x in enumerate(segs) if frame_of(x) == "one"), 0)
    sg = segs[si]
    if "ss" in c:                            # 원본의 시각을 바로 적었다 — 구간 시작에서 얼마나 떨어졌는지로 바꾼다(음수일 수 있다)
        return si, float(c["ss"]) - float(sg["ss"]), float(c.get("fx", sg.get("fx", 0.5)))
    return si, float(c.get("at", float(sg["du"]) / 2)), float(c.get("fx", sg.get("fx", 0.5)))


def cover_html(spec):
    """격자는 가운데 3:4(y 240~1680)만 보인다 — 제목·이름을 그 안에. 12/24~ 카드 표지와 같은 모양(사진 + 왼쪽 아래 흰 제목)."""
    title = re.sub(r"</?span[^>]*>", "", spec["title"])
    wide = max(title_width(plain(x)) for x in re.split(r"<br\s*/?>", title))      # 긴 줄이 한 번 더 넘어가면 아래 EDIT H. 와 겹친다(2027-01-02 피자 편)
    size = 106 if wide <= 10.2 else int(106 * 10.2 / wide)
    if frame_of(spec["segs"][cover_at(spec)[0]]) in ("film", "mid"):   # 제목이 그림 아래 검정에 오니 그림은 가리지 않고 아래 끝만 잇는다
        fade = f"rgba(13,12,10,0) 240px,rgba(13,12,10,0) 1090px,{BG} 1250px"
    else:
        fade = "rgba(13,12,10,.25) 0,rgba(13,12,10,0) 420px,rgba(13,12,10,0) 900px,rgba(13,12,10,.82) 1330px,rgba(13,12,10,.94) 1920px"
    return page(1920, f"<div style='position:absolute;inset:0;background:linear-gradient(180deg,{fade})'></div>"
                      f"<div style='position:absolute;left:84px;right:60px;top:1262px;font-weight:900;font-size:{size}px;line-height:1.16;letter-spacing:-0.05em;"
                      f"white-space:nowrap;text-shadow:0 2px 14px rgba(0,0,0,.5)'>{title}</div>"
                      "<div style='position:absolute;left:0;right:0;top:1580px;text-align:center;font-weight:900;font-size:38px'>EDIT H<span class=a>.</span></div>")


def make_cover(spec, tmp, out):
    """프로필 격자·릴스 탭 표지(reel_cover.jpg). 없으면 post_instagram 이 영상 0.8초 장면을 써서 말이 끊긴 자막이 표지가 된다(12/23 프로필 점검)."""
    si, at, fx = cover_at(spec)
    ss = float(spec["segs"][si]["ss"])
    render([(cover_html(spec), 1920, tmp / "cover.png")], tmp)
    # 옛 4:3 영상(film)을 세로로 가득 키우면 흐리고 물건이 잘린다 — 격자에 보이는 칸(y 240~1250)에만 크게 두고 제목은 그 아래 검정에 얹는다(12/24~)
    # mid 도 같다 — 얼굴과 손에 든 물건을 함께 담으려면 제목이 그림 위에 오면 안 된다(12/27~)
    w, h, y = (1080, 1010, 240) if frame_of(spec["segs"][si]) in ("film", "mid") else (1080, 1920, 0)
    c = spec.get("cover") or {}              # w·cy 를 적으면 그 자리만 당겨서(작은 물건이 주인공일 때)
    near = _cut_crop({"fx": fx, "w": c.get("w", 1), "cy": c.get("cy", 0.5)}, w, h) if "w" in c or "cy" in c else ""
    whole = f"crop='min(iw,ih*{w}/{h})':ih:'min(max(iw*{fx}-ow/2,0),iw-ow)':0,"
    # 구간 안 장면은 이미 받아 둔 조각에서, ss 로 적은 장면은 원본에서 읽는다
    pic, cut = ((["-ss", f"{ss + at:.3f}", "-i", src_of(spec, spec["segs"][si])], 0.0) if "ss" in (spec.get("cover") or {})
                else (["-i", str(tmp / f"win{si}.mp4")], ss - max(0.0, ss - 5) + at))
    ff(*pic, "-i", str(tmp / "cover.png"), "-filter_complex",
       f"[0:v]trim=start={cut:.3f},setpts=PTS-STARTPTS,{near or whole}"
       f"scale={w}:{h}:flags=lanczos,unsharp=5:5:0.5:5:5:0,setsar=1,pad=1080:1920:0:{y}:color=0x0D0C0A[v];[v][1:v]overlay=0:0:format=rgb,format=rgb24[o]",
       "-map", "[o]", "-frames:v", "1", "-pix_fmt", "yuvj420p", "-q:v", "2", str(out / "reel_cover.jpg"))
    return out / "reel_cover.jpg"


def shot_changes(path, start, du):
    """구간 안에서 화면이 바뀌는 때(초, 구간 기준) — 한 사람에 맞춰 자른 자리에 다른 화면이 들어오면 둘 다 잘린다.
    실제 원본에서 잰 값: 바뀌는 곳 0.26~0.58, 나머지는 0.05 아래."""
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(path), "-an", "-vf",
                        f"trim=start={start:.3f}:duration={du:.3f},setpts=PTS-STARTPTS,scale=320:180,select='gte(scene,0.15)',metadata=print",
                        "-f", "null", "-"], capture_output=True, text=True).stderr
    return [int(float(x) * 1000) / 1000 for x in re.findall(r"pts_time:([0-9.]+)", r)]


def source_gain(spec, tmp):
    """영상이 둘 이상이면 말소리 크기를 맞춘다(12/26~ — 유럽의회 영상이 브리핑보다 6dB 작았다). 원본마다 한 값이라 이어지는 말은 끊기지 않는다."""
    lv = {}
    for si, sg in enumerate(spec["segs"]):
        (key, ss), du = snd_of(spec, sg), float(sg["du"])
        log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(tmp / (f"snd{si}.wav" if sg.get("snd") else f"win{si}.mp4")), "-vn", "-af",
                              f"atrim=start={ss - max(0.0, ss - 5):.3f}:duration={du:.3f},ebur128", "-f", "null", "-"], capture_output=True, text=True).stderr
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
        if m and float(m[-1]) > -60:
            lv.setdefault(key, []).append((du, float(m[-1])))
    mean, lift = {k: speech_mean(x) for k, x in lv.items()}, float(spec.get("lift", 10))
    up, top = level_up(mean, lift), max(mean.values(), default=0)
    for k, v in mean.items():
        if top - v - up.get(k, 0) > 3:
            print(f"  · ⚠ 소리가 {top - v - up.get(k, 0):.0f}dB 작은 영상이 남아요 — 잡음을 들어 보고 lift 를 {top - v:.0f} 으로: {k[-60:]}")
    return up


def speech_mean(x):
    """[(길이, 음량)] → 말이 있는 구간만의 평균. 무전 잡음만 나는 구간까지 넣었더니 그 영상이 작은 줄 알고 통째로 9dB 키워, 다른 영상의 대사가 묻혔다(2026-12-28 달 편)."""
    top = max(v for _, v in x)
    x = [(d, v) for d, v in x if v > top - 12]
    return sum(d * v for d, v in x) / sum(d for d, _ in x)


def chime(kind, path, peak=None):
    """'땡'·'딩동댕'·'두둥' — 실로폰은 배음 셋, 북은 음이 툭 떨어지는 낮은 소리로 직접 만든다(48kHz, 두 채널). 끝은 저절로 사라진다."""
    rate, notes = 48000, CHIME[kind]
    peak = peak or (0.18 if kind == "두둥" else 0.3)   # 북은 꽉 찬 소리라 같은 높이면 말소리보다 5dB 크게 들린다(12/29 재 봄)
    n = int(rate * (notes[-1][1] + 0.9))
    x = [0.0] * n
    for f, at in notes:
        k0 = int(at * rate)
        for k in range(k0, n):
            t = (k - k0) / rate
            if kind == "두둥":   # 휴대폰 스피커는 낮은 음을 못 낸다 — 살짝 찌그러뜨려 위쪽 배음도 들리게
                x[k] += min(1, t / 0.003) * math.exp(-t / 0.2) * math.tanh(2.6 * math.sin(2 * math.pi * (f * t + 2.6 * (1 - math.exp(-t / 0.03)))))
                continue
            x[k] += min(1, t / 0.002) * (math.exp(-t / 0.19) * math.sin(2 * math.pi * f * t) + 0.32 * math.exp(-t / 0.07) * math.sin(2 * math.pi * 3.93 * f * t)
                                         + 0.08 * math.exp(-t / 0.025) * math.sin(2 * math.pi * 9.2 * f * t))
    top = max(abs(v) for v in x)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(array("h", [int(v / top * peak * 32767) for v in x for _ in (0, 1)]).tobytes())
    return n / rate


def level_up(mean, lift=10.0):
    """{원본: 음량} → {원본: 키울 dB}. 가장 큰 쪽에 맞추되 lift(기본 10dB)까지만, 1dB 안쪽 차이는 그대로."""
    top = max(mean.values(), default=0)
    return {k: round(min(lift, top - v), 1) for k, v in mean.items() if top - v > 1}


def build(spec, out):
    ensure_font()
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="nclip_"))
    m = re.match(r"\d{4}-\d{2}-\d{2}", out.name)
    gift = _gift(m.group(0) if m else None)
    shade = "text-shadow:0 2px 14px rgba(0,0,0,.55)"
    jobs = [
        (page(190, f"<div style='position:absolute;left:80px;right:80px;top:6px;text-align:center;font-weight:900;font-size:76px;"
                   f"line-height:1.14;letter-spacing:-0.045em;word-break:keep-all;{shade}'>{title}</div>"), 190, tmp / name)
        for name, title in [("top.png", spec["title"])] + ([("top2.png", spec["title2"]["html"])] if spec.get("title2") else [])
    ] + [
        (page(40, f"<div style='position:absolute;left:80px;right:80px;top:4px;text-align:center;font-weight:600;font-size:23px;"
                  f"color:#EFECE5;{shade}'>{spec['source']}</div>"), 40, tmp / "src.png"),
        (page(64, "" if not promo_of(spec) else f"<div style='position:absolute;inset:0;text-align:center'><span style='display:inline-block;background:#fff;color:#161513;"
                  f"font-weight:700;font-size:31px;line-height:1;padding:14px 24px 15px;border-radius:32px'>{promo_of(spec)}</span></div>"),
         64, tmp / "chip.png"),
    ]
    # 그림 위 어둠 — 위는 제목, 아래는 자막이 읽히게. 원본에 박힌 이름표도 아래쪽 어둠에 묻힌다(이름은 우리 자막이 다시 적는다)
    for f in {frame_of(sg) for sg in spec["segs"]}:
        # 그늘이 끝나는 y · 그림 위쪽이 번지는 높이 · 위 그늘 진하기 · 아래 그늘이 시작하는 곳(자막 위로 몇 px)
        low, (clear, soft, dark, rise) = SUB_Y[f], ((BOX_Y[f] + 24, 24, .8, 90) if f in ("stack", "mid") else (SRC_Y + 210, 150, .56, 260))
        t1, b0, b1 = SRC_Y + 36, low - rise, low + 30
        if f == "film":   # 옛 광고는 상표·글씨가 그림 맨 아래에 온다 — 그림에는 그늘을 얹지 않고 가장자리를 또렷하게
            dark, t1, clear, b0, b1 = .8, BOX_Y[f], BOX_Y[f], BOX_Y[f] + BOX[f][1], BOX_Y[f] + BOX[f][1]
        jobs.append((page(1920, f"<div style='position:absolute;inset:0;background:linear-gradient(180deg,rgba(13,12,10,{dark + .06}) 0,rgba(13,12,10,{dark}) {t1}px,"
                                f"rgba(13,12,10,0) {clear}px,rgba(13,12,10,0) {b0}px,rgba(13,12,10,.8) {b1}px,rgba(13,12,10,.93) {low + 230}px,"
                                f"rgba(13,12,10,.95) 1920px)'></div>"), 1920, tmp / f"shade_{f}.png"))
        w, h = BOX[f]
        jobs.append((page(h, "<div style='position:absolute;inset:0;background:#fff'></div>" if f == "film" else
                          "<div style='position:absolute;inset:0;background:linear-gradient(180deg,#000 0,#fff %dpx,#fff calc(100%% - %dpx),#000 100%%)'></div>" % (soft, 60 if f == "mid" else 110)
                          if f != "one" else "<div style='position:absolute;inset:0;background:linear-gradient(180deg,#000 0,#fff 150px)'></div>", "#000"),
                     h, tmp / f"mask_{f}.png"))
    if spec.get("mark"):
        jobs.append((page(44, f"<div style='position:absolute;right:{MARK_RIGHT}px;top:4px;font-weight:600;font-size:24px;line-height:1.3;color:#fff;"
                              f"text-shadow:0 1px 4px #000,0 0 2px #000'>[{plain(spec['mark']).strip('[]')}]</div>"), 44, tmp / "mark.png"))
    subs = []
    for si, sg in enumerate(spec["segs"]):
        w, h = BOX[frame_of(sg)]
        for ui, sb in enumerate(sg["subs"]):
            p = tmp / f"sub_{si}_{ui}.png"
            if sb.get("q"):   # 질문 — 주황 상자(12/08 운영자 '젠슨 황처럼 재미있게' — 묻고 답하는 구도가 보이게)
                who = (f"<div style='display:inline-block;background:{ACC};color:#fff;font-weight:800;font-size:29px;"
                       f"padding:5px 15px;border-radius:7px'>{sb['who']}</div>")
            else:
                who = f"<div style='font-weight:700;font-size:29px;color:#E9E5DC;{shade}'>{sb['who']}</div>" if sb.get("who") else ""
            if sb.get("show"):   # 예능 자막 — 오른쪽 버튼 줄(x 900)을 피해 왼쪽으로 조금 치우친 칸
                jobs.append((page(270, f"<div style='position:absolute;left:66px;right:186px;top:34px;text-align:center;font-weight:900;font-size:78px;line-height:1.2;"
                                       f"letter-spacing:-0.045em;word-break:keep-all;-webkit-text-stroke:15px #161513;paint-order:stroke fill;"
                                       f"filter:drop-shadow(0 4px 10px rgba(0,0,0,.45))'>{sb['html']}</div>"), 270, p))
                if sb.get("snd"):
                    chime(sb["snd"], tmp / f"sub_{si}_{ui}.wav")
                subs.append((si, sb["a"], sb["z"], p))
                continue
            size = int(spec.get("sub_size", 62))
            jobs.append((page(270, f"<div style='position:absolute;left:110px;right:130px;top:6px;text-align:center'>{who}"
                                   f"<div style='margin-top:10px;font-weight:800;font-size:{size}px;line-height:1.28;"
                                   f"letter-spacing:-0.03em;word-break:keep-all;{shade}'>{sb['html']}</div></div>"), 270, p))
            subs.append((si, sb["a"], sb["z"], p))
        for ci, c in enumerate(sg.get("cuts", [])):
            if c.get("credit"):
                jobs.append((page(40, f"<div style='position:absolute;left:80px;right:80px;top:4px;text-align:center;font-weight:600;font-size:22px;"
                                      f"color:#fff;opacity:.85;text-shadow:0 1px 3px #000'>{c['credit']}</div>"), 40, tmp / f"cr_{si}_{ci}.png"))
        for ci, c in enumerate(sg.get("cards", [])):
            if c.get("full"):   # 시간이 건너뛴 자리('9분 뒤') — 그림 전체를 고르게 어둡게. 둥근 그늘은 말하는 얼굴에 얼룩처럼 얹혔다(12/27 팀 쿡 편)
                jobs.append((page(h, f"<div style='position:absolute;inset:0;background:rgba(13,12,10,.72);display:flex;align-items:center;justify-content:center;"
                                     f"text-align:center;font-weight:900;font-size:150px;line-height:1.1;letter-spacing:-0.045em;word-break:keep-all;{shade}'>"
                                     f"<div>{c['html']}</div></div>"), h, tmp / f"cd_{si}_{ci}.png"))
                continue
            jobs.append((page(620, f"<div style='position:absolute;inset:0;background:radial-gradient(closest-side,rgba(13,12,10,.82) 55%,rgba(13,12,10,0));"
                                   f"display:flex;align-items:center;justify-content:center;text-align:center;padding:0 90px'><div style='font-weight:900;"
                                   f"font-size:88px;line-height:1.16;letter-spacing:-0.045em;word-break:keep-all'>{c['html']}</div></div>"), 620, tmp / f"cd_{si}_{ci}.png"))
        for ci, c in enumerate(sg.get("tags", [])):
            if c.get("big"):   # 세어 보는 목록 — 빈 네모 + 이름
                jobs.append((page(TAG_BIG, f"<div style='position:absolute;left:88px;top:6px;display:flex;align-items:center;gap:18px;background:#fff;color:#161513;"
                                           f"font-weight:900;font-size:58px;line-height:1;letter-spacing:-0.045em;padding:18px 28px 20px 22px;border-radius:16px;"
                                           f"box-shadow:0 3px 16px rgba(0,0,0,.4)'><span style='width:44px;height:44px;border:7px solid {ACC};border-radius:10px;"
                                           f"box-sizing:border-box'></span>{c['html']}</div>"), TAG_BIG, tmp / f"tg_{si}_{ci}.png"))
                continue
            jobs.append((page(76, f"<div style='position:absolute;left:90px;top:6px;background:#fff;color:#161513;font-weight:800;font-size:38px;line-height:1;"
                                  f"padding:13px 22px 14px;border-radius:12px;box-shadow:0 2px 12px rgba(0,0,0,.35)'>{c['html']}</div>"), 76, tmp / f"tg_{si}_{ci}.png"))
        for ci, c in enumerate(sg.get("stamps", [])):
            jobs.append((page(230, f"<div style='position:absolute;left:92px;top:26px;font-weight:900;font-size:150px;line-height:1.1;letter-spacing:-0.05em;color:{ACC};"
                                   f"-webkit-text-stroke:18px #fff;paint-order:stroke fill;transform:rotate(-7deg);transform-origin:0 50%;"
                                   f"filter:drop-shadow(0 4px 14px rgba(0,0,0,.45))'>{c['html']}</div>"), 230, tmp / f"st_{si}_{ci}.png"))
            if c.get("snd"):
                chime(c["snd"], tmp / f"st_{si}_{ci}.wav")
    e = spec["end"]
    extra = f"<div style='margin-top:14px'>지금 구독하면 {gift}도 드려요.</div>" if gift else ""
    # 끝 화면 — 카드뉴스 끝 장과 같은 흰 바탕(12/24~). '그래서?' 머리말과 '매일'(못 나가는 날이 있다)은 뺐다
    jobs.append((page(1920, f"<div style='position:absolute;left:96px;right:96px;top:470px;text-align:center;color:#161513'>"
                            f"<div style='font-weight:900;font-size:80px;line-height:1.2;letter-spacing:-0.045em;word-break:keep-all'>{e['big']}</div>"
                            f"<div style='margin-top:34px;font-weight:500;font-size:38px;line-height:1.55;color:#33312D;word-break:keep-all'>{e['small']}</div>"
                            f"<div style='margin-top:96px;font-weight:600;font-size:38px;line-height:1.5;color:#33312D;word-break:keep-all'>"
                            f"소식 열 가지를 아침 8시에 메일로 보내요.{extra}</div>"
                            f"<div style='margin:36px 40px 0;background:#161513;color:#fff;font-weight:700;font-size:40px;line-height:1;padding:38px 0 40px;border-radius:16px'>"
                            f"프로필 링크에서 무료로 구독</div>"
                            f"<div style='margin-top:72px;font-weight:900;font-size:36px'>EDIT H<span class=a>.</span></div></div>",
                      "#FFFFFF"), 1920, tmp / "end.png"))
    mixed = []
    for si, sg in enumerate(spec["segs"]):
        ss, du = float(sg["ss"]), float(sg["du"])
        pre = max(0.0, ss - 5)
        ff("-ss", f"{pre:.3f}", "-i", src_of(spec, sg), "-t", f"{du + 10:.3f}", "-c", "copy", str(tmp / f"win{si}.mp4"))
        if sg.get("snd"):
            ap, a0 = snd_of(spec, sg)
            ff("-ss", f"{max(0.0, a0 - 5):.3f}", "-i", ap, "-t", f"{du + 10:.3f}", "-vn", "-ar", "48000", "-ac", "2", "-c:a", "pcm_s16le", str(tmp / f"snd{si}.wav"))
        if frame_of(sg) in ("wide", "film"):   # 자르지 않으니 화면이 바뀌어도 잘리는 사람이 없다
            continue
        for bi, b in enumerate(sg.get("boxes") or []):
            if b.get("ss") is not None:
                bp = max(0.0, float(b["ss"]) - 5)
                ff("-ss", f"{bp:.3f}", "-i", src_of(spec, sg), "-t", f"{du + 10:.3f}", "-c", "copy", "-an", str(tmp / f"box{si}_{bi}.mp4"))
                mixed += [f"{si + 1}번 구간 {bi + 1}번 칸: {t}초에 화면이 바뀌어요 — ss 를 옮겨요" for t in shot_changes(tmp / f"box{si}_{bi}.mp4", float(b["ss"]) - bp, du)
                          if 0.04 < t < du - 0.04]
        for t in shot_changes(tmp / f"win{si}.mp4", ss - pre, du):
            if 0.04 < t < du - 0.04 and not any(float(c["a"]) <= t and float(c["z"]) >= du - 0.05 for c in sg.get("cuts", [])):
                mixed.append(f"{si + 1}번 구간 {t}초에 화면이 바뀌어요 — 거기서 둘로 나눠요: 앞 du {t}, 뒤 ss {ss + t + float(spec.get('ss_offset', 0)):.3f} · du {du - t:.3f}"
                             " (뒤 구간의 frame·fx 는 바뀐 화면에 맞게)")
    if mixed:
        raise SystemExit("✗ 자른 자리에 다른 화면이 들어와 말하는 사람이 잘려요 — 구간을 나눠서 다시(말소리는 이어져요):\n  " + "\n  ".join(mixed))
    render(jobs, tmp)
    # 글자가 인스타 메뉴·버튼·계정 줄에 가리면 영상을 만들기 전에 멈춘다(12/25 — 미리보기에 위쪽 메뉴가 없어 사람 눈이 놓쳤다)
    hid = [("첫 3초 안내", tmp / "chip.png", CHIP_Y, None), ("제목", tmp / "top.png", TITLE_Y, 190), ("출처", tmp / "src.png", SRC_Y, None)]
    if spec.get("title2"):
        hid.append(("바뀐 제목", tmp / "top2.png", TITLE_Y, 190))
    for si, _, _, p in subs:
        hid.append((f"{si + 1}번 구간 자막 {int(p.stem.split('_')[2]) + 1}", p, SUB_Y[frame_of(spec["segs"][si])], 270))
    hid += [(f"{si + 1}번 구간 {word}", tmp / f"{pre}_{si}_{ci}.png", y, TAG_BIG if c.get("big") else tall) for si, sg in enumerate(spec["segs"])
            for word, name, pre, y, tall in (("번호표", "tags", "tg", TAG_Y, 76), ("판정", "stamps", "st", STAMP_Y, 230)) for ci, c in enumerate(sg.get(name) or [])]
    if spec.get("mark"):
        hid += [("출처 표시(mark)", tmp / "mark.png", y, None) for y in {_mark_y(frame_of(sg)) for sg in spec["segs"]}]
    hid = [x for name, png, y, tall in hid for x in covered(name, ink(png), y, tall)]
    if hid:
        raise SystemExit("✗ 휴대폰에서 글자가 가려져요 — 고쳐서 다시:\n  " + "\n  ".join(hid))
    make_cover(spec, tmp, out)
    louder = source_gain(spec, tmp)

    def joined(i, j):
        """원본에서 바로 이어지는 두 구간인가 — 그러면 소리를 줄였다 키우지 않는다."""
        if not 0 <= i < j < len(spec["segs"]):
            return False
        (x, a), (y, b) = snd_of(spec, spec["segs"][i]), snd_of(spec, spec["segs"][j])
        return x == y and abs(a + float(spec["segs"][i]["du"]) - b) < 0.05

    def one_seg(si):
        sg = spec["segs"][si]
        ss, du = float(sg["ss"]), float(sg["du"])
        f = frame_of(sg)
        w, h = BOX[f]
        win = tmp / f"win{si}.mp4"
        st = ss - max(0.0, ss - 5)
        still = ["-loop", "1", "-framerate", "30", "-t", f"{du:.3f}", "-i"]
        turn, title = title_at(spec, si), "3:v"
        ins = ["-i", str(win), *still, str(tmp / f"mask_{f}.png"), "-i", str(tmp / f"shade_{f}.png"), *(still if isinstance(turn, tuple) else ["-i"]),
               str(tmp / ("top2.png" if turn == "b" else "top.png")), "-i", str(tmp / "src.png")]
        filt, i, other = f"[0:v]trim=start={st:.3f}:duration={du:.3f},setpts=PTS-STARTPTS,fps=30,setsar=1[v];", 5, {}
        if isinstance(turn, tuple):            # 제목이 이 구간에서 서서히 바뀐다 — 두 장을 미리 섞어야 안 바뀌는 글자가 흐려지지 않는다
            ins += [*still, str(tmp / "top2.png")]
            filt += f"[3:v]format=gbrap[ta];[{i}:v]format=gbrap[tb];[ta][tb]xfade=transition=fade:duration={turn[1]:.3f}:offset={turn[0]:.3f},format=yuva444p[tt];"
            title, i = "tt", i + 1
        for bi, b in enumerate(sg.get("boxes") or []):
            if b.get("ss") is not None:
                bs = float(b["ss"]) - max(0.0, float(b["ss"]) - 5)
                ins += ["-i", str(tmp / f"box{si}_{bi}.mp4")]
                filt += f"[{i}:v]trim=start={bs:.3f}:duration={du:.3f},setpts=PTS-STARTPTS,fps=30[x{bi}];"
                other[bi], i = f"x{bi}", i + 1
        voice, vs = "0:a", st                  # 말소리 — 녹음(snd)을 적었으면 그것, 아니면 그림과 같은 원본
        if sg.get("snd"):
            ins += ["-i", str(tmp / f"snd{si}.wav")]
            voice, vs, i = f"{i}:a", min(5.0, snd_of(spec, sg)[1]), i + 1
        filt += _shot(sg, "v", other)
        last = "shot"
        for ci, c in enumerate(sg.get("cuts", [])):   # 그림만 바꾸기 — 소리는 [0:a] 그대로
            a, z, rate = float(c["a"]), float(c["z"]), float(c.get("slow", 1))
            ins += ["-ss", f"{float(c.get('ss', 0)):.3f}", "-t", f"{(z - a) * rate + 0.5:.3f}", "-i", cut_src(spec, sg, c)]
            near, slow = _cut_crop(c, w, h, (z - a) * rate), _slow(rate)   # 자른 자리는 화면보다 작아 먼저 늦추는 게 빠르다
            filt += (f";[{i}:v]setpts=PTS-STARTPTS,{near}{slow if near else ''}scale={w}:{h}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h},"
                     f"{'' if near else slow}setsar=1,fps=30,"
                     f"setpts=PTS-STARTPTS+{a:.3f}/TB[c{i}];[{last}][c{i}]overlay=0:0:enable='gte(t,{a})*lt(t,{z})':eof_action=pass[k{i}]")
            last, i = f"k{i}", i + 1
        # 둘레는 같은 영상을 흐리게 — 검은 빈칸 없이
        filt += (f";[{last}]setsar=1,split[fg0][bg0];[bg0]scale=108:192:force_original_aspect_ratio=increase,crop=108:192,gblur=sigma=9,"
                 f"scale=1080:1920:flags=bicubic,eq=brightness=-0.06:saturation=0.85,setsar=1[bg];[1:v]format=gray,scale={w}:{h}[mk];"
                 f"[fg0]format=yuva420p[fg1];[fg1][mk]alphamerge[fg];[bg][fg]overlay=0:{BOX_Y[f]}:shortest=1[b0];[b0][2:v]overlay=0:0[b1];"
                 f"[b1][{title}]overlay=0:{TITLE_Y}[b2];[b2][4:v]overlay=0:{SRC_Y}[b3]")
        last = "b3"

        def put(png, y, a=None, z=None):
            nonlocal last, i, filt
            ins.extend(["-i", str(png)])
            on = f":enable='gte(t,{a})*lt(t,{z})'" if a is not None else ""   # 끝 시각은 빼야 앞뒤 자막이 한 화면에 겹치지 않는다(12/10 상원 편)
            filt += f";[{last}][{i}:v]overlay=0:{y}{on}[o{i}]"
            last, i = f"o{i}", i + 1
        t0 = sum(float(x["du"]) for x in spec["segs"][:si])
        if t0 < PROMO_SEC:
            put(tmp / "chip.png", CHIP_Y, 0, round(PROMO_SEC - t0, 3))
        for ci, c in enumerate(sg.get("cards", [])):  # 숫자 — 반투명이라 밑 영상 움직임이 남는다
            put(tmp / f"cd_{si}_{ci}.png", BOX_Y[f] if c.get("full") else CARD_Y, c["a"], c["z"])
        for ci, c in enumerate(sg.get("cuts", [])):
            if c.get("credit"):
                put(tmp / f"cr_{si}_{ci}.png", SRC_Y + 32, c["a"], c["z"])
        for sj, a, z, p in subs:
            if sj == si:   # 예능 자막은 아래에서 톡 튀어 오른다(0.12초)
                pop = sg["subs"][int(p.stem.split("_")[2])].get("show")
                put(p, f"'{SUB_Y[f]}+46*max(0,1-(t-{a})/0.12)'" if pop else SUB_Y[f], a, z)
        for ci, c in enumerate(sg.get("tags", [])):
            put(tmp / f"tg_{si}_{ci}.png", TAG_Y, c["a"], c["z"])
        for ci, c in enumerate(sg.get("stamps", [])):   # 위에서 툭 떨어져 찍힌다(0.1초)
            put(tmp / f"st_{si}_{ci}.png", f"'{STAMP_Y}-70*max(0,1-(t-{c['a']})/0.1)'", c["a"], c["z"])
        if spec.get("mark"):
            put(tmp / "mark.png", _mark_y(f))
        bells = []
        for name, c in [(f"st_{si}_{ci}", c) for ci, c in enumerate(sg.get("stamps", []))] + [(f"sub_{si}_{ui}", c) for ui, c in enumerate(sg["subs"])]:
            if c.get("snd"):
                ins += ["-i", str(tmp / f"{name}.wav")]
                filt += f";[{i}:a]adelay={round(float(c['a']) * 1000)}:all=1[bell{i}]"
                bells, i = bells + [f"[bell{i}]"], i + 1
        up, gone = (louder.get(snd_of(spec, sg)[0]) or 0) + float(sg.get("up", 0)), float(sg.get("out", 0.2))
        filt += (f";[{last}]format=yuv420p[vo];[{voice}]atrim=start={vs:.3f}:duration={du:.3f},asetpts=PTS-STARTPTS,"
                 + (f"volume={up}dB,alimiter=limit=0.95:level=0," if up else "")
                 + ("" if joined(si - 1, si) else "afade=t=in:st=0:d=0.05,")
                 + ("" if joined(si, si + 1) else f"afade=t=out:st={max(0, du - gone):.3f}:d={min(gone, du):.3f},") + "aresample=48000"
                 + (f",aformat=channel_layouts=stereo[say];[say]{''.join(bells)}amix=inputs={len(bells) + 1}:duration=first:normalize=0[ao]" if bells else "[ao]"))
        sp = tmp / f"seg_{si}.mkv"   # 소리는 끝까지 무손실로 — AAC 조각을 이으면 이음매마다 짧게 빈다
        ff(*ins, "-filter_complex", filt, "-map", "[vo]", "-map", "[ao]", "-t", f"{du:.3f}", "-r", "30",
           *ENC, "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(sp))
        return sp

    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=max(1, min(3, (os.cpu_count() or 2) // 2))) as ex:
        segs = list(ex.map(one_seg, range(len(spec["segs"]))))
    endv, clip = tmp / "seg_end.mkv", e.get("clip")
    more = ["-i", str(clip["src"])] if clip else []      # 끝 화면에 얹는 움직이는 그림(12/31 — 찍는 순간마다 달라지는 QR). QR 칸이 번지지 않게 neighbor 로 맞춘다
    put_clip = (f"[0:v]fps=30[b];[2:v]setpts=PTS-STARTPTS,scale={int(clip['w'])}:-2:flags=neighbor,fps=30[c];"
                f"[b][c]overlay=(W-w)/2:{int(clip['y'])}:eof_action=repeat,format=yuv420p[v]" if clip else "[0:v]format=yuv420p,fps=30[v]")
    ff("-loop", "1", "-framerate", "30", "-i", str(tmp / "end.png"), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", *more, "-t", str(END_SEC),
       "-filter_complex", put_clip, "-map", "[v]", "-map", "1:a", *ENC, "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(endv))
    segs.append(endv)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    reel = out / "news_reel.mp4"
    ff("-f", "concat", "-safe", "0", "-i", str(lst), "-af", "loudnorm=I=-15:TP=-1.5:LRA=11",
       "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(reel))  # loudnorm 은 96k 로 올려 버린다
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(reel)],
                               capture_output=True, text=True).stdout)
    return reel, dur, tmp


def _phone_ui(png):
    """인스타 화면 흉내(920×2000) — 2026-12-25 운영자 아이폰 캡처에서 잰 자리: 위쪽 '릴스 · 친구' 메뉴, 오른쪽 버튼, 아래 계정·캡션·댓글 칸.
    그 전 것(12/07)에는 위쪽 메뉴가 없어 안내 띠가 가리는 걸 놓쳤다."""
    ring = "position:absolute;border:5px solid #fff;border-radius:50%"
    icons = "".join(f"<div style='{ring};left:824px;top:{y}px;width:52px;height:52px'></div>" for y in (1166, 1275, 1383, 1497, 1604))
    faces = "".join(f"<div style='position:absolute;left:{x}px;top:176px;width:46px;height:46px;border-radius:50%;background:{c}'></div>" for x, c in ((520, "#b98"), (556, "#97a"), (592, "#8ab")))
    body = (f"<div style='position:absolute;inset:0;width:920px'>"
            f"<div style='position:absolute;left:78px;top:182px;width:28px;height:28px;border:solid #fff;border-width:0 0 5px 5px;transform:rotate(45deg)'></div>"
            f"<div style='position:absolute;left:284px;top:166px;font-weight:700;font-size:50px;line-height:1.3'>릴스</div>"
            f"<div style='position:absolute;left:416px;top:166px;font-weight:700;font-size:50px;line-height:1.3;color:rgba(255,255,255,.6)'>친구</div>{faces}{icons}"
            "<div style='position:absolute;left:826px;top:1716px;width:46px;height:26px;border:solid #fff;border-width:5px 0'></div>"
            f"<div style='position:absolute;left:37px;top:1613px;width:82px;height:82px;border-radius:50%;background:{ACC}'></div>"
            "<div style='position:absolute;left:137px;top:1630px;font-weight:700;font-size:36px'>edit.h.kr</div>"
            "<div style='position:absolute;left:36px;top:1718px;font-size:33px'>캡션 첫 줄이 여기에 보여요…</div>"
            "<div style='position:absolute;left:0;top:1807px;width:920px;height:193px;background:#0a1014'></div>"
            "<div style='position:absolute;left:36px;top:1830px;width:850px;height:106px;border:2px solid #333;border-radius:53px;padding:28px 44px;font-size:36px'>댓글 추가…</div></div>")
    render([(page(2000, body), 2000, png)], png.parent)


def previews(reel, dur, out, phone_ui=None, times=None):
    """첫 1초 + 구간마다 한 장 + 끝 화면 → 휴대폰처럼 보기(좌우 자름·인스타 버튼). times 가 없으면 고르게 나눈 세 곳."""
    ts = [1.0] + (times or [round(dur * f, 1) for f in (0.3, 0.55, 0.8)]) + [round(dur - 1.0, 1)]
    ui = Path(phone_ui) if phone_ui and Path(phone_ui).exists() else out / "_ui.png"
    if not ui.exists():
        _phone_ui(ui)
    phs = []
    for t in ts:
        fr = out / f"_fr_{t}.png"
        ph = out / f"_ph_{t}.png"
        ff("-ss", str(t), "-i", str(reel), "-frames:v", "1", str(fr))
        ff("-f", "lavfi", "-i", "color=c=black:s=920x2000", "-i", str(fr), "-i", str(ui), "-frames:v", "1",
           "-filter_complex", "[1:v]scale=1020:1812,crop=920:1810:50:2[v];[0:v][v]overlay=0:0[a];[a][2:v]overlay=0:0,scale=460:-1", str(ph))
        phs.append(ph)
    pv = out / "phone_preview.png"
    n = len(phs)
    filt = "".join(f"[{i}]pad=iw+8:ih:0:0:white[p{i}];" for i in range(n - 1)) + "".join(f"[p{i}]" for i in range(n - 1)) + f"[{n - 1}]hstack={n}"
    ff(*sum((["-i", str(p)] for p in phs), []), "-filter_complex", filt, str(pv))
    for p in [*out.glob("_*.png"), *out.glob("r*.html"), out / "render.json", out / "render.js"]:
        p.unlink(missing_ok=True)
    return pv


if __name__ == "__main__":
    argv = [x for x in sys.argv[1:] if x != "--check"]
    spec = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
    out = Path(argv[1]).resolve()            # 브라우저가 file:// 로 읽는다 — 'instagram/키' 처럼 짧게 적으면 미리보기에서 멈췄다(12/29)
    cap = out / "caption.txt"
    bad, tip = check_spec(spec, cap.read_text(encoding="utf-8") if cap.exists() else "")
    for t in tip:
        print("  ·", t)
    past = last_week(out.name)
    if past:   # 운영자 12/08 '젠슨 황 건과 중복이어서 재미없다' · 12/26 '이미 올라갔지 않아?'(다른 행사인데 같은 이야기였다)
        print("  · 지난 7일과 예약된 릴스 — 사람·행사뿐 아니라 이야기까지 같은 편이 있으면 다른 소재로:\n" + "\n".join(f"      {k}  {t}  ({st})" for k, t, st in past))
    if bad:
        print("✗ 원고 점검 — 고쳐서 다시:\n  " + "\n  ".join(bad))
        sys.exit(1)
    if "--check" in sys.argv:
        print("✓ 원고 점검 통과")
        sys.exit(0)
    reel, dur, tmp = build(spec, out)
    mids, t0 = [], 0.0
    for sg in spec["segs"]:
        mids.append(round(t0 + float(sg["du"]) * 0.6, 2))
        t0 += float(sg["du"])
    pv = previews(reel, dur, out, spec.get("phone_ui"), mids[:9])
    print(f"✓ {reel} {dur:.1f}초 · 미리보기 {pv} — 말하는 사람이 잘리지 않았는지 구간마다 본다")
    # 운영자 12/10 '정상적으로 작동하는지 이상 없는지 검수하고 올려 줘' — 멈춤·정지 사진·검은 화면·소리 끊김·음량
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_reel  # noqa: E402
    sys.exit(check_reel.main([str(reel)]))
