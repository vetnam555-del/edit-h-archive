import sys
from pathlib import Path
sys.path.insert(0,'automation')
import news_clip as nc
D=Path(sys.argv[1]); tmp=Path(sys.argv[2]); tmp.mkdir(parents=True,exist_ok=True)
Y="#F5C542"; G="#9A968E"
base="<div style='position:absolute;inset:0;background:radial-gradient(ellipse at 50% 38%,#22201a 0%,#0b0a08 72%)'></div>"
def card(inner): return nc.page(1000, base+inner, "#0b0a08")
def search(q, sub=""):
    return card(f"<div style='position:absolute;left:90px;right:90px;top:330px;height:120px;border-radius:60px;background:#fff;display:flex;align-items:center;padding:0 46px;box-shadow:0 10px 40px rgba(0,0,0,.5)'>"
                f"<div style='width:44px;height:44px;border:7px solid #777;border-radius:50%;position:relative;margin-right:30px'></div>"
                f"<div style='font-size:50px;font-weight:800;color:#222;letter-spacing:-0.03em'>{q}<span style='color:{Y}'>|</span></div></div>"
                f"<div style='position:absolute;left:0;right:0;top:520px;text-align:center;font-size:36px;font-weight:700;color:{G}'>{sub}</div>")
def ranks(rows, title=""):
    r="".join(f"<div style='display:flex;align-items:center;margin:26px 0'><div style='width:150px;text-align:right;font-size:92px;font-weight:900;color:{Y if hl else '#6B675F'};letter-spacing:-0.04em'>{n}</div>"
              f"<div style='margin-left:44px;font-size:{80 if hl else 70}px;font-weight:900;letter-spacing:-0.04em;color:{'#fff' if hl else '#D8D3CA'}'>{w}</div></div>" for n,w,hl in rows)
    return card(f"<div style='position:absolute;left:0;right:0;top:170px;text-align:center;font-size:34px;font-weight:700;color:{G}'>{title}</div>"
                f"<div style='position:absolute;left:120px;right:60px;top:{300 if len(rows)>=3 else 370}px'>{r}</div>")
def big(top, word, bottom, wsize=150):
    return card(f"<div style='position:absolute;left:0;right:0;top:250px;text-align:center'>"
                f"<div style='font-size:40px;font-weight:700;color:{G}'>{top}</div>"
                f"<div style='margin-top:20px;font-size:{wsize}px;font-weight:900;letter-spacing:-0.05em;color:{Y};line-height:1.1'>{word}</div>"
                f"<div style='margin-top:26px;font-size:44px;font-weight:800'>{bottom}</div></div>")
def timeline():
    steps=[("1월","두쫀쿠"),("3월","버터떡"),("4월","우베"),("늦여름","피자설기"),("10월","한정선")]
    r="".join(f"<div style='display:flex;align-items:center;margin:20px 0'><div style='width:200px;text-align:right;font-size:40px;font-weight:700;color:{G}'>{m}</div>"
              f"<div style='width:26px;height:26px;border-radius:50%;background:{Y};margin:0 36px'></div>"
              f"<div style='font-size:66px;font-weight:900;letter-spacing:-0.04em'>{w}{'<span style=\"font-size:34px;color:'+Y+';margin-left:16px\">검색 150배↑</span>' if w=='우베' else ''}</div></div>" for m,w in steps)
    return card(f"<div style='position:absolute;left:0;right:0;top:100px;text-align:center;font-size:36px;font-weight:700;color:{G}'>올해 디저트 검색어 흐름</div>"
                f"<div style='position:absolute;left:60px;right:40px;top:220px'>{r}</div>")
jobs=[
 (search("올해 1위 검색어는", "구글코리아 '2026 올해의 검색어'(12.9)"),"q1.png"),
 (big("기준은 검색량이 아니라","전년 대비 증가 폭","얼마나 '갑자기' 많이 찾았나", 100),"q2.png"),
 (ranks([("10","홍명보",False),("9","연금",False),("8","태풍",False)],"종합 인기 검색어"),"r10.png"),
 (big("종합 인기 검색어 7위","클로드","AI 도구 부문에선 2위", 170),"r7.png"),
 (ranks([("6","동계올림픽",False),("5","SK하이닉스",False),("4","삼성전자",False)],"종합 인기 검색어"),"r6.png"),
 (big("둘을 묶은 말까지 검색어에","삼전닉스","삼성전자 + SK하이닉스"),"samjeon.png"),
 (ranks([("3","민생지원금",False),("2","2026 FIFA 월드컵",False)],"종합 인기 검색어"),"r3.png"),
 (big("종합 인기 검색어 1위","?","연예인도, 월드컵도 아니다", 230),"r1q.png"),
 (big("종합 1위 · AI 도구 부문도 1위","제미나이","구글의 AI", 190),"r1.png"),
 (big("코딩 AI 도구 검색","90배↑","작년보다 — '바이브코딩' 열풍"),"vibe.png"),
 (big("바이브코딩으로 만든 온라인 절 '산사'","사흘 60만 명","26세 취업준비생이 만들었다", 140),"sansa.png"),
 (timeline(),"dessert.png"),
 (big("'뜻&밈' 검색 1위","밤티","여러분은 뜻 아세요?", 190),"bamti.png"),
]
nc.render([(h,1000,D/f) for h,f in jobs],tmp)
print("ok",len(jobs))
