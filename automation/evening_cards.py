#!/usr/bin/env python3
"""저녁 게시 카드 — '↗ 지금 뜨는 것'·'● 놓치면 안 될 것'(3장) · '◆ 오늘의 리드'(8장, 2026-12-11~ 2주 시험) (routines/evening_pick.md).

2026-12-02 운영자: 아침 호 말고 하루 한 번 더 — '지금 뜨는 것'(추천안) + 큰 소식 날은 '놓치면 안 될 것'('특보' 말고 이 이름 — 운영자 12/02).
시안: automation/reviews/2026-12-02-flash/sample_evening_both.jpg. 카드 v5(아침 카드)와 같은 글꼴·색·머리줄 문법.

  python3 automation/evening_cards.py automation/evening/{날짜}.json          # 검사 + 카드 3장 + 캡션·첫 댓글·대체 텍스트
  python3 automation/evening_cards.py automation/evening/{날짜}.json --check  # 검사만

원고(JSON) — 견본 automation/examples/evening.json:
  date · kind("trend"|"mustknow") · topic · cover{title[2줄], mark(둘째 줄에서 주황으로 칠할 말, 선택), sub, photo, credit, focus}
  · numbers{label, headline, items[3]{value,label}} · why{label, headline, mark, body, conclusion}
  · sources[{name,url,date}] (서로 다른 매체 2곳 이상) · caption{hook, body, question, tags[]}
결과: instagram/{날짜}-evening/(ig/*.jpg · story/s1_cover.jpg(스토리 9:16) · caption.txt · first_comment.txt · alt_text.json) — post-instagram.yml 을 key={날짜}-evening, only=carousel 로 올린다.
종료 코드: 0 성공 · 2 원고 문제(고쳐서 다시).
"""
import argparse
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, ROOT, cover_photo_problem, parse_date  # noqa: E402

KINDS = {"trend": "↗ 지금 뜨는 것", "mustknow": "● 놓치면 안 될 것", "lead": "◆ 오늘의 리드"}
FOOT = {"trend": "↗ 지금 뜨는 것 — EDIT H 가 저녁마다 오늘 뜬 트렌드 하나를 골라 드려요.",
        "mustknow": "● 놓치면 안 될 것 — 오늘 꼭 알아 둘 큰 소식을 EDIT H 가 정리했어요.",
        "lead": ""}
WEEK = ["MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN"]
LIMITS = {"cover.title": 13, "cover.sub": 46, "numbers.headline": 30, "numbers.value": 9, "numbers.label": 30,
          "why.headline": 16, "why.mark": 12, "why.body": 130, "why.conclusion": 38}
# 오늘의 리드(2026-12-11~ 2주 시험, 운영자 12/10 — 메타 AI 제안 6·7 추천안): 8장
LEAD_LIMITS = {"facts.headline": 30, "facts.body": 150, "background.headline": 30, "background.body": 150,
               "action.item": 42, "related.title": 26, "related.line": 40, "judgment.headline": 34, "judgment.why": 130,
               "cta.headline": 26, "cta.sub": 44}


class EveningError(Exception):
    pass


def esc(s):
    return html.escape(str(s or ""), quote=False)


def check(d):
    """원고 검사 — 문제 목록(비면 통과)."""
    p = []
    if d.get("kind") not in KINDS:
        p.append(f"kind 는 {list(KINDS)} 중 하나")
    try:
        parse_date(str(d.get("date", "")))
    except Exception:   # noqa: BLE001
        p.append("date 는 YYYY-MM-DD")
    cov = d.get("cover") or {}
    lines = cov.get("title") or []
    if len(lines) != 2:
        p.append("cover.title 은 두 줄(목록 2개)")
    for ln in lines:
        if len(ln) > LIMITS["cover.title"]:
            p.append(f"cover.title 한 줄 '{ln}' {len(ln)}자 — {LIMITS['cover.title']}자 안")
    if not cov.get("sub") or len(cov["sub"]) > LIMITS["cover.sub"]:
        p.append(f"cover.sub 1~{LIMITS['cover.sub']}자")
    photo = cov.get("photo")
    if not photo or not (ROOT / photo).exists():
        p.append(f"cover.photo 파일이 없어요({photo})")
    else:
        prob = cover_photo_problem(photo)
        if prob:
            p.append(prob)
    if not cov.get("credit") and not cov.get("designed"):
        p.append("cover.credit(사진·이미지 출처)이 없어요")
    if cov.get("designed") and not (ROOT / cov["designed"]).exists():
        p.append(f"cover.designed 파일이 없어요({cov['designed']}) — 힉스필드로 만든 표지 한 장")
    p += article_photo_problems(d)
    nums = d.get("numbers") or {}
    items = nums.get("items") or []
    if len(items) != 3:
        p.append("numbers.items 는 정확히 3개")
    for it in items:
        if not it.get("value") or len(it["value"]) > LIMITS["numbers.value"]:
            p.append(f"numbers 값 '{it.get('value')}' 1~{LIMITS['numbers.value']}자")
        if not it.get("label") or len(it["label"]) > LIMITS["numbers.label"]:
            p.append(f"numbers 설명 '{it.get('label')}' 1~{LIMITS['numbers.label']}자")
    if not nums.get("headline") or len(nums["headline"].replace("\n", "")) > LIMITS["numbers.headline"]:
        p.append(f"numbers.headline 1~{LIMITS['numbers.headline']}자")
    if d.get("kind") == "lead":
        p += _check_lead(d)
    why = d.get("why") or {} if d.get("kind") != "lead" else {"headline": "-", "mark": "-", "body": "-", "conclusion": "-"}
    for k in ("headline", "mark", "body", "conclusion"):
        v = str(why.get(k) or "")
        if not v or len(v) > LIMITS[f"why.{k}"]:
            p.append(f"why.{k} 1~{LIMITS[f'why.{k}']}자 (지금 {len(v)}자)")
    names = {str(s.get("name") or "").strip() for s in d.get("sources") or []} - {""}
    if len(names) < 2:
        p.append("sources 는 서로 다른 매체 2곳 이상(RUNBOOK 1-3 — 숫자는 두 곳에서 같은 값을 확인한 것만)")
    for s in d.get("sources") or []:
        if not str(s.get("url") or "").startswith("http"):
            p.append(f"sources '{s.get('name')}' 원 기사 주소(url)가 없어요")
    cap = d.get("caption") or {}
    if not cap.get("hook") or not cap.get("body"):
        p.append("caption.hook·body 가 필요해요")
    if "저장" in " ".join(str(v) for k, v in cap.items() if k != "action"):
        p.append("캡션에 '저장' 권유를 쓰지 않아요(아침 캡션과 같은 규칙) — 저장을 바라는 날은 caption.action 표시 하나로")
    if cap.get("action") and cap["action"] not in ACTION_TAGS:
        p.append(f"caption.action 은 {' · '.join(ACTION_TAGS)} 중 하나")
    tt = d.get("test_type")
    if tt and tt not in TEST_TYPES:
        p.append(f"test_type 은 {' · '.join(TEST_TYPES)} 중 하나(저녁 4주 시험 — routines/evening_pick.md)")
    p += duplicate_problems(d)
    return p


