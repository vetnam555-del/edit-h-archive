#!/usr/bin/env python3
"""Claude 가 멈춘 날 ChatGPT Codex 가 GitHub Actions 에서 이어서 한다(.github/workflows/codex-fallback.yml, 2026-10-25 운영자 결정).

Claude 는 사용량이 바닥나는 순간을 미리 알 수 없다. 그래서 '시작했다는 표시(claim)'로 판단한다:
  · 07:05 제작 루틴(Claude)은 시작하자마자 `python3 automation/codex_fallback.py claim claude` 로 표시를 남긴다(RUNBOOK 0단계).
    표시는 main 이 아닌 가지 `run-claim/{날짜}-claude` 라 워크플로를 깨우지 않는다.
  · 07:25 까지 Claude 표시도 오늘 호도 없으면 Codex 가 `run-claim/{날짜}-codex` 를 남기고 제작한다. 늦게 깨어난 Claude 는
    Codex 표시를 보고 손을 뗀다. 예비 호(rewind.yml, 08:05)는 Codex 표시가 있으면 08:45 까지 Codex 를 기다린다.
  · 22:00 편집 회고가 다음 날 새벽까지 없으면(커밋 'Editor retrospective {날짜}') Codex 가 learnings.md 회고를 쓴다.
OPENAI_API_KEY 시크릿이 없으면 아무것도 하지 않는다(키를 넣어야 켜진다 — API 사용료는 Codex 가 일한 날만 든다).

2026-12-23~ Claude API 크레딧 대체 제작(.github/workflows/claude-api-produce.yml, 운영자 '네 가지 모두 진행')도 같은 표시로 판단한다:
  · 07:18 까지 Claude 표시도 오늘 호도 없으면 바로, 표시는 있는데 08:05 까지 호가 없으면(만들다 멈춤 — 11/13) 그때 `run-claim/{날짜}-api` 를 남기고 제작.
  · 09:30 뒤에는 시작하지 않는다. 시각·시작 날짜·한 번에 쓸 금액은 config.json 의 `api_fallback`. Codex(07:25)는 api 표시를 보면 물러난다.

  python3 automation/codex_fallback.py claim claude            # 제작 루틴: 시작 표시(실패해도 제작은 계속)
  python3 automation/codex_fallback.py claims                  # 오늘 누가 표시했나
  python3 automation/codex_fallback.py wait-produce            # 워크플로: 07:25 까지 기다려 Codex 제작이 필요한지(go=true/false)
  python3 automation/codex_fallback.py wait-api                # 워크플로: API 크레딧 대체 제작이 필요한지 기다려 본다(go=, date=)
  python3 automation/codex_fallback.py unpack --file issue.tar.gz   # 워크플로: 만든 작업이 넘긴 묶음에서 제작 산출물만 푼다
  python3 automation/codex_fallback.py wait-codex              # rewind.yml: Codex 가 제작 중이면 오늘 호가 오거나 08:45 까지 기다림
  python3 automation/codex_fallback.py need-retro              # 워크플로: 회고가 빠졌나(need=true/false, date=)
  python3 automation/codex_fallback.py restore --allow content/2026-10-26.json ...   # Codex 가 건드린 허용 밖 파일을 되돌림
  python3 automation/codex_fallback.py prune                   # 사흘 지난 표시 가지 지우기
"""
import argparse
import datetime as dt
import fnmatch
import os
import re
import subprocess
import sys
import tarfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import ROOT, load_config, now_kst, parse_date, weekday_ko  # noqa: E402
from routine_on import paused as routine_paused  # noqa: E402

PREFIX = "run-claim/"
START = (7, 25)          # 이때까지 Claude 표시가 없으면 Codex 가 제작한다(제작 루틴 07:05 시작 — 2026-11-14~ 발송 08:00)
LATEST = (7, 55)         # 이보다 늦게 깨어난 예약 실행은 제작하지 않는다 — 08:05 예비 호에 맡긴다
CODEX_WAIT_UNTIL = (8, 45)   # 예비 호가 Codex 제작을 기다리는 한도
REWIND_DEADLINE = "08:05"    # 안내 문구용 — build_rewind.DEADLINE 과 같아야 한다(selftest 가 본다)
RETRO_AFTER = (23, 30)   # 그날 22:00 회고를 이때까지 기다린 뒤에야 Codex 가 쓴다
POLL = 60
# 제작 산출물(RUNBOOK 5단계 git add 와 같은 경로) — 이 밖의 변경은 되돌린다
PRODUCE_PATHS = ["{d}.html", "content/{d}.json", "instagram/{d}/*", "manifest.json", "index.html", "feed.xml", "sitemap.xml",
                 "assets/photos/*", "automation/headlines/*", "automation/market/*", "quiz/{d}.html",
                 "content/weekly/{d}.json", "instagram/{d}-weekly/*",
                 "automation/trends/{d}.json", "automation/candidates/{d}.json"]   # 금요일 주간 특집(RUNBOOK 4-1, Codex 리뷰)


