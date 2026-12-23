"""구독 선물 페이지 v2(2027-01-01~ 판부터) — 광고비 손익 계산기 + 마케팅 달력 + 챙길 것. build_gift.py 가 부른다.

구독 페이지(subscribe.html)와 같은 색·글꼴이다. 지난 판(2026-q4·2026-yearend)은 build_gift.render 의 예전 모양 그대로.
"""
import datetime as dt
import html

from .common import AUTOMATION

CALC_JS = AUTOMATION / "gifts" / "roas_calc.js"
WD = "월화수목금토일"
LEAD_DAYS = 28   # 달력의 '4주 전' — 준비를 시작할 날을 세어 준다(날짜 계산일 뿐, 규칙이 아니다)


def _d(s):
    return dt.date.fromisoformat(s)


def when_text(c):
    """'2월 6일(토)~9일(화)' · '5월 5일(수)' · 달이 바뀌면 '2월 27일(토)~3월 1일(월)'."""
    a, b = _d(c["date"]), _d(c.get("end") or c["date"])
    one = f"{a.month}월 {a.day}일({WD[a.weekday()]})"
    if a == b:
        return one
    return one + "~" + (f"{b.month}월 " if b.month != a.month else "") + f"{b.day}일({WD[b.weekday()]})"


def days(c):
    return (_d(c.get("end") or c["date"]) - _d(c["date"])).days + 1


def lead(c):
    return _d(c["date"]) - dt.timedelta(days=LEAD_DAYS)


def _ics_text(s):
    return s.replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def _fold(line):
    """RFC 5545: 한 줄 75바이트까지 — 한글이 잘리지 않게 글자 단위로 접는다."""
    out, cur = [], ""
    for ch in line:
        if len((cur + ch).encode()) > 73:
            out.append(cur)
            cur = " "
        cur += ch
    return "\r\n".join(out + [cur])


def ics(data):
    """달력 파일 — 종일 일정과 4주 전 알림. 날짜가 같으면 늘 같은 내용(UID·DTSTAMP 고정)이라 다시 받아도 겹치지 않는다."""
    stamp = data["as_of"].replace("-", "") + "T000000Z"
    rows = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//EDIT H//2027 marketing calendar//KO", "CALSCALE:GREGORIAN",
            "METHOD:PUBLISH", "X-WR-CALNAME:" + _ics_text("2027 마케팅 달력(EDIT H)")]
    for c in data["calendar"]:
        end = _d(c.get("end") or c["date"]) + dt.timedelta(days=1)   # DTEND 는 다음 날(종일 일정)
        rows += ["BEGIN:VEVENT", f"UID:{c['date']}@edit-h", f"DTSTAMP:{stamp}",
                 f"DTSTART;VALUE=DATE:{c['date'].replace('-', '')}", f"DTEND;VALUE=DATE:{end.strftime('%Y%m%d')}",
                 "SUMMARY:" + _ics_text(c["name"]), *(["DESCRIPTION:" + _ics_text(c["note"])] if c.get("note") else []),
                 "TRANSP:TRANSPARENT", "BEGIN:VALARM", "ACTION:DISPLAY", "DESCRIPTION:" + _ics_text(f"{c['name']} 4주 전"),
                 f"TRIGGER:-P{LEAD_DAYS}D", "END:VALARM", "END:VEVENT"]
    return "\r\n".join(_fold(r) for r in rows + ["END:VCALENDAR"]) + "\r\n"


