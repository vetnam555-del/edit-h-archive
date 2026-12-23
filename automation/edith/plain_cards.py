"""카드·스토리 '사진과 글' 양식(2026-12-24 호~, common.PLAIN_FROM).

운영자 12/23 'ai스러운 문체, 디자인이 보이는데 개선해줘'(12/19 '하단에 AI스러운 디자인'에 이어 두 번째).
12/23 까지의 v5 는 모든 장이 같은 틀이었다 — 어두운 그늘 사진 위 흰·주황 띠 제목 + 큰 주황 숫자 + 점 세 줄 + 짧은 주황 줄 + 교훈 한 문장 + 꼬리표 상자.
고구마팜·큐레터처럼 사람이 만든 편집물은 흰 바탕에 사진과 문단이 전부다. 그래서 장식을 더하지 않고 뺀다:
  띠 제목·큰 숫자·점 목록·번호(01·02)·영어 머리말(TODAY'S 10)·꼬리표 상자·짧은 주황 줄·'넘겨서 보기 →' 없음. 주황은 'EDIT H.' 의 점 하나뿐.
장 수·파일 이름은 v5 그대로(cover·today·pick·deep·issue2~5·follow) — 게시·성과 수집은 바뀌지 않는다.
"""
import html

from .cards import (ACC, CARD_NAMES_5, _credit, _fit, _lines, _photo_uri, _v5_e36_checklist, _v5_e36_summary, _v5_sources, esc, follow_line, fs,
                    plain, _tomorrow_line)
from .common import parse_date, save_ab_day, send_time_ko, send_time_on
from .voice import smart

K_INK, K_TEXT, K_SUB, K_LINE = "#161513", "#33312D", "#8A877F", "#E3E1DB"
M = 72
PLAIN_CSS = """
.k{background:#FFFFFF;color:#161513;letter-spacing:-0.02em;text-wrap:pretty;}
.k .a{position:absolute;}
"""
# 사진 색은 그대로 둔다 — 12/23 낮엔 채도를 .8 로 눌렀다가 운영자가 '이미지가 삭막해 보여, 흥미를 느끼게끔'이라고 했다
PHOTO_TONE = ""


def _mark(color=K_INK, size=32):
    return f'<span style="font-weight:800;font-size:{size}px;letter-spacing:-0.01em;color:{color};">EDIT H<span style="color:{ACC};">.</span></span>'


def _foot(d=None, it=None):
    src = esc(_v5_sources(d, it).replace("출처 · ", "", 1).replace(" · ", ", ")) if it else ""
    return (f'<div class="a" style="left:{M}px;right:{M}px;bottom:52px;display:flex;justify-content:space-between;align-items:baseline;gap:30px;">{_mark()}'
            f'<span style="font-weight:500;font-size:24px;color:{K_SUB};text-align:right;">{src}</span></div>')


def _title(text, max_px, width=1080 - 2 * M, color=K_INK):
    rows = _lines(text)
    size = min(_fit(r, max_px, width, 50) for r in rows)
    return (f'<div style="font-weight:800;font-size:{fs(size)};line-height:1.24;letter-spacing:-0.045em;color:{color};">'
            + "<br>".join(esc(r) for r in rows) + "</div>")


def _photo_box(path, focus=None, style=""):
    return f'<div style="background:url(\'{_photo_uri(path)}\') {focus or "center"}/cover no-repeat;{PHOTO_TONE}{style}"></div>'


def _paras(rows, px, lh=1.62, gap=26):
    return "".join(f'<div style="margin-top:{fs(0 if i == 0 else gap)};font-weight:500;font-size:{fs(px)};line-height:{lh};color:{K_TEXT};">{plain(t)}</div>'
                   for i, t in enumerate(rows))


def _text(it):
    """소식 장 글 — body 문단. 짧으면(옛 원고) points 를 문장으로 이어 붙인다."""
    body = [p.strip() for p in str(it.get("body") or "").split("\n\n") if p.strip()]
    if len("".join(body)) < 60 and it.get("points"):
        body.append(". ".join(str(p).rstrip(" .") for p in it["points"]) + ".")
    return body


