#!/usr/bin/env python3
"""릴스 영상 검수 — 올리기 전에 반드시(운영자 12/10 '정상적으로 작동하는지 이상 없는지 검수하고 올려 줘').

  python3 automation/check_reel.py instagram/{키}/news_reel.mp4 [--end 2.5]

12/10 연준 편이 질문 구간 21초를 정지 화면으로 채워 '영상 멈춰 있어'(조회 4),
같은 날 상원 편은 조각 첫 1~3초 화면이 멈춰 있었다(소리는 맞아서 눈으로 놓침). 그래서 숫자로 본다:
  ① 세로 1080×1920 · 30fps 안팎 · 3~90초
  ② 소리 트랙이 있고 영상과 길이가 같다(0.3초 안)
  ③ 화면 멈춤 — 끝 화면(--end 초, 기본 2.5) 말고 1초 넘게 멈춘 곳이 없다
  ③' 정지 사진 + 천천히 확대 — 확대를 되돌려 맞춰 봐도 화면이 거의 안 변하는 구간이 2.5초 넘게 없다
     (12/10 연준 편 질문 구간이 이랬는데 ③ 은 통과했다. 영상 창 1080×900 을 2fps 로 보고, 0.996~1.012배 확대를 맞춘 뒤
      8×8 칸 중 가장 많이 변한 칸의 차이가 7 아래인 게 5번 이어지면 실패 — 실제 영상은 입·손이 움직여 8 위로 올라간다. numpy 필요)
  ③" 화면 빈틈 — 그림이 아예 없이 소리만 가는 곳이 0.15초 넘게 없다(앞 장면이 그대로 남아 멈춰 보인다).
     ③ 은 그려진 화면끼리만 견줘 이걸 못 본다(12/26 누텔라 편 초안 — 원본 조각이 짧아 0.4~0.9초씩 세 군데)
  ④ 검은 화면 — 0.5초 넘는 곳이 없다
  ⑤ 소리 끊김 — 끝 화면 말고 2초 넘게 조용한 곳이 없다(말·음악이 끊긴 곳)
  ⑥ 소리 크기 — 통합 음량 -20~-10 LUFS(인스타 기준 -14 안팎)
코드 0 = 통과, 1 = 문제(무엇이 몇 초에), 2 = 파일을 못 읽음.
"""
import argparse
import json
import re
import subprocess
import sys


def _run(args):
    return subprocess.run(args, capture_output=True, text=True)


def probe(path):
    r = _run(["ffprobe", "-v", "error", "-show_entries",
              "stream=codec_type,width,height,r_frame_rate,duration:format=duration", "-of", "json", path])
    if r.returncode:
        return None
    return json.loads(r.stdout)


def _filter_log(path, vf=None, af=None):
    args = ["ffmpeg", "-hide_banner", "-nostats", "-i", path]
    if vf:
        args += ["-map", "0:v:0", "-vf", vf]
    if af:
        args += ["-map", "0:a:0", "-af", af]
    args += ["-f", "null", "-"]
    return _run(args).stderr


def check(path, end=2.5):
    info = probe(path)
    if not info:
        return None, ["파일을 읽을 수 없어요"]
    probs = []
    dur = float(info["format"]["duration"])
    v = [s for s in info["streams"] if s["codec_type"] == "video"]
    a = [s for s in info["streams"] if s["codec_type"] == "audio"]
    if not v:
        return dur, ["영상 트랙이 없어요"]
    v = v[0]
    if (v.get("width"), v.get("height")) != (1080, 1920):
        probs.append(f"크기 {v.get('width')}×{v.get('height')} — 1080×1920 이어야 해요")
    num, den = (v.get("r_frame_rate") or "0/1").split("/")
    fps = float(num) / float(den or 1)
    if not 23 <= fps <= 61:
        probs.append(f"초당 화면 {fps:.1f} — 24~60 이어야 해요")
    if not 3 <= dur <= 90:
        probs.append(f"길이 {dur:.1f}초 — 3~90초")
    if not a:
        probs.append("소리 트랙이 없어요")
    else:
        ad = float(a[0].get("duration") or dur)
        vd = float(v.get("duration") or dur)
        if abs(ad - vd) > 0.3:
            probs.append(f"소리 {ad:.1f}초 · 영상 {vd:.1f}초 — 길이가 달라요(끝이 조용하거나 화면만 남음)")
    body_end = dur - end
    # ③ 화면 멈춤
    log = _filter_log(path, vf="freezedetect=n=0.001:d=1")
    starts = [float(x) for x in re.findall(r"freeze_start: ([\d.]+)", log)]
    durs = [float(x) for x in re.findall(r"freeze_duration: ([\d.]+)", log)]
    for i, s in enumerate(starts):
        d = durs[i] if i < len(durs) else dur - s
        if s < body_end - 0.2:
            probs.append(f"화면 멈춤 {s:.1f}~{s + d:.1f}초({d:.1f}초) — 정지 화면·자르기 문제")
    for s, e in frame_gaps(path):
        probs.append(f"화면 빈틈 {s:.1f}~{e:.1f}초({e - s:.1f}초) — 원본 조각이 짧아 그림이 없어요. 더 길게 받거나 구간 ss 를 앞당겨요")
    # ③' 정지 사진 + 천천히 확대
    runs = zoomed_still_runs(path, body_end)
    if runs is None:
        probs.append("정지 사진 검사를 못 했어요 — `python3 -m pip install numpy` 후 다시")
    for s, e in runs or []:
        probs.append(f"정지 사진(천천히 확대) {s:.1f}~{e:.1f}초 — 실제 움직이는 영상으로 바꾸기(RUNBOOK_NEWS_CLIP)")
    # ④ 검은 화면
    log = _filter_log(path, vf="blackdetect=d=0.5:pix_th=0.05")
    for s, e in re.findall(r"black_start:([\d.]+) black_end:([\d.]+)", log):
        probs.append(f"검은 화면 {float(s):.1f}~{float(e):.1f}초")
    if a:
        # ⑤ 소리 끊김
        log = _filter_log(path, af="silencedetect=noise=-50dB:d=2")
        ss = [float(x) for x in re.findall(r"silence_start: ([\d.]+)", log)]
        se = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", log)]
        for i, s in enumerate(ss):
            e = se[i] if i < len(se) else dur
            if s < body_end - 0.5:   # 끝 화면 바로 앞 0.5초 안의 쉼은 말이 끝난 자연스러운 쉼(12/11 청문회 편)
                probs.append(f"소리 끊김 {s:.1f}~{e:.1f}초")
        # ⑥ 음량
        log = _filter_log(path, af="ebur128")
        m = re.findall(r"I:\s+(-?[\d.]+) LUFS", log)
        if m:
            lufs = float(m[-1])
            if not -20 <= lufs <= -10:
                probs.append(f"음량 {lufs:.1f} LUFS — -20~-10 이어야 해요(인스타 -14 안팎)")
    return dur, probs


