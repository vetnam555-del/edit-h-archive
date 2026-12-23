#!/usr/bin/env python3
"""사진 선반 — AI 이미지 도구가 없는 날(API 크레딧 대체 제작 등) 카드 사진을 고른다(2026-12-23 운영자 '네 가지 모두 진행').

카드 사진은 'AI 장면'만 빌드를 통과한다(12/13~). 힉스필드 도구가 없는 GitHub Actions 에서는 새로 만들 수 없어, 미리 눈으로 고른 실사 느낌
장면(assets/photos/shelf.json — 2026-12-23 에 만든 18장 + 지난 호 장면 중 실사에 가까운 것)에서 주제어로 고른다.
평소 제작(Claude·어사이드)은 그날 소식에 맞춰 새로 만든다 — 이 도구를 쓰지 않는다.

  python3 automation/photo_shelf.py "배달앱 수수료" --date 2026-12-28          # 맞는 순 5장 + 원고에 넣을 조각
  python3 automation/photo_shelf.py "배달앱 수수료" --date 2026-12-28 --n 8

최근 RECENT_DAYS 일 안에 쓴 사진과 그날 원고(content/{날짜}.json)에 이미 넣은 사진은 뺀다.
"""
import argparse
import datetime as dt
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import CONTENT_DIR, ROOT, now_kst  # noqa: E402

SHELF = ROOT / "assets" / "photos" / "shelf.json"
RECENT_DAYS = 21


def shelf():
    return {k: v for k, v in json.loads(SHELF.read_text(encoding="utf-8")).items() if not k.startswith("_")}


def photos_in(content):
    cards = content.get("cards") or {}
    return [p for p in [(cards.get("cover") or {}).get("photo")] + [ci.get("photo") for ci in cards.get("issues") or []] + [(cards.get("deep") or {}).get("photo")] if p]


def last_used(day):
    """{사진: day 까지 마지막으로 쓴 날} — 그날 원고도 센다(한 호에 같은 사진 두 번 막기)."""
    out = {}
    for f in sorted(CONTENT_DIR.glob("20??-??-??.json")):
        if f.stem > day:
            continue
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        for p in photos_in(d):
            out[p] = max(out.get(p, ""), f.stem)
    return out


def _toks(text):
    """띄어 쓴 낱말 그대로 + 영문·한글 경계에서 나눈 조각 — '챗GPT' 는 챗gpt·gpt 둘 다."""
    t = (text or "").lower()
    return set(re.findall(r"[0-9a-z가-힣]+", t)) | set(re.findall(r"[0-9a-z]+|[가-힣]+", t))


def score(words, tags):
    """같은 낱말 2점, 붙은 말('배달앱' ↔ '배달') 1점 — 한 글자 낱말은 그대로 같을 때만."""
    low = set().union(*(_toks(t) for t in tags)) if tags else set()
    return sum(2 if t in low else 1 for t in _toks(words)
               if t in low or (len(t) > 1 and any(len(g) > 1 and (t in g or g in t) for g in low)))


def pick(words, day, n=5):
    today, used, out = dt.date.fromisoformat(day), last_used(day), []
    for photo, m in shelf().items():
        last = used.get(photo)
        if last and (today - dt.date.fromisoformat(last)).days <= RECENT_DAYS:
            continue
        out.append({"photo": photo, "scene": m["scene"], "credit": m["credit"], "score": score(words, m["tags"]),
                    "neutral": bool(m.get("neutral")), "people": bool(m.get("people")), "last": last or ""})
    # 맞는 사진 → 사람이 나오는 사진(운영자 12/23 '삭막해 보여') → 어느 주제에나 맞는 중립 사진 → 나머지, 같으면 오래 안 쓴 것부터
    out.sort(key=lambda c: (not c["score"], -(c["score"] + 2 * c["people"]), not c["neutral"], c["last"], "shelf-" not in c["photo"]))
    return out[:n]


def main(argv=None):
    ap = argparse.ArgumentParser(description="사진 선반에서 주제어로 카드 사진 고르기")
    ap.add_argument("words")
    ap.add_argument("--date", default="")
    ap.add_argument("--n", type=int, default=5)
    a = ap.parse_args(argv)
    got = pick(a.words, a.date or now_kst().date().isoformat(), a.n)
    if not got:
        print("✗ 고를 사진이 없습니다")
        return 1
    for i, c in enumerate(got, 1):
        why = f"주제어 {c['score']}점" if c["score"] else "중립(어느 주제에나)" if c["neutral"] else "주제와 안 맞음 — 쓰지 않는다"
        print(f"[{i}] {c['scene']} · {why}" + (f" · 마지막 {c['last']}" if c["last"] else " · 아직 안 씀"))
        print("    " + json.dumps({"photo": c["photo"], "credit": c["credit"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
