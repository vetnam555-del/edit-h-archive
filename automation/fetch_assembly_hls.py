#!/usr/bin/env python3
"""국회 영상회의록(의사중계 다시 보기) 구간 받기 — fMP4 HLS(영상·소리 따로)에서 필요한 조각만 받아 합친다(12/11).

  python3 automation/fetch_assembly_hls.py <스트림 기본 주소> <시작초> <길이초> <저장.mp4> [--copy]

2분 넘게 받을 때는 --copy — 다시 굽지 않아 금방 끝난다. 조각째 담으므로 파일의 0초가 원본의 몇 초인지 마지막 줄이 알려 준다(12/29).

스트림 기본 주소는 automation/find_assembly.py 가 회의 날짜·위원회로 찾아 준다(2026-12-28~ 클라우드에서 바로). RUNBOOK_NEWS_CLIP "국회 영상회의록"."""
import sys, re, shutil, subprocess, urllib.request, os, tempfile
from concurrent.futures import ThreadPoolExecutor
base, start, dur, out = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), sys.argv[4]
H = {"Referer": "https://w3.assembly.go.kr/", "User-Agent": "Mozilla/5.0"}
def get(u):
    for i in range(4):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers=H), timeout=60).read()
        except Exception as e:
            err = e
    raise err
master = get(base + "/playlist.m3u8").decode()
aud = re.search(r'TYPE=AUDIO[^\n]*URI="([^"]+)"', master).group(1)
vid = [l for l in master.splitlines() if l and not l.startswith("#")][0]
tmp = tempfile.mkdtemp(dir=os.path.dirname(os.path.abspath(out)))
def track(pl, name, since):
    txt = get(base + "/" + pl).decode()
    init = re.search(r'#EXT-X-MAP:URI="([^"]+)"', txt).group(1)
    t = 0.0; segs = []; first_t = None
    lines = txt.splitlines()
    for i, l in enumerate(lines):
        if l.startswith("#EXTINF:"):
            d = float(l[8:].split(",")[0]); u = lines[i + 1]
            if t + d > since and t < start + dur:
                segs.append(u)
                if first_t is None: first_t = t
            t += d
    p = os.path.join(tmp, name + ".mp4")
    with open(p, "wb") as f:
        f.write(get(base + "/" + init))
        with ThreadPoolExecutor(8) as ex:   # 여덟 조각씩 — 5분짜리가 2분 넘게 걸려 중간에 끊겼다(12/29)
            for b in ex.map(lambda u: get(base + "/" + u), segs): f.write(b)
    return p, first_t, len(segs)
vp, vt, vn = track(vid, "v", start)
ap, at, an = track(aud, "a", vt + 1)    # 화면의 첫 조각과 같은 자리부터 — 소리 조각이 0.02초 길어, 시작이 조각 경계에 걸리면 12초 앞 조각부터 받아 어긋났다(12/29)
lag = at - vt       # 목록에 적힌 시각으로 맞춘다 — 영상 조각 안의 시각은 0.07초 늦게 적혀 있다
if abs(lag) > 1:
    sys.exit(f"✗ 소리와 화면의 시작이 {lag:.1f}초 달라요 — 시작초를 1초 바꿔 다시 받아요")
off = start - vt
whole = "--copy" in sys.argv[5:]
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vp, "-itsoffset", f"{lag:.6f}", "-i", ap, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", out if whole else os.path.join(tmp, "va.mp4")], check=True)
if whole:
    shutil.rmtree(tmp)
    print(f"{out} — 파일 0초 = 원본 {vt:.2f}초 · 영상 조각 {vn} · 소리 조각 {an}")
    sys.exit(0)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(off), "-i", os.path.join(tmp, "va.mp4"), "-t", str(dur), "-c:v", "libx264", "-crf", "14", "-preset", "veryfast", "-c:a", "aac", "-b:a", "192k", out], check=True)
shutil.rmtree(tmp)
print(out, "video segs", vn, "audio segs", an, "first seg at", vt, at, "offset", off)