def frame_gaps(path, most=0.15):
    """영상 트랙에서 화면 사이가 most 초 넘게 벌어진 곳 [(시작, 끝)]. 화면을 풀지 않고 시각만 읽어 금방 끝난다."""
    out = _run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "packet=pts_time", "-of", "csv=p=0", path]).stdout
    ts = sorted(float(x.strip(",")) for x in out.split() if x.strip(",") not in ("", "N/A"))
    return [(x, y) for x, y in zip(ts, ts[1:]) if y - x > most]


def zoomed_still_runs(path, body_end, thr=7.0, need=5):
    try:
        import numpy as np
    except ImportError:
        return None
    W, H = 216, 180
    raw = _run_bytes(["ffmpeg", "-v", "error", "-i", path, "-vf", f"crop=1080:900:0:520,scale={W}:{H},fps=2,format=gray",
                      "-f", "rawvideo", "-"])
    a = np.frombuffer(raw, np.uint8)
    a = a[: len(a) // (W * H) * W * H].reshape(-1, H, W).astype(float)
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    cy, cx = (H - 1) / 2, (W - 1) / 2

    def zoom(img, z):
        sy, sx = cy + (yy - cy) / z, cx + (xx - cx) / z
        y0 = np.clip(np.floor(sy).astype(int), 0, H - 2)
        x0 = np.clip(np.floor(sx).astype(int), 0, W - 2)
        dy, dx = sy - y0, sx - x0
        return (img[y0, x0] * (1 - dy) * (1 - dx) + img[y0 + 1, x0] * dy * (1 - dx)
                + img[y0, x0 + 1] * (1 - dy) * dx + img[y0 + 1, x0 + 1] * dy * dx)
    still = []
    for i in range(len(a) - 1):
        best = 1e9
        for z in np.linspace(0.996, 1.012, 17):
            d = np.abs(zoom(a[i], z) - a[i + 1])[10:-10, 10:-10]
            h, w = d.shape
            bh, bw = h // 8, w // 8
            best = min(best, float(d[: bh * 8, : bw * 8].reshape(8, bh, 8, bw).mean(axis=(1, 3)).max()))
        still.append(best < thr)
    runs, st = [], None
    for i, s_ in enumerate(still + [False]):
        if s_ and st is None:
            st = i
        if not s_ and st is not None:
            if i - st >= need and st / 2 < body_end - 0.5:
                runs.append((st / 2, i / 2))
            st = None
    return runs


def _run_bytes(args):
    return subprocess.run(args, capture_output=True).stdout


def main(argv=None):
    ap = argparse.ArgumentParser(description="릴스 영상 검수(멈춤·검은 화면·소리 끊김·음량·크기)")
    ap.add_argument("video")
    ap.add_argument("--end", type=float, default=2.5, help="끝 화면(멈춰도 되는) 길이, 초")
    a = ap.parse_args(argv)
    dur, probs = check(a.video, a.end)
    if dur is None:
        print(f"✗ {a.video}: {probs[0]}")
        return 2
    if probs:
        print(f"✗ 검수 실패 {a.video} ({dur:.1f}초) — 고쳐서 다시:\n  " + "\n  ".join(probs))
        return 1
    print(f"✓ 검수 통과 {a.video} ({dur:.1f}초) — 멈춤·검은 화면·소리 끊김 없음, 음량·크기 정상")
    return 0


if __name__ == "__main__":
    sys.exit(main())
