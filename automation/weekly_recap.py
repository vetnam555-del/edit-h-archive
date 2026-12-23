#!/usr/bin/env python3
"""토요일 인스타 'WEEKLY EDIT' — 이번 주 소식 5개를 한 장에(2026-12-06 운영자 '주간은 그냥 이대로 해 줘', 시안
automation/reviews/2026-12-06-weekly-edit/). 새 취재 없이 그 주 호에서 고르고, 썸네일은 그 주에 만든 AI 장면 그림을 다시 쓴다.

12/26~ 흰 바탕 '사진과 글' 양식(운영자 12/23 '위클리와 메일 고치기').

원고: automation/recap/{날짜}.json (꼴은 automation/examples/recap.json)
결과: instagram/{날짜}-recap/ — ig/01(WEEKLY EDIT)·02(구독 안내) 3:4 · story/s1_cover.jpg(9:16) · caption.txt · first_comment.txt · alt_text.json
올리기: post-instagram.yml mode=post key={날짜}-recap only=carousel (키에 'weekly' 를 넣지 않는다 — AI 라벨 규칙이 빠진다)

  python3 automation/weekly_recap.py automation/recap/2026-12-06.json [--check]
"""
import argparse
import html
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from edith import voice  # noqa: E402
from edith.fonts import font_css  # noqa: E402
from edith.plain_cards import K_INK, K_TEXT  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ACC = "#FF5233"
MONTHS = {m: i for i, m in enumerate(("january february march april may june july august september october november december").split(), 1)}
WEEKS = ("첫째", "둘째", "셋째", "넷째", "다섯째")
TITLE_MAX, SUB_MAX = 20, 24
W, H_FEED, H_STORY = 1080, 1440, 1920


class RecapError(Exception):
    pass


def esc(s):
    return html.escape(str(s))


def check(d):
    p = []
    rows = d.get("rows") or []
    if len(rows) != 5:
        p.append(f"rows 는 5개여야 해요(지금 {len(rows)}개)")
    for i, r in enumerate(rows, 1):
        if len(str(r.get("title", ""))) > TITLE_MAX:
            p.append(f"{i}번 제목이 {TITLE_MAX}자를 넘어요: {r.get('title')}")
        if len(str(r.get("sub", ""))) > SUB_MAX:
            p.append(f"{i}번 한 줄 설명이 {SUB_MAX}자를 넘어요: {r.get('sub')}")
        if not (ROOT / str(r.get("photo", ""))).is_file():
            p.append(f"{i}번 그림이 없어요: {r.get('photo')}")
        if not r.get("issue"):
            p.append(f"{i}번 issue(그 소식이 실린 호 날짜 YYYY-MM-DD)가 없어요 — 새 취재 없이 그 주 호에서만 고른다")
        elif not (ROOT / "content" / f"{r['issue']}.json").is_file():
            p.append(f"{i}번 issue {r['issue']} 호(content)가 없어요")
    for k in ("month", "week", "range"):
        if not d.get(k):
            p.append(f"{k} 가 없어요")
    if d.get("month") and d.get("week") and not when(d):
        p.append(f"month '{d['month']}'·week '{d['week']}' 를 읽지 못해요 — 예 12 또는 December, 1~5")
    cap = d.get("caption") or {}
    if not cap.get("hook"):
        p.append("caption.hook 이 없어요")
    # 매일 카드와 같은 문체 기준(voice.py) — 긴 줄표·'A가 아니라 B'·틀에 박힌 말
    words = [str(cap.get("hook") or ""), str(cap.get("body") or "")] + [f"{r.get('title', '')} {r.get('sub', '')}" for r in rows]
    for name, rx in (("긴 줄표(—)", voice.DASH), ("'A가 아니라 B'", voice.CONTRAST), ("틀에 박힌 말", voice.STOCK)):
        hit = [m.group(0).strip() for t in words for m in rx.finditer(t)]
        if hit:
            p.append(f"{name}: {', '.join(hit[:4])} — 사실을 그대로 쓴다(RUNBOOK '사람이 쓴 글')")
    return p


def when(d):
    """'12월 넷째 주' — month 는 12 또는 December."""
    m = str(d.get("month") or "").strip().lower()
    n = int(m) if m.isdigit() else MONTHS.get(m)
    w = str(d.get("week") or "")
    return f"{n}월 {WEEKS[int(w) - 1]} 주" if n and 1 <= n <= 12 and w.isdigit() and 1 <= int(w) <= 5 else ""


