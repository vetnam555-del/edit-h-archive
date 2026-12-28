"""금요일 '이번 주 퀴즈'(2026-11-27 호~) — 월~금 호에서 다룬 소식으로 3지선다 5문제.

2026-11-22 운영자 '1~4번 진행'(경쟁 비교: 뉴닉 '금요일엔 뉴닉퀴즈'·어피티 '머니퀴즈 오답노트'가 둘 다 금요일에 한 주를 정리한다).
메일엔 1번 문제만 보기 3개 버튼으로 싣고, 누르면 웹 화면(quiz/{날짜}.html)에서 정답·풀이가 바로 나오고 2~5번을 이어서 푼다.
시안: drafts/quiz-2026-11-20.html. 참여 수는 아직 세지 않는다(웹 페이지는 저장소에 쓰지 못한다) — 세려면 운영자 결정이 필요하다.
"""
import json
import re

from .common import esc, plain

QUIZ_FROM = "2026-11-27"
QUIZ_N, QUIZ_OPTIONS = 5, 3
QUIZ_Q, QUIZ_OPT, QUIZ_WHY = 34, 16, 110
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def check(quiz, date_str, where, dates_ok):
    """content.quiz 검증 → 문제 목록. dates_ok(날짜) 는 그 호가 있는지. 틀리면 ValueError(사유)."""
    if date_str < QUIZ_FROM:
        raise ValueError(f"quiz(금요일 퀴즈)는 {QUIZ_FROM} 호부터 씁니다")
    qs = quiz.get("questions") if isinstance(quiz, dict) else None
    if not isinstance(qs, list) or len(qs) != QUIZ_N:
        raise ValueError(f'quiz 는 {{"questions": [...{QUIZ_N}문제]}} — 지금 {len(qs) if isinstance(qs, list) else 0}문제')
    for i, q in enumerate(qs, 1):
        w = f"{where} quiz[{i}]"
        if not str(q.get("q", "")).strip() or len(plain(q["q"])) > QUIZ_Q:
            raise ValueError(f"{w}: q(질문)는 1~{QUIZ_Q}자")
        opts = q.get("options")
        if not isinstance(opts, list) or len(opts) != QUIZ_OPTIONS or any(not str(o).strip() or len(plain(o)) > QUIZ_OPT for o in opts):
            raise ValueError(f"{w}: options 는 보기 {QUIZ_OPTIONS}개(각 1~{QUIZ_OPT}자)")
        if q.get("answer") not in (1, 2, 3):
            raise ValueError(f"{w}: answer 는 정답 보기 번호 1~3")
        if not str(q.get("why", "")).strip() or len(plain(q["why"])) > QUIZ_WHY:
            raise ValueError(f"{w}: why(풀이)는 1~{QUIZ_WHY}자 — 그 호에 실린 사실만")
        day = str(q.get("date", ""))
        if not _DATE.match(day) or not day < date_str or not dates_ok(day):
            raise ValueError(f"{w}: date 는 문제가 나온 지난 호 날짜(YYYY-MM-DD, 이번 주·발행된 호)")
    return qs


def page_url(site, date_str):
    return f"{site}/quiz/{date_str}.html"


def page(d, site):
    """퀴즈 웹 화면 — 정답·풀이·다음 문제·결과(점수는 이 브라우저에서만 센다). 모양은 메일 '편지' 양식(plain_mail)과 같은 색·단추(2026-12-29~)."""
    date_str = d["date"]
    data = [{"d": q["date"], "q": plain(q["q"]), "o": [plain(o) for o in q["options"]], "a": q["answer"], "why": plain(q["why"])}
            for q in d["quiz"]["questions"]]
    days = [f"{int(x[5:7])}/{int(x[8:])}" for x in (min(q["d"] for q in data), max(q["d"] for q in data))]
    span = "~".join(dict.fromkeys(days)) + " 소식"
    js_data = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="ko">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>EDIT H 이번 주 퀴즈 ({esc(date_str)})</title>