CSS = """
  :root { --ink: #111; --sub: #57534C; --mute: #8A857C; --line: #E9E5DD; --band: #F6F4EF; --brand: #FF5233; --brand-ink: #C2410C; --peach: #FFEDE5; }
  * { box-sizing: border-box; }
  body { margin: 0; background: #fff; color: var(--ink); font-family: 'Pretendard Variable', Pretendard, -apple-system, 'Apple SD Gothic Neo', 'Malgun Gothic', sans-serif;
    line-height: 1.6; letter-spacing: -0.01em; word-break: keep-all; -webkit-text-size-adjust: 100%; }
  a { color: inherit; }
  .wrap { max-width: 680px; margin: 0 auto; padding: 0 20px; }
  .top { border-bottom: 1px solid var(--line); } .top .wrap { display: flex; align-items: center; justify-content: space-between; height: 60px; }
  .logo { font-size: 20px; font-weight: 800; letter-spacing: -0.04em; text-decoration: none; } .logo i { font-style: normal; color: var(--brand); }
  .top span { font-size: 13px; font-weight: 700; color: var(--brand-ink); background: var(--peach); padding: 5px 11px; border-radius: 999px; }
  h1 { margin: 40px 0 12px; font-size: clamp(31px, 8.4vw, 46px); line-height: 1.16; font-weight: 800; letter-spacing: -0.045em; }
  h1 em { font-style: normal; color: var(--brand); }
  .lead { margin: 0 0 28px; font-size: 16.5px; color: var(--sub); max-width: 32em; }
  h2 { margin: 64px 0 6px; font-size: 25px; line-height: 1.25; font-weight: 800; letter-spacing: -0.04em; }
  .h2sub { margin: 0 0 18px; font-size: 14.5px; color: var(--sub); }
  .form { display: grid; grid-template-columns: 1fr 1fr; gap: 16px 14px; }
  .form label { display: block; min-width: 0; font-size: 14px; font-weight: 700; }
  .in { display: flex; align-items: center; margin-top: 6px; border: 1.5px solid #D8D3C9; border-radius: 12px; background: #fff; }
  .in:focus-within { border-color: var(--ink); box-shadow: 0 0 0 4px rgba(255,82,51,.18); }
  .in input, .in select { flex: 1; width: 100%; min-width: 0; height: 50px; padding: 0 0 0 14px; font: inherit; font-size: 17px; font-weight: 700; color: var(--ink);
    background: transparent; border: 0; outline: 0; border-radius: 12px; }
  .in select { padding-right: 10px; font-size: 16px; }
  .in i { flex: none; padding: 0 14px 0 6px; font-style: normal; font-weight: 500; color: var(--mute); }
  .form small { display: block; margin-top: 5px; font-size: 12.5px; font-weight: 400; line-height: 1.45; color: var(--mute); }
  .wide { grid-column: 1 / -1; }
  .out { margin-top: 24px; padding: 26px 22px 22px; background: var(--ink); color: #fff; border-radius: 20px; }
  .out .k { margin: 0; font-size: 14px; font-weight: 600; color: #BDB6AA; }
  .out .n { margin: 2px 0 8px; font-size: clamp(50px, 15vw, 72px); line-height: 1.05; font-weight: 800; letter-spacing: -0.05em; color: var(--brand); font-variant-numeric: tabular-nums; }
  .out .n.none { font-size: 30px; line-height: 1.25; }
  .out .s { margin: 0; font-size: 16px; line-height: 1.6; } .out .s b { font-weight: 800; }
  .cp { width: 100%; margin-top: 20px; border-collapse: collapse; font-size: 15px; font-variant-numeric: tabular-nums; }
  .cp caption { text-align: left; padding-bottom: 6px; font-size: 14px; font-weight: 600; color: #BDB6AA; }
  .cp td { padding: 9px 0; border-top: 1px solid #333; } .cp td:last-child { text-align: right; font-weight: 800; } .cp tr.on td { color: var(--brand); }
  .month { margin-top: 28px; padding-top: 22px; border-top: 1px solid var(--line); }
  .month h3 { margin: 0 0 12px; font-size: 18px; font-weight: 800; letter-spacing: -0.03em; }
  .verdict { margin: 16px 0 0; padding: 16px 18px; background: var(--band); border-radius: 14px; font-size: 16px; } .verdict b { font-weight: 800; }
  .verdict .minus { color: #B42318; } .verdict .plus { color: #15703A; }
  .fine { margin: 18px 0 0; font-size: 12.5px; line-height: 1.6; color: var(--mute); }
  .btn { display: inline-block; padding: 14px 20px; font: inherit; font-size: 15.5px; font-weight: 700; color: #fff; background: var(--ink); border: 0; border-radius: 12px; text-decoration: none; cursor: pointer; }
  .btn.line { color: var(--ink); background: #fff; box-shadow: inset 0 0 0 1.5px var(--ink); }
  .acts { display: flex; flex-wrap: wrap; gap: 10px; margin-top: 20px; }
  ul { list-style: none; margin: 0; padding: 0; }
  .cal li { display: grid; grid-template-columns: 1fr auto; gap: 2px 14px; align-items: center; padding: 13px 0; border-top: 1px solid var(--line); }
  .cal b { font-size: 16.5px; font-weight: 700; letter-spacing: -0.02em; }
  .cal .len { margin-left: 7px; padding: 2px 7px; font-size: 12px; font-weight: 700; color: var(--brand-ink); background: var(--peach); border-radius: 6px; white-space: nowrap; }
  .cal .d { grid-column: 1; font-size: 14px; color: var(--sub); }
  .cal .pre { grid-column: 2; grid-row: 1 / span 2; text-align: right; font-size: 12.5px; line-height: 1.4; color: var(--mute); } .cal .pre strong { display: block; font-size: 16px; color: var(--ink); font-variant-numeric: tabular-nums; }
  .cal a { color: inherit; }
  .todo li { padding: 18px 0; border-top: 1px solid var(--line); }
  .todo .w { font-size: 13px; font-weight: 700; color: var(--brand-ink); }
  .todo b { display: block; margin: 1px 0 4px; font-size: 17.5px; line-height: 1.4; font-weight: 700; letter-spacing: -0.025em; }
  .todo p { margin: 0; font-size: 15px; color: var(--sub); } .todo a { font-size: 14px; font-weight: 600; white-space: nowrap; }
  .foot { margin-top: 64px; padding: 34px 0 48px; background: var(--band); } .foot p { margin: 0 0 16px; font-size: 17px; font-weight: 700; letter-spacing: -0.02em; }
  .foot small { display: block; margin-top: 18px; font-size: 13px; color: var(--mute); }
  [hidden] { display: none !important; }
  @media (max-width: 420px) { .form { gap: 14px 10px; } .in input { padding-left: 12px; } .in i { padding-right: 11px; } }
  @media print { .top span, .acts, .foot { display: none; } }
"""

