#!/usr/bin/env python3
"""뉴스 클립 릴스 만들기 (RUNBOOK_NEWS_CLIP.md 배치 v8 — 1.2배/1.35배).

공개 원본 영상(미국 정부 저작물·공공누리 1유형)의 구간을 잘라 제목·출처·자막을 얹고
끝 화면(2.5초)을 붙여 1080×1920 릴스 한 편과 확인 그림을 만든다.

  python3 automation/news_clip.py spec.json OUT_DIR

spec.json:
{
  "src": "https://…/video.mp4",           # mp4·m3u8 주소나 파일
  "zoom": 1.2,                            # 1.2 또는 1.35
  "title": "평균 자산 5.9억,<br><span class=a>우리 집은?</span>",
  "source": "국가데이터처 브리핑(공공누리 1유형) · 2026.12.3 · 편집 EDIT H",
  "segs": [{"ss": 52.4, "du": 9.2,
            "subs": [{"who": "국가데이터처", "html": "가구 평균 자산<br><span class=a>5억 9,478만 원</span>", "a": 0, "z": 9.2}]}],
  "end": {"kicker": "그래서?", "big": "…", "small": "…"}
}
자막 html 의 줄은 직접 <br> 로 나누고, 붙어야 할 말은 &nbsp; 로 묶는다(RUNBOOK_NEWS_CLIP).

구간 안에 끼우기(12/18~, 운영자 '영상 소스를 가져와서 풍부하게') — 말소리는 원본 그대로 이어지고 그림만 바뀐다
(소리를 끊거나 정지 화면을 넣으면 check_reel 이 막는다):
  "cuts":  [{"src": "https://…/broll.mp4", "ss": 3.0, "a": 4.0, "z": 7.5, "credit": "영상: Pexels · 작가명"}]
           a~z 동안 영상 창을 다른 영상(B-roll·CC BY 유튜브 등)으로 바꾼다. src 는 mp4 주소나 파일, ss 는 그 영상의 시작 초.
  "cards": [{"html": "<span class=a>5억 9,478만</span><br>가구 평균 자산", "a": 10.0, "z": 12.5}]
           a~z 동안 영상 창 위에 숫자 그래픽을 반투명으로 얹는다(밑 영상이 비쳐 움직임이 남는다). 3초 안쪽 권장.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

# GitHub Actions(news-clip.yml)에서는 EDITH_CLIP_FONT 로 받은 글꼴 경로를 준다(12/18~ 릴스 빌드를 Actions 로 옮김).
FONT = "file://" + os.environ.get("EDITH_CLIP_FONT", "/root/.cache/edit-h-fonts/PretendardVariable.woff2")
BG = "#0D0C0A"
ACC = "#FF5233"
# 배치(영상 기준 1080×1920): zoom → (제목 top, 출처 y, 영상 y, 자막 y)
LAYOUT = {1.0: (455, 635, 687, 1315), 1.2: (395, 575, 627, 1376), 1.35: (350, 530, 582, 1422)}

HEAD = ("<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
        "@font-face{font-family:'Pretendard';font-weight:45 920;src:url('%s') format('woff2-variations');}"
        "*{margin:0;box-sizing:border-box}html,body{background:transparent;font-family:Pretendard,sans-serif;"
        "color:#fff;letter-spacing:-0.02em;-webkit-font-smoothing:antialiased}.a{color:%s}"
        "body{width:1080px;height:%dpx;position:relative;background:%s}</style></head><body>%s</body></html>")


def page(h, body, bg="transparent"):
    return HEAD % (FONT, ACC, h, bg, body)


def run(cmd):
    subprocess.run(cmd, check=True)


def ff(*a):
    run(["ffmpeg", "-loglevel", "error", "-y", *a])


def render(jobs, tmp):
    """jobs: [(html, height, out_png)] — Playwright 로 투명 PNG."""
    spec = tmp / "render.json"
    files = []
    for i, (html, h, out) in enumerate(jobs):
        f = tmp / f"r{i}.html"
        f.write_text(html, encoding="utf-8")
        files.append({"html": str(f), "h": h, "out": str(out)})
    spec.write_text(json.dumps(files))
    js = """