CTA_BUTTON = "프로필 링크에서 무료 구독"   # 댓글 리드마그넷 날은 cta.button 으로 바꾼다(예: "댓글에 '체크' 남기기")
ACTION_TAGS = ("저장", "댓글공유", "댓글")   # 캡션 첫 줄 맨 앞 '(저장)' — 게시물마다 바라는 행동 하나(12/12 운영자, 뮤즈 안)
TEST_TYPES = ("comment", "reel", "list")     # 4주 저녁 시험 세 유형(12/13~1/10) — automation/evening_test_log.py 가 날짜별 유형을 정한다
DUP_DAYS = 7


def _urls(obj):
    out = set()
    if isinstance(obj, dict):
        for v in obj.values():
            out |= _urls(v)
    elif isinstance(obj, list):
        for v in obj:
            out |= _urls(v)
    elif isinstance(obj, str) and obj.startswith("http"):
        out.add(obj.split("#")[0].rstrip("/"))
    return out


def duplicate_problems(d):
    """같은 날 아침 호·최근 7일 저녁 게시와 같은 기사(주소)를 쓰면 막는다(12/12 운영자 '소스 및 기사가 중복되는건 피로도를 유발할수있어')."""
    import datetime as _dt
    mine = _urls(d.get("sources") or [])
    if not mine:
        return []
    day = _dt.date.fromisoformat(d["date"])
    seen = {}
    morning = ROOT / "content" / f"{d['date']}.json"
    if morning.exists():
        for u in _urls(json.loads(morning.read_text(encoding="utf-8"))):
            seen.setdefault(u, f"오늘 아침 호")
    for i in range(1, DUP_DAYS + 1):
        prev = (day - _dt.timedelta(days=i)).isoformat()
        f = ROOT / "automation" / "evening" / f"{prev}.json"
        if f.exists():
            for u in _urls(json.loads(f.read_text(encoding="utf-8")).get("sources") or []):
                seen.setdefault(u, f"{prev} 저녁 게시")
    return [f"출처 '{u}' 는 {seen[u]}에 이미 썼어요 — 다른 기사·다른 소식으로" for u in sorted(mine) if u in seen]


# 12/17·12/18 은 힉스필드 쉼 — 기사 사진만(운영자 12/17 '내일까지는 힉스필드 쓰지 마' → '기사 사진으로'). 12/19 부터 원래대로.
ARTICLE_PAUSE = ("2026-12-17", "2026-12-18")
ARTICLE_CREDIT = "기사 사진"


def article_photo_problems(d):
    """쉼 기간에 힉스필드 표지(cover.designed)나 '기사 사진' 출처 없는 사진이 있으면 막는다."""
    if str(d.get("date", ""))[:10] not in ARTICLE_PAUSE:
        return []
    p = []
    cov = d.get("cover") or {}
    how = "read_article.py <기사 주소> --photo assets/photos/{날짜}-evening-N.jpg 로 받고 credit '사진 = ○○ 기사 사진'"
    if cov.get("designed"):
        p.append(f"cover.designed(힉스필드 표지)는 12/17·12/18 엔 쓰지 않아요 — 기사 사진으로 코드 표지({how})")
    if ARTICLE_CREDIT not in str(cov.get("credit") or ""):
        p.append(f"cover.credit 에 '{ARTICLE_CREDIT}'가 없어요 — 12/17·12/18 표지는 기사 사진만({how})")

    def walk(o, path):
        if isinstance(o, dict):
            if path != "cover" and o.get("photo") and ARTICLE_CREDIT not in str(o.get("credit") or ""):
                p.append(f"{path}.photo 에 '{ARTICLE_CREDIT}' credit 이 없어요 — 12/17·12/18 은 기사 사진만, 없으면 그 장 그림을 빼요")
            for k, v in o.items():
                walk(v, f"{path}.{k}" if path else k)
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk(v, f"{path}[{i}]")
    walk(d, "")
    return p


def _check_lead(d):
    """오늘의 리드 8장 원고 검사(덧붙임)."""
    p = []
    L = LEAD_LIMITS

    def need(path, v, lim):
        v = str(v or "")
        if not v or len(v.replace("\n", "")) > lim:
            p.append(f"{path} 1~{lim}자 (지금 {len(v)}자)")
    for blk in ("facts", "background"):
        b = d.get(blk) or {}
        need(f"{blk}.headline", b.get("headline"), L[f"{blk}.headline"])
        need(f"{blk}.body", b.get("body"), L[f"{blk}.body"])
    acts = (d.get("action") or {}).get("items") or []
    if not 2 <= len(acts) <= 3:
        p.append("action.items 는 2~3개('그래서 나는 뭘 하면 되나')")
    for i, a in enumerate(acts):
        need(f"action.items[{i}]", a, L["action.item"])
    if d.get("story"):
        # 한 주제 이어 읽기(12/10 운영자 '내용이 연결돼야지') — 다른 소식(related) 대신 양쪽 말(sides), 2~7장마다 '→ 다음' 한 줄
        sd = d.get("sides") or {}
        need("sides.headline", sd.get("headline"), 30)
        for k in ("a", "b"):
            x = sd.get(k) or {}
            need(f"sides.{k}.who", x.get("who"), 16)
            need(f"sides.{k}.say", x.get("say"), 60)
        for blk in ("facts", "background", "numbers", "sides", "action", "judgment"):
            need(f"{blk}.next(다음 장으로 잇는 한 줄)", (d.get(blk) or {}).get("next"), 24)
    else:
        rel = (d.get("related") or {}).get("items") or []
        if len(rel) != 3:
            p.append("related.items 는 정확히 3개(오늘 아침 10가지 중 리드와 이어지는 것)")
        for i, r in enumerate(rel):
            need(f"related.items[{i}].title", r.get("title"), L["related.title"])
            need(f"related.items[{i}].line", r.get("line"), L["related.line"])
    j = d.get("judgment") or {}
    need("judgment.headline", j.get("headline"), L["judgment.headline"])
    need("judgment.why", j.get("why"), L["judgment.why"])
    c = d.get("cta") or {}
    need("cta.headline", c.get("headline"), L["cta.headline"])
    need("cta.sub", c.get("sub"), L["cta.sub"])
    cap = d.get("caption") or {}
    if not cap.get("question"):
        p.append("caption.question — 리드 이슈에 한 줄로 답할 수 있는 질문 하나")
    if len(cap.get("tags") or []) > 3:
        p.append("caption.tags 는 3개까지(#EDITH 포함 4개)")
    if "구독" in str(cap.get("body", "")) + str(cap.get("question", "")):
        p.append("캡션에 구독 권유를 넣지 않아요 — 구독 권유(CTA)는 8장 한 곳뿐")
    return p


