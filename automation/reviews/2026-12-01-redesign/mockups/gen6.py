"""카드 v6 — 퀄리티 올린 판: 브랜드 색 듀오톤 사진, 잡지식 머리·꼬리줄, 쪽 번호, 0부터 그린 그래프, 글자 단계 정리."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from gen_base import HEAD, INK, PAPER, ACC, M, OUT, R
SUB = "#8C877D"

def duo(p, focus="center", tint=ACC, dark=0.0):
    """흑백으로 바꾼 사진 위에 브랜드 색을 곱해 한 가지 톤으로(어떤 사진이든 같은 계정 느낌)."""
    u = (R / p).as_uri()
    return (f"<div class=a style=\"inset:0;background:url('{u}') {focus}/cover no-repeat;filter:grayscale(1) contrast(1.15) brightness(1.05)\"></div>"
            f'<div class=a style="inset:0;background:{tint};mix-blend-mode:multiply"></div>'
            + (f'<div class=a style="inset:0;background:rgba(13,12,10,{dark})"></div>' if dark else ''))

def masthead(color="#fff", rule="rgba(255,255,255,.45)", page="01/09", pcolor=None):
    return (f'<div class=a style="left:{M}px;right:{M}px;top:52px;display:flex;justify-content:space-between;align-items:baseline;color:{color}">'
            f'<span style="font-weight:900;font-size:40px;letter-spacing:-0.01em">EDIT H<span style="color:{ACC if color != "#fff" else "#fff"}">.</span></span>'
            f'<span style="font-weight:700;font-size:26px;letter-spacing:0.02em">No.159 · 2026.12.01 TUE</span></div>'
            f'<div class=a style="left:{M}px;right:{M}px;top:112px;height:2px;background:{rule}"></div>'
            f'<div class=a style="right:{M}px;bottom:52px;font-weight:700;font-size:26px;color:{pcolor or color};opacity:.8;letter-spacing:0.04em">{page}</div>')

def kicker(t, color="#fff", dot=ACC):
    return f'<div style="font-weight:800;font-size:30px;letter-spacing:0.06em;color:{color}"><span style="display:inline-block;width:16px;height:16px;border-radius:50%;background:{dot};margin-right:12px;vertical-align:2px"></span>{t}</div>'

def cover():
    return HEAD + f'''<div class=c style="background:{INK}">
<div class=a style="left:0;top:0;width:1080px;height:1440px">{duo('assets/photos/lib-warehouse.jpg','center 55%', ACC)}</div>
<div class=a style="inset:0;background:linear-gradient(180deg,rgba(13,12,10,.4) 0%,rgba(13,12,10,0) 22%,rgba(13,12,10,.55) 48%,rgba(13,12,10,.94) 72%)"></div>
{masthead()}
<div class=a style="left:{M}px;right:{M}px;top:760px">{kicker("TODAY'S PICK · AI 비서", "#fff", "#fff")}
 <div style="margin-top:26px;font-weight:900;font-size:112px;line-height:1.04;letter-spacing:-0.05em;color:#fff">내 AI 비서,<br>쿠팡엔 <span style="color:{ACC};background:#fff;padding:0 14px">못 들어간다?</span></div>
 <div style="margin-top:34px;font-weight:600;font-size:38px;line-height:1.42;color:rgba(255,255,255,.88)">12월 4일부터 승인 없는 AI 에이전트의<br>접속·주문을 막아요 — 오늘의 10가지 중 1</div></div>
<div class=a style="left:{M}px;bottom:52px;font-weight:800;font-size:32px;color:#fff">넘겨서 10가지 보기 →</div>
<div class=a style="left:{M}px;right:{M}px;bottom:18px;text-align:right;font-weight:500;font-size:18px;color:rgba(255,255,255,.55)">사진 = Shixart1985 / Wikimedia Commons (CC BY 2.0)</div>
</div>'''

ROWS = [("AI 비서", "승인 없는 AI, 쿠팡 주문 막힌다"), ("영상 쇼핑", "유튜브 속 G마켓, 영상이 매장 된다"),
        ("친환경 광고", "'친환경' 한 줄에도 근거 필요"), ("이직", "자발적 이직 1년 새 30.2%↑"),
        ("AI 음악", "AI 노래가 음방 1위, 팬들 허탈"), ("선물하기", "'나에게 선물' 산 사람 900만 명"),
        ("챗GPT", "대화 7개 중 1개는 인생 상담"), ("직장 AI", "직원 29% \"AI 도입 방해해 봤다\""),
        ("전기차", "브랜드 가리면 BYD, 밝히면 테슬라"), ("청년 고용", "'쉬었음' 청년 10명 중 8명은 경력자")]
def summary():
    rows = ''
    for i, (tag, h) in enumerate(ROWS, 1):
        pick = i == 1
        rows += (f'<div style="display:grid;grid-template-columns:84px 190px 1fr;align-items:center;height:94px;border-bottom:1px solid rgba(255,255,255,.14)">'
                 f'<div style="font-weight:900;font-size:46px;color:{ACC if pick else "rgba(255,255,255,.35)"};letter-spacing:-0.03em;font-variant-numeric:tabular-nums">{i:02d}</div>'
                 f'<div style="font-weight:700;font-size:26px;color:{ACC if pick else "rgba(255,255,255,.6)"};letter-spacing:0.02em">{"PICK" if pick else tag}</div>'
                 f'<div style="font-weight:{800 if pick else 600};font-size:{38 if pick else 35}px;color:#fff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis">{h}</div></div>')
    return HEAD + f'''<div class=c style="background:{INK}">{masthead(page="02/09")}
<div class=a style="left:{M}px;right:{M}px;top:160px">{kicker("TODAY'S 10")}
 <div style="margin-top:18px;font-weight:900;font-size:100px;line-height:1;letter-spacing:-0.05em;color:#fff">오늘의 <span style="color:{ACC}">10</span>가지</div>
 <div style="margin-top:20px;font-weight:600;font-size:30px;color:rgba(255,255,255,.6)">출근길 3분 — 하나씩 넘겨 보세요</div></div>
<div class=a style="left:{M}px;right:{M}px;top:420px;border-top:2px solid rgba(255,255,255,.45)">{rows}</div>
</div>'''

def chart():
    bars = [("AI 노래 '머무르'", 4997, ACC, True), ("아일릿", 4834, "#E9E4DA", False), ("투모로우바이투게더", 4720, "#E9E4DA", False)]
    rows = ''.join(f'<div style="margin-top:30px"><div style="display:flex;justify-content:space-between;align-items:baseline">'
                   f'<span style="font-weight:{800 if s else 600};font-size:32px;color:{"#fff" if s else "rgba(255,255,255,.75)"}">{n}</span>'
                   f'<span style="font-weight:900;font-size:{48 if s else 38}px;color:{c if s else "#fff"};font-variant-numeric:tabular-nums">{v:,}</span></div>'
                   f'<div style="height:{30 if s else 22}px;margin-top:12px;background:rgba(255,255,255,.10)"><div style="height:100%;width:{v/5000*100:.1f}%;background:{c}"></div></div></div>'
                   for n, v, c, s in bars)
    return HEAD + f'''<div class=c style="background:{INK}">{masthead(page="07/09")}
<div class=a style="left:{M}px;right:{M}px;top:160px">{kicker("05 · AI 음악")}
 <div style="margin-top:24px;font-weight:900;font-size:96px;line-height:1.06;letter-spacing:-0.05em;color:#fff">AI 노래가 음방 1위,<br><span style="color:{ACC}">무대엔 가수가 없다</span></div></div>
<div class=a style="left:{M}px;right:{M}px;top:500px">
 <div style="font-weight:700;font-size:28px;color:rgba(255,255,255,.6)">SBS 인기가요 11/29 총점 (5,000점 만점)</div>{rows}
 <div style="display:flex;justify-content:space-between;margin-top:10px;font-weight:600;font-size:22px;color:rgba(255,255,255,.4)"><span>0</span><span>5,000</span></div></div>
<div class=a style="left:{M}px;right:{M}px;top:960px;display:grid;grid-template-columns:1fr 1fr;gap:28px">
 <div style="border-top:3px solid {ACC};padding-top:20px"><div style="font-weight:900;font-size:72px;color:#fff;letter-spacing:-0.04em">4,883</div><div style="font-weight:600;font-size:28px;color:rgba(255,255,255,.7);margin-top:4px">온라인 음원 점수 · 배점 50%</div></div>
 <div style="border-top:3px solid rgba(255,255,255,.35);padding-top:20px"><div style="font-weight:900;font-size:72px;color:#fff;letter-spacing:-0.04em">0</div><div style="font-weight:600;font-size:28px;color:rgba(255,255,255,.7);margin-top:4px">음반·SNS·실시간 투표</div></div></div>
<div class=a style="left:{M}px;right:{M}px;top:1180px;font-weight:700;font-size:34px;line-height:1.45;color:#fff"><span style="color:{ACC}">왜 중요해?</span> 음원 점수만으로 1위 — 순위 기준을 다시 짜자는 목소리가 나와요</div>
<div class=a style="left:{M}px;bottom:52px;font-weight:600;font-size:24px;color:rgba(255,255,255,.5)">출처 · 머니투데이 · 시대신문</div>
</div>'''

def story():
    return HEAD + f'''<div class=c style="background:{PAPER}">
<div class=a style="left:0;top:0;width:1080px;height:640px;overflow:hidden">{duo('assets/photos/ai-office-desk.jpg','center 50%', '#F2A07E')}</div>
<div class=a style="left:0;top:0;width:1080px;height:180px;background:linear-gradient(180deg,rgba(13,12,10,.45),rgba(13,12,10,0))"></div>
{masthead(page="06/09", pcolor=INK)}
<div class=a style="left:{M}px;right:{M}px;top:690px">{kicker("04 · 이직", INK)}
 <div style="margin-top:22px;font-weight:900;font-size:92px;line-height:1.06;letter-spacing:-0.05em;color:{INK}">잘리기 전에<br><span style="color:{ACC}">먼저 나간다?</span></div></div>
<div class=a style="left:{M}px;right:{M}px;top:1000px;display:grid;grid-template-columns:1.1fr 1fr;gap:28px">
 <div style="border-top:3px solid {INK};padding-top:18px"><div style="font-weight:900;font-size:84px;color:{ACC};letter-spacing:-0.05em;line-height:1">+30.2%</div><div style="font-weight:600;font-size:28px;color:#3A3631;margin-top:10px">10월 자발적 이직자 30만5천명 · 1년 새</div></div>
 <div style="border-top:3px solid {INK};padding-top:18px"><div style="font-weight:900;font-size:84px;color:{INK};letter-spacing:-0.05em;line-height:1">31개월</div><div style="font-weight:600;font-size:28px;color:#3A3631;margin-top:10px">도·소매 종사자 연속 감소</div></div></div>
<div class=a style="left:{M}px;right:{M}px;top:1214px;font-weight:700;font-size:32px;line-height:1.45;color:{INK}"><span style="color:{ACC}">그래서 나는?</span> 이직 전, 내 업종 종사자 수가 느는지부터 봐요</div>
<div class=a style="left:{M}px;bottom:52px;font-weight:600;font-size:24px;color:{SUB}">출처 · 고용노동부 사업체노동력조사 · 연합뉴스</div>
</div>'''

for n, f in (("v6_cover", cover), ("v6_summary", summary), ("v6_chart", chart), ("v6_story", story)):
    (OUT / f"{n}.html").write_text(f(), encoding="utf-8")
print("ok")