CALC_HTML = """<section aria-labelledby="calc-h">
  <h2 id="calc-h" style="margin-top:0">내 상품으로 셈해 보기</h2>
  <p class="h2sub">지금 칸에는 예시 숫자가 들어 있어요. 내 상품 숫자로 바꾸면 바로 다시 계산해요. 넣은 숫자는 어디로도 보내지 않아요.</p>
  <div class="form" id="form">
    <label>판매가<span class="in"><input id="r-price" inputmode="numeric" value="30,000"><i>원</i></span></label>
    <label>원가<span class="in"><input id="r-cost" inputmode="numeric" value="9,000"><i>원</i></span></label>
    <label>배송·포장비<span class="in"><input id="r-ship" inputmode="numeric" value="3,000"><i>원</i></span><small>내가 부담하는 돈만</small></label>
    <label>판매 수수료<span class="in"><input id="r-fee" inputmode="decimal" value="6"><i>%</i></span><small>결제 수수료까지 더해서</small></label>
    <label>쿠폰·할인<span class="in"><input id="r-coupon" inputmode="decimal" value="0"><i>%</i></span></label>
    <label>보고서 광고비<span class="in"><select id="r-vat"><option value="ex">부가세 별도</option><option value="in">부가세 포함</option></select></span><small>모르면 그대로 두세요</small></label>
  </div>
  <div class="out" aria-live="polite">
    <p class="k">본전이 되는 ROAS</p>
    <p class="n" id="o-be">-</p>
    <p class="s" id="o-say"></p>
    <table class="cp"><caption>쿠폰을 붙이면 본전이 이렇게 올라가요</caption><tbody id="o-cp"></tbody></table>
  </div>
  <div class="month">
    <h3>이번 달, 남았을까?</h3>
    <div class="form">
      <label>이번 달 광고비<span class="in"><input id="r-spend" inputmode="numeric" placeholder="100"><i>만원</i></span></label>
      <label>보고서 ROAS<span class="in"><input id="r-roas" inputmode="numeric" placeholder="300"><i>%</i></span></label>
    </div>
    <p class="verdict" id="o-month">광고비와 ROAS를 넣으면 남은 돈을 알려 드려요.</p>
  </div>
  <p class="fine">ROAS는 광고비로 만든 매출이에요. 1만원을 써서 3만원어치 팔았으면 300%예요. 판매가, 원가, 배송비는 부가세가 들어간 금액으로 넣어 주세요.
  일반과세자 기준이고 인건비, 임대료, 반품은 빠져 있어요. 면세 상품이나 간이과세자는 결과가 달라요.</p>
  <div class="acts"><button type="button" class="btn line" id="r-share">동료에게 계산기 보내기</button></div>
</section>"""

