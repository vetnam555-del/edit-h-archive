#!/usr/bin/env python3
"""구독 신청·수신 거부 자동 반영 — Formspree 알림 메일(Gmail IMAP, 읽기 전용) → GitHub Secret SUBSCRIBERS.

subscribe.html·unsubscribe.html 은 Formspree 로 보내고, Formspree 는 폼 주인 메일로
'[EDIT H] 신규 구독 신청' / '[EDIT H] 수신 거부 신청' 알림을 보낸다(Reply-To = 신청한 주소).
뉴스레터에 '수신 거부'라고만 답장해도 명단에서 뺀다(2026-12-28~) — Formspree 가 '접수했다'고 답했는데 알림이 안 올 때가 있어 폼 말고 길이 하나 더 있어야 한다.
알림이 온 순서가 아니라 신청을 낸 순서로 따진다(latest_only) — 해지 한 번이 두 폼에서 따로 오고, 하나가 늦게 올 수 있다.
sync-subscribers.yml 이 오늘 호를 올린 직후와 다른 작업이 끝날 때마다 이 알림을 읽어 목록을 고치고, 새 구독자에게 환영 메일을 보낸다.

안전장치(목록은 공개 저장소에 둘 수 없어 Secret 에만 있고, Secret 은 되읽을 수 없다):
- 지금 SUBSCRIBERS 가 비었거나 읽을 수 없으면 아무것도 쓰지 않는다.
- 바꾸기 전 값을 SUBSCRIBERS_BACKUP 에 먼저 저장한다(되돌리기: 그 값을 SUBSCRIBERS 에 붙여넣기).
- 수신 거부로 빠진 주소 말고는 기존 항목이 하나라도 사라지면 쓰지 않는다. 기존 항목은 적힌 그대로 둔다('이름 <주소>' 포함).
- 공개 저장소·공개 로그라 주소는 저장·출력하지 않는다. 어디까지 읽었는지와 보류한 구독의 알림 번호(IMAP UID)만 automation/subscribers_sync.json 에 남긴다.

  python3 automation/sync_subscribers.py --dry-run   # 읽기만: 몇 건 추가·제거될지 숫자로
  python3 automation/sync_subscribers.py             # 반영(+ 환영 메일)
  python3 automation/sync_subscribers.py --since 2026-09-20   # 처음 한 번: 이 날짜 뒤 알림까지 거슬러 반영
처음 실행(상태 파일 없음)은 --since 가 없으면 지금 시점을 기준점으로만 잡는다 — 예전 신청을 다시 처리해
이미 손으로 정리한 목록을 흔들거나 옛 신청자에게 환영 메일을 보내지 않으려고.
필요한 환경변수: SMTP_USER·SMTP_PASSWORD(Gmail 앱 비밀번호), SUBSCRIBERS, GH_ADMIN_TOKEN, GITHUB_REPOSITORY
"""
import argparse
import contextlib
import datetime as dt
import email
import email.errors
import email.header
import email.utils
import html
import imaplib
import json
import os
import re
import smtplib
import ssl
import sys
from email.utils import formataddr
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, MANIFEST, ROOT, load_config, now_kst, send_time_ko  # noqa: E402
from edith.mail_head import new_mail  # noqa: E402
from edith.mailbox import open_mailbox  # noqa: E402
from send_newsletter import EMAIL, UNSUB_MAIL, notice  # noqa: E402

STATE = AUTOMATION / "subscribers_sync.json"
SUB_SUBJECT, UNSUB_SUBJECT = "신규 구독 신청", "수신 거부 신청"
_SKIP_DOMAINS = ("formspree.io",)


def _addr(entry):
    m = EMAIL.search(entry or "")
    return m.group(0).lower() if m else None


def split_entries(raw):
    """SUBSCRIBERS 원문 → 항목 목록(쉼표·세미콜론·줄바꿈). 항목은 적힌 그대로 둔다."""
    return [p.strip() for p in re.split(r"[,\n;]+", raw or "") if p.strip()]


def _decoded(raw, charset):
    """메일 글자. 이름표가 낯설거나(x-windows-949 등) 틀려도 멈추지 않는다 — 메일 한 통 때문에 구독 반영 전체가 서면 안 된다."""
    for enc, errors in ((charset or "utf-8", "replace"), ("utf-8", "strict"), ("cp949", "replace")):
        try:
            return raw.decode(enc, errors)
        except (LookupError, ValueError):
            continue


def _words(part):
    return _decoded(part.get_payload(decode=True) or b"", part.get_content_charset())


def _plain(msg):
    return next((_words(p) for p in msg.walk() if p.get_content_type() == "text/plain"), "")


def _who(msg, header="From"):
    return email.utils.parseaddr(str(msg.get(header, "")))[1].lower()


def submitted_address(msg, me):
    """알림 메일에서 신청한 주소: Reply-To(Formspree 가 email 칸으로 채움) → 보낸 사람(메일 앱의 '구독 취소' 버튼) → 본문 'email' 칸 → 본문의 첫 외부 주소."""
    for header in ("Reply-To", "From"):
        a = _who(msg, header)
        if a and not a.endswith(_SKIP_DOMAINS) and a != me:
            return a
    body = _plain(msg)
    m = re.search(r"(?im)^\s*email\s*[:：]?\s*\n?\s*(" + EMAIL.pattern + ")", body)
    if m:
        return m.group(1).lower()
    for a in EMAIL.findall(body):
        a = a.lower()
        if not a.endswith(_SKIP_DOMAINS) and a != me:
            return a
    return None


