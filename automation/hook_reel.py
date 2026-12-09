#!/usr/bin/env python3
"""훅 릴스 — 꽉 찬 장면 + 작은 태그 + 굵은 두 줄 제목, 목소리 없이 음악만 (2026-12-09~).

운영자 12/09 00:54 '이 계정 참고해서 릴스 만들어'(미래코드 릴스 탭 캡처 — 꽉 찬 영화 같은 장면,
왼쪽 아래 노란 태그 'AI ISSUE', 그 아래 흰 굵은 두 줄 '…끝.'). 우리 목소리는 넣지 않는다(12/08 '우리 목소리 하지 마').
장면마다 제목 두 줄이 바뀌며 이야기가 이어지고, 천천히 확대된다. 첫 장면이 곧 피드 표지.

  python3.13 automation/hook_reel.py spec.json OUT_DIR

spec.json (경로는 spec 폴더 기준):
{
  "tag": "SECURITY ISSUE",
  "source": "출처 동아일보·한겨레(12.8) · 이미지 AI 생성",
  "music": "../../automation/pilots/ai_reel/2026-10-31/stems/m1_chase.m4a", "music_ss": 1.7,
  "scenes": [{"img": "src/s3.jpg", "text": "606만 명 털린 페이코,<br>내 정보도 나갔을까.", "sec": 3.4, "y": 0.5}, …],
  "end": {"kicker": "…", "big": "…", "small": "…"}
}
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import news_clip as nc  # noqa: E402

TAG_BG = "#FFC83D"


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True).stdout)


def overlay_html(spec, text):
    # 아래쪽 어둡게 → 태그 → 두 줄 제목 → 출처. 인스타 오른쪽 버튼(x>930)·아래 캡션(y>1560)을 피한다.
    return nc.page(1920,
        "<div style='position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.35) 0%,rgba(0,0,0,0) 14%,"
        "rgba(0,0,0,0) 44%,rgba(0,0,0,.55) 60%,rgba(0,0,0,.88) 78%,rgba(0,0,0,.92) 100%)'></div>"
        "<div style='position:absolute;left:92px;top:250px;font-weight:900;font-size:34px;letter-spacing:-0.02em;"
        "text-shadow:0 2px 10px rgba(0,0,0,.6)'>EDIT H<span class=a>.</span></div>"
        f"<div style='position:absolute;left:92px;right:190px;top:1150px'>"
        f"<span style='display:inline-block;background:{TAG_BG};color:#111;font-weight:900;font-size:24px;"
        f"padding:5px 12px 4px;border-radius:4px;letter-spacing:0'>{spec['tag']}</span>"
        f"<div style='margin-top:20px;font-weight:900;font-size:64px;line-height:1.2;letter-spacing:-0.05em;"
        f"word-break:keep-all;text-shadow:0 3px 16px rgba(0,0,0,.7)'>{text}</div>"
        f"<div style='margin-top:22px;font-weight:600;font-size:22px;color:#BDB8AE'>{spec['source']}</div></div>")


def build(spec, base, out):
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="hreel_"))
    jobs = [(overlay_html(spec, sc["text"]), 1920, tmp / f"ov{i}.png") for i, sc in enumerate(spec["scenes"])]
    e = spec["end"]
    jobs.append((nc.page(1920, f"<div style='position:absolute;left:96px;right:96px;top:520px;text-align:center'>"
                               f"<div style='font-weight:900;font-size:34px'>EDIT H<span class=a>.</span></div>"
                               f"<div style='margin-top:70px;font-weight:800;font-size:30px;color:{TAG_BG}'>{e['kicker']}</div>"
                               f"<div style='margin-top:16px;font-weight:900;font-size:72px;line-height:1.2;letter-spacing:-0.045em;word-break:keep-all'>{e['big']}</div>"
                               f"<div style='margin-top:30px;font-weight:600;font-size:34px;line-height:1.5;color:#CFCAC0;word-break:keep-all'>{e['small']}</div>"
                               f"<div style='margin-top:44px;border-top:2px solid #fff;padding-top:26px;font-weight:800;font-size:34px;line-height:1.45'>"
                               f"매일 아침 8시, 꼭 알아야 할 10가지<br><span style='color:#8E8A82;font-size:27px;font-weight:600'>프로필 링크에서 무료 구독</span></div></div>",
                         nc.BG), 1920, tmp / "end.png"))
    nc.render(jobs, tmp)

    segs = []
    for i, sc in enumerate(spec["scenes"]):
        d = float(sc.get("sec", 3.4))
        frames = int(d * 30) + 1
        z0, z1 = sc.get("zoom", [1.0, 1.08])
        yf = float(sc.get("y", 0.5))
        filt = (f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,scale=2160:3840,"
                f"zoompan=z='{z0}+({z1}-{z0})*on/{frames}':x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*{yf}':d={frames}:s=1080x1920:fps=30,"
                f"setsar=1[v];[v][1:v]overlay=0:0,format=yuv420p[vo]")
        sp = tmp / f"seg{i}.mp4"
        nc.ff("-loop", "1", "-i", str(base / sc["img"]), "-i", str(tmp / f"ov{i}.png"),
              "-filter_complex", filt, "-map", "[vo]", "-t", f"{d}", "-r", "30",
              "-c:v", "libx264", "-preset", "medium", "-crf", "17", str(sp))
        segs.append(sp)
    endv = tmp / "end.mp4"
    nc.ff("-loop", "1", "-i", str(tmp / "end.png"), "-t", str(spec.get("end_sec", 2.8)),
          "-vf", "format=yuv420p,fps=30", "-c:v", "libx264", "-crf", "17", str(endv))
    segs.append(endv)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    silent = tmp / "silent.mp4"
    nc.ff("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(silent))
    total = dur(silent)
    reel = out / "news_reel.mp4"
    m = base / spec["music"]
    if dur(m) - float(spec.get("music_ss", 0)) < total:   # 12/09 — 6초짜리 곡을 써서 4.3초 뒤 소리가 끊긴 일
        raise SystemExit(f"음악이 영상보다 짧다: {m.name} {dur(m):.1f}초(시작 {spec.get('music_ss', 0)}) < 영상 {total:.1f}초 — assets/music 의 75초 곡을 쓴다")
    nc.ff("-i", str(silent), "-ss", str(spec.get("music_ss", 0)), "-i", str(m),
          "-filter_complex", f"[1:a]atrim=0:{total},asetpts=PTS-STARTPTS,afade=t=out:st={total - 1.2}:d=1.2,"
                             f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[a]",
          "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-t", f"{total}", str(reel))
    return reel, dur(reel)


if __name__ == "__main__":
    sp = Path(sys.argv[1]).resolve()
    spec = json.loads(sp.read_text(encoding="utf-8"))
    out = Path(sys.argv[2])
    reel, d = build(spec, sp.parent, out)
    st = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration", "-of", "csv=p=0", str(reel)],
                        capture_output=True, text=True).stdout.strip()
    if not st or abs(float(st) - d) > 0.3:
        raise SystemExit(f"소리 길이 {st or 0}초가 영상 {d:.1f}초와 다르다 — 음악·자막을 다시 본다")
    pv = nc.previews(reel, d, out, spec.get("phone_ui"))
    print(f"✓ {reel} {d:.1f}초 · 미리보기 {pv}")
