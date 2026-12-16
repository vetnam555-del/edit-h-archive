#!/usr/bin/env python3
"""기사 릴스 — 우리 기사(출처 2곳 확인) + AI 장면 + 목소리 내레이션 + 후킹 자막 (2026-12-08~).

운영자 12/08: 정부 브리핑 영상 릴스가 '재미없다' → '그냥 기존 기사 써'. 방송사·신문사 영상은 저작권 신고 위험이라 쓰지 않고,
그날 뉴스레터 기사를 그대로 원고로 삼아 장면(힉스필드 AI, 9:16)마다 한 줄씩 읽는다.

  python3 automation/article_reel.py spec.json OUT_DIR

spec.json:
{
  "title": "\"20일에 600%\"<br><span class=a>믿었다가 6억</span>",   # 위 고정 후킹 제목(두 줄)
  "source": "출처 파이낸셜뉴스·SBS Biz(12.7) · 이미지 AI 생성 · EDIT H",
  "shots": [{"img": "s0.png", "voice": "stems/v1.mp3", "sub": "자막 html", "pad": 0.25}, …],   # 경로는 spec 폴더 기준
  "end": {"kicker": "그래서?", "big": "…", "small": "…"}
}
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import news_clip as nc  # noqa: E402  (page·render·ff·previews 를 같이 쓴다)


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True).stdout)


def build(spec, base, out):
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="areel_"))
    jobs = [
        (nc.page(1920, "<div style='position:absolute;inset:0;background:linear-gradient(180deg,rgba(13,12,10,.82) 0%,rgba(13,12,10,.35) 24%,"
                       "rgba(13,12,10,0) 38%,rgba(13,12,10,0) 52%,rgba(13,12,10,.55) 66%,rgba(13,12,10,.9) 100%)'></div>"
                       f"<div style='position:absolute;left:96px;right:96px;top:300px;text-align:center;font-weight:900;font-size:76px;"
                       f"line-height:1.12;letter-spacing:-0.045em;word-break:keep-all;text-shadow:0 4px 18px rgba(0,0,0,.6)'>{spec['title']}</div>"
                       f"<div style='position:absolute;left:96px;right:96px;top:1290px;text-align:center;font-weight:700;font-size:22px;color:#D8D3CA'>{spec['source']}</div>"),
         1920, tmp / "frame.png"),
    ]
    for i, sh in enumerate(spec["shots"]):
        jobs.append((nc.page(300, f"<div style='position:absolute;left:110px;right:150px;top:10px;text-align:center;font-weight:900;font-size:64px;"
                                  f"line-height:1.25;letter-spacing:-0.035em;word-break:keep-all;text-shadow:0 3px 14px rgba(0,0,0,.85)'>{sh['sub']}</div>"),
                     300, tmp / f"sub{i}.png"))
    e = spec["end"]
    jobs.append((nc.page(1920, f"<div style='position:absolute;left:96px;right:96px;top:505px;text-align:center'>"
                               f"<div style='font-weight:900;font-size:34px'>EDIT H<span class=a>.</span></div>"
                               f"<div style='margin-top:70px;font-weight:800;font-size:30px;color:{nc.ACC}'>{e['kicker']}</div>"
                               f"<div style='margin-top:16px;font-weight:900;font-size:76px;line-height:1.18;letter-spacing:-0.045em;word-break:keep-all'>{e['big']}</div>"
                               f"<div style='margin-top:30px;font-weight:600;font-size:36px;line-height:1.5;color:#CFCAC0;word-break:keep-all'>{e['small']}</div>"
                               f"<div style='margin-top:44px;border-top:2px solid #fff;padding-top:26px;font-weight:800;font-size:34px;line-height:1.45'>"
                               f"매일 아침 8시, 꼭 알아야 할 10가지<br><span style='color:#8E8A82;font-size:27px;font-weight:600'>프로필 링크에서 무료 구독</span></div></div>",
                         nc.BG), 1920, tmp / "end.png"))
    nc.render(jobs, tmp)

    segs = []
    for i, sh in enumerate(spec["shots"]):
        v = base / sh["voice"]
        pad = float(sh.get("pad", 0.25))
        d = round(dur(v) + pad, 3)
        frames = int(d * 30) + 1
        # 천천히 확대(1.00→1.08) — 장면마다 가운데로, 홀수 장은 위쪽으로 살짝
        yexpr = "ih/2-(ih/zoom/2)" if i % 2 == 0 else "(ih/2-(ih/zoom/2))*0.8"
        filt = (f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,scale=2160:3840,"
                f"zoompan=z='min(1.0+0.08*on/{frames},1.08)':x='iw/2-(iw/zoom/2)':y='{yexpr}':d={frames}:s=1080x1920:fps=30,"
                f"setsar=1[v];[v][1:v]overlay=0:0[a];[a][2:v]overlay=0:1060:enable='gte(t,0.05)'[b];[b]format=yuv420p[vo];"
                f"[3:a]adelay=120|120,apad,atrim=0:{d},aresample=48000,aformat=channel_layouts=stereo[ao]")
        sp = tmp / f"seg{i}.mp4"
        nc.ff("-loop", "1", "-i", str(base / sh["img"]), "-i", str(tmp / "frame.png"), "-i", str(tmp / f"sub{i}.png"), "-i", str(v),
              "-filter_complex", filt, "-map", "[vo]", "-map", "[ao]", "-t", f"{d}", "-r", "30",
              "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(sp))
        segs.append(sp)
    endv = tmp / "end.mp4"
    nc.ff("-loop", "1", "-i", str(tmp / "end.png"), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "2.5",
          "-vf", "format=yuv420p,fps=30", "-c:v", "libx264", "-crf", "17", "-c:a", "aac", "-b:a", "160k", "-shortest", str(endv))
    segs.append(endv)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    reel = out / "news_reel.mp4"
    nc.ff("-f", "concat", "-safe", "0", "-i", str(lst), "-af", "loudnorm=I=-15:TP=-1.5:LRA=11",
          "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(reel))
    return reel, dur(reel)


if __name__ == "__main__":
    sp = Path(sys.argv[1]).resolve()
    spec = json.loads(sp.read_text(encoding="utf-8"))
    out = Path(sys.argv[2])
    reel, d = build(spec, sp.parent, out)
    pv = nc.previews(reel, d, out, spec.get("phone_ui"))
    print(f"✓ {reel} {d:.1f}초 · 미리보기 {pv}")
