#!/usr/bin/env python3
"""발행된 호를 구독자에게 메일로 보낸다. GitHub Actions(.github/workflows/send-newsletter.yml)에서 돈다.

클라우드 루틴 컨테이너는 SMTP 가 막혀 있고, 구독자 주소를 공개 저장소에 둘 수도 없어서
발송만 GitHub Actions + 저장소 Secrets 로 분리했다.

환경변수(저장소 Settings → Secrets and variables → Actions)
  SMTP_USER        보내는 계정 (예: Gmail 주소)
  SMTP_PASSWORD    Gmail 앱 비밀번호(16자리)
  SUBSCRIBERS      받는 사람 목록. 쉼표·줄바꿈 구분
  SMTP_HOST/PORT   선택. 기본 smtp.gmail.com / 465
  MAIL_FROM        선택. 기본 SMTP_USER

사용
  python3 automation/send_newsletter.py --mode schedule            # 정기 발송(config.send_time_kst, 08:00)
  python3 automation/send_newsletter.py --mode push                # 늦게 올라온 호 즉시 발송(발송 시각 이후일 때만)
  python3 automation/send_newsletter.py --date 2026-09-28 --test-to me@example.com   # 테스트(기록 안 남김)
  python3 automation/send_newsletter.py --dry-run                  # 실제 발송 없이 대상·제목만 확인
  python3 automation/send_newsletter.py --check                    # 구독자 수·SMTP 로그인·보낸편지함만 확인(메일 안 보냄, 주소는 출력 안 함)
  python3 automation/send_newsletter.py --date 2026-09-28 --again true   # 이미 받은 사람까지 모두에게 다시
"""
import argparse
import contextlib
import datetime as dt
import email
import hashlib
import html
import imaplib
import json
import os
import re
import secrets
import smtplib
import ssl
import sys
import time
import urllib.parse
from email.utils import formataddr, make_msgid, parsedate_to_datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from edith.common import AUTOMATION, MANIFEST, ROOT, load_config, now_kst  # noqa: E402
from edith.mail_head import new_mail  # noqa: E402
from edith.mailbox import open_mailbox  # noqa: E402

SENT_DIR = AUTOMATION / "sent"


def notice(msg):
    # GitHub Actions 요약에 보이도록
    print(f"::notice::{msg}" if os.environ.get("GITHUB_ACTIONS") else msg)


EMAIL = re.compile(r"[A-Za-z0-9._%+'-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")


def parse_recipients(raw):
    """(주소 목록, 중복 수, 주소가 없는 항목 번호). 항목은 쉼표·세미콜론·줄바꿈으로 나눈다.
    '홍길동 <a@b.com>' 이나 표에서 복사한 줄처럼 주소 앞뒤에 다른 글자가 붙어 있어도 주소만 뽑는다."""
    seen, out, dup, bad = set(), [], 0, []
    parts = [p.strip() for p in re.split(r"[,\n;]+", raw or "") if p.strip()]
    for n, part in enumerate(parts, 1):
        found = EMAIL.findall(part)
        if not found:
            bad.append(n)
        for addr in found:
            if addr.lower() in seen:
                dup += 1
            else:
                seen.add(addr.lower())
                out.append(addr)
    return out, dup, bad


def contains_mark(text):
    """'주소에 이 글자가 들어 있으면 뺀다'를 config 에 적는 꼴 — '글자 수:해시'. 공개 저장소라 글자를 그대로 적지 않는다(짧은 글자라 일부러 풀면 풀린다)."""
    t = text.lower()
    return f"{len(t)}:{hashlib.sha256(('edit-h:' + t).encode()).hexdigest()}"


def excluded(addrs):
    """수신 제외 요청이 있는 주소를 뺀다. (남은 주소, 뺀 수).
    주소 어디든 들어 있는 글자의 contains_mark 가 config.email.exclude_contains_sha256 에 있거나, 소문자로 바꾼 주소 전체·도메인(x.co.kr)·
    도메인의 한 부분(x) 가운데 하나의 SHA-256 이 config.email.exclude_sha256 에 있으면 뺀다."""
    email_cfg = load_config().get("email") or {}
    hashes = set(email_cfg.get("exclude_sha256") or [])
    marks = set(email_cfg.get("exclude_contains_sha256") or [])
    sizes = {int(m.split(":")[0]) for m in marks}

    def hit(addr):
        a = addr.lower()
        domain = a.rsplit("@", 1)[-1]
        return (any(contains_mark(a[i:i + n]) in marks for n in sizes for i in range(len(a) - n + 1))
                or any(hashlib.sha256(k.encode()).hexdigest() in hashes for k in (a, domain, *domain.split("."))))

    kept = [a for a in addrs if not hit(a)]
    return kept, len(addrs) - len(kept)