_REPLY, _FORWARD = re.compile(r"^\s*(re|답장|회신)\s*:", re.I), re.compile(r"^\s*(fwd?|전달)\s*:", re.I)
_ASK = r"(요|해요|합니다|할게요|할래요|하고싶어요|하겠습니다|해주세요|해주십시오|신청(해요|합니다|이요)?|바랍니다|부탁(해요|드려요|드립니다|드릴게요)?)?"
_STOP = re.compile(rf"(edith)?(뉴스레터|이메일|메일)?[을를]?(이제)?수신거부{_ASK}"
                   rf"|(edith|뉴스레터|이메일|메일)+[을를]?(이제)?((구독취소|구독해지|해지){_ASK}|그만(받을게요|받을래요|받고싶어요|보내주세요))|unsubscribe", re.I)


def reply_stop(msg, me):
    """뉴스레터에 온 답장의 첫마디가 '수신 거부'면 보낸 사람 주소, 아니면 None.
    호마다 독자에게 질문을 하므로 '구독 취소!'처럼 다른 서비스 이야기일 수 있는 말은 받지 않는다. '수신거부 버튼이 안 보여요'도 사람이 읽는다."""
    a = _who(msg)
    parts = {p.get_content_type(): p for p in reversed(list(msg.walk())) if p.get_content_maintype() == "text"}
    part = parts.get("text/plain") or parts.get("text/html")
    if not a or a == me or a.endswith(_SKIP_DOMAINS) or part is None:
        return None
    body = _words(part)
    if part.get_content_type() == "text/html":
        body = re.sub(r"(?is)<(style|script|title)\b.*?</\1>", "", body)
        body = html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"(?i)<(br|/?p|/?div|/?li|/?tr)\b[^>]*>", "\n", body)))
    for said in re.split(r"[.!?~\n\r]+", body):
        said = re.sub(r"[\s,^…·'\"“”‘’()\u200b]+|안녕하세요", "", said)
        if said:
            return a if _STOP.fullmatch(said) else None
    return None


def _subject(msg):
    raw = msg.get("Subject", "")
    parts = [(str(raw), None)]
    try:
        parts = email.header.decode_header(raw)
        return str(email.header.make_header(parts))
    except (email.errors.MessageError, LookupError, ValueError):
        return "".join(p if isinstance(p, str) else _decoded(p, enc) for p, enc in parts)


def mail_kind(subject):
    """제목으로 보는 갈래: 'sub'(구독 신청 알림) · 'unsub'(수신 거부 알림, 메일 앱의 '구독 취소') · 'reply'(답장) · None."""
    if _REPLY.match(subject):
        return "reply"
    if _FORWARD.match(subject):
        return None
    return "sub" if SUB_SUBJECT in subject else "unsub" if UNSUB_SUBJECT in subject else None


def asked(msg, me):
    """(뜻, 주소). 뜻은 mail_kind 와 같되 첫마디가 '수신 거부'인 답장은 'unsub' 이다.
    명단을 고치는 여기와 숫자를 세는 collect_metrics.mailbox 가 같이 쓴다 — 따로 가릴 때는 답장으로 한 해지를 일반 답장으로 셌다(2026-12-28)."""
    kind = mail_kind(_subject(msg))
    if kind == "reply":
        a = reply_stop(msg, me)
        return ("unsub", a) if a else (kind, _who(msg))
    a = submitted_address(msg, me) if kind else None
    return (kind, a) if a else (None, None)


_LOGGED = re.compile(r"\bSubmitted (?:at )?(\d{1,2}:\d{2} [AP]M) - (\d{1,2} [A-Z][a-z]+ \d{4})")
_ISO = r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z)"
_STAMP = re.compile(rf"(?m)^(?:un)?subscribed_at:\s*{_ISO}\s*$")
_PRESSED = re.compile(rf"(?m)^pressed_between:\s*{_ISO}/{_ISO}\s*$")
_PRESS, _AFTER = (re.compile(rf"(?m)^{name}:\s*([a-z0-9]{{12,40}})\s*$") for name in ("press_id", "after_unsub"))   # 누를 때마다 화면이 새로 뽑는 번호, 해지를 마친 화면에서 이어 낸 구독이면 그 해지의 번호


def _time(text, fmt):
    """글자 → 시각. 폼은 누구나 아무 값이나 넣어 보낼 수 있으니 틀린 날짜면 멈추지 않고 None."""
    try:
        return dt.datetime.strptime(text, fmt)
    except ValueError:
        return None


SLACK = dt.timedelta(seconds=2)   # 메일함이 적은 받은 시각보다 실제로 받은 때가 이만큼까지 늦을 수 있다고 본다: 초 아래를 버린 1초 + 어긋남 1초(12/28 에 알림 33통에서 0.4초까지, 사이트와 구글의 시계는 0.2초 안)


