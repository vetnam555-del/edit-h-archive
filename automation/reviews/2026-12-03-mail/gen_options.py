import sys, json, re, html
from pathlib import Path
sys.path.insert(0, 'automation')
from edith.fonts import font_css
S = Path(sys.argv[1]); R = Path('.').resolve()
d = json.load(open('content/2026-12-03.json'))
bi, items = d['big_issue'], d['items']
ACC, INK = "#FF5233", "#0D0C0A"
def md(t):
    t = html.escape(str(t)); return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
def short(x): return x.get('short') or x.get('title')
lst = [("PICK", bi.get('short') or "투자 전설 버핏, 96세로 별세")] + [(f"{i:02d}", short(it)) for i, it in enumerate(items, 2)]
lead = d['lead']; title = "평생 아침은 맥도날드,<br>버핏이 떠났다"
it = items[0]; body = it['body'].split("\n\n")
heads = it.get('heads') or []
src = " · ".join(s['name'] for s in it['sources'])
mascot = (R / "assets/mascot/avatar-192.png").as_uri()

def page(body_html, bg):
    return f"""<!DOCTYPE html><html lang="ko"><head><meta charset="UTF-8"><style>{font_css()}
body{{margin:0;background:{bg};font-family:Pretendard,sans-serif;color:{INK};letter-spacing:-0.02em;-webkit-font-smoothing:antialiased}}
p{{margin:0}} b{{font-weight:800}}</style></head><body>{body_html}</body></html>"""

