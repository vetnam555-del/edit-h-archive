#!/usr/bin/env python3
"""우리 인스타 프로필이 지금 어떻게 보이나 — 이름·소개 글·링크·최근 게시물 순서와 28일 프로필 지표를 읽어
automation/metrics/profile.json 에 남긴다(읽기만 한다. 프로필은 API 로 바꿀 수 없어 운영자가 앱에서 고친다).

  python3 automation/ig_profile.py            저장
  python3 automation/ig_profile.py --print    화면에만

2026-12-23 운영자 '인스타그램 프로필은 어때, 더 개선할 부분은 없어?' — 인스타 공개 페이지는 로그인 벽이라 공식 API 로 본다.
공개 저장소라 누구나 보는 프로필 내용과 합계 숫자만 남긴다.
"""
import json
import os
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

AUTOMATION = Path(__file__).resolve().parent
OUT = AUTOMATION / "metrics" / "profile.json"
KST = timezone(timedelta(hours=9))
# 지원하지 않는 지표는 그 칸만 비운다(인스타가 지표 이름을 자주 바꾼다)
METRICS = ("profile_views", "profile_links_taps", "website_clicks", "views", "reach", "accounts_engaged", "total_interactions")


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
        out["recent"] = [{"at": x.get("timestamp"), "type": x.get("media_product_type") or x.get("media_type"),
                          "permalink": x.get("permalink"), "caption": first_line(x.get("caption"))} for x in media]
    except Exception as e:  # noqa: BLE001
        out["errors"]["recent"] = str(e)[:160]
    return out


def main(argv):
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        print("IG_ACCESS_TOKEN 이 없어 건너뜀")
        return 0
    sys.path.insert(0, str(AUTOMATION))
    from post_instagram import Graph
    cfg = json.loads((AUTOMATION / "config.json").read_text(encoding="utf-8")).get("instagram") or {}
    out = json.dumps(collect(Graph(token, cfg), photo=None if "--print" in argv else OUT.with_name("profile_photo.jpg")), ensure_ascii=False, indent=1).replace(token, "***")
    print(out)
    if "--print" not in argv:
        OUT.write_text(out + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
