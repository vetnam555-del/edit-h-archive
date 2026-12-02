"""카드 v5 추가 시안 — B 캐릿형 · C 머니그라피형 · D 매일일보 풀사진형(표지 + 소식 카드 하나씩)."""
import sys
sys.path.insert(0, __import__('os').path.dirname(__file__))
from gen_base import HEAD, INK, PAPER, ACC, GRAY, M, photo, logo, OUT

def marker(t):  # 형광펜 밑줄
    return f'<span style="background:linear-gradient(180deg,transparent 58%,{ACC}66 58%)">{t}</span>'

# ── B 캐릿형: 밝은 종이 바탕 · 둥근 사진 · 형광펜 강조 ───────────────────────
def b_cover():
    return HEAD + f'''<div class=c style="background:{PAPER}">
{logo(INK)}<div class=a style="right:{M}px;top:64px;font-weight:700;font-size:30px;color:{GRAY}">12.01 화 · 오늘의 10가지</div>
<div class=a style="left:{M}px;right:{M}px;top:150px;height:700px;border-radius:40px;{photo('assets/photos/lib-warehouse.jpg','center 55%')}"></div>
<div class=a style="left:{M+28}px;top:178px;background:#fff;color:{INK};font-weight:800;font-size:30px;padding:10px 20px;border-radius:999px">오늘의 PICK · AI 비서</div>
<div class=a style="left:{M}px;right:{M}px;top:900px;font-weight:900;font-size:100px;line-height:1.12;color:{INK}">내 AI 비서,<br>{marker('쿠팡엔 못 들어간다?')}</div>
<div class=a style="left:{M}px;right:{M}px;top:1150px;font-weight:600;font-size:38px;line-height:1.4;color:#3A3631">12월 4일부터 승인 없는 AI의 접속·주문을 막아요</div>
<div class=a style="left:{M}px;bottom:56px;font-weight:800;font-size:34px;color:{INK}">넘겨서 10가지 보기 →</div>
<div class=a style="right:{M}px;bottom:60px;font-weight:500;font-size:22px;color:#9A958C">사진 = Shixart1985 / Wikimedia Commons (CC BY 2.0)</div></div>'''

def b_story():
    return HEAD + f'''<div class=c style="background:{PAPER}">
{logo(INK)}<div class=a style="right:{M}px;top:56px;background:{INK};color:#fff;font-weight:800;font-size:30px;padding:8px 18px;border-radius:999px">04 · 이직</div>
<div class=a style="left:{M}px;right:{M}px;top:150px;height:540px;border-radius:40px;{photo('assets/photos/ai-office-desk.jpg','center 50%')}"></div>
<div class=a style="left:{M}px;right:{M}px;top:740px;font-weight:900;font-size:84px;line-height:1.12;color:{INK}">잘리기 전에<br>{marker('먼저 나간다?')}</div>
<div class=a style="left:{M}px;right:{M}px;top:976px;display:flex;gap:24px">
 <div style="flex:1;background:#fff;border-radius:28px;padding:26px 30px"><div style="font-weight:900;font-size:76px;color:{ACC};letter-spacing:-0.05em">+30.2%</div><div style="font-weight:700;font-size:30px;color:{INK};margin-top:6px">자발적 이직자 · 1년 새</div></div>
 <div style="flex:1;background:#fff;border-radius:28px;padding:26px 30px"><div style="font-weight:900;font-size:76px;color:{INK};letter-spacing:-0.05em">31개월</div><div style="font-weight:700;font-size:30px;color:{INK};margin-top:6px">도·소매 종사자 연속 감소</div></div></div>
<div class=a style="left:{M}px;right:{M}px;top:1206px;font-weight:700;font-size:34px;line-height:1.45;color:#3A3631">대형마트 휴업·무인화로 구조조정 전에 먼저 나간 사람도 '자발적'으로 잡혀요</div>
<div class=a style="left:{M}px;bottom:44px;font-weight:600;font-size:26px;color:{GRAY}">출처 · 고용노동부 사업체노동력조사 · 연합뉴스</div></div>'''