def _asked_at(msg, kind, got):
    """(그 신청의 번호와 적힌 시각들, 이보다 이르지 않다, 이보다 늦지 않다, 어느 번호의 해지에 이어 낸 구독인가). 시각은 모두 UTC. got 은 메일함이 적은 받은 시각.
    어느 신청이든 그 메일을 받기 전에 냈다. 그보다 좁게는 증거가 서로 맞을 때만 잡고, 어긋나면 어느 쪽이 맞는지 고르지 않고 넓힌다 — 넘겨짚으면 해지한 분을 다시 넣는다(2026-12-28 재검수).
    - 서버 시계로 잰 때(assets/clock.js)가 접수처가 알림 끝에 적은 분('Submitted 04:41 PM - 27 December 2026')과 1분 안으로 맞으면 잰 폭. 어긋나면 둘 다 품게 넓힌다.
    - 못 쟀으면 늦은 쪽은 받은 때까지다. 접수처가 적은 분이나 기기 시계로 당겨 잡으면, 둘이 몇 초만 이르게 적혀도 그 앞의 구독이 이긴다.
      알림이 하루 가까이 늦었을 때만, 접수처가 적은 분과 기기 시계 가운데 늦은 쪽의 14시간 뒤에서 자른다(시간대가 달라도 그 안이고, 한쪽이 날짜를 틀려도 된다).
    - 못 쟀으면 이른 쪽은 접수처가 적은 분의 14시간 앞. 구독은 기기 시계가 그보다도 앞이면 기기 시계의 2분 앞이다(접수처가 하루 밀려 적고 알림도 그만큼 늦었을 수 있다).
      해지는 넓히지 않는다. 새 해지가 앞의 해지와 같은 신청으로 묶일 수 있다.
      접수처와 기기 시계가 2분 안으로 맞고 알림도 10분 안에 왔을 때만 둘 중 이른 쪽의 2분 앞까지 좁힌다.
    - 독자가 직접 쓴 메일은 받은 시각뿐이다. 해지는 10분, 구독은 14시간까지 늦게 왔을 수 있다고 본다.
    번호는 화면이 누를 때마다 새로 뽑는다. 답장이나 번호를 싣기 전의 화면에서 낸 신청에는 없다(None)."""
    minute, zone, late = dt.timedelta(minutes=1), dt.timedelta(hours=14), got + SLACK
    if not _who(msg).endswith(_SKIP_DOMAINS):
        return None, got - (10 * minute if kind == "unsub" else zone), late, None
    text, iso = _plain(msg), "%Y-%m-%dT%H:%M:%S.%f%z"
    device = _time((_STAMP.findall(text) or [""])[-1], iso)
    low, high = (_time(t, iso) for t in (_PRESSED.findall(text) or [("", "")])[-1])
    after = (_AFTER.findall(text) or [None])[-1]
    at = _time(" ".join((_LOGGED.findall(text) or [""])[-1]) + " +0000", "%I:%M %p %d %B %Y %z")
    press = next(((x, device, low, high) for x in _PRESS.findall(text)[-1:]), None)
    if at and at > got + zone:   # 어느 시간대로 봐도 받은 뒤다. 안 적힌 것으로 본다
        at = None
    timed = low and high and low <= min(high, late) and high < low + minute
    near = at if at and at <= got else got
    if timed and near - minute <= high and low < near + minute:
        return press, low, min(high, late), after
    if not at:
        return press, got - dt.timedelta(days=LOOK_BACK), late, after
    fresh, last = at <= got < at + 10 * minute, min(late, max(at + minute, device, high or device) + zone) if device else late
    if timed:
        return press, min(low, at - minute), min(late, max(high, at + minute) + SLACK) if fresh else last, after
    if fresh and device and at - 2 * minute <= device < at + 3 * minute:
        return press, min(at, device) - 2 * minute, last, after
    return press, min(at - zone, device - 2 * minute) if device and kind == "sub" else at - zone, last, after


def _search(imap, crit):
    """찾은 메일 번호. 메일함이 거절하면 멈춘다 — 못 읽은 채 읽은 위치만 넘기면 그 신청이 사라진다."""
    typ, data = imap.uid("SEARCH", None, crit)
    if typ != "OK":
        raise imaplib.IMAP4.error(f"SEARCH {typ}")
    return sorted(int(u) for u in (data[0].split() if data and data[0] else []))


def _fetch(imap, uid, what):
    """메일 한 통. 그사이 지워졌으면 None, 메일함이 거절하면 멈춘다."""
    typ, got = imap.uid("FETCH", str(uid), what)
    if typ != "OK":
        raise imaplib.IMAP4.error(f"FETCH {typ}")
    return got if got and isinstance(got[0], tuple) else None


def _open(imap, uid, me):
    """메일 한 통 → (uid, 'sub'|'unsub', 주소, *_asked_at). 신청이 아니면 None."""
    head = _fetch(imap, uid, "(BODY.PEEK[HEADER.FIELDS (SUBJECT)])")
    if not head or not mail_kind(_subject(email.message_from_bytes(head[0][1]))):
        return None
    got = _fetch(imap, uid, "(INTERNALDATE BODY.PEEK[])")
    if not got:
        return None
    msg = email.message_from_bytes(got[0][1])
    kind, a = asked(msg, me)
    if kind not in ("sub", "unsub"):
        return None
    when = re.search(rb'INTERNALDATE "\s*([^"]+)"', b" ".join(x[0] if isinstance(x, tuple) else x for x in got)).group(1).decode()
    return (uid, kind, a, *_asked_at(msg, kind, dt.datetime.strptime(when, "%d-%b-%Y %H:%M:%S %z").astimezone(dt.timezone.utc)))


LOOK_BACK = 60   # 늦게 온 알림을 견줘 볼 지난 신청의 범위(일)


def _handled(imap, me, last):
    """이미 반영한 신청(최근 LOOK_BACK 일, 받은편지함에 남아 있는 알림과 답장). 새 신청이 있을 때만 읽는다."""
    since = now_kst() - dt.timedelta(days=LOOK_BACK)
    found = _search(imap, f'(UID 1:{last} SUBJECT "[EDIT H]" SINCE {since:%d-%b-%Y})')
    return [e for e in (_open(imap, u, me) for u in found) if e]


def _same(a, b):
    """한 번의 신청이 알림 둘로 온 것인가(수신 거부는 두 폼에 같이 보낸다). 두 폼에 보낸 글은 글자까지 같으니, 번호가 같고 함께 적힌 시각도 서로 다르지 않아야 한다.
    낸 때로 볼 수 있는 폭이 서로 겹치지 않으면 한 번에 낸 것일 수 없다. 번호와 기기 시각이 같아도 다른 신청이다.
    번호가 없으면 저마다 다른 신청으로 본다 — 늦게 온 둘째 알림과 시계가 다른 기기로 한 새 해지가 글자까지 똑같을 수 있어, 묶으면 새 해지를 건너뛴다."""
    return (a[1:3] == b[1:3] and a[3] and b[3] and a[3][0] == b[3][0] and all(x == y for x, y in zip(a[3], b[3]) if x and y)
            and not _order(a, b))