def _head(d, n, dark=True, total=3, on_photo=False):
    from edith.cards import ACC, INK
    c = "#FFFFFF" if dark else INK
    # 사진 위(오늘의 리드 표지)에선 주황 글자가 사진에 묻힌다(12/10 운영자 미리보기) — 주황 바탕 알약에 흰 글자로
    kind_css = (f"background:{ACC};color:#fff;padding:6px 18px 7px;border-radius:999px;" if on_photo else f"color:{ACC};")
    rule = "rgba(255,255,255,.45)" if dark else "rgba(13,12,10,.35)"
    day = parse_date(d["date"])
    return (f'<div class="a" style="left:64px;right:64px;top:44px;display:flex;align-items:center;justify-content:space-between;'
            f'padding-bottom:18px;border-bottom:1.5px solid {rule};z-index:5;">'
            f'<div style="font-weight:900;font-size:36px;color:{c};">EDIT H<span style="color:{ACC};">.</span>'
            f'<span style="margin-left:16px;font-weight:800;font-size:28px;{kind_css}letter-spacing:0.02em;">{KINDS[d["kind"]]}</span></div>'
            f'<div style="font-weight:700;font-size:26px;color:{c};opacity:.85;">{day.month:02d}.{day.day:02d} {WEEK[day.weekday()]} · {n}/{total}</div></div>')


def _src_line(d):
    names = []
    for s in d["sources"]:
        if s["name"] not in names:
            names.append(s["name"])
    dates = sorted({str(s.get("date") or "") for s in d["sources"]} - {""})
    when = (dates[0] if len(dates) == 1 else f"{dates[0]}~{dates[-1].split('.')[-1]}") if dates else ""
    return "출처 · " + " · ".join(names) + (f" {when}" if when else "")


def build_html(d):
    if d.get("kind") == "lead":
        return build_lead_html(d)
    from edith.cards import ACC, CSS, INK, V5_CSS, height_css
    from edith.fonts import font_css
    paper = "#F5F1E8"
    cov, nums, why = d["cover"], d["numbers"], d["why"]
    src = esc(_src_line(d))
    photo = (ROOT / cov["photo"]).resolve().as_uri()
    l1, l2 = (esc(x) for x in cov["title"])
    if cov.get("mark") and esc(cov["mark"]) in l2:
        l2 = l2.replace(esc(cov["mark"]), f'<span style="color:{ACC};">{esc(cov["mark"])}</span>', 1)
    c1 = f'''<section class="card v5" style="background:{INK};">
<div class="a" style="inset:0;background:url('{photo}') {esc(cov.get("focus") or "center 30%")}/cover no-repeat;"></div>
<div class="a" style="inset:0;background:linear-gradient(180deg,rgba(13,12,10,.78) 0%,rgba(13,12,10,.4) 10%,rgba(13,12,10,.05) 22%,rgba(13,12,10,.35) 52%,rgba(13,12,10,.93) 100%);"></div>
{_head(d, 1)}
<div class="body" style="justify-content:flex-end;padding:0 64px 150px;z-index:2;">
 <div><span class="bar" style="background:{INK};color:#fff;font-size:86px;">{l1}</span><br><span class="bar" style="background:#fff;color:{INK};font-size:86px;">{l2}</span></div>
 <div style="margin-top:28px;font-weight:700;font-size:38px;line-height:1.45;color:#fff;">{esc(cov["sub"])}</div>
</div>
<div class="a credit" style="right:64px;bottom:46px;font-size:20px;color:rgba(255,255,255,.6);z-index:5;">{esc(cov["credit"])}</div>
<div class="a" style="left:64px;bottom:46px;font-weight:600;font-size:24px;color:rgba(255,255,255,.6);z-index:5;">{src}</div></section>'''
    rows = "".join(
        f'<div style="display:flex;align-items:baseline;gap:34px;border-top:2px solid rgba(255,255,255,.22);padding:34px 0;">'
        f'<div style="flex:none;width:330px;font-weight:900;font-size:{96 if len(it["value"]) <= 6 else 78}px;color:{ACC if i == 0 else "#fff"};letter-spacing:-0.04em;line-height:1;white-space:nowrap;">{esc(it["value"])}</div>'
        f'<div style="font-weight:700;font-size:36px;line-height:1.4;color:rgba(255,255,255,.85);">{esc(it["label"])}</div></div>'
        for i, it in enumerate(nums["items"]))
    c2 = f'''<section class="card v5" style="background:{INK};">{_head(d, 2)}
<div class="body" style="justify-content:center;padding:150px 64px 120px;color:#fff;">
 <div style="font-weight:800;font-size:32px;color:{ACC};">● {esc(nums.get("label") or "숫자로 보면")}</div>
 <div style="margin-top:18px;font-weight:900;font-size:66px;line-height:1.25;letter-spacing:-0.04em;">{esc(nums["headline"]).replace(chr(10), "<br>")}</div>
 <div style="margin-top:46px;">{rows}</div>
</div><div class="a" style="left:64px;bottom:46px;font-weight:600;font-size:24px;color:rgba(255,255,255,.6);">{src}</div></section>'''
    c3 = f'''<section class="card v5" style="background:{paper};">{_head(d, 3, dark=False)}
<div class="body" style="justify-content:center;padding:150px 64px 120px;color:{INK};">
 <div style="font-weight:800;font-size:32px;color:{ACC};">● {esc(why.get("label") or ("왜 뜨나" if d["kind"] == "trend" else "그래서 뭐가 달라지나"))}</div>
 <div style="margin-top:18px;font-weight:900;font-size:66px;line-height:1.28;letter-spacing:-0.04em;">{esc(why["headline"])}<br><span style="background:{ACC};color:#fff;padding:0 12px;">{esc(why["mark"])}</span></div>
 <div style="margin-top:38px;font-weight:600;font-size:37px;line-height:1.55;color:#3A372F;">{esc(why["body"])}</div>
 <div style="margin-top:44px;border-left:8px solid {ACC};padding-left:26px;font-weight:800;font-size:40px;line-height:1.4;">{esc(why["conclusion"])}</div>
 <div style="margin-top:48px;background:{INK};color:#fff;border-radius:999px;padding:26px 0;text-align:center;font-weight:900;font-size:36px;">팔로우하고 아침 10가지 받기</div>
</div><div class="a" style="left:64px;bottom:46px;font-weight:600;font-size:24px;color:rgba(13,12,10,.5);">{src}</div></section>'''
    return (f"<!DOCTYPE html><html lang='ko'><head><meta charset='UTF-8'><style>{font_css()}\n{CSS}\n{height_css(d['date'])}\n{V5_CSS}"
            f"</style></head><body>{c1}{c2}{c3}</body></html>")