def _day(d):
    date = parse_date(str(d["date"])[:10])
    return f"{date.month}월 {date.day}일 {d['weekday']}요일"


def cover(d, bottom=62, kind=""):
    """01 표지 — 사진 하나, 제목 두 줄, 그 위 한 줄(누구 이야기인지). 아래 가운데 EDIT H."""
    d = smart(d)
    cov = d["cards"]["cover"]
    top = plain(str(cov.get("target") or cov.get("sub") or "")).strip()
    return f"""<section class="card {kind}k" style="background:{K_INK};">
<div class="a" style="inset:0;background:url('{_photo_uri(cov["photo"])}') {cov.get("focus") or "center"}/cover no-repeat;{PHOTO_TONE}"></div>
<div class="a" style="inset:0;background:linear-gradient(180deg,rgba(16,15,13,0) 52%,rgba(16,15,13,.55) 72%,rgba(16,15,13,.8) 100%);"></div>
<div class="body" style="justify-content:flex-end;padding:0 {M}px {bottom + 116}px;">
  {f'<div style="margin-bottom:18px;font-weight:600;font-size:{fs(38)};line-height:1.35;color:rgba(255,255,255,.9);">{top}</div>' if top else ""}
  {_title(cov.get("title") or d.get("hero_title"), 100, color="#FFFFFF")}
</div>
<div class="a" style="left:0;right:0;bottom:{bottom}px;text-align:center;">{_mark("#FFFFFF", 36)}</div>
{_credit(cov.get("credit"), style=f"right:{M}px;bottom:26px;text-align:right;")}
</section>"""


def _strip(issues, h="height:300px;flex:none;"):
    """02 장 맨 위 사진 띠 — 02~05 소식 사진 네 장. 글만 있으면 삭막하고(운영자 12/23), 뒤 장에 무엇이 나오는지도 미리 보인다."""
    pics = [it for it in issues[1:5] if it.get("photo")]
    if len(pics) < 3:
        return ""
    return (f'<div style="{h}display:flex;gap:6px;">'
            + "".join(_photo_box(it["photo"], it.get("strip") or it.get("focus"), "flex:1;height:100%;") for it in pics) + "</div>")


def today(d):
    """02 차례 — 위에 사진 띠, 아래 날짜와 열 줄. 꼬리표·칸 나눔 없이 번호와 제목만."""
    strip = _strip(d["card_issues"])
    gap = 22 if strip else 36
    rows = "".join(
        f'<div style="display:flex;gap:26px;align-items:baseline;margin-top:{fs(gap)};">'
        f'<span style="flex:none;width:52px;font-weight:500;font-size:{fs(38)};line-height:1.3;color:{K_SUB};font-variant-numeric:tabular-nums;">{int(r["no"])}</span>'
        f'<span style="font-weight:{800 if r["pick"] else 600};font-size:{fs(_fit(r["title"], 44, 850, 30))};line-height:1.3;white-space:nowrap;">{esc(r["title"])}</span></div>'
        for r in d.get("today10") or [])
    return f"""<section class="card k">
<div class="body">
  <i style="position:absolute;top:80px;width:0;height:0;"></i>
  {strip}
  <div style="flex:1;display:flex;flex-direction:column;justify-content:center;padding:{30 if strip else 70}px {M}px 120px;">
  <div style="font-weight:500;font-size:{fs(34)};color:{K_SUB};">{esc(_day(d))}</div>
  <div style="margin-top:10px;font-weight:800;font-size:{fs(74)};line-height:1.2;letter-spacing:-0.045em;">오늘 고른 열 가지</div>
  <div style="margin-top:{fs(12 if strip else 26)};">{rows}</div>
  </div>
</div>
{_foot()}
</section>"""


