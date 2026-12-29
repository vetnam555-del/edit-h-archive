#!/usr/bin/env python3
"""릴스 만들 때 되풀이하는 손질을 한 줄로 — 나눠 받기·장면 펼쳐 보기·화면 바뀌는 때·받아쓰기 (2026-12-28~, 하루 세 편을 새 세션이 빨리 만들게)

  python3 automation/reel_kit.py setup                                   # 새 세션에서 한 번 — 받아쓰기 도구(faster-whisper) 준비
  python3 automation/reel_kit.py fetch <주소> OUT.mp4                     # 느린 서버(인터넷 아카이브)에서 여섯 조각으로 나눠 받기
  python3 automation/reel_kit.py sheet IN.mp4 OUT.jpg --from 0 --to 60    # 시각이 적힌 장면표 한 장(Read 로 본다)
  python3 automation/reel_kit.py cuts IN.mp4 --from 0 --to 60             # 화면이 바뀌는 시각(초)
  python3 automation/reel_kit.py hear IN.mp4 --from 0 --to 60 --words     # 받아쓰기(영어). 한국어는 --lang ko
  python3 automation/reel_kit.py skim <국회 스트림 주소> OUT.jpg --every 45   # 회의 영상을 받지 않고 훑기 — 100분이 35초(12/29~)

받은 영상은 저장소 밖(scratchpad)에 둔다. 받아쓰기는 초안이다 — 고유명사·숫자·짧은 대답은 공식 자막·속기와 맞춘다.
"""
import argparse
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

VENV = Path(os.environ.get("EDITH_VENV") or Path.home() / ".cache" / "edith-reel")
UA = "Mozilla/5.0 (compatible; clip-finder/1.0)"
HEAR = r'''
import sys, wave
import numpy as np
from faster_whisper import WhisperModel
path, base, lang, name, words = sys.argv[1], float(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5] == "1"
w = wave.open(path); x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
segs, _ = WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=4).transcribe(x, language=lang, beam_size=5 if words else 2, vad_filter=True, word_timestamps=words, condition_on_previous_text=False)
for s in segs:
    print(f"{base + s.start:8.2f} {base + s.end:8.2f} {'?' if s.avg_logprob < -0.7 or s.no_speech_prob > 0.6 else ' '} {s.text.strip()}", flush=True)
    if words:
        print("      " + " ".join(f"{q.word.strip()}[{base + q.start:.2f}]" for q in s.words), flush=True)
'''


def run(args, **k):
    return subprocess.run(args, capture_output=True, text=True, **k)


def fail(r):
    sys.exit("✗ " + " / ".join((r.stderr or r.stdout).strip().splitlines()[-2:])[:300])


