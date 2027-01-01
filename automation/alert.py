#!/usr/bin/env python3
"""운영 알림 — 문제가 생기면 운영자 메일(SMTP_USER)로 바로 알린다(.github/workflows/alerts.yml).

  python3 automation/alert.py failed    # 다른 워크플로가 실패로 끝났을 때(workflow_run — 예약 실행과 달리 늦지 않는다)
  python3 automation/alert.py watch     # 발행 감시(매일 08:40·09:40 KST): 오늘 호·메일 발송·인스타 게시·웹 페이지·성과 수집·토큰
  python3 automation/alert.py reel-link # 방금 올라간 릴스의 링크(게시 워크플로가 끝날 때마다, 2026-12-28~)
  python3 automation/alert.py test      # 알림 메일이 오는지 시험 한 통
  python3 automation/alert.py watch --dry-run [--date YYYY-MM-DD]   # 보내지 않고 무엇을 알릴지만 출력

제작 루틴이 사용량 한도·오류로 원고를 못 올린 날은 발송·게시 워크플로가 '실패'하지 않고 조용히 끝나서 watch 로만 잡힌다.
같은 날 같은 알림은 한 번만 보낸다(automation/alerts/{날짜}.json 에 알림 종류만 남긴다).
공개 저장소·공개 로그라 주소·토큰은 출력하지도 저장하지도 않는다.
필요한 환경변수: SMTP_USER·SMTP_PASSWORD(없으면 로그에만 남긴다). failed 는 GITHUB_TOKEN·RUN_* 도.
"""
import argparse
import datetime as dt
import json
import os
import re
import smtplib
import ssl
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, MANIFEST, ROOT, load_config, now_kst, parse_date, weekday_ko  # noqa: E402
from edith.mail_head import new_mail  # noqa: E402
from routine_on import paused as routine_paused  # noqa: E402

ALERTS_DIR = AUTOMATION / "alerts"
SUBJECT = "EDIT H 운영 알림"  # '[EDIT H]' 로 시작하지 않게 — 답장·투표 집계(IMAP 제목 검색)와 섞이지 않도록

# 워크플로 이름 → (무슨 일, 다음에 무슨 일이 일어나는지 / 할 일)
WHAT = {
    "Send EDIT H newsletter": (
        "뉴스레터 메일 발송",
        "08:05 예비 실행과 08:20 점검 루틴이 아직 못 받은 분에게 다시 보냅니다. 그 뒤에 실패했다면 Actions → Send EDIT H newsletter → Run workflow "
        "에서 '보낼 호 날짜'만 넣어 실행해 주세요. 못 받은 분에게만 갑니다. 같은 알림이 또 오면 Gmail 앱 비밀번호가 바뀌지 않았는지 보고, "
        "바뀌었다면 GitHub → Settings → Secrets 의 SMTP_PASSWORD 를 새로 넣어 주세요."),
    "Post EDIT H to Instagram": (
        "인스타그램 게시(캐러셀·릴스)",
        "릴스만 실패했다면 영상과 캡션이 이 메일함으로 따로 와 있으니 휴대폰에서 올리면 됩니다. "
        "캐러셀까지 실패가 이어지면 인스타 토큰(IG_ACCESS_TOKEN)이 만료됐을 수 있어요."),
    "Sync EDIT H subscribers": (
        "구독 신청·수신 거부 반영",
        "다음 매시간 실행이 밀린 신청까지 다시 반영합니다. 그 사이 수신 거부한 분에게 한 번 더 발송될 수 있어요. "
        "실패가 이어지면 하루에 한 번씩 알립니다. 어제도 이 메일이 왔다면 실행 기록에서 까닭을 보고 Gmail 앱 비밀번호(SMTP_PASSWORD)나 "
        "GitHub 토큰(GH_ADMIN_TOKEN)을 확인해 주세요."),
    "Tally EDIT H poll": ("독자 투표 집계", "내일 06:20 에 다시 셉니다. 결과 공개일(금)에 실패하면 그날은 결과 없이 발행됩니다."),
    "Collect EDIT H metrics": ("성과 수집", "회고·제작은 직전 성과표로 진행하고, 다음 수집 때 따라잡습니다."),
    "Fetch reel music": ("릴스 음원 받기", "기존 음원으로 릴스를 만듭니다. 급하지 않아요."),
    "EDIT H evening chain": (
        "저녁 일정(18:00 주간 특집·19:30 저녁 릴스·20:45 점검·21:30 성과 수집)",
        "늦게 도는 예비 예약이 같은 일을 몇 시간 뒤에 합니다. 릴스가 급하면 Actions → Post EDIT H to Instagram 을 "
        "mode=post, only=reel 로 직접 실행하세요. 다음 날 08:50 점검 루틴도 빠진 릴스를 올립니다."),
    "EDIT H reels chain": ("인스타 릴스(하루 세 편) 올리기",
                           "까닭은 실행 기록의 빨간 줄에 있어요. 못 올린 편은 다음 낮 릴스 작업이 다른 칸으로 옮기고, 남은 편은 예약대로 올라갑니다."),
    "Post EDIT H to Threads": ("스레드 게시", "13:40 예비 실행이 한 번 더 시도합니다. 계속 실패하면 THREADS_ACCESS_TOKEN 이 만료됐을 수 있어요"
                               "(automation/OWNER_TODO.md 순서로 새 토큰)."),
    "EDIT H search ping": ("검색엔진에 새 호 알리기(네이버·빙)", "메일 발송과 인스타 게시에는 영향이 없고 급하지 않아요. 이번에 못 알린 호는 저절로 다시 나가지 않아요. "
                           "Actions → EDIT H search ping → Run workflow 에서 '알릴 호'에 그 날짜를 넣어 실행하면 됩니다. "
                           "어제도 이 메일이 왔다면 실행 기록 맨 아래의 응답 번호를 봐 주세요."),
    "EDIT H reserve issue": ("예비 호 발행", "오늘 호가 없는 채로 남았을 수 있어요. 08:50 점검 루틴이 확인하고, 필요하면 Actions → EDIT H reserve issue 를 "
                             "dry_run 을 끄고 다시 돌리면 됩니다."),
}


HEADLINE = {"issue": "오늘 호 미발행", "send": "메일 미발송", "send_partial": "메일 일부 실패", "carousel": "인스타 카드뉴스 미게시",
            "carousel_held": "인스타 카드 직접 올려 주세요", "carousel_source": "인스타 카드 사진 출처 확인",
            "reel_slot": "릴스 한 편 미게시", "reel_empty": "내일 릴스 없음",
            "reel": "릴스 미게시", "reel_manual": "릴스 직접 올려 주세요", "web": "웹 페이지 안 열림",
            "metrics": "성과 수집 멈춤", "token": "인스타 토큰 연장 안 됨", "threads": "스레드 미게시",
            "rerun": "자동 다시 실행도 실패", "retro": "어제 편집 회고 빠짐", "weekly": "주간 회고 빠짐"}