def story(d, it):
    """03 H PICK · 05~08 소식 — 위 사진(남는 만큼), 아래 제목 두 줄과 문단."""
    return f"""<section class="card k">
<div class="body">
  <i style="position:absolute;top:80px;width:0;height:0;"></i><!-- 사진이 맨 위까지 닿는 장 — 렌더러의 '첫 칸이 위로 밀렸나' 검사 자리 -->
  {_photo_box(it["photo"], it.get("focus"), "flex:1 1 0;min-height:560px;")}
  <div style="flex:none;padding:52px {M}px 142px;">
    {_title(it["headline"], 78)}
    <div style="margin-top:{fs(26)};">{_paras(_text(it), 39)}</div>
    {f'<div style="margin-top:{fs(24)};font-weight:700;font-size:{fs(34)};line-height:1.5;color:{K_INK};">{plain(str(it["takeaway"]).replace(" — ", ", "))}</div>' if it.get("takeaway") else ""}
  </div>
</div>
{_credit(it.get("credit"), color="#FFFFFF", style=f"right:{M}px;top:26px;text-align:right;")}
{_foot(d, it)}
</section>"""


def deep_text(d):
    """04 장 글 — cards.deep.text(문단 1~3개). 없으면 요점(points)의 줄표를 떼고 문장으로."""
    deep = d["cards"]["deep"]
    text = deep.get("text")
    if text:
        return [str(t) for t in (text if isinstance(text, list) else str(text).split("\n\n")) if str(t).strip()]
    return [str(p).replace(" — ", ", ").rstrip(" .") for p in deep.get("points") or []]


def _chart(ch):
    """비교 막대 — 검은 막대에 한 줄만 주황. 같은 숫자를 말로 옮기기 어려울 때만 쓴다."""
    pts = ch["points"]
    top = max(float(p["value"]) for p in pts) or 1
    hi = ch.get("highlight")
    rows = "".join(
        f'<div style="display:flex;align-items:center;gap:22px;margin-top:{fs(20)};">'
        f'<span style="flex:none;width:210px;font-weight:600;font-size:{fs(30)};line-height:1.25;">{esc(p["label"])}</span>'
        f'<span style="flex:1;"><span style="display:block;height:{fs(38)};width:{max(2.0, float(p["value"]) / top * 100):.1f}%;background:{ACC if i == hi else "#CFCBC2"};"></span></span>'
        f'<span style="flex:none;min-width:130px;text-align:right;font-weight:700;font-size:{fs(32)};">{esc(p.get("text") or format(p["value"], ",g"))}</span></div>'
        for i, p in enumerate(pts))
    return (f'<div style="margin-top:{fs(56)};"><div style="font-weight:700;font-size:{fs(32)};">{plain(ch["title"])}</div>{rows}'
            f'<div style="margin-top:18px;font-weight:500;font-size:24px;color:{K_SUB};">자료 {plain(ch.get("source") or "")}</div></div>')


def deep(d):
    """04 한 걸음 더 — 칼럼 한 토막처럼 제목과 문단, 있으면 에디터 H 의 한마디. `cards.deep.photo` 가 있으면 위에 사진(글만 있는 장은 삭막하다 — 운영자 12/23)."""
    deep_, it = d["cards"]["deep"], d["card_issues"][0]
    rows = deep_text(d)
    n = sum(len(plain(r)) for r in rows)
    px = 48 if n < 130 else 45 if n < 190 else 42 if n < 250 else 39
    say = plain(str((d.get("big_issue") or {}).get("insight") or "")).strip()
    note = (f'<div style="margin-top:{fs(54)};padding-top:{fs(34)};border-top:1px solid {K_LINE};">'
            f'<div style="font-weight:700;font-size:{fs(34)};">에디터 H</div>'
            f'<div style="margin-top:10px;font-weight:500;font-size:{fs(38)};line-height:1.6;color:{K_TEXT};">{say}</div></div>') if say else ""
    if deep_.get("photo") and not deep_.get("chart"):
        note = (f'<div style="margin-top:{fs(30)};padding-top:{fs(26)};border-top:1px solid {K_LINE};font-weight:500;font-size:{fs(35)};line-height:1.58;color:{K_TEXT};">'
                f'<b style="font-weight:700;color:{K_INK};">에디터 H</b>&nbsp; {say}</div>') if say else ""
        return f"""<section class="card k">
<div class="body">
  <i style="position:absolute;top:80px;width:0;height:0;"></i>
  {_photo_box(deep_["photo"], deep_.get("focus") or "center 12%", "flex:1 1 0;min-height:430px;")}
  <div style="flex:none;padding:46px {M}px 136px;">
    {_title(deep_["headline"], 76)}
    <div style="margin-top:{fs(24)};">{_paras(rows, 38 if n < 190 else 36, 1.6, 20)}</div>
    {note}
  </div>
</div>
{_credit(deep_.get("credit"), color="#FFFFFF", style=f"right:{M}px;top:26px;text-align:right;")}
{_foot(d, it)}
</section>"""
    return f"""<section class="card k">
<div class="body" style="justify-content:center;padding:90px {M}px 140px;">
  {_title(deep_["headline"], 84)}
  <div style="margin-top:{fs(44)};">{_paras(rows, px, 1.68, 34)}</div>
  {_chart(deep_["chart"]) if deep_.get("chart") else ""}
  {note}
</div>
{_foot(d, it)}
</section>"""


