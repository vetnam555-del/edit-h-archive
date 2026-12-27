#!/usr/bin/env python3
"""프로필 맨 위에 고정할 소개 게시물 '처음 오셨나요?' 5장(2026-12-23 운영자 '소개 게시물 만들기').

프로필 방문 113번에 링크 누름 3번(28일, metrics/profile.json) — 처음 온 사람이 무엇을 받는지 한눈에 보게 한다.
고정은 API 로 못 해서 운영자가 앱에서 한다. 선물이 바뀌면(config.gift) GIFT 문장을 고쳐 다시 만든다.

  python3 automation/intro_post.py [--out 폴더]     instagram/{KEY}/ 에 ig/01~05 · caption.txt · alt_text.json
올리기: post-instagram.yml mode=post key={KEY} only=carousel. 새 KEY 로 다시 만들면 automation/special/{KEY}.json 에 사진 출처를 먼저 적는다(edith/ai_photos.py)
"""
import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from edith import voice  # noqa: E402
from edith.plain_cards import K_INK, K_TEXT  # noqa: E402
from weekly_recap import _RENDER_JS, _css, H_FEED, ROOT, W, _uri  # noqa: E402

KEY = "2026-12-23-intro"
P = "assets/photos/"
GIFT = "12월에는 연말정산 카드 계산기, 1월부터는 광고비 손익 계산기와 2027 마케팅 달력을 드려요."
ROWS = (("instagram/2026-12-23/ig/01_edit_h_2026-12-23_cover.jpg", "아침 카드", "그날 소식을 사진과 함께 짧게 정리해요"),
        ("instagram/2026-12-23-news2/reel_cover.jpg", "릴스", "화제의 장면에 한국어 자막을 달아요"),
        ("instagram/2026-12-12-recap/ig/01_edit_h_2026-12-12-recap.jpg", "토요일 위클리", "한 주 소식 다섯 가지를 한 장에 모아요"))
CAPTION = f"""뉴스 볼 시간 없는 마케터라면, 아침 8시 메일 한 통만 받아 보세요 ☕

안녕하세요, EDIT H예요. 현직 퍼포먼스 마케터가 플랫폼, 광고, 유통, 소비 소식에서 열 가지를 골라요. 숫자는 기사 두 곳에서 확인하고, 어느 기사에서 봤는지도 적어 둬요.

인스타에는 아침 카드와 릴스, 토요일 위클리가 올라와요.

구독하면 선물도 같이 가요. {GIFT} 구독은 무료이고, 프로필 링크에 있어요.

#마케터 #마케팅뉴스레터 #뉴스레터추천 #마케팅트렌드 #EDITH
"""


def _page(body, css=""):
    return (f'<!DOCTYPE html><html><head><meta charset="utf-8"><style>{_css(H_FEED, False)}'
            f'.p{{margin-top:26px;font-weight:500;font-size:42px;line-height:1.58;color:{K_TEXT}}}'
            f'.mid{{flex:1;display:flex;flex-direction:column;justify-content:center}}.big{{margin-top:0}}{css}</style></head><body><div class="wrap">{body}</div></body></html>')


FOOT = '<div class="foot">EDIT H<b>.</b></div>'