def send_mail(subject, body, dry=False):
    user, pw = os.environ.get("SMTP_USER", ""), "".join(os.environ.get("SMTP_PASSWORD", "").split())
    print(f"── {subject}\n{body}")
    if dry:
        print("(dry-run — 보내지 않음)")
        return True
    if not user or not pw:
        print("::warning::SMTP_USER·SMTP_PASSWORD 가 없어 알림 메일을 보내지 못했습니다")
        return False
    msg = new_mail()
    msg["Subject"] = subject
    msg["From"] = msg["To"] = user
    msg.set_content(body + "\n\n— EDIT H 자동 알림 (automation/alert.py)\n")
    try:
        with smtplib.SMTP_SSL(os.environ.get("SMTP_HOST") or "smtp.gmail.com", int(os.environ.get("SMTP_PORT") or 465),
                              context=ssl.create_default_context(), timeout=30) as smtp:
            smtp.login(user, pw)
            smtp.send_message(msg)
    except (smtplib.SMTPException, OSError) as e:   # 메일 계정 로그인이 막히면 알림도 같은 길로 못 간다 — GitHub 이슈로 대신
        print(f"::warning::알림 메일을 보내지 못했습니다({type(e).__name__}) — GitHub 이슈로 대신 알립니다")
        return post_issue(subject, body, e)
    print("알림 메일 보냄(SMTP_USER)")
    return True


ISSUE_TITLE = "EDIT H 운영 알림 — 메일로 보내지 못한 알림"


def post_issue(subject, body, err):
    """알림 메일을 못 보냈을 때 GitHub 이슈로 대신 알린다(issues: write) — 운영자는 GitHub 알림(앱·가입 메일)으로 받는다.
    같은 제목의 열린 이슈가 있으면 댓글로 이어 붙인다(이슈를 쌓지 않는다). 2026-11-09: 발송용 Gmail 앱 비밀번호가 무효가 되자
    08:30 발송과 실패 알림 메일이 같은 로그인 오류로 막혀, 운영자에게 아무 알림도 가지 않았다. 알렸으면 True."""
    owner = os.environ.get("GITHUB_REPOSITORY_OWNER", "")
    hint = (f"\n\n⚠ 이 알림은 메일로 보내지 못했어요(메일 서버: {type(err).__name__}). 발송용 Gmail 로그인이 막힌 것이면 "
            "뉴스레터·환영 메일·알림 메일이 모두 멈춘 상태예요 — 발송용 Gmail 계정에서 앱 비밀번호를 새로 만들어 "
            "GitHub 저장소 Settings → Secrets and variables → Actions 의 SMTP_PASSWORD 에 넣은 뒤, "
            "Actions → Send EDIT H newsletter → Run workflow 에서 '보낼 호 날짜'에 그날을 넣어 다시 보내 주세요.")
    text = (f"@{owner} " if owner else "") + f"**{subject}**\n\n{body}{hint}\n\n— EDIT H 자동 알림 (automation/alert.py)"
    issues = _api("GET", "issues?state=open&per_page=50")
    if issues is None:
        print("::warning::GitHub 이슈로도 알리지 못했습니다(토큰·권한 없음)")
        return False
    same = next((i for i in issues if isinstance(i, dict) and i.get("title") == ISSUE_TITLE and "pull_request" not in i), None)
    made = (_api("POST", f"issues/{same['number']}/comments", {"body": text}) if same
            else _api("POST", "issues", {"title": ISSUE_TITLE, "body": text}))
    if made is None:
        print("::warning::GitHub 이슈로도 알리지 못했습니다(issues: write 권한 확인)")
        return False
    print(f"GitHub 이슈로 알림 — {made.get('html_url', '')}")
    return True


def _api(method, path, payload=None):
    """GitHub API(GITHUB_TOKEN) — 응답 JSON(본문이 없으면 {}). 권한이 없거나 막히면 None. payload 는 POST 본문(dict)."""
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN", "")   # rewind·codex 워크플로는 gh 용 GH_TOKEN 만 준다
    if not (repo and token):
        return None
    data = json.dumps(payload).encode("utf-8") if payload is not None else (b"{}" if method == "POST" else None)
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/{path}", method=method, data=data,
                                 headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                          "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            body = r.read()
    except (urllib.error.URLError, OSError):
        return None
    try:
        return json.loads(body) if body else {}
    except ValueError:
        return None


def run_jobs(run_id):
    """그 실행(마지막 시도)의 작업 목록. 권한이 없거나 막히면 빈 목록."""
    data = _api("GET", f"actions/runs/{run_id}/jobs") if run_id else None
    return (data or {}).get("jobs", [])


def failed_steps(jobs):
    """실패한 단계 이름."""
    return [s["name"] for j in jobs for s in j.get("steps", []) if s.get("conclusion") in ("failure", "timed_out")]


def never_started(jobs):
    """GitHub 가 실행할 서버(러너)를 못 잡아 단계 하나 돌지 못하고 끝난 실패인가 — 코드·토큰 문제가 아니다.
    2026-10-06 05:36 성과 수집 예약: 'The job was not acquired by Runner of type hosted even after multiple attempts'
    (실행은 failure, 작업은 cancelled·단계 0·러너 없음)."""
    bad = [j for j in jobs if j.get("conclusion") in ("failure", "cancelled", "timed_out")]
    return bool(bad) and all(not j.get("steps") and not j.get("runner_name") for j in bad)


def already_done(name):
    """실패한 실행이 하려던 일을 다른 실행이 이미 끝냈는가. 성과 수집: 저녁 사슬이 21:30 에 모은 뒤 늦게 도는 예비 예약(10/6 05:36)."""
    if name == "Collect EDIT H metrics":
        import collect_metrics
        fresh = collect_metrics.latest_fresh()
        return bool(fresh) and not fresh[1]
    return False


