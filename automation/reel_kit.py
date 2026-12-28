#!/usr/bin/env python3
"""릴스 만들 때 되풀이하는 손질을 한 줄로 — 나눠 받기·장면 펼쳐 보기·화면 바뀌는 때·받아쓰기 (2026-12-28~, 하루 세 편을 새 세션이 빨리 만들게)

  python3 automation/reel_kit.py setup                                   # 새 세션에서 한 번 — 받아쓰기 도구(faster-whisper) 준비
  python3 automation/reel_kit.py fetch <주소> OUT.mp4                     # 느린 서버(인터넷 아카이브)에서 여섯 조각으로 나눠 받기
  python3 automation/reel_kit.py sheet IN.mp4 OUT.jpg --from 0 --to 60    # 시각이 적힌 장면표 한 장(Read 로 본다)
  python3 automation/reel_kit.py cuts IN.mp4 --from 0 --to 60             # 화면이 바뀌는 시각(초)
  python3 automation/reel_kit.py hear IN.mp4 --from 0 --to 60 --words     # 받아쓰기(영어). 한국어는 --lang ko --model medium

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
    r = run([str(VENV / "bin" / "python"), "-I", "-W", "ignore", "-c", "from faster_whisper import WhisperModel as W\nfor n in ('small', 'medium'): W(n, device='cpu', compute_type='int8')"])
    if r.returncode:
        fail(r)
    print(f"✓ 받아쓰기 준비됨 — {VENV}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="릴스 손질 도구")
    ap.add_argument("cmd", choices=["setup", "fetch", "sheet", "cuts", "hear"])
    ap.add_argument("src", nargs="?")
    ap.add_argument("out", nargs="?")
    ap.add_argument("--from", dest="a", type=float, default=0)
    ap.add_argument("--to", dest="b", type=float)
    ap.add_argument("--every", type=float)
    ap.add_argument("--cols", type=int, default=10)
    ap.add_argument("--lang", default="en")
    ap.add_argument("--model", default="small")
    ap.add_argument("--words", action="store_true")
    x = ap.parse_args(argv)
    if x.cmd == "setup":
        return setup()
    if not x.src or (x.cmd in ("fetch", "sheet") and not x.out):
        ap.error("파일이나 주소를 적어요")
    if x.cmd == "fetch":
        return fetch(x.src, x.out)
    if x.b is None and x.cmd != "hear":
        x.b = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", x.src]).stdout.strip() or 0)
    if x.cmd == "sheet":
        return sheet(x.src, x.out, x.a, x.b, x.every, x.cols)
    if x.cmd == "cuts":
        return cuts(x.src, x.a, x.b)
    return hear(x.src, x.a, x.b, x.lang, x.model, x.words)


if __name__ == "__main__":
    sys.exit(main())