def _vs_cover(d, photo, src):
    """대결 표지 v2(12/10 운영자 '너무 밤티, 감각 없어' → dy1.mag 문법을 덜어 내고 다시).
    사진이 주인공: 채도 낮춘 실사 느낌 사진 + 필름 입자. 원은 **하나**(하늘 자리에, 입자 낀 선명한 브랜드 색 + 얇은 붉은 테),
    다른 쪽 이름은 건물 위 간판처럼 흰 글자. 말풍선은 작게·얇은 선. 제목은 흰 굵은 두 줄(괄호 반전은 같은 줄에),
    머리 띠·주황 알약·한 줄 판단 줄 없이 아래 가운데 'EDIT H.' 한 번. 말풍선은 기사에 나온 각자 입장을 줄인 것(작은 글씨로 밝힘)."""
    cov = d["cover"]
    vs = cov["vs"]
    a, b = vs["a"], vs["b"]
    l1, l2 = (esc(x) for x in cov["title"])
    twist = f' <span style="font-weight:700;">{esc(vs["twist"])}</span>' if vs.get("twist") else ""
    cx, cy, r = a.get("x", 800), a.get("y", 380), a.get("r", 215)
    import base64
    _svg = ("<svg xmlns='http://www.w3.org/2000/svg' width='300' height='300'><filter id='n'><feTurbulence type='fractalNoise' "
            "baseFrequency='.9' numOctaves='2' stitchTiles='stitch'/><feColorMatrix values='0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 0 .55 0'/>"
            "</filter><rect width='100%' height='100%' filter='url(#n)'/></svg>")
    grain = "url(data:image/svg+xml;base64," + base64.b64encode(_svg.encode()).decode() + ")"
    fs = int(r * (0.27 if max(len(x) for x in a["name"].split(chr(10))) <= 7 else 0.21))

    def bubble(t, x, y, tail):
        # 꼬리는 말풍선 몸 뒤에 깔아(몸의 흰 바탕·테두리가 꼬리 윗부분을 덮는다) 바깥 두 변만 보이게 한다
        down = t.get("down", True)
        horiz = "left:52px" if tail == "l" else "right:52px"
        vert = "bottom:-30px" if down else "top:-30px"
        path = ("M2,0 L38,0 L6,40 Z" if tail == "l" else "M2,0 L38,0 L34,40 Z") if down else \
               ("M6,0 L38,40 L2,40 Z" if tail == "l" else "M34,0 L38,40 L2,40 Z")
        return (f'<div class="a" style="left:{x}px;top:{y}px;z-index:4;"><div style="position:relative;">'
                f'<svg width="40" height="40" style="position:absolute;{vert};{horiz};z-index:0;overflow:visible;">'
                f'<path d="{path}" fill="#fff" stroke="#111" stroke-width="2.5" stroke-linejoin="round"/></svg>'
                f'<div style="position:relative;z-index:1;background:#fff;color:#111;border:2.5px solid #111;border-radius:50%;padding:20px 32px;'
                f'font-weight:700;font-size:30px;line-height:1.3;letter-spacing:-0.02em;text-align:center;white-space:nowrap;">'
                f'{esc(t["say"]).replace(chr(10), "<br>")}</div></div></div>')
    note = esc(vs.get("note") or "말풍선은 두 회사 입장을 줄인 것")
    return f'''<section class="card v5" style="background:#111;">
<div class="a" style="inset:0;background:url('{photo}') {esc(cov.get("focus") or "center 30%")}/cover no-repeat;filter:saturate(.8) contrast(1.04);"></div>
<div class="a" style="left:{cx - r}px;top:{cy - r}px;width:{2 * r}px;height:{2 * r}px;border-radius:50%;background:{a.get("bg", "#9BD32C")};
 border:3px solid {a.get("ring", "#B3261E")};display:flex;align-items:center;justify-content:center;z-index:2;overflow:hidden;">
 <div class="a" style="inset:0;background:{grain};opacity:.35;mix-blend-mode:multiply;"></div>
 <div style="position:relative;font-weight:900;font-style:italic;font-size:{fs}px;line-height:1.02;letter-spacing:0.01em;color:#fff;text-align:center;
  text-shadow:0 2px 0 rgba(0,0,0,.08);">{esc(a["name"]).replace(chr(10), "<br>")}</div></div>
<div class="a" style="left:{b.get("sx", 70)}px;top:{b.get("sy", 860)}px;z-index:2;font-weight:900;font-size:{b.get("size", 40)}px;letter-spacing:0.06em;
 line-height:1.0;color:rgba(255,255,255,.92);text-shadow:0 0 18px rgba(255,190,200,.45);">{esc(b["name"]).replace(chr(10), "<br>")}</div>
{bubble(a, a.get("bx", 640), a.get("by", 640), "r")}{bubble(b, b.get("bx", 120), b.get("by", 700), "l")}
<div class="a" style="inset:0;background:linear-gradient(180deg,rgba(10,10,10,.25) 0%,rgba(10,10,10,0) 14%,rgba(10,10,10,0) 58%,rgba(10,10,10,.7) 78%,rgba(10,10,10,.92) 100%);z-index:1;"></div>
<div class="a" style="inset:0;background:{grain};opacity:.18;mix-blend-mode:overlay;z-index:3;pointer-events:none;"></div>
<div class="a" style="left:60px;top:52px;z-index:5;font-weight:700;font-size:24px;letter-spacing:0.04em;color:rgba(255,255,255,.85);">{esc(d.get("kicker") or "오늘의 리드")}</div>
<div class="a" style="right:60px;top:52px;z-index:5;font-weight:700;font-size:24px;color:rgba(255,255,255,.85);">1/8</div>
<div class="a" style="left:60px;right:60px;bottom:196px;z-index:5;font-weight:800;font-size:80px;line-height:1.2;letter-spacing:-0.045em;color:#fff;
 text-shadow:0 2px 14px rgba(0,0,0,.35);">{l1}<br>{l2}{twist}</div>
<div class="a" style="left:0;right:0;bottom:110px;z-index:5;text-align:center;font-weight:900;font-size:34px;color:#fff;letter-spacing:-0.01em;">EDIT H.</div>
<div class="a" style="left:60px;right:60px;bottom:40px;z-index:5;text-align:center;font-weight:500;font-size:19px;line-height:1.5;color:rgba(255,255,255,.55);">{note} · {esc(cov["credit"])} · {src}</div></section>'''


