"""v7 — 피드백 반영: 표지 A-1(사진+띠), 소식 카드는 A-2(사진 위 절반)·B-2(둥근 사진·형광펜) 섞기, C(사진 없음) 뺌.
v6 의 머리줄·쪽 번호·글자 단계는 유지. '그래서 나는?' 대신 '왜 중요해?'(할 일은 진짜 있을 때만)."""
import sys, os
sys.path.insert(0, os.path.dirname(__file__))
from gen_base import HEAD, INK, PAPER, ACC, M, OUT, R, photo
from gen6 import masthead, kicker, duo, summary
SUB = "#8C877D"

def bars(lines, size=82):
    return ''.join(f'<span class=bar style="background:{bg};color:{fg};font-size:{size}px;letter-spacing:-0.045em">{t}</span><br>' for t, bg, fg in lines)

def cover(duotone=False):
    ph = duo('assets/photos/lib-warehouse.jpg', 'center 55%', ACC) if duotone else f'<div class=a style="inset:0;{photo("assets/photos/lib-warehouse.jpg", "center 55%")}"></div>'
    return HEAD + f'''<div class=c style="background:{INK}"><div class=a style="inset:0">{ph}</div>
<div class=a style="inset:0;background:linear-gradient(180deg,rgba(13,12,10,.5) 0%,rgba(13,12,10,0) 20%,rgba(13,12,10,.1) 45%,rgba(13,12,10,.9) 76%)"></div>
{masthead()}
<div class=a style="left:{M}px;right:{M}px;top:800px">{kicker("TODAY'S PICK · AI 비서", "#fff", ACC)}
 <div style="margin-top:20px">{bars([("내 AI 비서,", "#fff", INK), ("쿠팡엔 못 들어간다?", ACC, "#fff")], 100)}</div>
 <div style="margin-top:26px;font-weight:600;font-size:38px;line-height:1.42;color:rgba(255,255,255,.9)">12월 4일부터 승인 없는 AI의 접속·주문을 막아요</div></div>
<div class=a style="left:{M}px;bottom:52px;font-weight:800;font-size:32px;color:#fff">넘겨서 10가지 보기 →</div>
<div class=a style="left:{M}px;right:{M}px;bottom:18px;text-align:right;font-weight:500;font-size:18px;color:rgba(255,255,255,.55)">사진 = Shixart1985 / Wikimedia Commons (CC BY 2.0)</div></div>'''

def a2():   # 사진 위 절반 + 경계에 걸친 띠 제목 + 큰 숫자
    return HEAD + f'''<div class=c style="background:#fff">
<div class=a style="left:0;top:0;width:1080px;height:700px;{photo('assets/photos/2026-10-11.jpg','center 60%')}"></div>
<div class=a style="left:0;top:0;width:1080px;height:240px;background:linear-gradient(180deg,rgba(13,12,10,.72),rgba(13,12,10,0))"></div>
{masthead(page="05/09", pcolor=INK)}
<div class=a style="left:{M}px;top:560px">{bars([("영상 보다 바로 결제,", INK, "#fff"), ("유튜브 속 G마켓", ACC, "#fff")], 80)}</div>
<div class=a style="left:{M}px;right:{M}px;top:842px">{kicker("02 · 영상 쇼핑", INK)}</div>
<div class=a style="left:{M}px;right:{M}px;top:900px;display:flex;align-items:flex-end;gap:28px;border-bottom:2px solid {INK};padding-bottom:22px">
 <div style="font-weight:900;font-size:124px;color:{ACC};letter-spacing:-0.06em;line-height:.9">9~45%</div>
 <div style="font-weight:700;font-size:32px;color:{INK};line-height:1.3">유튜브 영상 속 G마켓 상품이<br>팔리면 크리에이터가 받는 수수료</div></div>
<div class=a style="left:{M}px;right:{M}px;top:1100px;font-weight:700;font-size:34px;line-height:1.5;color:{INK}">
 <span style="color:{ACC}">왜 중요해?</span> 유튜브는 G마켓, 티빙은 라이브 쇼핑 — 영상 앱이 '보는 곳'에서 '사는 곳'이 되고 있어요</div>
<div class=a style="left:{M}px;bottom:52px;font-weight:600;font-size:24px;color:{SUB}">출처 · 모비인사이드 · 서울경제 11.30</div></div>'''

def b2():   # 종이 바탕 + 둥근 사진 + 형광펜 제목 + 숫자 상자 두 개
    mk = lambda t: f'<span style="background:linear-gradient(180deg,transparent 60%,{ACC}5C 60%)">{t}</span>'
    box = lambda v, l, c: f'<div style="flex:1;background:#fff;border-radius:24px;padding:24px 28px"><div style="font-weight:900;font-size:72px;color:{c};letter-spacing:-0.05em;line-height:1">{v}</div><div style="font-weight:700;font-size:28px;color:{INK};margin-top:12px">{l}</div></div>'
    return HEAD + f'''<div class=c style="background:{PAPER}">{masthead(INK, "rgba(13,12,10,.25)", "06/09")}
<div class=a style="left:{M}px;right:{M}px;top:150px;height:560px;border-radius:36px;overflow:hidden;{photo('assets/photos/ai-office-desk.jpg','center 50%')}"></div>
<div class=a style="left:{M+24}px;top:174px;background:#fff;color:{INK};font-weight:800;font-size:28px;padding:8px 18px;border-radius:999px">04 · 이직</div>
<div class=a style="left:{M}px;right:{M}px;top:752px;font-weight:900;font-size:90px;line-height:1.1;letter-spacing:-0.05em;color:{INK}">잘리기 전에<br>{mk('먼저 나간다?')}</div>
<div class=a style="left:{M}px;right:{M}px;top:990px;display:flex;gap:20px">{box('+30.2%', '자발적 이직자 · 1년 새', ACC)}{box('31개월', '도·소매 종사자 연속 감소', INK)}</div>
<div class=a style="left:{M}px;right:{M}px;top:1196px;font-weight:700;font-size:32px;line-height:1.5;color:{INK}"><span style="color:{ACC}">왜 중요해?</span> 노동부는 대형마트 휴업·무인화를 원인으로 꼽았어요 — 더 좋은 자리로 옮긴 이직만은 아니라는 뜻이에요</div>
<div class=a style="left:{M}px;bottom:52px;font-weight:600;font-size:24px;color:{SUB}">출처 · 고용노동부 사업체노동력조사 · 연합뉴스</div></div>'''

for n, f in (("v7_cover", cover), ("v7_cover_duo", lambda: cover(True)), ("v7_a2", a2), ("v7_b2", b2), ("v7_summary", summary)):
    (OUT / f"{n}.html").write_text(f(), encoding="utf-8")
print("ok")
