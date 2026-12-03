import sys
from pathlib import Path
sys.path.insert(0, 'automation')
from edith import cards
from edith.fonts import font_css
S = Path(sys.argv[1]); R = Path('.').resolve()
INK, ACC, PAPER = cards.INK, cards.ACC, "#F5F1E8"
css = f"{font_css()}\n{cards.CSS}\n{cards.height_css('2026-12-04')}\n{cards.V5_CSS}"
def head(n, dark=True):
    c = "#fff" if dark else INK; rule = "rgba(255,255,255,.45)" if dark else "rgba(13,12,10,.35)"
    return f'''<div class="a" style="left:64px;right:64px;top:44px;display:flex;justify-content:space-between;align-items:center;padding-bottom:18px;border-bottom:1.5px solid {rule};z-index:5;">
<div style="font-weight:900;font-size:36px;color:{c};">EDIT H<span style="color:{ACC};">.</span><span style="margin-left:16px;font-weight:800;font-size:28px;color:{ACC};">처음 오셨나요?</span></div>
<div style="font-weight:700;font-size:26px;color:{c};opacity:.85;">{n}/4</div></div>'''
covers = ["instagram/2026-12-03/ig/01_edit_h_2026-12-03_cover.jpg", "instagram/2026-12-02/ig/01_edit_h_2026-12-02_cover.jpg",
          "instagram/2026-12-02-trend/ig/01_edit_h_2026-12-02-trend.jpg", "instagram/2026-12-01-v5/ig/" + sorted((R/"instagram/2026-12-01-v5/ig").glob("*.jpg"))[0].name]
cov = [(R / c).as_uri() for c in covers]
nums = [("08:00", "매일 아침, 출근 전에"), ("10가지", "경제·트렌드·마케팅·테크"), ("2곳", "숫자마다 확인한 출처")]
num_html = "".join(f'<div style="border-top:3px solid {ACC if i==0 else "rgba(255,255,255,.35)"};padding-top:22px;"><div style="font-weight:900;font-size:84px;letter-spacing:-0.04em;line-height:1;color:{ACC if i==0 else "#fff"};">{v}</div><div style="margin-top:14px;font-weight:700;font-size:30px;line-height:1.35;color:rgba(255,255,255,.8);">{l}</div></div>' for i,(v,l) in enumerate(nums))
c1 = f'''<section class="card v5" style="background:{INK};">{head(1)}
<div class="body" style="justify-content:center;padding:150px 64px 120px;color:#fff;">
 <div style="font-weight:900;font-size:150px;line-height:1;letter-spacing:-0.04em;">EDIT H<span style="color:{ACC};">.</span></div>
 <div style="margin-top:26px;font-weight:800;font-size:58px;line-height:1.25;letter-spacing:-0.03em;">바쁜 아침을<br>편집합니다</div>
 <div style="margin-top:20px;font-weight:600;font-size:34px;line-height:1.5;color:rgba(255,255,255,.75);">하루치 뉴스 중 꼭 알아야 할 것만 골라<br>8분이면 다 읽게 정리해요</div>
 <div style="margin-top:70px;display:grid;grid-template-columns:repeat(3,1fr);gap:30px;">{num_html}</div>
</div>
<div class="a" style="left:64px;right:64px;bottom:50px;font-weight:800;font-size:30px;color:#fff;text-align:right;">넘겨서 어떤 걸 받는지 보기 →</div></section>'''
tiles = "".join(f'<div style="border-radius:14px;overflow:hidden;box-shadow:0 18px 40px rgba(0,0,0,.45);transform:rotate({r}deg);"><img src="{u}" style="display:block;width:100%;"></div>' for u, r in zip(cov, (-3, 2, 2, -2)))
c2 = f'''<section class="card v5" style="background:{INK};">{head(2)}
<div class="body" style="justify-content:flex-start;padding:150px 64px 120px;color:#fff;">
 <div style="font-weight:800;font-size:32px;color:{ACC};">● 이런 카드가 매일 와요</div>
 <div style="margin-top:16px;font-weight:900;font-size:62px;line-height:1.25;letter-spacing:-0.04em;">표지 한 장이면<br>오늘 무슨 일인지 보여요</div>
 <div style="margin-top:46px;display:grid;grid-template-columns:1fr 1fr;gap:30px 36px;padding:0 150px;">{tiles}</div>
</div></section>'''
credo = [("숫자는 두 곳에서", "서로 다른 매체 2곳에서 같은 값을 확인한 숫자만 써요"),
         ("지갑·일에 닿는 것부터", "사건·정치 다툼보다 내 돈·내 일이 달라지는 소식"),
         ("결론은 한 줄로", "소식마다 '그래서 뭐가 달라지나'를 한 문장으로"),
         ("광고 없이", "협찬·광고 기사 없이 에디터가 직접 골라요")]