<meta name="description" content="{esc(span)}으로 낸 {len(data)}문제">
<meta property="og:title" content="EDIT H 이번 주 퀴즈">
<meta property="og:description" content="{esc(span)}으로 낸 {len(data)}문제">
<meta property="og:image" content="{site}/og_image.png">
<link rel="icon" type="image/png" href="{site}/favicon.png">
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{ font-family: 'Pretendard Variable','Pretendard','Apple SD Gothic Neo','Malgun Gothic',-apple-system,sans-serif; background: #FFFFFF; color: #3A372F;
    font-size: 16px; line-height: 1.75; word-break: keep-all; overflow-wrap: anywhere; padding: 28px 20px 56px; -webkit-text-size-adjust: 100%; }}
  .wrap {{ max-width: 520px; margin: 0 auto; }}
  .top {{ display: flex; justify-content: space-between; align-items: baseline; font-size: 13px; color: #6B665E; }}
  .top a {{ font-size: 20px; font-weight: 900; line-height: 1.2; color: #0D0C0A; text-decoration: none; }}
  .top a i {{ font-style: normal; color: #FF5233; }}
  .bar {{ height: 2px; background: #E4E1DA; margin-top: 18px; }}
  .bar i {{ display: block; height: 100%; background: #0D0C0A; }}
  .from {{ font-size: 14px; color: #6B665E; margin-top: 30px; }}
  h1 {{ font-size: 24px; font-weight: 800; line-height: 1.4; letter-spacing: -0.4px; color: #0D0C0A; margin-top: 4px; }}
  .opts {{ display: grid; gap: 10px; margin-top: 20px; }}
  .opt {{ display: flex; justify-content: space-between; align-items: center; gap: 12px; padding: 13px 16px; border: 1.5px solid #0D0C0A; border-radius: 12px;
    font-weight: 700; color: #0D0C0A; text-decoration: none; }}
  .opt > span {{ display: flex; gap: 8px; }}
  .opt i {{ font-style: normal; font-weight: 700; font-family: 'Apple SD Gothic Neo','Malgun Gothic',sans-serif; }} /* 프리텐다드의 ①②③은 동그라미 안 숫자가 너무 작다 */
  .opt small {{ font-size: 13px; font-weight: 700; white-space: nowrap; }}
  .opt.right {{ background: #0D0C0A; color: #FFFFFF; }}
  .opt.wrong, .opt.dim {{ border-color: #E4E1DA; color: #6B665E; }}
  .opt.dim {{ font-weight: 400; }}
  .result {{ margin-top: 28px; }}
  .result b {{ font-size: 17px; color: #0D0C0A; }}
  .result p {{ margin-top: 6px; }}
  .result a, .miss a {{ font-size: 14px; color: #6B665E; }}
  .miss {{ list-style: none; margin-top: 24px; border-top: 1px solid #E4E1DA; }}
  .miss li {{ padding: 14px 0; border-bottom: 1px solid #E4E1DA; }}
  .miss b {{ display: block; color: #0D0C0A; }}
  .next, .sub {{ display: block; text-align: center; margin-top: 28px; padding: 13px; border: 1.5px solid #0D0C0A; border-radius: 10px; background: #0D0C0A; color: #FFFFFF;
    font-weight: 700; text-decoration: none; }}
  .sub {{ margin-top: 10px; background: #FFFFFF; color: #0D0C0A; }}
  :focus-visible {{ outline: 3px solid #2563EB; outline-offset: 3px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="top"><a href="{site}/">EDIT H<i>.</i></a><span>금요일 퀴즈, {esc(span)}</span></div>
  <div class="bar"><i id="bar"></i></div>
  <div id="app"></div>
</div>
<script>
const SITE = {json.dumps(site)}, DAY = {json.dumps(date_str)};
const QS = {js_data};
const p = new URLSearchParams(location.search);
const qn = Math.min(Math.max(parseInt(p.get("q") || "1", 10) || 1, 1), QS.length + 1);
const ans = parseInt(p.get("a") || "0", 10) || 0;
const KEY = "edith-quiz-" + DAY;
const store = {{ get() {{ try {{ return JSON.parse(sessionStorage.getItem(KEY) || "{{}}"); }} catch (e) {{ return {{}}; }} }},
                set(v) {{ try {{ sessionStorage.setItem(KEY, JSON.stringify(v)); }} catch (e) {{}} }} }};
const app = document.getElementById("app");
document.getElementById("bar").style.width = Math.round(Math.min(qn - (ans ? 0 : 1), QS.length) / QS.length * 100) + "%";
const esc = s => String(s).replace(/[&<>"]/g, c => ({{ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }}[c]));
const md = d => `${{+d.slice(5, 7)}}/${{+d.slice(8)}}`;
if (qn > QS.length) {{
  // 점수는 다섯 문제를 모두 푼 기록이 있을 때만 말한다(저장이 막힌 브라우저에서 0점으로 보이지 않게)
  const s = store.get(), all = QS.every((_, i) => (i + 1) in s), miss = QS.filter((_, i) => s[i + 1] === false), n = QS.length - miss.length;
  app.innerHTML = `<h1 style="margin-top:30px">${{!all ? "이번 주 퀴즈를 끝까지 봤어요" : miss.length ? `${{QS.length}}문제 중 ${{n}}문제 맞혔어요` : `${{QS.length}}문제를 다 맞혔어요`}}</h1>`
    + (miss.length ? `<ul class="miss">` + miss.map(q => `<li><b>${{esc(q.q)}}</b>정답 ${{esc(q.o[q.a - 1])}}<br><a href="${{SITE}}/${{q.d}}.html">${{md(q.d)}} 호 다시 보기</a></li>`).join("") + `</ul>` : "")
    + `<a class="next" href="${{SITE}}/share.html?d=${{DAY}}">이 호 친구에게 보내기</a>
    <a class="sub" href="${{SITE}}/subscribe.html?ref=quiz">EDIT H 구독하기</a>`;
}} else {{
  const Q = QS[qn - 1];
  let html = `<div class="from">${{QS.length}}문제 중 ${{qn}}번, ${{md(Q.d)}} 호</div><h1>${{esc(Q.q)}}</h1><div class="opts">`;
  Q.o.forEach((t, i) => {{
    const k = i + 1, text = `<span><i>${{"①②③"[i]}}</i><span>${{esc(t)}}</span></span>`;
    html += !ans ? `<a class="opt" href="?q=${{qn}}&a=${{k}}">${{text}}</a>`
      : k === Q.a ? `<div class="opt right">${{text}}<small>정답</small></div>`
      : k === ans ? `<div class="opt wrong">${{text}}<small>고른 답</small></div>` : `<div class="opt dim">${{text}}</div>`;
  }});
  html += `</div>`;
  if (ans) {{
    const ok = ans === Q.a; const s = store.get(); if (!(qn in s)) {{ s[qn] = ok; store.set(s); }}
    html += `<div class="result"><b>${{ok ? "맞았어요" : "아쉬워요, 정답은 " + Q.a + "번이에요"}}</b>
      <p>${{esc(Q.why)}}</p><p><a href="${{SITE}}/${{Q.d}}.html">${{md(Q.d)}} 호 다시 보기</a></p></div>
      <a class="next" href="?q=${{qn + 1}}">${{qn < QS.length ? "다음 문제" : "결과 보기"}}</a>`;
  }}
  app.innerHTML = html;
}}
</script>
</body>
</html>
"""