def fetch(url, out, parts=6):
    head = run(["curl", "-sIL", "--max-time", "40", "-A", UA, url]).stdout
    size = [int(n) for n in re.findall(r"(?im)^content-length:\s*(\d+)", head)]
    size, out = size[-1] if size else 0, Path(out)
    if size < 8_000_000 or not re.search(r"(?im)^accept-ranges:\s*bytes", head):
        r = run(["curl", "-sL", "--fail", "--retry", "3", "--max-time", "900", "-A", UA, url, "-o", str(out)])
        return fail(r) if r.returncode else print(f"✓ {out} {out.stat().st_size:,}바이트")
    step = -(-size // parts)

    def one(i):
        a, b, p = i * step, min(size, (i + 1) * step) - 1, out.with_name(f"{out.name}.part{i}")
        for _ in range(8):
            have = p.stat().st_size if p.exists() else 0
            if a + have > b:
                return p
            with open(p, "ab") as f:
                subprocess.run(["curl", "-sL", "--fail", "--max-time", "300", "-A", UA, "-r", f"{a + have}-{b}", url], stdout=f)
        return p
    with ThreadPoolExecutor(parts) as ex:
        files = list(ex.map(one, range(parts)))
    with open(out, "wb") as f:
        for p in files:
            f.write(p.read_bytes())
            p.unlink()
    got = out.stat().st_size
    print(f"{'✓' if got == size else '✗ 덜 받음'} {out} {got:,} / {size:,}바이트")
    return None if got == size else sys.exit(1)


def sheet(src, out, a, b, every, cols):
    """장면표 — 한 장에 100칸 안쪽이 보기 좋다."""
    every = every or max(0.25, (b - a) / 80)
    rows = -(-int((b - a) / every + 1) // cols)
    vf = (f"yadif=deint=interlaced,fps=1/{every:.4f},setpts=PTS+{a}/TB,scale=236:-2,drawtext=text='%{{pts\\:flt}}':fontsize=17:fontcolor=yellow:box=1:boxcolor=black@0.7:x=3:y=3,"
          f"tile={cols}x{rows}")
    r = run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", str(a), "-t", str(b - a), "-i", src, "-vf", vf, "-frames:v", "1", "-q:v", "3", out])
    if r.returncode:
        fail(r)
    print(f"✓ {out} — {every:.2f}초마다 {cols}×{rows}칸")


def skim(base, out, a=0, b=None, every=None, cols=10):
    """국회 영상(find_assembly.py 가 준 주소)을 다 받지 않고 장면표로 — 조각마다 앞부분만 받아 첫 화면 한 장. 물건이 나온 대목을 찾을 때."""
    every, b = every or 45, b or 1e9

    def get(u, first=0):
        head = ["-r", f"0-{first}"] if first else []
        return subprocess.run(["curl", "-sL", "--fail", "--retry", "3", "--max-time", "25", "-A", "Mozilla/5.0", "-e", "https://w3.assembly.go.kr/", *head, f"{base}/{u}"], capture_output=True).stdout
    lines = get(next((x for x in get("playlist.m3u8").decode("utf-8", "ignore").splitlines() if x and x[0] != "#"), "x")).decode("utf-8", "ignore").splitlines()
    init = next((m[1] for m in (re.search(r'#EXT-X-MAP:URI="([^"]+)"', x) for x in lines) if m), None)
    if not init:
        sys.exit("✗ 영상 목록을 못 읽었어요 — find_assembly.py 가 준 주소인지 보세요")
    init, at, picks, due = get(init), 0.0, [], a
    for x, u in zip(lines, lines[1:]):
        if x.startswith("#EXTINF:"):
            if due <= at <= b:
                picks.append((at, u))
                due = at + every
            at += float(x[8:].split(",")[0])
    with tempfile.TemporaryDirectory() as d:
        def one(p):
            f = Path(d) / f"{int(p[0]):06d}.jpg"
            subprocess.run(["ffmpeg", "-loglevel", "quiet", "-y", "-i", "pipe:0", "-frames:v", "1", "-vf",
                            f"scale=256:144,drawtext=text='{int(p[0])}':fontsize=18:fontcolor=yellow:box=1:boxcolor=black@0.6:x=3:y=3", str(f)], input=init + get(p[1], 420000))
            return f.exists()
        with ThreadPoolExecutor(10) as ex:
            n = sum(ex.map(one, picks))
        if not n:
            sys.exit("✗ 장면을 하나도 못 받았어요")
        r = run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-framerate", "1", "-pattern_type", "glob", "-i", f"{d}/*.jpg", "-vf", f"tile={cols}x{-(-n // cols)}", "-frames:v", "1", "-q:v", "3", str(out)])
        if r.returncode:
            fail(r)
    print(f"✓ {out} — 전체 {at:.0f}초 · {every:.0f}초마다 {n}장(못 받은 것 {len(picks) - n}). 노란 숫자가 원본의 초")


def cuts(src, a, b, level=0.22):
    r = run(["ffmpeg", "-nostdin", "-ss", str(a), "-t", str(b - a), "-i", src, "-vf", f"select='gt(scene,{level})',metadata=print", "-an", "-f", "null", "-"])
    t = [a + float(x) for x in re.findall(r"pts_time:([\d.]+)", r.stderr)]
    print(f"{len(t)}번 · 평균 {(b - a) / (len(t) + 1):.1f}초 | " + " ".join(f"{x:.2f}" for x in t))


def hear(src, a, b, lang, model, words):
    py = VENV / "bin" / "python"
    if not py.exists():
        sys.exit("✗ 받아쓰기 도구가 없어요 — 먼저 python3 automation/reel_kit.py setup")
    with tempfile.TemporaryDirectory() as d:
        wav = f"{d}/a.wav"
        r = run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", str(a), *(["-t", str(b - a)] if b else []), "-i", src, "-ac", "1", "-ar", "16000", wav])
        if r.returncode:
            fail(r)
        return subprocess.run([str(py), "-I", "-W", "ignore", "-c", HEAR, wav, str(a), lang, model, "1" if words else "0"], stderr=subprocess.DEVNULL).returncode


def setup():
    if not (VENV / "bin" / "python").exists():
        r = run([sys.executable, "-m", "venv", str(VENV)])
        if r.returncode:
            fail(r)
    r = run([str(VENV / "bin" / "pip"), "install", "-q", "faster-whisper"])
    if r.returncode:
        fail(r)
    r = run([str(VENV / "bin" / "python"), "-I", "-W", "ignore", "-c", "from faster_whisper import WhisperModel as W\nfor n in ('small', 'large-v3-turbo'): W(n, device='cpu', compute_type='int8')"])
    if r.returncode:
        fail(r)
    print(f"✓ 받아쓰기 준비됨 — {VENV}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="릴스 손질 도구")
    ap.add_argument("cmd", choices=["setup", "fetch", "sheet", "skim", "cuts", "hear"])
    ap.add_argument("src", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--from", dest="a", type=float, default=0)
    ap.add_argument("--to", dest="b", type=float)
    ap.add_argument("--every", type=float)
    ap.add_argument("--cols", type=int, default=10)
    ap.add_argument("--lang", default="en")
    ap.add_argument("--model", help="안 적으면 영어 small, 한국어 large-v3-turbo")
    ap.add_argument("--words", action="store_true")
    x = ap.parse_args(argv)
    if x.cmd == "setup":
        return setup()
    if not x.src or (x.cmd in ("fetch", "sheet", "skim") and not x.out):
        ap.error("파일이나 주소를 적어요")
    if x.cmd == "fetch":
        return fetch(x.src, x.out)
    if x.cmd == "skim":
        return skim(x.src, x.out, x.a, x.b, x.every, x.cols)
    if x.b is None and x.cmd != "hear":
        x.b = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", x.src]).stdout.strip() or 0)
    if x.cmd == "sheet":
        return sheet(x.src, x.out, x.a, x.b, x.every, x.cols)
    if x.cmd == "cuts":
        return cuts(x.src, x.a, x.b)
    return hear(x.src, x.a, x.b, x.lang, x.model or ("large-v3-turbo" if x.lang == "ko" else "small"), x.words)


if __name__ == "__main__":
    sys.exit(main())
