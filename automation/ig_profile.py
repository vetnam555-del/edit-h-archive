#!/usr/bin/env python3
"""우리 인스타 프로필이 지금 어떻게 보이나 — 이름·소개 글·링크·최근 게시물 순서와 28일 프로필 지표를 읽어
automation/metrics/profile.json 에 남긴다(읽기만 한다. 프로필은 API 로 바꿀 수 없어 운영자가 앱에서 고친다).

  python3 automation/ig_profile.py            저장
  python3 automation/ig_profile.py --print    화면에만

2026-12-23 운영자 '인스타그램 프로필은 어때, 더 개선할 부분은 없어?' — 인스타 공개 페이지는 로그인 벽이라 공식 API 로 본다.
공개 저장소라 누구나 보는 프로필 내용과 합계 숫자만 남긴다.
2026-12-27~ profile.json 은 매일 덮어써서 지난 숫자가 안 남았다 → 날짜별 한 줄을 profile_log.csv 에 쌓고, 1/16 판정에 쓸 두 기간
(소개 글을 바꾼 12/24 앞뒤, funnel.WINDOWS)의 합계를 `windows` 에 함께 적는다. 판정은 `python3 automation/funnel.py --judge`.
"""
import csv
import json
import os
import sys
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

AUTOMATION = Path(__file__).resolve().parent
OUT = AUTOMATION / "metrics" / "profile.json"
KST = timezone(timedelta(hours=9))
# 지원하지 않는 지표는 그 칸만 비운다(인스타가 지표 이름을 자주 바꾼다)
METRICS = ("profile_views", "profile_links_taps", "website_clicks", "views", "reach", "accounts_engaged", "total_interactions")
LOG_FIELDS = ("date", "days", "reach", "profile_views", "website_clicks", "followers")
WINDOW_UNTIL = date(2027, 2, 15)   # 판정(1/16) 한 달 뒤까지만 두 기간을 모은다


def first_line(text):
    return next((x.strip() for x in (text or "").splitlines() if x.strip()), "")[:80]


def collect(g, now=None, days=28, photo=None):
    now = int(now or time.time())
    out = {"collected_at": datetime.fromtimestamp(now, KST).isoformat(timespec="minutes"), "days": days, "metrics": {}, "errors": {}}
    for f in ("name", "biography", "website", "profile_picture_url", "followers_count", "follows_count", "media_count"):
        try:
            v = g.call("GET", "me", fields=f).get(f)
            if f == "profile_picture_url":   # 주소는 며칠 뒤 끊겨서 그림을 남긴다(누구나 보는 프로필 사진)
                out[f] = bool(v)
                if v and photo:
                    photo.write_bytes(urllib.request.urlopen(v, timeout=30).read())
            else:
                out[f] = v
        except Exception as e:  # noqa: BLE001 — 한 칸이 막혀도 나머지는 읽는다
            out["errors"][f] = str(e)[:160]
    for m in METRICS:
        try:
            r = g.call("GET", "me/insights", metric=m, period="day", metric_type="total_value",
                       since=now - days * 86400, until=now)
            out["metrics"][m] = ((r.get("data") or [{}])[0].get("total_value") or {}).get("value")
        except Exception as e:  # noqa: BLE001
            out["errors"][m] = str(e)[:160]
    try:
        media = g.call("GET", "me/media", fields="permalink,timestamp,media_type,media_product_type,caption", limit=24).get("data") or []
        out["recent"] = [{"id": x.get("id"), "at": x.get("timestamp"), "type": x.get("media_product_type") or x.get("media_type"),   # id: 앱에서 직접 올린 카드의 게시 기록을 채울 때 쓴다
                          "permalink": x.get("permalink"), "caption": first_line(x.get("caption"))} for x in media]
    except Exception as e:  # noqa: BLE001
        out["errors"]["recent"] = str(e)[:160]
    return out


