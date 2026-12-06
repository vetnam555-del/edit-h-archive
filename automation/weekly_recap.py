#!/usr/bin/env python3
"""토요일 인스타 'WEEKLY EDIT' — 이번 주 소식 5개를 한 장에(2026-12-06 운영자 '주간은 그냥 이대로 해 줘', 시안
automation/reviews/2026-12-06-weekly-edit/). 새 취재 없이 그 주 호에서 고르고, 썸네일은 그 주에 만든 AI 장면 그림을 다시 쓴다.

원고: automation/recap/{날짜}.json (꼴은 automation/examples/recap.json)
결과: instagram/{날짜}-recap/ — ig/01(WEEKLY EDIT)·02(구독 안내) 3:4 · story/s1_cover.jpg(9:16) · caption.txt · first_comment.txt · alt_text.json
올리기: post-instagram.yml mode=post key={날짜}-recap only=carousel (키에 'weekly' 를 넣지 않는다 — AI 라벨 규칙이 빠진다)

  python3 automation/weekly_recap.py automation/recap/2026-12-06.json [--check]
"""
import argparse
import html
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from edith.fonts import font_css  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ACC, INK = "#FF5233", "#0D0C0A"
CATS = {"MARKET", "ECONOMY", "MONEY", "PEOPLE", "TECH", "AI", "TREND", "LIFE", "CULTURE", "BRAND", "WORK", "POLICY"}
TITLE_MAX, SUB_MAX = 17, 24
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
        if str(r.get("cat", "")).upper() not in CATS:
            p.append(f"{i}번 cat '{r.get('cat')}' — {', '.join(sorted(CATS))} 중 하나")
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
    if not (d.get("caption") or {}).get("hook"):
        p.append("caption.hook 이 없어요")
    return p


def _css(h, story):
    pad = "150px 64px 130px" if story else "72px 64px 64px"
    return f"""{font_css()}
*{{box-sizing:border-box;margin:0}}html,body{{width:{W}px;height:{h}px;background:{INK};font-family:Pretendard,sans-serif;color:#fff;letter-spacing:-0.02em;-webkit-font-smoothing:antialiased}}
.wrap{{padding:{pad};height:100%;display:flex;flex-direction:column}}
.top{{display:flex;justify-content:space-between;align-items:center;font-weight:900;font-size:30px}}.top b{{color:{ACC}}}
.wk{{font-weight:800;font-size:22px;color:#8E8A82;letter-spacing:.04em}}
.head{{margin-top:{"70" if story else "56"}px;display:flex;align-items:flex-end;gap:22px;padding-bottom:26px;border-bottom:2px solid #fff}}
.big{{font-weight:900;font-size:{"118" if story else "112"}px;line-height:.86;letter-spacing:-0.05em}}.big i{{font-style:normal;color:{ACC}}}
.sub{{font-weight:700;font-size:24px;color:#CFCAC0;line-height:1.35;padding-bottom:6px}}
.list{{flex:1;display:flex;flex-direction:column;justify-content:space-between;margin-top:{"40" if story else "36"}px}}
.row{{display:flex;gap:28px;align-items:center}}
.th{{position:relative;width:{"230" if story else "214"}px;height:{"172" if story else "160"}px;border-radius:14px;background-size:cover;background-position:center 40%;flex:none}}
.no{{position:absolute;left:0;top:0;background:{ACC};color:#fff;font-weight:900;font-size:22px;padding:6px 10px;border-radius:14px 0 12px 0}}
.meta{{display:flex;gap:12px;align-items:center}}
.cat{{font-weight:900;font-size:19px;color:{ACC};border:2px solid {ACC};border-radius:7px;padding:3px 9px;letter-spacing:.06em}}
.day{{font-weight:700;font-size:19px;color:#8E8A82}}
.t{{margin-top:12px;font-weight:900;font-size:{"44" if story else "42"}px;line-height:1.15;letter-spacing:-0.04em}}
.s{{margin-top:8px;font-weight:500;font-size:23px;color:#B9B4AA;line-height:1.35}}
.foot{{margin-top:{"40" if story else "36"}px;display:flex;justify-content:space-between;align-items:center;border-top:1px solid #2C2A27;padding-top:22px;font-size:21px;color:#8E8A82;font-weight:700}}
.foot b{{color:#fff}}.cr{{font-size:15px;color:#5E5A53}}"""


