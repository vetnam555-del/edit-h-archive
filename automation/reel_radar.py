#!/usr/bin/env python3
"""지금 터지는 짧은 영상 찾기 — 채널마다 최근 쇼츠 48편의 조회 중간값을 재고, 그 몇 배로 터진 편만 뽑는다 (2026-12-28~)

운영자 12/28 '주제와 소재도 감이 아니라 데이터를 바탕으로 고르고 … 조회수가 터지는것들과 규칙이 있으면 적용해줘'.
큰 채널의 평범한 편과 작은 채널의 대박을 가리려고 조회수 대신 배수로 본다. 지난번에 본 뒤 새로 터졌거나 크게 는 편을 맨 위에 둔다.

  python3 automation/reel_radar.py                    # 새로 터진 편 30개(1분 안쪽) → reels/radar.json 에 기억
  python3 automation/reel_radar.py --times 8 --min 200000 --top 50
  python3 automation/reel_radar.py --find 커피         # 이번에 읽은 제목 전체에서 낱말 찾기

제목·장면을 베끼지 않는다. 무엇이(소재) 왜(궁금증) 먹혔는지만 빌리고, 영상은 쓸 수 있는 원본(find_clips.py)에서 따로 찾는다.
채널의 쇼츠 목록 화면만 본다(검색 화면은 유튜브가 자동 접근을 막아 두었다). 동시에 세 개까지, 하루 한두 번.
"""
import argparse
import json
import re
import statistics
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, now_kst  # noqa: E402

CHANNELS = AUTOMATION / "reels" / "channels.txt"
MEMORY = AUTOMATION / "reels" / "radar.json"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
UNIT = {"천": 1e3, "만": 1e4, "억": 1e8, "K": 1e3, "M": 1e6, "B": 1e9, None: 1}


def number(text):
    """'1.7만' → 17000"""
    m = re.search(r"([\d.]+)\s*(천|만|억|K|M|B)?", text.replace(",", ""))
    return int(round(float(m.group(1)) * UNIT[m.group(2)])) if m else None


def parse(html):
    """쇼츠 목록 화면 → [(영상 id, 제목, 조회수)]"""
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html, re.S)
    rows = []

    def walk(o):
        if isinstance(o, dict):
            v = o.get("shortsLockupViewModel")
            if v:
                t = re.match(r"(.*), (?:조회수 )?([\d.,]+\s*(?:천|만|억|K|M|B)?)회?.* - .*$", v.get("accessibilityText") or "", re.S)
                i = ((v.get("onTap") or {}).get("innertubeCommand") or {}).get("reelWatchEndpoint", {}).get("videoId")
                if t and i:
                    rows.append((i, re.sub(r"\s+", " ", t.group(1)).strip(), number(t.group(2))))
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    if m:
        walk(json.loads(m.group(1)))
    return rows


def fetch(name):
    r = subprocess.run(["curl", "-sL", "--max-time", "25", "-A", UA, "-H", "Accept-Language: ko-KR,ko;q=0.9", f"https://www.youtube.com/@{quote(name)}/shorts"],
                       capture_output=True)
    return name, parse(r.stdout.decode("utf-8", "ignore"))


def breakouts(data, times, least):
    """[(배수, 조회, 채널, 제목, id)] — 20편 넘게 읽힌 채널에서 평소의 times 배, 조회 least 넘는 편."""
    out = []
    for ch, rows in data.items():
        v = [c for _, _, c in rows if c]
        if len(v) < 20:
            continue
        mid = statistics.median(v)
        out += [(c / mid, c, ch, t, i) for i, t, c in rows if c and c >= least and c / mid >= times]
    return sorted(out, reverse=True)


def news(rows, memory):
    """처음 보는 편, 그리고 지난번보다 조회가 30% 넘게 는 편을 앞으로."""
    fresh = [r for r in rows if r[4] not in memory or r[1] > memory[r[4]]["views"] * 1.3]
    return fresh, [r for r in rows if r not in fresh]


def main(argv=None):
    ap = argparse.ArgumentParser(description="지금 터지는 짧은 영상")
    ap.add_argument("--times", type=float, default=6)
    ap.add_argument("--min", type=int, default=100000)
    ap.add_argument("--top", type=int, default=30)
    ap.add_argument("--find")
    a = ap.parse_args(argv)
    names = [x.strip() for x in CHANNELS.read_text(encoding="utf-8").splitlines() if x.strip() and not x.startswith("#")]
    with ThreadPoolExecutor(3) as ex:
        data = dict(ex.map(fetch, names))
    empty = [n for n, r in data.items() if len(r) < 20]
    print(f"채널 {len(names) - len(empty)}곳 · 쇼츠 {sum(map(len, data.values())):,}편" + (f" · 못 읽음 {', '.join(empty)}" if empty else ""))
    show = lambda r: print(f"  {r[0]:.0f}배 {r[1] / 10000:,.1f}만 | {r[2]} | {r[3][:70]} | youtube.com/shorts/{r[4]}")   # noqa: E731
    if a.find:
        for ch, rows in data.items():
            for i, t, c in rows:
                if a.find in t and c:
                    print(f"  {c / 10000:,.1f}만 | {ch} | {t[:80]} | youtube.com/shorts/{i}")
        return 0
    memory = json.loads(MEMORY.read_text(encoding="utf-8")) if MEMORY.exists() else {}
    rows = breakouts(data, a.times, a.min)
    fresh, seen = news(rows, memory)
    print(f"\n새로 터졌거나 크게 는 편 {len(fresh)}개")
    for r in fresh[:a.top]:
        show(r)
    print(f"\n전에도 본 편 {len(seen)}개(위에서 10개)")
    for r in seen[:10]:
        show(r)
    today = now_kst().date().isoformat()
    for x, c, ch, t, i in rows:
        memory[i] = {"views": c, "times": round(x), "ch": ch, "title": t[:80], "first": memory.get(i, {}).get("first", today), "seen": today}
    keep = dict(sorted(memory.items(), key=lambda kv: (kv[1]["seen"], kv[1]["times"]), reverse=True)[:400])
    MEMORY.write_text(json.dumps(keep, ensure_ascii=False, indent=0) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