def windows(g, spans, now, old=None):
    """판정용 기간 합계 {이름: {from, to, metrics, errors?}} — 이미 끝난 기간을 온전히 읽어 뒀으면(old) 다시 부르지 않는다. 아직 시작 전이면 뺀다."""
    out = {}
    today = datetime.fromtimestamp(now, KST).date()
    for name, (start, end) in spans.items():
        a, b = date.fromisoformat(start), date.fromisoformat(end)
        if a > today:
            continue
        kept = (old or {}).get(name) or {}
        if b < today and kept.get("to") == end and kept.get("done") and not kept.get("errors"):
            out[name] = kept
            continue
        since = int(datetime(a.year, a.month, a.day, tzinfo=KST).timestamp())
        until = min(now, int((datetime(b.year, b.month, b.day, tzinfo=KST) + timedelta(days=1)).timestamp()))
        row = {"from": start, "to": end, "done": b < today, "metrics": {}, "errors": {}}
        for m in ("reach", "profile_views", "website_clicks"):
            try:
                r = g.call("GET", "me/insights", metric=m, period="day", metric_type="total_value", since=since, until=until)
                row["metrics"][m] = ((r.get("data") or [{}])[0].get("total_value") or {}).get("value")
            except Exception as e:  # noqa: BLE001 — 한 칸이 막혀도 나머지는 읽는다
                row["errors"][m] = str(e)[:160]
        try:   # 새 팔로우만(언팔로우는 NON_FOLLOWER 로 따로 온다)
            r = g.call("GET", "me/insights", metric="follows_and_unfollows", period="day", metric_type="total_value", breakdown="follow_type", since=since, until=until)
            parts = (((r.get("data") or [{}])[0].get("total_value") or {}).get("breakdowns") or [{}])[0].get("results") or []
            row["metrics"]["follows"] = next((x.get("value") for x in parts if x.get("dimension_values") == ["FOLLOWER"]), 0 if parts else None)
        except Exception as e:  # noqa: BLE001
            row["errors"]["follows"] = str(e)[:160]
        if not row["errors"]:
            row.pop("errors")
        out[name] = row
    return out


def append_log(snap, path):
    """날짜마다 한 줄 — 같은 날 다시 돌면 그 줄을 바꾼다. 지표가 비면 빈칸."""
    m = snap.get("metrics") or {}
    row = {"date": str(snap.get("collected_at"))[:10], "days": snap.get("days"), "reach": m.get("reach"), "profile_views": m.get("profile_views"),
           "website_clicks": m.get("website_clicks"), "followers": snap.get("followers_count")}
    try:
        with open(path, encoding="utf-8", newline="") as f:
            rows = [r for r in csv.DictReader(f) if r.get("date") and r["date"] != row["date"]]
    except OSError:
        rows = []
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, LOG_FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(rows + [{k: "" if v is None else v for k, v in row.items()}], key=lambda r: str(r["date"])))


def main(argv):
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        print("IG_ACCESS_TOKEN 이 없어 건너뜀")
        return 0
    sys.path.insert(0, str(AUTOMATION))
    from funnel import WINDOWS
    from post_instagram import Graph
    cfg = json.loads((AUTOMATION / "config.json").read_text(encoding="utf-8")).get("instagram") or {}
    g, now = Graph(token, cfg), int(time.time())
    snap = collect(g, now, photo=None if "--print" in argv else OUT.with_name("profile_photo.jpg"))
    try:
        old = json.loads(OUT.read_text(encoding="utf-8")).get("windows")
    except (OSError, ValueError):
        old = None
    if datetime.fromtimestamp(now, KST).date() <= WINDOW_UNTIL:
        snap["windows"] = windows(g, WINDOWS, now, old)
    elif old:
        snap["windows"] = old
    out = json.dumps(snap, ensure_ascii=False, indent=1).replace(token, "***")
    print(out)
    if "--print" not in argv:
        OUT.write_text(out + "\n", encoding="utf-8")
        append_log(snap, OUT.with_name("profile_log.csv"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