cr = "".join(f'<div style="display:flex;gap:28px;align-items:baseline;border-top:2px solid rgba(13,12,10,.15);padding:30px 0;"><div style="flex:none;font-weight:900;font-size:44px;color:{ACC};">{i:02d}</div><div><div style="font-weight:900;font-size:44px;letter-spacing:-0.03em;">{t}</div><div style="margin-top:8px;font-weight:600;font-size:32px;line-height:1.45;color:#3A372F;">{b}</div></div></div>' for i,(t,b) in enumerate(credo,1))
c3 = f'''<section class="card v5" style="background:{PAPER};">{head(3, dark=False)}
<div class="body" style="justify-content:center;padding:150px 64px 120px;color:{INK};">
 <div style="font-weight:800;font-size:32px;color:{ACC};">● EDIT H 가 지키는 것</div>
 <div style="margin-top:16px;font-weight:900;font-size:64px;line-height:1.25;letter-spacing:-0.04em;">빨리보다 <span style="background:{ACC};color:#fff;padding:0 12px;">정확하게</span></div>
 <div style="margin-top:40px;">{cr}</div>
</div></section>'''
ways = [("아침 8시 · 메일", "10가지 전문 + 숫자·출처까지 — 프로필 링크에서 구독"), ("아침 8시 · 인스타", "카드 9장으로 넘겨 보는 오늘의 10가지"), ("저녁 · 인스타", "↗ 지금 뜨는 것 — 오늘 뜬 트렌드 하나")]
wy = "".join(f'<div style="border-top:2px solid rgba(255,255,255,.22);padding:30px 0;"><div style="font-weight:800;font-size:30px;color:{ACC};">{t}</div><div style="margin-top:10px;font-weight:800;font-size:42px;line-height:1.35;">{b}</div></div>' for t,b in ways)
c4 = f'''<section class="card v5" style="background:{INK};">{head(4)}
<div class="body" style="justify-content:center;padding:150px 64px 120px;color:#fff;">
 <div style="font-weight:800;font-size:32px;color:{ACC};">● 받아 보는 법</div>
 <div style="margin-top:16px;font-weight:900;font-size:64px;line-height:1.25;letter-spacing:-0.04em;">하루 두 번,<br>필요한 만큼만</div>
 <div style="margin-top:40px;">{wy}</div>
 <div style="margin-top:46px;background:#fff;color:{INK};border-radius:999px;padding:28px 0;text-align:center;font-weight:900;font-size:38px;">팔로우하고 내일 아침에 받기</div>
 <div style="margin-top:20px;text-align:center;font-weight:600;font-size:28px;color:rgba(255,255,255,.7);">지금 메일 구독하면 연말정산 카드 계산기 선물</div>
</div></section>'''
for n, h in (("i1", c1), ("i2", c2), ("i3", c3), ("i4", c4)):
    (S / f"{n}.html").write_text(f"<!DOCTYPE html><html lang='ko'><head><meta charset='UTF-8'><style>{css}</style></head><body style='margin:0'>{h}</body></html>", encoding="utf-8")
print("ok")
