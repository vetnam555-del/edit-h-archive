"""카드 v5 시안 — 캐릭터 없이, 사진·큰 글자·숫자 그래픽(매일일보·머니그라피·캐릿 참고). 12/01 호 내용으로."""
import sys
from pathlib import Path
sys.path.insert(0, '/home/user/edit-h-archive/automation')
from edith import fonts
OUT = Path(__file__).resolve().parent
R = Path('/home/user/edit-h-archive')
INK, PAPER, ACC, GRAY = "#0D0C0A", "#F5F1E8", "#FF5233", "#6B665E"
HEAD = ('<!doctype html><meta charset=utf-8><style>' + fonts.font_css() + '''
*{margin:0;padding:0;box-sizing:border-box}html,body{width:1080px;height:1440px}
.c{position:relative;width:1080px;height:1440px;overflow:hidden;font-family:'Pretendard',sans-serif;word-break:keep-all;letter-spacing:-0.035em;-webkit-font-smoothing:antialiased}
.a{position:absolute}
.bar{display:inline-block;padding:6px 22px 10px;line-height:1.12;font-weight:900;margin-top:10px}
</style>''')
M = 64
def photo(p, focus="center"):
    return f"background:url('{(R/p).as_uri()}') {focus}/cover no-repeat"

def logo(color="#fff", dot=ACC, extra=""):
    return f'<div class=a style="left:{M}px;top:56px;font-weight:900;font-size:40px;letter-spacing:-0.01em;color:{color}">EDIT H<span style="color:{dot}">.</span>{extra}</div>'

def cover():
    return HEAD + f'''<div class=c style="{photo('assets/photos/lib-warehouse.jpg','center 55%')}">
<div class=a style="inset:0;background:linear-gradient(180deg,rgba(0,0,0,.55) 0%,rgba(0,0,0,0) 22%,rgba(0,0,0,0) 38%,rgba(0,0,0,.82) 78%,rgba(0,0,0,.9) 100%)"></div>
{logo()}
<div class=a style="right:{M}px;top:64px;font-weight:700;font-size:32px;color:rgba(255,255,255,.92)">12.01 화 · 오늘의 10가지</div>
<div class=a style="left:{M}px;right:{M}px;top:792px">
 <span class=bar style="background:#fff;color:{INK};font-size:96px">내 AI 비서,</span><br>
 <span class=bar style="background:{ACC};color:#fff;font-size:96px">쿠팡엔 못 들어간다?</span>
 <div style="margin-top:34px;font-weight:700;font-size:40px;line-height:1.35;color:#fff">12월 4일부터 승인 없는 AI의<br>접속·주문을 막아요</div>
</div>
<div class=a style="left:{M}px;bottom:58px;font-weight:800;font-size:36px;color:#fff">넘겨서 10가지 보기 →</div>
<div class=a style="right:{M}px;bottom:62px;font-weight:500;font-size:22px;color:rgba(255,255,255,.7)">사진 = Shixart1985 / Wikimedia Commons (CC BY 2.0)</div>
</div>'''

ROWS = [("AI 비서", "승인 없는 AI, 쿠팡 주문 막힌다", True), ("영상 쇼핑", "유튜브 속 G마켓, 영상이 매장 된다", False),
        ("친환경 광고", "'친환경' 한 줄에도 근거 필요", False), ("이직", "자발적 이직 1년 새 30.2%↑", False),
        ("AI 음악", "AI 노래가 음방 1위, 팬들 허탈", False), ("선물하기", "'나에게 선물' 산 사람 900만 명", False),
        ("챗GPT", "대화 7개 중 1개는 인생 상담", False), ("직장 AI", "직원 29% \"AI 도입 방해해 봤다\"", False),
        ("전기차", "브랜드 가리면 BYD, 밝히면 테슬라", False), ("청년 고용", "'쉬었음' 청년 10명 중 8명은 경력자", False)]
def summary():
    rows = ''
    for i, (tag, h, pick) in enumerate(ROWS, 1):
        rows += (f'<div style="display:flex;align-items:center;gap:22px;height:92px;border-top:2px solid rgba(255,255,255,.12)">'
                 f'<div style="width:66px;font-weight:900;font-size:44px;color:{ACC};letter-spacing:-0.02em">{i:02d}</div>'
                 f'<div style="flex:none;font-weight:700;font-size:26px;color:{"#fff" if pick else "rgba(255,255,255,.75)"};'
                 f'{"background:"+ACC+";" if pick else "border:2px solid rgba(255,255,255,.35);"}padding:6px 14px;border-radius:8px">{"PICK · " if pick else ""}{tag}</div>'
                 f'<div style="font-weight:{800 if pick else 700};font-size:36px;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{h}</div></div>')
    return HEAD + f'''<div class=c style="background:{INK}">
{logo()}
<div class=a style="left:{M}px;top:150px;font-weight:900;font-size:92px;color:#fff;line-height:1.05">오늘의 <span style="color:{ACC}">10</span>가지</div>
<div class=a style="left:{M+2}px;top:262px;font-weight:600;font-size:32px;color:rgba(255,255,255,.7)">12월 1일 화요일 · 3분이면 다 읽어요</div>
<div class=a style="left:{M}px;right:{M}px;top:336px">{rows}</div>
<div class=a style="left:{M}px;bottom:58px;font-weight:800;font-size:36px;color:#fff">PICK부터 넘겨 보세요 →</div>
</div>'''