# ── C 머니그라피형: 숫자가 주인공 · 진한 색 바탕 · 그래프 ─────────────────────
def c_cover():
    return HEAD + f'''<div class=c style="background:{ACC}">
{logo("#fff", INK)}<div class=a style="right:{M}px;top:64px;font-weight:700;font-size:30px;color:rgba(255,255,255,.9)">12.01 화 · 오늘의 10가지</div>
<div class=a style="left:{M}px;top:200px;font-weight:800;font-size:40px;color:{INK}">오늘의 PICK — 이날부터 막혀요</div>
<div class=a style="left:{M-8}px;top:250px;font-weight:900;font-size:300px;line-height:1;color:#fff;letter-spacing:-0.07em">12.4</div>
<div class=a style="left:{M}px;right:{M}px;top:600px;height:4px;background:{INK}"></div>
<div class=a style="left:{M}px;right:{M}px;top:650px;font-weight:900;font-size:104px;line-height:1.1;color:{INK}">승인 없는 AI,<br>쿠팡 주문 막힌다</div>
<div class=a style="left:{M}px;right:{M}px;top:920px;font-weight:700;font-size:38px;line-height:1.45;color:#fff">쿠팡이 바꾼 AI 이용정책 — 서면 승인 없는 AI 에이전트는<br>접속·정보 수집에 더해 주문·결제까지 못 해요</div>
<div class=a style="left:{M}px;right:{M}px;top:1110px;display:flex;gap:18px">
 {''.join(f'<div style="flex:1;border:3px solid {INK};padding:18px 20px"><div style="font-weight:900;font-size:44px;color:{INK}">{v}</div><div style="font-weight:700;font-size:26px;color:{INK};margin-top:4px">{l}</div></div>' for v, l in (("12월 4일", "새 정책 시행"), ("서면 승인", "AI 접속에 먼저 필요"), ("주문·결제", "정보 수집 말고도 제한")))}</div>
<div class=a style="left:{M}px;bottom:56px;font-weight:800;font-size:34px;color:{INK}">넘겨서 10가지 보기 →</div></div>'''

def c_story():
    bars = [("AI 노래 '머무르'", 4997, ACC), ("아일릿", 4834, "#FFFFFF"), ("투모로우바이투게더", 4720, "#FFFFFF")]
    lo = 4500
    rows = ''.join(f'<div style="margin-top:34px"><div style="display:flex;justify-content:space-between;font-weight:800;font-size:34px;color:{c if c == ACC else "#fff"}"><span>{n}</span><span>{v:,}점</span></div>'
                   f'<div style="height:44px;margin-top:12px;background:rgba(255,255,255,.12)"><div style="height:100%;width:{(v-lo)/(5000-lo)*100:.0f}%;background:{c}"></div></div></div>'
                   for n, v, c in bars)
    return HEAD + f'''<div class=c style="background:{INK}">
{logo()}<div class=a style="right:{M}px;top:56px;background:{ACC};color:#fff;font-weight:800;font-size:30px;padding:8px 18px">05 · AI 음악</div>
<div class=a style="left:{M}px;right:{M}px;top:170px;font-weight:900;font-size:88px;line-height:1.12;color:#fff">AI 노래가 음방 1위,<br><span style="color:{ACC}">가수가 없다</span></div>
<div class=a style="left:{M}px;right:{M}px;top:420px;font-weight:600;font-size:34px;color:rgba(255,255,255,.75)">SBS 인기가요 11/29 총점 — 지상파 음악방송 첫 AI 1위</div>
<div class=a style="left:{M}px;right:{M}px;top:480px">{rows}</div>
<div class=a style="left:{M}px;right:{M}px;top:930px;display:flex;gap:24px">
 <div style="flex:1;border-top:4px solid {ACC};padding-top:18px"><div style="font-weight:900;font-size:64px;color:#fff">4,883점</div><div style="font-weight:700;font-size:28px;color:rgba(255,255,255,.75)">온라인 음원 점수(배점 50%)</div></div>
 <div style="flex:1;border-top:4px solid rgba(255,255,255,.4);padding-top:18px"><div style="font-weight:900;font-size:64px;color:#fff">0점</div><div style="font-weight:700;font-size:28px;color:rgba(255,255,255,.75)">음반·SNS·실시간 투표</div></div></div>
<div class=a style="left:{M}px;right:{M}px;top:1150px;font-weight:700;font-size:34px;line-height:1.45;color:#fff">멜로디·보컬은 음악 AI '수노'가, 기획·작사는 사람이 — 순위 기준을 다시 짜자는 목소리가 나와요</div>
<div class=a style="left:{M}px;bottom:44px;font-weight:600;font-size:26px;color:rgba(255,255,255,.55)">출처 · 머니투데이 · 시대신문</div></div>'''