# 2026-12-26~ '사진과 글' 양식(운영자 12/23 'ai스러운 … 디자인' → '위클리와 메일 고치기') — 매일 카드(edith/plain_cards.py)와 같은 흰 바탕·사진·글.
# 뺀 것: 검정 바탕, 주황 번호표, ECONOMY 같은 영어 꼬리표, 23px 작은 글씨, '이미지 = AI 생성'(운영자 12/23 '하단에 이미지생성ai 제외해줘').
def _css(h, story):
    pad = "0 72px 300px" if story else "0 72px 56px"   # 스토리는 위아래로 인스타 화면 글자가 덮는다
    return f"""{font_css()}
*{{box-sizing:border-box;margin:0}}html,body{{width:{W}px;height:{h}px;background:#fff;font-family:Pretendard,sans-serif;color:{K_INK};letter-spacing:-0.02em;word-break:keep-all;-webkit-font-smoothing:antialiased}}
.wrap{{padding:{pad};height:100%;display:flex;flex-direction:column}}
.hero{{position:relative;flex:none;margin:0 -72px;height:{"840" if story else "660"}px;background-size:cover;color:#fff}}
.hero i{{position:absolute;inset:0;background:linear-gradient(180deg,rgba(16,15,13,{".35" if story else "0"}) 0,rgba(16,15,13,0) 34%,rgba(16,15,13,0) 44%,rgba(16,15,13,.82) 100%)}}
.hero div{{position:absolute;left:72px;right:72px;bottom:40px}}
.wk{{font-weight:600;font-size:34px;opacity:.92}}
.big{{margin-top:8px;font-weight:800;font-size:76px;line-height:1.2;letter-spacing:-0.045em}}
.list{{flex:1;display:flex;flex-direction:column;justify-content:space-between;margin-top:{"40" if story else "36"}px}}
.row{{display:flex;gap:30px;align-items:center}}
.th{{width:206px;height:{"142" if story else "142"}px;background-size:cover;flex:none}}
.t{{font-weight:800;font-size:44px;line-height:1.22;letter-spacing:-0.04em}}
.s{{margin-top:6px;font-weight:500;font-size:29px;color:{K_TEXT};line-height:1.4}}
.foot{{margin-top:32px;font-weight:800;font-size:32px;letter-spacing:-0.01em}}.foot b{{color:{ACC}}}"""


def _uri(rel):
    return (ROOT / rel).resolve().as_uri()


def _list_page(d, h, story=False):
    """맨 위에 이번 주 1번 소식의 사진과 제목을 크게, 아래에 나머지 넷 — 12/23 낮 시안은 손톱만 한 사진 다섯 장이라 운영자가 '삭막해 보여'라고 했다."""
    d = voice.smart(d)
    one, rest = d["rows"][0], d["rows"][1:]
    title = "<br>".join(esc(x) for x in str(one.get("hero") or one["title"]).split("\n"))
    rows = "".join(f'<div class="row"><div class="th" style="background-image:url(\'{_uri(r["photo"])}\');background-position:{esc(r.get("pos") or "center 30%")}"></div>'
                   f'<div><div class="t">{esc(r["title"])}</div><div class="s">{esc(r["sub"])}</div></div></div>' for r in rest)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{_css(h, story)}</style></head><body><div class="wrap">
<div class="hero" style="background-image:url('{_uri(one["photo"])}');background-position:{esc(one.get("pos") or "center 25%")}"><i></i>
<div><div class="wk" style="position:static">{esc(when(d))}, 이번 주 다섯 가지</div><div class="big" style="position:static">{title}</div></div></div>
<div class="list">{rows}</div>
<div class="foot">EDIT H<b>.</b></div>
</div></body></html>"""


CTA_PHOTO = "assets/photos/brand-morning-paper.jpg"   # 잠옷 바람으로 날아오는 신문을 받는 사람 — 구독 안내에 쓰는 고정 사진(위클리·환영 메일)


def _cta_page(d):
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{_css(H_FEED, False)}
.p{{margin-top:26px;font-weight:500;font-size:42px;line-height:1.6;color:{K_TEXT}}}
.btn{{margin-top:44px;background:{K_INK};color:#fff;border-radius:14px;text-align:center;font-weight:700;font-size:38px;line-height:1.1;padding:32px 0}}</style></head><body><div class="wrap">
<div class="hero" style="height:760px;background-image:url('{_uri(CTA_PHOTO)}');background-position:center 30%"></div>
<div style="flex:1;display:flex;flex-direction:column;justify-content:center"><div class="big" style="margin-top:30px">이런 소식을<br>메일로 받아 보세요</div>
<div class="p">소식 열 가지를 골라 아침 8시에 보내 드려요.</div>
<div class="btn">프로필 링크에서 무료로 구독</div></div>
<div class="foot">EDIT H<b>.</b></div>
</div></body></html>"""


_RENDER_JS = r"""
const {chromium}=require('playwright');(async()=>{const jobs=JSON.parse(process.argv[1]);const b=await chromium.launch({args:['--allow-file-access-from-files']});
const out=[];for(const j of jobs){const p=await b.newPage({viewport:{width:j.w,height:j.h},deviceScaleFactor:1});await p.goto('file://'+j.html);
await p.evaluate(()=>document.fonts.ready);await p.waitForTimeout(500);
const r=await p.evaluate(()=>({sw:document.documentElement.scrollWidth,sh:document.documentElement.scrollHeight,
 fonts:[...document.fonts].filter(f=>f.status==='loaded').map(f=>f.family.replace(/"/g,''))}));
await p.screenshot({path:j.out,type:'jpeg',quality:92});out.push({out:j.out,...r});await p.close();}
await b.close();console.log(JSON.stringify(out));})();
"""