def recipients(raw):
    return excluded(parse_recipients(raw)[0])[0]


def check():
    """구독자 수와 SMTP 로그인만 확인한다. 공개 저장소라 실행 로그를 누구나 볼 수 있으므로 주소는 출력하지 않는다."""
    to_list, dup, bad = parse_recipients(os.environ.get("SUBSCRIBERS"))
    to_list, n_ex = excluded(to_list)
    msg = f"SUBSCRIBERS: 발송 대상 {len(to_list)}명"
    if n_ex:
        msg += f" · 수신 제외 {n_ex}명"
    if dup:
        msg += f" · 중복 {dup}개 제외"
    if bad:
        msg += f" · 주소가 없는 항목 {len(bad)}개({', '.join(f'{n}번째' for n in bad)}) 무시"
    notice(msg)
    ok = bool(to_list)

    user, password = os.environ.get("SMTP_USER", ""), "".join(os.environ.get("SMTP_PASSWORD", "").split())
    if not user or not password:
        notice("SMTP_USER / SMTP_PASSWORD Secret 이 없습니다")
        return 1
    host = os.environ.get("SMTP_HOST") or "smtp.gmail.com"
    port = int(os.environ.get("SMTP_PORT") or 465)
    try:
        with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=30) as smtp:
            smtp.login(user, password)
        notice(f"SMTP 로그인 성공({host}) — 메일은 보내지 않았습니다")
    except (smtplib.SMTPException, OSError) as e:
        notice(f"SMTP 로그인 실패({host}): {type(e).__name__} {str(e)[:200]}")
        ok = False
    last = max(json.loads(MANIFEST.read_text(encoding="utf-8"))["issues"], key=lambda i: i["date"])
    got = got_already(user, password, subject_line(last, load_config()), last["date"])
    if got is not None:
        notice(f"보낸편지함: {last['date']} 호를 받은 사람 {len(got)}명")
    return 0 if ok else 1


IMAP_WAIT = 20      # 보낸편지함이 답하지 않으면 이만큼(초)만 기다린다 — 확인 때문에 08:00 발송이 멈추면 안 된다
TEST_ID = "test"    # 시험 발송의 Message-ID 에 넣는 표시. 제목은 정규 발송과 같아서 이것으로 가린다


def got_already(user, password, subject, day):
    """day 호를 이미 받은 사람 {주소(소문자): 보낸 시각} — 보낸편지함에서 제목이 같은 메일의 받는 사람. 읽지 못하면 None.
    발송 기록(automation/sent)을 main 에 올리지 못했거나 보내다 멈춘 날, 다음 실행이 받은 사람에게 또 보내지 않게 한다(2026-12-29~).
    늦은 발행(routines/late_issue.md)은 같은 날짜와 VOL 로 한 번 더 보내니 날짜가 아니라 제목으로 고른다."""
    def same(text):   # 긴 제목은 나뉘어 적히며 빈칸이 달라질 수 있다
        return re.sub(r"\s+", "", text)
    first, tz, got, imap = dt.date.fromisoformat(day), now_kst().tzinfo, {}, None
    try:
        from sync_subscribers import _search, _subject
        imap = open_mailbox(IMAP_WAIT)
        imap.login(user, password)
        # 폴더 이름은 계정 언어를 따라가서('보낸편지함') \Sent 표시로 찾는다
        box = next((m[1] for f in imap.list()[1] if isinstance(f, bytes) and (m := re.match(rb'\([^)]*\\Sent\b[^)]*\) (?:"[^"]*"|NIL) (.+)', f))), None)
        if not box or imap.select(box, readonly=True)[0] != "OK":
            raise imaplib.IMAP4.error("SELECT")
        # 08:00 에 보낸 메일이 메일함에는 전날(15:00 PST)로 적힌다 — 이틀 전부터 찾고, 날짜는 아래에서 한국 시각으로 본다
        found = _search(imap, f"SINCE {first - dt.timedelta(days=2):%d-%b-%Y}")
        typ, rows = imap.uid("FETCH", ",".join(map(str, found)), "(BODY.PEEK[HEADER.FIELDS (DATE SUBJECT TO MESSAGE-ID)])") if found else ("OK", [])
        if typ != "OK":
            raise imaplib.IMAP4.error("FETCH")
        for head in (email.message_from_bytes(r[1]) for r in rows if isinstance(r, tuple)):
            if same(_subject(head)) != same(subject) or f".{TEST_ID}@" in str(head["Message-ID"]):
                continue
            at = parsedate_to_datetime(str(head["Date"])).astimezone(tz)
            if at.date() >= first:
                got.update((a.lower(), at) for a in EMAIL.findall(str(head["To"])))
        return got
    except Exception as e:  # noqa: BLE001 — 무엇이 잘못돼도 발송은 막지 않는다
        notice(f"보낸편지함을 읽지 못했습니다({type(e).__name__}) — 이 호를 이미 받은 사람이 있는지 알 수 없습니다")
        return None
    finally:
        if imap:
            with contextlib.suppress(Exception):
                imap.shutdown()   # 인사(LOGOUT)를 기다리다 또 멈추지 않게 바로 끊는다