def story():
    return HEAD + f'''<div class=c style="background:#fff">
<div class=a style="left:0;top:0;width:1080px;height:700px;{photo('assets/photos/2026-10-11.jpg','center 60%')}"></div>
<div class=a style="left:0;top:0;width:1080px;height:200px;background:linear-gradient(180deg,rgba(0,0,0,.5),rgba(0,0,0,0))"></div>
{logo()}
<div class=a style="right:{M}px;top:56px;background:{ACC};color:#fff;font-weight:800;font-size:32px;padding:8px 18px">02 · 영상 쇼핑</div>
<div class=a style="left:{M}px;top:612px">
 <span class=bar style="background:{INK};color:#fff;font-size:76px">영상 보다 바로 결제,</span><br>
 <span class=bar style="background:{ACC};color:#fff;font-size:76px">유튜브 속 G마켓</span></div>
<div class=a style="left:{M}px;right:{M}px;top:880px;display:flex;align-items:baseline;gap:26px;border-bottom:3px solid {INK};padding-bottom:22px">
 <div style="font-weight:900;font-size:128px;color:{ACC};letter-spacing:-0.06em;line-height:1">9~45%</div>
 <div style="font-weight:700;font-size:34px;color:{INK};line-height:1.3">크리에이터가 받는<br>판매 수수료</div></div>
<div class=a style="left:{M}px;right:{M}px;top:1068px;font-weight:600;font-size:36px;line-height:1.5;color:#2A2724">
 <div>· 유튜브 쇼핑, 오픈마켓과 첫 연동 — G마켓 상품을 영상에 태그</div>
 <div>· 티빙도 라이브 쇼핑을 열어, 영상이 곧 매장이 돼요</div></div>
<div class=a style="left:{M}px;right:{M}px;top:1222px;background:{PAPER};padding:18px 24px;font-weight:800;font-size:34px;color:{INK}">
 <span style="color:{ACC}">그래서 나는?</span> 태그 상품은 G마켓 앱에서도 값 견주기</div>
<div class=a style="left:{M}px;bottom:44px;font-weight:600;font-size:26px;color:{GRAY}">출처 · 모비인사이드 · 서울경제 11.30</div>
<div class=a style="right:{M}px;bottom:44px;font-weight:600;font-size:22px;color:#9A958C">사진 = 위키미디어 공용</div>
</div>'''

def numbers():
    def bar(label, v, color, strong=False):
        return (f'<div style="display:flex;align-items:center;gap:20px;margin-top:22px">'
                f'<div style="width:190px;font-weight:{800 if strong else 600};font-size:34px;color:{INK}">{label}</div>'
                f'<div style="flex:1;height:64px;background:rgba(13,12,10,.07);position:relative">'
                f'<div style="position:absolute;left:0;top:0;bottom:0;width:{v}%;background:{color}"></div></div>'
                f'<div style="width:150px;text-align:right;font-weight:900;font-size:44px;color:{color if strong else INK}">{v}%</div></div>')
    return HEAD + f'''<div class=c style="background:{PAPER}">
{logo(INK)}
<div class=a style="right:{M}px;top:56px;background:{INK};color:#fff;font-weight:800;font-size:32px;padding:8px 18px">09 · 오늘의 숫자</div>
<div class=a style="left:{M}px;right:{M}px;top:168px;font-weight:900;font-size:88px;line-height:1.1;color:{INK}">브랜드 가리면 <span style="color:{ACC}">BYD</span>,<br>밝히면 테슬라</div>
<div class=a style="left:{M}px;right:{M}px;top:400px;font-weight:600;font-size:34px;line-height:1.4;color:#3A3631">같은 스펙 전기차 3대 — 어떤 차를 사겠냐고 물었더니</div>
<div class=a style="left:{M}px;right:{M}px;top:500px">
 <div style="font-weight:900;font-size:40px;color:{INK}">브랜드를 가렸을 때</div>
 {bar('BYD', 77.3, ACC, True)}
 <div style="font-weight:900;font-size:40px;color:{INK};margin-top:70px">브랜드를 밝혔을 때</div>
 {bar('테슬라', 47.0, INK, True)}{bar('아이오닉', 41.6, '#8C877D')}{bar('BYD', 11.5, ACC)}
</div>
<div class=a style="left:{M}px;right:{M}px;top:1190px;font-weight:800;font-size:36px;line-height:1.4;color:{INK}">값보다 이름 — 가장 싼 차를 고르던 사람들이<br>로고를 보자 마음을 바꿨어요</div>
<div class=a style="left:{M}px;bottom:44px;font-weight:600;font-size:26px;color:{GRAY}">출처 · 오픈서베이 '2026 전기차 브랜드 선호도' 11.30</div>
</div>'''

for n, f in (("v5_cover", cover), ("v5_summary", summary), ("v5_story", story), ("v5_numbers", numbers)):
    (OUT / f"{n}.html").write_text(f(), encoding="utf-8")
print("ok")