const {chromium}=require('playwright');const fs=require('fs');
(async()=>{const b=await chromium.launch();const p=await b.newPage({viewport:{width:1080,height:1920}});
for(const j of JSON.parse(fs.readFileSync(process.argv[2]))){await p.setViewportSize({width:1080,height:j.h});
await p.goto('file://'+j.html);await p.evaluate(()=>document.fonts.ready);
await p.screenshot({path:j.out,omitBackground:true,clip:{x:0,y:0,width:1080,height:j.h}});}
await b.close();})();"""
    jf = tmp / "render.js"
    jf.write_text(js)
    run(["node", str(jf), str(spec)])


def build(spec, out):
    out.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix="nclip_"))
    k = float(spec.get("zoom", 1.2))
    ty, sy, vy, suby = LAYOUT[k]
    w = int(1080 * k) // 2 * 2
    h = int(608 * k) // 2 * 2
    jobs = [
        (page(200, f"<div style='position:absolute;left:96px;right:96px;top:15px;text-align:center;font-weight:900;"
                   f"font-size:70px;line-height:1.12;letter-spacing:-0.045em;word-break:keep-all'>{spec['title']}</div>"),
         200, tmp / "top.png"),
        (page(40, f"<div style='position:absolute;left:96px;right:96px;top:4px;text-align:center;font-weight:700;"
                  f"font-size:22px;color:#9A958A'>{spec['source']}</div>"), 40, tmp / "src.png"),
    ]
    subs = []
    for si, sg in enumerate(spec["segs"]):
        for ui, sb in enumerate(sg["subs"]):
            p = tmp / f"sub_{si}_{ui}.png"
            if sb.get("q"):   # 기자 질문 — 주황 상자(12/08 운영자 '젠슨 황처럼 재미있게' — 묻고 답하는 구도가 보이게)
                who = (f"<div style='display:inline-block;background:{ACC};color:#fff;font-weight:900;font-size:28px;"
                       f"padding:4px 14px;border-radius:6px'>Q · {sb['who']}</div>")
            else:
                who = f"<div style='font-weight:800;font-size:28px;color:{ACC}'>{sb['who']}</div>" if sb.get("who") else ""
            size = int(spec.get("sub_size", 56))
            jobs.append((page(300, f"<div style='position:absolute;left:120px;right:140px;top:6px;text-align:center'>{who}"
                                   f"<div style='margin-top:6px;font-weight:800;font-size:{size}px;line-height:1.28;"
                                   f"letter-spacing:-0.03em;word-break:keep-all'>{sb['html']}</div></div>"), 300, p))
            subs.append((si, sb["a"], sb["z"], p))
        for ci, c in enumerate(sg.get("cuts", [])):
            if c.get("credit"):
                jobs.append((page(40, f"<div style='position:absolute;right:24px;top:4px;font-weight:700;font-size:22px;"
                                      f"color:#fff;opacity:.85;text-shadow:0 1px 3px #000'>{c['credit']}</div>"), 40, tmp / f"cr_{si}_{ci}.png"))
        for ci, c in enumerate(sg.get("cards", [])):
            ch = int(608 * k) // 2 * 2
            jobs.append((page(ch, f"<div style='position:absolute;inset:0;background:rgba(13,12,10,.80);display:flex;align-items:center;"
                                  f"justify-content:center;text-align:center;padding:0 90px'><div style='font-weight:900;font-size:84px;"
                                  f"line-height:1.15;letter-spacing:-0.045em;word-break:keep-all'>{c['html']}</div></div>"), ch, tmp / f"cd_{si}_{ci}.png"))
    e = spec["end"]
    jobs.append((page(1920, f"<div style='position:absolute;left:96px;right:96px;top:505px;text-align:center'>"
                            f"<div style='font-weight:900;font-size:34px'>EDIT H<span class=a>.</span></div>"
                            f"<div style='margin-top:70px;font-weight:800;font-size:30px;color:{ACC}'>{e['kicker']}</div>"
                            f"<div style='margin-top:16px;font-weight:900;font-size:76px;line-height:1.18;letter-spacing:-0.045em;word-break:keep-all'>{e['big']}</div>"
                            f"<div style='margin-top:30px;font-weight:600;font-size:36px;line-height:1.5;color:#CFCAC0;word-break:keep-all'>{e['small']}</div>"
                            f"<div style='margin-top:44px;border-top:2px solid #fff;padding-top:26px;font-weight:800;font-size:34px;line-height:1.45'>"
                            f"매일 아침 8시, 꼭 알아야 할 10가지<br><span style='color:#8E8A82;font-size:27px;font-weight:600'>프로필 링크에서 무료 구독</span></div></div>",
                      BG), 1920, tmp / "end.png"))
    render(jobs, tmp)

    segs = []
    for si, sg in enumerate(spec["segs"]):
        ss, du = float(sg["ss"]), float(sg["du"])
        pre = max(0.0, ss - 5)
        win = tmp / f"win{si}.mp4"
        ff("-ss", f"{pre:.3f}", "-i", spec["src"], "-t", f"{du + 10:.3f}", "-c", "copy", str(win))
        st = ss - pre
        mine = [s for s in subs if s[0] == si]
        ins = ["-i", str(win), "-i", str(tmp / "top.png"), "-i", str(tmp / "src.png")]
        filt = (f"[0:v]trim=start={st:.3f}:duration={du:.3f},setpts=PTS-STARTPTS,scale={w}:{h},crop=1080:{h}:(iw-1080)/2:0,"
                f"setsar=1,fps=30[v];color=c=0x0D0C0A:s=1080x1920:d={du:.3f}:r=30[bg];[bg][v]overlay=0:{vy}:shortest=1[b0];"
                f"[b0][1:v]overlay=0:{ty - 15}[b1];[b1][2:v]overlay=0:{sy}[b2]")
        last, i = "b2", 3
        for ci, c in enumerate(sg.get("cuts", [])):   # 그림만 바꾸기 — 소리는 [0:a] 그대로
            a, z = float(c["a"]), float(c["z"])
            ins += ["-ss", f"{float(c.get('ss', 0)):.3f}", "-t", f"{z - a + 0.5:.3f}", "-i", str(c["src"])]
            filt += (f";[{i}:v]scale={w}:{h}:force_original_aspect_ratio=increase,crop=1080:{h},setsar=1,fps=30,"
                     f"setpts=PTS-STARTPTS+{a:.3f}/TB[c{i}];[{last}][c{i}]overlay=0:{vy}:enable='between(t,{a},{z})':eof_action=pass[k{i}]")
            last, i = f"k{i}", i + 1
            if c.get("credit"):
                ins += ["-i", str(tmp / f"cr_{si}_{ci}.png")]
                filt += f";[{last}][{i}:v]overlay=0:{vy + h - 46}:enable='between(t,{a},{z})'[k{i}]"
                last, i = f"k{i}", i + 1
        for ci, c in enumerate(sg.get("cards", [])):  # 숫자 그래픽 — 반투명이라 밑 영상 움직임이 남는다
            ins += ["-i", str(tmp / f"cd_{si}_{ci}.png")]
            filt += f";[{last}][{i}:v]overlay=0:{vy}:enable='between(t,{c['a']},{c['z']})'[k{i}]"
            last, i = f"k{i}", i + 1
        for _, a, z, p in mine:
            ins += ["-i", str(p)]
            filt += f";[{last}][{i}:v]overlay=0:{suby}:enable='between(t,{a},{z})'[o{i}]"
            last, i = f"o{i}", i + 1
        filt += (f";[{last}]format=yuv420p[vo];[0:a]atrim=start={st:.3f}:duration={du:.3f},asetpts=PTS-STARTPTS,"
                 f"afade=t=in:st=0:d=0.05,afade=t=out:st={du - 0.2:.3f}:d=0.2,aresample=48000[ao]")
        sp = tmp / f"seg_{si}.mp4"
        ff(*ins, "-filter_complex", filt, "-map", "[vo]", "-map", "[ao]", "-t", f"{du:.3f}", "-r", "30",
           "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2", str(sp))
        segs.append(sp)
    endv = tmp / "seg_end.mp4"
    ff("-loop", "1", "-i", str(tmp / "end.png"), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "2.5",
       "-vf", "format=yuv420p,fps=30", "-c:v", "libx264", "-crf", "17", "-c:a", "aac", "-b:a", "160k", "-shortest", str(endv))
    segs.append(endv)
    lst = tmp / "list.txt"
    lst.write_text("".join(f"file '{s}'\n" for s in segs))
    reel = out / "news_reel.mp4"
    ff("-f", "concat", "-safe", "0", "-i", str(lst), "-af", "loudnorm=I=-15:TP=-1.5:LRA=11",
       "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-ar", "48000", str(reel))  # loudnorm 은 96k 로 올려 버린다
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(reel)],
                               capture_output=True, text=True).stdout)
    return reel, dur, tmp


def previews(reel, dur, out, phone_ui=None):
    """0.5초 + 자막 구간 몇 곳 + 끝 화면 → 휴대폰처럼 보기(좌우 자름·인스타 버튼)."""
    ts = [0.5] + [round(dur * f, 1) for f in (0.3, 0.55, 0.8)] + [round(dur - 1.0, 1)]
    phs = []
    for t in ts:
        fr = out / f"_fr_{t}.png"
        ph = out / f"_ph_{t}.png"
        ff("-ss", str(t), "-i", str(reel), "-frames:v", "1", str(fr))
        if phone_ui and Path(phone_ui).exists():
            ff("-f", "lavfi", "-i", "color=c=black:s=920x2000", "-i", str(fr), "-i", str(phone_ui), "-frames:v", "1",
               "-filter_complex", "[1:v]scale=1016:1807,crop=920:1807:48:0[v];[0:v][v]overlay=0:17[a];[a][2:v]overlay=0:0,scale=300:-1", str(ph))
        else:
            ff("-i", str(fr), "-vf", "scale=300:-1", str(ph))
        phs.append(ph)
    pv = out / "phone_preview.png"
    n = len(phs)
    filt = "".join(f"[{i}]pad=iw+8:ih:0:0:white[p{i}];" for i in range(n - 1)) + "".join(f"[p{i}]" for i in range(n - 1)) + f"[{n - 1}]hstack={n}"
    ff(*sum((["-i", str(p)] for p in phs), []), "-filter_complex", filt, str(pv))
    for p in out.glob("_*.png"):
        p.unlink()
    return pv


if __name__ == "__main__":
    spec = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    out = Path(sys.argv[2])
    reel, dur, tmp = build(spec, out)
    pv = previews(reel, dur, out, spec.get("phone_ui"))
    print(f"✓ {reel} {dur:.1f}초 · 미리보기 {pv}")
    # 운영자 12/10 '정상적으로 작동하는지 이상 없는지 검수하고 올려 줘' — 멈춤·정지 사진·검은 화면·소리 끊김·음량
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_reel  # noqa: E402
    sys.exit(check_reel.main([str(reel)]))