# ── D 매일일보 풀사진형: 사진 가득 · 가운데 띠 제목 ──────────────────────────
def d_cover():
    return HEAD + f'''<div class=c style="{photo('assets/photos/lib-warehouse.jpg','center 55%')}">
<div class=a style="inset:0;background:linear-gradient(180deg,rgba(0,0,0,.5) 0%,rgba(0,0,0,.15) 30%,rgba(0,0,0,.25) 55%,rgba(0,0,0,.85) 100%)"></div>
<div class=a style="left:0;right:0;top:56px;text-align:center;font-weight:900;font-size:40px;color:#fff">EDIT H<span style="color:{ACC}">.</span></div>
<div class=a style="left:0;right:0;top:112px;text-align:center;font-weight:700;font-size:28px;color:rgba(255,255,255,.85)">12월 1일 화요일 · 오늘의 10가지</div>
<div class=a style="left:0;right:0;top:860px;text-align:center">
 <span class=bar style="background:{INK};color:#fff;font-size:88px">내 AI 비서,</span><br>
 <span class=bar style="background:#fff;color:{INK};font-size:88px">쿠팡엔 <span style="color:{ACC}">못 들어간다?</span></span></div>
<div class=a style="left:0;right:0;top:1130px;text-align:center;font-weight:700;font-size:36px;color:#fff">12월 4일부터 승인 없는 AI 접속·주문 제한</div>
<div class=a style="left:0;right:0;bottom:60px;text-align:center;font-weight:800;font-size:32px;color:#fff">넘겨서 10가지 보기 →</div>
<div class=a style="right:{M}px;bottom:24px;font-weight:500;font-size:20px;color:rgba(255,255,255,.65)">사진 = Shixart1985 / Wikimedia Commons (CC BY 2.0)</div></div>'''

def d_story():
    return HEAD + f'''<div class=c style="{photo('assets/photos/ai-office-desk.jpg','center 50%')}">
<div class=a style="inset:0;background:linear-gradient(180deg,rgba(0,0,0,.45) 0%,rgba(0,0,0,0) 25%,rgba(0,0,0,.2) 45%,rgba(0,0,0,.88) 78%)"></div>
{logo()}<div class=a style="right:{M}px;top:56px;background:{ACC};color:#fff;font-weight:800;font-size:30px;padding:8px 18px">04 · 이직</div>
<div class=a style="left:{M}px;top:690px">
 <span class=bar style="background:#fff;color:{INK};font-size:80px">잘리기 전에 먼저 나간다?</span><br>
 <span class=bar style="background:{ACC};color:#fff;font-size:80px">자발적 이직 30.2%↑</span></div>
<div class=a style="left:{M}px;right:{M}px;top:960px;font-weight:700;font-size:36px;line-height:1.5;color:#fff">
 <div>· 10월 자발적 이직자 30만5천명 — 1년 새 30.2% 늘었어요</div>
 <div>· 대형마트 휴업·무인화 탓, 도·소매 종사자 31개월 연속 감소</div>
 <div>· 구조조정 전에 먼저 나가도 통계엔 '자발적'으로 잡혀요</div></div>
<div class=a style="left:{M}px;right:{M}px;top:1196px;border:3px solid #fff;padding:16px 22px;font-weight:800;font-size:32px;color:#fff"><span style="color:{ACC}">그래서 나는?</span> 이직 전, 내 업종 종사자 수가 느는지부터</div>
<div class=a style="left:{M}px;bottom:40px;font-weight:600;font-size:24px;color:rgba(255,255,255,.65)">출처 · 고용노동부 · 연합뉴스</div></div>'''

for n, f in (("b_cover", b_cover), ("b_story", b_story), ("c_cover", c_cover), ("c_story", c_story), ("d_cover", d_cover), ("d_story", d_story)):
    (OUT / f"{n}.html").write_text(f(), encoding="utf-8")
print("ok")
