"""세로 스토리(1080×1920) — 소개 게시물·저녁 게시용 '사진과 글' 양식 + 검수(2026-12-23 운영자 '스토리 이미지 사이즈 안맞는다 검수좀하고 올려').

story/ 가 없으면 post_instagram 이 3:4 카드 표지를 스토리로 올리고, 인스타가 좌우를 잘라 제목 앞 글자가 사라진다(12/23 17:37 소개 게시물).
그래서 게시물을 만들 때 스토리도 같이 만들고, 글자가 화면 밖이나 인스타 버튼 밑으로 들어가면 멈춘다.
"""
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from edith import voice  # noqa: E402
from edith.fonts import font_css  # noqa: E402
from edith.plain_cards import K_INK, K_TEXT  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
W, H = 1080, 1920
SAFE = (64, 250, W - 64, H - 330)      # 왼쪽·위·오른쪽·아래 — 위는 계정 줄, 아래는 답장 칸이 덮는다
PHOTO_H = 810                          # 4:3 사진이 잘리지 않는 높이(1080×810)

_JS = r"""
const {chromium}=require('playwright');(async()=>{const jobs=JSON.parse(process.argv[1]);const b=await chromium.launch({args:['--allow-file-access-from-files']});
const out=[];for(const j of jobs){const p=await b.newPage({viewport:{width:1080,height:1920},deviceScaleFactor:1});await p.goto('file://'+j.html);
await p.evaluate(()=>document.fonts.ready);await p.waitForTimeout(400);
const r=await p.evaluate(()=>({w:document.documentElement.scrollWidth,h:document.documentElement.scrollHeight,font:[...document.fonts].some(f=>f.status==='loaded'&&/Pretendard/.test(f.family)),
 boxes:[...document.querySelectorAll('[data-t]')].map(e=>{const g=document.createRange();g.selectNodeContents(e);const q=g.getBoundingClientRect();return [e.textContent.slice(0,14),q.left,q.top,q.right,q.bottom].map(x=>typeof x==='number'?Math.round(x):x)})}));
await p.screenshot({path:j.out,type:'jpeg',quality:92});out.push({out:j.out,...r});await p.close();}
await b.close();console.log(JSON.stringify(out));})();
"""


def _t(s):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>&nbsp;", html.escape(voice.smart(str(s)), quote=False)).replace("\n", "<br>")


def frame(x, first):
    uri = (ROOT / x["photo"]).resolve().as_uri()
    mark = "EDIT H<span style='color:#FF5233'>.</span>"
    if first:   # 3:4 표지 사진을 너비에 맞춰 통째로 — 좌우를 자르지 않는다
        body = (f"<div style=\"position:absolute;inset:0;background:#100F0D url('{uri}') center top/100% auto no-repeat\"></div>"
                "<div style='position:absolute;inset:0;background:linear-gradient(180deg,rgba(16,15,13,.28) 0,rgba(16,15,13,0) 220px,rgba(16,15,13,0) 820px,rgba(16,15,13,.78) 1160px,#100F0D 1430px)'></div>"
                f"<div style='position:absolute;left:72px;right:72px;bottom:{H - SAFE[3] + 20}px;color:#fff'>"
                f"<div data-t style='font-weight:600;font-size:40px'>{_t(x.get('kicker') or '')}</div>"
                f"<div data-t style='margin-top:14px;font-weight:800;font-size:104px;line-height:1.17;letter-spacing:-.05em'>{_t(x['title'])}</div>"
                f"<div data-t style='margin-top:40px;font-weight:800;font-size:36px'>{mark}</div></div>")
    else:
        paras = "".join(f"<div data-t style='margin-top:{26 if n else 34}px;font-weight:500;font-size:42px;line-height:1.52;color:{K_TEXT}'>{_t(t)}</div>" for n, t in enumerate(x.get("text") or []))
        body = (f"<div style=\"position:absolute;left:0;right:0;top:0;height:{PHOTO_H}px;background:url('{uri}') {html.escape(x.get('pos') or 'center')}/cover\"></div>"
                f"<div style='position:absolute;left:72px;right:72px;top:{PHOTO_H + 64}px'><div data-t style='font-weight:800;font-size:82px;line-height:1.2;letter-spacing:-.045em'>{_t(x['title'])}</div>{paras}"
                f"<div data-t style='margin-top:52px;font-weight:800;font-size:34px'>{mark}</div></div>")
    return (f"<!DOCTYPE html><html><head><meta charset='utf-8'><style>{font_css()}*{{box-sizing:border-box;margin:0}}html,body{{width:{W}px;height:{H}px;overflow:hidden;background:#fff;"
            f"font-family:Pretendard,sans-serif;color:{K_INK};letter-spacing:-.02em;word-break:keep-all;-webkit-font-smoothing:antialiased}}b{{font-weight:700;color:{K_INK}}}</style></head><body>{body}</body></html>")


def outside(boxes):
    """안전한 자리를 벗어난 글자 — [(글자, 어디)]"""
    l, t, r, b = SAFE
    return [(n, "왼쪽" if x0 < l else "오른쪽" if x1 > r else "위" if y0 < t else "아래") for n, x0, y0, x1, y1 in boxes if n.strip() and (x0 < l or x1 > r or y0 < t or y1 > b)]


def build(pages, out):
    """pages 첫 장은 표지. out/story/s1_cover.jpg, s2.jpg … 를 만들고 검수한다(걸리면 SystemExit)."""
    d = Path(out) / "story"
    d.mkdir(parents=True, exist_ok=True)
    for old in d.glob("s*.jpg"):
        old.unlink()
    with tempfile.TemporaryDirectory() as tmp:
        jobs = []
        for i, x in enumerate(pages, 1):
            f = Path(tmp) / f"{i}.html"
            f.write_text(frame(x, i == 1), encoding="utf-8")
            jobs.append({"html": str(f), "out": str(d / ("s1_cover.jpg" if i == 1 else f"s{i}.jpg"))})
        r = subprocess.run(["node", "-e", _JS, json.dumps(jobs)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode:
        raise SystemExit(r.stderr[-1500:])
    bad = []
    for x in json.loads(r.stdout.strip().splitlines()[-1]):
        name = Path(x["out"]).name
        if (x["w"], x["h"]) != (W, H) or not x["font"]:
            bad.append(f"{name}: 크기 {x['w']}×{x['h']}·글꼴 {x['font']}")
        bad += [f"{name}: '{n}' 글자가 {where}으로 벗어났어요" for n, where in outside(x["boxes"])]
    bad += check(d)
    if bad:
        raise SystemExit("✗ 스토리 검수:\n  " + "\n  ".join(bad))
    return sorted(d.glob("s*.jpg"))


def check(folder):
    """올리기 직전 파일 검수 — 스토리로 나갈 그림이 모두 1080×1920 인가."""
    fs = sorted(Path(folder).glob("s*.jpg"))
    if not fs:
        return ["story/ 에 스토리 그림이 없어요 — 이대로 올리면 3:4 카드가 잘려 나가요"]
    out = []
    for f in fs:
        s = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=width,height", "-of", "csv=p=0", str(f)], capture_output=True, text=True).stdout.strip()
        if s != f"{W},{H}":
            out.append(f"{f.name}: {s.replace(',', '×')} — 1080×1920 이어야 해요")
    return out


if __name__ == "__main__":
    probs = check(sys.argv[1])
    print("✗ " + " / ".join(probs) if probs else "✓ 스토리 크기 정상")
    sys.exit(1 if probs else 0)
