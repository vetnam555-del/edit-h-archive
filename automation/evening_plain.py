#!/usr/bin/env python3
"""저녁 게시 '한 이야기 여섯 장' — 흰 바탕 '사진과 글' 양식(2026-12-23 운영자 '오늘 저녁꺼 발행해줘').

아침 카드(edith/plain_cards.py)와 같은 양식이다: 장마다 사람이 나오는 사진 + 큰 제목 두 줄 + 짧은 문단. 옛 저녁 틀(evening_cards.py)의
어두운 바탕·주황 띠·꼬리표·출처 줄은 쓰지 않는다(운영자 12/23 'ai스러운 디자인', '이미지가 삭막해 보여').
저녁 게시는 12/23~ 매일 하지 않는다(routine_on.py evening) — 운영자가 부탁한 날만 이걸로 만든다.

원고: automation/evening/{날짜}.json — style "plain", pages 5~8장(photo·pos·title 두 줄·text 문단), sources, caption, ai_photos(AI 로 만든 사진이 있나)
  python3 automation/evening_plain.py automation/evening/2026-12-23.json [--check]
올리기: post-instagram.yml mode=post key={날짜}-evening only=carousel
"""
import argparse
import html
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from edith import voice  # noqa: E402
from evening_cards import duplicate_problems  # noqa: E402
from intro_post import FOOT, _page  # noqa: E402
import story_plain  # noqa: E402
from weekly_recap import _RENDER_JS, H_FEED, ROOT, W, _uri  # noqa: E402

TITLE_LINE, TEXT_MAX = 13, 150


def check(d):
    p, pages = [], d.get("pages") or []
    if not 5 <= len(pages) <= 8:
        p.append(f"pages 는 5~8장이에요(지금 {len(pages)})")
    for i, x in enumerate(pages, 1):
        lines = str(x.get("title") or "").split("\n")
        if len(lines) > 2 or any(not 1 <= len(t) <= TITLE_LINE for t in lines):
            p.append(f"{i}번 제목은 두 줄, 한 줄 {TITLE_LINE}자까지: {x.get('title')!r}")
        if len("".join(x.get("text") or [])) > TEXT_MAX:
            p.append(f"{i}번 글이 {TEXT_MAX}자를 넘어요({len(''.join(x['text']))}자)")
        if not (ROOT / str(x.get("photo") or "-")).is_file():
            p.append(f"{i}번 사진이 없어요: {x.get('photo')}")
        if not x.get("alt"):
            p.append(f"{i}번 alt(사진 설명)가 없어요")
    if len({x.get("photo") for x in pages}) != len(pages):
        p.append("같은 사진을 두 번 썼어요")
    if len(d.get("sources") or []) < 2:
        p.append("출처가 두 곳보다 적어요")
    if str(d.get("date") or "") >= "2026-12-28" and not isinstance(d.get("ai_photos"), bool):   # 화면에는 나오지 않는다 — post_instagram.card_photos_ai 가 읽는다
        p.append("ai_photos 가 없어요 — AI 로 만든 사진이 한 장이라도 있으면 true, 모두 실제 사진이면 false(인스타 AI 표시를 붙일지 정할 때 써요)")
    c = d.get("caption") or {}
    if not (c.get("hook") and c.get("body") and c.get("question")) or len(c.get("tags") or []) > 3:
        p.append("캡션은 hook·body·question 이 있어야 하고 태그는 3개까지예요")
    words = [t for x in pages for t in [x.get("title", ""), *(x.get("text") or [])]] + [str(c.get(k) or "") for k in ("hook", "body", "question")]
    for name, rx in (("긴 줄표(—)", voice.DASH), ("'A가 아니라 B'", voice.CONTRAST), ("틀에 박힌 말", voice.STOCK)):
        hit = [m.group(0).strip() for t in words for m in rx.finditer(t)]
        if hit:
            p.append(f"{name}: {', '.join(hit[:4])}")
    return p + duplicate_problems(d)


def _t(s):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>&nbsp;", html.escape(voice.smart(s), quote=False)).replace("\n", "<br>")