LD_JSON = re.compile(r'<script type="application/ld\+json">.*?</script>\n?', re.S)
_NUMREF = re.compile(r"&#(x[0-9a-fA-F]+|\d+);")
_TAG = re.compile(r"(<[^>]*>)")


def plain_refs(page):
    """메일 HTML 의 숫자 문자 참조를 글자로 — 2026-10-22 운영자: '부캉이' 의 따옴표가 '&#-27;부캉이&#-27;' 로 보였다.
    html.escape 가 ' 를 &#x27; 로 쓰는데, 일부 메일(네이버 등)의 보안 필터가 '&#x' 를 '&#-' 로 바꿔 깨진 글자가 그대로 보인다.
    본문 글자 사이에선 그 글자 자체로(<·>·&·" 는 그대로 둔다), 태그 안(속성값)에선 10진수(&#39;)로만 바꾼다 — 따옴표로 감싼 속성을 깨지 않게."""
    def text(seg):
        def sub(m):
            v = m.group(1)
            ch = chr(int(v[1:], 16) if v[0] in "xX" else int(v))
            return m.group(0) if ch in '<>&"' else ch
        return _NUMREF.sub(sub, seg)

    def tag(seg):
        return re.sub(r"&#[xX]([0-9a-fA-F]+);", lambda m: f"&#{int(m.group(1), 16)};", seg)
    return "".join(tag(s) if s.startswith("<") else text(s) for s in _TAG.split(page))


def html_to_text(src):
    body = re.sub(r"(?is)<(style|head)[^>]*>.*?</\1>", "", src)
    body = re.sub(r"(?i)<br\s*/?>|</(div|p|tr|h\d)>", "\n", body)
    body = re.sub(r"<[^>]+>", "", body)
    lines = [html.unescape(l).strip() for l in body.splitlines()]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def poll_links(page, site, sender):
    """웹(아카이브)용 투표 버튼(poll.html)을 메일에서는 '투표 메일 쓰기'(mailto)로 바꾼다.
    제목 '[EDIT H POLL 2026-09-28] A' 를 tally_poll.py 가 센다. 발신 주소를 공개 저장소에 두지 않으려고 보낼 때 바꾼다."""
    def to_mailto(m):
        pid, v = m.group(1), m.group(2)
        subject = urllib.parse.quote(f"[EDIT H POLL {pid}] {v}")
        body = urllib.parse.quote(f"{v} 에 투표합니다. (이대로 보내기만 하면 한 표가 돼요)")
        return f"mailto:{sender}?subject={subject}&amp;body={body}"
    page = re.sub(re.escape(site) + r"/poll\.html\?id=(\d{4}-\d{2}-\d{2})&amp;v=([AB])", to_mailto, page)
    return re.sub(re.escape(site) + r"/rate\.html\?d=(\d{4}-\d{2}-\d{2})&amp;v=(good|meh)", lambda m: rate_mailto(m, sender), page)