def _order(sub, unsub):
    """앞의 신청이 뒤의 신청보다 확실히 나중이면 1, 확실히 먼저면 -1, 가릴 수 없으면 0. 구독과 해지를 견줄 때 0이면 해지를 따른다."""
    (low, high), (low_u, high_u) = sub[4:6], unsub[4:6]
    return 1 if low > high_u else -1 if high < low_u else 0


def _settle(mails):
    """그 알림들만 보고 정한 것 (알림 → 어느 신청인가, {구독 신청: (주소, 그 사람의 모든 해지보다 확실히 나중 1 · 가릴 수 없음 0 · 확실히 먼저 -1)}).
    신청은 처음 온 알림의 uid 로 부른다."""
    ask, sent = {}, {}   # 알림마다 어느 신청인가, 신청마다 그 알림들
    for e in mails:
        k = ask[e[0]] = next((k for k, seen in sent.items() if all(_same(m, e) for m in seen)), e[0])
        sent.setdefault(k, []).append(e)
    asks = {k: (*m[0][:4], min(e[4] for e in m), min(e[5] for e in m), m[0][6]) for k, m in sent.items()}   # 견줄 값. 알림이 여럿이면 이른 쪽도 늦은 쪽도 가장 이른 것으로

    def order(s):
        offs = [u for u in asks.values() if u[1:3] == ("unsub", s[2])]
        ids = [u[3][0] for u in offs if u[3]]

        def one(u):
            o, n = _order(s, u), ids.count(u[3][0]) if u[3] else 0
            if n > 1:   # 번호는 같은데 한 번에 낸 것일 수 없는 해지가 둘이다. 기록이 어긋난 것이라 이어 냈다는 말도, 확실히 먼저 낸 구독이라는 말도 하지 않는다
                return max(o, 0)
            return min(1, o + (n == 1 and u[3][0] == s[6]))   # 해지를 마친 화면에서 이어 낸 구독은 한 단계 올려 본다: 시각으로 가릴 수 없어도 그 해지보다 나중이다. 시각이 확실히 앞이면 가릴 수 없는 것으로 둔다
        return min(map(one, offs), default=1)
    return ask, {k: (s[2], order(s)) for k, s in asks.items() if s[1] == "sub"}


def latest_only(new, done=()):
    """새 신청(new)을 [(uid, 뜻, 주소)]로. 그 사람이 낸 모든 해지보다 확실히 나중인 구독이 있을 때만 구독이고, 아니면 해지다(done 은 이미 반영한 신청).
    같은 신청의 두 번째 알림과 지난 신청은 뜻을 'skip' 으로 바꾼다. 수신 거부는 두 폼에 같이 보내 알림이 따로 온다(2026-12-28~) —
    하나를 반영하고 다시 구독한 뒤에 나머지가 늦게 오면, 온 순서로는 그 구독이 지워진다.
    해지보다 나중인지 가릴 수 없는 구독은 'hold' 로 따로 알린다 — 명단에는 넣지 않지만 말없이 버리지도 않는다."""
    ask, subs = _settle([*done, *new])
    back, unsure = ({a for a, o in subs.values() if o == want} for want in (1, 0))   # 지금 구독하려는 것이 확실한 주소, 그럴 수도 있는 주소

    def verdict(e):
        o = subs[ask[e[0]]][1] if e[1] == "sub" else None
        if o == 1:
            return "sub"
        if e[2] in back:
            return "skip"
        return "unsub" if e[1] == "unsub" else "hold" if o == 0 else "skip"
    seen, out = {ask[e[0]] for e in done}, []
    for e in new:
        kind = "skip" if ask[e[0]] in seen else verdict(e)
        out.append((e[0], kind, e[2]))
        if kind == "unsub" and e[2] in unsure:   # 다시 구독한 것부터 반영했는데 해지 알림이 늦게 왔을 수도 있다
            out.append((e[0], "hold", e[2]))
        seen.add(ask[e[0]])
    return out


def _recall(events, new, done, held, listed):
    """보류했던 구독이 모든 해지보다 뒤인 것으로 확인되면 되살린다. (되살린 것을 더한 판정, 다음 실행에 넘길 기록). listed 는 지금 명단에 있는 주소.
    해지 알림 둘 가운데 늦게 적힌 것이 먼저 오면 둘째가 와야 앞뒤가 가려진다. 두 알림을 한꺼번에 읽었든 따로 읽었든 명단이 같아야 한다.
    기록은 보류한 구독마다 [구독 알림, 보류할 때 명단에 있었나]. 공개되는 파일이라 번호(uid)만 적는다.
    held 는 그 앞뒤로 온 메일이 모두 받은편지함에 있는 기록뿐이다(_intact). 하나라도 치워졌으면 그것이 나중에 한 해지였을 수 있다.
    뜻은 'late', 보류할 때 이미 구독자였으면 환영 메일을 또 보내지 않게 'back'."""
    ask, subs = _settle([*done, *new])
    read, held = {ask[e[0]] for e in done}, {h[0]: h for h in held if h[0] in subs}
    was = {s for s, (_, o) in _settle(done)[1].items() if o == 1}   # 지난 실행까지 넣어 둔 구독
    odd = {subs[s][0] for s in was} - listed   # 넣어 둔 분이 명단에 없다. 손으로 뺐거나 해지 알림을 치웠을 수 있어 보류로 적지 않는다
    on = {a for _, kind, a in events if kind == "sub"} | listed - {a for _, kind, a in events if kind == "unsub"}
    here = {e[2] for e in new}   # 이번에 새 알림이 온 주소. 새 알림도 없이 앞뒤가 가려졌으면 해지 알림이 오래돼(LOOK_BACK) 안 읽힌 것이다
    ready = {(subs[s][0], h[1]) for s, h in held.items() if subs[s][1] == 1 and subs[s][0] in here}
    more = {a: "back" if (a, 1) in ready else "late" for a, _ in ready if a not in on}
    on |= more.keys()   # 이번 실행 뒤 명단에 있는 주소
    lost = {a for a, o in subs.values() if o == 1} & here - on   # 알림만 보면 구독인데 명단에 없다. 넣지 않고 알리기만 한다
    keep = [held.get(s) or [s, int(a in listed)] for s, (a, o) in subs.items()
            if o == 0 and a not in on | odd and (s in held or s in was or s not in read)]   # 아직 가릴 수 없는 것만 적는다
    return events + [(new[-1][0], kind, a) for a, kind in sorted((more | dict.fromkeys(lost, "hold")).items())], keep


