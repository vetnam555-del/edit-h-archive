#!/usr/bin/env python3
"""EDIT H 자동 점검 — 코드를 바꾼 뒤(매일 개선 루틴·주간 개선·사람 손) 08:00 발행 흐름이 깨지지 않았는지 한 번에 본다.

  python3 automation/selftest.py            # 전체(최근 호 2개 다시 빌드 포함 — node·Playwright 필요, 1~2분)
  python3 automation/selftest.py --quick    # 빌드 없이 빠른 점검만(수 초)
  python3 automation/selftest.py --strict   # 다시 빌드한 결과가 발행본과 다르면 실패로

점검:
  1. 모든 파이썬 파일 컴파일
  2. 발행 흐름의 판단 함수 — 게시 계획(ig_plan), 알림 날짜·시각(alert), 오늘 할 일(check_today), 연재 회차, 문장 점검,
     예비 호 고르기(build_rewind), 성과표 만들기(collect_metrics), 스레드 본문(post_threads)
  3. 최근 데일리 호 2개를 임시 복사본에서 다시 빌드 — 빌드 실패·카드 넘침은 실패, 뉴스레터·캡션 글이 발행본과 다르면 알려 준다
     (의도한 변경이면 PR 설명에 적는다. --strict 면 실패)

저장소 파일은 바꾸지 않는다(빌드는 임시 폴더에서). 끝에 '✓ 자동 점검 통과' 또는 실패 목록을 찍고, 실패가 있으면 1 로 끝난다.
"""
import argparse
import contextlib
import datetime as dt
import difflib
import io
import json
import os
import py_compile
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AUTOMATION = Path(__file__).resolve().parent
ROOT = AUTOMATION.parent
sys.path.insert(0, str(AUTOMATION))

from edith.common import CONTENT_DIR, load_config, now_kst, parse_date  # noqa: E402

FAILS, NOTES = [], []
TEXT_OUTPUTS = ["{d}.html", "instagram/{d}/caption.txt", "instagram/{d}/reel_caption.txt", "instagram/{d}/first_comment.txt"]


def check(name, fn):
    try:
        msg = fn()
        print(f"  ✓ {name}" + (f" — {msg}" if msg else ""))
    except Exception as e:  # noqa: BLE001 — 무엇이 깨졌는지 모아서 보여 준다
        FAILS.append(f"{name}: {type(e).__name__}: {e}")
        print(f"  ✗ {name} — {type(e).__name__}: {e}")


def expect(cond, msg):
    if not cond:
        raise AssertionError(msg)


def compile_all():
    files = sorted(AUTOMATION.glob("*.py")) + sorted((AUTOMATION / "edith").glob("*.py"))
    files += sorted((AUTOMATION / "pilots" / "ai_reel").glob("*.py"))   # 릴스·웹툰 스크립트(tts.py 포함)
    for f in files:
        py_compile.compile(str(f), doraise=True)
    return f"{len(files)}개"


def daily_issues(n):
    """최근 데일리 호(형식 2, 예비 호 아님, 발행본 있음) n 개 날짜."""
    out = []
    for p in sorted(CONTENT_DIR.glob("20*.json"), reverse=True):
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem):
            continue
        c = json.loads(p.read_text(encoding="utf-8"))
        if c.get("rewind") or "items" not in c or not (ROOT / f"{p.stem}.html").exists():
            continue
        from edith import content as _content
        if _content.is_format3(c, p.stem):   # 12/02~ 형식 3(10가지) 호는 형식 2 시험 재료가 아니다 — 형식 3 은 F3 시험이 본다
            continue
        out.append(p.stem)
        if len(out) == n:
            break
    return out


def t_ig_plan():
    import ig_plan
    start = (load_config().get("instagram") or {}).get("reel_evening_from")
    before = "2026-10-01"
    after = start or "2999-01-01"
    expect(ig_plan.plan("schedule", "0 23 * * *", before)["only"] == "", "저녁 게시 전엔 아침에 둘 다")
    expect(ig_plan.plan("schedule", ig_plan.EVENING_CRONS[0], before)["skip"] == "true", "저녁 게시 전엔 저녁 실행을 건너뜀")
    expect(ig_plan.plan("schedule", ig_plan.WEEKLY_CRON, before)["kind"] == "weekly", "금요일 주간 특집")
    if start:
        expect(ig_plan.plan("schedule", "0 23 * * *", after)["only"] == "carousel", "저녁 게시 날 아침엔 캐러셀만")
        p = ig_plan.plan("schedule", ig_plan.EVENING_CRONS[0], after, work=["릴스"])
        expect(p["only"] == "reel" and p["at"] and p["skip"] == "false", "저녁 게시 날 저녁엔 릴스만")
        # 2026-12-19~ 저녁 예약은 올릴 게 없으면 19:30 까지 기다리지 않는다(대기 줄을 붙잡아 18:30 저녁 게시 dispatch 가 취소됨 — 12/11)
        expect(ig_plan.plan("schedule", ig_plan.EVENING_CRONS[0], after, work=[])["skip"] == "true", "올릴 게 없는 저녁 예약은 기다리지 않음")
        expect(ig_plan.plan("workflow_dispatch", "", after, work=[])["skip"] == "false", "수동 실행(저녁 사슬)은 그대로")
        import post_instagram as pi
        tmp = Path(tempfile.mkdtemp())   # 게시 기록이 없을 때 · 호 폴더는 임시로(지난 호 이미지는 14일 뒤 정리된다)
        saved = pi.LOG_DIR, pi.INSTAGRAM_DIR
        pi.LOG_DIR, pi.INSTAGRAM_DIR = tmp / "log", tmp / "ig"
        for d in ("2026-12-07", "2026-12-19", "2026-12-14"):
            (tmp / "ig" / d / "ig").mkdir(parents=True)
        try:
            expect(ig_plan.evening_work("2026-12-07") == ["카드 스토리"], "월요일(영상 날) 영상 없음 → 저녁이 카드 스토리를 대신 올림")
            expect(ig_plan.evening_work("2026-12-19") == [], "토요일 — 아침에 다 올림, 저녁 할 일 없음")
            expect(ig_plan.evening_work("2026-12-14") == [], "예비 호 날 — 저녁 할 일 없음")
            expect(ig_plan.evening_work("2099-01-01") == [], "호가 없는 날")
        finally:
            pi.LOG_DIR, pi.INSTAGRAM_DIR = saved
            shutil.rmtree(tmp, ignore_errors=True)
        expect(ig_plan.plan("workflow_dispatch", "", after)["only"] == "", "수동 실행은 입력값을 따른다")
    return f"저녁 게시 시작 {start or '없음'}"


def t_alert():
    import alert
    tz = now_kst().tzinfo
    expect(alert.watch_date(dt.datetime(2026, 10, 3, 3, 32, tzinfo=tz)) == "2026-10-02", "자정 넘긴 22:25 실행은 어제를 본다")
    expect(alert.watch_date(dt.datetime(2026, 10, 3, 8, 40, tzinfo=tz)) == "2026-10-03", "08:40 점검은 오늘을 본다")
    # 2026-11-12 운영자 '이미지 붙여서 만드는 영상 릴스는 하지 마' — 릴스가 없는 날(AI 영상 파일 없음)을 '릴스 미게시'로 알리지 않는다
    expect(alert._reel_wanted({}, "2999-01-01") and alert._reel_wanted({"image_reel_until": "2026-11-12"}, "2026-11-12")
           and not alert._reel_wanted({"image_reel_until": "2026-11-12"}, "2999-01-01"), "이미지 릴스를 끈 뒤에도 릴스 없는 날을 '릴스 미게시'로 알린다")
    expect("reel_on = ig_cfg.get(\"reel\", True) and not rewind and _reel_wanted(ig_cfg, date)" in (AUTOMATION / "alert.py").read_text(encoding="utf-8"),
           "'릴스 미게시' 점검이 _reel_wanted 를 보지 않는다")
    # 2026-11-13 운영자 '릴스 영상은 주말만 제외' — 평일(월~금) 정규 호는 AI 영상 파일이 없어도 '릴스 미게시'를 본다(작업이 멈춘 날을 놓치지 않게), 주말은 안 본다
    wk = {"image_reel_until": "2026-11-12", "ai_video_weekdays_from": "2026-11-13"}
    expect([alert._reel_wanted(wk, d) for d in ("2999-01-01", "2999-01-04", "2999-01-05", "2999-01-06", "2999-01-07")] == [True, True, False, False, True],
           "평일(월~금)인데 릴스가 없는 날을 알리지 않거나, 주말을 '릴스 미게시'로 알린다")   # 2999-01-01 화 · 01-04 금 · 01-05 토 · 01-06 일 · 01-07 월
    expect(alert._ai_reel_weekday(wk, "2026-11-13") and not alert._ai_reel_weekday(wk, "2026-11-14") and not alert._ai_reel_weekday(wk, "2026-11-12")
           and not alert._ai_reel_weekday({}, "2026-11-13"), "평일 영상 규칙의 시작 날짜·주말 제외가 틀리다(설정이 없으면 예전처럼)")
    wkly = dict(wk, ai_video_weekly={"from": "2026-11-18", "weekday": 0})
    expect([alert._reel_wanted(wkly, d) for d in ("2999-01-01", "2999-01-04", "2999-01-05", "2999-01-07")] == [False, False, False, True]
           and alert._ai_reel_weekday(wkly, "2026-11-17") and not alert._ai_reel_weekday(wkly, "2026-11-18") and alert._ai_reel_weekday(wkly, "2026-11-23"),
           "주 1회(월) 규칙에서 화~일을 '릴스 미게시'로 알리거나, 월요일에 릴스가 없는데 알리지 않는다")   # 2999-01-07 월
    # 실패 알림: GitHub 서버(러너)를 못 잡아 시작도 못 한 실행(10/6 05:36 성과 수집 예약) — 끝난 일이면 조용히, 아니면 한 번 다시 실행
    no_runner = [{"conclusion": "cancelled", "steps": [], "runner_name": None}]
    broke = [{"conclusion": "success", "steps": [{"name": "a", "conclusion": "success"}], "runner_name": "r1"},
             {"conclusion": "failure", "steps": [{"name": "Send", "conclusion": "failure"}], "runner_name": "r2"}]
    expect(alert.never_started(no_runner) and not alert.never_started(broke) and not alert.never_started([]), "시작 못 한 실패 구분")
    saved = {k: getattr(alert, k) for k in ("run_jobs", "rerun", "send_mail", "already_done", "_api", "routine_paused", "now_kst")}
    env = {k: os.environ.get(k) for k in ("RUN_NAME", "RUN_ATTEMPT", "RUN_ID", "RUN_EVENT", "RUN_CONCLUSION", "RUN_TRIGGERED_BY")}
    try:
        def run(jobs, attempt=1, done=False, event="schedule", by="vetnam555-del", name="Collect EDIT H metrics", before=()):
            mails, reruns = [], []
            alert.run_jobs, alert.already_done = (lambda rid: jobs if rid == "1" else before), (lambda _name: done)   # before = 앞선 실행의 작업 목록
            alert.rerun = lambda rid: reruns.append(rid) or True
            alert.send_mail = lambda subject, body, dry=False: mails.append(subject + "\n" + body)
            os.environ.update(RUN_NAME=name, RUN_ATTEMPT=str(attempt), RUN_ID="1", RUN_EVENT=event,
                              RUN_CONCLUSION="failure", RUN_TRIGGERED_BY=by)
            with contextlib.redirect_stdout(io.StringIO()):
                alert.failed()
            return mails, reruns
        expect(run(no_runner, done=True) == ([], []), "이미 모은 날 시작 못 한 수집 예약은 알리지도 다시 돌리지도 않는다")
        expect(run(no_runner, done=True, event="workflow_dispatch") == ([], ["1"]),
               "수동 수집이 시작 못 하면 이미 모았어도 다시 돌린다(일부러 다시 모으는 것일 수 있다)")
        expect(run(no_runner) == ([], ["1"]), "시작 못 한 실행은 메일 대신 한 번 다시 실행")
        expect(run(no_runner, attempt=2, by="github-actions[bot]") == ([], []), "자동 다시 실행의 끝 이벤트는 발행 점검 몫(겹쳐 알리지 않음)")
        mails, reruns = run(no_runner, attempt=2)
        expect(not reruns and len(mails) == 1 and "GitHub 서버" in mails[0], "사람이 다시 돌린 것도 시작 못 하면 알린다")
        mails, reruns = run(broke)
        expect(not reruns and len(mails) == 1 and "Send" in mails[0], "코드가 돌다 실패한 건 바로 알린다(실패한 단계와 함께)")
        # 어제 편집 회고가 main 에 없으면 아침 점검이 알린다(2026-10-08 회고 요청) — 오후·밤 점검이나 어제 호가 없던 날은 보지 않는다
        tz = now_kst().tzinfo
        y = "2000-01-02"   # 전날(2000-01-01) 호가 manifest 에 없는 날
        alert._api = lambda method, path: []
        expect(not alert.retro_missing(y, dt.datetime.combine(parse_date(y), dt.time(8, 40), tz)), "어제 호가 없던 날까지 회고를 찾는다")
        last = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))["issues"]
        day = (parse_date(max(i["date"] for i in last)) + dt.timedelta(days=1)).isoformat()   # 어제 = 마지막 발행일
        prev = (parse_date(day) - dt.timedelta(days=1)).isoformat()
        morning = dt.datetime.combine(parse_date(day), dt.time(8, 40), tz)
        alert._api = lambda method, path: [{"commit": {"message": "Record newsletter send"}}]
        expect(not alert.retro_missing("2026-12-24", dt.datetime(2026, 12, 24, 8, 40, tzinfo=tz)), "매일 회고를 쉬는 기간(12/23~)인데 회고 빠짐으로 알린다")
        mon, sun = "2026-12-28", "2026-12-27"   # 매일 회고를 쉬는 동안엔 월요일 아침에 주간 회고 커밋을 본다
        at = dt.datetime(2026, 12, 28, 8, 40, tzinfo=tz)
        expect(alert.weekly_missing(mon, at), "주간 회고가 빠졌는데 월요일 아침에 알리지 않는다")
        expect(not alert.weekly_missing("2026-12-29", at + dt.timedelta(days=1)) and not alert.weekly_missing(mon, at.replace(hour=21)),
               "월요일 아침이 아닌데 주간 회고를 찾는다")
        alert._api = lambda method, path: [{"commit": {"message": f"Weekly review {sun}"}}]
        expect(not alert.weekly_missing(mon, at), "주간 회고가 있는데 알린다")
        alert._api = lambda method, path: [{"commit": {"message": "Record newsletter send"}}]
        alert.routine_paused = lambda name, date, cfg=None: False   # 아래는 매일 회고를 하는 설정에서
        expect(not alert.weekly_missing(mon, at), "매일 회고를 하는 설정에서 주간 회고까지 찾는다")
        expect(alert.retro_missing(day, morning), "어제 회고 커밋이 없는데 알리지 않는다")
        alert._api = lambda method, path: [{"commit": {"message": f"Editor retrospective {prev}"}}]
        expect(not alert.retro_missing(day, morning), "어제 회고가 있는데 알린다")
        alert._api = lambda method, path: []
        expect(not alert.retro_missing(day, morning.replace(hour=22)), "밤 점검이 어제 회고를 다시 찾는다")
        alert._api = lambda method, path: None
        expect(not alert.retro_missing(day, morning), "API 를 못 쓰는데 회고 빠짐으로 알린다")
        # 매시간 도는 구독 반영은 같은 실패를 하루(KST)에 한 번만 알린다(2026-10-09 매시간 예비 실행, 2026-12-29~ 이어지면 날마다)
        sync_name, rec = "Sync EDIT H subscribers", "Record sync position"
        utc = lambda t: t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        recent, last_night = utc(now_kst()), utc(now_kst().replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(seconds=1))
        one = lambda *steps: [{"conclusion": "failure", "steps": [{"name": s, "conclusion": "failure"} for s in steps], "runner_name": "r"}]

        def after(rid, ended, now, before=("Sync",), of=sync_name):   # of 작업의 rid 번 실행이 before 단계에서 실패해 ended 에 끝난 뒤, 1번 실행이 now 단계에서 실패
            alert._api = lambda method, path: {"workflow_runs": [{"id": rid, "name": of, "updated_at": ended}]}
            return run(one(*now), name=sync_name, before=one(*before))[0]
        expect(after(0, recent, ("Sync",)) == [], "매시간 구독 반영이 같은 실패를 또 알린다")
        expect(len(after(0, last_night, ("Sync",))) == 1, "어제부터 이어지는 구독 반영 실패를 오늘 다시 알리지 않는다")
        expect(len(after(5, recent, ("Sync",))) == 1, "뒤에 돈 실행도 실패했다고 앞선 첫 실패를 알리지 않는다")
        expect(len(after(0, recent, ("Sync",), of="Send EDIT H newsletter")) == 1, "다른 작업이 실패했다고 구독 반영 실패를 알리지 않는다")
        late = now_kst().replace(hour=23, minute=0, second=0, microsecond=0)
        alert.now_kst = lambda: late   # 밤 11시. 새벽에 한 번 실패하고 20시간 넘게 멀쩡했으면 다시 알린다
        expect([len(after(0, utc(late - dt.timedelta(hours=h)), ("Sync",))) for h in (19, 21)] == [0, 1], "같은 날이라도 20시간이 지난 실패는 다시 알려야 한다")
        alert.now_kst = saved["now_kst"]
        # 읽은 위치만 저장하지 못한 실패(2026-12-29~ 네 번 다 실패하면 실패로 끝난다)는 명단을 고친 뒤라 비밀번호 안내를 하지 않고, 뒤에 온 다른 실패를 막지도 않는다
        for before, now, told in (((rec,), ("Sync",), 1), ((rec,), ("Sync", rec), 1), (("Sync", rec), ("Sync",), 0), (("Sync",), (rec,), 0), ((rec,), (rec,), 0)):
            expect(len(after(0, recent, now, before)) == told, f"{before} 뒤에 {now} 단계가 실패하면 알림이 {told}통이어야 한다")
        for now, saved_only in (((rec,), True), (("Sync",), False), (("Sync", rec), False)):
            (mail,) = after(0, last_night, now)
            expect(("위치 저장 실패\n" in mail) == ("따로 할 일은 없어요" in mail) == saved_only == ("SMTP_PASSWORD" not in mail), f"{now} 실패의 제목이나 할 일이 틀리다: {mail}")
        for of, step, title in (("Send EDIT H newsletter", "Record send", "발송 기록 저장 실패\n"), ("Post EDIT H to Instagram", "Record post", "게시 기록 저장 실패\n")):
            (mail,), (other,) = run(one(step), name=of)[0], run(one("Post", step), name=of)[0]   # 발송과 게시도 같다(12/29~) — 두 번 나가지 않게 다음 실행이 알아서 한다
            expect(title in mail and "따로 할 일은 없어요" in mail and "SMTP_PASSWORD" not in mail and "토큰" not in mail and title not in other, f"{step} 만 실패한 때의 제목이나 할 일이 틀리다: {mail} / {other}")
        # 자동 다시 실행이 또 실패한 건 발행 점검이 알린다 — 저녁 사슬처럼 10시간 넘게 걸리는 실행도 놓치지 않게(Codex 리뷰)
        runs = [{"id": 7, "name": "EDIT H evening chain", "run_attempt": 2, "updated_at": recent, "html_url": "u7",
                 "triggering_actor": {"login": "github-actions[bot]"}},
                {"id": 8, "name": "Send EDIT H newsletter", "run_attempt": 2, "updated_at": recent, "triggering_actor": {"login": "someone"}},
                {"id": 9, "name": "Send EDIT H newsletter", "run_attempt": 1, "updated_at": recent, "triggering_actor": {"login": "github-actions[bot]"}},
                {"id": 10, "name": "Collect EDIT H metrics", "run_attempt": 2, "updated_at": "2026-01-01T00:00:00Z",
                 "triggering_actor": {"login": "github-actions[bot]"}}]
        alert._api = lambda method, path: {"workflow_runs": runs if "status=failure" in path else []}
        got = alert.rerun_failures()
        expect([k for k, _ in got] == ["rerun:7"] and "저녁 일정" in got[0][1], "자동 다시 실행 실패만(사람 재실행·첫 시도·오래된 것 제외) 골라낸다")
        # 메일 계정 로그인이 막히면 알림을 GitHub 이슈로 대신(2026-11-09 — 발송·실패 알림 메일이 같은 로그인 오류로 막혀 아무 알림도 안 갔다)
        import smtplib as _smtplib

        class _Refused:
            def __init__(self, *a, **k):
                raise _smtplib.SMTPServerDisconnected("Connection unexpectedly closed")

        def _fake_api(opened):
            def f(method, path, payload=None):
                calls.append((method, path, payload))
                return opened if method == "GET" else (None if opened is None else {"html_url": "https://github.com/o/r/issues/9"})
            return f
        smtp_saved = _smtplib.SMTP_SSL
        env2 = {k: os.environ.get(k) for k in ("SMTP_USER", "SMTP_PASSWORD", "GITHUB_REPOSITORY_OWNER")}
        try:
            _smtplib.SMTP_SSL = _Refused
            os.environ.update(SMTP_USER="sender@example.com", SMTP_PASSWORD="x", GITHUB_REPOSITORY_OWNER="owner1")
            alert.send_mail = saved["send_mail"]
            calls = []
            alert._api = _fake_api([{"number": 3, "title": "다른 이슈"}, {"number": 4, "title": alert.ISSUE_TITLE, "pull_request": {}}])
            with contextlib.redirect_stdout(io.StringIO()):
                ok = alert.send_mail("제목 A", "본문 A")
            new = [c for c in calls if c[0] == "POST"]
            expect(ok and len(new) == 1 and new[0][1] == "issues" and new[0][2]["title"] == alert.ISSUE_TITLE
                   and new[0][2]["body"].startswith("@owner1 ") and "본문 A" in new[0][2]["body"] and "SMTP_PASSWORD" in new[0][2]["body"],
                   f"메일을 못 보낸 알림을 GitHub 이슈로 새로 열지 않는다: {new}")
            calls = []
            alert._api = _fake_api([{"number": 5, "title": alert.ISSUE_TITLE}])
            with contextlib.redirect_stdout(io.StringIO()):
                ok = alert.send_mail("제목 B", "본문 B")
            expect(ok and [c[1] for c in calls if c[0] == "POST"] == ["issues/5/comments"], "열린 알림 이슈가 있는데 새 이슈를 또 연다(댓글로 이어야 한다)")
            alert._api = _fake_api(None)
            with contextlib.redirect_stdout(io.StringIO()):
                expect(alert.send_mail("제목 C", "본문 C") is False, "이슈로도 못 알렸는데 알린 것으로 친다(다음 점검이 다시 알려야 한다)")
        finally:
            _smtplib.SMTP_SSL = smtp_saved
            for k, v in env2.items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        # 예비 호 예약이 통째로 빠진 날 발행 점검이 rewind.yml 을 대신 부른다(2026-11-10 회고 — 예약 7개 중 6개가 실행 기록조차 없었다)
        rday = "2026-11-10"
        at = lambda h, m=40: dt.datetime.combine(parse_date(rday), dt.time(h, m), tz)

        def _runs_api(runs):
            def f(method, path, payload=None):
                calls.append((method, path, payload))
                if method == "GET":
                    return None if runs is None else {"workflow_runs": runs}
                return {}
            return f
        quiet = contextlib.redirect_stdout(io.StringIO())
        with quiet:
            calls = []
            alert._api = _runs_api([])
            got = alert.rewind_rescue(rday, at(8))
            post = [c for c in calls if c[0] == "POST"]
            expect(got and len(post) == 1 and post[0][1] == "actions/workflows/rewind.yml/dispatches"
                   and post[0][2] == {"ref": "main", "inputs": {"date": rday, "dry_run": "false"}}
                   and "created=%3E%3D2026-11-09T15:00:00Z" in calls[0][1],
                   f"오늘 예비 호 실행이 없는데 rewind.yml 을 부르지 않는다(또는 오늘 KST 0시 기준이 틀리다): {calls}")
            for runs, why in (([{"status": "in_progress", "conclusion": None, "event": "schedule"}], "기다리는 중인 예약"),
                              ([{"status": "completed", "conclusion": "success", "event": "schedule"}], "성공한 실행"),
                              (None, "API 를 못 씀")):
                calls = []
                alert._api = _runs_api(runs)
                expect(not alert.rewind_rescue(rday, at(8)) and not [c for c in calls if c[0] == "POST"], f"{why}이 있는데 예비 호를 또 부른다")
            calls = []
            alert._api = _runs_api([{"status": "completed", "conclusion": "failure", "event": "schedule"}])
            expect(alert.rewind_rescue(rday, at(9)), "오늘 예비 호 실행이 실패로만 끝났는데 다시 부르지 않는다")
            for when, why in ((at(8, 0), "08:05 전"), (at(13, 5), "13시 뒤"),
                              (dt.datetime.combine(parse_date("2026-11-11"), dt.time(8, 40), tz), "다음 날")):
                calls = []
                alert._api = _runs_api([])
                expect(not alert.rewind_rescue(rday, when) and not calls, f"{why}에 예비 호를 부른다")
            calls = []
            alert._api = _runs_api([])
            expect(alert.rewind_rescue(rday, at(8), dry=True) and not [c for c in calls if c[0] == "POST"], "dry-run 인데 예비 호를 실제로 부른다")
        wf = (ROOT / ".github" / "workflows" / "alerts.yml").read_text(encoding="utf-8")
        watch_job = wf.split("\n  watch:\n", 1)[-1]
        expect("actions: write" in watch_job and "contents: write" in watch_job,
               "발행 점검 작업에 actions: write(예비 호 대신 부르기)·contents: write(알림 기록) 권한이 없다")
        expect(wf.count("issues: write") >= 2 and all("issues: write" in (ROOT / ".github" / "workflows" / n).read_text(encoding="utf-8")
                                                      for n in ("rewind.yml", "codex-fallback.yml")),
               "알림을 보내는 워크플로(alerts·rewind·codex-fallback)에 issues: write 가 없다 — 메일이 막히면 이슈로도 못 알린다")
    finally:
        for k, v in saved.items():
            setattr(alert, k, v)
        for k, v in env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
    return None


def t_runners():
    """워크플로 서버 고정 — ubuntu-latest 는 2026-10-19 부터 Ubuntu 26 으로 바뀐다. 08:00 발송·게시가 예고 없이 새 OS 에서 돌지 않게
    지금 검증된 ubuntu-24.04 로 고정한다(올릴 때는 PR 로 selftest 를 거쳐서)."""
    found = {}
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for ln in wf.read_text(encoding="utf-8").splitlines():
            if ln.strip().startswith("runs-on:"):
                found.setdefault(ln.split(":", 1)[1].strip(), []).append(wf.name)
    expect("ubuntu-latest" not in found, f"ubuntu-latest 를 쓰는 워크플로: {', '.join(sorted(set(found.get('ubuntu-latest', []))))}")
    return ", ".join(f"{k} {len(v)}개 작업" for k, v in sorted(found.items()))



def t_card_marks():
    """11/03 운영자 '캐릭터 로고가 좀 이상하다' — 11/04 호부터 카드 마크는 프로필 그림(안경 + 미소), 큰 숫자 '63억$' 꼴은 막는다."""
    import copy
    from edith import cards, content
    new, old = cards.avatar(50, "2026-11-04"), cards.avatar(50, "2026-11-03")
    expect("data:image/png;base64," in new and "border-radius:50%" in new, "11/04 카드 마크가 프로필 그림이 아니다")
    expect("data:image" not in old, "지난 호 카드 마크가 바뀐다(기록)")
    src = Path(cards.__file__).read_text(encoding="utf-8")
    expect("avatar(96, d.get(\"date\"))" in src and "avatar(132, d.get('date'))" in src and "persona_pill(tag, d.get(\"date\"))" in src,
           "노트·팔로우 카드·딥다이브 이름표가 날짜를 넘기지 않는다")
    raw = json.loads((CONTENT_DIR / "2026-11-03.json").read_text(encoding="utf-8"))
    for day, bad in (("2026-11-03", False), ("2026-11-04", True)):
        d = copy.deepcopy(raw)
        d["date"] = day
        try:
            content.prepare(d, day)
            got = False
        except content.ContentError as e:
            got = "63억 달러" in str(e)
        expect(got == bad, f"{day} 카드 큰 숫자 '63억$' 검사가 {'막아야' if bad else '지나가야'} 한다")
    return "11/04~ 프로필 그림 마크 · '억$' 숫자 막음"


def t_card_takeaway_link():
    """11/03 운영자 '주식 판 돈 다음 날 입금인데 그래서 나는이 왜 금리부터 보는 거야?' — 11/04~ 카드 takeaway 가 카드에 없는 돈 이야기로 튀면 막는다."""
    import copy
    from edith import content
    raw = json.loads((CONTENT_DIR / "2026-11-03.json").read_text(encoding="utf-8"))
    t1 = raw["cards"]["issues"][0]
    expect(content.takeaway_link_problem(t1) == ["대출", "금리", "담보"], "11/03 ① '담보대출 금리' takeaway 를 못 잡는다")
    ok = [{"headline": "기준금리 동결 11월 ==인상== 전망", "body": "금통위원 7명 전원 일치.", "takeaway": "변동금리 대출 이자 변경일부터 확인하세요"},
          {"headline": "10월 분양 쏟아지는데 ==서울==은 491가구", "body": "대부분 경기·인천이에요.", "takeaway": "청약 준비 중이라면 경기·인천 일정부터 챙기세요"},
          {**t1, "takeaway": "2028년까진 이틀 뒤 입금 — 쓸 날 이틀 앞서 파세요"}]
    for it in ok:
        expect(content.takeaway_link_problem(it) is None, f"이어지는 takeaway 를 막는다: {it['takeaway']}")
    for day, bad in (("2026-11-03", False), ("2026-11-04", True)):
        d = copy.deepcopy(raw)
        d["date"] = day
        for ci in d["cards"]["issues"]:   # 큰 숫자 규칙(t_card_marks)과 따로 본다
            if "number" in ci:
                ci["number"] = re.sub(r"([만억조])\s*[$€¥]", r"\1 달러", str(ci["number"]))
        try:
            content.prepare(d, day)
            got = False
        except content.ContentError as e:
            got = "담보" in str(e) and "cards.issues[1].takeaway" in str(e)
        expect(got == bad, f"{day} 카드 takeaway 이어짐 검사가 {'막아야' if bad else '지나가야'} 한다")
    return "11/04~ 카드에 없는 돈 이야기로 튀는 '그래서 나는?' 막음"


def t_card_takeaway_topic():
    """11/05 운영자 '민주당 압승에 다우가 급등했는데 주유 전 오피넷 최저가를 비교한다던지 — 소식과 그 결과로 적합한지 검토한 거 맞아?'
    11/06~ 카드 '그래서 나는?'이 제목에 없는 소식의 기관·생활 팁(오피넷·최저가·우산…)으로 튀면 막고, 빌드가 '제목 → 그래서 나는?'을 보여 준다."""
    import copy

    from edith import content
    raw = json.loads((CONTENT_DIR / "2026-11-05.json").read_text(encoding="utf-8"))
    by_no = {int(ci["no"]): ci for ci in raw["cards"]["issues"]}
    expect([s for s, _ in content.takeaway_topic_problem(by_no[2]) or []] == ["오피넷", "최저가"],
           "11/05 ② '다우 급등 → 주유 전 오피넷 최저가' 를 못 잡는다")
    for no in (1, 3, 4, 5):
        expect(content.takeaway_topic_problem(by_no[no]) is None, f"11/05 {no}번(이어지는 카드)을 막는다: {by_no[no]['takeaway']}")
    # 지난 카드 전부(9/24~)에서 걸리는 건 11/05 ② 하나 — 늘어나면 거짓 경보부터 의심한다(낱말 목록 TAKEAWAY_TOPICS)
    hits = []
    for p in sorted(CONTENT_DIR.glob("2026-*.json")):
        if p.stem > "2026-11-05":
            break
        for ci in (json.loads(p.read_text(encoding="utf-8")).get("cards") or {}).get("issues") or []:
            if content.takeaway_topic_problem(ci):
                hits.append(f"{p.stem} {ci.get('no')}")
    expect(hits == ["2026-11-05 2"], f"지난 카드 중 걸리는 것이 11/05 ② 하나가 아니다: {hits}")
    ok = [{"headline": "휘발유값 ==19주== 연속 하락", "takeaway": "더 기다리기보다 오피넷에서 동네 최저가를 찾아요"},
          {"headline": "오늘 전국에\n==비==, 내일 추워요", "takeaway": "우산 챙기고, 내일은 패딩 꺼내 두세요"},
          {"headline": "주말 내내 비가 와요", "takeaway": "우산 챙기세요"},
          {"headline": "신제품 가격 ==20%== 인상", "takeaway": "사기 전에 최저가부터 비교해요"},   # 값이 바뀐 소식의 최저가 비교는 이어진다
          {"headline": "프리랜서 세금, 28년 만에 ==2.2%==로", "takeaway": "홈택스·손택스에서 미환급금부터 조회하세요"},
          {"headline": "1년 안에 일할 생각\n==324만명==", "takeaway": "고용센터에서 지원 대상인지 확인해요"}]
    for it in ok:
        expect(content.takeaway_topic_problem(it) is None, f"이어지는 takeaway 를 막는다: {it['headline']} → {it['takeaway']}")
    bad = [{"headline": "코스피 ==3%== 급등", "takeaway": "출근길 우산 꼭 챙기세요"},
           {"headline": "엔비디아 실적 ==사상 최대==", "takeaway": "청약홈에서 이번 주 일정을 보세요"},
           {"headline": "매출, 지난해에 ==비해== 20% 증가", "takeaway": "출근길 우산 챙기세요"},   # '비해'·'비용'은 비 소식이 아니다(Codex 리뷰)
           {"headline": "물류 비용 ==20%== 줄였다", "takeaway": "우산 챙기고 나가세요"}]
    for it in bad:
        expect(content.takeaway_topic_problem(it), f"제목과 따로 노는 takeaway 를 못 잡는다: {it['headline']} → {it['takeaway']}")
    for day, block in (("2026-11-05", False), ("2026-11-06", True)):   # 11/05 는 이미 나간 기록 — 11/06 호부터 막는다
        d = copy.deepcopy(raw)
        d["date"] = day
        try:
            out = content.prepare(d, day)
            got = False
        except content.ContentError as e:
            got = "cards.issues[2].takeaway" in str(e) and "오피넷" in str(e) and "다우" in str(e)
            out = None
        expect(got == block, f"{day} 카드 ② '오피넷' 검사가 {'막아야' if block else '지나가야'} 한다")
        if out is not None:
            expect(content.read_through(out) == [], "11/05(지난 호)에도 '이어 읽기'를 보여 준다")
    d = copy.deepcopy(raw)
    d["date"] = "2026-11-06"
    for ci in d["cards"]["issues"]:
        if int(ci["no"]) == 2:
            ci["takeaway"] = "내 미국 주식, 빅테크인지 반도체인지 확인해요"
    lines = content.read_through(content.prepare(d, "2026-11-06"))
    expect(len(lines) == 5 and lines[1] == "② 민주당 압승에 다우 3.03% 급등 → 내 미국 주식, 빅테크인지 반도체인지 확인해요",
           f"'이어 읽기' 다섯 줄이 '② 제목 → 그래서 나는?' 꼴이 아니다: {lines[:2]}")
    return "11/06~ 제목에 없는 기관·생활 팁으로 튀는 '그래서 나는?' 막음 · 이어 읽기 5줄"


def t_anjang_wait():
    """평일 07:30 전(2026-11-14~ 발송 08:00 — 그 전에는 07:55) fallback 빌드는 오늘 안장 글을 확인한 기록이 있을 때만(11/03 운영자 '안장출근길 소스가 너무 좋다' — 10/15·10/29 먼저 만들어 겹침 0~1/10)."""
    import build_issue
    import fetch_anjang
    kst = now_kst().tzinfo
    tue, sat = dt.date(2026, 11, 3), dt.date(2026, 11, 7)
    at = lambda day, h, m: dt.datetime(day.year, day.month, day.day, h, m, tzinfo=kst)   # noqa: E731
    fb = {"date": "2026-11-03", "source_mode": "fallback"}
    with tempfile.TemporaryDirectory() as tmp:
        prob = lambda d, now: build_issue.anjang_wait_problem(d, now=now, state_dir=tmp)   # noqa: E731
        os.environ.pop("EDITH_SKIP_ANJANG_WAIT", None)
        expect(prob(fb, at(tue, 7, 16)), "평일 07:16 기록 없는 fallback 빌드를 막지 않는다(10/29)")
        expect(prob(fb, at(tue, 7, 29)), "07:30 전인데 기록 없는 fallback 빌드를 막지 않는다")
        expect(not prob(fb, at(tue, 7, 30)) and not prob(fb, at(tue, 7, 56)), "07:30 이 지나도 막는다(안장이 쉬는 날 예비 호가 나간다)")
        expect(build_issue.ANJANG_WAIT_UNTIL == (7, 30), "안장 글을 기다리는 시각이 07:30 이 아니다(발송 08:00 — 제작 목표 07:45)")
        expect(not prob({**fb, "source_mode": "anjang"}, at(tue, 7, 16)), "안장을 쓴 호를 막는다")
        expect(not prob({**fb, "date": "2026-11-07"}, at(sat, 7, 16)), "주말(안장 쉼) 호를 막는다")
        expect(not prob(fb, at(dt.date(2026, 11, 4), 7, 16)), "다른 날 호(다시 빌드)를 막는다")
        expect(not prob({**fb, "rewind": True}, at(tue, 7, 16)), "예비 호를 막는다")
        real_now = fetch_anjang.now_kst
        try:
            fetch_anjang.now_kst = lambda: at(tue, 7, 20)
            fetch_anjang.record_check(tue, 3, False, state_dir=tmp)     # 기다리지 않고 '글 없음'만 본 기록
            expect(prob(fb, at(tue, 7, 21)), "07:30 전 '글 없음' 기록만으로 통과한다(기다리지 않았다)")
            fetch_anjang.record_check(tue, 2, False, state_dir=tmp)     # 접속 실패
            expect(not prob(fb, at(tue, 7, 21)), "접속 실패 기록이 있는데 막는다(그날은 WebSearch 로 간다)")
            fetch_anjang.record_check(tue, 0, True, state_dir=tmp)      # 오늘 글 봄(그래도 fallback 은 편집 판단)
            expect(not prob(fb, at(tue, 7, 21)), "오늘 글을 본 기록이 있는데 막는다")
            rec = json.loads((Path(tmp) / "anjang-2026-11-03.json").read_text(encoding="utf-8"))
            expect(rec.get("code") == 0 and rec.get("found_today") is True and rec.get("checked_at", "").startswith("2026-11-03T07:20"),
                   f"안장 확인 기록 형식: {rec}")
        finally:
            fetch_anjang.now_kst = real_now
        os.environ["EDITH_SKIP_ANJANG_WAIT"] = "1"
        try:
            (Path(tmp) / "anjang-2026-11-03.json").unlink()
            expect(not prob(fb, at(tue, 7, 16)), "EDITH_SKIP_ANJANG_WAIT(다시 빌드)에도 막는다")
        finally:
            os.environ.pop("EDITH_SKIP_ANJANG_WAIT", None)
    src = Path(build_issue.__file__).read_text(encoding="utf-8")
    expect("anjang_wait_problem(d)" in src and "sys.exit(4)" in src, "build_issue 가 안장 기다리기 검사를 하지 않는다")
    expect("automation/.state/" in (ROOT / ".gitignore").read_text(encoding="utf-8"), "안장 확인 기록이 저장소에 올라간다(.gitignore)")
    return "07:16 fallback 막음 · 07:56·주말·안장 호·접속 실패·글 확인은 통과"


def t_compare_anjang():
    """안장출근길 비교(회고 잣대) — 같은 소식은 고유 낱말 2개 이상, 'AI·주문' 같은 흔한 말만 겹치면 다른 소식(10/15 오판)."""
    import compare_anjang
    content = {"title": "카톡이 결제까지", "big_issue": {"tag": "카카오 AI", "paragraphs": ["카카오톡 AI 에이전트가 메시지 답장과 생수 주문까지 한다"]},
               "items": [{"tag": "은행", "title": "은행 문, 30분 늦게", "body": "영업시간 조정"}], "briefs": []}
    items = [{"headline": '카톡에 "답장 보내줘" 말하면 AI비서가 척척', "summary": ["카카오톡이 에이전트를 품습니다"]},
             {"headline": "[단독] AI, 새책도 노리나…교보문고에 들어온 '10만권' 주문", "summary": ["AI 학습용 주문"]}]
    r = compare_anjang.compare(items, content)
    expect([h for h, _ in r["covered"]] == [items[0]["headline"]], f"안장 비교 겹침 판정: {r['covered']}")
    expect(len(r["missed"]) == 1 and len(r["ours_only"]) == 1, "안장 비교: 놓친 것·우리만")
    # 주말·fallback 호 '안장 칸 N/5' 안내 줄(RUNBOOK 1-4 의 7, 11/08 호~) — 예비 호·안장 호·규칙 전 날엔 안 낸다
    sat = {"big_issue": {"tag": "반대매매"}, "items": [{"tag": "일본 여행"}, {"tag": "테슬라"}], "source_mode": "fallback"}
    line = compare_anjang.lane_line("2026-11-08", sat)
    expect(bool(line) and "'안장 칸 N/5'" in line and "01 반대매매 · 02 일본 여행 · 03 테슬라" in line, f"fallback 호 안장 칸 안내 줄: {line}")
    expect(compare_anjang.lane_line("2026-11-08", {**sat, "rewind": True}) is None
           and compare_anjang.lane_line("2026-11-09", {**sat, "source_mode": "anjang"}) is None
           and compare_anjang.lane_line("2026-11-07", sat) is None, "예비 호·안장 호·규칙 전 날에도 안장 칸 안내 줄이 나온다")
    # 형식 2(메인 5가지) 규칙이라 2026-12-17 RUNBOOK 정리 때 RUNBOOK_ARCHIVE.md 로 옮겼다 — 두 문서 중 하나에 있으면 된다
    rb = "".join((ROOT / "automation" / f).read_text(encoding="utf-8") for f in ("RUNBOOK.md", "RUNBOOK_ARCHIVE.md"))
    expect("'안장이 자주 고르는 소식' 체크리스트" in rb and "안장 칸 N/5" in rb, "RUNBOOK(·기록)에 '안장이 자주 고르는 소식' 체크리스트가 없다")
    # 숫자·실적 말만 겹치면 다른 소식(2026-11-19~ — 회고가 눈으로 고친 잘못 맞춤 8건). 고유명사가 하나라도 겹치면 같은 소식.
    wrong = [("HD한국조선해양, 3분기 영업이익 1조4472억원…전년比 37%↑", "하이닉스 주당 2만원 배당 SK하이닉스 배당 3분기 영업이익 역대급"),
             ('헤이지니 "연봉 25% 인상" 해명에...전 직원 원천징수영수증 공개', "미국 기준금리 동결 25 인상 가능성"),
             ("현대오토에버, 3분기 영업익 689억…전년比 2.6% 감소", "기아 3분기 영업이익이 예상보다 23% 낮았어요."),
             ("삼성SDS, 구미 AI 데이터센터 착공…2028년 말 준공 목표", "주식 판 돈 다음 날 입금, 2028년부터 목표 T+1 결제"),
             ("애플 무난한 실적, 시장은 만족 못해…메모리 가격 상승에 이익률↓", "하이브가 3분기에 분기 최대 실적을 냈어요."),
             ("美증시 혼조 마감…다우 -0.38%, S&P500 +0.36%, 나스닥 +0.83%", "옥외광고 4조6472억 역대 최대 0.36 0.38"),
             ("보험사 3분기 실적 가른 '투자손익'…삼성만 나홀로 선전", "네이버, 배송에 1조 쏟는다고? 네이버 물류 3분기 실적")]
    bad = [a for a, b in wrong if compare_anjang._same(a, b)]
    expect(not bad, f"숫자·실적 말만 겹쳤는데 같은 소식으로 셌다: {bad}")
    right = [("삼성전자 3분기 영업이익 107조…첫 100조 돌파", "삼성전자 3분기 영업이익이 107조원이에요."),
             ("출근길 기온 0도까지 '뚝'…오후부터 곳곳 비 소식", "오늘 아침 최저 0도, 오후부터 비가 와요."),
             ("더 팔고 덜 남긴 기아…'할인'에 이익률 현대차 밑으로", "기아 3분기 영업이익이 예상보다 23% 낮았어요. 할인")]
    lost = [a for a, b in right if not compare_anjang._same(a, b)]
    expect(not lost, f"같은 소식인데 못 맞췄다: {lost}")
    return "같은 소식 판정(숫자·실적 말만 겹침 7건 막음) · fallback 호 안장 칸 안내 줄"


def t_mail_password():
    """구글이 보여 주는 앱 비밀번호는 'abcd efgh …'처럼 빈칸(줄바꿈 없는 것까지)이 섞여 복사된다 — 메일에 로그인하는 모든 곳이 빈칸을 빼고 쓴다(2026-12-25)."""
    import re as _re
    raw = [f"{f.name}:{n}" for f in sorted((ROOT / "automation").rglob("*.py")) if f.name != "selftest.py"
           for n, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1)
           if _re.search(r"""environ(\.get\(|\[)\s*['"]SMTP_PASSWORD""", line) and ".split()" not in line]
    expect(not raw, f"앱 비밀번호의 빈칸을 빼지 않고 쓰는 곳: {raw}")
    expect("".join("abcd\u00a0efgh ijkl\u2009mnop\n".split()) == "abcdefghijklmnop", "빈칸 빼기가 어긋난다")
    return "앱 비밀번호 빈칸"


def t_send_time():
    """발송 시각 이력 — ~10/15 08:00 · 10/16~11/13 08:30 · 2026-11-14~ 08:00(11/13 운영자 '발행은 8시로 변경해줘').
    지난 호를 다시 빌드해도 그 호의 시각 그대로(Codex 리뷰). 발송 시각에 딸린 것(예비 호 기한·Codex 대체·안장 기다림·예비 예약)이 함께 움직였는지도 본다."""
    import alert
    import build_issue
    import build_rewind
    import codex_fallback as cf
    from edith.common import send_time_ko, send_time_on
    expect(send_time_on("2026-10-15") == "08:00", "10/15 호 발행 시각이 08:00 이 아니다")
    expect(send_time_on("2026-10-16") == send_time_on("2026-11-13") == "08:30", "10/16~11/13 호 발행 시각이 08:30 이 아니다(다시 빌드하면 문구가 바뀐다)")
    now = load_config()["send_time_kst"]
    expect(send_time_on("2026-11-14") == send_time_on("2999-01-01") == now == "08:00", "11/14 부터 발송 08:00 이어야 한다")
    expect(send_time_ko(now) == "오전 8시", f"발송 시각 문구: {send_time_ko(now)}")
    hh, mm = map(int, now.split(":"))
    late = ((hh * 60 + mm + 5) // 60, (hh * 60 + mm + 5) % 60)   # 발송 5분 뒤 — 예비 호 기한 = 발송·게시 예비 실행
    expect(build_rewind.DEADLINE == alert.ISSUE_DEADLINE == late, f"예비 호 기한이 발송 5분 뒤가 아니다: {build_rewind.DEADLINE}·{alert.ISSUE_DEADLINE}")
    expect(cf.REWIND_DEADLINE == f"{late[0]:02d}:{late[1]:02d}", "codex_fallback 의 예비 호 안내 시각이 build_rewind.DEADLINE 과 다르다")
    expect(cf.START < cf.LATEST < (hh, mm) < late < cf.CODEX_WAIT_UNTIL, f"Codex 대체 시각 순서: {cf.START}·{cf.LATEST}·{cf.CODEX_WAIT_UNTIL}")
    expect(cf.START < build_issue.ANJANG_WAIT_UNTIL < (hh, mm), f"안장 기다림이 발송 시각 뒤다: {build_issue.ANJANG_WAIT_UNTIL}")
    utc = (late[0] * 60 + late[1] - 9 * 60) % (24 * 60)
    backup = f'cron: "{utc % 60} {utc // 60} * * *"'   # KST 발송 5분 뒤 = UTC 9시간 전
    for wf in ("send-newsletter.yml", "post-instagram.yml"):
        expect(backup in (ROOT / ".github" / "workflows" / wf).read_text(encoding="utf-8"), f"{wf} 에 발송 5분 뒤 예비 예약({backup})이 없다")
    # 홈·구독 페이지는 빌드가 다시 쓰지 않는 손으로 쓴 문구다(목록·최신 호 칸만 바뀐다) — 발송 시각을 바꿀 때 함께 고쳤는지 본다(PR #150 Codex 리뷰)
    ko = send_time_ko(now).replace("오전 ", "")            # '8시' · '8시 30분'
    colon, padded = f"{hh}:{mm:02d}", f"{hh:02d}:{mm:02d}"   # '8:00' · '08:00'
    promise = re.compile(r"아침 (?:<span[^>]*>)?(\d{1,2}시(?: \d{1,2}분)?|\d{1,2}:\d\d)")
    for name in ("index.html", "subscribe.html"):
        page = re.sub(r"<!-- ISSUES:START -->.*?<!-- ISSUES:END -->", "", (ROOT / name).read_text(encoding="utf-8"), flags=re.S)
        said = promise.findall(page)
        if not load_config().get("reserve_issue"):   # 2026-12-23~ 만들지 못한 날은 쉰다 — '매일 보낸다'고 약속하지 않는다
            daily = re.findall(r"매일 (?:아침|발행|보내|\d)[^<]{0,12}", re.sub(r"<!--.*?-->", "", page, flags=re.S))
            expect(not daily, f"{name} 이 '매일'을 약속한다(만들지 못한 날은 쉰다 — config.reserve_issue): {daily}")
        expect(not re.search(r"쉬어 ?가|하루 쉬|준비하지 못한 날", page), f"{name} 에 '못 만든 날은 쉰다'는 말이 남았다(운영자 12/23 '이런 내용은 빼줘')")
        expect(len(said) >= 4 and all(x in (ko, colon, padded) for x in said), f"{name} 의 발송 시각 문구가 설정({now})과 다르다: {sorted(set(said))}")
    watch = (hh * 60 + mm + 40)
    expect(f"wait_until_send.py schedule --at {watch // 60:02d}:{watch % 60:02d}" in (ROOT / ".github" / "workflows" / "alerts.yml").read_text(encoding="utf-8"),
           "아침 감시(alerts.yml)가 발송 40분 뒤가 아니다")
    return None


def t_brief_check():
    """짧게 읽는 소식(10/16~): 5개·숫자 1개·2문장 이상을 알린다 — 10/15 이전 호는 보지 않는다."""
    from edith import style
    b = lambda t, body: {"title": t, "body": body, "source": "s", "url": "u"}
    d = {"date": "2026-10-16", "briefs": [b("은행 문이 늦게 열려요", "영업시간이 바뀌어요."),
                                          b("적금 신청이 16일 마감이에요", "출생연도와 상관없어요. 14개 은행 앱에서 해요.")]}
    notes = " ".join(style.brief_check(d))
    for w in ("2개 — 5개 이상", "숫자가 없어요"):
        expect(w in notes, f"짧은 소식 점검이 '{w}' 를 못 잡는다: {notes}")
    expect("적금" not in notes, "숫자·2문장을 채운 소식을 경고했다")
    expect(not style.brief_check({**d, "date": "2026-10-15"}), "10/15 호까지 짧은 소식 점검을 했다")
    three = [b("소식 1이에요", "1개예요. 두 문장이에요."), b("소식 2예요", "2개예요. 두 문장이에요."), b("소식 3이에요", "3개예요. 두 문장이에요.")]
    expect(not style.brief_check({"date": "2026-10-17", "briefs": three}), "토요일 3개를 5개 미만으로 경고했다(주말은 3개까지)")
    expect(style.brief_check({"date": "2026-10-16", "briefs": three}), "평일 3개를 경고하지 않았다")
    one = style.brief_check({"date": "2026-10-17", "briefs": three[:2] + [b("서류 내요", "주요 14개 은행 앱에서 필요 서류 2개를 내면 돼요.")]})
    expect(any("1문장" in x for x in one), "'주요·필요'가 든 한 문장을 두 문장으로 셌다")
    title_only = style.brief_check({"date": "2026-10-17", "briefs": three[:2] + [b("14개 은행에서 신청해요", "앱에서 신청해요. 서류를 내면 돼요.")]})
    expect(any("숫자가 없어요" in x for x in title_only), "숫자가 제목에만 있는 소식을 통과시켰다")
    both = style.brief_check({"date": "2026-10-17", "briefs": three[:2] + [b("둘 다 문제예요", "숫자도 없고 한 문장이에요.")]})
    expect(any("숫자가 없어요" in x for x in both) and any("1문장" in x for x in both), "숫자·문장 수 점검이 서로를 가린다")
    four = style.brief_check({"date": "2026-10-17", "briefs": three[:2] + [b("길어요", "1개예요. 2개예요. 3개예요. 4개예요.")]})
    expect(any("4문장" in x for x in four), "4문장짜리 짧은 소식을 통과시켰다")
    marked = style.brief_check({"date": "2026-10-17", "briefs": three[:2] + [b("신청해요", "**16일까지 신청해요.** 앱에서 서류 2개를 내면 돼요."),
                                                                         b("받아요", "은행은 “16일까지 받아요.” 앱에서 서류 2개를 내면 돼요.")]})
    expect(not any("문장" in x for x in marked), f"굵게·따옴표 뒤 마침표를 문장 끝으로 못 셌다: {marked}")
    import copy
    from edith import content
    base = json.loads((AUTOMATION / "examples" / "format2.json").read_text(encoding="utf-8"))
    long_body = "가" * 60 + "1개예요. " + "나" * 50 + "예요."   # 119자 — 10/16~ 은 되고 지난 호(100자)는 안 된다
    for day, ok in (("2026-10-15", False), ("2026-10-16", True)):
        x = copy.deepcopy(base)
        x["date"], x["briefs"][0]["body"] = day, long_body
        try:
            content.prepare(x, day)
            passed = True
        except content.ContentError:
            passed = False
        expect(passed == ok, f"{day} 짧은 소식 본문 119자 검증이 {'막혔다' if ok else '통과했다'}(지난 호는 100자 한도)")
    return None


def t_strict_content():
    """2026-10-17~: 짧은 소식 부족(평일 5·주말 3)과 H PICK 과 같은 원 기사를 쓴 메인을 빌드 전에 막는다 — 사유를 적은 날·예비 호·지난 호는 통과."""
    import copy
    from edith import content
    c = json.loads((CONTENT_DIR / "2026-10-15.json").read_text(encoding="utf-8"))   # 짧은 소식 4개 + 메인 05 가 H PICK 과 같은 기사 2건
    def ok(x, day):
        try:
            content.prepare(copy.deepcopy(x), day)
            return None
        except content.ContentError as e:
            return str(e)
    expect(ok(c, "2026-10-15") is None, "지난 호(10/15)까지 새 점검으로 막았다")
    mon = {**copy.deepcopy(c), "date": "2026-10-19"}
    err = ok(mon, "2026-10-19") or ""
    expect("짧게 읽는 소식이 4개" in err, f"평일 짧은 소식 4개를 막지 않았다: {err[:80]}")
    mon["briefs_short_reason"] = "확인된 소식 부족"
    err = ok(mon, "2026-10-19") or ""
    expect("H PICK 과 같은 원 기사 2건" in err, f"H PICK 과 같은 원 기사를 쓴 메인을 막지 않았다: {err[:80]}")
    mon["items"][3]["sources"] = [mon["items"][3]["sources"][0], {"name": "다른 기사", "url": "https://example.com/other"}]
    expect(ok(mon, "2026-10-19") is None, "원 기사 1건만 겹치는 메인까지 막았다")
    sat = {**copy.deepcopy(c), "date": "2026-10-17"}
    sat["items"][3]["sources"] = mon["items"][3]["sources"]
    expect(ok(sat, "2026-10-17") is None, "토요일 짧은 소식 4개를 막았다(주말은 3개까지)")
    view = lambda n: {"name": "n", "url": f"https://www.example.co.kr/news/articleView.html?idxno={n}&utm_source=naver"}
    expect(len(content._urls({"sources": [view(1), view(2)]})) == 2 and content._urls({"sources": [view(1)]})
           == content._urls({"sources": [{"url": "https://www.example.co.kr/news/articleView.html?idxno=1"}]}),
           "쿼리가 기사 번호(idxno)인 주소를 하나로 합쳤거나 추적용 쿼리(utm_)를 남겼다")
    expect(content._urls({"sources": [{"url": "http://www.a.com/n/1"}]}) == content._urls({"sources": [{"url": "https://a.com/n/1/"}]}),
           "http/https·www 만 다른 같은 기사를 다르게 본다")
    expect(len(content._urls({"sources": [{"url": "https://a.com/v?ref_id=1"}, {"url": "https://a.com/v?ref_id=2&ref=naver"}]})) == 2,
           "'ref_id' 같은 기사 번호를 추적용 쿼리로 지웠다")
    for bad in (True, 42, ["사유"], "첫 줄\n둘째 줄", "  "):
        expect("briefs_short_reason 은 사유 한 줄" in (ok({**copy.deepcopy(c), "date": "2026-10-19", "briefs_short_reason": bad}, "2026-10-19") or ""),
               f"잘못된 briefs_short_reason({bad!r})을 사유로 받았다")
    rew = {**copy.deepcopy(c), "date": "2026-10-19", "rewind": True}
    expect(ok(rew, "2026-10-19") is None, "예비 호까지 새 점검으로 막았다")
    return None


def t_repeat_check():
    """같은 회사·주제가 두 칸에 나오면 칸 쌍마다 한 번 알린다(10/19~) — 10/16 호의 스타벅스(H PICK·08)는 잡고, 흔한 낱말·날짜('서울'·'10월'·'연휴')는 넘긴다."""
    from edith import style
    c = json.loads((CONTENT_DIR / "2026-10-16.json").read_text(encoding="utf-8"))
    c["date"] = "2026-10-19"
    notes = style.repeat_check(c)
    expect(any("'스타벅스'" in n and n.startswith("H PICK·08 ") for n in notes), f"스타벅스 중복(H PICK·짧은 소식 08)을 못 잡는다: {notes}")
    expect(not any("'서울'" in n for n in notes), f"흔한 낱말 '서울'까지 잡는다: {notes}")
    for day in ("2026-10-08", "2026-10-09", "2026-09-28", "2026-10-03"):  # 9/28 은 '10월'이 세 칸, 10/3 은 '연휴'가 두 칸에 — 다른 소식이다
        x = json.loads((CONTENT_DIR / f"{day}.json").read_text(encoding="utf-8"))
        x["date"] = "2026-10-19"
        expect(not style.repeat_check(x), f"{day} 원고에서 흔한 낱말·날짜로 잘못 잡는다: {style.repeat_check(x)}")
    expect(not style.repeat_check({**c, "date": "2026-10-16"}), "10/19 전 호까지 경고한다")
    base = {"date": "2026-10-19", "title": "커피 17잔이면?", "big_issue": {"tag": "스타벅스"}, "briefs": []}
    # 두 칸 제목에 다 나와도 한 번만, 뒤 칸을 바꾸라고
    both = style.repeat_check({**base, "items": [{"tag": "카카오 선물하기", "title": "카카오 선물하기 수수료 9%"}, {"tag": "카카오 AI", "title": "카카오, 말로 주문"}]})
    expect(both == [n for n in both if n.startswith("02·03 ")] and len(both) == 1, f"같은 칸 쌍을 두 번(거꾸로도) 알린다: {both}")
    # 제목이 태그를 풀어 써도 태그끼리 같은 회사면 잡는다
    tags = style.repeat_check({**base, "items": [{"tag": "카카오", "title": "생수도 말로 주문해요"}, {"tag": "카카오", "title": "추천하고 돈 벌어요"}]})
    expect(len(tags) == 1 and "'카카오'" in tags[0], f"태그끼리 같은 회사를 못 잡는다: {tags}")
    # 영문 약칭은 낱말 전체로만 — KT 와 KTX 는 다르다
    kt = style.repeat_check({**base, "items": [{"tag": "KT 통신", "title": "KT 요금제 1만원 내린다"}], "briefs": [{"title": "KTX 예매가 11월 1일 열려요."}]})
    expect(not kt, f"'KT'를 'KTX' 안에서 잡는다: {kt}")
    # 짧은 소식끼리도 — 태그가 없어 제목 첫 낱말(주어)로 본다
    br = style.repeat_check({**base, "big_issue": {"tag": "주담대"}, "items": [], "briefs": [{"title": "스타벅스가 새 음료를 내요."}, {"title": "스타벅스가 할인 행사를 열어요."}]})
    expect(len(br) == 1 and br[0].startswith("02·03 ") and "'스타벅스'" in br[0], f"짧은 소식끼리 같은 회사를 못 잡는다: {br}")
    # 흔한 말 주어는 조사가 붙어도 넘긴다('정부가'·'오늘은')
    gen = style.repeat_check({**base, "big_issue": {"tag": "주담대"}, "items": [], "briefs": [{"title": "정부가 새 정책을 발표해요."}, {"title": "정부가 세법을 바꿔요."}, {"title": "오늘은 금통위가 열려요."}, {"title": "오늘은 배당 기준일이에요."}]})
    expect(not gen, f"조사 붙은 흔한 주어로 잘못 잡는다: {gen}")
    # 조사처럼 끝나는 이름('11번가')도 그대로 견준다
    st = style.repeat_check({**base, "items": [{"tag": "11번가", "title": "새벽 배송 시작"}], "briefs": [{"title": "11번가가 새 할인을 시작해요."}]})
    expect(len(st) == 1 and "'11번가'" in st[0], f"'11번가'를 못 잡는다: {st}")
    return None


def t_twosource():
    """숫자 2곳 대조(2026-11-05 호~, edith/twosource.py·check_sources.py·build_issue 의 막음): 11/03·11/04 호에 원 기사 한 곳에만 있는 숫자가
    2~4개씩 나갔다. 표기 차이(쉼표·띄어쓰기·%포인트·세는 말)와 어림값은 같은 값으로 보고, 한 곳뿐인 숫자는 막고, 못 읽은 기사·날짜는 경고만."""
    import check_sources
    import build_issue
    from edith import twosource as ts
    num = lambda s: ts.numbers(s)[0]   # noqa: E731
    art = lambda s: ts.article_numbers({"body": s})   # noqa: E731
    match = lambda c, a: any(ts.same(num(c), x) for x in art(a))   # noqa: E731
    expect(match("14조2209억원", "매출 14조 2,209억 원을 기록") and match("14.2조", "14조2209억원") and match("4.6조", "4조6472억원"),
           "표기·어림값이 같은 숫자를 다르다고 본다")
    expect(match("6000억원 넘게", "6423억원") and match("약 34만 원", "34만3300원") and match("3만5000여 명", "3만5200명"), "어림말이 붙은 숫자를 못 맞춘다")
    expect(not match("34만3000원", "34만3300원") and not match("10년", "12년") and not match("30%", "30년"), "다른 숫자를 같다고 본다")
    expect(match("0.25%포인트", "0.25%p") and match("광고주 1000만 곳", "광고주 1000만명"), "%포인트·세는 말 표기 차이를 못 맞춘다")
    expect(not ts.numbers("11/4 — SEC 보고서 · 2030세대 · https://x.kr/view?id=198581810 · 3분기"), "날짜 꼴·고정 표현·주소 번호·한 자리 수를 숫자로 본다")
    # 조·억·만 자리에서 자른·반올림한 값(11/05 ELS '국민은행 1723억원' = 기사 '1723억3400만원' — '어디에도 없다'고 잘못 알렸다)
    expect(match("1723억원", "과징금 1723억3400만원") and match("1724억원", "1723억 6000만 원") and match("3619억원", "3619억6000만원"),
           "조·억·만 자리에서 자르거나 반올림한 숫자를 못 맞춘다")
    got = ts.issue_texts({"all_items": [{"tag": "t", "title": "제목", "insight": "점유율 37.5%로 흐름이 바뀌어요",
                                          "next": "12월 3일 결정", "heads": {"why": "2000억은 어디 갔어?"}}]})[0][2]
    for n in ("37.5", "12월 3일", "2000억"):   # 11/27~ insight·next·heads(메일에 그대로 나가는 칸)도 2곳 대조(PR #232·#233 리뷰)
        expect(any(n in str(t) for _, t in got), f"'{n}' 칸이 2곳 대조 대상에서 빠졌다")
    expect(not match("1724억원", "1722억5000만원") and not match("1723억원", "1724억1000만원") and not match("34만원", "35만원")
           and not match("1.5억원", "1억5900만원"), "자리 맞춤이 너무 넓다")
    # 보도자료 첨부 PDF 를 하나라도 못 받으면 그 보도자료는 '못 읽음'(11/05 고용 — 두 번째 PDF 접속 끊김, 반쯤 읽은 본문으로 324만명·19.9% 를 막았다)
    import urllib.error
    import urllib.request

    import fetch_releases
    gov = "https://www.korea.kr/briefing/pressReleaseView.do?newsId=1"
    page = ("고용 동향 — 취업자 1,234만명, 5.6% 늘어 7조원\n첨부 PDF: 1.pdf\n    https://www.korea.kr/common/download.do?fileId=1\n"
            "첨부 PDF: 2.pdf\n    https://www.korea.kr/common/download.do?fileId=2")

    def half_pdf(u):
        if u.endswith("fileId=2"):
            raise ConnectionResetError("reset")
        return "1년 안에 일할 생각 324만명(19.9%)"
    real_read, real_pdf, real_open = fetch_releases.read, check_sources.pdf_text, urllib.request.urlopen
    fetch_releases.read, check_sources.pdf_text = (lambda u: page), half_pdf
    calls = []

    def flaky(req, timeout=None):
        calls.append(req.full_url)
        if "gone" in req.full_url:
            raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
        if len(calls) == 1:
            raise ConnectionResetError("reset")
        return io.BytesIO(b"%PDF-1.4")
    try:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stderr(io.StringIO()):
            expect(check_sources.fetch(gov, cache=tmp) is None and not check_sources.cache_path(gov, tmp).exists(),
                   "첨부 PDF 하나를 못 받은 보도자료를 읽은 것으로 본다(반쯤 읽은 본문으로 막는다)")
            check_sources.pdf_text = lambda u: "1년 안에 일할 생각 324만명(19.9%)"
            a = check_sources.fetch(gov, cache=tmp)
            expect(a and "19.9%" in a["body"] and check_sources.cache_path(gov, tmp).exists(), "첨부 PDF 를 다 받은 보도자료를 못 읽는다")
        urllib.request.urlopen = flaky
        expect(check_sources.download("https://x.kr/1.pdf", wait=0) == b"%PDF-1.4" and len(calls) == 2, "끊긴 PDF 를 다시 받지 않는다")
        calls.clear()
        try:
            check_sources.download("https://x.kr/gone.pdf", wait=0)
            expect(False, "없는 PDF(404)를 받은 것으로 본다")
        except urllib.error.HTTPError:
            expect(len(calls) == 1, f"없는 PDF(404)를 여러 번 다시 받는다: {calls}")
    finally:
        fetch_releases.read, check_sources.pdf_text, urllib.request.urlopen = real_read, real_pdf, real_open
    d = {"date": "2026-11-05", "format": 2, "card_issues": [{"tag": "가", "number": "14.2조", "body": "영업손실 6423억원"}],
         "all_items": [{"tag": "가", "body": "미국은 2024년 5월 바꿨고 매출 14조2209억원", "sources": [{"name": "A", "url": "u1"}, {"name": "B", "url": "u2"}]},
                       {"tag": "나", "body": "예약 385건, 30일부터", "sources": [{"name": "C", "url": "u3"}, {"name": "D", "url": "u4"}]}]}
    arts = {"u1": {"body": "매출 14조2209억원, 영업손실 6423억원. 미국은 2024년 5월"}, "u2": {"body": "14조2209억원 매출에 6,423억원 손실"},
            "u3": {"body": "일주일에 385건, 이달 30일부터"}, "u4": None}
    r = ts.check(d, arts)
    expect(len(r["blocked"]) == 1 and "'2024년'" in r["blocked"][0] and "A에만" in r["blocked"][0], f"한 곳에만 있는 숫자를 막지 않는다: {r['blocked']}")
    expect(any("[나]" in w and "1곳만 읽음" in w for w in r["warnings"]), "못 읽은 기사가 있는 이슈를 알리지 않는다")
    arts["u4"] = {"body": "예약 385건"}
    r = ts.check(d, arts)
    expect(any("'30일'" in w and "경고만" in w for w in r["warnings"]) and not any("30일" in b for b in r["blocked"]), "날짜(일)를 경고가 아니라 막음으로 본다")
    d["all_items"][0]["body"] += ", 점유율 7.22%"
    expect(any("'7.22%'" in w and "어디에도 없어요" in w for w in ts.check(d, arts)["warnings"]), "기사 어디에도 없는 숫자를 알리지 않는다")
    # 2026-11-19 호~(UNREAD_SINGLE_FROM): 못 읽은 기사가 남아도 읽은 2곳 중 한 곳에만 있는 숫자는 막는다 — 11/17 H PICK 기사 5곳 중 2곳만 읽혀
    # '6.3조원'(서울경제만)이 경고만 받고 카드·메일로 나갔다. 그 전 호는 경고 그대로, 날짜 단위는 경고만, 1곳만 읽힌 이슈는 숫자를 경고에 적는다
    d17 = {"date": "2026-11-17", "format": 2, "card_issues": [],
           "all_items": [{"tag": "카뱅", "body": "애플페이 16일부터, 3분기 결제액 6.3조원, 가맹점 1만5000곳",
                          "sources": [{"name": n, "url": f"k{i}"} for i, n in enumerate(["서울경제", "한경", "연합", "뉴시스", "세계"])]},
                         {"tag": "해태", "body": "한정판 3000개에서 5000개로", "sources": [{"name": "세계일보", "url": "h1"}, {"name": "뉴스1", "url": "h2"}]}]}
    a17 = {"k0": {"body": "애플페이 16일부터. 3분기 체크카드 결제액 6.3조원. 가맹점 1만5000곳"}, "k1": {"body": "16일부터 애플페이, 가맹점 1만5000곳"},
           "k2": None, "k3": None, "k4": None, "h1": {"body": "3000개에서 5000개로 늘려"}, "h2": None}
    r = ts.check(d17, a17)
    expect(not r["blocked"] and any("'6.3조원'" in w for w in r["warnings"]), f"시작일(11/19) 전 호를 못 읽은 기사 때문에 막는다: {r['blocked']}")
    r = ts.check({**d17, "date": ts.UNREAD_SINGLE_FROM}, a17)
    expect(len(r["blocked"]) == 1 and "'6.3조원'" in r["blocked"][0] and "못 읽은" in r["blocked"][0] and "read_article.py" in r["blocked"][0],
           f"못 읽은 기사가 남은 이슈의 한 곳뿐 숫자를 막지 않는다(11/17 6.3조원): {r['blocked']}")
    expect(not any("1만5000곳" in b or "16일" in b for b in r["blocked"]), f"두 곳에 다 있는 숫자·날짜를 막는다: {r['blocked']}")
    expect(any("[해태]" in w and "한 곳에서만 확인된 숫자" in w and "3000개" in w and "5000개" in w for w in r["warnings"]),
           f"1곳만 읽힌 이슈의 숫자를 경고에 적지 않는다(11/17 해태 3000→5000개): {r['warnings']}")
    expect(check_sources.usable({"body": "2026년 10월 수출입 동향 — 첨부 PDF https://www.korea.kr/x?fileId=198581810"}) is False
           and check_sources.usable({"body": "수출 1153억 달러, 93.7% 증가, 반도체 564억 달러"}), "제목·안내문만 읽힌 보도자료를 읽은 것으로 본다")
    # 빌드 막음 — 그날(2026-11-05~) 새 호만, 읽어 둔 기사로 네트워크 없이
    kst = dt.timezone(dt.timedelta(hours=9))
    at = dt.datetime(2026, 11, 5, 7, 55, tzinfo=kst)
    saved = os.environ.pop("EDITH_SKIP_SOURCE_CHECK", None)
    try:
        with tempfile.TemporaryDirectory() as tmp:
            single, notes = build_issue.source_check_problem(d, now=at, cache=tmp)
            expect(not single and any("check_sources.py" in n for n in notes), "읽어 둔 기사가 없을 때 막거나 알리지 않는다")
            for url, a in arts.items():
                p = check_sources.cache_path(url, tmp)
                p.write_text(json.dumps(a, ensure_ascii=False), encoding="utf-8")
            single, _ = build_issue.source_check_problem(d, now=at, cache=tmp)
            expect(len(single) == 1 and "2024년" in single[0], f"한 곳에만 있는 숫자가 있는데 빌드를 막지 않는다: {single}")
            expect(build_issue.source_check_problem({**d, "date": "2026-11-04"}, now=at.replace(day=4), cache=tmp) == ([], []),
                   "시작일(2026-11-05) 전 호를 막는다")
            expect(build_issue.source_check_problem(d, now=at.replace(day=6), cache=tmp) == ([], []), "지난 호를 다시 빌드할 때 막는다")
            expect(build_issue.source_check_problem({**d, "rewind": True}, now=at, cache=tmp) == ([], []), "예비 호를 막는다")
            os.environ["EDITH_SKIP_SOURCE_CHECK"] = "1"
            expect(build_issue.source_check_problem(d, now=at, cache=tmp) == ([], []), "EDITH_SKIP_SOURCE_CHECK(다시 빌드)에도 막는다")
    finally:
        os.environ.pop("EDITH_SKIP_SOURCE_CHECK", None)
        if saved is not None:
            os.environ["EDITH_SKIP_SOURCE_CHECK"] = saved
    return "표기·어림값 맞춤 · 한 곳뿐 막음 · 못 읽음·날짜·없는 숫자 경고 · 빌드 막음은 그날 새 호만"


def t_releases():
    """원문(보도자료) 읽기·H PICK 원문 점검(2026-10-22 운영자 '기사 소스가 부족하다' — 정규 11호 55건 중 원문 0건)."""
    import fetch_releases as fr
    from edith import style
    ex = ROOT / "automation" / "examples" / "releases"
    fsc = fr.parse_fsc((ex / "fsc_list.html").read_text(encoding="utf-8"))
    moel = fr.parse_moel((ex / "moel_list.html").read_text(encoding="utf-8"))
    korea = fr.parse_korea((ex / "korea_list.html").read_text(encoding="utf-8"))
    fss = fr.parse_fss((ex / "fss_list.html").read_text(encoding="utf-8"))
    mofe = fr.parse_mofe((ex / "mofe_list.html").read_text(encoding="utf-8"))
    expect(len(fsc) == 3 and fsc[0]["date"] == "2026-10-22" and fsc[0]["url"].startswith("https://www.fsc.go.kr/no010101/")
           and "국민성장펀드" in fsc[0]["title"], f"금융위원회 보도자료 목록을 못 읽는다: {fsc[:1]}")
    expect(len(moel) == 3 and moel[1]["title"].startswith("쿠팡 산업안전") and "news_seq=" in moel[1]["url"], f"고용노동부 목록을 못 읽는다: {moel[:2]}")
    expect(len(korea) == 3 and korea[0]["org"] == "외교부" and korea[0]["lead"], f"정책브리핑 목록(부처·요약)을 못 읽는다: {korea[:1]}")
    expect(len(fss) == 3 and fss[0]["date"] == "2026-10-22" and fss[0]["url"].endswith("view.do?nttId=243282&menuNo=200218")
           and "가짜 체인" in fss[0]["title"], f"금융감독원 목록을 못 읽는다: {fss[:1]}")
    expect(len(mofe) == 3 and mofe[1]["date"] == "2026-10-21" and mofe[1]["url"].endswith("searchNttId1=MOSF_000000000079710")
           and mofe[1]["title"].startswith("아시아·태평양"), f"재정경제부 목록을 못 읽는다: {mofe[:2]}")
    body = fr.read_page((ex / "fsc_view.html").read_text(encoding="utf-8"))
    expect("국민성장펀드" in body and "<" not in body, "금융위원회 보도자료 본문을 글자로 못 읽는다")
    body = fr.read_page((ex / "moel_view.html").read_text(encoding="utf-8"))
    expect("206건 위반" in body and "누리집" not in body and "<" not in body, "고용노동부 보도자료 본문 대신 사이트 메뉴를 읽는다")
    body = fr.read_page((ex / "korea_view.html").read_text(encoding="utf-8"))
    expect(body.startswith("김진아 외교부 2차관") and "글자크기" not in body
           and "https://www.korea.kr/common/download.do?fileId=198575699&tblKey=GMN" in body and ".hwpx" not in body,
           f"정책브리핑 본문(제목·첨부 PDF 주소)을 못 읽는다: {body[:200]}")
    body = fr.read_page((ex / "fss_view.html").read_text(encoding="utf-8"))
    expect(body.startswith("유명 가상자산거래소") and "소비자경보" in body and "<span" not in body, "금융감독원 보도자료 본문을 못 읽는다")
    body = fr.read_page((ex / "mofe_view.html").read_text(encoding="utf-8"))
    expect(body.startswith("(보도설명) 정부는 할당관세") and body.count("첨부 PDF") == 1 and "jsessionid" not in body
           and "https://www.mofe.go.kr/com/cmm/fms/FileDown.do?atchFileId=ATCH_000000000032967&fileSn=2" in body,
           f"재정경제부 보도자료(제목·첨부 PDF 주소)를 못 읽는다: {body[:300]}")
    expect([fr.is_primary(u) for u in ("https://www.fsc.go.kr/no010101/1", "https://www.korea.kr/briefing/x", "https://ecos.bok.or.kr/",
                                       "https://n.news.naver.com/mnews/article/1", "https://evil-go.kr.example.com/",
                                       "https://kind.krx.co.kr/disclosure/x", "https://www.ksd.or.kr/ko/about-ksd/ksd-news/press-release/1",
                                       "https://www.sec.gov/Archives/edgar/data/1", "https://www.kaida.co.kr/ko/statistics/x",
                                       "https://notkrx.co.kr/", "https://sec.gov.example.com/")] == [True, True, True, False, False,
                                                                                                   True, True, True, True, False, False],
           "원문 주소 판정이 틀렸다")
    # 쪽 넘기기·빈 목록·끊긴 응답(Codex 리뷰) — 실제 접속 없이 예시 페이지로
    page = {k: (ex / f"{k}_list.html").read_text(encoding="utf-8") for k in ("fsc", "moel", "fss", "korea")}
    calls = []

    def fake_get(url, tries=4):
        calls.append(url)
        if "fsc.go.kr" in url:
            return page["fsc"]
        if "moel.go.kr" in url:   # 2쪽은 하루 전 글
            return page["moel"].replace("2026.10.22", "2026.10.21") if "pageIndex=2" in url else page["moel"]
        if "fss.or.kr" in url:
            if "pageIndex=2" in url:
                raise OSError("끊김")   # 2쪽에서 끊겨도 1쪽 글은 남는다
            return page["fss"].replace("2026-10-21", "2026-10-22")
        if "mofe.go.kr" in url:
            return "<html>시스템 점검 중</html>"
        return page["korea"]   # 정책브리핑: 계속 같은 날짜 → 쪽 한도
    real_get = fr.get
    fr.get = fake_get
    try:
        found, failed = fr.releases(["2026-10-22"])
    finally:
        fr.get = real_get
    per = lambda host: sum(host in u for u in calls)
    expect((per("fsc.go.kr"), per("moel.go.kr"), per("fss.or.kr"), per("mofe.go.kr"), per("korea.kr")) == (1, 2, 2, 1, 8)
           and any("pageIndex=2" in u and "moel" in u for u in calls), f"쪽 넘기기가 틀렸다: {calls}")
    expect(sorted(failed) == ["금융감독원(2쪽부터 못 읽음)", "재정경제부(목록을 못 알아봄)", "정책브리핑(앞 8쪽까지만)"],
           f"끊김·빈 목록·쪽 한도를 알리지 않는다: {failed}")
    expect(sum(i["org"] == "고용노동부" for i in found) == 3 and sum(i["org"] == "금융감독원" for i in found) == 3
           and all(i["date"] == "2026-10-22" for i in found), "기간 밖 글이 섞였거나 끊기기 전 글을 잃었다")
    import http.client
    import urllib.request

    class _Resp:
        headers = type("H", (), {"get_content_charset": lambda self: "utf-8"})()
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return "본문".encode()
    tries = []

    def flaky(req, timeout=0):
        tries.append(1)
        if len(tries) == 1:
            raise http.client.IncompleteRead(b"")
        return _Resp()
    real_open, real_sleep = urllib.request.urlopen, fr.time.sleep
    urllib.request.urlopen, fr.time.sleep = flaky, (lambda s: None)
    try:
        expect(fr.get("https://www.fsc.go.kr/x") == "본문" and len(tries) == 2, "응답 도중 끊기면 다시 받지 않는다")
    finally:
        urllib.request.urlopen, fr.time.sleep = real_open, real_sleep
    c = json.loads((CONTENT_DIR / "2026-10-22.json").read_text(encoding="utf-8"))
    expect(not style.primary_check(c), "원문 점검이 시작일(10/23) 전 호까지 본다")
    c["date"] = "2026-10-23"
    expect(style.primary_check(c), "H PICK 출처가 모두 기사인데 원문 경고가 없다")
    c["big_issue"]["sources"] = c["big_issue"]["sources"] + [{"name": "금융위원회 보도자료", "url": "https://www.fsc.go.kr/no010101/87977"}]
    expect(not style.primary_check(c), "원문 출처가 있는데도 경고한다")
    # 2026-11-20~ 회사 공식 발표도 원문 — 11/18 'NVIDIA 뉴스룸'이 성과표에서 × 로 셌다. 포털·통신사 주소는 이름이 그래도 원문이 아니다.
    expect(style.is_primary("https://nvidianews.nvidia.com/news/x", "NVIDIA 뉴스룸")
           and style.is_primary("https://www.kakaobank.com/Corp/News/PressRelease/1", "카카오뱅크 보도자료")
           and style.is_primary("https://www.samsung.com/global/ir/", "삼성전자 IR")
           and not style.is_primary("https://nvidianews.nvidia.com/news/x")
           and not style.is_primary("https://n.news.naver.com/mnews/article/001/1", "연합뉴스 보도자료")
           and not style.is_primary("https://www.yna.co.kr/view/AKR1", "연합뉴스 공시")
           and not style.is_primary("https://www.hankyung.com/article/1", "한국경제")
           and not style.is_primary("https://www.chosun.com/1", "조선일보 AIRPORT"), "회사 공식 발표(뉴스룸·IR·보도자료) 원문 판정")
    n18 = json.loads((CONTENT_DIR / "2026-11-18.json").read_text(encoding="utf-8"))
    expect(style.source_quality(n18)["pick_primary"] and not style.primary_check(n18), "11/18 NVIDIA 뉴스룸 H PICK 이 원문으로 세지지 않는다")
    # 2026-11-21~ H PICK 원문이 없으면 빌드가 막는다 — 이유 한 줄(pick_primary_reason)이면 통과(11/19 회고 '이제 ② 할 때').
    from edith.content import ContentError, _strict_checks
    n19 = json.loads((CONTENT_DIR / "2026-11-19.json").read_text(encoding="utf-8"))
    run = lambda d: _strict_checks(d, d.get("items") or [], d.get("briefs") or [], d["date"], "시험")
    run(n19)   # 시작일 전(11/19) 호는 경고만
    n19["date"] = "2026-11-21"
    try:
        run(n19)
        expect(False, "11/21~ H PICK 원문이 없는데 빌드가 막지 않는다")
    except ContentError as e:
        expect("pick_primary_reason" in str(e), f"막음 메시지에 pick_primary_reason 안내가 없다: {e}")
    n19["pick_primary_reason"] = "앤트로픽 공모가 상향은 회사 공식 발표가 없고 외신 보도뿐(anthropic.com/news·SEC EDGAR 찾아봄)"
    run(n19)
    expect(not style.primary_check(n19), "이유 한 줄이 있는데도 원문 경고를 낸다")
    for bad in ("", "  ", "줄\n두 줄", 3):
        n19["pick_primary_reason"] = bad
        try:
            run(n19)
            expect(False, f"pick_primary_reason {bad!r} 을 사유로 받았다")
        except ContentError:
            pass
    # 2026-11-22~ 메인 5가지는 서로 다른 출처 2곳 이상 — 11/20 ⑤ '수능 AI'(지디넷코리아 한 곳)가 빌드를 통과했다(11/20 회고).
    n20 = json.loads((CONTENT_DIR / "2026-11-20.json").read_text(encoding="utf-8"))
    run(n20)   # 시작일 전(11/20) 호는 기록 그대로 통과
    n20["date"] = "2026-11-22"
    n20["pick_primary_reason"] = "시험"
    try:
        run(n20)
        expect(False, "11/22~ 출처 1곳뿐인 메인 소식을 빌드가 막지 않는다")
    except ContentError as e:
        expect("수능" in str(e) and "1곳" in str(e), f"막음 메시지가 어느 소식·몇 곳인지 말하지 않는다: {e}")
    lone = n20["items"][3]
    lone["sources"] = lone["sources"] + [{"name": " 지디넷코리아 ", "url": "https://n.news.naver.com/mnews/article/092/2"}]
    try:
        run(n20)
        expect(False, "같은 매체 기사 두 건을 두 곳으로 셌다")
    except ContentError:
        pass
    lone["sources"][-1] = {"name": "전자신문", "url": "https://n.news.naver.com/mnews/article/030/1"}
    run(n20)   # 다른 매체가 더해지면 통과(주소가 모두 네이버여도 매체 이름으로 센다)
    n20["big_issue"]["sources"] = n20["big_issue"]["sources"][:1]
    try:
        run(n20)
        expect(False, "11/22~ 출처 1곳뿐인 H PICK 을 빌드가 막지 않는다")
    except ContentError as e:
        expect("H PICK" in str(e), f"H PICK 막음 메시지가 틀렸다: {e}")
    # 2026-12-08 — 첨부가 한글(.hwpx) 하나뿐인 보도자료(12/07 H PICK 교육부 'AI 공동구독'은 본문 칸이 비어 원문 × 로 나갔다)
    import zipfile
    hw = ('<div class="view_title"> <h1>대학생 AI 구독</h1></div><div class="view_cont">“전재”</div><div class="article_footer">'
          '<span><a href="/common/download.do?fileId=9&amp;tblKey=GMN">\n<img src="/i.gif" alt="한글파일">[교육부] 대학생 AI.hwpx\n</a></span>')
    body = fr.read_page(hw)
    expect("첨부 HWPX: [교육부] 대학생 AI.hwpx\n    https://www.korea.kr/common/download.do?fileId=9&tblKey=GMN" in body
           and "첨부 PDF" not in body, f"첨부가 .hwpx 뿐인 보도자료의 첨부 주소를 안 준다: {body}")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("Contents/section0.xml", '<hs:sec><hp:p id="1"><hp:run><hp:t>2027년 약 200억 원을 지원</hp:t></hp:run></hp:p>'
                                            '<hp:p><hp:run><hp:t>167개 대학이 &lt;참여&gt; 희망</hp:t><hp:t>, 146교 1.33억 원</hp:t></hp:run></hp:p></hs:sec>')
    doc = fr.hwpx_plain(buf.getvalue())
    expect(doc == "2027년 약 200억 원을 지원\n167개 대학이 <참여> 희망, 146교 1.33억 원", f".hwpx 글을 못 꺼낸다: {doc!r}")
    buf2 = io.BytesIO()
    with zipfile.ZipFile(buf2, "w") as z:   # 문단 안 줄바꿈·탭(글 조각 안·사이) — 숫자가 붙지 않게(PR #251 리뷰)
        z.writestr("Contents/section0.xml", '<hp:p><hp:run><hp:t>200<hp:lineBreak/>167</hp:t><hp:tab width="1"/><hp:t>억</hp:t></hp:run></hp:p>')
    doc2 = fr.hwpx_plain(buf2.getvalue())
    expect(doc2 == "200 167 억", f".hwpx 줄바꿈·탭에서 숫자가 붙는다: {doc2!r}")
    try:
        fr.hwpx_plain(b"<html>error</html>")
        expect(False, "오류 페이지를 .hwpx 로 읽은 것으로 본다")
    except ValueError:
        pass
    import check_sources
    real = (fr.read, check_sources.download)
    try:
        fr.read, check_sources.download = (lambda u: body), (lambda u, timeout=40: buf.getvalue())
        a = check_sources.read_one("https://www.korea.kr/briefing/pressReleaseView.do?newsId=9")
        expect("167개 대학" in a["body"] and check_sources.usable(a), "check_sources 가 첨부 .hwpx 본문을 대조에 못 쓴다")
    finally:
        fr.read, check_sources.download = real
    return f"금융위 {len(fsc)}·고용부 {len(moel)}·금감원 {len(fss)}·재경부 {len(mofe)}·정책브리핑 {len(korea)}건(예시)"


def t_headlines():
    """큰 소식(네이버 섹션 묶음·많이 본 뉴스)·회고의 놓침 비교·성과표 출처 품질(2026-10-23 운영자 '경쟁사와 비교해도 부족함 없이')."""
    import collect_metrics
    import compare_anjang
    import fetch_headlines as fh
    from edith import style
    ex = ROOT / "automation" / "examples" / "headlines"
    sec = fh.parse_section((ex / "section_101.html").read_text(encoding="utf-8"), "경제")
    expect(len(sec) == 10 and max(c["count"] for c in sec) == 129 and sec[0]["count"] == 21 and sec[0]["press"] == "KBS" and sec[0]["url"].startswith("https://n.news.naver.com/")
           and sec[0]["cluster"].startswith("https://news.naver.com/cluster/"), f"섹션 헤드라인 묶음(숨은 뒤 절반 포함)을 못 읽는다: {sec[:1]}")
    ranked = fh.parse_ranking((ex / "ranking.html").read_text(encoding="utf-8"))
    expect(len(ranked) == 30 and "JTBC" not in {r["press"] for r in ranked}, "많이 본 뉴스를 경제·IT 매체로 거르지 못한다")
    groups = fh.popular_groups(ranked)
    expect(groups[0]["title"].startswith("[속보]AI 투자 불안에 나스닥") and len(groups[0]["presses"]) == 3,
           f"여러 매체에 함께 오른 소식이 맨 위가 아니다: {groups[:1]}")
    clu = fh.parse_cluster((ex / "cluster.html").read_text(encoding="utf-8"))
    expect(len(clu) == 5 and clu[0]["press"] == "뉴시스" and clu[0]["press"] in fh.WIRE, f"기사 묶음(언론사별)을 못 읽는다: {clu[:1]}")
    expect((ROOT / "automation" / "headlines").is_dir(), "automation/headlines/ 가 없다 — 제작 5단계 git add 가 실패한다")
    c = json.loads((CONTENT_DIR / "2026-10-22.json").read_text(encoding="utf-8"))
    snap = {"clusters": [{"section": "경제", "count": 40, "title": c["items"][0]["title"], "lede": "", "url": "u1"},
                         {"section": "사회", "count": 90, "title": "역삼동 방화범 살인미수 적용 검토", "lede": "", "url": "u2"},
                         {"section": "IT", "count": 5, "title": "작은 소식", "lede": "", "url": "u3"}],
            "popular": [{"title": "나스닥 급락 반도체주 투매", "url": "u4", "presses": ["이데일리 1위", "조선비즈 4위"]},
                        {"title": "한 곳만", "url": "u5", "presses": ["매일경제 1위"]},
                        {"title": "역삼동 방화범 살인미수 적용", "url": "u6", "presses": ["머니투데이 1위", "이데일리 2위"]}]}
    clusters, popular, other = compare_anjang.compare_big(snap, c)
    expect([w is not None for _, w in clusters] == [True] and [w for _, w in popular] == [None]
           and [x["section"] for x, _ in other] == ["사회"],
           f"큰 소식 놓침 판정(20건 미만·한 곳만·묶음과 같은 소식은 빼고, 사회·세계는 점수 밖 참고로): {clusters} {popular} {other}")
    q = style.source_quality(c)
    expect(q == {"main": 5, "primary": 0, "pick_primary": False, "outlets": 10, "wire": 20, "solo": 0}, f"출처 품질 계산: {q}")
    c2 = json.loads(json.dumps(c))
    c2["big_issue"]["sources"] = [{"name": "금융위원회 보도자료", "url": "https://www.fsc.go.kr/no010101/1"}]
    q2 = style.source_quality(c2)
    expect(q2["primary"] == 1 and q2["pick_primary"] and q2["solo"] == 1, f"원문·한 곳뿐 판정: {q2}")
    lines = "\n".join(collect_metrics.source_lines([("2026-10-22", {"src": q, "big": [3, 5, False]}), ("2026-10-20", {"src": q2, "big": [4, 4, True]})]))
    expect("| 2026-10-22 | 0/5 | × | 10 | 20% | 0 | 3/5 |" in lines and "4/4(일부 못 읽음)" in lines
           and "H PICK 원문 **1/2**" in lines and "큰 소식 다룸 3/5" in lines,
           f"성과표 출처 품질 칸: {lines}")
    expect("src" not in collect_metrics.issue_facts("2026-10-21"), "예비 호까지 출처 품질을 잰다")
    kinds = {d: collect_metrics.issue_facts(d)["cover"] for d in ("2026-11-10", "2026-11-15", "2026-11-16")}
    expect(kinds == {"2026-11-10": "사진", "2026-11-15": "그림(AI)", "2026-11-16": "핵심어"},
           f"성과표 표지 칸이 실사·AI 그림·핵심어를 나누지 못한다: {kinds}")
    late = {**c, "date": "2999-01-01"}
    expect(not style.headlines_check(c) and not style.headlines_check({**c, "date": "2026-10-24"})
           and style.headlines_check(late) and "fetch_headlines.py --save" in style.headlines_check(late)[0],
           "큰 소식 기록이 없을 때 빌드가 알리지 않는다(시작 전·기록 있는 날은 조용히)")
    return f"묶음 {len(sec)}·많이 본 {len(ranked)}건→{len(groups)}묶음·기사 묶음 {len(clu)}건"


def t_agents_doc():
    """AGENTS.md(자비스·Codex 등 GPT 에이전트 인수인계, 2026-10-25)가 가리키는 파일·워크플로가 실제로 있는지 — 이름이 바뀌면 여기서 걸린다."""
    import re as _re
    text = (ROOT / "AGENTS.md").read_text(encoding="utf-8")
    paths = {m for m in _re.findall(r"`((?:automation|content|instagram)/[^`{}*\s]+)`", text) if not m.endswith("/")}
    flows = set(_re.findall(r"`([a-z-]+\.yml)`", text))
    missing = sorted(x for x in paths if not (ROOT / x).exists()) + sorted(f for f in flows if not (ROOT / ".github" / "workflows" / f).exists())
    expect(paths and flows and not missing, f"AGENTS.md 가 없는 파일·워크플로를 가리킨다: {missing}")
    return f"파일 {len(paths)}개·워크플로 {len(flows)}개"


def t_api_fallback():
    """Claude API 크레딧 대체 제작(claude-api-produce.yml, 2026-12-23 운영자 '네 가지 모두 진행') — 시작 판단·넘겨받기·묶음 풀기·비용 기록·사진 선반·워크플로 권한."""
    import tarfile
    import api_usage
    import build_issue
    import codex_fallback as cf
    import photo_shelf
    st = {**cf.API_DEFAULT}
    d = "2026-12-28"
    at = lambda h, m: now_kst().replace(year=2026, month=12, day=28, hour=h, minute=m)   # noqa: E731
    go = lambda h, m, who=(), issue=False, ready=True, day=d, force=False: cf.api_decision(day, at(h, m), issue, set(who), ready, st, force)[0]   # noqa: E731
    expect(go(7, 18) and not go(7, 17), "07:18 부터 — 표시도 호도 없으면 시작해야 한다")
    expect(not go(7, 40, ["claude"]) and go(8, 5, ["claude"]), "Claude 표시가 있으면 08:05 까지 기다렸다 넘겨받아야 한다(11/13 만들다 멈춤)")
    expect(not go(9, 30) and not go(7, 30, issue=True) and not go(7, 30, ["api"]) and not go(7, 30, ["codex"]) and not go(7, 30, ready=False)
           and not go(7, 30, day="2026-12-24"), "늦은 시각·이미 나온 호·맡은 쪽·로그인 없음·시작 날짜 전인데 시작한다")
    expect(go(11, 0, ["api"], force=True) and not go(11, 0, issue=True, force=True), "사람이 부른 실행(force)은 시각·표시와 상관없이, 오늘 호가 있으면 하지 않는다")
    expect(not cf.produce_decision("2026-12-28", at(7, 26), False, {"api"}, True)[0], "API 가 맡았는데 Codex 도 만든다")
    tmp = Path(tempfile.mkdtemp())
    try:
        src = tmp / "src"
        for name in (f"content/{d}.json", f"{d}.html", f"instagram/{d}/ig/01.jpg", "automation/build_issue.py", ".github/workflows/x.yml"):
            (src / name).parent.mkdir(parents=True, exist_ok=True)
            (src / name).write_text("{}", encoding="utf-8")
        (src / "manifest.json").symlink_to("/etc/passwd")
        with tarfile.open(tmp / "a.tar.gz", "w:gz") as t:
            for f in sorted(src.rglob("*")):
                if f.is_file() or f.is_symlink():
                    t.add(f, arcname=str(f.relative_to(src)))
            t.add(src / f"{d}.html", arcname=f"instagram/{d}/../../evil.html")
        got, bad = cf.unpack(tmp / "a.tar.gz", d, root=tmp / "out")
        expect(sorted(got) == [f"{d}.html", f"content/{d}.json", f"instagram/{d}/ig/01.jpg"] and len(bad) == 4 and not (tmp / "out" / "manifest.json").exists(),
               f"묶음에서 산출물만 풀지 않는다: {got} / {bad}")
        run = [{"type": "system"}, {"type": "result", "subtype": "error_max_budget_usd", "is_error": True, "total_cost_usd": 9.98, "num_turns": 88, "usage": {"output_tokens": 5}}]
        (tmp / "run.json").write_text(json.dumps(run), encoding="utf-8")
        saved, api_usage.LOG_DIR = api_usage.LOG_DIR, tmp / "log"
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                api_usage.main(["extract", "--task", "produce", "--date", d, "--file", str(tmp / "run.json"), "--out", str(tmp / "u.json"), "--report", str(tmp / "r.md")])
                api_usage.main(["record", "--line", str(tmp / "u.json")])
                low, enough = api_usage.main(["guard", "--need", "195"]), api_usage.main(["guard", "--need", "10"])
            expect(api_usage.spent() == 9.98 and low == 3 and enough == 0 and "끝까지 못 감" in (tmp / "r.md").read_text(encoding="utf-8"), "비용 기록·남은 크레딧 확인이 틀렸다")
        finally:
            api_usage.LOG_DIR = saved
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    # 사진 선반 — 파일·크기·출처가 빌드 검사를 통과하고, 마케터 갈래마다 고를 것이 있다
    shelf = photo_shelf.shelf()
    for p, m in shelf.items():
        expect((ROOT / p).exists() and not build_issue._photo_too_small(p, "2026-12-28") and ("Higgsfield" in m["credit"] or "AI 생성" in m["credit"]) and m["tags"] and m["scene"],
               f"사진 선반 {p}: 파일·크기·출처·주제어 중 빠진 것이 있다")
    for q in ("광고 캠페인", "플랫폼 앱 유튜브", "이커머스 배송", "AI 챗GPT", "소비 트렌드 매장", "마케터 채용"):
        expect(photo_shelf.pick(q, "2027-01-20", 1)[0]["score"] >= 2, f"사진 선반에 '{q}'에 맞는 사진이 없다")
    six = photo_shelf.pick("광고 플랫폼 커머스 AI 소비", "2026-12-28", 6)
    expect(len({c["photo"] for c in six}) == 6, "선반에서 서로 다른 여섯 장을 못 고른다")
    wf = (ROOT / ".github" / "workflows" / "claude-api-produce.yml").read_text(encoding="utf-8")
    make = wf[wf.index("\n  make:"):wf.index("\n  publish:")]
    expect("contents: read" in make and "contents: write" not in make and "persist-credentials: false" in make and "--max-budget-usd" in make and "SMTP" not in make,
           "모델이 도는 작업에 올리기 권한·메일 비밀값이 있거나 금액 상한이 없다")
    expect("unpack --date" in wf and "build_issue.py" in wf[wf.index("\n  publish:"):] and "API_READY" in (ROOT / ".github" / "workflows" / "alerts.yml").read_text(encoding="utf-8"),
           "올리는 작업이 산출물만 풀어 다시 빌드하지 않거나, 발행 점검이 대체 제작을 부르지 못한다")
    pr = (AUTOMATION / "api_prompts" / "produce.md").read_text(encoding="utf-8")
    rb = (AUTOMATION / "RUNBOOK.md").read_text(encoding="utf-8")
    expect("photo_shelf.py" in pr and "check_sources.py" in pr and all(x in rb for x in ("## ★ 꼭 지킬 10개", "### 1-3. ", "## 2. ", "### 에디터 H 노트", "### 카드뉴스", "### 사진 7장", "## 0. 준비", "채널 방향")),
           "대체 제작 지시문이 가리키는 RUNBOOK 절 이름이 바뀌었다 — automation/api_prompts/produce.md 2단계를 같이 고치세요")
    return f"07:18 시작·08:05 넘겨받기·09:30 끝 · 산출물만 풀기 · 비용 기록 · 사진 선반 {len(shelf)}장"


def t_routine_switch():
    """매일 하는 일은 제작·점검만(2026-12-23 운영자 '네 가지 모두 진행') — 회고·개선은 주 1회, 저녁 카드는 쉼. 스위치·지시 파일·저녁 유형이 맞물리나."""
    import datetime as dt
    import evening_test_log as etl
    import routine_on as ro
    cfg = {"routines": {"daily_until": {"retro": "2026-12-22"}}}
    expect(ro.paused("retro", "2026-12-23", cfg) and not ro.paused("retro", "2026-12-22", cfg), "쉬는 날짜 경계가 틀렸다")
    expect(not ro.paused("improve", "2026-12-23", cfg) and not ro.paused("retro", "2026-12-23", {}), "스위치가 없는데 쉰다")
    for name in ("retro", "improve", "evening"):
        with contextlib.redirect_stdout(io.StringIO()):
            expect(ro.main([name, "--date", "2026-12-23"]) == 3 and ro.main([name, "--date", "2026-12-22"]) == 0, f"{name}: 12/23 부터 쉬지 않는다")
    for f, name in (("retro.md", "retro"), ("improve.md", "improve"), ("evening_pick.md", "evening")):
        head = (ROOT / "automation" / "routines" / f).read_text(encoding="utf-8")[:900]
        expect(f"routine_on.py {name}" in head and "⏸ 2026-12-23~" in head, f"{f} 맨 위에 '쉼' 안내가 없다")
    expect(etl.type_of(dt.date(2026, 12, 19)) == "list" and etl.type_of(dt.date(2026, 12, 24)) == "-", "저녁 유형이 쉬는 날에도 나온다")
    wk = (ROOT / "automation" / "routines" / "weekly.md").read_text(encoding="utf-8")
    expect("Weekly review {일요일 날짜}" in wk and "시스템 개선 요청" in wk and "scoreboard.py update" in wk, "주간 루틴이 회고·고치기·점수판을 하지 않는다")
    return "12/23~ 회고·개선·저녁 쉼, 주간 루틴이 이어받음"


def t_codex_fallback():
    """Claude 가 멈춘 날 Codex 자동 대체(codex-fallback.yml, 2026-10-25): 시작 판단·표시·회고 판단·허용 경로·워크플로 연결."""
    import codex_fallback as cf
    from edith.common import now_kst
    t = now_kst().replace(year=2026, month=10, day=26, hour=7, minute=26, second=0, microsecond=0)
    d = "2026-10-26"
    expect(cf.produce_decision(d, t, False, set(), True)[0], "07:25 뒤 표시·오늘 호 없으면 Codex 가 시작해야 한다")
    for args, why in [((d, t, False, {"claude"}, True), "Claude 표시"), ((d, t, False, {"codex"}, True), "Codex 표시"),
                      ((d, t, True, set(), True), "오늘 호 있음"), ((d, t, False, set(), False), "키 없음"),
                      ((d, t.replace(minute=56), False, set(), True), "07:55 뒤"),
                      ((d, t.replace(minute=10), False, set(), True), "07:25 전")]:
        expect(not cf.produce_decision(*args)[0], f"{why}인데 Codex 가 시작한다")
    ls = "a\trefs/heads/run-claim/2026-10-26-claude\nb\trefs/heads/run-claim/2026-10-25-codex\nc\trefs/heads/main\n"
    expect(cf.parse_claims(ls, d) == {"claude"} and cf.parse_claims(ls, "2026-10-25") == {"codex"}, "표시 가지를 날짜별로 못 읽는다")
    expect(cf.retro_target(t.replace(hour=3)) == ("2026-10-25", True) and cf.retro_target(t.replace(hour=22, minute=10)) == (d, False)
           and cf.retro_target(t.replace(hour=23, minute=40)) == (d, True), "회고 날짜·기다림 판단이 틀렸다")
    expect(cf.retro_done(d, f"Collect metrics\nEditor retrospective {d} (Codex 대체 회고)\n") and not cf.retro_done(d, "Editor retrospective 2026-10-25\n"),
           "회고 커밋 판단이 틀렸다")
    pats = [x.format(d=d) for x in cf.PRODUCE_PATHS]
    expect(all(cf.allowed(x, pats) for x in (f"{d}.html", f"content/{d}.json", f"instagram/{d}/01.png", "manifest.json", "assets/photos/x.jpg",
                                             f"content/weekly/{d}.json", f"instagram/{d}-weekly/01.png"))
           and not any(cf.allowed(x, pats) for x in ("automation/build_issue.py", "content/2026-10-25.json", ".github/workflows/x.yml")),
           "Codex 가 남길 수 있는 경로 판단이 틀렸다")
    # 되돌리기: 스테이징한 변경까지 HEAD 로, 허용 밖 새 파일은 인덱스·디스크에서(Codex 리뷰) — 임시 저장소에서
    import subprocess
    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        tdir = Path(tmp)
        run = lambda *a: subprocess.run(["git", "-C", tmp, *a], capture_output=True, text=True, check=True)   # noqa: E731
        run("init", "-q")
        run("config", "user.email", "t@t"), run("config", "user.name", "t")
        (tdir / "code.py").write_text("ok\n")
        (tdir / "content").mkdir()
        run("add", "."), run("commit", "-q", "-m", "base")
        (tdir / "code.py").write_text("bad\n")
        (tdir / "evil.py").write_text("x\n")
        (tdir / "content" / "2026-10-26.json").write_text("{}\n")
        run("add", "code.py", "evil.py")
        real_root = cf.ROOT
        cf.ROOT = tdir
        try:
            bad = cf.restore(["content/*"])
        finally:
            cf.ROOT = real_root
        status = run("status", "--porcelain", "--untracked-files=all").stdout
        expect(sorted(bad) == ["code.py", "evil.py"] and (tdir / "code.py").read_text() == "ok\n" and not (tdir / "evil.py").exists()
               and status.strip() == "?? content/2026-10-26.json", f"허용 밖 변경(스테이징 포함)을 되돌리지 못한다: {bad} / {status!r}")
    wf = (ROOT / ".github" / "workflows" / "codex-fallback.yml").read_text(encoding="utf-8")
    expect("openai/codex-action@v1" in wf and wf.count("persist-credentials: false") == 2 and "secrets.OPENAI_API_KEY != ''" in wf
           and "restore --produce" in wf and "alert.py codex" in wf and wf.count("git reset -q") == 2 and "collect-metrics.yml" in wf
           and wf.index("wait_until_send.py schedule") < wf.index("gh workflow run send-newsletter.yml")
           and 'git add "content/weekly/$DATE.json"' in wf and "git diff --quiet HEAD --" in wf
           and not any("Codex" in ln for ln in wf.splitlines() if "git commit -m" in ln), "codex-fallback.yml 의 안전장치(토큰 없이·키 확인·되돌림·인덱스 비우기·성과표·커밋에 AI 이름 없음)가 빠졌다")
    expect("codex_fallback.py wait-codex" in (ROOT / ".github" / "workflows" / "rewind.yml").read_text(encoding="utf-8"),
           "예비 호가 Codex 제작을 기다리지 않는다")
    rb = (ROOT / "automation" / "RUNBOOK.md").read_text(encoding="utf-8")
    expect("codex_fallback.py claim claude" in rb and "origin/main:{날짜}.html" in rb, "RUNBOOK 에 제작 시작 표시·푸시 전 확인이 없다")
    # 2026-12-02 — Claude 제작 세션이 둘 뜨면 늦게 뜬 쪽은 claim 에서 3 으로 멈춘다(--again 이면 이어서)
    import sys as _sys
    saved = (cf.claims, cf.claim, _sys.argv)
    calls = []
    try:
        cf.claims = lambda date, remote="origin": {"claude"}
        cf.claim = lambda who, date, remote="origin": (calls.append(who), (True, ""))[1]
        with contextlib.redirect_stdout(io.StringIO()):
            _sys.argv = ["codex_fallback.py", "claim", "claude", "--date", "2026-12-02"]
            dup = cf.main()
            _sys.argv = ["codex_fallback.py", "claim", "claude", "--date", "2026-12-02", "--again"]
            again = cf.main()
    finally:
        cf.claims, cf.claim, _sys.argv = saved
    expect(dup == 3 and again == 0 and calls == ["claude"], f"두 번째 Claude 제작 세션을 막지 못한다(종료 {dup}, --again {again}, 표시 {calls})")
    expect("종료 코드 3 이면 제작하지 않는다" in (ROOT / "automation" / "routines" / "produce.md").read_text(encoding="utf-8"),
           "produce.md 에 claim 종료 코드 3 처리(중복 제작 세션 멈춤)가 없다")
    return "시작 판단 7가지·표시·회고·허용 경로·워크플로 연결·중복 Claude 제작 막기"


def t_evening_cards():
    """2026-12-03~ 저녁 게시('지금 뜨는 것'·'놓치면 안 될 것') — 견본 원고 검사 통과·카드 HTML·캡션, 출처 1곳·저장 권유는 막는다."""
    import evening_cards as ec
    d = json.loads((ROOT / "automation" / "examples" / "evening.json").read_text(encoding="utf-8"))
    expect(ec.check(d) == [], f"견본 원고가 검사에 걸린다: {ec.check(d)}")
    page = ec.build_html(d)
    expect(page.count('class="card v5"') == 3 and "지금 뜨는 것" in page and "팔로우하고 아침 10가지 받기" in page and "mascot" not in page,
           "카드 3장·머리줄 이름·팔로우 버튼이 없거나 캐릭터가 들어갔다")
    cap, first, alt = ec.texts(d)
    expect("저장" not in cap and "#EDITH" in cap and "http" not in first and "연합뉴스" in first and len(alt) == 3, "캡션·첫 댓글(매체 이름만, 주소 없이 — 12/03)·대체 텍스트가 이상하다")
    one = json.loads(json.dumps(d))
    one["sources"] = one["sources"][:1]
    expect(any("2곳" in x for x in ec.check(one)), "출처 한 곳뿐인데 막지 않는다")
    must = json.loads(json.dumps(d))
    must["kind"] = "mustknow"
    must["caption"]["body"] += " 저장해 두세요"
    expect("놓치면 안 될 것" in ec.build_html(must) and any("저장" in x for x in ec.check(must)), "'놓치면 안 될 것' 머리줄 또는 저장 권유 막기가 없다")
    expect(ec.STORY_FRAME.startswith("story/s") and "pad=1080:1920" in (ROOT / "automation" / "evening_cards.py").read_text(encoding="utf-8"),
           "스토리용 세로 화면(9:16)을 만들지 않는다 — 3:4 카드를 스토리에 올리면 좌우가 잘린다(12/02)")
    routine = (ROOT / "automation" / "routines" / "evening_pick.md").read_text(encoding="utf-8")
    expect("evening_cards.py" in routine and "only]=carousel" in routine and "금요일" in routine, "저녁 루틴 지시 파일이 도구·게시·쉬는 날을 말하지 않는다")
    return "견본 통과·카드 3장·출처 2곳·저장 권유 막기·놓치면 안 될 것 머리줄"


def t_subject_emoji():
    """2026-12-05~ 메일 제목 앞 이모지(운영자 12/04 '눈에 좀 띄게') — 그 호 emoji 하나, 지난 호는 그대로, 스팸 같은 것은 ☕."""
    import send_newsletter as sn
    cfg = {"email": {"subject_prefix": "[EDIT H]"}}
    old = sn.subject_line({"date": "2026-12-04", "emoji": "🔒", "title": "제목"}, cfg)
    new = sn.subject_line({"date": "2026-12-05", "emoji": "🔒", "title": "제목"}, cfg)
    bad = sn.subject_line({"date": "2026-12-05", "emoji": "🔥", "title": "제목"}, cfg)
    none = sn.subject_line({"date": "2026-12-05", "title": "제목"}, cfg)
    expect(old == "[EDIT H] 제목", f"12/04 호 제목이 바뀌었다: {old}")
    expect(new == "🔒 [EDIT H] 제목", f"12/05~ 제목 앞에 이모지가 없다: {new}")
    expect(bad == "☕ [EDIT H] 제목" and none == "☕ [EDIT H] 제목", f"막는 이모지·빈 이모지가 ☕ 로 안 바뀐다: {bad} / {none}")
    return "12/05~ '🔒 [EDIT H] 제목' · 12/04 그대로 · 🔥·빈칸 → ☕"


def t_weekly_recap():
    """2026-12-06~ 토요일 WEEKLY EDIT(운영자 '주간은 그냥 이대로') — 견본 통과·피드 2장+스토리·캡션, 5개 아님·없는 그림·긴 제목·없는 호는 막음."""
    import copy, tempfile
    import weekly_recap as wr
    d = json.loads((AUTOMATION / "examples" / "recap.json").read_text(encoding="utf-8"))
    expect(not wr.check(d), f"견본이 검사에 걸린다: {wr.check(d)}")
    bad = copy.deepcopy(d); bad["rows"] = bad["rows"][:4]; bad["rows"][0]["photo"] = "assets/photos/없음.jpg"
    bad["rows"][1]["title"] = "가" * 30; bad["rows"][2]["issue"] = "2099-01-01"; bad["rows"][3]["sub"] = "값이 — 또 올랐다"
    probs = " / ".join(wr.check(bad))
    for w in ("5개", "그림이 없어요", "20자", "호(content)가 없어요", "줄표"):
        expect(w in probs, f"WEEKLY EDIT 검사가 '{w}' 를 못 잡는다: {probs}")
    with tempfile.TemporaryDirectory() as tmp:
        out, _ = wr.build(d, Path(tmp))
        key = f"{d['date']}-recap"
        for f in (f"ig/01_edit_h_{key}.jpg", f"ig/02_edit_h_{key}.jpg", "story/s1_cover.jpg", "caption.txt", "first_comment.txt", "alt_text.json"):
            expect((out / f).is_file(), f"WEEKLY EDIT 결과에 {f} 가 없다")
        cap = (out / "caption.txt").read_text(encoding="utf-8")
        expect("1. " in cap and "5. " in cap and "프로필 링크" in cap and "weekly" not in key, "WEEKLY EDIT 캡션·키가 이상하다")
        expect("—" not in cap and "이미지 = AI 생성" not in cap, "주간 캡션에 긴 줄표나 'AI 생성' 표시가 남았다")
    # 2026-12-23 운영자 '위클리와 메일 고치기' — 흰 바탕 '사진과 글', 영어 머리말·번호·AI 표시 없음
    pages = wr._list_page(d, 1440) + wr._list_page(d, 1920, story=True) + wr._cta_page(d)
    for w in ("WEEKLY", "이미지 = AI 생성", "MARKET", "쉬어", "못한 날"):
        expect(w not in pages, f"주간 카드에 옛 디자인의 '{w}' 가 남았다")
    return "견본 통과 · 피드 2장+스토리 · 5개·그림·20자·호·말투 검사"


def t_mail_font():
    """2026-12-08~ 모든 메일이 Pretendard(운영자 12/07 '꼭 유지해 줘야 한다') — 정규 호·예비 호 모두 link·@import·글꼴 이름, 발송 직전 본문에도 남고, 12/07 호(기록)는 그대로."""
    import copy
    import send_newsletter as sn
    from edith import content as content_mod, newsletter
    base = copy.deepcopy(content_mod.load("2026-12-07"))
    base["send_time_kst"] = "08:00"
    old = newsletter.render(base, "https://example.org", 8)
    expect("pretendardvariable" not in old, "12/07 호(기록)에 글꼴 줄이 섞였다")
    for rewind in (False, True):
        d = copy.deepcopy(base)
        d["date"] = "2026-12-08"
        if rewind:
            d["rewind"] = True
        h = newsletter.render(d, "https://example.org", 8)
        head = h.split("</head>")[0]
        kind = "예비 호" if rewind else "정규 호"
        expect(newsletter.PRETENDARD_CSS in head and f'@import url("{newsletter.PRETENDARD_CSS}")' in head, f"12/08 {kind}가 Pretendard 를 불러오지 않는다")
        expect(newsletter.F not in h and "Pretendard Variable" in h, f"12/08 {kind}에 웹 글꼴 이름이 아닌 글꼴 줄이 남았다")
        body = sn.build_message({"date": "2026-12-08", "title": "t", "emoji": "☕", "filename": "x.html"}, h, "a@example.com",
                                {"site_url": "https://example.org", "email": {"subject_prefix": "[EDIT H]", "from_name": "EDIT H"}},
                                "s@example.com").get_body(preferencelist=("html",)).get_content()
        expect(newsletter.PRETENDARD_CSS in body, f"발송 직전 {kind} 메일 본문에서 글꼴 줄이 빠졌다")
    sep_old = '<span style="color:#C4C4C4;"> &nbsp;|&nbsp; </span>'
    d = copy.deepcopy(base)
    d["date"] = "2026-12-08"
    h8 = newsletter.render(d, "https://example.org", 8)
    d["date"] = "2026-12-09"
    h9 = newsletter.render(d, "https://example.org", 8)
    expect(sep_old in h8, "12/08 호(기록)의 맨 아래 '|' 가 바뀌었다")
    expect(sep_old not in h9 and f'<span style="font-family:{newsletter.F_E2};color:#C4C4C4;">' in h9, "12/09 호 맨 아래 '|' 에 Pretendard 가 없다")
    return "12/08~ 정규·예비 호 모두 Pretendard(link·@import·이름) · 발송 직전 유지 · 12/07 그대로 · 12/09~ '|' 까지"


def t_mail_e():
    """2026-12-07~ 메일 양식 E(에디토리얼 — 운영자 12/05 '그냥 B안으로') — 흰 바탕·선·글자, 카드 없음. 12/06 호까지는 양식 B 그대로."""
    import copy
    from edith import content as content_mod, newsletter
    d = copy.deepcopy(content_mod.load("2026-12-05"))
    d["send_time_kst"] = "08:00"
    d["date"] = "2026-12-06"
    b = newsletter.render(d, "https://example.org", 8)
    d["date"] = "2026-12-07"
    e = newsletter.render(d, "https://example.org", 8)
    expect("머리(양식 B)" in b and "머리(양식 E)" not in b, "12/06 호가 양식 B 가 아니다")
    expect("머리(양식 E)" in e and "( 01 ) H PICK" in e and "( 오늘의 10가지 )" in e and "border-radius:18px" not in e,
           "12/07 메일이 양식 E(선·글자, 카드 없음)로 나오지 않는다")
    expect(f'bgcolor="{newsletter.E_BG}"' in e and '[style*="background:#FAF9F6"]' in e, "양식 E 바탕·다크모드 색이 빠졌다")
    expect(f"background:{newsletter.HL};" not in e and f"background-color:{newsletter.HL};" not in e, "양식 E 에 형광펜·연주황 버튼이 남았다(다크모드에서 글자가 묻힘)")
    expect('[style*="background:#FAF9F6"]' not in b, "양식 E 다크 색이 12/06 호(B)에 섞였다")
    d["date"] = "2026-12-08"
    e2 = newsletter.render(d, "https://example.org", 8)
    expect("text-size-adjust:100%" in e2 and "text-size-adjust" not in e, "12/08~ 글자 크기 고정(네이버 앱에서 일부 글자만 커짐)이 없거나 12/07 호에 섞였다")
    expect("border-left:4px solid #FF5233" in e2 and 'width:4px;background:#FF5233' not in e2 and 'style="border-top:1px solid #0D0C0A' not in e2.split("</style>")[1],
           "12/08~ 네이버 다크모드 대비(결론 앞 주황 줄 = 테두리, 꼭지 줄 = 중간 회색)가 빠졌다")
    expect('width:4px;background:#FF5233' in e, "12/07 호(기록)의 결론 줄이 바뀌었다")
    import re as _re
    expect("pretendardvariable-dynamic-subset" in e2 and "Pretendard Variable" in e2 and "pretendardvariable" not in e,
           "12/08~ 메일이 Pretendard 를 불러오지 않는다(운영자 12/07 '프리텐다드가 아닌 것 같아')")
    expect('table role="presentation" width="600"' in e2 and "letter-spacing:-0.4px" not in e2,
           "12/08~ 메일 폭은 600px(운영자 12/07 '왼쪽이 낫다')이어야 하고 좁은 자간은 빠져야 한다")
    return "12/07~ 에디토리얼(선·글자) · 다크 색 · 12/08~ 글자 크기 고정·네이버 다크 대비 · 12/06 까지 양식 B"


def t_mail_b():
    """2026-12-04~ 메일 양식 B(다크 머리 + 카드, 운영자 12/03 '3번이 좋다') — 형식 3 정규 호만, 지난 호(12/03)는 예전 양식 그대로."""
    import copy
    from edith import content as content_mod, newsletter
    d = copy.deepcopy(content_mod.load("2026-12-03"))
    d["send_time_kst"] = "08:00"
    old = newsletter.render(d, "https://example.org", 8)
    d["date"] = "2026-12-04"
    new = newsletter.render(d, "https://example.org", 8)
    expect("TODAY'S 10" not in old and "에디터 H 노트" in old, "지난 호(12/03) 메일이 새 양식으로 바뀌었다")
    expect("TODAY'S 10" in new and newsletter.B_DARK in new and "border-radius:18px" in new and "에디터 H 노트" not in new,
           "12/04 메일이 양식 B(검정 머리·오늘의 10가지·카드)로 나오지 않는다")
    expect(f"background-color:{newsletter.HL};" not in new.split("<!-- 머리(양식 B) -->")[1].split("오늘 레터, 어땠어요?")[0],
           "양식 B 카드 안에 형광펜이 남았다")
    # 12/05~ 아래쪽 정리(운영자 12/04 '하단은 좀 정리가 안 되었어'): 구분선 없음 · 갈색 버튼 없음 · 평가도 흰 카드 안 — 12/04 는 그대로
    d["date"] = "2026-12-05"
    tidy = newsletter.render(d, "https://example.org", 8)
    tail = tidy.split("<!-- 머리(양식 B) -->")[1]
    expect(newsletter._DIVIDER_RE.search(tail) is None, "12/05~ 양식 B 아래쪽에 구분선 줄이 남았다")
    expect("\u2060·\u2060" not in tidy, "12/05~ 출처 줄이 줄바꿈 없는 한 덩어리다(12/04 호 H PICK 이 폰에서 옆으로 15px 넘침)")
    expect(f'bgcolor="{newsletter.CHIP_FG}"' not in tail and f"border:1.5px solid {newsletter.CHIP_FG}" not in tail,
           "12/05~ 양식 B 아래 버튼이 아직 갈색이다")
    expect(newsletter._DIVIDER_RE.search(new) is not None or f'bgcolor="{newsletter.CHIP_FG}"' in new, "12/04 호(기록) 아래쪽이 바뀌었다")
    # 다크모드 자동 맞춤(12/05 호~ — 운영자 12/04): 켜면 'light dark' + prefers-color-scheme, 끄면 예전 그대로 'light only'
    expect("prefers-color-scheme" not in tidy or newsletter.NL_DARK_FROM <= "2026-12-05", "다크모드가 적용 날짜 전에 켜졌다")
    keep = newsletter.NL_DARK_FROM
    newsletter.NL_DARK_FROM = "2026-12-05"
    try:
        dark = newsletter.render(d, "https://example.org", 8)
    finally:
        newsletter.NL_DARK_FROM = keep
    expect('content="light dark"' in dark and "prefers-color-scheme: dark" in dark and f'[style*="background:#FFFFFF"]' in dark,
           "다크모드를 켜도 어두운 화면 색이 안 들어간다")
    expect('content="light only"' in new, "12/04 호(기록)의 밝은 화면 고정이 바뀌었다")
    return "12/04~ 검정 머리·10가지·흰 카드 · 12/05~ 아래쪽 정리 · 다크모드 12/05~ · 12/03·12/04 그대로"


def t_poll_paused():
    """월요일 투표는 2026-10-19 부터 쉰다(세 번 모두 참여 0명) — poll_due 를 내지 않고, 원고의 poll 은 빌드가 막는다."""
    import check_today
    from edith import content
    cfg = load_config()
    expect(cfg["poll"].get("paused_from") == "2026-10-19", "config.poll.paused_from 이 없다")
    due, _ = check_today.poll_status(parse_date("2026-10-19"), "월", cfg)
    expect(not due, "10/19(월) 에 투표를 내라고 한다")
    due, _ = check_today.poll_status(parse_date("2026-10-12"), "월", {"poll": {"min_votes": 5}})
    expect(due, "쉬기 전(스위치 없음) 월요일에 투표를 안 낸다")
    c = json.loads((CONTENT_DIR / "2026-10-12.json").read_text(encoding="utf-8"))
    expect(c.get("poll"), "10/12 원고에 poll 이 없다(점검 전제)")
    content.prepare(json.loads(json.dumps(c)), "2026-10-12")   # 지난 호는 그대로 통과
    x = {**json.loads(json.dumps(c)), "date": "2026-10-19", "briefs_short_reason": "점검용"}
    try:
        content.prepare(x, "2026-10-19")
        expect(False, "10/19 원고의 poll 을 막지 않았다")
    except content.ContentError as e:
        expect("독자 투표는 2026-10-19 부터 쉽니다" in str(e), f"poll 이 아닌 다른 이유로 막혔다: {e}")
    x.pop("poll")
    try:
        content.prepare(x, "2026-10-19")
    except content.ContentError as e:
        expect("투표" not in str(e), f"poll 을 뺐는데도 투표 때문에 막혔다: {e}")
    return None


def t_todo_box():
    """오늘 챙길 것(10/16~): content.todo 가 있으면 그것, 없으면 결론 문장 앞 3개 — 10/15 호·예비 호엔 없다."""
    from edith import content, newsletter
    d = content.load("2026-10-15")
    expect(newsletter._todo(d) == "", "10/15 호에 '오늘 챙길 것'이 붙었다")
    d["date"] = "2026-10-16"
    box = newsletter._todo(d)
    expect("오늘 챙길 것" in box and box.count("☐") == 3, "10/16~ 결론 문장으로 3줄을 못 채운다")
    d["todo"] = ["청년미래적금 2차, 16일 마감 전 신청"]
    expect("16일 마감 전 신청" in newsletter._todo(d) and newsletter._todo(d).count("☐") == 1, "content.todo 를 안 쓴다")
    expect(newsletter._todo({**d, "rewind": True}) == "", "예비 호에 '오늘 챙길 것'이 붙었다")
    return None


def t_commit_dates():
    """봇 기록 커밋 이름은 KST 날짜 — UTC 로 찍으면 08:00 게시 기록이 '어제' 이름으로 남는다(2026-10-11 'Record Instagram post (2026-10-10)')."""
    bad = []
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for ln in wf.read_text(encoding="utf-8").splitlines():
            if "git commit" in ln and "date -u" in ln:
                bad.append(wf.name)
    expect(not bad, f"커밋 이름에 UTC 날짜를 쓰는 워크플로: {', '.join(bad)}")
    # 이름은 기록 파일의 날짜 — 토큰·시험 기록(_token·trial_probe)은 날짜가 아니다(Codex 리뷰), 늦게 돈 알림은 전날 파일 이름
    staged = "automation/ig_posted/_token.json\nautomation/ig_posted/2026-10-10.json\nautomation/ig_posted/2026-10-16-weekly.json\n" \
             "automation/ig_posted/trial_probe.json\nautomation/metrics/summary.md\n"
    n = 0
    for wf in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        for ln in wf.read_text(encoding="utf-8").splitlines():
            m = re.search(r"git diff --cached --name-only -- \S+ \| (sed -nE '[^']+')", ln)
            if m:
                out = subprocess.run(["bash", "-c", m.group(1) + " | sort -u | paste -sd, -"], input=staged,
                                     capture_output=True, text=True, check=True).stdout.strip()
                expect(out == "2026-10-10,2026-10-16-weekly", f"{wf.name} 커밋 이름 키 추출: {out!r}")
                n += 1
    expect(n >= 5, f"기록 파일 날짜로 이름 짓는 워크플로가 {n}개뿐")
    return f"날짜 파일 이름 {n}개 워크플로"

def t_check_today():
    out = subprocess.run([sys.executable, str(AUTOMATION / "check_today.py")], capture_output=True, text=True, check=True).stdout
    d = json.loads(out)
    for key in ("publish", "next_vol", "recent_item_titles", "series_due", "poll_due", "weekly_special_due", "boxes_due"):
        expect(key in d, f"check_today 출력에 {key} 가 없다")
    for day, want in (("2027-01-04", ["week_ahead"]), ("2027-01-08", ["quiz"]), ("2027-01-05", []), ("2026-11-20", [])):   # 요일 칸을 넣을 날을 제작 세션에 알려 준다
        got = json.loads(subprocess.run([sys.executable, str(AUTOMATION / "check_today.py"), day], capture_output=True, text=True, check=True).stdout)["boxes_due"]
        expect(list(got) == want and all(got.values()), f"{day} 에 넣을 칸이 {want} 인데 {got}")
    for day, on in (("2026-12-23", True), ("2026-12-30", True), ("2027-01-06", False)):   # 수요일 연재는 config.series.until 편이 마지막
        got = json.loads(subprocess.run([sys.executable, str(AUTOMATION / "check_today.py"), day], capture_output=True, text=True, check=True).stdout)["series_due"]
        expect(bool(got) == on, f"{day} 는 연재 날이 {'맞는데' if on else '아닌데'} {got}")
    return f"{d['date']} publish={d['publish']} VOL.{d['next_vol']}"


def t_series_and_style():
    from edith import content, site, style
    d = content.prepare(json.loads((ROOT / "content" / "2026-12-23.json").read_text(encoding="utf-8")), "2026-12-23")
    said = ["다음 편" in site.instagram_caption(dict(d, date=day, send_time_kst="08:00"), "https://example.com") for day in ("2026-12-23", "2026-12-30")]
    expect(said == [True, False], f"연재 캡션의 '다음 편' 줄은 마지막 편(12/30)에서만 빠져야 한다: {said}")
    expect(content.series_no("없는 연재", "2999-01-01") == 1, "연재 첫 회는 1")
    fake = {"format": 2, "date": "2999-01-01", "title": "x", "lead": "이용자가 늘어난 것으로 나타났습니다.",
            "items": [{"title": "y", "body": "DSR 이 바뀌었어요.", "takeaway": "반드시 확인하세요"}]}
    notes = " ".join(style.lint(fake))
    for word in ("기사 요약체", "해요체", "DSR", "강요"):
        expect(word in notes, f"문장 점검이 '{word}' 를 못 잡는다")
    return None


def t_fetch_trends():
    """트렌드·업계지 소스(2026-11-30 운영자 '맨날 같은 소스로 하지 말고'): RSS·구글 급상승 읽기, 최근 것만, 업계지 소재 세기."""
    import fetch_trends as ft
    rss = ("<rss><channel><item><title>유튜브 쇼핑, G마켓과 연동</title><link>https://www.mobiinside.co.kr/a</link>"
           "<pubDate>Mon, 30 Nov 2026 08:47:50 +0000</pubDate></item>"
           "<item><title>오래된 글</title><link>https://www.mobiinside.co.kr/b</link><pubDate>Mon, 23 Nov 2026 08:00:00 +0000</pubDate></item>"
           "</channel></rss>").encode()
    g = ('<rss xmlns:ht="https://trends.google.com/trending/rss"><channel><item><title>김장</title><ht:approx_traffic>2000+</ht:approx_traffic>'
         '<pubDate>Mon, 30 Nov 2026 12:00:00 +0000</pubDate><ht:news_item><ht:news_item_title>김장 비용 올랐다</ht:news_item_title>'
         '<ht:news_item_url>https://example.com/k</ht:news_item_url><ht:news_item_source>예시일보</ht:news_item_source></ht:news_item></item></channel></rss>').encode()
    now = dt.datetime(2026, 12, 1, 3, 0, tzinfo=ft.KST)
    got = ft.collect(36, get=lambda url: g if "trends.google" in url else rss, now=now, pool=[])
    expect([r["title"] for r in got["feeds"]] == ["유튜브 쇼핑, G마켓과 연동"] and not got["failed"],
           f"업계지 RSS 를 못 읽거나 36시간 밖 글·같은 제목을 남긴다: {got['feeds'][:3]}")
    expect(got["google"] and got["google"][0]["keyword"] == "김장" and got["google"][0]["news"][0]["source"] == "예시일보",
           f"구글 급상승 검색어를 못 읽는다: {got['google'][:1]}")
    d = {"big_issue": {"sources": [{"name": "서울경제", "url": "https://n.news.naver.com/a"}]},
         "items": [{"sources": [{"name": "모비인사이드", "url": "https://www.mobiinside.co.kr/a"}, {"name": "서울경제", "url": "x"}]},
                   {"sources": [{"name": "서울경제", "url": "y"}]}, {"sources": [{"name": "서울경제", "url": "z"}]}]}
    expect(ft.source_mix(d) == (1, 4, "서울경제", 4), f"업계지 소재 수·쏠린 매체를 잘못 센다: {ft.source_mix(d)}")
    # 수집 창고(12/17 운영자 '수집 구멍') — RSS 가 덮지 못한 전날 낮 글을 창고에서 합치고, 48시간 지난 것·같은 주소는 버린다
    pool_rows = [{"source": "디지털투데이", "kind": "IT·유통", "title": "카톡 친구목록 복원 1년, 광고 성장", "url": "https://www.digitaltoday.co.kr/p1",
                  "at": "2026-11-30T10:00:00+09:00"},
                 {"source": "모비인사이드", "kind": "광고·마케팅", "title": "같은 글", "url": "https://www.mobiinside.co.kr/a", "at": "2026-11-30T17:47:50+09:00"},
                 {"source": "디지털투데이", "kind": "IT·유통", "title": "아주 오래된 글", "url": "https://www.digitaltoday.co.kr/old", "at": "2026-11-20T10:00:00+09:00"}]
    got = ft.collect(36, get=lambda url: g if "trends.google" in url else rss, now=now, pool=pool_rows)
    titles = [r["title"] for r in got["feeds"]]
    expect(titles == ["유튜브 쇼핑, G마켓과 연동", "카톡 친구목록 복원 1년, 광고 성장"] and got["from_pool"] == 1,
           f"수집 창고를 못 합치거나 같은 주소·36시간 밖 글을 남긴다: {titles} · from_pool={got.get('from_pool')}")
    with tempfile.TemporaryDirectory() as tmp:
        pp = Path(tmp) / "pool.json"
        n1 = ft.update_pool(pool_rows, now, pp)
        n2 = ft.update_pool(pool_rows[:1], now, pp)
        expect(n1 == 2 and n2 == 2 and len(ft.load_pool(pp)) == 2, f"창고가 48시간 지난 글을 남기거나 같은 주소를 두 번 넣는다: {n1}, {n2}")
    tiers = dict(ft.lane_rows([{"source": "a", "title": "카톡 친구목록 복원 1년, 광고 성장", "url": "u1", "at": "x"},
                               {"source": "a", "title": "[인사] 아무개 상무", "url": "u2", "at": "x"},
                               {"source": "b", "title": "오픈AI, 새 모델 공개", "url": "u3", "at": "x"}]))
    expect([r["url"] for r in tiers["광고·커머스·소비"]] == ["u1"] and [r["url"] for r in tiers["플랫폼"]] == ["u3"] and not tiers["AI"],
           f"마케터 갈래 후보 묶음이 틀리다: {tiers}")
    wf = (ROOT / ".github" / "workflows" / "trends-pool.yml").read_text(encoding="utf-8")
    expect("fetch_trends.py --pool" in wf and "automation/trends/pool.json" in wf, "trends-pool.yml 이 창고를 채우지 않는다")
    # 종합지 유통·소비면(12/24~, 안장 12/23 호 10개 중 7개가 수집 목록에 없었다) — 유통·소비 제목만 남기고, '스마트'를 '마트'로 세지 않는다
    keep = ["혜택 줄이고 적립 반토막… 유통업계 ‘멤버십 스킴플레이션’", "올리브영·무신사 앱 같이 쓰는 361만명… ‘뷰티 환승’ 쟁탈전", "크리스마스에도 택배 온다…택배업계 '주 7일 배송' 경쟁"]
    drop = ["삼성전자 서울 R&D 캠퍼스, 스마트빌딩 인증 ‘플래티넘’", "코스피 2% 급락, 유통주도 약세", "공공기관 14곳 부산 이전", "포스코인터, 가스전 3곳 인수"]
    expect(all(ft.wide_keep(t) for t in keep) and not any(ft.wide_keep(t) for t in drop), "종합지 제목 거르기가 유통·소비 기사를 버리거나 증시·중공업 기사를 남긴다")
    expect(ft.WIDE_FEEDS and all("naver.com" not in u and "news.google" not in u for _, u, _ in ft.FEEDS + ft.WIDE_FEEDS), "자동 수집을 막은 곳(네이버 분야별 목록·구글 뉴스 검색)을 읽는다")
    crons = re.findall(r'cron: "(\d+) (\d+) \* \* \*"', wf)
    expect(len(crons) >= 5 and not any(6 <= (int(h) + 9) % 24 < 8 for _, h in crons), f"수집 창고가 제작 시간(06~08시)에 돌거나 너무 드물다: {crons}")
    import rank_candidates as rc
    expect(rc._tier("삼성전자, 스마트빌딩 기술력 입증")[0] != "광고·커머스·소비"
           and rc._tier("올리브영·무신사 앱 같이 쓰는 361만명… 뷰티 환승 쟁탈전")[1] > rc._tier("롯데쇼핑, 주주 우대 확대…롯데마트 할인")[1],
           "순위표가 '스마트'를 마트로 세거나, 보도자료를 이야기 있는 기사보다 위에 둔다")
    rb = (AUTOMATION / "RUNBOOK.md").read_text(encoding="utf-8")
    expect("fetch_trends.py --save" in rb and "1-1d" in rb, "RUNBOOK 에 트렌드·업계지 단계(1-1d)가 없다")
    return f"{len(ft.FEEDS)}개 업계지 RSS + 구글 급상승 · {ft.TREND_FROM}~ 빌드가 업계지 0/5·한 매체 쏠림 경고"


def t_rewind():
    import build_rewind
    today = now_kst().date().isoformat()
    # 예비 호에 다시 실린 H PICK 도 '최근'으로 센다 — 예비 호가 이어질 때 같은 H PICK 반복 막기
    saved = build_rewind.CONTENT_DIR
    with tempfile.TemporaryDirectory() as tmp:
        for day, title in (("2026-10-10", "가"), ("2026-10-11", "나"), ("2026-10-12", "가")):
            Path(tmp, f"{day}.json").write_text(json.dumps({"rewind": True, "big_issue": {"title": title}}), encoding="utf-8")
        Path(tmp, "2026-09-30.json").write_text(json.dumps(   # 지난 날짜로 10/12 에 늦게 낸 예비 호
            {"rewind": True, "published_at_kst": "2026-10-12T15:00:00+09:00", "big_issue": {"title": "다"}}), encoding="utf-8")
        build_rewind.CONTENT_DIR = Path(tmp)
        try:
            expect(build_rewind._rewind_picks("2026-10-13") == {"가": "2026-10-12", "나": "2026-10-11", "다": "2026-10-12"},
                   "예비 호 H PICK 최근 날짜를 못 센다(늦게 낸 예비 호는 실제로 낸 날)")
            # 9/29 호를 10/13 에 늦게 낼 때 — 9/29 뒤에 실린 H PICK 도 센다
            expect(build_rewind._rewind_picks("2026-09-29", "2026-10-13") == {"가": "2026-10-12", "나": "2026-10-11", "다": "2026-10-12"},
                   "지난 날짜 예비 호가 그 날짜 뒤에 실린 H PICK 을 안 센다")
        finally:
            build_rewind.CONTENT_DIR = saved
    # 같은 이야기(태그) 되풀이 — '경기 버스 파업'이 10/24 H PICK → 10/26 예비 호 메인 → 10/28 예비 호 H PICK(2026-10-28 회고)
    recent = build_rewind._recent_tags("2026-10-28")
    expect("경기 버스 파업" in recent, f"최근 예비 호·H PICK 에 실린 태그를 못 센다: {sorted(recent)}")
    with contextlib.redirect_stdout(io.StringIO()):
        top28, items28, _ = build_rewind.pick("2026-10-28")
    again28 = [x[0]["tag"] for x in [top28, *items28] if x[0]["tag"] in recent]
    expect(not again28, f"10/28 예비 호가 5일 안에 실린 이야기를 또 고른다: {again28}")
    import inspect
    expect("내일 아침엔" not in inspect.getsource(build_rewind.build),
           "예비 호가 '내일 아침엔 새 소식으로'를 약속한다 — 사흘 연속 나가 이틀은 못 지켰다(10/28 회고, 원칙 5)")
    for past in ("2026-09-30", "2026-10-07"):   # 실제 예비 호 날 — 이틀 전 H PICK 을 다시 실었던 날(10/8 회고)
        gap = (parse_date(past) - parse_date(build_rewind.pick(past)[0][2])).days
        expect(gap > build_rewind.PICK_GAP_DAYS, f"{past} 예비 호 H PICK 이 {gap}일 전 호의 H PICK 이다")
        with contextlib.redirect_stdout(io.StringIO()):
            expect(build_rewind.cover_photo(past, ["다시 볼 이야기"]), f"{past} 예비 호 표지에 대체 사진이 안 붙는다")
    # 그날·그 연휴에만 맞는 이야기 — 10/14 예비 호가 10/3 호 '연휴 날씨'(일요일 밤부터 비)를 그대로 실었다(10/14 회고)
    with contextlib.redirect_stdout(io.StringIO()):
        tags = [x[0]["tag"] for x in build_rewind.pick("2026-10-14")[1]]
    expect("연휴 날씨" not in tags, f"10/14 예비 호가 또 '연휴 날씨'를 고른다: {tags}")
    expect(build_rewind._dated({"tag": "날씨", "title": "아침은 5도"}, {}), "'날씨' 태그를 그날 이야기로 못 본다")
    expect(build_rewind._dated({"tag": "소비", "title": "일요일 밤부터 비"}, {}), "제목의 요일을 못 본다")
    expect(not build_rewind._dated({"tag": "편의점 매출", "title": "편의점 성장률 1.5%", "body": "주말 매출이 줄었어요"}, {}),
           "본문에만 '주말'이 든 이야기까지 뺀다")
    expect(build_rewind._dated({"tag": "축제", "title": "이번 주말 축제"}, {}), "'이번 주말'을 그날 이야기로 못 본다")
    expect(build_rewind._dated({"tag": "할인", "title": "개천절 할인"}, {}), "공휴일 이름(개천절)을 그날 이야기로 못 본다")
    expect(build_rewind._live_checklist(["이번 주말에 방문하세요", "일요일까지 신청하세요", "앱에서 서류 2개를 내요"], "2026-10-03", "2026-10-10")
           == ["앱에서 서류 2개를 내요"], "체크리스트의 요일·주말 줄을 예비 호에 그대로 싣는다")
    expect(build_rewind._live_checklist(["금요일까지 신청하세요"], "2026-10-12", "2026-10-13"), "월요일 호의 '금요일까지'를 화요일에 지났다고 본다")
    expect(not build_rewind._live_checklist(["금요일까지 신청하세요"], "2026-10-12", "2026-10-17"), "지난 금요일 줄을 남긴다")
    expect(build_rewind._live_checklist(["내년 설 연휴(2월 6~9일) 캠페인 시작일을 역산해 두기"], "2026-09-24", "2026-10-10"),
           "미래 날짜가 박힌 연휴 줄('2월 6~9일')을 뺀다")
    expect(build_rewind._live_checklist(["한글날 전에 신청하세요"], "2026-10-01", "2026-10-02"), "아직 오지 않은 한글날 줄을 뺀다")
    expect(not build_rewind._live_checklist(["한글날 전에 신청하세요"], "2026-10-01", "2026-10-10"), "지난 한글날 줄을 남긴다")
    expect(build_rewind._live_checklist(["다음 금요일까지 신청하세요"], "2026-10-16", "2026-10-17"), "'다음 금요일'을 그날 금요일로 본다")
    expect(not build_rewind._live_checklist(["한글날 전에 신청하세요"], "2026-10-01", "2026-10-09"), "'한글날 전에'를 한글날 당일에도 남긴다")
    expect(not build_rewind._live_checklist(["다음 금요일까지 신청하세요"], "2026-10-10", "2026-10-17"), "토요일 호의 '다음 금요일'을 두 주 뒤로 본다")
    expect(build_rewind._live_checklist(["블랙 프라이데이 전에 신청하세요"], "2026-11-01", "2026-11-02"), "블랙프라이데이(11/27) 줄을 미리 뺀다")
    expect(build_rewind._live_checklist(["개천절 연휴에 방문하세요"], "2026-09-28", "2026-10-05"), "대체공휴일(10/5)까지 이어지는 개천절 연휴 줄을 10/3 에 끝났다고 본다")
    expect(build_rewind._live_checklist(["금요일부터 신청하세요"], "2026-10-12", "2026-10-17"), "'금요일부터'(시작일)를 마감으로 본다")
    expect(not build_rewind._live_checklist(["개천절 전에 신청하세요"], "2026-09-28", "2026-10-03"), "'개천절 전에'를 대체공휴일까지 늘린다")
    expect(build_rewind._holiday_dates("크리스마스", parse_date("2027-12-20"), period=True) == parse_date("2027-12-27"),
           "'크리스마스 연휴'가 성탄절 대체공휴일(2027-12-27)을 못 찾는다")
    expect(build_rewind._dated({"tag": "위고비", "title": "위고비, 이르면 이번 주 건강보험 신청"}, {}), "제목의 '이번 주'를 그날 이야기로 못 본다")
    for ln in ("노동절 전에 신청하세요", "석가탄신일 전에 신청하세요", "부처님 오신 날 전에 신청하세요"):   # _DATED 의 이름은 모두 날짜로 풀린다
        expect(build_rewind._live_checklist([ln], "2026-04-01", "2026-04-02"), f"아직 오지 않은 공휴일 줄을 뺀다: {ln}")
    expect(not build_rewind._live_checklist(["주말에 방문하세요"], "2026-10-03", "2026-10-10"), "맨 '주말' 줄을 주말이 지나도 남긴다")
    expect(build_rewind._dated({"tag": "디지털 효도", "title": "부모님 폰"}, {"takeaway": "이번 연휴에 같이 봐요"}),
           "카드 말풍선의 '이번 연휴에'를 못 본다")
    expect(not build_rewind._dated({"tag": "은행", "title": "은행 문 늦게 연다", "takeaway": "창구 일은 저녁·주말에"}, {}),
           "'저녁·주말에' 같은 일반 표현까지 뺀다")
    # 박힌 날짜가 지난 할 일 — 10/10 예비 호가 10/3 호 결론 '7일 전에'를 그대로 실었다(10/10 회고)
    expect(build_rewind._expired("만 19~34세라면 7일 전에 동의부터 받아 두세요", "2026-10-03", "2026-10-10"), "'7일 전에'(10/3 호)가 10/10 에 지난 줄 모른다")
    expect(not build_rewind._expired("최근 7일 도달·7일간 무료", "2026-10-03", "2026-10-10"), "기간(최근 7일·7일간)을 날짜로 읽는다")
    expect(build_rewind._live_checklist(["7일 홀수·8일 짝수, 12~16일엔 누구나", "11월 16~27일에 꼭 계좌 개설"], "2026-10-03", "2026-10-17")
           == ["11월 16~27일에 꼭 계좌 개설"], "체크리스트에서 지난 날짜 줄을 못 뺀다(범위는 끝 날짜)")
    expect(build_rewind._live_checklist(["7일 홀수·8일 짝수, 12~16일엔 누구나"], "2026-10-03", "2026-10-10"),
           "아직 남은 날짜(12~16일)가 있는 줄을 뺐다")
    expect(not build_rewind._dates("상환 정보 반영엔 영업일 2~3일이 걸려요", parse_date("2026-10-01")), "기간(영업일 2~3일)을 날짜로 읽는다")
    expect(not build_rewind._expired("2027년 5월 1일까지 신청", "2026-08-01", "2026-08-10"), "명시한 연도(2027년)를 무시한다")
    expect(build_rewind._expired("7일 전에 동의부터", "2026-10-03", "2026-10-07"), "'7일 전에'를 7일 당일엔 아직 된다고 본다")
    expect(not build_rewind._expired("16일까지 신청", "2026-10-03", "2026-10-16"), "'16일까지'를 16일 당일에 지났다고 본다")
    # 살아 있는 H PICK 이 사흘 안에 실렸어도, 결론 날짜가 지난 오래된 H PICK 보다 먼저(Codex 리뷰)
    src = ["a", "b"]
    old_pick = ({"tag": "가", "title": "가", "takeaway": "5일 전에 신청하세요", "sources": src}, {}, "2026-10-01", True, {"title": "가"})
    new_pick = ({"tag": "나", "title": "나", "takeaway": "명세서를 훑어보세요", "sources": src}, {}, "2026-10-10", True, {"title": "나"})
    filler = [({"tag": f"t{i}", "title": f"t{i}", "takeaway": "확인하세요", "sources": src}, {}, f"2026-10-0{i}", False, {"title": f"x{i}"})
              for i in range(2, 6)]
    saved = (build_rewind.pool, build_rewind._scores, build_rewind._used, build_rewind._rewind_picks)
    build_rewind.pool = lambda d: [old_pick, new_pick, *filler]
    build_rewind._scores = lambda: {}
    build_rewind._used = lambda d: set()
    build_rewind._rewind_picks = lambda d, on=None: {}
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            got = build_rewind.pick("2026-10-12")[0]
        expect(got[2] == "2026-10-10", f"살아 있는 H PICK 대신 결론 날짜가 지난 {got[2]} H PICK 을 골랐다")
    finally:
        build_rewind.pool, build_rewind._scores, build_rewind._used, build_rewind._rewind_picks = saved
    with contextlib.redirect_stdout(io.StringIO()):
        t10 = build_rewind.pick("2026-10-10")[0]
    expect(not build_rewind._expired(t10[0].get("takeaway"), t10[2], "2026-10-10"), f"10/10 예비 호 H PICK 결론 날짜가 지났다: {t10[0].get('takeaway')}")
    top, items, _ = build_rewind.pick(today)
    days = {top[2], *(x[2] for x in items)}
    expect(len(items) == 4, "예비 호 아이템 4개")
    if len(days) < 3:   # pick() 의 마지막 완화 단계(한 호에서 여러 개)는 허용된 동작 — 실패가 아니라 알림
        NOTES.append(f"예비 호가 {len(days)}개 호에서만 골랐다 — 최근 3주에 쓸 만한 호가 적다(완화 단계로 선정)")
    # 오늘 날짜로 다시 실으면 막히는 지난 카드는 고르지 않는다 — 골랐다간 예비 호 빌드(content.prepare)까지 멈춘다
    # (11/03 ① '담보대출 금리'·③ '63억$'은 11/04~, 11/05 ② '다우 급등 → 오피넷 최저가'는 11/06~ 규칙에 걸린다)
    from edith import content as content_mod
    keys = {(x[2], int(x[1]["no"])) for x in build_rewind.pool("2026-11-06")}
    expect(keys and not keys & {("2026-11-03", 1), ("2026-11-03", 3), ("2026-11-05", 2)},
           f"예비 호 후보에 오늘 규칙으로 막히는 지난 카드가 있다: {sorted(keys & {('2026-11-03', 1), ('2026-11-03', 3), ('2026-11-05', 2)})}")
    with contextlib.redirect_stdout(io.StringIO()):
        rw = build_rewind.build("2026-11-06")
    try:
        content_mod.prepare(rw, "2026-11-06")
        ok = True
    except content_mod.ContentError as e:
        ok = str(e)
    expect(ok is True, f"11/06 예비 호가 카드 글 점검에 막힌다: {ok}")
    # 2026-11-30 예비 호는 여러 날 카드의 '보내 주세요'(send_to)가 두 장 모여 검증에 막혀 메일이 아예 안 나갔다 — 한 장만 남긴다
    with contextlib.redirect_stdout(io.StringIO()):
        rw30 = build_rewind.build("2026-11-30")
    try:
        content_mod.prepare(rw30, "2026-11-30")
        ok30 = True
    except content_mod.ContentError as e:
        ok30 = str(e)
    expect(ok30 is True and sum(1 for c in rw30["cards"]["issues"] if c.get("send_to")) <= 1,
           f"11/30 예비 호가 카드 글 점검에 막힌다(보내 주세요 두 장?): {ok30}")
    return f"{len(days)}개 호에서 5개 · 막히는 지난 카드 안 고름 · 보내 주세요 한 장"


def t_metrics():
    import collect_metrics
    snaps = sorted((AUTOMATION / "metrics" / "daily").glob("*.json"))
    expect(snaps, "성과표 스냅숏이 없다")
    md = collect_metrics.summary_md(json.loads(snaps[-1].read_text(encoding="utf-8")))
    expect(md.startswith("# EDIT H 성과표"), "성과표 머리말")
    # 2026-10-25·10-29 회고 '출처 품질 표에 같은 날짜가 두 줄씩' — 커밋된 성과표 25판에서 재현 안 됨(호별 성과 표와 한 번씩 나온다). 생기면 잡는다
    for p in snaps[-5:]:
        sec = collect_metrics.summary_md(json.loads(p.read_text(encoding="utf-8"))).split("## 출처 품질")[-1].split("\n- 최근")[0]
        days = re.findall(r"^\| (20\d\d-\d\d-\d\d) \|", sec, re.M)
        expect(len(days) == len(set(days)), f"{p.stem} 성과표 출처 품질 표에 같은 날짜가 두 줄: {sorted(d for d in days if days.count(d) > 1)}")
    return f"{snaps[-1].stem} 스냅숏으로 {len(md.splitlines())}줄"


def t_threads():
    import post_threads
    day = daily_issues(1)
    expect(day, "데일리 호가 없다")
    c = json.loads((CONTENT_DIR / f"{day[0]}.json").read_text(encoding="utf-8"))
    text, reply = post_threads.compose(c, load_config()["site_url"].rstrip("/"))
    expect(0 < len(text) <= post_threads.MAX_TEXT, f"스레드 본문 {len(text)}자")
    expect("ref=threads" in reply, "구독 링크 답글")
    return f"{day[0]} 본문 {len(text)}자"


def t_cards_v4():
    """카드 v4(2026-11-25~, 운영자 11/23 '소스 퀄리티가 낮다'·'두 번째에 소식모음집' → '이대로 진행해 줘'): 9장 순서, 소식 장 3D 아이콘 장면,
    본문·반복 질문 뺌, 아이콘 없으면 막음, 그 전 호는 10장 그대로."""
    import copy
    from edith import cards, content as content_mod
    raw = json.loads((CONTENT_DIR / "2026-11-23.json").read_text(encoding="utf-8"))
    old = content_mod.load("2026-11-23")
    expect([f.rsplit("_", 1)[-1][:-4] for f in cards.build(old, "")[1]] == cards.CARD_NAMES_3, "11/25 전 호 카드 순서가 바뀌었다")
    r = copy.deepcopy(raw)
    r.update(date=cards.CARDS_V4_FROM); r.pop("week_ahead", None); r.pop("vol", None)
    r["cards"]["cover"]["say"] = "앱 열까 말까…"
    try:
        content_mod.prepare(copy.deepcopy(r), cards.CARDS_V4_FROM)
        blocked = False
    except content_mod.ContentError as e:
        blocked = ".icons" in str(e)
    expect(blocked, "11/25~ 아이콘이 없는데 빌드를 막지 않는다")
    bad = copy.deepcopy(r)
    for ci in bad["cards"]["issues"]:
        ci["icons"] = ["coin", "no_such_icon"]
    try:
        content_mod.prepare(bad, cards.CARDS_V4_FROM)
        bad_ok = False
    except content_mod.ContentError as e:
        bad_ok = "no_such_icon" in str(e)
    expect(bad_ok, "없는 아이콘 이름을 막지 않는다")
    names = cards.icon_names()
    expect(len(names) >= 60 and all((cards.ICON_DIR / f"{n}_3d.png").exists() for n in names), "assets/icons3d 목록과 파일이 맞지 않는다")
    for ci in r["cards"]["issues"]:
        ci["icons"] = ["coin", "chart_increasing", "bank"]
    d = content_mod.prepare(r, cards.CARDS_V4_FROM)
    page, files = cards.build(d, "")
    expect([f.rsplit("_", 1)[-1][:-4] for f in files] == cards.CARD_NAMES_4, f"11/25~ 카드 순서가 다르다: {files}")
    it = d["card_issues"][1]
    card = cards.issue_card_v4(it, 2, d["date"])
    expect("그래서 나는?" in card and "그래서 뭐가 달라져?" not in card and cards.plain(it["body"])[:12] not in cards.plain(card),
           "11/25~ 소식 장에 본문·반복 질문이 남았다")
    expect(card.count("_3d.png") == 0 and card.count("data:image/png") >= 4, "소식 장 장면에 아이콘·H 그림이 없다")
    return f"{cards.CARDS_V4_FROM}~ 9장(2번째 5가지 한눈에) · 아이콘 장면 · 아이콘 없으면/없는 이름 막음 · 그 전 호 10장 그대로"


def t_small_text():
    """작은 글자 바닥(2026-11-25~, 운영자 피드백 장부 #2 '잘 안 보인다'): v4 심층 차트·5가지 번호·마무리 라벨이 SMALL_TEXT_MIN,
    빌드가 장마다 가장 작은 글자(minFont)를 보고 기준 아래면 알린다, 그 전 호는 그대로."""
    import build_issue
    from edith import cards
    ch = {"title": "t", "points": [{"label": "a", "value": 1}, {"label": "b", "value": 2}, {"label": "c", "value": 3}], "source": "s"}
    old, big = cards.chart_box(ch), cards.chart_box(ch, big=True)
    expect("calc(21px*var(--k))" in old and "calc(24px*var(--k))" in old, "11/25 전 차트 글자가 바뀌었다")
    expect(f"calc({cards.SMALL_TEXT_MIN}px*var(--k))" in big and "calc(21px*var(--k))" not in big, "v4 심층 차트 라벨을 키우지 않았다")
    rep = [{"file": "a_cta.png", "minFont": {"px": 22, "text": "이슈 전문"}}, {"file": "b_pick.png", "minFont": {"px": 26, "text": "EDIT H"}},
           {"file": "c.png"}]
    notes = build_issue.small_text_notes(rep, cards.CARDS_V4_FROM)
    expect(len(notes) == 1 and "a_cta.png" in notes[0] and "22px" in notes[0], f"작은 글자 경고가 다르다: {notes}")
    expect(build_issue.small_text_notes(rep, "2026-11-24") == [], "11/25 전 호에도 작은 글자 경고를 낸다")
    expect("minFont" in (AUTOMATION / "render_cards.cjs").read_text(encoding="utf-8"), "렌더러가 minFont 를 재지 않는다")
    return f"{cards.CARDS_V4_FROM}~ 라벨·번호 {cards.SMALL_TEXT_MIN}px · {cards.SMALL_TEXT_WARN}px 아래면 빌드 경고 · 그 전 호 그대로"


def t_pick_light():
    """H PICK 흰 바탕(2026-11-24~, 운영자 11/23 '검은색이어서 잘 안 보여' → 흰 바탕 시안 '이렇게 해 줘'): 그날부터 흰 카드 + 위 주황 띠, 그 전 호는 검정 그대로."""
    from edith import cards, content as content_mod
    it = content_mod.load("2026-11-23")["card_issues"][0]
    before = cards.issue_card(it, 1, "2026-11-23")
    after = cards.issue_card(it, 1, cards.PICK_LIGHT_FROM)
    expect('style="background:#000000;"' in before and "H PICK ·" in before, "11/24 전 호 H PICK 장이 바뀌었다(검정 그대로여야)")
    expect('style="background:#FFFFFF;"' in after and 'style="background:#000000;"' not in after and ">H PICK<span" in after,
           "11/24~ H PICK 장이 흰 바탕 + 위 주황 띠가 아니다")
    expect("calc(66px*var(--k))" in after and "calc(38px*var(--k))" in after, "11/24~ H PICK 장 글자를 키우지 않았다")
    return f"{cards.PICK_LIGHT_FROM}~ 흰 바탕·주황 띠·큰 글자 · 그 전 호 검정 그대로"


def t_cover_h():
    """사진 표지 H 혼잣말(2026-11-24~, 운영자 11/22 '매일1보 참고'): 그날부터 사진 표지에 3D H·말풍선, 그 전 호는 그대로, 혼잣말 검사."""
    import copy
    from edith import cards, content as content_mod
    d = copy.deepcopy(content_mod.load("2026-11-22"))
    before = cards.cover(d)
    expect("COVER" not in before and "작년에" not in before, "11/24 전 호 표지가 바뀌었다")
    d["date"] = cards.COVER_H_FROM
    d["cards"]["cover"]["say"] = "작년에 산 거 어떡하지…"
    after = cards.cover(d)
    expect("작년에 산 거 어떡하지…" in after and after.count("data:image/png") >= 1 and len(after) > len(before) + 1000,
           "11/24~ 사진 표지에 H·혼잣말이 안 붙는다")
    raw = json.loads((CONTENT_DIR / "2026-11-22.json").read_text(encoding="utf-8"))
    cases = {"작년에 산 거 정말 어떡하면 좋지…": "14자", "112만원이었는데": None, "3돈이나 샀는데": "숫자", "x": "자세"}
    for say, why in cases.items():
        r = copy.deepcopy(raw)
        r["cards"]["cover"]["say"] = say
        if why == "자세":
            r["cards"]["cover"]["pose"] = "dance"
        probs = []
        try:
            content_mod.prepare(r, "2026-11-22")
        except content_mod.ContentError as e:
            probs.append(str(e))
        if why:
            expect(probs, f"혼잣말 '{say}' 을 막지 않는다({why})")
        else:
            expect(not probs, f"제목에 있는 숫자 혼잣말 '{say}' 을 막았다: {probs}")
    r = copy.deepcopy(raw)
    r["date"] = cards.COVER_H_FROM
    r["cards"]["cover"].pop("say", None)
    try:
        content_mod.prepare(copy.deepcopy(r), cards.COVER_H_FROM)
        blocked = False
    except content_mod.ContentError as e:
        blocked = "cards.cover.say" in str(e)
    expect(blocked, f"{cards.COVER_H_FROM}~ 사진 표지에 혼잣말이 없는데 빌드를 막지 않는다")
    r["rewind"] = True
    try:
        content_mod.prepare(copy.deepcopy(r), cards.COVER_H_FROM)
        rewind_ok = True
    except content_mod.ContentError as e:
        rewind_ok = "cards.cover.say" not in str(e)
    expect(rewind_ok, "예비 호(rewind)는 혼잣말이 없어도 막지 않아야 한다(사람 없이 08:05 에 만든다)")
    return f"{cards.COVER_H_FROM}~ 사진 표지 H·혼잣말(없으면 막음, 예비 호 빼고) · 그 전 호 그대로 · 막는 경우 3가지"


def t_mascot_say():
    """사진 없는 표지 H 혼잣말(2026-11-24~, 운영자 피드백 장부 #1 — 11/23 호 큰 말풍선이 '증안펀드'): 큰 말풍선은 say, 용어는 작은 스티커, say 없으면 막음."""
    import copy
    from edith import cards, content as content_mod
    d = copy.deepcopy(content_mod.load("2026-11-23"))
    before = cards.cover(d)
    d["cards"]["cover"]["say"] = "내 주식 괜찮은 거야?"
    expect(cards.cover(d) == before, "11/24 전 호 사진 없는 표지가 바뀌었다")
    d["date"] = cards.MASCOT_SAY_FROM
    after = cards.cover(d)
    expect("내 주식 괜찮은 거야?" in after and "오늘의 말 · 증안펀드" in after and "font-size:128px" not in after,
           "11/24~ 사진 없는 표지 큰 말풍선이 혼잣말·작은 용어 스티커가 아니다")
    raw = json.loads((CONTENT_DIR / "2026-11-23.json").read_text(encoding="utf-8"))
    raw["date"] = cards.MASCOT_SAY_FROM
    raw["cards"]["cover"].pop("say", None)
    try:
        content_mod.prepare(copy.deepcopy(raw), cards.MASCOT_SAY_FROM)
        blocked = False
    except content_mod.ContentError as e:
        blocked = "cards.cover.say" in str(e)
    expect(blocked, f"{cards.MASCOT_SAY_FROM}~ 사진 없는 표지에 혼잣말이 없는데 빌드를 막지 않는다")
    raw["rewind"] = True
    try:
        content_mod.prepare(copy.deepcopy(raw), cards.MASCOT_SAY_FROM)
        rewind_ok = True
    except content_mod.ContentError as e:
        rewind_ok = "cards.cover.say" not in str(e)
    expect(rewind_ok, "예비 호(rewind)는 혼잣말이 없어도 막지 않아야 한다")
    return f"{cards.MASCOT_SAY_FROM}~ 사진 없는 표지 큰 말풍선 = 혼잣말, 용어 = 작은 스티커 · 없으면 막음(예비 호 빼고) · 그 전 호 그대로"


def t_card_calc():
    """구독 선물 계산기(2026-11-22 '메리트 있게끔'): 조특법 제126조의2·소득세법 계산을 손계산 사례와 맞춘다(node 로 gifts/card_calc.js)."""
    js = AUTOMATION / "gifts" / "card_calc.js"
    cases = [   # [함수, 입력(만원), 기대(만원)] — 손계산
        ["cardDeduction", {"pay": 4000, "credit": 1500}, 75],                     # 문턱 1000 ≤ 신용: 225 - 150
        ["cardDeduction", {"pay": 4000, "credit": 1500, "debit": 100}, 105],      # 체크 30%
        ["cardDeduction", {"pay": 4000, "credit": 600, "debit": 600}, 60],        # 문턱이 신용 넘어 체크까지: 90+180 - (90+120)
        ["cardDeduction", {"pay": 9000, "credit": 1000, "debit": 500}, 0],        # 문턱 2250 못 넘음
        ["cardDeduction", {"pay": 6000, "kids": 1, "credit": 2500, "debit": 800, "market": 100, "transit": 80}, 422],  # 한도 350 + 추가 72
        ["cardDeduction", {"pay": 8000, "kids": 2, "credit": 3000, "debit": 1000, "culture": 100, "transit": 300}, 420],  # 7천 초과: 문화는 신용, 한도 300 + 추가 120
        ["incomeTax", 3000, 324],          # 국세청 예시: 3000 × 15% - 126
        ["wageDeduction", 4000, 1125],     # 750 + 2500 × 15%
        ["wageCredit", [212.85, 4000], 68.4],   # 한도 74 - 700 × 0.008
    ]
    script = ("const c=require(process.argv[1]);const M=1e4;const out=[];for(const [f,a] of JSON.parse(process.argv[2])){"
              "let r;if(f==='cardDeduction'){const s={};for(const k in a)s[k]=k==='kids'?a[k]:a[k]*M;r=c.cardDeduction(s).deduction/M;}"
              "else if(f==='wageCredit')r=c.wageCredit(a[0]*M,a[1]*M)/M;else r=c[f](a*M)/M;out.push(r);}console.log(JSON.stringify(out));")
    proc = subprocess.run(["node", "-e", script, str(js), json.dumps([[f, a] for f, a, _ in cases])], capture_output=True, text=True)
    expect(proc.returncode == 0, f"card_calc.js 실행 실패: {proc.stderr[-300:]}")
    got = json.loads(proc.stdout)
    for (f, a, want), g in zip(cases, got):
        expect(abs(g - want) < 0.01, f"계산기 {f}({a}) = {g} — 손계산 {want}")
    data = json.loads((AUTOMATION / "gifts" / "2026-yearend.json").read_text(encoding="utf-8"))
    page = (ROOT / "gift" / "2026-yearend.html").read_text(encoding="utf-8")
    expect(data.get("tool") == "card-calc" and js.read_text(encoding="utf-8") in page and 'id="c-out"' in page and "홈택스" in page,
           "선물 페이지에 계산기(스크립트·결과 칸·홈택스 안내)가 없다")
    expect("CardCalc" not in (ROOT / "gift" / "2026-q4.html").read_text(encoding="utf-8"), "지난 판(2026-q4) 페이지가 바뀌었다")
    import build_gift
    expect(page == build_gift.render(data, load_config()["site_url"].rstrip("/")), "gift/2026-yearend.html 이 데이터와 다르다 — build_gift.py 2026-yearend 를 다시 돌리세요")
    return f"손계산 {len(cases)}건 일치"


def t_unsource():
    """메일 본문의 매체 이름 괄호 떼기(12/24 호~, 12/23 '비교하고 고치기') · 새 글 견본 · 한 소식 숫자 상한 · 매체 이름 속 숫자."""
    from edith import content as content_mod
    from edith import newsletter as nl
    from edith import twosource
    names = ["뉴시스", "아이뉴스24", "조선비즈"]
    for text, want in [("늘었어요(뉴시스·조선비즈).", "늘었어요."), ("커요(연합뉴스 등). 또 (다회용 가방)을", "커요. 또 (다회용 가방)을"),
                       ("21일(현지시간) 냈어요 (아이뉴스24)", "21일(현지시간) 냈어요"), ("0.2%(최고 등급)에서", "0.2%(최고 등급)에서"),
                       ("보도했어요(과기정통부·뉴시스)", "보도했어요(과기정통부·뉴시스)")]:
        expect(nl.unsource(text, names) == want, f"매체 괄호 떼기: {text!r} → {nl.unsource(text, names)!r}")
    raw = json.loads((AUTOMATION / "examples" / "format3_sample.json").read_text(encoding="utf-8"))
    raw = {k: v for k, v in raw.items() if not k.startswith("_")}
    late, early = dict(raw, date="2026-12-24", format3=True), dict(raw, date="2026-12-23", format3=True)
    shown = json.dumps(nl._unsourced(late)["items"] + [nl._unsourced(late)["big_issue"]], ensure_ascii=False)
    expect("(뉴스1·조선비즈)" not in shown and "21일(현지시간)" in shown and nl._unsourced(late)["big_issue"]["sources"][-1]["date"] == "12.22",
           "12/24 호 메일에 매체 괄호가 남거나, 풀이 괄호까지 떼거나, 출처 날짜가 가장 최근 기사가 아니다")
    expect(nl._unsourced(early) is early, "12/23 까지 호의 메일이 바뀐다(다시 빌드해도 게시된 그대로여야 한다)")
    expect(all(len(content_mod._UNIT_NUMBER.findall(it["body"])) <= content_mod.ITEM_NUMBERS_MAX for it in raw["items"]), "견본 소식에 숫자가 너무 많다")
    crowded = {"format3": True, "date": "2026-12-24", "big_issue": {}, "items": [{"no": 2, "title": "숫자 많은 소식", "body": "1% 2% 3% 4% 5% 6% 7% 8% 9%"}]}
    expect(any("숫자가 9개" in p for p in content_mod.sense_problems(crowded)), "한 소식에 숫자가 9개인데 막지 않는다")
    got = twosource.issue_texts({"all_items": [{"tag": "t", "sources": [{"name": "아이뉴스24"}], "body": "15만원어치예요(아이뉴스24)."}]})
    expect([n[0] for _, _, tx in got for _, t in tx for n in twosource.numbers(t)] == ["15만원"], "매체 이름 '아이뉴스24'의 24 를 소식의 숫자로 센다")
    for doc in ("automation/RUNBOOK.md", "automation/api_prompts/produce.md", "automation/codex_prompts/produce.md"):
        expect("format3_sample.json" in (ROOT / doc).read_text(encoding="utf-8"), f"{doc} 가 새 글 견본을 가리키지 않는다")
    return "매체 괄호만 떼고 풀이는 둠 · 견본 · 한 소식 숫자 8개까지"


def t_plain_voice():
    """'사람이 쓴 글·사진과 글' 양식(12/24 호~, 운영자 12/23 'ai스러운 문체, 디자인이 보이는데 개선해줘')."""
    from edith import cards, common, plain_cards, plain_mail, voice
    from edith import content as content_mod
    from edith import newsletter as nl
    raw = json.loads((AUTOMATION / "examples" / "format3_sample.json").read_text(encoding="utf-8"))
    raw = {k: v for k, v in raw.items() if not k.startswith("_")}
    good = dict(raw, date="2026-12-24", format3=True)
    expect(voice.problems(good) == [] and voice.notes(good) == [], f"새 글 견본이 문체 점검에 걸린다: {voice.problems(good)} {voice.notes(good)}")
    bad = json.loads(json.dumps(good, ensure_ascii=False))
    for i, it in enumerate(bad["items"]):
        it["insight"] = f"가게 {i}번은 물건이 아니라 경험을 팔아요 — 시장이 바뀌는 신호예요"
    found = " ".join(voice.problems(bad))
    expect(all(w in found for w in ("한마디(insight)가", "긴 줄표", "'A가 아니라 B'", "틀에 박힌 말")), f"AI 투를 막지 못한다: {found[:200]}")
    expect(voice.problems(dict(bad, date="2026-12-23")) == [] and voice.problems(dict(bad, rewind=True)) == [], "12/23 까지 호·예비 호에 새 문체 규칙이 걸린다")
    off = json.loads(json.dumps(good, ensure_ascii=False))
    off["cards"]["issues"][1]["scene"] = "책상 위 오래된 다이얼 기계"
    off["cards"]["cover"].pop("scene")
    dull = json.loads(json.dumps(good, ensure_ascii=False))
    for c in [dull["cards"]["cover"], *dull["cards"]["issues"]]:
        c["scene"] = "책상 위 빈 상자"
    dull["cards"]["deep"].pop("photo")
    found = " ".join(voice.notes(dull))
    expect("사람이 나오는 사진이 0장(표지에 없음)" in found and "04 장에 사진" in found, f"사람 없는 삭막한 사진(운영자 12/23)을 알리지 않는다: {found[:200]}")
    expect([n for n, _ in voice.photo_match(off)] == ["표지", "카드 2"] and voice.photo_match(good) == [] and any("따로 논다" in n for n in voice.notes(off)),
           "사진과 글이 어긋난 카드(운영자 12/23 '내용과 이미지 매칭')를 알리지 않는다")
    free = content_mod.prepare(json.loads(json.dumps(dict(raw, date="2026-12-24", vol=180), ensure_ascii=False)), "2026-12-24")
    expect(free["format3"] and not free["items"][0].get("heads"), "소제목·영향 줄 없는 원고가 막힌다(12/24~ 선택)")
    html_cards = "".join(plain_cards.build(free)[0])
    names = plain_cards.build(free)[1]
    expect(names == cards.CARD_NAMES_5 and len(names) == 9, "카드 장 수·파일 이름이 바뀌었다(게시·성과 수집이 이 이름을 쓴다)")
    for old in ("TODAY'S", "오늘의 저장각", 'class="bar"', "number_label", "넘겨서 10가지"):
        expect(old not in html_cards, f"새 카드에 옛 장식이 남았다: {old}")
    expect(html_cards.count(cards.ACC) == 9, f"주황은 장마다 'EDIT H.' 점 하나여야 한다(지금 {html_cards.count(cards.ACC)}곳)")
    mail = "".join(plain_mail.body(dict(free, date_obj=common.parse_date("2026-12-24"), read_minutes=6), "https://example.com"))
    expect(mail.count("<img src=\"https://example.com/assets/photos/") == 6, f"메일에 카드 사진 6장(표지·01~05)이 들어가지 않았다: {mail.count('/assets/photos/')}")
    expect(len(set(re.findall(r"url\('data:[^']{200}", html_cards))) >= 1 and "saturate" not in html_cards, "카드 사진 색을 다시 눌렀다(12/23 '삭막해 보여')")
    expect("에디터 H</b>" in mail and "—" not in re.sub(r"<!--.*?-->", "", mail), "새 메일에 에디터 한마디가 없거나 긴 줄표가 남았다")
    for old in ("TODAY'S EDIT", "( 01 )", "숫자로 보면", "누가 영향받나"):
        expect(old not in mail, f"새 메일에 옛 틀이 남았다: {old}")
    expect(not common.plain_on(dict(good, date="2026-12-23")), "나간 호(12/23)가 새 양식으로 바뀐다")
    expect(voice.smart({"t": '"환승 완료"래요', "url": "a'b'c"}) == {"t": "“환승 완료”래요", "url": "a'b'c"}, "둥근 따옴표 바꾸기가 어긋난다")
    return "교훈 3개까지·줄표 0·'아니라' 2번까지 · 카드 9장 이름 그대로 · 메일 옛 틀 없음 · 12/23 까지 그대로"


def t_roas_calc():
    """구독 선물 광고비 손익 계산기(2027-01-01~): node 로 gifts/roas_calc.js 를 손계산 사례와 맞춘다."""
    js = AUTOMATION / "gifts" / "roas_calc.js"
    base = {"price": 30000, "cost": 9000, "ship": 3000, "fee": 6}
    cases = [   # 손계산 — 남는 돈 30000-9000-3000-1800=16200, ÷1.1=14727.27, 본전 30000/14727.27
        [dict(base, adVat="ex"), 203.7037, 14727.27], [dict(base, adVat="in"), 185.1852, 16200],
        [dict(base, adVat="ex", coupon=20), 250, 9600],     # 24000-12000-1440=10560 → 9600
        [dict(base, adVat="ex", cost=28000), None, 0],      # 팔수록 손해
    ]
    script = ("const c=require(process.argv[1]);const a=JSON.parse(process.argv[2]);const b=a[0];"
              "console.log(JSON.stringify({p:a.map(x=>c.plan(x)),m:c.month(b,1e6,300),z:c.month(b,1e6,c.plan(b).be).profit,"
              "cp:c.coupons(b,[0,10]).map(x=>x.be)}));")
    proc = subprocess.run(["node", "-e", script, str(js), json.dumps([c[0] for c in cases])], capture_output=True, text=True)
    expect(proc.returncode == 0, f"roas_calc.js 실행 실패: {proc.stderr[-300:]}")
    got = json.loads(proc.stdout)
    for (s, be, ad), p in zip(cases, got["p"]):
        expect((p["be"] is None) == (be is None) and (be is None or abs(p["be"] - be) < 0.01) and abs(p["maxAd"] - ad) < 0.01, f"계산기 {s} → {p} (손계산 {be}·{ad})")
    # 광고비 100만원·300%: 100건, (162만 - 110만)/1.1 = 47만 2727원 · 본전 ROAS 면 0원
    expect(round(got["m"]["orders"]) == 100 and round(got["m"]["profit"]) == 472727 and abs(got["z"]) < 0.01, f"이번 달 손익이 손계산과 다르다: {got['m']}·{got['z']}")
    expect(abs(got["cp"][1] - 27000 / (13380 / 1.1) * 100) < 0.01, "쿠폰 비교 줄이 틀리다")
    page = (ROOT / "gift" / "2027-marketer.html").read_text(encoding="utf-8")
    expect(js.read_text(encoding="utf-8") in page and all(f'id="{i}"' in page for i in ("o-be", "o-cp", "o-month")), "선물 페이지에 계산기가 없다")
    return f"손계산 {len(cases) + 3}건 일치"


def t_visit_counter():
    """구독 길 방문 수(2026-12-23~): 코드가 비면 아무 데도 보내지 않고, 켜면 정해진 이름만 보낸다. 두 페이지·설정의 코드가 같다."""
    import collect_metrics
    import visit_counter as vc
    code = vc.site_code()
    for name, _ in vc.PAGES.values():
        text = (ROOT / name).read_text(encoding="utf-8")
        expect(vc.META.findall(text) == [code], f"{name} 의 집계 코드가 config.visit_counter 와 다르다 — visit_counter.py on/off 로 바꾼다")
        expect(text.index('src="assets/visit.js"') < text.rindex("<script>") and all(f"hit('{k}')" in text for k in ("visit", "start", "done"))
               and 'id="visitNote" hidden' in text, f"{name} 이 방문·이메일 칸·신청을 세지 않거나 처리방침 한 줄이 없다")
    js = ROOT / "assets" / "visit.js"
    script = """
const V=require(process.argv[1]);const sent=[];global.Image=class{set src(u){sent.push(u)}};
const run=(code,host,bot)=>{sent.length=0;global.document={querySelector:()=>({content:code}),getElementById:()=>null};
 global.location={hostname:host};Object.defineProperty(global,'navigator',{value:{webdriver:bot},configurable:true});
 const hit=V.counter('sub','ig-littly');hit('visit');hit('visit');hit('start');hit('done');return sent.map(u=>u.replace(/&rnd=.*/,''))};
console.log(JSON.stringify({off:run('','vetnam555-del.github.io',false),local:run('abc','127.0.0.1',false),bot:run('abc','vetnam555-del.github.io',true),
 bad:run('a"b.evil','vetnam555-del.github.io',false),on:run('abc','vetnam555-del.github.io',false),
 ch:['ig','ig-dm','ig-littly','letter_top','share','calc','quiz','search','threads','web','direct','weird<x>'].map(V.channel),
 g:['https://l.instagram.com/','https://litt.ly/','https://search.naver.com/x','https://vetnam555-del.github.io/edit-h-archive/','https://notlitt.ly.example.com/',''].map(r=>V.guess(r,'direct'))}));"""
    proc = subprocess.run(["node", "-e", script, str(js)], capture_output=True, text=True)
    expect(proc.returncode == 0, f"visit.js 실행 실패: {proc.stderr[-300:]}")
    got = json.loads(proc.stdout)
    expect(got["off"] == got["local"] == got["bot"] == got["bad"] == [], f"집계를 끈 상태·시험 주소·자동 브라우저에서도 보낸다: {got}")
    expect(got["on"] == [f"https://abc.goatcounter.com/count?p=%2Fsub%2F{p}" for p in ("visit%2Flittly", "start", "done")], f"보내는 주소: {got['on']}")
    expect(got["ch"] == ["ig", "ig", "littly", "letter", "share", "gift", "gift", "search", "threads", "web", "direct", "etc"]
           and set(got["ch"]) == set(vc.CHANNELS), f"들어온 길 이름이 수집기와 다르다: {got['ch']}")
    expect(got["g"] == ["ig", "littly", "search", "web", "direct", "direct"], f"이전 페이지로 짐작한 길: {got['g']}")
    cfg = {"visit_counter": {"goatcounter": "abc"}}
    asked = []
    fake = {"/sub/visit/ig": 30, "/sub/visit/littly": 9, "/home/visit/web": 4, "/sub/start": 5, "/home/start": 1, "/sub/done": 2}
    v = vc.collect(cfg, dt.date(2026, 12, 30), get=lambda u: asked.append(u) or fake.get(u.split("/counter/")[1].split(".json")[0], 0))
    expect(vc.collect({}) is None and all(u.endswith("?start=2026-12-24") for u in asked) and v["sub"] == {"visit": {"ig": 30, "littly": 9}, "start": 5, "done": 2}, f"수집: {v}")
    expect("방문 **43**(구독 페이지 39 · 첫 화면 4) → 이메일 칸 누름 **6** → 신청 **2** · 들어온 길: 인스타 30 · 리틀리 9 · 지난 호 4" in vc.line(v), vc.line(v))
    part = {"days": 7, "sub": {"visit": {"ig": 3}, "start": 1}, "home": {"visit": {}, "start": 0, "done": 0}}
    expect("방문 **3**(구독 페이지 3 · 첫 화면 0) → 이메일 칸 누름 **1** → 신청 미측정" in vc.line(part), f"빠진 칸을 0 으로 말한다: {vc.line(part)}")
    snap = {"collected_at": "t", "issues": {}, "visits": None}
    expect("아직 재지 않음" in collect_metrics.summary_md(snap) and "방문 수" not in collect_metrics.summary_md({k: x for k, x in snap.items() if k != "visits"}),
           "성과표에 방문 수 줄이 없거나, 재기 전 스냅숏에도 붙는다")
    return f"집계 {'켜짐' if code else '꺼짐(코드 없음)'}"


def t_server_clock():
    """신청한 때를 서버 시계로(2026-12-28~, assets/clock.js): 적은 두 시각 사이에 실제로 누른 때가 늘 들고, 못 재면 빈 값이고 신청은 그대로 간다. 세 페이지가 폼마다 꼭 한 번 싣는다.
    그 값으로 구독 직후의 해지는 지키고 해지 직후의 재구독은 살리는지도 본다."""
    import email
    import itertools
    import sync_subscribers as ss
    for name in ("index.html", "subscribe.html", "unsubscribe.html"):
        page = (ROOT / name).read_text(encoding="utf-8")
        expect(name == "unsubscribe.html" or "다음 날 아침에도 없으면 한 번 더 신청하거나" in page, f"{name}: 앞뒤를 가릴 수 없어 빠진 재구독을 되살릴 길(한 번 더 신청)이 안 적혀 있다")
        expect(page.find('src="assets/clock.js"') in range(1, page.rindex("<script>")), f"{name}: 신청한 때를 재는 clock.js 를 스크립트보다 먼저 부르지 않는다")
    script = """
const fs=require('fs'), settle=()=>new Promise(r=>setTimeout(r,0)), pages=process.argv.slice(1), mark='2026-12-28T01:00:05.300Z/2026-12-28T01:00:05.900Z', site='https://edith.test/';
async function press(name,how,search='',hops=2){   // search 를 단 주소로 열어 신청 단추를 누르고, 번호가 붙은 링크를 따라 다음 화면에서도 누른다. how: ok 재고 나서 값이 옴 · blank 못 잼 · none clock.js 를 못 불러옴 · refused 접수처가 거절해 한 번 더 누름
  const html=fs.readFileSync(name,'utf8'), code=html.slice(html.lastIndexOf('<script>')+8,html.lastIndexOf('</script>')), by={}, sent=[], early=[]; let ready;
  const box=html.slice(html.indexOf('<form'),html.indexOf('</form>')), attr=(tag,k)=>(tag.match(new RegExp(' '+k+'="([^"]*)"'))||[])[1];
  const $=id=>by[id]=by[id]||{value:'',dataset:{},addEventListener(k,f){this['on'+k]=f;},focus(){},reportValidity:()=>true};
  const open=box.slice(0,box.indexOf('>')), form=$(attr(open,'id')), fields=box.match(/<(input|textarea)[^>]*>/g).map(x=>[attr(x,'name'),attr(x,'id'),attr(x,'value')||'']);
  Object.assign(form,{action:attr(open,'action')}).dataset.also=attr(open,'data-also'); fields.forEach(([,id,v])=>{if(id)$(id).value=v;}); $('okGift'); $('errorMsg').hidden=true;
  class Form{constructor(){this.rows=fields.map(([k,id,v])=>[k,id?$(id).value:v]);} append(k,v){this.rows.push([k,v]);}}
  const links=html.match(/<a [^>]*href="[^"]*"/g).map(x=>attr(x,'href')).map(raw=>({raw,href:new URL(raw,site).href})), ways=()=>links.map(a=>new URL(a.href,site).href);   // 브라우저처럼 href 를 읽으면 온 주소다
  const all=s=>links.filter(a=>s.split(', ').some(x=>x.startsWith('a[href^="')&&a.raw.startsWith(x.slice(9,-2))));
  const post=(url,o)=>o&&o.method==='POST'?(sent.push([url,o.body]),Promise.resolve({ok:how!=='refused'||early.length>1,json:async()=>({ok:true})})):new Promise(()=>{});
  const clock=how==='none'?undefined:f=>{ready=f;}, doc={getElementById:$,querySelector:()=>null,querySelectorAll:all,referrer:''};
  new Function('window','document','location','localStorage','fetch','FormData','EdithClock',code)({EdithClock:clock,matchMedia:()=>({matches:true})},doc,{search},{getItem:()=>null,setItem(){}},post,Form,clock);
  do{ $('email').value='b@example.com'; form.onsubmit({preventDefault(){}}); await settle(); early.push([sent.length,$('submitBtn').disabled,ways().some(x=>/after=/.test(x))]); if(ready)ready(how==='blank'?'':mark); await settle(); }while(!$('errorMsg').hidden&&early.length<2);
  const next=[...new Set(ways())].filter(x=>hops&&/after=/.test(x)).map(x=>new URL(x)).map(u=>press(pages.find(p=>p.endsWith(u.pathname)),'ok',u.search,hops-1));
  return {name:name.split('/').pop(),how,urls:[form.action,form.dataset.also].filter(Boolean),early,sent:sent.map(([u,b])=>[u,b.rows]),done:$('successMsg').hidden===false&&form.hidden,ways:links.map((a,i)=>[a.raw,ways()[i]]),next:await Promise.all(next)};}
Promise.all([...pages.flatMap(n=>['ok','blank','none','refused'].map(h=>press(n,h))),...pages.slice(0,2).flatMap(n=>['2026%0Aemail:x','abc','a'.repeat(41)].map(x=>press(n,'ok','?after='+x)))]).then(r=>console.log(JSON.stringify(r)));"""
    proc = subprocess.run(["node", "-e", script, *(str(ROOT / n) for n in ("index.html", "subscribe.html", "unsubscribe.html"))], capture_output=True, text=True)
    expect(proc.returncode == 0, f"신청 화면의 스크립트 실행 실패: {proc.stderr[-300:]}")
    mark, *pressed = "2026-12-28T01:00:05.300Z/2026-12-28T01:00:05.900Z", *json.loads(proc.stdout)
    pressed, junk, numbers = pressed[:12], pressed[12:], []
    for g in junk:
        expect("after_unsub" not in dict(g["sent"][0][1]) and not g["next"], f"{g['name']}: 주소에 적힌 아무 글이나 신청에 싣거나 다음 화면으로 넘긴다")
    for name in ("index.html", "subscribe.html"):
        expect("이어 신청하면 어느 거부 신청 뒤에 낸 것인지도 같이 받아요" in (ROOT / name).read_text(encoding="utf-8"), f"{name}: 어느 해지에 이어 낸 신청인지 같이 받는다고 알리지 않는다")
    for g in pressed:
        name, times = g["name"], 1 + (g["how"] == "refused")
        expect(len(g["urls"]) == 1 + (name == "unsubscribe.html") and [u for u, _ in g["sent"]] == g["urls"] * times and g["done"], f"{name}({g['how']}): 폼마다 한 번씩 보내지 않는다 {g}")
        expect(g["early"] == [[len(g["urls"]) * (k if g["how"] != "none" else 1), True, g["how"] == "none" and name == "unsubscribe.html"] for k in range(times)],
               f"{name}({g['how']}): 재는 동안 먼저 보내거나, 단추를 또 누를 수 있거나, 해지가 되기 전에 다시 구독하는 링크부터 바꾼다 {g['early']}")
        mine = {dict(rows)["press_id"] for _, rows in g["sent"]}
        expect(len(mine) == times, f"{name}({g['how']}): 한 번 누른 신청이 폼마다 다른 번호로 가거나, 다시 눌러도 같은 번호로 간다 {mine}")
        numbers += mine
        for _, rows in g["sent"]:
            expect(len(rows) == len(dict(rows)) and "after_unsub" not in dict(rows) and dict(rows)["pressed_between"] == (mark if g["how"] in ("ok", "refused") else "") and dict(rows)["email"] == "b@example.com",
                   f"{name}({g['how']}): 신청에 잰 때가 안 실리거나 두 번 실린다 — 곧바로 다시 구독한 것을 가릴 수 없다 {rows}")
        if name == "unsubscribe.html":   # 해지를 마친 화면에서 첫 화면이나 구독 페이지로 이어 가 다시 구독하면, 받아들여진 해지의 번호가 신청에 실린다
            off = dict(rows)["press_id"]
            expect(ss._PRESS.findall(f"press_id:\n{off}\n") == ss._AFTER.findall(f"after_unsub:\n{off}\n") == [off], f"{name}: 구독 반영이 못 읽는 번호를 싣는다 {off}")
            for raw, way in g["ways"]:
                path, _, spot = raw.partition("#")
                ours = f"{'&' if '?' in path else '?'}after={off}" if path.startswith(("index.html", "subscribe.html")) else ""
                expect(way == (raw if "//" in raw else f"https://edith.test/{path}{ours}{'#' * bool(spot)}{spot}"), f"{name}({g['how']}): 해지를 마친 화면의 링크가 이상하다 {raw} → {way}")
            back = [*g["next"], *(x for y in g["next"] for x in y["next"])]   # 첫 화면과 구독 페이지 사이를 오간 것까지
            expect({x["name"] for x in g["next"]} == {"index.html", "subscribe.html"} and all(x["next"] for x in g["next"]), f"{name}({g['how']}): 해지를 마친 화면에서 첫 화면과 구독 페이지로 이어 가거나 둘 사이를 오가면 번호가 끊긴다")
            for x in back:
                expect([v for k, v in x["sent"][0][1] if k == "after_unsub"] == [off] and x["done"], f"{name}({g['how']}) → {x['name']}: 이어서 다시 구독해도 어느 해지 뒤인지 안 실린다 {x['sent']}")
            numbers += [dict(x["sent"][0][1])["press_id"] for x in back]
        else:
            expect(not g["next"], f"{name}: 해지와 상관없는 신청에 해지의 번호를 넘긴다")
    expect(len(set(numbers)) == len(numbers), "다른 신청이 같은 번호로 간다")
    script = """
const src=require('fs').readFileSync(process.argv[1],'utf8'), D=Date, zero=D.parse('2026-12-28T01:00:00Z'), settle=()=>new Promise(r=>setImmediate(r));
async function press(o){   // 01:00 에서 open 밀리초에 페이지를 열고 tap 밀리초에 누른다. 진짜 시각 t 를 따로 두고, 기기 시계는 skew 만큼 틀리게, 잠든 동안 performance 는 멈추게 한다. 다시 재느라 늦게 부를 수 있어 9초 뒤까지 본다
  let t=zero+o.open, slept=0, moved=0; const opened=t, asks=[], jobs=[], on={}, win={}, said=[], coarse=x=>o.coarse?Math.floor(x/o.coarse)*o.coarse:x;
  const later=(fn,ms)=>{jobs.push([t+ms,fn]); jobs.sort((a,b)=>a[0]-b[0]);};
  const until=async end=>{for(await settle();jobs.length&&jobs[0][0]<=end;await settle()){const [when,fn]=jobs.shift(); t=Math.max(t,when); try{fn();}catch(e){if(o.fail!=='throw')throw e;}} t=end;};
  const page={hidden:false,addEventListener:(k,f)=>{on[k]=f;}}; class Clock extends D{} Clock.now=()=>Math.floor(coarse(t+(o.skew||0)+moved));
  const site=(url,opt)=>{const [up,down]=o.trip, n=asks.push([url,opt.method,opt.cache,opt.referrerPolicy]); if(o.fail==='throw')throw Error('x');
    return new Promise((ok,no)=>{if(o.fail==='wait')return; if(o.fail==='reject'||n<=(o.lost||0))return later(no,up+down);
      const date=new D(Math.floor((t+up)/1000)*1000).toUTCString(); later(()=>ok({headers:{get:()=>o.fail==='none'||n<=(o.bare||0)?null:date}}),up+down);});};
  new Function('window','fetch','performance','Date','setTimeout','document',src)(win,site,{now:()=>coarse((t-opened-slept)*(1+(o.drift||0)))},Clock,later,page);
  if(o.at){await until(zero+o.at); slept=o.sleep||0; t+=slept; moved=o.moved||0; if(o.wake)on.visibilitychange(); if(o.touch)on.focusin();}   // at 에 잠들었다 깨거나, 기기 시각을 다시 맞추거나, 이메일 칸을 누른다
  await until(zero+o.tap); const tap=t; win.EdithClock(text=>said.push([text,t-tap]));
  if(o.leave){await until(tap+o.leave); page.hidden=true; on.visibilitychange(); await until(tap+4000); page.hidden=false; on.visibilitychange();} await until(tap+9000);   // 누르고 leave 밀리초 뒤에 화면을 떠났다 돌아온다
  const [text,wait]=said[0], at=text.split('/').map(D.parse); return {text,wait,times:said.length,asks:asks,before:tap-at[0],after:at[1]-tap};}
Promise.all(JSON.parse(process.argv[2]).map(press)).then(r=>console.log(JSON.stringify(r)));"""
    hour, opens, fast = 3600_000, (0, 1, 500, 999.9), ((0, 0), (10, 10), (0, 40))
    usual = [dict(open=o, tap=o + wait, trip=trip, skew=skew, coarse=coarse) for o in opens for trip in (*fast, (150, 700), (900, 50)) for wait in (30, 1500, 9000.6) for skew, coarse in ((.2, 0), (-hour, 0), (90_000, 100))]
    # asks: 시각을 물어야 하는 횟수. 처음 4 + 잠들었다 깨거나 처음에 못 재고 칸을 누르면 4 + 누를 때 못 쟀거나 두 시계가 어긋나 있으면 4
    odd = [dict(open=0, tap=x["at"] + x.get("sleep", 0) + 2000, trip=(10, 10), asks=n, **x) for n, x in (
        *((4, {"at": 400, "moved": moved}) for moved in (hour, -hour)), (8, {"at": 5000, "sleep": hour, "wake": 1}), (8, {"at": 5000, "sleep": hour, "moved": hour, "wake": 1}),
        (8, {"at": 5000, "lost": 4, "touch": 1}), (4, {"at": 5000, "touch": 1}), *((8, {"at": 5000, "moved": moved}) for moved in (hour, -hour)), (8, {"at": 5000, "sleep": hour}),
        (12, {"at": 5000, "sleep": hour, "moved": -hour, "wake": 1}))]
    odd += [dict(open=0, tap=6 * hour, trip=(10, 10), drift=d) for d in (5e-5, -5e-5)]   # 여섯 시간 열어 둔 탭: performance 가 1초 남짓 빠르거나 느려진다
    odd += [dict(open=901, tap=2401, trip=(99, 0), skew=90_099, coarse=100), *(dict(open=0, tap=9000, trip=(10, 10), **x) for x in ({"lost": 2}, {"bare": 1}))]   # 뭉갠 시계가 앞뒤로 가장 크게 어긋날 때 · 답을 두 번 놓침 · 답 하나에 시각이 없음
    odd += [dict(open=0, tap=9000, trip=(10, 10), asks=8, leave=300)]   # 이미 쟀으면 떠나도 두 번 보내지 않는다
    odd += [dict(open=0, tap=9000, trip=trip, lost=n, asks=8) for trip in ((10, 10), (800, 800)) for n in (4, 5)]   # 페이지를 열 때 하나도 못 읽었으면 누를 때 다시 잰다
    none = [dict(open=0, tap=9000, trip=(10, 10), asks=8, none=2000, **x) for x in (*({"fail": f} for f in ("throw", "reject", "wait", "none")), {"lost": 8})]
    none += [dict(open=0, tap=9000, trip=(10, 10), asks=12, none=300, leave=300, fail="wait")]   # 다시 재는 사이 화면을 떠나면 그때 보낸다(뒤로 간 화면은 멈춰 2초 뒤가 안 올 수 있다)
    none += [dict(open=0, tap=30, trip=(1500, 900), asks=8, none=2000)]   # 답이 2.4초 걸려 기다리다 말고 보낸 뒤에 온다 — 두 번 보내면 안 된다
    # 두 신청을 각각 다른 페이지에서 낸다. 앞에 낸 것, 뒤에 낸 것 → (누른 때, 연 때, 오가는 데 걸린 때). 여는 때는 그 초의 처음이거나 끝
    begins, shut = (0, 999), ((0, 90), (0, 130))
    stay = [((a, edge - 15000, shut[0]), (a + gap, edge_u - 12000, shut[1])) for gap in (100, 200, 300, 400, 500, 1000, 2000, 5000) for a in range(5050, 6000, 100) for edge in begins for edge_u in begins]
    slow = ((0, 1000), (1000, 0), (50, 50))   # 응답이 1초씩 걸리면 폭이 1.5초라 3초는 떨어져야 가린다
    come = [((a, edge - 15000, trip), (a + gap, edge_u - 12000, trip_s)) for gap, trips in ((1000, slow[2:]), (3000, slow), (5000, slow)) for a in (5000, 5400, 5999) for edge in begins for edge_u in begins for trip in trips for trip_s in trips]
    # 재검수에서 받은 것: 해지 페이지의 응답이 3.6초 걸려 폭이 넓지만, 재구독하기 2초 넘게 전에 해지 알림이 와 있다. 페이지를 여는 때를 고루 바꾼다
    known = [((at, edge - 12000, trip), (back, edge_u - 15000, (0, down))) for at, trip, back, down in ((5300, (0, 140), 6500, 300), (5100, (3000, 600), 9000, 100), (5100, (3000, 600), 9000, 350), (5100, (3000, 600), 10500, 350), (5100, (3000, 600), 8200, 100))
             for edge in range(0, 1000, 250) for edge_u in range(0, 1000, 250)]
    taps = sorted({p for pair in stay + come + known for p in pair})
    cases = [*usual, *odd, *none, *(dict(tap=tap, open=o, trip=trip) for tap, o, trip in taps)]
    proc = subprocess.run(["node", "-e", script, str(ROOT / "assets" / "clock.js"), json.dumps(cases)], capture_output=True, text=True)
    expect(proc.returncode == 0, f"clock.js 실행 실패: {proc.stderr[-300:]}")
    got = json.loads(proc.stdout)
    for case, g in zip(cases, got):
        there, wait = sum(case["trip"]), case["tap"] - case["open"]
        asks = case.get("asks", 8 if there > wait else 4)
        expect(g["times"] == 1 and len(g["asks"]) == asks, f"신청을 한 번만 보내지 않거나, 서버 시각을 {asks}번 묻지 않는다: {case} → {g}")
        if case.get("none"):
            expect(g["text"] == "" and g["wait"] == case["none"], f"못 쟀는데 값을 적거나, 2초(화면을 떠나면 그때)까지만 기다리고 보내지 않는다: {case} → {g}")
            continue
        again = there > wait or "asks" in case and not (case.get("touch") or case.get("leave") or case.get("wake") and asks == 8 or asks == 4)   # 누를 때 다시 잰다
        expect(0 < g["wait"] <= there + 250 * max(0, case.get("lost", 0) - 4) if again else g["wait"] == 0, f"이미 쟀는데 기다리게 하거나, 첫 답이 왔는데 더 기다린다: {case} → {g}")
        whole = wait > 750 + there and not again and not any(case.get(k) for k in ("coarse", "moved", "lost", "bare"))   # 네 번을 다 읽고 눌렀다
        wide = (460 if whole else 1450) + there + abs(case.get("drift", 0)) * wait
        expect(g["text"] and min(g["before"], g["after"]) >= 0 and g["before"] + g["after"] <= wide and ss._PRESSED.search(f"pressed_between:\n{g['text']}\n"), f"적은 두 시각 사이에 누른 때가 없거나 폭이 넓다: {case} → {g}")
    expect(all(a == ["manifest.json", "HEAD", "no-store", "no-referrer"] for g in got for a in g["asks"]), "묵은 답을 받거나, 받는 사람 이메일이 든 페이지 주소를 같이 보낸다")

    def heard(kind, tap, late, text):
        """tap 에 누른 신청의 알림이 late 밀리초 뒤에 왔을 때 읽은 것. 메일함은 받은 시각의 초 아래를 버린다."""
        sent, at = (dt.datetime(2026, 12, 28, 1, tzinfo=dt.timezone.utc) + dt.timedelta(milliseconds=x) for x in (tap, (tap + late) // 1000 * 1000))
        msg = email.message_from_string(f"From: noreply@formspree.io\n\n{'un' * (kind == 'unsub')}subscribed_at:\n{sent:%Y-%m-%dT%H:%M:%S}.{tap % 1000:03d}Z\n\npressed_between:\n{text}\n\nSubmitted {sent:%I:%M %p - %d %B %Y}\n")
        return (tap + late, kind, "b@example.com", *ss._asked_at(msg, kind, at))

    def read(*batches):
        """알림을 이 차례로 읽으면 끝에 (명단에 있나, 가릴 수 없다고 남겼나)."""
        on, held, done = None, False, []
        for new in batches:
            for _, k, _ in ss.latest_only(new, done):
                on, held = {"sub": True, "unsub": False}.get(k, on), held or k == "hold"
            done += new
        return on, held
    text = dict(zip(taps, (g["text"] for g in got[-len(taps):])))
    for pairs, first, then, lates in ((stay, "sub", "unsub", ((9000, x) for x in (500, 600, 800, 1000, 1500, -500))), (come, "unsub", "sub", ((500, 900), (700, 500), (3700, 500))), (known, "unsub", "sub", ((700, 1000),))):   # -500: 메일함 시계가 1초 느릴 때
        for late, (p, q), known_p, known_q in itertools.product(list(lates), pairs, (1, 0), (1, 0)):   # 메일함이 적은 초로 해지를 앞당겨 보면 0.1~0.3초 앞의 구독이 이겼다(2026-12-28 재검수에서 400가지 가운데 9가지)
            a, b = heard(first, p[0], late[0], text[p] * known_p), heard(then, q[0], late[1], text[q] * known_q)   # 0 = 못 잰 쪽
            ends = {read(*batches) for batches in ([[a, b]], [[b, a]], [[a], [b]], [[b], [a]])}
            fine = [{(then == "sub", False)}] + [{(False, True)}] * (then == "unsub" or not (known_p and known_q))   # 뜻대로 됨. 해지가 나중이거나 못 쟀으면 해지로 두고 로그에 남겨도 된다
            expect(ends in fine,
                   f"{(q[0] - p[0]) / 1000}초 뒤에 {'다시 구독' if then == 'sub' else '해지'}했는데 거꾸로 읽는다: {p} {text[p] * known_p} → {q} {text[q] * known_q}, 알림 {late}밀리초 뒤 {ends}")
    return f"누른 때를 늘 품음 {len(usual + odd)}가지 · 구독 직후의 해지 {len(stay) * 6}가지 · 해지 1초 뒤의 재구독 {len(come) * 3 + len(known)}가지(저마다 한쪽·양쪽을 못 쟀을 때까지) · 누를 때 못 쟀으면 다시 재고 2초 뒤에는 빈 값으로 · 세 페이지가 폼마다 한 번씩"


def t_gift():
    """구독 선물(E5): 페이지가 데이터와 맞고(build_gift.py 를 다시 돌렸는지), 기간 안의 환영 메일에 링크가 들어가는지."""
    import build_gift
    from edith.gift import active_gift
    g = (load_config().get("gift") or {})
    if not g.get("slug"):
        return "선물 없음"
    data = json.loads((AUTOMATION / "gifts" / f"{g['slug']}.json").read_text(encoding="utf-8"))
    page = ROOT / "gift" / f"{g['slug']}.html"
    expect(page.exists() and page.read_text(encoding="utf-8") == build_gift.render(data, load_config()["site_url"].rstrip("/")),
           f"gift/{g['slug']}.html 이 데이터와 다르다 — python3 automation/build_gift.py 를 다시 돌리세요")
    for grp in data["groups"]:
        for it in grp["items"]:
            expect((ROOT / f"{it['issue']}.html").exists(), f"선물 항목 '{it['do']}' 의 호 {it['issue']} 가 없다")
    sub = (ROOT / "subscribe.html").read_text(encoding="utf-8")
    home = (ROOT / "index.html").read_text(encoding="utf-8")
    spans = {(x["from"], x["until"], f"gift/{x['slug']}.html") for x in [g, *(g.get("history") or [])]}
    for name, text in (("subscribe.html", sub), ("index.html(첫 화면 구독)", home)):
        boxes = re.findall(r'<div class="gift" data-from="([^"]+)" data-until="([^"]+)" data-url="([^"]+)" data-name="([^"]+)"( hidden)?>(.*?)</div>', text)
        expect(any(b[:2] == (g["from"], g["until"]) for b in boxes) and {b[:3] for b in boxes} <= spans,
               f"{name} 선물 상자 날짜·주소가 config.gift 와 다르다: {[b[:3] for b in boxes]}")
        expect(all((ROOT / b[2]).exists() and f"<b>{b[3]}</b>" in b[5] for b in boxes), f"{name}: 신청 뒤에 열리는 선물이 상자에 적힌 선물과 다르다")
        expect(all(b[4] for b in boxes[1:]) and ".gift[hidden]" in text, f"{name}: 다음 선물 상자가 처음부터 보인다(스크립트가 날짜로 연다)")
    if data.get("calendar"):   # 달력이 든 판(2027-01-01~) — 달력 파일도 데이터와 같고, 날짜·쉬는 날 수가 맞다
        from edith import gift_v2
        cal = ROOT / "gift" / f"{g['slug']}.ics"
        expect(cal.exists() and cal.read_bytes().decode("utf-8") == gift_v2.ics(data), f"gift/{g['slug']}.ics 가 데이터와 다르다 — build_gift.py 를 다시 돌리세요")
        expect(all(len(row.encode()) <= 75 for row in gift_v2.ics(data).split("\r\n")) and gift_v2.ics(data).count("BEGIN:VEVENT") == len(data["calendar"]),
               "달력 파일이 규격(한 줄 75바이트·일정 수)에 안 맞는다")
        dates = [c["date"] for c in data["calendar"]]
        expect(dates == sorted(set(dates)) and all(c.get("end", c["date"]) >= c["date"] for c in data["calendar"]), "달력 날짜 순서가 뒤바뀌거나 겹친다")
        expect(all((ROOT / f"{c['issue']}.html").exists() for c in data["calendar"] if c.get("issue")), "달력 줄의 호가 없다")
    gift = active_gift(g["from"])
    expect(gift and gift["url"].endswith(f"/gift/{g['slug']}.html"), "기간 첫날에 선물이 켜져야 한다")
    import sync_subscribers
    tz = now_kst().tzinfo
    y, m, d = map(int, g["from"].split("-"))
    msg = sync_subscribers.welcome_message("a@example.com", "b@example.com", load_config(), now=dt.datetime(y, m, d, 7, 10, tzinfo=tz))
    expect(gift["url"] in msg.get_body(preferencelist=("plain",)).get_content(), "환영 메일에 선물 링크가 없다")
    # 아직 안 지난 항목만 센다(2026-11-06~ — 11/05 구독 길 점검: 첫 화면·캡션은 '18가지'였는데 3가지는 10월에 끝났다). 그 전 날짜는 모두(지난 캡션 그대로)
    from edith import gift as gift_mod
    from edith import site as site_mod
    every = gift_mod.items(data)
    for it in every:
        expect(not it.get("until") or (re.fullmatch(r"\d{4}-\d{2}-\d{2}", it["until"]) and it["until"] <= g["until"]),
               f"선물 항목 '{it['do']}' 의 until 이 날짜(YYYY-MM-DD, 선물 기간 안)가 아니다: {it.get('until')}")
    for day in (max(g["from"], gift_mod.LIVE_FROM), (dt.date.fromisoformat(g["from"]) + dt.timedelta(days=40)).isoformat(), g["until"]):
        live = gift_mod.live_items(data, day)
        expect((active_gift(day) or {}).get("count") == (len(live) or None), f"{day} 선물 가짓수가 남은 항목 수({len(live)})와 다르다")
        expect(all(not it.get("until") or it["until"] >= day for it in live), f"{day}: 지난 항목을 남은 것으로 센다")
    # 지난 판(history, 2026-11-22 운영자 '업데이트해 줘' → 4분기 판을 연말 판으로): 그 기간 날짜는 그때 선물 그대로, 기간이 겹치지 않는다
    hist = g.get("history") or []
    for h in hist:
        expect((ROOT / "gift" / f"{h['slug']}.html").exists() and h["until"] < g["from"], f"지난 선물 {h['slug']} 페이지가 없거나 기간이 지금 판과 겹친다")
        expect((active_gift(h["from"]) or {}).get("slug") == h["slug"] and (active_gift(h["until"]) or {}).get("slug") == h["slug"],
               f"지난 선물 {h['slug']} 기간의 날짜가 그 선물을 돌려주지 않는다(지난 캡션·환영 메일이 바뀐다)")
    q4 = next((h for h in [g, *hist] if h["from"] <= gift_mod.LIVE_FROM <= h["until"]), None)
    if q4:   # 가짓수 세기 시작일(LIVE_FROM) 규칙은 그날 나눠 주던 판으로 본다
        q4_data = json.loads((AUTOMATION / "gifts" / f"{q4['slug']}.json").read_text(encoding="utf-8"))
        q4_every = gift_mod.items(q4_data)
        before = (dt.date.fromisoformat(gift_mod.LIVE_FROM) - dt.timedelta(days=1)).isoformat()
        if q4["from"] <= before:
            expect(active_gift(before)["count"] == len(q4_every), "LIVE_FROM 전 날짜는 모두 세야 한다(게시된 캡션을 다시 빌드해도 같게)")
        expect(any(it.get("until") and it["until"] < gift_mod.LIVE_FROM for it in q4_every)
               and active_gift(gift_mod.LIVE_FROM)["count"] < len(q4_every), "10월에 끝난 항목이 LIVE_FROM 부터 빠지지 않는다")
    html_page = page.read_text(encoding="utf-8")
    cal_rows = len(data.get("calendar") or [])
    expect(html_page.count("data-until=") == sum(1 for it in every if it.get("until")) + cal_rows and "li[data-until]" in html_page
           and (cal_rows or '<span id="n">' in html_page), "선물 페이지가 지난 항목을 숨기지 못한다(data-until·숨김 스크립트·가짓수 칸)")
    expect(cal_rows or f"if (today < '{gift_mod.LIVE_FROM}') return;" in html_page,
           "선물 페이지가 가짓수 세기 시작일(LIVE_FROM) 전부터 숨긴다 — 그날 환영 메일·캡션의 'N가지'와 페이지가 어긋난다(Codex 리뷰)")
    expect(not cal_rows or (gift["count_text"] == "" and "가지)" not in site_mod.reel_letter(g["from"]) and gift["title"] in site_mod.reel_letter(g["from"])),
           "달력이 든 선물 이름 뒤에 '(N가지)'가 붙는다")
    for name, text in (("index.html", home), ("subscribe.html", sub)):
        boxes = re.findall(r'<div class="gift" [^>]*>(.*?)</div>', text, re.DOTALL)
        expect(boxes and not any(re.search(r"\d+\s*가지", re.sub(r"<[^>]+>", "", b)) for b in boxes),
               f"{name} 선물 상자에 가짓수를 박아 두었다 — 항목이 지나면 틀린 숫자가 된다(가짓수는 캡션·환영 메일이 그날 센다)")
    # 릴스·웹툰 끝 '구독하면 받는 것'(PROMO_FROM~): 카드 릴스 캡션·끝 장 문구, AI 릴스·웹툰 캡션의 그 줄은 qa 숫자 대조에서 뺀다
    start = gift_mod.PROMO_FROM
    prev = (dt.date.fromisoformat(start) - dt.timedelta(days=1)).isoformat()
    from edith import content as content_mod
    d = dict(content_mod.load(daily_issues(1)[0]))
    letter = site_mod.reel_letter(start)
    expect(letter in site_mod.reel_caption(dict(d, date=start)) and site_mod.reel_letter(prev) not in site_mod.reel_caption(dict(d, date=prev)),
           "카드 릴스 캡션의 '구독하면 받는 것' 줄이 시작일부터만 붙지 않는다")
    expect(f"({active_gift(start)['count']}가지)" in letter and active_gift(start)["title"] in letter, f"릴스 줄에 선물 이름·남은 가짓수가 없다: {letter}")
    expect(gift_mod.screen_line(prev) == "숫자·출처 전문은 프로필 링크 뉴스레터에서" and active_gift(start)["short"] in gift_mod.screen_line(start)
           and not re.search(r"\d", gift_mod.screen_line(start) + gift_mod.screen_line(start, short=True)),
           "끝 장 문구가 시작일 전엔 그대로, 뒤엔 숫자 없이 선물 이름이어야 한다")
    sys.path.insert(0, str(AUTOMATION / "pilots" / "ai_reel"))
    import qa
    with tempfile.TemporaryDirectory() as tmp:
        cap = Path(tmp) / "comic_caption.txt"
        cap.write_text(f"오늘 소식\n이 그림은 AI로 만들었어요.\n{letter}\n#EDITH\n", encoding="utf-8")
        body = qa.caption_texts(cap, skip=qa.promo_lines(start))[0][0][1]
        expect(letter not in body and qa.promo_lines(prev) == [], "qa 가 '구독하면 받는 것' 줄을 숫자 대조에서 빼지 않는다(시작일 전엔 빼지 않는다)")
        cap.write_text(f"이 그림은 AI로 만들었어요.\n{letter.replace('가지)', '가지 넘게)')}\n", encoding="utf-8")
        expect("넘게" in qa.caption_texts(cap, skip=qa.promo_lines(start))[0][0][1], "손으로 바꾼 선물 줄까지 숫자 대조에서 뺀다")
    # 2026-11-09~ 그 줄은 캡션 둘째 줄(첫 줄 바로 다음) — 릴스 탭·피드는 캡션 첫 1~2줄만 보인다(11/08 주간 루틴)
    top = site_mod.LETTER_TOP_FROM
    before_top = (dt.date.fromisoformat(top) - dt.timedelta(days=1)).isoformat()
    new_lines = site_mod.reel_caption(dict(d, date=top)).splitlines()
    old_lines = site_mod.reel_caption(dict(d, date=before_top)).splitlines()
    expect(new_lines[1] == site_mod.reel_letter(top) and new_lines.count(site_mod.reel_letter(top)) == 1 and new_lines[2] == "",
           "카드 릴스 캡션의 '구독하면 받는 것' 줄이 LETTER_TOP_FROM 부터 둘째 줄(첫 줄 바로 다음)에 한 번만 오지 않는다")
    expect(before_top >= gift_mod.PROMO_FROM and old_lines[1] == "" and site_mod.reel_letter(before_top) in old_lines[2:],
           "LETTER_TOP_FROM 전 날짜 카드 릴스 캡션 순서가 바뀌었다(게시된 캡션을 다시 빌드해도 같아야 한다)")
    with tempfile.TemporaryDirectory() as tmp:
        cap = Path(tmp) / "reel_ai_caption.txt"
        top_letter = qa.promo_lines(top)[0]
        cap.write_text(f"오늘 소식 첫 줄\n{top_letter}\n\n① 소식\n이 영상은 AI로 만들었어요.\n#EDITH\n", encoding="utf-8")
        ok = qa.letter_top(cap, top)
        cap.write_text(f"오늘 소식 첫 줄\n\n① 소식\n{top_letter}\n이 영상은 AI로 만들었어요.\n#EDITH\n", encoding="utf-8")
        bad, old = qa.letter_top(cap, top), qa.letter_top(cap, before_top)
        expect(ok == [] and len(bad) == 1 and "둘째 줄" in bad[0] and old == [],
               "qa 가 AI 릴스·웹툰 캡션의 '구독하면 받는 것' 줄 자리(LETTER_TOP_FROM~ 둘째 줄)를 보지 않는다(전 날짜는 보지 않는다)")
    return (f"{gift['title']} {gift['count']}가지 · {gift_mod.LIVE_FROM}~ 남은 것 {active_gift(gift_mod.LIVE_FROM)['count']}가지 · "
            f"릴스·웹툰 구독 한 줄({top}~ 둘째 줄)")


def _png_stub(w, h):
    """크기만 읽히는 PNG 머리 — common.image_size 가 읽는 24바이트(표지 크기 검사용 시험 사진)."""
    return b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR" + w.to_bytes(4, "big") + h.to_bytes(4, "big")


def t_photo_library():
    """대체 표지 사진(fetch_photo --library): 목록의 사진이 모두 있고 지난 호의 출처가 붙는지, 주제어 순위·최근 사용 제외가 맞는지."""
    import build_rewind
    import fetch_photo
    lib = {k for k in json.loads(fetch_photo.LIBRARY.read_text(encoding="utf-8")) if not k.startswith("_")}
    bad = sorted(p for p in lib if not fetch_photo.registered(p))
    expect(not bad, f"대체 사진 목록에 subject·tags 가 빠진 줄: {', '.join(bad)}")
    every = fetch_photo.library("2999-01-01", any_size=True)   # 목록 검사 — 표지 크기와 상관없이 전부
    missing = lib - {c["photo"] for c in every}
    expect(not missing, f"대체 사진 목록에 있지만 파일이나 출처(발행한 호의 credit)가 없다: {', '.join(sorted(missing))}")
    # AI 생성 사진(2026-11-01~ 힉스필드 — 10/31 회고 '대체 사진이 바닥'): 표지 출처 칸에 'AI 생성'을 밝히고, 3:4 표지도 흐리지 않게 채우고,
    # 주제어 점수가 같으면 실사 사진이 먼저다
    from edith.common import CARD_H_34, cover_photo_problem
    ai = [c for c in every if c["ai"]]
    expect(ai and all("AI 생성" in c["credit"] for c in ai), "AI 생성 사진의 출처 칸에 'AI 생성' 표기가 없다")
    blurry = [why for c in ai if (why := cover_photo_problem(c["photo"], CARD_H_34))]
    expect(not blurry, f"AI 생성 사진이 3:4 표지를 채우기에 작다: {blurry[:1]}")
    # 2026-11-11 예비 호가 1920×1275 사진을 골라 3:4 표지 검사에 7번 걸렸다(그날은 호가 없었다) — 후보는 그 호의 카드 크기를 채우는 사진만
    fit = fetch_photo.library("2999-01-01")
    expect(fit and not [c["photo"] for c in fit if cover_photo_problem(c["photo"], CARD_H_34)], "3:4 표지를 채우지 못하는 사진이 대체 후보에 나온다")
    expect("assets/photos/2026-10-06.jpg" in {c["photo"] for c in every} - {c["photo"] for c in fit},
           "1920×1275 사진(11/11 예비 호가 고른 것)이 3:4 날짜 후보에서 빠지지 않는다")
    for words in ("", "저축 동전", "출근 직장인", "카드 결제"):
        cands = fetch_photo.library("2999-01-01", words)
        late = [(a["photo"], b["photo"]) for a, b in zip(cands, cands[1:]) if a["score"] == b["score"] and a["ai"] and not b["ai"]]
        expect(not late, f"'{words}': 점수가 같은데 AI 사진이 실사보다 먼저다 — {late[:1]}")
    # 주제어가 하나도 안 맞으면 중립 사진(도시·출근길)이 맨 위 — 핵심어 표지 대신 쓰는 마지막 대안(2026-10-25)
    blank = fetch_photo.library("2999-01-01", "주말 날씨 추위")
    expect(blank and blank[0]["neutral"] and not blank[0]["score"], f"맞는 주제어가 없을 때 중립 사진이 먼저가 아니다: {blank[:1]}")
    expect([c["photo"] for c in fetch_photo.library("2999-01-01", "버스 파업 출근")][:1] == ["assets/photos/lib-light-trails.jpg"],
           "'버스 파업' 이 교통 사진을 고르지 않는다")
    top = fetch_photo.library("2999-01-01", "카드 공제 체크카드", any_size=True)[0]
    expect(top["photo"].endswith("2026-10-04.jpg") and top["score"] > 0, "주제어 '카드' 가 카드 결제 사진을 1순위로 고르지 않는다")
    for words in ("ai", "AI가 바꾼 세상", "IT업계 변화"):
        top = fetch_photo.library("2999-01-01", words, any_size=True)[0]
        expect(top["score"] > 0 and top["photo"].endswith(("2026-10-01.jpg", "2026-10-06.jpg")), f"'{words}' 가 AI·IT 태그에 맞지 않는다")
    for words, photo in (("내일부터 달라지는 제도", "2026-10-02.jpg"), ("시설 점검", "2026-09-25.jpg"), ("mail 정리", "2026-10-01.jpg")):
        hit = [c for c in fetch_photo.library("2999-01-01", words, any_size=True) if c["photo"].endswith(photo)]
        expect(hit and hit[0]["score"] == 0, f"한 글자 태그가 '{words}' 에 걸려 {photo} 를 맞는 후보로 올린다")
    with contextlib.redirect_stdout(io.StringIO()):
        expect(fetch_photo.cmd_library("카드", use=0, day="2999-01-01") == 2, "--use 0 이 마지막 후보를 고른다")
    # 예비 호가 쓴 표지도 '최근 사용'에 든다 — 예비 호가 연달아 같은 사진을 고르지 않게(출처는 일반 호에서)
    saved_root, saved_lib = fetch_photo.ROOT, fetch_photo.LIBRARY
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "content").mkdir()
        (root / "assets" / "photos").mkdir(parents=True)
        (root / "assets" / "photos" / "x.jpg").write_bytes(_png_stub(1200, 1600))
        (root / "assets" / "photos" / "library.json").write_text(
            json.dumps({"assets/photos/x.jpg": {"subject": "동전", "tags": ["돈"]}}), encoding="utf-8")
        for day, rewind in (("2026-10-03", False), ("2026-10-10", True)):
            cov = {"photo": "assets/photos/x.jpg", "credit": "출처 원본" if not rewind else "예비 호"}
            (root / "content" / f"{day}.json").write_text(json.dumps({"rewind": rewind, "cards": {"cover": cov}}), encoding="utf-8")
        # 지난 날짜(9/30)로 10/15 에 늦게 낸 예비 호 — 쓴 날은 10/15 로 센다
        (root / "content" / "2026-09-30.json").write_text(json.dumps(
            {"rewind": True, "published_at_kst": "2026-10-15T15:00:00+09:00", "cards": {"cover": {"photo": "assets/photos/x.jpg"}}}), encoding="utf-8")
        fetch_photo.ROOT, fetch_photo.LIBRARY = root, root / "assets" / "photos" / "library.json"
        try:
            expect(not fetch_photo.library("2026-10-11", "돈"), "어제 예비 호가 쓴 표지가 다시 후보에 나온다")
            expect(not fetch_photo.library("2026-10-16", "돈"), "지난 날짜로 늦게 낸 예비 호의 표지를 다음 날 다시 고른다")
            expect(not fetch_photo.library("2026-10-15", "돈"), "같은 날 늦게 낸 예비 호의 표지를 그날 일반 호가 또 고른다")
            later = fetch_photo.library("2026-11-20", "돈")   # 마지막 사용(10/15)에서 RECENT_DAYS(30일)가 지난 뒤
            expect(later and later[0]["credit"] == "출처 원본", "예비 호가 쓴 사진의 출처가 일반 호의 것이 아니다")
            # 9/28 호를 10/12 에 늦게 낼 때 — 사흘 전(10/10) 예비 호 표지를 센다
            with contextlib.redirect_stdout(io.StringIO()):
                expect(not build_rewind.cover_photo("2026-09-28", ["돈"], "2026-10-12"), "지난 날짜 예비 호가 최근 쓴 표지를 또 고른다")
                expect(build_rewind.cover_photo("2026-09-28", ["돈"], "2026-11-20"), "지난 날짜 예비 호가 쓸 수 있는 표지를 못 고른다")
            # 2026-10-22 운영자 '이미지도 중복되는 거 아니야?' — 30일 안에 쓴 사진은 다시 고르지 않는다(3일 → 30일)
            expect(not fetch_photo.library("2026-11-10", "돈"), "30일 안(10/15 → 11/10)에 쓴 표지를 다시 고른다")
            expect(fetch_photo.last_used("assets/photos/x.jpg", "2026-11-10") == "2026-10-15", "표지 마지막 사용 날짜를 잘못 읽는다")
        finally:
            fetch_photo.ROOT, fetch_photo.LIBRARY = saved_root, saved_lib
    with tempfile.TemporaryDirectory() as tmp:   # 표지 크기: 4:5 호(1350)엔 되는 1920×1275 사진이 3:4 호(1440, 11/07~)엔 후보에서 빠진다
        root = Path(tmp)
        (root / "content").mkdir()
        (root / "assets" / "photos").mkdir(parents=True)
        (root / "assets" / "photos" / "small.jpg").write_bytes(_png_stub(1920, 1275))
        (root / "assets" / "photos" / "big.jpg").write_bytes(_png_stub(1920, 2560))
        vet = {"credit": "사진 = A / Wikimedia Commons (CC0)", "photo_source": "https://x"}
        (root / "assets" / "photos" / "library.json").write_text(json.dumps({
            "assets/photos/small.jpg": {"subject": "동전", "tags": ["돈", "소비"], **vet},
            "assets/photos/big.jpg": {"subject": "지갑", "tags": ["돈"], **vet}}), encoding="utf-8")
        fetch_photo.ROOT, fetch_photo.LIBRARY = root, root / "assets" / "photos" / "library.json"
        try:
            def names(day, **kw):
                return [c["photo"].rsplit("/", 1)[-1] for c in fetch_photo.library(day, "돈 소비", **kw)]
            expect(names("2026-11-06") == ["small.jpg", "big.jpg"], f"4:5 호(11/06)에 1920×1275 사진이 후보에서 빠졌다: {names('2026-11-06')}")
            expect(names("2026-11-11") == ["big.jpg"], f"3:4 호(11/11)에 1.13배 늘려야 하는 사진이 후보에 나온다: {names('2026-11-11')}")
            expect(names("2026-11-11", any_size=True) == ["small.jpg", "big.jpg"], "any_size=True 가 크기와 상관없이 다 돌려주지 않는다")
            # 지난 4:5 날짜(11/05) 호를 3:4 가 된 뒤(11/11)에 늦게 내도 카드는 그 호 날짜 크기(1350)다 — 만드는 호(skip) 기준으로 고른다
            expect(names("2026-11-11", skip="2026-11-05") == ["small.jpg", "big.jpg"], "늦게 내는 4:5 호가 그 호의 카드 크기로 고르지 않는다")
            with contextlib.redirect_stdout(io.StringIO()):
                got = build_rewind.cover_photo("2026-11-11", ["돈 소비"], "2026-11-11")
            expect(got and got["photo"].endswith("big.jpg"), f"11/11 예비 호가 3:4 표지를 채우는 사진을 고르지 않는다: {got}")
        finally:
            fetch_photo.ROOT, fetch_photo.LIBRARY = saved_root, saved_lib
    recent = {c["photo"] for c in fetch_photo.library("2026-10-09")}
    expect(not recent & {"assets/photos/2026-10-08.jpg", "assets/photos/2026-10-06.jpg"}, "사흘 안에 쓴 사진이 대체 후보에 나온다")
    # 10/19 '예금' 호 — 하나뿐인 돈 사진(10/3 동전)을 10/18 에 써서 핵심어 표지로 나갔다. 미리 검수한 아직 안 쓴 돈 사진이 이제 1순위
    top = fetch_photo.library("2026-10-19", "4% 예금 1000만원 이자")[0]
    expect(top["score"] > 0 and top["last"] is None and top["credit"] and top["photo_source"],
           f"10/19 '예금' 에 미리 검수한 돈 사진(출처 포함)이 1순위가 아니다: {top['photo']}")
    with tempfile.TemporaryDirectory() as tmp:   # 안 쓴 사진은 목록에 출처가 있을 때만, 같은 점수면 쓴 사진보다 먼저
        root = Path(tmp)
        (root / "content").mkdir()
        (root / "assets" / "photos").mkdir(parents=True)
        for f in ("old.jpg", "new.jpg", "nocredit.jpg", "nosource.jpg", "rew.jpg"):
            (root / "assets" / "photos" / f).write_bytes(_png_stub(1200, 1600))
        vet = {"credit": "사진 = A / Wikimedia Commons (CC0)", "photo_source": "https://x"}
        (root / "assets" / "photos" / "library.json").write_text(json.dumps({
            "assets/photos/old.jpg": {"subject": "동전", "tags": ["돈"]},
            "assets/photos/new.jpg": {"subject": "저금통", "tags": ["돈"], **vet},
            "assets/photos/nocredit.jpg": {"subject": "지갑", "tags": ["돈"]},
            "assets/photos/nosource.jpg": {"subject": "통장", "tags": ["돈"], "credit": "사진 = B / Wikimedia Commons (CC0)"},
            "assets/photos/rew.jpg": {"subject": "계산기", "tags": ["이자"], **vet, "focus": "center 40%"}}), encoding="utf-8")
        (root / "content" / "2026-10-01.json").write_text(json.dumps({"cards": {"cover": {"photo": "assets/photos/old.jpg", "credit": "출처"}}}), encoding="utf-8")
        # 미리 검수한 사진을 예비 호가 먼저 쓴 경우 — 출처는 목록에서, '최근 사용'은 그 예비 호로 센다
        (root / "content" / "2026-10-10.json").write_text(json.dumps({"rewind": True, "cards": {"cover": {"photo": "assets/photos/rew.jpg"}}}), encoding="utf-8")
        fetch_photo.ROOT, fetch_photo.LIBRARY = root, root / "assets" / "photos" / "library.json"
        try:
            got = [c["photo"] for c in fetch_photo.library("2026-11-20", "돈")]
            expect(got[:2] == ["assets/photos/new.jpg", "assets/photos/old.jpg"] and "assets/photos/nocredit.jpg" not in got
                   and "assets/photos/nosource.jpg" not in got, f"미리 검수한 사진 순서·출처(주소) 없는 사진 제외가 틀렸다: {got}")
            rew = [c for c in fetch_photo.library("2026-11-20", "이자") if c["photo"].endswith("rew.jpg")]
            expect(rew and rew[0]["credit"] == vet["credit"] and rew[0]["focus"] == "center 40%" and rew[0]["last"] == "2026-10-10",
                   f"예비 호가 먼저 쓴 미리 검수 사진이 출처를 잃는다: {rew}")
            expect(not [c for c in fetch_photo.library("2026-10-11", "이자") if c["photo"].endswith("rew.jpg")], "어제 예비 호가 쓴 미리 검수 사진이 다시 후보에 나온다")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                fetch_photo.cmd_library("돈", use=1, day="2026-10-20")
            expect('"photo_source": "https://x"' in out.getvalue(), "미리 검수한 사진의 cards.cover 조각에 photo_source 가 없다")
        finally:
            fetch_photo.ROOT, fetch_photo.LIBRARY = saved_root, saved_lib
    return f"{len(every)}장"


def t_layout_v3():
    """11/19~ 메일·카드 새 배치(2026-11-18 운영자 '최종 버전으로 개선해 줘') — 지난 호는 그대로, 새 칸 점검, 카드 순서, 메일 상자 하나."""
    import copy
    from edith import cards, newsletter
    from edith import content as content_mod
    site = load_config()["site_url"].rstrip("/")
    raw = json.loads((ROOT / "content" / "2026-11-18.json").read_text(encoding="utf-8"))
    old = content_mod.load("2026-11-18")
    expect(cards.build(old, "")[1][3].endswith("_summary.png") and "처음 받아 보셨나요" not in newsletter.render(old, site, 10),
           "11/18 호(새 배치 전)가 바뀌었다 — 지난 호는 다시 만들어도 그대로여야 한다")

    def day19(edit=None):
        d = copy.deepcopy(raw)
        d["date"] = "2026-11-19"
        if edit:
            edit({int(c["no"]): c for c in d["cards"]["issues"]})
        return content_mod.prepare(d, "2026-11-19")

    def good(by):
        by[2].update(number_label="업무에 AI를 쓰는 직장인",
                     visual={"type": "bars", "caption": "AI를 쓰면 주 3.7시간 아꼈어요",
                             "rows": [{"label": "주 근무", "value": 40, "text": "40시간"}, {"label": "AI로 아낀", "value": 3.7, "text": "3.7시간"}]})
        by[4].update(number_label="글로벌 스토어의 한국 브랜드", send_to="유럽 사는 친구에게")
        by[5].update(visual={"type": "calendar", "month": "2026-11", "days": [27], "caption": "시행일"})
    d = day19(good)
    page, files = cards.build(d, "")
    expect([f.rsplit("_", 1)[-1][:-4] for f in files] == cards.CARD_NAMES_3, "11/19~ 카드 순서가 04 노트 · 09 5가지 한눈에가 아니다")
    expect(page.count("보내 주세요") == 1 and "유럽 사는 친구에게 보내 주세요" in page, "보내기 줄이 send_to 한 장에만 나가야 한다")
    expect("업무에 AI를 쓰는 직장인" in page and "AI로 아낀" in page and "D-8" in page,
           "숫자 설명·막대 그림·달력(11/19 → 27일 D-8)이 카드에 안 나온다")
    nl = newsletter.render(d, site, 10)
    expect(nl.count("처음 받아 보셨나요") == 1 and "H의 한 줄" not in nl and "1158억 달러" in nl and "66.5%" in nl and "font-size:16px" in nl,
           "11/19~ 메일: 맨 위 상자 하나·숫자 목차·본문 16px·'H의 한 줄' 빼기가 안 됐다")
    expect(len(nl.encode("utf-8")) < 90_000, "메일이 90KB 를 넘는다(Gmail 은 102KB 넘으면 자른다)")
    # 11/19 오전(운영자 분석 A·공유): 공유 화면 링크·이름표·되풀이 숫자 줄 빼기·형광펜 날짜 경고·비교 상자 이름표·발송 시각 기본값
    from edith import style
    expect(nl.count("share.html?d=2026-11-19") == 2 and "mailto:?" not in nl and nl.count("그래서 뭐가 달라져?") >= 5,
           "11/19~ 메일 '전달하기·추천하기'가 공유 화면(share.html)으로 가지 않거나 02~05 이름표가 없다")
    expect("mailto:?" in newsletter.render(old, site, 10), "11/18 호(지난 호)의 추천하기 메일 링크가 바뀌었다")
    b = d["big_issue"]
    expect(newsletter._fresh_checklist({"stat": {"value": "103", "unit": "%"}, "numbers": [{"value": "1158억 달러"}],
                                        "checklist": ["매출: 1158억 달러, 103% 늘어", "예상보다 50억 달러 많아", "CEO: 임시 체제", "매출 810억 달러(10월 말)"]})
           == ["예상보다 50억 달러 많아", "CEO: 임시 체제", "매출 810억 달러(10월 말)"],
           "'알아두면 좋은 것'에서 위에 나온 숫자만 되풀이하는 줄을 빼고, 숫자 없는 줄·새 숫자 줄은 남겨야 한다")
    expect(style.highlight_check({"big_issue": {"paragraphs": ["엔비디아가 **17일** 발표"]}, "items": [{"body": "**18일** 발표"}]})
           and not style.highlight_check({"big_issue": {"paragraphs": ["**103%** 늘어"]}, "items": [{"body": "**18일** 발표"}]}),
           "형광펜이 모두 날짜일 때만 경고해야 한다")
    tagged = cards.compare_box({"from": {"value": "1091억", "label": "예상치", "tag": "예상"}, "to": {"value": "1158억", "label": "실제", "tag": "실제"}}, True)
    expect(">예상<" in tagged and "BEFORE" not in tagged and "BEFORE" in cards.compare_box({"from": {"value": "1", "label": "a"}, "to": {"value": "2", "label": "b"}}, False),
           "비교 상자 이름표(compare.tag)가 안 나오거나 기본 BEFORE/AFTER 가 바뀌었다")
    expect("8시 30분" not in cards.cta_follow({**content_mod.load("2026-11-18"), "send_time_kst": None}) if cards.follow_on(content_mod.load("2026-11-18")) else True,
           "마지막 카드 발송 시각이 기본값 08:30 으로 나온다(11/14~ 08:00)")
    share = (ROOT / "share.html").read_text(encoding="utf-8")
    expect("navigator.share" in share and "clipboard" in share and "ref=share" in share and "execCommand('copy')" in share,
           "share.html 에 휴대폰 공유 창·링크 복사(대체 포함)·구독 ref=share 가 없다")
    for name, edit, want in [
        ("보내기 두 장", lambda by: (by[2].update(send_to="친구에게"), by[3].update(send_to="동료에게")), "한 장에만"),
        ("H PICK 에 새 칸", lambda by: by[1].update(number_label="엔비디아 매출"), "02~05 이슈 장에만"),
        ("그림 + 보조 수치", lambda by: by[2].update(visual={"type": "dots", "value": 66, "caption": "100명 중 66명"},
                                                   metrics=[{"value": "3.7시간", "label": "아낀 시간"}]), "같이 쓰지 않습니다"),
        ("점 101개", lambda by: by[2].update(visual={"type": "dots", "value": 101, "caption": "x"}), "1~99"),
        ("없는 날짜", lambda by: by[2].update(visual={"type": "calendar", "month": "2026-11", "days": [31], "caption": "x"}), "그 달의 날짜"),
        ("보내기 꼴", lambda by: by[2].update(send_to="친구"), "에게"),
    ]:
        try:
            day19(edit)
            expect(False, f"{name} — 막아야 하는데 지나갔다")
        except content_mod.ContentError as e:
            expect(want in str(e), f"{name} — 다른 이유로 막혔다: {e}")


def t_seo():
    """호 페이지 검색 노출(2026-10-09): 설명문·canonical·NewsArticle 구조화 데이터가 웹 페이지엔 있고, 메일엔 스크립트가 빠진다."""
    import send_newsletter
    from edith import newsletter
    from edith import content as content_mod
    day = daily_issues(1)[0]
    site = load_config()["site_url"].rstrip("/")
    # 맺음말은 문장마다 한 줄(2026-11-17 운영자 '내일 아침 8시에 또 … 한 칸 띄워 내려와도 되잖아') — 서명은 마지막 문장과 같은 줄
    cl = newsletter.closing_lines("수능 보는 가족이 있다면 챙겨 주세요. 내일 아침 8시에 또 찾아갈게요. — 에디터 H 드림")
    expect(cl == "수능 보는 가족이 있다면 챙겨 주세요.\n내일 아침 8시에 또 찾아갈게요. — 에디터 H 드림", f"맺음말 문장 나누기가 틀렸다: {cl!r}")
    expect(newsletter.closing_lines("8.5% 올랐어요. — 에디터 H 드림") == "8.5% 올랐어요. — 에디터 H 드림", "소수점·서명 앞에서 줄을 나눴다")
    page = newsletter.render(content_mod.load(day), site, 8)
    for tag in ('<meta name="description"', f'<link rel="canonical" href="{site}/{day}.html">', 'application/ld+json'):
        expect(tag in page, f"호 페이지에 {tag} 가 없다")
    ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', page, re.S).group(1))
    expect(ld["@type"] == "NewsArticle" and ld["datePublished"].startswith(day) and ld.get("image"), "구조화 데이터가 NewsArticle·발행일·이미지가 아니다")
    import inspect
    from edith import site as site_mod
    # 지난 날짜로 늦게 낸 예비 호가 RSS 맨 위·lastBuildDate 가 되는지(실제 발행 시각 순)
    with tempfile.TemporaryDirectory() as tmp:
        saved = site_mod.FEED, site_mod.SITEMAP
        site_mod.FEED, site_mod.SITEMAP = Path(tmp, "feed.xml"), Path(tmp, "sitemap.xml")
        try:
            site_mod.write_feeds({"issues": [
                {"date": "2026-10-09", "vol": "2", "title": "새 호", "filename": "2026-10-09.html"},
                {"date": "2026-10-07", "vol": "1", "title": "늦게 낸 예비 호", "filename": "2026-10-07.html",
                 "published_at_kst": "2026-10-09T15:00:00+09:00"}]}, "https://x")
            feed = site_mod.FEED.read_text(encoding="utf-8")
        finally:
            site_mod.FEED, site_mod.SITEMAP = saved
    expect(feed.index("늦게 낸 예비 호") < feed.index("새 호") and "15:00:00 +0900</lastBuildDate>" in feed,
           "RSS 가 실제 발행 시각 순이 아니다")
    expect('d.get("published_at_kst")' in inspect.getsource(site_mod.update_manifest), "manifest 가 예비 호의 실제 발행 시각을 쓰지 않는다")
    bare = newsletter.render(content_mod.load(day), site, 0)   # --no-cards — 없는 표지 이미지를 알리지 않는다
    expect('"image"' not in re.search(r'<script type="application/ld\+json">(.*?)</script>', bare, re.S).group(1), "카드 없는 호가 표지 이미지를 알린다")
    expect(f'<meta property="og:image" content="{site}/og_image.png">' in bare and "_cover.png" not in bare,
           "카드 없는 호의 공유 미리보기가 없는 표지 이미지를 가리킨다")
    expect((ROOT / "og_image.png").exists(), "사이트 대표 이미지 og_image.png 가 없다")
    cfg = load_config()
    msg = send_newsletter.build_message({"title": "t", "filename": f"{day}.html"}, page, "a@example.com", cfg, "b@example.com")
    expect("application/ld+json" not in msg.get_body(preferencelist=("html",)).get_content(), "메일 본문에 구조화 데이터 스크립트가 남았다")
    # 2026-10-22 운영자: 메일에서 '부캉이' 의 따옴표가 '&#-27;' 로 보였다(메일 보안 필터가 '&#x' 를 바꾼다) — 메일 HTML 엔 16진수 문자 참조가 없어야 한다
    html_part = msg.get_body(preferencelist=("html",)).get_content()
    expect("&#x" not in html_part.lower(), "메일 HTML 에 16진수 문자 참조(&#x27; 등)가 남았다")
    sample = send_newsletter.plain_refs('<p title="a&#x27;b" class="c">흑상어 &#x27;부캉이&#x27;, 1&lt;2 &amp; &#34;인용&#34; &#39;끝&#39;</p>')
    expect(sample == '<p title="a&#39;b" class="c">흑상어 \'부캉이\', 1&lt;2 &amp; &#34;인용&#34; \'끝\'</p>', f"plain_refs 결과가 틀렸다: {sample}")
    # 2026-11-21 운영자 '나한테만 시험발송해줘' — 시안(--page)은 drafts/ 아래 .html 이고 --test-to 와 함께일 때만
    expect(send_newsletter.draft_page("", "") is None and send_newsletter.draft_page("drafts/x.html", "") is False
           and send_newsletter.draft_page(f"{day}.html", "owner") is False
           and send_newsletter.draft_page("drafts/../index.html", "owner") is False,
           "시안 발송(--page)이 drafts/ 밖 파일이나 --test-to 없이도 허용된다 — 구독자 전체에게 시안이 나갈 수 있다")
    import sync_subscribers
    welcome = sync_subscribers.welcome_message("b@example.com", "a@example.com", cfg)
    expect("&#x" not in welcome.get_body(preferencelist=("html",)).get_content().lower(), "환영 메일 HTML 에 16진수 문자 참조가 남았다")
    return None


def t_ig_seo():
    """인스타 검색 노출(2026-10-09 운영자 자료): 해시태그 5개 이하·캡션 첫 화면 핵심어·'경제 뉴스레터' 한 줄·카드 대체 텍스트."""
    import build_rewind
    import post_instagram
    from edith import content as content_mod
    from edith import site as site_mod
    from edith import style
    day = daily_issues(1)[0]
    d = content_mod.load(day)
    d["send_time_kst"] = load_config()["send_time_kst"]
    cap = site_mod.instagram_caption(d, load_config()["site_url"])
    for name, text in (("캡션", cap), ("릴스 캡션", site_mod.reel_caption(d)),
                       ("태그 9개 넣은 캡션", site_mod._tags({"keywords": [f"k{i}" for i in range(9)]}, [f"t{i}" for i in range(9)]))):
        n = len(re.findall(r"(?<!\S)#\S+", text))
        expect(n <= 5, f"{name} 해시태그 {n}개 — 인스타는 게시물당 5개까지(2025-12~)")
    expect("경제 뉴스레터" in cap, "캡션 뉴스레터 한 줄에 계정 주제어 '경제 뉴스레터'가 없다")
    expect(not style.caption_keyword({"instagram": {"hashtags": ["치킨값"], "caption": "치킨 한 마리 3만원 시대예요."}}),
           "첫 줄에 핵심어가 있는데 경고한다")
    expect(style.caption_keyword({"instagram": {"hashtags": ["치킨값"], "caption": "요즘 다들 어떠세요? " * 12 + "치킨"}}),
           "첫 화면에 핵심어가 없는데 경고가 없다")
    with contextlib.redirect_stdout(io.StringIO()):
        rw = build_rewind.build(now_kst().date().isoformat())
    expect(not style.caption_keyword(rw), f"예비 호 캡션 첫 화면에 주제어가 없다: {rw['instagram']['caption'][:60]}")
    alts = site_mod.alt_texts([{"file": "01_x_cover.png", "text": "EDIT H.\n호프집\n1894\u2060곳\n1894\u2060곳\n1\n사라졌다"},
                               {"file": "02_x_cta.png", "text": ""}])
    expect(alts == {"01_x_cover.jpg": "EDIT H 경제 뉴스 카드 1/2 — 호프집 1894곳 사라졌다"}, f"대체 텍스트가 이상하다: {alts}")

    class FakeGraph:   # 인스타 API 대신 — 요청만 적어 둔다(reject: alt_text 를 거절하는 경우)
        def __init__(self, reject):
            self.calls, self.reject = [], reject

        def call(self, method, path, **params):
            self.calls.append(params)
            if self.reject and "alt_text" in params:
                raise post_instagram.IGError("400 OAuthException (code 100): Invalid parameter")
            return {"id": str(len(self.calls))}

        def wait_ready(self, *a, **k):
            pass

    saved = post_instagram.wait_public
    post_instagram.wait_public = lambda urls, **k: None
    try:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            folder = Path(tmp)
            (folder / "ig").mkdir()
            for n in ("01_a.jpg", "02_b.jpg"):
                (folder / "ig" / n).write_bytes(b"")
            (folder / "caption.txt").write_text("c", encoding="utf-8")
            (folder / "alt_text.json").write_text(json.dumps({"01_a.jpg": "가", "02_b.jpg": "나"}), encoding="utf-8")
            ok, bad = FakeGraph(False), FakeGraph(True)
            post_instagram.post_carousel(ok, "u", "k", folder, "https://x", True)
            post_instagram.post_carousel(bad, "u", "k", folder, "https://x", True)
    finally:
        post_instagram.wait_public = saved
    expect([c.get("alt_text") for c in ok.calls if c.get("is_carousel_item")] == ["가", "나"], "캐러셀 장에 대체 텍스트가 안 붙는다")
    expect(["alt_text" in c for c in bad.calls if c.get("is_carousel_item")] == [True, False, False],
           "대체 텍스트가 거절되면 빼고 다시 올리지 않는다")
    built = ROOT / "instagram" / day / "alt_text.json"
    return f"{day} 해시태그·첫 화면 핵심어·대체 텍스트" + ("" if built.exists() else " (발행본 alt_text.json 은 다음 빌드부터)")


def t_views_diag():
    """조회수 저조 진단(2026-10-09): E6 보내기 한 줄·share_to 점검, E7 릴스 피드 공유 날짜, 계정 7일 지표 해석(한 지표가 막혀도 나머지 유지)."""
    import collect_metrics
    import post_instagram
    from edith import content as content_mod
    from edith import site as site_mod
    from edith import style
    day = daily_issues(1)[0]
    d = content_mod.load(day)
    d["send_time_kst"] = load_config()["send_time_kst"]
    d.setdefault("instagram", {}).pop("share_to", None)
    plain_cap = site_mod.instagram_caption(d, load_config()["site_url"])
    expect("보내 주" not in plain_cap, "share_to 가 없는데 보내기 한 줄이 붙는다")
    d["instagram"]["share_to"] = "프리랜서 친구"
    d["date"] = min(d["date"], site_mod.SHARE_UNTIL)   # 보내기 한 줄은 E6 기간(~10/20) 호에만 — 최근 호가 그 뒤여도 기간 안 날짜로 본다
    cap, reel = site_mod.instagram_caption(d, load_config()["site_url"]), site_mod.reel_caption(d)
    expect("프리랜서 친구" in cap and "프리랜서 친구" in reel, "보내기 한 줄이 캡션·릴스 캡션에 없다")
    expect(len(re.findall(r"(?<!\S)#\S+", reel)) <= 5 and reel.rstrip().splitlines()[-1].startswith("#"), "릴스 캡션 끝이 해시태그 줄이 아니다")
    # E6 판정(2026-10-20, 정규 8호 공유 0 — 되돌림): 10/21 호부터는 share_to 가 있어도 한 줄을 붙이지 않고 점검도 하지 않는다
    late = {**d, "date": "2026-10-21"}
    expect("프리랜서 친구" not in site_mod.instagram_caption(late, load_config()["site_url"]) and "프리랜서 친구" not in site_mod.reel_caption(late),
           "E6 를 끈 뒤(10/21~)에도 보내기 한 줄이 붙는다")
    for who, date, warn in (("", "2026-10-10", True), ("친구", "2026-10-10", True), ("프리랜서 친구", "2026-10-10", False), ("", "2026-10-09", False),
                            ("", "2026-10-21", False)):
        got = bool(style.share_check({"date": date, "instagram": {"share_to": who}}))
        expect(got == warn, f"share_to '{who}'({date}) 점검이 {'경고 안 함' if warn else '잘못 경고'}")
    cfg = {"reel_feed_from": "2026-10-13"}
    expect([post_instagram.reel_to_feed(cfg, k) for k in ("2026-10-12", "2026-10-13", "2026-10-16-weekly")] == [False, True, True],
           "릴스 피드 공유 시작 날짜가 틀린다")
    expect(post_instagram.reel_to_feed({"reel_share_to_feed": True}, "2026-10-01") and not post_instagram.reel_to_feed({}, "2026-12-01"),
           "reel_share_to_feed 설정을 안 따른다")
    cfg = {"reel_feed_from": "2026-10-13", "reel_feed_until": "2026-10-16"}   # E7 은 10/16 릴스까지(10/17 끔)
    expect([post_instagram.reel_to_feed(cfg, k) for k in ("2026-10-16", "2026-10-16-weekly", "2026-10-17")] == [True, True, False],
           "reel_feed_until 뒤에도 릴스를 피드에 올린다")
    expect(not post_instagram.reel_to_feed(load_config()["instagram"], "2026-10-17"), "config 의 E7 끄기(10/17~)가 적용되지 않는다")

    class FakeGraph:   # 계정 인사이트 응답 흉내 — follows_and_unfollows 는 막힌 경우
        def call(self, method, path, **params):
            m = params["metric"]
            if m == "follows_and_unfollows":
                raise post_instagram.IGError("400 (code 100): unsupported")
            if m == "reach":
                return {"data": [{"name": "reach", "total_value": {"value": 305, "breakdowns": [{"results": [
                    {"dimension_values": ["FOLLOWER"], "value": 40}, {"dimension_values": ["NON_FOLLOWER"], "value": 260},
                    {"dimension_values": ["UNKNOWN"], "value": 5}]}]}}]}
            return {"data": [{"name": m, "total_value": {"value": 3}}, {"total_value": {"value": 9}}]}

    acc = collect_metrics.account_week(FakeGraph(), now=now_kst())
    expect(acc.get("reach") == {"FOLLOWER": 40, "NON_FOLLOWER": 260, "UNKNOWN": 5} and acc.get("accounts_engaged") == 3
           and "follows_and_unfollows" in acc.get("errors", {}), f"계정 7일 지표 해석이 틀린다: {acc}")
    expect("profile_views" not in {m for m, _ in collect_metrics.ACCOUNT_METRICS}, "v21 에 없어진 profile_views 를 요청한다")
    lines = collect_metrics._account_lines({"account": acc}, {"2026-10-09": {"profile_visits": 2, "follows": 1}})
    expect(lines and "팔로워 40" in lines[0] and "비팔로워 260(미분류 5)" in lines[0] and "반응한 계정 3" in lines[0]
           and "프로필 방문 2" in lines[-1], f"성과표 계정 줄: {lines}")
    # 게시물이 없어도(게시 쉼) 계정 지표는 모은다
    saved_env = os.environ.get("IG_ACCESS_TOKEN")
    saved_graph = post_instagram.Graph
    os.environ["IG_ACCESS_TOKEN"] = "x"

    class FakeMe(FakeGraph):
        def __init__(self, *a):
            pass

        def call(self, method, path, **params):
            return {"followers_count": 1, "media_count": 1} if path == "me" else super().call(method, path, **params)

    post_instagram.Graph = FakeMe
    try:
        got = collect_metrics.instagram([])
    finally:
        post_instagram.Graph = saved_graph
        if saved_env is None:
            os.environ.pop("IG_ACCESS_TOKEN", None)
        else:
            os.environ["IG_ACCESS_TOKEN"] = saved_env
    expect((got.get("account") or {}).get("accounts_engaged") == 3, f"게시물이 없을 때 계정 지표를 안 모은다: {got}")
    head = collect_metrics.summary_md({"collected_at": "x", "issues": {}, "instagram": got})
    expect("권한 없음" not in head, "살펴본 게시물이 없을 뿐인데 '인사이트 권한 없음'이라고 쓴다")
    return "보내기 한 줄·피드 공유 날짜·계정 지표"


def t_ig_partial():
    """인스타 성과 수집(2026-12-11~): 게시물 하나가 막혀도 계정 전체를 버리지 않고, 뉴스 영상 릴스도 재고, 실패 이유는 토큰 없이 남긴다."""
    import collect_metrics
    import post_instagram
    day = "2026-12-10"
    car = json.loads((AUTOMATION / "ig_posted" / f"{day}.json").read_text(encoding="utf-8"))["carousel"]["id"]
    news = json.loads((AUTOMATION / "ig_posted" / f"{day}-news1.json").read_text(encoding="utf-8"))["news_reel"]["id"]

    class FakeGraph:
        def __init__(self, *a):
            pass

        def call(self, method, path, **params):
            if path == "me":
                return {"followers_count": 170, "media_count": 200}
            if path.startswith(car):
                raise post_instagram.IGError("400 OAuthException (code 100): Object does not exist access_token=SECRET")
            m = params.get("metric", "")
            if m.startswith("ig_reels_avg_watch_time"):
                return {"data": [{"name": "ig_reels_avg_watch_time", "total_value": {"value": 9000}}]}
            if m:
                return {"data": [{"name": x, "total_value": {"value": 5}} for x in m.split(",")]}
            return {"like_count": 2, "comments_count": 0}

    saved_env, saved_graph = os.environ.get("IG_ACCESS_TOKEN"), post_instagram.Graph
    os.environ["IG_ACCESS_TOKEN"] = "SECRET"
    post_instagram.Graph = FakeGraph
    try:
        got = collect_metrics.instagram([day])
    finally:
        post_instagram.Graph = saved_graph
        if saved_env is None:
            os.environ.pop("IG_ACCESS_TOKEN", None)
        else:
            os.environ["IG_ACCESS_TOKEN"] = saved_env
    err = (got["posts"].get(day) or {}).get("error", "")
    expect(got.get("followers") == 170 and "Object does not exist" in err, f"캐러셀 하나가 막히자 계정 수집을 버리거나 이유를 안 남긴다: {got.get('posts')}")
    expect("SECRET" not in json.dumps(got, ensure_ascii=False), "수집 결과에 토큰이 남는다")
    nr = (got.get("news_reels") or {}).get(f"{day}-news1") or {}
    expect(nr.get("views") == 5 and nr.get("avg_watch_s") == 9.0 and nr.get("seconds"), f"뉴스 영상 릴스를 안 잰다: {nr}")
    expect(news and (got.get("evening") or {}).get(f"{day}-evening", {}).get("reach") == 5, "저녁 게시를 안 잰다")
    expect(nr.get("skip") == 5.0 and "skip_error" not in nr, f"첫 3초에 넘긴 비율을 안 잰다: {nr}")

    class NoSkip:
        def call(self, method, path, **params):
            raise post_instagram.IGError("400 (code 100): metric[0] must be one of access_token=SECRET")

    v, why = collect_metrics._skip_rate(NoSkip(), "1", "SECRET")
    expect(v is None and "metric[0]" in why and "SECRET" not in why, f"넘긴 비율이 막혔을 때 까닭을 안 남기거나 토큰이 남는다: {v} {why}")
    md = collect_metrics.summary_md({"collected_at": "x", "issues": {}, "instagram": got,
                                     "failed_why": {"mail": collect_metrics._clean_error(post_instagram.IGError("x access_token=SECRET"))}})
    expect("## 릴스 (조회 10,000 목표" in md and f"{day}-news1" in md and "SECRET" not in md and "⚠ mail 수집 실패" in md,
           "성과표에 릴스 조회 표·실패 이유가 없다(또는 토큰이 보인다)")
    expect(collect_metrics.score({"error": "x", "follows": 1}) is None, "수집이 막힌 캐러셀을 반응 0으로 점수 매긴다")
    saved_metrics = collect_metrics.METRICS
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "daily").mkdir()
        for name, at, row in (("a", "2026-12-11T21:30:00+09:00", {"error": "x"}),
                              ("b", "2026-12-12T21:30:00+09:00", {"reach": 40, "likes": 1})):
            (Path(tmp) / "daily" / f"{name}.json").write_text(json.dumps({"collected_at": at, "instagram": {"posts": {day: row}}}), encoding="utf-8")
        collect_metrics.METRICS = Path(tmp)
        try:
            later = collect_metrics._at_age(day, {})
        finally:
            collect_metrics.METRICS = saved_metrics
    expect(later.get("reach") == 40, f"24시간 뒤 첫 스냅숏이 막혔으면 다음 스냅숏을 써야 한다: {later}")
    return "캐러셀 하나 막힘·뉴스 릴스·저녁 게시·실패 이유·막힌 칸은 비교에서 뺌"


def t_login_alert():
    """메일 로그인 막힘 알림(2026-12-27): 구독 반영이 로그인에 실패하면 그날 한 번만 GitHub 이슈, 다음 날 다시. dry-run 은 알리지 않음."""
    import sync_subscribers as ss
    saved = ss.STATE
    calls = []
    post = lambda subj, body, err: calls.append(subj) or True
    with tempfile.TemporaryDirectory() as tmp:
        ss.STATE = Path(tmp) / "state.json"
        try:
            state = {"uid": 5}
            expect(ss.login_alert(Exception("x"), state, today="2026-12-25", post=post), "첫 로그인 실패를 알리지 않았다")
            expect(not ss.login_alert(Exception("x"), state, today="2026-12-25", post=post), "같은 날 두 번 알린다(매시간 이슈 댓글이 쌓인다)")
            expect(json.loads(ss.STATE.read_text(encoding="utf-8")) == {"uid": 5, "login_alert": "2026-12-25"},
                   "알린 날짜를 남기면서 읽은 위치(uid)를 지우면 안 된다")
            expect(ss.login_alert(Exception("x"), state, today="2026-12-26", post=post), "다음 날에도 막혀 있으면 다시 알려야 한다")
            expect(not ss.login_alert(Exception("x"), {}, dry=True, today="2026-12-27", post=post), "dry-run 이 이슈를 만든다")
            expect(len(calls) == 2 and "로그인" in calls[0], f"알림 횟수·제목이 다르다: {calls}")
        finally:
            ss.STATE = saved
    return "그날 한 번·다음 날 다시·dry-run 안 함·읽은 위치 보존"


def t_first_issue():
    """구독 즉시 첫 메일(2026-10-09): 이미 발송된 가장 최근 호를 바로, 오늘 호가 곧 나갈 참이면 안 보냄(두 번 받지 않게), 맨 위 안내·제목."""
    import sync_subscribers as ss
    tz = now_kst().tzinfo
    saved = ss.MANIFEST, ss.SENT_DIR, ss.ROOT
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "sent").mkdir()
        page = ('<html><body><table role="presentation" width="100%"><tr><td>'
                '<table role="presentation" width="600" cellpadding="0" cellspacing="0"><tr><td>본문 <a href="unsubscribe.html?email=PLACEHOLDER">수신거부</a></td></tr></table>'
                '</td></tr></table></body></html>')
        issues = [{"date": d, "vol": v, "title": f"{d} 호", "filename": f"{d}.html"} for d, v in (("2026-10-08", "107"), ("2026-10-09", "108"))]
        for i in issues:
            (root / i["filename"]).write_text(page, encoding="utf-8")
        (root / "manifest.json").write_text(json.dumps({"issues": issues}), encoding="utf-8")
        (root / "sent" / "2026-10-08.json").write_text(json.dumps({"sent": 11}), encoding="utf-8")
        ss.MANIFEST, ss.SENT_DIR, ss.ROOT = root / "manifest.json", root / "sent", root
        try:
            expect(ss.first_issue(dt.datetime(2026, 10, 9, 7, 30, tzinfo=tz)) is None,
                   "오늘 호가 올라왔고 아직 안 나갔는데 지난 호를 바로 보낸다(곧 두 번째 메일이 간다)")
            expect((ss.first_issue(dt.datetime(2026, 10, 10, 6, 0, tzinfo=tz)) or {}).get("date") == "2026-10-08",
                   "발송된 적 없는 호를 첫 메일로 보낸다")
            (root / "sent" / "2026-10-09.json").write_text(json.dumps({"sent": 11}), encoding="utf-8")
            first = ss.first_issue(dt.datetime(2026, 10, 9, 9, 0, tzinfo=tz))
            expect((first or {}).get("date") == "2026-10-09", "오늘 호가 나간 뒤엔 오늘 호를 바로 보내야 한다")
            msg = ss.first_issue_message("a@example.com", "new@example.com", load_config(), first)
            body = msg.get_body(preferencelist=("html",)).get_content()
            expect("첫 메일" in msg["Subject"] and msg["To"] == "new@example.com" and "가장 최근 호(10/9)" in body
                   and re.search(r'unsubscribe\.html#id=[0-9a-f]{48}"', body) and "email=" not in body, "첫 메일 제목·받는 사람·맨 위 안내·수신 거부 주소가 이상하다")
            w = ss.welcome_message("a@example.com", "new@example.com", load_config(), now=dt.datetime(2026, 10, 9, 9, 0, tzinfo=tz), first=first)
            expect("바로 보내드려요" in w.get_body(preferencelist=("plain",)).get_content(), "환영 메일이 최근 호를 바로 보낸다고 알리지 않는다")
            # 2026-12-23 '편지' 양식 — 새 구독자가 처음 보는 메일이라 옛 색·긴 줄표·H PICK 이 돌아오지 않게
            w2 = ss.welcome_message("a@example.com", "new@example.com", load_config(), now=dt.datetime(2026, 12, 24, 7, 10, tzinfo=tz))
            for m in (w, w2):
                texts = [m["Subject"], *(m.get_body(preferencelist=(k,)).get_content() for k in ("plain", "html"))]
                for bad in ("—", "–", "H PICK", "#B91C1C", "#FAFAF7", "🎁", "쉬어", "못한 날"):
                    expect(not any(bad in t for t in texts), f"환영 메일에 옛 양식의 '{bad}' 가 남았다")
                url = re.findall(r"<([^>]+)>", m["List-Unsubscribe"])[-1]
                expect(re.fullmatch(re.escape(load_config()["site_url"].rstrip("/")) + r"/unsubscribe\.html#id=[0-9a-f]{48}", url)
                       and all(url in t and "email=" not in t for t in texts[1:]), "환영 메일의 수신 거부 링크가 다르거나 주소가 남았다")
            expect("—" not in msg["Subject"], "첫 메일 제목에 긴 줄표가 남았다")
        finally:
            ss.MANIFEST, ss.SENT_DIR, ss.ROOT = saved
    sub = (ROOT / "subscribe.html").read_text(encoding="utf-8")
    home = (ROOT / "index.html").read_text(encoding="utf-8")
    leave = (ROOT / "unsubscribe.html").read_text(encoding="utf-8")
    for name, page in (("subscribe.html", sub), ("index.html", home), ("unsubscribe.html", leave)):
        expect(page.index('id="successMsg"') > page.index("</form>"), f"{name}: 접수 문구가 폼 안에 있다 — 폼을 숨기면 같이 숨는다")
        expect('name="message" id="message" value="EDIT H 뉴스레터를' in page[:page.index("</form>")] and "note = $('message').value" in page
               and re.search(r"\$\('message'\)\.value = note \+ .*timeStyle: 'medium'", page),
               f"{name}: 신청에 보낸 시각이 안 들어간다 — 같은 내용을 다시 보내면 알림이 안 올 때가 있다")
    # 환영 메일은 몇 시간 뒤에 갈 수 있다(GitHub 예약) — 선물과 최근 호는 신청한 자리에서 열려야 한다(2026-12-28~)
    for name, page in (("subscribe.html", sub), ("index.html", home)):
        box = page[page.index('id="successMsg"'):]
        box = box[:box.index("</div>")]
        expect('id="okGift"' in box and 'id="okLatest"' in box and page.count("$('okLatest').href") == 1 and "$('okGift').hidden = false" in page,
               f"{name}: 신청을 마친 화면에서 선물과 최근 호를 열 수 없다")
        hero = re.sub(r"<[^>]+>", "", page[page.index('id="subscribe"'):page.index("</section>")])   # 지난 호 제목은 보지 않는다
        expect("환영 메일" in hero and not re.search(r"메일[^.]*(곧|바로)[^.]*(보내|가요)", hero), f"{name}: 메일이 바로 간다고 적었다(실제로는 몇 시간 걸리기도 한다)")
    expect(f'name="_subject" value="[EDIT H] {ss.UNSUB_SUBJECT}"' in leave and 'name="email"' in leave and 'id="unsubscribed_at"' in leave,
           "수신 거부 신청 제목·칸이 바뀌었다 — 반영 스크립트가 못 알아본다")
    expect("'수신 거부'라고 답장" in leave, "수신 거부 신청이 안 왔을 때 남은 길(답장)을 알려 주지 않는다")
    doors = re.findall(r'(?:action|data-also)="(https://formspree\.io/f/\w+)"', leave)
    expect(len(set(doors)) == 2 and f'action="{doors[1]}"' in sub and "Promise.all([post(form.action), post(form.dataset.also)])" in leave,
           "수신 거부를 두 폼에 같이 보내지 않는다 — 알림 하나가 안 오면 해지가 그대로 빠진다")
    expect('src="assets/visit.js"' not in leave, "수신 거부 주소에는 받는 사람 이메일이 들어 있다 — 방문 집계를 넣지 않는다")
    for bad in ("매일", "—", "#B91C1C", "#FAFAF7", "border-left", "보관되지 않습니다"):
        expect(bad not in leave, f"수신 거부 페이지에 옛 모양·틀린 안내가 남았다: {bad}")
    expect(sub.index('id="email"') < sub.index('class="features"'), "이메일 칸이 기능 소개보다 아래 있다(작은 화면에서 안 보임)")
    relay = (AUTOMATION / "relay" / "subscribe_relay.gs").read_text(encoding="utf-8")
    expect("sync-subscribers.yml" in relay and "dry_run: 'false'" in relay and "ghp_" not in relay and "github_pat_" not in relay,
           "구독 즉시 반영 스크립트가 다른 작업을 부르거나 토큰이 들어 있다")
    return "최근 발송 호 바로 보내기·중복 방지·구독 페이지"


def t_sync_flow():
    """구독 반영 한 바퀴(가짜 받은편지함): 새 신청이 없으면 위치만 바뀐 커밋을 남기지 않고, 신청·거부가 오면 명단과 위치를 같이 남긴다.
    다른 작업이 끝날 때마다 돌게 한 것(2026-12-28~)이 실제 있는 작업 이름이고, 서로를 끝없이 부르지 않는지도 본다."""
    import email
    import imaplib
    import itertools
    import smtplib
    import collect_metrics
    import post_instagram
    import sync_subscribers as ss

    class Box:
        def __init__(self, mails):
            self.upcoming = max(mails) + 1
            past = dict.fromkeys(range(-99, 101), ("광고", "", "x", "20-Dec-2026 09:00:00 +0000"))   # 어느 신청보다도 먼저 받은 메일 200통(신청이 101번부터라 0과 음수도 쓴다)
            self.mails = {u: m for u, m in {**past, **mails}.items() if m}   # {번호: (제목, 주소[, 본문[, 받은 시각]])}, 치운 메일은 None. 폼 알림은 접수처가 보내고 주소는 Reply-To, 나머지는 그 주소가 보낸 메일. 통째로 bytes 도 된다

        def __call__(self, *a, **k):
            return self

        def login(self, *a):
            pass
        logout = login

        def select(self, *a, **k):
            return "OK", [b"1"]

        def response(self, name):
            return name, [str({"UIDVALIDITY": 1, "UIDNEXT": self.upcoming}[name]).encode()]

        def raw(self, uid):
            if isinstance(self.mails[uid], bytes):
                return self.mails[uid], "28-Dec-2026 01:00:00 +0000"
            subject, who, *more = self.mails[uid]
            m = ss.new_mail()
            m["Subject"], m["From"], m["Reply-To"] = subject, "noreply@formspree.io" if subject in (sub, unsub) else who, who
            m.set_content(more[0] if more else "x")
            return m.as_bytes(policy=m.policy.clone(linesep="\r\n")), (more[1:] or ["28-Dec-2026 01:00:00 +0000"])[0]

        def uid(self, cmd, *args):
            if cmd == "FETCH":
                raw, got = self.raw(int(args[0]))
                when = f'INTERNALDATE "{got}" ' if "INTERNALDATE" in args[1] else ""   # 진짜 메일함처럼 달라고 한 것만 준다
                return "OK", [(f"1 (UID {args[0]} {when}BODY[] {{{len(raw)}}}".encode(), raw), b")"]
            expect(re.fullmatch(r'ALL|\(UID \d+:(\*|\d+) SUBJECT "\[EDIT H\]"( SINCE \d\d-\w{3}-\d{4})?\)', args[1]),
                   f"진짜 메일함에서 써 보지 않은 검색어: {args[1]}")
            low, high = (re.search(r"UID (\d+):(\d+|\*)", args[1]) or re.match(r"()()", "")).groups()
            top = max(self.mails)   # 'n:*' 는 새 메일이 없어도 마지막 한 통을 돌려준다(IMAP 규칙)
            hit = [u for u in sorted(self.mails) if not low or min(int(low), top if high == "*" else int(low)) <= u <= (top if high == "*" else int(high))]
            if low:
                hit = [u for u in hit if isinstance(self.mails[u], bytes) or "[EDIT H]" in self.mails[u][0]]
            return "OK", [" ".join(map(str, hit)).encode()]

    class Smtp:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def login(self, *a):
            pass

    sub, unsub = f"[EDIT H] {ss.SUB_SUBJECT}", f"[EDIT H] {ss.UNSUB_SUBJECT}"
    env = {"SMTP_USER": "me@example.com", "SMTP_PASSWORD": "x", "SUBSCRIBERS": "a@example.com, 나 <b@example.com>"}
    saved = (ss.STATE, ss.welcome, imaplib.IMAP4_SSL, smtplib.SMTP_SSL, post_instagram._save_secret, sys.argv, {k: os.environ.get(k) for k in env})
    secrets, hello = {}, []

    class Mute(Box):   # 다 읽은 뒤 로그아웃에만 답이 없는 메일함
        def logout(self):
            raise TimeoutError

    def run(state, mails, box=Box):
        """(끝난 뒤 위치 기록, SUBSCRIBERS 에 쓴 값, 환영 메일 받은 주소)."""
        secrets.clear()
        hello.clear()
        ss.STATE.write_text(json.dumps(state) + "\n", encoding="utf-8")
        imaplib.IMAP4_SSL = box(mails)
        with contextlib.redirect_stdout(io.StringIO()):
            expect(ss.main() == 0, "구독 반영이 실패로 끝났다")
        return json.loads(ss.STATE.read_text(encoding="utf-8")), secrets.get("SUBSCRIBERS"), list(hello)

    with tempfile.TemporaryDirectory() as tmp:
        try:
            os.environ.update(env)
            sys.argv = ["sync_subscribers.py"]
            ss.STATE = Path(tmp, "sync.json")
            ss.welcome = lambda smtp, sender, to, cfg, first=None: hello.append(to) or 0
            smtplib.SMTP_SSL = Smtp
            post_instagram._save_secret = lambda value, name: secrets.__setitem__(name, value) or True
            at = {"uidvalidity": 1, "last_uid": 100}
            expect(run(at, {90: ("x", ""), 100: (sub, "old@example.com"), 130: ("광고", "")}) == (at, None, []),
                   "새 신청이 없는데 위치를 다시 적는다(하루 스무 번 넘게 커밋이 쌓인다)")
            old = {100: (sub, "old@example.com")}
            expect(run(at, old) == (at, None, []) and ss.read_events(Box(old), "me@example.com", at, set())[0] == [], "이미 반영한 신청을 다시 반영한다")
            expect(run(at, {100 + ss.MOVE_GAP: ("광고", "")})[0]["last_uid"] == 100 + ss.MOVE_GAP, "위치가 많이 밀려도 남기지 않는다(매번 읽을 메일이 늘어난다)")
            expect(run({**at, "login_alert": "2026-12-25"}, {101: ("광고", "")})[0] == {"uidvalidity": 1, "last_uid": 101},
                   "로그인이 풀린 뒤 막힘 표시가 남는다(같은 날 다시 막혀도 안 알린다)")
            state, listed, sent = run(at, {101: (sub, "new@example.com"), 102: (unsub, "b@example.com")})
            expect(state["last_uid"] == 102 and listed.split(",\n") == ["a@example.com", "new@example.com"] and sent == ["new@example.com"]
                   and secrets.get("SUBSCRIBERS_BACKUP") == env["SUBSCRIBERS"], f"신청·거부가 명단에 제대로 안 들어간다: {listed} · 환영 {sent}")
            expect(run(at, {101: (sub, "new@example.com")}, Mute)[2] == ["new@example.com"], "다 읽고도 로그아웃에 답이 없으면 반영하지 않는다")
            expect(run(at, {101: (sub, "oops@example.com"), 102: (unsub, "oops@example.com")}) == ({"uidvalidity": 1, "last_uid": 102, "held": [[101, 0]]}, None, []),
                   "신청하고 바로 거부한 주소를 명단에 넣거나 환영 메일을 보낸다")
            answer = "Re: 🍞 [EDIT H] 토스트 매출은 왜 뛰었을까"
            expect(run(at, {101: (answer, "나 <b@example.com>", "안녕하세요.\n수신 거부 부탁드려요!\n\n나의 iPhone에서 보냄\n\n> 오늘의 열 가지")})[1] == "a@example.com",
                   "뉴스레터에 '수신 거부'라고 답장해도 명단에서 안 빠진다(폼 알림이 안 왔을 때 남은 길)")
            talk = {101 + i: (answer, "b@example.com", s) for i, s in enumerate(("구독 취소!", "수신거부 버튼이 안 보여요", "좋았어요\n\n> 수신거부", "회사 계정에 올려요"))}
            expect(run(at, talk) == (at, None, []), "질문에 답한 독자를 명단에서 뺀다")
            expect(ss.read_events(Box({101: (answer, "me@example.com", "수신 거부")}), "me@example.com", at, set())[0] == [], "운영자가 보낸 답장을 수신 거부로 읽는다")

            # 해지 한 번이 두 폼에서 따로 오고 하나가 늦을 수 있다 — 온 순서가 아니라 낸 순서로(2026-12-28 검수). 본문은 실제로 온 알림과 같은 모양
            start = dt.datetime(2026, 12, 28, 1, 0, 10, tzinfo=dt.timezone.utc)

            def form(kind, minute, late=0, sec=0, clock=0, logged=0, who="b@example.com", timed=None, after=None):
                """minute 분(+sec 초)에 낸 신청이 late 분 늦게 온 알림. clock = 기기 시계가 틀린 초, logged = 접수처가 적는 시각의 시차(None 이면 안 적음).
                timed = 서버 시계로 잰 때(assets/clock.js) — 실제로 누른 때에서 앞뒤로 몇 초인가. after = 그 해지를 마친 화면에서 이어 낸 구독.
                번호(press_id)는 누른 때마다 다르다. 같은 때의 알림 여럿은 한 번 누른 것이다."""
                sent = start + dt.timedelta(minutes=minute, seconds=sec)
                span = "/".join(f"{x:%Y-%m-%dT%H:%M:%S}.{x.microsecond // 1000:03d}Z" for x in (sent + dt.timedelta(seconds=y) for y in timed or ()))
                line = "" if logged is None else f"Submitted {sent + dt.timedelta(hours=logged):%I:%M %p - %d %B %Y}\n"
                body = (f"email:\n{who}\n\n\n{'un' * (kind == unsub)}subscribed_at:\n{(sent + dt.timedelta(seconds=clock)).strftime('%Y-%m-%dT%H:%M:%S.123Z')}\n\n\n"
                        f"press_id:\n{sent:%Y%m%d%H%M%S%f}{'un' * (kind == unsub)}sub\n\n\n" + (f"after_unsub:\n{number(after)}\n\n\n" if after else "")
                        + f"pressed_between:\n{span}\n\n\nmessage:\n보냈어요.\n\n\n\n{line}---\n")
                return kind, who, body, f"{sent + dt.timedelta(minutes=late):%d-%b-%Y %H:%M:%S +0000}"

            def number(m):
                return re.search(r"press_id:\n(\w+)", m[2])[1]

            def older(m):
                """번호와 잰 때를 싣기 전의 화면에서 낸 신청의 알림. 그 화면을 열어 둔 채 나중에 누를 수도 있다."""
                return tuple(re.sub(r"press_id:\n\w+\n+|pressed_between:\n+", "", x) for x in m)

            def numbered(m, like=None):
                """번호만 바꾼 알림. like 와 같은 번호로, 없으면 번호 없이."""
                return tuple(re.sub(r"press_id:\n\w+\n+", f"press_id:\n{number(like)}\n\n\n" if like else "", x) for x in m)

            def bare(m):
                """기기 시각이 안 적힌 알림."""
                return tuple(x.replace("subscribed_at:", "x:") for x in m)

            def talks(minute, more=""):
                return answer, "b@example.com", "수신 거부" + more, f"{start + dt.timedelta(minutes=minute):%d-%b-%Y %H:%M:%S +0000}"

            greets = []

            def story(*runs, known=True):
                """실행마다 새로 도착한 메일 → 그때마다 b@example.com 이 명단에 있나. 읽은 위치도 늘 남아야 한다. 튜플이면 도착만 하고 아직 읽지 않은 것, 정수면 그만큼 앞에 온 메일을 치움(None 은 직전 것).
                known=False 면 처음에는 명단에 없던 분이다. 환영 메일을 받았는지는 실행마다 greets 에 남긴다."""
                state, mails, n, on = at, {}, 100, []
                greets.clear()
                os.environ["SUBSCRIBERS"] = env["SUBSCRIBERS"] if known else "a@example.com"
                for new in runs:
                    if new is None or isinstance(new, int):
                        mails[n - (new or 0)] = None
                        continue
                    for m in new:
                        n += 1
                        mails[n] = m
                    if isinstance(new, tuple):
                        continue
                    state, listed, sent = run(state, mails)
                    os.environ["SUBSCRIBERS"] = listed or os.environ["SUBSCRIBERS"]
                    on.append("b@example.com" in os.environ["SUBSCRIBERS"])
                    greets.append("b@example.com" in sent)
                    expect(state["last_uid"] == max(u for u, m in mails.items() if m) and "a@example.com" in os.environ["SUBSCRIBERS"], "건너뛴 알림을 매번 다시 읽거나 다른 구독자가 사라졌다")
                os.environ["SUBSCRIBERS"] = env["SUBSCRIBERS"]
                return on

            def ends(mails):
                """같은 알림을 나눌 수 있는 모든 방법으로 나눠 읽었을 때, 마지막에 b@example.com 이 명단에 있나."""
                got, out = [ss._open(Box({101 + i: m}), 101 + i, "me@example.com") for i, m in enumerate(mails)], set()
                for cuts in (c for k in range(len(got)) for c in itertools.combinations(range(1, len(got)), k)):
                    entries, held = ["b@example.com"], []
                    for i, j in zip((0, *cuts), (*cuts, len(got))):
                        events, held = ss._recall(ss.latest_only(got[i:j], got[:i]), got[i:j], got[:i], held, set(entries))
                        entries = ss.apply_events(entries, events)[0]
                    out.add("b@example.com" in entries)
                return out
            gone, back, twin, again = [form(unsub, 0)], [form(sub, 30)], [form(unsub, 0, late=60)], [form(unsub, 90)]
            slow = [form(unsub, 0, sec=30, clock=-45, late=x / 60) for x in (1, 3)]
            near, tight, wide = (-.5, 1.5), (-.12, .35), (-3600, 1.5)   # 서버 시계로 잰 폭: 넉넉한 것 · 네 번 다 읽은 것 · 기기가 한 시간 잠들었다 깬 뒤
            split = form(sub, 0, sec=-4.7, late=2.7 / 60, timed=(-.1, 1)), form(unsub, 0, sec=-4.5, late=.45 / 60, timed=(-.15, 1))   # 5.3초에 구독, 5.5초에 해지. 해지 알림은 5.95초에 왔는데 메일함에는 5초로 적힌다
            # 10초에 3초 빠른 기기로 구독했지만 못 쟀고, 14.5초에 3초 느린 다른 기기로 해지했다(쟀다). 알림은 해지 15.1초, 구독 17초, 해지 둘째 19.5초(2026-12-28 재검수에서 다시 구독으로 읽은 것)
            lone, cut_off = form(sub, 0, clock=3, late=7 / 60), [form(unsub, 0, sec=4.5, clock=-3, late=x / 60, timed=(-.12, .35)) for x in (.6, 5)]

            tardy = [form(unsub, 0, sec=49, late=x / 60, timed=tight) for x in (60.3, 64)]
            # 못 잰 해지를 접수처도 기기도 몇 초 이르게 적어 앞의 분으로 넘어감. 1초 앞의 구독은 제대로 쟀다. 적힌 때로 당겨 잡으면 이 구독이 이긴다(2026-12-28 재검수에서 막힌 것)
            early_by = lambda gap, by, clock, sec: ([form(sub, 0, sec=sec - gap, clock=clock, late=x / 60, timed=tight) for x in (gap + 5, 1)],
                                                    [form(unsub, 0, sec=sec, clock=clock, logged=-by / 3600, late=x / 60) for x in (1, 3)])
            # 5초에 해지하고 10초에 다시 구독했다(둘 다 쟀다). 해지 알림 둘 가운데 접수처가 2분 늦게 적은 것이 먼저 오면 앞뒤를 가릴 수 없고, 제때 적은 것까지 와야 가려진다(2026-12-28 재검수: 따로 읽으면 되살리지 못한 것)
            slow_log, prompt = (form(unsub, 0, sec=-5, late=x / 60, logged=h, timed=tight) for x, h in ((121, 1 / 30), (136, 0)))
            soon, blurred = form(sub, 0, timed=tight), form(unsub, 0, sec=-5, late=5 / 60)   # blurred: 같은 해지인데 잰 때만 빠진 첫 알림
            other_off = [form(unsub, 0, sec=-20, late=x, logged=h, timed=tight) for x, h in ((6, .1), (7, 0))]   # 15초 앞서 한 다른 해지. 역시 늦게 적은 알림이 먼저 온다
            eve = [form(unsub, 0, sec=47, late=2.3 / 60)], [form(sub, 0, sec=51, late=1.2 / 60, timed=tight)]   # 밤에 해지(못 잼)하고 4초 뒤 다시 구독(가릴 수 없어 해지로 둠)
            shut = form(unsub, 0, sec=5)   # 못 잰 해지. 아래에서 그 화면에서 이어 다시 구독한다
            relink, other = form(sub, 0, sec=10, after=shut), form(unsub, 0, sec=15, clock=-10)   # 이어 다시 구독한 것, 그 뒤 10초 느린 다른 기기로 한 새 해지. 두 해지에 적힌 기기 시각이 1000분의 1초까지 같다
            same = [form(unsub, 0, sec=-5, timed=near), form(sub, 1, timed=near), form(unsub, 2, sec=-5, clock=-120, timed=near)]
            # 앞의 해지와 번호도 기기 시각도 같게 적힌 새 해지. 잰 때가 앞의 알림이 온 뒤라 한 번에 낸 것일 수 없다(2026-12-28 재검수에서 놓친 것)
            posed = numbered(form(unsub, 0, sec=15, clock=-10, timed=tight), shut)
            # 10분 빠른 기기로 한 해지. 둘째 폼에 10분 늦게 접수된 같은 해지와, 번호가 같게 적힌 10분 뒤의 새 해지는 글자도 받은 때도 똑같다
            ahead_off = form(unsub, 0, sec=5, clock=600)
            either = form(unsub, 0, sec=5, clock=600, logged=1 / 6, late=10)
            ahead_timed = form(unsub, 0, clock=300, late=10, timed=tight)
            expect(either == numbered(form(unsub, 10, sec=5), ahead_off), "가릴 수 없다고 적은 두 알림이 서로 다르다")
            aged = [older(form(unsub, 0, sec=-5)), same[1], older(form(unsub, 2, sec=-5, clock=-120))]   # 위와 같고 해지 둘은 번호를 싣기 전의 화면에서 냄(2026-12-28 재검수에서 놓친 것)
            # 번호를 싣기 전의 화면에서는 늦게 온 둘째 알림과 시계가 느린 기기로 한 새 해지가 글자까지 똑같을 수 있다. 가릴 수 없어 해지를 따른다
            unnumbered = {"해지 → 재구독 → 늦게 온 같은 해지 → 새 해지": [False, True, False, False], "재구독과 시각이 안 적힌 같은 해지가 한꺼번에": [False, False],
                          "재구독 알림을 보관해 안 보일 때": [False, True, False], "접수처가 시각을 안 적을 때 늦게 온 같은 해지": [False, True, False],
                          "한꺼번에 온 해지·재구독·시각이 안 적힌 같은 해지": [False], "시각이 안 적힌 겹친 알림을 건너뛴 뒤, 그 알림이 오기 전에 낸 새 해지": [False, True, False, False]}

            def quick(timed=None):
                """해지하고 1분 안에 다시 구독한 다섯 가지. 둘 다 쟀으면 되살리고, 못 쟀으면 가릴 수 없다 — 기기 시계와 온 순서로 어림하면 위의 해지를 놓친다."""
                off, late_twin = [form(unsub, 0, timed=timed)], [form(unsub, 0, late=60, timed=timed)]
                on = [form(sub, 0, sec=30, timed=timed)]
                return ((off + on,), (off, on, late_twin), (off + on + late_twin,), ([form(unsub, 0, clock=-45, timed=timed), form(sub, 0, sec=35, clock=-45, timed=timed)],),
                        (off, [form(sub, 0, sec=30, late=20 / 60, timed=timed)]))
            for name, runs, want in (
                    ("해지 → 재구독 → 늦게 온 같은 해지 → 새 해지", (gone, back, twin, again), [False, True, True, False]),
                    ("첫 알림은 안 오고 나머지만 한 시간 늦게 재구독 뒤에", ([form(sub, 30, timed=near)], [form(unsub, 0, late=60, timed=near)]), [True, True]),
                    ("위와 같고 한꺼번에", ([form(sub, 30, timed=near), form(unsub, 0, late=60, timed=near)],), [True]),
                    ("위와 같고 못 쟀으면 해지를 언제 했는지 알 수 없어 해지", (back, twin), [True, False]),
                    ("못 잰 해지의 알림이 5분 늦었으면 그사이 다시 구독했는지 가릴 수 없어 해지", ([form(sub, 3)], [form(unsub, 0, late=5)]), [True, False]),
                    ("재구독과 시각이 안 적힌 같은 해지가 한꺼번에", (gone, back + [form(unsub, 0, late=60, logged=None)]), [False, True]),
                    ("재구독 알림을 보관해 안 보일 때", (gone, back, None, twin), [False, True, True]),
                    ("접수처가 시각을 안 적을 때 늦게 온 같은 해지", (gone, back, [form(unsub, 0, late=60, logged=None)]), [False, True, True]),
                    ("같은 1분 안에 해지하고 다시 구독, 첫 알림은 안 오고 나머지가 늦으면 가릴 수 없어 해지", ([form(sub, 0, sec=40)], twin), [True, False]),
                    *((f"잰 신청: 같은 1분 안에 해지하고 다시 구독 {i}", runs, [False] * (len(runs) > 1) + [True] * max(1, len(runs) - 1)) for i, runs in enumerate(quick(near), 1)),
                    *((f"못 잰 신청: 같은 1분 안에 해지하고 다시 구독하면 가릴 수 없어 해지 {i}", runs, [False] * len(runs)) for i, runs in enumerate(quick(), 1)),
                    ("못 잰 구독 4.5초 뒤 다른 기기로 잰 해지, 알림은 해지·구독·해지 순서로 따로", ([cut_off[0]], [lone], [cut_off[1]]), [False, False, False]),
                    ("위와 같고 한꺼번에", ([cut_off[0], lone, cut_off[1]],), [False]),
                    ("위와 같고 구독 알림부터 옴", ([lone], cut_off), [True, False]),
                    ("잰 구독 4.5초 뒤 다른 기기로 못 잰 해지, 구독 알림이 늦음", ([form(unsub, 0, sec=4.5, clock=-3, late=.6 / 60)], [form(sub, 0, clock=3, late=7 / 60, timed=near)]), [False, False]),
                    ("못 재도 해지하고 3분 뒤면 다시 구독", (gone, [form(sub, 3)]), [False, True]),
                    *((f"구독 {gap}초 뒤 해지했는데 못 쟀고, 접수처는 {by}초, 기기는 {-clock}초 이르게 적음({name})", runs, want)
                      for gap in (1, 3) for by in (0, 3, 5, 8) for clock in (0, -4, -8) for sec in (51, 53, 55) for (on, soon), off in [early_by(gap, by, clock, sec)]
                      for name, runs, want in (("한꺼번에", (off + [on],), [False]), ("해지부터", (off, [on]), [False, False]), ("구독부터", ([soon], off), [True, False]))),
                    ("못 잰 구독 4초 뒤 해지했는데, 접수처는 구독을 73초 늦게 적고 기기도 2분 빠름", ([form(unsub, 0, sec=42, late=.05)], [form(sub, 0, sec=37, clock=120, logged=73 / 3600, late=91 / 60)]), [False, False]),
                    ("못 잰 구독 1초 뒤 해지했는데, 접수처는 구독을 190초 늦게 적고 기기는 한 시간 빠름", ([form(unsub, 0, sec=41)], [form(sub, 0, sec=40, clock=3600, logged=190 / 3600, late=191 / 60)]), [False, False]),
                    ("못 잰 구독 5초 뒤 해지했는데, 접수처는 구독을 130초 늦게 적고 기기는 10초 빠름", ([form(unsub, 0, sec=45, late=2 / 60)], [form(sub, 0, sec=40, clock=10, logged=130 / 3600, late=2.2)]), [False, False]),
                    ("못 잰 구독 3초 뒤 해지했는데, 접수처는 구독을 355초 늦게 적고 기기는 175초 빠름", ([form(unsub, 0, sec=-2, late=2 / 60)], [form(sub, 0, sec=-5, clock=175, logged=355 / 3600, late=6)]), [False, False]),
                    ("구독 3초 뒤 해지했는데 못 쟀고, 접수처도 기기도 해지를 3분 이르게 적음", ([form(sub, 0, sec=50, timed=tight)], [form(unsub, 0, sec=53, clock=-180, logged=-.05, late=2 / 60)]), [True, False]),
                    ("밤에 다시 구독한 것이 보류됐는데, 아홉 시간 뒤 2분 느린 기기로 한 번 더 신청(또 못 잼)", (*eve, [form(sub, 540, sec=51, clock=-119, late=2 / 60)]), [False, False, True]),
                    *((f"해지 알림이 {n}통 모두 25시간 뒤에 왔는데 하루 뒤 한 번 더 신청한 것({'잼' if timed else '못 잼'})은 그대로", (eve[1], [form(sub, 1440, sec=51, timed=timed)], [form(unsub, 0, sec=47, late=1500 + i) for i in range(n)]), [True] * 3)
                      for n in (1, 2) for timed in (tight, None)),
                    ("구독 10분 뒤 해지했는데 못 쟀고, 접수처는 다섯 시간 이르게 적고 알림도 열 시간 늦음", ([form(sub, 0, timed=near)], [form(unsub, 10, logged=-5, late=600)]), [True, False]),
                    ("위와 같고 기기도 다섯 시간 느린데 알림은 바로 옴", ([form(sub, 0, timed=near)], [form(unsub, 10, clock=-18000, logged=-5)]), [True, False]),
                    ("구독 1초 뒤 해지했는데 접수처와 기기가 모두 하루 이르게 적어도, 잰 값이 있으면 해지", ([form(sub, 0, sec=-1, timed=tight)], [form(unsub, 0, clock=-86400, logged=-24, timed=tight)]), [True, False]),
                    ("구독 1초 뒤 해지했는데 접수처가 하루 이르게 적고 기기 시각은 안 적힘", ([form(sub, 0, sec=-1, timed=tight)], [bare(form(unsub, 0, logged=-24))]), [True, False]),
                    # 해지를 마친 화면에서 이어 낸 구독은 시각을 못 재도, 시계가 틀려도 그 해지보다 나중이다
                    ("못 잰 해지 1초 뒤 그 화면에서 이어 다시 구독(못 잼, 기기는 한 시간 느림)", ([shut], [form(sub, 0, sec=6, clock=-3600, after=shut)]), [False, True]),
                    ("위와 같고 한꺼번에", ([shut, form(sub, 0, sec=6, after=shut)],), [True]),
                    ("위와 같고 해지의 둘째 알림은 한 시간 뒤", ([shut], [form(sub, 0, sec=6, after=shut)], [form(unsub, 0, sec=5, late=60)]), [False, True, True]),
                    *((f"못 잰 해지에 이어 다시 구독({how}), 해지 알림은 한 시간 뒤", ([form(sub, 0, sec=6, after=shut, **kw)], [form(unsub, 0, sec=5, late=60)]), [True, True]) for how, kw in
                      (("못 잼", {}), ("잼", {"timed": near}), ("잰 값과 접수처가 적은 분이 어긋남", {"timed": near, "logged": 130 / 3600, "late": 2.5}), ("접수처가 시각을 안 적음", {"logged": None}))),
                    ("잰 해지에 이어 곧바로 다시 구독", ([split[1]], [form(sub, 0, sec=-4.4, after=split[1])]), [False, True]),
                    ("이어 다시 구독했고 잰 때도 해지보다 뒤", ([form(unsub, 0, timed=near)], [form(sub, 0, sec=20, timed=near, after=form(unsub, 0))]), [False, True]),
                    ("이어 다시 구독하고 곧 답장으로 해지", ([shut], [form(sub, 0, sec=6, after=shut)], [talks(.5)]), [False, True, False]),
                    ("이어 다시 구독하고 1초 뒤 다시 해지(못 잼), 구독 알림은 맨 뒤에", ([shut, form(unsub, 0, sec=7)], [form(sub, 0, sec=6, late=.5, after=shut)]), [False, False]),
                    ("해지하고 같은 1분 안에, 전에 열어 둔 다른 해지의 화면에서 이어 구독하면 가릴 수 없어 해지", ([shut], [form(sub, 0, sec=6, after=form(unsub, -30))]), [False, False]),
                    ("이어 다시 구독하고 다른 기기로 다시 해지, 두 해지에 적힌 기기 시각이 똑같음", ([shut], [relink], [other]), [False, True, False]),
                    ("위와 같고 한꺼번에", ([shut, relink, other],), [False]),
                    ("위와 같고 구독 알림이 맨 뒤에", ([shut], [other], [relink]), [False, False, False]),
                    ("기기 시각이 똑같이 적힌 해지 둘 가운데 나중 것에 이어 다시 구독해도, 못 잰 앞의 해지와는 가릴 수 없어 해지", ([shut], [other], [form(sub, 0, sec=20, after=other)]), [False, False, False]),
                    ("위와 같고 두 기기의 시계가 1분 안쪽으로 어긋남", ([form(unsub, 0, clock=55)], [form(sub, 3, clock=-55)]), [False, True]),
                    ("위와 같고 두 기기의 시계가 한 시간씩 어긋나면 접수처가 적은 분만으로는 믿을 수 없어 해지", ([form(unsub, 0, clock=3600)], [form(sub, 3, clock=-3600)]), [False, False]),
                    ("위와 같아도 쟀으면 다시 구독", ([form(unsub, 0, clock=3600, timed=near)], [form(sub, 3, clock=-3600, timed=near)]), [False, True]),
                    ("같은 1분 안에 답장으로 해지하고 폼으로 다시 구독하면 가릴 수 없어 해지", ([talks(0)], [form(sub, 0, sec=40)]), [False, False]),
                    ("위와 같고 화면 안내대로 다음 날 한 번 더 신청하면 다시 구독", ([talks(0)], [form(sub, 0, sec=40)], [form(sub, 1440)]), [False, False, True]),
                    ("구독하고 같은 1분 안에 답장으로 해지, 구독 알림은 45초 빠른 기기에서 내고 5분 늦음", ([talks(0.5)], [form(sub, 0, sec=-5, clock=45, late=5)]), [False, False]),
                    ("위와 같고 한꺼번에 읽음", ([talks(0.5), form(sub, 0, sec=-5, clock=45, late=5)],), [False]),
                    ("구독하고 같은 1분 안에 폼으로 해지, 구독 알림은 45초 빠른 기기에서 내고 5분 늦음", ([form(unsub, 0, sec=30)], [form(sub, 0, sec=-5, clock=45, late=5)]), [False, False]),
                    ("위와 같고 알림은 40초 늦음", ([form(unsub, 0, sec=30)], [form(sub, 0, sec=-5, clock=45, late=40 / 60)]), [False, False]),
                    ("위와 같고 접수처가 시각을 안 적었고 알림은 5분 늦음", ([form(unsub, 0, sec=30)], [form(sub, 0, sec=-5, clock=45, late=5, logged=None)]), [False, False]),
                    ("위와 같고 기기는 한 시간 빠르고 알림도 한 시간 늦음", ([form(unsub, 0, sec=30)], [form(sub, 0, sec=-5, clock=3600, late=60)]), [False, False]),
                    ("같은 1분 안에 해지하고 다시 구독했는데 구독 알림이 5분 늦으면 가릴 수 없어 해지", (gone, [form(sub, 0, sec=30, late=5)]), [False, False]),
                    ("다음 분에 다시 구독했는데 시계가 45초 느린 기기라 앞뒤를 가릴 수 없으면 해지", (gone, [form(sub, 0, sec=52, clock=-55)]), [False, False]),
                    ("구독하고 같은 1분 안에 답장으로 해지, 구독 알림은 한 시간 늦음", ([talks(0.5)], [form(sub, 0, sec=5, late=60)]), [False, False]),
                    ("구독하고 같은 1분 안에 45초 느린 다른 기기로 해지, 한꺼번에", ([form(sub, 0, sec=-5)] + slow,), [False]),
                    ("구독하고 같은 1분 안에 45초 느린 다른 기기로 해지, 따로", ([form(sub, 0, sec=-5)], slow), [True, False]),
                    ("8초 뒤 해지했는데 접수처가 구독을 12초 늦게 적어 분이 뒤바뀜", ([form(unsub, 0, sec=48), form(sub, 0, sec=40, late=13 / 60, logged=12 / 3600)],), [False]),
                    ("8초 뒤 답장으로 해지했는데 접수처가 구독을 12초 늦게 적어 다음 분으로 넘어감", ([talks(0.8)], [form(sub, 0, sec=40, late=13 / 60, logged=12 / 3600)]), [False, False]),
                    ("20초 뒤 다음 분에 해지했는데 구독 기기가 45초 빠르고 알림도 46초 늦음", ([form(unsub, 1)], [form(sub, 0, sec=40, clock=45, late=46 / 60)]), [False, False]),
                    ("1분 안에 네 번 누르고 시계와 온 순서가 엉키면 해지", ([form(unsub, 0), form(sub, 0, sec=10), form(unsub, 0, sec=-5, late=25 / 60), form(sub, 0, sec=-2, late=32 / 60)],), [False]),
                    ("늦게 온 구독 알림 — 그 뒤 답장으로 해지함", ([talks(60)], [form(sub, 30, late=90)]), [False, False]),
                    ("독자가 직접 쓴 구독 메일은 늦게 왔을 수 있어, 해지하고 20분 뒤에 와도 해지", (gone, [(sub + " 부탁드려요", "b@example.com", "x", talks(20)[3])]), [False, False]),
                    ("위와 같고 다음 날 오면 다시 구독", (gone, [(sub + " 부탁드려요", "b@example.com", "x", talks(1440)[3])]), [False, True]),
                    ("기기 시계가 하루 느린 새 해지", (gone, back, [form(unsub, 90, clock=-86400)]), [False, True, False]),
                    ("접수처가 시각을 안 적은 새 해지", (gone, back, [form(unsub, 90, clock=-86400, logged=None)]), [False, True, False]),
                    ("접수처가 한국 시각으로 적은 재구독 뒤 답장으로 해지", (gone, [form(sub, 30, logged=9, timed=near)], [talks(90)]), [False, True, False]),
                    ("위와 같고 못 쟀으면 어느 시간대인지 몰라 해지", (gone, [form(sub, 30, logged=9)], [talks(90)]), [False, False, False]),
                    ("접수처가 늘 한국 시각으로 적어도, 해지하고 하루 뒤에 낸 구독은 못 재도 다시 구독", ([form(unsub, 0, logged=9)], [form(sub, 1440, logged=9)]), [False, True]),
                    ("접수처가 다섯 시간 이른 시간대로 적기 시작한 새 해지", (gone, back, [form(unsub, 90, logged=-5)]), [False, True, False]),
                    ("접수처가 해지를 한국 시각으로 적고, 30분 뒤 다시 한 구독에는 시각을 안 적음", ([form(unsub, 0, logged=9, timed=near)], [form(sub, 30, logged=None, timed=near)]), [False, True]),
                    ("위와 같고 못 쟀으면 기기 시계만으로는 믿을 수 없어 해지", ([form(unsub, 0, logged=9)], [form(sub, 30, logged=None)]), [False, False]),
                    ("구독하고 40초 뒤 해지했는데 접수처가 해지를 다섯 시간 이르게 적고 구독 알림은 1분 늦음", ([form(unsub, 1, sec=20, logged=-5, late=0.2)], [form(sub, 0, sec=40, late=1)]), [False, False]),
                    ("구독하고 4분 뒤 해지했는데 접수처가 구독을 한국 시각으로 적고 알림도 10시간 늦음", ([form(unsub, 4)], [form(sub, 0, late=600, logged=9)]), [False, False]),
                    ("위와 같고 답장으로 해지, 한꺼번에", ([talks(4), form(sub, 0, late=600, logged=9)],), [False]),
                    ("시계가 2분 빠른 기기로 구독하고 같은 1분 안에 답장으로 해지", ([form(sub, 0, clock=120)], [talks(0.5)]), [True, False]),
                    ("지난 알림을 붙여 넣은 답장으로 해지", (gone, back, [talks(90, "\n\nunsubscribed_at:\n2020-01-01T01:00:00.000Z\n\nSubmitted 01:00 AM - 1 January 2020")]), [False, True, False]),
                    ("시계가 하루 느린 기기로 다시 구독", (gone, [form(sub, 30, clock=-86400, timed=near)]), [False, True]),
                    ("위와 같고 못 쟀으면 가릴 수 없어 해지", (gone, [form(sub, 30, clock=-86400)]), [False, False]),
                    ("위와 같고 다음 날 한 번 더 신청하면 다시 구독", (gone, [form(sub, 30, clock=-86400)], [form(sub, 1470, clock=-86400)]), [False, False, True]),
                    ("못 잰 구독 1초 뒤 해지했는데 접수처가 구독의 날짜를 하루 늦게 적고 기기 시각은 안 적힘", ([bare(form(sub, 0, logged=24))], [form(unsub, 0, sec=1)]), [True, False]),
                    ("못 잰 구독 1초 뒤 해지했는데 접수처가 구독을 하루 밀려 처리하고 기기는 110초 빠름", ([form(unsub, 0, sec=1)], [form(sub, 0, clock=110, logged=24, late=1441)]), [False, False]),
                    # 접수처가 신청을 1분 넘게 늦게 적으면 잰 폭과 어긋난다. 잰 폭을 버리고 접수처를 믿으면 해지한 분을 다시 넣는다(2026-12-28 재검수)
                    *((f"구독 1초 뒤 해지했는데 접수처가 구독을 62초 늦게 적고 알림은 {late}초 늦음({'잼' if timed else '못 잼'}, {i})", runs, [False] * len(runs))
                      for late in (122, 240, 719, 3600) for timed in (tight, None) for x in [form(sub, 0, sec=48, late=late / 60, logged=62 / 3600, timed=timed)]
                      for i, runs in enumerate((([*tardy, x],), (tardy, [x]), ([tardy[0]], [x], [tardy[1]])), 1)),
                    ("위와 같고 구독 알림이 먼저 옴", ([form(sub, 0, sec=48, late=63 / 60, logged=62 / 3600, timed=tight)], tardy), [True, False]),
                    # 접수처 시계가 느려 해지를 실제보다 이르게 적으면, 적힌 분만 믿을 때 그 앞의 구독이 이긴다
                    *((f"구독 30초 뒤 해지했는데 접수처가 해지를 {early}초 이르게 적고 알림은 {late}초 뒤({'잼' if timed else '못 잼'})",
                       ([form(sub, 0, timed=tight)], [form(unsub, 0, sec=30, logged=-early / 3600, late=late / 60, timed=timed)]), [True, False]) for early in (62, 90, 200) for timed in (tight, None) for late in (2, 90)),
                    ("구독 20초 뒤 시계가 55초 느린 다른 기기로 해지했는데 못 잼", ([form(sub, 0, timed=tight)], [form(unsub, 0, sec=20, clock=-55)]), [True, False]),
                    ("접수처가 해지를 62초 늦게 적고 곧 알림이 왔는데, 8초 뒤 다시 구독", ([form(unsub, 0, sec=48, logged=62 / 3600, late=64 / 60, timed=tight)], [form(sub, 2, timed=tight)]), [False, True]),
                    ("위와 같은 해지를 하고 3분 뒤 다시 구독했는데, 해지 알림은 그 뒤에 하나만 옴", ([form(sub, 4, timed=tight)], [form(unsub, 0, sec=48, logged=62 / 3600, late=5.5, timed=tight)]), [True, True]),
                    # 시각을 못 쟀거나 틀리게 쟀는데 다른 증거까지 틀릴 때
                    ("구독 40초 뒤 해지했는데, 10분 묵은 시각을 받아 적고 접수처도 다섯 시간 이르게 적음", ([form(sub, 0, timed=near)], [form(unsub, 0, sec=40, logged=-5, timed=(-600, -598))]), [True, False]),
                    ("구독 1초 뒤 해지했는데, 못 잰 구독이 2초 뒤인 다음 분으로 적히고 기기도 45초 빠름", (tardy[:1], [form(sub, 0, sec=48, clock=45, logged=2 / 3600, late=20 / 60)], tardy[1:]), [False, False, False]),
                    *((f"구독 1초 뒤 해지했는데, 못 잰 구독이 62초 늦게 적히고 기기는 {clock}초 빠름", (tardy, [form(sub, 0, sec=48, clock=clock, logged=62 / 3600, late=122 / 60)]), [False, False]) for clock in (3, 45, 200)),
                    ("접수처가 한국 시각으로 적는데 9시간 빠른 기기로 구독하고 1분 뒤 해지, 구독 알림은 2분 늦음", ([form(unsub, 1, logged=9)], [form(sub, 0, clock=32400, late=2, logged=9)]), [False, False]),
                    ("해지 5분 뒤 다시 구독했는데 접수처가 구독을 2분 늦게 적어도, 쟀으면 다시 구독", (gone, [form(sub, 5, logged=2 / 60, late=2.2, timed=near)]), [False, True]),
                    ("구독 1초 뒤 해지했는데, 2분 빠른 시각을 받아 적은 구독이 2초 뒤인 다음 분으로 적힘", (tardy[:1], [form(sub, 0, sec=48, logged=2 / 3600, late=130 / 60, timed=(118, 120))], tardy[1:]), [False, False, False]),
                    ("구독 20초 뒤 해지했는데, 못 잰 구독이 한국 시각으로 적히고 알림도 9시간 늦고 기기는 2분 빠름", ([form(unsub, 0, sec=20, timed=near)], [form(sub, 0, clock=120, logged=9, late=541)]), [False, False]),
                    ("접수처가 한국 시각으로 적은 잰 해지 20초 뒤의 재구독, 해지 알림은 1분 늦음", ([form(unsub, 0, logged=9, late=1, timed=near)], [form(sub, 0, sec=20, logged=9, late=1, timed=near)]), [False, True]),
                    ("기기 시각이 안 적힌 해지 두 번, 그 사이에 다시 구독", ([bare(form(unsub, 0))], [form(sub, 30)], [bare(form(unsub, 90))]), [False, True, False]),
                    # 기기 시계가 120초 느린 다른 기기의 해지라 두 해지에 적힌 기기 시각이 1000분의 1초까지 같다 — 번호가 다르면 다른 신청이다
                    ("기기 시각이 똑같이 적힌 해지 두 번, 그 사이에 다시 구독", ([same[0]], [same[1]], [same[2]]), [False, True, False]),
                    ("위와 같고 한꺼번에", (same,), [False]),
                    ("위와 같고 첫 해지의 둘째 알림이 5분 늦음(그것은 같은 신청)", ([same[0]], [same[1]], [form(unsub, 0, sec=-5, late=5, timed=near)], [same[2]]), [False, True, True, False]),
                    *((f"기기 시각이 똑같이 적힌 해지 두 번, 그 사이에 다시 구독({how})", ([a], [x], [b]), [False, True, False]) for how, (a, x, b) in
                      (("해지는 둘 다 번호를 싣기 전의 화면", aged), ("앞의 해지만", (*aged[:2], same[2])), ("뒤의 해지만", (*same[:2], aged[2])),
                       ("잰 값은 있는데 번호가 없음", [numbered(m) for m in same]), ("번호까지 같게 적힘", (*same[:2], numbered(same[2], same[0]))))),
                    ("번호를 싣기 전의 화면에서 해지 두 번, 그 사이에 다시 구독, 한꺼번에", (aged,), [False]),
                    ("번호까지 같게 적힌 해지 두 번, 그 사이에 다시 구독했는데 나중 해지의 알림이 먼저 옴", ([numbered(same[2], same[0]), *same[1::-1]],), [False]),
                    ("위와 같고 해지마다 알림이 두 통", ([aged[0], older(form(unsub, 0, sec=-5, late=.05))], [aged[1]], [aged[2], older(form(unsub, 2, sec=-5, clock=-120, late=.05))]), [False, True, False]),
                    *((f"번호가 같게 적힌 새 해지, 구독은 앞의 해지에 이어 냄({i})", runs, [False, True, False][-len(runs):]) for i, runs in
                      enumerate((([shut], [relink], [numbered(form(unsub, 0, sec=15), shut)]), ([shut, relink, numbered(form(unsub, 0, sec=15), shut)],)), 1)),
                    *((f"앞의 해지와 번호도 기기 시각도 같게 적혔지만 그 알림이 온 뒤에 낸 새 해지(앞의 해지는 {how}, {i})", runs, [False, True, False][-len(runs):])
                      for how, first in (("못 잼", shut), ("못 쟀고 기기 시각도 안 적힘", bare(shut))) for i, runs in enumerate((([first], [relink], [posed]), ([first, relink, posed],)), 1)),
                    ("위와 같고 두 해지보다 확실히 뒤에 다시 구독", ([shut], [posed], [form(sub, 30, after=shut)]), [False, False, True]),
                    *((f"한 해지의 알림 둘({how}), 이어 다시 구독, 그 뒤 번호만 같게 적힌 새 해지", ([a], [b], [relink], [numbered(form(unsub, 0, sec=15), shut)]), [False, False, True, False])
                      for how, a, b in (("칸이 빠진 것이 먼저", bare(shut), form(unsub, 0, sec=5, late=2 / 60)), ("온전한 것이 먼저", shut, bare(form(unsub, 0, sec=5, late=2 / 60))))),
                    ("해지, 재구독, 다음 날 하루 느린 기기로 한 새 해지(못 잼)인데 번호도 기기 시각도 앞의 해지와 같게 적힘", ([form(unsub, 0, timed=tight)], back, [numbered(form(unsub, 1500, clock=-90000), gone[0])]), [False, True, False]),
                    ("5분 빠른 기기로 잰 해지, 재구독, 번호도 기기 시각도 같게 적힌 새 해지(못 잼)인데 새 해지의 알림이 먼저 옴", ([numbered(form(unsub, 5), ahead_timed), form(sub, 2, late=4, timed=tight), ahead_timed],), [False]),
                    ("1초 남짓한 사이에 해지, 재구독, 번호도 기기 시각도 같게 적힌 새 해지. 폭은 겹쳐도 잰 값이 다르면 다른 신청", ([form(unsub, 0, sec=5, timed=(-.5, .4))], [form(sub, 0, sec=5.9, late=1 / 60, timed=(-.1, .3))],
                      [numbered(form(unsub, 0, sec=6.1, clock=-1.1, late=1 / 60, timed=(-.9, .4)), form(unsub, 0, sec=5))]), [False, True, False]),
                    ("10분 빠른 기기로 해지하고 5분 뒤 이어 다시 구독했는데, 늦게 온 같은 해지인지 새 해지인지 가릴 수 없으면 해지", ([ahead_off], [form(sub, 5, after=ahead_off)], [either]), [False, True, False]),
                    ("이어 냈다고 적혔는데 잰 때는 그 해지보다 앞이면 기록이 어긋난 것이라 해지", ([form(unsub, 0, timed=tight)], [form(sub, 0, sec=-8, timed=tight, after=form(unsub, 0))]), [False, False]),
                    ("같은 해지의 둘째 알림에 잰 때가 빠져 있어도 새 해지가 아님", ([form(unsub, 0, timed=near)], [form(sub, 1, timed=near)], [form(unsub, 0, late=60)]), [False, True, True]),
                    ("이어 다시 구독했는데 같은 해지가 둘째 폼에는 10분 늦게 접수됨", ([shut], [relink], [form(unsub, 0, sec=5, logged=1 / 6, late=10.1)]), [False, True, True]),
                    *((f"접수처가 늘 한국 시각으로 적는데 구독 8분 뒤 해지, 구독 알림은 {late}초 늦음({'잼' if timed else '못 잼'}, {i})", runs, [False] * len(runs))
                      for late in (32394, 32994, 33600, 36000) for timed in (near, None) for off in [[form(unsub, 8, sec=10, late=x / 60, logged=9, timed=timed) for x in (1, 4)]]
                      for x in [form(sub, 0, sec=-5, late=late / 60, logged=9, timed=timed)] for i, runs in enumerate((([*off, x],), (off, [x]), ([off[0]], [x], [off[1]])), 1)),
                    ("접수처가 늦게 적은 해지 알림이 먼저 와서 보류한 재구독, 둘째 알림으로 순서가 확인되면 되살림", ([soon], [slow_log], [prompt]), [True, False, True]),
                    ("위와 같고 앞의 둘은 한꺼번에", ([soon, slow_log], [prompt]), [False, True]),
                    ("위와 같고 해지 알림이 셋이어도 한 번만", ([soon], [slow_log], [prompt], [form(unsub, 0, sec=-5, late=60, timed=tight)]), [True, False, True, True]),
                    ("위와 같고 잰 때만 빠진 해지 알림이 먼저", ([soon], [blurred], [prompt]), [True, False, True]),
                    ("보류한 재구독을 되살린 뒤 새로 해지", ([soon], [slow_log], [prompt], [form(unsub, 5, timed=tight)]), [True, False, True, False]),
                    ("보류하는 사이 새로 해지했으면 둘째 알림이 와도 해지", ([soon], [slow_log], [form(unsub, 2, sec=-1, timed=tight)], [prompt]), [True, False, False, False]),
                    ("위와 같고 새 해지가 둘째 알림과 한꺼번에", ([soon], [slow_log], [prompt, form(unsub, 1, late=2, timed=tight)]), [True, False, False]),
                    ("위와 같고 답장으로 해지", ([soon], [slow_log], [talks(1.9)], [prompt]), [True, False, False, False]),
                    # 되살리는 것은 지난 실행이 보류로 적어 둔 구독뿐이다. 받은편지함만 보고 짐작하면, 나중의 해지를 반영하고 그 알림을 보관했을 때 해지한 분을 다시 넣는다(2026-12-28 재검수에서 찾은 것)
                    ("보류하는 사이 새로 해지하고 그 알림을 보관함으로 치운 뒤, 앞 해지의 둘째 알림이 옴", ([soon], [slow_log], [form(unsub, 1, timed=tight)], None, [prompt]), [True, False, False, False]),
                    ("위와 같고 답장으로 해지", ([soon], [slow_log], [talks(1.5)], None, [prompt]), [True, False, False, False]),
                    ("위와 같고 구독과 앞 해지를 한꺼번에 읽음", ([soon, slow_log], [form(unsub, 1, timed=tight)], None, [prompt]), [False, False, False]),
                    ("위와 같고 그 뒤 또 다른 해지의 두 알림이 옴", ([soon], [slow_log], [form(unsub, 1, timed=tight)], None, [other_off[0]], [prompt], [other_off[1]]), [True, False, False, False, False, False]),
                    ("나중의 해지를 반영하고 보관한 뒤에, 앞 해지의 알림 둘이 차례로 늦게 옴", ([soon], [form(unsub, 1, timed=tight)], None, [slow_log], [prompt]), [True, False, False, False]),
                    ("보류하게 한 해지 알림을 보관하면 다시 견줄 수 없어 해지", ([soon], [slow_log], None, [prompt]), [True, False, False]),
                    ("위와 같고 두 해지 가운데 하나만 보관", ([soon], [slow_log], [other_off[0]], None, [prompt]), [True, False, False, False]),
                    ("보류한 뒤 다른 분의 신청만 읽은 실행이 끼어도 되살림", ([soon], [slow_log], [form(sub, 3, who="c@example.com")], [prompt]), [True, False, False, True]),
                    ("보류하는 사이 한 번 더 구독한 것도 가릴 수 없었다가 함께 되살림", ([soon], [slow_log], [form(sub, 1, late=1, timed=tight)], [prompt]), [True, False, False, True]),
                    ("시각이 안 적힌 같은 해지까지 반영한 뒤 늦게 온 재구독", (gone + [form(unsub, 0, late=60, logged=None)], [form(sub, 30, late=120, timed=near)]), [False, True]),
                    ("한꺼번에 온 해지·재구독·시각이 안 적힌 같은 해지", (gone + back + [form(unsub, 0, late=60, logged=None)],), [True]),
                    ("시각이 안 적힌 겹친 알림을 건너뛴 뒤, 그 알림이 오기 전에 낸 새 해지", (gone, back, [form(unsub, 0, late=60, logged=None)], [form(unsub, 45, late=30)]), [False, True, True, False]),
                    ("해지보다 먼저 냈지만 늦게 온, 시각이 안 적힌 구독", ([form(unsub, 30)], [form(sub, 0, late=60, logged=None)]), [False, False]),
                    ("해지보다 먼저 냈지만 늦게 온, 한국 시각으로 적힌 구독", ([form(unsub, 30)], [form(sub, 0, late=60, logged=9)]), [False, False]),
                    ("위와 같고 구독 알림이 20시간 늦음", ([form(unsub, 30)], [form(sub, 0, late=1200, logged=None)]), [False, False]),
                    ("위와 같고 기기 시각도 안 적힘", ([form(unsub, 30)], [bare(form(sub, 0, late=1200, logged=None))]), [False, False]),
                    ("시계가 하루 빠른 기기의 시각 없는 구독 뒤 답장으로 해지", ([form(sub, 0, clock=86400, logged=None)], [talks(30)]), [True, False]),
                    ("시계가 하루 빠른 기기로 해지하고 30분 뒤 다른 기기로 다시 구독", ([form(unsub, 0, clock=86400), form(sub, 30)],), [True]),
                    ("다른 분이 나중에 낸 구독을 먼저 반영", ([form(sub, 120, who="c@example.com")], [form(unsub, 0, late=180)]), [True, False]),
                    # 서버 시계로 잰 때가 있으면 그것으로 가린다(assets/clock.js) — 기기 시계, 온 순서, 접수처가 적은 분은 보지 않는다
                    ("잰 신청: 해지하고 4초 뒤 다시 구독, 해지 알림은 3초 뒤", ([form(unsub, 0, late=3 / 60, timed=near), form(sub, 0, sec=4, late=1 / 60, timed=near)],), [True]),
                    ("위와 같고 따로 읽음", ([form(unsub, 0, late=3 / 60, timed=near)], [form(sub, 0, sec=4, late=1 / 60, timed=near)]), [False, True]),
                    ("잰 신청: 두 시간 빠른 기기로 해지하고 10초 뒤 한 시간 느린 기기로 다시 구독", ([form(unsub, 0, clock=7200, timed=near)], [form(sub, 0, sec=10, clock=-3600, late=5, timed=near)]), [False, True]),
                    ("잰 신청: 구독하고 4초 뒤 해지, 구독은 한 시간 빠른 기기에서 내고 알림이 5분 늦음", ([form(unsub, 0, sec=4, timed=near)], [form(sub, 0, clock=3600, late=5, timed=near)]), [False, False]),
                    ("잰 신청: 구독하고 4초 뒤 해지했는데 접수처가 구독을 다음 분으로 적음", ([form(unsub, 0, sec=49, timed=near), form(sub, 0, sec=45, clock=45, late=13 / 60, logged=12 / 3600, timed=near)],), [False]),
                    ("잰 신청: 1초 사이라 폭이 겹치면 가릴 수 없어 해지", ([form(unsub, 0, late=2 / 60, timed=near), form(sub, 0, sec=1, late=2 / 60, timed=near)],), [False]),
                    ("잰 신청: 구독하고 0.2초 뒤 해지, 해지 알림이 같은 초에 옴", ([split[1]], [split[0]]), [False, False]),
                    ("위와 같고 한꺼번에", ([split[1], split[0]],), [False]),
                    ("답장으로 해지하고 10초 뒤 잰 구독", ([talks(0)], [form(sub, 0, sec=10, clock=-60, timed=near)]), [False, True]),
                    ("답장이 적힌 받은 시각 1.6초 뒤에 잰 구독은 가릴 수 없어 해지(실제로는 더 늦게 받았을 수 있다)", ([talks(0)], [form(sub, 0, sec=1.6, late=3 / 60, timed=(-.1, .1))]), [False, False]),
                    ("위와 같고 2.5초 뒤면 다시 구독", ([talks(0)], [form(sub, 0, sec=2.5, late=3 / 60, timed=(-.1, .1))]), [False, True]),
                    ("잰 구독을 하고 10초 뒤 답장으로 해지, 구독 알림은 5분 늦음", ([talks(0.5)], [form(sub, 0, sec=20, clock=60, late=5, timed=near)]), [False, False]),
                    ("못 잰 해지라도 알림을 받은 뒤에 잰 구독", ([form(unsub, 0, clock=300, late=2 / 60)], [form(sub, 0, sec=10, timed=near)]), [False, True]),
                    # 기기 시계가 접수처의 시간대와 똑같이 어긋나거나, 시각이 안 적힌 알림이 하루 늦을 때(2026-12-28 에 무작위로 찾은 것) — 기기 시계는 보지 않는다
                    ("하루 빠른 기기로 구독하고 50분 뒤 해지, 구독 알림은 시각이 안 적힌 채 25시간 늦음", ([form(unsub, 50)], [form(sub, 0, clock=86400, late=1500, logged=None)]), [False, False]),
                    ("접수처가 한국 시각으로 적는데 9시간 빠른 기기로 구독하고 1분 뒤 해지, 구독 알림은 10시간 늦음", ([form(unsub, 1, logged=9)], [form(sub, 0, clock=32400, late=600, logged=9)]), [False, False]),
                    ("접수처가 다섯 시간 이르게 적는데 다섯 시간 느린 기기로 구독 1분 뒤 해지", ([form(sub, 0, logged=-5), form(unsub, 1, clock=-18000, logged=-5)],), [False]),
                    ("받은 때보다 나중이라고 적은 구독 뒤의 해지", ([form(sub, 0, timed=(10 ** 9, 10 ** 9))], [form(unsub, 30, timed=near)]), [True, False]),
                    ("받은 때보다 나중이라고 적은 해지 뒤의 재구독", ([form(unsub, 0, timed=(10 ** 9, 10 ** 9))], [form(sub, 30, timed=near)]), [False, True]),
                    ("사이트가 10분 묵은 시각을 줬으면 쓰지 않음", ([form(sub, 0, timed=near)], [form(unsub, 0, sec=40, timed=(-600, -598))]), [True, False]),
                    ("30초 빠른 시각을 받아 적은 구독, 20초 뒤 해지", ([form(sub, 0, late=1 / 60, timed=(28, 30))], [form(unsub, 0, sec=20, late=1 / 60, timed=near)]), [True, False]),
                    ("30초 빠른 시각을 받아 적은 해지, 그 알림이 오고 20초 뒤 다시 구독", ([form(unsub, 0, late=1 / 60, timed=(28, 30))], [form(sub, 0, sec=20, late=1 / 60, timed=near)]), [False, True]),
                    ("위와 같고 해지 알림이 30초 늦으면 가릴 수 없어 해지", ([form(unsub, 0, late=30 / 60, timed=(28, 30))], [form(sub, 0, sec=20, late=1 / 60, timed=near)]), [False, False]),
                    ("2분 빠른 시각을 받아 적은 구독 뒤의 해지, 구독 알림은 5분 늦음", ([form(unsub, 1, timed=near)], [form(sub, 0, late=5, timed=(118, 120))]), [False, False]),
                    ("앞뒤가 뒤집힌 값을 적은 구독 뒤의 해지, 구독 알림은 5분 늦음", ([form(unsub, 0, sec=20, timed=near)], [form(sub, 0, late=5, timed=(40, -1))]), [False, False]),
                    ("잠들었다 깬 기기라 폭이 넓으면 쓰지 않음", ([form(unsub, 0, timed=near)], [form(sub, 30, timed=wide)]), [False, True])):
                expect((on := story(*runs)) == want, f"{name}: 명단에 있어야 하는 때 {want}, 실제 {on}")
                expect(None in runs or ends([m for new in runs for m in new]) == {want[-1]}, f"{name}: 같은 알림인데 몇 번에 나눠 읽느냐에 따라 명단이 달라진다")
                if not re.search(r"after_unsub|between:\\n\d", str(runs)):
                    want = unnumbered.get(name, want)
                    expect((on := story(*(new and [older(m) for m in new] for new in runs))) == want, f"{name}(번호를 싣기 전의 화면): 명단에 있어야 하는 때 {want}, 실제 {on}")
            # 되살릴 때의 환영 메일: 처음 넣는 것이면 보내고, 전에 넣으면서 이미 보냈으면 다시 보내지 않는다
            tail = form(sub, 0, late=2.2, timed=tight), form(unsub, 0, sec=-5, late=5, timed=tight)   # 구독 알림이 slow_log 보다 늦게 왔을 때, 그 뒤의 둘째 해지 알림
            later = form(sub, 0, sec=2, timed=tight)   # soon 을 내고 2초 뒤 한 번 더 신청
            for name, runs, on, mail in (("구독부터 반영해 환영 메일이 이미 감", ([soon], [slow_log], [prompt]), [True, False, True], [True, False, False]),
                                         ("늦게 적은 알림이 하나 더 낌", ([soon], [slow_log], [slow_log], [prompt]), [True, False, False, True], [True, False, False, False]),
                                         ("구독과 늦게 적힌 해지를 한꺼번에 읽어 넣은 적이 없음", ([soon, slow_log], [prompt]), [False, True], [False, True]),
                                         ("해지 알림이 먼저 와서 구독을 넣은 적이 없음", ([slow_log], [tail[0]], [tail[1]]), [False, False, True], [False, False, True]),
                                         ("보류한 구독이 둘이고 그중 하나는 이미 넣었던 것", ([soon], [slow_log], [later], [prompt]), [True, False, False, True], [True, False, False, False]),
                                         ("한 시간 전에 구독했던 분", ([form(sub, -60, timed=tight)], [slow_log], [tail[0]], [tail[1]]), [True, False, False, True], [True, False, False, True]),
                                         ("다른 분은 전에 넣은 적이 있음", ([form(sub, -60, timed=tight, who="c@example.com")], [slow_log], [tail[0]], [tail[1]]), [False, False, False, True], [False, False, False, True]),
                                         ("한 번 되살린 구독이 다른 해지 알림에 또 보류됐다가 되살아남", ([slow_log], [tail[0]], [tail[1]], *([m] for m in other_off)), [False, False, True, False, True], [False, False, True, False, False])):
                expect((got := (story(*runs, known=False), list(greets))) == (on, mail), f"되살린 구독, {name}: 명단과 환영 메일이 {(on, mail)} 이어야 하는데 {got}")
            # 보류 기록: 번호만 적고, 읽을 것이 없는 실행에서는 그대로 두고, 되살리면 지운다
            box = {101: soon, 102: slow_log, 103: prompt, 104: tail[1]}
            until = lambda n: {u: m for u, m in box.items() if u <= n}
            noted = {"uidvalidity": 1, "last_uid": 102, "held": [[101, 1]]}
            expect((got := run({**at, "last_uid": 101}, until(102))[0]) == noted, f"보류한 구독을 번호로 적어 두지 않는다: {got}")
            ads = {u: ("광고", "") for u in range(103, 103 + ss.MOVE_GAP)}
            expect((got := run(noted, {**until(102), **ads})[0]) == {**noted, "last_uid": 102 + ss.MOVE_GAP}, f"새 신청이 없던 실행이 보류 기록을 지운다: {got}")
            for names, state, want in (("a@example.com", noted, ("a@example.com,\nb@example.com", [])), ("a@example.com, b@example.com", noted, (None, [])), ("a@example.com", {**at, "last_uid": 102}, (None, []))):   # 보통 · 명단만 고치고 끊긴 뒤 다시 읽음 · 기록이 없음
                os.environ["SUBSCRIBERS"] = names
                expect((got := run(state, until(103))) == ({"uidvalidity": 1, "last_uid": 103}, *want), f"명단 {names}, 기록 {state.get('held')}: 되살린 뒤의 기록·명단·환영 메일이 {want} 이어야 하는데 {got}")
            os.environ["SUBSCRIBERS"] = "a@example.com"
            stranger = form(sub, 9, who="c@example.com")
            for what, last, mails, want in (("보류 기록을 버린 뒤에 새로 한 신청까지 보류로 적지 않는다", {"last_uid": 102}, {**until(102), 103: later}, [[103, 0]]),
                                            ("다른 신청으로 이미 넣은 분의 가릴 수 없던 신청을 보류로 적는다", {}, {101: slow_log, 102: soon, 103: form(sub, 5, timed=tight)}, None),
                                            ("보류할 때 구독자였나를 다음 실행에서 고쳐 적는다", {"last_uid": 102, "held": [[101, 1]]}, {101: soon, 102: slow_log, 103: other_off[0]}, [[101, 1]])):
                expect((got := run({**at, **last}, mails)[0].get("held")) == want, f"{what}: {want} 이어야 하는데 {got}")
            # 그 앞뒤로 온 메일이 하나라도 치워졌으면 되살리지 않는다. 치워진 것이 새 해지였을 수 있다. 위치만 옮기는 실행도 그 기록을 버린다
            for state, more in ((noted, {**ads, 150: None}), ({**noted, "login_alert": "2026-12-28"}, {103: None, 104: ("광고", "")})):
                expect((got := run(state, {**until(102), **more})[0]) == {"uidvalidity": 1, "last_uid": max(more)}, f"읽기 전에 치워진 메일이 있는데 위치만 옮기며 보류 기록을 남긴다: {got}")
            for what, mails, want in (("뒤에 온 것", {103: None, 104: prompt}, None), ("맨 끝에 온 것", {103: prompt, 104: None}, None), ("보류하게 한 해지 알림", {102: None, 103: prompt}, None), ("구독 알림보다 200통 앞에 온 것", {-99: None, 103: prompt}, None), ("201통 앞에 온 것", {-100: None, 103: prompt}, "a@example.com,\nb@example.com")):
                expect((got := run(noted, {**until(102), **mails})) == ({"uidvalidity": 1, "last_uid": max(u for u in mails if mails[u])}, want, []), f"{what}이 치워진 뒤 되살릴 구독이 {want} 이어야 하는데 {got}")
            told, Box.response = Box.response, lambda self, name: (name, [b"1"] if name == "UIDVALIDITY" else [None])
            expect(run(noted, until(103)) == ({"uidvalidity": 1, "last_uid": 103}, None, []), "메일함이 다음 번호를 알려 주지 않아 맨 끝에서 치워진 메일을 알 수 없는데 되살린다")
            with contextlib.redirect_stdout(io.StringIO()) as log:
                ss.read_events(Box(until(103)), "me@example.com", noted, {"a@example.com"})
            Box.response = told
            with contextlib.redirect_stdout(io.StringIO()) as usual:
                ss.read_events(Box(until(103)), "me@example.com", noted, {"a@example.com"})
            expect("UIDNEXT" in log.getvalue() and "UIDNEXT" not in usual.getvalue(), "메일함이 다음 번호를 안 알려 줄 때만 로그에 남겨야 한다")
            expect(run(noted, {**until(102), 103: None, 104: form(sub, 3, who="a@example.com")})[0] == {"uidvalidity": 1, "last_uid": 104}, "치워진 메일이 있는데 다른 분의 신청을 읽으며 보류 기록을 남긴다")
            # 해지 알림이 60일이 지나 안 읽히면 남은 구독이 확실해 보인다(여기서는 그 자리에 광고를 뒀다). 그분에게서 새로 온 알림이 없으면 순서가 확인된 것이 아니다
            expect((got := run(noted, {101: soon, 102: ("광고", ""), 103: stranger})) == ({"uidvalidity": 1, "last_uid": 103}, "a@example.com,\nc@example.com", ["c@example.com"]), f"보류한 분의 새 알림도 없이 다른 분의 신청만 읽고 되살린다: {got}")
            expect(run({**noted, "uidvalidity": 9}, until(103)) == ({"uidvalidity": 1, "last_uid": 103}, None, []), "메일함이 바뀌어 번호가 달라졌는데 옛 번호로 적은 보류 기록을 쓴다")
            expect(run({**noted, "login_alert": "2026-12-28"}, until(102))[0] == noted, "로그인 막힘 표시를 지우면서 보류 기록도 지운다")
            expect(run({**at, "last_uid": 103}, box)[1:] == (None, []), "손으로 뺀 분을, 이미 끝난 해지의 셋째 알림이 왔다고 다시 넣는다")
            expect("held" not in (state := run({**at, "last_uid": 101}, until(102))[0]) and run(state, until(103))[1] is None, "손으로 뺀 분의 구독을 보류로 적어 두었다가 되살린다")
            # 다시 구독한 뒤 20초에 또 해지했다. 그 알림을 어느 때 치웠든 나중에 온 첫 해지의 둘째 알림에 되살아나면 안 된다
            final, last_reply, other_sub = form(unsub, 0, sec=20, timed=tight), talks(0.4), form(sub, 1, who="c@example.com", timed=tight)
            expect((got := run(noted, {**until(102), 103: final})) == ({"uidvalidity": 1, "last_uid": 103}, None, []), f"보류한 뒤 확실히 나중에 한 해지가 왔는데 보류 기록을 지우지 않는다: {got}")
            for name, runs, on in (("반영한 뒤 치움", ([soon], [slow_log], [final], None, [prompt]), [True, False, False, False]), ("첫 해지 알림보다 먼저 반영하고 치움", ([soon], [final], None, [slow_log], [prompt]), [True, False, False, False]),
                                   ("구독 알림이 늦은 사이에 반영하고 치움", ([final], None, [soon, slow_log], [prompt]), [False, False, False]), ("읽기 전에 치움", ([soon], (final,), None, [slow_log], [prompt]), [True, False, False]),
                                   ("첫 해지 알림과 함께 왔는데 읽기 전에 치움", ([soon], (slow_log, final), None, [stranger], [prompt]), [True, False, False]), ("둘째 알림 바로 뒤에 왔는데 읽기 전에 치움", ([soon], [slow_log], (prompt, final), None, []), [True, False, False]),
                                   ("구독 알림이 늦은 사이에 왔는데 읽기 전에 치우고 다른 분의 신청이 옴", ((final,), None, [other_sub], [soon, slow_log], [prompt]), [True, False, False]), ("답장으로 한 해지를 반영한 뒤 치움", ([soon], [slow_log], [last_reply], None, [prompt]), [True, False, False, False]),
                                   ("구독 알림이 늦은 사이에 답장으로 한 해지를 반영하고 치움", ([last_reply], None, [soon, slow_log], [prompt]), [False, False, False]),
                                   ("구독 알림이 늦은 사이에 반영하고 치웠는데, 구독하기 전에 받은 다른 메일을 치웠다가 되돌려 놓음", ([final], None, (("광고", "", "x", "28-Dec-2026 00:58:00 +0000"),), [soon, slow_log], [prompt]), [False, False, False])):
                expect((got := story(*runs)) == on, f"다시 구독하고 또 해지한 알림을 {name}: 명단에 있어야 하는 때 {on}, 실제 {got}")
            os.environ["SUBSCRIBERS"] = env["SUBSCRIBERS"]
            # 기록이 하나만 틀려서는 해지를 놓치지 않는다: 접수처가 적은 분, 기기 시계, 알림이 온 때를 하나씩 하루까지 틀리게 해 본다(구독 1초 뒤에 해지). 접수처가 신청을 통째로 밀려 처리하면 적은 분과 알림이 함께 늦는다
            slips = [(kind, {name: x}) for name, xs in (("logged", (None, .02, .1, 1, 9, 24)), ("clock", (4, 45, 200, 3600, 86400)), ("late", (.5, 2, 9, 60, 600, 1500)))
                     for x in (*xs, *(-x for x in xs if x and name != "late")) for kind in (sub, unsub)]
            slips += [(kind, {"logged": h, "late": 60 * h + 1}) for h in (.02, .1, 1, 9, 24, 72) for kind in (sub, unsub)]
            for kind, slip in slips:
                for on, off in ((x, y) for x in (tight, None) for y in (tight, None, "답장")):
                    if kind == unsub and off == "답장":
                        continue
                    pair = [(k, sec, {"late": 1 / 60, "timed": t, **(slip if k == kind else {})}) for k, sec, t in ((sub, 48, on), (unsub, 49, off))]
                    mails = [m for _, m in sorted(((sec + 60 * f["late"], talks((sec + 1) / 60) if f["timed"] == "답장" else form(k, 0, sec=sec, **f)) for k, sec, f in pair), key=lambda x: x[0])]
                    for runs in ([mails], [[m] for m in mails]):
                        expect(not (got := story(*runs))[-1], f"구독 1초 뒤 해지했는데 기록 하나({'해지' if kind == unsub else '구독'} {slip})가 틀렸다고 해지를 놓친다(구독 {'잼' if on else '못 잼'}, 해지 {'답장' if off == '답장' else '잼' if off else '못 잼'}) {got}")
            odd = [f"From: b@example.com\r\nSubject: {s}\r\nContent-Type: text/plain; charset={label}\r\n\r\n".encode() + "수신 거부".encode(real)
                   for s, label, real in (("=?x-windows-949?Q?Re=3A_[EDIT_H]_=C5=E4=BD=BA=C6=AE?=", "x-windows-949", "cp949"), ("Re: [EDIT H] =?utf-8?Q?=ED=86?=", "undefined", "utf-8"),
                                          ("Re: [EDIT H] =?utf-8?B?a?=", "x-unknown", "utf-8"), ("Re: [EDIT H] =?undefined?Q?a?=", "idna", "cp949"))]
            expect([story([m]) for m in odd] == [[False]] * 4, "글자 이름표가 낯설거나 제목이 깨진 메일 한 통에 구독 반영이 멈추거나 해지를 놓친다")
            twice = [(u, "unsub", "b@example.com", ("a", start), start, start, None) for u in (101, 102)]
            expect([k for _, k, _ in ss.latest_only(twice)] == ["unsub", "skip"], "두 폼으로 온 해지 한 번을 로그에 두 건으로 적는다")
            mixed = [(u, kind, who, ("a", start), at, at, None) for u, kind, who, at in ((101, "unsub", "b@example.com", start), (102, "unsub", "c@example.com", start), (103, "sub", "b@example.com", start + dt.timedelta(hours=1)))]
            expect([k for _, k, _ in ss.latest_only(mixed)] == ["skip", "unsub", "sub"], "번호가 같게 적혔다고 다른 분의 해지나 다시 구독한 것까지 한 번의 신청으로 본다")
            crossed = [(u, kind, "b@example.com", ("a", start), start, start, None) for u, kind in ((101, "unsub"), (102, "sub"))]
            expect([k for _, k, _ in ss.latest_only(crossed)] == ["unsub", "hold", "hold"], "번호가 같게 적혔다고 같은 때의 해지와 구독을 한 번의 신청으로 본다")
            early_on = [(101, "unsub", "b@example.com", ("a",), start, start, None), *((u, "sub", "b@example.com", ("b",), start + dt.timedelta(hours=h), start + dt.timedelta(hours=2), None) for u, h in ((102, 1), (103, -14)))]
            expect([k for _, k, _ in ss.latest_only(early_on)] == ["unsub", "hold", "hold", "skip"], "같은 구독의 알림 둘이 서로 어긋나는데, 해지보다 나중이라는 쪽만 믿는다")

            def says(*mails, state=at):
                """반영 로그 한 줄."""
                ss.STATE.write_text(json.dumps(state) + "\n", encoding="utf-8")
                imaplib.IMAP4_SSL, said = Box({101 + i: m for i, m in enumerate(mails)}), io.StringIO()
                with contextlib.redirect_stdout(said):
                    ss.main()
                return next(line for line in said.getvalue().splitlines() if "새 알림" in line)
            unclear = "앞뒤를 가릴 수 없는 구독 신청 1건은 해지로 둠"
            early, twin_unsub = form(sub, 0, sec=1, late=2 / 60, timed=near), [form(unsub, 0, late=x / 60, timed=near) for x in (3, 9)]
            revived = "해지로 뒀던 구독 신청 1건은 뒤에 온 알림으로 순서가 확인돼 되살림"
            expect("되살림" not in (line := says(soon, slow_log, prompt, state=noted)) and "가릴 수 없는" not in line, f"그사이 손으로 넣어 이미 명단에 있는 분을 되살렸다고 적거나 확인하라고 한다: {line}")
            os.environ["SUBSCRIBERS"] = "a@example.com"
            expect("구독 신청 1건" in (line := says(soon, slow_log, prompt, form(sub, 3, timed=tight), state=noted)) and "되살림" not in line and hello[-1:] == ["b@example.com"], f"새로 구독한 분을 보류했던 구독이 되살아난 것으로 적거나 환영 메일을 빠뜨린다: {line} {hello}")
            expect("가릴 수 없는" not in (line := says(soon, stranger, state={**at, "last_uid": 101})) and "구독 신청 1건" in line, f"손으로 뺀 분을 다른 분의 신청이 올 때마다 확인하라고 한다: {line}")
            for mails, note in (((soon, slow_log, prompt), [101, 1]), ((slow_log, *tail), [102, 0])):   # 보류할 때 구독자였든 아니든 되살린 것은 로그에 남긴다
                expect(revived in (line := says(*mails, state={**at, "last_uid": 102, "held": [note]})) and "가릴 수 없는" not in line and "구독 신청 0건 · 수신 거부 0건" in line, f"보류했던 구독을 되살리고 로그에 알리지 않는다: {line}")
            # 알림만 보면 구독인데 명단에 없다: 그사이 온 메일이 치워졌을 때 · 명단만 고치고 끊긴 실행 뒤 다시 읽을 때
            for mails, note in (((soon, None, tail[1]), {"held": [[101, 1]]}), ((soon, slow_log, prompt), {})):
                expect(unclear in (line := says(*mails, state={**at, "last_uid": 101, **note})) and "되살림" not in line, f"알림과 명단이 어긋난 구독을 말없이 버리거나 그냥 넣는다: {line}")
            os.environ["SUBSCRIBERS"] = env["SUBSCRIBERS"]
            for mails in ((soon, slow_log), (form(unsub, 0), form(sub, 30)), (soon, slow_log, prompt, tail[1])):
                expect("되살림" not in (line := says(*mails, state={**at, "last_uid": 99 + len(mails)})), f"되살린 것이 없는데 되살렸다고 적는다: {line}")
            for mails, read in (([*twin_unsub, early], 0), ([early, *twin_unsub], 0), ([early, *twin_unsub], 1), ([*twin_unsub, early], 2)):   # read = 지난 실행에서 이미 읽은 메일 수
                expect(unclear in says(*mails, state={**at, "last_uid": 100 + read}), "다시 구독한 것인지 가릴 수 없는 신청을 말없이 버린다")
            for runs in (*quick(), ([cut_off[0], lone, cut_off[1]],)):
                expect(unclear in says(*(m for run_ in runs for m in run_)), "못 재서 가릴 수 없는 재구독을 말없이 버린다")
            expect(unclear in says(form(sub, 0, sec=8, timed=tight), form(unsub, 0, clock=112, logged=112 / 3600, late=114 / 60)), "못 잰 해지를 접수처도 기기도 112초 늦게 적었다고, 8초 뒤의 재구독을 말없이 버린다")
            expect(unclear in says(ahead_off, form(sub, 5, after=ahead_off), either, state={**at, "last_uid": 102}), "늦게 온 같은 해지일 수도 있는 알림에 다시 구독한 분을 말없이 뺀다")
            expect(unclear in says(talks(0), form(sub, 0, sec=-5, timed=near)), "답장은 보내고 몇 분 뒤에 올 수도 있는데, 받기 5초 전의 구독을 말없이 버린다")
            expect(unclear in says(twin_unsub[0], early, form(unsub, 0, late=2.2, logged=2 / 60, timed=near)), "같은 해지의 둘째 알림을 접수처가 2분 늦게 적었다고, 가릴 수 없는 구독을 말없이 버린다")
            for name, mails in (("구독하고 며칠 뒤 해지", [form(sub, 0, timed=near), form(unsub, 9000, timed=near)]), ("구독하고 4초 뒤 해지", [form(sub, 0, timed=near), form(unsub, 0, sec=4, timed=near)]),
                                ("못 잰 구독 하루 뒤 답장으로 해지", [form(sub, 0), talks(1440)]), ("해지하고 하루 뒤 다시 구독", [form(unsub, 0), form(sub, 1440)]),
                                ("가릴 수 없는 신청 뒤 확실히 다시 구독", [*twin_unsub, early, form(sub, 5, timed=near)])):
                expect("가릴 수 없는" not in (line := says(*mails)), f"{name}: 확인할 것이 없는데 확인하라고 한다 — {line}")
            expect(unclear in says(*tardy, form(sub, 0, sec=48, late=122 / 60, logged=62 / 3600, timed=tight)), "잰 폭과 접수처가 적은 분이 어긋나 가릴 수 없는 구독을 말없이 버린다")
            cut, then, ahead = form(unsub, 0, late=3 / 60, timed=near), form(sub, 0, sec=4, late=1 / 60), form(sub, 0, sec=-1, clock=5, late=6 / 60)
            expect(older(then) == older(ahead) and unclear in says(cut, then), "못 잰 구독은 해지 4초 뒤에 낸 것과, 5초 빠른 기기로 해지 1초 앞에 낸 것의 알림이 번호 말고는 글자까지 같다. 가릴 수 없으니 해지를 따르고 로그에 남긴다")
            bad, fine = "2026-99-99T99:99:99.999Z", "2026-12-28T01:00:00.000Z"
            junk = [(unsub, "b@example.com", f"unsubscribed_at:\n{bad}\n\npressed_between:\n{a}/{b}\n\nSubmitted 99:99 PM - 99 December 2026\n", "28-Dec-2026 01:00:00 +0000") for a, b in ((bad, fine), (fine, bad))]
            expect([story([m]) for m in junk] == [[False]] * 2, "폼에 틀린 날짜를 넣어 보낸 신청 하나에 구독 반영이 멈추거나 해지를 놓친다")

            for bad in ("SEARCH", "FETCH"):
                class Busy(Box):
                    def uid(self, cmd, *args):
                        return ("NO", [b"System Error"]) if cmd == bad else super().uid(cmd, *args)
                try:
                    ss.read_events(Busy({101: (unsub, "b@example.com")}), "me@example.com", at, set())
                    passed = True
                except imaplib.IMAP4.error:
                    passed = False
                expect(not passed, f"메일함이 {bad} 를 거절했는데 읽은 위치를 넘긴다(그 신청이 사라진다)")

            class Inbox(Box):   # 성과 수집이 세는 쪽
                def search(self, *a):
                    return "OK", [" ".join(map(str, sorted(self.mails))).encode()]

                def fetch(self, mid, what):   # 진짜 메일함처럼 달라고 한 머리글만 준다
                    typ, got = self.uid("FETCH", mid, what)
                    want = re.search(r"HEADER\.FIELDS \((.+?)\)", what)
                    heads = [f"{k}: {v}\n" for k, v in email.message_from_bytes(got[0][1]).items() if want and k.upper() in want.group(1).split()]
                    return typ, [(b"", "".join(heads).encode() + b"\n")] if want else got
            imaplib.IMAP4_SSL = Inbox({1: (unsub, "b@example.com"), 2: (unsub, "b@example.com"), 3: (unsub, "c@example.com"), 4: (sub, "new@example.com")})
            count = collect_metrics.mailbox([], {})
            for bad in ("SEARCH", "HEADER.FIELDS", "BODY.PEEK[]"):   # 메일함이 거절하면 0건이 아니라 '수집 실패'로(main 이 남긴다)
                class No(Inbox):
                    def search(self, *a):
                        return ("NO", [b"busy"]) if bad == "SEARCH" else super().search(*a)

                    def fetch(self, mid, what):
                        return ("NO", [b"busy"]) if bad in what else super().fetch(mid, what)
                imaplib.IMAP4_SSL, kept = No(imaplib.IMAP4_SSL.mails), imaplib.IMAP4_SSL
                try:
                    counted = collect_metrics.mailbox([], {})
                except imaplib.IMAP4.error:
                    counted = "실패"
                imaplib.IMAP4_SSL = kept
                expect(counted == "실패", f"메일함이 {bad} 읽기를 거절했는데 0건으로 센다: {counted}")
            expect((count["signups_14d"], count["unsubs_14d"]) == (1, 2), f"두 폼으로 온 수신 거부 하나를 둘로 센다: {count}")
            # 답장으로 한 해지는 해지로, 일반 답장은 답장으로 — 명단을 고치는 판정과 같아야 한다(2026-12-28 검수)
            imaplib.IMAP4_SSL = Inbox(dict(enumerate([
                (answer, "e@example.com", "수신 거부"), (answer, "b@example.com", "수신 거부"), (unsub, "b@example.com"), (answer, "b@example.com", "토스트 이야기 좋았어요"),
                (answer, "c@example.com", "수신거부 버튼이 안 보여요"), (answer, "me@example.com", "수신 거부"), (answer, "me@example.com", "시험"),
                (f"Fwd: {sub}", "me@example.com", "email:\nz@example.com"), (f"Re: {sub}", "me@example.com", "email:\nz@example.com"), (sub, "d@example.com", "ref:\nig\n"), odd[0]], 1)))
            count = collect_metrics.mailbox(["2026-12-27"], {"2026-12-27": "토스트 매출은 왜 뛰었을까"})
            expect(count == {"replies": {"2026-12-27": 2}, "signups_14d": 1, "unsubs_14d": 2, "signup_refs_14d": {"ig": 1}},
                   f"성과표가 답장·해지·신청을 명단 반영과 다르게 센다: {count}")
        finally:
            ss.STATE, ss.welcome, imaplib.IMAP4_SSL, smtplib.SMTP_SSL, post_instagram._save_secret, sys.argv = saved[:6]
            for k, v in saved[6].items():
                os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)

    flows = {p.name: p.read_text(encoding="utf-8") for p in (ROOT / ".github" / "workflows").glob("*.yml")}
    names = {re.search(r"(?m)^name: (.+)$", t).group(1): f for f, t in flows.items()}
    mine = flows["sync-subscribers.yml"]
    after = re.findall(r"(?m)^      - (.+)$", mine[mine.index("workflow_run:"):mine.index("types: [completed]")])
    expect(len(after) >= 3 and set(after) <= set(names), f"구독 반영이 기다리는 작업 이름이 실제 이름과 다르다: {sorted(set(after) - set(names))}")
    loops = [n for n in after if n == "Sync EDIT H subscribers" or "Sync EDIT H subscribers" in flows[names[n]].split("jobs:")[0]]
    expect(not loops, f"서로를 끝없이 부르는 작업이 있다: {loops}")
    expect(not any(re.search(r"(?m)^  pull_request", flows[names[n]]) for n in after), "외부 PR 로 도는 작업 끝에 비밀값을 쓰는 작업을 붙였다")
    return f"신청·거부·답장 반영 · 늦게 온 알림 · 집계와 같은 판정 · 다른 작업 {len(after)}개 뒤 자동 실행"


def t_reel_hook():
    """E8 릴스 첫 장 훅(2026-10-13~): 날짜부터 켜지고, 첫 장만 크게 시작해 제자리로(위쪽 고정 — 워드마크가 음악 출처 띠와 안 겹치게)."""
    import make_reel
    ig = {"reel_hook_from": "2026-10-13"}
    expect([make_reel.hook_on(ig, k) for k in ("2026-10-12", "2026-10-13", "2026-10-16-weekly")] == [False, True, True],
           "릴스 첫 장 훅 시작 날짜가 틀린다")
    got = {}
    saved = make_reel.subprocess.run
    make_reel.subprocess.run = lambda cmd, check=True: got.setdefault("cmd", cmd)
    try:
        timing = {**make_reel.VERTICAL_TIMING, **load_config()["instagram"]["reel_hook_timing"]}
        total = make_reel.build([Path(f"r{i}.jpg") for i in range(4)], Path("out.mp4"), {"file": "x.m4a"}, "ffmpeg", timing, None, True)
    finally:
        make_reel.subprocess.run = saved
    graph = got["cmd"][got["cmd"].index("-filter_complex") + 1]
    first, rest = graph.split("[v0]", 1)
    expect("max(0,1-t/0.5)" in first and "(ih-1920)*0.1" in first and "max(0" not in rest, "확 다가오기가 첫 장에만 걸리지 않는다")
    expect(total < 9, f"훅 릴스가 {total:.1f}초 — 첫 장을 줄인 길이(약 8초)가 아니다")
    return f"첫 장 {timing['first']}초 · {total:.1f}초"


def t_goal_line():
    """북극성(2026-11-01 운영자 '구독자 1만 명'): 성과표 한눈에 목표 줄 — 지금 숫자·7일 변화·필요한 주간 성장률·지금 속도로 닿는 날."""
    import tempfile
    import collect_metrics as cm
    from edith import common
    goal = (common.load_config().get("goal") or {})
    expect(goal.get("subscribers") == 10000 and goal.get("by"), "config.goal(1만 명·목표일)이 없다")
    with tempfile.TemporaryDirectory() as tmp:
        m = Path(tmp)
        (m / "daily").mkdir()
        (m / "daily" / "2026-11-01.json").write_text(json.dumps(
            {"collected_at": "2026-11-01T21:30:00+09:00", "subscribers": {"sending": 100}, "instagram": {"followers": 200}}), encoding="utf-8")
        snap = {"collected_at": "2026-11-08T21:30:00+09:00", "subscribers": {"sending": 110}, "instagram": {"followers": 200}}
        saved = cm.METRICS, cm.load_config
        cm.METRICS = m
        cm.load_config = lambda: {"goal": {"subscribers": 10000, "by": "2027-11-08"}}
        try:
            lines = cm._goal_lines(snap)
        finally:
            cm.METRICS, cm.load_config = saved
        # 수집이 빠져 2주 전 것만 있으면 비교하지 않는다(2주 증가를 한 주로 셈하지 않게 — 11/01 Codex)
        cm.METRICS = m
        cm.load_config = lambda: {"goal": {"subscribers": 10000, "by": "2027-11-08"}}
        try:
            gap_lines = cm._goal_lines({**snap, "collected_at": "2026-11-15T21:30:00+09:00"})
        finally:
            cm.METRICS, cm.load_config = saved
    expect("7일 전 자료 없음" in "\n".join(gap_lines) and "+10" not in "\n".join(gap_lines), f"2주 전 자료로 7일 변화를 셈했다: {gap_lines}")
    text = "\n".join(lines)
    expect("뉴스레터 **110**(7일 +10)" in text and "인스타 **200**(7일 +0)" in text, f"목표 줄 숫자가 틀린다: {text}")
    expect("뉴스레터 9.0%" in text and "인스타 닿지 않음" in text and "뉴스레터 2027-" in text, f"필요 성장률·닿는 날이 틀린다: {text}")
    return lines[0][:60]


def t_mascot_cards():
    """캐러셀이 글자만으로 나가지 않는다(2026-11-01 운영자 '문구만 만들지 마 — 이미지나 캐릭터 이미지로'): MASCOT_CARDS_FROM 부터
    사진 없는 표지는 마스코트 H + 핵심어 말풍선, 이슈 카드마다 H 가 '그래서 뭐가 달라져?'를 묻는다. 사진 표지는 사진 그대로, 지난 호는 그대로."""
    from edith import cards, content
    sig = 'alt="" style="display:block;width:'
    d = content.load("2026-10-31")   # 사진 없는 표지(급락)
    expect(not d["cards"]["cover"].get("photo"), "시험 원고(10/31)에 표지 사진이 생겼다 — 사진 없는 호로 바꾸기")
    n_issue = len(d["card_issues"])
    page_old, _ = cards.build(d, "")
    expect(sig not in page_old, "지난 호(10/31) 카드에 마스코트가 들어간다 — 기록이 바뀐다")
    page, files = cards.build({**d, "date": cards.MASCOT_CARDS_FROM}, "")
    cover = page.split('<section class="card"')[1]
    expect(sig in cover and d["cards"]["cover"]["keyword"] in cover, "사진 없는 표지에 마스코트·핵심어 말풍선이 없다")
    expect(page.count(sig) == 1 + n_issue, f"이슈 카드마다 H 가 없다({page.count(sig) - 1}/{n_issue})")
    d2 = content.load("2026-10-30")   # 사진 표지
    page2, _ = cards.build({**d2, "date": cards.MASCOT_CARDS_FROM}, "")
    cover2 = page2.split('<section class="card"')[1]
    expect("background:url(" in cover2 and sig not in cover2, "사진 표지가 마스코트 표지로 바뀌었다(사진이 먼저)")
    expect(cards.mascot_pose("코스피 3.48% 급락") == "surprised" and cards.mascot_pose("청년 지원금 환급 돌파") == "celebrate"
           and cards.mascot_pose("내일부터 신청 접수") == "calendar" and cards.mascot_pose("AI 검색") == "thinking", "H 자세 고르기가 틀린다")
    # 11/23 호~ 반응 표정(운영자 11/22 '캐릭터 개선 다 진행') — 나쁜 소식에 웃지 않는다, 지난 호는 예전 그대로
    v2 = {"쿠팡 개인정보 유출": "angry", "가계빚 또 최대": "sweat", "코스피 3% 급락": "sweat", "택시 요금 인상": "sulky",
          "기준금리 동결": "relief", "청년 지원금": "celebrate", "통신비 아끼는 법": "wink", "내일부터 신청": "calendar", "AI 검색": "thinking"}
    got = {t: cards.mascot_pose(t, date=cards.POSE_V2_FROM) for t in v2}
    expect(got == v2, f"11/23~ H 반응 표정 고르기가 틀린다: {got}")
    expect(cards.mascot_pose("가계빚 또 최대", date="2026-11-22") == "celebrate" and cards.mascot_pose("쿠팡 개인정보 유출", date="2026-11-22") == "surprised",
           "11/22 전 호의 H 자세가 바뀌었다(지난 카드는 기록)")
    missing = [p for p in ("sweat", "sulky", "angry", "relief", "sleepy", "wink", "redpen") if not (cards.MASCOT_DIR / f"h-{p}.png").exists()]
    expect(not missing and (cards.MASCOT_DIR / "h-3d-sheet.jpg").exists(), f"새 H 그림 파일이 없다: {missing}")
    # 표지 H 3D(11/23~, E28) — 크게 보이는 표지만, 작은 H 는 2D, 지난 호 표지는 2D 그대로, 3D 없는 자세는 2D 로
    expect(all((cards.MASCOT_3D_DIR / f"h-{p}.png").exists() for p in ("point", "thinking", "surprised", "celebrate", "sweat", "sulky", "wink", "redpen")),
           "3D 표지 자세 8장이 없다(assets/mascot/3d)")
    a3, a2 = cards.mascot_img("sweat", 100, d3=True), cards.mascot_img("sweat", 100)
    expect(a3 != a2 and cards.mascot_img("calendar", 100, d3=True) == cards.mascot_img("calendar", 100), "3D 그림 고르기(없으면 2D)가 틀린다")
    expect(cards.mascot_3d_on({"date": "2026-11-23"}) and not cards.mascot_3d_on({"date": "2026-11-22"}), "MASCOT_3D_FROM 이 11/23 이 아니다")
    expect(all((cards.MASCOT_DIR / f"h-{x}.png").exists() for x in ("point", "surprised", "celebrate", "calendar", "thinking", "hello")),
           "마스코트 자세 그림이 없다")
    return f"{cards.MASCOT_CARDS_FROM}~ 사진 없는 표지 H·이슈 카드 {n_issue}장 H · 사진 표지·지난 호 그대로"


def t_card_ratio():
    """3:4 카드(2026-10-30 템플릿 ver.3 검토): 날짜로 1350/1440 을 나누고, 표지 사진·카드 CSS·스토리 카드 화면·갤러리가 그 크기를 따른다.
    API 가 3:4 를 받는지 확인하는 probe-ratio 는 게시(media_publish)를 부르지 않는다. 팔로우 카드는 follow_card_from 부터."""
    import post_instagram
    from edith import cards, common, content, site, story_frames
    real = common.load_config
    cfg = real()
    ig = cfg.get("instagram") or {}
    expect(ig.get("card_ratio_from") is None or str(ig["card_ratio_from"]) >= "2026-11-07",
           "card_ratio_from 이 11/07 전이다 — 지난 호 카드 크기가 바뀌거나 팔로우 카드(E11, 10/31~11/06) 표본과 겹친다(Codex 검토)")
    fake = lambda: {**cfg, "instagram": {**ig, "card_ratio_from": "2026-11-01", "follow_card_from": "2026-10-31"}}  # noqa: E731
    common.load_config = cards.load_config = fake
    try:
        expect([common.card_height(x) for x in ("2026-10-31", "2026-11-01", "2026-11-06-weekly")] == [1350, 1440, 1440],
               "카드 높이 날짜 나눔이 틀린다")
        expect(cards.height_css("2026-10-31") == "" and cards.height_css("2026-11-01") == ".card{height:1440px;}", "카드 CSS 높이가 틀린다")
        d = content.load("2026-10-29")
        d_new = {**d, "date": "2026-11-01"}
        page, _ = cards.build(d_new, "")
        expect(".card{height:1440px;}" in page and "팔로우하고 내일 아침에 받기" in page and "2030 직장인의 돈·일·소비 뉴스" in page,
               "3:4 날 카드에 1440 높이·팔로우 카드가 없다")
        page_old, _ = cards.build(d, "")
        expect(".card{height:1440px;}" not in page_old and "팔로우하고 내일 아침에 받기" not in page_old, "지난 호 카드가 바뀐다")
        page_v2, _ = cards.build({**d, "date": cards.FOLLOW_LINE_V2_FROM}, "")
        expect("2030이 알아야 할 소식" in page_v2 and "돈·일·소비 뉴스" not in page_v2,
               "E11 표본 다음 날부터 팔로우 카드 소개 줄이 새 문구(2030 폭넓게)가 아니다")
        page_v3, _ = cards.build({**d, "date": cards.FOLLOW_LINE_V3_FROM}, "")
        expect("꼭 알아야 할 소식" in page_v3 and "2030이 알아야" not in page_v3,
               "11/23 호부터 팔로우 카드 소개 줄이 '꼭 알아야 할'(11/22 운영자 '2030이 아니더라도 포괄적으로')이 아니다")
        expect(cards.follow_on({"date": "2026-10-31"}) and not cards.follow_on({"date": "2026-10-31", "poll": {"q": 1}}),
               "팔로우 카드 날짜·투표 날 예외가 틀린다")
        html_page = site.gallery_page(d_new, "https://x", ["01.png"], "caption")
        expect("1080×1440" in html_page, "갤러리가 3:4 크기를 안 적는다")
        page, files = story_frames.build_cards(Path("/x/ig"), ["01_a_cover.jpg", "02_a_pick.jpg", "04_a_summary.jpg"], True, "", 1440)
        expect("height:1333px" in page and "top:1593px" in page, "스토리 카드 화면이 3:4 카드 크기를 안 따른다")
    finally:
        common.load_config = cards.load_config = real
    expect(common.cover_photo_problem("assets/probe/ratio-3x4.jpg", 1440) is None
           and common.cover_photo_problem("assets/probe/ratio-3x4.jpg", 1600) is not None, "표지 사진 크기 검사가 카드 높이를 안 따른다")
    calls = []

    class FakeGraph:
        def call(self, method, path, **params):
            calls.append((path, params))
            return {"id": f"c{len(calls)}"}

        def wait_ready(self, *a, **k):
            pass

    saved = post_instagram.wait_public
    post_instagram.wait_public = lambda urls, **k: None
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            ok = post_instagram.probe_ratio(FakeGraph(), "u", "https://x")
    finally:
        post_instagram.wait_public = saved
    expect(ok and not any(path.endswith("media_publish") for path, _ in calls), "3:4 확인이 게시를 부른다")
    expect([p.get("is_carousel_item") for path, p in calls[:2]] == ["true", "true"] and calls[2][1].get("media_type") == "CAROUSEL"
           and calls[0][1]["image_url"].endswith(post_instagram.PROBE_IMAGE), "3:4 확인이 캐러셀 장 2개 + 캐러셀 컨테이너를 만들지 않는다")
    expect(common.image_size(ROOT / post_instagram.PROBE_IMAGE) == (1080, 1440), "시험 그림이 1080×1440 이 아니다")
    return "1350/1440 날짜 나눔·카드·표지 사진·스토리·갤러리·팔로우 카드·게시 없는 3:4 확인"


def _jpg(w=1080, h=1920):
    """크기만 읽을 수 있는 가짜 JPEG 머리 — 스토리 크기 검사(1080×1920) 시험용."""
    return b"\xff\xd8\xff\xc0\x00\x11\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big") + b"\x03" + bytes(12)


def t_story():
    """E9 아침 스토리(2026-10-10~): 날짜·데일리만, 세로 훅 화면(없으면 표지), STORIES 로 올림, 24시간 뒤엔 지난 스냅숏 값.
    2026-10-29~: 훅 뒤에 카드 화면(story/)을 잇고, 중간에 실패하면 다음 실행이 이어서 올린다."""
    import collect_metrics
    import post_instagram
    from edith import story_frames
    cfg = {"story_from": "2026-10-10"}
    expect([post_instagram.story_on(cfg, k) for k in ("2026-10-09", "2026-10-10", "2026-10-16-weekly")] == [False, True, False],
           "스토리 시작 날짜·주간 특집 제외가 틀린다")
    # '스토리는 릴스만'(2026-11-02 운영자) — 시작 날짜부터 데일리만, 아침 카드 스토리는 건너뛰고 AI 릴스가 없는 날은 릴스 실행이 대신 올린다
    ro = {"story_reel_only_from": "2026-11-03"}
    expect([post_instagram.story_reel_only(ro, k) for k in ("2026-11-02", "2026-11-03", "2026-11-06-weekly")] == [False, True, False]
           and not post_instagram.story_reel_only({}, "2026-11-03"), "스토리 릴스만 날짜·주간 특집 제외가 틀린다")
    real_cfg = json.loads((ROOT / "automation" / "config.json").read_text(encoding="utf-8"))["instagram"]
    expect(real_cfg.get("story_reel_only_from") == "2026-11-03", "config 에 story_reel_only_from 이 없다")
    # 11월 크레딧 계획의 홀수 날(AI 영상을 안 만드는 날)은 '릴스만'을 적용하지 않고 아침 카드 스토리를 올린다(11/05·11/07 회고, 11/08~)
    ev = {"story_reel_only_from": "2026-11-03", "ai_video_even_days": {"from": "2026-11-05", "until": "2026-11-30"}}
    expect([post_instagram.story_reel_only(ev, k) for k in ("2026-11-03", "2026-11-08", "2026-11-09", "2026-11-30", "2026-12-01")]
           == [True, True, False, True, True], "영상 없는 홀수 날에도 아침 카드 스토리를 건너뛴다(또는 계획 밖 날을 잘못 뺀다)")
    # 2026-11-13 운영자 '릴스 영상은 주말만 제외하는 방향으로' — ai_video_weekdays_from 부터 평일(월~금)이 영상 날, 주말은 08:30 에 아침 카드 스토리.
    # 그 전 날짜는 짝수 날 계획 그대로(지난 호의 다시 실행이 달라지지 않게)
    wd = {"story_reel_only_from": "2026-11-03", "ai_video_even_days": {"from": "2026-11-05", "until": "2026-11-12"}, "ai_video_weekdays_from": "2026-11-13"}
    days = ("2026-11-04", "2026-11-09", "2026-11-12", "2026-11-13", "2026-11-14", "2026-11-15", "2026-11-16", "2026-11-17", "2026-12-05", "2026-12-07")
    expect([post_instagram.ai_video_day(wd, k) for k in days] == [True, False, True, True, False, False, True, True, False, True],
           "평일(월~금)만 AI 영상 날이어야 한다 — 금 11/13 은 홀수여도 영상 날, 토 11/14 는 짝수여도 아니다")
    expect([post_instagram.story_reel_only(wd, k) for k in days] == [True, False, True, True, False, False, True, True, False, True]
           and not post_instagram.story_reel_only(wd, "2026-11-13-weekly"), "주말(영상 없는 날)에도 아침 카드 스토리를 건너뛴다")
    expect(post_instagram.ai_video_day(wd, "2026-11-20-weekly") and post_instagram.ai_video_day({"ai_video_weekdays_from": "2026-11-13"}, "주간특집")
           and post_instagram.ai_video_day({}, "2026-11-14"), "날짜로 읽히지 않는 키·설정이 없는 경우는 예전처럼 영상 날로 본다")
    expect(real_cfg.get("ai_video_weekdays_from") == "2026-11-13" and real_cfg.get("ai_video_even_days") == {"from": "2026-11-05", "until": "2026-11-12"},
           "config 에 ai_video_weekdays_from(평일 영상 규칙)이 없거나 짝수 날 계획의 끝 날짜가 11/12 가 아니다")
    expect([post_instagram.ai_video_day(real_cfg, k) for k in ("2026-11-12", "2026-11-13", "2026-11-14", "2026-11-15", "2026-11-16")] == [True, True, False, False, True],
           "실제 config 로 본 영상 날이 평일 규칙과 다르다")
    # 2026-11-17 운영자 '릴스는 일주일에 한 번 — 월요일 아침 4주' — ai_video_weekly.from 부터 월요일만 영상 날(평일 매일 규칙보다 먼저), 그 전 날짜는 그대로
    wl = dict(wd, ai_video_weekly={"from": "2026-11-18", "weekday": 0})
    wdays = ("2026-11-17", "2026-11-18", "2026-11-20", "2026-11-22", "2026-11-23", "2026-11-24", "2026-12-21")
    expect([post_instagram.ai_video_day(wl, k) for k in wdays] == [True, False, False, False, True, False, True]
           and [post_instagram.story_reel_only(wl, k) for k in wdays] == [True, False, False, False, True, False, True],
           "주 1회(월) 규칙이 틀리다 — 11/18 부터 월요일만 영상 날, 화~일은 아침 카드 스토리를 올려야 한다(11/17 화는 예전 평일 규칙)")
    expect(real_cfg.get("ai_video_weekly") == {"from": "2026-11-18", "weekday": 0}
           and [post_instagram.ai_video_day(real_cfg, k) for k in ("2026-11-17", "2026-11-19", "2026-11-23")] == [True, False, True],
           "config 의 ai_video_weekly(월요일만, 11/18~)가 없거나 실제 config 로 본 영상 날이 다르다")
    # 2026-11-22 운영자 '릴스는 월·수·금 주 3회, 웹툰은 그만' — ai_video_days 가 매일 규칙보다 먼저(11/23~), 그 전 날짜는 그대로
    import post_instagram as _pi, alert as _al
    real = load_config()["instagram"]
    want = {"2026-11-23": True, "2026-11-24": False, "2026-11-25": True, "2026-11-26": False, "2026-11-27": True, "2026-11-28": False, "2026-11-29": False}
    expect(all(_pi.ai_video_day(real, d) == v and _al._ai_reel_weekday(real, d) == v for d, v in want.items())
           and _pi.ai_video_day(real, "2026-11-22") and _al._ai_reel_weekday(real, "2026-11-22") and real.get("comic_until") == "2026-11-22",
           "11/23~ 영상 날은 월·수·금만(게시·22:25 알림 같은 판단), 11/22 까지는 매일")
    # 2026-11-27 운영자 '앞으로 릴스는 월·금만' → 같은 날 '매주 한 개만' — ai_video_days_2(11/28~, 월요일만)가 월·수·금 규칙보다 먼저, 그 전(11/25 수) 은 그대로
    want2 = {"2026-11-30": True, "2026-12-01": False, "2026-12-02": False, "2026-12-03": False, "2026-12-04": False, "2026-12-05": False, "2026-12-07": True,
             "2026-12-14": False, "2026-12-28": False, "2027-01-04": False}   # 12/11~ AI 영상을 쉬는 동안엔 월요일도 아니다 — 아침 카드 스토리가 빠지지 않게
    expect(all(_pi.ai_video_day(real, d) == v and _al._ai_reel_weekday(real, d) == v for d, v in want2.items())
           and _pi.ai_video_day(real, "2026-11-25"), "11/28~ 영상 날은 주 1회 월요일만(운영자 11/27 '매주 한 개만'), 11/25(수)는 예전 규칙 그대로")
    # 2026-11-21 운영자 '조회수 1만 되도록 노력해 줘' — ai_video_daily_from 부터 매일 영상 날(주 1회 규칙보다 먼저), 그 전 날짜는 그대로
    dl = dict(wl, ai_video_daily_from="2026-11-21")
    expect([post_instagram.ai_video_day(dl, k) for k in ("2026-11-19", "2026-11-20", "2026-11-21", "2026-11-22", "2026-11-24")] == [False, False, True, True, True]
           and real_cfg.get("ai_video_daily_from") == "2026-11-21"
           and __import__("alert")._ai_reel_weekday(dict(wl, ai_video_daily_from="2026-11-21"), "2026-11-22")
           and not __import__("alert")._ai_reel_weekday(dict(wl, ai_video_daily_from="2026-11-21"), "2026-11-20"),
           "매일 영상 규칙(11/21~)이 틀리다 — 11/21 부터 날마다 영상 날, 그 전은 주 1회(월) 그대로")
    import inspect as _inspect
    pi_src = _inspect.getsource(post_instagram.main)
    expect("and not reel_only" in pi_src and "not ai.exists()" in pi_src and "card_story()" in pi_src,
           "아침 카드 스토리를 릴스만 날에 건너뛰지 않거나, AI 릴스가 없는 날의 대신 올리기가 없다")
    # E21 판정(11/09 되돌림): story_cards_after_ai_from 부터 AI 영상 스토리 바로 뒤에 아침 카드 스토리(순서 릴스 → 카드 — 11/03 운영자)
    ca = {"story_cards_after_ai_from": "2026-11-10"}
    expect([post_instagram.cards_after_ai(ca, k) for k in ("2026-11-08", "2026-11-10", "2026-11-13-weekly")] == [False, True, False]
           and not post_instagram.cards_after_ai({}, "2026-11-10"), "AI 영상 스토리 뒤 카드 스토리 날짜·주간 특집 제외가 틀린다")
    expect(real_cfg.get("story_cards_after_ai_from") == "2026-11-10", "config 에 story_cards_after_ai_from(E21 되돌림)이 없다")
    # 2026-11-12 운영자 '릴스에서 이미지 붙여서 만드는 영상 릴스는 앞으로 하지 마' — image_reel_until 뒤 호는 AI 영상 릴스 파일이 있을 때만 릴스를 올린다
    ir = {"image_reel_until": "2026-11-12"}
    expect([post_instagram.image_reel_on(ir, k) for k in ("2026-11-12", "2026-11-13", "2026-11-13-weekly")] == [True, False, False]
           and post_instagram.image_reel_on({}, "2999-01-01"), "이미지 릴스 끝 날짜가 틀리다(설정이 없으면 예전처럼 올린다)")
    expect(real_cfg.get("image_reel_until") == "2026-11-12", "config 에 image_reel_until(운영자 11/12 결정)이 없다")
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp)
        expect(post_instagram.reel_wanted(ir, "2026-11-12", f) and not post_instagram.reel_wanted(ir, "2026-11-13", f),
               "AI 영상이 없는 날 이미지를 이어 붙인 릴스를 올리려 한다")
        (f / post_instagram.AI_REEL).write_bytes(b"")
        expect(post_instagram.reel_wanted(ir, "2026-11-13", f), "AI 영상 릴스가 있는데 릴스를 올리지 않는다")
    expect('not log.get("reel") and reel_wanted(cfg, key, folder)' in pi_src, "릴스 게시 조건에 이미지 릴스 중단(reel_wanted)이 빠졌다")
    after = pi_src.find("story_on(cfg, key) and cards_after_ai(cfg, key)")   # 이어 올리는 조건 줄(안내 문구가 아니라)
    expect("card_story(hook=False)" in pi_src[after:pi_src.find("AI 릴스가 없는 날 — 아침 카드 스토리를 대신")],
           "AI 영상 스토리 뒤 카드 스토리가 훅 화면을 빼지 않는다(AI 영상이 이미 훅 — Codex 리뷰)")
    expect(pi_src.find('log["story_ai"] = {') < after < pi_src.find("AI 릴스가 없는 날 — 아침 카드 스토리를 대신"),
           "카드 스토리 이어 올리기가 AI 영상 스토리 게시 뒤(릴스 → 카드 순서)에 있지 않다")
    expect(collect_metrics._story_cell({"story": {"reach": 20, "video": True}}) == " (스토리 영상 20)", "AI 영상 스토리 도달 표시가 틀린다")
    calls = []

    class FakeGraph:
        def call(self, method, path, **params):
            calls.append((path, params))
            if path.endswith("/insights"):
                raise post_instagram.IGError("400 (code 10): insights expired")
            return {"id": "s1"}

        def wait_ready(self, *a, **k):
            pass

    saved_wait, saved_metrics = post_instagram.wait_public, collect_metrics.METRICS
    post_instagram.wait_public = lambda urls, **k: None
    try:
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
            folder = Path(tmp) / "k"
            (folder / "ig").mkdir(parents=True)
            (folder / "ig" / "01_cover.jpg").write_bytes(_jpg(1080, 1440))
            expect(post_instagram.story_image(folder, "k", "https://x").endswith("/ig/01_cover.jpg"), "훅 화면이 없을 때 표지로 안 간다")
            try:   # 세로 화면을 못 만든 날 — 3:4 표지를 그대로 올리면 잘려 나간다(운영자 12/23 '스토리 이미지 사이즈 안맞는다')
                refused = post_instagram.post_story(FakeGraph(), "u", "k", folder, "https://x", False)
            except post_instagram.IGError as e:
                refused = str(e)
            expect("01_cover.jpg 1080×1440" in str(refused) and not calls, f"크기가 안 맞는 스토리를 올린다: {refused} {calls}")
            (folder / "reel_frames").mkdir()
            (folder / "reel_frames" / "r1_hook.jpg").write_bytes(_jpg())
            expect(post_instagram.story_image(folder, "k", "https://x").endswith("/reel_frames/r1_hook.jpg"), "스토리가 세로 훅 화면을 안 쓴다")
            expect(post_instagram.post_story(FakeGraph(), "u", "k", folder, "https://x", False) == ["s1"], "스토리를 게시하지 않는다")
            media = [p for path, p in calls if path == "u/media"]
            expect(media and media[0].get("media_type") == "STORIES" and media[0]["image_url"].endswith("r1_hook.jpg"), "STORIES 컨테이너가 아니다")
            # 카드 화면(story/)이 있으면 훅 뒤에 잇는다 — 훅이 없는 호(예비 호)는 표지 카드 화면부터
            (folder / "story").mkdir()
            for name in ("s1_pick.jpg", "s2_summary.jpg"):
                (folder / "story" / name).write_bytes(_jpg())
            urls = post_instagram.story_images(folder, "k", "https://x")
            expect([u.rsplit("/", 2)[-2] + "/" + u.rsplit("/", 1)[-1] for u in urls]
                   == ["reel_frames/r1_hook.jpg", "story/s1_pick.jpg", "story/s2_summary.jpg"], f"스토리 순서가 틀린다: {urls}")
            expect([u.rsplit("/", 1)[-1] for u in post_instagram.story_images(folder, "k", "https://x", hook=False)]
                   == ["s1_pick.jpg", "s2_summary.jpg"], "AI 영상 스토리 뒤에 잇는 카드 스토리(E21)에 훅 화면이 또 들어간다(Codex 리뷰)")
            calls.clear()
            expect(post_instagram.post_story(FakeGraph(), "u", "k", folder, "https://x", False) == ["s1"] * 3, "스토리 3장을 다 올리지 않는다")
            expect([p["image_url"].rsplit("/", 1)[-1] for path, p in calls if path == "u/media"]
                   == ["r1_hook.jpg", "s1_pick.jpg", "s2_summary.jpg"], "스토리를 순서대로 올리지 않는다")

            class Flaky(FakeGraph):   # 두 번째 장 게시에서 실패 → 첫 장 id 를 남기고, 다음 실행은 두 번째 장부터
                n = 0

                def call(self, method, path, **params):
                    if path == "u/media_publish":
                        Flaky.n += 1
                        if Flaky.n == 2:
                            raise post_instagram.IGError("500 (code 2): temporary")
                    return super().call(method, path, **params)
            try:
                post_instagram.post_story(Flaky(), "u", "k", folder, "https://x", False)
                expect(False, "스토리 게시 실패가 올라오지 않는다")
            except post_instagram.IGError as e:
                expect(getattr(e, "posted", None) == ["s1"], f"실패 전까지 올린 스토리를 남기지 않는다: {getattr(e, 'posted', None)}")

            class Lost(FakeGraph):   # 11/14 — 'code 24 … cannot be found' 는 같은 실행에서 컨테이너를 새로 만들어 한 번 더
                n = 0
                always = False

                def call(self, method, path, **params):
                    if path == "u/media_publish":
                        Lost.n += 1
                        if Lost.always or Lost.n == 2:
                            raise post_instagram.IGError("400 OAuthException (code 24): The media with 18,146 cannot be found.")
                    return super().call(method, path, **params)
            saved_retry = post_instagram.STORY_RETRY_WAIT
            post_instagram.STORY_RETRY_WAIT = 0
            try:
                calls.clear()
                expect(post_instagram.post_story(Lost(), "u", "k", folder, "https://x", False) == ["s1"] * 3,
                       "스토리 code 24(컨테이너 못 찾음)를 같은 실행에서 다시 시도하지 않는다")
                expect([p["image_url"].rsplit("/", 1)[-1] for path, p in calls if path == "u/media"]
                       == ["r1_hook.jpg", "s1_pick.jpg", "s1_pick.jpg", "s2_summary.jpg"], "code 24 뒤 컨테이너를 새로 만들지 않는다")
                Lost.n, Lost.always = 0, True
                calls.clear()
                try:
                    post_instagram.post_story(Lost(), "u", "k", folder, "https://x", False)
                    expect(False, "code 24 가 계속되는데 실패가 올라오지 않는다")
                except post_instagram.IGError as e:
                    expect(getattr(e, "posted", None) == [] and len([1 for path, p in calls if path == "u/media"]) == 2,
                           "code 24 를 한 번보다 많이 다시 시도하거나 기록을 잃는다")
            finally:
                post_instagram.STORY_RETRY_WAIT = saved_retry
            calls.clear()
            expect(post_instagram.post_story(FakeGraph(), "u", "k", folder, "https://x", False, done=["s1"]) == ["s1"] * 3,
                   "이어 올리기가 id 목록을 잇지 않는다")
            expect([p["image_url"].rsplit("/", 1)[-1] for path, p in calls if path == "u/media"] == ["s1_pick.jpg", "s2_summary.jpg"],
                   "이어 올리기가 이미 올린 장을 다시 올린다")
            expect(post_instagram.post_story(FakeGraph(), "u", "k", folder, "https://x", True) == [], "dry-run 이 게시 기록을 남긴다")
            for f in (folder / "story").glob("*.jpg"):
                f.unlink()
            (folder / "story" / "s1_cover.jpg").write_bytes(b"")
            expect([u.rsplit("/", 1)[-1] for u in post_instagram.story_images(folder, "k", "https://x")] == ["s1_cover.jpg"],
                   "표지 화면으로 시작하는 스토리에 훅 화면을 또 붙인다")
            (folder / "story" / "s1_cover.jpg").unlink()
            (folder / "story" / "s1_hook.jpg").write_bytes(b"")
            expect([u.rsplit("/", 1)[-1] for u in post_instagram.story_images(folder, "k", "https://x")] == ["s1_hook.jpg"],
                   "훅 화면으로 시작하는 브리핑에 세로 릴스 훅을 또 붙인다")
            # 24시간이 지나 인사이트가 닫히면 지난 스냅숏의 스토리 값을 그대로 쓴다
            daily = Path(tmp) / "m" / "daily"
            daily.mkdir(parents=True)
            (daily / "2026-10-10.json").write_text(json.dumps({"instagram": {"posts": {"2026-10-10": {"story": {"reach": 31}}}}}), encoding="utf-8")
            collect_metrics.METRICS = Path(tmp) / "m"
            got = collect_metrics._story_row(FakeGraph(), "2026-10-10", {"story": {"id": "s1"}})
            expect(got == {"reach": 31}, f"닫힌 스토리 인사이트를 지난 스냅숏에서 못 가져온다: {got}")
    finally:
        post_instagram.wait_public, collect_metrics.METRICS = saved_wait, saved_metrics
    expect(collect_metrics._story_cell({"story": {"reach": 31}}) == " (스토리 31)", "성과표에 스토리 도달이 안 붙는다")
    cards_ = [f"{i:02d}_edit_h_2026-10-30_{r}.jpg" for i, r in enumerate(("cover", "summary", "pick", "deep", "issue2", "cta"), 1)]
    expect(story_frames.choose(cards_, hook=True) == [cards_[2], cards_[1]], "훅 다음 카드가 H PICK → 한눈에 순서가 아니다")
    expect(story_frames.choose(cards_, hook=False)[0] == cards_[0], "훅이 없는 호가 표지부터 시작하지 않는다")
    expect(story_frames.choose([cards_[0], cards_[5]], hook=True) == [], "고를 카드가 없는데 화면을 만든다")
    page, files = story_frames.build_cards(Path("/nonexistent/ig"), cards_, True, "")
    expect(files == ["s1_pick.png", "s2_summary.png"] and page.count('class="card story"') == 2
           and page.count('class="cta"') == 1 and f"카드 {len(cards_)}장" in page, "카드 스토리 화면 HTML(장 수·마지막 장 안내)이 틀린다")
    # 브리핑(2026-10-29 ②~): H PICK 요점 → 소식 2개씩, 장마다 관련 기사, 마지막 장에만 뉴스레터 안내. 훅이 없으면 훅 화면부터
    from edith import content
    d = content.load("2026-10-29")
    page, files = story_frames.build_briefing(d, True, "")
    expect(files == ["s1_pick.png", "s2_news1.png", "s3_news2.png"], f"브리핑 장 구성이 틀린다: {files}")
    expect(page.count("관련 기사·원문 · ") == 5 and page.count("원문 링크·한 줄 뉴스는 뉴스레터에") == 1
           and all(x in page for x in ("배당소득세 15.4%", "세후 금액부터 계산해 보세요", "오늘의 소식", "/ 05")),
           "브리핑에 요점·할 일·관련 기사·마지막 장 안내가 빠졌다")
    expect(story_frames.build_briefing(d, False, "")[1][0] == "s1_hook.png", "훅이 없는 호의 브리핑이 훅 화면으로 시작하지 않는다")
    expect(story_frames.build_briefing({**d, "format": 1}, True, "") == ("", []), "형식 1 호에 브리핑을 만든다(카드 화면으로 가야 한다)")
    # 여러 장 스토리의 장별 도달 → 성과표 '(스토리 첫 장→끝 장)'
    class Reach:
        def call(self, method, path, **params):
            return {"data": [{"name": "reach", "values": [{"value": {"a": 30, "b": 24, "c": 19}[path.split("/")[0]]}]}]}
    got = collect_metrics._story_row(Reach(), "2026-10-30", {"story": {"id": "a", "ids": ["a", "b", "c"]}})
    expect(got.get("frames") == [30, 24, 19] and collect_metrics._story_cell({"story": got}) == " (스토리 30→19)",
           f"스토리 장별 도달이 안 잡힌다: {got}")
    return "날짜·훅+브리핑·카드 화면·순서·이어 올리기·장별 도달·24시간 뒤 값"


def t_evening():
    """저녁 일정 사슬(evening.py): 매일 21:30 수집, 저녁 릴스 기간이면 19:30 릴스·20:45 점검. dispatch 대상 워크플로에 workflow_dispatch 가 있는지."""
    import evening
    day = daily_issues(1)[0]
    items = {name: (t.strftime("%H:%M"), wf) for t, name, wf, _ in evening.schedule(day)}
    expect(items.get("성과 수집", ("",))[0] == evening.METRICS_AT, "성과 수집이 21:30 일정에 없다")
    ig = load_config().get("instagram") or {}
    if ig.get("reel_evening_from") and day >= ig["reel_evening_from"]:
        expect(items.get("저녁 릴스", ("",))[0] == ig.get("reel_time_kst"), "저녁 릴스가 reel_time_kst 일정에 없다")
    for _, wf in items.values():
        text = (ROOT / ".github" / "workflows" / wf).read_text(encoding="utf-8")
        expect("workflow_dispatch:" in text, f"{wf} 에 workflow_dispatch 가 없어 사슬이 실행할 수 없다")
    # 예비 호는 GITHUB_TOKEN 으로 푸시해 push 로는 사슬이 안 뜬다 — rewind.yml 이 직접 띄워야 21:30 수집이 제때 돈다(10/7)
    rewind = (ROOT / ".github" / "workflows" / "rewind.yml").read_text(encoding="utf-8")
    expect("gh workflow run evening.yml" in rewind, "예비 호(rewind.yml)가 저녁 일정 사슬을 띄우지 않는다")
    # 자정 뒤 언제 시작한 사슬이든 17:30 에 본 작업이 시작되고, 본 작업(6시간 제한)이 21:30 수집까지 덮어야 한다.
    # 11/01: 04:26 에 다른 html 푸시(PR #101)로 시작한 사슬이 대기 둘(350분씩)로는 16:07 에 본 작업을 시작해
    # 21:07 에 5시간 제한으로 끊길 뻔했다(21:30 수집 빠짐 + '실패' 알림 메일).
    ev = (ROOT / ".github" / "workflows" / "evening.yml").read_text(encoding="utf-8")
    waits = re.findall(r"\n  (wait\d+):\n    needs: \[?([\w, ]+)\]?\n(?:.*\n)*?.*evening\.py sleep [^\n]*--max-min (\d+)", ev)
    anchor = sum(int(x) * f for x, f in zip(evening.ANCHOR.split(":"), (60, 1)))
    metrics = sum(int(x) * f for x, f in zip(evening.METRICS_AT.split(":"), (60, 1)))
    expect(sum(int(w[2]) for w in waits) >= anchor,
           f"대기 작업 합계 {sum(int(w[2]) for w in waits)}분 — 자정 뒤 시작한 사슬이 {evening.ANCHOR} 전에 본 작업을 시작해 21:30 전에 끊긴다")
    for prev, cur in zip(waits, waits[1:]):
        expect(prev[0] in cur[1], f"{cur[0]} 가 {prev[0]} 뒤에 돌지 않는다")
    run_job = re.search(r"\n  run:\n    needs: \[([\w, ]+)\]\n(?:.*\n)*?    timeout-minutes: (\d+)", ev)
    expect(run_job and waits and waits[-1][0] in run_job.group(1), "본 작업(run)이 마지막 대기 작업 뒤에 돌지 않는다")
    expect(run_job and int(run_job.group(2)) >= metrics - anchor + 15, "본 작업 시간 제한이 17:30→21:30 수집을 덮지 못한다")
    return f"{day}: " + ", ".join(f"{t} {n}" for n, (t, _) in sorted(items.items(), key=lambda kv: kv[1][0]))


def rebuild(days, strict):
    """임시 복사본에서 다시 빌드해 글 결과물을 발행본과 비교한다."""
    with tempfile.TemporaryDirectory() as tmp:
        sbx = Path(tmp) / "repo"
        shutil.copytree(ROOT, sbx, ignore=shutil.ignore_patterns(".git", "node_modules", "*.mp4"))
        if (ROOT / "node_modules").exists():
            (sbx / "node_modules").symlink_to(ROOT / "node_modules")
        for day in days:
            for pat in TEXT_OUTPUTS:   # 복사해 온 발행본을 지워야 '빌드가 이 파일을 안 만든' 회귀를 잡는다
                (sbx / pat.format(d=day)).unlink(missing_ok=True)
            proc = subprocess.run([sys.executable, str(sbx / "automation" / "build_issue.py"), day], capture_output=True, text=True, cwd=sbx,
                                  env={**os.environ, "EDITH_SKIP_ANJANG_WAIT": "1",   # 다시 빌드는 안장 기다리기 검사 밖(11/03)
                                       "EDITH_SKIP_SOURCE_CHECK": "1"})   # 숫자 2곳 대조도 — 발행 때 이미 봤고, 지난 호는 기록(11/04)
            name = f"다시 빌드 {day}"
            if proc.returncode != 0:
                FAILS.append(f"{name}: 종료 코드 {proc.returncode}\n{(proc.stdout + proc.stderr)[-800:]}")
                print(f"  ✗ {name} — 종료 코드 {proc.returncode}")
                continue
            changed, missing = [], False
            for pat in TEXT_OUTPUTS:
                a, b = ROOT / pat.format(d=day), sbx / pat.format(d=day)
                if not a.exists():
                    continue
                if not b.exists():
                    FAILS.append(f"{name}: {pat.format(d=day)} 를 만들지 않았다")
                    changed.append(f"{pat.format(d=day)} (없음)")
                    missing = True
                    continue
                old, new = a.read_text(encoding="utf-8"), b.read_text(encoding="utf-8")
                if old != new:
                    diff = [ln for ln in difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0)
                            if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]
                    changed.append(f"{pat.format(d=day)} ({len(diff)}줄)")
                    NOTES.append(f"{pat.format(d=day)}:\n" + "\n".join(f"      {ln[:140]}" for ln in diff[:8]))
            warn = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip().startswith(("↘", "⚠"))]
            if changed:
                msg = f"발행본과 다름: {', '.join(changed)}"
                if strict and not missing:
                    FAILS.append(f"{name}: {msg}")
                print(f"  {'✗' if strict or missing else '△'} {name} — {msg}")
            else:
                print(f"  ✓ {name} — 뉴스레터·캡션이 발행본과 같음" + (f" (빌드 경고 {len(warn)}줄)" if warn else ""))


def t_today_link():
    """캡션 '오늘 호 전문은 프로필 링크'(2026-11-23~, 운영자 11/22): 캐러셀은 서명 바로 앞, 릴스는 올릴 때 해시태그 앞에 한 번.
    지난 호·extra 소개 릴스엔 붙지 않고, 두 번 붙지 않는다."""
    from edith import content as content_mod
    from edith import site as site_mod
    import post_instagram as pi
    old = content_mod.load(daily_issues(1)[0])
    old["send_time_kst"] = load_config()["send_time_kst"]
    url = load_config()["site_url"]
    expect(str(old["date"]) >= site_mod.TODAY_LINK_FROM or "오늘 아침 소식 바로 보기" not in site_mod.instagram_caption(old, url),
           "TODAY_LINK_FROM 전 호 캡션에 '오늘 아침 소식 바로 보기' 줄이 붙었다(게시된 캡션을 다시 빌드해도 같아야 한다)")
    new = {**old, "date": "2026-11-23"}
    cap = site_mod.instagram_caption(new, url).split("\n")
    line = site_mod.today_link("2026-11-23")
    expect(line and cap.count(line) == 1 and cap[cap.index(line) + 1] == "— 에디터 H",
           "11/23~ 캐러셀 캡션에 '오늘 호 전문은 프로필 링크' 줄이 서명 바로 앞에 한 번 오지 않는다")
    reel = "훅 한 줄\n구독은 프로필 링크에서요.\n\n요약\n#금값 #EDITH"
    out = site_mod.with_today_link(reel, "2026-11-23")
    expect(out.split("\n")[-2] == line and out.split("\n")[-1] == "#금값 #EDITH" and site_mod.with_today_link(out, "2026-11-23") == out,
           "릴스 캡션에 '오늘 호' 줄이 해시태그 바로 앞에 한 번 들어가지 않는다")
    expect(site_mod.with_today_link(reel, "2026-11-22") == reel and site_mod.with_today_link(reel, "7") == reel,
           "11/22 전 호·extra 소개 릴스(폴더 이름 숫자) 캡션에 '오늘 호' 줄이 붙었다")
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp, "2026-11-23")
        f.mkdir()
        (f / "reel_ai_caption.txt").write_text(reel, encoding="utf-8")
        got = pi.reel_caption(f, {"style": "ai"})
        expect(line in got and got.index(line) < got.index("#금값"), f"올릴 때 AI 릴스 캡션에 '오늘 호' 줄이 안 붙는다: {got!r}")
    return f"11/23 줄: {line}"


def t_latest_page():
    """오늘 호 바로 가기(2026-11-22 운영자 '바로 오늘 기사 볼 수 있는 페이지 링크'): latest.html 은 feed.xml 첫 호로 넘기고,
    못 읽으면 첫 화면 '최근 호' 카드로. feed 첫 <item><link> 가 저장소에 있는 YYYY-MM-DD.html 이어야 리틀리 단추가 그 호로 간다."""
    page = (ROOT / "latest.html").read_text(encoding="utf-8")
    expect("fetch('feed.xml'" in page and "item > link" in page and "location.replace" in page,
           "latest.html 이 feed.xml 첫 호로 넘기지 않는다")
    expect(page.count("./#latest-title") >= 3 and 'name="robots" content="noindex"' in page,
           "latest.html 에 못 읽을 때 가는 곳(#latest-title — 스크립트·noscript·눌러서)이나 noindex 가 없다")
    home = (ROOT / "index.html").read_text(encoding="utf-8")
    expect('id="latest-title"' in home, "첫 화면에 '최근 호' 자리(#latest-title)가 없다 — latest.html 이 못 읽을 때 갈 곳")
    feed = (ROOT / "feed.xml").read_text(encoding="utf-8")
    m = re.search(r"<item>.*?<link>[^<]*/(\d{4}-\d{2}-\d{2}\.html)</link>", feed, re.S)
    expect(m and (ROOT / m.group(1)).exists(), f"feed.xml 첫 호가 저장소에 없다: {m and m.group(1)}")
    dates = re.findall(r"<item>.*?<link>[^<]*/(\d{4}-\d{2}-\d{2})\.html</link>", feed, re.S)
    expect(dates and dates[0] == max(dates), f"feed.xml 첫 호가 가장 최근 호가 아니다: {dates[:3]}")
    return f"지금 넘어가는 곳 {m.group(1)}"


def t_weekly_quiz():
    """금요일 주간 특집 퀴즈형(2026-11-27~, 운영자 11/22 '이 표지 클릭하고 싶지 않다' → 시안 A): 문제 수 = 소식 수, 정답 보기가 그 소식
    카드 글에 있어야, 표지 스티커 ?? 3개, 질문으로 끝나는 제목. 표지·문제 장·정답 칩, 캡션에 정답을 쓰지 않음. 11/20 전 특집은 그대로."""
    from edith import cards, weekly
    quiz = [{"q": "3년간 안 찾아간 실손보험금은?", "options": ["1000억원", "1조원", "10조원"], "answer": 2, "blank": "안 찾은 보험금 ??조원"},
            {"q": "내년 4월부터 은행 여는 시각은?", "options": ["9시", "9시30분", "10시"], "answer": 2, "blank": "은행 여는 시각 ??:??"},
            {"q": "엔비디아 매출, 1년 전보다?", "options": ["50%↑", "103%↑", "200%↑"], "answer": 2},
            {"q": "또 최대 찍은 가계빚은?", "options": ["1030조원", "2030조원", "3030조원"], "answer": 2},
            {"q": "AI로 일하는 직장인은?", "options": ["3명 중 1명", "3명 중 2명", "10명 중 9명"], "answer": 2, "blank": "AI로 일하는 직장인 ??%"}]
    expect(not weekly.quiz_on("2026-11-20") and weekly.quiz_on("2026-11-27"), "quiz_from 이 2026-11-27 이 아니다(지난 특집은 기록)")
    spec = json.loads((CONTENT_DIR / "weekly" / "2026-11-20.json").read_text(encoding="utf-8"))

    def load(sp):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "2026-11-20.json").write_text(json.dumps(sp, ensure_ascii=False), encoding="utf-8")
            saved = weekly.WEEKLY_DIR, weekly.load_config
            real = weekly.load_config
            try:
                weekly.WEEKLY_DIR = Path(tmp)
                weekly.load_config = lambda: {**real(), "weekly_special": {**real()["weekly_special"], "quiz_from": "2026-11-20"}}
                return weekly.load("2026-11-20")
            finally:
                weekly.WEEKLY_DIR, weekly.load_config = saved
    good = {**spec, "title": "이번 주 뉴스,\n몇 개 맞힐까요?", "quiz": quiz}
    w = load(good)
    expect(len(w["quiz"]) == 5 and w["quiz"][0]["answer"] == 2, "퀴즈 행이 소식 순서대로 5개가 아니다")
    bad = {"정답이 카드에 없음": {**good, "quiz": [{**quiz[0], "options": ["1000억원", "2조원", "10조원"]}] + quiz[1:]},
           "문제 4개": {**good, "quiz": quiz[:4]},
           "표지 ?? 2개": {**good, "quiz": [{**q, "blank": None} for q in quiz[:3]] + quiz[3:]},
           "질문 아닌 제목": {**good, "title": "이번 주 숫자 5"},
           "같은 보기": {**good, "quiz": [{**quiz[0], "options": ["1조원", "1조 원", "10조원"], "answer": 1}] + quiz[1:]},
           "긴 보기": {**good, "quiz": [{**quiz[0], "options": ["1000억원", "1조원", "가" * 9]}] + quiz[1:]}}
    for why, sp in bad.items():
        try:
            load(sp)
            raise AssertionError(f"주간 퀴즈 검사가 '{why}'를 통과시켰다")
        except weekly.WeeklyError:
            pass
    w["date"] = "2026-11-20-weekly"
    nj = lambda s: s.replace("\u2060", "")   # noqa: E731 — 카드 esc 가 숫자·단위 사이에 넣는 줄바꿈 방지 문자
    cov, qc = nj(cards.quiz_cover(w, "11월 4주차 주말 퀴즈 · 5문제", "밀어서 문제 풀기 →")), nj(cards.quiz_card(w))
    expect("몇 개 맞힐까요?" in cov and cov.count("box-shadow:0 3px 8px") == 3 and cov.count(">??<") >= 3 and "1조원" not in cov, "퀴즈 표지에 ?? 스티커 3개가 없거나 답이 보인다")
    expect(all(q["q"] in qc for q in quiz) and "② 1조원" in qc, "문제 장에 질문·보기가 없다")
    chip = nj(cards.with_answer(cards.issue_card(w["card_issues"][0], 1, w["date"]), 1, w["quiz"][0]))
    expect(chip.startswith('<section class="card"') and "Q1 정답 ② 1조원" in chip, "소식 카드에 정답 칩이 없다")
    cap = weekly.caption(w)
    expect("Q1. 3년간 안 찾아간 실손보험금은? ① 1000억원 ② 1조원 ③ 10조원" in cap and "몇 개 맞혔는지" in cap
           and "안 찾아간 실손보험금\n3년간" not in cap and "다시 볼 만한 숫자" not in cap, "퀴즈 캡션이 문제 대신 정답 목록을 쓴다")
    return f"막는 경우 {len(bad)}가지"


def t_weekly_save():
    """금요일 주간 특집 저장각(E13, 2026-11-06~ — 2026-10-31 경쟁 비교 '두고 쓰는 자료'): 날짜는 이미 낸 호 원고에 글자로 있는 것만,
    지난·먼 날짜·아직 안 낸 호·글자 수·개수는 막고, 시작일 전 특집과 날짜 2개 미만은 예전 '한 줄로' 장, 캡션 날짜 줄, 성과표 '주간 특집' 표."""
    from edith import cards, weekly
    import collect_metrics
    fri = parse_date("2026-10-30")
    good = [{"date": "2026-11-30", "what": "SK하이닉스 배당 기준일", "todo": "주당 2만원 — 전날까지 보유", "from": "2026-10-29"},
            {"date": "2026-11-20", "what": "열하루 뒤 일정", "todo": "달력에 적기", "from": "2026-10-28"}]
    rows = weekly.dates_rows({"dates": good}, fri)
    expect([r["day"] for r in rows] == [20, 30] and rows[0]["from"] == "10/28 호에서 확인" and rows[1]["weekday"] == "월",
           f"저장각 날짜 행(날짜 순·출처 호·요일): {rows}")
    expect(weekly.dates_rows({"dates": good[:1]}, fri) == [], "날짜가 1개면 '한 줄로' 장으로 돌아가야 한다")
    bad = {"원고에 없는 날짜": {**good[0], "date": "2026-11-17"}, "지난 날짜": {**good[0], "date": "2026-10-29"},
           "60일 넘는 날짜": {**good[0], "date": "2027-01-15"}, "아직 안 낸 호": {**good[0], "from": "2026-11-02"},
           "긴 what": {**good[0], "what": "가" * 23}, "빈 todo": {**good[0], "todo": ""}}
    for why, entry in bad.items():
        try:
            weekly.dates_rows({"dates": [entry, good[1]]}, fri)
            raise AssertionError(f"저장각 날짜 검사가 '{why}'를 통과시켰다")
        except weekly.WeeklyError:
            pass
    try:
        weekly.dates_rows({"dates": good * 3}, fri)
        raise AssertionError("저장각 날짜 6개를 통과시켰다(카드는 4개까지 — 5개면 넘친다)")
    except weekly.WeeklyError:
        pass
    expect(not weekly.save_card_on("2026-10-30") and weekly.save_card_on("2026-11-06"),
           "save_card_from 이 2026-11-06 이 아니다 — 지난 특집을 다시 빌드하면 08 장이 바뀐다")
    page = cards.calendar_card("10월 5주차 저장각", "달력에 적어 둘\n==다가올 날짜==", rows)
    expect("11월" in page and ">20<" in page and ">30<" in page and "10/29 호에서 확인" in page, "날짜 카드에 월·일·출처 호가 없다")
    with tempfile.TemporaryDirectory() as tmp:
        spec = json.loads((CONTENT_DIR / "weekly" / "2026-10-30.json").read_text(encoding="utf-8"))
        Path(tmp, "2026-10-30.json").write_text(json.dumps({**spec, "dates": good}, ensure_ascii=False), encoding="utf-8")
        saved = weekly.WEEKLY_DIR, weekly.load_config
        real = weekly.load_config
        try:
            weekly.WEEKLY_DIR = Path(tmp)
            weekly.load_config = lambda: {**real(), "weekly_special": {**real()["weekly_special"], "save_card_from": "2026-10-30"}}
            w = weekly.load("2026-10-30")
            cap = weekly.caption(w)
        finally:
            weekly.WEEKLY_DIR, weekly.load_config = saved
    expect(len(w["dates"]) == 2 and "달력에 적어 둘 날짜\n· 11/20(금) 열하루 뒤 일정\n· 11/30(월) SK하이닉스 배당 기준일" in cap
           and "날짜 장은 저장해 두면" in w["cards"]["cta"]["sub"], "저장각 특집의 캡션 날짜 줄·마무리 문구")
    snap = {"collected_at": "2026-11-07T21:30+09:00", "issues": {}, "instagram": {"weekly": {"2026-11-06": {"reach": 40, "saved": 3, "shares": 1}}}}
    table = "\n".join(collect_metrics.weekly_lines(snap))
    expect("## 주간 특집" in table and "| 2026-11-06 |" in table and "| 10% |" in table, f"성과표 주간 특집 표:\n{table}")
    return f"날짜 {len(rows)}개 · 막는 경우 {len(bad) + 1}가지"


def t_save_cards():
    """데일리 저장각(2026-11-14~ — 2026-10-31 경쟁 비교 후속): 노트 카드의 '오늘 챙길 것' 체크리스트, H PICK 심층 카드의 막대 차트.
    시작일 전 호·투표 결과 날은 그대로, 차트 원고 검사(점 3~6개·0 이상·출처), 시작일이 E12 표본(11/07~11/13) 뒤인지."""
    from edith import cards
    from edith import content as content_mod
    ig = load_config()["instagram"]
    for key in ("todo_card_from", "chart_card_from"):
        expect(ig.get(key) is None or str(ig[key]) >= "2026-11-14",
               f"{key} 가 11/14 전이다 — E11 팔로우 카드(10/31~11/06)·E12 3:4(11/07~11/13) 표본과 겹친다")
    day = daily_issues(1)[0]
    d = content_mod.load(day)
    d["todo"] = ["11월 3일 일정 달력에 적기", "내 계좌 비중 확인하기"]
    d["cards"]["deep"]["chart"] = {"title": "하루 낙폭, ==큰 날==", "unit": "%", "source": "가·나",
                                   "points": [{"label": "4/7", "value": 5.57}, {"label": "8/5", "value": 8.77}, {"label": "10/30", "value": 3.48}]}
    real = cards.load_config
    try:
        cards.load_config = lambda: {**real(), "instagram": {**real()["instagram"], "todo_card_from": "2999-01-01", "chart_card_from": "2999-01-01"}}
        before_note, before_deep = cards.note_card(d), cards.deep_card(d)
        cards.load_config = lambda: {**real(), "instagram": {**real()["instagram"], "todo_card_from": day, "chart_card_from": day}}
        note, deep = cards.note_card(d), cards.deep_card(d)
        poll_note = cards.note_card({**d, "poll_result": {"tally": {"votes": {"A": 1, "B": 0}, "pct": {"A": 100, "B": 0}, "total": 1,
                                                                     "options": ["가", "나"], "question": "질문"}}})
    finally:
        cards.load_config = real
    expect("오늘 챙길 것" not in before_note and "자료 ·" not in before_deep, "시작일 전 호에 체크리스트·차트가 들어갔다(지난 호가 바뀐다)")
    expect("오늘 챙길 것" in note and "일정 달력에 적기" in note and "내 계좌 비중 확인하기" in note, "노트 카드에 오늘 챙길 것이 없다")
    expect("오늘 챙길 것" not in poll_note, "투표 결과 날 노트 카드에 체크리스트가 들어갔다")
    expect("자료 · 가" in deep and "8.77%" in deep and "10/30" in deep, "심층 카드에 차트(숫자·칸 이름·자료 출처)가 없다")
    bad = {"점 2개": {"points": [{"label": "a", "value": 1}] * 2}, "음수": {"points": [{"label": "a", "value": -1}] * 3},
           "출처 없음": {"source": ""}, "긴 칸 이름": {"points": [{"label": "가나다라마바사", "value": 1}] * 3},
           "칸 번호 밖": {"highlight": 3}}
    for why, patch in bad.items():
        try:
            content_mod._chart({**d["cards"]["deep"]["chart"], **patch}, "시험")
            raise AssertionError(f"차트 검사가 '{why}'를 통과시켰다")
        except content_mod.ContentError:
            pass
    content_mod._chart(d["cards"]["deep"]["chart"], "시험")
    return f"체크리스트 {ig.get('todo_card_from')}~ · 차트 {ig.get('chart_card_from')}~ · 막는 차트 {len(bad)}가지"


def _dive_sample(steps=4, worst=False, day=None):
    """딥다이브 시험 원고 — 최근 데일리 원고를 연재 날(config.instagram.dive_card_from)로 옮기고 cards.dive 를 붙인다.
    worst=True 면 모든 칸을 글자 한도까지 채운다(카드가 넘치지 않는지 렌더링으로 본다)."""
    from edith import content as content_mod
    ig = load_config()["instagram"]
    day = day or str(ig.get("dive_card_from") or "2026-11-04")
    data = json.loads((CONTENT_DIR / f"{daily_issues(1)[0]}.json").read_text(encoding="utf-8"))
    data.update({"date": day, "series": {"name": "H의 장부"}, "briefs_short_reason": "자동 점검용 원고"})
    data.pop("vol", None)
    if day < "2026-11-23":   # 월요일 원고의 '이번 주 일정'(week_ahead)은 11/23 호~ — 그 전 날짜로 옮기면 content 가 막는다(11/23 월요일 호 뒤 빨간 점검)
        data.pop("week_ahead", None)
    if day < "2026-11-27":   # 금요일 원고의 '이번 주 퀴즈'(quiz)는 11/27 호~ — 같은 까닭(11/27 금요일 호 발행 뒤 빨간 점검)
        data.pop("quiz", None)
    for ci in (data.get("cards") or {}).get("issues") or []:   # 지난 호 원고의 '63억$' 꼴은 11/04~ content 가 막는다 — 옮겨 쓸 때 새 규칙대로
        if isinstance(ci.get("number"), str):
            ci["number"] = re.sub(r"([만억조])\s*[$€¥]", r"\1 달러", ci["number"])
        if content_mod.takeaway_link_problem(ci):   # 11/03 ① '담보대출 금리' 꼴도 11/04~ 막힌다 — 옮겨 쓸 때 이어지는 말로
            ci["takeaway"] = "이 소식이 내 돈에 닿는 날부터 챙겨 두세요"
    lim = content_mod.CARD_LIMITS

    def fill(n, words="매출 이익 가격 점유율 회원 객단가 영업이익 이익률 커피 한 잔 남는 돈"):
        out = ""
        while len(out) < n:
            out += (" " if out else "") + words.split()[len(out) % len(words.split())]
        return out[:n].rstrip() if worst else out[: max(4, n // 2)].rstrip()

    box = {"title": fill(lim["dive_box_title"]), "text": fill(lim["dive_box_text"])}
    kinds = [
        {"table": {"head": ["회사", "2025년 매출", "영업이익", "이익률"][: 4 if worst else 3],
                   "rows": [["가나다라마", "1,234,567대", "12조3456억", "12.34%"][: 4 if worst else 3]] * (4 if worst else 2), "highlight": 0}},
        {"line": {"title": fill(22), "points": [{"label": f"{20 + i}년", "value": v, "text": f"{v:,}원"[:9]}
                                                for i, v in enumerate([136000, 98000, 120000, 70000, 52000, 41000, 39400][: 7 if worst else 4])]}},
        {"chart": {"title": fill(22), "unit": "%", "points": [{"label": f"{2020 + i}년", "value": 10 + i * 3} for i in range(6 if worst else 3)]}},
        {"points": [fill(lim["dive_point"])] * (3 if worst else 2), "label": "다른 업종 비유"[: lim["dive_label"]]},
        {"stat": {"value": "1조2345억원", "label": fill(lim["dive_stat_label"])}},
    ]
    poses = ["point", "thinking", "newspaper", "surprised", "celebrate"]
    data["cards"]["dive"] = {
        "by": "H가 숫자로 읽어 주는",
        "steps": [{**kinds[i % len(kinds)], "q": "얼마나 ==" + fill(lim["dive_q"] - 5) + "==?", "say": fill(lim["dive_say"]),
                   "source": f"자료{i + 1}·자료{i + 2}", "pose": poses[i % len(poses)], **({"box": box} if worst else {})}
                  for i in range(steps)],
        "verdict": {"text": fill(lim["dive_verdict"] // 2) + " — " + fill(lim["dive_verdict"] - lim["dive_verdict"] // 2 - 3)},
    }
    data["todo"] = [fill(lim["todo"])] * 3
    data["cards"]["issues"][0]["ask"] = "얼마나 팔렸나?"
    data["cards"]["deep"]["ask"] = "왜 잘 팔릴까?"
    return data


def t_dive_cards():
    """딥다이브 카드(2026-11-01 운영자 '딥다이브 카드 지금 바로' — 머니그라피 딥다이브 문법, E4 「H의 장부」 11/04~):
    연재 날에만, 표지 이름표 → H PICK → 질문 장 3~5 → H의 판정 → 5가지 한눈에 → 마무리(10장 안), 지난 호·다른 날은 그대로,
    원고 검사(그림 하나·출처·글자 수·질문 말풍선), 첫 댓글 출처, 스토리·카드 릴스가 고르는 장 이름."""
    import copy
    import make_reel
    from edith import cards, common, content as content_mod, site, story_frames
    ig = load_config()["instagram"]
    start = ig.get("dive_card_from")
    expect(start is None or str(start) >= "2026-11-04", "dive_card_from 이 11/04 전이다 — 지난 호 카드가 바뀐다(E4 첫 편이 11/04)")
    base = _dive_sample(4)
    d = content_mod.prepare(copy.deepcopy(base), base["date"])
    page, files = cards.build(d, "")
    names = [f.rsplit("_", 1)[-1][:-4] for f in files]
    expect(names == ["cover", "pick", "dive1", "dive2", "dive3", "dive4", "verdict", "summary", "cta"], f"딥다이브 날 카드 순서가 틀린다: {names}")
    expect(page.count('<section class="card"') == len(files), "카드 수와 파일 수가 다르다")
    for want in ("H가 숫자로 읽어 주는", "H의 판정", "다음 편 · 다음 주 수요일", "「H의 장부」 #2", "얼마나 팔렸나?", "최고 ", "자료 · 자료1", "밀어서 숫자로 읽기"):
        expect(want in page, f"딥다이브 카드에 '{want}' 가 없다")
    expect("Q1" in page and "Q3" in page and "다른 업종 비유" in page, "질문 장 머리표(Q1·비유)가 없다")
    five = content_mod.prepare(_dive_sample(5), base["date"])
    expect(len(cards.build(five, "")[1]) == 10, "질문 장 5개면 10장(인스타 캐러셀 한도)이어야 한다")
    # 장 이름 — 스토리 카드 화면은 pick·summary, 카드 릴스는 cover·pick·cta 를 그대로 고른다
    expect([story_frames.role(f) for f in story_frames.choose(files, True)] == ["pick", "summary"], "스토리 카드 화면이 딥다이브 날 장을 못 고른다")
    expect([make_reel.reel_cards([Path(f) for f in files])[i].stem.rsplit("_", 1)[-1] for i in range(3)] == ["cover", "pick", "cta"],
           "카드 릴스가 딥다이브 날 장을 못 고른다")
    comment = site.first_comment(d)
    expect("딥다이브 장 · 자료1·자료2" in comment.splitlines()[2], f"첫 댓글에 질문 장 출처가 없다: {comment[:120]}")
    # 시작일 전·연재 아닌 날·원고에 dive 가 없는 날은 예전 10장 그대로
    real = common.load_config
    try:
        common.load_config = lambda: {**real(), "instagram": {**real()["instagram"], "dive_card_from": "2999-01-01"}}
        off = cards.build(content_mod.prepare(copy.deepcopy(base), base["date"]), "")[1]
    finally:
        common.load_config = real
    expect([f.rsplit("_", 1)[-1][:-4] for f in off] == cards.CARD_NAMES_2B, "시작일 전인데 딥다이브 카드가 나간다")
    plain_day = copy.deepcopy(base)
    plain_day["cards"].pop("dive")
    expect([f.rsplit("_", 1)[-1][:-4] for f in cards.build(content_mod.prepare(plain_day, base["date"]), "")[1]] == cards.CARD_NAMES_2B,
           "원고에 dive 가 없는데 카드 순서가 바뀐다")
    no_series = copy.deepcopy(base)
    no_series.pop("series")
    bad = {"연재 아닌 날": no_series}

    def patched(fn):
        x = copy.deepcopy(base)
        fn(x["cards"]["dive"])
        return x

    bad.update({
        "질문 장 2개": patched(lambda v: v.update(steps=v["steps"][:2])),
        "질문 장 6개": patched(lambda v: v.update(steps=v["steps"] * 2)),
        "그림 둘": patched(lambda v: v["steps"][0].update(stat={"value": "1", "label": "가"})),
        "그림 없음": patched(lambda v: v["steps"][0].pop("table")),
        "표 칸 수": patched(lambda v: v["steps"][0]["table"]["rows"].append(["가"])),
        "표 칸 글자": patched(lambda v: v["steps"][0]["table"]["rows"][0].__setitem__(1, "가" * 11)),
        "선 점 하나": patched(lambda v: v["steps"][1]["line"].update(points=v["steps"][1]["line"]["points"][:1])),
        "선 값 글자": patched(lambda v: v["steps"][1]["line"]["points"][0].update(value="많음")),
        "막대 음수": patched(lambda v: v["steps"][2]["chart"]["points"][0].update(value=-1)),
        "출처 없음": patched(lambda v: v["steps"][3].pop("source")),
        "자세 이름": patched(lambda v: v["steps"][0].update(pose="dance")),
        "판정 없음": patched(lambda v: v.pop("verdict")),
        "질문 글자 수": patched(lambda v: v["steps"][0].update(q="가" * 30)),
        "판정 글자 수": patched(lambda v: v["verdict"].update(text="가 " * 40)),
    })
    no_q = copy.deepcopy(base)
    no_q["cards"]["deep"]["ask"] = "왜 중요해"
    bad["말풍선 물음표"] = no_q
    for why, x in bad.items():
        try:
            content_mod.prepare(x, base["date"])
            raise AssertionError(f"딥다이브 원고 검사가 '{why}'를 통과시켰다")
        except content_mod.ContentError:
            pass
    return f"{start}~ 연재 날 · 9~10장 · 막는 원고 {len(bad)}가지 · 지난 호·dive 없는 날 그대로"


def t_dive_render():
    """딥다이브 카드가 글자 한도를 꽉 채워도 넘치지 않는다 — 4:5(체크리스트 있음·없음)·3:4 를 실제로 렌더링(node·Playwright)."""
    import copy
    from edith import cards, common, content as content_mod
    from edith.fonts import font_css
    real = common.load_config
    cfg = real()
    combos = {"4:5": (None, None), "4:5 + 체크리스트": (None, "2026-11-04"), "3:4 + 체크리스트": ("2026-11-04", "2026-11-04")}
    out = []
    for name, (ratio, todo) in combos.items():
        fake = lambda: {**cfg, "instagram": {**cfg["instagram"], "card_ratio_from": ratio, "todo_card_from": todo,  # noqa: E731
                                              "dive_card_from": "2026-11-04"}}
        common.load_config = cards.load_config = fake
        try:
            data = _dive_sample(5, worst=True, day="2026-11-04")
            data["cards"]["cover"].pop("photo", None)   # 사진 크기 검사와 상관없이(3:4 는 1440px 사진이 필요) 마스코트 표지로
            d = content_mod.prepare(copy.deepcopy(data), "2026-11-04")
            page, files = cards.build(d, font_css())
        finally:
            common.load_config = real
            cards.load_config = real
        # 옆으로 넘치는 상자(.fitw)를 렌더러가 넘침으로 잡는지 — 일부러 넓은 한 장을 끝에 붙인다
        page = page.replace("</body>", '<section class="card"><div class="body"><div class="fitw" style="width:400px;margin-top:200px;">'
                                       '<div style="width:700px;height:20px;"></div></div></div></section></body>')
        files = [*files, "zz_wide.png"]
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "c.html").write_text(page, encoding="utf-8")
            proc = subprocess.run(["node", str(AUTOMATION / "render_cards.cjs"), str(Path(tmp) / "c.html"), tmp, *files],
                                  capture_output=True, text=True)
        expect(proc.returncode == 0, f"{name} 렌더링 실패: {proc.stderr[-300:]}")
        rep = json.loads(proc.stdout.strip().splitlines()[-1])["cards"]
        expect(rep[-1]["overflow"], "옆으로 넘치는 상자(.fitw)를 렌더러가 못 잡는다")
        rep = rep[:-1]
        bad = [c["file"].rsplit("_", 1)[-1] for c in rep if c["overflow"]]
        expect(not bad, f"{name}: 글자 한도를 채우면 넘치는 장 — {bad}")
        out.append(f"{name} 최소 배율 {min(c['k'] for c in rep)}")
    return " · ".join(out)


def t_webtoon():
    """5가지 웹툰(2026-11-02~, 운영자 '캐러셀을 H 극장처럼 웹툰으로' → '텍스트가 기존보다 부족하다'): card=N 컷은 그날 카드의
    제목·본문·'그래서 나는?'·출처를 그대로 가져오고, summary 장은 컷 순서대로 5가지를 싣는다. 지난 만화 설정(card 없음)은 그대로."""
    sys.path.insert(0, str(AUTOMATION / "pilots" / "ai_reel"))
    import comic
    from edith import content as content_mod
    day = daily_issues(1)[0]
    issues = content_mod.load(day)["card_issues"]
    cfg = {"panels": [{"t": 1, "card": 2}, {"t": 2, "card": 1, "bubble": "직접 쓴 말풍선"}], "summary": True}
    picked = comic.from_cards(cfg, day)
    first, second = cfg["panels"]
    expect(re.sub(r"<[^>]+>", "", first["bubble"]).replace("<br>", "") and first["take"] and first["body"] and first["src"],
           "card 컷에 제목·본문·'그래서 나는?'·출처가 다 들어오지 않는다")
    expect(comic.plain(first["take"]) == comic.plain(comic._md(issues[1]["takeaway"])), "'그래서 나는?'이 카드 takeaway 와 다르다")
    expect("\u2060" not in first["src"], "출처에 줄바꿈 방지 문자가 남았다")
    expect(second["bubble"] == "직접 쓴 말풍선", "직접 쓴 말풍선을 카드 글이 덮어썼다")
    expect([it["headline"] for it in picked] == [issues[1]["headline"], issues[0]["headline"]], "요약 장 순서가 컷 순서가 아니다")
    # 컷에서 바꾼 숫자(한 매체에만 있던 카드 숫자 → 두 매체 공통 사실, 2026-11-04 카톡 '12년 만' → '처음')는 표지 목차·'한눈에'에도 — 카드 원본은 그대로
    fixed = comic.from_cards({"panels": [{"t": 1, "card": 1, "number": "처음"}, {"t": 2, "card": 2}], "summary": True}, day)
    expect([it.get("number") for it in fixed] == ["처음", issues[1].get("number")], "컷에서 바꾼 숫자가 표지 목차·요약 장에 안 들어간다")
    expect(content_mod.load(day)["card_issues"][0].get("number") == issues[0].get("number"), "컷 숫자 바꾸기가 content 카드를 덮어썼다")
    expect(len(comic.from_cards({"panels": [{"t": 1}], "summary": True}, day)) == len(issues), "card 없는 요약 장이 카드 전부를 싣지 않는다")
    old = {"panels": [{"t": 1, "bubble": "옛 만화", "box": "설명"}]}
    expect(comic.from_cards(old, day) == [] and "take" not in old["panels"][0], "card 없는 지난 만화 설정이 바뀐다")
    expect("<span class='hl'>" in comic._md("==28%== 폭락") and "<br>" in comic._md("가\n나") and "&lt;" in comic._md("<b>"),
           "카드 글 → 말풍선 HTML 바꾸기가 틀린다")
    # 웹툰 3판(두 컷 한 장, 2026-11-01 운영자 '이게 최선이야?'): 위 컷 → 내레이션 → 본문 → 말풍선 → 아래 컷 순서로 한 세로 칸(.duo.fit)에,
    # 숫자 스티커·말풍선 쪽·꼬리 자리는 설정대로(그림을 보고 인물을 덮지 않는 쪽으로 고른다)
    img = ROOT / "assets" / "mascot" / "h-hello.png"
    p = {"bubble": "인텔 하루<br><span class='hl'>28.58%</span> 폭락", "body": "본문", "take": "그래서", "number": "28.58%", "tag": "반도체", "src": "가·나"}
    h = comic.duo_slide({}, 2, dict(p), img, img)
    order = [h.find(k) for k in ("class='duo fit'", "class='fr'", "class='num'>1<", "class='stk'>28.58%<", "class='narr'",
                                   "class='body3'", "class='say l'", "class='fr b'", "class='src'")]
    expect(-1 not in order and order == sorted(order), f"두 컷 장의 칸 순서가 틀리다: {order}")
    expect("인텔 하루 <span class='hl'>28.58%</span> 폭락" in h, "내레이션 상자에 카드 제목이 한 줄로 들어가지 않는다")
    h2 = comic.duo_slide({}, 3, {**p, "say_side": "right", "tail": "out", "stk_side": "left"}, img, img)
    h3 = comic.duo_slide({}, 3, {**p, "stk_side": "none"}, img, img)
    expect("class='say r out'" in h2 and "class='stk l'" in h2 and "class='stk" not in h3, "말풍선 쪽·꼬리·스티커 자리 설정이 안 먹는다")
    cov = comic.duo_cover({"title": "제목"}, [{"tag": "반도체", "number": "28.58%"}, {"tag": "BYD", "number": "2만137대"}], img, "50% 50%")
    expect("class='cov fit'" in cov and "<b>2</b>BYD<i>2만137대</i>" in cov and "넘겨서 2가지 보기" in cov, "두 컷 웹툰 표지 목차가 틀리다")
    return f"{day} 카드 {len(picked)}장 → 컷·요약 · 지난 만화 설정 그대로 · 두 컷 장 칸 순서"


def t_comic_only():
    """웹툰만 만든 날 검수(qa --comic — 주말·영상을 쉰 날은 AI 영상·목소리 없이 5가지 웹툰만, 19:30 저녁 사슬이 올린다. 2026-11-13~ 평일은 영상 날):
    영상·목소리·릴스 캡션이 없어도 통과하고, 만화 장수·크기·캡션('AI로 만들'·해시태그)·content 에 없는 숫자·'출처:' 칸은 그대로 막는다."""
    sys.path.insert(0, str(AUTOMATION / "pilots" / "ai_reel"))
    import qa
    from edith import content as content_mod
    day = daily_issues(1)[0]
    raw = json.loads((ROOT / "content" / f"{day}.json").read_text(encoding="utf-8"))
    corpus = json.dumps(raw, ensure_ascii=False)
    picked = [(n, it) for n, it in enumerate(content_mod.load(day)["card_issues"], 1)
              if len({s.get("name") for s in (qa.covered_item({"item": it["tag"]}, raw) or {}).get("sources") or []}) >= 2][:3]
    expect(len(picked) >= 2, f"{day} 호에 출처 2곳인 카드가 2장 미만이다")
    cells = ["·".join(sorted({s["name"] for s in qa.covered_item({"item": it["tag"]}, raw)["sources"]})[:2]) for _, it in picked]

    def brief():
        return {"date": day, "items": [it["tag"] for _, it in picked],
                "comic": {"series": "오늘 아침", "layout": "duo", "title": "오늘 아침 소식", "cover": {"img": "cover.png"}, "summary": True,
                          "panels": [{"card": n, "img_a": "a.png", "img_b": "b.png"} for n, _ in picked],
                          "end": {"title": "오늘 아침 소식,<br>매일 8시 30분", "sub": "경제부터 트렌드까지"}}}

    def jpeg(w, h):   # SOF0 머리만 있는 JPEG — 검수는 크기만 읽는다(ffprobe 없이)
        return (b"\xff\xd8\xff\xe0" + (16).to_bytes(2, "big") + b"JFIF\x00" + b"\x00" * 9 + b"\xff\xc0" + (17).to_bytes(2, "big")
                + b"\x08" + h.to_bytes(2, "big") + w.to_bytes(2, "big") + b"\x03" + b"\x00" * 9 + b"\xff\xd9")

    letters = qa.promo_lines(day)   # 11/06~ '구독하면 받는 것' 한 줄 — 11/09~ 둘째 줄(qa.letter_top, 11/08 주간 루틴)
    good_cap = ("오늘 아침 소식 넘겨서 보기\n" + "".join(f"{x}\n" for x in letters[:1])
                + "\n숫자는 기사 2곳 이상에서 확인했어요.\n"
                f"출처: {' / '.join(cells)}\n#경제뉴스 #EDITH")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "comic").mkdir()

        def run(pages=4, size=(1080, 1350), cap=good_cap, ep=None):
            for old in (folder / "comic").glob("*.jpg"):
                old.unlink()
            for i in range(1, pages + 1):
                (folder / "comic" / f"c{i}.jpg").write_bytes(jpeg(*(size if i == pages else (1080, 1350))))
            (folder / "comic_caption.txt").write_text(cap, encoding="utf-8")
            return qa.comic_only(ep or brief(), folder, raw, corpus)

        ok = run()
        expect(ok == [], f"영상·목소리 없는 웹툰만 설정이 통과하지 못한다: {ok}")
        expect(qa.jpeg_size(folder / "comic" / "c1.jpg") == (1080, 1350), "JPEG 머리에서 크기를 읽지 못한다")
        expect(any("2장" in f for f in run(pages=2)), "만화 2장을 통과시켰다")
        expect(any("1080×1920" in f for f in run(size=(1080, 1920))), "1080×1350 이 아닌 장을 통과시켰다")
        expect(any("AI로 만들" in f for f in run(cap=good_cap.replace("숫자는 기사", "이 그림은 AI로 만들었어요. 숫자는 기사"))),
               "'AI로 만들' 줄(11/22 운영자 — 빼기로 함)이 든 캡션을 통과시켰다")
        expect(any("해시태그 6개" in f for f in run(cap=good_cap + " #a #b #c #d")), "해시태그 6개를 통과시켰다")
        expect(any("content 에 없는 숫자" in f for f in run(cap=good_cap.replace("넘겨서 보기", "987654명이 봤어요"))),
               "content 에 없는 숫자를 통과시켰다")
        swapped = good_cap.replace(f"출처: {' / '.join(cells)}", f"출처: {' / '.join(reversed(cells))}")
        expect(any("출처" in f for f in run(cap=swapped)), "'출처:' 칸 순서가 바뀐 캡션을 통과시켰다")
        expect(any('"comic"' in f for f in run(ep={"date": day, "items": brief()["items"]})), "comic 설정 없는 brief 를 통과시켰다")
        from edith import site as site_mod
        if letters and day >= site_mod.LETTER_TOP_FROM:
            moved = good_cap.replace(f"\n{letters[0]}\n", "\n").replace("\n출처:", f"\n{letters[0]}\n출처:")
            expect(any("둘째 줄" in f for f in run(cap=moved)), "'구독하면 받는 것' 줄이 둘째 줄이 아닌 웹툰 캡션을 통과시켰다(11/09~)")
    return f"{day} 카드 {len(picked)}장 웹툰만 — 통과 · 장수·크기·AI 줄·해시태그·숫자·출처 칸·구독 줄 자리는 막음"


def t_webtoon_render():
    """웹툰 3판 두 컷 장이 카드 글자 한도(제목 26·본문 80·'그래서' 60·숫자 9)를 꽉 채워도 넘치지 않고(두 컷이 같이 줄어든다),
    한도를 크게 넘긴 글은 렌더러가 넘침으로 잡아 실패한다(반쯤 잘린 장을 올리지 않게) — 실제로 렌더링(node·Playwright)."""
    sys.path.insert(0, str(AUTOMATION / "pilots" / "ai_reel"))
    import comic
    from edith.content import CARD_LIMITS as L
    from edith.fonts import font_css
    img = ROOT / "assets" / "mascot" / "h-hello.png"

    def fill(n, words="반도체 지수 하락 투자자 비중부터 점검 월요일 시장 금리 환율 수입차 점유율"):   # 띄어쓰기 있는 실제 같은 글
        out = ""
        while len(out) < n:
            out += (" " if out else "") + words.split()[len(out) % len(words.split())]
        return out[:n].rstrip()

    head = fill(L["headline"] - 8) + " ==1,234억원=="   # 표시 글자 수 ≈ 한도
    worst = {"bubble": comic._md(head), "body": comic._md(fill(L["body"] - 6) + " 12.3%"),
             "take": comic._md(fill(L["takeaway"])), "number": "9" * L["number"], "tag": "반도체 급락", "src": "가·나·다 10.31"}
    fonts = font_css()
    with tempfile.TemporaryDirectory() as tmp:
        comic.shot(comic.page(fonts, comic.duo_slide({}, 2, worst, img, img)), Path(tmp) / "worst.jpg")
        expect((Path(tmp) / "worst.jpg").stat().st_size > 20000, "한도를 채운 두 컷 장이 비어 있다")
        try:
            comic.shot(comic.page(fonts, comic.duo_slide({}, 2, {**worst, "body": "라" * 600}, img, img)), Path(tmp) / "over.jpg")
            caught = False
        except SystemExit as e:
            caught = "넘쳤" in str(e)
        expect(caught, "한도를 크게 넘긴 두 컷 장을 넘침으로 잡지 못한다")
        # 한 묶음 전체(표지·두 컷·요약·끝 장) — card 없는 컷이 끼어도 컷마다 제 카드 글이 들어가고, 그림이 없으면 아무것도 지우기 전에 멈춘다
        from edith import content as content_mod
        day = daily_issues(1)[0]
        issues = content_mod.load(day)["card_issues"]
        ep = {"date": day, "comic": {"series": "오늘 아침 5가지", "layout": "duo", "title": "제목<br>둘째 줄", "cover": {"img": str(img)},
                                     "summary": True, "sources": "장마다 표시", "end": {"title": "끝", "sub": "끝"},
                                     "panels": [{"card": 2, "img_a": str(img), "img_b": str(img)},
                                                {"bubble": "직접 쓴 제목", "body": "본문", "take": "그래서", "img_a": str(img), "img_b": str(img)},
                                                {"card": 1, "img_a": str(img), "img_b": str(img), "stk_side": "none"}]}}
        out = Path(tmp) / "set"
        n = comic.build(json.loads(json.dumps(ep)), None, out, alt_path=Path(tmp) / "alt.json")
        alts = json.loads((Path(tmp) / "alt.json").read_text(encoding="utf-8"))
        expect(n == 6 and sorted(f.name for f in out.glob("c*.jpg")) == [f"c{i}.jpg" for i in range(1, 7)] and sorted(alts) == sorted(f"c{i}.jpg" for i in range(1, 7)),
               f"두 컷 웹툰 묶음이 표지·컷 3·요약·끝 장 6장이 아니다: {n}")
        head = lambda k: comic.plain(comic._md(issues[k]["headline"]))  # noqa: E731
        expect(head(1) in alts["c2.jpg"] and "직접 쓴 제목" in alts["c3.jpg"] and head(0) in alts["c4.jpg"],
               "card 없는 컷이 끼면 뒤 컷의 카드 글이 어긋난다")
        bad = json.loads(json.dumps(ep))
        bad["comic"]["panels"][1]["img_b"] = str(Path(tmp) / "없는 그림.png")
        try:
            comic.build(bad, None, out, alt_path=Path(tmp) / "alt.json")
            stopped = False
        except SystemExit as e:
            stopped = "그림이 없어요" in str(e)
        expect(stopped and len(list(out.glob("c*.jpg"))) == 6, "그림이 없는데 멈추지 않거나 지난 장을 지웠다")
    return "한도 꽉 채움 통과 · 넘침 잡음 · 묶음 6장(카드 없는 컷 섞임) · 그림 없으면 멈춤"


def t_mascot():
    """마스코트(2026-11-01 운영자 '마스코트 캐릭터 만들어 줘'): 자세 9장이 512×512 투명 PNG 로 있고, 설정 문서가 파일마다 쓰임을 적었다."""
    from edith.common import image_size
    folder = ROOT / "assets" / "mascot"
    poses = ["hello", "point", "newspaper", "surprised", "thinking", "celebrate", "checklist", "calendar", "coffee"]
    readme = (folder / "README.md").read_text(encoding="utf-8")
    for p in poses:
        f = folder / f"h-{p}.png"
        expect(f.exists(), f"마스코트 {f.name} 가 없다")
        expect(image_size(f) == (512, 512), f"마스코트 {f.name} 가 512×512 가 아니다: {image_size(f)}")
        expect(f.read_bytes()[25] == 6, f"마스코트 {f.name} 가 투명 배경(RGBA) PNG 가 아니다")   # IHDR 색 형식 6 = RGBA
        expect(f"`h-{p}.png`" in readme, f"마스코트 설정 문서에 {f.name} 쓰임이 없다")
    return f"자세 {len(poses)}장"


def t_indexnow():
    """검색 알림(IndexNow, 2026-10-31 경쟁 비교 — 배포 길 넓히기): 키 파일이 키와 같고, 푸시 앞뒤를 견줘 새로 생기거나 바뀐 맨 위 호 페이지만 골라,
    모든 주소가 키 파일 폴더 아래에 있고(IndexNow 규칙 — 하위 경로 사이트), 시험 실행은 네트워크를 쓰지 않는다.
    고르는 것은 한 커밋만 받은 진짜 git 저장소로 본다 — 12/29 까지는 이벤트에 없는 칸을 지어 넣은 자료로 시험해, 한 번도 알리지 못하는 것을 몰랐다."""
    import textwrap
    from unittest import mock
    import alert
    import indexnow
    site, key, key_url = indexnow.settings()
    kf = ROOT / f"{key}.txt"
    expect(kf.exists() and kf.read_text(encoding="utf-8").strip() == key, f"키 파일 {kf.name} 이 없거나 내용이 키와 다르다")
    body = indexnow.payload([f"{site}/"], site, key, key_url)
    expect(body["host"] == "vetnam555-del.github.io" and body["keyLocation"] == key_url and body["key"] == key, f"보낼 내용: {body}")
    with tempfile.TemporaryDirectory() as tmp:
        origin, here, sent, cfg = Path(tmp, "origin"), Path(tmp, "here"), [], load_config()

        def git(*a):
            return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *a], cwd=origin, check=True, capture_output=True, text=True).stdout.strip()

        def push(*put, drop=()):   # 파일을 고쳐 커밋하고 그 번호를 돌려준다
            for n in put:
                (origin / n).parent.mkdir(parents=True, exist_ok=True)
                with open(origin / n, "a", encoding="utf-8") as f:
                    f.write("x")
            for n in drop:
                (origin / n).unlink()
            git("add", "-A")
            git("commit", "-qm", "x")
            return git("rev-parse", "HEAD")

        def run(*args, net=True, on=True):
            def submit(b, timeout=30):
                expect(net, "시험 실행이 네트워크를 썼다")
                sent.append(b["urlList"])
                return 200, ""
            with (mock.patch.multiple(indexnow, ROOT=here, load_config=lambda: {**cfg, "indexnow_on_push": on}, submit=submit, wait_live=lambda *a, **k: expect(net, "시험 실행이 네트워크를 썼다") or True),
                  mock.patch.object(sys, "argv", ["indexnow.py", *args]), mock.patch.dict(os.environ, {"GITHUB_STEP_SUMMARY": ""}), contextlib.redirect_stdout(io.StringIO())):
                return indexnow.main()
        origin.mkdir()
        git("init", "-q", "-b", "main")
        git("config", "uploadpack.allowAnySHA1InWant", "true")   # GitHub 처럼 커밋 번호로 받을 수 있게
        before = push(f"{key}.txt", "2026-10-01.html", "2026-10-31.html", "2026-10-30.html", "index.html")
        push("2026-11-01.html", "instagram/2026-11-01/index.html", "drafts/2026-11-05.html", "content/2026-11-01.json")
        after = push("index.html", "2026-10-31.html", drop=["2026-10-01.html"])
        late = push("2026-11-02.html")   # 그 사이 올라온 다음 푸시는 제 실행이 따로 알린다
        last = push("automation/x.md", drop=["2026-10-30.html"])
        subprocess.run(["git", "clone", "-q", "--depth=1", f"file://{origin}", str(here)], check=True, capture_output=True)
        expect(run("--push", before, after) == 0 and sent == [[f"{site}/2026-10-31.html", f"{site}/2026-11-01.html", f"{site}/"]], f"푸시에서 고른 주소: {sent}")
        expect(run("--push", after, late) == 0 and sent[1:] == [[f"{site}/2026-11-02.html", f"{site}/"]], f"다음 푸시에서 고른 주소: {sent[1:]}")
        expect(all(u.startswith(key_url.rsplit("/", 1)[0] + "/") for urls in sent for u in urls), "키 파일 폴더 밖 주소를 알린다(IndexNow 가 거절한다)")
        expect(run("--push", late, last) == 1 and len(sent) == 2, "알릴 호를 하나도 못 골랐는데 성공으로 끝난다")
        try:
            run("--push", "0" * 39 + "1", after)
        except subprocess.CalledProcessError:
            pass
        else:
            raise AssertionError("푸시 앞 커밋을 받지 못했는데 성공으로 끝난다")
        expect(run("--push", before, after, net=False, on=False) == 0, "꺼 둔 동안에도 푸시마다 알린다")
        expect(run("--date", "2026-10-31", on=False) == 0 and sent[2:] == [[f"{site}/2026-10-31.html", f"{site}/"]], "꺼 둔 동안 손으로 부른 알림이 나가지 않는다")
        expect(run("--date", "2026-10-31", "--dry-run", net=False) == 0, "시험 실행이 0 으로 끝나지 않았다")
        # 워크플로에 적힌 단계를 그대로 돌려 무엇을 부르는지 본다
        wf = (ROOT / ".github" / "workflows" / "indexnow.yml").read_text(encoding="utf-8")
        script = textwrap.dedent(re.match(r"(?: {10}.*\n|\n)+", wf.split("- name: Ping IndexNow\n", 1)[1].split("run: |\n", 1)[1])[0])
        Path(tmp, "python3").write_text('#!/bin/sh\necho "$@"\n', encoding="utf-8")
        Path(tmp, "python3").chmod(0o755)
        for env, want in (({"EVENT": "push", "BEFORE": "a1", "AFTER": "b2"}, "--push a1 b2"), ({"EVENT": "workflow_dispatch", "IN_DATE": "2026-10-31", "IN_DRY": "true"}, "--date 2026-10-31 --dry-run")):
            got = subprocess.run(["bash", "-e", "-c", script], env={**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}", **env}, capture_output=True, text=True).stdout.strip()
            expect(got == f"automation/indexnow.py {want}", f"검색 알림 단계가 부르는 것: {got}")
    expect('paths: ["20*.html"]' in wf and "BEFORE: ${{ github.event.before }}" in wf and "AFTER: ${{ github.sha }}" in wf, "검색 알림 워크플로가 호 페이지 푸시의 앞뒤 커밋을 넘기지 않는다")
    name = re.search(r"^name: (.+)$", wf, re.M)[1]
    expect(f"      - {name}\n" in (ROOT / ".github" / "workflows" / "alerts.yml").read_text(encoding="utf-8") and name in alert.WHAT, "검색 알림이 실패해도 알림이 가지 않는다")
    return f"푸시 앞뒤로 고른 주소 {len(sent[0])}개 · 못 고르면 실패 · 키 파일 {kf.name[:8]}…"


def t_home():
    """첫 화면 구독(2026-11-01 운영자 '첫 화면에서 바로 구독 신청 — 구독 수를 높이게'): index.html 구독 칸이 subscribe.html 과 같은
    Formspree 주소·칸(email·동의·ref)을 쓰고, 생성 표시(LATEST·ISSUES·호 수)가 있으며, regenerate_index 가 달 머리·예비 호 표시·
    최근 호(예비 호 제외)·호 수(가장 큰 VOL)를 바르게 쓰고 두 번 돌려도 같다. 공유 미리보기·아이콘이 제 크기다."""
    import struct
    from edith import site as site_mod
    home = (ROOT / "index.html").read_text(encoding="utf-8")
    sub = (ROOT / "subscribe.html").read_text(encoding="utf-8")
    action = re.search(r'<form id="subscribeForm" action="([^"]+)"', sub).group(1)
    expect(f'id="subscribeForm" action="{action}" method="POST"' in home, "첫 화면 구독 칸이 구독 페이지와 다른 주소로 보낸다")
    for need in ('name="email"', 'name="consent_marketing" value="yes" required', 'name="ref" id="ref"', 'name="subscribed_at"',
                 "<!-- LATEST:START -->", "<!-- LATEST:END -->", "<!-- ISSUES:START -->", "<!-- ISSUES:END -->", "<span data-issue-count>",
                 'id="privacy"', 'href="#privacy"', "og_image.png", "assets/mascot/avatar-96.png"):
        expect(need in home, f"첫 화면에 {need} 가 없다")
    expect("-home" in home and "utm_source" in home, "첫 화면 구독 경로(ref …-home, utm_source=ig)를 남기지 않는다")
    # 메일 주소를 공개하지 않고 문의를 받는다. 문의가 구독 신청이나 해지로 분류되면 안 된다.
    for name in ("index.html", "subscribe.html", "unsubscribe.html", "contact.html"):
        page = (ROOT / name).read_text(encoding="utf-8")
        expect(not re.search(r"[\w.+-]+(?:@|%40)[\w.-]+\.[A-Za-z]{2,}", page), f"{name}: 이메일 주소 노출")
        if name != "contact.html":
            expect('href="contact.html"' in page, f"{name}: 문의 링크 누락")
    contact = (ROOT / "contact.html").read_text(encoding="utf-8")
    import sync_subscribers as sync
    subject = re.search(r'name="_subject" value="([^"]+)"', contact).group(1)
    expect(sync.mail_kind(subject) is None and 'name="consent_marketing"' not in contact, "문의가 구독이나 해지로 분류된다")
    leave = (ROOT / "unsubscribe.html").read_text(encoding="utf-8")
    expect('name="referrer" content="no-referrer"' in leave and 'history.replaceState' in leave, "해지 주소 보호 누락")
    manifest = {"issues": [
        {"vol": "098", "date": "2026-09-29", "weekday": "화", "emoji": "📈", "title": "구월 호", "subtitle": "s", "filename": "2026-09-29.html", "key_keywords": ["금리"]},
        {"vol": "099", "date": "2026-10-01", "weekday": "목", "emoji": "🧭", "title": "시월 호", "subtitle": "s", "filename": "2026-10-01.html", "key_keywords": ["연말정산", "청약"]},
        {"vol": "100", "date": "2026-10-02", "weekday": "금", "emoji": "🔁", "title": "다시 보기 호", "subtitle": "s", "filename": "2026-10-02.html", "source_mode": "rewind"}]}
    with tempfile.TemporaryDirectory() as tmp:
        saved = site_mod.INDEX
        site_mod.INDEX = Path(tmp, "index.html")
        try:
            site_mod.INDEX.write_text(home, encoding="utf-8")
            site_mod.regenerate_index(manifest)
            once = site_mod.INDEX.read_text(encoding="utf-8")
            site_mod.regenerate_index(manifest)
            twice = site_mod.INDEX.read_text(encoding="utf-8")
        finally:
            site_mod.INDEX = saved
    expect(once == twice, "regenerate_index 를 두 번 돌리면 첫 화면이 달라진다")
    issues = once[once.index("<!-- ISSUES:START -->"):once.index("<!-- ISSUES:END -->")]
    latest = once[once.index("<!-- LATEST:START -->"):once.index("<!-- LATEST:END -->")]
    expect(issues.index("2026년 10월") < issues.index("다시 보기 호") < issues.index("2026년 9월") and issues.count('class="item"') == 3,
           "지난 호 목록이 최신순·달 머리로 나뉘지 않았다")
    expect('<span class="badge">다시 보기</span>' in issues and "시월 호" in latest and "다시 보기 호" not in latest
           and "<span>연말정산</span>" in latest, "최근 호 카드가 예비 호를 고르거나 키워드가 없다")
    expect("<span data-issue-count>100</span>" in once, "호 수가 가장 큰 VOL 이 아니다")
    expect(home == open(ROOT / "index.html", encoding="utf-8").read(), "시험이 진짜 index.html 을 바꿨다")

    def png_size(path):
        with open(path, "rb") as f:
            head = f.read(24)
        return struct.unpack(">II", head[16:24])
    for name, size in (("og_image.png", (1200, 630)), ("favicon.png", (64, 64)), ("apple-touch-icon.png", (180, 180)),
                       ("assets/mascot/avatar-96.png", (96, 96)), ("assets/mascot/avatar-192.png", (192, 192))):
        expect((ROOT / name).exists() and png_size(ROOT / name) == size, f"{name} 이 없거나 {size} 가 아니다(build_site_assets.py)")
    expect((ROOT / "og_image.png").stat().st_size > 40_000, "og_image.png 가 너무 작다 — 한글이 □ 로 깨졌던 옛 그림일 수 있다")
    return f"구독 칸 → {action.rsplit('/', 1)[-1]} · 생성 표시 3곳"


def t_brand_v2():
    """문구·마크 2판(2026-11-01 운영자 '내 돈·일·소비 같은 문구가 촌스럽다', automation/reviews/2026-11-01-copy.md):
    11/01 호부터 메일 바닥·추천 메일이 대표 한 줄(BRAND_LINE — 같은 날 운영자 '직장인보다 2030 마케팅·트렌드·경제 폭넓게'로
    '2030의 아침을 편집합니다'), 프로필 카드·노트 마크가 마스코트 얼굴(미소)이고,
    그 전 호는 예전 그대로(지난 호 다시 빌드가 발행본과 같아야 한다). 사이트·구독 페이지·RSS 에 옛 문구가 남지 않았다."""
    import copy as copy_mod
    import inspect
    from edith import newsletter
    from edith import content as content_mod
    from edith import site as site_mod
    site = load_config()["site_url"].rstrip("/")
    d = content_mod.load(daily_issues(1)[0])
    old = copy_mod.deepcopy(d)
    old["date"] = "2026-10-31"
    new = copy_mod.deepcopy(d)
    new["date"] = newsletter.BRAND_V2_FROM
    a, b = newsletter.render(old, site, 10), newsletter.render(new, site, 10)
    expect("트렌드 한 입" in a and newsletter.BRAND_LINE_V2 not in a, "11/01 전 호의 바닥 문구가 바뀌었다(지난 호는 기록)")
    expect(newsletter.BRAND_LINE_V2 in b and "트렌드 한 입" not in b and newsletter.BRAND_LINE not in b,
           "11/01~11/22 호 메일 바닥이 '2030의 아침을 편집합니다'가 아니다(지난 호는 기록)")
    # 11/23 호부터 '바쁜 아침을 편집합니다'·'꼭 알아야 할'(2026-11-22 운영자 '꼭 2030이 아니더라도 다 포괄적으로' → '바쁜 아침으로')
    v3 = copy_mod.deepcopy(d)
    v3["date"] = newsletter.BRAND_V3_FROM
    c3 = newsletter.render(v3, site, 10)
    expect(newsletter.BRAND_LINE in c3 and newsletter.BRAND_LINE_V2 not in c3 and "2030이 알아야" not in c3,
           f"{newsletter.BRAND_V3_FROM} 호 메일에 '{newsletter.BRAND_LINE}'가 없거나 '2030' 문구가 남았다")
    expect("border-radius:0 0" in b and "border-radius:0 0" not in a, "11/01 호 프로필·노트 마크가 마스코트 얼굴(미소)이 아니다")
    for name in ("index.html", "subscribe.html"):
        page = (ROOT / name).read_text(encoding="utf-8")
        expect("꼭 알아야 할 것만" in page and "2030이 알아야" not in page and "2030의 아침을" not in page.split("-->", 1)[-1]
               and "직장인 버전" not in page and "돈·일·소비에" not in page
               and "트렌드 한 입" not in page and "TREND BRIEF" not in page,
               f"{name} 에 옛 문구가 남았거나 새 대표 문구가 없다")
    expect("트렌드 한 입" not in inspect.getsource(site_mod.write_feeds) and "2030" not in inspect.getsource(site_mod.write_feeds),
           "RSS 제목·설명이 옛 문구다")
    # 11/03 호부터 프로필·노트 마크는 프로필과 같은 그림(2026-11-02 운영자 '메일 로고가 프로필 로고랑 다르다') — 11/02 호까지는 도형 그대로
    img = f'<img src="{site}/{newsletter.MARK_IMG}"'
    last_shape = copy_mod.deepcopy(d)
    last_shape["date"] = "2026-11-02"
    first_img = copy_mod.deepcopy(d)
    first_img["date"] = newsletter.MARK_IMG_FROM
    c, e = newsletter.render(last_shape, site, 10), newsletter.render(first_img, site, 10)
    expect(img not in c and "border-radius:0 0" in c, "11/02 호까지의 마크가 바뀌었다(지난 호는 기록)")
    expect(e.count(img) == 2 and 'width="58" height="58" alt=""' in e and 'width="40" height="40" alt=""' in e,
           f"{newsletter.MARK_IMG_FROM} 호 프로필 카드·노트 마크가 프로필 그림({newsletter.MARK_IMG})이 아니다")
    expect('bgcolor="#FF5233"' in e and "border-radius:0 0" not in e, "그림을 막는 메일에서 볼 주황 동그라미 바탕이 없거나 도형 얼굴이 남았다")
    expect((ROOT / newsletter.MARK_IMG).exists(), f"{newsletter.MARK_IMG} 가 없다(build_site_assets.py)")
    return f"{newsletter.BRAND_V2_FROM} 호부터 · '{newsletter.BRAND_LINE}' · 마크 그림 {newsletter.MARK_IMG_FROM}~"



def t_pick_lane():
    """H PICK 갈래(12/18~): 생활 경제 메인은 경고, 마케팅·AI 메인과 lane_why 붙은 메인은 통과, 12/17 이전은 안 봄."""
    from edith import content as c
    d = {"date": "2026-12-18", "big_issue": {"tag": "연말정산", "title": "올해 연말정산, 자녀 학원비·주말부부 월세 공제 확대"}}
    expect(c.pick_lane_note(d), "생활 경제 H PICK 은 경고")
    expect(not c.pick_lane_note({**d, "date": "2026-12-17"}), "12/17 이전은 안 봄")
    expect(not c.pick_lane_note({**d, "big_issue": {"tag": "AI 커머스", "title": "광고 오던 카톡 채널에서, AI 점원이 주문까지 받는다"}}), "카톡 AI 점원은 통과")
    expect(not c.pick_lane_note({**d, "big_issue": {**d["big_issue"], "lane_why": "연말 소비 패턴이 바뀌어 학원 광고 시즌이 당겨진다"}}), "lane_why 있으면 통과")
    # 10가지 갈래 비율(12/18~) — 마케터 갈래 7개 이상
    pick = {"tag": "AI 커머스", "title": "광고 오던 카톡 채널에서, AI 점원이 주문까지 받는다"}
    lane = [{"tag": "광고", "title": f"광고 소식 {i}"} for i in range(6)]
    econ = [{"tag": "고용", "title": "청년 취업자 14만 6천 명 줄어"}, {"tag": "증시", "title": "코스닥 반등"}, {"tag": "날씨", "title": "눈 온다"}]
    d2 = {"date": "2026-12-18", "big_issue": pick, "items": lane + econ}
    expect(not c.items_lane_note(d2), "7/10 은 통과")
    d3 = {**d2, "items": lane[:5] + econ + [{"tag": "항공", "title": "통합 대한항공 출범"}]}
    expect(c.items_lane_note(d3) and "6/10" in c.items_lane_note(d3)[0], "6/10 은 경고")
    expect(not c.items_lane_note({**d3, "items": d3["items"][:-1] + [{"tag": "항공", "title": "통합 대한항공 출범", "lane_why": "마일리지 통합이 카드 제휴 마케팅을 바꾼다"}]}),
           "lane_why 붙은 꼭지는 갈래로 센다")
    expect(not c.items_lane_note({**d3, "date": "2026-12-17"}), "12/17 이전은 안 봄")
    return "생활 경제 H PICK 경고 · 마케팅·AI 통과 · 10가지 중 마케터 갈래 7개 이상"



def t_rank_and_scoreboard():
    """후보 순위표·점수판(2026-12-17 운영자 '세 가지 진행') — 같은 이야기 묶기, 마케터 소식이 위, 최근 호와 같은 이야기 빼기, 안장 놓친 곳 가르기, 멈춤 단계."""
    import datetime as _dt
    import rank_candidates as rc
    import scoreboard as sb
    now = _dt.datetime(2026, 12, 18, 7, 10, tzinfo=_dt.timezone(_dt.timedelta(hours=9)))
    trends = {"feeds": [
        {"source": "디지털투데이", "title": "카카오톡 친구목록 복원 1년, 광고 매출 성장", "url": "u1", "at": "2026-12-17T20:00:00+09:00"},
        {"source": "블로터", "title": "카카오톡 친구목록 복원 1년…광고 매출은 늘었다", "url": "u2", "at": "2026-12-17T21:00:00+09:00"},
        {"source": "전자신문", "title": "반도체 장비사 공장 증설 착수", "url": "u3", "at": "2026-12-17T21:00:00+09:00"},
        {"source": "이코노믹리뷰", "title": "[인사] 아무개 상무 선임", "url": "u4", "at": "2026-12-17T21:00:00+09:00"},
        {"source": "테크M", "title": "글로벌 협력 강화 라운드테이블 개최", "url": "u5", "at": "2026-12-17T21:00:00+09:00"},
        {"source": "매드타임스", "title": "글로벌 협력 강화 위한 신규 캠페인 공개", "url": "u6", "at": "2026-12-17T21:00:00+09:00"}]}
    groups = rc.cluster(rc.rows_from(trends, None))
    expect(any(len(g) == 2 and {r["url"] for r in g} == {"u1", "u2"} for g in groups), f"같은 이야기(카톡 친구목록) 두 매체를 못 묶는다: {[[r['url'] for r in g] for g in groups]}")
    expect(not any({"u5", "u6"} <= {r["url"] for r in g} for g in groups), "'글로벌·협력·강화' 같은 흔한 말만 겹친 다른 소식을 묶는다")
    expect(not any(r["url"] == "u4" for g in groups for r in g), "[인사] 같은 잡음 제목이 후보에 남는다")
    saved = rc.recent_titles
    try:
        rc.recent_titles = lambda day, days=7: []
        top, allc, _ = rc.rank(trends, None, "2026-12-18", now)
        expect(top[0]["title"].startswith("카카오톡 친구목록") and top[0]["outlets"] == 2, f"마케터 소식(두 매체)이 맨 위가 아니다: {[c['title'] for c in top[:3]]}")
        expect([c["title"] for c in top].index("반도체 장비사 공장 증설 착수") > 0, "반도체·공장 소식이 마케터 소식보다 위다")
        rc.recent_titles = lambda day, days=7: ["카카오톡 친구목록 복원 1년, 광고 매출 성장"]
        top2, _, dropped = rc.rank(trends, None, "2026-12-18", now)
        expect(dropped == 1 and not any("친구목록" in c["title"] for c in top2), "최근 7일 우리 호와 같은 이야기를 빼지 않는다")
    finally:
        rc.recent_titles = saved
    where = dict(rc.where_anjang([{"headline": "소탐대실 막았다...카카오톡 친구목록 복원 1년 '광고 성장'"}, {"headline": "AI 앞세워 짝퉁과의 전쟁…54만건 단속"}],
                                 top, rc.rows_from(trends, None)))
    expect(list(where.values()) == ["상위", "없음"], f"안장 소식을 상위·없음으로 못 가른다: {where}")
    # 점수판 — 7일 모두 초록 두 주면 '주 1회', 하나라도 빨강이면 '매일'
    end = _dt.date(2026, 12, 31)
    rows = {(end - _dt.timedelta(days=i)).isoformat(): {"date": (end - _dt.timedelta(days=i)).isoformat(), "issue": "정규", "lane": "8", "missed_lane": "0"} for i in range(14)}
    expect(sb.stage(rows, end) == "주 1회", "2주 연속 초록인데 '주 1회'가 아니다")
    rows[(end - _dt.timedelta(days=9)).isoformat()]["issue"] = "예비"
    expect(sb.stage(rows, end) == "매일", "그 전 주에 예비 호가 있는데 '주 1회'다")
    rows[(end - _dt.timedelta(days=9)).isoformat()]["issue"] = "정규"
    for i in range(3):   # 주 평균 (8×4 + 2×3)/7 = 5.4
        rows[(end - _dt.timedelta(days=i)).isoformat()]["lane"] = "2"
    expect(sb.stage(rows, end) == "매일" and "✗ 마케터 갈래" in sb.status_lines(rows, end)[0], "갈래 평균 미달을 빨간 줄로 못 본다")
    rb = (AUTOMATION / "RUNBOOK.md").read_text(encoding="utf-8")
    ck = (AUTOMATION / "routines" / "check.md").read_text(encoding="utf-8")
    expect("★ 꼭 지킬 10개" in rb and "rank_candidates.py --save" in rb and "규칙을 늘리지 않는 규칙" in rb, "RUNBOOK 맨 위 '꼭 지킬 10개'·순위표 단계가 없다")
    expect("scoreboard.py update" in ck and "칸에 그 꼴을 한 줄 더한다" not in ck and "규칙으로 막을 수 있는 건 그 자리에서" not in ck,
           "08:20 점검이 점수판을 안 돌리거나, 아직 RUNBOOK 에 규칙을 바로 더하라고 한다")
    return "같은 이야기 묶기·마케터 소식 위·최근 호 빼기·안장 상위/없음 · 점수판 2주 초록=주 1회 · 점검은 규칙을 더하지 않음"

def t_higgsfield_photo_rewind():
    """예비 호는 힉스필드 사진 검사에 막히지 않는다(12/16 사고), 정규 호는 그대로 막힌다."""
    import build_issue as b
    d = {"date": "2026-12-20", "cards": {"cover": {"photo": "x.jpg", "credit": "Wikimedia"}}, "card_issues": []}
    expect(b.higgsfield_photo_problem(d), "정규 호의 실사 표지는 막힌다")
    expect(not b.higgsfield_photo_problem({**d, "rewind": True}), "예비 호는 막지 않는다")
    p18 = {**d, "date": "2026-12-18"}
    expect(b.higgsfield_photo_problem(p18), "12/18(기사 사진 기간)에도 실사 목록 사진은 막힌다")
    art = {**p18, "cards": {"cover": {"photo": "x.jpg", "credit": "사진 = 연합뉴스 기사 사진"}}}
    expect(not b.higgsfield_photo_problem(art), "12/18 기사 사진은 통과")
    expect(b.higgsfield_photo_problem({**art, "date": "2026-12-19"}), "12/19부터는 다시 힉스필드만")
    ai = {**art, "date": "2026-12-19"}
    ai["cards"] = {**ai["cards"], "cover": {**ai["cards"]["cover"], "credit": "이미지 = AI 생성(어사이드)"}}
    ai["card_issues"] = [{**c, "credit": "이미지 = AI 생성(어사이드)"} for c in ai.get("card_issues") or []]
    if "issues" in ai["cards"]:
        ai["cards"]["issues"] = [{**c, "credit": "이미지 = AI 생성(어사이드)"} for c in ai["cards"]["issues"]]
    expect(not b.higgsfield_photo_problem(ai), "12/19~ 어사이드 AI 생성 장면은 통과")
    expect(not b.higgsfield_photo_problem({**art, "date": "2026-12-19", "photo_fallback": "AI 이미지 한도"}), "AI 도구가 막힌 날 이유를 적으면 기사 사진 통과")
    expect(b.higgsfield_photo_problem({**p18, "date": "2026-12-19", "photo_fallback": "AI 이미지 한도"}), "대체 날에도 목록·실사 사진은 막힌다")
    # 12/18 운영자 '사진 해상도 낮고' — 대체 날 무료 사진(Unsplash) 통과, 1080×1440 을 1.1배 넘게 늘려야 하는 작은 사진은 12/19~ 막힘
    st = {**art, "date": "2026-12-19", "photo_fallback": "AI 이미지 한도", "cards": {"cover": {"photo": "x.jpg", "credit": "사진 = Unsplash · 작가"}}}
    expect(not b.higgsfield_photo_problem(st), "대체 날 Unsplash 무료 사진은 통과")
    small = ROOT / "assets/photos/2026-12-18-02.jpg"   # 600×400 기사 썸네일
    if small.exists():
        sm = {**st, "cards": {"cover": {"photo": "assets/photos/2026-12-18-02.jpg", "credit": "사진 = 서울경제 기사 사진"}}}
        expect(any("흐려짐" in x for x in b.higgsfield_photo_problem(sm)), "12/19~ 600×400 사진은 막힌다")
        expect(not b.higgsfield_photo_problem({**sm, "date": "2026-12-18"}), "12/18 호(이미 나감)는 해상도로 막지 않는다")

def t_blank_band():
    """카드 빈 띠 검사(12/17~, 12/12 회고 '저녁 카드 빈 곳'): 위 30% 빈 카드는 경고, 고르게 찬 카드·빈 띠 15% 는 통과."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        return
    from edith.blank import blank_band_notes
    with tempfile.TemporaryDirectory() as tmp:
        def card(name, blank_top):
            im = Image.new("RGB", (1080, 1350), (245, 240, 232))
            dr = ImageDraw.Draw(im)
            for y in range(int(1350 * blank_top), 1350, 40):   # 글줄 대신 짧은 검은 띠
                dr.rectangle([80, y, 1000, y + 22], fill=(20, 20, 20))
            p = Path(tmp) / name
            im.save(p)
            return p
        bad, ok, edge = card("08_bad.jpg", 0.30), card("04_ok.jpg", 0.0), card("04_edge.jpg", 0.15)
        notes = blank_band_notes([bad, ok, edge])
        expect(len(notes) == 1 and notes[0].startswith("08_bad.jpg: 위쪽 3"), f"위 30% 빈 카드만 경고해야 한다: {notes}")
    ev = ROOT / "instagram/2026-12-11-evening/ig/08_edit_h_2026-12-11-evening.jpg"
    if ev.exists():
        expect(blank_band_notes([ev]), "12/11 저녁 8장(위 31% 빈칸)을 경고해야 한다")
    deep = ROOT / "instagram/2026-12-17/ig/04_edit_h_2026-12-17_deep.jpg"
    if deep.exists():
        expect(not blank_band_notes([deep]), "12/17 아침 심층 장(빈 띠 13%)은 통과해야 한다")

def t_higgsfield_budget():
    """힉스필드 EDIT H 몫(2026-11-22 운영자 '친구랑 같이 써서 한 달 1500 만'): 한 달 경계(18일)·합계·넘으면 막음·장부 파일."""
    import importlib
    hb = importlib.import_module("higgsfield_budget")
    D = dt.date
    expect(hb.cycle(D(2026, 11, 22), 18) == (D(2026, 11, 18), D(2026, 12, 18))
           and hb.cycle(D(2026, 12, 17), 18) == (D(2026, 11, 18), D(2026, 12, 18))
           and hb.cycle(D(2026, 12, 18), 18) == (D(2026, 12, 18), D(2027, 1, 18))
           and hb.cycle(D(2027, 1, 5), 18) == (D(2026, 12, 18), D(2027, 1, 18))
           and hb.cycle(D(2027, 3, 1), 31) == (D(2027, 2, 28), D(2027, 3, 31)), "힉스필드 한 달 경계(구독 크레딧 들어오는 날)가 틀린다")
    # 2026-11-27 운영자 '연동된 전체 힉스필드 기준' — 계정 전체 사용 = 이번 달 시작 잔액 − 지금 잔액(EDIT H 장부 합계가 아니다)
    rows = [{"date": "2026-11-17", "start_balance": 2000, "credits": 0}, {"date": "2026-11-20", "credits": 100},
            {"date": "2026-11-27", "start_balance": 3029, "credits": 0}, {"date": "2026-11-28", "start_balance": 9999, "credits": 0},
            {"date": "2026-12-18", "credits": 50}]
    real_extra = hb.cap_extra
    # 2026-12-04 운영자 '50 크레딧만 더 써' → 12/07 '추가로 100 더'(잔액 1,022.58 에서 100 — 606.42) — 그 달만 더하는 한도(cap_extra). 기본 규칙은 더한 몫 없이 본다
    expect(real_extra(D(2026, 11, 18)) == 688.27 and real_extra(D(2026, 12, 18)) == -100 and real_extra(D(2027, 1, 18)) == 0,
           "11/18~ 달만 +688.27, 12/18~ 달은 -100(한도 1,400, 운영자 12/19 '지난달 초과했으니 1400 개만'), 2027-01-18~ 은 다시 1500 이어야 한다(config.higgsfield.cap_extra)")
    hb.cap_extra = lambda start: 0.0
    try:
        ok, s = hb.can_spend(53, 1580.03, D(2026, 11, 30), rows)
    finally:
        hb.cap_extra = real_extra
    ok_x, s_x = hb.can_spend(53, 1580.03, D(2026, 11, 30), rows)
    expect(ok_x and s_x["cap"] == 1500 + 688.27, f"이번 달 더한 몫(cap_extra)이 한도에 안 더해진다: {s_x}")
    hb.cap_extra = lambda start: 0.0
    try:
        ok50 = hb.can_spend(50, 1580.03, D(2026, 11, 30), rows)[0]
    finally:
        hb.cap_extra = real_extra
    expect(not ok and s["used"] == 1448.97 and s["floor"] == 1529 and s["edith"] == 100 and ok50,
           f"계정 전체 1449 쓴 뒤 53 을 더 쓰게 두거나 50 을 막는다(EDIT H 장부 100 만 보면 안 된다): {s}")
    ok2, s2 = hb.can_spend(53, 3000, D(2026, 12, 20), rows)
    expect(not ok2 and s2["used"] is None and s2["edith"] == 50, f"새 달에 시작 잔액 없이 만들게 둔다(먼저 start): {s2}")
    ok3, _ = hb.can_spend(53, 2990, D(2026, 12, 20), rows + [{"date": "2026-12-18", "start_balance": 3000, "credits": 0}])
    expect(ok3, "새 달 시작 잔액을 적은 뒤에도 막는다")
    expect(load_config()["higgsfield"]["monthly_cap"] == 1500, "config.higgsfield.monthly_cap 이 1500 이 아니다(운영자 11/22)")
    led = hb.entries()
    expect(led and all({"date", "credits", "what"} <= set(r) for r in led), "장부 automation/credits/higgsfield.jsonl 이 없거나 칸이 빠졌다")
    rb = (AUTOMATION / "RUNBOOK_REEL.md").read_text(encoding="utf-8")
    expect("higgsfield_budget.py check" in rb and "higgsfield_budget.py add" in rb, "RUNBOOK_REEL 이 만들기 전 검사·쓴 뒤 적기를 말하지 않는다")
    expect('"model": "magi_2"' in rb and hb.REEL == 50, "2026-11-27~ 릴스 영상은 MAGI-2(magi_2 1080p 20초 50 — 웹툰을 안 만들어 그림 몫 없음, 한 편 50) — 운영자 11/26")
    st = hb.state()
    expect("--balance" in rb and "higgsfield_budget.py start" in rb, "RUNBOOK_REEL 이 계정 잔액(--balance)·달 시작 잔액(start)을 말하지 않는다(운영자 11/27)")
    return f"{st['start']}~{st['end']} 시작 잔액 {st['start_balance']} · EDIT H 적은 것 {st['edith']:g}"


def t_reel_cover():
    """릴스 표지(2026-11-21 운영자 '썸네일도 엄청 중요하다'): reel_cover.py 검사·HTML, 게시가 표지가 있으면 cover_url·없으면 0.8초 프레임."""
    import importlib.util
    import inspect
    import tempfile
    spec = importlib.util.spec_from_file_location("reel_cover", ROOT / "automation" / "pilots" / "ai_reel" / "reel_cover.py")
    rc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rc)
    good = {"at": 3.6, "line1": "병원비 영수증", "hl": "버렸어요?"}
    expect(not rc.cover_gaps(good) and rc.cover_gaps(None) and rc.cover_gaps({**good, "hl": ""})
           and rc.cover_gaps({**good, "line1": "청구 안 한 병원비가 무려"}) and rc.cover_gaps({**good, "at": None}),
           "릴스 표지 검사(at·line1·hl 필수, 줄마다 11자 안)가 틀린다")
    page = rc.cover_html({**good, "line2": "<b>"}, "file:///x.png")
    expect("병원비 영수증" in page and 'class="hl">버렸어요?</span>' in page and "&lt;b&gt;" in page and "file:///x.png" in page
           and f"top:{rc.SAFE_TOP + 120}px" in page, "릴스 표지 HTML 이 글자·강조·배경을 넣지 않거나 3:4 안전 구역 밖에 둔다")
    import post_instagram as pi
    with tempfile.TemporaryDirectory() as tmp:
        no = pi.reel_cover_params(tmp, "2026-11-21", "https://x.example")
        (Path(tmp) / pi.REEL_COVER).write_bytes(b"\xff\xd8")
        yes = pi.reel_cover_params(tmp, "2026-11-21", "https://x.example")
    src = inspect.getsource(pi.post_reel)
    expect(no == {"thumb_offset": "800"} and yes == {"cover_url": "https://x.example/instagram/2026-11-21/reel_cover.jpg"}
           and "reel_cover_params(" in src and 'params["thumb_offset"] = "800"' in src and "wait_public([cover" in src,
           "릴스 게시가 표지(reel_cover.jpg)를 cover_url 로 쓰지 않거나, 표지로 실패할 때 0.8초 프레임으로 다시 하지 않는다")


def t_ai_reel():
    """AI 영상 릴스(2026-11-01 운영자 '바로 올려줘 … 스토리에도'): instagram/{키}/reel_ai.mp4 가 있으면 make_reel 로 만들지 않고
    그 영상을 형식 'ai' 로 쓰고, 캡션은 reel_ai_caption.txt, 소리는 영상 안에 있어 출처 댓글이 필요 없다(CC0 취급)."""
    import inspect
    import tempfile
    import post_instagram as pi
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / "reel_caption.txt").write_text("보통 릴스 캡션", encoding="utf-8")
        (folder / "reel_ai_caption.txt").write_text("AI 릴스 캡션", encoding="utf-8")
        (folder / pi.AI_REEL).write_bytes(b"\x00" * 2048)
        out, track = pi.build_reel("2026-11-01", folder, "ffmpeg")
        expect(out == folder / pi.AI_REEL and track["style"] == "ai" and track["credit_in_video"], "reel_ai.mp4 를 쓰지 않는다")
        expect(track["license"].upper() == "CC0", "AI 영상에 음악 출처 댓글이 붙는다")
        expect(pi.reel_caption(folder, track).startswith("AI 릴스 캡션") and pi.AI_NOTE_KEY not in pi.reel_caption(folder, track)
               and pi.reel_caption(folder, {"style": "vertical"}) == "보통 릴스 캡션", "AI 릴스 캡션 파일을 고르지 못한다")
        # 2026-11-22~ 캡션의 AI 줄은 뺀다(운영자) — 표시는 'AI 정보' 라벨, 라벨이 거절된 때만 create_with_ai_label 이 캡션에 붙인다
        class _G:
            def __init__(self):
                self.calls = []

            def call(self, method, path, **kw):
                self.calls.append(kw)
                if kw.get("is_ai_generated"):
                    raise pi.IGError("Invalid parameter is_ai_generated (code 100)")
                return {"id": "c1"}
        g2, info2 = _G(), {}
        pi.create_with_ai_label(g2, "u", {"media_type": "REELS", "caption": "본문"}, info2)
        expect(info2.get("ai_label") is False and pi.AI_NOTE_KEY in g2.calls[-1]["caption"], "AI 라벨이 거절된 날 캡션에 AI 한 줄을 붙이지 않는다")
    src = inspect.getsource(pi.main)
    expect("reel_ai" in src and "story_ai" in src and "post_story_video" in src, "AI 영상 릴스·스토리 게시 단계가 없다")

    class G:  # 라벨 값을 안 받는 계정이면 라벨 없이 다시 만들고 기록한다
        def __init__(self, accept):
            self.accept, self.calls = accept, []

        def call(self, method, path, **params):
            self.calls.append(params)
            if "is_ai_generated" in params and not self.accept:
                raise pi.IGError("400 OAuthException (code 100): Invalid parameter is_ai_generated")
            return {"id": "c1"}
    info = {}
    g = G(True)
    expect(pi.create_with_ai_label(g, "u", {"media_type": "REELS"}, info) == "c1" and info["ai_label"] is True
           and g.calls[0].get("is_ai_generated") == "true", "AI 라벨을 붙여 만들지 않는다")
    info = {}
    g = G(False)
    expect(pi.create_with_ai_label(g, "u", {"media_type": "REELS"}, info) == "c1" and info["ai_label"] is False
           and len(g.calls) == 2 and "is_ai_generated" not in g.calls[1], "라벨을 안 받을 때 라벨 없이 다시 만들지 않는다")
    g = G(False)
    try:   # 스토리는 캡션이 없어 라벨이 필수 — 못 붙이면 올리지 않는다
        pi.post_story_video(g, "u", "https://x/v.mp4", False, {})
        expect(False, "AI 라벨 없는 스토리 영상을 올린다")
    except pi.IGError:
        expect(len(g.calls) == 1, "라벨을 거절당한 뒤 라벨 없는 스토리 컨테이너를 만든다")
    expect("want_reel" in src.split("AI_REEL")[1][:400], "AI 릴스가 릴스 게시 설정(reel=false)을 무시한다")
    expect("AI_REEL" in inspect.getsource(pi.prune), "오래된 AI 릴스 영상을 정리하지 않는다")
    # 'H 극장' 만화 캐러셀: 08:30 캐러셀 실행(only=carousel)에선 안 올리고, 라벨·AI 한 줄·정리 대상
    expect("post_comic" in src and "COMIC_DIR" in inspect.getsource(pi.prune), "만화 캐러셀 게시·정리 단계가 없다")
    expect('args.only != "carousel"' in src.split("H 극장 만화")[0][-600:], "만화 캐러셀이 08:30 캐러셀 실행에서 올라갈 수 있다")
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / pi.COMIC_DIR).mkdir()
        for i in (1, 2, 3):
            (folder / pi.COMIC_DIR / f"c{i}.jpg").write_bytes(b"x")
        (folder / "comic_caption.txt").write_text("만화 캡션", encoding="utf-8")
        g = G(True)
        saved_wp, saved_wr, saved_pub = pi.wait_public, getattr(G, "wait_ready", None), pi.publish
        pi.wait_public = lambda urls, **k: None
        G.wait_ready = lambda self, cid, what, timeout=600: None
        pi.publish = lambda g_, uid, cid, what, tries=6: "m1"
        try:
            mid, info = pi.post_comic(g, "u", "2026-11-01", folder, "https://x", False)
        finally:
            pi.wait_public, pi.publish = saved_wp, saved_pub
        parent = g.calls[-1]
        expect(mid == "m1" and info.get("ai_label") is True and parent.get("is_ai_generated") == "true"
               and pi.AI_NOTE_KEY not in parent.get("caption", "") and parent.get("media_type") == "CAROUSEL", "만화 캐러셀에 AI 라벨이 없거나 캡션에 AI 줄이 남았다(11/22~ 라벨만)")

    # 메인 2~5번 AI 영상(운영자 앱 제작, 11/01~) — instagram/{키}/extra/N/ 를 AI 라벨 릴스로, 검수한 캡션 없으면 안 올림
    expect("--extra" in inspect.getsource(pi.main) and "EXTRA_DIR" in inspect.getsource(pi.prune), "메인 2~5번 AI 영상 게시·정리 단계가 없다")
    wf = (ROOT / ".github" / "workflows" / "post-instagram.yml").read_text(encoding="utf-8")
    expect("IN_EXTRA" in wf and "--extra $IN_EXTRA" in wf, "post-instagram.yml 에 extra 입력이 없다")
    xsrc = inspect.getsource(pi.main).split("if args.extra:", 1)[-1].split("post_extra(", 1)[0]
    expect('cfg.get("reel", True)' in xsrc and 'cfg.get("weekly_reel", True)' in xsrc,
           "메인 AI 릴스가 릴스 게시 설정(config.instagram.reel·weekly_reel)을 보지 않는다(11/01 Codex)")
    with tempfile.TemporaryDirectory() as tmp:
        saved = pi.INSTAGRAM_DIR, pi.publish_video, pi.wait_public, pi.publish
        pi.INSTAGRAM_DIR = Path(tmp)
        xdir = Path(tmp) / "2026-11-01" / pi.EXTRA_DIR / "3"
        xdir.mkdir(parents=True)
        (xdir / pi.AI_REEL).write_bytes(b"x")
        pi.publish_video = lambda out, key: None
        pi.wait_public = lambda urls, **k: None
        pi.publish = lambda g_, uid, cid, what, tries=6: "x3"
        G.wait_ready = lambda self, cid, what, timeout=600: None
        try:
            g = G(True)
            no_cap = None
            try:
                pi.post_extra(g, "u", "2026-11-01", 3, {}, False, "ffmpeg", "https://x")
            except pi.IGError as e:
                no_cap = str(e)
            (xdir / "reel_ai_caption.txt").write_text("메인 3번 캡션 #EDITH", encoding="utf-8")
            mid, info = pi.post_extra(g, "u", "2026-11-01", 3, {}, False, "ffmpeg", "https://x")
        finally:
            pi.INSTAGRAM_DIR, pi.publish_video, pi.wait_public, pi.publish = saved
        reel = g.calls[-1]
        expect(no_cap and "reel_ai_caption" in no_cap, "검수한 캡션 없이 메인 AI 릴스를 올리려 했다")
        expect(mid == "x3" and reel.get("is_ai_generated") == "true" and reel.get("media_type") == "REELS"
               and reel.get("video_url", "").endswith("/instagram/2026-11-01/extra/3/reel_ai.mp4")
               and "메인 3번 캡션" in reel.get("caption", ""),
               f"메인 AI 릴스 게시 값이 틀린다: {reel}")

    # 게시 전 숫자 검수 — 큰 금액은 한 덩어리로 대조한다(11/01 Codex: '1조6000억원'이 '1조5000억원과 6000억원'에서 통과하면 안 된다)
    sys.path.insert(0, str(ROOT / "automation" / "pilots" / "ai_reel"))
    import qa
    expect(qa.check_numbers([("t", "1조6000억원")], "1조5000억원과 6000억원"), "쪼갠 금액 조각으로 '1조6000억원'이 통과했다")
    # 띄어 쓴 단위는 낱말 끝이거나 조사가 붙을 때만(11/12 '첫 5조 초저가가' → '5조초' 오탐). 붙여 쓴 단위·'여' 뒤 단위·조사 붙은 단위는 그대로 읽는다
    expect(qa.numbers("매출 첫 5조 초저가가 끌었다 · 2030 채무조정 · 3억 대출 · 8·13 대책") == ["5조", "2030", "3억", "13"],
           f"띄어 쓴 뒤 다른 낱말의 첫 글자를 단위로 읽는다: {qa.numbers('매출 첫 5조 초저가가 끌었다 · 2030 채무조정 · 3억 대출 · 8·13 대책')}")
    expect(qa.numbers("5조원 · 100여 개 유출 · 166억 달러였어요 · 12 개까지 · 3만 명이 · 5조 원") == ["5조원", "100개", "166억달러", "12개", "3만명", "5조원"],
           f"띄어 쓴 단위·조사 붙은 단위를 읽지 못한다: {qa.numbers('5조원 · 100여 개 유출 · 166억 달러였어요 · 12 개까지 · 3만 명이 · 5조 원')}")
    expect(not qa.check_numbers([("말풍선", "이마트 분기 매출 첫 5조 초저가가 끌었다")], "분기 매출이 처음 5조원을 넘었어요"),
           "'첫 5조 초저가'가 content 의 5조원과 맞지 않는다고 막힌다")
    # 조사 '과·와'가 붙은 띄어 쓴 단위도 단위다 — 빼면 '12 개와'가 단위 없는 12 로 읽혀 content '12명'과 맞아 버린다(Codex 리뷰). '초과'는 한 낱말,
    # '7.67만 호가 정해졌대요'(10/30 호)의 '호가'는 단위 + 조사
    expect(qa.numbers("12 개와 13 개 · 3만 명과 · 5조 초과 · 7.67만 호가 정해졌대요") == ["12개", "13개", "3만명", "5조", "7.67만호"],
           f"조사가 붙은 단위나 '초과'를 잘못 읽는다: {qa.numbers('12 개와 13 개 · 3만 명과 · 5조 초과 · 7.67만 호가 정해졌대요')}")
    expect(qa.check_numbers([("t", "12 개와 13 개")], "12명과 13개") and not qa.check_numbers([("t", "12 개와 13 개")], "12개와 13개"),
           "띄어 쓴 단위 뒤에 조사가 붙으면 단위가 달라도 통과한다")
    expect(qa.check_numbers([("t", "1조7000억원")], "1조6000억원") and qa.check_numbers([("t", "12거래일")], "11거래일, 12.64"),
           "content 에 없는 숫자가 통과했다")
    expect(not qa.check_numbers([("t", "1조6000억원 넘게 · 3.48% · 장중 5599 · 3만 명")], "1조 6000억원 순매도 3.48% 5599.42 3만 명"),
           "content 에 있는 숫자를 막았다")
    # 같은 틀 반복 금지(2026-11-02~) — 11/01 운영자 "패턴이 똑같네? 헉으로 시작하고 멘트가 비슷하다"
    with tempfile.TemporaryDirectory() as tmp:
        def ep_at(day, name, word, hook, kick, bye):
            d = Path(tmp) / day; d.mkdir(exist_ok=True)
            e = {"date": day, "hook": hook, "voices": [{"text": f"{word} 시작 대사"}, {"text": bye}],
                 "captions": [{"html": f'<div class="kick">{kick}</div><div class="main">x</div>'}]}
            (d / name).write_text(json.dumps(e, ensure_ascii=False), encoding="utf-8")
            return d / name, e
        ep_at("2026-11-01", "episode.json", "헉…", None, "그래서 나는?", "내일 아침 여덟 시 반에 또 만나요!")
        ep_at("2026-11-02", "episode.json", "28.58%.", "숫자 먼저", "오늘 할 일", "팔로우하면 내일 아침에도 알려 줄게!")
        same = qa.pattern_repeats(*ep_at("2026-11-02", "extra2.json", "헉…", "숫자 먼저", "오늘 할 일", "팔로우하면 내일 아침에도 알려 줄게!"))
        fresh = qa.pattern_repeats(*ep_at("2026-11-02", "extra3.json", "버스가", "질문", "기억할 것", "저장해 두고, 필요할 때 꺼내 봐!"))
        old = qa.pattern_repeats(*ep_at("2026-11-01", "extra2.json", "헉…", None, "그래서 나는?", "내일 아침 여덟 시 반에 또 만나요!"))
    expect(len(same) == 4 and any("첫 마디 '헉'" in f for f in same) and any("훅 종류" in f for f in same)
           and any("머리말" in f for f in same) and any("끝인사" in f for f in same), f"같은 틀 반복을 못 잡았다: {same}")
    expect(fresh == [] and old == [], f"다른 틀·11/01 기록을 막았다: {fresh} {old}")
    # 기사·출처 맞춤(2026-11-02~) — 11/01 운영자 "기사 및 소스에 맞춰서 진행해 달라", Codex: 그 이슈의 sources 안에서만
    content_src = {"big_issue": {"tag": "BYD", "sources": [{"name": "서울경제"}, {"name": "TV조선"}]},
                   "items": [{"tag": "반도체 급락", "sources": [{"name": "전자신문"}, {"name": "헤럴드경제"}]},
                             {"tag": "샘 올트먼", "sources": [{"name": "서울경제"}, {"name": "MBC"}]}]}
    ok_ep = {"date": "2026-11-02", "item": "반도체 급락", "sources": ["전자신문", "헤럴드경제"],
             "end_card": {"note": "숫자는 기사 2곳 이상에서 확인했어요<br>(전자신문·헤럴드경제 보도 기준)"}}
    ok_cap = "본문\n출처: 전자신문·헤럴드경제(10.31)\n숫자는 기사 2곳 이상에서 확인했어요."
    wrong = {**ok_ep, "sources": ["서울경제", "MBC"], "end_card": {"note": "(서울경제·MBC 보도 기준)"}}
    expect(qa.source_gaps(ok_ep, content_src, ok_cap) == [], "출처를 다 적은 릴스를 막았다")
    expect(qa.source_gaps(wrong, content_src, "출처: 서울경제·MBC"), "다른 이슈(올트먼)의 매체를 적은 인텔 릴스가 통과했다")
    expect(qa.source_gaps({**ok_ep, "sources": ["전자신문"]}, content_src, ok_cap), "출처 1곳만 적은 릴스가 통과했다")
    expect(qa.source_gaps({**ok_ep, "item": "없는 이슈"}, content_src, ok_cap), "content 에 없는 이슈를 적은 릴스가 통과했다")
    expect(qa.source_gaps(ok_ep, content_src, "본문만"), "캡션에 출처 줄이 없는데 통과했다")
    expect(qa.source_gaps({**ok_ep, "item": "BYD", "sources": ["서울경제", "TV조선"], "end_card": {"note": "서울경제·TV조선"}},
                          content_src, "출처: 서울경제·TV조선") == [], "H PICK(big_issue) 출처를 막았다")
    expect(qa.source_gaps({"date": "2026-11-01"}, content_src, "") == [], "11/01 기록 회차를 출처 규칙으로 막았다")
    # '오늘 아침 5가지' 브리핑(2026-11-01 운영자 "메인 5개를 20초 한 편에") — 이슈마다 매체 2곳이 캡션 '출처:' 줄 한 칸에
    brief = {"date": "2026-11-02", "items": ["BYD", "반도체 급락", "샘 올트먼"], "end_card": {"note": "숫자는 기사 2곳 이상에서 확인했어요<br>(출처는 캡션에)"}}
    brief_cap = "출처: BYD 서울경제·TV조선 / 인텔 전자신문·헤럴드경제 / 올트먼 서울경제·MBC"
    expect(qa.source_gaps(brief, content_src, brief_cap) == [], "출처를 다 적은 5가지 브리핑을 막았다")
    expect(qa.source_gaps(brief, content_src, "출처: BYD 서울경제·TV조선 / 인텔 전자신문·헤럴드경제"),
           "한 이슈(올트먼)의 출처를 빼먹은 브리핑이 통과했다")
    expect(qa.source_gaps(brief, content_src, "출처: BYD 서울경제·MBC / 인텔 전자신문·헤럴드경제 / 올트먼 TV조선"),
           "출처 매체를 이슈끼리 섞어 적은 브리핑이 통과했다")
    expect(qa.source_gaps({**brief, "end_card": {"note": "숫자는 기사 2곳 이상에서 확인했어요"}}, content_src, brief_cap),
           "끝 화면에 출처 안내가 없는 브리핑이 통과했다")
    expect(qa.source_gaps({**brief, "items": ["BYD", "없는 이슈"]}, content_src, brief_cap), "content 에 없는 이슈를 담은 브리핑이 통과했다")
    # Codex: 두 이슈의 매체 묶음을 통째로 바꿔 적으면(인텔 칸에 올트먼 매체) 막아야 한다 — 칸은 영상 순서대로 이슈와 짝
    expect(qa.source_gaps(brief, content_src, "출처: BYD 서울경제·TV조선 / 인텔 서울경제·MBC / 올트먼 전자신문·헤럴드경제"),
           "두 이슈의 출처 묶음을 바꿔 적은 브리핑이 통과했다")
    expect(qa.source_gaps(brief, content_src, "출처: BYD 서울경제·TV조선 / 인텔 전자신문·헤럴드경제·MBC / 올트먼 서울경제·MBC"),
           "한 칸에 다른 이슈의 매체를 섞은 브리핑이 통과했다")
    expect(qa.source_gaps(brief, content_src, "출처: BYD 서울경제·TV조선 / 인텔 전자신문·헤럴드경제 / 올트먼 서울경제·MBC / 덤 MBC·TV조선"),
           "이슈 수와 칸 수가 다른 브리핑이 통과했다")
    # 11/06 — 이 이슈의 '연합뉴스TV' 칸 속 '연합뉴스'(다른 이슈 매체)는 섞인 게 아니다. 정말 '연합뉴스'를 덧붙이면 막는다
    c_yna = {"big_issue": {"tag": "가", "sources": [{"name": "세계일보", "url": "u1"}, {"name": "연합뉴스TV", "url": "u2"}]},
             "items": [{"tag": "나", "sources": [{"name": "연합뉴스", "url": "u3"}, {"name": "농민신문", "url": "u4"}]}]}
    b_yna = {"date": "2026-11-06", "items": ["가", "나"], "end_card": {"note": "숫자는 기사 2곳 이상에서 확인했어요<br>(출처는 캡션에)"}}
    expect(qa.source_gaps(b_yna, c_yna, "출처: 세계일보·연합뉴스TV / 연합뉴스·농민신문") == []
           and qa.source_gaps(b_yna, c_yna, "출처: 세계일보·연합뉴스TV·연합뉴스 / 연합뉴스·농민신문")
           and qa.source_gaps(b_yna, c_yna, "출처: 세계일보·연합뉴스TV / 연합뉴스TV·농민신문"),   # Codex — 거꾸로 '연합뉴스' 이슈 칸의 '연합뉴스TV'
           "'연합뉴스TV' 칸의 '연합뉴스'를 다른 이슈 매체로 막거나, 정말 덧붙인 '연합뉴스'·'연합뉴스' 이슈 칸의 '연합뉴스TV'를 놓친다")
    # Codex: brief.json 도 같은 틀 반복 검사 대상(전날 브리핑과 같은 첫 마디)
    with tempfile.TemporaryDirectory() as tmp:
        for day, name, word in (("2026-11-02", "brief.json", "오늘"), ("2026-11-03", "brief.json", "오늘")):
            d = Path(tmp) / day
            d.mkdir(exist_ok=True)
            (d / name).write_text(json.dumps({"date": day, "hook": "숫자 먼저", "voices": [{"text": f"{word} 아침 다섯 가지"}, {"text": "끝"}],
                                              "captions": [{"html": '<div class="kick">x</div>'}]}, ensure_ascii=False), encoding="utf-8")
        again = qa.pattern_repeats(Path(tmp) / "2026-11-03" / "brief.json", json.loads((Path(tmp) / "2026-11-03" / "brief.json").read_text(encoding="utf-8")))
    expect(any("첫 마디 '오늘'" in f for f in again), f"전날 brief.json 과 같은 첫 마디를 못 잡았다: {again}")
    screen_ok, spoken_ok = qa.brief_series(brief)
    expect(qa.check_numbers([("t", "오늘 아침 3가지")], "숫자 없음", allow=screen_ok) == []
           and qa.check_numbers([("t", "오늘 아침 4가지")], "숫자 없음", allow=screen_ok)
           and qa.check_spoken([(3.0, "가지", "")], "오늘 아침 세 가지", allow=spoken_ok)[1] == [],
           "브리핑 개수 표현('3가지')을 content 숫자로 막았거나, 다른 개수를 통과시켰다")
    # 검은 화면·어둡게 번쩍이는 프레임(11/01 운영자 "영상 중간중간에 검은색으로 끊기는 것 같다") — 끝 화면 페이드 인이 2프레임 검게 튀었다
    expect(qa.parse_blackdetect("[blackdetect @ 0x1] black_start:14.6333 black_end:14.7 black_duration:0.0666667") == [(14.6333, 14.7)],
           "blackdetect 출력을 못 읽는다")
    ts30 = [i / 30 for i in range(60)]
    old_fade = [110.0] * 30 + [16.0, 40.7] + [230.0] * 28     # 본편 → 검게 튄 2프레임 → 끝 화면(옛 페이드 인)
    crossfade = [110.0] * 30 + [150.0, 190.0] + [230.0] * 28  # 겹쳐 넘기기
    night_cut = [110.0] * 30 + [20.0] * 30                    # 밤 장면으로 바뀌는 컷은 번쩍임이 아니다
    expect([h[0] for h in qa.flash_frames(ts30, old_fade)] == [1.0, 1.033], "끝 화면 앞 검은 2프레임을 못 잡는다")
    expect(qa.flash_frames(ts30, crossfade) == [] and qa.flash_frames(ts30, night_cut) == [], "겹쳐 넘기기·밤 장면 컷을 번쩍임으로 잡았다")
    # 꽉 찬 화면(11/01 운영자 'H PICK 처럼 꽉 차게') — 위아래 흐린 띠(가로 띠 영상)는 막고, 얕은 초점으로 바닥이 흐린 장면 몇 개는 통과
    expect(qa.letterboxed([0.11] * 30 + [0.4] * 5) and not qa.letterboxed([0.35] * 20 + [0.12] * 10) and not qa.letterboxed([]),
           "흐린 위아래 띠(가로 띠 영상) 판정이 틀린다")
    # 멈춘 듯한 구간(11/02 운영자 '영상 중간에 끊기는 부분 없는지') — 1초 넘게 거의 안 움직이면 막고 0.8초는 통과, 천천히 다가가기(push)로 푼다
    still = [(round(i * 0.2, 1), 3.0) for i in range(10)] + [(round(2.0 + i * 0.2, 1), 0.2) for i in range(5)] + [(3.0, 25.0)]
    short = [(round(i * 0.2, 1), 3.0) for i in range(10)] + [(round(2.0 + i * 0.2, 1), 0.2) for i in range(4)] + [(2.8, 25.0)]
    expect(qa.stalls(still) == [(2.0, 3.0)] and qa.stalls(short) == [] and qa.stalls([(0.0, 0.1)] * 1) == [],
           "멈춘 듯한 구간(1초 이상) 판정이 틀린다")
    expect("stalls(motion_windows(video" in inspect.getsource(qa.main), "검수가 멈춘 듯한 구간을 보지 않는다")
    import episode as ep_mod
    pf = ep_mod.push_filter({"push": [[12.75, 13.96]]}, 24)
    expect("zoompan=" in pf and "between(it\\,12.75\\,13.96)" in pf and "fps=24" in pf and ep_mod.push_filter({}, 24) == "",
           "push(천천히 다가가기) 필터가 틀린다")
    # 립싱크 영상 소리(11/18~) — 11/17 릴스: reference_audio 로 만든 영상 소리(목소리 트랙)를 0.4 로 섞어 우리 녹음과 두 목소리가 겹쳤다
    # ('모건스탠비가 본 포스피' 87.5%·'커닝 게이싯물' 92% 가 완성본 85% 기준을 통과 — 운영자 11/18 '음성에 문제'). 대사 동안 영상 소리는 0, 완성본도 95%.
    lip = {"seedance": {"reference_audio": "https://x/voice.mp3"}, "sfx": [[0, 14.0, 0.4], [14.0, 999, 0.3]]}
    e_lip, e_old = ep_mod.sfx_expr(lip, [(3.9, 7.0)]), ep_mod.sfx_expr({"sfx": lip["sfx"]}, [(3.9, 7.0)])
    expect(ep_mod.lipsync_on(lip) and not ep_mod.lipsync_on({"seedance": {"model": "x"}})
           and "between(t,3.75,7.25),0,if" in e_lip and "),0,if" not in e_old and "between(t,0,14.0),0.4" in e_old
           and "sfx_expr(ep, voice_spans(" in inspect.getsource(ep_mod.compose) and qa.MIX_MIN >= 0.95,
           "립싱크 영상(reference_audio)의 소리를 대사 동안 끄지 않거나, 완성본 받아쓰기 기준이 95% 아래다(11/17 겹친 목소리)")
    expect(ep_mod.out_rate({"date": "2026-11-02"}, "없는파일.mp4") == 30 and ep_mod.out_rate({"date": "2026-11-03"}, "없는파일.mp4") == 30,
           "11/02 까지 설정의 fps 가 30 이 아니거나, 원본을 못 읽을 때 30 으로 돌아가지 않는다")
    # 대사 속 긴 쉼·소리 구멍(11/07~) — 11/06 운영자 "릴스 보니까 중간에 목소리 끊기는 것 같은데": 코인 줄 '코인 세금,' 뒤 0.54초 쉼이
    # 영상 한가운데(11.35초)에서 말소리보다 19dB 꺼졌다. 0.25초 넘는 쉼은 0.2초로 줄이고, 완성본에서 0.25초 넘게 12dB 꺼지면 막는다.
    speech, gap = [-12.0] * 50, [-80.0] * 54
    expect(ep_mod.pause_cuts(speech + gap + speech) == [(0.6, 0.94)]
           and ep_mod.pause_cuts(speech + [-80.0] * 20 + speech) == []
           and ep_mod.pause_cuts([-80.0] * 30 + speech + [-80.0] * 30) == [],
           "대사 속 쉼 줄이기가 틀린다 — 0.54초 쉼은 0.2초만 남기고, 0.2초 쉼·앞뒤 무음은 그대로 둬야 한다")
    expect(not ep_mod.pause_cap_on({"date": "2026-11-06"}) and ep_mod.pause_cap_on({"date": "2026-11-07"})
           and ep_mod.pause_cap_on({"date": "2026-11-06", "pause_cap": True}) and not ep_mod.pause_cap_on({"date": "2026-11-08", "pause_cap": False})
           and "cap_pauses(" in inspect.getsource(ep_mod.compose)
           and "pause_cap_on(ep)" in inspect.getsource(qa.voice_spans) and "cap_pauses(" in inspect.getsource(qa.voice_spans),
           "쉼 줄이기가 11/07 회차부터 렌더(episode.compose)와 검수 목소리 구간(qa.voice_spans)에 함께 걸리지 않는다")
    hole_db = [-12.0] * 20 + [-32.0] * 8 + [-12.0] * 32          # 3초 줄의 1.0~1.4초가 20dB 꺼짐
    expect(qa.hole_runs(hole_db, [(0.0, 3.0)]) == [(1.0, 0.4, 20.0)]
           and qa.hole_runs([-12.0] * 20 + [-32.0] * 4 + [-12.0] * 36, [(0.0, 3.0)]) == []
           and qa.hole_runs([-12.0] * 20 + [-20.0] * 8 + [-12.0] * 32, [(0.0, 3.0)]) == []
           and qa.hole_runs(hole_db, [(1.5, 3.0)]) == []
           and "voice_holes(video, spans)" in inspect.getsource(qa.main),
           "대사 도중 소리 구멍 검사가 틀린다 — 0.4초 20dB 구멍은 막고, 0.2초·8dB·그 줄 밖은 지나가야 한다")
    two = {"captions": [{"start": 0, "end": 3.15, "html": "<div class='main'>나스닥 폭락</div>"},
                        {"start": 3.15, "end": 6.2, "html": "<div class='main'>버거 돌파</div>"}],
           "voices": [{"text": "나스닥 폭락입니다"}, {"text": "버거 돌파래요"}]}
    over = [(0.1, 3.2), (3.1, 6.0)]
    expect(any("겹친다" in f for f in qa.sync_gaps({**two, "date": "2026-11-07"}, over))
           and not qa.sync_gaps({**two, "date": "2026-11-07"}, [(0.1, 3.05), (3.15, 6.0)])
           and not any("겹친다" in f for f in qa.sync_gaps({**two, "date": "2026-11-06"}, over)),
           "앞 줄 목소리가 다음 줄과 겹치는 것을 11/07 회차부터 막지 않는다")
    import importlib.util
    if shutil.which("ffmpeg") and importlib.util.find_spec("numpy"):   # 렌더하는 세션에만 있다(CI 는 건너뛴다)
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "gap.wav"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=f=440:d=0.5", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=mono:d=0.54",
                            "-f", "lavfi", "-i", "sine=f=440:d=0.5", "-filter_complex", "[0:a][1:a][2:a]concat=n=3:v=0:a=1", "-ar", "48000", str(src)],
                           check=True)
            dst, cut = ep_mod.cap_pauses(src, Path(tmp) / "cap.wav")
            dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(dst)],
                                       capture_output=True, text=True).stdout)
        expect(0.3 <= cut <= 0.38 and 1.15 <= dur <= 1.25, f"쉼 줄이기 파일이 틀린다 — 0.54초 쉼을 {cut}초 줄여 {dur:.2f}초(1.2초 안팎이어야)")
    ep_src = (ROOT / "automation" / "pilots" / "ai_reel" / "episode.py").read_text(encoding="utf-8")
    expect("xfade=" in ep_src and "fade=t=in:st=0:d=0.25[ve]" not in ep_src, "끝 화면을 검은색에서 밝아지게 넣는다(검은 2프레임) — 겹쳐 넘겨야 한다")
    expect("black_frames(video)" in inspect.getsource(qa.main) and "dark_flashes(video)" in inspect.getsource(qa.main), "검수가 검은 화면을 보지 않는다")
    # 어림 '여'(3만5000여 명·50여 명) — 대사·받아쓰기·화면 모두 단위까지 읽는다(11/01 서울마라톤·올트먼 편: 대사 숫자가 검사에서 빠졌다)
    approx = "3만5000여 명이 참가, 사장단 50여 명과"
    expect(qa.spoken_numbers("삼만 오천여 명이 달립니다") == [(35000.0, "명", "")] and qa.spoken_numbers("35,000여 명") == [(35000.0, "명", "")]
           and qa.spoken_numbers("오십여 명을") == [(50.0, "명", "")] and qa.spoken_numbers("이 여자") == [], "어림 '여'가 붙은 숫자를 못 읽는다")
    # 자막 한 장은 2초 이상(11/03 운영자 "1번 주제 문구가 2번 확확 바뀐다" — 11/04 부터)
    def _caps(day, spans):
        return {"date": day, "captions": [{"start": s, "end": e, "html": f'<div class="main">자막 {k}</div>'} for k, (s, e) in enumerate(spans)]}
    expect(len(qa.short_captions(_caps("2026-11-04", [(0, 1.3), (1.3, 3.0), (3.0, 7.0)]))) == 2
           and not qa.short_captions(_caps("2026-11-04", [(0, 3.2), (3.2, 7.0), (7.0, 9.0)]))
           and not qa.short_captions(_caps("2026-11-03", [(0, 1.3), (1.3, 3.0)]))
           and "short_captions(ep)" in inspect.getsource(qa.main),
           "2초도 안 떠 있는 자막을 검수가 막지 않는다(11/04~)")
    # 싱크·발음(11/04~) — 11/03 운영자 "자막이나 목소리 입힐 때 싱크 맞추고 발음도 똑바로"
    expect([qa.read_ko(x) for x in ("63억 달러", "1만원", "93.7%", "10월 수출", "G마켓", "Z세대", "T+1", "2만개", "[excited] 1억")]
           == ["육십삼억달러", "만원", "구십삼점칠퍼센트", "시월수출", "지마켓", "제트세대", "티플러스일", "이만개", "일억"],
           "받아쓴 숫자·영문을 소리 나는 대로 읽지 못한다")
    expect(qa.heard_ratio("바이낸스, 약 육십삼억 달러가 털렸습니다!", "바이낸스 약 63억 달러가 털렸습니다") == 1.0
           and qa.heard_ratio("일본 제트 세대, 대화에 한국어를 섞어요!", "일본 제2세대 대화에 한국어를 섞어요.") < qa.STEM_MIN
           and qa.heard_ratio("메타 광고 매출, 이십육 퍼센트 뛰었대요!", "메타 광고 매출 26% 띄었대요.") < qa.STEM_MIN
           and qa.heard_ratio("팔로우하면 내일 아침에도 알려 줄게요!", "팔로우 하면 매일 아침에도 알려줄게요") < qa.STEM_MIN
           and qa.heard_ratio("지마켓 유출 고객", "지마켓 유출 고객 바이낸스", recall=True) == 1.0,
           "11/02·11/03 잘못 들린 줄('제2세대'·'띄었대요'·'매일')을 받아쓰기 비교가 못 잡거나, 맞게 들린 줄을 막는다")
    # 11/21 운영자 "목소리가 너무 늘어지는 것 같다?" — 11/22~ 줄마다 말 빠르기 5.5음절/초 이상(쉼을 줄이고 tempo 를 건 길이로 잰다).
    v_ok = {"text": "수험표 있으면 버거가 공짜래요!", "tts": "<strong>수험표</strong> 있으면 버거가 공짜래요!"}
    rg_ok, rg_slow, rg_long = (qa.rate_gaps([v_ok], [(0.0, 2.2)]), qa.rate_gaps([v_ok], [(0.0, 2.64)]),
                               qa.rate_gaps([{**v_ok, "tempo": 1.2}], [(0.0, 3.4)]))
    expect(qa.syllables(v_ok["tts"]) == 13 and abs(qa.speech_rate(v_ok, (5.0, 7.6)) - 5.0) < 0.01
           and not rg_ok and len(rg_slow) == 1 and "tempo 를 1.20" in rg_slow[0] and "대사를 줄여" in rg_long[0]
           and qa.RATE_RULE_FROM == "2026-11-22",
           f"말 빠르기 검사(11/22~)가 늘어진 줄을 못 잡거나 고칠 tempo 를 틀리게 낸다: {rg_ok} {rg_slow} {rg_long}")
    # 11/19 — 완성본 받아쓰기는 줄마다 그 구간만 잘라 따로 듣는다. 11/18 릴스는 완성본 전체를 한 번 받아 적고 낱말 시각으로 줄을 나눠
    # 시각이 0.3~1초 일찍 찍힌 줄 첫 낱말이 빠져 바른 줄 4개가 75~80% 로 막혔다. 받침 넘기기('연체율 일 년' = '연체유일 1년')는 같은 소리로 본다.
    expect(qa.mix_windows([(0.1, 3.0), (5.0, 8.4)], total=8.6) == [(0.0, 3.5), (4.7, 8.6)]
           and qa.liaison("연체율일년") == "연체유릴년" and qa.liaison("않아요") == "아나요" and qa.liaison("강아지") == "강아지"
           and qa.heard_ratio("은행 연체율, 일 년 전보다 모두 올랐대요!", "은행 연체유일 1년 전보다 모두 올랐대요.", recall=True) == 1.0
           and qa.heard_ratio("직장인 셋 중 둘, 에이아이로 일한대요!", "직장인 셋 중 둘, 어? AI로 일한대요.", recall=True) == 1.0
           and qa.heard_ratio("은행 연체율, 일 년 전보다 모두 올랐대요!", "운행 연체요일 1년 전보다 모두 올랐대요.", recall=True) < qa.MIX_MIN
           and qa.heard_ratio("모건스탠리가 본 코스피", "모건스탠비가 본 포스피", recall=True) < qa.MIX_MIN,
           "완성본 받아쓰기 비교 — 잘라 들을 구간(앞 0.3초·뒤 0.5초)·받침 넘기기가 틀리거나, 11/17·11/18 잘못 들린 줄('모건스탠비'·'운행')이 통과한다")
    asked = []

    def fake_hear(a, b):
        asked.append((a, b))
        return {0.25: "엔비디아 매출이 1년 새 103% 뛰었습니다", 4.7: "직장인 셋 중 둘 AI로 일한대요 은행"}.get(a, "보내 주세요")
    mep = {"voices": [{"text": "엔비디아 매출이 1년 새 103% 뛰었습니다!", "tts": "엔비디아 매출이 일 년 새 백삼 퍼센트 뛰었습니다!"},
                      {"text": "직장인 셋 중 둘, AI로 일한대요!", "tts": "직장인 셋 중 둘, 에이아이로 일한대요!"},
                      {"text": "필요한 친구에게 보내 주세요!"}]}
    mn, mf = qa.mix_heard(mep, [(0.55, 3.68), (5.0, 8.41), (18.1, 20.16)], fake_hear, total=20.4)
    expect(asked == [(0.25, 4.18), (4.7, 8.91), (17.8, 20.4)] and len(mn) == 2 and len(mf) == 1 and mf[0].startswith("대사 3")
           and "clip_hearer(video, model)" in inspect.getsource(qa.main) and "word_timestamps" not in inspect.getsource(qa.main),
           "완성본 받아쓰기가 줄마다 잘라 듣지 않거나(전체 받아쓰기 낱말 시각은 립싱크 영상에서 0.3~1초 어긋난다), 못 들린 줄을 통과시킨다")
    tts_ep = lambda day, *vs: {"date": day, "voices": [dict(v) for v in vs]}   # noqa: E731
    expect(not qa.tts_gaps(tts_ep("2026-11-04", {"text": "바이낸스, 약 63억 달러!", "tts": "[excited] 바이낸스, 약 육십삼억 달러!"},
                                  {"text": "주식 판 돈, 하루 일찍 받게 돼요!"}))
           and qa.tts_gaps(tts_ep("2026-11-04", {"text": "메타 광고 매출, 26% 뛰었대요!"}))
           and qa.tts_gaps(tts_ep("2026-11-04", {"text": "G마켓 만 원", "tts": "G마켓 만 원"}))
           and qa.tts_gaps(tts_ep("2026-11-04", {"text": "약 63억 달러!", "tts": "약 육십사억 달러!"}))
           and qa.tts_gaps(tts_ep("2026-11-04", {"text": "시월 수출", "tts": "시월 수출 — 받아쓰기가 '10월'로 적어"}))
           and not qa.tts_gaps(tts_ep("2026-11-03", {"text": "메타 광고 매출, 26% 뛰었대요!"})),
           "녹음 원고 검사(숫자·영문은 tts 한글 읽기로·숫자 같게·메모 금지, 11/04~)가 틀린다")
    # 11/03 Codex — ① tts '시월·유월'을 월 숫자로 ② tts 가 대사와 다른 말이면 막기 ③ 받아쓰기 '2곳'은 원고 '두 곳'과 같다
    expect(not qa.tts_gaps(tts_ep("2026-11-04", {"text": "6월 수출이 늘었어요.", "tts": "유월 수출이 늘었어요."},
                                  {"text": "10월 수출, 93.7% 늘었대요.", "tts": "시월 수출, 구십삼 점 칠 퍼센트 늘었대요."},
                                  {"text": "숫자는 기사 2곳 이상에서 확인해요!", "tts": "숫자는 기사 두 곳 이상에서 확인해요!"},
                                  {"text": "2030이 알아야 할 것만", "tts": "이공삼공이 알아야 할 것만"},
                                  {"text": "T+1 결제, 2028년부터!", "tts": "티 플러스 원 결제, 이천이십팔 년부터!"},
                                  {"text": "스타벅스 굿즈, 12일까지 9잔이면 돼요!", "tts": "스타벅스 굿즈, 십이 일까지 아홉 잔이면 돼요!"}))   # 11/06 '9잔' = '아홉 잔'
           and qa.tts_gaps(tts_ep("2026-11-04", {"text": "자이 사는 분, 비밀번호부터 바꾸세요.", "tts": "팔로우하면 내일 아침에도 알려 줄게요!"}))
           and qa.tts_gaps(tts_ep("2026-11-04", {"text": "6월 수출", "tts": "칠월 수출"}))
           and qa.heard_ratio("숫자는 기사 두 곳 이상에서 확인해요!", "숫자는 기사 2곳 이상에서 확인해요!") == 1.0
           and qa.heard_ratio("매일 아침 여덟 시 반!", "매일 아침 8시 반!") == 1.0,
           "tts 의 '시월·유월'·고유어 수사('두 곳')·한 자씩 읽기('이공삼공')를 숫자로 못 맞추거나, 대사와 다른 말을 녹음한 tts 가 통과한다")
    expect(qa.spoken_numbers("이 잔 주세요") == [] and qa.spoken_numbers("커피 3잔") == [(3.0, "잔", "")],
           "'잔' 읽기가 틀린다 — 숫자 뒤 '9잔'은 9 잔, '이 잔'(this cup)은 숫자가 아니다")
    expect(qa.spoken_numbers("기름값, 이번 주는 0.3원만 내렸어요") == [(0.3, "원", "")]
           and qa.spoken_numbers("이달 말 사건") == [] and qa.spoken_numbers("이 번 더") == [(2.0, "번", "")]
           and qa.spoken_numbers("2번 출구") == [(2.0, "번", "")],
           "'이번'·'이달'·'사건'을 숫자로 읽는다(11/08 '이번 주'가 '2번'으로 막혔다) — 띄어 쓴 '이 번'·'2번'은 숫자")
    b03 = json.loads((ROOT / "automation" / "pilots" / "ai_reel" / "2026-11-03" / "brief.json").read_text(encoding="utf-8"))
    spans03 = [(0.10, 2.69), (3.12, 6.87), (7.06, 10.01), (10.20, 13.41), (14.08, 17.35), (17.60, 20.63)]   # 11/03 녹음을 잰 값
    got03 = qa.sync_gaps({**b03, "date": "2026-11-04"}, spans03)
    caps_ok = [dict(c) for c in b03["captions"]]
    caps_ok[0]["end"], caps_ok[1]["start"] = 3.0, 3.0   # 후킹이 첫 줄 내내 — 1/5 자막은 빼고
    del caps_ok[1]
    caps_ok[3]["end"] = 14.04
    del caps_ok[4]                                      # 4번 장면 자막을 중간에 옮기지 않는다
    fixed = {**b03, "date": "2026-11-04", "captions": caps_ok}
    late = {**fixed, "captions": [dict(c, start=3.6) if i == 1 else c for i, c in enumerate(caps_ok)]}
    short = {**fixed, "captions": [dict(c, end=6.4) if i == 1 else c for i, c in enumerate(caps_ok)]}
    other = {**fixed, "captions": [dict(c, html="<div class='main'>전혀 다른 말</div>") if i == 2 else c for i, c in enumerate(caps_ok)]}
    expect(len(got03) == 2 and all("자막이" in f and "바뀐다" in f for f in got03) and not qa.sync_gaps(fixed, spans03)
           and any("먼저 나온다" in f for f in qa.sync_gaps(late, spans03))
           and any("끝난 뒤" in f for f in qa.sync_gaps(short, spans03))
           and any("같은 낱말이 없다" in f for f in qa.sync_gaps(other, spans03))
           and not qa.sync_gaps(b03, spans03)
           and all(x in inspect.getsource(qa.main) for x in ("tts_gaps(ep)", "sync_gaps(ep, spans)", "stem_heard(", "mix_heard(")),
           "자막↔목소리 맞춤 검사(한 줄에 자막 한 장·같이 뜨기·끝까지 남기·같은 소식, 11/04~)가 틀린다")
    # '달러'는 '달'(개월)이 아니다(11/03 바이낸스 '약 63억 달러' — 단위가 '달'로 읽혀 content 의 '63억 달러'와 못 맞췄다)
    expect(qa.spoken_numbers("바이낸스, 약 육십삼억 달러가 털렸습니다") == [(6300000000.0, "달러", "")]
           and qa.spoken_numbers("약 63억 달러가") == [(6300000000.0, "달러", "")] and qa.spoken_numbers("석 달 만에") == [(3.0, "달", "")],
           "대사의 '달러'를 단위 '달'로 읽는다")
    expect(not qa.check_numbers([("t", "3만5000여 명 · 50여 명")], approx) and qa.check_numbers([("t", "60여 명")], approx),
           "어림 '여'가 붙은 화면 숫자 대조가 틀린다")
    # 등락 부호 — '+7.08%'는 '-7.08%'로 통과 못 하고, '-3.02%'는 '3.02% 내린'으로 통과한다(11/01 Codex)
    signed = "2026-11-01 SK하이닉스 -7.08%, 삼성전자는 3.02% 내린 22만5000원, 생산이 3.0% 늘어"
    expect(qa.check_numbers([("t", "SK하이닉스 +7.08%")], signed) and qa.check_numbers([("t", "+3.02%")], signed)
           and qa.check_numbers([("t", "-3.0%")], signed), "등락 부호가 뒤집힌 숫자가 통과했다")
    expect(not qa.check_numbers([("t", "SK하이닉스 -7.08% · 삼성전자 -3.02% · 생산 +3.0% · 2026-11-01")], signed),
           "content 와 같은 방향의 등락 숫자를 막았다")
    # 끝 화면 문구 — 고정 문구(8시 30분·2030)는 통과, 그 밖의 숫자는 content 와 대조(11/01 Codex)
    expect(not qa.check_numbers([("끝", "내일 아침 8시 30분에 또 만나요! 2030의 아침을 편집합니다")], "3.48%", allow=qa.BRAND_TOKENS)
           and qa.check_numbers([("끝", "코스피 99.99% 하락")], "3.48%", allow=qa.BRAND_TOKENS), "끝 화면 숫자 검수가 틀린다")
    expect('"끝 화면 {k}"' in inspect.getsource(qa.main) or "끝 화면" in inspect.getsource(qa.main), "qa.main 이 끝 화면 문구를 보지 않는다")
    # 목소리 숫자 — 대사 원고(한글 읽기)는 content 와, 들린 숫자는 대사와 같은 값이어야 한다(11/01 Codex: 자막이 맞아도 '일조 칠천억'을 말하면 막는다)
    script = qa.spoken_numbers("외국인이 하루 만에 일조 육천억 원 넘게 팔았대! 프로그램 매도 오 분간 멈춥니다. 삼 점 사팔 퍼센트")
    expect([x[:2] for x in script] == [(1.6e12, "원"), (5.0, "분"), (3.48, "%")], f"한글 숫자 읽기가 틀린다: {script}")
    expect(all(x[:2] in qa.BRAND_SPOKEN for x in qa.spoken_numbers("사이드카가 하루 만에 울렸대, 삼성 이 회사, 내일 아침 여덟 시 반, 네, 한국 대해")),
           f"숫자가 아닌 말을 숫자로 읽었다: {qa.spoken_numbers('사이드카가 하루 만에 울렸대, 삼성 이 회사, 내일 아침 여덟 시 반, 네, 한국 대해')}")
    # 세는 말 단위('대'·'종목' …) — '이만 백삼십칠 대' = content '2만137대', 받아쓰기 '2만 137대'(11/01 BYD 편)
    cars = qa.spoken_numbers("비와이디가 올해 구월까지 이만 백삼십칠 대나 팔렸대!")
    expect([x[:2] for x in cars] == [(9.0, "월"), (20137.0, "대")] and not qa.check_spoken(cars, "BYD가 올해 9월까지 2만 137대나 팔렸대")[1]
           and all(any(qa._num_match(x, c, strict=True) for c in qa.content_values("올해 1~9월 국내에서 2만137대 신규 등록")) for x in cars),
           f"차 대수(대) 읽기가 틀린다: {cars}")
    # 고유어 수사 — '두 종목'을 '세 종목'으로 말하면 막는다, '두 종목'은 content 와 대조(11/01 Codex)
    two = qa.spoken_numbers("내 계좌가 반도체 두 종목에 얼마나 몰렸는지")
    expect([x[:2] for x in two] == [(2.0, "종목")] and qa.check_spoken(two, "내 계좌가 반도체 세 종목에 얼마나")[1]
           and not qa.check_spoken(two, "내 계좌가 반도체 두 종목에 얼마나")[1], f"고유어 수사 검사가 틀린다: {two}")
    expect(any(qa._num_match(two[0], c) for c in qa.content_values("반도체 두 종목에 얼마나 몰려 있는지")), "content 의 '두 종목'을 못 읽는다")
    # 단위가 있으면 content 도 같은 단위 — 날짜(2026-10-31)의 31 로 '31%'가 통과하면 안 된다, 화면의 '세 종목'·'3종목'도 대조(11/01 Codex)
    dated = '{"date": "2026-10-31", "t": "코스피 3.48% 내린 5730.74, 반도체 두 종목"}'
    expect(qa.check_numbers([("t", "코스피 31% 하락")], dated) and qa.check_numbers([("t", "반도체 세 종목")], dated)
           and qa.check_numbers([("t", "반도체 3종목")], dated), "단위 없는 날짜 숫자나 다른 수량으로 화면 숫자가 통과했다")
    expect(not qa.check_numbers([("t", "코스피 3.48% · 5730 · 반도체 두 종목 · 한 번 더 · 2종목 · 숫자는 기사 2곳 이상에서 확인했어요")], dated),
           "content 와 같은 화면 숫자(또는 고정 확인 문구)를 막았다")
    # 백 단위 금액·화면 등락 말 — '3백억원' ↔ '4백억원', '3.48% 상승' ↔ content '3.48% 하락'은 막는다(11/01 Codex)
    expect(qa.check_numbers([("t", "3백억원")], "4백억원") and not qa.check_numbers([("t", "5천6백만 원 · 3백억원")], "5600만원, 300억원"),
           "백 단위 금액 검사가 틀린다")
    expect(qa.check_numbers([("t", "코스피 3.48% 상승")], "코스피 3.48% 하락") and not qa.check_numbers([("t", "코스피 3.48% 빠졌다고?! 장중 5599까지 밀렸어요")], "3.48% 내린 5730.74, 장중 5599.42"),
           "화면의 등락 말을 content 방향과 대조하지 않는다(또는 지수 수준을 잘못 막았다)")
    # 퍼센트 ≠ 퍼센트포인트 — '2.1%' ↔ '2.1%p'는 어느 쪽으로도 통과 못 한다(11/01 Codex)
    expect(qa.check_numbers([("t", "기준금리 2.1%")], "금리 2.1%p 우대") and qa.check_numbers([("t", "2.1%p 우대")], "기준금리 2.1%")
           and not qa.check_numbers([("t", "2.1%p 우대")], "금리 2.1%p 우대"), "퍼센트와 퍼센트포인트를 같은 단위로 봤다")
    expect([x[:2] for x in qa.spoken_numbers("이 점 일 퍼센트 포인트 우대")] == [(2.1, "%p")], "말로 한 퍼센트포인트를 못 읽는다")
    # 천 단위 금액 — '3천억원'은 '4천억원'으로 통과 못 하고 '3000억원'과는 같은 값(11/01 Codex)
    expect(qa.check_numbers([("t", "3천억원")], "4천억원") and not qa.check_numbers([("t", "3천억원 · 5천만원 · 2만5천명")], "3000억원, 5000만원, 2만5000명"),
           "천 단위 금액 검사가 틀린다")
    day = lambda t: [x[:2] for x in qa.spoken_numbers(t)]  # noqa: E731
    expect(day("11월 30일") == [(11.0, "월"), (30.0, "일")] and day("삼십 일 동안") == [(30.0, "일")]
           and day("삼십일 일") == [(31.0, "일")], f"날짜·기간의 '일'을 숫자로 삼켰다: {day('11월 30일')}")
    # 등락 방향 — 목소리가 '플러스'로, 또는 '올랐대'로 뒤집어 말하면 막는다(11/01 Codex)
    _, flip = qa.check_spoken(qa.spoken_numbers("마이너스 칠 점 영팔 퍼센트"), "플러스 칠 점 영팔 퍼센트")
    expect(flip, "목소리가 등락 부호를 뒤집어 말해도 통과했다")
    cv7 = qa.content_values("SK하이닉스 -7.08%, 삼성전자는 3.02% 내린")
    expect(not any(qa._num_match(x, c) for x in qa.spoken_numbers("칠 점 영팔 퍼센트 올랐대") for c in cv7)
           and all(any(qa._num_match(x, c) for c in cv7) for x in qa.spoken_numbers("칠 점 영팔 퍼센트 빠졌대, 삼 점 영이 퍼센트 내렸어")),
           "대사의 등락 방향을 content 와 대조하지 않는다")
    _, bad_day = qa.check_spoken(qa.spoken_numbers("삼십 일 동안"), "31일 동안")
    expect(bad_day, "30일을 31일로 말해도 통과했다")
    cv = qa.content_values("외국인이 1조6000억원 넘게 팔았고 5분간 멈췄다, 3.48% 내린")
    expect(all(any(qa._num_match(x, c) for c in cv) for x in script), "content 와 같은 대사 숫자를 막았다")
    expect(not any(qa._num_match((1.7e12, "원"), c) for c in cv), "content 에 없는 대사 금액이 통과했다")
    _, bad = qa.check_spoken(script, "외국인이 하루 만에 1조 7천억 원 넘게 팔았대 프로그램 매도 5분간 멈춥니다 3.48%")
    expect(any("1.7e+12" in b for b in bad) and any("1.6e+12" in b for b in bad), f"목소리가 틀린 금액을 말해도 통과했다: {bad}")
    _, ok = qa.check_spoken(script, "외국인이 하루 만에 1조 6천억 원 넘게 팔았대 프로그램 매도 5분간 멈춥니다 3.48% 내일 아침 8시 반에")
    expect(not ok, f"맞게 말한 숫자를 막았다: {ok}")
    # 받아쓰기가 숫자로 적은 대사 낱말(11/04 '일주일에 삼백팔십오 건' → '1주일에 385건')은 숫자가 아니다 — 대사에 그 낱말이 그대로 있을 때만
    week = qa.spoken_numbers("헤드스파 예약, 일주일에 385건!")
    tts = "헤드스파 예약, 일주일에 삼백팔십오 건!"
    expect(not qa.check_spoken(week, "헤드스파 예약 1주일에 385건", script=tts)[1], "'일주일'을 '1주일'로 받아 적은 것을 다른 숫자로 막았다")
    expect(qa.check_spoken(week, "헤드스파 예약 1주일에 385건")[1], "대사 원고 없이도 '1'을 낱말로 넘겼다(예전 동작이 바뀌었다)")
    expect(qa.check_spoken(week, "헤드스파 예약 2주일에 385건", script=tts)[1], "'일주일'을 '이주일'로 말해도 통과했다")
    expect(qa.check_spoken(week, "헤드스파 예약 1주일에 386건", script=tts)[1], "385건을 386건으로 말해도 통과했다")
    expect(qa.check_spoken([], "결승은 2개 도시에서", script="결승은 미시간이 개최해요")[1], "낱말 머리가 아닌 글자('미시간이 개최'의 '이개')로 '2개'를 넘겼다")
    # 만화 10장 순서 — 사전순이면 c10(끝 장)이 두 번째로 올라간다
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder / pi.COMIC_DIR).mkdir()
        for i in range(1, 11):
            (folder / pi.COMIC_DIR / f"c{i}.jpg").write_bytes(b"x")
        (folder / "comic_caption.txt").write_text("만화 캡션", encoding="utf-8")
        g = G(True)
        saved_wp, saved_pub = pi.wait_public, pi.publish
        pi.wait_public = lambda urls, **k: None
        pi.publish = lambda g_, uid, cid, what, tries=6: "m1"
        try:
            pi.post_comic(g, "u", "2026-11-01", folder, "https://x", False)
        finally:
            pi.wait_public, pi.publish = saved_wp, saved_pub
        order = [c["image_url"].rsplit("/", 1)[1] for c in g.calls if c.get("is_carousel_item")]
        expect(order == [f"c{i}.jpg" for i in range(1, 11)], f"만화 순서가 틀렸다: {order}")

    # 만화·AI 릴스 성과는 각자 게시 시각에서 24시간 뒤 스냅숏으로 잰다(캐러셀 시각으로 고르면 늦게 올린 만화가 빠진다 — 11/01 Codex)
    import collect_metrics as cm
    with tempfile.TemporaryDirectory() as tmp:
        auto = Path(tmp)
        (auto / "ig_posted").mkdir()
        (auto / "metrics" / "daily").mkdir(parents=True)
        (auto / "ig_posted" / "2026-11-01.json").write_text(json.dumps(
            {"carousel": {"at": "2026-11-01T08:30:00+09:00"}, "comic": {"at": "2026-11-02T10:00:00+09:00"}}), encoding="utf-8")
        snaps = [("2026-11-02T21:00:00+09:00", 1), ("2026-11-03T21:00:00+09:00", 2)]
        for at, n in snaps:
            (auto / "metrics" / "daily" / f"{at[:10]}.json").write_text(json.dumps(
                {"collected_at": at, "instagram": {"posts": {"2026-11-01": {"reach": 100 * n, "comic": {"reach": 10 * n}}}}}), encoding="utf-8")
        saved = cm.AUTOMATION, cm.METRICS
        cm.AUTOMATION, cm.METRICS = auto, auto / "metrics"
        try:
            main_row = cm._at_age("2026-11-01", {})
            comic_row = cm._at_age("2026-11-01", {}, kind="comic")
            none_row = cm._at_age("2026-11-01", {}, kind="reel_ai")
        finally:
            cm.AUTOMATION, cm.METRICS = saved
        expect(main_row.get("reach") == 100 and comic_row == {"reach": 20} and none_row == {},
               f"만화 24시간 스냅숏을 캐러셀 시각으로 골랐다({main_row}, {comic_row}, {none_row})")
    return "reel_ai.mp4 → 형식 ai · 캡션 따로 · 스토리 영상 · AI 정보 라벨 · H 극장 만화 캐러셀 · 숫자 검수 · 각자 24시간 성과"


def t_competitors_ig():
    """경쟁 매체 인스타(2026-11-01 운영자 '경쟁사도 못 보면 개선에 영향'): 공식 비즈니스 탐색 API 만 쓰고, 토큰이 없으면 네트워크 없이
    0 으로 끝나며, 응답에서 최근 14일 통계(게시 수·평균·참여율·형식·시각·대표 게시물)를 바르게 계산하고, 실패 계정은 따로 적는다."""
    import competitors_ig as ci
    accounts, limit, version = ci.settings()
    handles = [a["handle"] for a in accounts]
    expect(len(handles) == len(set(handles)) and sum(a["self"] for a in accounts) == 1, f"대상 계정이 겹치거나 우리 계정이 하나가 아니다: {handles}")
    expect(ci.fields_for("newneek.official", 25) == "business_discovery.username(newneek.official){username,name,profile_picture_url,"
           "followers_count,follows_count,media_count,media.limit(25){" + ci.MEDIA_FIELDS + "}}", "비즈니스 탐색 필드 식이 틀렸다")
    expect(ci.GRAPH == "https://graph.facebook.com", "비즈니스 탐색은 페이스북 로그인 방식(graph.facebook.com)에만 있다")
    now = ci.parse_time("2026-11-01T03:00:00+0000")
    media = {"data": [
        {"timestamp": "2026-10-31T23:30:00+0000", "like_count": 120, "comments_count": 8, "media_type": "CAROUSEL_ALBUM",
         "media_product_type": "FEED", "permalink": "https://www.instagram.com/p/A/", "caption": "\n첫 줄 제목\n둘째 줄"},
        {"timestamp": "2026-10-30T09:10:00+0000", "like_count": 300, "comments_count": 20, "media_type": "VIDEO",
         "media_product_type": "REELS", "permalink": "https://www.instagram.com/reel/B/", "caption": "릴스"},
        {"timestamp": "2026-10-29T23:40:00+0000", "comments_count": 2, "media_type": "IMAGE", "media_product_type": "FEED"},
        {"timestamp": "2026-10-01T00:00:00+0000", "like_count": 999, "comments_count": 99, "media_type": "IMAGE"}]}
    rec = ci.summarize({"username": "x", "followers_count": 10000, "media_count": 500, "media": media}, now)
    s = rec["stats"]
    expect(s["posts"] == 3 and s["avg_likes"] == 210.0 and s["avg_comments"] == 10.0, f"14일 통계: {s}")
    expect(s["engagement_pct"] == 2.2, f"참여율(게시물당 (좋아요+댓글)÷팔로워): {s['engagement_pct']}")
    expect(s["formats"] == {"캐러셀": 33, "릴스": 33, "사진": 33} and s["top_hour_kst"] == 8, f"형식·시각(KST): {s['formats']} {s['top_hour_kst']}")
    expect(s["top_post"]["permalink"].endswith("/reel/B/") and rec["posts"][0]["caption"] == "첫 줄 제목", f"대표 게시물·캡션: {s['top_post']}")
    expect(all("_t" not in p for p in rec["posts"]), "저장 기록에 내부 시각 값이 남았다")

    def fake(handle):
        if handle == "uppity.official":
            raise RuntimeError(ci.describe_error({"code": 190, "message": "expired"}))
        return {"username": handle, "followers_count": 100, "media": media}
    rows = ci.collect([{"handle": "edit.h.kr", "name": "우리", "self": True}, {"handle": "uppity.official", "name": "어피티", "self": False}],
                      fake, now)
    expect([r["ok"] for r in rows] == [True, False] and "토큰 만료" in rows[1]["error"], f"실패 계정 처리: {rows}")
    md = ci.render(rows, {"edit.h.kr": 90}, "2026-10-25", now)
    expect("| **우리** (@edit.h.kr) | 100 | +10 | 3 |" in md and "못 가져온 계정" in md, "요약표(우리 줄·지난 대비·실패 계정)")
    groups = [dict(rows[0], group="경제·뉴스 브리핑"), dict(rows[0], handle="careet.official", name="캐릿", self=False, group="트렌드 미디어")]
    md2 = ci.render(groups, {}, None, now)
    expect(md2.index("### 경제·뉴스 브리핑") < md2.index("### 트렌드 미디어") and md2.count("| 매체 |") == 2, "무리(group)마다 표가 나뉘지 않는다")
    expect(len({a["group"] for a in accounts}) >= 2 and all(a["group"] for a in accounts), "config 계정마다 무리(group)가 있어야 한다")
    saved = ci.fetch, dict(os.environ)
    ci.fetch = lambda *a, **k: (_ for _ in ()).throw(AssertionError("토큰 없이 네트워크를 썼다"))
    try:
        os.environ.pop("IG_FB_TOKEN", None)
        os.environ.pop("IG_FB_USER_ID", None)
        with contextlib.redirect_stdout(io.StringIO()):
            expect(ci.main([]) == 0, "토큰이 없을 때 0 으로 끝나지 않았다")
    finally:
        ci.fetch = saved[0]
        os.environ.clear()
        os.environ.update(saved[1])
    wf = (ROOT / ".github" / "workflows" / "competitors-ig.yml").read_text(encoding="utf-8")
    expect("secrets.IG_FB_TOKEN" in wf and "secrets.IG_ACCESS_TOKEN" not in wf, "경쟁 매체 워크플로가 게시 토큰을 쓴다")
    return f"{len(accounts)}개 계정 · API {version}"


def t_competitors_web():
    """경쟁 매체 웹 추적기(2026-11-01 운영자 '모든 걸 알아서'·'지금 바로 웹 추적기'): 네트워크 없이 — RSS·Atom·글 목록·사이트맵을 읽고,
    robots 가 막은 매체는 그 매체만 건너뛰며, 우리와 겹친 말·여러 매체가 다룬 말을 고르고, 말끝(같지·영원할)·불용어·숫자를 뺀다."""
    import urllib.robotparser
    import competitors_web as cw
    sources = cw.settings()
    expect(len(sources) >= 3 and len({s["name"] for s in sources}) == len(sources), f"웹 추적 대상: {[s['name'] for s in sources]}")
    rss = ('<?xml version="1.0"?><rss version="2.0"><channel>'
           '<item><title>SK하이닉스 100조 주주환원</title><link>https://a.example/1</link><pubDate>Thu, 30 Oct 2026 09:00:00 +0900</pubDate></item>'
           '<item><title>오래된 글</title><link>https://a.example/0</link><pubDate>Mon, 01 Sep 2026 09:00:00 +0900</pubDate></item></channel></rss>')
    items = cw.parse_rss(rss)
    expect(items[0] == {"title": "SK하이닉스 100조 주주환원", "link": "https://a.example/1", "date": "2026-10-30"}, f"RSS: {items}")
    atom = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>코스피 급락</title><link href="https://b.example/x"/>'
            '<updated>2026-10-31T01:00:00Z</updated></entry></feed>')
    expect(cw.parse_rss(atom) == [{"title": "코스피 급락", "link": "https://b.example/x", "date": "2026-10-31"}], "Atom")
    page = ('<a href="/2017" class="x"><b>요즘 뜨는 밈</b> 야르 vs 쌰갈</a><a href="/about">소개 페이지</a>'
            '<a href="https://maily.so/t/posts/abcdef1"><h3>[#646] 나이별 반응</h3><p>26.10.30 (금) 용례</p></a>')
    links = cw.parse_links(page, r"^/\d{3,5}$|/posts/[a-z0-9]{6,}$", "https://www.careet.net/")
    expect([x["link"] for x in links] == ["https://www.careet.net/2017", "https://maily.so/t/posts/abcdef1"]
           and links[0]["date"] is None and links[1]["date"] == "2026-10-30", f"글 목록: {links}")
    sm = ("<urlset><url><loc>https://n.example/@newneek/article/2</loc><lastmod>2026-10-30T01:00:00Z</lastmod></url>"
          "<url><loc>https://n.example/@other/article/3</loc><lastmod>2026-10-31T01:00:00Z</lastmod></url>"
          "<url><loc>https://n.example/@newneek/article/1</loc><lastmod>2026-10-01T01:00:00Z</lastmod></url></urlset>")
    expect(cw.parse_sitemap(sm, r"@newneek/article/\d+$", 1) == [("https://n.example/@newneek/article/2", "2026-10-30")], "사이트맵")
    kw = cw.keywords("나 왜 유행 밈 소개가 영원할 거 같지? SK하이닉스가 꺼낸 100조 원의 주주환원 카드")
    expect({"유행", "sk하이닉스", "주주환원", "카드", "소개"} <= kw and not ({"영원할", "같지", "100조"} & kw), f"말 고르기: {kw}")
    results = [{"name": "A", "ok": True, "items": [{"title": "금리 인하 SK하이닉스", "link": "1", "date": "2026-10-30", "recent": True}]},
               {"name": "B", "ok": True, "items": [{"title": "금리 동결 영향", "link": "2", "date": None, "recent": True},
                                                   {"title": "지난 금리 이야기", "link": "3", "date": None, "recent": False}]},
               {"name": "C", "ok": False, "items": [], "error": "x"}]
    gaps = cw.compare(results, {"sk하이닉스", "코스피"})
    expect(gaps == [("금리", ["A", "B"])] and results[0]["items"][0]["overlap"] == ["sk하이닉스"], f"겹친 말·놓친 말: {gaps}")

    def fake(url):
        if "blocked" in url:
            raise RuntimeError("사이트가 자동 접속을 막음(robots.txt 403): " + url)
        return rss
    now = cw.parse_when("2026-11-01T12:00:00+09:00")
    res = cw.collect([{"name": "막힘", "kind": "rss", "url": "https://blocked.example/feed"},
                      {"name": "열림", "kind": "rss", "url": "https://open.example/feed"},
                      {"name": "목록", "kind": "links", "url": "https://www.careet.net/", "match": r"^/\d{3,5}$"}],
                     lambda u: page if "careet" in u else fake(u), now, {"목록": {"https://www.careet.net/2017"}})
    expect(not res[0]["ok"] and [i["recent"] for i in res[1]["items"]] == [True, False]
           and [i["recent"] for i in res[2]["items"]] == [False], f"robots 막힘·7일 창·날짜 없는 목록의 새 글: {res}")
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(["User-agent: *", "Disallow: /"])
    f = cw.Fetcher(delay=0)
    f.robots["https://x.example"] = rp
    try:
        f.get("https://x.example/a")
        expect(False, "robots.txt 가 막은 주소를 열었다")
    except RuntimeError as e:
        expect("robots" in str(e), f"robots 거부 문구: {e}")
    with contextlib.redirect_stdout(io.StringIO()):
        expect(cw.main(["--dry-run"], fetch=lambda u: rss) == 0, "시험 실행이 0 으로 끝나지 않았다")
    wf = (ROOT / ".github" / "workflows" / "competitors-web.yml").read_text(encoding="utf-8")
    expect("competitors_web.py" in wf and "secrets." not in wf, "웹 추적 워크플로가 없거나 비밀값을 쓴다")
    expect('"10 3 * * *"' in wf, "2026-11-26~ 경쟁 웹 추적은 매일(개선 루틴 '경쟁사 대비')")
    for junk in ("공식", "너무", "다음", "어떤", "직접"):
        expect(junk not in cw.keywords(f"{junk} 반도체 수출"), f"주제가 아닌 말 '{junk}'이 키워드로 잡힌다")
    with tempfile.TemporaryDirectory() as tmp:   # 매일 모아도 날짜 없는 목록의 '이번 주'는 7일 전 수집과 견준다
        folder = Path(tmp)
        for d, link in (("2026-11-15", "a"), ("2026-11-19", "b"), ("2026-11-25", "c")):
            (folder / f"{d}.json").write_text(json.dumps({"sources": [{"name": "캐릿", "items": [{"link": link}]}]}), encoding="utf-8")
        prev, prev_day = cw.previous("2026-11-26", folder)
        expect(prev_day == "2026-11-19" and prev == {"캐릿": {"b"}}, f"7일 전 수집을 골라야 한다: {prev_day}")
        prev, prev_day = cw.previous("2026-11-20", folder)
        expect(prev_day == "2026-11-15", f"7일 전이 없으면 가장 오래된 수집: {prev_day}")
    return f"{len(sources)}곳 · robots 지킴 · 매일"


def t_tail_v2():
    """11/27~ 메일 맨 끝 중복 줄이기(운영자 11/26 '뭔가 중복으로 들어가는 느낌'): H 말풍선 하나·숫자 카드 없음·꼬리말 '전달' 문장 없음. 11/26 호는 그대로."""
    import copy
    from edith import content as content_mod, newsletter
    site = "https://example.com/x"
    d = content_mod.load("2026-11-26")
    old = newsletter.render(d, site, 5)
    expect("누적 발행" in old and "이 메일이 유용했다면" in old and "에디터 H의 질문" in old, "11/26 호(지난 호) 끝이 바뀌었다")
    d2 = copy.deepcopy(d)
    d2["date"] = "2026-11-27"
    new = newsletter.render(d2, site, 5)
    tail = new[new.index("답장으로 들려주세요") - 3000:]
    expect("누적 발행" not in new and "오늘의 주제" not in new, "숫자 카드(VOL·개수 되풀이)가 남았다")
    expect("이 메일이 유용했다면" not in new and "친구에게 추천하기" in new and "EDIT H 구독하기" in new, "꼬리말 전달 문장은 빼고 추천·구독 버튼은 남긴다")
    expect("에디터 H의 질문" not in new and tail.count("avatar-192.png") == 1, f"끝의 H 얼굴은 한 번: {tail.count('avatar-192.png')}")
    expect("내일도" in new or plain_closing_ok(d2), "맺음말이 말풍선 안에 남아야 한다")
    return "얼굴 1 · 숫자 카드 없음"


def _deepen(raw, day=None):
    """11/27~ 깊이 규칙(content.DEEP_FROM) 시험용 — 지난 호 원고를 그 뒤 날짜로 돌릴 때 02~05 본문을 280자 넘게, insight 한 줄을 채운다.
    11/29~ H PICK 숫자 설명(cards.PICK_LABEL_FROM)도 채우고, day 를 주면 표지 H 자세를 그 전 호와 다르게(cards.COVER_POSE_ROTATE_FROM)."""
    for ci in (raw.get("cards") or {}).get("issues") or []:
        if int(ci.get("no") or 0) == 1 and not ci.get("compare"):
            ci.setdefault("number_label", "시험용 숫자 설명")
    if day:
        from edith import content as content_mod
        prev = content_mod._previous_cover(day)
        cov = (raw.get("cards") or {}).get("cover") or {}
        if prev and cov.get("photo"):
            cov["pose"] = "thinking" if prev[1] != "thinking" else "wink"
    for it in raw.get("items") or []:
        it["body"] = str(it["body"]) + " " + "배경 숫자와 업계 대응을 더한 문장이에요. " * 8
        it.setdefault("insight", "이 소식으로 돈의 흐름이 이렇게 바뀌어요")
    raw.setdefault("trends", [{"title": "흐름 하나", "from": "안장 1", "pick": "02"}, {"title": "흐름 둘", "from": "안장 2", "pick": "03"},
                              {"title": "흐름 셋", "from": "큰 소식", "why": "숫자 대조가 안 됨"}])
    b = raw.get("big_issue") or {}
    b.setdefault("next", "다음 달 결정이 나면 방향이 갈려요.")
    b.setdefault("who", [{"label": "🛒 소비자", "text": "주문이 바뀌어요"}, {"label": "👥 직원", "text": "급여가 바뀌어요"}])
    return raw


def t_trends():
    """11/28~ 흐름 후보 기록(운영자 11/26 '놓친 주제를 제작 때 잡는 장치' '응'): trends 3~5개·고른 자리 또는 뺀 이유·2개 이상 메인 — 아니면 막는다."""
    from edith import content as content_mod
    raw = _deepen(json.loads((ROOT / "content" / "2026-11-26.json").read_text(encoding="utf-8")), "2026-11-30")
    raw["date"] = "2026-11-30"
    raw["question"]["closing"] = raw["question"]["closing"].replace("오늘 주말", "이번 주말")
    raw["week_ahead"] = [{"day": "12/1(화)", "text": "일정 하나"}, {"day": "12/2(수)", "text": "일정 둘"}]
    content_mod.prepare(json.loads(json.dumps(raw)), "2026-11-30")   # _deepen 기본값은 통과
    bads = {"없음": None, "2개뿐": raw["trends"][:2], "이유 없음": raw["trends"][:2] + [{"title": "셋"}],
            "자리 틀림": raw["trends"][:2] + [{"title": "셋", "pick": "06"}],
            "메인 1개": [raw["trends"][0], {"title": "둘", "why": "이유"}, {"title": "셋", "why": "이유"}],
            "같은 자리 두 번": [raw["trends"][0], {"title": "둘", "pick": raw["trends"][0]["pick"]}, {"title": "셋", "why": "이유"}]}
    for why, tr in bads.items():
        r = json.loads(json.dumps(raw))
        if tr is None:
            r.pop("trends")
        else:
            r["trends"] = tr
        try:
            content_mod.prepare(r, "2026-11-30")
            got = ""
        except content_mod.ContentError as e:
            got = str(e)
        expect("trends" in got, f"trends {why}을 막아야 한다: {got[:70]}")
    r = json.loads(json.dumps(raw))
    r.pop("trends")
    r["date"] = "2026-11-27"
    r.pop("week_ahead")
    try:
        content_mod.prepare(r, "2026-11-27")
    except content_mod.ContentError as e:
        expect("trends" not in str(e), "11/27 호엔 trends 가 아직 필요 없다(11/28~)")
    return "3~5개·자리/이유·메인 2개 막기 · 11/27 은 아직"


def t_pick_plus():
    """11/27~ H PICK '누가 영향받나'·'앞으로 어떻게 될까?'·질문 소제목(운영자 11/26 뉴닉 비교 '1~4번도 진행'): next·who 없으면 막고 메일에 그린다. 11/26 호는 그대로."""
    from edith import content as content_mod, newsletter
    raw = _deepen(json.loads((ROOT / "content" / "2026-11-26.json").read_text(encoding="utf-8")), "2026-11-30")
    raw["date"] = "2026-11-30"   # 월요일(퀴즈 없는 날)
    raw["question"]["closing"] = raw["question"]["closing"].replace("오늘 주말", "이번 주말")   # 11/26 맺음말은 '오늘 주말'(월~목엔 막힘)
    raw["big_issue"]["next"] = "인수 계약이 나면 영업 재개를 검토하고, 법원이 이행 불가로 보면 파산을 선고할 수 있어요."
    raw["big_issue"]["who"] = [{"label": "🛒 장 보던 사람", "text": "26일 뒤 배송 주문은 자동 취소·환불"},
                               {"label": "👥 직원 8천 명", "text": "휴업 중 급여 70% 수준"}]
    raw["big_issue"]["heads"] = {"what": "또 문을 닫는다고?"}
    for key, why in (("next", "next 없음"), ("who", "who 없음")):
        r = json.loads(json.dumps(raw))
        r["big_issue"].pop(key)
        try:
            content_mod.prepare(r, "2026-11-30")
            got = ""
        except content_mod.ContentError as e:
            got = str(e)
        expect(key in got, f"{why}을 막아야 한다: {got[:80]}")
    try:
        d = content_mod.prepare(json.loads(json.dumps(raw)), "2026-11-30")
    except content_mod.ContentError as e:
        if "week_ahead" not in str(e):
            raise
        r = json.loads(json.dumps(raw))
        r["week_ahead"] = [{"day": "12/1(화)", "text": "일정 하나"}, {"day": "12/2(수)", "text": "일정 둘"}]
        d = content_mod.prepare(r, "2026-11-30")
    nl = newsletter.render(d, "https://example.com/x", 5)
    expect("앞으로 어떻게 될까?" in nl and "파산을 선고할 수" in nl and "누가 영향받나?" in nl and "직원 8천 명" in nl, "메일에 누가·앞으로")
    expect("또 문을 닫는다고?" in nl and "왜 중요해?" in nl, "질문 소제목(what)·기본 소제목(why)")
    old = newsletter.render(content_mod.load("2026-11-26"), "https://example.com/x", 5)
    expect("앞으로 어떻게 될까?" not in old, "11/26 호(지난 호)가 바뀌었다")
    return "next·who 막기 · 메일 누가·앞으로 · 질문 소제목"


def t_deep():
    """11/27~ 메일 깊이(운영자 11/26 '안장출근길보다 인사이트·내용이 부족'): 02~05 본문 280자↑·insight 없으면 빌드가 막고,
    메일 상자엔 insight(해석)가, 같은 할 일은 '오늘 챙길 것' 번호로. 읽는 시간 7분. 11/26 호는 그대로."""
    from edith import content as content_mod, newsletter
    raw = json.loads((ROOT / "content" / "2026-11-26.json").read_text(encoding="utf-8"))
    raw["date"] = "2026-11-27"
    raw.pop("quiz", None)
    for bad, why in (("short", "본문 짧음"), ("noins", "insight 없음")):
        r = _deepen(json.loads(json.dumps(raw)))
        if bad == "short":
            r["items"][0]["body"] = "짧은 본문이에요."
        else:
            r["items"][0].pop("insight")
        try:
            content_mod.prepare(r, "2026-11-27")
            got = ""
        except content_mod.ContentError as e:
            got = str(e)
        expect(("280자" in got) if bad == "short" else ("insight" in got), f"{why}을 막아야 한다: {got[:80]}")
    r = _deepen(json.loads(json.dumps(raw)))
    r["items"][0]["insight"] = "변동금리 대출자의 이자 부담이 커지는 쪽으로 흐름이 바뀌어요"
    try:
        d = content_mod.prepare(r, "2026-11-27")
    except content_mod.ContentError as e:
        if "퀴즈" not in str(e) and "quiz" not in str(e):
            raise
        return "금요일 퀴즈 필요 — 본문·insight 검사만 확인"
    nl = newsletter.render(d, "https://example.com/x", 5)
    expect("변동금리 대출자의 이자 부담" in nl and "읽는 시간 7분" in nl, "메일 상자에 insight·읽는 시간 7분")
    expect("이자가 더 오를 수 있어요" not in nl.split("변동금리 대출자의")[1][:600], "insight 가 있으면 생활 팁 문장은 상자에서 뺀다")
    old = newsletter.render(content_mod.load("2026-11-26"), "https://example.com/x", 5)
    expect("읽는 시간 5분" in old, "11/26 호(지난 호) 읽는 시간이 바뀌었다")
    return "본문 280자·insight 막기 · 메일 상자 해석 · 7분"


def t_nl_dedupe():
    """11/27~ 메일 중복 줄이기 2(운영자 '더 개선할 부분은 없는지'): 머리 줄 호수·요일 한 번, H PICK 제목 ≠ 표지 제목,
    '그래서' 상자의 할 일이 오늘 챙길 것과 같으면 — 앞만 + 번호, 맺음말 되풀이 경고, 월~목 '오늘 주말' 막기. 11/26 호는 그대로."""
    import copy
    from edith import content as content_mod, newsletter
    site = "https://example.com/x"
    d = content_mod.load("2026-11-26")
    old = newsletter.render(d, site, 5)
    expect("VOL.155 · 2026.11.26 목요일" in old and "할 일은 맨 위" not in old, "11/26 호(지난 호)가 바뀌었다")
    d2 = copy.deepcopy(d)
    d2["date"] = "2026-11-27"
    new = newsletter.render(d2, site, 5)
    expect("VOL.155 ·" not in new and "2026.11.26 · 읽는 시간" in new, "머리 줄은 날짜·읽는 시간만(호수·요일은 칩에)")
    expect(newsletter.pick_title(d2) == "내일부터 홈플러스 마트 전 점포 휴업", f"H PICK 제목: {newsletter.pick_title(d2)}")
    d27 = content_mod.load("2026-11-27")   # 표지 '경기 좋다며, 금리는 또 올렸다' = 카드 1번 '경기 좋다며 금리는 또 올렸다'(쉼표만 다름)
    expect(newsletter._same_words(d27["hero_title"], "경기 좋다며 금리는 또 올렸다") and newsletter.pick_title_repeats(d27),
           "쉼표·줄바꿈만 다른 제목도 같은 말로 보고, 바꿀 제목이 없으면 빌드가 알린다")
    got = [newsletter.split_takeaway(d2, it["takeaway"]) for it in d2["all_items"]]
    expect(got[0] == ("내일부터 홈플러스 마트는 문을 닫아요.", 1) and got[1][1] == 2 and got[2][1] == 0,
           f"'그래서' 상자 할 일 → 오늘 챙길 것 번호: {got[:3]}")
    expect(new.count("할 일은 맨 위") == 2, "상자 두 곳에 번호 줄")
    expect(len(newsletter.closing_repeats_todo(d2)) == 1, "맺음말이 오늘 챙길 것을 되풀이하면 경고")
    raw = _deepen(json.loads((ROOT / "content" / "2026-11-26.json").read_text(encoding="utf-8")))
    raw["date"] = "2026-11-27"   # 금요일 — '오늘 주말'은 허용
    for day, bad in (("2026-11-30", True), ("2026-11-27", False)):
        r = json.loads(json.dumps(raw))
        r["date"] = day
        r.pop("quiz", None)
        try:
            content_mod.prepare(r, day)
            blocked = False
        except content_mod.ContentError as e:
            blocked = "오늘 주말" in str(e)
        expect(blocked == bad, f"{day}: '오늘 주말' 막기 {blocked}")
    return "머리 줄·H PICK 제목·할 일 번호·맺음말·주말 말"


def t_pick_label_pose():
    """12/02~ H PICK 큰 숫자 밑 숫자 설명(cards.PICK_LABEL_FROM — 11/25~28 네 호 '4601원'만 덩그러니)과
    사진 표지 H 자세가 지난 호와 같으면 막기(cards.COVER_POSE_ROTATE_FROM — 11/26~28 세 호 모두 sweat). 11/28 호는 그대로.
    자세 돌리기는 '바로 전 정규 호가 사진 표지'일 때만 묻는다 — 12/01 호는 사진 없는 표지라, 사진 표지인 11/29 다음 날(11/30)로 시작일을 잠깐 당겨 본다."""
    from edith import cards, content as content_mod
    old = content_mod.load("2026-11-28")
    expect(not old["card_issues"][0].get("number_label"), "11/28 호(지난 호)가 바뀌었다")
    base = _deepen(json.loads((ROOT / "content" / "2026-11-28.json").read_text(encoding="utf-8")))

    def err(r, day):
        try:
            content_mod.prepare(json.loads(json.dumps(r)), day)
            return ""
        except content_mod.ContentError as e:
            return str(e)

    # 1) 표지 H 자세 — 바로 전 정규 호가 사진 표지인 날(11/30, 전 호 11/29)
    pday = "2026-11-30"
    prev = content_mod._previous_cover(pday)
    expect(prev and prev[0] == "2026-11-29", f"11/29 호 표지 자세를 못 읽는다: {prev}")
    saved = cards.COVER_POSE_ROTATE_FROM
    try:
        cards.COVER_POSE_ROTATE_FROM = pday
        raw = json.loads(json.dumps(base))
        raw["date"] = pday
        same = json.loads(json.dumps(raw))
        same["cards"]["cover"]["pose"] = prev[1]
        expect("cards.cover.pose" in err(same, pday), "지난 호와 같은 표지 H 자세를 막지 않는다")
        other = "thinking" if prev[1] != "thinking" else "wink"
        raw["cards"]["cover"]["pose"] = other
        expect("cards.cover.pose" not in err(raw, pday), f"다른 자세({other})를 막았다")
    finally:
        cards.COVER_POSE_ROTATE_FROM = saved
    expect("cards.cover.pose" not in err(same, "2026-11-30"), "시작일(12/02) 전 날짜를 막았다")

    # 2) H PICK 숫자 설명 — 12/02~ 형식 2 정규 호(12/02 부터 형식 3 이 되어 형식 2 정규 호는 더 없지만, 규칙 자체는 그대로 시험한다 —
    #    형식 3 시작일을 잠깐 뒤로 미뤄 12/02 를 형식 2 날로 본다)
    day = "2026-12-02"
    saved_f3 = content_mod.FORMAT3_FROM
    content_mod.FORMAT3_FROM = "2099-01-01"
    try:
        return _pick_label_part(content_mod, cards, base, err, day, other, prev)
    finally:
        content_mod.FORMAT3_FROM = saved_f3


def _pick_label_part(content_mod, cards, base, err, day, other, prev):
    raw = json.loads(json.dumps(base))
    raw["date"] = day
    raw["cards"]["cover"]["pose"] = other
    nolabel = json.loads(json.dumps(raw))
    nolabel["cards"]["issues"][0].pop("number_label")
    expect("cards.issues[1].number_label" in err(nolabel, day), "H PICK 숫자 설명이 없는데 막지 않는다")
    expect("cards.issues[1].number_label" not in err(nolabel, "2026-12-01"), "12/01(시작일 전)을 막았다")
    raw["cards"]["issues"][0]["number_label"] = "삼성전자 주당 분기 배당금"
    got = err(raw, day)
    expect("number_label" not in got and "cards.cover.pose" not in got, f"숫자 설명·다른 자세인데 막았다: {got[:120]}")
    if not got:
        d = content_mod.prepare(json.loads(json.dumps(raw)), day)
        card = cards.issue_card_v4(d["card_issues"][0], 1, day)
        expect("삼성전자 주당 분기 배당금" in card, "H PICK 장에 숫자 설명이 그려지지 않는다")
    return f"지난 호(11/29) 자세 '{prev[1]}' 그대로면 막음 · H PICK 숫자 설명 없으면 막음(12/02~) · 있으면 장에 그림 · 11/28 호 그대로"


def t_card_repeat():
    """12/02~ 카드 묶음 되풀이 막기(14:10 휴대폰 화면 점검 — 장부 #5·#7): 표지 제목 = H PICK 장 제목, '5가지 한눈에' 같은 첫 아이콘. 11/27 호는 그대로."""
    import copy
    from edith import content as content_mod
    d = content_mod.load("2026-11-27")   # 지난 호 — 날짜 전이라 그대로 빌드된다
    expect(content_mod.card_repeat_problems(d, "2026-11-27") == [], "11/27 호(지난 호)가 막혔다")
    got = content_mod.card_repeat_problems(d, "2026-12-02")
    expect(len(got) == 2 and "표지 제목과 같은 말" in got[0] and "robot(4·5번)" in got[1], f"11/27 호를 12/02 로 보면 두 가지 다 막혀야: {got}")
    d2 = copy.deepcopy(d)
    d2["card_issues"][0]["headline"] = "기준금리 3.25%, 올해 세 번째 인상"
    d2["card_issues"][4]["icons"] = ["chart_increasing", "robot"]
    expect(content_mod.card_repeat_problems(d2, "2026-12-02") == [], "제목·아이콘을 고치면 통과")
    d3 = copy.deepcopy(d)
    d3["rewind"] = True
    expect(content_mod.card_repeat_problems(d3, "2026-12-02") == [], "예비 호는 묻지 않는다")
    # 12/11~ 큰 숫자 = 같은 장 제목 숫자(12/06 H PICK '미국 장 23시간' + '23시간') — 12/06 호 그대로, 12/11 로 보면 막힘
    d6 = content_mod.load("2026-12-06")
    expect(content_mod.card_repeat_problems(d6, "2026-12-06") == [], "12/06 호(지난 호)가 막혔다")
    got6 = content_mod.card_repeat_problems(d6, "2026-12-11")
    expect(len(got6) == 1 and "cards.issues[1]" in got6[0] and "23" in got6[0] and "big_issue.numbers" in got6[0], f"12/06 호를 12/11 로 보면 H PICK 만 막혀야: {got6}")
    d7 = copy.deepcopy(d6)
    d7["card_issues"][0]["number"], d7["card_issues"][0]["number_label"] = "오전 11시", "한국시간 7일 거래 시작"
    expect(content_mod.card_repeat_problems(d7, "2026-12-11") == [], "큰 숫자를 다른 사실로 바꾸면 통과")
    got5 = content_mod.card_repeat_problems(content_mod.load("2026-12-05"), "2026-12-11")
    expect(len(got5) == 2 and "issues[1]" in got5[0] and "issues[5]" in got5[1], f"12/05 '-5.01%'·'코스피 5% 급락', '60만원' 두 장이 잡혀야: {got5}")
    expect(content_mod.card_number_in_title({"number": "12월 4일", "headline": "AI한테 맡긴 장보기,\n==쿠팡은 막는다=="}) is None, "숫자 없는 제목이 잡혔다")
    expect(content_mod.card_number_in_title({"compare": {}, "number": "", "headline": "122만→87만"}) is None, "compare 장은 묻지 않는다")
    # 12/10 화면 점검: 12/09 H PICK 제목 '4조 매출로' + 큰 숫자 '4조3000억' — 앞자리 '4조'도 같은 숫자로 본다
    expect(content_mod.card_number_in_title({"number": "4조3000억", "headline": "대용량 카트 하나가\n==4조 매출로=="}) == "4조", "'4조' + '4조3000억'을 놓쳤다")
    expect(content_mod.card_number_in_title({"number": "4조3000억", "headline": "카트 하나가 ==5조 매출로=="}) is None, "다른 앞자리(5조)가 잡혔다")
    expect(content_mod.card_repeat_problems(content_mod.load("2026-12-09"), "2026-12-09") == [], "12/09 호(지난 호)가 막혔다")
    # 12/12~ 표지와 H PICK 장 제목에 같은 줄(12/11 호 '네이버도 한다' 두 번) — 12/11 호 그대로, 12/12 로 보면 막힘
    d11 = content_mod.load("2026-12-11")
    expect(content_mod.card_repeat_problems(d11, "2026-12-11") == [], "12/11 호(지난 호)가 막혔다")
    got11 = content_mod.card_repeat_problems(d11, "2026-12-12")
    expect(len(got11) == 1 and "같은 줄 '네이버도 한다'" in got11[0], f"12/11 호를 12/12 로 보면 같은 줄이 막혀야: {got11}")
    d12 = copy.deepcopy(d11)
    d12["card_issues"][0]["headline"] = "새벽배송 하면 쿠팡?\n==자정 주문, 서울 전역=="
    expect(content_mod.card_repeat_problems(d12, "2026-12-12") == [], "다른 줄로 바꾸면 통과")
    expect(content_mod.shared_title_line("내 AI 비서,\n쿠팡엔 못 들어간다?", "AI한테 맡긴 장보기,\n==쿠팡은 막는다==?") is None, "비슷한 줄이 잡혔다")
    expect(content_mod.shared_title_line("젠슨 황 사임에\n코스피 5300 아래로?", "젠슨 황 사임에\n코스피 ==5300== 아래로") == "젠슨 황 사임에", "11/14 같은 줄을 놓쳤다")
    for day in ("2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"):
        hit = [x for x in content_mod.card_repeat_problems(content_mod.load(day), "2026-12-12") if "같은 줄" in x]
        expect(not hit, f"{day} 호(표지와 같은 줄 없음)가 같은 줄로 잡혔다: {hit}")
    return "표지=H PICK 제목(12/12~ 한 줄이라도)·겹친 아이콘·큰 숫자=제목 숫자(12/11~) 막기, 지난 호·예비 호 그대로"


def t_cards_dedupe():
    """11/27~ 카드 중복 줄이기(운영자 '카드뉴스도 중복 없는지'): '오늘 챙길 것'에서 소식 장 답과 같은 이야기 줄 빼기, 마무리 숫자 줄 빼기. 11/26 호는 그대로."""
    import copy
    from edith import cards, content as content_mod
    d = content_mod.load("2026-11-26")
    expect(len(cards.card_todo(d)) == 3, "11/26 호(지난 호) 카드 할 일 3줄이 바뀌었다")
    page_old = cards.cta_follow(d)
    expect("누적 발행" in page_old, "11/26 호 마무리 숫자 줄이 바뀌었다")
    d2 = copy.deepcopy(d)
    d2["date"] = "2026-11-27"
    expect(cards.card_todo(d2) == ["오늘 KTX 타면 9시 뒤 코레일 앱에서 지연 확인하기"], f"카드 할 일: {cards.card_todo(d2)}")
    page = cards.cta_follow(d2)
    expect("누적 발행" not in page and "핵심 카드" not in page and "전문은 뉴스레터로" in page, "마무리 숫자 줄·겹친 아래 줄")
    d3 = copy.deepcopy(d2)
    d3["todo"] = [d3["todo"][0]]
    expect("오늘 챙길 것" not in cards.deep_card_v4(d3), "할 일이 다 겹치면 상자를 그리지 않는다")
    return "할 일 3 → 1 · 마무리 숫자 줄 없음"


def t_deep_points():
    """12/02 호~ H PICK 심층 장(v4)에 요점 2~3줄 — 11/28·11/29 호는 할 일 상자가 중복 줄이기로 빠져 화면 약 60% 가 비었다(11/29 휴대폰 화면 점검). 지난 호는 그대로."""
    import copy
    from edith import cards, content as content_mod
    d = content_mod.load("2026-11-29")
    old = cards.deep_card_v4(d)
    expect("하루치만 본 숫자라" not in old and "font-size:" in old, "11/29 호(지난 호) 심층 장이 바뀌었다")
    d2 = copy.deepcopy(d)
    d2["date"] = "2026-12-02"
    page = cards.deep_card_v4(d2)
    expect("오늘 챙길 것" not in page, "11/29 할 일은 모두 소식 장과 겹친다(상자 없음)")
    expect(all(t in page for t in ("조합", "구멍", "하루치만 본 숫자라")), "할 일 상자가 없으면 요점 3줄")
    d3 = copy.deepcopy(d2)
    d3["todo"] = ["이번 주 뉴스 퀴즈 5문제로 한 주 복습하기"]
    page3 = cards.deep_card_v4(d3)
    expect("오늘 챙길 것" in page3 and "구멍" in page3 and "하루치만 본 숫자라" not in page3, "할 일 상자가 있으면 요점 2줄")
    return "요점 3줄(상자 없음) · 2줄(상자 있음)"


def t_caption_dedupe():
    """11/27~ 인스타 캡션 중복 줄이기(운영자 '인스타 캡션도 중복 없는지'): 목록은 2번부터(1번 = 위 훅·요약), '프로필 링크' 끝 두 줄 → 한 줄. 11/26 캡션은 그대로."""
    import copy
    from edith import content as content_mod, site as site_mod
    d = content_mod.load("2026-11-26")
    d["send_time_kst"] = "08:00"
    url = load_config()["site_url"]
    expect(site_mod.instagram_caption(d, url) == (ROOT / "instagram" / "2026-11-26" / "caption.txt").read_text(encoding="utf-8").strip(),
           "11/26 캡션(지난 호)이 바뀌었다")
    d2 = copy.deepcopy(d)
    d2["date"] = "2026-11-27"
    cap = site_mod.instagram_caption(d2, url)
    expect("1. 내일부터 홈플러스" not in cap and "2. 대출 금리" in cap and "4가지" in cap, "목록은 2번부터")
    expect(cap.count("프로필 링크") == 1 and "오늘 호 전문" in cap, f"'프로필 링크'는 한 번: {cap.count('프로필 링크')}")
    d3 = copy.deepcopy(d2)
    d3["rewind"] = True   # 예비 호는 도입부가 일반 안내 — 목록 1번을 빼면 그 소식이 캡션에서 사라진다(PR #231 리뷰)
    expect("1. 내일부터 홈플러스" in site_mod.instagram_caption(d3, url), "예비 호 캡션은 목록 전부")
    return "목록 2번부터 · 프로필 링크 1번 · 예비 호는 전부"


def plain_closing_ok(d):
    return bool((d.get("question") or {}).get("closing"))


def t_fetch_disclosure():
    """DART 공시 원문(2026-11-26~, 운영자 '유의미한 소스'): 검색 목록·목차·한 장짜리 공시를 키 없이 읽는다 — 네트워크 없이 화면 조각으로."""
    import fetch_disclosure as fd
    row = ('<tbody id="tbody"><tr><td>1</td><td class="tL"><span class="innerWrap">'
           '<a href="javascript:openCorpInfoNew(\'00261443\', \'winCorpInfo\', \'/x\');" title="NC 기업개황">\n NC\n</a></span></td>'
           '<td class="tL"><a href="/dsaf001/main.do?rcpNo=20261111800311" id="r_1" title="t">\n 연결재무제표기준영업(잠정)실적(공정공시)\n</a></td>'
           '<td class="tL ellipsis">NC</td><td>2026.11.11</td></tr></tbody>')
    rows = fd.parse_list(row)
    expect(rows == [{"rcp": "20261111800311", "corp": "NC", "title": "연결재무제표기준영업(잠정)실적(공정공시)", "date": "2026-11-11",
                     "url": "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261111800311"}], f"공시 목록: {rows}")
    pages = []
    def fake_get(url, data):   # 100건이 꽉 찬 쪽 다음 쪽까지 본다(PR #226 리뷰 — 2쪽 뒤 실적 공시를 '없음'으로 놓치지 않게)
        pages.append(data["currentPage"])
        n = fd.PAGE_SIZE if data["currentPage"] == 1 else 1
        return "".join(row.replace("20261111800311", f"2026111180{data['currentPage']}{i:03d}") for i in range(n))
    got = fd.search("NC", get=fake_get)
    expect(pages == [1, 2] and len(got) == fd.PAGE_SIZE + 1, f"공시 여러 쪽: {pages} {len(got)}")
    one = 'viewDoc(original.rcpNo, original.dcmNo);\n viewDoc("20261111800311", "11649155", "0", "0", "0", "HTML", "");'
    expect(fd.toc_of(one) == [("본문", ("20261111800311", "11649155", "0", "0", "0", "HTML"))], "한 장짜리 공시 첫 문서")
    tree = "".join(f"node1['text'] = \"{t}\";\n node1['id'] = \"{i}\";\n node1['rcpNo'] = \"20261116002195\";\n node1['dcmNo'] = \"11662619\";\n"
                   f" node1['eleId'] = \"{i}\";\n node1['offset'] = \"{i * 10}\";\n node1['length'] = \"5\";\n node1['dtd'] = \"dart4.xsd\";\n"
                   for i, t in ((1, "분 기 보 고 서"), (2, "I. 회사의 개요")))
    toc = fd.toc_of(tree)
    expect([t for t, _ in toc] == ["분 기 보 고 서", "I. 회사의 개요"] and toc[1][1][2:4] == ("2", "20"), f"긴 보고서 목차: {toc}")
    text = fd.text_of("<table><tr>\n<td>매출액</td>\n<td>686,485</td></tr></table><script>x</script>")
    expect(text == "매출액 | 686,485", f"표 한 줄: {text!r}")
    from edith.style import is_primary
    expect(is_primary("https://dart.fss.or.kr/dsaf001/main.do?rcpNo=20261111800311"), "DART 주소가 원문으로 세지지 않는다")
    return "목록·목차·본문 표"


def t_comment_dm():
    """댓글 키워드 → 구독 링크 DM(2026-11-02): 짧은 키워드 댓글만 잡고, 우리 댓글·7일 지난 댓글은 건너뛰고, DM(비공개 답장)+공개 답글을
    한 번만 하고, 같은 사람은 공개 답글만, DM 권한이 없으면 공개 답글로 안내하고, 댓글 사정 오류·호출 한도를 가르고,
    기록에는 해시·숫자만 남기고(아이디·이름·댓글 글 없음), 토큰이 없으면 네트워크 없이 0. 캡션 DM 약속은 켠 날짜 이후 호에만."""
    import datetime as _dt
    import comment_dm as cd
    from edith import site as _site
    s = cd.settings()
    expect({"에디트", "구독"} <= set(s["keywords"]), f"키워드: {s['keywords']}")
    url = cd.subscribe_url(s)
    expect(url.endswith("/subscribe.html?ref=ig-dm") and re.fullmatch(r"[a-z0-9_-]{1,14}", s["link_ref"]), f"구독 링크·경로 이름: {url}")
    for t, want in [("에디트!!", True), ("구 독 해요🙏", True), ("에디트", True), ("좋아요", False), ("", False),
                    ("에디트 매일 아침 잘 보고 있어요 오늘 내용 특히 좋았습니다", False)]:
        expect(cd.matches(t, s) is want, f"키워드 판정 {t!r} → {not want}")
    text = cd.dm_text(s, "2026-11-02")
    from edith.common import send_time_ko as _when
    expect(url in text and _when(load_config()["send_time_kst"]).replace("오전 ", "") in text and "8시 30분" not in text
           and "무료" in text and "수신 거부" in text, f"DM 글(발송 시각은 지금 설정대로): {text}")
    KST = _dt.timezone(_dt.timedelta(hours=9))
    now = _dt.datetime(2026, 11, 2, 12, 0, tzinfo=KST)
    me = {"id": "900", "username": "edit.h.kr"}

    def ts(days_ago):
        return (now - _dt.timedelta(days=days_ago)).astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000")

    comments = {"m1": [
        {"id": "c-own", "text": "에디트", "timestamp": ts(1), "from": {"id": "900", "username": "edit.h.kr"}},
        {"id": "c-a1", "text": "에디트!", "timestamp": ts(1), "from": {"id": "u-a", "username": "user_a"}},
        {"id": "c-a2", "text": "구독", "timestamp": ts(0.5), "from": {"id": "u-a", "username": "user_a"}},
        {"id": "c-old", "text": "에디트", "timestamp": ts(8), "from": {"id": "u-b", "username": "user_b"}},
        {"id": "c-chat", "text": "오늘 카드 좋네요", "timestamp": ts(1), "from": {"id": "u-c", "username": "user_c"}},
        {"id": "c-d", "text": "구독이요", "timestamp": ts(0.2), "from": {"id": "u-d", "username": "user_d"},
         "replies": {"data": [{"id": "r1", "from": {"id": "900", "username": "edit.h.kr"}}]}}]}

    class Fake:
        def __init__(self, dm_error=None):
            self.calls, self.dm_error = [], dm_error

        def call(self, method, path, **params):
            self.calls.append((method, path, params))
            if path == "900/media":
                return {"data": [{"id": "m1", "timestamp": ts(1), "comments_count": 6},
                                 {"id": "m-old", "timestamp": ts(15), "comments_count": 3}]}
            if path.endswith("/comments"):
                expect(path == "m1/comments", f"창 밖 게시물 댓글을 읽었다: {path}")
                return {"data": comments["m1"]}
            if path == "900/messages":
                if self.dm_error:
                    raise self.dm_error
                return {"recipient_id": "x", "message_id": "y"}
            if path.endswith("/replies"):
                return {"id": "r"}
            raise AssertionError(f"모르는 호출 {method} {path}")

    def run(fake, st):
        with contextlib.redirect_stdout(io.StringIO()):
            return cd.process(fake, me, now, st, s, log=lambda *_: None)

    st = cd.load_state(Path("/nonexistent/state.json"))
    f = Fake()
    expect(run(f, st) == 3, "키워드 댓글 3건(a1·a2·d)을 처리해야 한다")
    dms = [c for c in f.calls if c[1] == "900/messages"]
    expect([json.loads(c[2]["recipient"])["comment_id"] for c in dms] == ["c-a1", "c-d"], f"DM 대상: {dms}")
    expect(url in json.loads(dms[0][2]["message"])["text"], "DM 에 구독 링크가 없다")
    replies = [(c[1], c[2]["message"]) for c in f.calls if c[1].endswith("/replies")]
    expect([r[0] for r in replies] == ["c-a1/replies", "c-a2/replies"], f"공개 답글(우리 답글 있는 c-d 는 건너뜀): {replies}")
    expect(replies[0][1] in cd.REPLY_SENT and replies[1][1] in cd.REPLY_REPEAT, f"답글 문구: {replies}")
    expect(st["dm"]["ok"] is True and st["daily"]["2026-11-02"] == {"matched": 3, "dm": 2, "reply": 2, "failed": 0}, f"기록: {st['dm']} {st['daily']}")
    dump = json.dumps(st, ensure_ascii=False)
    expect(not any(x in dump for x in ("user_a", "u-a", "c-a1", "에디트", "구독")), "기록에 아이디·이름·댓글 글이 남았다")
    f2 = Fake()
    expect(run(f2, st) == 0 and not [c for c in f2.calls if c[0] == "POST"], "같은 댓글을 두 번 처리했다")

    st = cd.load_state(Path("/nonexistent/state.json"))
    f = Fake(cd.ApiError(403, 10, None, "Application does not have permission for this action"))
    run(f, st)
    expect(len([c for c in f.calls if c[1] == "900/messages"]) == 1, "권한이 없으면 DM 을 한 번만 시도해야 한다")
    fb = [c[2]["message"] for c in f.calls if c[1].endswith("/replies")]
    expect(len(fb) == 2 and all(m in cd.REPLY_FALLBACK for m in fb), f"권한 없을 때 공개 답글 안내: {fb}")
    expect(st["dm"]["ok"] is False and not st["users"], f"권한 없음 기록: {st['dm']}")

    st = cd.load_state(Path("/nonexistent/state.json"))
    f = Fake(cd.ApiError(400, 10, 2534022, "outside of allowed window"))
    run(f, st)
    expect(st["dm"]["ok"] is None and st["daily"]["2026-11-02"]["failed"] == 3, f"댓글 사정 오류를 권한 문제로 봤다: {st['dm']} {st['daily']}")
    expect(cd.kind_of(cd.ApiError(400, 4)) == "retry" and cd.kind_of(cd.ApiError(400, 190)) == "token"
           and cd.kind_of(cd.ApiError("접속 실패", transient=True)) == "retry" and cd.kind_of(cd.ApiError(503)) == "retry"
           and cd.kind_of(cd.ApiError(500, 2)) == "retry" and cd.kind_of(cd.ApiError(400, 100, 2018001)) == "comment", "오류 종류")
    st = cd.load_state(Path("/nonexistent/state.json"))
    run(Fake(cd.ApiError("접속 실패", message="DNS", transient=True)), st)
    expect(not st["handled"] and "2026-11-02" not in st["daily"], "접속 실패면 처리 표시 없이 다음 실행으로 넘겨야 한다(Codex 리뷰)")
    st = cd.load_state(Path("/nonexistent/state.json"))
    run(Fake(cd.ApiError(400, 4, None, "limit")), st)
    expect(not st["handled"] and "2026-11-02" not in st["daily"], "호출 한도면 처리 표시 없이 다음 실행으로 넘겨야 한다")

    class ReplyLimited(Fake):       # DM 권한 없음 + 공개 답글도 호출 한도 → 다음 실행에 다시(Codex 리뷰)
        def call(self, method, path, **params):
            if path.endswith("/replies") and self.dm_error:
                self.calls.append((method, path, params))
                raise cd.ApiError(400, 4, None, "limit")
            return super().call(method, path, **params)
    st = cd.load_state(Path("/nonexistent/state.json"))
    run(ReplyLimited(cd.ApiError(403, 10, None, "no permission")), st)
    expect(not st["handled"] and "2026-11-02" not in st["daily"], f"공개 답글이 호출 한도면 다음 실행에 다시 해야 한다: {st}")
    f = Fake()
    run(f, st)
    expect(len([c for c in f.calls if c[0] == "POST"]) == 4, "호출 한도 뒤 다음 실행에서 처리하지 않았다")

    class SentThenLimited(Fake):    # DM 은 나갔는데 공개 답글이 호출 한도 → DM 은 기록(두 번 보내지 않게)
        def call(self, method, path, **params):
            if path.endswith("/replies"):
                raise cd.ApiError(400, 4, None, "limit")
            return super().call(method, path, **params)
    st = cd.load_state(Path("/nonexistent/state.json"))
    run(SentThenLimited(), st)
    expect([v["dm"] for v in st["handled"].values()] == [True] and st["daily"]["2026-11-02"]["dm"] == 1, f"보낸 DM 기록: {st}")

    cpages = {f"https://next/c{i}": {"data": [{"id": f"x{i}-{j}", "text": "좋아요", "timestamp": ts(1), "from": {"id": f"v{i}{j}"}}
                                          for j in range(50)], "paging": {"next": f"https://next/c{i + 1}"}} for i in range(1, 5)}
    cpages["https://next/c5"] = {"data": [{"id": "late", "text": "에디트", "timestamp": ts(0.1), "from": {"id": "u-late"}}]}

    class ManyComments(Fake):       # 앞 네 장은 일반 댓글, 다섯째 장에 키워드 댓글(Codex 리뷰)
        def call(self, method, path, **params):
            if path == "m1/comments":
                self.calls.append((method, path, params))
                return {"data": [], "paging": {"next": "https://next/c1"}}
            if path in cpages:
                return cpages[path]
            return super().call(method, path, **params)
    f = ManyComments()
    run(f, cd.load_state(Path("/nonexistent/state.json")))
    expect([json.loads(c[2]["recipient"])["comment_id"] for c in f.calls if c[1] == "900/messages"] == ["late"],
           "다섯째 장 이후 키워드 댓글을 못 읽었다")

    pages = {"900/media": {"data": [{"id": f"p{i}", "timestamp": ts(i * 0.4), "comments_count": 1} for i in range(30)],
                           "paging": {"next": "https://graph.instagram.com/v23.0/next1"}},
             "https://graph.instagram.com/v23.0/next1": {"data": [{"id": "p30", "timestamp": ts(13), "comments_count": 2},
                                                                  {"id": "p31", "timestamp": ts(15), "comments_count": 2}],
                                                         "paging": {"next": "https://graph.instagram.com/v23.0/next2"}}}

    class Paged:
        def call(self, method, path, **params):
            expect(path in pages, f"창 밖까지 다음 장을 읽었다: {path}")
            return pages[path]
    ids = [m["id"] for m in cd.recent_media(Paged(), "900", now, s)]
    expect(len(ids) == 31 and ids[-1] == "p30", f"14일 안 게시물을 다음 장까지 모두 읽어야 한다: {len(ids)} {ids[-2:]}")

    st = {"handled": {"a": {"d": "2026-10-20"}, "b": {"d": "2026-11-01"}}, "users": {"x": "2026-09-01", "y": "2026-10-30"},
          "dm": {"ok": None}, "daily": {"2026-08-01": {}, "2026-11-01": {}}}
    cd.prune(st, _dt.date(2026, 11, 2), s)
    expect(list(st["handled"]) == ["b"] and list(st["users"]) == ["y"] and list(st["daily"]) == ["2026-11-01"], f"오래된 기록 정리: {st}")

    saved = cd.Api.call, dict(os.environ)
    cd.Api.call = lambda *a, **k: (_ for _ in ()).throw(AssertionError("토큰 없이 네트워크를 썼다"))
    try:
        os.environ.pop("IG_ACCESS_TOKEN", None)
        with contextlib.redirect_stdout(io.StringIO()):
            expect(cd.main([]) == 0, "토큰이 없을 때 0 으로 끝나지 않았다")
    finally:
        cd.Api.call = saved[0]
        os.environ.clear()
        os.environ.update(saved[1])

    cfg = load_config()
    expect(cfg["instagram"].get("dm_auto_reply_from") is None or _site.dm_line(cfg["instagram"]["dm_auto_reply_from"]),
           "dm_auto_reply_from 날짜 호에 DM 약속이 없다")
    real = _site.load_config
    try:
        _site.load_config = lambda: {**cfg, "instagram": {**cfg["instagram"], "dm_auto_reply_from": "2026-11-05"}}
        expect(_site.dm_line("2026-11-04") is None and "'에디트'" in (_site.dm_line("2026-11-05") or "")
               and _site.dm_line("2026-11-06-weekly", short=True), "DM 약속은 켠 날짜 이후 호에만")
        _site.load_config = lambda: {**cfg, "instagram": {**cfg["instagram"], "dm_auto_reply_from": None}}
        expect(_site.dm_line("2026-12-01") is None, "날짜가 없으면 약속하지 않는다")
        _site.load_config = lambda: {**cfg, "instagram": {**cfg["instagram"], "dm_auto_reply_from": "2026-11-05",
                                                          "dm_auto_reply_until": "2026-11-20"}}
        expect(_site.dm_line("2026-11-20") and _site.dm_line("2026-11-21") is None, "끈 날짜(until) 뒤 호에는 약속하지 않는다")
    finally:
        _site.load_config = real
    igc = cfg["instagram"]
    expect(igc.get("comment_dm", {}).get("enabled", True) or not igc.get("dm_auto_reply_from") or igc.get("dm_auto_reply_until"),
           "자동 답장을 껐는데(comment_dm.enabled=false) DM 약속이 끝나지 않는다 — dm_auto_reply_until 에 마지막 날짜를 넣을 것")
    wf = (ROOT / ".github" / "workflows" / "comment-dm.yml").read_text(encoding="utf-8")
    expect("secrets.IG_ACCESS_TOKEN" in wf and "git add automation/comment_dm" in wf and "if: always()" in wf, "댓글 DM 워크플로")
    import collect_metrics as _cm
    expect("ig-dm" in Path(_cm.__file__).read_text(encoding="utf-8"), "성과표 구독 경로 이름에 ig-dm 이 없다")
    # probe 진단(2026-11-02 '댓글 있는 게시물 16개·읽은 댓글 0개') — 게시물마다 댓글 수·두 가지 읽기 개수·응답 칸 이름만, 아이디는 기록에 없다
    class Blind:
        def call(self, method, path, **params):
            if path == "900/media":
                return {"data": [{"id": "m1", "timestamp": ts(1), "comments_count": 4, "media_product_type": "REELS"}]}
            if path == "m1/comments":
                return {"data": []}
            if path == "m1":
                return {"id": "m1", "comments_count": 4}
            if path == "900/conversations":
                return {"data": []}
            raise AssertionError(f"probe 가 모르는 호출 {method} {path}")
    st_p = cd.load_state(Path("/nonexistent/state.json"))
    logs = []
    acct = cd.account({"id": "app-scoped-1", "user_id": "900", "username": "edit.h.kr"})   # main() 이 GET me 응답을 바꾸는 그대로(Codex 리뷰)
    expect(acct["id"] == "900" and acct["raw_id"] == "app-scoped-1" and acct["user_id"] == "900"
           and cd.account({"id": "900", "username": "x"})["id"] == "900", f"GET me 응답 정리가 틀린다: {acct}")
    import inspect as _inspect
    expect("me = account(me)" in _inspect.getsource(cd.main), "main() 이 account() 로 계정 정보를 만들지 않는다")
    cd.probe(Blind(), acct, now, st_p, s, log=logs.append)
    pr = st_p["probe"]
    expect(pr["blind"] and pr["comments"] == 0 and pr["rows"] == [{"type": "REELS", "count": 4, "read": 0, "keys": ["data"],
                                                                   "alt": 0, "alt_keys": ["comments_count"]}]
           and pr["messages"] == {"ok": True} and pr["ids"] == {"has_user_id": True, "same": False}, f"probe 진단 기록이 틀린다: {pr}")
    expect("m1" not in json.dumps(pr) and any("하나도 못 읽는다" in x for x in logs), "probe 기록에 게시물 아이디가 남았거나 원인 안내가 없다")
    return f"키워드 {', '.join(s['keywords'])} · 링크 ref={s['link_ref']}"


def t_clone_voice():
    """릴스 Hana 목소리 복제(2026-11-16 — 운영자 '첫 번째 목소리는 똑같네, 릴스 절차에 넣어줘'): 무거운 모델 없이 도는 부분만 —
    복제할 줄 고르기(Hana 만, 이미 있는 줄은 건너뜀, --only), 후보 고르기(받아쓰기 95% 넘는 것 중 목소리가 가장 같은 것),
    참고 녹음이 저장소에 있고 그날 brief 에 원고가 있는지."""
    sys.path.insert(0, str(AUTOMATION / "pilots" / "ai_reel"))
    import clone_voice as cvm
    expect(cvm.CLONE_WHO == ("hana", "knox"), f"복제 목소리가 운영자가 '똑같다'고 한 Hana·Knox 가 아니다: {cvm.CLONE_WHO}")
    c = [{"path": "a", "heard": 0.97, "cos": 0.80}, {"path": "b", "heard": 0.96, "cos": 0.88}, {"path": "c", "heard": 0.90, "cos": 0.95}]
    expect(cvm.pick(c)["path"] == "b", "받아쓰기 95% 넘는 후보 중 목소리가 가장 같은 것을 고르지 않는다")
    expect(cvm.pick([{"path": "x", "heard": 0.9, "cos": 0.9}, {"path": "y", "heard": 0.93, "cos": 0.7}])["path"] == "y",
           "모두 95% 미만일 때 받아쓰기가 가장 나은 후보를 고르지 않는다")
    with tempfile.TemporaryDirectory() as tmp:
        have = Path(tmp) / "have.mp3"
        have.write_bytes(b"x")
        lines = [{"who": "knox", "file": "stems/i1.mp3", "path": Path(tmp) / "i1.mp3"},
                 {"who": "hana", "file": "stems/i2.mp3", "path": Path(tmp) / "i2.mp3"},
                 {"who": "hana", "file": "stems/have.mp3", "path": have}]
        got = [x["file"] for x in cvm.targets(lines)]
        expect(got == ["stems/i1.mp3", "stems/i2.mp3"], f"복제할 줄이 Hana·Knox 의 아직 없는 줄이 아니다: {got}")
        got = [x["file"] for x in cvm.targets(lines, who=("hana",))]
        expect(got == ["stems/i2.mp3"], f"who 로 목소리를 고르지 못한다: {got}")
        got = [x["file"] for x in cvm.targets(lines, only="have")]
        expect(got == ["stems/have.mp3"], f"--only 로 고른 줄을 다시 녹음하지 않는다: {got}")
    for who in cvm.REFS:
        for path, text in cvm.ref_items(who):
            expect(Path(path).exists(), f"참고 녹음이 저장소에 없다: {path}")
            expect(text and not cvm.tts.ROUGH.search(text), f"참고 녹음 원고가 비었거나 숫자·영문이 있다: {path} '{text}'")
    expect(cvm.REQ.exists(), "목소리 복제 패키지 목록(voice_clone_requirements.txt)이 없다")
    # 생생함(11/16 운영자 '높낮이·강조·악센트'): 받아쓰기를 넘는 후보 중 억양 폭이 하한을 넘는 것을 먼저 고른다
    c = [{"path": "flat", "heard": 0.98, "cos": 0.92, "range": 5.0}, {"path": "lively", "heard": 0.96, "cos": 0.86, "range": 11.0}]
    expect(cvm.pick(c, range_min=8.0)["path"] == "lively", "억양 폭이 하한을 넘는 후보를 고르지 않는다(단조로운 후보를 골랐다)")
    c = [{"path": "a", "heard": 0.97, "cos": 0.9, "range": 5.0}, {"path": "b", "heard": 0.96, "cos": 0.8, "range": 7.0}]
    expect(cvm.pick(c, range_min=8.0)["path"] == "b", "모두 하한 아래일 때 억양 폭이 가장 넓은 후보를 고르지 않는다")
    expect(cvm.plain("은행 문, <strong>삼십 분</strong> 늦게!") == "은행 문, 삼십 분 늦게!", "강세 표시를 지우지 않는다(받아쓰기·숫자 검사가 틀린다)")
    expect(not cvm.tts.ROUGH.search(cvm.plain("<strong>삼십 분</strong>")), "강세 표시가 숫자·영문 검사에 걸린다")
    sys.path.insert(0, str(AUTOMATION / "pilots" / "ai_reel"))
    import qa as qam
    expect(qam.heard_ratio("내년엔 <strong>삼십 분</strong> 늦게", "내년엔 30분 늦게") >= 0.95, "qa 받아쓰기가 강세 표시를 글자로 센다")
    # 립싱크용 목소리 트랙: 줄마다 start 초에 놓고(tempo 적용) 영상 길이만큼 — episode.py 가 완성본에 놓는 자리와 같아야 입이 맞는다
    cmd = cvm.track_cmd([{"file": "stems/a.mp3", "start": 0.05}, {"file": "stems/b.mp3", "start": 3.7, "tempo": 1.1}], "/x", "/y/t.mp3", 20.0)
    fc = cmd[cmd.index("-filter_complex") + 1]
    expect("adelay=50:all=1" in fc and "adelay=3700:all=1" in fc and "atempo=1.1" in fc and "whole_dur=20.0" in fc,
           f"목소리 트랙의 줄 자리·tempo·길이가 brief 와 다르다: {fc}")
    expect(cmd[-1] == "/y/t.mp3" and "/x/stems/b.mp3" in cmd, "목소리 트랙 입력·출력 경로가 틀렸다")
    # 완성본과 같은 쉼 줄이기(11/16 Codex P2): 11/07~ 회차는 트랙에도 줄인 파일을 쓴다 — 아니면 쉼 뒤의 말이 완성본과 어긋난다
    seen = []
    got = cvm.track_voices({"date": "2026-11-17", "voices": [{"file": "stems/a.mp3", "start": 0.05}]}, "/x", "/t",
                           cap=lambda src, dst: (seen.append(str(src)), dst)[1])
    expect(seen == ["/x/stems/a.mp3"] and got[0]["file"] == "/t/track_voice0.wav" and got[0]["start"] == 0.05,
           f"목소리 트랙이 완성본과 같은 쉼 줄이기를 하지 않는다: {seen} {got}")
    got = cvm.track_voices({"date": "2026-11-17", "pause_cap": False, "voices": [{"file": "stems/a.mp3", "start": 1}]}, "/x", "/t",
                           cap=lambda src, dst: dst)
    expect(got[0]["file"] == "stems/a.mp3", "pause_cap false 인 회차인데 쉼을 줄였다")


def t_tts():
    """릴스 목소리 녹음(2026-11-15 힉스필드 대체 — 무료 edge-tts): 줄마다 목소리·말투 배정, 표시('[excited]') 지우기,
    잘못된 줄(숫자·영문이 남은 원고, brief 폴더 밖 파일 이름, 빈 원고) 막기, 길이가 칸보다 길 때 tempo 권고 — 네트워크 없이 돈다.
    녹음 파일의 모양(mp3·24kHz·모노)과 앞뒤 무음 자르는 필터가 qa.py 와 같은지는 값으로 본다(둘이 다르면 싱크가 틀어진다)."""
    sys.path.insert(0, str(AUTOMATION / "pilots" / "ai_reel"))
    import qa
    import tts
    expect(tts.strip_tags("[excited] 사지 마 가게!") == "사지 마 가게!", "tts 칸의 '[excited]' 표시를 지우지 않는다(edge-tts 가 표시를 소리로 읽는다)")
    expect(tts.strip_tags("표시 없음") == "표시 없음", "표시가 없을 때 원고를 바꾼다")
    # 기본 배정 — 0초 여는 줄 Knox·open, 주제 줄 Hana·bright, 끝인사(이름에 bye) Hana·hello
    a = tts.resolve({}, 0, 6)
    b = tts.resolve({"file": "stems/i3_x.mp3"}, 2, 6)
    c = tts.resolve({"file": "stems/i_bye_save.mp3"}, 5, 6)
    expect(a[0] == "knox" and a[1] == "open", f"0초 여는 줄이 Knox·open 이 아니다: {a[:2]}")
    expect(b[0] == "hana" and b[1] == "bright", f"주제 줄이 Hana·bright 가 아니다: {b[:2]}")
    expect(c[0] == "hana" and c[1] == "hello", f"끝인사 줄이 Hana·hello 가 아니다: {c[:2]}")
    d = tts.resolve({"who": "Knox", "style": "urgent"}, 3, 6)
    expect(d[0] == "knox" and d[1] == "urgent", f"적은 목소리·말투를 쓰지 않는다: {d[:2]}")
    e = tts.resolve({"who": "없는이름"}, 0, 6)
    expect(e[2] == tts.VOICES["knox"]["edge"], f"모르는 who 에서 기본 목소리로 돌아오지 않는다: {e}")
    f = tts.resolve({"who": "ko-KR-SunHiNeural"}, 1, 6)
    expect(f[2] == "ko-KR-SunHiNeural", "edge-tts 목소리 이름을 그대로 적은 줄을 쓰지 않는다")
    expect(tts._shift("+2%", "+4", "%") == "+6%" and tts._shift("+8Hz", "-2", "Hz") == "+6Hz"
           and tts._shift("+0%", "-4", "%") == "-4%", "말투를 목소리 기본값에 더하지 못한다")
    expect(all(v["edge"].startswith("ko-KR-") or v["edge"].endswith("MultilingualNeural") for v in tts.VOICES.values()),
           "한국어를 읽지 못하는 목소리가 섞었다(ko-KR 또는 Multilingual 만)")
    expect(tts.VOICES["hana"]["edge"] == "en-US-EmmaMultilingualNeural" and tts.VOICES["knox"]["edge"] == "en-US-BrianMultilingualNeural",
           "기존 릴스 목소리에 맞춰 둔 기본 목소리(Emma·Brian, 11/15 분석)가 바뀌었다 — 바꿀 거면 샘플을 다시 만들어 운영자에게 확인받는다")
    # 녹음 파일의 모양과 무음 자르기 — episode.py·qa.py 가 보는 것과 같아야 한다
    expect(tts.SPEC["codec"] == "mp3" and tts.SPEC["sample_rate"] == 24000 and tts.SPEC["channels"] == 1,
           f"녹음 모양(모노 24kHz mp3)이 바뀌었다: {tts.SPEC}")
    expect(tts.TRIM_AF == qa.TRIM_AF, "앞뒤 무음 자르는 필터가 qa.py 와 다르다 — 길이를 잘못 재 싱크가 틀어진다")
    # 막을 것
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        bad = tts.problems(base, [{"i": 0, "file": "stems/a.mp3", "path": base / "stems/a.mp3", "say": "네이버가 1조원", "text": ""},
                                  {"i": 1, "file": "../out.mp3", "path": base.parent / "out.mp3", "say": "밖", "text": ""},
                                  {"i": 2, "file": "stems/b.wav", "path": base / "stems/b.wav", "say": "", "text": ""}])
        expect(any("숫자" in x for x in bad), f"tts 에 숫자·영문이 남은 줄을 막지 않는다: {bad}")
        expect(any("밖" in x for x in bad), f"brief 폴더 밖 파일 이름을 막지 않는다: {bad}")
        expect(any("비었다" in x for x in bad), f"원고가 빈 줄을 막지 않는다: {bad}")
        expect(tts.problems(base, []), "voices 칸이 비었는데 막지 않는다")
        expect(not tts.problems(base, [{"i": 0, "file": "stems/a.mp3", "path": base / "stems/a.mp3", "say": "사지 마 가게", "text": ""}]),
               "멀쩡한 줄을 막는다")
    # 길이 → tempo 권고(칸보다 길 때만, 1.2 로도 안 되면 대사를 줄인다)
    need, how = tts.tempo_hint(3.6, 3.0)
    expect(need == 1.2 and "tempo" in how, f"칸보다 긴 줄에 tempo 를 권하지 않는다: {(need, how)}")
    expect(tts.tempo_hint(2.5, 3.4)[0] is None, "칸에 들어가는 줄에 tempo 를 권한다")
    expect(tts.tempo_hint(5.0, 3.0)[0] is None and "대사를 줄여" in tts.tempo_hint(5.0, 3.0)[1],
           "tempo 1.2 로도 안 들어가면 대사를 줄이라고 하지 않는다")
    # brief 읽기 — file 은 brief 폴더 기준, 그 줄의 칸은 captions 의 start~end
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "brief.json"
        p.write_text(json.dumps({"date": "2026-11-16", "captions": [{"start": 0, "end": 3.46, "html": "x"}],
                                 "voices": [{"file": "stems/i1_a.mp3", "text": "오늘 아침 다섯 가지!", "tts": "[excited] 오늘 아침 다섯 가지!",
                                             "who": "knox", "style": "open"}]}, ensure_ascii=False), encoding="utf-8")
        _, base, lines = tts.load_lines(p)
        expect(len(lines) == 1 and lines[0]["slot"] == 3.46 and lines[0]["path"] == base / "stems/i1_a.mp3"
               and lines[0]["say"] == "오늘 아침 다섯 가지!" and lines[0]["who"] == "knox", f"brief 를 읽지 못한다: {lines}")
    # 저장소의 마지막 영상 회차 brief 가 그대로 녹음 가능한 모양인지(칸 이름이 바뀌면 여기서 걸린다)
    last = [p for p in sorted((AUTOMATION / "pilots" / "ai_reel").glob("2026-*/brief.json"))
            if "voices" in json.loads(p.read_text(encoding="utf-8"))][-1]
    _, base, lines = tts.load_lines(last)
    expect(not tts.problems(base, lines), f"{last.parent.name} brief 의 voices 를 녹음할 수 없다: {tts.problems(base, lines)}")
    return f"{last.parent.name} {len(lines)}줄 · 목소리 {len(tts.VOICES)}종 · 말투 {len(tts.STYLES)}종"


def t_nl_plus():
    """2026-11-22~ 운영자 '1~4번 오늘부터, 맨 위 처음 받아 보셨나요·도움이 됐다면은 빼 줘' — 시세판·평가 버튼(메일로 셈)."""
    import fetch_market
    import send_newsletter
    import tally_poll
    from edith import content as content_mod, newsletter
    site = "https://example.com/x"
    raw = json.loads((ROOT / "content" / "2026-11-21.json").read_text(encoding="utf-8"))
    raw["date"] = "2026-11-22"
    d = content_mod.prepare(raw, "2026-11-22")
    fake = {"KOSPI": [{"localTradedAt": "2026-11-22", "closePrice": "1", "fluctuationsRatio": "9"},
                      {"localTradedAt": "2026-11-20", "closePrice": "4,869.96", "fluctuationsRatio": "-5.21"}],
            "KOSDAQ": [{"localTradedAt": "2026-11-20", "closePrice": "645.68", "fluctuationsRatio": "-5.71"}],
            ".INX": [{"localTradedAt": "2026-11-21T16:35:54-05:00", "closePrice": "6,910.39", "fluctuationsRatio": "0.00"}],
            ".IXIC": [{"localTradedAt": "2026-11-21T17:15:59-05:00", "closePrice": "22,617.73", "fluctuationsRatio": "+1.20"}]}
    m = fetch_market.fetch("2026-11-22", getter=lambda url: next(v for k, v in fake.items() if f"/{k}/" in url))
    expect([r["value"] for r in m["rows"]] == ["4,869.96", "645.68", "6,910.39", "22,617.73"]
           and m["asof"] == "11/20(금) 마감 · 미국은 현지 11/21(토) 종가 · 네이버 증권",
           f"시세판은 발행일 전날까지의 종가만 — {m}")
    d["market"] = m
    nl = newsletter.render(d, site, 10)
    expect("처음 받아 보셨나요" not in nl and "도움이 됐다면" not in nl, "11/22 호부터 맨 위 전달 상자를 뺀다(운영자)")
    expect("4,869.96" in nl and "▼5.21%" in nl and "▲1.20%" in nl and "S&amp;P 500" in nl and "11/20(금) 마감" in nl, "시세판 4칸·등락 화살표·기준 날짜")
    expect("카톡·링크로 친구에게 추천하기" in nl and "EDIT H 구독하기" in nl, "구독·전달 길은 맨 아래 버튼에 남는다")
    good, meh = newsletter.rate_links(site, "2026-11-22")
    expect(good in nl and meh in nl and "오늘 레터, 어땠어요?" in nl, "맨 끝 '좋았어요/아쉬웠어요'")
    del d["market"]
    expect("네이버 증권" not in newsletter.render(d, site, 10), "시세를 못 받은 날은 시세판만 빠진다")
    mail = send_newsletter.poll_links(nl, site, "me@example.com")
    expect("rate.html" not in mail and "mailto:me@example.com?subject=%5BEDIT%20H%20RATE%202026-11-22%5D%20" in mail,
           "메일로 나갈 때 평가 버튼은 평가 메일(mailto)로 바뀐다")
    expect(tally_poll.rate_of("[EDIT H RATE 2026-11-22] 좋았어요", "2026-11-22") == "good"
           and tally_poll.rate_of("Re: [EDIT H RATE 2026-11-22] 아쉬웠어요", "2026-11-22") == "meh"
           and tally_poll.rate_of("[EDIT H RATE 2026-11-21] 좋았어요", "2026-11-22") is None, "평가 메일 제목 읽기")
    old = content_mod.load("2026-11-21")
    expect("처음 받아 보셨나요" in newsletter.render(old, site, 10) and "rate.html" not in newsletter.render(old, site, 10),
           "지난 호(11/21)는 예전 그대로(기록)")
    expect((ROOT / "rate.html").exists(), "웹 아카이브에서 누른 평가 버튼이 갈 화면(rate.html)")


def t_h_voice_week():
    """2026-11-23~ 운영자 '5번(H 말투)·6번(이번 주 일정)' — 맨 끝 질문·맺음말을 H 말풍선으로, 월요일 '이번 주 일정' 상자."""
    from edith import content as content_mod, newsletter
    site = "https://example.com/x"
    raw = json.loads((ROOT / "content" / "2026-11-21.json").read_text(encoding="utf-8"))
    raw["date"] = "2026-11-23"
    raw["cards"]["cover"]["say"] = "이거 나만 몰랐어?"   # 11/23~ 사진 표지 혼잣말 필수(cards.COVER_H_FROM)
    raw["week_ahead"] = [{"day": "11/26(목)", "text": "한은 금통위, 올해 마지막 금리 결정"}, {"day": "11/27(금)", "text": "미국 블랙프라이데이"}]
    raw["question"]["closing"] = "저도 어제 앱을 닫았어요. 내일도 아침 8시에 찾아갈게요. — 에디터 H 드림"
    d = content_mod.prepare(json.loads(json.dumps(raw)), "2026-11-23")
    nl = newsletter.render(d, site, 10)
    expect("이번 주 일정" in nl and "11/26(목)" in nl and nl.index("오늘 챙길 것") < nl.index("이번 주 일정") < nl.index("에디터 H 노트"),
           "'이번 주 일정'은 '오늘 챙길 것' 바로 아래")
    expect("에디터 H의 질문" in nl and "저도 어제 앱을 닫았어요." in nl and "에디터 H 드림" not in nl and "border-radius:4px 16px 16px 16px" in nl,
           "질문·맺음말은 H 얼굴 + 말풍선(서명은 말풍선이 대신)")
    for bad, why in (([{"day": "11월 26일", "text": "금통위"}, {"day": "11/27(금)", "text": "x"}], "날짜 꼴"),
                     ([{"day": "11/26(목)", "text": "금통위"}], "2줄 미만"),
                     ([{"day": "11/26(목)", "text": "가" * 31}, {"day": "11/27(금)", "text": "x"}], "30자 넘음")):
        r = json.loads(json.dumps(raw))
        r["week_ahead"] = bad
        try:
            content_mod.prepare(r, "2026-11-23")
            expect(False, f"week_ahead {why} 를 막아야 한다")
        except content_mod.ContentError:
            pass
    expect("소식을 정리했어요" not in nl and "한 줄 덧붙여" not in nl and nl.count("답장으로") == 1,
           "끝부분 되풀이 없음 — 맨 위 목차와 같은 '10가지 정리' 줄·두 번째 답장 부탁을 뺀다")
    d["market"] = {"rows": [{"name": "코스피", "value": "4,869.96", "pct": -5.21}], "asof": "x"}
    d["cards"]["deep"]["chart"] = {"points": [{"label": "코스피", "value": 5.21}, {"label": "업종 A", "value": 9.9}]}
    expect([x[:2] for x in newsletter.repeated_numbers(d)] == [("코스피", "5.21")], "그래프가 시세판·큰 숫자와 같은 숫자면 빌드가 알린다")
    d21 = content_mod.load("2026-11-21")
    expect(newsletter.todo_repeats(d21)[:1] == ["월요일 장 전, 내 계좌 속 반도체·미국 기술주 비중 보기"]
           and not newsletter.todo_repeats({"todo": ["21·22일 성수동 매장에서 수험표 보여 주기"], "all_items": [{"takeaway": "독감 검사부터 받아 봐요"}]}),
           "'오늘 챙길 것'이 '그래서 뭐가 달라져?'를 그대로 옮기면 빌드가 알린다(11/21 호 실제 사례)")
    old = content_mod.load("2026-11-21")
    expect("에디터 H의 질문" not in newsletter.render(old, site, 10), "지난 호(11/21)는 예전 질문 모양 그대로")


def t_weekday_boxes():
    """요일 칸(월요일 week_ahead·금요일 quiz)이 말없이 빠지면 빌드가 알린다 — 12/07·12/28 월요일, 12/11·12/18·12/25 금요일 호가 그랬다(2026-12-29).
    메일 양식이 바뀌어도 원고에 넣은 칸은 메일에 나와야 한다 — 12/07 양식 E 부터 week_ahead 를 그리는 자리가 없었다."""
    from edith import content, newsletter
    read = lambda day, **k: {**json.loads((ROOT / "content" / f"{day}.json").read_text(encoding="utf-8")), **k}
    for day, key in (("2026-12-28", "week_ahead"), ("2026-12-25", "quiz")):
        got = content.box_notes(read(day))
        expect(len(got) == 1 and got[0].startswith("⚠") and f"({key})" in got[0] and f"{key}_reason" in got[0], f"{day} 호에서 빠진 칸을 알리지 않는다: {got}")
        expect(content.box_notes(read(day, **{key: [1]})) == [], f"{day} 호에 칸이 있는데 없다고 알린다")
        expect(content.box_notes(read(day, **{f"{key}_reason": "정해진 일이\n한 가지뿐"})) == [f"↘ '{content.WEEKDAY_BOXES[key][2]}' 비움: 정해진 일이 한 가지뿐"], "비운 까닭을 적어도 경고하거나 까닭을 안 보여 준다")
        expect(content.box_notes(read(day, rewind=True)) == [], "예비 호에 요일 칸을 넣으라고 한다")
    expect(content.box_notes(read("2026-11-23")) == [] and content.box_notes(read("2026-12-04")) == [] and content.box_notes(read("2026-12-23")) == [], "칸이 있는 호나 다른 요일에도 알린다")
    expect("content.box_notes(d)" in (AUTOMATION / "build_issue.py").read_text(encoding="utf-8"), "빌드가 빠진 요일 칸을 알리지 않는다")
    week = [{"day": "12/30(수)", "text": "올해 마지막 거래일"}, {"day": "12/31(목)", "text": "증시 휴장"}]
    quiz = {"questions": [{"date": "2026-12-24", "q": f"질문 {i}", "options": ["가", "나", "다"], "answer": 1, "why": "그 호에 실린 사실"} for i in range(5)]}
    for day, later, box, marks in (("2026-12-28", "2027-12-27", {"week_ahead": week, "todo": ["연차 남은 날 세기"]}, ("오늘 챙길 것", "이번 주 일정", "12/30(수)", "증시 휴장")),
                                   ("2026-12-25", "2027-12-31", {"quiz": quiz}, ("금요일 퀴즈", "Q1 · 12/24 호", "질문 0"))):
        with_box, without = (content.prepare(read(day, **x), day) for x in (box, {}))
        for on in (day, later):   # later: 앞으로 바뀔 양식(날짜로 켠다)도 이 칸을 그려야 한다
            got, bare = (newsletter.render(dict(d, date=on), "https://example.com/x", 10) for d in (with_box, without))
            at = [got.find(m) for m in marks]
            expect(-1 not in at and at == sorted(at), f"{on} 양식 메일에 {list(box)[0]} 칸이 안 나오거나 자리가 바뀌었다: {dict(zip(marks, at))}")
            expect("이번 주 일정" not in bare and "금요일 퀴즈" not in bare, f"{on}: 원고에 없는 요일 칸이 메일에 나온다")
            expect("이번 주 5문제" not in got, f"{on}: 편지 양식 퀴즈에 옛 칩이 다시 나온다(구분선에 붙어 그려진다)")


def t_no_daily_promise():
    """구독 안내에서 '매일'을 뺀다 — 만들지 못한 날은 쉰다(12/24~). 인스타 카드와 캡션은 저장 시험(E36)이 끝난 다음 호부터라, 시험 날짜를 늘리면 함께 늦춰진다."""
    from edith import cards, common, content, site
    end = parse_date(common.SAVE_AB_UNTIL)
    d = content.load("2026-12-27")
    for i in (-1, 0, 1, 2, 3):   # 문구 두 가지를 날마다 번갈아 쓴다
        day = (end + dt.timedelta(days=i)).isoformat()
        for line in (site._cta_up(dict(d, date=day)), cards.follow_line(dict(d, date=day), "8시", 10)):
            expect("아침 8시" in line and ("매일" in line) == (i <= 0), f"{day} 구독 안내가 {'그대로여야' if i <= 0 else '매일을 빼야'} 한다: {line}")
    for f in ("article_reel.py", "hook_reel.py", "window_reel.py", "evening_cards.py"):
        expect("매일 아침" not in (AUTOMATION / f).read_text(encoding="utf-8"), f"{f} 이 '매일 아침'을 약속한다")
    for f in sorted((ROOT / "gift").glob("*.html")):
        expect("매일 아침" not in f.read_text(encoding="utf-8"), f"gift/{f.name} 이 '매일 아침'을 약속한다")


def t_git_stall():
    """게시 작업이 말 없는 GitHub 연결 하나에 몇 시간 붙잡히지 않는지 — 2026-12-29 08:58 게시 실행이 checkout 에서 25분 멈춰 게시 줄을 막았다."""
    for name in ("send-newsletter", "post-instagram", "post-threads", "evening", "reels"):
        head = (ROOT / ".github" / "workflows" / f"{name}.yml").read_text(encoding="utf-8").split("\njobs:")[0]
        limit, sec = (re.search(rf"(?m)^  GIT_HTTP_LOW_SPEED_{k}: (\d+)", head) for k in ("LIMIT", "TIME"))
        # checkout 은 길어도 116초 걸렸다(최근 594번) — 그보다 짧으면 멀쩡한 연결을 끊을 수 있다
        expect(limit and int(limit[1]) > 0 and sec and 120 <= int(sec[1]) <= 300, f"{name}.yml — GitHub 연결이 멈춰도 끊지 않는다(env GIT_HTTP_LOW_SPEED_*)")


def t_record_save():
    """할 일을 마치고 기록을 main 에 네 번 다 못 올리면 실패로 끝나 운영 알림이 간다. 2026-12-29 전에는 발송과 게시가 말없이 성공으로 끝났고, 다음 실행이 또 보낼 수 있었다."""
    import textwrap
    for flow, step in (("send-newsletter", "Record send"), ("post-instagram", "Record post"), ("post-threads", "Record post"), ("sync-subscribers", "Record sync position")):
        text = (ROOT / ".github" / "workflows" / f"{flow}.yml").read_text(encoding="utf-8").split(f"- name: {step}\n", 1)[1]
        script = textwrap.dedent(re.match(r"(?: {10}.*\n|\n)+", text.split("run: |\n", 1)[1])[0])
        for fails, want in ((0, (0, 1)), (3, (0, 4)), (9, (1, 4))):   # 막힌 횟수 → (끝난 값, 올려 본 횟수)
            with tempfile.TemporaryDirectory() as tmp:
                tries = Path(tmp, "tries")
                Path(tmp, "git").write_text(f'#!/bin/sh\ncase "$1" in status) echo " M x";; push) echo x >> "{tries}"; [ "$(wc -l < "{tries}")" -gt {fails} ];; esac\n', encoding="utf-8")
                Path(tmp, "sleep").write_text("#!/bin/sh\n", encoding="utf-8")
                for f in ("git", "sleep"):
                    Path(tmp, f).chmod(0o755)
                end = subprocess.run(["bash", "-e", "-c", script], cwd=tmp, env={**os.environ, "PATH": f"{tmp}:{os.environ['PATH']}"}, capture_output=True).returncode
                got = (end, len(tries.read_text(encoding="utf-8").split()))
                expect(got == want, f"{flow}.yml '{step}' — 저장이 {fails}번 막히면 {want} 이어야 한다: {got}")


def t_send_once():
    """같은 호가 같은 사람에게 두 번 가지 않는다(2026-12-29~). 발송 기록이 빠졌거나 보내다 멈춘 날, 보낸편지함을 보고 못 받은 사람에게만 보낸다. 메일함이 답하지 않으면 하던 대로 모두에게."""
    import email.header
    import imaplib
    import smtplib
    from types import SimpleNamespace
    from unittest import mock
    import send_newsletter as sn
    day, kst, pst = "2026-12-29", now_kst().tzinfo, dt.timezone(dt.timedelta(hours=-8))
    people = [f"r{i}@example.com" for i in range(12)] + ["Reader@Example.com"]
    box, st = [], {"cut": None, "bad": None, "mute": False, "opened": 0}   # 보낸편지함 [(보낸 시각, 원문)]

    class Smtp:
        def __init__(self, *a, timeout=None, **k):
            expect(timeout, "메일 서버 접속에 제한 시간이 없다")

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def login(self, *a):
            pass

        def send_message(self, msg):
            if len(box) == st["cut"]:
                raise smtplib.SMTPServerDisconnected("closed")
            if msg["To"] == st["bad"]:
                raise smtplib.SMTPRecipientsRefused({st["bad"]: (553, f"5.1.3 <{st['bad']}> ".encode() * 20)})
            box.append((st["now"], msg.as_bytes(policy=msg.policy.clone(linesep="\r\n"))))

    class Imap:   # 한국어 Gmail 꼴 — 폴더 이름은 UTF-7 로 적은 '보낸편지함', 날짜는 태평양 시각
        def __init__(self, host, port, timeout=None, **k):
            expect(timeout and timeout <= 30, "보낸편지함 접속에 제한 시간이 없다")
            st["opened"] += 1

        def login(self, *a):
            if st["mute"]:
                raise TimeoutError("timed out")

        def list(self):
            return "OK", [rb'(\HasNoChildren) "/" "INBOX"', rb'(\HasNoChildren \Sent) "/" "[Gmail]/&vPSwuNO4ycDVaA-"']

        def select(self, name, readonly=False):
            return ("OK" if name == b'"[Gmail]/&vPSwuNO4ycDVaA-"' and readonly else "NO"), [b""]

        def uid(self, cmd, *args):
            if cmd == "SEARCH":
                since = dt.datetime.strptime(args[1], "SINCE %d-%b-%Y").date()
                return "OK", [" ".join(str(n) for n, (at, _) in enumerate(box, 1) if at.astimezone(pst).date() >= since).encode()]
            rows = []
            for n in map(int, args[0].split(",")):
                at, raw = box[n - 1]
                head = f"Date: {at.astimezone(pst):%a, %d %b %Y %H:%M:%S} -0800 (PST)\r\n"
                m = email.message_from_bytes(raw)
                title = str(email.header.make_header(email.header.decode_header(m["Subject"]))).replace(" ", "  ", 2)   # 긴 제목은 나뉘어 적히며 빈칸이 달라질 수 있다
                head += f"Subject: {email.header.Header(title, 'utf-8').encode(linesep=chr(13) + chr(10))}\r\nTo: {m['To']}\r\nMessage-ID: {m['Message-ID']}\r\n"
                rows += [(f"{n} (UID {n} BODY[HEADER.FIELDS (DATE SUBJECT TO MESSAGE-ID)] {{{len(head)}}}".encode(), head.encode()), b")"]
            return "OK", rows

        def shutdown(self):
            pass

    with tempfile.TemporaryDirectory() as tmp:
        root, said = Path(tmp), []
        rec = root / "sent" / f"{day}.json"

        def issue(title):
            (root / f"{day}.html").write_text("<p>본문</p>", encoding="utf-8")
            (root / "manifest.json").write_text(json.dumps({"issues": [{"date": day, "vol": 9, "title": title, "filename": f"{day}.html", "emoji": "🐑"}]}), encoding="utf-8")

        def run(*argv, at="08:00", lose=True):
            """(끝난 값, 이번에 나간 수, 남은 기록). lose 면 앞 실행의 기록이 main 에 올라가지 못한 때다."""
            if lose:
                rec.unlink(missing_ok=True)
            st["now"], before, out = dt.datetime.combine(parse_date(day), dt.time.fromisoformat(at), kst), len(box), io.StringIO()
            sys.argv = ["send_newsletter.py", "--mode", "schedule", *argv]
            with contextlib.redirect_stdout(out):
                try:
                    end = sn.main()
                except smtplib.SMTPServerDisconnected:
                    end = "끊김"
            said.append(out.getvalue())
            return end, len(box) - before, json.loads(rec.read_text(encoding="utf-8")) if rec.exists() else None

        with (mock.patch.multiple(sn, ROOT=root, MANIFEST=root / "manifest.json", SENT_DIR=root / "sent", now_kst=lambda: st["now"], time=SimpleNamespace(sleep=lambda s: None)),
              mock.patch.object(smtplib, "SMTP_SSL", Smtp), mock.patch.object(imaplib, "IMAP4_SSL", Imap), mock.patch.object(sys, "argv", []),
              mock.patch.dict(os.environ, {"SMTP_USER": "me@example.com", "SMTP_PASSWORD": "x", "SUBSCRIBERS": ",".join(people)})):
            issue("스타벅스가 처음 낸 새해 케이크는 양 모양이에요. 제목이 길면 여러 줄로 나뉘어 적혀요")
            end, n, log = run()
            expect((end, n, log["sent"], log.get("already")) == (0, 13, 13, None), f"보통 날 발송: {end} {n} {log}")
            opened = st["opened"]
            expect(run(at="08:05", lose=False)[:2] == (0, 0) and st["opened"] == opened, "기록이 있는데 또 보내거나 메일함을 연다")
            end, n, log = run(at="08:05")
            expect((end, n) == (0, 0) and (log["sent"], log["already"], log["sent_at_kst"][11:16]) == (13, 13, "08:00"), f"기록만 빠진 날 또 보내거나, 다 받았는데 실패로 끝난다: {end} {n} {log}")
            with contextlib.redirect_stdout(io.StringIO()) as out:
                expect(sn.check() == 0 and "호를 받은 사람 13명" in out.getvalue(), f"확인 실행이 보낸편지함에서 받은 사람을 세지 못한다: {out.getvalue()}")
            said.append(out.getvalue())
            expect(run("--again", "true")[:2] == (1, 0), "날짜 없이 모두에게 다시 보낸다")
            expect(run("--again", "true", "--date", day, lose=False)[:2] == (0, 13) and run("--again", "false", "--date", day)[:2] == (0, 0), "again 을 켰을 때만 받은 사람에게도 다시 보내야 한다")
            issue("같은 날짜와 VOL 로 바꿔 낸 호")
            expect(run(at="11:50")[:2] == (0, 13), "늦은 발행으로 바꿔 낸 호가 앞의 호를 받은 사람에게 가지 않는다")
            box.clear()
            expect(run("--test-to", people[-1]) == (0, 1, None) and run()[:2] == (0, 13), "시험 발송을 받은 사람이 정규 발송에서 빠진다")
            box.clear()
            st["cut"] = 5
            expect(run() == ("끊김", 5, None), "연결이 끊겼는데 다 보낸 것처럼 기록한다")
            st["cut"] = None
            end, n, log = run(at="08:05")
            expect((end, n, log["sent"], log["already"], log["sent_at_kst"][11:16]) == (0, 8, 13, 5, "08:05"), f"보내다 멈춘 날 남은 사람에게만 이어 보내지 않는다: {end} {n} {log}")
            box[:] = [(at - dt.timedelta(days=1), raw) for at, raw in box]
            expect(run()[:2] == (0, 13), "전날 같은 제목으로 나간 메일까지 오늘 호로 센다")
            box.clear()
            st["bad"] = people[3]
            end, n, log = run()
            expect((end, n, log["sent"], log["failed"]) == (0, 12, 12, 1) and "553" in log["failures"][0]["error"] and "r3" not in json.dumps(log), f"한 명이 거절된 날의 기록이 틀리거나, 공개되는 기록에 그 주소가 남는다: {end} {n} {log}")
            box.clear()
            st.update(bad=None, mute=True)
            expect(run(at="08:20")[:2] == (0, 13) and "읽지 못했습니다" in said[-1], "메일함이 답하지 않는다고 발송을 막거나, 확인하지 못한 것을 말하지 않는다")
        expect(not any(sn.EMAIL.search(x) for x in said), "누구나 보는 실행 기록에 주소를 찍는다")
    return "기록 빠짐 0통 · 5통 뒤 끊김 8통 · 바꿔 낸 호 13통"


def t_mailbox():
    """메일함(IMAP)은 서버 인증서를 확인하고, 제한 시간을 두고 연다(2026-12-29~). 파이썬 기본값은 인증서를 보지 않는데 이 연결로 앱 비밀번호가 오간다."""
    import imaplib
    import ssl
    from unittest import mock
    from edith.mailbox import open_mailbox
    with mock.patch.object(imaplib, "IMAP4_SSL") as box:
        open_mailbox()
        open_mailbox(20)
    for call, wait in zip(box.call_args_list, (180, 20), strict=True):
        ctx = call.kwargs["ssl_context"]
        expect(ctx.verify_mode == ssl.CERT_REQUIRED and ctx.check_hostname and call.kwargs["timeout"] == wait, f"메일함 서버의 인증서를 확인하지 않거나 제한 시간이 없다: {call}")
    direct = [p.name for p in (ROOT / "automation").rglob("*.py") if p.name not in ("selftest.py", "mailbox.py") and "IMAP4_SSL(" in p.read_text(encoding="utf-8")]
    expect(not direct, f"open_mailbox 를 쓰지 않고 메일함을 여는 곳: {direct}")


def t_tally_keep():
    """투표 집계 — 메일함이나 인스타를 못 읽은 날, 먼저 센 표를 0 으로 덮지 않는다(2026-12-29~). 늘었으면 못 센 채널이 있어도 적는다."""
    import tally_poll as tp
    from unittest import mock
    poll, stuck = {"id": "2026-10-12", "question": "?", "options": ["가", "나"]}, mock.Mock(side_effect=TimeoutError)
    ab = {f"{i}@example.com": "A" if i < 3 else "B" for i in range(5)}
    with tempfile.TemporaryDirectory() as tmp:
        def run(mail, insta):
            with (mock.patch.multiple(tp, POLLS_DIR=Path(tmp), open_polls=lambda **k: [(poll, "제목")], tally_ratings=lambda **k: {}, email_votes=mail, instagram_votes=insta),
                  mock.patch.object(sys, "argv", ["tally_poll.py"]), contextlib.redirect_stdout(io.StringIO())):
                tp.main()
            return json.loads(Path(tmp, "2026-10-12.json").read_text(encoding="utf-8"))["votes"]
        three = {"a": "A"}
        expect(run(lambda *a: ab, lambda *a: {}) == {"A": 3, "B": 2}, "표를 세지 못한다")
        expect(run(stuck, lambda *a: three) == {"A": 3, "B": 2}, "메일함을 못 읽은 날 먼저 센 표를 덮는다")
        expect(run(lambda *a: {**ab, "new": "B"}, stuck) == {"A": 3, "B": 3}, "한 채널이 막혔다고 늘어난 표를 적지 않는다")
        expect(run(lambda *a: three, lambda *a: {}) == {"A": 1, "B": 0}, "다 센 날의 결과를 적지 않는다")


def t_post_once():
    """같은 게시물이 계정에 두 번 올라가지 않는다(2026-12-29~). 게시 기록이 빠졌거나 올리다 멈춘 날, 계정에 올라간 것을 보고 남은 것만 올린다. 계정을 못 읽으면 하던 대로 올린다."""
    from unittest import mock
    import post_instagram as pi
    day, tz = "2026-12-28", now_kst().tzinfo
    card, news = day, f"{day}-news1"
    media, stories, made, st = [], [], {}, {}

    class Killed(BaseException):
        """게시 작업이 통째로 멈춤"""

    def up(where, **what):
        n = f"180000000000{len(made):05d}"
        made[n] = what
        where.append({"id": n, "timestamp": st["now"].astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+0000"), "permalink": f"https://i/p/{n}", **what})
        return n

    class Api:
        def __init__(self, *a):
            pass

        def wait_ready(self, *a, **k):
            pass

        def call(self, method, path, **kw):
            if method == "GET":
                if path in ("me/media", "me/stories"):
                    st["asked"].append(path)
                    if st.get("down"):
                        raise pi.IGError("접속 실패: timed out")
                    return {"data": (media if path == "me/media" else stories)[::-1]}   # 새것부터
                return {"user_id": "u", "permalink": "https://i/p/x"}
            if path.endswith("/media"):
                made[n := f"box{len(made)}"] = kw
                return {"id": n}
            if not path.endswith("media_publish"):
                return {"id": "1"}   # 첫 댓글
            what, st["now"] = made[kw["creation_id"]], st["now"] + dt.timedelta(seconds=5)
            if what["media_type"] == "STORIES":
                if len(stories) == st.get("cut"):
                    raise Killed
                return {"id": up(stories, media_type="IMAGE")}
            got = up(media, media_type="CAROUSEL_ALBUM", media_product_type="FEED", caption=what["caption"])
            if st.get("hang"):
                raise pi.IGError("접속 실패: 답이 끊김")
            return {"id": got}

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        logs = root / "automation" / "ig_posted"
        for key in (card, news):
            (root / "instagram" / key / "ig").mkdir(parents=True)
            (root / "instagram" / key / "caption.txt").write_text(f"첫 줄 {key}\n\n본문 #EDITH", encoding="utf-8")
        for i in (1, 2):
            (root / "instagram" / card / "ig" / f"{i}.jpg").write_bytes(b"x")
        (root / "instagram" / card / "story").mkdir()
        for i in range(1, 6):
            (root / "instagram" / card / "story" / f"s{i}_x.jpg").write_bytes(_jpg())

        def run(key=card, lose=True, clean=False, **now):
            """(이번에 올린 게시물 수, 스토리 수, 남은 기록). lose 면 앞 실행의 기록이 main 에 올라가지 못한 때, clean 이면 빈 계정에서 시작."""
            if lose:
                (logs / f"{key}.json").unlink(missing_ok=True)
            if clean:
                media.clear(), stories.clear()
            st.clear()
            st.update({"asked": [], "now": dt.datetime(2026, 12, 28, 8, 1, tzinfo=tz) + dt.timedelta(minutes=len(made)), **now})
            before = len(media), len(stories)
            sys.argv = ["post_instagram.py", "--key", key, "--only", "news" if key == news else "carousel"]
            with contextlib.redirect_stdout(io.StringIO()):
                try:
                    pi.main()
                except (Killed, SystemExit):
                    pass
            return len(media) - before[0], len(stories) - before[1], pi.load_log(key)

        with (mock.patch.multiple(pi, ROOT=root, INSTAGRAM_DIR=root / "instagram", LOG_DIR=logs, Graph=Api, maintain_token=lambda t: t, wait_public=lambda *a, **k: None, now_kst=lambda: st["now"],
                                  reel_cancelled=lambda key: False, post_news=lambda g, uid, key, *a: up(media, media_type="VIDEO", media_product_type="REELS", caption=f"첫 줄 {key}"),
                                  load_config=lambda: {"site_url": "https://x", "send_time_kst": "08:00", "instagram": {"reel": False, "comic": False, "story_from": "2026-10-22"}}),
              mock.patch.object(sys, "argv", []), mock.patch.dict(os.environ, {"IG_ACCESS_TOKEN": "t"})):
            a, b, first = run()
            expect((a, b, len(first["story"]["ids"])) == (1, 5, 5) and st["asked"] == ["me/media"], f"보통 날 게시: {a} {b} {first} {st['asked']}")
            expect(run(lose=False)[:2] == (0, 0) and st["asked"] == [], "기록이 있는데 또 올리거나 계정을 뒤진다")
            media[-1]["caption"] = f"첫 줄 {card}\n\n앱에서 고친 본문"
            a, b, log = run()
            expect((a, b) == (0, 0) and log["carousel"]["id"] == first["carousel"]["id"] and log["story"]["ids"] == first["story"]["ids"], f"기록만 빠진 날 카드나 스토리를 또 올린다: {a} {b} {log}")
            for lose in (True, False):   # 스토리 두 장을 올리고 멈춤 — 기록까지 잃은 때 / 기록은 남은 때
                a, b, log = run(clean=True, cut=2)
                expect((a, b, len(log["story_partial"])) == (1, 2, 2) and "story" not in log, f"올리다 멈춘 자리를 적지 않는다: {log}")
                a, b, log = run(lose=lose)
                expect((a, b, len(set(log["story"]["ids"]))) == (0, 3, 5) and "story_partial" not in log, f"멈춘 뒤 남은 세 장만 올리지 않는다(기록 잃음 {lose}): {a} {b} {log}")
            a, b, log = run(clean=True, hang=True)
            expect((a, b, log) == (1, 0, {}) and run()[:2] == (0, 5), "카드는 올라갔는데 답이 끊긴 날, 카드를 또 올리거나 스토리를 빠뜨린다")
            run(clean=True)
            media[-1].update(media_type="VIDEO", media_product_type="REELS")   # 카드와 첫 줄이 같은 릴스
            expect(run()[0] == 1, "첫 줄이 같은 릴스가 있다고 카드를 올리지 않는다")
            (logs / f"{card}.json").rename(logs / f"{card}-old.json")   # 같은 캡션으로 일부러 다시 올리는 때(12/08) — 앞의 번호가 다른 기록에 있다
            expect(run()[0] == 1, "앞의 것이 기록에 있는데도 다시 올리지 않는다")
            for old in logs.glob("*.json"):
                old.unlink()
            for m in media:
                m["timestamp"] = "2026-12-27T14:59:00+0000"   # 27일 23:59(KST) — 예비 호처럼 첫 줄이 같은 전날 게시물
            expect(run()[0] == 1, "전날 올린 같은 첫 줄의 게시물을 오늘 것으로 안다")
            expect(run(down=True)[:2] == (1, 5), "계정을 읽지 못한다고 게시를 막는다")
            expect((run(news)[0], run(news)[0]) == (1, 0) and pi.load_log(news)["news_reel"]["id"] == media[-1]["id"], "기록만 빠진 날 뉴스 릴스를 또 올린다")
    return "기록 빠짐 0 · 스토리 2장 뒤 멈춤 3장"


def t_send_exclude():
    """수신 제외 요청이 있는 주소는 정기 발송에서 빠진다. 공개 저장소라 주소도 글자도 해시로만 적는다(글자는 12/29~)."""
    import hashlib
    from unittest import mock
    import send_newsletter as sn
    cfg = load_config()["email"]
    expect("exclude_contains" not in cfg, "제외할 글자를 config 에 그대로 적었다 — exclude_contains_sha256 에 send_newsletter.contains_mark 값을 적는다")
    expect(cfg["exclude_contains_sha256"] and all(re.fullmatch(r"[1-9]\d*:[0-9a-f]{64}", m) for m in cfg["exclude_contains_sha256"]), "제외할 글자의 꼴이 '글자 수:해시'가 아니다")
    expect(cfg["exclude_sha256"] and all(re.fullmatch(r"[0-9a-f]{64}", m) for m in cfg["exclude_sha256"]), "제외할 주소의 꼴이 해시가 아니다")
    sha = lambda s: hashlib.sha256(s.encode()).hexdigest()
    fake = {"email": {"exclude_contains_sha256": [sn.contains_mark("QzQ"), sn.contains_mark("long.mark")], "exclude_sha256": [sha("whole@a.kr"), sha("dom.co.kr"), sha("label")]}}
    expect(sn.contains_mark("QzQ") == "3:49c83d036afbbc9a23a1b1e490850aef728f83f98f4fe90eb7d835949634e028",
           "해시 만드는 법이 바뀌었다 — config 의 exclude_contains_sha256 도 새로 적지 않으면 제외가 말없이 풀린다")
    out = ["qzq@a.kr", "a@qzq.kr", "aQZQ@a.kr", "a.b@mail.xqzqx.com", "a@b.qzq", "qzq", "x@LONG.mark.kr", "Whole@A.kr", "a@dom.co.kr", "a@mail.label.com"]
    keep = ["qz.q@a.kr", "qzz@a.kr", "q@zq.kr", "long@mark.kr", "whole@ab.kr", "awhole@a.kr", "a@sub.dom.co.kr", "a@labels.com", "label@a.kr", "a@b.c", "qz"]
    with mock.patch.object(sn, "load_config", lambda: fake):
        expect(sn.excluded(out) == ([], len(out)), f"빼야 할 주소가 남았다: {sn.excluded(out)[0]}")
        expect(sn.excluded(keep) == (keep, 0), f"남겨야 할 주소를 뺐다: {sorted(set(keep) - set(sn.excluded(keep)[0]))}")
        expect(sn.recipients("\n".join(["a@b.co.kr", "a@qzq.kr", "A@b.co.kr"])) == ["a@b.co.kr"], "명단을 읽을 때 제외 규칙이 안 걸린다")
    with mock.patch.object(sn, "load_config", lambda: {}):
        expect(sn.excluded(out) == (out, 0), "제외 규칙이 없을 때 주소가 빠진다")


def t_friday_quiz():
    """2026-11-27~ 금요일 '이번 주 퀴즈' — 메일 1번 문제 버튼 → quiz/{날짜}.html(정답·풀이·2~5번)."""
    from edith import content as content_mod, newsletter, quiz
    site = "https://example.com/x"
    raw = json.loads((ROOT / "content" / "2026-11-21.json").read_text(encoding="utf-8"))
    raw["date"] = "2026-11-27"
    _deepen(raw)   # 11/27~ 02~05 본문 280자↑·insight
    raw["cards"]["cover"]["say"] = "이거 나만 몰랐어?"   # 11/23~ 사진 표지 혼잣말 필수
    for ci in raw["cards"]["issues"]:   # 11/25~ 카드 v4 — 소식마다 3D 아이콘 2~3개
        ci["icons"] = ["coin", "chart_increasing"]
    qs = [{"date": f"2026-11-{16 + i}", "q": f"질문 {i}", "options": ["가", "나", "다"], "answer": 1 + i % 3, "why": "그 호에 실린 사실"} for i in range(5)]
    raw["quiz"] = {"questions": qs}
    d = content_mod.prepare(json.loads(json.dumps(raw)), "2026-11-27")
    nl = newsletter.render(d, site, 10)
    expect("금요일 퀴즈" in nl and f"{site}/quiz/2026-11-27.html?q=1&amp;a=3" in nl and "Q1 · 11/16 호" in nl,
           "금요일 메일엔 1번 문제 + 보기 3개 버튼(웹 퀴즈 화면으로)")
    pg = quiz.page(d, site)
    expect('"a": 3' in pg and "금요일 퀴즈, 11/16~11/20 소식" in pg and "</script>" in pg and "sessionStorage" in pg, "퀴즈 웹 화면에 5문제·정답·기간")
    for name, html_ in [("새 퀴즈 화면", pg)] + [(f"quiz/{f.name}", f.read_text(encoding="utf-8")) for f in sorted((ROOT / "quiz").glob("*.html"))]:
        # 만들지 못한 날은 쉰다(12/24 에 다른 화면의 '매일'을 뺄 때 여기만 남았다) · 공유 단추는 퀴즈가 아니라 그날 호를 보낸다(share.html?d=)
        expect("매일 아침" not in html_ and "퀴즈 보내기" not in html_, f"{name} 에 '매일 아침' 약속이나 '퀴즈 보내기' 단추가 있다")
    for bad, why in ((qs[:4], "4문제"), ([{**qs[0], "answer": 4}] + qs[1:], "정답 번호"), ([{**qs[0], "date": "2026-11-27"}] + qs[1:], "오늘 날짜 문제"),
                     ([{**qs[0], "date": "2026-09-01"}] + qs[1:], "없는 호"), ([{**qs[0], "options": ["가", "나"]}] + qs[1:], "보기 2개")):
        r = json.loads(json.dumps(raw))
        r["quiz"] = {"questions": bad}
        try:
            content_mod.prepare(r, "2026-11-27")
            expect(False, f"퀴즈 {why} 를 막아야 한다")
        except content_mod.ContentError:
            pass
    expect("금요일 퀴즈" not in newsletter.render(content_mod.load("2026-11-21"), site, 10), "퀴즈 없는 날은 칸이 없다")
    expect((ROOT / "quiz" / "README.md").exists() and "quiz/{d}.html" in (ROOT / "automation" / "codex_fallback.py").read_text(encoding="utf-8"),
           "제작 커밋 경로에 quiz/(폴더가 늘 있어 git add 가 멈추지 않게)")


# ── 형식 3(2026-12-03 호~, 운영자 12/01 — reviews/2026-12-01-redesign/SPEC.md) ─────────────────────────────
F3_DAY = "2026-12-03"


def _f3_sample(day=F3_DAY):
    raw = json.loads((AUTOMATION / "examples" / "format3.json").read_text(encoding="utf-8"))
    raw["date"] = day
    return raw


def _f3_err(raw, day=F3_DAY):
    from edith import content
    try:
        content.prepare(raw, day)
        return None
    except content.ContentError as e:
        return str(e)


def t_format3():
    """형식 3 원고 — 10가지(items 9)·briefs 금지·10개 모두 출처 2곳·insight·send_to 금지·할 일 경고·사진 자동 고르기, 지난 호는 그대로."""
    import copy
    from edith import content
    raw = _f3_sample()
    d = content.prepare(copy.deepcopy(raw), F3_DAY)
    expect(d["format3"] and d["format"] == 2 and len(d["all_items"]) == 10 and d["read_minutes"] == 8, "견본이 형식 3 10가지로 읽히지 않는다")
    expect(len(d.get("today10") or []) == 10 and d["today10"][0]["pick"], "오늘의 10가지 목록이 10줄이 아니다")
    photos = [ci.get("photo") for ci in d["card_issues"]]
    cover = d["cards"]["cover"]["photo"]
    expect(all(photos) and len(set(photos)) == 5 and cover not in photos, f"소식 장 사진 자동 고르기 — 비었거나 겹친다: {photos} / 표지 {cover}")
    bad = {
        "items 8개": lambda r: r["items"].pop(),
        "briefs": lambda r: r.__setitem__("briefs", [{"title": "가", "body": "나 1", "source": "다", "url": "https://a.b"}]),
        "06 한 매체": lambda r: r["items"][4].__setitem__("sources", r["items"][4]["sources"][:1]),
        "06 insight 없음": lambda r: r["items"][4].pop("insight"),
        "H PICK insight 없음": lambda r: r["big_issue"].pop("insight"),
        "06 본문 숫자 없음": lambda r: r["items"][4].__setitem__("body", re.sub(r"\d", "몇", r["items"][4]["body"])),
        "send_to": lambda r: r["cards"]["issues"][1].__setitem__("send_to", "친구에게"),
        "02 본문 짧음": lambda r: r["items"][0].__setitem__("body", "짧아요 1개."),
        "02 질문 소제목 없음": lambda r: r["items"][0].pop("heads"),
        "02 소제목·문단 수 다름": lambda r: r["items"][0].__setitem__("body", r["items"][0]["body"].replace("\n\n", " ")),
        "H PICK 질문 소제목 없음": lambda r: r["big_issue"].pop("heads"),
        "카드 요점 4줄": lambda r: r["cards"]["issues"][1].__setitem__("points", ["가", "나", "다", "라"]),
        # 표지는 대체 사진 목록에서 자동으로 고르므로(목록이 바뀌면 다른 사진) 표지를 직접 정해 둔다 — 12/10 목록 변경으로 깨졌던 것
        "소식 장 사진 = 표지 사진": lambda r: (r["cards"]["cover"].update({"photo": "assets/photos/lib-warehouse.jpg", "credit": "x"}),
                                        r["cards"]["issues"][2].update({"photo": "assets/photos/lib-warehouse.jpg", "credit": "x"})),
        "소식 장 두 곳 같은 사진": lambda r: [r["cards"]["issues"][k].update({"photo": "assets/photos/lib-warehouse.jpg", "credit": "x"}) for k in (1, 2)],
    }
    for name, f in bad.items():
        r = copy.deepcopy(raw)
        f(r)
        expect(_f3_err(r), f"형식 3 원고가 '{name}'인데 막지 않는다")
    # 막지 않는 것 — 할 일 없는 날·todo 비움·cover.say/pose/icons 없음(카드에 캐릭터 없음)
    r = copy.deepcopy(raw)
    r["big_issue"].pop("takeaway", None)
    r["items"][8].pop("takeaway", None)
    r["cards"]["issues"][0].pop("takeaway", None)
    r["todo"] = []
    expect(not _f3_err(r), f"할 일이 하나도 없는 형식 3 원고를 막는다: {_f3_err(r)}")
    # 할 일 4개 → 경고, 막연한 할 일 → 경고
    r = copy.deepcopy(raw)
    for it in r["items"][:3]:
        it["takeaway"] = "요즘 듣는 노래가 궁금하면 — 곡 소개란을 한 번 열어 봐요"
    dd = content.prepare(r, F3_DAY)
    notes = content.format3_notes(dd)
    expect(any("할 일(takeaway)이 5개" in n for n in notes), f"할 일 4개 넘음을 알리지 않는다: {notes}")
    expect(any("'~해 봐요'" in n for n in notes), f"막연한 할 일을 알리지 않는다: {notes}")
    expect(any(n.startswith("이미지:") for n in notes), f"자동으로 고른 사진을 경고하지 않는다(SPEC 3-3b): {notes}")
    expect(not content.vague_takeaway("12월에 오사카 가는 사람이라면 — 글리코 간판은 내년 봄까지 가림막이에요"), "날짜 있는 할 일을 막연하다고 본다")
    # AI 소식 칸(12/13 호~) — 10가지 중 2~3개, 모자라면 경고(막지 않음)
    ai_dd = copy.deepcopy(dd)
    ai_dd["date"] = content.AI_FROM
    for it in ai_dd["all_items"]:
        it["tag"], it["title"] = "소비", "편의점 도시락 값이 또 올랐다"
    expect(any("AI 소식 0/10" in n for n in content.format3_notes(ai_dd)), "AI 소식이 하나도 없는 10가지를 알리지 않는다")
    ai_dd["all_items"][1]["title"] = "네이버 AI 비서 이름은 '버드'"
    ai_dd["all_items"][2]["title"] = "오픈AI 새 모델, 광고 문구 자동으로"
    expect(not any("AI 소식" in n for n in content.format3_notes(ai_dd)), "AI 소식 2개인 10가지를 경고한다")
    # 지난 호·예비 호는 형식 2 그대로
    for day in ("2026-12-01", "2026-11-28"):
        old = content.load(day)
        expect(not old["format3"] and len(old["all_items"]) == 5, f"{day} 호가 형식 3 으로 읽힌다")
    rw = copy.deepcopy(raw)
    rw["rewind"] = True
    expect(not content.is_format3(rw), "예비 호를 형식 3 으로 본다")
    return f"10가지·막는 경우 {len(bad)}가지·할 일 경고 · 사진 {len(set(photos))}장 자동"


def plain_text(s):
    import html as _h
    return re.sub(r"\s+", " ", _h.unescape(re.sub(r"<[^>]+>", " ", str(s)))).replace("\u2060", "")


def t_sense_checks():
    """12/24 호~ 문장·숫자 검사(운영자 12/23 '네 가지 모두 진행') — 심층 장 숫자·H PICK 밀도·똑같은 끝맺음·3줄 요약·출처 날짜·메일 제목·읽는 시간·점수판 누락."""
    from edith import cards, content, newsletter, site
    from edith.common import SENSE_FROM, latest_source_date
    d = content.prepare(_f3_sample(), F3_DAY)
    expect(not content.sense_problems(d) and not content.sense_notes(d) and d["read_minutes"] == 8, "12/23 까지의 호에 새 검사가 걸린다")
    d["date"] = "2026-12-25"   # 금요일 — 저장각(3줄 요약) 날
    expect(not content.sense_problems(d), f"견본이 새 검사에 걸린다: {content.sense_problems(d)}")
    bad = json.loads(json.dumps(d, default=str))
    bad["cards"]["deep"].update(ask="외국인 덕에 얼마 남았나?", headline="1년 전보다 ==98.7%== 더 남았다")
    got = content.sense_problems(bad)
    expect(len(got) == 1 and "98.7%" in got[0] and "본문에 없" in got[0], f"메일에 없는 심층 장 숫자를 못 막는다: {got}")
    expect(any("원인·단정" in x and "외국인 덕에" in x for x in content.sense_notes(bad)), "원인을 말하는 문장을 확인 목록에 안 보여 준다")
    expect(any("↔" in x and "큰 숫자" in x for x in content.sense_notes(bad)), "제목 ↔ 큰 숫자 짝을 안 보여 준다")
    bad = json.loads(json.dumps(d, default=str))
    bad["big_issue"]["paragraphs"] = ["외국인 매출이 12.3% 늘고 34억 원이 됐어요. " * 40]
    expect({"본문(paragraphs" in x or "단위 붙은 숫자" in x for x in content.sense_problems(bad)} == {True} and len(content.sense_problems(bad)) == 2, "빽빽한 H PICK 을 못 막는다")
    bad = json.loads(json.dumps(d, default=str))
    for it in bad["all_items"][:3]:
        it["insight"] = "이번 주엔 앱을 열어 확인해 보세요."
    expect(any("끝난다" in x for x in content.sense_problems(bad)), "'~해 보세요'로 끝나는 결론 세 개를 못 막는다")
    rows = [t for _, t, _ in cards._v5_e36_summary(d)]
    titles = [r["title"] for r in d["today10"]]
    expect(len(rows) == 3 and rows[1:] == titles[1:3] and rows[0] not in titles[1:3], f"3줄 요약이 서로 다른 소식 셋이 아니다: {rows}")
    expect(latest_source_date([{"date": "12.30"}, {"date": "01.02"}], "2027-01-03") == "01.02" and latest_source_date([{"date": "11.05"}, {"date": ""}], "2026-12-23") == "11.05",
           "출처 날짜 가운데 가장 새 것을 못 고른다(해 넘김·빈 날짜)")
    d["all_items"][0]["sources"] = [{"name": n, "date": t, "url": "https://e.com"} for n, t in (("가", "11.05"), ("나", "11.05"), ("다", "11.05"), ("라", "12.22"))]
    expect(cards._v5_sources(d, {"no": "01"}).endswith("가 · 나 · 다 11.05"), f"보이지 않는 매체의 날짜를 붙인다: {cards._v5_sources(d, {'no': '01'})}")
    expect(any("9가지" in x for x in site.reel_caption(d).split("\n")) or not site._evening_reel(d), "릴스 캡션이 카드에 있는 나머지 수를 9가지로 말하지 않는다")
    t = lambda hero, day=SENSE_FROM: newsletter.phone_title({"date": day, "hero_title": hero, "title": hero}, 30)   # noqa: E731
    expect(t("외국인 4000만 건 계산한 편의점,\n==얼마나 남았을까?==") == (["외국인 4000만 건 계산한 편의점, 얼마나 남았을까?"], 30), "넘치는 줄을 두 줄로 흘리지 않는다")
    expect(t("선물하기 큰손,\n==받는 사람이 나였다==") == (["선물하기 큰손,", "받는 사람이 나였다"], 30) and len(t("외국인 4000만 건 계산한 편의점,\n얼마나 남았을까?", "2026-12-23")[0]) == 2,
           "들어가는 제목이나 지난 호의 줄바꿈이 바뀐다")
    # 점수판 — 기록 줄이 없는 날도 원고를 보고 누락으로 센다(12/20~12/22 에 '누락 0일 ✓')
    import datetime as _dt
    import scoreboard as sb
    saved, tmp = sb.CONTENT_DIR, Path(tempfile.mkdtemp())
    try:
        sb.CONTENT_DIR = tmp
        for i in range(1, 8):
            if i != 3:
                (tmp / f"2026-12-{i:02d}.json").write_text(json.dumps({"rewind": True} if i == 5 else {}), encoding="utf-8")
        expect(sb.week({}, _dt.date(2026, 12, 7))[2] == 2, "기록이 없는 날(예비 호·없음)을 발행 누락으로 안 센다")
    finally:
        sb.CONTENT_DIR = saved
        shutil.rmtree(tmp, ignore_errors=True)
    return "메일에 없는 숫자·빽빽함·끝맺음 막음 · 3줄 서로 다른 소식 · 보이는 매체 날짜 · 제목 두 줄 · 기록 없는 날도 누락"


def t_format3_outputs():
    """형식 3 메일·캡션·카드 HTML·스토리 — '왜 중요해?'·06~10·캐릭터 없음·저장 권유 없음."""
    from edith import cards, content, newsletter, reel_frames, site, story_frames
    from edith.common import save_ab_day
    from edith.fonts import font_css
    d = content.prepare(_f3_sample(), F3_DAY)
    d["send_time_kst"] = "08:00"
    html = newsletter.render(d, "https://edit.h.kr", 9)
    labels = ("왜 중요해?", "그래서 나는?", "그래서 뭐가 달라져?", "무슨 일이야?")
    expect("06–10" in html and not [x for x in labels if x in html], f"형식 3 메일에 고정 이름표가 남았다: {[x for x in labels if x in html]}")
    expect(d["items"][0]["heads"][0] in html and d["big_issue"]["heads"]["why"] in html, "메일에 질문 소제목(heads)이 없다")
    expect(plain_text(d["items"][-1]["takeaway"])[:10] in plain_text(html), "할 일이 있는 소식에 할 일 줄이 없다")
    for it in d["items"][4:]:
        expect(f">{it['tag']}<" in html, f"메일에 06~10 소식이 없다: {it['tag']}")
    d0 = content.prepare(_f3_sample(), F3_DAY)
    d0["todo"] = []
    d0["send_time_kst"] = "08:00"
    expect("오늘 챙길 것" not in newsletter.render(d0, "https://edit.h.kr", 9), "할 일 없는 날에도 '오늘 챙길 것' 상자를 채운다")
    from edith import twosource
    d2 = content.prepare(_f3_sample(), F3_DAY)
    d2["card_issues"][1]["insight"], d2["items"][0]["short"] = "시험 98765%", "시험 87654%"
    txt = " ".join(t for _, _, ts in twosource.issue_texts(d2) for _, t in ts)
    expect("98765" in txt and "87654" in txt, "형식 3 카드 결론·목록 한 줄(insight·short)이 숫자 2곳 대조에서 빠진다")   # PR #244 리뷰
    cap = site.instagram_caption(d, "https://edit.h.kr")
    expect("10. " in cap and "9가지 더" in cap, f"캡션 목록이 10가지가 아니다:\n{cap[:400]}")
    page, files = cards.build(d, font_css())
    expect(files and len(files) == 9 and files[1].endswith("_today.png") and files[-1].endswith("_follow.png"), f"카드 v5 9장 순서가 아니다: {files}")
    expect("assets/mascot" not in page and "mascot" not in page and (("저장" in page) if save_ab_day(d["date"]) else ("저장" not in page)),
           "카드 v5 에 마스코트 이미지나 '저장' 문구가 있다(E36 월·수·금 저장각 예외만 허용)")
    # E36 월·수·금 저장 A/B(2026-12-23~2027-01-05) — 월·수·금 호만 09 저장각(오늘의 3줄 요약·이번 주 챙길 것·저장 한 줄) + 캡션 해시태그 앞 저장 1줄
    for day, want in (("2026-12-22", False), ("2026-12-23", True), ("2026-12-24", False), ("2026-12-25", True),
                      ("2026-12-26", False), ("2026-12-28", True), ("2027-01-01", True), ("2027-01-04", True),
                      ("2027-01-05", False), ("2027-01-06", False)):
        expect(save_ab_day(day) == want, f"E36 저장 A/B 치료군(월·수·금) 날짜 판정이 틀린다: {day}")
    de = content.prepare(_f3_sample(), F3_DAY)
    de["send_time_kst"] = "08:00"
    for day, want in (("2026-12-23", True), ("2026-12-24", False)):
        de["date"] = day
        follow = cards.v5_follow(de)
        cap_e = site.instagram_caption(de, "https://edit.h.kr")
        reel_e = site.reel_caption(de)
        if want:
            expect(all(x in follow for x in ("오늘의 3줄 요약", "이번 주 챙길 것", "필요할 때 다시 보려면 저장해 두세요")),
                   f"{day} E36 09 마무리에 저장각(3줄 요약·이번 주 챙길 것·저장 한 줄)이 없다")
            rows = cap_e.rstrip().splitlines()
            expect(rows[-1].startswith("#") and "저장" in rows[-3], f"{day} E36 캡션 해시태그 바로 앞에 저장 안내 1줄이 없다")
            rrows = reel_e.rstrip().splitlines()
            expect(rrows[-1].startswith("#") and "저장" in rrows[-2] and "보내" in rrows[-2],
                   f"{day} E36 릴스 캡션 해시태그 바로 앞에 저장·보내기 1줄이 없다")
        else:
            expect("저장" not in follow and "오늘의 3줄 요약" not in follow, f"{day} 화·목 호 09 마무리에 저장각이 생겼다")
            expect("저장" not in cap_e, f"{day} 화·목 호 캡션에 저장 안내가 생겼다")
            expect("저장" not in reel_e, f"{day} 화·목 호 릴스 캡션에 저장 안내가 생겼다")
        expect("아침에 올린 카드" not in reel_e and "오늘 아침 카드" in reel_e,
               f"{day} 저녁 릴스 캡션이 '오늘 아침 카드'로 바뀌지 않았다")
    # 릴스 answer 장 — 형식 3 은 takeaway 가 없어도 big_issue.insight 를 읽는다(12/23 빈 화면 버그)
    ans = reel_frames.answer(content.prepare(_f3_sample(), F3_DAY))
    expect(plain_text(d["big_issue"]["insight"])[:12] in plain_text(ans),
           "릴스 answer 장이 big_issue.insight 로 채워지지 않는다(빈 화면)")
    expect(not [x for x in labels if x in page], f"카드 v5 에 고정 이름표가 있다: {[x for x in labels if x in page]}")
    # 12/05 호~ 심층 장 맨 아래 '앞으로' 한 줄(big_issue.next, 괄호 출처 뺌) — 12/04 화면 점검 빈칸(장부 #5). 지난 호는 그대로
    dn = content.prepare(_f3_sample(), F3_DAY)
    dn["big_issue"]["next"] = "다음 달 시험 발표가 나와요(시험일보). 둘째 문장."
    dn["cards"]["deep"].pop("chart", None)
    for day, want in (("2026-12-05", True), ("2026-12-04", False)):
        dn["date"] = day
        deep = cards.v5_deep(dn)
        expect(("앞으로" in deep and "다음 달 시험 발표가 나와요." in deep and "시험일보" not in deep and "둘째" not in deep) == want,
               f"{day} 심층 장 '앞으로' 줄이 {'없다' if want else '지난 호에 생겼다'}")
    # 12/06 호~ '앞으로' 줄과 같은 말을 하는 요점 하나는 뺀다(12/05 호 요점 03 'FOMC' = 앞으로 줄, 장부 #5). 지난 호는 그대로
    dn["big_issue"]["next"] = "다음 주엔 미국 소비자물가 발표와 연방공개시장위원회(FOMC) 회의가 있어요(시험일보)."
    dn["cards"]["deep"]["points"] = ["오른 이유 — 반도체 기대", "떨어진 이유 — 매출 정체 보도", "다음 주 — 美 물가·금리 회의(FOMC)"]
    for day, want in (("2026-12-06", False), ("2026-12-05", True)):
        dn["date"] = day
        deep = cards.v5_deep(dn)
        expect(("FOMC)" in deep.split("앞으로")[0]) == want and "떨어진 이유" in deep,
               f"{day} 심층 장 요점이 '앞으로' 줄과 {'겹치는데 남았다' if not want else '겹친다고 지난 호에서 빠졌다'}")
    expect(len(cards.deep_points_without_next(dict(dn, date="2026-12-06"), ["오른 이유 — 반도체", "숙제 — 매출이 줄 수도"])) == 2,
           "요점이 2개뿐인데 '앞으로' 겹침으로 더 뺐다")
    d2n = dict(dn, date="2026-12-06", big_issue=dict(dn["big_issue"], next="주총에서 추모 자리를 마련해요. 에이블 CEO가 현금을 어디에 쓸지가 첫 시험대예요."))
    expect(len(cards.deep_points_without_next(d2n, ["검소 — 맥도날드", "신뢰 — 신문 1면", "숙제 — 에이블 CEO가 현금을 어디에 쓸지"])) == 3,
           "'앞으로' 줄에 안 보이는 둘째 문장과 겹친다고 요점을 뺐다(PR #248 리뷰)")
    # 12/13 호 — 겹쳐서 빠질 요점을 빌드 경고로 미리 알린다(첫 요점이 조용히 빠졌다)
    dd = dict(dn, date="2026-12-06")
    dd["cards"] = dict(dn["cards"], deep=dict(dn["cards"]["deep"], points=["다음 주 — 美 물가·금리 회의(FOMC)", "오른 이유 — 반도체 기대", "떨어진 이유 — 매출 정체 보도"]))
    note = content.deep_dropped_note(dd)
    expect(len(note) == 1 and "요점 1" in note[0] and "첫 요점" in note[0], f"겹쳐 빠질 첫 요점을 경고하지 않았다: {note}")
    dd["cards"]["deep"]["points"] = ["오른 이유 — 반도체 기대", "떨어진 이유 — 매출 정체 보도", "숙제 — 실적이 받쳐 줄지"]
    expect(content.deep_dropped_note(dd) == [], "겹치는 요점이 없는데 경고했다")
    dd["cards"]["deep"]["points"] = ["다음 주 — 美 물가·금리 회의(FOMC)", "다음 주 — 美 물가·금리 회의(FOMC)", "오른 이유 — 반도체 기대"]
    expect(len(content.deep_dropped_note(dd)) == 1, "같은 요점이 두 번일 때 빠질 요점을 못 찾았다(PR #262 리뷰)")
    sp, sf = story_frames.build_briefing(d, True, font_css())
    expect(sf and "mascot" not in sp and not [x for x in labels if x in sp], f"형식 3 아침 스토리에 캐릭터·이름표가 있거나 못 만든다: {sf}")
    return "메일 질문 소제목·06–10·이름표 없음 · 캡션 10가지 · 카드 9장(캐릭터·저장·이름표 없음·심층 장 앞으로 줄·겹친 요점 빼기) · 스토리 " + str(len(sf)) + "장"


def t_format3_rewind():
    """12/03 이후 날짜의 예비 호 — 형식 3 호가 섞인 3주에서 골라도 형식 2 규칙으로 빌드가 통과한다(11/30 예비 호 사고 재발 방지)."""
    import build_rewind
    from edith import content
    saved = build_rewind.CONTENT_DIR
    with tempfile.TemporaryDirectory() as tmp:
        for p in CONTENT_DIR.glob("2026-1[12]-*.json"):
            shutil.copy(p, tmp)
        (Path(tmp) / f"{F3_DAY}.json").write_text(json.dumps(_f3_sample(), ensure_ascii=False), encoding="utf-8")
        build_rewind.CONTENT_DIR = Path(tmp)
        out = []
        try:
            for day in ("2026-12-04", "2026-12-05"):
                with contextlib.redirect_stdout(io.StringIO()):
                    rw = build_rewind.build(day)
                try:
                    d = content.prepare(rw, day)
                    ok = not d["format3"]
                except content.ContentError as e:
                    ok = str(e)
                expect(ok is True, f"{day} 예비 호가 검증에 막힌다: {ok}")
                out.append(day[5:])
            # 형식 3 호 카드는 할 일이 없어도 insight 로 결론을 빌려 후보가 된다
            keys = {(x[2], int(x[1]["no"])) for x in build_rewind.pool("2026-12-04")}
            expect(any(k[0] == F3_DAY for k in keys), "형식 3 호(12/03) 카드가 예비 호 후보에서 모두 빠진다")
            long = [(x[2], x[1]["no"]) for x in build_rewind.pool("2026-12-04")
                    if len(content.plain(str(x[1].get("takeaway") or ""))) > content.CARD_LIMITS["takeaway"]]
            expect(not long, f"예비 호 후보 카드 결론이 카드 한도(공백 포함)를 넘는다 — 고르면 예비 호가 막힌다: {long}")   # PR #244 리뷰
        finally:
            build_rewind.CONTENT_DIR = saved
    return "예비 호 " + "·".join(out) + " 통과 · 형식 3 호 카드도 후보"


def t_format3_render():
    """형식 3 카드 v5 9장·스토리를 실제로 렌더링 — 넘침 없음(node·Playwright)."""
    from edith import cards, content, story_frames
    from edith.fonts import font_css
    d = content.prepare(_f3_sample(), F3_DAY)
    d["send_time_kst"] = "08:00"
    out = []
    for name, (page, files) in (("카드", cards.build(d, font_css())), ("스토리", story_frames.build_briefing(d, True, font_css()))):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "c.html").write_text(page, encoding="utf-8")
            proc = subprocess.run(["node", str(AUTOMATION / "render_cards.cjs"), str(Path(tmp) / "c.html"), tmp, *files], capture_output=True, text=True)
        expect(proc.returncode == 0, f"{name} 렌더링 실패: {proc.stderr[-300:]}")
        rep = json.loads(proc.stdout.strip().splitlines()[-1])["cards"]
        bad = [c["file"] for c in rep if c["overflow"]]
        expect(not bad, f"형식 3 {name}가 넘친다: {bad}")
        small = [c["file"] for c in rep if (c.get("minFont") or {}).get("px", 99) < 20]
        expect(not small, f"형식 3 {name}에 20px 아래 글자: {small}")
        out.append(f"{name} {len(rep)}장 최소 배율 {min(c['k'] for c in rep)}")
    return " · ".join(out)


PLAIN_SAMPLE_DAY = "2026-12-19"   # 운영자가 'AI스럽다'고 한 No.176 — 같은 원고를 12/20 날짜로 그려 새 하단과 비교


def _plain_sample():
    from edith import content
    raw = json.loads((CONTENT_DIR / f"{PLAIN_SAMPLE_DAY}.json").read_text(encoding="utf-8"))
    d = content.prepare(raw, PLAIN_SAMPLE_DAY)
    d["send_time_kst"] = "08:00"
    return d


def t_deep_plain():
    """12/20 호~ 심층 장 하단(운영자 12/19 'AI스러운 디자인'): '앞으로' 상자·세로줄 없음, 숫자 하나, 요점 줄표 없음, 같은 말 요점 경고. 지난 호는 그대로."""
    from edith import cards, content
    d = _plain_sample()
    old = cards.v5_deep(d)
    expect("border-left:6px" in old and "repeat(3,1fr)" in old and "상위권 —" in old, "12/19 호(지난 호) 심층 장이 바뀌었다")
    d["date"] = cards.DEEP_PLAIN_FROM
    new = cards.v5_deep(d)
    expect("border-left" not in new and "background:rgba(255,255,255,.08)" not in new, "새 심층 장에 '앞으로' 상자·세로줄이 남았다")
    expect("repeat(3,1fr)" not in new and "border-top:3px" not in new, "새 심층 장에 숫자 세 칸·위 가는 선이 남았다")
    expect("—" not in new.split("앞으로")[0], "새 심층 장 요점에 긴 줄표가 남았다")
    expect(">앞으로</span>" in new and "경험형 상품" in new, "새 심층 장에 '앞으로' 한 문장이 없다")
    hero = cards._v5_hero(d["card_issues"][0])[0]
    lead = cards.deep_lead_number(d)
    expect(lead and cards._num_key(lead["value"]) != cards._num_key(hero) and esc_in(lead["value"], new),
           f"숫자 하나가 H PICK 장 숫자({hero})를 되풀이하거나 없다: {lead}")
    expect(sum(n["value"] in new for n in d["big_issue"]["numbers"]) == 1, "새 심층 장에 숫자가 하나가 아니다")
    expect("교환권과 명품" in new and "남에겐 교환권" in new, "줄표 뒤 본문이 사라졌다")
    note = content.deep_repeat_note(d)
    expect(len(note) == 1 and "요점 1·2" in note[0], f"12/19 호 01·02 같은 말을 경고하지 않았다: {note}")
    expect(content.deep_repeat_note(dict(d, date=PLAIN_SAMPLE_DAY)) == [], "지난 호에도 같은 말 경고를 낸다")
    dd = dict(d, cards=dict(d["cards"], deep=dict(d["cards"]["deep"], points=["오른 이유 — 반도체 기대", "떨어진 이유 — 매출 정체 보도", "숙제 — 실적이 받쳐 줄지"])))
    expect(content.deep_repeat_note(dd) == [], "다른 말 요점인데 같은 말이라고 경고했다")
    d2 = dict(d, cards=dict(d["cards"], deep=dict(d["cards"]["deep"], chart={"title": "시험", "points": [{"label": "가", "value": 3}, {"label": "나", "value": 1}, {"label": "다", "value": 2}], "source": "시험"})))
    expect("0부터 그린 막대" in cards.v5_deep(d2), "그래프가 있는 날 그래프가 빠졌다")
    return f"앞으로 한 문장 · 숫자 하나({lead['value']}) · 줄표 없음 · 같은 말 경고 · 지난 호 그대로"


def esc_in(value, html_):
    import html as _h
    return _h.escape(str(value)) in html_


def t_deep_plain_render():
    """12/20 호~ 새 심층 장을 실제로 렌더링 — 넘침 없음. EDITH_PREVIEW_DIR 이 있으면 그 PNG 를 남긴다(PR 미리보기)."""
    from edith import cards
    from edith.fonts import font_css
    d = _plain_sample()
    d["date"] = cards.DEEP_PLAIN_FROM
    page, files = cards.build(d, font_css())
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "c.html").write_text(page, encoding="utf-8")
        proc = subprocess.run(["node", str(AUTOMATION / "render_cards.cjs"), str(Path(tmp) / "c.html"), tmp, *files], capture_output=True, text=True)
        expect(proc.returncode == 0, f"렌더링 실패: {proc.stderr[-300:]}")
        rep = json.loads(proc.stdout.strip().splitlines()[-1])["cards"]
        deep = next(c for c in rep if c["file"].endswith("_deep.png"))
        expect(not deep["overflow"], "새 심층 장이 넘친다")
        if os.environ.get("EDITH_PREVIEW_DIR"):
            out = Path(os.environ["EDITH_PREVIEW_DIR"])
            out.mkdir(parents=True, exist_ok=True)
            shutil.copy(Path(tmp) / deep["file"], out / "deep_after.png")
    return f"심층 장 배율 {deep['k']}"


def t_wait_public_size():
    """게시 직전 공개 영상이 옛 버전이면 기다린다(12/11 — 다시 편집해 머지한 직후 게시해 인스타가 옛 편집본을 가져감)."""
    import post_instagram, urllib.request
    seq = iter(["100", "100", "250"])
    calls = []

    class R:
        status = 200
        def __init__(self):
            self.headers = {"Content-Type": "video/mp4", "Content-Length": next(seq)}
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    saved_open, saved_sleep = urllib.request.urlopen, post_instagram.time.sleep
    urllib.request.urlopen = lambda req, timeout=20: (calls.append(1), R())[1]
    post_instagram.time.sleep = lambda s: None
    try:
        post_instagram.wait_public(["https://x/v.mp4"], timeout=60, kind="video", sizes={"https://x/v.mp4": 250})
    finally:
        urllib.request.urlopen, post_instagram.time.sleep = saved_open, saved_sleep
    expect(len(calls) == 3, f"옛 크기에서 멈추지 않았다(확인 {len(calls)}번)")
    src = (ROOT / "automation" / "post_instagram.py").read_text(encoding="utf-8")
    expect(src.count('kind="video", sizes={url:') == 3, "영상 게시 세 곳이 모두 크기 확인을 하지 않는다")
    return "옛 크기 2번 기다린 뒤 새 크기에서 통과 · 영상 게시 3곳 크기 확인"


def t_story_plain():
    """세로 스토리 검수(2026-12-23 운영자 '스토리 이미지 사이즈 안맞는다 검수좀하고 올려') — 3:4 카드가 스토리로 나가 제목이 잘렸다."""
    import story_plain as sp
    ok = ["제목", 72, 1200, 700, 1450]
    expect(sp.outside([ok]) == [] and [w for _, w in sp.outside([["뉴스", -40, 1200, 700, 1450], ["끝", 72, 1200, 1100, 1450], ["위", 72, 40, 700, 90], ["아래", 72, 1500, 700, 1800]])] == ["왼쪽", "오른쪽", "위", "아래"],
           "스토리 글자가 화면 밖·버튼 밑으로 나간 것을 못 잡는다")
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        expect(sp.check(d), "스토리 그림이 없는데 통과시킨다")
        for size, good in (("1080x1920", True), ("1080x1440", False)):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=white:s={size}", "-frames:v", "1", str(d / "s1_cover.jpg")], check=True)
            expect((sp.check(d) == []) == good, f"스토리 크기 {size} 판단이 틀렸다")
    for key in ("2026-12-23-evening", "2026-12-23-intro"):
        expect(sp.check(ROOT / "instagram" / key / "story") == [], f"{key} 스토리 크기가 1080×1920 이 아니다")
    return "크기 1080×1920 · 글자 자리(계정 줄·답장 칸)"


def t_news_clip():
    """뉴스 클립 릴스 꽉 찬 화면(2026-12-24~, 운영자 12/23 '릴스도 고치기') — 얼굴이 가운데 오게 자르기·두 사람 쌓기·원고 점검."""
    import news_clip as nc
    base = {"src": "a.mp4", "title": "가격이 올랐다,<br>얼마나?", "source": "x", "end": {"big": "두 곳에서 확인", "small": "설명"},
            "segs": [{"ss": 0, "du": 5, "frame": "one", "fx": 0.7, "subs": [{"html": "하나", "a": 0, "z": 2}, {"html": "둘", "a": 2, "z": 5}]}]}
    base["cover"] = {"seg": 1, "at": 2.5}
    expect(nc.check_spec(base) == ([], []), f"멀쩡한 원고를 막는다: {nc.check_spec(base)}")
    expect(nc.cover_at(base) == (0, 2.5, 0.7) and nc.cover_at({**base, "cover": None})[1] == 2.5 and any("표지" in x for x in nc.check_spec({**base, "cover": None})[1])
           and nc.check_spec({**base, "cover": {"seg": 2}})[0] and "<span class=a>얼마" not in nc.cover_html({**base, "title": "a<br><span class=a>얼마</span>"}), "릴스 표지(프로필 격자) 고르기가 어긋난다")
    film = {**base, "segs": [{**base["segs"][0], "frame": "film"}], "cover": {"ss": 9.5, "fx": 0.6}}   # 옛 광고 — 구간 밖의 장면도 표지로 쓸 수 있다
    expect(nc.check_spec(film) == ([], []) and nc.cover_at(film) == (0, 9.5, 0.6) and "1090px" in nc.cover_html(film) and "1090px" not in nc.cover_html(base), "옛 영상(film) 표지가 어긋난다")
    import copy
    for word, edit in (("fx", lambda d: d["segs"][0].pop("fx")), ("one·mid·two·stack·wide·film", lambda d: d["segs"][0].update(frame="full")),
                       ("겹쳐요", lambda d: d["segs"][0]["subs"][1].update(a=1.5)), ("0.3초", lambda d: d["segs"][0]["subs"].pop(0)),
                       ("13자", lambda d: d.update(title="한 줄이 너무 길어서 화면을 넘어가는 제목")), ("긴 줄표", lambda d: d["end"].update(small="올랐다 — 또")),
                       ("24자", lambda d: d.update(promo="가" * 25)), ("원본(src)", lambda d: d.pop("src"))):
        bad = copy.deepcopy(base); edit(bad)
        expect(any(word in x for x in nc.check_spec(bad)[0]), f"릴스 원고 점검이 '{word}' 를 못 잡는다: {nc.check_spec(bad)}")
    # 제목 너비(2027-01-02) — 숫자·영문·빈칸은 좁다. 글자 수로 세면 '로켓이 6.4km 가는 데'(14자)가 막힌다
    expect(nc.check_spec({**base, "title": "로켓이 6.4km 가는 데<br>10시간 걸렸다"})[0] == [] and any("13자" in x for x in nc.check_spec({**base, "title": "가나다라마바사아자차카타파하"})[0])
           and nc.title_width("가나") == 2 and nc.title_width("1 ") < 1, "제목 너비를 잘못 잰다")
    expect("font-size:106px" in nc.cover_html({**base, "title": "짧은 제목<br>둘째 줄"}) and "font-size:99px" in nc.cover_html({**base, "title": "월급 300만 원 피자에서<br>두 조각 반이 사라졌다"}),
           "표지 제목이 길 때 글자를 줄이지 않는다 — 세 줄이 되어 EDIT H. 와 겹친다")
    expect(nc.promo_of({}) == nc.PROMO and nc.promo_of({"promo": ""}) == "" and nc.check_spec({**base, "promo": ""}) == ([], []), "제목 위 표시를 빼려고 비워 둔 것을 기본 문구로 채운다")
    # 구간마다 다른 영상(12/26~) — 소리 크기를 맞추고, 끼우는 그림은 적은 자리를 당겨 채운다
    own = {**{k: v for k, v in base.items() if k != "src"}, "segs": [{**base["segs"][0], "src": "b.mp4"}]}
    expect(nc.check_spec(own) == ([], []) and nc.src_of(own, own["segs"][0]) == "b.mp4" and nc.src_of(base, base["segs"][0]) == "a.mp4", "구간에 적은 원본(src)을 쓰지 않는다")
    expect(nc.level_up({"a": -18.0, "b": -24.5}) == {"b": 6.5} and nc.level_up({"a": -10, "b": -40}) == {"b": 10.0} and nc.level_up({"a": -18, "b": -18.6}) == {} and nc.level_up({}) == {}, "두 영상의 소리 크기 맞추기가 어긋난다")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=1920x1080:d=0.1:r=30,drawbox=x=820:y=560:w=60:h=90:color=white:t=fill", "-vf",
                          nc._cut_crop({"w": 0.235, "fx": 0.4427, "cy": 0.56}, 1080, 1534) + "scale=1080:1534", "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    expect(nc._cut_crop({"src": "x"}, 1080, 1534) == "" and len(raw) == 1080 * 1534 and raw[767 * 1080 + 540] > 128 and raw[767 * 1080 + 200] < 128 and raw[300 * 1080 + 540] < 128, "끼우는 그림(cuts)에서 고른 자리가 가운데 오지 않는다")
    # 따라가기(fx2)·느린 다시보기(slow)·녹음 목소리(snd)·소리 키우는 한도(lift) — 12/26 누텔라 편
    move = "color=c=black:s=1920x1080:d=1:r=10[b];color=c=white:s=80x120:d=1:r=10[w];[b][w]overlay=x='1304-768*t/0.9':y=480"   # 흰 물건이 가로 0.70 → 0.30 으로 간다
    def follow(vf, n):
        raw = subprocess.run(["ffmpeg", "-v", "error", "-filter_complex", f"{move},{vf}scale=108:154[o]", "-map", "[o]", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
        return [raw[i * 108 * 154 + 77 * 108 + 54] > 128 for i in (0, n // 2, n - 1)] if len(raw) == n * 108 * 154 else len(raw)
    near = {"fx": 0.7, "fx2": 0.3, "w": 0.2, "cy": 0.5}
    expect(follow(nc._cut_crop(near, 1080, 1534, 0.9), 10) == [True] * 3 and follow(nc._cut_crop({**near, "fx2": 0.7}, 1080, 1534, 0.9), 10) == [True, False, False], "움직이는 물건을 따라가지 못한다(fx2)")
    one = subprocess.run(["ffmpeg", "-v", "error", "-filter_complex", f"{move}[v];" + nc._shot({"frame": "one", "du": 0.9, **near}, "v"), "-map", "[shot]", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    expect(len(one) == 10 * 1080 * 1534 and one[767 * 1080 + 540] > 128 and one[9 * 1080 * 1534 + 767 * 1080 + 540] > 128, "한 사람 화면(one)에서 고른 자리(w·cy·fx2)를 따라가지 못한다")
    n = len(subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=160x120:r=30:d=0.5", "-vf", nc._slow(0.5) + "fps=30", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout) // (160 * 120)
    expect(nc._slow(1) == "" and 27 <= n <= 31, f"느린 다시보기가 두 배로 늘어나지 않는다({n}장)")
    pod = {**base["segs"][0], "snd": {"src": "p.mp3", "ss": 812.5}}
    expect(nc.snd_of(base, pod) == ("p.mp3", 812.5) and nc.snd_of(base, base["segs"][0]) == ("a.mp4", 0.0) and nc.check_spec({**base, "segs": [pod]}) == ([], []), "녹음 목소리(snd)를 잘못 고른다")
    expect(nc.cut_src(base, base["segs"][0], {"ss": 1}) == "a.mp4" and nc.cut_src(base, base["segs"][0], {"src": "b.mp4", "ss": 1}) == "b.mp4", "그림만 바꾸는 대목에 원본을 안 적으면 구간의 원본을 쓰지 않는다(12/28 로봇 편이 만들다 멈췄다)")
    expect(any("snd" in x for x in nc.check_spec({**base, "segs": [{**pod, "snd": {"src": "p.mp3"}}]})[0])
           and any("slow" in x for x in nc.check_spec({**base, "segs": [{**pod, "cuts": [{"src": "b.mp4", "a": 0, "z": 1, "slow": 0.1}]}]})[0]), "시작 초가 없는 녹음이나 너무 느린 다시보기를 못 잡는다")
    expect(nc.level_up({"a": -14, "b": -40}, 28) == {"b": 26} and nc.level_up({"a": -14, "b": -40}) == {"b": 10.0}, "소리 키우는 한도(lift)가 어긋난다")
    # 말 없이 잡음만 나는 구간은 음량 평균에서 뺀다(12/28 달 편 — 넣었더니 그 영상만 9dB 커졌다), 한 대사만 작으면 up
    expect(abs(nc.speech_mean([(2, -41), (4, -20), (3, -19), (5, -40.6)]) + 19.571) < 0.01 and nc.speech_mean([(3, -30)]) == -30, "말 없는 구간까지 음량 평균에 넣는다")
    expect(nc.check_spec({**base, "segs": [{**base["segs"][0], "up": 2.5}]}) == ([], []) and any("up" in x for x in nc.check_spec({**base, "segs": [{**base["segs"][0], "up": 20}]})[0]), "구간 소리 키우기(up) 한도를 못 잡는다")
    st = {"frame": "stack", "boxes": [{"cx": .4, "cy": .3, "w": .4, "h": 500, "blur": [[.1, .1, .2, .1]]}, {"cx": .7, "cy": .5, "w": .3, "h": 360}]}
    expect(nc.check_spec({**base, "segs": [{**base["segs"][0], **st}]})[0] == [] and nc.check_spec({**base, "segs": [{**base["segs"][0], "frame": "stack"}]})[0], "두 곳 쌓기(stack) 원고 점검이 어긋난다")
    raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=0.1", "-filter_complex", nc._shot(st, "0:v"), "-map", "[shot]",
                          "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True)
    expect(len(raw.stdout) == 1080 * 860, f"stack 화면 크기가 1080×860 이 아니다: {raw.stderr.decode()[-200:]}")
    # 손에 든 물건(mid, 12/27 팀 쿡 편) — 자막·제목이 그림 밖에 있고, 원본 아래 글씨 띠(높이 83.7%부터)가 들어오지 않게 자를 수 있어야 한다
    held = {**base["segs"][0], "frame": "mid", "fx": .43, "w": .54, "cy": .425}
    raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=black:s=1920x1080:d=0.1:r=30,drawbox=x=0:y=904:w=1920:h=100:color=white:t=fill", "-filter_complex",
                          nc._shot(held, "0:v"), "-map", "[shot]", "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
    expect(len(raw) == 1080 * 860 and max(raw) < 60 and nc.check_spec({**base, "segs": [held]}) == ([], []) and "1090px" in nc.cover_html({**base, "segs": [held]})
           and any("'mid'" in x for x in nc.check_spec({**base, "segs": [{**{k: v for k, v in held.items() if k != "fx"}}]})[0]), "손에 든 물건 화면(mid)의 자르기·점검·표지가 어긋난다")
    later = lambda **k: nc.check_spec({**base, "segs": [{**base["segs"][0], "cards": [{"html": "<span class=a>9분</span> 뒤", "a": 0, "z": 1.1, "full": True, **k}]}]})[0]
    expect(later() == [] and any("full" in x for x in later(z=3)) and any("full" in x for x in later(html="그로부터 9분이 지난 뒤")) and later(z=3, full=False) == [], "시간이 건너뛴 자리의 큰 글자(full) 점검이 어긋난다")
    # 번호표·판정(12/29 AI 안경 편)·예능 자막(12/29 캔맥주 편) — 우리가 붙인 말이 그 사람 말로 읽히면 안 되고, 소리는 우리가 만든 셋뿐이다
    fun = lambda **k: nc.check_spec({**base, "segs": [{**base["segs"][0], "subs": [{"html": "하나", "a": 0, "z": 2}, {"show": True, "html": "난 여기서? <span class=y>상표부터 맞추는</span><br>선택을 해버려", "a": 2, "z": 5, **k}]}]})[0]
    expect(fun() == [] and fun(snd="두둥") == [] and any("who" in x for x in fun(who="장관")) and any("15자" in x for x in fun(html="한 줄이 너무 길어서 버튼에 가리는 자막")) and any("snd" in x for x in fun(snd="뿅"))
           and any("snd" in x for x in fun(show=False, snd="두둥")), f"예능 자막(show) 점검이 어긋난다: {fun()}")
    mark = lambda name, **k: nc.check_spec({**base, "segs": [{**base["segs"][0], name: [{"html": "땡!", "a": 1, "z": 2, **k}]}]})[0]
    expect(mark("stamps", snd="땡") == [] and mark("tags") == [] and mark("stamps", snd="뿅") and mark("stamps", z=9) and mark("tags", html="여섯 글자가 넘어요"), "번호표·판정 점검이 어긋난다")
    # 세어 보는 목록(12/31 '올해 유행한 것 8가지')의 큰 번호표 — 9자까지, 원고 점검과 그림 자리(높이)가 같이 간다
    expect(mark("tags", html="굿즈 모으기", big=True) == [] and any("9자" in x for x in mark("tags", html="아홉 글자가 넘는 이름표", big=True)) and any("5자" in x for x in mark("stamps", html="다섯 글자 넘음", big=True))
           and nc.TAG_Y + nc.TAG_BIG <= nc.BOX_Y["one"] + 340 and nc.TAG_BIG > 76, "큰 번호표(big) 점검이 어긋난다")
    with tempfile.TemporaryDirectory() as tmp:
        import wave
        from array import array
        loud = {}
        for kind in nc.CHIME:
            sec = nc.chime(kind, Path(tmp) / "c.wav")
            with wave.open(str(Path(tmp) / "c.wav")) as w:
                x = array("h", w.readframes(w.getnframes()))
                expect(w.getframerate() == 48000 and w.getnchannels() == 2 and abs(len(x) / 96000 - sec) < 0.01 and 0.8 < sec < 1.5 and max(map(abs, x[-960:])) < 400, f"'{kind}' 소리의 길이나 끝이 이상하다")
            loud[kind] = max(abs(v) for v in x) / 32768
        expect(0.14 < loud["두둥"] < 0.22 < loud["땡"] < 0.34 and 0.25 < loud["딩동댕"] < 0.34, f"소리 크기가 달라졌다: {loud}")
    # 인스타 화면이 덮는 자리(12/25 운영자 캡처) — 첫 3초 안내 띠가 '릴스 · 친구' 메뉴에 가렸었다. 그림도 자막도 서로 겹치지 않아야 한다
    expect(nc.SAFE_TOP >= 1920 * .14 and nc.CHIP_Y >= nc.SAFE_TOP and nc.TITLE_Y >= nc.CHIP_Y + 64 and nc.SRC_Y >= nc.TITLE_Y + 180, "위쪽 안내 띠·제목이 인스타 메뉴에 가리거나 서로 겹친다")
    expect(all(nc.BOX_Y[f] >= nc.SRC_Y + 40 and nc.SUB_Y[f] >= nc.BOX_Y[f] + nc.BOX[f][1] for f in ("film", "wide", "stack", "mid"))
           and all(nc.BOX_Y[f] + nc.BOX[f][1] <= 1920 for f in nc.BOX) and 1080 - nc.MARK_RIGHT <= nc.BTN_X, "그림·출처·자막 자리가 겹치거나 출처 표시가 버튼에 가린다")
    expect(nc.covered("띠", (290, 0, 790, 58), 214) and not nc.covered("띠", (290, 0, 790, 58), nc.CHIP_Y), "메뉴에 가린 띠를 못 잡거나 멀쩡한 띠를 막는다")
    expect(any("버튼" in x for x in nc.covered("자막", (150, 6, 930, 200), 1414)) and any("계정 줄" in x for x in nc.covered("자막", (300, 6, 700, 200), 1520))
           and any("좌우" in x for x in nc.covered("제목", (30, 6, 1050, 180), 328)) and any("넘쳐" in x for x in nc.covered("자막", (300, 6, 700, 269), 1310, 270))
           and nc.covered("자막", None, 0) == [] and nc.covered("자막", (191, 6, 869, 213), 1414, 270) == [], "가림 검사(버튼·계정 줄·좌우·넘침)가 어긋난다")
    expect(any("원본 전체" in x for x in nc.check_spec({**base, "segs": [{**base["segs"][0], "frame": None}]})[1]), "frame 을 안 쓴 구간을 알리지 않는다")
    expect("매일" not in nc.PROMO and len(nc.PROMO) <= 24 and all(nc.SUB_Y[f] + 270 <= 1700 for f in nc.BOX), "첫 3초 안내 문구나 자막 자리가 이상하다")
    # 원본 가로 70% 자리의 흰 막대가 'one' 화면 가운데로, 'two' 는 왼쪽 사람이 위·오른쪽 사람이 아래로 가는지 실제로 잘라 본다
    src = "color=c=black:s=1280x720:d=0.1:r=30,drawbox=x=876:y=0:w=40:h=720:color=white:t=fill"
    half = "color=c=black:s=1280x720:d=0.1:r=30,drawbox=x=640:y=0:w=640:h=720:color=white:t=fill"
    for f, lav, probes in (("one", src, {(540, 800): True, (200, 800): False}), ("mid", src, {(621, 400): True, (200, 400): False}), ("two", half, {(540, 200): False, (540, 900): True}), ("wide", src, {(756, 300): True, (300, 300): False}),
                           ("film", "color=c=black:s=640x480:d=0.1:r=30,drawbox=x=0:y=440:w=640:h=40:color=white:t=fill", {(540, 780): True, (540, 700): False})):
        w, h = nc.BOX[f]
        raw = subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", lav, "-filter_complex", nc._shot({"frame": f, "fx": 0.7}, "0:v"), "-map", "[shot]",
                              "-frames:v", "1", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True).stdout
        expect(len(raw) == w * h, f"frame {f}: 크기가 {w}×{h} 가 아니다({len(raw)})")
        for (x, y), white in probes.items():
            expect((raw[y * w + x] > 128) == white, f"frame {f}: ({x},{y}) 자리가 어긋났다 — 말하는 사람이 가운데 오지 않는다")
    with tempfile.TemporaryDirectory() as tmp:   # 지난 7일 릴스 제목 — 같은 이야기를 또 만들지 않게(12/26)
        for k in ("2026-12-18-news1", "2026-12-19-news1", "2026-12-23-news2", "2026-12-26-news2", "2026-12-27-news1"):
            (Path(tmp) / k).mkdir(); (Path(tmp) / k / "spec.json").write_text(json.dumps({"title": f"제목<br><span class=a>{k[5:10]}</span>"}), encoding="utf-8")
        (Path(tmp) / "2026-12-23-news2.json").write_text("{}", encoding="utf-8")   # 올린 기록
        (Path(tmp) / "2026-12-19-news1" / "spec.json").write_text(json.dumps({"title": "제목<br>12-19", "hold": "운영자가 안 올리기로 함"}), encoding="utf-8")
        got = nc.last_week("2026-12-26-news2", tmp, tmp)
        expect(got == [("2026-12-19-news1", "제목 12-19", "안 올리기로 함"), ("2026-12-23-news2", "제목 12-23", "올림"), ("2026-12-27-news1", "제목 12-27", "아직 안 올림")] and nc.last_week("x", tmp) == [], f"지난 7일·예약된 릴스를 잘못 고른다: {got}")
    # 구간 안에서 카메라가 바뀌면 그 시각을 알아내는지(12/23 시험 영상에서 5.3초에 두 사람 화면으로 바뀌며 둘 다 잘렸다)
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / "cut.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=30:d=1", "-f", "lavfi", "-i", "smptebars=s=320x180:r=30:d=1",
                        "-filter_complex", "[0][1]concat=n=2:v=1", "-pix_fmt", "yuv420p", str(f)], check=True)
        hit = nc.shot_changes(f, 0.5, 1.2)
        expect(len(hit) == 1 and 0.46 <= hit[0] <= 0.5, f"구간 안에서 화면이 바뀐 시각을 못 찾는다: {hit}")
        expect(nc.shot_changes(f, 0.1, 0.7) == [], "화면이 안 바뀐 구간을 바뀌었다고 한다")
    return "원고 점검 10가지 · 구간별 원본·소리 맞추기 · 따라가기·느린 다시보기·녹음 목소리 · 한 사람 가운데·두 사람 위아래·전체 화면·옛날 필름(4:3) · 화면 바뀜 찾기"

def t_clip_title2():
    """영상 도중에 제목이 몰래 바뀌는 놀이(title2, 1/4 말·양 편) — 바뀌는 동안은 한 구간 안에, 그 앞은 처음 제목·그 뒤는 바뀐 제목."""
    import news_clip as nc
    segs = [{"ss": 1, "du": 4.0, "frame": "one", "fx": 0.4}, {"ss": 6, "du": 6.0, "frame": "one", "fx": 0.4}, {"ss": 13, "du": 3.0, "frame": "one", "fx": 0.4}]
    base = {"src": "a.mp4", "title": "노란 선 넘는 말이", "source": "국회", "segs": segs, "end": {"big": "몇 개나 알아챘어요?"}, "cover": {"seg": 1}}
    turn = lambda at, fade, html="초록 선 넘는 양이": {**base, "title2": {"html": html, "at": at, "fade": fade}}
    got = lambda at, fade: [nc.title_at(turn(at, fade), i) for i in range(3)]
    expect(nc.title_at(base, 1) == "a" and got(5.0, 3.0) == ["a", (1.0, 3.0), "b"] and got(4.0, 6.0) == ["a", (0.0, 6.0), "b"], f"제목이 바뀌는 때가 어긋난다: {got(5.0, 3.0)} {got(4.0, 6.0)}")
    word = lambda spec: [x for x in nc.check_spec(spec)[0] if "제목" in x]
    expect(word(base) == [] and word(turn(5.0, 3.0)) == [], f"멀쩡한 제목을 막는다: {word(turn(5.0, 3.0))}")
    for name, spec in (("구간에 걸쳐 바뀜", turn(3.0, 2.0)), ("영상이 끝난 뒤", turn(20.0, 2.0)), ("글이 빔", turn(5.0, 3.0, "")), ("한 줄이 긺", turn(5.0, 3.0, "초록 선을 천천히 넘어가는 양이")), ("걸리는 초 없음", {**base, "title2": {"html": "양", "at": 5.0}})):
        expect(word(spec), f"바뀌는 제목이 잘못됐는데 지나친다: {name}")
    return "바뀌는 때 네 가지 · 잘못 적은 것 다섯 가지"


def t_clip_font():
    """릴스 글꼴이 없으면 받고, 그래도 없으면 굽지 않는다(12/31 — 새 컴퓨터에서 글꼴 없이 구워 두 편의 글씨가 말없이 바뀌었다)."""
    import tempfile
    import news_clip as nc
    from edith import fonts
    old, get = nc.FONT, fonts._ensure_pretendard
    env = os.environ.pop("EDITH_CLIP_FONT", None)
    try:
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "PretendardVariable.woff2"
            nc.FONT = f"file://{f}"
            calls = []
            fonts._ensure_pretendard = lambda: (calls.append(1), f.write_bytes(b"x"))[0]
            nc.ensure_font()
            nc.ensure_font()
            expect(calls == [1], f"글꼴이 없을 때 한 번만 받아야 한다: {calls}")
            f.unlink()
            fonts._ensure_pretendard = lambda: None
            try:
                nc.ensure_font()
                stopped = False
            except SystemExit as e:
                stopped = "글꼴" in str(e)
            expect(stopped, "글꼴이 끝내 없는데 그냥 굽는다")
    finally:
        nc.FONT, fonts._ensure_pretendard = old, get
        if env is not None:
            os.environ["EDITH_CLIP_FONT"] = env


def t_reels():
    """릴스 하루 세 편(12/29~, 운영자 12/28) — 시간표·예약 전 검사·올리는 사슬(가짜 시계로 하루를 돌려 본다)·성과 비교."""
    import datetime as dt
    import reels as R
    from edith.common import load_config
    cfg = load_config()
    s, tz = cfg["reels"], R.now_kst().tzinfo
    for i in range(7):      # 월~일
        day = (dt.date(2027, 1, 4) + dt.timedelta(days=i)).isoformat()
        t = [a for _, a in R.slots(day, cfg)]
        expect(len(t) == 3 and all((b - a).total_seconds() / 60 >= s["gap_min"] for a, b in zip(t, t[1:])), f"{day} 세 칸이 {s['gap_min']}분씩 떨어져 있지 않다")
        expect(all(a.hour >= 8 for a in t), f"{day} 제작 시간(06:30~08:00)이나 새벽에 칸이 있다")
    clock = lambda day: [f"{a:%H:%M}" for _, a in R.slots(day, cfg)]   # noqa: E731
    expect(clock("2027-01-01") == clock("2027-02-09") == s["slots"]["일"], "공휴일(신정·설 대체공휴일)이 주말 시간표가 아니다")
    expect(clock("2027-01-08") == s["slots"]["금"], "보통 금요일 시간표가 바뀌었다")
    # 예약 전 검사
    at = lambda d, h, m=0: dt.datetime(2027, 1, d, h, m, tzinfo=tz)   # noqa: E731
    good = dict(kind="이유", open="장면", who=["코스트코"], story="기름값이 싼 까닭", why="쇼츠 21만 회", proof=["https://x.y"], src=["a.mp4"],
                made=2026, now=dict(what="기름값이 석 달 만에 내렸다", date="2027-01-03", proof="https://n.ews"))
    other = {"old": dict(kind="시연", open="장면", who=["누텔라"], src=["b.mp4"])}
    line = [(at(4, 12, 30), "old", True)]
    ask = lambda t, a=at(5, 12, 30), o=other, ln=line: R.problems("new", a, {**good, **t}, ln, cfg, at(4, 13), o.get)   # noqa: E731
    expect(ask({}) == [], f"괜찮은 편을 막는다: {ask({})}")
    for name, bad in (("같은 회사", ask({"who": ["누텔라"]})), ("같은 원본", ask({"src": ["b.mp4"]})), ("가까운 시각", ask({}, at(4, 14))),
                      ("같은 날 같은 형식", ask({"kind": "시연"}, at(4, 19, 30))), ("숫자 없는 까닭", ask({"why": "재미있어 보여서"})), ("출처 없음", ask({"proof": []})),
                      ("새벽", ask({}, at(6, 2))), ("모르는 형식", ask({"kind": "그냥"})), ("이미 올림", ask({}, ln=[(at(4, 12, 30), "new", True)]))):
        expect(len(bad) == 1, f"예약 전 검사가 '{name}'을(를) 못 막는다: {bad}")
    # 옛날 영상은 일주일에 한 편, 나머지는 요즘 이야기에 올라탄 편만(운영자 12/29)
    now = good["now"]
    for name, bad in (("찍은 해 없음", ask({"made": None})), ("요즘 이야기 없음", ask({"now": None})), ("요즘 이야기 출처 없음", ask({"now": {**now, "proof": ""}})),
                      ("보름 넘은 이야기", ask({"now": {**now, "date": "2026-12-20"}})), ("날짜 꼴이 아님", ask({"now": {**now, "date": "1월 초"}})), ("아직 안 온 날짜", ask({"now": {**now, "date": "2027-01-09"}}))):
        expect(len(bad) == 1 and "topic." in bad[0], f"예약 전 검사가 '{name}'을(를) 못 막는다: {bad}")
    film = {"film": dict(kind="비법", open="장면", who=["듀폰"], src=["c.mp4"], made=1954)}
    was = [(at(4, 12, 30), "film", True)]
    expect(ask({"made": 1949, "now": None}) == [], f"일주일에 한 편인 옛날 영상까지 막는다: {ask({'made': 1949, 'now': None})}")
    expect(any("일주일에 한 편" in b and "01/11" in b for b in ask({"made": 1949}, at(10, 12, 30), film, was)), "엿새 만에 옛날 영상을 또 올린다")
    expect(ask({"made": 1949}, at(11, 12, 30), film, was) == [] and ask({}, at(5, 12, 30), film, was) == [], "일주일 지난 옛날 영상이나 요즘 영상을 막는다")
    expect(R.old_from(was, film.get)[1] == dt.date(2027, 1, 11) and R.old_from(line, other.get) == (None, None), "다음 옛날 영상을 올릴 수 있는 날이 틀리다")
    # 국회 회의장 화면도 일주일에 한 편(운영자 12/29 '국회말고 영상소스를 더 넓혀줘') — 다른 소스는 그대로 받는다
    hall = {"film": {"kind": "말문", "who": ["딴사람"], "story": "딴이야기", "made": 2026, "src": ["https://m.webcast.go.kr/vod/A.mp4"]}}
    expect(any("국회 회의장" in x and "01/11" in x for x in ask({"src": ["https://m.webcast.go.kr/vod/B.mp4"]}, at(10, 12, 30), hall, was)), "국회 화면을 일주일 안에 또 올린다")
    expect(not any("국회" in x for x in ask({"src": ["https://m.webcast.go.kr/vod/B.mp4"]}, at(11, 12, 30), hall, was) + ask({"src": ["https://voa.example/a.mp4"]}, at(5, 12, 30), hall, was)), "일주일 지난 국회 편이나 다른 소스까지 막는다")
    expect(R.hall_from(was, hall.get)[1] == dt.date(2027, 1, 11), "다음 국회 편을 올릴 수 있는 날이 틀리다")
    # 하루 세 편은 영상이 나온 곳도 모두 다르게(12/29 '국회말고 …' — 국회 다음에 한 곳만 몰리지 않게)
    voa = {"film": {"kind": "유행", "who": ["딴사람"], "story": "딴이야기", "made": 2026, "src": ["x.mp4"], "main": "https://voa-video-ns.akamaized.net/a_1080p.mp4"}}
    same = {"main": "https://www.voakorea.com/a/1.html"}
    expect([R.place({"main": u}) for u in ("https://ntv1.akamaized.net/hls/x.m3u8", "https://images-assets.nasa.gov/a.mp4", "https://cdn.media.ccc.de/a.mp4", "https://m.webcast.go.kr/a.mp4", "https://new.example/a.mp4", "")]
           == ["나사", "나사", "기술 행사 발표", "국회", "new.example", ""], "영상이 나온 곳을 잘못 읽는다")
    expect(len(ask(same, at(4, 19, 30), voa, was)) == 1 and "같은 날" in ask(same, at(4, 19, 30), voa, was)[0], f"같은 곳 영상을 하루에 두 편 올린다: {ask(same, at(4, 19, 30), voa, was)}")
    expect(ask(same, at(5, 12, 30), voa, was) == [] and ask({"main": "https://cdn.media.ccc.de/a.mp4"}, at(4, 19, 30), voa, was) == [] and ask({}, at(4, 19, 30), voa, was) == [], "다음 날 같은 곳이나 같은 날 다른 곳까지 막는다")
    # 크게 터진 편의 2편·3편은 같은 사람·원본이어도 된다(운영자 12/31 '참고해서 영상 더 만들어서 업로드해줘') — 새 내용으로, 하루에 하나, 세 편까지
    hit = {"one": dict(kind="시연", who=["라이라"], src=["qr.mp4"], main="https://cdn.media.ccc.de/qr.mp4", story="점만 남겨도 찍힌다"),
           "two": dict(kind="비법", who=["라이라"], src=["qr.mp4"], main="https://cdn.media.ccc.de/qr.mp4", story="둘로 갈라진다", sequel="one"),
           "three": dict(kind="이유", who=["라이라"], src=["qr.mp4"], main="https://cdn.media.ccc.de/qr.mp4", story="로고를 넣는다", sequel="one")}
    part2 = dict(who=["라이라"], src=["qr.mp4"], main="https://cdn.media.ccc.de/qr.mp4", sequel="one", story="반으로 가르면 두 글이 나온다")
    was1 = [(at(4, 12, 30), "one", True)]
    more = lambda t=part2, ln=was1, v=65000, a=at(5, 12, 30): R.problems("new", a, {**good, **t}, ln, cfg, at(4, 13), hit.get, lambda k: v)   # noqa: E731
    expect(more() == [], f"크게 터진 편의 2편을 막는다: {more()}")
    expect(len(more({k: v for k, v in part2.items() if k != "sequel"})) == 2, "2편이라고 적지 않아도 같은 사람·원본을 받는다")
    for name, bad in (("덜 터진 편", more(v=3000)), ("1편과 같은 이야기", more({**part2, "story": "점만 남겨도 찍힌다"})), ("올린 적 없는 1편", more({**part2, "sequel": "none"})),
                      ("네 번째 편", more(ln=was1 + [(at(5, 19, 30), "two", True), (at(6, 19, 30), "three", False)], a=at(7, 19, 30)))):
        expect(len(bad) >= 1 and ("1편" in bad[0] or "편까지만" in bad[0]), f"이어지는 편 검사가 '{name}'을(를) 못 막는다: {bad}")
    expect(any("하루에 하나" in x for x in more(ln=was1 + [(at(5, 19, 30), "two", False)], a=at(5, 12, 30))), "같은 이야기를 하루에 두 편 올린다")
    expect(R.next_kinds([], now=at(5, 13))[0] == "유행", "다음 형식 제안이 유행으로 시작하지 않는다")
    # 예약(book) 전체를 진짜 영상 검수로 — 12/28 첫 예약에서 검수 결과를 잘못 읽어 멈췄다(가짜 검수로만 시험했다)
    keep = {n: getattr(R, n) for n in ("ROOT", "QUEUE", "now_kst", "load_queue", "save_queue", "timeline")}
    with tempfile.TemporaryDirectory() as tmp:
        saved = []
        R.ROOT, R.now_kst, R.load_queue, R.timeline = Path(tmp), lambda: at(4, 13), lambda path=None: [], lambda *a: []
        R.QUEUE, R.save_queue = Path(tmp) / "queue.json", lambda items, path=None, stopped=None: saved.append(items)
        try:
            for name, pic in (("new-ok", "testsrc2=s=1080x1920:r=30:d=6"), ("new-stop", "color=c=gray:s=1080x1920:r=30:d=6")):
                f = Path(tmp) / "instagram" / name
                f.mkdir(parents=True)
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", pic, "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000", "-af", "loudnorm=I=-14:TP=-1.5,aresample=48000",
                                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", "-t", "6", str(f / "news_reel.mp4")], check=True)
                (f / "reel_cover.jpg").write_bytes(b"x")
                (f / "caption.txt").write_text("기름값이 싼 까닭이 있어요", encoding="utf-8")
                (f / "spec.json").write_text(json.dumps({"src": "a.mp4", "title": "기름값이<br>싼 까닭", "segs": [{"ss": 0, "du": 4, "frame": "wide", "subs": [{"html": "기름값", "a": 0, "z": 4}]}],
                                                         "end": {"big": "끝"}, "topic": {k: v for k, v in good.items() if k != "src"}}, ensure_ascii=False), encoding="utf-8")
            ok, stop = R.book("new-ok", "2027-01-05", "점심"), R.book("new-stop", "2027-01-05", "점심")
            early = R.book("new-ok", "2027-01-05", "점심", clock="14:30")      # 운영자가 당겨 달라고 했을 때(12/31) — 검사는 그대로
            R.timeline = lambda *a: [(at(5, 13), "near", True)]
            tight = R.book("new-ok", "2027-01-05", "점심", clock="14:30")
            R.timeline = lambda *a: []
            shutil.copytree(Path(tmp) / "instagram" / "new-ok", Path(tmp) / "instagram" / "2026-12-28-news9")   # 연말 선물이 찍힌 편을 새해로 옮길 때
            old_gift = R.book("2026-12-28-news9", "2027-01-05", "점심")
        finally:
            for n, v in keep.items():
                setattr(R, n, v)
    expect(ok == [] and saved and saved[0][0]["key"] == "new-ok" and len(saved[0][0]["sha"]) == 16, f"멀쩡한 편을 예약하지 못한다: {ok}")
    expect(any("영상 검수" in x and "멈춤" in x for x in stop) and len(saved) == 2, f"멈춘 영상을 예약한다: {stop}")
    expect(early == [] and saved[1][0]["at"] == "2027-01-05T14:30+09:00", f"정한 시각(--at)에 예약하지 못한다: {early}")
    expect(any("near" in x and "90분" in x for x in tight), f"시각을 따로 정하면 간격을 보지 않는다: {tight}")
    expect(any("끝 화면의 선물" in x for x in old_gift), f"끝난 선물이 찍힌 릴스를 새해에 예약한다: {old_gift}")
    import news_clip
    g = load_config()["gift"]
    last = dt.date.fromisoformat(g["until"])
    shown = [news_clip._gift((last - dt.timedelta(days=n)).isoformat()) for n in (3, 2, 0)]
    expect(shown[0] and shown[1:] == ["", ""] and news_clip._gift(g["from"]) == shown[0], f"사흘 안에 끝나는 선물이 릴스 끝 화면에 찍힌다: {shown}")
    # 취소 — 예약표에 남고, 다시 예약하면 풀리고, 두 주 지나면 지워진다
    with tempfile.TemporaryDirectory() as tmp:
        q, was = Path(tmp) / "queue.json", (R.QUEUE, R.now_kst)
        R.QUEUE, R.now_kst = q, lambda: at(5, 8, 38)
        try:
            R.save_queue([dict(key="k1", at=at(5, 8, 40).isoformat()), dict(key="k2", at=at(5, 12, 30).isoformat())], stopped={"old": "2026-12-01T09:00+09:00"})
            expect(R.load_stopped() == {}, "두 주 지난 취소 기록이 남는다")
            with contextlib.redirect_stdout(io.StringIO()):
                R.main(["cancel", "k1"])
            expect([x["key"] for x in R.load_queue()] == ["k2"] and list(R.load_stopped()) == ["k1"], "취소한 편이 예약표에 취소로 남지 않는다")
            R.save_queue(R.load_queue())
            expect(list(R.load_stopped()) == ["k1"], "다른 편을 고치면 취소 기록이 사라진다")
            # 게시 실행이 밀려났을 때 다시 부르기 전에 취소를 본다(12/29 08:38 사고 — 취소했는데 다시 불러 올라갔다)
            keep, slept, asked = {n: getattr(R, n) for n in ("public_is", "_pull", "_gh", "posted")}, R.time.sleep, []
            R.public_is, R._pull, R.posted, R.time.sleep = lambda k, sha: "", lambda: None, lambda k, root=None: None, lambda sec: None

            def gh(*a):
                if a[0] == "-X":
                    asked.append(a)
                    R.main(["cancel", "k2"])      # 부른 바로 뒤에 취소했다
                    return {}
                return {"workflow_runs": [{"id": 9, "status": "completed", "conclusion": "cancelled"}] if asked else []}
            R._gh = gh
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    why = R.post_one(dict(key="k2", sha="2"))
            finally:
                for n, f in keep.items():
                    setattr(R, n, f)
                R.time.sleep = slept
            expect(why == R.GONE and len(asked) == 1, f"취소한 편을 다시 부른다: {why} · {len(asked)}번")
        finally:
            R.QUEUE, R.now_kst = was
    # 게시 실행 쪽 — 준비하는 사이에 취소하면 공개하지 않는다
    import post_instagram as pi
    keep, seen = {n: getattr(pi, n) for n in ("publish_video", "wait_public", "reel_cover_params", "publish")}, []
    stops = R.load_stopped
    with tempfile.TemporaryDirectory() as tmp:
        for n in ("news_reel.mp4", "caption.txt"):
            (Path(tmp) / n).write_text("글", encoding="utf-8")
        pi.publish_video, pi.wait_public, pi.reel_cover_params = lambda *a: None, lambda *a, **k: None, lambda *a: {"cover_url": "https://x/c.jpg"}
        pi.publish = lambda g, uid, cid, what: seen.append(cid) or "77"
        g = type("G", (), {"call": lambda self, *a, **k: {"id": "c1"}, "wait_ready": lambda self, *a, **k: None})()
        try:
            got = []
            for off in ({}, {"k9": "2027-01-05T08:38+09:00"}):
                R.load_stopped = lambda path=None, fresh=False: off if fresh else {}
                with contextlib.redirect_stdout(io.StringIO()):
                    got.append(pi.post_news(g, "u", "k9", Path(tmp), False, "https://x"))
        finally:
            R.load_stopped = stops
            for n, f in keep.items():
                setattr(pi, n, f)
    expect(got == ["77", None] and seen == ["c1"], f"취소한 릴스를 공개하거나 멀쩡한 릴스를 막는다: {got} {seen}")
    # 사슬 — 가짜 시계
    items = [dict(key="k1", at=at(5, 8, 40).isoformat(), slot="아침", sha="1", title="하나"), dict(key="k2", at=at(5, 12, 30).isoformat(), slot="점심", sha="2", title="둘"),
             dict(key="s1", at=at(5, 16, 30).isoformat(), slot="저녁", sha="3", title="세션이 올림", by="session"), dict(key="k3", at=at(6, 8, 40).isoformat(), slot="아침", sha="4", title="다음 날")]
    names = ("now_kst", "_pull", "load_queue", "posted", "others_posted", "post_one", "_gh", "tell")
    keep, slept, told = {n: getattr(R, n) for n in names}, R.time.sleep, []

    def day(start, fail=(), skip=(), busy=()):
        clock, done, calls = [start], [], []
        R.now_kst, R._pull, R.load_queue = lambda: clock[0], lambda: None, lambda path=None: items
        R.posted = lambda k, root=None: {"id": "1"} if k in [d for _, d in done] else None
        R.others_posted = lambda: list(busy)
        R._gh = lambda *a: calls.append(a) or {}

        def post(x):
            if x["key"] in fail:
                return fail[x["key"]] if isinstance(fail, dict) else "못 올림"
            done.append((clock[0].strftime("%d %H:%M"), x["key"]))
            return ""
        R.post_one = post
        told.clear()
        R.tell = lambda key, title, why="": told.append((key, title, why))

        def tick(sec):
            clock[0] += dt.timedelta(seconds=sec)
        R.time.sleep = tick
        code = R.chain(290, skip)
        return code, done, calls, clock[0]
    try:
        code, done, calls, end = day(at(5, 7, 25))
        expect(code == 0 and done == [("05 08:38", "k1")] and len(calls) == 1 and end == at(5, 12, 15), f"아침 사슬이 08:40 편만 올리고 이어받을 실행을 부르지 않는다: {done} {calls} {end}")
        expect(told == [("k1", "하나", "")], f"올린 릴스의 링크를 보내지 않는다: {told}")
        code, done, calls, end = day(at(5, 12, 15), skip=["k1"])
        expect(code == 0 and done == [("05 12:28", "k2")] and not calls, f"이어받은 사슬이 12:30 편을 올리고 끝나지 않는다(세션이 올릴 편을 건드렸나): {done} {calls}")
        code, done, calls, _ = day(at(5, 7, 25), fail=["k1"])
        expect(code == 1 and not done and len(calls) == 1 and "inputs[skip]=k1" in calls[0], f"못 올린 편을 빼고 남은 편을 새 실행에 넘기지 않는다: {calls}")
        expect(told == [("k1", "하나", "못 올림")], f"못 올린 이유를 알리지 않는다: {told}")
        code, done, calls, _ = day(at(5, 8, 30), fail={"k1": R.GONE})
        expect(code == 0 and done == [("05 12:28", "k2")] and not calls and [k for k, *_ in told] == ["k2"], f"취소한 편을 실패로 알리거나 남은 편을 올리지 않는다: {done} {told}")
        code, done, *_ = day(at(5, 8, 30), busy=[at(5, 8, 20)])
        expect(done[0] == ("05 08:51", "k1"), f"다른 게시물과 31분을 띄우지 않는다: {done}")
        code, done, calls, _ = day(at(5, 10, 31), skip=["k2"])
        expect(not done and not calls and code == 0, f"두 시간 넘게 늦은 편을 올리려 한다: {done}")
    finally:
        for n, f in keep.items():
            setattr(R, n, f)
        R.time.sleep = slept
    # 정리 — 올린 지 하루 지난 영상 파일만, 세 편을 시작한 날부터. 길이를 적고 지우며 표지·원고는 남긴다
    import collect_metrics as cm
    keep = R.ROOT, R.posted, cm.INSTAGRAM_DIR, cm.LENGTHS
    with tempfile.TemporaryDirectory() as tmp:
        up = {"2026-12-27-news3": 9, "2026-12-29-news3": 9, "2026-12-29-news4": 9, "2027-01-03-news2": 2, "2027-01-04-news3": 1, "2027-01-04-news2": None}   # 올린 지 며칠
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x284:r=10:d=2", "-pix_fmt", "yuv420p", f"{tmp}/v.mp4"], check=True)
        for k in up:
            (Path(tmp) / "instagram" / k).mkdir(parents=True)
            (Path(tmp) / "instagram" / k / "spec.json").write_bytes(b"x")
            (Path(tmp) / "instagram" / k / "news_reel.mp4").write_bytes(b"x" if k.endswith("29-news4") else Path(f"{tmp}/v.mp4").read_bytes())   # 29-news4 는 길이를 못 읽는 파일
        try:
            cm.INSTAGRAM_DIR, cm.LENGTHS = Path(tmp) / "instagram", Path(tmp) / "lengths.json"
            R.ROOT, R.posted = Path(tmp), lambda k, root=None: {"id": "1", "at": (at(5, 13) - dt.timedelta(days=up[k])).isoformat()} if up[k] else None
            before, gone = cm._clip_seconds("2026-12-29-news3"), [k for k, _ in R.tidy(now=at(5, 13))]
            after = cm._clip_seconds("2026-12-29-news3")
        finally:
            R.ROOT, R.posted, cm.INSTAGRAM_DIR, cm.LENGTHS = keep
        left = sorted(f.parent.name for f in Path(tmp).glob("instagram/*/news_reel.mp4"))
        expect(gone == ["2026-12-29-news3", "2027-01-03-news2"] and len(left) == 4 and len(list(Path(tmp).glob("instagram/*/spec.json"))) == 6, f"빼면 안 되는 영상을 뺐다: {gone} 남음 {left}")
        expect(before and before == after, f"영상을 뺀 뒤 길이가 사라진다: {before} → {after}")
    # 깨우기 — 오늘 올릴 편이 남았는데 기다리는 실행이 없을 때만 부른다
    keep = {n: getattr(R, n) for n in ("now_kst", "load_queue", "posted", "_gh")}
    try:
        R.load_queue, R.posted = lambda path=None: items, lambda k, root=None: None
        for clock, status, want, n in ((at(5, 8, 20), "completed", "불렀어요", 1), (at(5, 8, 20), "in_progress", "기다리는 중", 0), (at(4, 20), "completed", "없어요", 0)):
            calls = []
            R.now_kst = lambda c=clock: c
            R._gh = lambda *a, s=status, c=calls: ((c.append(a) or {}) if "-X" in a else {"workflow_runs": [{"id": 1, "status": s}]})
            said = R.wake()
            expect(want in said and len(calls) == n, f"깨우기가 틀렸다({clock:%d %H:%M} {status}): {said} {calls}")
    finally:
        for n, f in keep.items():
            setattr(R, n, f)
    # 성과 비교 — 하루 뒤 값, 밀린 편 빼기
    snap = lambda a, *v: [(a + dt.timedelta(hours=h), dict(at=a.isoformat(), views=n, reach=n, seconds=30, avg_watch_s=15, saved=1, shares=1)) for h, n in v]   # noqa: E731
    rows = R.table({"a": snap(at(2, 8, 40), (5, 100), (26, 900), (99, 5000)), "b": snap(at(3, 12, 30), (24, 2000)), "c": snap(at(3, 13, 30), (24, 90))}, lambda k: dict(kind="이유", open="장면", title=k))
    expect([r["views"] for r in rows] == [900, 2000, 90] and [r["pushed"] for r in rows] == [False, False, True], f"하루 뒤 값·밀린 편을 잘못 고른다: {rows}")
    expect(R.group(R.fair(rows), lambda r: r["kind"]) == [("이유", 2, 1450, 4)], "밀린 편이 비교에 들어간다")
    # 붙잡은 정도 — 3초에 넘긴 사람을 덜어 낸 값, 늦게 재기 시작한 편은 나중 값에서
    expect(R.hold(dict(skip=40, avg_watch_s=18.6, seconds=30)) == 100 and R.hold(dict(skip=40, avg_watch_s=0.5, seconds=30)) == 0 and R.hold(dict(avg_watch_s=15, seconds=30)) is None, "남은 사람이 본 비율을 잘못 낸다")
    late = snap(at(2, 8, 40), (26, 900), (99, 5000)); late[1][1].update(skip=50, avg_watch_s=9.75)
    got = R.table({"a": late}, lambda k: dict(kind="이유", open="장면", title=k))[0]
    expect((got["views"], got["skip"], got["hold"], R.held(got)) == (900, 50, 60, "58% 이상"), f"나중에 잰 넘김 비율을 쓰지 않는다: {got}")
    expect([r["views"] for r in R.fair([dict(views=v, age=26) for v in (9, 49, 50, 900)])] == [50, 900], "올렸다 지운 편(9회)을 비교에 섞는다")
    five = [dict(views=v, hold=h) for v, h in ((10, 1), (20, 2), (30, 3), (40, 5), (50, 4))]
    expect(R.together(five, lambda r: r["hold"]) == .9 and R.together(five[:4], lambda r: r["hold"]) is None, "순위 상관을 잘못 낸다")
    # 예약표와 워크플로
    wf = (ROOT / ".github" / "workflows" / "reels.yml").read_text(encoding="utf-8")
    expect("reels.py chain" in wf and "cancel-in-progress: false" in wf and "actions: write" in wf, "reels.yml 이 사슬을 부르지 않는다")
    expect("- EDIT H reels chain" in (ROOT / ".github" / "workflows" / "alerts.yml").read_text(encoding="utf-8"), "릴스 게시가 실패해도 알림이 가지 않는다")
    todo = R.pending(R.load_queue())
    for x in todo:
        f = ROOT / "instagram" / x["key"] / "news_reel.mp4"
        expect(f.exists() and R.sha16(f) == x["sha"], f"예약표 {x['key']} 의 영상이 검수한 파일과 다르다 — 다시 book")
    return f"예약 {len(todo)}편"


def t_reel_link():
    """릴스가 올라가면 링크를 운영자 메일로(2026-12-28 운영자 '내일 릴스도 올라가면 링크 보내줘')."""
    import alert
    import reels as R
    tz, sent = now_kst().tzinfo, []
    keep = alert.POSTED, alert.load_config, alert.send_mail, os.environ.get("RUN_STARTED"), os.environ.get("GITHUB_TRIGGERING_ACTOR")
    rec = lambda t, link="https://www.instagram.com/reel/AAA/": json.dumps({"news_reel": {"id": "1", "at": t, "permalink": link}})   # noqa: E731
    with tempfile.TemporaryDirectory() as tmp:
        try:
            alert.POSTED = Path(tmp)
            (Path(tmp) / "2026-12-28-news2.json").write_text(rec("2026-12-28T12:30:02+09:00"))
            (Path(tmp) / "2026-12-28-news3.json").write_text(rec("2026-12-28T19:31:10+09:00", "https://www.instagram.com/reel/BBB/"))
            (Path(tmp) / "2026-12-28.json").write_text(json.dumps({"carousel": {"id": "9", "at": "2026-12-28T19:32:00+09:00"}}))
            alert.send_mail = lambda s, body, dry=False: sent.append((s, body)) or True
            conf = {"reels": {"link_mail_until": "2026-12-29"}}
            alert.load_config = lambda: conf
            now = dt.datetime(2026, 12, 28, 19, 34, tzinfo=tz)
            os.environ["RUN_STARTED"] = "2026-12-28T10:29:00Z"      # KST 19:29 에 시작한 게시 실행
            expect(alert.reel_link(now=now) == 0 and len(sent) == 1 and "reel/BBB/" in sent[0][1] and "19:31" in sent[0][1], f"방금 올라간 릴스 하나만 보내지 않는다: {sent}")
            expect("우주복" in sent[0][0] and not sent[0][0].startswith("[EDIT H]"), f"제목에 릴스 이름이 없거나 답장 집계와 섞인다: {sent[0][0]}")
            os.environ["RUN_STARTED"] = "2026-12-28T10:45:00Z"      # 릴스 뒤의 다른 게시
            alert.reel_link(now=now)
            expect(len(sent) == 1, "다른 게시가 끝났을 때 같은 링크를 또 보낸다")
            for until, day, n in (("2026-12-29", 30, 0), ("", 30, 1), (None, 28, 0)):   # 정한 날까지 · 빈 값이면 계속 · 없으면 안 보냄
                sent.clear()
                conf["reels"] = {} if until is None else {"link_mail_until": until}
                alert.mail_reel("2026-12-28-news3", "제목", now=now.replace(day=day))
                expect(len(sent) == n, f"link_mail_until={until!r} 인 12/{day} 에 {len(sent)}통")
            # 사슬의 알림 — 못 올린 이유는 봇이 다시 부른 실행에서만(사람이 부른 실행은 alerts.yml 이 알린다), 메일이 막혀도 멈추지 않는다
            sent.clear()
            for who, n in (("github-actions[bot]", 1), ("someone", 1)):
                os.environ["GITHUB_TRIGGERING_ACTOR"] = who
                R.tell("k", "하나", "못 올림")
                expect(len(sent) == n, f"{who} 가 부른 실행의 실패 알림이 {len(sent)}통")
            conf["reels"] = {"link_mail_until": ""}
            expect(R.tell("없는-키", "하나") is None, "기록이 없을 때 사슬이 멈춘다")
        finally:
            alert.POSTED, alert.load_config, alert.send_mail = keep[:3]
            for k, v in (("RUN_STARTED", keep[3]), ("GITHUB_TRIGGERING_ACTOR", keep[4])):
                os.environ.pop(k, None) if v is None else os.environ.update({k: v})
    wf = ROOT / ".github" / "workflows"
    a, r, p = ((wf / f"{n}.yml").read_text(encoding="utf-8") for n in ("alerts", "reels", "post-instagram"))
    name = re.search(r"^name: (.+)$", p, re.M).group(1)
    job = a[a.index("\n  reel-link:"):a.index("\n  wait:")]
    expect(f"workflow_run.name == '{name}'" in job and "triggering_actor.login != 'github-actions[bot]'" in job and "alert.py reel-link" in job and "RUN_STARTED" in job, "alerts.yml 의 릴스 링크 작업이 게시 워크플로를 못 알아본다")
    expect(all(x in r for x in ("SMTP_USER: ${{ secrets.SMTP_USER }}", "SMTP_PASSWORD: ${{ secrets.SMTP_PASSWORD }}", 'reels.py link "$LINK"', 'reels.py chain --skip "$SKIP"')), "reels.yml 이 메일을 보낼 수 없다")
    return "올라간 편만 한 번 · 정한 날까지 · 못 올린 이유"


def t_site_exclude():
    """공개 사이트에 안 올리는 파일(_config.yml, 12/28~) — 공개 페이지·게시·메일이 쓰는 것까지 빠지면 안 된다."""
    import reels as R
    from edith import site
    text = (ROOT / "_config.yml").read_text(encoding="utf-8")
    keys = re.findall(r"^([a-z_]+):", text, re.M)
    expect(keys == ["exclude"], f"_config.yml 에 다른 설정이 있다 — 사이트 만드는 방식이 바뀐다: {keys}")
    pats = R.unpublished()
    expect(len(pats) == len(re.findall(r"^\s*-", text, re.M)) >= 4, f"빼는 목록을 다 못 읽는다: {pats}")
    private = {"automation", "content", "drafts", "AGENTS.md", "README.md"}
    expect(private.issubset(set(pats)), "독자 사이트에 운영 자료가 들어간다")
    hid = lambda path: R.hidden(path, pats)   # noqa: E731
    unused = lambda f: f.endswith("/news_reel.mp4") and not R.posted(f.split("/")[1])   # noqa: E731 — 만들고 올리지 않은 릴스(12/31)
    ls = subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True, text=True).stdout.splitlines()
    out = [f for f in ls if hid(f)]
    bad = [f for f in out if f.split("/", 1)[0] not in private and not unused(f) and (not (f.startswith("instagram/") and f.endswith(".png")) or "_cover.png" in f)]
    lost = [x["key"] for x in R.pending(R.load_queue()) if hid(f"instagram/{x['key']}/news_reel.mp4")]
    expect(not lost, f"예약한 릴스 영상이 사이트에서 빠져 그날 못 올린다: {lost}")
    expect("공개 사이트에서 뺐어요" in R.book("2026-12-29-news4", "2027-01-20", "아침")[0], "사이트에서 뺀 영상을 예약한다")
    expect(all(hid(f) for f in ("automation/subscribers_sync.json", "automation/sent/2026-12-30.json", "content/2026-12-30.json", "drafts/check.html")), "운영 파일이 사이트에 포함된다")
    expect(not bad, f"빼면 안 되는 파일이 빠진다: {bad[:3]}")
    day = "2026-12-28"
    need = [f"{day}.html", "index.html", "contact.html", "subscribe.html", "unsubscribe.html", "manifest.json", "story.html", "og_image.png", "assets/mascot/avatar-192.png", f"instagram/{day}/01_edit_h_{day}_cover.png", f"instagram/{day}/ig/02_edit_h_{day}_today.jpg",
            f"instagram/{day}/story/s1_pick.jpg", f"instagram/{day}-news3/news_reel.mp4", f"instagram/{day}-news3/reel_cover.jpg", f"assets/photos/{day}_x.jpg"]
    expect(not [f for f in need if hid(f)], f"공개해야 할 것이 빠진다: {[f for f in need if hid(f)]}")
    # 공개 페이지가 부르는 그림
    seen = 0
    for f in [*ROOT.glob("*.html"), *ROOT.glob("*.xml"), ROOT / "manifest.json"]:
        for ref in set(re.findall(r"instagram/20[\w./-]+\.(?:png|jpg|mp4)", f.read_text(encoding="utf-8"))):
            seen += 1
            expect(not hid(ref), f"{f.name} 이 쓰는 {ref} 가 사이트에서 빠진다")
    # 카드 모음 페이지 — 새 호와 지난 호 모두 공개되는 그림만
    page = site.gallery_figures([f"01_edit_h_{day}_cover.png", f"02_edit_h_{day}_today.png", f"10_edit_h_{day}_follow.png"])
    refs = re.findall(r'(?:src|href)="([^"]+)"', page)
    expect(refs.count(f"ig/02_edit_h_{day}_today.jpg") == 3 and f"01_edit_h_{day}_cover.png" in refs and not [r for r in refs if hid(f"instagram/{day}/{r}")], f"카드 모음이 빠진 그림을 부른다: {refs}")
    expect(page.count("onerror=") == 2, "지워진 JPG 자리가 깨진 그림으로 남는다")
    pages = sorted(ROOT.glob("instagram/*/index.html"))
    for f in pages:
        lost = [r for r in re.findall(r'(?:src|href)="([^":]+\.(?:png|jpg))"', f.read_text(encoding="utf-8")) if hid(f"instagram/{f.parent.name}/{r}")]
        expect(not lost, f"instagram/{f.parent.name}/ 가 빠진 그림을 부른다: {lost[:2]}")
    return f"운영 자료와 비공개 원본 {len(out)}개 제외 · 공개 페이지 그림 {seen}개와 카드 모음 {len(pages)}장 그대로"


def t_reel_tools():
    """터진 쇼츠 찾기(reel_radar)·받은 영상 보기(reel_kit) — 조회수 읽기, 채널 평소의 몇 배, 새로 는 편. 인터넷은 쓰지 않는다."""
    import reel_kit as rk
    import reel_radar as rr
    nums = {"1.7만": 17000, "1,109만": 11090000, "960": 960, "1.1억": 110000000, "2.3M": 2300000, "조회수 없음": None}
    expect({k: rr.number(k) for k in nums} == nums, f"조회수를 잘못 읽는다: {[(k, rr.number(k)) for k in nums]}")
    lock = {"shortsLockupViewModel": {"accessibilityText": "고기, 고르는 법, 조회수 1.1만회 - Shorts 동영상 재생", "onTap": {"innertubeCommand": {"reelWatchEndpoint": {"videoId": "abc"}}}}}
    got = rr.parse("<script>var ytInitialData = " + json.dumps({"x": [lock]}, ensure_ascii=False) + ";</script>")
    expect(got == [("abc", "고기, 고르는 법", 11000)], f"쇼츠 목록을 잘못 읽는다: {got}")
    hit = rr.breakouts({"ch": [(str(i), "보통", 1000) for i in range(25)] + [("hit", "터진 편", 150000)], "few": [("x", "편수 적음", 9000000)]}, 6, 100000)
    expect([(round(r[0]), r[2], r[4]) for r in hit] == [(150, "ch", "hit")], f"채널 평소의 몇 배인지 잘못 센다: {hit}")
    expect([len(rr.news(hit, m)[0]) for m in ({}, {"hit": {"views": 140000}}, {"hit": {"views": 100000}})] == [1, 0, 1], "새로 터졌거나 크게 는 편을 못 가린다")
    with tempfile.TemporaryDirectory() as tmp:
        v, buf = f"{tmp}/v.mp4", io.StringIO()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=320x240:r=25:d=1.5", "-f", "lavfi", "-i", "color=c=white:s=320x240:r=25:d=1.5",
                        "-filter_complex", "[0][1]concat=n=2:v=1:a=0", "-pix_fmt", "yuv420p", v], check=True)
        with contextlib.redirect_stdout(buf):
            rk.cuts(v, 0, 3)
            rk.sheet(v, f"{tmp}/s.jpg", 0, 3, 0.5, 6)
        expect(buf.getvalue().startswith("1번") and Path(f"{tmp}/s.jpg").stat().st_size > 1000, f"장면이 바뀐 자리를 못 찾는다: {buf.getvalue()}")
    # 위성사진(earth, 12/31~) — 자리와 해를 잘못 적으면 찍기 전에 멈춘다
    expect(rk.spot("37.383, 126.645,11.5", 1987, None) == (37.383, 126.645, 11.5, 1987, 2022) and rk.spot("25,55,9", 0, None)[3:] == (1984, 2022), "위성사진 자리를 잘못 읽는다")
    for text, a, b in (("송도", 0, None), ("37.3,126.6", 0, None), ("126.6,37.3,11", 0, None), ("37.3,126.6,18", 0, None), ("37.3,126.6,11", 1980, None), ("37.3,126.6,11", 2010, 2005), ("37.3,126.6,11", 1990, 2026)):
        try:
            rk.spot(text, a, b)
        except ValueError:
            continue
        raise AssertionError(f"없는 자리나 해를 받아들인다: {text} {a}~{b}")
    # 휴대폰에서 보이는 폭(phone, 12/31~) — 양옆 81·999 와 버튼 자리 904 에 줄이 그어진 아홉 칸
    with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()):
        v, o, px = f"{tmp}/v.mp4", f"{tmp}/o.jpg", f"{tmp}/o.rgb"
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-f", "lavfi", "-i", "color=c=black:s=1080x1920:r=10:d=8", "-pix_fmt", "yuv420p", v], check=True)
        rk.phone(v, o, 8.0)
        subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", o, "-f", "rawvideo", "-pix_fmt", "rgb24", px], check=True)
        raw = Path(px).read_bytes()
    w = 270 * 9; h = len(raw) // 3 // w
    at = lambda x, y: raw[3 * (y * w + x):3 * (y * w + x) + 3]   # noqa: E731
    expect(h in (354, 355, 356) and all(at(270 * k + 20, 100)[2] > 90 and at(270 * k + 249, 100)[2] > 90 and at(270 * k + 226, 300)[0] > 90 and max(at(270 * k + 226, 100)) < 60 for k in (0, 4, 8)), f"보이는 폭을 잘못 그린다: {h} {[tuple(at(x, 100)) for x in (20, 249, 226)]} {tuple(at(226, 300))}")
    return "조회수 · 평소의 몇 배 · 새로 는 편 · 장면 바뀜 · 위성사진 자리 · 휴대폰 폭"


def t_reel_trends():
    """요즘 유행 모아 보기(reel_trends, 12/29~ 운영자 '최신 트렌드로') — 네 곳의 글에서 이름·날짜·주소만 읽는다. 인터넷은 쓰지 않는다."""
    import reel_trends as rt
    md = ("# 모음\n\n### 1. 신발 챌린지 (챌린지)\n\n설명이에요.\n**예시 영상:** [가](https://www.youtube.com/watch?v=abc-1)\n\n"
          "### 2. 연애의 조건 (댄스)\n\n11월 28일에 처음 목록에 오름\n[나](https://www.youtube.com/shorts/xyz_2)\n")
    expect(rt.shorts(md) == [("신발 챌린지", "챌린지", "?", "https://www.youtube.com/watch?v=abc-1"), ("연애의 조건", "댄스", "11/28", "https://www.youtube.com/shorts/xyz_2")], f"숏폼 유행을 잘못 읽는다: {rt.shorts(md)}")
    rss = ('<?xml version="1.0"?><rss xmlns:ht="https://trends.google.com/trending/rss"><channel><item><title>스크린골프</title><ht:approx_traffic>1000+</ht:approx_traffic><ht:news_item>'
           '<ht:news_item_title>골프 &amp;quot;대회&amp;quot;</ht:news_item_title><ht:news_item_url>https://n/1</ht:news_item_url><ht:news_item_source>조선일보</ht:news_item_source></ht:news_item></item>'
           '<item><title>김은지</title></item></channel></rss>')
    expect(rt.searches(rss) == [("스크린골프", "1000+", '골프 "대회"', "조선일보", "https://n/1"), ("김은지", "", "", "", "")] and rt.searches("막힘") == [], f"검색어를 잘못 읽는다: {rt.searches(rss)}")
    home = '<a href="/post/2026%EB%85%84-ai-%EC%A0%95%EB%A6%AC">x</a><a href="/post/2026년-12월-마지막-주-sns-트렌드밈-top-10">y</a>'
    url, heads = rt.weekly(home, read=lambda u: "<h2>1위. 후스 후스</h2><h2>들어가며</h2><h3>2위. <b>두고 갈 것들</b></h3>")
    expect("sns-" in url and "%" in url and heads == ["1위. 후스 후스", "2위. 두고 갈 것들"] and rt.weekly("없음") == ("", []), f"이번 주 밈을 잘못 읽는다: {url} {heads}")
    farm = '<a class="c" href="https://gogumafarm.kr/meme/"><img></a><a href="https://gogumafarm.kr/meme/">유행 밈 소개 12월 최신 모음</a><a href="https://gogumafarm.kr/tag/sns/">태그 이름이 길어도 뺀다 정말로</a>'
    expect(rt.articles(farm) == [("유행 밈 소개 12월 최신 모음", "https://gogumafarm.kr/meme/")], f"유행 글을 잘못 읽는다: {rt.articles(farm)}")
    from datetime import date
    page = ('<article id="meme-a" class="meme" data-cat="meme" data-year="2026" data-text="x"><h3 class="meme-title">이런 선택 <span class="rom">I CHOOSE</span></h3><p>2026년 11월 18일에 나와 40초 쇼츠가 12월 15일 기준 826만 회, 12월 30일에는 더 볼 것.</p></article>'
            '<article id="meme-b" class="meme" data-cat="food" data-year="2026" data-text="x"><h3 class="meme-title">쪽파라면</h3><p>2026년 12월 21일 53만 7,500회</p></article>'
            '<article id="meme-c" class="meme" data-cat="meme" data-year="2026" data-text="x"><h3 class="meme-title">거제 야호</h3><p>2026년 7월 3일</p></article>')
    got = rt.memes(page, today=date(2026, 12, 29))
    expect([(str(d), n, v, u.rsplit("#")[1]) for d, n, v, u in got] == [("2026-12-21", "쪽파라면", 53.75, "meme-b"), ("2026-12-15", "이런 선택", 826.0, "meme-a")], f"밈 목록을 잘못 읽는다(앞날 날짜·지난 밈을 빼야 한다): {got}")
    listing = '<a href="/contents/2026-12-08_2026-12-11/analysis-report"></a><a href="/contents/2026-12-16_2026-12-19/analysis-report"></a><a href="/contents/2026-12-japan/thumb"></a>'
    url, rows = rt.hot_reels(listing, read=lambda u: "<article><h3>뷰티 1위 @a: 특가 화면</h3><p>조회수 742,000은 팔로워 2,065 대비 26.19배다. 이 계정의 최근 11개 평균(이 게시물 제외) 2,178회 대비 340.63배이고</p></article>"
                             "<article><h3>홈 1위 @b: 긴 우산</h3><p>조회 3,545,439회로 팔로워 5,426명 대비 653.42배다. 이 게시물 제외 최근 11개 평균 165,992회 대비 21.4배, 카테고리</p></article><article><h3>숫자 없음</h3><p>글</p></article>")
    expect(url.endswith("/2026-12-16_2026-12-19/analysis-report") and [(round(v, 1), t, w[-4:]) for v, t, w in rows] == [(354.5, 21.4, "긴 우산"), (74.2, 340.63, "특가 화면"[-4:])] and rt.hot_reels("") == ("", []),
           f"인스타 인기 릴스를 잘못 읽는다: {url} {rows}")
    return "숏폼 유행 · 이번 주 밈 · 밈 날짜·조회수 · 인스타 인기 릴스 · 검색어 · 글"


def t_assembly_sync():
    """국회 영상 받기 — 시작초가 조각 경계에 걸려도 소리와 화면이 맞나(12/29 — 소리 조각이 0.02초 길어 12초 앞 조각부터 받았다). 가짜 스트림으로 잰다."""
    with tempfile.TemporaryDirectory() as tmp:
        cut = lambda n: ["-hls_time", "2", "-hls_playlist_type", "vod", "-hls_segment_type", "fmp4", "-hls_fmp4_init_filename", f"{n}_init.mp4", "-hls_segment_filename", f"{n}%d.m4s", f"{n}.m3u8"]   # noqa: E731
        on = "between(t,4.5,4.8)"
        for n, src, enc in (("v", f"color=c=black:s=160x90:r=30:d=8,drawbox=c=white:t=fill:enable='{on}'", ["-c:v", "libx264", "-g", "60", "-keyint_min", "60", "-sc_threshold", "0", "-pix_fmt", "yuv420p"]),
                            ("a", f"sine=frequency=1000:d=8:r=44100,volume='{on}':eval=frame", ["-c:a", "aac"])):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", src, *enc, *cut(n)], check=True, cwd=tmp)
        (Path(tmp) / "playlist.m3u8").write_text('#EXTM3U\n#EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="a",NAME="a",URI="a.m3u8"\n#EXT-X-STREAM-INF:BANDWIDTH=1,AUDIO="a"\nv.m3u8\n', encoding="utf-8")
        got = {}
        for name, more in (("구운 것", []), ("--copy", ["--copy"])):
            out = f"{tmp}/out{len(more)}.mp4"
            subprocess.run([sys.executable, str(Path(__file__).with_name("fetch_assembly_hls.py")), f"file://{tmp}", "4", "2", out, *more], check=True, capture_output=True)
            pic = subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-vf", "fps=30,scale=1:1,format=gray", "-f", "rawvideo", "-"], capture_output=True, check=True).stdout
            snd = subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-ac", "1", "-ar", "8000", "-f", "s16le", "-"], capture_output=True, check=True).stdout
            loud = next(i for i in range(0, len(snd), 2) if abs(int.from_bytes(snd[i:i + 2], "little", signed=True)) > 1500) / 16000
            got[name] = (next(i for i, b in enumerate(pic) if b > 128) / 30, loud)
        expect(all(abs(v - a) < 0.1 and 0.35 < v < 0.65 for v, a in got.values()), f"소리와 화면이 어긋난다(화면, 소리): {got}")
        expect(not [p for p in Path(tmp).iterdir() if p.is_dir()], "받다 만 조각 폴더를 남긴다")
    return " · ".join(f"{k} 화면 {v:.2f}초 = 소리 {a:.2f}초" for k, (v, a) in got.items())


def t_find_clips():
    """릴스 영상 찾기(12/26~, 운영자 12/25 '영상 소스범위를 완전 넓혀서') — 조건이 걸린 영상을 빼는지, 날짜·주소를 맞게 읽는지. 인터넷은 쓰지 않는다."""
    import find_clips as fc
    from datetime import date
    files = [{"type": "H264_480", "language": "INT", "url": "https://v/480p.mp4?latest=1"}, {"type": "H264_1080", "language": "EN", "url": "https://v/1080p-eng.mp4"},
             {"type": "H264_1080", "language": "INT", "url": "https://v/1080p-qaa.mp4?latest=2"}]
    mine = {"year": 2026, "holders": [{"language": "DE", "content": "Europäische Union"}, {"language": "EN", "content": "European Union"}], "scopes": []}
    item = lambda ref, **k: {"reference": ref, "titles": [{"language": "EN", "content": "<p>Midday press briefing from 17/12/2026</p>"}], "summaries": [{"language": "EN", "content": "TikTok &amp;amp; fine"}],
                             "personalities": [{"title": "Paula Pinho"}], "copyright": mine, "startDateTime": "2026-12-17T11:23:00.000Z", "duration": 519.36, "isDownloadable": True, "embargo": " ", "solrVideoFiles": files, **k}
    rows, cut = fc.eu_parse({"items": [item("I-1"), item("I-2", copyright={**mine, "scopes": [{"value": [{"content": "Non-commercial use"}]}]}),
                                       item("I-3", copyright={**mine, "holders": [{"content": "ANDCO A/S"}]}), item("I-4", isDownloadable=False), item("I-5", embargo="2027-01-01")]})
    expect([r["id"] for r in rows] == ["eu:I-1"] and cut == 4, f"조건이 걸린 유럽연합 영상을 못 뺀다: {[r['id'] for r in rows]}, {cut}")
    expect(rows[0]["file"] == "https://v/1080p-qaa.mp4" and rows[0]["len"] == "8:39" and rows[0]["title"].startswith("TikTok & fine") and "© European Union, 2026, CC BY 4.0(I-1)" in rows[0]["credit"],
           f"원래 목소리 파일이나 출처 문구가 어긋난다: {rows[0]}")
    today = date(2026, 12, 26)
    for text, want in (("12/16/26", "2026-12-16"), ("09.24.2026", "2026-09-24"), ("Tuesday, December 15", "2026-12-15"), ("11-10-2026", "2026-11-10"), ("January 14", "2026-01-14"), ("없음", "")):
        expect(fc.us_date(text, today=today) == want, f"미국식 날짜 '{text}' 를 {fc.us_date(text, today=today)} 로 읽는다")
    page = ('<h3><a href="/committee-activity/hearings/roblox-and-online-gaming">Roblox and Online Gaming: Digital Playgrounds</a></h3><time>11/17/26</time>'
            '<h3><a href="/committee-activity/hearings/executive-business-meeting-1">Executive Business Meeting</a></h3><time>11/12/26</time>'
            '<h3><a href="https://www.judiciary.senate.gov/committee-activity/hearings/hiding-in-plain-sight">TIME CHANGE: Hiding in Plain Sight</a></h3><time>11/10/26</time>')
    got = fc.senate_parse(page, "법사위", True, today)
    expect([(g["date"], g["title"]) for g in got] == [("2026-11-17", "Roblox and Online Gaming: Digital Playgrounds (법사위)"), ("2026-11-10", "Hiding in Plain Sight (법사위)")], f"청문회 목록을 잘못 읽는다: {got}")
    one = '<iframe src="https://www.senate.gov/isvp/?auto_play=false&amp;comm=judiciary&amp;poster=x.png&amp;filename=judiciary111726p&amp;stt=0"></iframe>'
    expect(fc.isvp(one).endswith("/2036788/judiciary/judiciary111726p/master.m3u8") and fc.isvp("<p>없음</p>") == "" and fc.isvp(one.replace("judiciary111726p", "../x")) == "", "청문회 영상 주소가 어긋난다")
    sure = fc.senate_sure({**got[0], "date": "2026-11-18", "credit": "영상(2026-11-18, x)"}, one, today)
    expect(sure["date"] == "2026-11-17" and "2026-11-17" in sure["credit"], f"영상 파일 이름으로 날짜를 바로잡지 않는다: {sure}")
    rows, cut = fc.archive_parse({"response": {"docs": [{"identifier": "a", "title": "Ad", "year": 1950, "licenseurl": "http://creativecommons.org/licenses/publicdomain/"},
                                                        {"identifier": "b", "title": "Trailer", "licenseurl": "https://creativecommons.org/licenses/by-nc/4.0/"}]}})
    expect([r["id"] for r in rows] == ["archive:a"] and cut == 1 and rows[0]["cond"] == "퍼블릭 도메인", "비상업 조건의 옛 필름을 못 뺀다")
    film = lambda lic: {"title": "File:x.webm", "videoinfo": [{"url": "u", "height": 1080, "extmetadata": {"LicenseShortName": {"value": lic}, "Artist": {"value": "<b>A</b>"}}}]}
    rows, cut = fc.commons_parse({"query": {"pages": {"1": film("CC BY 4.0"), "2": film("CC BY-SA 4.0"), "3": film("CC0")}}})
    expect([r["cond"] for r in rows] == ["CC BY 4.0", "CC0"] and cut == 1, f"동일조건(BY-SA) 영상을 못 뺀다: {rows}")
    vtt = "WEBVTT\n\n00:00:01.000 --> 00:00:03.000 line:0\nHELLO THERE\n\n00:00:03.000 --> 00:00:05.500\nHELLO THERE\nGENERAL\n\n"
    expect(fc.vtt_lines(vtt) == [(1.0, "HELLO THERE"), (3.0, "GENERAL")], f"굴러가는 자막을 되풀이해 센다: {fc.vtt_lines(vtt)}")
    # VOA 한국어 코너·CCC 발표(12/29~, 운영자 '국회말고 영상소스를 더 넓혀줘')
    li = lambda n, slug, day, t: f'<li class="x"><span class="date date--mb" >{day}</span><a href="/a/{slug}{n}.html" ><h4 class="media-block__title" title="{t}">{t}</h4></a></li>'   # noqa: E731
    rows, cut = fc.voa_parse(li(8237240, "", "2026&#xB144; 12&#xC6D4; 18&#xC77C;", "[오늘의 바이브] 팥붕? 슈붕?") + li(8239995, "the_vibe_ep_14/", "2026년 12월 25일", "&quot;손맛&quot;에 빠진 이유") + li(8241059, "", "2026년 12월 29일", "트럼프 대통령, 쿠바 공습"), "오늘의 바이브")
    expect([(r["id"], r["date"]) for r in rows] == [("voa:8237240", "2026-12-18"), ("voa:8239995", "2026-12-25")] and cut == 1, f"VOA 목록을 잘못 읽거나 정치 소식을 못 뺀다: {rows}, {cut}")
    rows, _ = fc.ccc_parse({"events": [{"slug": "a", "title": "A", "persons": ["X"], "view_count": 3, "date": "2026-12-27T10:00", "length": 2351}, {"slug": "b", "title": "B", "persons": [], "view_count": 90, "date": "2026-12-28"}]})
    expect([r["id"] for r in rows] == ["ccc:b", "ccc:a"] and rows[1]["len"] == "39:11" and rows[1]["date"] == "2026-12-27", f"CCC 발표를 조회수 순으로 못 읽는다: {rows}")
    # NASA 최근 영상(12/29~ 2차) — 사진·앞날 날짜·겹친 것은 빼고 최근 것부터
    n = lambda i, day, kind="video": {"data": [{"nasa_id": i, "date_created": f"{day}T00:00:00Z", "media_type": kind, "title": i}]}   # noqa: E731
    rows = fc.nasa_new({"items": [n("a", "2026-12-21"), n("p", "2026-12-28", "image")]}, {"collection": {"items": [n("b", "2026-12-23"), n("a", "2026-12-21"), n("late", "2027-12-16")]}}, today=date(2026, 12, 29))
    expect([r["id"] for r in rows] == ["nasa:b", "nasa:a"], f"NASA 최근 영상을 잘못 고른다: {[r['id'] for r in rows]}")
    # 공개 논문에 붙은 영상(12/31~) — 조건이 걸린 논문·영상이 아닌 첨부는 빼고, 고쳐 낸 논문은 새 판만
    doc = lambda num, lic: {"pmcid": num, "license": lic, "title": "Yawn", "authorString": "Pedruzzi L, Palagi E.", "pubYear": "2025", "firstPublicationDate": "2025-01-01"}   # noqa: E731
    rows, cut = fc.paper_parse({"resultList": {"result": [doc("PMC1", "cc by"), doc("PMC2", "cc by-nc-nd"), doc("PMC3", "cc by")]}}, lambda num: {"PMC1": [("PMC1.1/a b.mov", 22e6), ("PMC1.1/t.docx", 9)], "PMC2": [("PMC2.1/x.mp4", 1)]}.get(num, []))
    expect([r["id"] for r in rows] == ["paper:PMC1.1/a b.mov"] and cut == 1 and rows[0]["file"].endswith("/PMC1.1/a%20b.mov") and rows[0]["credit"] == "영상: Pedruzzi L 외(2025), CC BY", f"논문 영상을 잘못 고른다: {rows}, {cut}")
    old, fc.fetch = fc.fetch, lambda *a, **k: "".join(f"<Contents><Key>{x}</Key><Size>5</Size></Contents>" for x in ("PMC1.1/a.mp4", "PMC1.2/a.mp4", "PMC1.1/b&amp;c.mp4"))
    try:
        expect(sorted(fc.paper_files("PMC1")) == [("PMC1.1/b&c.mp4", 5), ("PMC1.2/a.mp4", 5)], f"고쳐 낸 논문의 옛 판까지 보여 준다: {fc.paper_files('PMC1')}")
    finally:
        fc.fetch = old
    links = dict(fc.by_hand("TikTok", "틱톡"))
    expect(any("%ED%8B%B1%ED%86%A1" in u for u in links.values()) and not any(h in " ".join([fc.EU_API, *[u for u, _ in fc.SENATE.values()]]) for h in ("youtube", "nanuri", "gongu", "coverr")),
           "자동 검색을 막은 곳을 두드리거나 한국어 링크가 깨졌다")
    return "VOA 한국어·CCC·NASA 최근 목록 · 논문 영상 · 유럽연합 조건·원래 목소리 · 청문회 날짜·주소 · 옛 필름·위키미디어 조건 · 자막 되풀이"


def t_find_assembly():
    """국회 영상 주소(12/28~, 운영자 컴퓨터 없이) — 중계 안내(live_play)와 달력에 적힌 회의에서 실제로 열렸던 주소가 그대로 나오는지. 인터넷은 쓰지 않는다."""
    import find_assembly as fa
    say = lambda folder, ct3: lambda url, referer: json.dumps({"xthmb": folder and f"//thumb.webcast.go.kr/api/thumbnail/{folder}", "xct1": "22", "xct2": "439", "xct3": ct3})   # noqa: E731
    audit = {"xdate": "20261006", "xcode": "56", "xcgcd": "DCM00005622439A101", "xname": "과방위", "xdesc": "10:00"}
    plain = {"xdate": "20261207", "xcode": "37", "xcgcd": "DCM000037224391301", "xname": "국방위", "xdesc": "14:00"}
    law = {"xdate": "20261022", "xcode": "25", "xcgcd": "DCM00002522439A701", "xname": "법사위", "xdesc": "10:00"}
    base = "https://m.webcast.go.kr/vod/_definst_/FULL/2026"
    got = fa.address(dict(audit), read=say("gwabang", "A1"))
    expect(got == f"{base}/gwabang/DHP5622439A1_01_202610061000.mp4", f"국정감사 영상 주소가 어긋난다: {got}")
    got = fa.address(dict(plain), 2, say("gukbang", "13"))
    expect(got == f"{base}/gukbang/DHP372243913_02_202612071400.mp4", f"정회 뒤 영상 주소가 어긋난다: {got}")
    got = fa.address(dict(law), read=say("beopsa", "A8"))
    expect(got == f"{base}/beopsa/DHP2522439A8_01_202610221000.mp4", f"달력과 영상의 회의 번호가 다른 날(법사위 10/22) 주소가 어긋난다: {got}")

    def broken(url, referer):
        raise OSError("막힘")
    expect(fa.address(dict(plain), read=broken) is None and fa.address(dict(plain), read=say("", "13")) is None
           and fa.address({**plain, "xdesc": "본회의 산회 직후"}, read=say("gukbang", "13")) is None, "폴더나 시각을 모르는 회의의 주소를 지어낸다")
    return "국정감사·상임위 주소 · 정회 뒤 영상 · 달력과 번호가 다른 날 · 모르는 회의는 주소를 지어내지 않음"


def t_check_reel():
    """릴스 검수(check_reel) — 움직이는 영상은 통과, 정지 사진+천천히 확대·멈춤·화면 빈틈·소리 끊김은 막는다(운영자 12/10)."""
    import check_reel
    out = []
    with tempfile.TemporaryDirectory() as tmp:
        t = Path(tmp)
        lav = ["ffmpeg", "-v", "error", "-y"]
        tone = ["-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000"]
        enc = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest"]
        # 움직이는 영상 6초(testsrc2 는 매 화면 움직인다)
        subprocess.run(lav + ["-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=6", *tone, "-af", "volume=0.3",
                              *enc, "-t", "6", str(t / "ok.mp4")], check=True)
        # 정지 사진 + 천천히 확대 5초 + 끝 1초
        subprocess.run(lav + ["-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=1:d=1", "-frames:v", "1", str(t / "s.png")], check=True)
        subprocess.run(lav + ["-loop", "1", "-i", str(t / "s.png"), *tone, "-filter_complex",
                              "[0:v]scale=2160:3840,zoompan=z='1.0+0.04*on/180':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=180:s=1080x1920:fps=30[v]",
                              "-map", "[v]", "-map", "1:a", "-af", "volume=0.3", *enc, "-t", "6", str(t / "still.mp4")], check=True)
        # 소리가 2초 끊긴 영상
        subprocess.run(lav + ["-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=8", *tone, "-af", "volume=0.3,volume=enable='between(t,2,4.5)':volume=0",
                              *enc, "-t", "8", str(t / "gap.mp4")], check=True)
        # 원본이 모자라 0.6초 동안 그림이 없는 영상(12/26 누텔라 편 초안)
        subprocess.run(lav + ["-i", str(t / "ok.mp4"), "-vf", "select='not(between(t,2,2.6))'", "-fps_mode", "passthrough", "-c:v", "libx264", "-c:a", "copy", str(t / "hole.mp4")], check=True)
        expect(check_reel.frame_gaps(str(t / "ok.mp4")) == [], "멀쩡한 영상에서 빈틈을 찾는다")
        d, p = check_reel.check(str(t / "hole.mp4"), end=0.5)
        expect(any("화면 빈틈 2.0~2.6초" in x for x in p), f"그림이 없는 곳을 못 잡는다: {p}")
        d, p = check_reel.check(str(t / "ok.mp4"), end=0.5)
        expect(not [x for x in p if "음량" not in x], f"움직이는 영상을 막는다: {p}")
        d, p = check_reel.check(str(t / "still.mp4"), end=0.5)
        expect(any("정지 사진" in x or "화면 멈춤" in x for x in p), f"정지 사진+확대를 못 잡는다: {p}")
        d, p = check_reel.check(str(t / "gap.mp4"), end=0.5)
        expect(any("소리 끊김" in x for x in p), f"소리 끊김을 못 잡는다: {p}")
        out.append("움직임 통과 · 정지 사진 막음 · 소리 끊김 막음 · 화면 빈틈 막음")
    return " · ".join(out)


def t_claims():
    """원인 단정·비교 기준·표본(claims.py, 2026-12-29 호~) — 12/27 '알바생 영상 하나에 매장 매출 71.5%↑' 를 막고, 같은 소식을 나눠 말한 원고는 통과한다."""
    import copy
    from edith import claims
    bad = {"date": claims.CLAIMS_FROM, "format3": True, "title": "광고 한 편 없이, 토스트 매출은 왜 뛰었을까",
           "big_issue": {"title": "알바생 영상 한 편, 이삭토스트 매장 매출 71.5% 늘었다", "short": "알바생 영상에 이삭토스트 71.5%↑", "why": [],
                         "paragraphs": ["숫자로도 확인됐어요. 카드 매출을 연동한 매장 250곳을 봤대요. 12월 셋째 주 매장당 주간 매출이 10월 마지막 주보다 71.5% 늘었어요."],
                         "sources": [{"name": "견본신문", "url": "https://e.com/1"}]},
           "cards": {"cover": {"title": "광고 한 편 없이\n==토스트 매출==은 왜 뛰었을까", "sub": "알바생 영상 하나에 매장 매출 71.5%↑"},
                     "issues": [{"headline": "말없이 구운 15분\n매장 매출 71.5%↑", "body": "한 달에 2760만회가 나왔고, 매장당 주간 매출이 71.5% 늘었대요."}]},
           "instagram": {"caption": "이삭토스트 알바생 영상 하나에 매장 매출이 71.5% 늘었대요."}}
    got = claims.problems(bad)
    expect(len(got) == 3 and "원인 하나와" in got[0] and "언제와 비교한" in got[1] and "250곳" in got[2] and "pick_claim_reason" in got[-1], f"12/27 원고를 못 막는다: {got}")
    good = copy.deepcopy(bad)
    good["big_issue"].update(title="알바생 토스트 영상 2760만 회, 매장 매출도 늘었다", short="이삭토스트 매장 250곳, 10월 말보다 71.5%↑")
    good["cards"]["cover"]["sub"] = "매장 250곳 주간 매출, 10월 말보다 71.5%↑"
    good["cards"]["issues"][0].update(headline="말없이 구운 15분\n한 달 2760만 회", body="매장 250곳의 12월 셋째 주 매출은 10월 마지막 주보다 71.5% 늘었대요.")
    good["instagram"]["caption"] = "매장 250곳의 주간 매출은 10월 마지막 주보다 71.5% 늘었어요. 본사는 새 메뉴와 배달 할인도 함께 영향을 줬다고 봤고요."
    expect(not claims.problems(good) and not claims.notes(good), f"기준·표본을 밝힌 원고가 걸린다: {claims.problems(good)} {claims.notes(good)}")
    for name, change in (("전날 호", {"date": "2026-12-28"}), ("예비 호", {"rewind": True}), ("지난 형식", {"format3": False})):
        expect(not claims.problems({**bad, **change}) and not claims.notes({**bad, **change}), f"{name}에 새 검사가 걸린다")
    moved = {**good, "cards": {**good["cards"], "issues": [{"no": 2, "headline": "다른 소식"}, {"no": 1, "headline": "영상 하나에 매출 71.5%↑"}]}}
    expect(any("카드 01 '영상 하나에" in x for x in claims.problems(moved)), "H PICK 카드를 배열 뒤에 적으면 검사를 비켜 간다")
    why = {**bad, "pick_claim_reason": "두 기사 모두 영상 뒤 250곳 주간 매출이라고 씀"}
    expect(not claims.problems(why) and any("250곳" in x for x in claims.notes(why)), "사유 한 줄을 적어도 막히거나, 보고에 안 남는다")
    expect(all("한 줄" in claims.problems({**bad, "pick_claim_reason": r})[0] for r in ("", "  ", "두\n줄", ["목록"])), "빈 사유·두 줄 사유가 통과한다")
    for ok in ("하루에 3만 명이 다녀갔고 1년 전보다 12% 늘었어요", "한국은행이 금리를 0.25%p 내렸어요", "마케터 96.2%가 이미 쓰고 있대요", "코스피가 0.8% 내렸어요", "택배 요금을 10% 올렸어요",
               "올해 매출이 12% 늘었어요", "세 시간 만에 접속이 3배로 뛰었어요"):
        expect(not claims.unbased(ok) and not claims.causal(ok), f"멀쩡한 문장이 걸린다: {ok}")
    for ng in ("매출이 71.5% 늘었어요", "공급 물량이 20%대 늘었대요", "증가율은 1.6%였대요"):
        expect(claims.unbased(ng), f"언제와 비교했는지 없는 문장을 놓친다: {ng}")
    arts = {"https://e.com/1": {"body": "본사는 새 메뉴 판매와 배달 할인, 영상 관심이 함께 작용한 것으로 봤다. 매장은 900곳이다."}}
    expect([n for n, _ in claims.other_causes(bad, arts)] == ["견본신문"] and not claims.other_causes(bad, {}), "기사가 든 다른 이유를 안 보여 준다")
    raw = _f3_sample(claims.CLAIMS_FROM)
    before = _f3_err(raw, claims.CLAIMS_FROM) or ""
    raw["cards"]["cover"]["sub"] = "영상 하나에 매출 71.5%↑"
    after = _f3_err(raw, claims.CLAIMS_FROM) or ""
    expect("원인 하나와" not in before and "원인 하나와" in after, f"빌드가 이 검사를 부르지 않는다: {after[:200]}")
    return "12/27 원고 막음 · 나눠 말한 원고 통과 · 사유 한 줄 · 기사 속 다른 이유"


def t_mail_head():
    """메일 머리글(edith/mail_head.py, 2026-12-27~) — 제목 띄어쓰기와 수신 거부 주소가 받는 쪽까지 그대로 가고, 메일 앱의 '구독 취소'로 온 메일도 명단에서 빠진다."""
    import email
    import email.header
    import urllib.parse
    import send_newsletter as sn
    import sync_subscribers as ss
    cfg, me, reader = load_config(), "sender@example.com", "reader+1@example.com"

    def arrive(msg):   # smtplib 이 내보내는 모양 그대로 → 받는 쪽이 읽는 제목
        back = email.message_from_bytes(msg.as_bytes(policy=msg.policy.clone(linesep="\r\n")))
        return back, str(email.header.make_header(email.header.decode_header(back["Subject"])))
    issues = json.loads((ROOT / "manifest.json").read_text(encoding="utf-8"))["issues"]
    broken = [(i["date"], got) for i in issues if (got := arrive(sn.build_message(i, "<p>x</p>", reader, cfg, me))[1]) != sn.subject_line(i, cfg)]
    expect(not broken, f"도착한 메일 제목이 원래 제목과 다르다 {len(broken)}개: {broken[:3]}")
    for msg in (sn.build_message(issues[-1], "<p>x</p>", reader, cfg, me), ss.welcome_message(me, reader, cfg, first=issues[-1])):
        head = arrive(msg)[0]["List-Unsubscribe"]
        links = re.findall(r"<([^>]+)>", head)
        expect("=?" not in head and len(links) == 2 and re.fullmatch(re.escape(cfg["site_url"].rstrip("/")) + r"/unsubscribe\.html#id=[0-9a-f]{48}", links[1]),
               "메일 앱의 수신 거부 링크가 잘못됐다")
        subject = urllib.parse.unquote(links[0].split("?subject=")[1])
        expect(links[0].startswith(f"mailto:{me}?") and ss.UNSUB_SUBJECT in subject and subject.startswith("[EDIT H]"), f"'구독 취소'로 온 메일을 명단 정리가 못 찾는다: {subject}")
    asks = {"구독 취소 버튼": ({"From": f"Reader <{reader}>"}, "This message was automatically generated by Gmail. help@other.com", reader),
            "수신 거부 폼": ({"From": "Formspree <noreply@formspree.io>", "Reply-To": reader}, "email: x@y.com", reader),
            "운영자 자신": ({"From": me}, "", None)}
    for name, (heads, body, want) in asks.items():
        m = email.message.EmailMessage()
        for k, v in heads.items():
            m[k] = v
        m.set_content(body)
        expect(ss.submitted_address(m, me) == want, f"{name}: 신청한 주소를 잘못 읽는다 {ss.submitted_address(m, me)}")
    left = [p.name for p in [*AUTOMATION.glob("*.py"), *(AUTOMATION / "edith").glob("*.py")]
            if p.name not in ("selftest.py", "mail_head.py") and "EmailMessage(" in p.read_text(encoding="utf-8")]
    expect(not left, f"new_mail() 을 쓰지 않는 메일: {left}")
    return f"제목 {len(issues)}개 그대로 도착 · 수신 거부 주소 · 메일 앱 '구독 취소'"


def t_day_status():
    """발행 상태(day_status.py, 2026-12-27~) — 스토리를 사람이 올리는 날이 메일·카드 실패로 읽히지 않고, 늦은 메일과 빠진 카드 기록은 드러난다."""
    import inspect
    import collect_metrics
    import day_status as ds
    import post_instagram as pi
    tmp = Path(tempfile.mkdtemp())
    try:
        def put(rel, data):
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_text(json.dumps(data), encoding="utf-8")
        mail = lambda at, bad=0: {"sent": 13, "failed": bad, "sent_at_kst": at}   # noqa: E731
        car = {"carousel": {"id": "1", "at": "2026-12-27T08:01:00+09:00"}}
        for day, sent, log in (("2026-12-27", mail("2026-12-27T08:03:00"), {**car, "story_error": "creator"}),
                               ("2026-12-26", mail("2026-12-26T10:47:00"), {**car, "story_manual": "creator"}),
                               ("2026-12-25", mail("2026-12-25T08:03:00", 2), {**car, "story_error": "400 (code 100)"}),
                               ("2026-12-24", mail("2026-12-24T08:03:00"), {**car, "story": {"id": "9", "ids": ["9", "8"], "at": "2026-12-24T08:05:00"}, "reel": {"id": "7"}}),
                               ("2026-12-23", mail("2026-12-23T08:03:00"), None), ("2026-12-22", None, None),
                               ("2026-12-20", mail("2026-12-20T08:03:00"), {"carousel_held": {"at": "2026-12-20T08:00:40+09:00", "why": "code 100"}})):
            put(f"r/content/{day}.json", {})
            if sent:
                put(f"a/sent/{day}.json", sent)
            if log:
                put(f"a/ig_posted/{day}.json", log)
        kw = {"base": tmp / "a", "root": tmp / "r", "now": dt.datetime(2026, 12, 27, 12, 0)}
        got = {d: {k: v[0] for k, v in ds.status(f"2026-12-{d}", **kw).items()} for d in range(21, 28)}
        expect(got[27] == {"mail": "됨", "card": "됨", "story": "직접", "reel": "없음"} and got[26] == {**got[27], "mail": "늦음"}, f"스토리 직접·늦은 메일: {got[27]} {got[26]}")
        expect(got[25]["mail"] == "실패" and got[25]["story"] == "실패" and got[25]["card"] == "됨" and got[24] == {"mail": "됨", "card": "됨", "story": "됨", "reel": "됨"}, f"{got[25]} {got[24]}")
        expect(got[23]["card"] == "기록 없음" and got[22]["mail"] == "기록 없음" and set(got[21].values()) == {"없음"}, f"빠진 기록: {got[23]} {got[22]} {got[21]}")
        bad = {d: ds.broken(ds.status(f"2026-12-{d}", **kw)) for d in range(20, 28)}
        expect(bad == {20: ["card"], 21: [], 22: ["mail", "card"], 23: ["card"], 24: [], 25: ["mail"], 26: [], 27: []}, f"확인할 날: {bad}")
        expect({k: v[0] for k, v in ds.status("2026-12-20", **kw).items()} == {"mail": "됨", "card": "보류", "story": "없음", "reel": "없음"}, "인스타가 AI 표시를 거절한 카드가 보류로 보이지 않는다")
        early = ds.status("2026-12-22", **{**kw, "now": dt.datetime(2026, 12, 22, 7, 30)})
        expect(not ds.broken(early), "아직 보낼 시각이 안 된 오늘을 누락으로 센다")
        text = "\n".join(ds.summary_lines([f"2026-12-{d}" for d in range(15, 28)], **kw))
        expect(text.count("| 2026-12-") == 7 and "직접 (앱에서 올릴 자리)" in text, text)
        for day, seen in ((26, 2), (27, 0)):   # 저녁 수집이 본 스토리 — 사람이 올렸으면 '됨', 안 올라왔으면 그렇게 적는다
            put(f"a/metrics/daily/2026-12-{day}.json", {"instagram": {"stories_today": seen}})
        got = [ds.status(f"2026-12-{d}", **kw)["story"] for d in (26, 27)]
        expect(got == [("됨", "앱에서 2장"), ("직접", "앱에서 올릴 자리, 저녁 수집 때까지 안 올라옴")], f"사람이 올린 스토리: {got}")
        got = []
        for sent, seen in ((True, None), (True, False), (None, True), (None, None)):   # 올릴 때 받아 준 값 / 저녁에 게시물에서 다시 읽은 값
            put("a/ig_posted/2026-12-27.json", {"carousel": {**car["carousel"], **({} if sent is None else {"ai_label": sent})}})
            put("a/metrics/daily/2026-12-27.json", {"instagram": {"posts": {"2026-12-27": {} if seen is None else {"ai_label": seen}}}})
            got.append(ds.status("2026-12-27", **kw)["card"][1])
        expect(got == ["08:01 · AI 표시 있음", "08:01 · AI 표시 없음", "08:01 · AI 표시 있음", "08:01"], f"게시물에 실제로 남은 AI 표시: {got}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    class G:
        def __init__(self, got):
            self.got = got

        def call(self, *a, **k):
            if self.got is None:
                raise pi.IGError("code 100")
            return self.got
    tz = now_kst().tzinfo
    live = {"data": [{"timestamp": "2026-12-26T23:30:00+0000"}, {"timestamp": "2026-12-26T12:00:00+0000"}]}   # 27일 08:30, 26일 21:00(KST)
    seen = [collect_metrics._stories_today(G(x), dt.datetime(2026, 12, 27, 21, 30, tzinfo=tz)) for x in (live, {"data": []}, {}, None)]
    expect(seen == [1, 0, None, None], f"오늘 올라간 스토리 수: {seen}")
    src = inspect.getsource(pi.main)
    expect('log["story_manual"] = ' not in src and '= "creator"' not in src, "크리에이터 계정이라고 스토리를 시도하지 않는다(12/29~ 매일 아침 자동)")
    snaps = sorted((AUTOMATION / "metrics" / "daily").glob("20??-??-??.json"))
    if snaps:
        expect("## 발행 상태" in collect_metrics.summary_md(json.loads(snaps[-1].read_text(encoding="utf-8"))), "성과표에 발행 상태 표가 없다")
    return "메일·카드·스토리·릴스 따로 · 직접은 오류 아님"


def t_card_ai_label():
    """카드 AI 표시(2026-12-27~, 지금은 꺼 둠) — 켠 날부터 AI 사진이 든 카드 묶음에만 붙는다. 인스타가 거절하면 표시 없이 올리지 않고 그 카드만 보류해 사람에게 넘긴다."""
    import alert
    import collect_metrics
    import day_status
    import evening_plain
    import post_instagram as pi
    from edith import ai_photos
    known = {k: ai_photos.uses_ai_photos(k)[0] for k in ("2026-12-02-trend", "2026-12-03-intro", "2026-12-23-intro", "2026-12-07", "2026-12-18", "2026-12-11-evening", "2026-12-17-evening")}
    expect(list(known.values()) == [None] * 3 + [False] * 4, f"지난 게시물: 원고 없는 셋은 판정 불가, 실제 사진만 쓴 넷은 없음이어야 한다: {known}")
    on = {"card_ai_label_from": "2026-12-28"}
    tmp, saved = Path(tempfile.mkdtemp()), {k: getattr(pi, k) for k in ("ROOT", "INSTAGRAM_DIR", "LOG_DIR", "Graph", "load_config", "maintain_token", "wait_public", "publish")}
    saved_src = {k: getattr(ai_photos, k) for k in ("ROOT", "AUTOMATION", "CONTENT_DIR")}
    saved_alert, argv = {k: getattr(alert, k) for k in ("ROOT", "AUTOMATION", "MANIFEST", "run_jobs", "send_mail", "_api")}, sys.argv
    env = {k: os.environ.get(k) for k in ("IG_ACCESS_TOKEN", "RUN_NAME", "RUN_ID", "RUN_ATTEMPT", "RUN_EVENT", "RUN_CONCLUSION", "RUN_TRIGGERED_BY", "RUN_STARTED")}

    class G:
        def __init__(self, accept=True, value=None):
            self.accept, self.value, self.calls = accept, value, []

        def call(self, method, path, **kw):
            if method == "GET":
                if self.value is None:
                    raise pi.IGError("code 100")
                return {"is_ai_generated": self.value} if self.value != "" else {}
            self.calls.append(kw)
            if kw.get("is_ai_generated") and not self.accept:
                raise pi.IGError("400 OAuthException (code 100): Invalid parameter is_ai_generated")
            return {"id": f"c{len(self.calls)}"}

        def wait_ready(self, *a, **k):
            return None
    try:
        pi.ROOT = tmp
        ai_photos.ROOT, ai_photos.AUTOMATION, ai_photos.CONTENT_DIR = tmp, tmp / "automation", tmp / "content"
        (tmp / "content").mkdir()
        ai, real = {"photo": "a.jpg", "credit": "이미지 = AI 생성(Higgsfield)"}, {"photo": "b.jpg", "credit": "사진 = 신세계백화점"}
        for day, cards in (("2026-12-28", {"cover": real, "issues": [real, ai]}), ("2026-12-29", {"cover": real, "issues": [real]}), ("2026-12-27", {"cover": ai})):
            (tmp / "content" / f"{day}.json").write_text(json.dumps({"cards": cards}), encoding="utf-8")
        (tmp / "automation" / "evening").mkdir(parents=True)
        # 저녁 게시: 적어 둔 ai_photos 가 먼저, 없으면 다시 쓴 사진의 처음 출처(a=AI, b=실사), 그것도 모르면 AI 로 본다
        for day, v in (("2026-12-28", {"ai_photos": True, "pages": [{"photo": "b.jpg"}]}), ("2026-12-29", {"ai_photos": False, "pages": [{"photo": "a.jpg"}]}),
                       ("2026-12-30", {"pages": [{"photo": "b.jpg"}, {"photo": "a.jpg"}]}), ("2026-12-31", {"pages": [{"photo": "b.jpg"}]}), ("2027-01-01", {"pages": [{"photo": "new.jpg"}]})):
            (tmp / "automation" / "evening" / f"{day}.json").write_text(json.dumps(v), encoding="utf-8")
        (tmp / "automation" / "recap").mkdir()
        for day, photo in (("2027-01-02", "a.jpg"), ("2027-01-09", "b.jpg")):
            (tmp / "automation" / "recap" / f"{day}.json").write_text(json.dumps({"rows": [{"issue": "2026-12-28", "photo": photo}]}), encoding="utf-8")
        want = {"2026-12-28": True, "2026-12-29": False, "2026-12-27": False, "2026-12-28-v2": True, "2026-12-29-v2": False, "2026-12-28-evening": True, "2026-12-29-evening": False,
                "2026-12-30-evening": True, "2026-12-31-evening": False, "2027-01-01-evening": True, "2027-01-02-recap": True, "2027-01-09-recap": False, "2026-12-28-evening-v2": True,
                "2027-01-03-intro": True, "2027-01-04-intro": False, "2027-01-05-intro": None, "2027-01-06-intro": None, "2027-01-07-intro": None,
                "2027-01-08-evening": True, "2027-01-10-evening": None}   # 원고가 있어야 할 게시물에서 빠졌을 때도 출처를 적으면 풀린다
        special = tmp / "automation" / "special"
        special.mkdir()
        for k, v in (("2027-01-03-intro", {"ai_photos": True, "sources": ["표지 = AI 생성"]}), ("2027-01-04-intro", {"ai_photos": False, "sources": ["2번 = 뉴스레터 화면"]}),
                     ("2027-01-06-intro", {"ai_photos": True, "sources": [" "]}), ("2027-01-07-intro", {"sources": ["표지 = AI 생성"]}),   # 05 는 기록 없음, 06·07 은 덜 적음
                     ("2027-01-08-evening", {"ai_photos": True, "sources": ["표지 = AI 생성"]})):
            (special / f"{k}.json").write_text(json.dumps(v), encoding="utf-8")

        def ask(c, k):
            try:
                return pi.card_ai_label(c, k)
            except pi.SourceUnknown:
                return None
        with contextlib.redirect_stdout(io.StringIO()) as said:
            got = {k: ask(on, k) for k in want}
            off = [ask(c, k) for c in ({"card_ai_label_from": ""}, {}) for k in ("2026-12-28", "2027-01-03-intro", "2027-01-05-intro")]
        expect(got == want and off == [False, False, None] * 2, f"라벨을 붙일 게시물(None = 판정 불가): {[(k, got[k]) for k in want if got[k] != want[k]]} {off}")
        expect("AI 사진 1장 · 실제 사진 2장" in said.getvalue(), "라벨을 붙인 까닭을 실행 기록에 남기지 않는다")
        # 잘못 적은 출처 기록 — 오류로 멈추지 않고 모두 판정 불가(2026-12-27 재검수: [null] 이 'None' 이라는 글자로 통과했다)
        src, wrong = "표지 = 직접 찍음", special / "2027-01-11-intro.json"
        bad = [{"ai_photos": False, "sources": s} for s in ([None], [src, None], [src, " "], [""], [], None, src, "직접찍음", 5, True, [False], [0], [[]], [{}], {"표지": src})]
        bad += [{"ai_photos": a, "sources": [src]} for a in (None, 0, 1, "false")] + [{"ai_photos": False}, [src], None]
        for raw in [json.dumps(v, ensure_ascii=False).encode() for v in bad] + [b"", b'{"ai_photos":false,', b"\xff\xfe"]:
            wrong.write_bytes(raw)
            with contextlib.redirect_stdout(io.StringIO()):
                passed = ask(on, "2027-01-11-intro") is not None
            expect(not passed, f"잘못 적은 출처 기록을 통과시킨다: {raw.decode('utf-8', 'replace')}")
        wrong.write_text(json.dumps({"ai_photos": False, "sources": [src, "2번 = 뉴스레터 화면"]}), encoding="utf-8")
        with contextlib.redirect_stdout(io.StringIO()):
            expect(ask(on, "2027-01-11-intro") is False, "제대로 적은 출처 기록을 막는다")
        asks = [any("ai_photos" in x for x in evening_plain.check({"date": day, **v})) for day, v in (("2026-12-28", {}), ("2026-12-28", {"ai_photos": False}), ("2026-12-23", {}))]
        expect(asks == [True, False, False], f"저녁 게시 원고에 AI 사진이 있는지 묻지 않는다: {asks}")
        folder = tmp / "2026-12-28"
        (folder / "ig").mkdir(parents=True)
        for i in (1, 2):
            (folder / "ig" / f"{i}.jpg").write_bytes(b"x")
        (folder / "caption.txt").write_text("카드 캡션", encoding="utf-8")
        pi.wait_public, pi.publish = (lambda urls, **k: None), (lambda g_, uid, cid, what, tries=6: "m1")
        with contextlib.redirect_stdout(io.StringIO()):
            for accept in (True, False):
                g, info, end = G(accept), {}, None
                try:
                    end = pi.post_carousel(g, "u", "2026-12-28", folder, "https://x", False, info)
                except pi.LabelRejected:
                    end = "보류"
                expect(end == ("m1" if accept else "보류") and info == {"ai_label": accept}, f"라벨 결과: {end} {info}")
                expect(len(g.calls) == 3 and all("is_ai_generated" not in c for c in g.calls[:2]) and g.calls[2].get("is_ai_generated") == "true" and g.calls[2]["caption"] == "카드 캡션",
                       f"묶음에만 붙지 않거나, 거절된 뒤 표시 없이 다시 만든다: {g.calls}")
            g = G()
            pi.post_carousel(g, "u", "2026-12-28", folder, "https://x", False)
        expect(len(g.calls) == 3 and all("is_ai_generated" not in c for c in g.calls), "꺼 둔 날에 라벨을 붙인다")

        # 게시 실행 전체 — 거절되면 카드만 보류하고, 사람이 풀기 전에는 다음 실행이 인스타에 아무것도 보내지 않는다(2026-12-27 재검수)
        pi.INSTAGRAM_DIR, pi.LOG_DIR, pi.publish = tmp, tmp / "log", saved["publish"]
        pi.load_config = lambda: {"site_url": "https://x", "send_time_kst": "08:00", "instagram": {**on, "reel": False, "comic": False}}
        pi.maintain_token, os.environ["IG_ACCESS_TOKEN"] = (lambda t: t), "t"

        def run(answer, *more, key="2026-12-28"):
            sent = []

            class Api:
                def __init__(self, token, cfg):
                    pass

                def call(self, method, path, **kw):
                    if method == "GET":
                        return {"user_id": "u", "permalink": "https://i/p/1", "account_type": "MEDIA_CREATOR"}
                    sent.append("게시" if path.endswith("media_publish") else "라벨" if kw.get("is_ai_generated") else "묶음" if kw.get("media_type") else "장")
                    if sent[-1] == "라벨" and answer:
                        raise pi.IGError(answer)
                    return {"id": f"c{len(sent)}"}

                def wait_ready(self, *a, **k):
                    return None
            pi.Graph, sys.argv, end = Api, ["post_instagram.py", "--key", key, "--only", "carousel", *more], ""
            with contextlib.redirect_stdout(io.StringIO()):
                try:
                    pi.main()
                except SystemExit as e:
                    end = str(e.code)
            return end, sent, pi.load_log(key)
        no, ask_label = "400 OAuthException (code 100): Invalid parameter is_ai_generated", ["장", "장", "라벨"]
        end, sent, log = run(no, "--dry-run")
        expect("보류" in end and sent == ask_label and log == {}, f"게시 없는 확인이 기록을 남기거나 거절을 말하지 않는다: {end} {sent} {log}")
        end, sent, log = run("접속 실패: timed out")
        expect("접속 실패" in end and sent == ask_label and log == {}, f"잠깐 끊긴 오류까지 보류로 적으면 다음 실행이 다시 올리지 않는다: {end} {log}")
        end, sent, log = run(no)
        expect("캐러셀 보류" in end and sent == ask_label and list(log) == ["carousel_held"] and "is_ai_generated" in log["carousel_held"]["why"], f"거절된 카드: {end} {sent} {log}")
        for answer in (no, ""):   # 다음 실행 — 인스타가 이제 받아 준다 해도 사람이 이미 올렸을 수 있다
            expect(run(answer) == ("", [], log), "보류한 카드를 다음 실행이 다시 올린다")
        end, sent, again = run(no, "--dry-run")
        expect("보류" in end and sent == ask_label and again == log, "보류한 뒤 게시 없이 다시 물어볼 수 없다")
        done = {"carousel": {"id": "9"}}
        pi.save_log("2026-12-28", done)
        expect((run(""), run("", "--dry-run")) == (("", [], done), ("", ask_label, done)), "이미 올린 카드로 라벨을 미리 확인할 수 없거나, 다시 올린다")
        plain, pi.load_config = pi.load_config, lambda: {"site_url": "https://x", "send_time_kst": "08:00", "instagram": {**on, "reel": False, "comic": False, "story_from": "2026-10-22"}}
        # 스토리 — 크리에이터 계정에서도 그날 아침에 올린다(2026-12-29~, 12/28 19:33 실제로 올라감). AI 사진이 든 장에는 표시를, 글만 있는 끝 장에는 안 붙인다
        was, clock = {"carousel": {"id": "9"}, "story_manual": "creator"}, pi.now_kst
        (folder / "story").mkdir()
        for n in ("s1_pick.jpg", "s2_rest.jpg"):
            (folder / "story" / n).write_bytes(_jpg())
        try:
            pi.now_kst = lambda: dt.datetime(2026, 12, 28, 8, 1, tzinfo=clock().tzinfo)
            pi.save_log("2026-12-28", was)
            expect(run("", "--dry-run") == ("", ask_label + ["라벨", "묶음"], was), "게시 없는 확인이 스토리 기록을 바꾼다")
            _, sent, st = run(no)
            expect(sent == ["라벨"] and "story" not in st and "AI 라벨" in st["story_error"], f"인스타가 AI 표시를 거절했는데 스토리를 표시 없이 올린다: {sent} {st}")
            pi.now_kst = lambda: dt.datetime(2026, 12, 29, 8, 1, tzinfo=clock().tzinfo)
            pi.save_log("2026-12-28", was)
            expect(run("")[1:] == ([], was), "지난 호를 다시 돌리면 어제 소식이 오늘 스토리로 나간다")
            pi.now_kst = lambda: dt.datetime(2026, 12, 28, 8, 1, tzinfo=clock().tzinfo)
            _, sent, st = run("")
            expect(sent == ["라벨", "게시", "묶음", "게시"] and len(st["story"]["ids"]) == 2 and st["story"]["ai_label"] is True and "story_manual" not in st, f"아침 스토리가 자동으로 올라가지 않는다: {sent} {st}")
        finally:
            pi.now_kst = clock
            shutil.rmtree(folder / "story")
        pi.load_config = plain

        # 원고 없이 만든 한 번짜리 게시물(12/02-trend·12/03-intro·12/23-intro 꼴) — 사진 출처를 적기 전에는 인스타에 아무것도 보내지 않고, 적으면 같은 실행이 올린다
        odd = "2027-01-05-intro"
        shutil.copytree(folder, tmp / odd)
        end, sent, none = run("", "--dry-run", key=odd)
        expect("사진 출처 확인" in end and f"special/{odd}.json" in end and (sent, none) == ([], {}), f"출처를 모르는 게시물의 게시 없는 확인: {end} {sent} {none}")
        for note in (None, {"ai_photos": False, "sources": [None]}):   # 기록이 없을 때 / 잘못 적었을 때
            if note:
                (special / f"{odd}.json").write_text(json.dumps(note), encoding="utf-8")
            end, sent, wait = run("", key=odd)
            expect("사진 출처 확인" in end and sent == [] and list(wait) == ["carousel_held"] and wait["carousel_held"]["need"] == "source", f"출처를 모르는데 올리거나 조용히 건너뛴다: {end} {sent} {wait}")
        (special / f"{odd}.json").write_text(json.dumps({"ai_photos": True, "sources": ["표지 = AI 생성"]}), encoding="utf-8")
        end, sent, free = run("", key=odd)
        expect((end, sent) == ("", ask_label + ["게시"]) and list(free) == ["carousel"] and free["carousel"]["ai_label"] is True, f"출처를 적은 뒤에도 올리지 않는다: {end} {sent} {free}")

        # 알림 — 토큰 안내 대신 할 일을 적고, 사람이 올려 기록을 채우면 그친다
        alert.ROOT, alert.AUTOMATION, alert.MANIFEST = tmp, tmp / "automation", tmp / "manifest.json"
        (tmp / "automation" / "ig_posted").mkdir()
        (tmp / "manifest.json").write_text(json.dumps({"issues": [{"date": "2026-12-28", "vol": 1}]}), encoding="utf-8")
        (tmp / "automation" / "sent").mkdir()
        (tmp / "automation" / "sent" / "2026-12-28.json").write_text('{"sent": 13, "failed": 0}', encoding="utf-8")
        for rel in ("2026-12-28.html", "instagram/2026-12-28/caption.txt"):
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_text("x", encoding="utf-8")
        rec = tmp / "automation" / "ig_posted" / "2026-12-28.json"
        alert._api = lambda *a, **k: None
        seen = []
        for data in (log, {**log, "carousel": {"id": "9"}}, {}):
            rec.write_text(json.dumps(data), encoding="utf-8")
            seen.append([k for k, _ in alert.problems("2026-12-28", {**load_config(), "instagram": {"reel": False}}, check_web=False) if k.startswith("carousel")])
        expect(seen == [["carousel_held:2026-12-28"], [], ["carousel"]], f"발행 점검 알림: {seen}")
        stuck = rec.parent / f"{odd}.json"
        stuck.write_text(json.dumps(wait), encoding="utf-8")
        (kind, text), = alert.held_cards(odd[:10])
        expect(kind == f"carousel_source:{odd}" and kind.split(":")[0] in alert.HEADLINE and f"{odd} 사진 출처 적고" in text and "AI 레이블 추가" not in text, f"출처를 몰라 멈춘 카드의 알림: {kind} {text}")
        expect([day_status._card("2026-12-28", x, True, tmp)[1][:5] for x in (wait, log)] == ["사진 출처", "인스타가 "], "발행 상태 표가 멈춘 까닭을 섞는다")
        mails = []
        (rec.parent / f"{now_kst().date().isoformat()}-evening.json").write_text(json.dumps(log), encoding="utf-8")
        alert.run_jobs = lambda _id: [{"conclusion": "failure", "steps": [{"name": "Post", "conclusion": "failure"}], "runner_name": "r"}]
        alert.send_mail = lambda subject, body, dry=False: mails.append(body)
        os.environ.update(RUN_NAME="Post EDIT H to Instagram", RUN_ID="1", RUN_ATTEMPT="1", RUN_EVENT="schedule", RUN_CONCLUSION="failure", RUN_TRIGGERED_BY="x")
        at = dt.datetime.fromisoformat(log["carousel_held"]["at"])
        for began in (at - dt.timedelta(minutes=5), at + dt.timedelta(minutes=5)):   # 이 실행에서 멈춘 카드 / 앞 실행에서 이미 멈춘 카드
            os.environ["RUN_STARTED"] = began.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            with contextlib.redirect_stdout(io.StringIO()):
                alert.failed()
        expect("AI 레이블 추가" in mails[0] and "토큰" not in mails[0] and "AI 레이블 추가" not in mails[1] and "토큰" in mails[1], f"실패 알림의 할 일: {mails}")
    finally:
        for mod, old in ((pi, saved), (alert, saved_alert), (ai_photos, saved_src)):
            for k, v in old.items():
                setattr(mod, k, v)
        sys.argv = argv
        for k, v in env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(tmp, ignore_errors=True)
    expect([collect_metrics._ai_label(G(value=v), "1") for v in (True, False, "", None)] == [True, False, None, None], "게시물에 남은 라벨 값을 잘못 읽는다")
    start = str((load_config().get("instagram") or {}).get("card_ai_label_from") or "")
    return f"카드 라벨 {start + '부터' if start else '꺼 둠(운영자 결정)'} · 거절되면 그 카드만 보류"


def t_funnel():
    """구독까지 단계(funnel.py, 2026-12-27~) — 재지 못한 단계는 '미측정', 기간이 다른 숫자는 나누지 않고, 숫자가 모자라면 '아직 모른다'."""
    import collect_metrics
    import funnel as fn
    import ig_profile as ip
    tmp = Path(tempfile.mkdtemp())
    try:
        (tmp / "daily").mkdir()
        prof = {"collected_at": "2027-01-16 21:30", "days": 28, "metrics": {"reach": 14688, "profile_views": 130, "website_clicks": 4}}

        def put(name, data):
            (tmp / name).write_text(json.dumps(data), encoding="utf-8")
        put("profile.json", prof)
        put("daily/2027-01-15.json", {"collected_at": "2027-01-15", "mail": {"signups_14d": 0}, "subscribers": {"sending": 13}})
        put("daily/2027-01-16.json", {"collected_at": "2027-01-16", "mail": None})   # 메일 수집이 실패한 날은 건너뛴다
        expect("리틀리 방문 미측정" in fn.line(tmp) and "구독 페이지 미측정 → 신청 **0** (01-15까지 14일)" in fn.line(tmp) and "(01-16까지 28일)" in fn.line(tmp)
               and fn.rows(tmp)[-1][3] == "01-15 기준", f"프로필과 일일 집계의 기준일이 섞인다: {fn.line(tmp)}")
        fn.add_littly(94, 28, 5, "2026-12-27", base=tmp)
        fn.add_littly(94, 28, 5, "2026-12-27", base=tmp)
        expect(len(fn.littly_rows(tmp)) == 1 and "프로필 방문 **130**(0.9%) → 링크 누름 **4**(3.1%)" in fn.line(tmp) and "리틀리 방문 **94** → 구독 버튼 **5**(5.3%)" in fn.line(tmp), fn.line(tmp))
        for args in ((94, 4, 5), (90, 30, 5), (100, 30, 4)):   # 구독 > 전체 클릭, 전체기간이 지난번보다 작음
            try:
                fn.add_littly(*args, "2027-01-04", base=tmp)
                expect(False, f"말이 안 되는 숫자를 받는다: {args}")
            except ValueError:
                pass
        expect(abs(fn.chance(4, 130, 4, 130) - 1) < 1e-9 and abs(fn.chance(3, 4, 1, 4) - 0.4857) < 0.001, "피셔 검정 값이 다르다")
        expect([fn.verdict(4, 130, *x) for x in ((5, 100), (14, 100), (0, 0), (None, 90))] == ["아직 모른다", "늘었다", "아직 모른다", "아직 모른다"]
               and fn.verdict(30, 100, 3, 100) == "줄었다", "판정이 다르다")
        k = fn.needed(4, 130, 100)
        expect(fn.verdict(4, 130, k, 100) == "늘었다" and fn.verdict(4, 130, k - 1, 100) == "아직 모른다", f"몇 번부터 늘었다고 말하나: {k}")
        expect("숫자가 아직 없다" in "\n".join(fn.judge(tmp)), "두 기간을 아직 못 모았을 때 판정을 낸다")
        two = {"before": {"done": True, "metrics": {"profile_views": 120, "website_clicks": 4, "follows": 9}}, "after": {"done": True, "metrics": {"profile_views": 100, "website_clicks": 5, "follows": 30}}}
        fn.add_littly(140, 55, 24, "2027-01-10", base=tmp)   # 판정일 전에 한 번 더 적은 숫자
        for late in ("before", "after"):   # 기간이 끝나기 전 합계(1/16 수집이 실패해 남은 것도)로는 '늘었다'고 하지 않는다
            put("profile.json", {**prof, "windows": {**two, late: {**two[late], "done": False}}})
            text = "\n".join(fn.judge(tmp))
            expect(text.count("판정하지 않는다") == 4 and "**" not in text and "그러면" not in text and "30/100" in text, f"끝나지 않은 기간으로 판정한다: {text}")
        put("profile.json", {**prof, "windows": two})
        fn.add_littly(150, 60, 25, "2027-01-16", base=tmp)
        text = "\n".join(fn.judge(tmp))
        expect(text.count("**아직 모른다**") == 1 and text.count("**늘었다**") == 2 and "5/94(5.3%) → 20/56(35.7%)" in text and "방문 미측정, 판정하지 않는다" in text and fn.WHO in text, text)

        def snap(day, visit=None, failed=False, **got):   # 그날까지 7일 — 빠뜨린 칸은 아예 넣지 않는다
            page = None if failed else {"days": 7, "sub": {**({} if visit is None else {"visit": {"ig": visit}}), **got}}
            put(f"daily/{day}.json", {"collected_at": f"{day}T21:30+09:00", "mail": {"signups_14d": 1}, "visits": page, **({"failed": ["visits"]} if failed else {})})

        def told():   # 표 두 줄 · 성과표 한 줄 · 판정
            a, b = (next(r for r in fn.rows(tmp) if r[0].startswith(k)) for k in ("6 ", "8 "))
            say = next(x for x in fn.judge(tmp) if "구독 페이지 → 신청" in x)
            return (a[1], b[1], b[2]), fn.line(tmp).split("구독 페이지 ")[1].split(" (")[0], say.split("신청: ")[1].removeprefix("01-16~01-16 ")
        later = f" — 방문이 {fn.PAGE_MIN}번 모일 때까지 비율도 판정도 내지 않는다"
        for visit, got, cells, one, say in (
                (99, {"start": 9, "done": 3}, ("99", "3", "방문 100번부터 계산"), "**99** → 신청 **3**", "방문 99 · 신청 3" + later),
                (100, {"start": 9, "done": 3}, ("100", "3", "방문의 3.0%"), "**100** → 신청 **3**(방문의 3.0%)", "방문 100 · 신청 3 = 3.0%"),
                (100, {"start": 9, "done": 0}, ("100", "0", "방문의 0.0%"), "**100** → 신청 **0**(방문의 0.0%)", "방문 100 · 신청 0 = 0.0% — 전환율은 3% 아래. 페이지 문구·입력 칸을 고칠 차례"),
                (100, {"start": 9}, ("100", "미측정", ""), "**100** → 신청 미측정", "방문 100 · 신청 미측정 — 신청을 재지 못해 판정하지 않는다(`python3 automation/visit_counter.py` 로 확인)"),
                (99, {"start": 9}, ("99", "미측정", ""), "**99** → 신청 미측정", "방문 99 · 신청 미측정" + later),
                (0, {"start": 0, "done": 0}, ("0", "0", "방문 100번부터 계산"), "**0** → 신청 **0**", "방문 0 · 신청 0" + later),
                (None, {"start": 0, "done": 0}, ("미측정", "0", ""), "미측정 → 신청 **0**", "방문 미측정, 판정하지 않는다 — 방문 집계(자동)")):
            snap("2027-01-16", visit, **got)
            expect(told() == (cells, one, say), f"방문 {visit} {got} — 표·한 줄·판정: {told()}")

        # 스냅숏마다 7일치라 날마다 더하면 겹친다 — 1/5 에 켜서 하루 10번씩이면 1/16 에 120번(열이틀)이어야 한다
        for i in range(5, 17):
            snap(f"2027-01-{i:02d}", 10 * min(7, i - 4), start=min(7, i - 4), done=0)

        def total():
            return tuple(fn.page_stats(tmp)[k] for k in ("visit", "start", "done", "span"))
        expect(total() == (120, 12, 0, "01-05~01-16"), f"같은 방문을 두 번 세거나 재기 전 날을 기간에 넣는다: {total()}")
        snap("2027-01-09", failed=True)   # 꼭 7일 전 기록이 없으면 그보다 앞의 것 — 하루 덜 세고, 두 번 세지 않는다
        expect(total() == (110, 11, 0, "01-05~01-16(빠진 1일)"), f"빠진 날: {total()}")
        snap("2027-01-08", 40, start=4)   # 앞 주 기록에 신청 칸이 없으면 합계도 0 이 아니라 미측정
        expect(total() == (110, 11, None, "01-05~01-16(빠진 1일)") and "신청 미측정" in told()[2], f"빠진 칸을 0 으로 더한다: {total()}")
        snap("2027-01-17", failed=True)
        expect(total()[0] == 110 and "마지막 수집 실패" in fn.page_stats(tmp)["src"], f"수집이 실패한 날: {fn.page_stats(tmp)}")
        for p in (tmp / "daily").glob("*.json"):
            p.unlink()
        snap("2027-01-17", failed=True)
        expect(total()[0] is None and "수집 실패" in fn.page_stats(tmp)["src"], "켰는데 못 읽은 것을 아직 가입하지 않은 것으로 말한다")
        expect("- 구독까지: " in collect_metrics.summary_md({"collected_at": "t", "issues": {}, "visits": None, "failed": ["visits"]}), "방문 수집이 실패한 날 구독 단계가 통째로 빠진다")

        class G:
            def __init__(self):
                self.calls = []

            def call(self, method, path, **kw):
                self.calls.append(kw)
                if kw["metric"] == "website_clicks":
                    raise RuntimeError("막힘")
                if kw["metric"] == "follows_and_unfollows":
                    return {"data": [{"total_value": {"breakdowns": [{"results": [{"dimension_values": ["FOLLOWER"], "value": 7}, {"dimension_values": ["NON_FOLLOWER"], "value": 2}]}]}}]}
                return {"data": [{"total_value": {"value": 11}}]}
        at = lambda *a: int(dt.datetime(*a, tzinfo=ip.KST).timestamp())   # noqa: E731
        g = G()
        w = ip.windows(g, fn.WINDOWS, at(2026, 12, 27, 21, 30))
        expect(w["before"]["done"] and not w["after"]["done"] and w["before"]["metrics"] == {"reach": 11, "profile_views": 11, "follows": 7} and list(w["before"]["errors"]) == ["website_clicks"]
               and g.calls[0]["since"] == at(2026, 12, 1) and g.calls[0]["until"] == at(2026, 12, 25) and g.calls[-1]["until"] == at(2026, 12, 27, 21, 30), f"두 기간: {w}")
        kept = {"before": {**{k: v for k, v in w["before"].items() if k != "errors"}, "metrics": {"reach": 1}}}
        g = G()
        expect(ip.windows(g, fn.WINDOWS, at(2026, 12, 28), kept)["before"]["metrics"] == {"reach": 1} and len(g.calls) == 4, "끝난 기간을 매일 다시 읽는다")
        expect(list(ip.windows(G(), fn.WINDOWS, at(2026, 12, 24))) == ["before"], "시작 전 기간을 읽는다")
        for seen in (130, 131):   # 같은 날 두 번 돌면 뒤에 것만
            ip.append_log({"collected_at": "2026-12-27 21:30", "days": 28, "followers_count": 178, "metrics": {"profile_views": seen}}, tmp / "log.csv")
        ip.append_log({"collected_at": "2026-12-26 21:30", "metrics": {}}, tmp / "log.csv")
        expect((tmp / "log.csv").read_text(encoding="utf-8").splitlines()[1:] == ["2026-12-26,,,,,", "2026-12-27,28,,131,,178"], (tmp / "log.csv").read_text(encoding="utf-8"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return "미측정과 0 구분 · 방문 100번부터 비율 · 7일치는 안 겹치게 더함 · 우연이면 '아직 모른다'"


def t_find_original():
    """회사 원문 찾기(find_original.py, 2026-12-27~) — 이름으로 뉴스룸을 고르고, 피드·목록·공개 목록을 읽어 낱말이 맞는 새 글을 먼저 보여 준다."""
    import check_sources
    import find_original as fo
    from edith import style
    rooms = fo.rooms()
    names = [n for r in rooms for n in r["names"]]
    expect(len(names) == len(set(names)), f"두 곳에 겹친 회사 이름: {[n for n in names if names.count(n) > 1]}")
    for r in rooms:
        expect(style.is_primary(r["home"], r["label"]) and r["kind"] in ("json", "search", "rss", "list", "screen"), f"성과표가 원문으로 못 세는 이름·주소: {r['label']} {r['home']}")
    who = lambda t: [r["label"].split()[0] for r in fo.known(t)]   # noqa: E731
    expect(who("SKT와 KT") == ["SK텔레콤", "KT"] and who("알바생 영상 한 편, 이삭토스트") == [] and who("메타버스 끝물") == [] and who("카톡 선물 4100만 개") == ["카카오"], "회사 이름을 잘못 고른다")
    rss = ('<rss><item><title><![CDATA[가 기기 공개]]></title><link>https://a.b/1</link><pubDate>Tue, 22 Dec 2026 10:00:00 +0000</pubDate></item>'
           '<item><title>가 기기 옛 소식</title><link>https://a.b/2</link><pubDate>Mon, 03 Aug 2026 10:00:00 +0000</pubDate></item></rss>')
    items = fo.parse_feed(rss)
    expect([(x["title"], x["date"]) for x in items] == [("가 기기 공개", "2026-12-22"), ("가 기기 옛 소식", "2026-08-03")], f"피드: {items}")
    expect([x["url"] for x in fo.match(items, ["기기"], "2026-11-15")] == ["https://a.b/1"] and not fo.match(items, ["없는말"]), "오래된 글을 거르지 않거나 안 맞는 글을 보여 준다")
    page = ('<nav><a href="/menu">회사 소개 메뉴 보기</a></nav><a href="/news/1"><img></a><a href="/news/1">강남점 연매출 4조 원 돌파 2026.12.17</a>'
            '<a href="/archive/한글-글/">당근으로 본 2026년 동네</a><a href="https://other.com/x">다른 사이트의 글 제목</a><a href="/category">Entertainment</a>')
    got = fo.parse_page(page, "https://news.a.co.kr/")
    expect([x["url"] for x in got] == ["https://news.a.co.kr/news/1", "https://news.a.co.kr/archive/%ED%95%9C%EA%B8%80-%EA%B8%80/"] and got[0]["date"] == "2026-12-17", f"목록 화면: {got}")
    kakao, musinsa = (next(r for r in rooms if r["names"][0] == n) for n in ("카카오", "무신사"))
    fake = lambda u: json.dumps({"data": {"contentList": [{"title": "카카오톡 선물하기 트렌드", "contentIdx": 12233, "postDate": "2026-12-18 09:00:00"}] if "page=1" in u else []}})   # noqa: E731
    expect(fo.fetch(kakao, ["선물하기"], fake)[0]["url"] == "https://www.kakaocorp.com/page/detail/12233", "카카오 보도자료 주소가 다르다")
    asked = []
    fo.fetch(next(r for r in rooms if r["label"].startswith("CJ")), ["올리브영", "매출"], lambda u: asked.append(u) or "")
    expect("%EC%98%AC%EB%A6%AC%EB%B8%8C%EC%98%81%20" in asked[0], f"계열사가 함께 쓰는 곳에서 회사 이름을 빼고 찾는다: {asked}")
    url = musinsa["page"].format(id=1807)
    a = fo.read(url, lambda u: json.dumps({"data": {"titleKo": "편집숍 재편", "contentKo": "<p>매장 12곳을 정리한다</p>", "date": "2026.12.24"}}) if u.endswith("/1807?lang=ko") else "")
    expect(a["title"] == "편집숍 재편" and "12곳" in a["body"] and a["date"] == "2026.12.24" and fo.can_read(url) and not fo.can_read("https://n.news.naver.com/1"), f"무신사 본문: {a}")
    saved = fo.read
    try:
        fo.read = lambda u: {"body": "새 길로 읽음"}
        expect(check_sources.read_one(url)["body"] == "새 길로 읽음", "숫자 대조가 무신사 뉴스룸을 새 길로 읽지 않는다")
    finally:
        fo.read = saved
    d = {"title": "선물하기 큰손", "big_issue": {"title": "카톡 나에게 선물 4100만 개"}, "pick_primary_reason": "뉴스룸에서 찾지 못해 두 기사로 썼다"}
    hint = style.original_hint(d)
    expect(len(hint) == 1 and "find_original.py 카카오" in hint[0] and not style.original_hint({**d, "pick_primary_reason": ""}) and not style.original_hint({**d, "rewind": True}), f"다시 찾아보라는 안내: {hint}")
    expect(style.is_primary("https://openai.com/careers/x", "오픈AI 채용 공고") and not style.is_primary("https://www.saramin.co.kr/1", "오픈AI 채용 공고"), "회사 채용 공고를 원문으로 안 세거나 채용 포털까지 센다")
    return f"회사 {len(rooms)}곳 · 바로 읽힘 {sum(r['kind'] != 'screen' for r in rooms)}곳"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="다시 빌드 생략")
    ap.add_argument("--strict", action="store_true", help="다시 빌드 결과가 발행본과 다르면 실패")
    ap.add_argument("--issues", type=int, default=2, help="다시 빌드할 최근 호 수")
    args = ap.parse_args()
    print("EDIT H 자동 점검")
    check("파이썬 컴파일", compile_all)
    check("인스타 게시 계획(ig_plan)", t_ig_plan)
    check("알림(alert) — 날짜·시작 못 한 실패", t_alert)
    check("워크플로 서버 고정", t_runners)
    check("봇 커밋 이름은 KST 날짜", t_commit_dates)
    check("안장출근길 비교(회고 잣대)", t_compare_anjang)
    check("평일 안장 글 기다리기(07:30 전 fallback 빌드 막음)", t_anjang_wait)
    check("카드 마크·큰 숫자 단위(11/04~)", t_card_marks)
    check("카드 '그래서 나는?' 이어짐(11/04~)", t_card_takeaway_link)
    check("카드 '그래서 나는?' 제목 소식 맞춤·이어 읽기(11/06~)", t_card_takeaway_topic)
    check("발송 시각 이력(08:00 → 08:30 → 08:00)과 딸린 시각", t_send_time)
    check("메일 앱 비밀번호의 빈칸 빼기(12/25~)", t_mail_password)
    check("짧게 읽는 소식 점검", t_brief_check)
    check("새 호 막는 점검(짧은 소식 개수·H PICK 중복)", t_strict_content)
    check("월요일 투표 쉼(2026-10-19~)", t_poll_paused)
    check("원문(보도자료)·H PICK 원문 점검(2026-10-23~)", t_releases)
    check("숫자 2곳 대조(2026-11-05 호~, 한 곳뿐 막음)", t_twosource)
    check("큰 소식·놓침 비교·출처 품질(2026-10-23~)", t_headlines)
    check("AGENTS.md(GPT 인수인계)가 가리키는 파일", t_agents_doc)
    check("Codex 자동 대체(Claude 가 멈춘 날)", t_codex_fallback)
    check("API 크레딧 대체 제작(12/25~)", t_api_fallback)
    check("매일 하는 일은 제작·점검만(12/23~)", t_routine_switch)
    check("저녁 게시 카드(지금 뜨는 것·놓치면 안 될 것, 12/03~)", t_evening_cards)
    check("릴스 검수(멈춤·정지 사진·소리 끊김, 12/10~)", t_check_reel)
    check("뉴스 클립 릴스 — 꽉 찬 화면·첫 3초 안내(12/24~)", t_news_clip)
    check("릴스 글꼴 — 없으면 받고, 그래도 없으면 굽지 않는다(12/31~)", t_clip_font)
    check("릴스 제목이 도중에 바뀌는 놀이 — 바뀌는 동안은 한 구간 안에(1/4~)", t_clip_title2)
    check("릴스 하루 세 편 — 시간표·중복·게시 사슬·성과 비교(12/29~)", t_reels)
    check("요즘 유행 모아 보기(12/29~)", t_reel_trends)
    check("국회 영상 받기 — 소리와 화면 맞춤(12/29~)", t_assembly_sync)
    check("릴스 링크 메일(12/28~)", t_reel_link)
    check("공개 사이트에 안 올리는 카드 원본(12/28~)", t_site_exclude)
    check("터진 쇼츠 찾기·영상 보기 도구(12/28~)", t_reel_tools)
    check("릴스 영상 찾기 — 조건 걸린 영상 빼기·청문회 날짜(12/26~)", t_find_clips)
    check("국회 영상 찾기 — 회의 목록에서 영상 주소 만들기(12/28~)", t_find_assembly)
    check("세로 스토리 검수 — 크기·글자 자리(12/23~)", t_story_plain)
    check("게시 직전 공개 영상이 새 버전인지(12/11~)", t_wait_public_size)
    check("메일 양식 B(12/04~)", t_mail_b)
    check("메일 양식 E(12/07~)", t_mail_e)
    check("메일 글꼴 Pretendard(12/08~)", t_mail_font)
    check("토요일 WEEKLY EDIT(12/06~)", t_weekly_recap)
    check("메일 제목 앞 이모지(12/05~)", t_subject_emoji)
    check("같은 회사·주제 두 칸(2026-10-19~)", t_repeat_check)
    check("오늘 챙길 것", t_todo_box)
    check("오늘 할 일(check_today)", t_check_today)
    check("연재 회차·문장 점검", t_series_and_style)
    check("예비 호 고르기(build_rewind)", t_rewind)
    check("성과표(collect_metrics)", t_metrics)
    check("스레드 본문(post_threads)", t_threads)
    check("구독 선물(gift)", t_gift)
    check("구독 선물 카드 공제 계산기", t_card_calc)
    check("구독 선물 광고비 손익 계산기(2027-01-01~)", t_roas_calc)
    check("구독 길 방문 수(12/23~)", t_visit_counter)
    check("신청한 때를 서버 시계로(12/28~)", t_server_clock)
    check("구독까지 단계·1/16 판정(12/27~)", t_funnel)
    check("발행 상태 — 메일·카드·스토리 따로(12/27~)", t_day_status)
    check("메일 제목·수신 거부 주소가 그대로 도착(12/27~)", t_mail_head)
    check("카드 AI 표시·되읽기(12/27~)", t_card_ai_label)
    check("원인 단정·비교 기준·표본(12/29 호~)", t_claims)
    check("회사 원문 찾기(12/27~)", t_find_original)
    check("메일 매체 괄호 떼기·새 글 견본(12/24~)", t_unsource)
    check("사람이 쓴 글·'사진과 글' 양식(12/24~)", t_plain_voice)
    check("사진 표지 H 혼잣말(11/23~)", t_cover_h)
    check("H PICK 흰 바탕(11/24~)", t_pick_light)
    check("카드 v4 — 2번째 5가지·3D 아이콘 장면(11/25~)", t_cards_v4)
    check("작은 글자 바닥(11/25~)", t_small_text)
    check("사진 없는 표지 H 혼잣말(11/24~)", t_mascot_say)
    check("대체 표지 사진(fetch_photo --library)", t_photo_library)
    check("검색 노출(호 페이지 SEO)", t_seo)
    check("메일·카드 새 배치(11/19~)", t_layout_v3)
    check("릴스 표지(썸네일, 11/21~)", t_reel_cover)
    check("저녁 일정 사슬(evening)", t_evening)
    check("인스타 검색 노출(해시태그·키워드·대체 텍스트)", t_ig_seo)
    check("조회수 진단(보내기 한 줄·릴스 피드·계정 지표)", t_views_diag)
    check("인스타 성과 수집 — 게시물 하나 막힘·뉴스 릴스(12/11~)", t_ig_partial)
    check("구독 즉시 첫 메일(sync_subscribers)", t_first_issue)
    check("메일 로그인 막힘 알림(sync_subscribers)", t_login_alert)
    check("구독 신청·수신 거부 반영 한 바퀴", t_sync_flow)
    check("릴스 첫 장 훅(E8)", t_reel_hook)
    check("아침 스토리(E9)", t_story)
    check("3:4 카드·팔로우 카드(템플릿 ver.3)", t_card_ratio)
    check("검색 알림(IndexNow)", t_indexnow)
    check("주간 특집 저장각(E13)", t_weekly_save)
    check("데일리 저장각(체크리스트·차트)", t_save_cards)
    check("딥다이브 카드(「H의 장부」 연재 날)", t_dive_cards)
    check("5가지 웹툰(카드 글 그대로·요약 장)", t_webtoon)
    check("웹툰만 검수(qa --comic — 주말·영상을 쉰 날)", t_comic_only)
    check("마스코트(안경 동그라미 H)", t_mascot)
    check("첫 화면 구독·사이트 그림(index.html)", t_home)
    check("문구·마크 2판(2030 대표 한 줄·마스코트 얼굴)", t_brand_v2)
    check("AI 영상 릴스·스토리(reel_ai.mp4)", t_ai_reel)
    check("릴스 목소리 녹음(tts.py — 무료 edge-tts, 2026-11-15~)", t_tts)
    check("릴스 Hana·Knox 목소리 복제(clone_voice.py — 무료 CosyVoice 3, 2026-11-16~)", t_clone_voice)
    check("캐러셀 이미지(마스코트 H)", t_mascot_cards)
    check("구독자 1만 목표 줄", t_goal_line)
    check("경쟁 매체 인스타(비즈니스 탐색)", t_competitors_ig)
    check("경쟁 매체 웹(토큰 없이·robots 지킴)", t_competitors_web)
    check("공시 원문(DART, 키 없이)", t_fetch_disclosure)
    check("메일 끝 중복 줄이기(11/27~)", t_tail_v2)
    check("메일 중복 줄이기 2(11/27~)", t_nl_dedupe)
    check("카드 묶음 되풀이 막기(12/02~ · 큰 숫자=제목 숫자 12/11~ · 표지와 같은 줄 12/12~)", t_card_repeat)
    check("카드 중복 줄이기(11/27~)", t_cards_dedupe)
    check("H PICK 숫자 설명·표지 H 자세 돌리기(12/02~)", t_pick_label_pose)
    check("심층 장 요점(12/02~)", t_deep_points)
    check("인스타 캡션 중복 줄이기(11/27~)", t_caption_dedupe)
    check("메일 깊이(11/27~ 본문 280자·insight)", t_deep)
    check("H PICK 누가·앞으로·질문 소제목(11/27~)", t_pick_plus)
    check("흐름 후보 기록 trends(11/28~)", t_trends)
    check("댓글 키워드 → 구독 링크 DM", t_comment_dm)
    check("뉴스레터 시세판·평가 버튼·맨 위 전달 상자 뺌(11/22~)", t_nl_plus)
    check("H 말풍선(질문·맺음말, 11/22~)·월요일 이번 주 일정(11/23~)", t_h_voice_week)
    check("금요일 이번 주 퀴즈(11/27~)", t_friday_quiz)
    check("구독 안내의 '매일' 빼기(카드·캡션은 1/6~)", t_no_daily_promise)
    check("빠진 요일 칸 알림 — 월요일 일정·금요일 퀴즈(12/29~)", t_weekday_boxes)
    check("수신 제외 규칙 — 주소·글자를 해시로만(12/29~)", t_send_exclude)
    check("GitHub 연결이 멈추면 끊고 다시 받기 — 발송·게시·저녁 일정·릴스(12/29~)", t_git_stall)
    check("기록을 main 에 못 올리면 실패로 끝내기(12/29~)", t_record_save)
    check("같은 호를 두 번 보내지 않기 — 보낸편지함 확인(12/29~)", t_send_once)
    check("메일함 접속 — 인증서 확인·제한 시간(12/29~)", t_mailbox)
    check("투표 집계 — 못 센 날 먼저 센 표를 지키기(12/29~)", t_tally_keep)
    check("같은 게시물을 두 번 올리지 않기 — 계정 확인(12/29~)", t_post_once)
    check("트렌드·업계지 소스(12/01~)", t_fetch_trends)
    check("힉스필드 연동 계정 전체 한 달 1,500(11/22~, 11/27~ 계정 기준)", t_higgsfield_budget)
    check("예비 호는 힉스필드 사진 검사 예외(12/16 사고)", t_higgsfield_photo_rewind)
    check("카드 빈 띠 경고(12/17~) — 위 30% 빈 카드 경고 · 고른 카드 통과", t_blank_band)
    check("H PICK·10가지 갈래 — 마케팅·광고·플랫폼·AI 먼저, 7/10 이상(12/18~)", t_pick_lane)
    check("후보 순위표·점수판·규칙 늘리지 않기(12/17~)", t_rank_and_scoreboard)
    check("금요일 주간 특집 퀴즈형(11/27~)", t_weekly_quiz)
    check("오늘 호 바로 가기 latest.html(11/22~)", t_latest_page)
    check("캡션 오늘 호 전문은 프로필 링크(11/23~)", t_today_link)
    check("형식 3 원고 — 10가지·출처 2곳·결론 한 문장·할 일·질문 소제목(12/03~)", t_format3)
    check("형식 3 메일·캡션·카드 v5·스토리(12/03~)", t_format3_outputs)
    check("문장·숫자 검사(12/24~) — 카드에만 있는 숫자·빽빽한 H PICK·3줄 요약·점수판 누락", t_sense_checks)
    check("형식 3 날짜 예비 호 빌드(12/03~)", t_format3_rewind)
    check("심층 장 하단 — 상자·숫자 세 칸·줄표 걷어냄(12/20~)", t_deep_plain)
    if not args.quick:
        check("형식 3 카드 v5 9장·스토리 렌더링(넘침 없음)", t_format3_render)
        check("새 심층 장 렌더링(12/20~, 넘침 없음)", t_deep_plain_render)
        check("딥다이브 카드 글자 한도 렌더링(넘침 없음)", t_dive_render)
        check("웹툰 두 컷 장 글자 한도 렌더링(넘침 없음·넘침 잡음)", t_webtoon_render)
        rebuild(daily_issues(args.issues), args.strict)
    if NOTES:
        print("\n달라진 글(의도한 변경인지 확인):")
        for n in NOTES:
            print(f"  {n}")
    if FAILS:
        print(f"\n✗ 자동 점검 실패 {len(FAILS)}건")
        for f in FAILS:
            print(f"  - {f}")
        return 1
    print("\n✓ 자동 점검 통과")
    return 0


if __name__ == "__main__":
    sys.exit(main())