RATE_SUBJECT = "EDIT H RATE"   # 평가 버튼 메일 제목: '[EDIT H RATE 2026-11-22] 좋았어요' (tally_poll.py 가 센다)
RATE_WORD = {"good": "좋았어요", "meh": "아쉬웠어요"}


def rate_mailto(m, sender):
    """2026-11-22~ 맨 끝 '좋았어요/아쉬웠어요'(운영자가 고른 A — 투표와 같은 메일 방식). 본문 첫 줄에 한 줄 의견을 덧붙일 자리를 둔다."""
    day, v = m.group(1), m.group(2)
    subject = urllib.parse.quote(f"[{RATE_SUBJECT} {day}] {RATE_WORD[v]}")
    body = urllib.parse.quote(f"{RATE_WORD[v]} — 이대로 보내기만 하면 돼요. (한 줄 의견을 여기에 덧붙여도 좋아요)\n")
    return f"mailto:{sender}?subject={subject}&amp;body={body}"


def draft_page(page, test_to):
    """--page 시안 파일 → Path. 없으면 None, 규칙(drafts/ 아래 .html · --test-to 함께)에 안 맞으면 False.
    구독자 전체에게 시안이 나가지 않게 --test-to 없이는 쓰지 못한다."""
    if not page:
        return None
    path = (ROOT / page).resolve()
    drafts = (ROOT / "drafts").resolve()
    if not test_to or path.suffix != ".html" or drafts not in path.parents or not path.exists():
        return False
    return path


SUBJECT_EMOJI_FROM = "2026-12-05"   # 운영자 12/04 '제목 앞에 이모티콘 — 눈에 좀 띄게'
SUBJECT_EMOJI_DEFAULT = "☕"
SUBJECT_EMOJI_BANNED = {"🔥", "💰", "‼️", "‼", "❗", "🚨"}   # 스팸·낚시처럼 보이는 것은 빼고 기본값으로


def subject_line(issue, cfg):
    """메일 제목 — 12/05 호~ '{이모지} [EDIT H] {제목}'. 이모지는 그 호 원고의 emoji(H PICK 에 맞춘 것, manifest 에 있음) 하나만."""
    base = f"{cfg['email']['subject_prefix']} {issue['title']}"
    if str(issue.get("date", "")) < SUBJECT_EMOJI_FROM:
        return base
    e = str(issue.get("emoji") or "").strip()
    if not e or len(e) > 4 or any(ch.isalnum() for ch in e) or e in SUBJECT_EMOJI_BANNED:
        e = SUBJECT_EMOJI_DEFAULT
    return f"{e} {base}"


# 메일 앱의 '구독 취소' 버튼이 보내는 메일의 제목 — 수신 거부 폼 알림과 같은 말이라 sync_subscribers.py 가 그대로 처리한다.
# 2026-12-27 까지는 'unsubscribe' 여서 그 버튼을 눌러도 명단에서 빠지지 않았다(그렇게 온 메일은 없었다)
UNSUB_MAIL = "[EDIT H] 수신 거부 신청"


def unsubscribe_url(site):
    """메일 한 통에만 쓸 임의 번호. 주소와 연결하지 않으며 해지 권한으로 쓰지 않는다."""
    return f"{site.rstrip('/')}/unsubscribe.html#id={secrets.token_hex(24)}"


def _unsubscribe_links(page, site, url):
    """웹 원본은 그대로 두고 이 호의 메일 사본에서만 이전 링크를 바꾼다."""
    base = re.escape(site.rstrip("/"))
    link = rf'''(?i)(\bhref\s*=\s*)(["'])(?:{base}/|\.?/)?unsubscribe\.html(?:[?#][^'"<>]*)?\2'''
    body, count = re.subn(link, lambda m: m[1] + m[2] + url + m[2], page)
    if re.search(r"(?i)unsubscribe\.html\?email=", body):
        raise ValueError("기존 수신 거부 주소가 남아 발송을 중단했습니다")
    if not count:  # 수신 거부 링크가 없던 초기 호도 다시 보낼 때는 넣는다.
        footer = f'<p><a href="{url}">수신거부</a></p>'
        end = re.search(r"(?i)</body\s*>", body)
        at = end.start() if end else len(body)
        body = body[:at] + footer + body[at:]
    return body