WATCH = 200   # 보류한 구독을 되살리려면 그 알림보다 이만큼 앞에 온 메일부터 빠짐없이 남아 있어야 한다. 구독 알림이 늦는 사이에 반영하고 치운 해지가 그 앞 번호일 수 있다. 늦은 메일을 다시 보내는 4~5일보다 길게 잡았다


def _intact(box, after, last):
    """after 번 뒤로 last 번까지 온 메일이 모두 받은편지함(box)에 있나. 번호는 받은편지함에 들어온 순서대로 붙고 건너뛰지 않으니, 빈 번호는 치워진 메일이다.
    치웠다가 되돌려 놓은 메일은 새 번호를 받아 옛 번호가 빈 채로 남는다."""
    return sum(u > after for u in box) == last - after


def read_events(imap, me, state, listed, since=None):
    """마지막으로 읽은 UID 뒤의 신청 [(uid, 뜻(latest_only, _recall), 주소)]와 새 상태. listed 는 지금 명단에 있는 주소.
    상태가 없고 since 도 없으면(첫 실행) 지금의 마지막 UID 를 기준점으로만 잡고 아무것도 처리하지 않는다."""
    imap.select("INBOX", readonly=True)
    uidvalidity, upcoming = (int(got[0]) if got and got[0] else 0 for _, got in map(imap.response, ("UIDVALIDITY", "UIDNEXT")))
    if not upcoming:
        notice("메일함이 다음 번호(UIDNEXT)를 알려 주지 않아 보류한 구독을 저절로 되살리지 않습니다")
    box = _search(imap, "ALL")
    max_uid = max([0] + box)
    if state.get("uidvalidity") == uidvalidity:
        last, held = state.get("last_uid", 0), state.get("held", [])
    elif since:
        last, held = 0, []
    else:
        return [], {"uidvalidity": uidvalidity, "last_uid": max_uid}
    crit = f'(UID {last + 1}:* SUBJECT "[EDIT H]"' + (f' SINCE {since:%d-%b-%Y})' if since else ")")
    uids = [u for u in _search(imap, crit) if u > last]
    new = [e for e in (_open(imap, u, me) for u in uids) if e]
    held = [h for h in held if upcoming and _intact(box, h[0] - WATCH - 1, max(max_uid, upcoming - 1))]   # 다음 번호를 못 받으면 맨 끝에서 치워진 메일을 알 수 없다
    events = []
    if new:
        done = _handled(imap, me, last) if last else []
        events, held = _recall(latest_only(new, done), new, done, held, set(listed))
    return events, {"uidvalidity": uidvalidity, "last_uid": max([last, max_uid] + uids), **({"held": held} if held else {})}


MOVE_GAP = 200   # 받은편지함 번호가 이만큼 밀리면 새 신청이 없어도 위치를 남긴다(보통 한 주치)


def should_record(state, new):
    """새 신청이 하나도 없던 실행에서 읽은 위치를 커밋할까. 매번 남기면 하루 스무 번 넘게 커밋만 쌓인다(2026-12-28~ 다른 작업이 끝날 때마다 돈다).
    처음 기준점을 잡을 때, 메일함이 바뀌었을 때, 로그인 막힘 표시를 지울 때, 위치가 많이 밀렸을 때만 남긴다.
    안 남겨도 다음 실행이 같은 곳부터 다시 읽을 뿐이라 빠지는 신청은 없다."""
    return (state.get("uidvalidity") != new["uidvalidity"] or "login_alert" in state
            or new["last_uid"] - state.get("last_uid", 0) >= MOVE_GAP)


def apply_events(entries, events):
    """(새 항목 목록, 추가된 주소, 제거된 주소). 같은 주소는 뒤엣것이 이긴다."""
    final = {}
    for _, kind, a in events:
        if kind in ("sub", "late", "back", "unsub"):
            final[a] = kind
    present = {_addr(e) for e in entries}
    removes = {a for a, k in final.items() if k == "unsub" and a in present}
    adds = [a for a, k in final.items() if k != "unsub" and a not in present]
    kept = [e for e in entries if _addr(e) not in removes]
    return kept + adds, adds, sorted(removes)


def check_safe(old_entries, new_entries, removes):
    """기존 항목이 수신 거부 말고 사라지면 안전하지 않다. (괜찮은가, 사유)."""
    if not old_entries:
        return False, "지금 SUBSCRIBERS 가 비어 있거나 읽을 수 없습니다 — 아무것도 쓰지 않습니다"
    lost = [e for e in old_entries if e not in new_entries and _addr(e) not in set(removes)]
    if lost:
        return False, f"수신 거부가 아닌 기존 항목 {len(lost)}개가 사라지려 합니다 — 쓰지 않습니다"
    return True, ""


def best_issues(n=3):
    """환영 메일에 붙일 지난 호 n개 — 최신 성과표(인스타 점수)가 높은 순, 점수가 없거나 같으면 최신 순.
    (반응 좋았던 호인지, 점수가 아직 없어 최근 호인지)를 함께 돌려준다."""
    issues = json.loads(MANIFEST.read_text(encoding="utf-8"))["issues"]
    recent = [i for i in issues if i.get("type") == "daily"][-14:] or issues[-14:]
    scores = {}
    snaps = sorted((AUTOMATION / "metrics" / "daily").glob("*.json"))
    if snaps:
        from collect_metrics import score
        posts = (json.loads(snaps[-1].read_text(encoding="utf-8")).get("instagram") or {}).get("posts") or {}
        scores = {day: score(row) or 0 for day, row in posts.items()}
    ranked = sorted(recent, key=lambda i: (scores.get(i["date"], -1), i["date"]), reverse=True)[:n]
    return ranked, any(scores.get(i["date"], 0) > 0 for i in ranked)


