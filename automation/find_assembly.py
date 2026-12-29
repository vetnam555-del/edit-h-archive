#!/usr/bin/env python3
"""국회 회의 영상 찾기 — 회의 목록과 다시 보기 주소를 클라우드에서 바로(2026-12-28~). 운영자 컴퓨터가 없어도 된다.

  python3 automation/find_assembly.py 202612              # 그 달 회의 목록
  python3 automation/find_assembly.py 2026-10-06 과방위    # 그날 그 위원회 영상 주소와 길이(정회할 때마다 01·02·03 으로 나뉜다)

나온 주소에서 필요한 대목만 받는다: python3 automation/fetch_assembly_hls.py <주소> <시작초> <길이초> <저장.mp4>
목록은 국회 의사중계(assembly.webcast.go.kr) 달력, 주소는 중계 안내(live_play)의 폴더·회의 번호와 달력의 시작 시각으로 정해진다(12/29~ 본회의·운영위·법사위·외통위·산자위·국토위·예결위도).
출처는 '국회 영상회의록 · 날짜 위원회' 로 적는다(RUNBOOK_NEWS_CLIP '국회 영상회의록')."""
import json
import re
import sys
import urllib.request

CAL = "https://assembly.webcast.go.kr/main/service/calendar.asp?qdate="
PLAY = "https://assembly.webcast.go.kr/main/service/live_play.asp?xcode={}&xcgcd={}&vv=1&"
VOD = "https://m.webcast.go.kr/vod/_definst_/FULL"


def get(url, referer):
    q = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Referer": referer})
    return urllib.request.urlopen(q, timeout=20).read().decode("utf-8", "ignore")


def meetings(month):
    """그 달(YYYYMM) 회의들 — 달력에 적힌 순서대로."""
    s = get(CAL + month, "https://assembly.webcast.go.kr/main/")
    return [y for x in json.loads(s[s.index("{"):])["xdays"] for y in (x.get("xlist") or [])]


def place(m, read=get):
    """(폴더, 회의 번호) — 중계 안내(live_play)가 알려 주는 대로. 달력 번호와 다를 때가 있어(법사위 10/22 는 달력 A7, 영상 A8) 이쪽을 쓴다.
    재경위·기후노동위·성평등가족위 일부는 안내된 폴더에 영상이 없었다(2026-12-29 확인)."""
    if "place" not in m:
        try:
            d = json.loads(read(PLAY.format(m["xcode"], m["xcgcd"]), "https://assembly.webcast.go.kr/main/player.asp"))
            folder = (d.get("xthmb") or "").rsplit("/", 1)[-1]
            m["place"] = (folder, f"{m['xcode']}{d['xct1']}{d['xct2']}{d['xct3']}") if re.fullmatch(r"\w+", folder) else None
        except Exception:  # noqa: BLE001 — 안내가 없으면 주소를 만들지 않는다
            m["place"] = None
    return m["place"]


def address(m, part=1, read=get):
    """회의 하나의 part 번째 영상 주소. 폴더를 모르거나 시작 시각이 '본회의 산회 직후'처럼 숫자가 아니면 None."""
    t = re.fullmatch(r"(\d\d?):(\d\d)", (m.get("xdesc") or "").strip())
    at = place(m, read) if t else None
    if not at:
        return None
    return f"{VOD}/{m['xdate'][:4]}/{at[0]}/DHP{at[1]}_{part:02d}_{m['xdate']}{int(t[1]):02d}{t[2]}.mp4"


def minutes(base):
    """영상 길이(분). 아직 안 올라왔거나 없으면 None."""
    try:
        m = get(base + "/playlist.m3u8", "https://w3.assembly.go.kr/")
        t = get(base + "/" + re.search(r'TYPE=AUDIO[^\n]*URI="([^"]+)"', m).group(1), "https://w3.assembly.go.kr/")
    except Exception:  # noqa: BLE001 — 없는 부분은 404
        return None
    return sum(float(x) for x in re.findall(r"#EXTINF:([\d.]+)", t)) / 60


def main(a):
    if not a or not re.fullmatch(r"\d{6}|\d{4}-\d\d-\d\d", a[0]):
        sys.exit(__doc__)
    day = a[0].replace("-", "")
    rows = [m for m in meetings(day[:6]) if m["xdate"].startswith(day) and (len(a) < 2 or a[1] in m["xname"] or a[1] in m["xsubj"])]
    if not rows:
        print("그 날짜·위원회의 회의가 달력에 없어요")
    for m in rows:
        print(f"{m['xdate'][:4]}-{m['xdate'][4:6]}-{m['xdate'][6:]} {m['xname']} | {m['xsubj']}")
        if len(day) == 6:
            continue
        if not address(m):
            print("   영상 주소를 만들 수 없어요(폴더를 모르는 위원회이거나 시작 시각이 정해지지 않음)")
            continue
        for part in range(1, 7):
            u = address(m, part)
            n = minutes(u)
            if n is None:
                if part == 1:
                    print("   영상이 아직 안 올라왔어요 — 회의가 끝난 뒤 다시 봐요")
                break
            print(f"   {u}  {n:.1f}분")


if __name__ == "__main__":
    main(sys.argv[1:])
