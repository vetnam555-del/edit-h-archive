#!/usr/bin/env python3
"""오늘 이 루틴을 하는 날인가 — config.routines.daily_until 스위치(2026-12-23 운영자 '네 가지 모두 진행').

토큰이 떨어져 발행이 빠지지 않게 매일 하는 일은 제작·점검만 남겼다. 회고(retro)·개선(improve)은 일요일 주간 루틴이 한 번에 하고,
저녁 카드(evening)는 쉰다. 예약이 다시 켜져 세션이 떠도 다른 문서를 읽기 전에 이 한 줄로 끝나게 한다.

  python3 automation/routine_on.py retro|improve|evening [--date YYYY-MM-DD]   # 0 = 오늘 한다 · 3 = 쉰다(바로 끝낸다)
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import load_config, now_kst  # noqa: E402

WHERE = {"retro": "편집 회고는 일요일 21:00 주간 루틴이 한 주치를 한 번에 쓴다",
         "improve": "개선은 일요일 21:00 주간 루틴이 한 번에 한다",
         "evening": "저녁 카드 게시는 쉰다(아침 카드·메일·릴스는 그대로)"}


def paused(name, date, cfg=None):
    """그 날짜에 이 루틴을 쉬는가 — daily_until 에 이름이 있고 날짜가 그 뒤면 True."""
    cfg = cfg if cfg is not None else load_config()
    until = ((cfg.get("routines") or {}).get("daily_until") or {}).get(name)
    return bool(until) and str(date) > str(until)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("name", choices=sorted(WHERE))
    ap.add_argument("--date", default="")
    a = ap.parse_args(argv)
    date = a.date or now_kst().date().isoformat()
    if paused(a.name, date):
        print(f"■ {date} {a.name}: 쉼 — {WHERE[a.name]}. 다른 문서를 읽지 말고 이 한 줄로 보고하고 끝낸다(운영자 12/23).")
        return 3
    print(f"{date} {a.name}: 오늘 한다")
    return 0


if __name__ == "__main__":
    sys.exit(main())