# ---- A: 에디토리얼 미니멀 ----
la = "".join(f'<tr><td style="padding:11px 0;border-top:1px solid #E4E1DA;width:46px;font-weight:800;font-size:13px;color:{ACC if n=="PICK" else "#9A958A"};vertical-align:top">{n}</td><td style="padding:11px 0;border-top:1px solid #E4E1DA;font-weight:700;font-size:15.5px;line-height:1.4">{html.escape(t)}</td></tr>' for n, t in lst)
A = f'''<div style="max-width:390px;margin:0 auto;padding:26px 22px 40px;background:#FAF9F6">
<div style="display:flex;justify-content:space-between;align-items:baseline;border-bottom:2px solid {INK};padding-bottom:10px">
 <div style="font-weight:900;font-size:20px">EDIT H<span style="color:{ACC}">.</span></div><div style="font-weight:700;font-size:11.5px;color:#6B665E">No.161 · 2026.12.03 THU</div></div>
<div style="margin-top:34px;font-weight:800;font-size:12px;color:{ACC};letter-spacing:.04em">TODAY'S EDIT</div>
<div style="margin-top:10px;font-weight:900;font-size:31px;line-height:1.22;letter-spacing:-0.04em">{title}</div>
<p style="margin-top:16px;font-size:15.5px;line-height:1.75;color:#3A372F">{md(lead)}</p>
<div style="margin-top:12px;font-size:12px;color:#9A958A">읽는 시간 8분 · 코스피 5,284 ▲1.2% · 나스닥 24,800 ▲1.3%</div>
<div style="margin-top:36px;font-weight:900;font-size:13px;letter-spacing:.06em">( 오늘의 10가지 )</div>
<table style="width:100%;border-collapse:collapse;margin-top:10px;border-bottom:1px solid #E4E1DA">{la}</table>
<div style="margin-top:46px;display:flex;align-items:center;gap:10px"><div style="font-weight:900;font-size:13px;letter-spacing:.06em">( 01 ) H PICK</div><div style="flex:1;height:1px;background:{INK}"></div></div>
<div style="margin-top:14px;font-weight:900;font-size:24px;line-height:1.3;letter-spacing:-0.03em">워런 버핏 96세 별세,<br>버크셔는 에이블 체제로</div>
<div style="margin-top:20px;display:flex;align-items:flex-end;gap:12px"><div style="font-weight:900;font-size:64px;line-height:.9;color:{ACC};letter-spacing:-0.05em">96<span style="font-size:30px">세</span></div><div style="font-size:12.5px;color:#6B665E;padding-bottom:6px">12월 1일 별세<br>버크셔 해서웨이·한국경제</div></div>
<div style="margin-top:22px;font-weight:800;font-size:15px">왜 다들 그를 기억해?</div>
<p style="margin-top:8px;font-size:15.5px;line-height:1.75;color:#3A372F">{md(bi['why'][0] if isinstance(bi['why'], list) else bi['why'])}</p>
<div style="margin-top:18px;border-left:3px solid {ACC};padding:2px 0 2px 14px;font-weight:800;font-size:16px;line-height:1.55">{md(bi['insight'])}</div>
<div style="margin-top:46px;display:flex;align-items:center;gap:10px"><div style="font-weight:900;font-size:13px;letter-spacing:.06em">( 02 ) 대출 금리</div><div style="flex:1;height:1px;background:{INK}"></div></div>
<div style="margin-top:14px;font-weight:900;font-size:22px;line-height:1.32;letter-spacing:-0.03em">{html.escape(it['title'])}</div>
<div style="margin-top:16px;font-weight:800;font-size:15px">{html.escape(heads[0]) if heads else ""}</div>
<p style="margin-top:8px;font-size:15.5px;line-height:1.75;color:#3A372F">{md(body[0])}</p>
<div style="margin-top:18px;border-left:3px solid {ACC};padding:2px 0 2px 14px;font-weight:800;font-size:16px;line-height:1.55">{md(it['insight'])}</div>
<div style="margin-top:12px;font-size:12px;color:#9A958A">✓ 출처 2곳 확인 · {src}</div>
</div>'''
# ---- B: 다크 머리 + 카드 ----
lb = "".join(f'<div style="display:flex;gap:12px;padding:10px 0;border-top:1px solid rgba(255,255,255,.14)"><div style="width:40px;font-weight:900;font-size:13px;color:{ACC if n=="PICK" else "rgba(255,255,255,.5)"}">{n}</div><div style="font-weight:700;font-size:15px;color:#fff;line-height:1.4">{html.escape(t)}</div></div>' for n, t in lst)
card = lambda inner: f'<div style="margin-top:16px;background:#fff;border-radius:18px;padding:22px 20px;box-shadow:0 1px 3px rgba(0,0,0,.06)">{inner}</div>'
B = f'''<div style="max-width:390px;margin:0 auto;background:#F2F1EE">
<div style="background:{INK};padding:26px 22px 30px;color:#fff">
 <div style="display:flex;justify-content:space-between;align-items:baseline"><div style="font-weight:900;font-size:20px">EDIT H<span style="color:{ACC}">.</span></div><div style="font-weight:700;font-size:11.5px;color:rgba(255,255,255,.6)">No.161 · 12.03 THU · 8분</div></div>
 <div style="margin-top:30px;font-weight:900;font-size:30px;line-height:1.24;letter-spacing:-0.04em">평생 아침은 맥도날드,<br><span style="color:{ACC}">버핏이 떠났다</span></div>
 <p style="margin-top:14px;font-size:14.5px;line-height:1.7;color:rgba(255,255,255,.75)">{md(lead)}</p>
 <div style="margin-top:24px;font-weight:800;font-size:12px;color:{ACC};letter-spacing:.06em">TODAY'S 10</div>
 <div style="margin-top:8px">{lb}</div>
</div>
<div style="padding:6px 16px 40px">
{card(f"""<div style="display:flex;gap:6px"><span style="background:{INK};color:#fff;font-weight:800;font-size:11.5px;padding:4px 9px;border-radius:6px">01 · H PICK</span></div>
<div style="margin-top:12px;font-weight:900;font-size:22px;line-height:1.32;letter-spacing:-0.03em">워런 버핏 96세 별세,<br>버크셔는 에이블 체제로</div>
<div style="margin-top:16px;background:#FFF1EC;border-radius:14px;padding:16px;display:flex;align-items:flex-end;gap:12px"><div style="font-weight:900;font-size:52px;line-height:.9;color:{ACC}">96<span style="font-size:24px">세</span></div><div style="font-size:12.5px;color:#6B665E">12월 1일 별세 · 하루 콜라 5캔</div></div>
<div style="margin-top:18px;font-weight:800;font-size:15px">왜 다들 그를 기억해?</div>
<p style="margin-top:6px;font-size:15px;line-height:1.72;color:#3A372F">{md(bi['why'][0] if isinstance(bi['why'], list) else bi['why'])}</p>
<div style="margin-top:16px;font-weight:800;font-size:15.5px;line-height:1.55">→ {md(bi['insight'])}</div>""")}
{card(f"""<span style="background:#EDEBE6;font-weight:800;font-size:11.5px;padding:4px 9px;border-radius:6px">02 · 대출 금리</span>
<div style="margin-top:12px;font-weight:900;font-size:20px;line-height:1.35;letter-spacing:-0.03em">{html.escape(it['title'])}</div>
<div style="margin-top:14px;font-weight:800;font-size:15px">{html.escape(heads[0]) if heads else ""}</div>
<p style="margin-top:6px;font-size:15px;line-height:1.72;color:#3A372F">{md(body[0])}</p>
<div style="margin-top:14px;font-weight:800;font-size:15.5px;line-height:1.55">→ {md(it['insight'])}</div>
<div style="margin-top:10px;font-size:12px;color:#9A958A">✓ 출처 2곳 확인 · {src}</div>""")}
</div></div>'''
(S / "A.html").write_text(page(A, "#FAF9F6"), encoding="utf-8")
(S / "B.html").write_text(page(B, "#F2F1EE"), encoding="utf-8")
print("ok")
