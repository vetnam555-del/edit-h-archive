#!/usr/bin/env python3
"""저녁 18:30 4주 시험(2026-12-13 ~ 2027-01-10) — 날짜별 유형과 성과 기록.

운영자 12/12: 뮤즈 안(댓글 리드마그넷 · 릴스 · 저장형 리스트)을 '화목일이 아니라 매일매일 테스트, 매일 개선',
위클리(WEEKLY EDIT)는 금요일 저녁 vs 일요일 저녁을 두 번씩, 기간은 '4주로 하자'.

  python3 automation/evening_test_log.py --type-of 2026-12-13   # 그날 유형(comment|reel|list|weekly|-)
  python3 automation/evening_test_log.py --plan                 # 4주 일정 전체
  python3 automation/evening_test_log.py                         # 성과 기록(IG_ACCESS_TOKEN 필요) → metrics/evening_test.csv·.md

기록은 숫자만(공개 저장소). collect-metrics.yml 이 매일 collect_metrics.py 다음에 돌린다. 실패해도 다른 수집을 막지 않는다.
"""
import argparse
import csv
import datetime as dt
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, load_config  # noqa: E402
from routine_on import paused as routine_paused  # noqa: E402

START, END = dt.date(2026, 12, 13), dt.date(2027, 1, 10)
ROTATION = ("comment", "reel", "list")   # 댓글 리드마그넷 → 릴스 → 저장형 리스트, 위클리 날은 건너뛰고 이어 간다
WEEKLY_DAYS = {dt.date(2026, 12, 18), dt.date(2026, 12, 27), dt.date(2027, 1, 3), dt.date(2027, 1, 8)}   # 금·일·일·금 18:30 — 금·일 두 번씩(1/1 신정 금요일은 피함, 그 주는 일요일 1/3)
WD = "월화수목금토일"
CSV = AUTOMATION / "metrics" / "evening_test.csv"
MD = AUTOMATION / "metrics" / "evening_test.md"
COLS = ["date", "weekday", "type", "planned", "key", "posted_at", "likes", "comments", "saved", "shares", "reach", "profile_visits", "follows"]


def plan():
    out, i, d = {}, 0, START
    while d <= END:
        if d in WEEKLY_DAYS:
            out[d] = "weekly"
        else:
            out[d] = ROTATION[i % 3]
            i += 1
        d += dt.timedelta(days=1)
    return out


def type_of(day):
    if routine_paused("evening", day.isoformat()):   # 2026-12-23 운영자 '네 가지 모두 진행' — 저녁 카드를 쉰다
        return "-"
    return plan().get(day, "-")


def _key(day, kind):
    return f"{day.isoformat()}-recap" if kind == "weekly" else f"{day.isoformat()}-evening"


def _media(day, kind):
    """(media_id, posted_at, own_comments) — 저녁 캐러셀, 릴스 날은 릴스, 위클리 날은 WEEKLY EDIT 캐러셀."""
    f = AUTOMATION / "ig_posted" / f"{_key(day, kind)}.json"
    if not f.exists():
        return None
    log = json.loads(f.read_text(encoding="utf-8"))
    reel = log.get("reel") or log.get("news_reel")   # 실제 화면 릴스는 뉴스 클립 경로(news_reel)로 올라갈 수 있다(Codex 리뷰)
    m = (reel if kind == "reel" and reel else log.get("carousel")) or {}
    if not m.get("id"):
        return None
    return m["id"], str(m.get("at") or "")[11:16], 1 if m.get("first_comment") else 0


def collect():
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        print("  저녁 시험 기록: IG_ACCESS_TOKEN 이 없어 건너뜀")
        return []
    from post_instagram import Graph
    g = Graph(token, load_config().get("instagram") or {})
    rows, today = [], dt.date.today()
    for day, kind in plan().items():
        if day > today:
            break
        actual = kind
        src = AUTOMATION / "evening" / f"{day.isoformat()}.json"
        if kind != "weekly" and src.exists():   # 대체한 날(릴스 → 리스트)은 원고의 실제 유형으로 센다(Codex 리뷰)
            actual = json.loads(src.read_text(encoding="utf-8")).get("test_type") or kind
        row = {"date": day.isoformat(), "weekday": WD[day.weekday()], "type": actual, "planned": kind, "key": _key(day, kind)}
        got = _media(day, actual)
        if got:
            mid, at, own = got
            row["posted_at"] = at
            try:
                m = g.call("GET", mid, fields="like_count,comments_count")
                row["likes"] = m.get("like_count")
                row["comments"] = max((m.get("comments_count") or 0) - own, 0)
            except Exception as e:  # noqa: BLE001
                print(f"  {day} 기본 지표 실패: {type(e).__name__}")
            for metric in ("saved", "shares", "reach", "profile_visits", "follows"):   # 하나가 막혀도 나머지는 남게 따로 부른다
                try:
                    data = g.call("GET", f"{mid}/insights", metric=metric).get("data") or []
                    if data:
                        v = data[0].get("total_value", {}).get("value", (data[0].get("values") or [{}])[0].get("value"))
                        row[metric] = v
                except Exception:  # noqa: BLE001 — 릴스엔 profile_visits 가 없을 수 있다
                    pass
        rows.append(row)
    return rows


def merge_old(rows):
    """이번 수집에서 못 가져온 지표는 지난 기록 값을 둔다 — 한 번의 API 장애로 쌓인 숫자가 지워지지 않게(Codex 리뷰)."""
    if not CSV.exists():
        return rows
    with CSV.open(encoding="utf-8") as f:
        old = {r["key"]: r for r in csv.DictReader(f)}
    for r in rows:
        prev = old.get(r["key"]) or {}
        for c in COLS[COLS.index("posted_at"):]:
            if r.get(c) in (None, "") and prev.get(c) not in (None, ""):
                r[c] = prev[c]
    return rows


def write(rows):
    rows = merge_old(rows)
    CSV.parent.mkdir(parents=True, exist_ok=True)
    with CSV.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, "") for k in COLS})
    by = {}
    for r in rows:
        if r.get("posted_at"):
            by.setdefault(r["type"] if r["type"] != "weekly" else f"weekly({r['weekday']})", []).append(r)
    lines = ["# 저녁 18:30 4주 시험 — 유형별·위클리 요일별 평균", "", f"기간 {START} ~ {END}. 행 = 올린 게시물 수, 값 = 평균.", "",
             "| 유형 | 게시 | 좋아요 | 댓글 | 저장 | 공유 | 도달 | 프로필 방문 | 팔로우 |", "|---|---|---|---|---|---|---|---|---|"]
    for k, rs in sorted(by.items()):
        def avg(c):
            vals = [float(r[c]) for r in rs if str(r.get(c, "")).strip() not in ("", "None")]
            return f"{sum(vals) / len(vals):.1f}" if vals else "-"
        lines.append(f"| {k} | {len(rs)} | " + " | ".join(avg(c) for c in COLS[COLS.index("likes"):]) + " |")
    MD.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"  저녁 시험 기록: {len(rows)}일, 게시 {sum(len(v) for v in by.values())}건")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--type-of")
    ap.add_argument("--plan", action="store_true")
    a = ap.parse_args(argv)
    if a.type_of:
        print(type_of(dt.date.fromisoformat(a.type_of)))
        return 0
    if a.plan:
        for d, k in plan().items():
            print(d, WD[d.weekday()], k)
        return 0
    rows = collect()
    if rows:
        write(rows)
    return 0


if __name__ == "__main__":
    sys.exit(main())
