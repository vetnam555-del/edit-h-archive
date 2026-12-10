#!/usr/bin/env python3
"""창 릴스 — 미래코드(mirae_code) 릴스 틀 그대로 (2026-12-09~).

12/09 운영자 '저 계정 직접 들어가서 봐 봐' → 스레드 공개 화면(threads.com/@mirae_code)에서 최근 16편 영상을 받아 프레임·음성을 뜯어봤다
(automation/references.md '레퍼런스 — mirae_code' 12/09 분석). 모든 편이 같은 틀이다:
  검은 바탕 · 위 가운데 노란 테두리 딱지(TECH ISSUE) · 제목 두 줄(윗줄 가는 글씨 + 아랫줄 굵은 글씨, 마침표) · 작은 출처 줄
  · 가운데 큰 창에 영상(2~5초마다 컷) · 창 아래 한 줄 자막(말하듯 짧게, 2~3초마다 바뀜) · 끝까지 제목 고정.
인스타 아래 캡션(약 y 1680~)·오른쪽 버튼(x 930~)을 피하려고 미래코드보다 조금 위로 올렸다.

  python3.13 automation/window_reel.py spec.json OUT_DIR

spec.json (경로는 spec 폴더 기준):
{
  "tag": "SECURITY ISSUE", "title1": "페이코 606만 명,", "title2": "내 정보도 털렸을까.", "source": "동아일보·한겨레·파이낸셜뉴스",
  "music": "...m4a", "music_ss": 1.7,
  "cuts": [{"img": "src/s3.jpg", "sec": 4.6, "y": 0.4, "zoom": [1.0, 1.12], "badge": "AI 생성 이미지"}, …],  # 창 안 그림(차례대로) · badge 는 창 오른쪽 아래 작은 표시
  "subs": [{"sec": 2.4, "text": "혹시 휴대폰에 <b>페이코</b> 깔려 있나요?"}, …],       # 자막(차례대로, cuts 합과 같은 길이)
  "end": {"kicker": "…", "big": "…", "small": "…"}, "end_sec": 2.8
}
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import news_clip as nc  # noqa: E402

YEL = "#F5C542"
WIN_Y, WIN_H = 520, 1000        # 창(가로 1080 꽉) 위치·높이
SUB_Y = 1546                    # 자막 윗변 — 인스타 캡션(약 1680~) 위


def dur(p):
    return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                                capture_output=True, text=True).stdout)


def frame_html(spec):
    return nc.page(1920,
        f"<div style='position:absolute;left:0;right:0;top:236px;text-align:center'>"
        f"<span style='display:inline-block;border:2px solid {YEL};color:{YEL};font-weight:800;font-size:22px;"
        f"padding:5px 18px 4px;border-radius:999px;letter-spacing:0.02em'>{spec['tag']}</span></div>"
        f"<div style='position:absolute;left:60px;right:60px;top:292px;text-align:center;word-break:keep-all'>"
        f"<div style='font-weight:400;font-size:60px;line-height:1.18;letter-spacing:-0.04em'>{spec['title1']}</div>"
        f"<div style='font-weight:900;font-size:66px;line-height:1.18;letter-spacing:-0.05em'>{spec['title2']}</div>"
        f"<div style='margin-top:16px;font-weight:500;font-size:24px;color:#9A968E'>{spec['source']}</div></div>",
        "#000")


def sub_html(text):
    return nc.page(200, f"<div style='position:absolute;left:110px;right:110px;top:0;text-align:center;font-weight:800;"
                        f"font-size:46px;line-height:1.3;letter-spacing:-0.035em;word-break:keep-all'>{text}</div>")


def build(spec, base, out):
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="wreel_"))
    e = spec["end"]
    jobs = [(frame_html(spec), 1920, tmp / "frame.png")]
    jobs += [(sub_html(s["text"]), 200, tmp / f"sub{i}.png") for i, s in enumerate(spec["subs"])]
    jobs.append((nc.page(1920, f"<div style='position:absolute;left:96px;right:96px;top:540px;text-align:center'>"
                               f"<div style='font-weight:900;font-size:34px'>EDIT H<span class=a>.</span></div>"
                               f"<div style='margin-top:70px;font-weight:800;font-size:30px;color:{YEL}'>{e['kicker']}</div>"
                               f"<div style='margin-top:16px;font-weight:900;font-size:70px;line-height:1.2;letter-spacing:-0.045em;word-break:keep-all'>{e['big']}</div>"
                               f"<div style='margin-top:30px;font-weight:600;font-size:34px;line-height:1.5;color:#CFCAC0;word-break:keep-all'>{e['small']}</div>"
                               f"<div style='margin-top:44px;border-top:2px solid #fff;padding-top:26px;font-weight:800;font-size:34px;line-height:1.45'>"
                               f"매일 아침 8시, 꼭 알아야 할 10가지<br><span style='color:#8E8A82;font-size:27px;font-weight:600'>프로필 링크에서 무료 구독</span></div></div>",
                         "#000"), 1920, tmp / "end.png"))
    badges = sorted({c['badge'] for c in spec['cuts'] if c.get('badge')})   # 창 왼쪽 아래 작은 표시('AI 생성 이미지'·'자료 사진' — 오른쪽은 인스타 버튼에 가린다)
    for k, b in enumerate(badges):
        jobs.append((nc.page(60, f"<div style='position:absolute;left:64px;bottom:12px;background:rgba(0,0,0,.62);color:#E8E4DC;"
                                 f"font-weight:700;font-size:22px;padding:5px 12px;border-radius:6px'>{b}</div>"), 60, tmp / f'badge{k}.png'))
    nc.render(jobs, tmp)

    # 1) 창 영상: 그림마다 천천히 확대(1080×WIN_H)
    parts = []
    for i, c in enumerate(spec["cuts"]):
        d = float(c["sec"])
        frames = int(round(d * 30))
        z0, z1 = c.get("zoom", [1.0, 1.08])
        yf = float(c.get("y", 0.5))
        p = tmp / f"cut{i}.mp4"
        nc.ff("-loop", "1", "-i", str(base / c["img"]), "-filter_complex",
              f"[0:v]scale=1080:{WIN_H}:force_original_aspect_ratio=increase,crop=1080:{WIN_H}:0:'(ih-{WIN_H})*{yf}',"
              f"scale=2160:{WIN_H * 2},zoompan=z='{z0}+({z1}-{z0})*on/{frames}':x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*{yf}':"
              f"d={frames}:s=1080x{WIN_H}:fps=30,setsar=1,format=yuv420p[v]",
              "-map", "[v]", "-frames:v", str(frames), "-c:v", "libx264", "-preset", "medium", "-crf", "16", str(p))
        parts.append(p)
    lst = tmp / "cuts.txt"
    lst.write_text("".join(f"file '{p}'\n" for p in parts))
    win = tmp / "win.mp4"
    nc.ff("-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(win))
    total = dur(win)

    # 2) 바탕 + 창 + 자막(시간 순서대로 켜고 끈다)
    ins = ["-loop", "1", "-t", f"{total}", "-i", str(tmp / "frame.png"), "-i", str(win)]
    filt = f"[0:v][1:v]overlay=0:{WIN_Y}[b0]"
    t = 0.0
    for i, s in enumerate(spec["subs"]):
        ins += ["-i", str(tmp / f"sub{i}.png")]
        t1 = t + float(s["sec"])
        filt += f";[b{i}][{i + 2}:v]overlay=0:{SUB_Y}:enable='between(t,{t:.3f},{t1 - 0.001:.3f})'[b{i + 1}]"
        t = t1
    n = len(spec["subs"])
    last, k_in, t = f"b{n}", n + 2, 0.0
    for i, c in enumerate(spec["cuts"]):
        t1 = t + float(c["sec"])
        if c.get("badge"):
            ins += ["-i", str(tmp / f"badge{badges.index(c['badge'])}.png")]
            filt += f";[{last}][{k_in}:v]overlay=0:{WIN_Y + WIN_H - 60}:enable='between(t,{t:.3f},{t1 - 0.001:.3f})'[g{i}]"
            last, k_in = f"g{i}", k_in + 1
        t = t1
    filt += f";[{last}]format=yuv420p,fps=30[vo]"
    body = tmp / "body.mp4"
    nc.ff(*ins, "-filter_complex", filt, "-map", "[vo]", "-t", f"{total}", "-c:v", "libx264", "-preset", "medium", "-crf", "17", str(body))

    endv = tmp / "end.mp4"
    nc.ff("-loop", "1", "-i", str(tmp / "end.png"), "-t", str(spec.get("end_sec", 2.8)),
          "-vf", "format=yuv420p,fps=30", "-c:v", "libx264", "-crf", "17", str(endv))
    lst2 = tmp / "all.txt"
    lst2.write_text(f"file '{body}'\nfile '{endv}'\n")
    silent = tmp / "silent.mp4"
    nc.ff("-f", "concat", "-safe", "0", "-i", str(lst2), "-c", "copy", str(silent))
    whole = dur(silent)
    music = base / spec["music"]
    if dur(music) - float(spec.get("music_ss", 0)) < whole:   # 12/09 — 6초짜리 곡을 써서 4.3초 뒤 소리가 끊긴 일
        raise SystemExit(f"음악이 영상보다 짧다: {music.name} {dur(music):.1f}초(시작 {spec.get('music_ss', 0)}) < 영상 {whole:.1f}초 — assets/music 의 75초 곡을 쓴다")
    reel = out / "news_reel.mp4"
    nc.ff("-i", str(silent), "-ss", str(spec.get("music_ss", 0)), "-i", str(music),
          "-filter_complex", f"[1:a]atrim=0:{whole},asetpts=PTS-STARTPTS,afade=t=out:st={whole - 1.5}:d=1.5,"
                             f"loudnorm=I=-16:TP=-1.5:LRA=11,aresample=48000,aformat=channel_layouts=stereo[a]",
          "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-t", f"{whole}", str(reel))
    return reel, dur(reel), total, sum(float(s["sec"]) for s in spec["subs"])


if __name__ == "__main__":
    sp = Path(sys.argv[1]).resolve()
    spec = json.loads(sp.read_text(encoding="utf-8"))
    out = Path(sys.argv[2])
    reel, d, win_len, sub_len = build(spec, sp.parent, out)
    if abs(win_len - sub_len) > 0.2:
        print(f"! 창 길이 {win_len:.1f}초와 자막 길이 {sub_len:.1f}초가 다르다 — cuts·subs 의 sec 합을 맞춘다")
    st = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=duration", "-of", "csv=p=0", str(reel)],
                        capture_output=True, text=True).stdout.strip()
    if not st or abs(float(st) - d) > 0.3:
        raise SystemExit(f"소리 길이 {st or 0}초가 영상 {d:.1f}초와 다르다 — 음악·자막을 다시 본다")
    pv = nc.previews(reel, d, out, spec.get("phone_ui"))
    print(f"✓ {reel} {d:.1f}초 · 미리보기 {pv}")