def build_lead_html(d):
    """오늘의 리드 8장: 1 결론 · 2 무슨 일 · 3 숫자 · 4 왜 지금 · 5 그래서 나는 · 6 같이 볼 소식 3 · 7 에디터 H 판단 · 8 구독 한 가지."""
    from edith.cards import ACC, CSS, INK, V5_CSS, height_css
    from edith.fonts import font_css
    paper = "#F5F1E8"
    drop = _drop_sides(d)   # 12/12 운영자 '이것도 구려' — 양쪽 말 장을 빼고 7장
    T = 7 if drop else 8
    cov, nums = d["cover"], d["numbers"]
    src = esc(_src_line(d))
    photo = (ROOT / cov["photo"]).resolve().as_uri()
    l1, l2 = (esc(x) for x in cov["title"])
    if cov.get("mark") and esc(cov["mark"]) in l2:
        l2 = l2.replace(esc(cov["mark"]), f'<span style="color:{ACC};">{esc(cov["mark"])}</span>', 1)
    foot_dark = f'<div class="a" style="left:64px;bottom:46px;font-weight:600;font-size:24px;color:rgba(255,255,255,.6);">{src}</div>'
    foot_paper = f'<div class="a" style="left:64px;bottom:46px;font-weight:600;font-size:24px;color:rgba(13,12,10,.5);">{src}</div>'

    def label(t):
        return f'<div style="font-weight:800;font-size:32px;color:{ACC};">● {esc(t)}</div>'

    def band(blk, bg):
        """장마다 힉스필드 그림 띠(12/12 운영자 '전부 다 아쉬운데' — 위 절반이 비고 말풍선만 있어 밋밋했다). blk.photo 가 있을 때만."""
        if not (blk or {}).get("photo"):
            return "", 150
        h = int(blk.get("photo_h") or 600)
        img = (ROOT / blk["photo"]).resolve().as_uri()
        cr = (f'<div class="a" style="right:40px;top:{h - 52}px;font-size:18px;color:rgba(255,255,255,.7);z-index:5;">{esc(blk["credit"])}</div>'
              if blk.get("credit") else "")
        return (cr + f'<div class="a" style="left:0;right:0;top:0;height:{h}px;background:url(\'{img}\') {esc(blk.get("focus") or "center")}/cover no-repeat;"></div>'
                f'<div class="a" style="left:0;right:0;top:0;height:{h + 2}px;background:linear-gradient(180deg,rgba(13,12,10,.72) 0%,rgba(13,12,10,0) 22%,rgba(13,12,10,0) 70%,{bg} 100%);"></div>'), h + 30

    def head(n, dark, blk):
        n = n - 1 if drop and n > 5 else n
        return _head(d, n, True, T, on_photo=True) if (blk or {}).get("photo") else _head(d, n, dark, T)

    def hl(t):
        """**강조** → 주황 굵은 글씨(핵심 숫자가 눈에 들어오게)."""
        return re.sub(r"\*\*(.+?)\*\*", lambda m: f'<b style="color:{ACC};font-weight:900;">{m.group(1)}</b>', esc(t)).replace(chr(10), "<br>")

    def bridge(blk, dark):
        """다음 장으로 잇는 한 줄(12/10 운영자 '한 주제를 딥하게 파는 거면 내용이 연결돼야지') — 카드 아래 '→ 근데 왜?' 꼴."""
        t = (blk or {}).get("next")
        if not t:
            return ""
        col = ACC
        line = "rgba(255,255,255,.22)" if dark else "rgba(13,12,10,.16)"
        return (f'<div class="a" style="left:64px;right:64px;bottom:104px;border-top:2px dashed {line};padding-top:26px;z-index:3;'
                f'font-weight:900;font-size:40px;line-height:1.3;letter-spacing:-0.03em;color:{col};">{esc(t)} <span style="font-size:44px;">→</span></div>')

    def text_card(n, lab, hd, body, dark, blk=None):
        bg, fg, sub = (INK, "#fff", "rgba(255,255,255,.85)") if dark else (paper, INK, "#3A372F")
        bnd, top = band(blk, bg)
        big = bool(bnd)
        pad = f"{top}px 64px {230 if (blk or {}).get('next') else 120}px"
        return (f'<section class="card v5" style="background:{bg};">{bnd}{head(n, dark, blk)}'
                f'<div class="body" style="justify-content:{"flex-start" if big else "center"};padding:{pad};color:{fg};">{label(lab)}'
                f'<div style="margin-top:18px;font-weight:900;font-size:{82 if big else 66}px;line-height:1.2;letter-spacing:-0.045em;">{esc(hd).replace(chr(10), "<br>")}</div>'
                f'<div style="margin-top:34px;font-weight:600;font-size:{40 if big else 38}px;line-height:1.55;color:{sub};">{hl(body)}</div>'
                f'</div>{bridge(blk, dark)}{foot_dark if dark else foot_paper}</section>')
    c1 = f'''<section class="card v5" style="background:{INK};">
<div class="a" style="inset:0;background:url('{photo}') {esc(cov.get("focus") or "center 30%")}/cover no-repeat;"></div>
<div class="a" style="inset:0;background:linear-gradient(180deg,rgba(13,12,10,.78) 0%,rgba(13,12,10,.4) 10%,rgba(13,12,10,.05) 22%,rgba(13,12,10,.35) 52%,rgba(13,12,10,.93) 100%);"></div>
{_head(d, 1, True, T, on_photo=True)}
<div class="body" style="justify-content:flex-end;padding:0 64px 150px;z-index:2;">
 <div><span class="bar" style="background:{INK};color:#fff;font-size:{cov.get("title_px", 86)}px;">{l1}</span><br><span class="bar" style="background:#fff;color:{INK};font-size:{cov.get("title_px", 86)}px;">{l2}</span></div>
 <div style="margin-top:28px;border-left:8px solid {ACC};padding-left:24px;font-weight:800;font-size:40px;line-height:1.45;color:#fff;">{esc(cov["sub"])}</div>
</div>
<div class="a credit" style="right:64px;bottom:46px;font-size:20px;color:rgba(255,255,255,.6);z-index:5;">{esc(cov["credit"])}</div>
<div class="a" style="left:64px;bottom:46px;font-weight:600;font-size:24px;color:rgba(255,255,255,.6);z-index:5;">{src}</div></section>'''
    if cov.get("vs"):
        c1 = _vs_cover(d, photo, src)
    if cov.get("designed"):
        # 12/11~ 저녁 표지는 힉스필드(Nano Banana 3)가 글씨·스티커까지 그린 한 장(운영자 12/10 '저녁 발행본을 이렇게').
        # 그림은 그대로 깔고, 맨 위 작은 줄(말풍선 입장 요약·AI 생성·출처)만 얹는다. 글자 검수는 루틴이 눈으로(routines/evening_pick.md).
        dimg = (ROOT / cov["designed"]).resolve().as_uri()
        # 운영자 12/10 '두 회사 입장 줄인 것, 그림 AI 생성 이런 건 왜 넣어? 인스타가 AI 표시를 자체로 하니 안 넣어도 돼' — 표지엔 그림만
        note = cov.get("note")
        note_html = (f'<div class="a" style="left:54px;max-width:640px;top:{int(cov.get("note_top", 106))}px;z-index:5;font-weight:500;font-size:19px;line-height:1.45;'
                     f'color:rgba(255,255,255,.8);text-shadow:0 1px 6px rgba(0,0,0,.55);">{esc(note)}</div>') if note else ""
        c1 = (f'<section class="card v5" style="background:#111;"><div class="a" style="inset:0;background:url(\'{dimg}\') center/cover no-repeat;"></div>'
              f'{note_html}</section>')
    f, b = d["facts"], d["background"]
    story = bool(d.get("story"))   # 한 주제 이어 읽기(12/10~): 2 무슨 일 → 3 왜 → 4 숫자 → 5 양쪽 말 → 6 그래서 나는 → 7 판단 → 8 구독, 장마다 '→ 다음' 한 줄
    c2 = text_card(2, f.get("label") or "무슨 일이야", f["headline"], f["body"], dark=False, blk=f)
    rows = "".join(
        f'<div style="display:{"block" if nums.get("big") else "flex"};align-items:baseline;gap:34px;border-top:2px solid rgba(255,255,255,.22);padding:{40 if nums.get("big") else 34}px 0;">'
        f'<div style="flex:none;width:{"auto" if nums.get("big") else "330px"};font-weight:900;font-size:{130 if nums.get("big") else (96 if len(it["value"]) <= 4 else 72 if len(it["value"]) <= 6 else 60)}px;color:{ACC if i == 0 else "#fff"};letter-spacing:-0.04em;line-height:1;white-space:nowrap;">{esc(it["value"])}</div>'
        f'<div style="margin-top:{14 if nums.get("big") else 0}px;font-weight:700;font-size:{40 if nums.get("big") else 36}px;line-height:1.4;color:rgba(255,255,255,.88);">{esc(it["label"])}</div></div>'
        for i, it in enumerate(nums["items"]))
    n_num, n_bg = (4, 3) if story else (3, 4)
    c3 = (f'<section class="card v5" style="background:{INK};">{_head(d, n_num, True, T)}'
          f'<div class="body" style="justify-content:center;padding:150px 64px {230 if nums.get("next") else 120}px;color:#fff;">{label(nums.get("label") or "숫자로 보면")}'
          f'<div style="margin-top:18px;font-weight:900;font-size:66px;line-height:1.25;letter-spacing:-0.04em;">{esc(nums["headline"]).replace(chr(10), "<br>")}</div>'
          f'<div style="margin-top:46px;">{rows}</div></div>{bridge(nums, True)}{foot_dark}</section>')
    c4 = text_card(n_bg, b.get("label") or "왜 지금이야", b["headline"], b["body"], dark=False, blk=b)
    acts = "".join(f'<div style="display:flex;gap:26px;align-items:flex-start;border-top:2px solid rgba(255,255,255,.22);padding:30px 0;">'
                   f'<div style="flex:none;font-weight:900;font-size:56px;color:{ACC};line-height:1;">{i + 1}</div>'
                   f'<div style="font-weight:800;font-size:{d["action"].get("item_px", 42)}px;line-height:1.38;">{hl(a)}</div></div>' for i, a in enumerate(d["action"]["items"]))
    n_act = 6 if story else 5
    a_bnd, a_top = band(d["action"], INK)
    c5 = (f'<section class="card v5" style="background:{INK};">{a_bnd}{head(n_act, True, d["action"])}'
          f'<div class="body" style="justify-content:{"flex-start" if a_bnd else "center"};padding:{a_top}px 64px {230 if d["action"].get("next") else 120}px;color:#fff;">{label(d["action"].get("label") or "그래서 나는?")}'
          f'<div style="margin-top:18px;font-weight:900;font-size:{78 if a_bnd else 66}px;line-height:1.25;letter-spacing:-0.04em;">{esc(d["action"].get("headline") or "지금 할 수 있는 것").replace(chr(10), "<br>")}</div>'
          f'<div style="margin-top:{20 if a_bnd else 40}px;">{acts}</div></div>{bridge(d["action"], True)}{foot_dark}</section>')
    if story:
        sd = d["sides"]

        def side(x, flip):
            circ = (f'<div style="flex:none;width:170px;height:170px;border-radius:50%;background:{x.get("bg", "#111")};border:3px solid {x.get("ring", "#B3261E")};'
                    f'display:flex;align-items:center;justify-content:center;text-align:center;font-weight:900;font-style:italic;font-size:{30 if len(x["who"]) <= 8 else 25}px;'
                    f'line-height:1.05;color:{x.get("fg", "#fff")};padding:0 10px;">{esc(x["who"]).replace(chr(10), "<br>")}</div>')
            tail = "left:-16px;border-right:20px solid #111" if not flip else "right:-16px;border-left:20px solid #111"
            tail_in = "left:-11px;border-right:16px solid #fff" if not flip else "right:-11px;border-left:16px solid #fff"
            bub = (f'<div style="position:relative;flex:1;background:#fff;border:3px solid #111;border-radius:34px;padding:26px 32px;'
                   f'font-weight:900;font-size:{sd.get("say_px", 36)}px;line-height:1.36;letter-spacing:-0.04em;color:#111;">{hl(x["say"])}'
                   f'<div style="position:absolute;top:56px;{tail};border-top:14px solid transparent;border-bottom:14px solid transparent;width:0;height:0;"></div>'
                   f'<div style="position:absolute;top:59px;{tail_in};border-top:11px solid transparent;border-bottom:11px solid transparent;width:0;height:0;"></div></div>')
            row = (bub + circ) if flip else (circ + bub)
            return f'<div style="display:flex;align-items:center;gap:30px;margin-top:{sd.get("gap", 40)}px;">{row}</div>'
        s_bnd, s_top = band(sd, paper)
        if sd.get("style") == "quote":
            # 12/12 운영자 '초등학생도 안 만드는 디자인' — 원 아바타·둥근 말풍선 대신 편집 인용 두 칸(작은 라벨·큰 따옴표·굵은 인용·얇은 선)
            def quote(x, first):
                line = "" if first else "border-top:2px solid rgba(13,12,10,.18);"
                return (f'<div style="{line}padding:{24 if first else 30}px 0 6px;display:flex;gap:26px;align-items:flex-start;">'
                        + (f'<div style="flex:none;font-family:Georgia,serif;font-weight:900;font-size:120px;line-height:.8;color:{ACC};margin-top:6px;">&ldquo;</div>' if x.get("mark", True) else '<div style="flex:none;width:58px;"></div>') +
                        f'<div><div style="font-weight:800;font-size:28px;letter-spacing:0.02em;color:{"#6B675E" if first else ACC};">{esc(x.get("tag") or x["who"])}</div>'
                        f'<div style="margin-top:10px;font-weight:900;font-size:{sd.get("say_px", 48)}px;line-height:1.3;letter-spacing:-0.045em;color:{INK};">{hl(x["say"])}</div></div></div>')
            sides_html = quote(sd["a"], True) + quote(sd["b"], False)
        else:
            sides_html = None
        c6 = (f'<section class="card v5" style="background:{paper};">{s_bnd}{head(5, False, sd)}'
              f'<div class="body" style="justify-content:{"flex-start" if s_bnd else "center"};padding:{s_top}px 64px {230 if sd.get("next") else 120}px;color:{INK};">{label(sd.get("label") or "누구 말이 맞아?")}'
              f'<div style="margin-top:18px;font-weight:900;font-size:{78 if s_bnd else 62}px;line-height:1.25;letter-spacing:-0.04em;">{esc(sd["headline"]).replace(chr(10), "<br>")}</div>'
              f'{sides_html or (side(sd["a"], False) + side(sd["b"], True))}</div>{bridge(sd, False)}{foot_paper}</section>')
    else:
        rel = "".join(f'<div style="border-top:2px solid rgba(13,12,10,.18);padding:30px 0;">'
                      f'<div style="font-weight:900;font-size:44px;line-height:1.3;letter-spacing:-0.03em;">{esc(r["title"])}</div>'
                      f'<div style="margin-top:10px;font-weight:600;font-size:34px;line-height:1.45;color:#3A372F;">{esc(r["line"])}</div></div>' for r in d["related"]["items"])
        c6 = (f'<section class="card v5" style="background:{paper};">{_head(d, 6, False, T)}'
              f'<div class="body" style="justify-content:center;padding:150px 64px 120px;color:{INK};">{label(d["related"].get("label") or "같이 볼 소식")}'
              f'<div style="margin-top:30px;">{rel}</div></div>{foot_paper}</section>')
    j = d["judgment"]
    j_bnd, j_top = band(j, INK)
    c7 = (f'<section class="card v5" style="background:{INK};">{j_bnd}{head(7, True, j)}'
          f'<div class="body" style="justify-content:{"flex-start" if j_bnd else "center"};padding:{j_top}px 64px {230 if j.get("next") else 120}px;color:#fff;">{label(j.get("label") or "에디터 H 의 판단")}'
          f'<div style="margin-top:20px;font-weight:900;font-size:{84 if j_bnd else 70}px;line-height:1.25;letter-spacing:-0.04em;">{esc(j["headline"]).replace(chr(10), "<br>")}</div>'
          f'<div style="margin-top:44px;border-left:8px solid {ACC};padding-left:26px;font-weight:600;font-size:38px;line-height:1.55;color:rgba(255,255,255,.88);"><b style="color:{ACC};">WHY</b> {hl(j["why"])}</div>'
          f'</div>{bridge(j, True)}{foot_dark}</section>')
    c = d["cta"]
    c_bnd, c_top = band(c, paper)
    c8 = (f'<section class="card v5" style="background:{paper};">{c_bnd}{head(8, False, c)}'
          f'<div class="body" style="justify-content:center;align-items:center;text-align:center;padding:{c_top}px 64px 120px;color:{INK};">'
          f'<div style="font-weight:900;font-size:{88 if c_bnd else 76}px;line-height:1.25;letter-spacing:-0.04em;">{esc(c["headline"]).replace(chr(10), "<br>")}</div>'
          f'<div style="margin-top:30px;font-weight:600;font-size:38px;line-height:1.5;color:#3A372F;">{esc(c["sub"])}</div>'
          f'<div style="margin-top:56px;background:{INK};color:#fff;border-radius:999px;padding:28px 64px;font-weight:900;font-size:38px;">{esc(c.get("button") or CTA_BUTTON)}</div>'
          f'</div>{foot_paper}</section>')
    return (f"<!DOCTYPE html><html lang='ko'><head><meta charset='UTF-8'><style>{font_css()}\n{CSS}\n{height_css(d['date'])}\n{V5_CSS}"
            f"</style></head><body>{c1}{c2}{''.join(((c4, c3, c5) if drop else (c4, c3, c6, c5)) if story else (c3, c4, c5, c6))}{c7}{c8}</body></html>")