def _git(*args, check=False):
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=check)


def publish_day(date):
    cfg = load_config()
    if weekday_ko(parse_date(date)) not in cfg["publish_days"]:
        return False
    if cfg.get("skip_kr_public_holidays"):   # check_today.py 와 같은 기준
        import check_today
        return date not in check_today.holidays()[0]
    return True


def parse_claims(ls_remote, date):
    """git ls-remote 출력에서 그날 표시한 쪽들 {'claude', 'codex'}."""
    who = set()
    for line in ls_remote.splitlines():
        ref = line.split("\t")[-1].strip()
        name = ref.removeprefix("refs/heads/")
        if name.startswith(f"{PREFIX}{date}-"):
            who.add(name[len(f"{PREFIX}{date}-"):])
    return who


def claims(date, remote="origin"):
    r = _git("ls-remote", "--heads", remote, f"{PREFIX}*")
    return parse_claims(r.stdout, date) if r.returncode == 0 else set()


def claim(who, date, remote="origin"):
    """그날 표시 가지를 main 이 가리키는 커밋으로 만든다(새 커밋 없음, main 은 그대로)."""
    _git("fetch", "-q", remote, "main")
    r = _git("push", "-q", remote, f"refs/remotes/{remote}/main:refs/heads/{PREFIX}{date}-{who}")
    return r.returncode == 0, (r.stderr or r.stdout).strip()


def published(date, remote="origin"):
    _git("fetch", "-q", remote, "main")
    return _git("cat-file", "-e", f"{remote}/main:{date}.html").returncode == 0


def produce_decision(date, now, has_issue, who, key_set):
    """(Codex 가 제작할까, 이유) — 시각 판단은 wait 가 끝난 뒤(START 이후) 한 번."""
    if not key_set:
        return False, "OPENAI_API_KEY 시크릿이 없어 꺼져 있음"
    if not publish_day(date):
        return False, "발행일이 아님"
    if has_issue:
        return False, "오늘 호가 이미 main 에 있음"
    if "claude" in who:
        return False, "Claude 제작 루틴이 시작했음(표시 있음)"
    if "codex" in who:
        return False, "Codex 가 이미 맡았음"
    if "api" in who:
        return False, "Claude API 크레딧 제작이 이미 맡았음"
    if (now.hour, now.minute) >= LATEST:
        return False, f"{LATEST[0]:02d}:{LATEST[1]:02d} 이후 — 예비 호({REWIND_DEADLINE})에 맡김"
    if (now.hour, now.minute) < START:
        return False, f"아직 {START[0]:02d}:{START[1]:02d} 전"
    return True, f"{START[0]:02d}:{START[1]:02d} 까지 Claude 표시도 오늘 호도 없음"


def wait_produce(date, key_set):
    now = now_kst()
    target = now.replace(hour=START[0], minute=START[1], second=0, microsecond=0)
    if target - now > dt.timedelta(minutes=330):
        return False, "아직 너무 이른 시각 — 뒤 예약 실행에 맡김"
    while True:
        if not key_set:
            return produce_decision(date, now_kst(), False, set(), key_set)
        if published(date):
            return False, "오늘 호가 main 에 있음"
        if "claude" in claims(date):
            return False, "Claude 제작 루틴이 시작했음(표시 있음)"
        left = (target - now_kst()).total_seconds()
        if left <= 0:
            return produce_decision(date, now_kst(), published(date), claims(date), key_set)
        time.sleep(min(POLL, left))


# ── Claude API 크레딧 대체 제작(2026-12-23~) ──────────────────────────────────────────────
API_DEFAULT = {"from": "2026-12-25", "start": "07:18", "takeover": "08:05", "latest": "09:30", "max_usd_per_run": 10}


def api_settings(cfg=None):
    return {**API_DEFAULT, **((cfg if cfg is not None else load_config()).get("api_fallback") or {})}


def _hm(text):
    h, m = str(text).split(":")
    return int(h), int(m)


