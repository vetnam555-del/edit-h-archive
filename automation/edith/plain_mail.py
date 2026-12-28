"""메일 '편지' 양식(2026-12-24 호~, common.PLAIN_FROM) — 운영자 12/23 'ai스러운 … 디자인이 보이는데 개선해줘'.

12/23 까지의 양식 E 에서 뺀 것: 베이지 바탕, 'TODAY'S EDIT', '( 01 ) H PICK ───' 머리, 큰 주황 숫자, '숫자로 보면' 회색 칸, 이모지로 시작하는 '누가 영향받나?',
소식마다 붙던 주황 세로줄 교훈. 남긴 것: 흰 바탕, 제목, 카드에 쓴 사진(표지·01~05), 문단, 기사 링크. 숫자는 문장 안에서 읽힌다. 비교 그래프(cards.deep.chart)는 있는 날만.
"""
import re

from . import newsletter as nl
from .common import ROOT, plain
from .voice import smart

LINE, TXT, SUB, INK = "#E4E1DA", "#3A372F", "#6B665E", "#0D0C0A"   # 어두운 화면에서 바뀌는 색(newsletter._DARK_MAP_E)과 같은 값만 쓴다
_EMOJI = re.compile(r"^[^\w가-힣'\"‘“(]+")


def _p(text, mt=14):
    return nl._body(str(text).replace(" — ", ", "), "16px", "1.85", mt)


def _title(text, px, mt):
    return nl._div(f"font-size:{px}px;font-weight:800;line-height:1.4;color:{INK};margin-top:{mt}px;letter-spacing:-0.4px;word-break:keep-all;", nl.md(text))


def _head(text, mt=26):
    return nl._div(f"font-size:16.5px;font-weight:700;line-height:1.5;color:{INK};margin-top:{mt}px;", nl.esc(plain(str(text))))


def _say(text):
    """에디터 H 한마디 — 상자·색 없이 이름 한 줄과 본문 크기 글."""
    text = plain(str(text or "")).strip()
    return nl._div(f"font-size:16px;font-weight:400;line-height:1.85;color:{TXT};margin-top:18px;",
                   f'<b style="font-weight:700;color:{INK};">에디터 H</b>&nbsp; {nl.md(text)}') if text else ""


def _todo(text):
    return nl._div(f"font-size:15.5px;font-weight:700;line-height:1.7;color:{INK};margin-top:14px;", nl.md(str(text).replace(" — ", ", "))) if text else ""


def _refs(sources):
    links = ", ".join(f'<a href="{nl.esc(s["url"])}" style="color:{SUB};text-decoration:underline;">{nl.esc(s["name"])}</a>' for s in sources)
    date = nl.esc(sources[-1].get("date", ""))
    return nl._div(f"font-size:13px;font-weight:400;line-height:1.6;color:{SUB};margin-top:16px;", f"기사 {links}" + (f" ({date})" if date else ""))


def _rule(mt=38):
    return f'<div style="border-top:1px solid {LINE};margin-top:{mt}px;font-size:0;line-height:0;">&nbsp;</div>'


def photo(c, site, mt=20, alt=""):
    """카드에 쓴 사진을 메일에도 — 글만 이어지면 삭막하다(운영자 12/23 '흥미를 느끼게끔'). 빌드가 만든 작은 판(-m.jpg)이 있으면 그것을 쓴다."""
    rel = str((c or {}).get("photo") or "")
    if not rel:
        return ""
    small = mail_photo_path(rel)
    if (ROOT / small).exists():
        rel = small
    alt = nl.esc(plain(str(c.get("scene") or alt)))
    return (f'<div style="margin-top:{mt}px;font-size:0;line-height:0;"><img src="{site}/{nl.esc(rel)}" width="100%" alt="{alt}" '
            'style="display:block;width:100%;height:auto;border:0;"></div>')


def mail_photo_path(rel):
    return re.sub(r"\.(jpe?g|png|webp)$", "-m.jpg", rel, flags=re.I)


def _card(d, no):
    return next((c for c in d.get("card_issues") or [] if int(c.get("no", 0)) == int(no)), None)