HOURLY = {"Sync EDIT H subscribers"}   # 하루 스무 번 넘게 도는 작업(2026-10-09~ 매시간, 12/28~ 다른 작업 끝에도) — 같은 실패를 매시간 메일로 보내지 않는다
# 할 일은 마쳤고 기록만 main 에 올리지 못한 실패 — 작업: (그 단계, 제목에 적을 이름, 할 일). 비밀번호·토큰 안내를 하지 않는다
SAVE_ONLY = {
    "Sync EDIT H subscribers": (
        "Record sync position", "구독 반영 위치 저장",
        "구독자 명단 반영은 끝났고, 어디까지 읽었는지만 저장하지 못했습니다. 다음 실행이 같은 알림을 다시 읽으니 따로 할 일은 없어요. "
        "실패가 이어지면 하루에 한 번씩 알립니다. 어제도 이 메일이 왔다면 저장소에 커밋이 막혀 있는지 봐 주세요."),
    "Send EDIT H newsletter": (
        "Record send", "발송 기록 저장",
        "메일은 나갔고, 보냈다는 기록만 저장하지 못했습니다. 다음 실행(08:05 예비·08:20 점검)이 보낸편지함을 보고 받은 분을 뺀 뒤 "
        "기록을 다시 남기니 따로 할 일은 없어요. 이 메일이 또 오면 저장소에 커밋이 막혀 있는지 봐 주세요."),
    "Post EDIT H to Instagram": (
        "Record post", "게시 기록 저장",
        "인스타 게시는 끝났고, 올렸다는 기록만 저장하지 못했습니다. 다음 실행이 계정에 올라간 카드와 뉴스 릴스를 보고 기록을 채우니 "
        "따로 할 일은 없어요. 이 메일이 또 오면 저장소에 커밋이 막혀 있는지 봐 주세요."),
}


def saved_only(name, steps):
    return name in SAVE_ONLY and steps == [SAVE_ONLY[name][0]]


def alerted_today(name, run_id, steps):
    """같은 작업의 앞선 실행이 오늘(KST), 20시간 안에 이미 실패했나. 그때 알렸으니 이번엔 조용히. 이어지는 실패는 날마다 한 번씩 알린다
    (2026-12-29 전에는 날짜를 보지 않아, 실패가 이어지면 첫날 한 통뿐이었다).
    할 일이 없다고 알린 저장 실패(SAVE_ONLY)는 뒤에 온 다른 실패를 막지 않는다."""
    now = now_kst()
    for r in (_api("GET", "actions/runs?status=failure&per_page=50") or {}).get("workflow_runs", []):
        ended = dt.datetime.fromisoformat((r.get("updated_at") or "1970-01-01T00:00:00Z").replace("Z", "+00:00")).astimezone(now.tzinfo)
        if (r.get("name") == name and int(r.get("id") or 0) < int(run_id or 0) and ended.date() == now.date() and now - ended < dt.timedelta(hours=20)
                and (saved_only(name, steps) or not saved_only(name, failed_steps(run_jobs(r["id"]))))):
            return True
    return False


def rerun(run_id):
    """그 실행을 한 번 다시 돌린다(actions: write). 발송·게시·수집은 기록을 보고 이미 한 일을 건너뛰어서 다시 돌려도 겹치지 않는다."""
    return bool(run_id) and _api("POST", f"actions/runs/{run_id}/rerun") is not None


RERUN_LOOKBACK_H = 30   # 발행 점검이 이만큼 지난 자동 다시 실행까지 본다(점검은 08:40·20:45·22:25 — 사이가 최대 10시간)


def rerun_failures(hours=RERUN_LOOKBACK_H):
    """[(알림 종류, 한 줄)] — 알림 작업이 자동으로 다시 돌렸는데(github-actions[bot], 2번째 시도) 또 실패로 끝난 실행.
    GITHUB_TOKEN 으로 건 다시 실행은 끝나도 workflow_run 이벤트가 오지 않을 수 있고, 저녁 사슬처럼 10시간 넘게 기다리는 실행도 있어
    (Codex 리뷰) 실패 알림 작업이 기다리지 않고 발행 점검이 여기서 챙긴다."""
    edge = dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=hours)
    out = []
    for status in ("failure", "timed_out"):
        for r in (_api("GET", f"actions/runs?status={status}&per_page=50") or {}).get("workflow_runs", []):
            ended = dt.datetime.fromisoformat((r.get("updated_at") or "1970-01-01T00:00:00Z").replace("Z", "+00:00"))
            if (int(r.get("run_attempt") or 1) >= 2 and ((r.get("triggering_actor") or {}).get("login") == "github-actions[bot]")
                    and ended >= edge):
                what = WHAT.get(r.get("name"), (r.get("name"),))[0]
                out.append((f"rerun:{r['id']}", f"[{what}] GitHub 서버 문제로 시작하지 못해 자동으로 다시 실행했는데 다시 실패했습니다"
                                                f"({ended.astimezone(now_kst().tzinfo):%m/%d %H:%M} KST) — {r.get('html_url', '')}"))
    return out


def busy():
    """지금 돌고 있는(대기 포함) 워크플로 이름. 발송·게시가 아직 진행 중이면 '빠졌다'고 잘못 알리지 않으려고."""
    repo, token = os.environ.get("GITHUB_REPOSITORY", ""), os.environ.get("GITHUB_TOKEN", "")
    if not (repo and token):
        return set()
    names = set()
    for status in ("in_progress", "queued"):
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/actions/runs?status={status}&per_page=50",
                                     headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"})
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                names |= {w.get("name") for w in json.loads(r.read()).get("workflow_runs", [])}
        except (urllib.error.URLError, OSError, ValueError):
            pass
    return names