def api_decision(date, now, has_issue, who, ready, st=None, force=False):
    """(API 크레딧으로 대신 만들까, 이유). force = 사람이 늦게라도 내 달라고 부른 실행(시각·시작 날짜 제한 없음)."""
    st = st or api_settings()
    t = (now.hour, now.minute)
    if not ready:
        return False, "API 로그인(ANTHROPIC_API_KEY 또는 페더레이션 변수)이 없어 꺼져 있음"
    if not st.get("enabled", True):
        return False, "config.api_fallback.enabled 가 꺼져 있음"
    if has_issue:
        return False, "오늘 호가 이미 main 에 있음"
    if force:
        return True, "사람이 부른 실행(시각·표시 제한 없음)"
    if "api" in who:
        return False, "API 크레딧 제작이 이미 맡았음(하루 한 번 — 다시 하려면 force)"
    if "codex" in who:
        return False, "Codex 가 이미 맡았음"
    if date < st["from"]:
        return False, f"{st['from']} 부터 켜진다"
    if not publish_day(date):
        return False, "발행일이 아님"
    if t >= _hm(st["latest"]):
        return False, f"{st['latest']} 이후 — 오늘은 쉰다"
    if t < _hm(st["start"]):
        return False, f"아직 {st['start']} 전"
    if "claude" in who:
        if t < _hm(st["takeover"]):
            return False, f"Claude 제작 루틴이 시작했음 — {st['takeover']} 까지 기다림"
        return True, f"Claude 가 시작했지만 {st['takeover']} 까지 오늘 호가 없음(만들다 멈춤)"
    return True, f"{st['start']} 까지 Claude 표시도 오늘 호도 없음"


def wait_api(date, ready, force=False, sleep=time.sleep):
    """기다렸다 판단 — 시작 시각까지, Claude 표시가 있으면 넘겨받을 시각까지. 오늘 호가 올라오면 바로 끝."""
    st = api_settings()
    start = now_kst().replace(hour=_hm(st["start"])[0], minute=_hm(st["start"])[1], second=0, microsecond=0)
    if not force and start - now_kst() > dt.timedelta(minutes=330):
        return False, "아직 너무 이른 시각 — 뒤 예약 실행에 맡김"
    while True:
        who = claims(date) if ready else set()
        ok, why = api_decision(date, now_kst(), published(date) if ready else False, who, ready, st, force)
        waiting = why.startswith("아직 ") or why.endswith("까지 기다림")
        if ok or not waiting:
            return ok, why
        sleep(POLL)