def _header(d, site=""):
    day = d["date_obj"]
    rows, px = nl.phone_title(d, 28)
    hero = "<br>".join(nl.esc(plain(x)) for x in rows)
    lead = "".join(_p(x, 18 if i == 0 else 12) for i, x in enumerate(x for x in str(d["lead"]).split("\n\n") if x.strip()))
    toc = "".join(nl._div(f"font-size:15.5px;font-weight:{700 if r.get('pick') else 400};line-height:1.55;color:{INK if r.get('pick') else TXT};margin-top:7px;",
                          f'{int(r["no"])}. {nl.esc(plain(r["title"]))}') for r in d.get("today10") or [])
    todo = [str(t).replace(" — ", ", ") for t in nl.todo_lines(d)]
    todo_html = (_head("오늘 챙길 것") + "".join(_p(t, 6) for t in todo)) if todo else ""
    week = "".join(nl._div(f"font-size:16px;font-weight:400;line-height:1.85;color:{TXT};margin-top:6px;",   # 월요일 content.week_ahead — 12/07 양식 E 부터 그리는 자리가 없어 원고에 넣어도 안 나왔다(2026-12-29)
                           f'<b style="font-weight:700;color:{INK};white-space:nowrap;">{nl.esc(w["day"])}</b>&nbsp; {nl.md(w["text"])}') for w in d.get("week_ahead") or [])
    week_html = (_head("이번 주 일정") + week) if week else ""
    m = d.get("market")
    mkt = ""
    if m and m.get("rows"):
        parts = []
        for r in m["rows"][:4]:
            pct = float(r["pct"])
            arrow, color = ("▼", nl.DOWN) if pct < 0 else ("▲", nl.UP) if pct > 0 else ("", SUB)
            parts.append(f'{nl.esc(r["name"])} {nl.esc(r["value"])} <span style="color:{color};white-space:nowrap;">{arrow}{abs(pct):.1f}%</span>')
        mkt = nl._div(f"font-size:13px;font-weight:400;line-height:1.75;color:{SUB};margin-top:26px;", ", ".join(parts) + f' <span>({nl.esc(m.get("asof", ""))})</span>')
    top = (f'<table role="presentation" width="100%" cellpadding="0" cellspacing="0"><tr>'
           f'<td style="font-family:{nl.F};font-size:20px;font-weight:900;line-height:1.2;color:{INK};">EDIT H<span style="color:{nl.B_ACC};">.</span></td>'
           f'<td align="right" style="font-family:{nl.F};font-size:13px;font-weight:400;line-height:1.2;color:{SUB};white-space:nowrap;">'
           f'{day.month}월 {day.day}일 {d["weekday"]}요일, {int(d["vol"])}번째</td></tr></table>')
    return "\n<!-- 머리(편지 양식) -->" + nl._e_row(
        top + nl._div(f"font-size:{px}px;font-weight:800;line-height:1.35;color:{INK};margin-top:36px;letter-spacing:-0.8px;word-break:keep-all;", hero)
        + photo((d.get("cards") or {}).get("cover"), site, 22) + lead + _head("오늘의 열 가지", 32) + toc + todo_html + week_html + mkt, 28)


def _pick(d, site=""):
    b = d["big_issue"]
    heads = b.get("heads") or {}
    chart = ((d.get("cards") or {}).get("deep") or {}).get("chart")
    who = "".join(_p(f"{_EMOJI.sub('', plain(str(w['label'])))}: {w['text']}", 8) for w in b.get("who") or [])
    inner = (_rule() + _title(f"1. {nl.pick_title(d)}", 24, 30) + photo(_card(d, 1), site)
             + (_head(heads["what"], 20) if heads.get("what") else "") + "".join(_p(p) for p in b["paragraphs"])
             + (nl._chart_block(chart) if chart else "")
             + (_head(heads["why"]) if heads.get("why") else "") + "".join(_p(p) for p in b["why"])
             + (_p(b["next"]) if b.get("next") else "") + who
             + _say(b.get("insight")) + _todo(b.get("takeaway")) + _refs(b["sources"]))
    return "\n<!-- 01 H PICK -->" + nl._e_row(nl._e_clean(inner))


def _item(it, d=None, site=""):
    heads = it.get("heads") or []
    paras = [x for x in str(it.get("body") or "").split("\n\n") if x.strip()]
    if heads and len(heads) == len(paras):
        body = "".join(_head(h, 18 if i == 0 else 24) + _p(x, 8) for i, (h, x) in enumerate(zip(heads, paras)))
    else:
        body = "".join(_p(x) for x in paras)
    inner = _rule() + _title(f"{int(it['no'])}. {it['title']}", 20, 28) + photo(_card(d or {}, it["no"]), site, 16) + body + _say(it.get("insight")) + _todo(it.get("takeaway")) + _refs(it["sources"])
    return f"\n<!-- 이슈 {it['no']} -->" + nl._e_row(nl._e_clean(inner))


def _quiz(d, site):
    """금요일 퀴즈 — 검정·회색 칩 대신 소식과 같은 제목 줄과 한 문장(편지 양식에 칩은 없고, 칩이 위 구분선에 붙어 그려졌다. 2026-12-29)."""
    n = len(d["quiz"]["questions"])
    chips = nl._chips([("금요일 퀴즈", True), (f"이번 주 {n}문제", False)], "left")
    title = nl._div(f"font-size:20px;font-weight:700;line-height:1.45;color:{nl.INK};margin-top:14px;", "이번 주 소식, 얼마나 기억나요?")
    return nl._quiz_block(d, site).replace(chips + title, _title("이번 주 소식, 얼마나 기억나요?", 20, 28) + _p(f"금요일 퀴즈, {n}문제예요.", 6))


def body(d, site):
    d = smart(d)
    out = [_header(d, site), _pick(d, site)] + [_item(it, d, site) for it in d["items"]]
    if d.get("quiz"):
        out.append(nl._e_block(_quiz(d, site)))
    if d.get("poll_result"):
        out.append(nl._e_block(nl._poll_result(d)))
    out.append(nl._e_block(nl._poll_block(d, site) if d.get("poll") else nl._question_h(d, site)))
    if nl._plus(d):
        out.append(nl._e_block(nl._rate_block(d, site)))
    return [x.replace("열려요 — 보내기만 누르면 끝.", "열려요. 보내기만 누르면 끝이에요.") for x in out]