def _list_page(d, h, story=False):
    rows = ""
    for i, r in enumerate(d["rows"], 1):
        photo = (ROOT / r["photo"]).resolve().as_uri()
        rows += (f'<div class="row"><div class="th" style="background-image:url(\'{photo}\');background-position:{esc(r.get("pos") or "center 40%")}">'
                 f'<span class="no">{i:02d}</span></div><div class="tx"><div class="meta"><span class="cat">{esc(str(r["cat"]).upper())}</span>'
                 f'<span class="day">{esc(r["issue"][5:].replace("-", "."))}</span></div><div class="t">{esc(r["title"])}</div><div class="s">{esc(r["sub"])}</div></div></div>')
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{_css(h, story)}</style></head><body><div class="wrap">
<div class="top"><div>EDIT H<b>.</b></div><div class="wk">{esc(d["month"]).upper()} · WEEK {esc(d["week"])} · {esc(d["range"])}</div></div>
<div class="head"><div class="big">WEEKLY<br>EDIT<i>.</i></div><div class="sub">바빴던 한 주,<br>이 다섯 개만 기억해요</div></div>
<div class="list">{rows}</div>
<div class="foot"><div>매일 아침 8시 <b>10가지</b>는 프로필 링크 → 뉴스레터</div><div class="cr">이미지 = AI 생성</div></div>
</div></body></html>"""


def _cta_page(d):
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>{_css(H_FEED, False)}
.mid{{flex:1;display:flex;flex-direction:column;justify-content:center}}
.logo{{font-weight:900;font-size:150px;line-height:.9;letter-spacing:-0.05em}}.logo i{{font-style:normal;color:{ACC}}}
.l1{{margin-top:36px;font-weight:800;font-size:44px;line-height:1.3}}.l2{{margin-top:16px;font-weight:500;font-size:28px;color:#B9B4AA;line-height:1.5}}
.box{{margin-top:56px;border-top:2px solid #fff;padding-top:28px;display:flex;flex-direction:column;gap:18px}}
.k{{font-weight:800;font-size:22px;color:{ACC}}}.v{{font-weight:700;font-size:30px;line-height:1.4}}
.btn{{margin-top:56px;background:#fff;color:{INK};border-radius:999px;text-align:center;font-weight:900;font-size:32px;padding:26px}}</style></head><body><div class="wrap">
<div class="top"><div>EDIT H<b>.</b></div><div class="wk">{esc(d["month"]).upper()} · WEEK {esc(d["week"])} · {esc(d["range"])}</div></div>
<div class="mid"><div class="logo">EDIT H<i>.</i></div><div class="l1">바쁜 아침을 편집합니다</div>
<div class="l2">매일 아침 8시, 경제부터 트렌드까지<br>꼭 알아야 할 소식 10가지를 메일로 보내 드려요</div>
<div class="box"><div><div class="k">평일·주말 매일</div><div class="v">오늘의 10가지 — 출처 2곳으로 확인한 소식만</div></div>
<div><div class="k">매주 토요일</div><div class="v">WEEKLY EDIT — 한 주를 다섯 개로</div></div></div>
<div class="btn">프로필 링크에서 무료 구독</div></div>
<div class="foot"><div>@edit.h.kr</div><div class="cr">2/2</div></div>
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
    lines = "\n".join(f"{i:02d} {r['title']}" for i, r in enumerate(d["rows"], 1))
    tags = " ".join("#" + t.lstrip("#") for t in (cap.get("tags") or [])[:4] + ["위클리에디트", "EDITH"])
    caption = (f"{cap['hook'].strip()}\n\n{lines}\n\n"
               + (cap["body"].strip() + "\n\n" if cap.get("body") else "")
               + "매일 아침 8시 10가지 소식은 프로필 링크의 뉴스레터에서.\n\n" + tags + "\n")
    issues = sorted({r["issue"] for r in d["rows"]})
    first = "각 소식의 출처(2곳 이상)는 그날 호에 있어요 — 프로필 링크 → 지난 호\n" + " · ".join(i[5:].replace("-", ".") for i in issues) + "\n"
    names = [f"0{i}_edit_h_{key}.jpg" for i in (1, 2)]
    alt = {names[0]: f"WEEKLY EDIT {d['month']} Week {d['week']} ({d['range']}): "
                     + "; ".join(f"{i}. [{r['cat']}] {r['title']} — {r['sub']}" for i, r in enumerate(d["rows"], 1)) + ". (썸네일 = AI 생성)",
           names[1]: "EDIT H 구독 안내: 매일 아침 8시 오늘의 10가지, 매주 토요일 WEEKLY EDIT. 프로필 링크에서 무료 구독."}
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
        # cwd 가 임시 폴더라 저장소 node_modules(CI 는 playwright 를 저장소에만 설치)를 못 찾는다 — NODE_PATH 에 더한다
        env = dict(os.environ, NODE_PATH=os.pathsep.join(p for p in (str(ROOT / "node_modules"), os.environ.get("NODE_PATH", "")) if p))
        r = subprocess.run(["node", "-e", _RENDER_JS, json.dumps(jobs)], capture_output=True, text=True, cwd=tmp, env=env)
    if r.returncode != 0:
        raise RecapError(f"렌더링 실패:\n{r.stderr[-1500:]}")
    report = json.loads(r.stdout.strip().splitlines()[-1])
    for x in report:
        if "Pretendard" not in x.get("fonts", []):
            raise RecapError(f"Pretendard 글꼴이 로드되지 않았어요: {x['out']}")
        if x["sw"] > W:
            raise RecapError(f"옆으로 넘쳤어요({x['sw']}px): {x['out']}")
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