SENT_DIR = AUTOMATION / "sent"


def _delivered(day):
    """그 호가 구독자에게 실제로 발송됐나(automation/sent/{날짜}.json 의 sent > 0)."""
    try:
        return (json.loads((SENT_DIR / f"{day}.json").read_text(encoding="utf-8")).get("sent") or 0) > 0
    except (OSError, ValueError):
        return False


def first_issue(now=None):
    """새 구독자에게 바로 보낼 호 — 구독자 모두에게 이미 발송된 가장 최근 호(2026-10-09 운영자 요청 '이메일을 적으면 바로 뉴스레터').
    오늘 호가 올라왔는데 아직 안 나갔으면 None — 방금 명단에 넣었으니 곧 정기 발송으로 받는다(같은 호를 두 번 받지 않게)."""
    today = (now or now_kst()).date().isoformat()
    issues = sorted((i for i in json.loads(MANIFEST.read_text(encoding="utf-8")).get("issues", [])
                     if re.fullmatch(r"\d{4}-\d{2}-\d{2}", str(i.get("date", "")))), key=lambda i: i["date"], reverse=True)
    if any(i["date"] == today for i in issues) and not _delivered(today):
        return None
    return next((i for i in issues if _delivered(i["date"]) and (ROOT / i["filename"]).exists()), None)


def first_issue_message(sender, to_addr, cfg, issue):
    """가장 최근 호를 그대로(정기 발송과 같은 메일) — 맨 위에 '구독 첫 메일' 한 줄."""
    from send_newsletter import build_message
    page = (ROOT / issue["filename"]).read_text(encoding="utf-8")
    when = send_time_ko(cfg["send_time_kst"]).replace("오전", "아침")
    m = re.search(r'<table role="presentation" width="600"[^>]*>', page)
    if m:
        _, mo, d = issue["date"].split("-")
        banner = ('<tr><td class="px" style="padding:20px 36px 0; font-family:Pretendard,Apple SD Gothic Neo,Malgun Gothic,sans-serif; font-size:15px; line-height:1.8; color:#6B665E;">'
                  f'구독 고마워요. 기다리지 않게 가장 최근 호({int(mo)}/{int(d)})를 바로 보내드려요. 새 호는 {when}에 가요.</td></tr>')
        page = page[:m.end()] + banner + page[m.end():]
    msg = build_message(issue, page, to_addr, cfg, sender)
    del msg["Subject"]
    msg["Subject"] = f"{cfg['email']['subject_prefix']} 첫 메일이에요. {_no_dash(issue['title'])}"
    return msg


# 환영 메일의 소개 — 2026-12-23: '매일'·'H PICK'은 지금 메일(12/24~ '편지' 양식, 못 만든 날은 쉼)에 없는 말이라 뺐다
WHAT_WE_SEND = ("꼭 알아야 할 소식 열 가지를 골라 보내드려요. 하나는 조금 길게 쓰고, 나머지는 짧게 전해요. "
                "소식마다 기사를 두 곳씩 붙여 두니 더 궁금하면 눌러 보세요. 주말에도 보내요.")


def _no_dash(text):
    """지난 제목에 남은 긴 줄표를 쉼표로 — 새 구독자가 처음 보는 메일이라 지금 말투(edith/voice.py)에 맞춘다."""
    return re.sub(r"\s*[—–]\s*", ", ", str(text)).strip()


