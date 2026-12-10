#!/usr/bin/env python3
"""국회 영상회의록(의사중계 다시 보기) 구간 받기 — fMP4 HLS(영상·소리 따로)에서 필요한 조각만 받아 합친다(12/11).

  python3 automation/fetch_assembly_hls.py <스트림 기본 주소> <시작초> <길이초> <저장.mp4>

스트림 기본 주소는 w3.assembly.go.kr/main/service/movie.do?cmd=fileInfo&mc=..&ct1=..&ct2=..&ct3=..&no=<발언 번호>&wv=0 의
filePath["720p"] 에서 "/playlist.m3u8" 를 뗀 것(https: 붙여서), 시작초는 startFrame/1e6. w3.assembly.go.kr 는 클라우드에서 막혀
운영자 컴퓨터(Remote Control)로 묻고, m.webcast.go.kr 스트림은 클라우드에서 바로 받힌다. RUNBOOK_NEWS_CLIP \"국회 영상회의록\"."""
import sys, re, subprocess, urllib.request, os, tempfile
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
def track(pl, name):
    txt = get(base + "/" + pl).decode()
    init = re.search(r'#EXT-X-MAP:URI="([^"]+)"', txt).group(1)
    t = 0.0; segs = []; first_t = None
    lines = txt.splitlines()
    for i, l in enumerate(lines):
        if l.startswith("#EXTINF:"):
            d = float(l[8:].split(",")[0]); u = lines[i + 1]
            if t + d > start and t < start + dur:
                segs.append(u)
                if first_t is None: first_t = t
            t += d
    p = os.path.join(tmp, name + ".mp4")
    with open(p, "wb") as f:
        f.write(get(base + "/" + init))
        for u in segs: f.write(get(base + "/" + u))
    return p, first_t, len(segs)
vp, vt, vn = track(vid, "v"); ap, at, an = track(aud, "a")
off = start - vt
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", vp, "-i", ap, "-map", "0:v:0", "-map", "1:a:0", "-c", "copy", os.path.join(tmp, "va.mp4")], check=True)
subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(off), "-i", os.path.join(tmp, "va.mp4"), "-t", str(dur), "-c:v", "libx264", "-crf", "14", "-preset", "fast", "-c:a", "aac", "-b:a", "192k", out], check=True)
print(out, "video segs", vn, "audio segs", an, "first seg at", vt, at, "offset", off)