def texts(d):
    """(caption, first_comment, alt_text dict) — 파일 이름은 01~03_edit_h_{날짜}-evening.jpg."""
    key = f"{d['date']}-evening"
    cap = d["caption"]
    tags = " ".join("#" + t.lstrip("#") for t in (cap.get("tags") or [])[:5] + ["EDITH"])
    hook = cap["hook"].strip()
    if cap.get("action"):   # 첫 줄 맨 앞 행동 표시 '(저장)' 하나
        hook = f"({cap['action']}) {hook}"
    parts = [hook, cap["body"].strip()]
    if cap.get("question"):
        parts.append(cap["question"].strip())
    if d["kind"] == "lead":   # CTA 는 8장 하나뿐 — 캡션엔 구독 줄 없이 질문으로 끝(메타 AI 제안 6, 운영자 12/10)
        tags = " ".join("#" + t.lstrip("#") for t in (cap.get("tags") or [])[:3] + ["EDITH"])
        parts.append(tags)
    else:
        parts += [FOOT[d["kind"]] + "\n매일 아침 8시 10가지 소식은 프로필 링크의 뉴스레터에서.", tags]
    # 출처는 매체 이름·날짜 한 줄만(2026-12-03 운영자 '출처 링크는 다 넣으면 더러워지잖아') — 원문 주소는 원고(automation/evening)에 남는다
    first = f"카드에 쓴 자료 출처예요\n{_src_line(d).replace('출처 · ', '')}"
    if d["kind"] == "lead":
        return "\n\n".join(parts) + "\n", first + "\n", _lead_alt(d, key)
    names = [f"0{i}_edit_h_{key}.jpg" for i in (1, 2, 3)]
    cov, nums, why = d["cover"], d["numbers"], d["why"]
    alt = {
        names[0]: f"표지: {' '.join(cov['title'])}. {cov['sub']}. ({cov['credit']})",
        names[1]: f"{nums.get('label') or '숫자로 보면'}: " + ", ".join(f"{i['value']} — {i['label']}" for i in nums["items"]),
        names[2]: f"{why.get('label') or ''}: {why['headline']} {why['mark']}. {why['body']} {why['conclusion']}",
    }
    return "\n\n".join(parts) + "\n", first + "\n", alt



