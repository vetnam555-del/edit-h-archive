import sys, json, html, subprocess
from pathlib import Path
sys.path.insert(0, 'automation')
from edith.fonts import font_css
R = Path('.').resolve()
cards = [
 ("2/7","02","무슨 일이야?","말 걸면 답하는 안경,\n정식으로 나왔다",
  ["**10일** 한국·미국 동시 정식 출시","젠틀몬스터 × **구글** × **삼성전자**","부산 **신세계 센텀시티**에서도 판매"],
  "근데 왜 안경 회사야?","assets/photos/2026-12-13-evening-2.jpg"),
 ("3/7","03","왜 젠틀몬스터냐면","기술은 빅테크,\n얼굴은 젠틀몬스터",
  ["**구글** — 제미나이 등 소프트웨어","**삼성전자** — 하드웨어 개발·제조","**젠틀몬스터** — 디자인·판매, **16가지**"],
  "숫자로 보면","assets/photos/2026-12-13-evening-3.jpg"),
 ("5/7","05","그래서 나는?","사기 전에 세 가지",
  ["**시연 매장**에서 먼저 써 보기","'**헤이 제미나이**'로 불러 보기","찍기 전 **주변에 먼저 말하기**"],
  "에디터 H 생각은?","assets/photos/2026-12-13-evening-5.jpg"),
]
def hl(s):
    s = html.escape(s)
    import re
    return re.sub(r"\*\*(.+?)\*\*", r"<b style='color:#FF5A36'>\1</b>", s)
css = """*{margin:0;padding:0;box-sizing:border-box}body{font-family:'Pretendard',sans-serif;background:#111}
.card{width:1080px;height:1440px;position:relative;overflow:hidden;background:#0E0E0E}
.ph{position:absolute;left:0;top:0;width:1080px;height:760px;object-fit:cover}
.shade{position:absolute;left:0;top:0;width:1080px;height:200px;background:linear-gradient(rgba(0,0,0,.55),rgba(0,0,0,0))}
.hd{position:absolute;left:64px;right:64px;top:52px;display:flex;justify-content:space-between;align-items:center;color:#fff;font-weight:800;font-size:30px}
.pill{background:#FF5A36;color:#fff;border-radius:999px;padding:8px 22px;font-size:26px;margin-left:18px}
.body{position:absolute;left:0;right:0;top:760px;bottom:0;padding:44px 64px 0;color:#fff;display:flex;flex-direction:column}
.no{font-weight:900;font-size:120px;line-height:1;color:#FF5A36;letter-spacing:-0.04em}
.lb{font-weight:700;font-size:30px;color:#bbb;margin-left:22px}
.tt{margin-top:22px;font-weight:900;font-size:68px;line-height:1.2;letter-spacing:-0.04em}
.ln{margin-top:26px;border-top:2px solid #333}
.li{font-weight:700;font-size:38px;line-height:1.3;padding:16px 0;border-bottom:1px solid #2a2a2a}
.nx{position:absolute;left:64px;bottom:96px;color:#FF5A36;font-weight:800;font-size:34px}
.ft{position:absolute;left:64px;bottom:40px;color:#888;font-size:22px}"""
secs = []
for pg,no,lb,tt,lines,nx,ph in cards:
    secs.append(f"<section class='card'><img class='ph' src='{(R/ph).as_uri()}'><div class='shade'></div>"
      f"<div class='hd'><div style='display:flex;align-items:center'>EDIT H.<span class='pill'>◆ 오늘의 리드</span></div><div>12.13 SUN · {pg}</div></div>"
      f"<div class='body'><div style='display:flex;align-items:baseline'><span class='no'>{no}</span><span class='lb'>{lb}</span></div>"
      f"<div class='tt'>{html.escape(tt).replace(chr(10),'<br>')}</div><div class='ln'>"
      + "".join(f"<div class='li'>{hl(l)}</div>" for l in lines) +
      f"</div></div><div class='nx'>{html.escape(nx)} →</div><div class='ft'>출처 · 스포츠서울 · 국제신문</div></section>")
Path('tmp_out/e7').mkdir(parents=True, exist_ok=True)
hp = R/'tmp_out/e7/mock.html'
hp.write_text(f"<!DOCTYPE html><html lang='ko'><head><meta charset='UTF-8'><style>{font_css()}\n{css}</style></head><body>{''.join(secs)}</body></html>", encoding='utf-8')
r = subprocess.run(['node','automation/render_cards.cjs',str(hp),'tmp_out/e7','m1.png','m2.png','m3.png'],capture_output=True,text=True)
print(r.stdout[-800:], r.stderr[-800:])
from PIL import Image, ImageDraw, ImageFont
cur = [Image.open(f'instagram/2026-12-13-evening/ig/0{i}_edit_h_2026-12-13-evening.jpg').convert('RGB') for i in (2,3,5)]
new = [Image.open(f'tmp_out/e7/m{i}.png').convert('RGB') for i in (1,2,3)]
s=0.5; w,h=int(1080*s),int(1440*s); top=70; gap=16
out = Image.new('RGB',(w*3+gap*4, (h+top)*2+gap*2),'white')
f = ImageFont.truetype('/usr/share/fonts/truetype/nanum/NanumGothicBold.ttf',34)
d = ImageDraw.Draw(out)
for row,(imgs,lab) in enumerate([(cur,'지금 양식 (오늘 저녁 2·3·5장)'),(new,'2번 시안: 위 사진 + 아래 검정 띠')]):
    y0 = row*(h+top+gap)+gap
    d.text((gap,y0+14),lab,fill='#111',font=f)
    for i,im in enumerate(imgs):
        out.paste(im.resize((w,h)),(gap+i*(w+gap),y0+top))
Path('/tmp/edh').mkdir(exist_ok=True)
out.save('tmp_out/e7/compare.jpg',quality=88); print(out.size)