def failed():
    name = os.environ.get("RUN_NAME", "(알 수 없는 작업)")
    what, todo = WHAT.get(name, (name, "GitHub Actions 에서 실행 기록을 확인해 주세요."))
    run_id = os.environ.get("RUN_ID", "")
    attempt = int(os.environ.get("RUN_ATTEMPT") or 1)
    run_conclusion = os.environ.get("RUN_CONCLUSION", "")
    if attempt >= 2 and os.environ.get("RUN_TRIGGERED_BY") == "github-actions[bot]":
        print(f"{name}: 알림 작업이 건 자동 다시 실행 — 결과는 발행 점검(rerun_failures)이 알린다(겹쳐 알리지 않음)")
        return 0
    jobs = run_jobs(run_id)
    # GitHub 서버 문제로 시작도 못 한 실패: 일이 이미 끝났으면 조용히, 아니면 한 번 다시 돌려 결과를 보고 그것도 실패하면 그때 알린다
    infra = never_started(jobs)
    retried = attempt >= 2
    if infra:
        if os.environ.get("RUN_EVENT") == "schedule" and already_done(name):   # 수동 실행은 일부러 다시 모으는 것일 수 있다
            print(f"{name}: GitHub 서버(러너)를 못 잡아 시작하지 못했지만 할 일은 이미 끝났다 — 알리지 않음")
            return 0
        if not retried and rerun(run_id):
            print(f"{name}: GitHub 서버(러너)를 못 잡아 시작하지 못함 — 한 번 다시 실행했다. "
                  "또 실패하면 발행 점검(08:40·20:45·22:25)이 알린다")
            return 0
    steps = failed_steps(jobs)
    if name in HOURLY and alerted_today(name, run_id, steps):
        print(f"{name}: 오늘 같은 작업의 실패를 이미 알렸다 — 매시간 반복 알림은 보내지 않음")
        return 0
    started, began = os.environ.get("RUN_STARTED", ""), None
    try:
        began = dt.datetime.fromisoformat(started.replace("Z", "+00:00")).astimezone(now_kst().tzinfo)
        started = began.strftime("%m/%d %H:%M")
    except ValueError:
        pass
    if name == "Post EDIT H to Instagram":   # 이 실행이 AI 표시 때문에 카드를 보류했으면 토큰 안내 대신 할 일을 적는다
        todo = "\n".join(t for _, t in held_cards(now_kst().date().isoformat(), began)) or todo
    how = {"schedule": "예약 실행", "push": "원고 푸시", "workflow_dispatch": "수동·점검 실행",
           "workflow_run": "다른 작업 뒤 자동 실행"}.get(os.environ.get("RUN_EVENT", ""), "")
    if saved_only(name, steps):
        _, what, todo = SAVE_ONLY[name]
    conclusion = {"timed_out": "시간 초과", "startup_failure": "시작 실패"}.get(run_conclusion, "실패")
    head = f"[{what}] 작업이 {conclusion}로 끝났습니다."
    if infra:
        conclusion, head = "시작 못 함(GitHub 서버 문제)", f"[{what}] GitHub 서버 문제로 작업이 시작되지 못했습니다."
    lines = [head, "", f"· 작업: {name}" + (f" ({how})" if how else "")]
    if started:
        lines.append(f"· 시작: {started} (KST)")
    if steps:
        lines.append(f"· 실패한 단계: {', '.join(steps)}")
    if infra:
        lines.append("· 원인: GitHub 가 실행할 서버를 잡지 못해 단계 하나 돌지 못했습니다(코드·토큰 문제 아님). "
                     + ("다시 실행해도 같았어요." if retried else "자동 다시 실행을 요청하지 못했어요 — 실행 기록에서 Re-run 을 눌러 주세요."))
    lines += [f"· 실행 기록: {os.environ.get('RUN_URL', '')}", "", f"다음에 일어나는 일 / 할 일: {todo}"]
    send_mail(f"{SUBJECT} · {what} {conclusion}", "\n".join(lines))
    return 0


def _json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def held_cards(date, since=None):
    """올리지 않고 멈춘 카드(post_instagram 의 carousel_held: 인스타가 AI 표시를 거절했거나 사진 출처를 모름) — [(알림 종류, 할 일)]. 저녁 게시·주간 모음도 본다.
    since 를 주면 그 뒤에 보류한 것만 — 실패 알림이 그 실행에서 생긴 일만 말하게."""
    out, site = [], load_config()["site_url"]
    for p in sorted((AUTOMATION / "ig_posted").glob(f"{date}*.json")):
        log, key = _json(p) or {}, p.stem
        held = log.get("carousel_held")
        if not held or (log.get("carousel") or {}).get("id") or (since and dt.datetime.fromisoformat(held["at"]) < since):
            continue
        if held.get("need") == "source":   # 원고 없이 만든 한 번짜리 게시물 — 직접 올릴 일이 아니라 출처를 적으면 올라간다
            out.append((f"carousel_source:{key}", f"인스타 카드({key})를 올리지 않고 멈췄습니다 — 사진을 AI 로 만들었는지 적혀 있지 않아요. 만들어 준 대화에 "
                        f"'{key} 사진 출처 적고 다시 올려 줘'라고 해 주세요(automation/special/{key}.json). 인스타에는 아직 아무것도 보내지 않았어요."))
            continue
        cards = f"{site}/instagram/{key}/" if (ROOT / "instagram" / key / "index.html").exists() else f"저장소 instagram/{key}/ig"
        out.append((f"carousel_held:{key}", f"인스타 카드({key})를 올리지 않고 남겨 두었습니다 — 인스타가 AI 표시를 받지 않았어요. 휴대폰 앱에서 올리면서 공유하기 전 화면의 "
                    f"'AI 레이블 추가'를 켜 주세요(카드 {cards} · 글 {site}/instagram/{key}/caption.txt). 올린 뒤 어사이드에게 알려 주시면 기록을 채웁니다."))
    return out


def _site_ok(url):
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "edit-h-alert"})
        with urllib.request.urlopen(req, timeout=20) as r:
            return r.status == 200
    except (urllib.error.URLError, OSError):
        return False


def _threads_due(date):
    """스레드 게시를 확인할 때인가 — 켜져 있고(최근 7일 안에 게시 기록이 있음 = 토큰이 들어 있음) 14:10(KST, 13:40 예비 + 30분)이 지났을 때."""
    d = parse_date(date)
    recent = [d - dt.timedelta(days=i) for i in range(1, 8)]
    if not any((AUTOMATION / "threads_posted" / f"{x.isoformat()}.json").exists() for x in recent):
        return False
    now = now_kst()
    if now.date() != d:
        return now.date() > d
    return (now.hour, now.minute) >= (14, 10)


def _ai_reel_weekday(ig_cfg, date):
    """AI 영상 릴스를 만들기로 정한 평일인가 — config.instagram.ai_video_weekdays_from 부터 월~금
    (2026-11-13 운영자 '릴스 영상은 주말만 제외하는 방향으로'). 설정이 없으면 아니다."""
    if ig_cfg.get("ai_video_off_from") and date >= ig_cfg["ai_video_off_from"]:   # 2026-12-11~ AI 영상 릴스를 쉰다(post_instagram.ai_video_day 와 같은 판단)
        return False
    days2 = ig_cfg.get("ai_video_days_2") or {}
    if days2.get("from") and date >= days2["from"]:   # 2026-11-27 운영자 '앞으로 릴스는 월·금만'
        return parse_date(date).weekday() in set(days2.get("weekdays") or [])
    days = ig_cfg.get("ai_video_days") or {}
    if days.get("from") and date >= days["from"]:   # 2026-11-22 운영자 '월·수·금 주 3회'
        return parse_date(date).weekday() in set(days.get("weekdays") or [])
    daily = ig_cfg.get("ai_video_daily_from")
    if daily and date >= daily:   # 2026-11-21 운영자 '조회수 1만 되도록 노력해 줘' — 매일
        return True
    weekly = ig_cfg.get("ai_video_weekly") or {}
    if weekly.get("from") and date >= weekly["from"]:   # 2026-11-17 운영자 '일주일에 한 번, 월요일 아침' — 그 요일만
        return parse_date(date).weekday() == int(weekly.get("weekday", 0))
    start = ig_cfg.get("ai_video_weekdays_from")
    return bool(start and date >= start and parse_date(date).weekday() < 5)