def _drop_sides(d):
    """양쪽 말(sides) 장을 뺄지 — story 원고에서 sides.drop: true 면 7장(12/12 운영자 '이것도 구려')."""
    return bool(d.get("story")) and bool((d.get("sides") or {}).get("drop"))


def _lead_alt(d, key):
    n = [f"0{i}_edit_h_{key}.jpg" for i in range(1, 9)]
    cov, nums = d["cover"], d["numbers"]
    t_num = f"{nums.get('label') or '숫자로 보면'}: " + ", ".join(f"{i['value']} — {i['label']}" for i in nums["items"])
    t_bg = f"{d['background']['headline']} — {d['background']['body']}"
    t_act = "그래서 나는: " + " / ".join(d["action"]["items"])
    if d.get("story"):
        mid = [t_bg, t_num, *([] if _drop_sides(d) else ["누구 말이 맞아: " + " / ".join(f"{d['sides'][k]['who']} — {d['sides'][k]['say']}" for k in ("a", "b"))]), t_act]
    else:
        mid = [t_num, t_bg, t_act, "같이 볼 소식: " + " / ".join(f"{r['title']} — {r['line']}" for r in d["related"]["items"])]
    vals = [f"표지: {' '.join(cov['title'])}. {cov['sub']}.", f"{d['facts']['headline']} — {d['facts']['body']}", *mid,
            f"에디터 H 의 판단: {d['judgment']['headline']} — {d['judgment']['why']}",
            f"{d['cta']['headline']} {d['cta']['sub']} {d['cta'].get('button') or CTA_BUTTON}"]
    return {k: v.replace("\n", " ") for k, v in zip(n, vals)}