def welcome_message(sender, to_addr, cfg, now=None, first=None):
    """새 구독자 환영 메일(텍스트 + HTML). 첫 호가 언제 오는지, 먼저 읽어볼 지난 호 3개, 인스타, 스팸함 방지 부탁.
    first(바로 보내는 최근 호)가 있으면 '이어서 보내드렸어요'로 알린다."""
    import urllib.parse
    from send_newsletter import plain_refs
    site = cfg["site_url"]
    now = now or now_kst()
    hh, mm = map(int, cfg["send_time_kst"].split(":"))
    when = send_time_ko(cfg["send_time_kst"]).replace("오전", "아침")
    # 발송 작업은 발송 시각(08:00)에 새로 시작하며 그때 Secret 을 읽는다(send-newsletter.yml wait → send). 반영이 그 전이면 오늘 호부터 간다.
    day = "오늘" if now.hour * 60 + now.minute < hh * 60 + mm - 5 else "내일"
    picks, by_score = best_issues()
    unsub = f"{site}/unsubscribe.html?email={urllib.parse.quote(to_addr)}"
    insta = "https://www.instagram.com/edit.h.kr/"
    lead = "반응이 좋았던 지난 호" if by_score else "최근 호"
    from edith.gift import active_gift
    from edith.newsletter import B_ACC as ACC
    gift = active_gift(now.date().isoformat(), cfg)   # 구독 선물(E5) — 기간 안이면 맨 앞에
    gift_josa = "을" if gift and not gift["count_text"] else "를"   # '…달력'을 / '(11가지)'를
    gift_txt = (f"구독 선물로 '{gift['title']}'{gift['count_text']}{gift_josa} 준비했어요. {gift['pitch']}\n{gift['url']}\n\n"
                if gift else "")
    p = 'style="font-size:16px; line-height:1.85; color:#3A372F; margin:0 0 16px;"'
    link = "color:#0D0C0A; font-weight:700; text-decoration:underline;"
    gift_html = (f'<p {p}>구독 선물로 <a href="{gift["url"]}" style="{link}">{html.escape(gift["title"])}</a>{gift["count_text"]}{gift_josa} 준비했어요. '
                 f'{html.escape(gift["pitch"])}</p>' if gift else "")
    first_txt = (f"가장 최근 호를 이어서 바로 보내드려요. 새 호는 {when}에 가요." if first else f"{day} {when}에 첫 메일이 가요.")

    msg = new_mail()
    msg["Subject"] = f"{cfg['email']['subject_prefix']} 구독해 주셔서 고마워요" + ("" if first else f". {day} {when}에 만나요")
    msg["From"] = formataddr((cfg["email"]["from_name"], sender))
    msg["To"] = to_addr
    msg["List-Unsubscribe"] = f"<mailto:{sender}?subject={urllib.parse.quote(UNSUB_MAIL)}>, <{unsub}>"
    rows = [f"{_no_dash(i['title'])}\n{site}/{i['filename']}" for i in picks]
    msg.set_content(
        "EDIT H를 구독해 주셔서 고마워요.\n\n"
        f"{first_txt}\n\n{WHAT_WE_SEND}\n\n" + gift_txt +
        f"기다리는 동안 {lead}를 먼저 읽어 보세요.\n\n" + "\n\n".join(rows) + "\n\n"
        f"같은 이야기를 인스타그램에서 카드로 넘겨 볼 수도 있어요.\n{insta}\n\n"
        "메일이 스팸함으로 가지 않게 이 주소를 주소록에 추가해 주세요. 다뤄 줬으면 하는 주제가 있으면 이 메일에 그대로 답장하셔도 돼요.\n\n"
        "에디터 H 드림\n\n"
        f"신청하지 않으셨다면 여기서 수신을 거부할 수 있어요.\n{unsub}\n")

    li = "".join(
        f'<p style="font-size:16px; line-height:1.6; margin:0 0 12px;"><a href="{site}/{i["filename"]}" style="{link}">{html.escape(_no_dash(i["title"]))}</a></p>'
        for i in picks)
    # '편지' 양식(edith/plain_mail.py)과 같은 모양 — 흰 바탕, 본문 글씨, 주황은 EDIT H 의 점 하나(2026-12-23 운영자 '위클리와 메일 고치기')
    msg.add_alternative(plain_refs(f"""<!DOCTYPE html><html lang="ko"><head><meta charset="UTF-8">
<meta name="color-scheme" content="light only"><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>
<body style="margin:0; padding:0; background:#FFFFFF;">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#FFFFFF;"><tr><td align="center">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="max-width:600px; background:#FFFFFF; font-family:'Pretendard','Apple SD Gothic Neo','Malgun Gothic',sans-serif; color:#0D0C0A; word-break:keep-all;">
<tr><td style="padding:28px 24px 12px;">
  <div style="font-size:20px; font-weight:900; line-height:1.2;">EDIT H<span style="color:{ACC};">.</span></div>
  <p style="font-size:24px; font-weight:800; line-height:1.4; letter-spacing:-0.4px; margin:30px 0 18px;">구독해 주셔서 고마워요</p>
  <div style="font-size:0; line-height:0; margin:0 0 22px;"><img src="{site}/assets/photos/brand-morning-paper-m.jpg" width="100%" alt="아침에 신문을 받아 들고 웃는 사람" style="display:block; width:100%; height:auto; border:0;"></div>
  <p {p}>{first_txt}</p>
  <p {p}>{WHAT_WE_SEND}</p>
  {gift_html}
  <p {p}>기다리는 동안 {lead}를 먼저 읽어 보세요.</p>
  {li}
  <p style="font-size:16px; line-height:1.85; color:#3A372F; margin:22px 0 16px;">같은 이야기를 인스타그램 <a href="{insta}" style="{link}">@edit.h.kr</a>에서 카드로 넘겨 볼 수도 있어요.</p>
  <p {p}>메일이 스팸함으로 가지 않게 이 주소를 주소록에 추가해 주세요. 다뤄 줬으면 하는 주제가 있으면 이 메일에 그대로 답장하셔도 돼요.</p>
  <p {p}>에디터 H 드림</p>
</td></tr>
<tr><td style="padding:16px 24px 32px; font-size:13px; line-height:1.6; color:#6B665E; border-top:1px solid #E4E1DA;">
  신청하지 않으셨다면 <a href="{html.escape(unsub)}" style="color:#6B665E;">여기서 수신을 거부</a>할 수 있어요.
</td></tr></table></td></tr></table></body></html>"""), subtype="html")   # 숫자 문자 참조 → 글자(메일 필터가 &#x 를 깨뜨린다)
    return msg


def welcome(smtp, sender, to_addr, cfg, first=None):
    """환영 메일, 그리고 first 가 있으면 가장 최근 호를 바로 이어서. 바로 보낸 호 수(0/1)."""
    smtp.send_message(welcome_message(sender, to_addr, cfg, first=first))
    if first:
        smtp.send_message(first_issue_message(sender, to_addr, cfg, first))
        return 1
    return 0