def texts(d, key):
    cap = d["caption"]
    lines = "\n".join(f"{i}. {r['title']}" for i, r in enumerate(d["rows"], 1))
    tags = " ".join("#" + t.lstrip("#") for t in (cap.get("tags") or [])[:4] + ["위클리에디트", "EDITH"])
    caption = (f"{cap['hook'].strip()}\n\n{lines}\n\n"
               + (cap["body"].strip() + "\n\n" if cap.get("body") else "")
               + "소식 열 가지는 아침 8시에 메일로도 보내요. 구독은 프로필 링크에 있어요.\n\n" + tags + "\n")
    issues = sorted({r["issue"] for r in d["rows"]})
    first = "원문 기사 링크는 그날 호에 있어요. 프로필 링크에서 지난 호를 눌러 보세요.\n" + ", ".join(i[5:].replace("-", ".") for i in issues) + "\n"
    names = [f"0{i}_edit_h_{key}.jpg" for i in (1, 2)]
    alt = {names[0]: f"{when(d)}({d['range']}) 이번 주 소식 다섯 가지: "
                     + "; ".join(f"{i}. {r['title']}, {r['sub']}" for i, r in enumerate(d["rows"], 1)) + ". (썸네일 = AI 생성)",
           names[1]: "EDIT H 구독 안내: 소식 열 가지를 골라 아침 8시에 메일로 보내 드려요. 프로필 링크에서 무료 구독."}
    return caption, first, alt


def build(d, out_root=None):
    probs = check(d)
    if probs:
        raise RecapError("\n".join(probs))
    key = f"{d['date']}-recap"
    out = (out_root or ROOT / "instagram") / key
    (out / "ig").mkdir(parents=True, exist_ok=True)
    (out / "story").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        pages = [("feed1", _list_page(d, H_FEED), H_FEED, out / "ig" / f"01_edit_h_{key}.jpg"),
                 ("feed2", _cta_page(d), H_FEED, out / "ig" / f"02_edit_h_{key}.jpg"),
                 ("story", _list_page(d, H_STORY, True), H_STORY, out / "story" / "s1_cover.jpg")]
        jobs = []
        for name, page, h, dst in pages:
            hp = Path(tmp) / f"{name}.html"
            hp.write_text(page, encoding="utf-8")
            jobs.append({"html": str(hp), "w": W, "h": h, "out": str(dst)})
        # node -e 는 require 를 cwd 에서 찾는다 — 저장소 밑에서 돌려야 CI(저장소에 npm install)도 playwright 를 찾는다(12/08 selftest 빨간불)
        r = subprocess.run(["node", "-e", _RENDER_JS, json.dumps(jobs)], capture_output=True, text=True, cwd=ROOT)
    if r.returncode != 0:
        raise RecapError(f"렌더링 실패:\n{r.stderr[-1500:]}")
    report = json.loads(r.stdout.strip().splitlines()[-1])
    for x in report:
        if "Pretendard" not in x.get("fonts", []):
            raise RecapError(f"Pretendard 글꼴이 로드되지 않았어요: {x['out']}")
        if x["sw"] > W:
            raise RecapError(f"옆으로 넘쳤어요({x['sw']}px): {x['out']}")
        if x["sh"] > (H_STORY if "/story/" in x["out"] else H_FEED):
            raise RecapError(f"아래로 넘쳤어요({x['sh']}px) — 제목이나 설명을 줄여요: {x['out']}")
    cap, first, alt = texts(d, key)
    (out / "caption.txt").write_text(cap, encoding="utf-8")
    (out / "first_comment.txt").write_text(first, encoding="utf-8")
    (out / "alt_text.json").write_text(json.dumps(alt, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return out, report


def main(argv=None):
    ap = argparse.ArgumentParser(description="토요일 WEEKLY EDIT(이번 주 5개)")
    ap.add_argument("content")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--out", help="미리보기 출력 폴더(instagram/ 대신)")
    a = ap.parse_args(argv)
    d = json.loads(Path(a.content).read_text(encoding="utf-8"))
    probs = check(d)
    if probs:
        print("✗ 원고 문제 — 고쳐서 다시:\n  " + "\n  ".join(probs))
        return 2
    if a.check:
        print("✓ 원고 검사 통과")
        return 0
    try:
        out, _ = build(d, Path(a.out) if a.out else None)
    except RecapError as e:
        print(f"✗ {e}")
        return 2
    print(f"✓ {out} — 피드 2장(3:4)·스토리 1장(9:16)·캡션·첫 댓글·대체 텍스트")
    return 0


if __name__ == "__main__":
    sys.exit(main())