STORY_FRAME = "story/s1_cover.jpg"   # 스토리용 세로 화면(1080×1920) — post_instagram.story_images 가 story/s*.jpg 를 먼저 쓴다


def story_frame(card_jpg, dst):
    """표지 카드(1080×1440)를 스토리 세로 화면(1080×1920) 가운데에 놓는다(위아래 240px 는 바탕색).
    2026-12-02 첫 저녁 게시 — 스토리에 3:4 카드를 그대로 올려 인스타가 9:16 으로 확대해 좌우 글자가 잘렸다(운영자 '오류 발생한 것 같은데')."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(card_jpg), "-vf",
                        "scale=1080:1440,pad=1080:1920:0:240:color=0x0D0C0A", "-q:v", "2", str(dst)], capture_output=True, text=True)
    if r.returncode != 0 or not dst.exists():
        raise EveningError(f"스토리 세로 화면을 못 만들었어요(ffmpeg): {r.stderr[-300:]}")
    return dst


def build(d, out_root=None):
    probs = check(d)
    if probs:
        raise EveningError("\n".join(probs))
    key = f"{d['date']}-evening"
    out = (out_root or ROOT / "instagram") / key
    jdir = out / "ig"
    jdir.mkdir(parents=True, exist_ok=True)
    pngs = [f"0{i}_edit_h_{key}.png" for i in range(1, ((8 if _drop_sides(d) else 9) if d["kind"] == "lead" else 4))]
    for old in jdir.glob(f"*_edit_h_{key}.jpg"):   # 장 수가 줄면 옛 마지막 장이 남지 않게
        old.unlink()
    with tempfile.TemporaryDirectory() as tmp:
        hp = Path(tmp) / "evening.html"
        hp.write_text(build_html(d), encoding="utf-8")
        r = subprocess.run(["node", str(AUTOMATION / "render_cards.cjs"), str(hp), tmp, f"--jpeg-dir={jdir}", *pngs],
                           capture_output=True, text=True)
    if r.returncode != 0:
        raise EveningError(f"카드 렌더링 실패:\n{r.stderr[-1500:]}")
    report = json.loads(r.stdout.strip().splitlines()[-1])
    if "Pretendard" not in set(report.get("fontsLoaded") or []):
        raise EveningError("Pretendard 글꼴이 로드되지 않았어요 — 대체 글꼴로 찍혔을 수 있어요")
    story_frame(jdir / f"01_edit_h_{key}.jpg", out / STORY_FRAME)
    cap, first, alt = texts(d)
    cap, first = cap.replace("**", ""), first.replace("**", "")   # 카드 본문 강조(**…**)는 글자로 안 나가게
    alt = {k: v.replace("**", "") for k, v in alt.items()}
    (out / "caption.txt").write_text(cap, encoding="utf-8")
    (out / "first_comment.txt").write_text(first, encoding="utf-8")
    (out / "alt_text.json").write_text(json.dumps(alt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (out / "slide_captions.json").write_text(json.dumps({k: v.replace("**", "") for k, v in slide_captions(d).items()}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out, report


def slide_captions(d):
    """장별 캡션 시험(2026-12-03 운영자) — 장마다 그 장에 맞는 한두 줄. post_instagram 이 장 컨테이너에 caption 으로 붙인다(공용 캡션은 그대로)."""
    key = f"{d['date']}-evening"
    if d["kind"] == "lead":
        nums_t = " · ".join(f"{i['value']} {i['label']}" for i in d["numbers"]["items"])
        if d.get("story"):
            L = [d["caption"]["hook"].strip(), d["facts"]["headline"], d["background"]["headline"], nums_t,
                 *([] if _drop_sides(d) else [" / ".join(f"{d['sides'][k]['who']}: {d['sides'][k]['say']}" for k in ("a", "b"))]), " / ".join(d["action"]["items"]),
                 d["judgment"]["headline"], "매일 아침 8시 10가지는 프로필 링크의 뉴스레터에서."]
        else:
            L = [d["caption"]["hook"].strip(), d["facts"]["headline"], nums_t,
                 d["background"]["headline"], " / ".join(d["action"]["items"]), " / ".join(r["title"] for r in d["related"]["items"]),
                 d["judgment"]["headline"], "매일 아침 8시 10가지는 프로필 링크의 뉴스레터에서."]
        return {f"0{i + 1}_edit_h_{key}.jpg": t.replace("\n", " ") for i, t in enumerate(L)}
    nums = d["numbers"]["items"]
    why = d["why"]
    return {
        f"01_edit_h_{key}.jpg": d["caption"]["hook"].strip(),
        f"02_edit_h_{key}.jpg": " · ".join(f"{i['value']} {i['label']}" for i in nums),
        f"03_edit_h_{key}.jpg": f"{why['conclusion']} — 매일 아침 8시 10가지는 프로필 링크의 뉴스레터에서.",
    }


def main(argv=None):
    ap = argparse.ArgumentParser(description="저녁 게시 카드 3장")
    ap.add_argument("content")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    d = json.loads(Path(a.content).read_text(encoding="utf-8"))
    probs = check(d)
    if probs:
        print("✗ 원고 문제 — 고쳐서 다시:\n  " + "\n  ".join(probs))
        return 2
    if a.check:
        print("✓ 원고 검사 통과")
        return 0
    try:
        out, report = build(d)
    except EveningError as e:
        print(f"✗ {e}")
        return 2
    over = [c for c in report.get("cards", []) if c.get("overflow")]
    print(f"✓ {out.relative_to(ROOT)} — 카드 {8 if d['kind'] == 'lead' else 3}장·캡션·첫 댓글·대체 텍스트" + (f" (넘침 경고 {len(over)}장 — 눈으로 확인)" if over else ""))
    from edith.blank import blank_band_notes   # 빈 띠 검사(12/17~ — 12/12 회고 '저녁 카드 빈 곳 자동 검사')
    for n in blank_band_notes(sorted((out / "ig").glob("*.jpg"))):
        print(f"  ↘ {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