def _reel_wanted(ig_cfg, date):
    """그날 올릴 릴스가 있나 — 이미지를 이어 붙인 릴스는 config.instagram.image_reel_until 까지만 올린다(2026-11-12 운영자 결정).
    그 뒤로는 AI 영상 릴스 파일(reel_ai.mp4)이 있는 날과, 영상을 만들기로 정한 평일(_ai_reel_weekday)에 '릴스 미게시'를 본다
    — 평일인데 영상이 없으면 07:45 릴스 작업이 멈춘 것이다. 주말은 릴스가 없는 날이라 알리지 않는다."""
    until = ig_cfg.get("image_reel_until")
    return (not until or date <= until or (ROOT / "instagram" / date / "reel_ai.mp4").exists()
            or _ai_reel_weekday(ig_cfg, date))


def _reel_due(date):
    """오늘 릴스를 확인할 때가 됐나 — 저녁 게시(ig_plan.evening_reel)면 그 시각 + 70분 뒤부터."""
    from ig_plan import evening_reel
    at = evening_reel(date)
    if not at:
        return True
    now = now_kst()
    if now.date().isoformat() != date:
        return now.date().isoformat() > date
    hh, mm = map(int, at.split(":"))
    return (now.hour * 60 + now.minute) >= hh * 60 + mm + 70


ISSUE_DEADLINE = (8, 5)   # build_rewind.DEADLINE — 이 시각(KST) 전에는 오늘 호가 없어도 '미발행'이 아니다


def watch_date(now=None):
    """날짜를 주지 않은 watch 가 볼 날짜. 22:25 실행(저녁 릴스 확인)이 자정을 넘겨 밀려 돌면 '어제' 발행 흐름을 본다
    — 2026-10-03 03:32 에 아직 만들 시각도 안 된 오늘 호를 '미발행'으로 알린 오알림을 막는다."""
    now = now or now_kst()
    if (now.hour, now.minute) < ISSUE_DEADLINE:
        return (now.date() - dt.timedelta(days=1)).isoformat()
    return now.date().isoformat()


def retro_missing(date, now=None):
    """어제 편집 회고 커밋('Editor retrospective {어제}')이 main 에 없나 — 아침 점검(오늘 날짜를 정오 전에 볼 때)만, 어제 호가 있던 날만.
    2026-10-08 회고 요청: 예약 알림이 늦어 회고가 조용히 빠진 날(10/6·10/7)을 하루 안에 알기. API 를 못 쓰면 알리지 않는다."""
    now = now or now_kst()
    d = parse_date(date)
    if now.date() != d or now.hour >= 12:
        return False
    y = (d - dt.timedelta(days=1)).isoformat()
    if routine_paused("retro", y):   # 2026-12-23~ 매일 회고는 쉰다 — 주 1회(weekly_missing 이 월요일에 본다)
        return False
    if not any(i["date"] == y for i in (_json(MANIFEST) or {"issues": []})["issues"]):
        return False
    commits = _api("GET", f"commits?sha=main&since={y}T11:00:00Z&per_page=100")   # 어제 20:00 KST 이후
    if not isinstance(commits, list):
        return False
    return not any(((c.get("commit") or {}).get("message") or "").startswith(f"Editor retrospective {y}") for c in commits)


def weekly_missing(date, now=None):
    """어제(일요일) 주간 회고 커밋('Weekly review {어제}')이 main 에 없나 — 월요일 아침 점검만(2026-12-23~ 매일 회고·개선을 주 1회로 합친 뒤,
    그 한 번이 조용히 빠지면 한 주 동안 아무도 고치지 않는다). API 를 못 쓰면 알리지 않는다."""
    now = now or now_kst()
    d = parse_date(date)
    y = (d - dt.timedelta(days=1)).isoformat()
    if now.date() != d or now.hour >= 12 or d.weekday() != 0 or not routine_paused("retro", y):
        return False
    commits = _api("GET", f"commits?sha=main&since={y}T11:00:00Z&per_page=100")   # 일요일 20:00 KST 이후
    if not isinstance(commits, list):
        return False
    return not any(((c.get("commit") or {}).get("message") or "").startswith(f"Weekly review {y}") for c in commits)


RESCUE_UNTIL = 13   # 이 시각(KST) 전까지만 발행 점검이 예비 호를 대신 부른다 — 그 뒤엔 아침 메일로서 뜻이 적다


