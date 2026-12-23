#!/usr/bin/env python3
"""인스타 게시 계획 — 이번 실행이 무엇을(캐러셀·릴스·주간 특집) 몇 시에 올릴지 정한다. post-instagram.yml 'Decide what to post'.

릴스 저녁 게시(2026-10-02 성장 검토 — 릴스는 19~21시가 강하다는 자료, 캐러셀과 2분 간격으로 같은 그림을 두 번 올리지 않게):
config.instagram.reel_time_kst(예 "19:30")와 reel_evening_from(시작일)이 있고 오늘이 시작일 이후면
아침 실행(예약·push)은 캐러셀만, 저녁 예약 실행은 reel_time_kst 까지 기다렸다 릴스만 올린다. 아니면 예전처럼 아침에 둘 다.
저녁 예약은 실제로 3~6시간 늦게 돌아서(2026-10-05 실측) 19:30 게시는 저녁 일정 사슬(evening.py)이 수동 실행(workflow_dispatch)으로 하고,
저녁 예약은 예비로 남는다(이미 올렸으면 게시 스크립트가 건너뛴다).
2026-12-19~ 저녁 예약은 올릴 게 남았을 때만 19:30 까지 기다린다(`evening_work`) — 늦게 깨어난 저녁 예약이 몇 시간씩 기다리며
post-instagram 대기 줄(concurrency)을 붙잡아, 그 사이 들어온 18:30 저녁 게시 dispatch 가 다음 실행에 밀려 취소됐다(12/11 — learnings 요청,
12/15·12/16 도 15:48·14:11 에 깬 예약이 19:30 까지 붙잡음). 릴스는 12/11~ 쉬어 대부분 날은 할 일이 없다.

  python3 automation/ig_plan.py <event> "<cron>"     # GITHUB_OUTPUT 에 kind·at·only·skip 을 쓴다(없으면 출력만)
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import load_config, now_kst  # noqa: E402

WEEKLY_CRON = "40 8 * * 5"                       # 금 17:40 KST → 18:00 주간 특집
EVENING_CRONS = ("20 9 * * *", "35 11 * * *")    # 18:20 KST(19:30 까지 대기) · 20:35 KST 예비


def evening_reel(date=None):
    """이 날짜(기본 오늘 KST)의 릴스를 저녁에 올리는가 → 'HH:MM' 또는 None."""
    ig = load_config().get("instagram") or {}
    at, start = ig.get("reel_time_kst"), ig.get("reel_evening_from")
    date = date or now_kst().date().isoformat()
    return at if at and start and date >= start else None


def evening_work(date=None):
    """저녁 예약 실행(only=reel)이 올릴 게 남았나 — post_instagram 의 릴스·만화·'AI 릴스 없는 날 카드 스토리 대신 올리기' 조건 그대로.
    호 폴더가 없거나(발행 안 한 날) 다 올렸으면 [] — 그러면 19:30 까지 기다리지 않고 바로 끝낸다(대기 줄을 비운다)."""
    import json
    import post_instagram as pi
    date = date or now_kst().date().isoformat()
    cfg = load_config().get("instagram") or {}
    folder = pi.INSTAGRAM_DIR / date
    if not (folder / "ig").is_dir() or pi.is_rewind(date):
        return []
    log_file = pi.LOG_DIR / f"{date}.json"
    log = json.loads(log_file.read_text(encoding="utf-8")) if log_file.exists() else {}
    work = []
    if cfg.get("reel", True) and not log.get("reel") and pi.reel_wanted(cfg, date, folder):
        work.append("릴스")
    if cfg.get("comic", True) and any((folder / pi.COMIC_DIR).glob("*.jpg")) and not log.get("comic"):
        work.append("만화")
    if pi.story_reel_only(cfg, date) and not log.get("story") and not log.get("story_ai"):
        work.append("카드 스토리")
    return work


def plan(event, cron, date=None, work=None):
    if cron == WEEKLY_CRON:
        return {"kind": "weekly", "at": "18:00", "only": "", "skip": "false"}
    reel_at = evening_reel(date)
    if cron in EVENING_CRONS:
        if not reel_at:
            return {"kind": "daily", "at": "", "only": "", "skip": "true"}   # 저녁 게시를 안 쓰는 날 — 아침에 둘 다 올렸다
        if not (evening_work(date) if work is None else work):
            return {"kind": "daily", "at": "", "only": "reel", "skip": "true"}   # 올릴 게 없음 — 기다리지 않고 끝(대기 줄 비우기)
        return {"kind": "daily", "at": reel_at, "only": "reel", "skip": "false"}
    only = "carousel" if reel_at and event in ("schedule", "push") else ""   # 수동 실행은 입력값(only)을 따른다
    return {"kind": "daily", "at": "", "only": only, "skip": "false"}


def main():
    event = sys.argv[1] if len(sys.argv) > 1 else "manual"
    cron = sys.argv[2] if len(sys.argv) > 2 else ""
    p = plan(event, cron)
    print(f"게시 계획: {event} {cron or '-'} → " + " ".join(f"{k}={v or '-'}" for k, v in p.items()))
    if os.environ.get("GITHUB_OUTPUT"):
        with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
            f.write("".join(f"{k}={v}\n" for k, v in p.items()))


if __name__ == "__main__":
    main()