def _button(text):
    return (f'<div style="flex:none;margin-top:{fs(48)};background:{K_INK};color:#FFFFFF;border-radius:14px;padding:{fs(28)} 0;text-align:center;'
            f'font-weight:700;font-size:{fs(36)};line-height:1.1;">{text}</div>')


def follow(d):
    """09 마무리 — 묻고, 인사하고, 끝. 저장 시험(E36) 날은 세 줄 요약과 챙길 날짜를 함께."""
    q = plain(str((d.get("question") or {}).get("text") or "").replace("\n", " "))
    ask = (f'<div style="font-weight:800;font-size:{fs(60)};line-height:1.34;letter-spacing:-0.04em;">{q}</div>'
           f'<div style="margin-top:14px;font-weight:500;font-size:{fs(34)};color:{K_SUB};">댓글로 들려주세요.</div>') if q else ""
    link = f'<div style="margin-top:20px;font-weight:500;font-size:{fs(28)};line-height:1.5;color:{K_SUB};text-align:center;">원문 링크는 프로필 링크의 뉴스레터에 있어요</div>'
    if save_ab_day(d.get("date")):
        def group(name, rows):
            return (f'<div style="margin-top:{fs(44)};font-weight:700;font-size:{fs(34)};color:{K_SUB};">{name}</div>'
                    + "".join(f'<div style="margin-top:{fs(16)};font-weight:600;font-size:{fs(37)};line-height:1.45;">{r}</div>' for r in rows)) if rows else ""
        three = [esc(html.unescape(t)) for _, t, _ in _v5_e36_summary(d)]
        check = [t.replace(" — ", ", ") for t in _v5_e36_checklist(d)]
        body = (f'<div style="font-weight:800;font-size:{fs(70)};line-height:1.2;letter-spacing:-0.045em;">오늘의 3줄 요약</div>'
                + "".join(f'<div style="margin-top:{fs(20)};font-weight:600;font-size:{fs(38)};line-height:1.45;">{i}. {t}</div>' for i, t in enumerate(three, 1))
                + group("이번 주 챙길 것", check)
                + f'<div style="margin-top:{fs(40)};padding-top:{fs(34)};border-top:1px solid {K_LINE};font-weight:700;font-size:{fs(36)};line-height:1.5;">필요할 때 다시 보려면 저장해 두세요.</div>'
                + (f'<div style="margin-top:{fs(26)};font-weight:500;font-size:{fs(36)};line-height:1.5;color:{K_TEXT};">{q} 댓글로 들려주세요.</div>' if q else ""))
    else:
        when = send_time_ko(d.get("send_time_kst") or send_time_on(str(d.get("date", ""))[:10])).replace("오전 ", "")
        nxt = _tomorrow_line(d)
        body = (ask + f'<div style="margin-top:{fs(44)};padding-top:{fs(36)};border-top:1px solid {K_LINE};font-weight:500;font-size:{fs(40)};line-height:1.65;color:{K_TEXT};">'
                + (f'내일은 {plain(nxt)}<br>' if nxt else "") + f'{esc(follow_line(d, when, 10))}</div>')
    # 표지 사진을 위에 한 번 더(책의 앞뒤 표지처럼) — 글만 있는 끝 장은 휑하다.
    # 세 줄 요약 날은 글이 많아 낮은 띠만 남는다 — 사진 한 장을 넣으면 얼굴이 잘려 02 장처럼 네 장을 나란히
    low = 230 if save_ab_day(d.get("date")) else 420
    cov = d["cards"]["cover"]
    top = (_strip(d["card_issues"], f"flex:1 1 0;min-height:{low}px;") if low < 400
           else _photo_box(cov["photo"], cov.get("strip") or "center 30%", f"flex:1 1 0;min-height:{low}px;") if cov.get("photo") else "")
    return f"""<section class="card k">
<div class="body">
  <i style="position:absolute;top:80px;width:0;height:0;"></i>
  {top}
  <div style="{f"flex:none;padding:{40 if low < 400 else 52}px" if top else "flex:1;display:flex;flex-direction:column;justify-content:center;padding:80px"} {M}px 136px;">
  {body}
  {_button("팔로우하고 내일 아침에 받기")}
  {link}
  </div>
</div>
{_foot()}
</section>"""


