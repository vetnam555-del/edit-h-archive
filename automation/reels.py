#!/usr/bin/env python3
"""릴스 하루 세 편 — 시간표·예약표·게시 사슬·성과 비교 (2026-12-29~)

운영자 2026-12-28 '인스타그램 릴스를 하루에 3개씩 만들어서 올려 줘 … 데이터를 분석해서 … 같은 주제나 소재가 반복되지 않게 …
올린 뒤에는 조회수, 저장, 공유를 비교해서 다음 릴스에 반영해 줘'.

운영자 2026-12-29 '옛날영상 너무 주구장창올리지말고 옛날영상은 주 1회 올리고 나머지는 좀 최신 트렌드로 올려줘' — problems() 가 막는다.

만드는 일은 하루 한 번 작업 세션(routines/reels.md)이 다음 날 세 편을 만들어 예약표(reels/queue.json)에 적고,
올리는 일은 GitHub(reels.yml)이 시각에 맞춰 토큰 없이 한다. 분석과 규칙은 reels/PLAYBOOK.md.

  python3 automation/reels.py plan                          # 오늘 만들어도 되나 · 앞으로 사흘 칸 · 지난 2주 이야기 · 다음 형식
  python3 automation/reels.py book 2026-12-29-news3 --date 2026-12-29 --slot 아침    # 검수·중복·간격을 보고 예약표에 적는다
  python3 automation/reels.py cancel 2026-12-29-news3       # 예약 빼기 — 푸시하면 이미 뜬 게시 실행도 멈춘다(파일은 그대로)
  python3 automation/reels.py results                       # 올린 릴스를 같은 나이(하루 뒤)로 견준 표 → reels/results.md
  python3 automation/reels.py chain                         # GitHub Actions 만 — 다음 예약까지 기다렸다 올린다
"""
import argparse
import datetime as dt
import fnmatch
import hashlib
import json
import os
import re
import statistics
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, ROOT, load_config, now_kst, parse_date, weekday_ko  # noqa: E402

REPO = os.environ.get("GITHUB_REPOSITORY", "vetnam555-del/edit-h-archive")
QUEUE = AUTOMATION / "reels" / "queue.json"
OLD_TOPICS = AUTOMATION / "reels" / "topics.json"      # 12/28 까지 올린 편의 형식·인물(그 뒤는 spec.json 의 topic)
RESULTS = AUTOMATION / "reels" / "results.md"
NAMES = ("아침", "점심", "저녁")
KINDS = {"유행": "지금 퍼지는 밈·말버릇·물건·챌린지", "시연": "눈앞에서 해 보이거나 만드는 과정", "물건": "유명한 사람과 눈에 보이는 물건", "말문": "쉬운 질문에 말문이 막힌 사람",
         "이유": "값·장사·물건에 숨은 까닭", "비법": "파는 쪽만 알던 기술, 저장해 둘 정보", "국내": "지금 국내에서 이야기되는 일"}
OPENS = ("장면", "말")  # 첫 화면 — 물건·행동이 먼저 보이나, 사람 말이 먼저 들리나
LEAD = 2            # 분 — 게시 실행이 뜨고 올라가기까지 걸리는 시간만큼 먼저 부른다
SAME_WHO = 7        # 일 — 같은 사람·회사
SAME_SRC = 14       # 일 — 같은 원본 영상
OLD_YEARS = 5       # 년 — 찍은 지 이만큼 지난 화면은 옛날 영상
OLD_GAP = 7         # 일 — 옛날 영상은 일주일에 한 편
HALL_GAP = 7        # 일 — 국회 회의장 화면도 일주일에 한 편(운영자 12/29 '국회말고 영상소스를 더 넓혀줘')
PLACES = ((r"voakorea|voa-video", "미국의소리 한국어"), (r"media\.ccc\.de", "기술 행사 발표"), (r"nasa\.gov|ntv1\.akamaized", "나사"), (r"\.europa\.eu|parrotfish|europarl", "유럽연합"),
          (r"senate\.gov|senate-gov", "미국 상원"), (r"webcast\.go\.kr|assembly\.go\.kr", "국회"), (r"earthengine\.google", "구글 위성사진"), (r"noirlab\.edu|eso\.org", "천문대"), (r"lone\.earth", "새 관찰 영상"), (r"dudelike\.wtf", "요리 영상"), (r"usgs\.gov|usgs-ocaps", "미국 지질조사국"), (r"wingeds\.world|gbif\.org", "야생동물 관찰"), (r"pmc\.ncbi|pmc-oa-opendata", "공개 논문 영상"), (r"wikimedia\.org", "위키미디어"), (r"loc\.gov", "미국 의회도서관"), (r"archive\.org", "인터넷 아카이브"))   # 중심 화면이 나온 곳 — 하루 세 편은 서로 달라야 한다
HIT = 10000         # 회 — 이만큼 터진 편은 2편·3편을 낼 수 있다(운영자 12/31 'QR 영상반응이 좋았거든? … 참고해서 영상 더 만들어서 업로드해줘')
SERIES_MAX = 3      # 편 — 한 이야기로 보름 안에 이만큼까지. 하루에 하나, 내용은 새것으로(운영자 12/08 '중복이여서 재미없다')
NOW_DAYS = 14       # 일 — 나머지 편이 올라탄 요즘 이야기(topic.now)는 이 안에 나온 것
GONE = "취소한 예약"  # 올리지 않는 게 맞아서 알리지 않고 넘어간다
API_GAP = 31        # 분 — 30분 안에 두 번 올리면 인스타가 막는다


# ── 시간표와 예약표 ─────────────────────────────────────────────
def settings(cfg=None):
    return (cfg or load_config()).get("reels") or {}


def holidays():
    """{날짜: 이름} — 나라가 쉬는 날(holidays_kr.json, 뉴스레터와 같은 목록)."""
    p = AUTOMATION / "holidays_kr.json"
    years = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    return {d: name for y, days in years.items() if not y.startswith("_") for d, name in days.items()}


def slots(day, cfg=None):
    """[(이름, 시각)] — 그날 세 칸. 요일마다 다르고(config.reels.slots), 공휴일은 일요일 시간표다(2027-01-01~ — 출근길이 없는 날)."""
    d = parse_date(str(day))
    times = (settings(cfg).get("slots") or {}).get("일" if d.isoformat() in holidays() else weekday_ko(d)) or []
    tz = now_kst().tzinfo
    return [(n, dt.datetime.combine(d, dt.time(*map(int, t.split(":"))), tzinfo=tz)) for n, t in zip(NAMES, times)]