def build_message(issue, page, to_addr, cfg, sender):
    site = cfg["site_url"]
    unsub = unsubscribe_url(site)
    body = poll_links(_unsubscribe_links(page, site, unsub), site, sender)
    body = plain_refs(LD_JSON.sub("", body))   # 검색엔진용 구조화 데이터는 웹 아카이브에만 — 메일엔 스크립트를 넣지 않는다
    msg = new_mail()
    msg["Subject"] = subject_line(issue, cfg)
    msg["From"] = formataddr((cfg["email"]["from_name"], sender))
    msg["To"] = to_addr
    msg["Message-ID"] = make_msgid(domain=sender.split("@")[-1])
    msg["List-Unsubscribe"] = f"<mailto:{sender}?subject={urllib.parse.quote(UNSUB_MAIL)}>, <{unsub}>"
    web = issue.get("public_url", f"{site}/{issue['filename']}")
    msg.set_content(f"웹에서 보기: {web}\n\n{html_to_text(body)}\n\n수신거부: {unsub}\n")
    msg.add_alternative(body, subtype="html")
    return msg


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="manual", help="schedule | push | workflow_dispatch | manual")
    ap.add_argument("--date", default="", help="YYYY-MM-DD (비우면 오늘 KST)")
    ap.add_argument("--test-to", default="", help="이 주소로만 보내고 발송 기록은 남기지 않음 — 'owner' 면 운영자 메일(SMTP_USER, 알림이 가는 곳)")
    ap.add_argument("--page", default="", help="시안 HTML(drafts/ 아래) — --test-to 와 함께만. 2026-11-21 운영자 '나한테만 시험발송해줘'")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true", help="구독자 수·SMTP 로그인·보낸편지함만 확인하고 끝낸다")
    ap.add_argument("--again", default="", help="'true' 면 이미 받은 사람까지 모두에게 다시 보낸다(발송 기록과 보낸편지함을 보지 않음) — --date 와 함께만")
    args = ap.parse_args()
    if args.check:
        return check()

    again = args.again == "true"
    if again and not args.date:
        notice("다시 보내기(--again)는 --date 와 함께일 때만 — 발송하지 않습니다")
        return 1
    cfg = load_config()
    now = now_kst()
    date = args.date or now.date().isoformat()
    page_path = ROOT / f"{date}.html"
    draft = draft_page(args.page, args.test_to)
    if draft is False:
        notice("--page 는 drafts/ 아래 .html 이고 --test-to 와 함께일 때만 — 발송하지 않습니다")
        return 1
    if draft:
        page_path = draft
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    issue = next((i for i in manifest["issues"] if i["date"] == date), None)

    if not page_path.exists() or not issue:
        notice(f"{date} 호가 아직 없습니다 — 발송하지 않습니다(휴일이거나 루틴이 늦어지는 중). 호가 올라오면 push 트리거가 발송합니다.")
        return 0

    # 2026-12-20~ 예비 호(지난 호 다시 보기, "rewind": true)는 구독자에게 보내지 않는다(운영자 '그럴때는 그냥 보내지마' — config.reserve_issue).
    # 정규 호가 없는 날의 안전장치 — 시험 발송(--test-to)은 그대로 된다
    cpath = ROOT / "content" / f"{date}.json"
    is_rewind = cpath.exists() and bool(json.loads(cpath.read_text(encoding="utf-8")).get("rewind"))
    if is_rewind and not cfg.get("reserve_issue", True) and not args.test_to:
        notice(f"{date} 호는 예비 호(지난 호 다시 보기)라 구독자에게 보내지 않습니다 — config.reserve_issue=false(2026-12-20~)")
        return 0

    marker = SENT_DIR / f"{date}.json"
    if marker.exists() and not args.test_to and not again:
        notice(f"{date} 호는 발송 기록(또는 발송 제외 기록)이 있어 건너뜁니다 — automation/sent/{marker.name}")
        return 0

    if args.mode == "push" and not args.test_to:
        hh, mm = map(int, cfg["send_time_kst"].split(":"))
        if (now.hour, now.minute) < (hh, mm) or now.date().isoformat() != date:
            notice(f"push 로 올라온 {date} 호: 정기 발송 시각({cfg['send_time_kst']}) 전이거나 오늘 호가 아니라 정기 발송에 맡깁니다")
            return 0

    test_to = os.environ.get("SMTP_USER", "") if args.test_to == "owner" else args.test_to
    if args.test_to and not test_to:   # 'owner' 인데 SMTP_USER 가 없으면 구독자 전체로 넘어가지 않게 멈춘다
        notice("--test-to owner 인데 SMTP_USER 가 없습니다 — 발송하지 않습니다")
        return 1
    to_list = recipients(test_to) if test_to else recipients(os.environ.get("SUBSCRIBERS"))
    if not to_list:
        notice("받는 사람이 없습니다 — 저장소 Secret SUBSCRIBERS 를 설정하세요")
        return 0 if args.dry_run else 1

    user = os.environ.get("SMTP_USER", "")
    sender = os.environ.get("MAIL_FROM") or user
    page = page_path.read_text(encoding="utf-8")
    if args.dry_run:
        print(f"[dry-run] VOL.{issue['vol']} '{issue['title']}' → {len(to_list)}명")
        return 0
    # 구글이 보여 주는 앱 비밀번호는 'abcd efgh …'처럼 (줄바꿈 없는) 빈칸이 섞여 복사된다 — 빼지 않으면 로그인에서 멈춘다(2026-12-25)
    password = "".join(os.environ.get("SMTP_PASSWORD", "").split())
    if not user or not password:
        notice("SMTP_USER / SMTP_PASSWORD Secret 이 없습니다 — 발송하지 못했습니다")
        return 1

    got = {} if args.test_to or again else got_already(user, password, subject_line(issue, cfg), date) or {}
    rest = [a for a in to_list if a.lower() not in got]
    had = len(to_list) - len(rest)
    if had:
        notice(f"{date} 호를 이미 받은 {had}명은 빼고 {len(rest)}명에게 보냅니다(보낸편지함에서 확인)")

    host = os.environ.get("SMTP_HOST") or "smtp.gmail.com"
    port = int(os.environ.get("SMTP_PORT") or 465)
    sent, failed = 0, []
    with smtplib.SMTP_SSL(host, port, context=ssl.create_default_context(), timeout=60) as smtp:
        smtp.login(user, password)
        for addr in rest:
            try:
                msg = build_message(issue, page, addr, cfg, sender)
                if args.test_to:
                    msg.replace_header("Message-ID", make_msgid(TEST_ID, sender.split("@")[-1]))
                if draft:   # 시안은 제목 앞에 표시 — 정규 호와 헷갈리지 않게
                    msg.replace_header("Subject", "[시안] " + msg["Subject"])
                smtp.send_message(msg)
                sent += 1
            except smtplib.SMTPServerDisconnected:   # 남은 사람에게도 못 보낸다. 기록 없이 멈춰야 다음 실행이 못 받은 사람에게 이어 보낸다
                notice(f"메일 서버와 연결이 끊겨 {sent}/{len(rest)}명까지 보내고 멈췄습니다")
                raise
            except smtplib.SMTPException as e:
                # 거절 답에는 받는 주소가 그대로 들어 있고 이 기록은 공개된다 — 가리고 나서 자른다(먼저 자르면 잘린 주소가 남는다)
                failed.append({"to_domain": addr.split("@")[-1], "error": EMAIL.sub("(주소)", str(e))[:200]})
            time.sleep(1)  # Gmail 발송 속도 제한 여유

    print(f"VOL.{issue['vol']} {date}: {sent}/{len(rest)}명 발송" + (f" · 이미 받은 {had}명" if had else ""))
    if not args.test_to and sent + had:
        SENT_DIR.mkdir(exist_ok=True)
        # 공개 저장소이므로 주소는 남기지 않고 숫자만 기록한다. 모두 이미 받았으면 그때가 보낸 시각이다
        marker.write_text(json.dumps({
            "date": date, "vol": issue["vol"], "sent_at_kst": (now_kst() if rest else max(got.values())).isoformat(timespec="seconds"),
            "trigger": args.mode, "sent": sent + had, "failed": len(failed), "failures": failed, **({"already": had} if had else {}),
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if sent + had else 1


if __name__ == "__main__":
    sys.exit(main())