def build(d):
    """(카드 HTML 목록, 이름 목록) — v5 와 같은 9장, 같은 파일 이름."""
    d = smart(d)
    issues = d["card_issues"]
    return [cover(d), today(d), story(d, issues[0]), deep(d), *(story(d, it) for it in issues[1:]), follow(d)], CARD_NAMES_5


# ── 아침 스토리 4장(1080×1920) — 같은 양식 ────────────────────────────────────────────────────────────────────────

def _story_block(it, photo_h, px, body=True):
    return (_photo_box(it["photo"], it.get("focus") or "center 18%", f"height:{photo_h}px;border-radius:0;")   # 낮은 칸이라 머리가 잘리지 않게 위쪽부터
            + f'<div style="margin-top:{fs(30)};">{_title(it["headline"], px)}</div>'
            + (f'<div style="margin-top:{fs(18)};">{_paras(_text(it)[:1], 37)}</div>' if body else ""))


def story_pick(d):
    it = d["card_issues"][0]
    return f"""<section class="card story k" style="background:#FFFFFF;">
<div class="body" style="justify-content:center;">
  {_story_block(it, 760, 84)}
  <div style="margin-top:40px;">{_mark()}</div>
</div></section>"""


def story_two(d, chunk):
    return f"""<section class="card story k" style="background:#FFFFFF;">
<div class="body" style="justify-content:center;">
  {f'<div style="height:{fs(64)};"></div>'.join(_story_block(it, 500, 62, body=False) for it in chunk)}
  <div style="margin-top:40px;">{_mark()}</div>
</div></section>"""


def story_rest(d):
    rows = "".join(f'<div style="margin-top:{fs(44)};font-weight:700;font-size:{fs(_fit(r["title"], 54, 900, 36))};line-height:1.35;">{esc(r["title"])}</div>'
                   for r in (d.get("today10") or [])[5:])
    return f"""<section class="card story k" style="background:#FFFFFF;">
<div class="body" style="justify-content:center;">
  <div style="font-weight:500;font-size:{fs(38)};color:{K_SUB};">그리고 다섯 가지 더</div>
  {rows}
  <div style="margin-top:{fs(70)};font-weight:500;font-size:{fs(38)};line-height:1.6;color:{K_TEXT};">자세한 이야기는 프로필 링크의 뉴스레터에 있어요.</div>
  <div style="margin-top:40px;">{_mark()}</div>
</div></section>"""


def story_hook(d):
    """세로 첫 화면(표지 제목) — 표지 카드와 같은 모양."""
    return cover(d, 330, "story ")


def build_story(d, hook=None):
    d = smart(d)
    issues = d["card_issues"]
    frames = ([] if hook else [story_hook(d)]) + [story_pick(d), story_two(d, issues[1:3]), story_two(d, issues[3:5]), story_rest(d)]
    names = ([] if hook else ["hook"]) + ["pick", "news1", "news2", "rest"]
    return frames, [f"s{i}_{n}.png" for i, n in enumerate(names, 1)]