def rewind_rescue(date, now=None, dry=False):
    """오늘 호가 없는데 오늘 예비 호 실행이 하나도 돌지 않았으면 rewind.yml 을 workflow_dispatch 로 부른다(True = 불렀다).
    2026-11-10 회고: rewind 예약 7개 중 6개가 실행 기록조차 없이 빠져 10:17 하나만 10:27 에 돌았다 — 같은 밤 alerts 예약은 제때 돌았다.
    서로 다른 예약이 서로를 받치게, 발행 점검(08:40·09:40, 새벽에 미리 걸어 기다림)이 예비 호의 빈자리를 메운다.
    오늘(KST 0시 뒤) 만들어진 rewind 실행이 대기·진행 중이거나 성공으로 끝났으면 부르지 않는다(실패·취소만 있으면 한 번 더).
    API 를 못 쓰면 부르지 않는다. rewind.yml 은 오늘 호가 이미 있으면 아무것도 하지 않고, 발송·게시는 기록을 보고 겹치지 않는다."""
    now = now or now_kst()
    d = parse_date(date)
    if now.date() != d or (now.hour, now.minute) < ISSUE_DEADLINE or now.hour >= RESCUE_UNTIL:
        return False
    since = (dt.datetime.combine(d, dt.time(0, 0), now.tzinfo).astimezone(dt.timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    data = _api("GET", f"actions/workflows/rewind.yml/runs?created=%3E%3D{since}&per_page=50")
    if data is None:
        return False
    for r in data.get("workflow_runs", []):
        if r.get("status") != "completed" or r.get("conclusion") in ("success", "skipped", "neutral"):
            print(f"  오늘 예비 호 실행이 있습니다({r.get('event')} · {r.get('status')}/{r.get('conclusion')}) — 대신 부르지 않음")
            return False
    if dry:
        print("  (dry-run) 오늘 예비 호 실행이 없어 rewind.yml 을 부를 차례")
        return True
    ok = _api("POST", "actions/workflows/rewind.yml/dispatches",
              {"ref": "main", "inputs": {"date": date, "dry_run": "false"}}) is not None
    print("  오늘 예비 호 실행이 없어 rewind.yml 을 불렀습니다" if ok else "  ⚠ rewind.yml 을 부르지 못했습니다(권한·API)")
    return ok


def api_rescue(date, now=None, dry=False):
    """오늘 호가 없을 때 Claude API 크레딧 대체 제작(claude-api-produce.yml)을 부른다 → 알림에 붙일 말(2026-12-23~).
    그 워크플로의 예약(03:38~08:07)이 밀리거나 빠진 날(12/16)에 발행 점검이 대신 부른다. 이미 맡았으면(run-claim/{날짜}-api) 부르지 않는다."""
    import codex_fallback as cf
    st, now = cf.api_settings(), now or now_kst()
    if not st.get("enabled", True) or date < st["from"]:
        return ""
    if not os.environ.get("API_READY"):
        return " 대신 만들 Claude API 로그인이 없어 오늘은 나가지 않아요(넣는 법: automation/OWNER_TODO.md 맨 위)."
    who = cf.claims(date)
    if "api" in who:
        return " API 크레딧으로 대신 만드는 작업이 이미 돌았거나 도는 중이에요 — 끝나면 메일이 따로 갑니다."
    go, why = cf.api_decision(date, now, False, who, True, st)
    if not go:
        return f" 대체 제작도 하지 않아요({why})."
    if dry:
        return " (dry-run) API 크레딧 대체 제작을 부를 차례"
    ok = _api("POST", "actions/workflows/claude-api-produce.yml/dispatches",
              {"ref": "main", "inputs": {"date": date, "dry_run": "false"}}) is not None
    return (" API 크레딧으로 대신 만들기 시작했어요 — 30~40분 뒤 '대신 발행' 메일이 따로 갑니다." if ok
            else " API 크레딧 대체 제작을 부르지 못했어요(권한·API).")


def reel_slots(date, cfg, now=None):
    """릴스 하루 세 편(12/29~) — 오늘 놓친 편, 밤 점검이면 내일 칸이 통째로 비었는지."""
    import reels
    now, s = now or now_kst(), cfg.get("reels") or {}
    if not s.get("from") or date < s["from"] or (s.get("until") and date > s["until"]):
        return []
    items, out = reels.load_queue(), []
    for x in reels.missed(items, now, cfg):
        if x["at"][:10] == date:
            out.append((f"reel_slot:{x['key']}", f"릴스 '{x['title']}' 가 {x['at'][11:16]} 에 올라가지 않았어요 — 다음 낮 릴스 작업이 다른 칸으로 옮깁니다."))
    tomorrow = (parse_date(date) + dt.timedelta(days=1)).isoformat()
    if not reels.not_yet(now, cfg) and now.date().isoformat() == date and now.hour >= 22 and not any(x["at"][:10] == tomorrow and not x.get("hold") for x in items):
        out.append(("reel_empty", "내일 올릴 릴스가 한 편도 준비되지 않았어요 — 13:05 릴스 작업이 멈췄거나(사용량 부족 가능) 오늘 호가 없어 쉰 날이에요."))
    return out


def problems(date, cfg, check_web=True):
    """[(알림 종류, 한 줄 설명)] — 오늘 발행 흐름에서 빠진 것."""
    out = []
    d = parse_date(date)
    wd = weekday_ko(d)
    hol = {}
    for k, v in (_json(AUTOMATION / "holidays_kr.json") or {}).items():
        if not k.startswith("_"):
            hol.update(v)
    publish_day = wd in cfg["publish_days"] and not (cfg.get("skip_kr_public_holidays") and date in hol)

    manifest = _json(MANIFEST) or {"issues": []}
    issue = next((i for i in manifest["issues"] if i["date"] == date), None)
    now = now_kst()
    before_deadline = now.date() == d and (now.hour, now.minute) < ISSUE_DEADLINE
    if publish_day and not before_deadline and not ((ROOT / f"{date}.html").exists() and issue):
        out.append(("issue", f"오늘({date} {wd}) 호가 올라오지 않았습니다 — 07:05 제작 루틴이 원고를 못 올렸어요"
                             "(Claude 사용량 한도·오류 가능). 08:50 점검 루틴이 원인을 확인해 알려드려요."))
    rewind_day = bool((_json(ROOT / "content" / f"{date}.json") or {}).get("rewind"))
    out += held_cards(date)
    if issue:
        sent = _json(AUTOMATION / "sent" / f"{date}.json")
        if sent is None:
            out.append(("send", f"VOL.{issue['vol']} 은 올라왔지만 메일 발송 기록이 없습니다 — 발송 워크플로가 아직 안 돌았거나 실패했어요."))
        elif sent.get("failed"):
            out.append(("send_partial", f"VOL.{issue['vol']} 메일이 {sent['failed']}명에게 가지 않았습니다(발송 {sent.get('sent', 0)}명)."))

        ig_cfg = cfg.get("instagram") or {}
        if ig_cfg.get("auto_post", True) and (ROOT / "instagram" / date / "caption.txt").exists():
            log = _json(AUTOMATION / "ig_posted" / f"{date}.json") or {}
            if not (log.get("carousel") or {}).get("id") and not log.get("carousel_held"):
                out.append(("carousel", "인스타 카드뉴스(캐러셀)가 게시되지 않았습니다."))
            rewind = (_json(ROOT / "content" / f"{date}.json") or {}).get("rewind")   # 예비 호는 캐러셀만 올린다
            reel_on = ig_cfg.get("reel", True) and not rewind and _reel_wanted(ig_cfg, date)
            if reel_on and not _reel_due(date):
                pass   # 릴스 저녁 게시 날 — 아직 올릴 시각(+70분)이 안 됐다
            elif reel_on and not (log.get("reel") or {}).get("id"):
                if log.get("reel_emailed"):
                    out.append(("reel_manual", "릴스 자동 게시가 안 돼 영상·캡션을 이 메일함으로 보냈습니다 — 휴대폰에서 올려 주세요."))
                elif not (ROOT / "instagram" / date / "reel_ai.mp4").exists() and _ai_reel_weekday(ig_cfg, date):
                    out.append(("reel", "평일인데 AI 영상 릴스가 만들어지지 않았습니다 — 07:45 릴스 작업이 멈췄거나(사용량·크레딧 부족) 검수에서 떨어졌어요."))
                else:
                    out.append(("reel", "인스타 릴스가 게시되지 않았습니다."))
        if _threads_due(date) and not rewind_day and not (AUTOMATION / "threads_posted" / f"{date}.json").exists():
            out.append(("threads", "스레드 게시물이 올라가지 않았습니다 — 12:30 게시·13:40 예비가 모두 빠졌거나 오늘 호를 못 찾았어요."))
        if check_web and not _site_ok(f"{cfg['site_url']}/{date}.html"):
            out.append(("web", "웹 아카이브에 오늘 호 페이지가 열리지 않습니다 — GitHub Pages 배포가 늦거나 실패했어요."))

    out += reel_slots(date, cfg)

    if retro_missing(date):
        y = (d - dt.timedelta(days=1)).isoformat()
        out.append(("retro", f"어제({y}) 편집 회고가 main 에 없습니다 — 22:00 회고 루틴이 돌지 않았거나 늦었어요. "
                             "오늘 제작은 어제 반성 없이 진행됩니다. 회고 세션 상태를 확인해 주세요."))
    if weekly_missing(date):
        y = (d - dt.timedelta(days=1)).isoformat()
        out.append(("weekly", f"어제({y}) 주간 회고·개선이 main 에 없습니다 — 일요일 21:00 주간 루틴이 돌지 않았거나 늦었어요. "
                              "발행에는 영향이 없어요. 이번 주에 고칠 것이 밀리니 'EDIT H 주간' 작업 상태를 확인해 주세요."))

    # 성과표 첫 줄의 수집 시각('2026-09-25T21:31+09:00 수집')으로 본다(체크아웃은 파일 시각을 새로 쓴다)
    summary = AUTOMATION / "metrics" / "summary.md"
    m = re.search(r"(\d{4}-\d{2}-\d{2}T\d{2}:\d{2}[+-]\d{2}:\d{2}) 수집", summary.read_text(encoding="utf-8")[:300]) \
        if summary.exists() else None
    if m:
        age = (now_kst() - dt.datetime.fromisoformat(m.group(1))).total_seconds() / 3600
        if age > 36:
            out.append(("metrics", f"성과 수집이 {int(age)}시간째 멈춰 있습니다 — 회고·제작이 오래된 숫자로 판단하고 있어요."))

    token = _json(AUTOMATION / "ig_posted" / "_token.json") or {}
    if token.get("refreshed"):
        days = (d - parse_date(token["refreshed"])).days
        if days > 14:
            out.append(("token", f"인스타 토큰이 {days}일째 연장되지 않았습니다(7일마다 자동 연장) — 60일이 지나면 게시가 멈춰요. "
                                 "GH_ADMIN_TOKEN·IG_APP_SECRET 이 그대로인지 확인해 주세요."))
    return out


def watch(date, dry=False):
    cfg = load_config()
    found = problems(date, cfg)
    prev = _json(ALERTS_DIR / f"{(parse_date(date) - dt.timedelta(days=1)).isoformat()}.json") or {}
    found += [(k, t) for k, t in rerun_failures() if k not in prev.get("sent", [])]   # 날짜를 넘겨도 한 번만
    if any(k == "issue" for k, _ in found) and not cfg.get("reserve_issue", True):
        # 2026-12-20~ 예비 호 꺼짐(운영자 '그럴때는 그냥 보내지마') — 지난 이야기로 메우지 않는다. 12/23~ 대신 API 크레딧으로 새 호를 만든다(api_rescue)
        tail = api_rescue(date, dry=dry) or " 예비 호는 꺼 두어(12/20~) 오늘은 메일·인스타가 나가지 않았어요."
        found = [(k, t + (tail if k == "issue" else "")) for k, t in found]
    elif any(k == "issue" for k, _ in found) and rewind_rescue(date, dry=dry):
        found = [(k, t + (" 오늘 예비 호 실행이 하나도 돌지 않아(GitHub 예약 빠짐) 발행 점검이 예비 호를 대신 불렀어요"
                          " — 몇 분 뒤 '예비 호로 대신 발행' 메일이 따로 갑니다." if k == "issue" else "")) for k, t in found]
    running = busy()
    skip = {k for k, name in (("send", "Send EDIT H newsletter"), ("carousel", "Post EDIT H to Instagram"),
                              ("reel", "Post EDIT H to Instagram"), ("reel_manual", "Post EDIT H to Instagram"))
            if name in running}
    if "Post EDIT H to Threads" in running:
        skip.add("threads")
    if skip:
        print(f"  아직 진행 중인 실행이 있어 다음 점검으로 미룸: {', '.join(sorted(skip))}")
        found = [(k, t) for k, t in found if k not in skip]
    if not found:
        print(f"{date}: 이상 없음")
        return 0
    rec_path = ALERTS_DIR / f"{date}.json"
    rec = _json(rec_path) or {"date": date, "sent": []}
    new = [(k, t) for k, t in found if k not in rec["sent"]]
    for k, t in found:
        print(f"  {'(이미 알림)' if k in rec['sent'] else '•'} {t}")
    if not new:
        return 0
    body = "\n".join(f"• {t}" for _, t in new)
    body += (f"\n\n발행 흐름 확인: {now_kst():%m/%d %H:%M} (KST)"
             f"\n실행 기록: https://github.com/{os.environ.get('GITHUB_REPOSITORY', 'vetnam555-del/edit-h-archive')}/actions")
    head = f"{date[5:].replace('-', '/')} {HEADLINE.get(new[0][0].split(':')[0], new[0][0])}"
    if send_mail(f"{SUBJECT} · {head}" + (f" 외 {len(new) - 1}건" if len(new) > 1 else ""), body, dry) and not dry:
        rec["sent"] += [k for k, _ in new]
        ALERTS_DIR.mkdir(parents=True, exist_ok=True)
        rec_path.write_text(json.dumps(rec, ensure_ascii=False) + "\n", encoding="utf-8")
    return 0


POSTED = AUTOMATION / "ig_posted"


def _reel_title(key):
    """릴스 제목 — 워크플로는 automation 만 내려받아 spec.json 이 없으니, 그때는 git 에서 그 파일만 읽는다."""
    import reels
    t = reels.topic_of(key)["title"]
    if not t:
        r = subprocess.run(["git", "-C", str(ROOT), "show", f"HEAD:instagram/{key}/spec.json"], capture_output=True, text=True)
        try:
            t = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", json.loads(r.stdout).get("title") or "")).strip()
        except ValueError:
            t = ""
    return t


def mail_reel(key, title="", dry=False, now=None):
    """올라간 릴스의 링크를 운영자 메일로 — 운영자 2026-12-28 '우주복 릴스 올라가면 링크 보내줘'·'내일 릴스도 올라가면 링크 보내줘'.
    config.json reels.link_mail_until 까지만(빈 값이면 계속, 없으면 안 보냄)."""
    until = (load_config().get("reels") or {}).get("link_mail_until")
    if until is None or (until and (now or now_kst()).date().isoformat() > until):
        print("릴스 링크 메일은 쉼(config.json reels.link_mail_until)")
        return True
    r = json.loads((POSTED / f"{key}.json").read_text(encoding="utf-8")).get("news_reel") or {}
    title = title or _reel_title(key) or key
    link = r.get("permalink") or "링크를 아직 못 받았어요. 프로필에서 볼 수 있어요: https://www.instagram.com/edit.h.kr/reels/"
    return send_mail(f"릴스 올라갔어요 · {title}",
                     f"{title}\n{link}\n\n{dt.datetime.fromisoformat(r['at']):%m/%d %H:%M}에 올라갔어요. 소리까지 잘 나오는지 앱에서 한 번만 봐 주세요.", dry)


def reel_link(dry=False, now=None):
    """세션이나 사람이 부른 게시가 끝났을 때(alerts.yml) — 그 실행(RUN_STARTED)이 시작된 뒤에 올라간 릴스만 보낸다. 카드 게시 뒤에는 조용히 끝난다.
    사슬이 부른 게시는 봇이 시작한 실행이라 끝나도 alerts.yml 이 돌지 않는다(12/28 확인 — 봇 실행 3번 모두) → reels.chain 이 직접 mail_reel 을 부른다."""
    began = dt.datetime.fromisoformat(os.environ["RUN_STARTED"].replace("Z", "+00:00")) - dt.timedelta(minutes=1)
    ok = True
    for f in sorted(POSTED.glob("20*-news*.json")):
        r = json.loads(f.read_text(encoding="utf-8")).get("news_reel") or {}
        if r.get("id") and r.get("at") and dt.datetime.fromisoformat(r["at"]) >= began:
            ok = mail_reel(f.stem, dry=dry, now=now) and ok
    return 0 if ok else 1


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["failed", "watch", "test", "rewind", "codex", "api", "api-failed", "reel-link"])
    ap.add_argument("--date", default="", help="watch: 확인할 날짜(비우면 오늘 KST)")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    if args.mode == "failed":
        return failed()
    if args.mode == "reel-link":
        return reel_link(args.dry_run)
    if args.mode == "rewind":   # rewind.yml — 제작 루틴이 멈춰 예비 호로 대신 발행한 날
        date = args.date or now_kst().date().isoformat()
        send_mail(f"{SUBJECT} · {date[5:].replace('-', '/')} 예비 호로 대신 발행",
                  "07:05 제작 루틴이 08:05 까지 오늘 호를 올리지 못해, 예비 호('놓쳤다면, 다시 볼 만한 5가지' — 지난 호 이야기를 다시 엮은 호)로\n"
                  "대신 발행했어요. 메일 발송과 인스타 게시도 이어서 돌렸습니다.\n\n"
                  "원인은 대개 Claude 사용량 한도나 루틴 오류예요. 08:50 점검 루틴이 원인을 확인해 알려드려요.\n"
                  f"실행 기록: https://github.com/{os.environ.get('GITHUB_REPOSITORY', 'vetnam555-del/edit-h-archive')}/actions",
                  args.dry_run)
        return 0
    if args.mode == "codex":   # codex-fallback.yml — Claude 제작 루틴이 시작하지 않아 Codex 가 대신 만든 날
        date = args.date or now_kst().date().isoformat()
        send_mail(f"{SUBJECT} · {date[5:].replace('-', '/')} Codex 가 대신 제작",
                  "07:25 까지 Claude 제작 루틴이 시작하지 않아(대개 사용량 한도), ChatGPT Codex 가 오늘 호를 대신 만들어 올렸어요.\n"
                  "메일 발송·인스타 캐러셀·저녁 일정도 이어서 돌렸습니다. 지난 호 다시 보기(예비 호)가 아니라 오늘 새 소식이에요.\n\n"
                  f"뉴스레터: https://vetnam555-del.github.io/edit-h-archive/{date}.html\n"
                  f"실행 기록(Codex 보고서 포함): https://github.com/{os.environ.get('GITHUB_REPOSITORY', 'vetnam555-del/edit-h-archive')}/actions",
                  args.dry_run)
        return 0
    if args.mode in ("api", "api-failed"):   # claude-api-produce.yml — Claude 제작 루틴이 멈춘 아침, API 크레딧으로 대신 만든 날
        date = args.date or now_kst().date().isoformat()
        repo = os.environ.get("GITHUB_REPOSITORY", "vetnam555-del/edit-h-archive")
        cost = ""
        log = AUTOMATION / "api_usage" / f"{date[:7]}.jsonl"
        rows = [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines() if x.strip()] if log.exists() else []
        mine = [r for r in rows if r.get("date") == date and r.get("task") == "produce"]
        if mine:
            cost = f"이번에 쓴 크레딧: 약 {mine[-1].get('cost_usd', 0):.2f}달러\n"
        if args.mode == "api":
            send_mail(f"{SUBJECT} · {date[5:].replace('-', '/')} API 크레딧으로 대신 발행",
                      "Claude 제작 루틴이 멈춰(대개 사용량 한도), GitHub 에서 API 크레딧으로 오늘 호를 대신 만들어 올렸어요.\n"
                      "메일 발송과 인스타 카드도 이어서 돌렸습니다. 지난 이야기가 아니라 오늘 새 소식이에요. 사진은 미리 만들어 둔 장면에서 골랐어요.\n\n"
                      f"{cost}뉴스레터: https://vetnam555-del.github.io/edit-h-archive/{date}.html\n실행 기록: https://github.com/{repo}/actions",
                      args.dry_run)
        else:
            send_mail(f"{SUBJECT} · {date[5:].replace('-', '/')} 대신 만들기도 실패",
                      "Claude 제작 루틴이 멈춰 API 크레딧으로 대신 만들려 했지만 끝내지 못했어요. 오늘은 메일과 인스타 카드가 나가지 않아요.\n"
                      "늦게라도 내려면 Actions → 'EDIT H API production' → Run workflow 에서 dry_run 을 끄고 force 를 켜세요(크레딧이 한 번 더 들어요).\n\n"
                      f"{cost}실행 기록: https://github.com/{repo}/actions",
                      args.dry_run)
        return 0
    if args.mode == "test":
        send_mail(f"{SUBJECT} · 시험 메일",
                  "EDIT H 운영 알림이 이 메일함으로 옵니다.\n"
                  "발송·게시·집계가 실패하면 곧바로, 오늘 호·발송·게시가 빠지면 08:40(KST) 감시에서 알려드려요.", args.dry_run)
        return 0
    return watch(args.date or watch_date(), args.dry_run)


if __name__ == "__main__":
    sys.exit(main())