UI = """<script>
(function () {
  var C = window.RoasCalc, $ = function (id) { return document.getElementById(id); }, KEY = 'edith-roas-calc';
  var ids = ['price', 'cost', 'ship', 'fee', 'coupon', 'vat', 'spend', 'roas'], money = { price: 1, cost: 1, ship: 1, spend: 1 };
  function num(id) { var v = String($('r-' + id).value).replace(/[^0-9.]/g, ''); return v ? Number(v) || 0 : 0; }
  function won(n) { return Math.round(n).toLocaleString('ko-KR') + '원'; }
  function big(n) { n = Math.round(Math.abs(n) / 1000) / 10; return n >= 1 ? n.toLocaleString('ko-KR') + '만원' : won(Math.round(n * 10000)); }
  function up(n) { return Math.ceil(n - 1e-6); }
  function pct(n) { return up(n).toLocaleString('ko-KR') + '%'; }   // 본전은 올림 — 이만큼은 나와야 손해가 아니다
  function save() { try { var o = {}; ids.forEach(function (k) { o[k] = $('r-' + k).value; }); localStorage.setItem(KEY, JSON.stringify(o)); } catch (e) {} }
  function load() { try { var o = JSON.parse(localStorage.getItem(KEY) || '{}'); ids.forEach(function (k) { if (o[k] != null && o[k] !== '') $('r-' + k).value = o[k]; }); } catch (e) {} }
  function run() {
    var s = { price: num('price'), cost: num('cost'), ship: num('ship'), fee: num('fee'), coupon: Math.min(num('coupon'), 100), adVat: $('r-vat').value };
    var p = C.plan(s), be = $('o-be'), say = $('o-say');
    if (!s.price) { be.className = 'n none'; be.textContent = '판매가를 넣어 주세요'; say.textContent = ''; }
    else if (p.be === null) { be.className = 'n none'; be.textContent = '광고를 켜면 손해예요'; say.textContent = '광고비를 쓰기 전부터 한 건에 ' + won(-p.left) + '이 모자라요. 판매가나 원가부터 바꿔야 해요.'; }
    else {
      be.className = 'n'; be.textContent = pct(p.be);
      say.innerHTML = '주문 한 건에 광고비를 <b>' + won(Math.floor(p.maxAd)) + '</b>까지 쓸 수 있어요. 광고비 1만원을 쓰면 매출이 <b>' + won(up(p.be) * 100) + '</b>은 나와야 본전이에요.';
    }
    var list = [0, 10, 20, 30];
    if (list.indexOf(s.coupon) < 0) { list.push(s.coupon); list.sort(function (a, b) { return a - b; }); }
    $('o-cp').innerHTML = s.price ? C.coupons(s, list).map(function (r) {
      return '<tr' + (r.coupon === s.coupon ? ' class="on"' : '') + '><td>' + (r.coupon ? r.coupon + '% 할인' : '할인 없음') + '</td><td>' + (r.be === null ? '팔수록 손해' : pct(r.be)) + '</td></tr>';
    }).join('') : '';
    var spend = num('spend') * 10000, roas = num('roas'), m = spend && roas ? C.month(s, spend, roas) : null, box = $('o-month');
    if (!m) box.textContent = '광고비와 ROAS를 넣으면 남은 돈을 알려 드려요.';
    else {
      var ok = m.profit >= 0;
      box.innerHTML = '약 ' + Math.round(m.orders).toLocaleString('ko-KR') + '건을 팔아 광고비까지 빼고 <b class="' + (ok ? 'plus">' + big(m.profit) + ' 남았어요' : 'minus">' + big(m.profit) + ' 손해예요') + '</b>.' +
        (ok || p.be === null ? '' : ' 본전까지 ROAS ' + (up(p.be) - roas).toLocaleString('ko-KR') + '%포인트가 모자라요.');
    }
    save();
  }
  load();
  ids.forEach(function (k) {
    var el = $('r-' + k);
    el.addEventListener('input', run); el.addEventListener('change', run);
    if (money[k]) el.addEventListener('blur', function () { var n = num(k); if (n) el.value = n.toLocaleString('ko-KR'); });
    if (el.tagName === 'INPUT') el.addEventListener('focus', function () { el.select(); });
  });
  $('r-share').addEventListener('click', function () {
    var url = location.href.split('#')[0].split('?')[0] + '?ref=share', b = this;
    var done = function () { b.textContent = '링크를 복사했어요'; setTimeout(function () { b.textContent = '동료에게 계산기 보내기'; }, 1600); };
    if (navigator.share) { navigator.share({ title: document.title, url: url }).catch(function () {}); return; }
    try { navigator.clipboard.writeText(url).then(done, function () { prompt('이 링크를 복사하세요', url); }); } catch (e) { prompt('이 링크를 복사하세요', url); }
  });
  run();
  // 지난 날짜는 숨긴다(한국 시각) — 묶음이 비면 제목째, 이미 지난 '4주 전'도 뺀다
  var today = new Date(Date.now() + 9 * 3600 * 1000).toISOString().slice(0, 10);
  document.querySelectorAll('li[data-until]').forEach(function (li) { if (li.getAttribute('data-until') < today) li.hidden = true; });
  document.querySelectorAll('.pre[data-day]').forEach(function (e) { if (e.getAttribute('data-day') < today) e.hidden = true; });
  document.querySelectorAll('section[data-list]').forEach(function (s) { if (!s.querySelector('li:not([hidden])')) s.hidden = true; });
})();
</script>"""


