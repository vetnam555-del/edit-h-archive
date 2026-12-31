#!/usr/bin/env python3
"""릴스 만들 때 되풀이하는 손질을 한 줄로 — 나눠 받기·장면 펼쳐 보기·화면 바뀌는 때·받아쓰기 (2026-12-28~, 하루 세 편을 새 세션이 빨리 만들게)

  python3 automation/reel_kit.py setup                                   # 새 세션에서 한 번 — 받아쓰기 도구(faster-whisper) 준비
  python3 automation/reel_kit.py fetch <주소> OUT.mp4                     # 느린 서버(인터넷 아카이브)에서 여섯 조각으로 나눠 받기
  python3 automation/reel_kit.py sheet IN.mp4 OUT.jpg --from 0 --to 60    # 시각이 적힌 장면표 한 장(Read 로 본다)
  python3 automation/reel_kit.py cuts IN.mp4 --from 0 --to 60             # 화면이 바뀌는 시각(초)
  python3 automation/reel_kit.py hear IN.mp4 --from 0 --to 60 --words     # 받아쓰기(영어). 한국어는 --lang ko
  python3 automation/reel_kit.py skim <국회 스트림 주소> OUT.jpg --every 45   # 회의 영상을 받지 않고 훑기 — 100분이 35초(12/29~)
  python3 automation/reel_kit.py earth 37.383,126.645,11.5 OUT폴더 --from 1987 --to 2022   # 위성사진을 한 해에 한 장(구글 어스 타임랩스, CC BY 4.0 — 12/31~)
  python3 automation/reel_kit.py qr news_reel.mp4 --from 28                 # 정지 화면마다 QR 이 무엇으로 읽히나(절반 크기로도, 휴대폰에서 보이는 폭으로도) — 캡처해서 누르게 할 때
  python3 automation/reel_kit.py phone news_reel.mp4 OUT.jpg                # ★ 만든 뒤 꼭 — 휴대폰에서 보이는 폭(파란 줄 안쪽)과 버튼 자리(노란 줄 오른쪽)를 그어 펼친다. 글자·숫자·QR 이 줄 밖에 있으면 옮긴다(12/31~)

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

# 한 해를 고를 때마다 화면이 스스로 알려 주는 연도를 확인하고 찍는다(12/31 확인 — 0.6초만 기다려도 맞는 해가 나온다). 단추와 축척 막대는 가린다.
EARTH = r"""
const {chromium} = require('playwright');
const [lat, lng, zoom, a, b, out] = [...process.argv.slice(1, 6).map(Number), process.argv[6]];
(async () => {
  const br = await chromium.launch({args: ['--use-gl=swiftshader', '--enable-webgl', '--ignore-gpu-blocklist']});
  const p = await (await br.newContext({viewport: {width: 1080, height: 860}, locale: 'ko-KR'})).newPage();
  await p.goto(`https://earthengine.google.com/timelapse/#v=${lat},${lng},${zoom},latLng&t=0`, {waitUntil: 'domcontentloaded', timeout: 25000});
  await p.waitForTimeout(5000);
  await p.addStyleTag({content: 'iframe{position:fixed!important;top:0!important;left:0!important;width:1080px!important;height:860px!important;z-index:2147483000!important;border:0!important}'});
  const f = p.frames().find(x => x.url().includes('timelapse_player'));
  if (!f) throw new Error('타임랩스 화면이 열리지 않았어요');
  await f.addStyleTag({content: 'body *{visibility:hidden!important} canvas,video{visibility:visible!important} [id*=scaleBar],[class*=scaleBar]{visibility:hidden!important}'});
  await f.evaluate(() => window.dispatchEvent(new Event('resize')));
  await p.waitForTimeout(800);
  await f.evaluate(([lat, lng, zoom]) => { timelapse.pause(); timelapse.setNewView({center: {lat, lng}, zoom}, true); }, [lat, lng, zoom]);
  await p.waitForTimeout(1500);
  for (let y = a; y <= b; y++) {
    await f.evaluate(i => { timelapse.pause(); timelapse.seekToFrame(i); }, y - 1984);
    await p.waitForTimeout(y === a ? 2500 : 700);
    const year = await f.evaluate(() => timelapse.getCurrentCaptureTime());
    if (String(year) !== String(y)) throw new Error(`${y}년을 찍는데 화면은 ${year}년이에요`);
    await p.screenshot({path: `${out}/${y}.png`});
  }
  await br.close();
})().catch(e => { console.error(String(e.message || e).split('\n')[0]); process.exit(1); });
"""
QR = r'''
import collections, sys
import cv2, zxingcpp
c = cv2.VideoCapture(sys.argv[1]); fps = c.get(cv2.CAP_PROP_FPS); c.set(cv2.CAP_PROP_POS_MSEC, float(sys.argv[2]) * 1000)
n, end, seen = 0, float(sys.argv[3]) or 1e9, {"그대로": collections.Counter(), "절반 크기": collections.Counter(), "휴대폰 폭": collections.Counter()}
while float(sys.argv[2]) + n / fps < end:
    ok, im = c.read()
    if not ok:
        break
    n += 1
    for name, x in (("그대로", im), ("절반 크기", cv2.resize(im, None, fx=.5, fy=.5, interpolation=cv2.INTER_AREA)), ("휴대폰 폭", im[:, im.shape[1] * 81 // 1080:im.shape[1] * 999 // 1080])):
        seen[name][" + ".join(sorted(r.text for r in zxingcpp.read_barcodes(x))) or "안 읽힘"] += 1
for name, k in seen.items():
    print(f"{name}: " + " · ".join(f"{t} {m}/{n}장" for t, m in k.most_common()))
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


def spot(text, a, b):
    """'위도,경도,확대' 와 해의 범위 — 타임랩스는 1984~2022년만 있다."""
    try:
        lat, lng, zoom = (float(x) for x in text.split(","))
    except ValueError:
        raise ValueError("자리는 위도,경도,확대로 적어요 — 예: 37.383,126.645,11.5(송도)") from None
    a, b = int(a or 1984), int(b or 2022)
    if not (-90 <= lat <= 90 and -180 <= lng <= 180 and 2 <= zoom <= 12.5):
        raise ValueError("위도 -90~90, 경도 -180~180, 확대 2~12.5 안이어야 해요(숫자가 클수록 가까워요)")
    if not 1984 <= a <= b <= 2022:
        raise ValueError("위성사진은 1984년부터 2022년까지만 있어요")
    return lat, lng, zoom, a, b


def earth(text, out, a, b):
    try:
        v = spot(text, a, b)
    except ValueError as e:
        sys.exit(f"✗ {e}")
    Path(out).mkdir(parents=True, exist_ok=True)
    env = {**os.environ, "NODE_PATH": run(["npm", "root", "-g"]).stdout.strip()}
    r = run(["node", "-e", EARTH, *map(str, v), str(out)], env=env, timeout=150)
    if r.returncode:
        fail(r)
    print(f"✓ {v[3]}~{v[4]}년 {v[4] - v[3] + 1}장 → {out} · 화면과 캡션에 'Google Earth Timelapse (Google, Landsat, Copernicus)' 를 적어요(CC BY 4.0)")


def qr(src, a, b):
    py = VENV / "bin" / "python"
    if not py.exists() or run([str(py), "-I", "-c", "import cv2, zxingcpp"]).returncode:
        sys.exit("✗ QR 읽는 도구가 없어요 — 먼저 python3 automation/reel_kit.py setup")
    r = run([str(py), "-I", "-c", QR, src, str(a), str(b or 0)])
    if r.returncode:
        fail(r)
    print(r.stdout.strip())


# 휴대폰은 릴스 양옆을 자른다. 운영자 아이폰 캡처로 잰 값은 53~1027(12/25)이고, 더 길쭉한 휴대폰에서도 남게 28px 씩 더 안쪽(81~999)에 줄을 긋는다. 오른쪽 아래는 좋아요·댓글 버튼 자리
PHONE = dict(left=81, right=999, btn_x=904, btn_y=1180)


def phone(src, out, b, cols=9):
    """휴대폰에서 보이는 폭을 줄로 그어 펼친다 — 제목부터 자막까지(위 240 ~ 아래 1660). 마지막 칸은 끝 화면 바로 앞."""
    b = max(1.0, b - 2.9)
    line = lambda x, y, h, c: f"drawbox=x={x}:y={y}:w=3:h={h}:color={c}:t=fill"   # noqa: E731
    vf = ",".join([f"fps={(cols - 1) / b:.5f}", "crop=1080:1420:0:240", line(PHONE["left"], 0, 1420, "cyan"), line(PHONE["right"] - 3, 0, 1420, "cyan"), line(PHONE["btn_x"], PHONE["btn_y"] - 240, 1660 - PHONE["btn_y"], "yellow"),
                   "scale=270:-2", f"tile={cols}x1"])
    r = run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-ss", "0.5", "-i", src, "-vf", vf, "-frames:v", "1", "-q:v", "3", out])
    if r.returncode:
        fail(r)
    print(f"✓ {out} — 파란 줄 밖(양옆)과 노란 줄 오른쪽 아래에 글자·숫자·QR 이 있으면 안쪽으로 옮긴다")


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
    r = run([str(VENV / "bin" / "pip"), "install", "-q", "faster-whisper", "zxing-cpp", "opencv-python-headless"])
    if r.returncode:
        fail(r)
    r = run([str(VENV / "bin" / "python"), "-I", "-W", "ignore", "-c", "from faster_whisper import WhisperModel as W\nfor n in ('small', 'large-v3-turbo'): W(n, device='cpu', compute_type='int8')"])
    if r.returncode:
        fail(r)
    print(f"✓ 받아쓰기·QR 읽기 준비됨 — {VENV}")


def main(argv=None):
    ap = argparse.ArgumentParser(description="릴스 손질 도구")
    ap.add_argument("cmd", choices=["setup", "fetch", "sheet", "skim", "cuts", "hear", "earth", "qr", "phone"])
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
    if not x.src or (x.cmd in ("fetch", "sheet", "skim", "earth", "phone") and not x.out):
        ap.error("파일이나 주소를 적어요")
    if x.cmd == "fetch":
        return fetch(x.src, x.out)
    if x.cmd == "skim":
        return skim(x.src, x.out, x.a, x.b, x.every, x.cols)
    if x.cmd == "earth":
        return earth(x.src, x.out, x.a, x.b)
    if x.cmd == "qr":
        return qr(x.src, x.a, x.b)
    if x.b is None and x.cmd != "hear":
        x.b = float(run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", x.src]).stdout.strip() or 0)
    if x.cmd == "phone":
        return phone(x.src, x.out, x.b)
    if x.cmd == "sheet":
        return sheet(x.src, x.out, x.a, x.b, x.every, x.cols)
    if x.cmd == "cuts":
        return cuts(x.src, x.a, x.b)
    return hear(x.src, x.a, x.b, x.lang, x.model or ("large-v3-turbo" if x.lang == "ko" else "small"), x.words)


if __name__ == "__main__":
    sys.exit(main())