def pages():
    hero = lambda photo, pos, h=790: f"<div class=\"hero\" style=\"height:{h}px;background-image:url('{_uri(P + photo)}');background-position:{pos}\"></div>"
    text = lambda t, p, more="": f'<div class="mid"><div class="big">{t}</div><div class="p">{p}</div>{more}</div>{FOOT}'
    cover = (f"<div class=\"hero\" style=\"height:{H_FEED}px;background-image:url('{_uri(P + 'intro-buried-in-news.jpg')}');background-position:center top\"><i style='background:linear-gradient(180deg,rgba(16,15,13,0) 0,rgba(16,15,13,0) 52%,rgba(16,15,13,.78) 70%,rgba(16,15,13,.9) 100%)'></i>"
             '<div style="bottom:150px"><div class="wk" style="position:static;font-size:40px">처음 오셨나요?</div>'
             '<div class="big" style="position:static;font-size:104px;line-height:1.16;margin-top:12px">뉴스 볼 시간 없는<br>마케터라면</div></div>'
             '<div style="bottom:62px;text-align:center;font-weight:800;font-size:34px">EDIT H<span style="color:#FF5233">.</span></div></div>')
    phone = (f"<div class=\"hero\" style=\"height:790px;background:#2F6BFF;overflow:hidden\"><div style=\"left:250px;right:250px;top:74px;bottom:auto;height:1200px;background:#fff;"
             f"border:14px solid {K_INK};border-radius:58px;overflow:hidden;box-shadow:0 26px 60px rgba(0,0,0,.35)\">"
             f"<div style=\"position:absolute;inset:26px 14px 0;background:url('{_uri(P + 'intro-mail-screen.jpg')}') center top/100% auto no-repeat\"></div></div></div>")
    rows = "".join(f"<div class=\"r\"><div class=\"c\" style=\"background-image:url('{_uri(f)}')\"></div><div><div class=\"t\">{t}</div><div class=\"s\">{s}</div></div></div>" for f, t, s in ROWS)
    return [
        _page(cover),
        _page(phone + text("아침 8시에<br>메일 한 통이 가요", "현직 퍼포먼스 마케터가 고른 소식 열 가지예요.<br>플랫폼, 광고, 유통, 소비 이야기가 많아요.")),
        _page(hero("intro-two-papers.jpg", "center 20%") + text("숫자는 기사<br>두 곳에서 확인해요", "한 기사에만 나온 숫자는 싣지 않아요.<br>어느 기사에서 봤는지도 끝에 적어 둬요.")),
        _page(f'<div class="big" style="margin-top:84px">인스타에는<br>이런 걸 올려요</div><div class="rows">{rows}</div>{FOOT}',
              ".rows{flex:1;display:flex;flex-direction:column;justify-content:space-evenly;margin-top:20px}.r{display:flex;gap:44px;align-items:center}"
              ".c{width:226px;height:301px;flex:none;background-size:cover;background-position:center;border-radius:10px;box-shadow:0 0 0 1px rgba(0,0,0,.08)}.r .t{font-size:54px}.r .s{font-size:38px;margin-top:12px;line-height:1.45}"),
        _page(hero("intro-big-gift.jpg", "center 16%", 660) + text("구독하면<br>선물도 같이 가요", GIFT.replace("계산기, ", "계산기,<br>").replace("계산기와 ", "계산기와<br>"),
              f'<div style="margin-top:36px;background:{K_INK};color:#fff;border-radius:14px;text-align:center;font-weight:700;font-size:38px;line-height:1.1;padding:32px 0">프로필 링크에서 무료로 구독</div>')),
    ]


ALT = ("신문 더미에 어깨까지 파묻혀 커피 잔만 높이 든 사람. 처음 오셨나요? 뉴스 볼 시간 없는 마케터라면",
       "휴대폰에 뜬 EDIT H 메일. 아침 8시에 메일 한 통이 가요. 현직 퍼포먼스 마케터가 고른 소식 열 가지",
       "신문 두 장을 양손에 들고 번갈아 보는 사람. 숫자는 기사 두 곳에서 확인해요",
       "인스타에는 이런 걸 올려요. 아침 카드, 릴스, 토요일 위클리",
       "커다란 선물 상자를 안고 웃는 사람. 구독하면 선물도 같이 가요. 프로필 링크에서 무료로 구독")


def build(out):
    (out / "ig").mkdir(parents=True, exist_ok=True)
    ps = pages()
    for t in [CAPTION, *ps]:   # 카드와 같은 문체 기준 — 긴 줄표·'A가 아니라 B'·못 지킬 '매일'
        hit = [m.group(0) for rx in (voice.DASH, voice.CONTRAST) for m in rx.finditer(t.split("</style>")[-1])]
        if hit or "매일" in t.split("</style>")[-1]:
            raise SystemExit(f"✗ 문체: {hit or '매일'}")
    jobs = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, h in enumerate(ps, 1):
            f = Path(tmp) / f"{i}.html"
            f.write_text(h, encoding="utf-8")
            jobs.append({"html": str(f), "w": W, "h": H_FEED, "out": str(out / "ig" / f"0{i}_edit_h_{KEY}.jpg")})
        r = subprocess.run(["node", "-e", _RENDER_JS, json.dumps(jobs)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode:
        raise SystemExit(r.stderr[-1500:])
    for x in json.loads(r.stdout.strip().splitlines()[-1]):
        if x["sw"] > W or x["sh"] > H_FEED or "Pretendard" not in x["fonts"]:
            raise SystemExit(f"✗ 넘침이나 글꼴 문제: {x}")
    (out / "caption.txt").write_text(CAPTION, encoding="utf-8")
    (out / "alt_text.json").write_text(json.dumps({f"0{i}_edit_h_{KEY}.jpg": a for i, a in enumerate(ALT, 1)}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    import story_plain
    story_plain.build([{"photo": P + "intro-buried-in-news.jpg", "kicker": "처음 오셨나요?", "title": "뉴스 볼 시간 없는\n마케터라면"},
                       {"photo": P + "intro-big-gift.jpg", "title": "소식 열 가지를\n메일로 보내드려요", "text": ["아침 8시에 한 통이에요. 구독하면 선물도 같이 가요.", "프로필 링크에서 무료로 구독할 수 있어요."]}], out)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    a = ap.parse_args()
    print("✓", build(Path(a.out) if a.out else ROOT / "instagram" / KEY))