def _cal_row(c, site):
    esc = html.escape
    n = days(c)
    size = f'<span class="len">{n}일 연휴</span>' if c.get("rest") and n > 1 else ('<span class="len">쉬는 날</span>' if c.get("rest") else "")
    note = esc(c.get("note") or "")
    if note and c.get("issue"):
        note = f'<a href="{site}/{c["issue"]}.html">{note}</a>'
    return (f'<li data-until="{c.get("end") or c["date"]}"><div><b>{esc(c["name"])}</b>{size}</div>'
            f'<div class="d">{when_text(c)}{" · " + note if note else ""}</div><div class="pre" data-day="{lead(c)}">4주 전<strong>{lead(c).month}/{lead(c).day}</strong></div></li>')


def render(data, site, when):
    """선물 페이지 HTML. when = '아침 8시'(설정의 발송 시각)."""
    esc = html.escape
    until = lambda it: f' data-until="{esc(it["until"])}"' if it.get("until") else ""   # noqa: E731
    todo = "".join(
        f'<section data-list aria-label="{esc(g["name"])}"><h2>{esc(g["name"])}</h2><p class="h2sub">EDIT H가 두 곳 이상에서 확인해 보낸 소식에서 골랐어요.</p><ul class="todo">'
        + "".join(f'<li{until(it)}><span class="w">{esc(it["when"])}</span><b>{esc(it["do"])}</b><p>{esc(it["detail"])} '
                  f'<a href="{site}/{it["issue"]}.html">그날 소식 보기</a></p></li>' for it in g["items"]) + "</ul></section>"
        for g in data["groups"])
    src = data["calendar_source"]
    rest3 = sum(1 for c in data["calendar"] if c.get("rest") and days(c) >= 3)
    return f"""<!DOCTYPE html>
<html lang="ko"><head><meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="robots" content="noindex">
<meta name="theme-color" content="#FFFFFF">
<title>{esc(data["title"])} | EDIT H</title>
<link rel="icon" type="image/png" href="../favicon.png">
<link rel="preconnect" href="https://cdn.jsdelivr.net" crossorigin>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css">
<style>{CSS}</style></head>
<body>
<header class="top"><div class="wrap"><a class="logo" href="{site}/">EDIT<i> H</i></a><span>구독 선물</span></div></header>
<main class="wrap">
  <h1>광고비, 얼마까지<br>써도 <em>남을까?</em></h1>
  <p class="lead">{esc(data["subtitle"])}</p>
  {CALC_HTML}
  <section data-list aria-labelledby="cal-h">
    <h2 id="cal-h">2027 마케팅 달력</h2>
    <p class="h2sub">3일 이상 쉬는 연휴가 {rest3}번 있어요. 오른쪽은 4주 전 날짜예요. 준비를 시작할 날로 잡아 보세요.</p>
    <ul class="cal">{"".join(_cal_row(c, site) for c in data["calendar"])}</ul>
    <div class="acts"><a class="btn" href="{esc(data["slug"])}.ics" download="2027-marketing-calendar.ics">달력 파일 받기</a></div>
    <p class="fine">달력 파일(.ics)을 열면 날짜와 4주 전 알림이 한꺼번에 들어가요. 안드로이드는 쓰는 캘린더 앱에 따라 열리지 않을 수 있어요.
    공휴일은 <a href="{esc(src["url"])}">{esc(src["name"])}</a>를 따랐어요. 임시공휴일이 새로 정해지면 달라질 수 있어요.</p>
  </section>
  {todo}
</main>
<footer class="foot"><div class="wrap"><p>{when}, 꼭 알아야 할 소식 10가지를 메일로 보내 드려요.</p>
  <a class="btn" href="{site}/subscribe.html?ref=calc">무료로 구독하기</a>
  <small>{esc(data["as_of"].replace("-", "."))} 기준이에요. <a href="{site}/">지난 호 보기</a></small></div></footer>
<script>
{CALC_JS.read_text(encoding="utf-8")}</script>
{UI}
</body></html>
"""