def fixture(date):
    """모델 없이 이 길을 끝까지 시험할 때 쓰는 가짜 원고 — 견본(examples/format3_sample.json)에 날짜와 선반 사진만 넣는다(dry_run 에서만)."""
    import json
    import photo_shelf
    raw = json.loads((ROOT / "automation" / "examples" / "format3_sample.json").read_text(encoding="utf-8"))
    raw = {k: v for k, v in raw.items() if not k.startswith("_")}   # 12/24~ 새 문체 규칙에 맞는 견본(옛 format3.json 은 한마디 10개라 막힌다)
    raw["date"] = date
    shots = photo_shelf.pick("광고 플랫폼 커머스 AI 소비", date, 7)
    slots = [raw["cards"]["cover"], *raw["cards"]["issues"], raw["cards"]["deep"]]
    for slot, c in zip(slots, shots):
        slot.update(photo=c["photo"], credit=c["credit"])
        slot.pop("photo_auto", None)
    path = ROOT / "content" / f"{date}.json"
    path.write_text(json.dumps(raw, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return path


def safe_members(tar, patterns):
    """묶음에서 꺼내도 되는 것만 — 보통 파일이고 제작 산출물 경로에 드는 것. (이름 목록, 뺀 이름 목록)."""
    good, bad = [], []
    for m in tar.getmembers():
        name = re.sub(r"^(\./)+", "", m.name)
        if m.isdir():
            continue
        if m.isfile() and not name.startswith("/") and ".." not in name.split("/") and allowed(name, patterns):
            good.append((m, name))
        else:
            bad.append(m.name)
    return good, bad


def unpack(path, date, root=ROOT):
    """만든 작업(모델이 돈 서버)이 넘긴 묶음에서 제작 산출물만 이 저장소에 푼다. 링크·밖 경로·코드 파일은 버린다."""
    pats = [p.format(d=date) for p in PRODUCE_PATHS]
    with tarfile.open(path) as tar:
        good, bad = safe_members(tar, pats)
        for m, name in good:
            f = root / name
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(tar.extractfile(m).read())
    return [n for _, n in good], bad


def wait_codex(date):
    """예비 호가 기다릴까 — Codex 표시가 있고 오늘 호가 아직 없으면 CODEX_WAIT_UNTIL 까지 지켜본다."""
    while claims(date) & {"codex", "api"} and not published(date):
        now = now_kst()
        if (now.hour, now.minute) >= CODEX_WAIT_UNTIL:
            return f"{CODEX_WAIT_UNTIL[0]:02d}:{CODEX_WAIT_UNTIL[1]:02d} 까지 Codex 제작이 끝나지 않음 — 예비 호 판단으로"
        time.sleep(POLL)
    return "대체 제작 없음" if not claims(date) & {"codex", "api"} else "대체 제작이 오늘 호를 올림"


def retro_target(now):
    """회고를 볼 날짜 — 정오 전이면 어제 호, 아니면 오늘 호(RETRO_AFTER 전이면 아직 이르다)."""
    d = now.date() if now.hour >= 12 else now.date() - dt.timedelta(days=1)
    ready = now.hour < 12 or (now.hour, now.minute) >= RETRO_AFTER
    return d.isoformat(), ready


def retro_done(date, log_text):
    return any(line.startswith(f"Editor retrospective {date}") for line in log_text.splitlines())


def need_retro(key_set, now=None):
    now = now or now_kst()
    date, ready = retro_target(now)
    if not key_set:
        return False, date, "OPENAI_API_KEY 시크릿이 없어 꺼져 있음"
    if routine_paused("retro", date):
        return False, date, "매일 회고는 쉰다(2026-12-23~ 일요일 주간 루틴이 한 번에)"
    if not ready:
        return False, date, f"아직 {RETRO_AFTER[0]:02d}:{RETRO_AFTER[1]:02d} 전 — Claude 회고(22:00)를 기다림"
    _git("fetch", "-q", "origin", "main")
    if _git("cat-file", "-e", f"origin/main:content/{date}.json").returncode != 0:
        return False, date, "그날 호가 없음"
    log = _git("log", "origin/main", f"--since={date}T11:00:00Z", "--format=%s").stdout
    if retro_done(date, log):
        return False, date, "회고가 이미 있음"
    return True, date, "그날 회고 커밋이 없음"


def allowed(path, patterns):
    return any(fnmatch.fnmatch(path, p) for p in patterns)


def _changed():
    """바뀐 경로(작업 트리·인덱스 모두, 이름 바꿈은 옛·새 이름 둘 다)."""
    out = []
    for ln in _git("status", "--porcelain", "--untracked-files=all").stdout.splitlines():
        if ln.strip():
            out += [x.strip().strip('"') for x in ln[3:].split(" -> ")]
    return out


def restore(patterns):
    """허용 밖 변경을 HEAD 로 되돌린다 — 작업 트리와 인덱스 모두(스테이징한 변경도, Codex 리뷰). 허용 밖 새 파일은 인덱스에서 빼고 지운다.
    Codex 가 코드·설정을 고쳐 빌드나 커밋을 바꾸지 못하게."""
    bad = [p for p in _changed() if not allowed(p, patterns)]
    for p in bad:
        if _git("cat-file", "-e", f"HEAD:{p}").returncode == 0:
            _git("restore", "--source=HEAD", "--staged", "--worktree", "--", p)
        else:
            _git("rm", "-q", "--cached", "--ignore-unmatch", "--", p)
            (ROOT / p).unlink(missing_ok=True)
    return bad


def prune(today, keep_days=3, remote="origin"):
    r = _git("ls-remote", "--heads", remote, f"{PREFIX}*")
    old = []
    for line in r.stdout.splitlines():
        name = line.split("\t")[-1].removeprefix("refs/heads/")
        try:
            d = dt.date.fromisoformat(name[len(PREFIX):len(PREFIX) + 10])
        except ValueError:
            continue
        if (today - d).days > keep_days:
            old.append(name)
    for name in old:
        _git("push", "-q", remote, "--delete", name)
    return old


def _out(**kv):
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            for k, v in kv.items():
                f.write(f"{k}={v}\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["claim", "claims", "wait-produce", "wait-api", "wait-codex", "need-retro", "restore", "unpack", "fixture", "prune"])
    ap.add_argument("who", nargs="?", choices=["claude", "codex", "api"])
    ap.add_argument("--file", default="", help="unpack: 묶음 파일")
    ap.add_argument("--force", action="store_true", help="wait-api·claim api: 시각 제한 없이(사람이 부른 실행)")
    ap.add_argument("--date", default="")
    ap.add_argument("--allow", nargs="*", default=[], help="restore: 남길 경로(글롭)")
    ap.add_argument("--produce", action="store_true", help="restore: 제작 산출물 경로를 남김")
    ap.add_argument("--again", action="store_true",
                    help="claim claude: 오늘 Claude 표시가 이미 있어도 이어서 제작(먼저 뜬 제작 세션이 멈춘 걸 확인한 구조 세션만)")
    args = ap.parse_args()
    date = args.date or now_kst().date().isoformat()
    key_set = bool(os.environ.get("OPENAI_API_KEY_SET"))
    if args.cmd == "claim":
        if not args.who:
            ap.error("claim 에는 claude·codex·api 중 하나가 필요합니다")
        mine = claims(date)
        other = mine - {args.who}
        if args.who == "claude" and "claude" in mine and not args.again:
            # 2026-12-02 사고 — 06:46 에 손으로 띄운 제작 세션과 07:05 배차 세션이 함께 돌아 힉스필드 4.15 를 두 번 썼다
            print(f"■ 오늘({date}) 다른 Claude 제작 세션이 이미 시작했습니다(표시 {PREFIX}{date}-claude) — 이 세션은 제작하지 말고 그대로 보고하고 끝내세요")
            return 3
        if other & {"codex", "api"} and args.who == "claude":
            print(f"■ {'Codex' if 'codex' in other else 'Claude API 크레딧 작업(GitHub)'} 이(가) 오늘({date}) 제작을 맡았습니다 — 이 세션은 제작하지 말고 그대로 보고하고 끝내세요")
            return 3
        if args.who == "api":   # 기다리는 동안 바뀐 것까지 한 번 더 본다
            go, why = api_decision(date, now_kst(), published(date), mine, True, force=args.force)
            if not go:
                print(f"■ API 크레딧 제작을 하지 않습니다 — {why}")
                return 3
        if args.who == "codex" and ("claude" in other or published(date)):
            # 07:25 판단 뒤 이 작업이 시작되기 전에 Claude 가 늦게 시작했거나 오늘 호가 올라왔다(Codex 리뷰) — 제작하지 않는다
            print(f"■ 오늘({date}) 이미 {'Claude 가 제작을 시작했다' if 'claude' in other else '오늘 호가 올라왔다'} — Codex 는 제작하지 않습니다")
            return 3
        ok, msg = claim(args.who, date)
        print(f"{'✓' if ok else '… 표시 실패(제작은 계속)'} {PREFIX}{date}-{args.who}" + ("" if ok else f" — {msg[:200]}"))
        if ok and args.who == "codex" and "claude" in claims(date):   # 거의 동시에 Claude 도 표시했다 — 물러난다
            _git("push", "-q", "origin", "--delete", f"{PREFIX}{date}-codex")
            print("■ 거의 동시에 Claude 도 시작했다 — Codex 표시를 거두고 제작하지 않습니다")
            return 3
        return 0
    if args.cmd == "claims":
        print(", ".join(sorted(claims(date))) or "없음")
        return 0
    if args.cmd == "wait-produce":
        ok, why = wait_produce(date, key_set)
        print(f"{date}: Codex 제작 {'시작' if ok else '안 함'} — {why}")
        _out(go="true" if ok else "false", date=date)
        return 0
    if args.cmd == "wait-api":
        ok, why = wait_api(date, bool(os.environ.get("API_READY")), args.force)
        print(f"{date}: API 크레딧 제작 {'시작' if ok else '안 함'} — {why}")
        _out(go="true" if ok else "false", date=date, why=why)
        return 0
    if args.cmd == "fixture":
        print(f"시험 원고: {fixture(date).relative_to(ROOT)}")
        return 0
    if args.cmd == "unpack":
        got, bad = unpack(args.file, date)
        print(f"푼 파일 {len(got)}개" + (f" · 버린 것 {len(bad)}개: {', '.join(bad[:8])}" if bad else ""))
        return 0 if f"content/{date}.json" in got else 1
    if args.cmd == "wait-codex":
        print(f"{date}: {wait_codex(date)}")
        return 0
    if args.cmd == "need-retro":
        ok, d, why = need_retro(key_set)
        print(f"{d}: Codex 회고 {'필요' if ok else '불필요'} — {why}")
        _out(need="true" if ok else "false", go="true" if ok else "false", date=d)
        return 0
    if args.cmd == "restore":
        pats = list(args.allow) + ([p.format(d=date) for p in PRODUCE_PATHS] if args.produce else [])
        bad = restore(pats)
        print("되돌린 파일(허용 밖): " + (", ".join(bad) if bad else "없음"))
        return 0
    if args.cmd == "prune":
        print("지운 표시: " + (", ".join(prune(now_kst().date())) or "없음"))
        return 0


if __name__ == "__main__":
    sys.exit(main())