def pages_html(d):
    out = []
    for i, x in enumerate(d["pages"]):
        bg = f"background-image:url('{_uri(x['photo'])}');background-position:{html.escape(x.get('pos') or 'center 20%')}"
        if i == 0:
            out.append(_page(f"<div class=\"hero\" style=\"height:{H_FEED}px;{bg}\"><i style='background:linear-gradient(180deg,rgba(16,15,13,0) 0,rgba(16,15,13,0) 50%,rgba(16,15,13,.72) 72%,rgba(16,15,13,.9) 100%)'></i>"
                             f"<div style=\"bottom:150px\"><div class=\"wk\" style=\"position:static;font-size:38px\">{_t(x.get('kicker') or '')}</div>"
                             f"<div class=\"big\" style=\"position:static;font-size:104px;line-height:1.16;margin-top:12px\">{_t(x['title'])}</div></div>"
                             "<div style=\"bottom:62px;text-align:center;font-weight:800;font-size:34px\">EDIT H<span style=\"color:#FF5233\">.</span></div></div>"))
            continue
        paras = "".join(f'<div class="p"{" style=margin-top:18px" if n else ""}>{_t(t)}</div>' for n, t in enumerate(x.get("text") or []))
        out.append(_page(f'<div class="hero" style="height:{int(x.get("h", 740))}px;{bg}"></div><div class="mid"><div class="big">{_t(x["title"])}</div>{paras}</div>{FOOT}',
                         ".p{font-size:39px;line-height:1.52}.p b{font-weight:700;color:#161513}"))
    return out


def build(d, out_root=None):
    key = f"{d['date']}-evening"
    out = (out_root or ROOT / "instagram") / key
    (out / "ig").mkdir(parents=True, exist_ok=True)
    names = [f"{i:02d}_edit_h_{key}.jpg" for i in range(1, len(d["pages"]) + 1)]
    with tempfile.TemporaryDirectory() as tmp:
        jobs = []
        for n, h in zip(names, pages_html(d)):
            f = Path(tmp) / f"{n}.html"
            f.write_text(h, encoding="utf-8")
            jobs.append({"html": str(f), "w": W, "h": H_FEED, "out": str(out / "ig" / n)})
        r = subprocess.run(["node", "-e", _RENDER_JS, json.dumps(jobs)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode:
        raise SystemExit(r.stderr[-1500:])
    for x in json.loads(r.stdout.strip().splitlines()[-1]):
        if x["sw"] > W or x["sh"] > H_FEED or "Pretendard" not in x["fonts"]:
            raise SystemExit(f"✗ 넘침이나 글꼴 문제 — 글을 줄여요: {x}")
    c = {k: voice.smart(v) if isinstance(v, str) else v for k, v in d["caption"].items()}
    tags = " ".join("#" + t.lstrip("#") for t in [*(c.get("tags") or []), "EDITH"])
    (out / "caption.txt").write_text(f"{c['hook']}\n\n{c['body']}\n\n{c['question']}\n\n{tags}\n", encoding="utf-8")
    (out / "first_comment.txt").write_text("카드에 쓴 기사예요\n" + " · ".join(s["name"] for s in d["sources"]) + "\n", encoding="utf-8")
    alt = {n: f"{x['alt']}. {x['title'].replace(chr(10), ' ')}. " + re.sub(r"\*\*", "", " ".join(x.get("text") or [])) for n, x in zip(names, d["pages"])}
    (out / "alt_text.json").write_text(json.dumps(alt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    story_plain.build([d["pages"][0]] + [x for x in d["pages"][1:] if x.get("story")], out)   # 세로 스토리 — story: true 인 장만(표지 + 두 장쯤)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("content")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    data = json.loads(Path(a.content).read_text(encoding="utf-8"))
    probs = check(data)
    if probs:
        print("✗ 원고 문제:\n  " + "\n  ".join(probs))
        sys.exit(2)
    print("✓ 원고 검사 통과" if a.check else f"✓ {build(data, Path(a.out) if a.out else None)}")