def load_queue(path=None):
    p = Path(path or QUEUE)
    return sorted(json.loads(p.read_text(encoding="utf-8")).get("items") or [], key=lambda x: x["at"]) if p.exists() else []


def load_stopped(path=None, fresh=False):
    """{취소한 키: 취소한 때}. fresh 는 방금 푸시한 취소까지 본다 — 12/29 08:40 편은 예약을 뺐는데도 이미 뜬 게시 실행이 그대로 올렸다."""
    text = ""
    if fresh:
        subprocess.run(["git", "-C", str(ROOT), "fetch", "-q", "origin", "main"], capture_output=True)
        text = subprocess.run(["git", "-C", str(ROOT), "show", "origin/main:automation/reels/queue.json"], capture_output=True, text=True).stdout
    try:
        return json.loads(text or Path(path or QUEUE).read_text(encoding="utf-8")).get("stopped") or {}
    except (OSError, ValueError):
        return {}


def save_queue(items, path=None, stopped=None):
    """stopped 를 안 주면 적혀 있던 취소 기록을 그대로 둔다(두 주 지난 것은 뺀다)."""
    p = Path(path or QUEUE)
    p.parent.mkdir(parents=True, exist_ok=True)
    note = "릴스 예약표 — automation/reels.py book·cancel 로만 고친다. 올렸는지는 ig_posted/{키}.json 이 말한다. hold 가 있거나 stopped 에 적힌 편은 올리지 않는다."
    since = (now_kst() - dt.timedelta(days=14)).isoformat()
    stopped = {k: t for k, t in sorted((load_stopped(p) if stopped is None else stopped).items()) if t >= since}
    p.write_text(json.dumps({"_note": note, "items": sorted(items, key=lambda x: x["at"]), **({"stopped": stopped} if stopped else {})}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def posted(key, root=None):
    """올린 기록 {at, permalink …} 또는 None."""
    f = Path(root or AUTOMATION / "ig_posted") / f"{key}.json"
    try:
        r = json.loads(f.read_text(encoding="utf-8")).get("news_reel")
    except (OSError, ValueError):
        return None
    return r if r and r.get("id") else None


def when(x):
    return dt.datetime.fromisoformat(x["at"])


def topic_of(key):
    """형식·인물·원본 — 새 편은 spec.json 의 topic, 12/28 까지는 topics.json."""
    f = ROOT / "instagram" / key / "spec.json"
    spec = {}
    if f.exists():
        try:
            spec = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            pass
    old = json.loads(OLD_TOPICS.read_text(encoding="utf-8")).get(key, {}) if OLD_TOPICS.exists() else {}
    t = {**old, **(spec.get("topic") or {})}
    segs = spec.get("segs") or []
    t["src"] = sorted({s for s in [spec.get("src")] + [g.get("src") for g in segs] + [c.get("src") for g in segs for c in g.get("cuts") or []] if s})
    t["main"] = spec.get("src") or t.get("main") or ""
    t["title"] = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", spec.get("title") or t.get("title") or "")).strip()
    t["sec"] = round(sum(float(g.get("du", 0)) for g in segs) + 2.5, 1) if segs else t.get("sec")
    t["hold"] = spec.get("hold")
    return t


def timeline(items=None, root=None):
    """[(시각, 키, 올렸나)] — 올린 릴스와 예약된 릴스."""
    out = {}
    for f in Path(root or AUTOMATION / "ig_posted").glob("*-news*.json"):
        r = posted(f.stem, root)
        if r and r.get("at"):
            out[f.stem] = (dt.datetime.fromisoformat(r["at"]), f.stem, True)
    for x in items if items is not None else load_queue():
        if x["key"] not in out and not x.get("hold"):
            out[x["key"]] = (when(x), x["key"], False)
    return sorted(out.values())


# ── 예약하기 전 검사 ─────────────────────────────────────────────
def is_old(topic, at):
    """찍은 지 다섯 해가 넘은 화면인가. topic.made(찍은 해)를 안 적었으면 None."""
    return at.year - int(topic["made"]) >= OLD_YEARS if str(topic.get("made") or "").isdigit() else None


def old_from(line, look=topic_of):
    """(마지막 옛날 영상의 날짜, 다음 옛날 영상을 올릴 수 있는 날) — 없으면 (None, None)."""
    days = [t.date() for t, k, _ in line if is_old(look(k), t)]
    return (max(days), max(days) + dt.timedelta(days=OLD_GAP)) if days else (None, None)


def is_hall(topic):
    """국회 회의장 화면인가 — 원본 주소로 본다."""
    return any(re.search(r"webcast\.go\.kr|assembly\.go\.kr", str(s)) for s in topic.get("src") or [])


def hall_from(line, look=topic_of):
    """(마지막 국회 편의 날짜, 다음 국회 편을 올릴 수 있는 날) — 없으면 (None, None)."""
    days = [t.date() for t, k, _ in line if is_hall(look(k))]
    return (max(days), max(days) + dt.timedelta(days=HALL_GAP)) if days else (None, None)


def place(topic):
    """중심 화면(spec 맨 위 src)이 나온 곳. 표에 없으면 주소의 도메인, 주소가 없으면 빈 글."""
    u = str(topic.get("main") or "")
    return next((name for rx, name in PLACES if re.search(rx, u)), (re.match(r"https?://([^/]+)", u) or ["", ""])[1])


def not_now(topic, at):
    """요즘 이야기에 올라탄 편이 아니면 그 까닭."""
    n = topic.get("now") if isinstance(topic.get("now"), dict) else {}
    try:
        age = (at.date() - dt.date.fromisoformat(str(n.get("date")))).days
    except ValueError:
        age = None
    if n.get("what") and str(n.get("proof") or "").startswith("http") and age is not None and 0 <= age <= NOW_DAYS:
        return ""
    return f"topic.now 에 이 편이 올라탄 요즘 이야기를 적어요 — what(무엇이 화제인가)·date({NOW_DAYS}일 안에 나온 날짜, YYYY-MM-DD)·proof(출처 주소). 없으면 만들지 않아요(운영자 12/29 '나머지는 최신 트렌드로')"


def top_views(key):
    """지금까지 잰 가장 큰 조회수 — metrics/daily 에서."""
    return max((m.get("views") or 0 for _, m in collect().get(key, [])), default=0)


def sequel_problems(topic, line, look, views):
    """topic.sequel = 크게 터진 1편의 키. 터진 편의 다음 편만, 새 내용으로, 세 편까지."""
    root, bad = topic["sequel"], []
    if not any(k == root and done for _, k, done in line):
        return [f"topic.sequel '{root}' 은 올린 릴스가 아니에요 — 1편의 키를 적어요"]
    if views(root) < HIT:
        bad.append(f"1편 {root} 의 조회수가 {views(root):,}회예요 — {HIT:,}회를 넘긴 편만 2편을 내요")
    if (topic.get("story") or "").strip() == (look(root).get("story") or "").strip():
        bad.append("1편과 이야기(topic.story)가 같아요 — 1편에 없던 것을 보여 줘요")
    same = [k for _, k, _ in line if k == root or look(k).get("sequel") == root]
    if len(same) >= SERIES_MAX:
        bad.append(f"같은 이야기가 벌써 {len(same)}편이에요({', '.join(same)}) — {SERIES_MAX}편까지만 내요")
    return bad


def problems(key, at, topic, line, cfg=None, now=None, look=topic_of, views=top_views):
    """예약하면 안 되는 까닭들. line = timeline() 값, look(키) → topic, views(키) → 조회수."""
    s, now, bad = settings(cfg), now or now_kst(), []
    if at <= now:
        bad.append(f"이미 지난 시각이에요({at:%m/%d %H:%M})")
    if at.hour < 6:
        bad.append("새벽 0~6시에는 올리지 않아요")
    if topic.get("hold"):
        bad.append(f"올리지 않기로 한 편이에요: {topic['hold']}")
    if topic.get("kind") not in KINDS:
        bad.append(f"topic.kind 는 {'·'.join(KINDS)} 중 하나예요(지금 {topic.get('kind')})")
    if topic.get("open") not in OPENS:
        bad.append(f"topic.open(첫 화면)은 {'·'.join(OPENS)} 중 하나예요")
    who = {w.strip() for w in topic.get("who") or [] if w.strip()}
    if not who or not topic.get("story"):
        bad.append("topic.who(사람·회사)와 topic.story(한 줄 이야기)를 적어요 — 반복을 막는 데 써요")
    if not re.search(r"\d", topic.get("why") or "") or not any(str(u).startswith("http") for u in topic.get("proof") or []):
        bad.append("topic.why 에 고른 까닭을 숫자로, topic.proof 에 그 출처 주소를 적어요(운영자 '감이 아니라 데이터로')")
    old = is_old(topic, at)
    if old is None:
        bad.append("topic.made 에 중심 화면을 찍은 해를 적어요(예: 2026)")
    elif not old and not_now(topic, at):
        bad.append(not_now(topic, at))
    gap, root = int(s.get("gap_min", 180)), topic.get("sequel")
    if root:
        bad += sequel_problems(topic, [x for x in line if x[1] != key], look, views)
    for t, k, done in line:
        if k == key:
            if done:
                bad.append("이미 올린 편이에요")
            continue
        near = abs((t - at).total_seconds()) / 60
        if near < gap:
            bad.append(f"{k}({t:%m/%d %H:%M})와 {near:.0f}분 차이예요 — {gap}분은 띄워요(가까이 올린 네 번 모두 한 편은 307회 이하였어요)")
        days, o = abs((t.date() - at.date()).days), look(k)
        both = who & set(o.get("who") or [])
        series = bool(root) and (k == root or o.get("sequel") == root)      # 터진 편의 다음 편 — 같은 사람·원본이어도 된다
        if series and days == 0:
            bad.append(f"같은 날 {k} 도 같은 이야기예요 — 이어지는 편은 하루에 하나예요")
        if days < SAME_WHO and both and not series:
            bad.append(f"{k}({t:%m/%d}) 와 같은 사람·회사예요: {', '.join(sorted(both))} — {SAME_WHO}일은 띄워요")
        if days < SAME_SRC and not series and set(topic.get("src") or []) & set(o.get("src") or []):
            bad.append(f"{k}({t:%m/%d}) 와 같은 원본 영상이에요 — {SAME_SRC}일은 띄워요")
        if old and days < OLD_GAP and is_old(o, t):
            bad.append(f"{k}({t:%m/%d}) 도 옛날 영상이에요 — 일주일에 한 편만 올려요({t.date() + dt.timedelta(days=OLD_GAP):%m/%d}부터 돼요). 운영자 12/29")
        if days < HALL_GAP and is_hall(topic) and is_hall(o):
            bad.append(f"{k}({t:%m/%d}) 도 국회 회의장 화면이에요 — 일주일에 한 편만 올려요({t.date() + dt.timedelta(days=HALL_GAP):%m/%d}부터 돼요). 운영자 12/29 '국회말고'")
        if days == 0 and o.get("kind") == topic.get("kind"):
            bad.append(f"같은 날 {k} 도 '{o.get('kind')}'이에요 — 하루 세 편은 형식이 모두 달라야 해요")
        if days == 0 and place(topic) and place(o) == place(topic):
            bad.append(f"같은 날 {k} 도 {place(o)} 영상이에요 — 하루 세 편은 영상이 나온 곳도 모두 달라야 해요(운영자 12/29 '국회말고 영상소스를 더 넓혀줘')")
    return bad


def sha16(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def book(key, day, slot, ok="운영자 12/28 '릴스를 하루에 3개씩 만들어서 올려 줘'", clock=None):
    """검사를 모두 지나면 예약표에 적는다. clock('14:30')을 주면 칸의 시각 대신 그 시각에 — 운영자가 당겨 달라고 했을 때(12/31)."""
    import check_reel
    import news_clip
    folder, items = ROOT / "instagram" / key, load_queue()
    at = dict(slots(day)).get(slot)
    if at is None:
        return [f"{day} 에 '{slot}' 칸이 없어요"]
    if clock:
        at = dt.datetime.combine(at.date(), dt.time(*map(int, clock.split(":"))), tzinfo=at.tzinfo)
    if hidden(f"instagram/{key}/news_reel.mp4"):
        return [f"{key} 영상은 공개 사이트에서 뺐어요 — 새 날짜 폴더로 새로 만들어요(_config.yml)"]
    miss = [n for n in ("news_reel.mp4", "reel_cover.jpg", "caption.txt", "spec.json") if not (folder / n).exists()]
    if miss:
        return [f"{folder.name} 에 {', '.join(miss)} 가 없어요"]
    rest = [x for x in items if x["key"] != key]
    taken = [x["key"] for x in rest if when(x) == at and not x.get("hold")]
    bad = [f"그 칸은 {taken[0]} 이 쓰고 있어요"] if taken else []
    topic = topic_of(key)
    bad += problems(key, at, topic, timeline(rest))
    spec = json.loads((folder / "spec.json").read_text(encoding="utf-8"))
    bad += news_clip.check_spec(spec, (folder / "caption.txt").read_text(encoding="utf-8"))[0]
    bad += [f"영상 검수: {m}" for m in check_reel.check(str(folder / "news_reel.mp4"))[1]]
    made, then = news_clip._gift(key[:10]), news_clip._gift(day)   # 끝 화면 선물은 폴더 이름의 날짜로 찍힌다(12/29~)
    if made and made != then:
        bad.append(f"끝 화면의 선물 '{made}' 은 올리는 날 무렵 끝나요 — 폴더 이름을 {day}-news… 로 바꿔 다시 만들어요")
    if bad:
        return bad
    rest.append({"key": key, "at": at.isoformat(timespec="minutes"), "slot": slot, "sha": sha16(folder / "news_reel.mp4"),
                 "title": topic["title"], "kind": topic["kind"], "why": topic["why"], "ok": ok})
    save_queue(rest, stopped={k: t for k, t in load_stopped().items() if k != key})
    return []


# ── 올리기 (GitHub Actions) ─────────────────────────────────────
def last_moment(x, items, cfg=None):
    """이 편을 늦게라도 올릴 수 있는 마지막 시각 — 두 시간 안, 그리고 다음 편 두 시간 전까지."""
    late = when(x) + dt.timedelta(minutes=int(settings(cfg).get("late_min", 120)))
    later = [when(y) for y in items if when(y) > when(x) and not y.get("hold")]
    return max(when(x), min([late] + [t - dt.timedelta(minutes=120) for t in later[:1]]))


def pending(items, root=None):
    return [x for x in items if not x.get("hold") and not posted(x["key"], root)]


def waiting(items, now, cfg=None, root=None):
    """이 사슬이 올릴 예약 — 이른 순서. by=session 은 따로 예약한 세션이 올린다(12/28~12/30 세 편)."""
    return [x for x in pending(items, root) if x.get("by") != "session" and now <= last_moment(x, items, cfg)]


def missed(items, now, cfg=None, root=None):
    return [x for x in pending(items, root) if now > last_moment(x, items, cfg)]


def _gh(*args):
    r = subprocess.run(["gh", "api", *args], capture_output=True, text=True)
    if r.returncode:
        print(f"    ✗ gh: {(r.stderr or r.stdout).strip()[:200]}", flush=True)
        return None
    return json.loads(r.stdout) if r.stdout.strip() else {}


def _pull():
    subprocess.run(["git", "pull", "-q", "--ff-only", "origin", "main"], capture_output=True)


def public_is(key, sha, tries=16):
    """공개 주소의 영상이 검수한 그 파일인가 — 새로 올린 파일은 몇 분 뒤에 바뀐다. '' 이면 같다."""
    url, got = f"{load_config()['site_url'].rstrip('/')}/instagram/{key}/news_reel.mp4", "못 읽음"
    for i in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=120) as r:
                got = hashlib.sha256(r.read()).hexdigest()[:16]
        except OSError as e:
            got = f"못 읽음({e})"
        if got == sha:
            return ""
        if i < tries - 1:
            time.sleep(30)
    return f"공개된 영상이 검수한 파일과 달라요(예약표 {sha} · 공개 {got})"


def post_one(x):
    """검수한 그 파일인지 보고 게시 실행을 부른 뒤 끝을 확인한다. '' 이면 성공, 아니면 까닭."""
    why = public_is(x["key"], x["sha"])
    if why:
        return why
    wf, stop = f"repos/{REPO}/actions/workflows/post-instagram.yml", time.time() + 60 * 60   # 앞 실행이 게시 줄을 잡고 있을 수 있다
    while time.time() < stop:
        _pull()
        if x["key"] in load_stopped() or all(y["key"] != x["key"] or y.get("hold") for y in load_queue()):   # 기다리거나 밀려난 사이에 취소했다
            return GONE
        before = {r["id"] for r in (_gh(f"{wf}/runs?event=workflow_dispatch&per_page=20") or {}).get("workflow_runs", [])}
        if _gh("-X", "POST", f"{wf}/dispatches", "-f", "ref=main", "-f", "inputs[mode]=post", "-f", f"inputs[key]={x['key']}", "-f", "inputs[only]=news") is None:
            time.sleep(30)
            continue
        run = None
        while time.time() < stop:
            time.sleep(20)
            runs = (_gh(f"{wf}/runs?event=workflow_dispatch&per_page=20") or {}).get("workflow_runs", [])
            new = [r for r in runs if r["id"] not in before]
            run = next((r for r in runs if run and r["id"] == run["id"]), new[-1] if new else run)
            if run and run["status"] == "completed":
                break
        for _ in range(4):
            _pull()
            if posted(x["key"]):
                print(f"  ✓ {x['key']} 게시 {posted(x['key']).get('permalink')}", flush=True)
                return ""
            time.sleep(15)
        if x["key"] in load_stopped():      # 게시 실행이 공개 직전에 취소를 보고 멈췄다
            return GONE
        if not run or run.get("conclusion") != "cancelled":   # 줄을 서다 밀려난 것만 다시 부른다 — 실패는 이미 올라갔을 수 있어 다시 하지 않는다
            return f"게시 실행이 {(run or {}).get('conclusion') or '끝나지 않음'}(으)로 끝났어요"
        print("    다른 게시 실행에 밀려 취소됨 — 다시 부른다", flush=True)
    return "한 시간 안에 게시 차례가 오지 않았어요"


def others_posted():
    """카드·위클리·릴스를 올린 시각들 — 인스타는 30분 안에 두 번 올리면 막는다."""
    out = []
    for f in (AUTOMATION / "ig_posted").glob("20*.json"):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        out += [dt.datetime.fromisoformat(v["at"]) for v in d.values() if isinstance(v, dict) and v.get("id") and v.get("at")]
    return out


def tell(key, title, why=""):
    """올린 링크(why 가 있으면 못 올린 이유)를 운영자 메일로. 메일이 안 가도 게시는 계속한다.
    못 올렸을 때 — 봇이 다시 부른 실행은 실패해도 alerts.yml 이 돌지 않아 여기서 알리고, 사람·세션이 부른 실행은 alerts.yml 이 알리므로 겹치지 않게 넘어간다."""
    try:
        import alert
        if not why:
            return alert.mail_reel(key, title)
        if os.environ.get("GITHUB_TRIGGERING_ACTOR") == "github-actions[bot]":
            return alert.send_mail(f"{alert.SUBJECT} · 릴스를 못 올렸어요", f"{title}\n이유: {why}\n\n남은 릴스는 이어서 올려요. 이 편은 13:05 릴스 세션이 다른 칸으로 옮겨요.")
    except Exception as e:   # noqa: BLE001 — 알림 때문에 게시가 멈추면 안 된다
        print(f"::warning::릴스 메일을 보내지 못했어요 — {type(e).__name__}: {e}")
    return None


def chain(max_min=290, skip=(), horizon_h=9):
    """다음 예약까지 기다렸다 올리고, 남은 칸이 있으면 이어서. 작업 하나의 제한(6시간)이 가까우면 자기를 다시 부르고 끝난다."""
    end, skip, told = now_kst() + dt.timedelta(minutes=max_min), set(skip), None

    def again():
        args = ["-X", "POST", f"repos/{REPO}/actions/workflows/reels.yml/dispatches", "-f", "ref=main"]
        _gh(*args, *(["-f", f"inputs[skip]={','.join(sorted(skip))}"] if skip else []))

    while True:
        _pull()
        now, items = now_kst(), load_queue()
        todo = [x for x in waiting(items, now) if x["key"] not in skip]
        if not todo or when(todo[0]) - now > dt.timedelta(hours=horizon_h):   # 밤에는 끝낸다 — 아침 새 호 푸시나 새벽 예약이 다시 부른다
            print(f"{now:%m/%d %H:%M} 기다릴 릴스가 없어 끝냄" + (f" · 다음 {todo[0]['at']} {todo[0]['title']}" if todo else ""))
            return 0
        x = todo[0]
        at = max([when(x) - dt.timedelta(minutes=LEAD)] + [t + dt.timedelta(minutes=API_GAP) for t in others_posted() if t <= now])
        if at > last_moment(x, items):
            print(f"::error::릴스 {x['key']} — 앞 게시물과 30분을 띄우면 너무 늦어 오늘은 올리지 않아요")
            skip.add(x["key"])
            again()
            tell(x["key"], x["title"], "앞 게시물과 30분을 띄우면 너무 늦어요")
            return 1
        if now < at:
            if now >= end:
                print(f"{now:%H:%M} 다음 {at:%H:%M} {x['title']} — 이어서 기다리게 다시 부른다")
                again()
                return 0
            if told != (x["key"], at):
                told = (x["key"], at)
                print(f"{now:%H:%M} {x['slot']} '{x['title']}' 를 {at:%H:%M} 까지 기다림", flush=True)
            time.sleep(max(1, min((at - now).total_seconds(), (end - now).total_seconds(), 600)))   # 10분마다 예약표를 다시 읽는다
            continue
        print(f"{now:%H:%M} 올린다: {x['key']} {x['title']}", flush=True)
        why = post_one(x)
        if why == GONE:
            print(f"  {x['key']} 는 예약을 취소해 올리지 않음", flush=True)
            skip.add(x["key"])
            continue
        if why:
            print(f"::error::릴스 {x['key']} 를 못 올렸어요 — {why}")
            skip.add(x["key"])
            again()      # 남은 편은 새 실행이 맡고, 이 실행은 실패로 끝나 알림 메일이 바로 간다
            tell(x["key"], x["title"], why)
            return 1
        tell(x["key"], x["title"])


def wake(horizon_h=9):
    """오늘 올릴 예약이 남았는데 기다리는 실행이 없으면 부른다 — 08:20 점검과 13:05 제작이 한 번씩(깃허브 예약은 몇 시간씩 늦는다)."""
    now = now_kst()
    left = [x for x in waiting(load_queue(), now) if when(x) - now <= dt.timedelta(hours=horizon_h)]
    if not left:
        return "오늘 더 기다릴 예약이 없어요"
    nxt, wf = f"다음 {when(left[0]):%H:%M} {left[0]['title']}", f"repos/{REPO}/actions/workflows/reels.yml"
    runs = _gh(f"{wf}/runs?per_page=10")
    if runs is None:
        return f"✗ 게시 실행을 못 봤어요 — {nxt}"
    if any(r["status"] != "completed" for r in runs.get("workflow_runs", [])):
        return f"✓ 게시 실행이 기다리는 중 — {nxt}"
    return (f"✓ 기다리는 실행이 없어 불렀어요 — {nxt}" if _gh("-X", "POST", f"{wf}/dispatches", "-f", "ref=main") is not None
            else f"✗ 게시 실행을 못 불렀어요 — {nxt}")


# ── 성과 비교 ───────────────────────────────────────────────────
def day_after(snaps, at):
    """[(잰 때, 숫자)] → 하루 뒤(20~50시간) 첫 값. 아직 하루가 안 됐으면 가장 새 값과 나이."""
    rows = sorted((t, m) for t, m in ((t, m) for t, m in snaps) if m.get("views") is not None)
    ages = [((t - at).total_seconds() / 3600, m) for t, m in rows]
    good = [a for a in ages if 20 <= a[0] <= 50]
    return (good[0] if good else ages[-1]) if ages else (None, None)


def collect(folder=None):
    """{키: [(잰 때, 숫자)]} — metrics/daily 에서."""
    out = {}
    for f in sorted(Path(folder or AUTOMATION / "metrics" / "daily").glob("20*.json")):
        try:
            d = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            continue
        t = dt.datetime.fromisoformat(d["collected_at"]) if d.get("collected_at") else None
        for k, m in ((d.get("instagram") or {}).get("news_reels") or {}).items():
            if t and m.get("at"):
                out.setdefault(k, []).append((t, m))
    return out


def hold(m):
    """3초를 넘긴 사람이 본 비율(%) — 평균 시청에서 3초 안에 넘긴 사람(1.5초 봤다고 친다)을 덜어 낸 값. 되돌려 본 사람이 많으면 100 을 넘는다."""
    skip, avg, sec = m.get("skip"), m.get("avg_watch_s"), m.get("seconds")
    if skip is None or not avg or not sec or skip >= 95:
        return None
    skip /= 100
    return max(0, round(100 * (avg - 1.5 * skip) / (1 - skip) / sec))


def held(r):
    """얼마나 붙잡았나 — 12/31 까지 13편: 58% 이상 일곱 편은 하루 만에 모두 630회 이상, 45% 가 안 된 다섯 편은 모두 230회 이하(표본이 적다 — 1월 중순에 다시 본다)."""
    h = r.get("hold")
    return None if h is None else "58% 이상" if h >= 58 else "45~57%" if h >= 45 else "45% 안 됨"


def together(rows, by):
    """조회수와 같이 움직인 정도(순위 상관, 1 이면 똑같이·0 이면 상관없음) — 다섯 편이 안 되면 None."""
    pairs = [(by(r), r["views"]) for r in rows if by(r) is not None]
    if len(pairs) < 5:
        return None
    rank = lambda v: [sum(o < x for o in v) + (sum(o == x for o in v) - 1) / 2 for x in v]   # noqa: E731
    a, b = rank([p[0] for p in pairs]), rank([p[1] for p in pairs])
    m = (len(pairs) - 1) / 2
    up, da, db = sum((x - m) * (y - m) for x, y in zip(a, b)), sum((x - m) ** 2 for x in a), sum((y - m) ** 2 for y in b)
    return round(up / (da * db) ** .5, 2) if da and db else None


def table(snaps=None, look=topic_of):
    rows = []
    for k, h in (snaps if snaps is not None else collect()).items():
        at = dt.datetime.fromisoformat(h[-1][1]["at"])
        age, m = day_after(h, at)
        if m is None:
            continue
        t, reach = look(k), m.get("reach") or 0
        w = m if m.get("skip") is not None else next((x for tm, x in sorted(h, key=lambda y: y[0]) if x.get("skip") is not None), {})   # 12/31 부터 재서 앞선 편은 처음 잰 값을 쓴다
        rows.append({"key": k, "at": at, "age": round(age), "views": m["views"], "saved": m.get("saved") or 0, "shares": m.get("shares") or 0,
                     "likes": m.get("likes") or 0, "rate": round(100 * m["avg_watch_s"] / m["seconds"]) if m.get("avg_watch_s") and m.get("seconds") else None,
                     "sec": m.get("seconds"), "send": round(1000 * ((m.get("saved") or 0) + (m.get("shares") or 0)) / reach, 1) if reach >= 300 else None,
                     "skip": w.get("skip"), "hold": hold(w), "kind": t.get("kind") or "?", "open": t.get("open"), "title": t.get("title") or k})
    gap = int(settings().get("gap_min", 180)) * 60
    for r in rows:      # 가까이 올린 둘 중 덜 본 편 — 소재 탓이 아니라 서로 밀린 것이라 형식·시간대 비교에서 뺀다
        r["pushed"] = any(o is not r and abs((o["at"] - r["at"]).total_seconds()) < gap and o["views"] > r["views"] for o in rows)
    return sorted(rows, key=lambda r: r["at"])


FEW = 50     # 하루가 지나도 이만큼도 안 보인 편은 올렸다 지운 것이라(12/25 23:16 — 9회) 비율이 뜻이 없다


def fair(rows):
    """비교에 쓰는 편 — 하루쯤 지났고, 다른 릴스에 밀리거나 지운 편이 아닌 것."""
    return [r for r in rows if r["age"] >= 12 and not r.get("pushed") and r["views"] >= FEW]


def group(rows, by):
    out = {}
    for r in rows:
        out.setdefault(by(r), []).append(r)
    return sorted(((g, len(v), int(statistics.median(x["views"] for x in v)), sum(x["saved"] + x["shares"] for x in v)) for g, v in out.items() if g), key=lambda x: -x[2])


def band(sec):
    return None if not sec else "30초까지" if sec <= 30 else "31~45초" if sec <= 45 else "46~60초" if sec <= 60 else "60초 넘음"


def part(t):
    return "아침(6~11시)" if 6 <= t.hour < 11 else "점심(11~15시)" if t.hour < 15 and t.hour >= 11 else "오후(15~18시)" if 15 <= t.hour < 18 else "저녁(18~22시)" if 18 <= t.hour < 22 else "밤(22시~)"


def next_kinds(rows, days=14, now=None):
    """다음 날 세 편의 형식 — '유행' 하나(운영자 12/29 '최신 트렌드로') + 최근 2주에 하루 뒤 조회 중간값이 가장 높은 것(두 편 넘게 올린 것 중) + 가장 덜 해 본 것."""
    now = now or now_kst()
    new = [r for r in fair(rows) if r["kind"] in KINDS and (now - r["at"]).days < days]
    med = [g for g, n, _, _ in group(new, lambda r: r["kind"]) if n >= 2]
    count = {k: sum(r["kind"] == k for r in new) for k in KINDS}
    best = ["유행"] + [g for g in med if g != "유행"][:1]
    for k in sorted(KINDS, key=lambda k: count[k]):       # 아직 표본이 모자라면 덜 해 본 것부터 채운다
        if len(best) < 3 and k not in best:
            best.append(k)
    return best


def results(write=True):
    rows = table()
    L = ["# 릴스 성과 비교 — 하루 뒤 숫자로", "", "`python3 automation/reels.py results` 가 다시 쓴다. 올린 지 20~50시간 사이에 처음 잰 값이다(아직 하루가 안 된 편은 지금 값과 나이).",
         "'저장·공유'는 도달 1,000명당 저장+공유 수(도달 300명 넘는 편만). '밀림'은 세 시간 안에 올린 다른 릴스가 더 많이 보인 편, '지움'은 올렸다 지워 거의 안 보인 편 — 아래 비교에서는 뺐다.", "", "| 올린 때 | 제목 | 형식 | 길이 | 조회 | 3초에 넘김 | 남은 사람이 본 비율 | 평균 본 비율 | 저장 | 공유 | 저장·공유 | 나이 |", "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in reversed(rows):
        L.append(f"| {r['at']:%m/%d %H:%M} | {r['title']} | {r['kind']} | {r['sec'] or '–'}초 | {r['views']:,} | {str(round(r['skip'])) + '%' if r['skip'] is not None else '–'} | {str(r['hold']) + '%' if r['hold'] is not None else '–'} | {str(r['rate']) + '%' if r['rate'] else '–'} | {r['saved']} | {r['shares']} | {r['send'] if r['send'] is not None else '–'} | {r['age']}시간{' · 밀림' if r['pushed'] else ' · 지움' if r['age'] >= 12 and r['views'] < FEW else ''} |")
    L += ["", "'3초에 넘김'은 인스타가 재 준 값, '남은 사람이 본 비율'은 3초를 넘긴 사람이 평균 몇 %까지 봤나(되돌려 보면 100%를 넘는다)."]
    for name, by in (("붙잡은 정도", held), ("첫 화면", lambda r: r["open"]), ("형식", lambda r: r["kind"] if r["kind"] in KINDS else None), ("시간대", lambda r: part(r["at"])), ("길이", lambda r: band(r["sec"]))):
        L += ["", f"## {name}별 (조회 중간값 순)", "", f"| {name} | 편수 | 조회 중간값 | 저장+공유 합 |", "|---|---|---|---|"]
        L += [f"| {g} | {n} | {med:,} | {ss} |" for g, n, med, ss in group(fair(rows), by)]
    F = fair(rows)
    moves = [(n, together(F, by)) for n, by in (("남은 사람이 본 비율", lambda r: r["hold"]), ("3초를 넘긴 비율", lambda r: None if r["skip"] is None else -r["skip"]), ("길이", lambda r: r["sec"]))]
    if any(v is not None for _, v in moves):
        L += ["", "## 조회수와 같이 움직인 것 (1 이면 똑같이, 0 이면 상관없음)", "", " · ".join(f"{n} {v}" for n, v in moves if v is not None)]
    H = sorted((r for r in F if r["hold"] is not None), key=lambda r: -r["hold"])
    if len(H) >= 4:
        line = lambda r: f"{r['title']}({r['hold']}%, {r['views']:,}회)"   # noqa: E731
        L += ["", "**끝까지 붙잡은 편**: " + " · ".join(map(line, H[:3])), "", "**중간에 놓친 편**: " + " · ".join(map(line, H[::-1][:3])),
              "", "새 편을 고르기 전에 두 줄을 견준다 — 붙잡은 편의 짜임(물음 하나를 끝까지)을 따르고, 놓친 편의 짜임(여러 장면 모음)은 피한다."]
    L += ["", f"**다음 세 편의 형식(제안)**: {' · '.join(next_kinds(rows))} — 요즘 유행 하나 + 최근 2주에 가장 잘된 것 + 덜 해 본 것. 두 편도 안 올린 형식은 아직 판단하지 않는다."]
    text = "\n".join(L) + "\n"
    if write:
        RESULTS.write_text(text, encoding="utf-8")
    return text


def gate(day=None, cfg=None):
    """'' 이면 오늘 릴스를 만든다. 까닭이 있으면 쉰다 — 토큰이 모자란 날은 뉴스레터가 먼저다(운영자 12/23)."""
    cfg = cfg or load_config()
    day = day or now_kst().date().isoformat()
    s = settings(cfg)
    if not s.get("from") or day < s["from"] or (s.get("until") and day > s["until"]):
        return "하루 세 편 기간이 아니에요(config.reels.from·until)"
    from check_today import holidays
    due = weekday_ko(parse_date(day)) in cfg["publish_days"] and not (cfg.get("skip_kr_public_holidays") and day in holidays()[0])
    if due and not (ROOT / f"{day}.html").exists():
        return "오늘 호가 나가지 못했어요 — 남은 사용량은 뉴스레터에 먼저 써요"
    return ""


def tidy(days=1, since=None, now=None):
    """올린 지 하루 지난 릴스의 영상 파일만 뺀다 — 인스타에 그대로 있고 지난 커밋에서 되살릴 수 있다. 표지·캡션·원고는 기록으로 남긴다.
    공개 사이트가 1GB 를 넘어 배포 경고가 떴다(12/28 — 메일 사진·카드도 여기서 나간다). 세 편 시작(12/29) 전 영상은 운영자가 정한 뒤 since 로."""
    import collect_metrics as cm
    now, since, gone = now or now_kst(), since or settings().get("from", "9999"), []
    try:
        lengths = json.loads(cm.LENGTHS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lengths = {}
    for f in sorted((ROOT / "instagram").glob("20*-news*/news_reel.mp4")):
        p = posted(f.parent.name)
        if f.parent.name[:10] >= since and p and p.get("at") and now - dt.datetime.fromisoformat(p["at"]) > dt.timedelta(days=days):
            sec = cm._clip_seconds(f.parent.name)
            if not sec:      # 길이를 모르면 끝까지 본 비율을 다시 못 낸다 — 남겨 둔다
                print(f"  {f.parent.name} 길이를 못 읽어 남겨 둠")
                continue
            lengths[f.parent.name] = sec
            cm.LENGTHS.write_text(json.dumps(lengths, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")   # 지우기 전에 적는다
            gone.append((f.parent.name, f.stat().st_size))
            f.unlink()
    return gone


def unpublished():
    """공개 사이트에 올리지 않는 파일 꼴 — _config.yml 의 exclude(카드 그림 원본, 12/28~)."""
    try:
        t = (ROOT / "_config.yml").read_text(encoding="utf-8")
    except OSError:
        return []
    return re.findall(r'^\s*-\s*"([^"]+)"', t.split("\nexclude:", 1)[-1], re.M)


def hidden(path, pats=None):
    """공개 사이트에서 뺀 파일인가 — 폴더째 뺀 것(automation 등)도 센다. 12/31 까지는 폴더를 못 세어 사이트를 66MB 크게 쟀다."""
    return any(fnmatch.fnmatchcase(path, p) or path.startswith(p + "/") for p in (unpublished() if pats is None else pats))


def site_mb():
    """공개 사이트(저장소 main 에서 unpublished 를 뺀 것) 크기 MB — 못 재면 None."""
    r = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "-r", "-l", "HEAD"], capture_output=True, text=True)
    pats = unpublished()
    n = [int(size) for size, path in re.findall(r"^\S+ blob \S+\s+(\d+)\t(.*)$", r.stdout, re.M)
         if not hidden(path, pats)]
    return round(sum(n) / 1e6) if n else None


def not_yet(now=None, cfg=None):
    """새 릴스를 만들기 시작하는 시각(config reels.make_from) 전이면 그 시각, 아니면 None. 그동안은 숫자 읽기까지만 한다(운영자 1/2)."""
    t = str(settings(cfg).get("make_from") or "")
    at = dt.datetime.fromisoformat(t).replace(tzinfo=now_kst().tzinfo) if t else None
    return at if at and (now or now_kst()) < at else None


def plan(days=3, now=None):
    now, items = now or now_kst(), load_queue()
    line, why = timeline(items), gate(now.date().isoformat())
    wait = not_yet(now)
    L = [f"오늘 만들기: 숫자 읽기까지만 — 새 릴스는 {wait:%m/%d %H:%M}부터 만든다(운영자 1/2). 빈 칸은 비워 둔다" if wait else f"오늘 만들기: {'쉼 — ' + why if why else '한다'}", "", "앞으로의 칸"]
    for i in range(days + 1):
        day = (now.date() + dt.timedelta(days=i)).isoformat()
        for name, at in slots(day):
            hit = [k for t, k, _ in line if abs((t - at).total_seconds()) <= 90 * 60]
            word = f"{hit[0]} {topic_of(hit[0])['title']}" + (" (올림)" if posted(hit[0]) else " (예약)") if hit else ("지나감" if at < now else "빈 칸")
            L.append(f"  {day[5:]} {weekday_ko(parse_date(day))} {name} {at:%H:%M} | {word}")
    for t, k, done in line:      # 시각을 따로 정한 편(book --at) — 칸 줄에는 안 보인다
        if now.date() <= t.date() <= now.date() + dt.timedelta(days=days) and all(abs((t - at).total_seconds()) > 90 * 60 for _, at in slots(t.date().isoformat())):
            L.append(f"  {t:%m-%d} {weekday_ko(t.date())} 따로 {t:%H:%M} | {k} {topic_of(k)['title']}" + (" (올림)" if done else " (예약)"))
    L += [f"  놓친 편: {x['key']} {x['title']} — cancel 하고 다른 칸에 book" for x in missed(items, now) if (now - when(x)).days < 3]
    L += ["", "지난 2주와 예약된 이야기 — 같은 사람·회사·이야기는 고르지 않는다"]
    for t, k, done in line:
        if (now - t).days < 14:
            o = topic_of(k)
            L.append(f"  {t:%m/%d} {o.get('kind') or '?'} · {place(o) or '?'} | {o['title']} | {', '.join(o.get('who') or [])} | {o.get('story') or ''}")
    L += ["", "다음 세 편의 형식(제안): " + " · ".join(next_kinds(table(), now=now))]
    last, free = old_from(line)
    L += [f"옛날 영상(찍은 지 {OLD_YEARS}년 넘은 화면): " + (f"마지막 {last:%m/%d} → 다음은 {free:%m/%d}부터 한 편" if last else "지금 한 편 올릴 수 있어요")
          + f". 나머지는 {NOW_DAYS}일 안의 요즘 이야기(topic.now)가 있어야 예약돼요 — reel_trends.py"]
    last, free = hall_from(line)
    L += ["국회 회의장 화면: " + (f"마지막 {last:%m/%d} → 다음은 {free:%m/%d}부터 한 편" if last else "지금 한 편 올릴 수 있어요") + ". 다른 최근 화면을 먼저 찾아요 — find_clips.py --new"]
    mb = site_mb()
    if mb:
        L.append(f"사이트 크기 {mb:,}MB" + (" — 1GB 를 넘겨 배포가 실패할 수 있어요. tidy 를 돌리고, 그래도 넘으면 보고 첫머리에 적는다" if mb > 1000 else ""))
    return L


def main(argv=None):
    ap = argparse.ArgumentParser(description="릴스 하루 세 편")
    ap.add_argument("cmd", choices=["plan", "book", "cancel", "results", "tidy", "wake", "chain", "link"])
    ap.add_argument("key", nargs="?")
    ap.add_argument("--date")
    ap.add_argument("--slot", choices=NAMES)
    ap.add_argument("--at", help="칸의 시각 대신 쓸 시각(14:30 꼴) — 운영자가 당겨 달라고 했을 때만")
    ap.add_argument("--ok", help="운영자 승인 한 줄(따로 받았으면)")
    ap.add_argument("--max-min", type=int, default=290)
    ap.add_argument("--skip", default="", help="chain: 앞 실행에서 못 올린 키(쉼표)")
    ap.add_argument("--since", help="tidy: 이 날짜 뒤 편부터(기본은 하루 세 편을 시작한 날)")
    a = ap.parse_args(argv)
    if a.cmd == "plan":
        print("\n".join(plan()))
    elif a.cmd == "results":
        print(results())
    elif a.cmd == "link":      # 올라간 릴스 하나의 링크 메일만(reels.yml 의 link 입력 — 시험·다시 보내기)
        return 0 if tell(a.key, "") else 1
    elif a.cmd == "tidy":
        gone = tidy(since=a.since)
        print(f"영상 파일 {len(gone)}편 · {sum(n for _, n in gone) / 1e6:.0f}MB 뺌" + "".join(f"\n  {k}" for k, _ in gone))
    elif a.cmd == "wake":
        print(wake())
    elif a.cmd == "chain":
        return chain(a.max_min, [k for k in a.skip.split(',') if k])
    elif not a.key:
        ap.error("키를 적어요")
    elif a.cmd == "cancel":
        items = load_queue()
        hit = any(x["key"] == a.key for x in items)
        if hit:
            save_queue([x for x in items if x["key"] != a.key], stopped={**load_stopped(), a.key: now_kst().isoformat(timespec="minutes")})
        print("뺐어요 — 커밋·푸시해야 멈춰요(이미 뜬 게시 실행도 공개 직전에 이 기록을 봐요). 다른 칸에 올리려면 다시 book" if hit else "예약표에 없는 키예요")
    else:
        if not a.date or not a.slot:
            ap.error("--date 와 --slot 을 적어요")
        bad = book(a.key, a.date, a.slot, clock=a.at, **({"ok": a.ok} if a.ok else {}))
        if bad:
            print("✗ 예약하지 않았어요\n" + "\n".join(f"  · {b}" for b in bad))
            return 1
        print(f"✓ {a.key} → {a.date} {a.slot} {a.at or format(dict(slots(a.date))[a.slot], '%H:%M')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