def login_alert(err, state, dry=False, today=None, post=None):
    """메일 계정 로그인이 막히면 그날 한 번 GitHub 이슈로 알린다(2026-12-27~).
    12/25 11:26 앱 비밀번호가 취소된 뒤 이 반영이 매시간 로그인 실패로 멈췄지만, 알림은 다음 날 08:40(발송이 빠진 뒤)에야 갔다 —
    발송·환영 메일·알림 메일이 모두 같은 SMTP_PASSWORD 라 메일로는 알릴 수 없다. 같은 날 두 번 알리지 않게 state['login_alert'] 에 날짜를 남긴다
    (워크플로의 'Record sync position' 단계가 커밋). 알렸으면 True."""
    today = today or now_kst().date().isoformat()
    if state.get("login_alert") == today:
        return False
    if post is None:
        from alert import post_issue as post
    subject = f"[EDIT H] 발송용 Gmail 로그인 막힘 — 다음 08:00 메일이 못 나갈 수 있어요 ({today})"
    body = ("구독 반영이 메일 계정에 로그인하지 못했습니다. 지금 바로 고치면 내일 아침 메일은 제때 나갑니다.\n"
            "Gmail 앱 비밀번호를 새로 만들어 GitHub Secrets 의 SMTP_PASSWORD 에 넣어 주세요(빈칸은 저절로 빠집니다).")
    if dry:
        print(f"(dry-run) {subject}")
        return False
    ok = post(subject, body, err)
    if ok:
        state["login_alert"] = today
        STATE.write_text(json.dumps(state) + "\n", encoding="utf-8")
    return bool(ok)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true", help="읽기만 하고 Secret·상태 파일은 바꾸지 않음")
    ap.add_argument("--since", help="YYYY-MM-DD — 처음 한 번 이 날짜 뒤 알림까지 거슬러 반영(기본: 기준점만 잡음)")
    args = ap.parse_args()
    cfg = load_config()
    user, pw = os.environ.get("SMTP_USER", ""), "".join(os.environ.get("SMTP_PASSWORD", "").split())
    if not user or not pw:
        notice("SMTP_USER·SMTP_PASSWORD 가 없어 건너뜁니다")
        return 0
    state = json.loads(STATE.read_text(encoding="utf-8")) if STATE.exists() else {}
    imap = open_mailbox()
    try:
        imap.login(user, pw)
    except imaplib.IMAP4.error as e:
        login_alert(e, state, dry=args.dry_run)
        raise
    try:
        since = dt.date.fromisoformat(args.since) if args.since else None
        listed = {_addr(e) for e in split_entries(os.environ.get("SUBSCRIBERS"))}
        events, new_state = read_events(imap, user.lower(), {} if since else state, listed, since)
    finally:
        with contextlib.suppress(OSError, imaplib.IMAP4.error):   # 다 읽었으면 로그아웃에 답이 없어도 반영한다
            imap.logout()
    n_sub, n_unsub, n_skip = (sum(1 for _, k, _ in events if k == kind) for kind in ("sub", "unsub", "skip"))
    n_hold, n_late = (len({a for _, k, a in events if k in kinds}) for kinds in (("hold",), ("late", "back")))
    if not state and not args.since:
        notice("첫 실행 — 지금 시점을 기준점으로 잡았습니다(이후 들어오는 신청부터 자동 반영)")
    notice(f"새 알림: 구독 신청 {n_sub}건 · 수신 거부 {n_unsub}건" + (f" · 겹치거나 지난 알림 {n_skip}건은 건너뜀" if n_skip else "")
           + (f" · 해지와 앞뒤를 가릴 수 없는 구독 신청 {n_hold}건은 해지로 둠, 받은편지함에서 확인 필요" if n_hold else "")
           + (f" · 해지로 뒀던 구독 신청 {n_late}건은 뒤에 온 알림으로 순서가 확인돼 되살림" if n_late else ""))
    if not events:
        if not args.dry_run and should_record(state, new_state):
            STATE.write_text(json.dumps(new_state) + "\n", encoding="utf-8")
        return 0

    old = split_entries(os.environ.get("SUBSCRIBERS"))
    new, adds, removes = apply_events(old, events)
    ok, why = check_safe(old, new, removes)
    notice(f"SUBSCRIBERS: {len(old)}개 → {len(new)}개 (추가 {len(adds)} · 제거 {len(removes)})")
    if removes:
        from send_newsletter import excluded
        n_ex = len(removes) - len(excluded(removes)[0])
        notice(f"제거 대상 {len(removes)}명 중 이미 발송에서 빠지던(수신 제외 규칙) 주소 {n_ex}명 — "
               f"나머지 {len(removes) - n_ex}명은 수신 거부 뒤에도 메일을 받고 있었다")
    if not ok:
        notice(why)
        return 1
    if args.dry_run:
        notice("dry-run — Secret 과 상태 파일은 바꾸지 않았습니다")
        return 0
    if adds or removes:
        from post_instagram import _save_secret
        if not _save_secret(os.environ.get("SUBSCRIBERS", ""), "SUBSCRIBERS_BACKUP"):
            notice("GH_ADMIN_TOKEN 이 없어 Secret 을 바꿀 수 없습니다 — 새 신청은 다음 실행에서 다시 읽습니다")
            return 1
        _save_secret(",\n".join(new), "SUBSCRIBERS")
        notice("SUBSCRIBERS 갱신 완료(이전 값은 SUBSCRIBERS_BACKUP)")
    STATE.write_text(json.dumps(new_state) + "\n", encoding="utf-8")

    greeted = {a for _, k, a in events if k == "back"}   # 전에 넣을 때 환영 메일이 갔을 수 있다
    adds = [a for a in adds if a not in greeted]
    if adds and cfg.get("email", {}).get("welcome", True):
        sent = firsts = 0
        first = first_issue() if cfg.get("email", {}).get("first_issue", True) else None
        from send_newsletter import excluded
        allowed = {a.lower() for a in excluded(adds)[0]}   # 수신 제외 규칙에 걸린 주소엔 호를 보내지 않는다(정기 발송과 같게)
        with smtplib.SMTP_SSL(os.environ.get("SMTP_HOST") or "smtp.gmail.com", int(os.environ.get("SMTP_PORT") or 465),
                              context=ssl.create_default_context()) as smtp:
            smtp.login(user, pw)
            for a in adds:
                try:
                    firsts += welcome(smtp, os.environ.get("MAIL_FROM") or user, a, cfg, first if a.lower() in allowed else None)
                    sent += 1
                except smtplib.SMTPException:
                    pass
        notice(f"환영 메일 {sent}/{len(adds)}건 발송 ({now_kst():%H:%M} KST)"
               + (f" · 가장 최근 호 VOL.{first['vol']} 바로 보냄 {firsts}건" if first else " · 오늘 호가 곧 나가 최근 호는 따로 안 보냄"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
