#!/usr/bin/env python3
"""발행 상태 — 메일·카드·스토리·릴스를 따로 본다(2026-12-27 검수 지적).

12/24~12/27 게시 기록에 `story_error: creator` 가 남아 그날 발행이 실패한 것처럼 읽혔다. 실제로는 메일 13통과 카드가 모두 나갔고,
스토리만 자동으로 올리지 않는 날이었다(12/23 '스토리는 내가 올릴게' — 크리에이터 계정은 안 되는 줄 알았다. 12/28 에 되는 것을 확인해 12/29 부터 다시 매일 아침 자동).
그래서 채널마다 상태를 나눠 적는다: 됨 · 늦음 · 직접(사람이 올리는 자리) · 보류(인스타가 AI 표시를 받지 않았거나 사진 출처를 몰라 멈춘 카드) · 실패 · 기록 없음 · 없음(그날 하지 않음).
(12/26 메일은 구글 앱 비밀번호가 취소돼 10:47 에 나갔는데 '성공'으로만 남아 있었다 — 발송 시각보다 20분 넘게 늦으면 '늦음'으로 적는다.)

  python3 automation/day_status.py                      # 최근 7일
  python3 automation/day_status.py --days 14
  python3 automation/day_status.py --date 2026-12-27    # 그날만
종료 코드: 0 = 메일·카드에 실패가 없음(스토리 '직접'은 실패가 아니다) · 1 = 메일이나 카드가 실패·보류이거나 기록이 없음.
성과표(metrics/summary.md)의 '발행 상태' 표도 이 파일이 만든다. 네트워크·토큰 없이 저장소 기록만 읽는다.
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

AUTOMATION = Path(__file__).resolve().parent
sys.path.insert(0, str(AUTOMATION))
from edith.common import ROOT, load_config, now_kst, parse_date  # noqa: E402

DAYS = 7
LATE_MIN = 20   # 발송 시각(config.send_time_kst)에서 이만큼 넘게 지나면 '늦음'
OK, LATE, MANUAL, HELD, FAIL, LOST, NONE = "됨", "늦음", "직접", "보류", "실패", "기록 없음", "없음"
FROM_POST = dt.time(8, 5)   # 08:00 발송·게시 — 그 전에는 오늘 기록이 없는 게 정상이다


def _json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _at(item):
    return str((item or {}).get("at") or "")[11:16]


def _minutes(hhmm):
    try:
        h, m = map(int, str(hhmm).split(":"))
        return h * 60 + m
    except ValueError:
        return 0


def _mail(day, issue, base):
    sent = _json(base / "sent" / f"{day}.json")
    if sent is None:
        return (LOST, "발송 기록이 없음") if issue else (NONE, "")
    if sent.get("failed"):
        return FAIL, f"{sent.get('sent', 0)}명 보냄, {sent['failed']}명 실패"
    at = str(sent.get("sent_at_kst") or "")[11:16]
    return (LATE if _minutes(at) > _minutes(load_config().get("send_time_kst")) + LATE_MIN else OK), f"{sent.get('sent', 0)}명 {at}".strip()


def _card(day, log, issue, base):
    car = log.get("carousel") or {}
    if car.get("id"):   # 표시는 저녁 수집이 게시물에서 다시 읽은 값이 먼저다 — 올릴 때 받아 놓고 남기지 않을 수도 있다(12/03 장 캡션이 그랬다)
        seen = ((((_json(base / "metrics" / "daily" / f"{day}.json") or {}).get("instagram") or {}).get("posts") or {}).get(day) or {}).get("ai_label")
        label = {True: " · AI 표시 있음", False: " · AI 표시 없음"}.get(car.get("ai_label") if seen is None else seen, "")
        return OK, _at(car) + label
    if log.get("carousel_held"):
        return HELD, "사진 출처를 적으면 올라갈 카드" if log["carousel_held"].get("need") == "source" else "인스타가 AI 표시를 받지 않음, 앱에서 올릴 카드"
    return (LOST, "게시 기록이 없음") if issue else (NONE, "")


def _story(day, log, base):
    if (log.get("story") or {}).get("id"):
        return OK, f"{len(log['story'].get('ids') or [1])}장 {_at(log['story'])}".strip()
    if (log.get("story_ai") or {}).get("id"):
        return OK, f"영상 {_at(log['story_ai'])}".strip()
    # 12/24~12/28 의 기록 — 그때는 크리에이터 계정이면 시도하지 않고 운영자가 앱에서 올렸다(12/29~ 매일 아침 자동). 오류가 아니다
    if log.get("story_manual") or log.get("story_error") == "creator":
        seen = ((_json(base / "metrics" / "daily" / f"{day}.json") or {}).get("instagram") or {}).get("stories_today")
        if seen:   # 저녁 성과 수집 때 떠 있던 스토리
            return OK, f"앱에서 {seen}장"
        return MANUAL, "앱에서 올릴 자리" + ("" if seen is None else ", 저녁 수집 때까지 안 올라옴")
    if log.get("story_error"):
        return FAIL, str(log["story_error"])[:60]
    return NONE, ""


def _reels(day, log, base):
    n = bool((log.get("reel") or {}).get("id")) + bool((log.get("reel_ai") or {}).get("id"))
    n += sum(bool(((_json(p) or {}).get("news_reel") or {}).get("id")) for p in (base / "ig_posted").glob(f"{day}-news*.json"))
    return (OK, f"{n}편") if n else (NONE, "")


def status(day, base=None, root=None, now=None):
    """{'mail'|'card'|'story'|'reel': (상태, 설명)} — 그날 호가 없으면 메일·카드는 '없음'."""
    base, root = Path(base or AUTOMATION), Path(root or ROOT)
    now = now or now_kst()
    issue = (root / "content" / f"{day}.json").exists()
    if day == now.date().isoformat() and now.time().replace(tzinfo=None) < FROM_POST:
        issue = False   # 아직 보낼 시각이 안 됐다
    log = _json(base / "ig_posted" / f"{day}.json") or {}
    return {"mail": _mail(day, issue, base), "card": _card(day, log, issue, base), "story": _story(day, log, base), "reel": _reels(day, log, base)}


def broken(st):
    """메일·카드 가운데 실패·보류이거나 기록이 없는 것 — 스토리 '직접'은 들어가지 않는다."""
    return [k for k in ("mail", "card") if st[k][0] in (HELD, FAIL, LOST)]


def table(days, **kw):
    rows = ["| 날짜 | 메일 | 카드 | 스토리 | 릴스 |", "|---|---|---|---|---|"]
    for day in days:
        st = status(day, **kw)
        rows.append(f"| {day} | " + " | ".join(f"{s}" + (f" ({why})" if why else "") for s, why in st.values()) + " |")
    return rows


def summary_lines(days, **kw):
    """성과표 칸 — 최근 7일만."""
    days = sorted(days, reverse=True)[:DAYS]
    if not days:
        return []
    return ["", f"## 발행 상태 (최근 {len(days)}일)", "", *table(days, **kw), "",
            "스토리는 12/29 부터 매일 아침 자동으로 올린다. '직접'은 12/24~12/28 처럼 운영자가 앱에서 올리던 날의 표시다(오류가 아니다)."]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="YYYY-MM-DD — 그날만")
    ap.add_argument("--days", type=int, default=DAYS)
    args = ap.parse_args()
    today = now_kst().date()
    days = [parse_date(args.date).isoformat()] if args.date else [(today - dt.timedelta(days=i)).isoformat() for i in range(args.days)]
    print("\n".join(table(days)))
    bad = {d: b for d in days if (b := broken(status(d)))}
    if bad:
        print("✗ 메일·카드 확인 필요: " + " · ".join(f"{d} {'·'.join({'mail': '메일', 'card': '카드'}[k] for k in b)}" for d, b in bad.items()))
        sys.exit(1)
    print("메일·카드에 실패 없음. 스토리 '직접'은 운영자가 앱에서 올리는 자리(오류 아님).")


if __name__ == "__main__":
    main()
