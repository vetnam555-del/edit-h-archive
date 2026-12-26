#!/usr/bin/env python3
"""예비 호(개선 A-2) — 제작 루틴이 멈춘 날, Claude 없이 GitHub Actions 만으로 발행할 '지난 호 다시 보기' 원고를 만든다.

07:05 제작 루틴이 사용량 한도·오류로 08:05(KST)까지 오늘 호를 올리지 못하면 rewind.yml 이 이 스크립트로
content/{날짜}.json 을 만들고 build_issue.py 로 뉴스레터·카드를 빌드한 뒤 발송·게시를 돌린다.
**새로 취재하지 않는다** — 최근 3주 안에 이미 사실 확인을 거쳐 발행한 이야기(원고 JSON)만 다시 엮는다(주간 특집과 같은 원칙).
출처 옆 날짜가 처음 실린 날이라, 에디터 H 노트에서 '다시 보기'임을 밝힌다.

  python3 automation/build_rewind.py --wait            # 새벽 예약 실행: 08:05 까지 기다린다(그 사이 오늘 호가 main 에 오면 일찍 끝냄) → go=true/false
  python3 automation/build_rewind.py --need            # 오늘 예비 호가 필요한지(발행일인데 08:05 까지 오늘 호가 없음) → need=true/false
  python3 automation/build_rewind.py [--date YYYY-MM-DD] [--dry-run]   # content/{날짜}.json 작성(드라이런은 출력만)

고르는 법: H PICK = 형식 2 호의 H PICK(심층 필드가 있어야 한다) 중 성과표 점수가 가장 높은 것, 나머지 4개 = 카드가 있던
이야기 중 태그가 겹치지 않게 점수·최신 순. '오늘·내일·어제·이번 주'처럼 시점이 지난 표현이 든 이야기와 어제 호는 되도록 뺀다.
그날·그 연휴에만 맞는 이야기(날씨·이번 주 일정 태그, 제목·결론에 요일·연휴·명절)는 다른 후보로 다섯을 채울 수 있으면 싣지 않는다.
앞선 예비 호에 이미 실린 이야기도 되도록 뺀다(사용량 한도처럼 며칠 이어지는 장애에 같은 호가 되풀이되지 않게).
"""
import argparse
import copy
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith import content  # noqa: E402
from edith.common import AUTOMATION, CONTENT_DIR, MANIFEST, ROOT, load_config, now_kst, parse_date, weekday_ko  # noqa: E402

POOL_DAYS = 21
DEADLINE = (8, 5)   # 이 시각(KST)까지 오늘 호가 없으면 예비 호를 낸다(07:05 제작 루틴 목표 07:45 + 20분 여유, 발송 08:00 — 2026-11-14~. 10/16~11/13 은 08:35)
MAX_WAIT = dt.timedelta(minutes=340)   # --wait 최대 대기(rewind.yml wait 작업 timeout 350분 안)
POLL = 300   # --wait 중 오늘 호가 올라왔는지 보는 간격(초)
_STALE = re.compile(r"오늘|내일|어제|모레|이번\s?주|다음\s?주|주말|지금 바로")


def _scores():
    """{호 날짜: 인스타 점수} — 최신 성과표 스냅숏. 없으면 {}."""
    snaps = sorted((AUTOMATION / "metrics" / "daily").glob("*.json"))
    if not snaps:
        return {}
    from collect_metrics import score
    posts = (json.loads(snaps[-1].read_text(encoding="utf-8")).get("instagram") or {}).get("posts") or {}
    return {day: score(row) or 0 for day, row in posts.items()}


def _stale(*texts):
    return any(_STALE.search(t or "") for t in texts)


# 2026-10-14 회고: 10/3 호 '연휴 날씨'(아침 5도, 일요일 밤부터 비)가 열하루 뒤 평일 예비 호에 그대로 나갔다 — 숫자 날짜만 거르고
# 요일·연휴는 못 봤다. 그날·그 연휴에만 맞는 이야기는 태그(날씨·이번 주 일정…)나 제목·결론·카드 제목의 요일·연휴·명절로 알아본다.
# 본문은 보지 않는다('주말 매출'처럼 배경으로 나온 말까지 막으면 후보가 너무 준다).
_DATED_TAG = re.compile(r"날씨|일정|연휴|명절|추석|설날|이번\s?주|주말")
# 공휴일·기념일 이름도('한글날 휴장'·'개천절 할인' — Codex 리뷰). 맨 '주말'은 '저녁·주말에' 같은 일반 표현이라 뺀다
_DATED = re.compile(r"[월화수목금토일]요일|연휴|명절|(?:이번|지난|다음|오는|이)\s?주말|(?:이번|지난|다음)\s?주(?![말간])|신정|설날|삼일절|노동절|어린이날|부처님\s?오신\s?날|석가탄신일"
                    r"|현충일|제헌절|광복절|추석|개천절|한글날|성탄절|크리스마스|(?:대체|임시)\s?공휴일|핼러윈|할로윈|블랙\s?프라이데이|빼빼로\s?데이")


def _dated(story, spec, title=None):
    """그날·그 연휴에만 맞는 이야기인가 — 예비 호에선 다른 후보가 모자랄 때만 싣는다."""
    return bool(_DATED_TAG.search(story.get("tag") or "")) or any(
        _DATED.search(t or "") for t in (title or story.get("title"), story.get("takeaway"), spec.get("headline"), spec.get("takeaway")))


# 박힌 날짜: '10월 7일', '7일', '12~16일'(끝 날짜), '11월 16~27일', '2027년 5월 1일', '내년 1월 5일'.
# '7일간·7일 동안·최근 7일·영업일 2~3일이 걸려요'처럼 기간은 날짜가 아니다(Codex 리뷰).
_DAY = re.compile(r"(?:(\d{4})년\s*|(내년)\s*)?(?:(\d{1,2})월\s*)?(?:\d{1,2}\s*[~∼–-]\s*)?(\d{1,2})일"
                  r"(?!\s*(?:간|동안|이내|안에|째|마다|치|연속|만에|이상|정도|쯤|씩|분|[이가]\s*(?:걸|지나|남)))")
_SPAN_BEFORE = re.compile(r"(?:최근|영업일|약|최대|최소|평균|매|하루|무려)\s*$")


def _dates(text, base):
    """text 에 박힌 날짜들(범위는 끝 날짜) — base(원래 호 날짜) 기준으로 연·월을 채운다. 월이 없으면 앞에 나온 월, 그것도 없으면 base 의 월
    (base 의 날보다 작으면 다음 달), 연이 없으면 base 의 연(반년 넘게 앞이면 다음 해). '7일 전에'는 그 전날까지(Codex 리뷰).
    2026-10-10 회고: 10/3 호 결론 '7일 전에'가 10/10 예비 호에 그대로 나갔다."""
    text = text or ""
    out, month, year = [], None, None
    for m in _DAY.finditer(text):
        if _SPAN_BEFORE.search(text[:m.start()]):
            continue
        if m.group(1):
            year = int(m.group(1))
        elif m.group(2):
            year = base.year + 1
        if m.group(3):
            month = int(m.group(3))
        day = int(m.group(4))
        y, mon = year or base.year, month or base.month
        if month is None and day < base.day:
            mon += 1
        if mon > 12:
            mon, y = mon - 12, y + 1
        try:
            d = dt.date(y, mon, day)
        except ValueError:
            continue
        if year is None and (base - d).days > 180:   # 12월 호의 '1월 5일'
            d = d.replace(year=d.year + 1)
        if re.match(r"\s*전(?:에|까지)?", text[m.end():]):   # '7일 전에' — 7일엔 이미 늦다
            d -= dt.timedelta(days=1)
        out.append(d)
    return out


def _expired(text, base, on):
    """날짜가 박힌 문장인데 그 날짜가 모두 on(독자가 받는 날)보다 앞이다 — 이미 지난 할 일."""
    ds = _dates(text, parse_date(base))
    return bool(ds) and max(ds) < parse_date(on)


_WEEKDAY = re.compile(r"(?:(다음|지난|이번|오는|이)\s?)?(?:([월화수목금토일])요일|(주말))")
# 날짜가 해마다 같은 날 — 체크리스트의 '한글날 전에'를 실제 날짜로 풀어 아직 남았는지 본다(Codex 리뷰). 설날·추석·부처님오신날은 holidays_kr.json 에서
_FIXED_DAYS = {"신정": (1, 1), "삼일절": (3, 1), "노동절": (5, 1), "어린이날": (5, 5), "현충일": (6, 6), "제헌절": (7, 17), "광복절": (8, 15), "개천절": (10, 3),
               "한글날": (10, 9), "성탄절": (12, 25), "크리스마스": (12, 25), "핼러윈": (10, 31), "할로윈": (10, 31), "빼빼로데이": (11, 11)}
_LUNAR = ("설날", "추석", "부처님오신날", "석가탄신일", "블랙프라이데이")   # _DATED 가 알아보는 이름은 모두 날짜로 풀 수 있어야 한다(Codex 리뷰)


def _black_friday(year):
    """11월 넷째 목요일 다음 날."""
    first = dt.date(year, 11, 1)
    return first + dt.timedelta(days=(3 - first.weekday()) % 7 + 21 + 1)


def _holiday_dates(name, base, period=False):
    """name(공휴일 이름)이 base 뒤 처음 오는 날 — 모르면 None. period(‘개천절 연휴’)면 붙은 대체공휴일까지(Codex 리뷰)."""
    if name == "블랙프라이데이":
        day = _black_friday(base.year)
        return day if day >= base else _black_friday(base.year + 1)
    hol = json.loads((AUTOMATION / "holidays_kr.json").read_text(encoding="utf-8"))
    if name in _FIXED_DAYS:
        m, d = _FIXED_DAYS[name]
        day = dt.date(base.year, m, d)
        day = day if day >= base else dt.date(base.year + 1, m, d)
        if not period:   # '개천절 전에·까지'는 그날 기준 — 대체공휴일로 늘리지 않는다
            return day
        # '개천절 연휴'는 대체공휴일이 붙은 해면 그날까지(2026 개천절 10/3 → 대체공휴일 10/5)
        canon = {"크리스마스": "성탄절", "할로윈": "핼러윈"}.get(name, name)
        subs = [dt.date.fromisoformat(k) for y, v in hol.items() if y[:1] == "2" for k, n in v.items() if canon in n]
        return max([day, *[x for x in subs if 0 <= (x - day).days <= 5]])
    key = {"설날": "설", "석가탄신일": "부처님오신날"}.get(name, name)
    days = sorted(dt.date.fromisoformat(k) for y, v in hol.items() if y[:1] == "2" for k, n in v.items() if key in n)
    days = [x for x in days if x >= base]
    if not days:
        return None
    return max(x for x in days if (x - days[0]).days <= 5)


def _dated_line_live(ln, base, on):
    """요일·주말·연휴·공휴일에 묶인 체크리스트 줄이 on(독자가 받는 날)에도 아직 유효한가(Codex 리뷰).
    박힌 날짜가 있으면 그것으로('내년 설 연휴(2월 6~9일)'), 요일·주말은 원래 호 날짜부터 다음 그 요일(주말은 일요일, '다음'은 그 요일이 이번 주 안이면 한 주 뒤),
    공휴일 이름은 그 날짜로('한글날까지' → 10/9, '한글날 전에' → 10/8) 본다. '연휴'·'명절'처럼 날을 알 수 없는 말만 있으면 지난 것으로 본다."""
    b, o = parse_date(base), parse_date(on)
    ds = _dates(ln, b)
    if ds:
        return max(ds) >= o
    targets, starts = [], 0
    for m in _WEEKDAY.finditer(ln):
        if re.match(r"\s*(?:부터|이후|후에|후부터)", ln[m.end():]):   # '금요일부터' — 시작일이지 마감이 아니다(Codex 리뷰)
            starts += 1
            continue
        wd = 6 if m.group(3) else "월화수목금토일".index(m.group(2))
        day = b + dt.timedelta(days=(wd - b.weekday()) % 7)
        if m.group(1) == "다음" and day.isocalendar()[:2] == b.isocalendar()[:2]:   # 이번 주 안이면 한 주 뒤(토요일의 '다음 금요일'은 바로 그 금요일 — Codex 리뷰)
            day += dt.timedelta(days=7)
        elif m.group(1) == "지난":
            day -= dt.timedelta(days=7)
        targets.append(day)
    rest = _WEEKDAY.sub("", ln).replace(" ", "")   # '부처님 오신 날'처럼 띄어 써도 찾고 지운다(Codex 리뷰)
    names = [n for n in (*_FIXED_DAYS, *_LUNAR) if n in rest]
    for n in names:
        day = _holiday_dates(n, b, period=bool(re.search(re.escape(n) + r"연휴", rest)))
        if day and re.search(re.escape(n) + r"(?:연휴)?(?:부터|이후|후)", rest):   # '한글날부터' — 시작일
            starts += 1
            rest = rest.replace(n, "")
        elif day:
            if re.search(re.escape(n) + r"(?:연휴)?(?:당일)?전", rest):   # '한글날 전에·전까지' — 숫자 날짜처럼 그 전날까지(Codex 리뷰)
                day -= dt.timedelta(days=1)
            targets.append(day)
            rest = rest.replace(n, "")
    if names:
        rest = re.sub(r"연휴|명절", "", rest)
    if _DATED.search(rest) or not (targets or starts):   # 날을 알 수 없는 말('연휴에 같이 봐요')이 남았다 — 애매하면 뺀다
        return False
    return not targets or max(targets) >= o   # 시작일뿐이면('금요일부터 신청') 끝이 없으니 둔다


def _live_checklist(lines, base, on):
    """체크리스트에서 이미 지난 날짜의 줄을 뺀다(같은 줄에 아직 남은 날짜가 있으면 둔다 — '7일 홀수·8일 짝수, 12~16일엔 누구나').
    요일·주말·연휴·공휴일에 묶인 줄('이번 주말에 방문하세요'·'일요일까지 신청')도 그날이 지났으면 뺀다(Codex 리뷰)."""
    return [ln for ln in lines or [] if not _expired(ln, base, on)
            and (not (_DATED.search(ln) or _WEEKDAY.search(ln)) or _dated_line_live(ln, base, on))]


def _used(date):
    """앞선 예비 호(POOL_DAYS 일 안)에 이미 실린 이야기 제목."""
    today = parse_date(date)
    used = set()
    for p in sorted(CONTENT_DIR.glob("20*.json")):
        if not 0 < (today - parse_date(p.stem)).days <= POOL_DAYS:
            continue
        c = json.loads(p.read_text(encoding="utf-8"))
        if c.get("rewind"):
            used.update(plain_title(x["title"]) for x in [c["big_issue"], *(c.get("items") or [])])
    return used


def _rewind_picks(date, on=None):
    """{H PICK 제목: 그 이야기를 H PICK 으로 다시 실은 가장 최근 예비 호 날짜} — on(이 호를 내는 날)까지, 만드는 date 호 자신은 빼고."""
    on = on or date
    out = {}
    for p in sorted(CONTENT_DIR.glob("20*.json")):
        c = json.loads(p.read_text(encoding="utf-8"))
        if not (c.get("rewind") and c.get("big_issue")):
            continue
        shown = (c.get("published_at_kst") or p.stem)[:10]   # 지난 날짜로 늦게 낸 예비 호는 실제로 낸 날로 센다(Codex 리뷰)
        if p.stem != date and shown <= on:
            key = plain_title(c["big_issue"]["title"])
            out[key] = max(out.get(key, ""), shown)
    return out


# 2026-12-13~ 빌드는 카드 사진이 모두 힉스필드 장면이어야 한다(build_issue.stop_if_not_higgsfield, 운영자 12/12 '기본이미지 쓰니까 너무 구려보이잖아').
# 예비 호가 그 전 호의 실사·목록 사진 카드를 다시 고르면 빌드가 exit 6 으로 멈춰 그날 메일이 아예 안 나갔다(12/16 예비 호 열 번 실패).
# 이 날짜 호부터는 힉스필드 사진 카드만 고른다(사진을 새로 만들지는 않는다 — 예비 호는 지켜보는 사람 없는 자동 실행).
HF_PHOTOS_FROM = "2026-12-13"
HF_CREDIT = "Higgsfield"


def _hf_ok(spec, date):
    """date 호에 다시 실어도 힉스필드 사진 규칙을 지키는 카드인가."""
    if str(date) < HF_PHOTOS_FROM:
        return True
    return bool(spec.get("photo")) and not spec.get("photo_auto") and HF_CREDIT in str(spec.get("credit") or "")


def pool(date):
    """[(이야기, 카드 스펙, 원고 날짜, 형식2 H PICK 여부, 원고)] — 오늘 이전 POOL_DAYS 일 안, 예비 호는 빼고."""
    today = parse_date(date)
    out = []
    for p in sorted(CONTENT_DIR.glob("20*.json")):
        day = p.stem
        if not 0 < (today - parse_date(day)).days <= POOL_DAYS:
            continue
        c = json.loads(p.read_text(encoding="utf-8"))
        if c.get("rewind"):
            continue
        fmt2 = "items" in c and "sections" not in c
        # 오늘 날짜로 다시 실으면 막히는 지난 카드(11/03 ① '담보대출 금리'·③ '63억$'·11/05 ② '다우 급등 → 오피넷')는 고르지 않는다 —
        # 골랐다간 예비 호 빌드(content.prepare)까지 멈춰 그날 메일이 아예 안 나간다
        specs = {int(ci["no"]): ci for ci in (c.get("cards") or {}).get("issues") or []
                 if not content.card_rule_problems(ci, date) and _hf_ok(ci, date)}
        items = c["items"] if fmt2 else [it for sec in c.get("sections") or [] for it in sec.get("items") or []]
        if fmt2 and len(items) == content.FORMAT3_ITEMS:
            # 형식 3 호(12/03~) — 할 일(takeaway)이 있는 소식만 남아 있다. 예비 호는 형식 2 규칙(카드·소식마다 결론 한 줄)으로 빌드되므로
            # 할 일이 없으면 '왜 중요해?'(insight)를 결론으로 빌려 오고, 카드 한도(60자)를 넘으면 그 카드는 고르지 않는다. 06~10 은 카드가 없어 안 고른다.
            stories = {1: c["big_issue"], **{n: it for n, it in enumerate(items, 2)}}
            for n in list(specs):
                st = stories.get(n) or {}
                tk = specs[n].get("takeaway") or st.get("takeaway") or st.get("insight")
                if not tk or len(content.plain(str(tk))) > content.CARD_LIMITS["takeaway"]:   # 카드 검증(_len_check)과 같은 셈 — 공백도 센다(PR #244 리뷰)
                    specs.pop(n)
                    continue
                specs[n] = {**specs[n], "takeaway": tk}
        if fmt2 and 1 in specs and (c.get("cards") or {}).get("deep") and c["big_issue"].get("why"):
            out.append((c["big_issue"], specs[1], day, True, c))
        for n, it in enumerate(items, 2):
            if n in specs:
                out.append((it, specs[n], day, False, c))
    return out


def _solid(story):
    """원칙 2(원 기사 2건 이상)를 채운 이야기인가."""
    return len(story.get("sources") or []) >= 2


PICK_GAP_DAYS = 3   # 예비 호 H PICK 은 이 날수 안(사흘 전까지)에 H PICK 으로 실린 이야기를 피한다
REPEAT_DAYS = 5     # 2026-10-28 회고: '경기 버스 파업'이 10/24 H PICK → 10/26 예비 호 메인 → 10/28 예비 호 H PICK(5일 새 세 번)


def _recent_tags(date, on=None):
    """on(내는 날) 전 REPEAT_DAYS 일 안에 예비 호의 H PICK·메인이나 원래 호의 H PICK 으로 실린 태그 — 만드는 date 호 자신은 빼고.
    제목이 달라도 같은 이야기(같은 태그)를 예비 호가 되풀이하지 않게 한다. 예비 호는 실제로 낸 날로 센다."""
    on_day = parse_date(on or date)
    tags = set()
    for p in sorted(CONTENT_DIR.glob("20*.json")):
        if p.stem == date:
            continue
        c = json.loads(p.read_text(encoding="utf-8"))
        shown = parse_date((c.get("published_at_kst") or p.stem)[:10])
        if not 0 < (on_day - shown).days <= REPEAT_DAYS:
            continue
        stories = [c.get("big_issue") or {}] + (list(c.get("items") or []) if c.get("rewind") else [])
        tags.update(x["tag"] for x in stories if x.get("tag"))
    return tags


def pick(date, on=None):
    """(H PICK 후보, [아이템 4], 반응 근거가 있는가) — 모자라면 ValueError.
    재료는 date 호 기준 최근 3주, H PICK 간격은 on(실제로 내는 날, 기본 date) 기준 — 지난 날짜를 늦게 낼 때 그 사이 실린 H PICK 도 센다(Codex 리뷰).
    2026-10-03 회고: 9/30 예비 호가 이틀 전 한 호의 5개를 그대로 다시 실었고, 출처 1건짜리도 섞였다.
    그래서 ① 출처 2건 이상을 먼저 ② 한 호에서 1개씩(모자라면 2개까지) 섞어 고르고, 둘 다 안 되면 조건을 하나씩 푼다."""
    scores = _scores()
    yesterday = (parse_date(date) - dt.timedelta(days=1)).isoformat()
    cands = pool(date)
    used = _used(date)
    on = on or date
    recent = _recent_tags(date, on)

    def gone(x):
        """결론(할 일)에 박힌 날짜가 이미 지났다 — 그런 이야기는 맨 뒤로(2026-10-10 회고)."""
        return _expired(x[0].get("takeaway"), x[2], on)

    def dated(x):
        return _dated(x[0], x[1], x[4]["title"] if x[3] else None)

    def rank(x):
        story, spec, day, is_pick, c = x
        stale = _stale(story.get("title"), story.get("body"), story.get("takeaway"), spec.get("headline"), spec.get("body"),
                       " ".join(story.get("paragraphs") or []))
        fresh = (plain_title(c["title"] if is_pick else story["title"]) not in used
                 and story.get("tag") not in recent)   # 같은 이야기(태그)를 며칠 새 다시 싣지 않게(2026-10-28 회고)
        return (not gone(x), fresh, _solid(story), not stale, day != yesterday, scores.get(day, 0), day)

    # H PICK 은 출처 2건 이상을 먼저(지난 예비 호에 실렸어도) — 출처 기준이 '안 겹치기'보다 앞선다. 다만 결론 날짜가 지난 것은 그보다 뒤
    picks = sorted((x for x in cands if x[3]), key=lambda x: (not gone(x), _solid(x[0]), rank(x)), reverse=True)
    if not picks:
        raise ValueError("H PICK 으로 쓸 형식 2 호(심층 포함)가 최근 3주 안에 없습니다")
    # 2026-10-08 회고: 9/30 은 9/28 호, 10/7 은 10/5 호 H PICK 을 이틀 만에 다시 실었다 — 최근 사흘 안의 H PICK 은 뒤로.
    # '최근'은 원래 호와 그 뒤 예비 호에 H PICK 으로 다시 실린 날 중 늦은 날로 센다(예비 호가 이어지는 날 같은 H PICK 반복 막기, Codex 리뷰)
    # 결론 날짜가 지난 H PICK 은 살아 있는 후보가 하나도 없을 때만 — 사흘 간격보다 앞선다(Codex 리뷰)
    live = [x for x in picks if not gone(x)]
    if live:
        picks = live
    again = _rewind_picks(date, on)
    last = {id(x): max(x[2], again.get(plain_title(x[4]["title"]), "")) for x in picks}
    older = [x for x in picks if (parse_date(on) - parse_date(last[id(x)])).days > PICK_GAP_DAYS]
    if older:
        picks = older
    else:   # 모두 사흘 안이면 출처 2건 이상을 먼저, 그 안에서 가장 오래전에 실린 H PICK 부터(어제 것을 또 쓰지 않게, Codex 리뷰)
        picks = sorted(picks, key=lambda x: (gone(x), not _solid(x[0]), last[id(x)]))
        print(f"  ⚠ 예비 호: {PICK_GAP_DAYS}일보다 오래된 H PICK 이 없어 가장 오래전에 실린 H PICK 을 다시 씁니다")
    # 며칠 새 예비 호(H PICK·메인)나 원래 호 H PICK 으로 실린 이야기(태그)는 다른 후보가 있으면 뒤로(2026-10-28 회고)
    unrepeated = [x for x in picks if x[0].get("tag") not in recent]
    if unrepeated:
        picks = unrepeated
    # 지난 연휴·요일에 묶인 H PICK 은 같은 조건의 다른 후보가 있으면 뒤로 — 사흘 간격(같은 H PICK 반복 막기)이 먼저다(2026-10-14 회고)
    timely = [x for x in picks if not dated(x)]
    if timely:
        picks = timely
    top = picks[0]
    if dated(top):
        print(f"  ⚠ 예비 호: H PICK 이 요일·연휴에 묶인 이야기입니다 — {top[4]['title']}")
    if gone(top):
        print(f"  ⚠ 예비 호: H PICK 결론의 날짜가 이미 지났습니다 — {top[0].get('takeaway')}")
    ranked = sorted((x for x in cands if not x[3]), key=rank, reverse=True)
    # 그날·그 연휴에만 맞는 이야기는 마지막 단계에서만 허용한다 — 출처·한 호 한 개 조건을 다 풀어도 모자랄 때(2026-10-14 회고)
    # 마지막 두 단계는 한 호 제한을 푼다(H PICK 의 호가 1에서 시작해 4로는 그 호 이야기를 3개까지만 담는다 — Codex 리뷰)
    for per_issue, need_solid, allow_dated in ((1, True, False), (2, True, False), (2, False, False), (5, False, False), (5, False, True)):
        items, tags, per_day = [], {top[0]["tag"]}, {top[2]: 1}
        for x in ranked:
            if (x[0]["tag"] in tags or any(x[0]["title"] == y[0]["title"] for y in items)
                    or per_day.get(x[2], 0) >= per_issue or (need_solid and not _solid(x[0]))
                    or (not allow_dated and dated(x))):
                continue
            items.append(x)
            tags.add(x[0]["tag"])
            per_day[x[2]] = per_day.get(x[2], 0) + 1
            if len(items) == 4:
                break
        if len(items) == 4:
            if not need_solid:
                print("  ⚠ 예비 호: 출처 2건 이상인 이야기가 모자라 1건짜리를 섞었습니다")
            if any(dated(x) for x in items):
                print("  ⚠ 예비 호: 후보가 모자라 요일·연휴에 묶인 이야기를 섞었습니다 — " + ", ".join(x[0]["tag"] for x in items if dated(x)))
            break
    if len(items) < 4:
        raise ValueError(f"다시 엮을 이야기가 모자랍니다(아이템 {len(items)}/4)")
    # '반응이 좋았던'은 고른 다섯 이야기의 호 모두에 실제 반응(점수 > 0)이 있을 때만 쓴다(9/30: 모두 0인데 그렇게 썼다)
    liked = all(scores.get(x[2], 0) > 0 for x in [top, *items])
    return top, items, liked


def cover_photo(date, titles, on=None):
    """예비 호 표지 실사 사진 — 지난 호에서 검수한 대체 사진(assets/photos/library.json) 중 다섯 이야기 제목과 맞는 것.
    2026-10-08 회고: 10/7 예비 호가 핵심어 표지로 나가 캐러셀 도달 8(원칙 9 '표지는 실사 사진').
    여러 주제를 엮는 호라 '돈·소비·경제' 를 더해, 맞는 주제어가 없으면 넓은 주제의 사진(동전·카드 결제 등)이 앞에 오게 한다."""
    import fetch_photo
    # 최근 사용은 실제로 내는 날(on) 기준 — 지난 날짜를 늦게 낼 때 그 사이 쓴 표지도 센다(Codex 리뷰)
    cands = fetch_photo.library(on or date, " ".join(titles + ["돈 소비 경제"]), skip=date)
    cands = [c for c in cands or [] if _hf_ok(c, date)]   # 12/13~ 힉스필드 사진만(build_issue 가 막는다)
    if not cands or not cands[0]["score"]:
        return None
    c = cands[0]
    out = {"photo": c["photo"], "credit": c["credit"]}
    if c.get("focus"):
        out["focus"] = c["focus"]
    print(f"  예비 호 표지 사진: {c['photo']} — {c['subject']}")
    return out


def build(date):
    now = now_kst()
    on = max(date, now.date().isoformat())   # 독자가 이 호를 받는 날 — 지난 날짜로 늦게 내면 오늘
    top, items, by_score = pick(date, on)
    big = copy.deepcopy(top[0])
    big.setdefault("takeaway", big.get("insight") or top[1].get("takeaway"))   # 형식 3 H PICK 은 할 일이 없을 수 있다
    big["title"] = top[4]["title"]   # H PICK 제목은 원래 호의 제목(예비 호 자체 제목은 '다시 볼 만한 5가지')
    if big.get("checklist"):   # 이미 지난 날짜의 할 일 줄은 빼고 싣는다(2026-10-10 회고)
        big["checklist"] = _live_checklist(big["checklist"], top[2], on)
        if not big["checklist"]:
            big.pop("checklist")
    content_items, card_issues = [], []
    spec = copy.deepcopy(top[1])
    spec["no"] = 1
    card_issues.append(spec)
    for n, (story, sp, _, _, _) in enumerate(items, 2):
        content_items.append({**{k: copy.deepcopy(story[k]) for k in ("tag", "title", "body", "sources")},
                              "takeaway": story.get("takeaway") or story.get("insight") or sp.get("takeaway")})   # 형식 3 소식은 할 일이 없을 수 있다
        sp = copy.deepcopy(sp)
        sp["no"] = n
        sp.pop("accent", None)
        # '보내 주세요'(send_to)는 하루 한 장만(content.prepare) — 여러 날 카드를 모으면 두 장이 될 수 있다.
        # 2026-11-30 예비 호가 이걸로 검증에서 막혀 그날 메일이 아예 안 나갔다. 먼저 고른 한 장만 남긴다.
        if any(c.get("send_to") for c in card_issues):
            sp.pop("send_to", None)
        card_issues.append(sp)
    what = "반응이 좋았던" if by_score else "다시 볼 만한"
    titles = [plain_title(top[4]["title"])] + [plain_title(s[0]["title"]) for s in items]
    cover = {"title": "놓쳤다면,\n다시 볼 만한 ==5가지==", "keyword": "다시보기"}
    photo = cover_photo(date, titles, on)
    if not photo and str(date) >= HF_PHOTOS_FROM and _hf_ok(spec, date):
        # 맞는 힉스필드 표지가 목록에 없으면 H PICK 카드의 힉스필드 장면을 표지로(실사·목록 사진으로 바꾸면 빌드가 멈춘다)
        photo = {k: spec[k] for k in ("photo", "credit", "focus") if spec.get(k)}
        print(f"  예비 호 표지 사진: H PICK 카드 장면 {photo['photo']}")
    if photo:
        cover.update(photo)
    return {
        "date": date,
        "rewind": True,   # 예비 호 표시 — 성과표·회고가 구분한다
        "emoji": "🔁",
        "title": "놓쳤다면, 다시 볼 만한 5가지",
        "hero_title": "놓쳤다면,\n다시 볼 만한 ==5가지==",
        "subtitle": "지난 호 다시 보기 — " + " · ".join(titles),
        "keywords": [big["tag"]] + [it["tag"] for it in content_items],
        "source_mode": "rewind",
        "published_at_kst": now.isoformat(timespec="seconds"),   # 08:05 뒤 실제로 만든 시각 — 검색엔진 발행 시각(NewsArticle)
        "lead": (f"오늘은 새 소식을 준비하지 못해, 지난 호에서 {what} 이야기 다섯 가지를 다시 골랐어요. "
                 "출처 옆 날짜가 처음 실린 날이에요. 천천히 넘겨 보세요."),
        "observation": "새 소식이 없는 날엔 다시 볼 이야기를 — 지난 숫자에도 오늘 쓸모가 남아 있어요.",
        "big_issue": big,
        "items": content_items,
        "briefs": [],
        "question": {"text": "지난 이야기 중\n==더 알고 싶은 주제==가 있나요?",
                     "closing": "오늘도 열어 주셔서 고마워요. — 에디터 H 드림"},
        "cards": {
            "cover": cover,
            "issues": card_issues,
            "deep": copy.deepcopy(top[4]["cards"]["deep"]),
        },
        "instagram": {
            # 첫 화면('더 보기' 전)에 주제어 — 인스타 검색은 캡션 글을 읽는다(2026-10-09 운영자 자료)
            "caption": ("오늘은 새 소식 대신, 지난 이야기 중 다시 볼 만한 다섯 가지를 골랐어요.\n\n"
                        f"{'·'.join([big['tag']] + [it['tag'] for it in content_items[:2]])} 이야기, 놓쳤다면 넘겨보세요. "
                        "카드마다 처음 실린 날짜를 적어 뒀어요."),
            "ask": "이 중에 더 자세히 알고 싶은 이야기가 있어요?",
            "hashtags": [big["tag"]] + [it["tag"] for it in content_items[:3]],
        },
    }


def plain_title(t):
    return re.sub(r"==|\*\*", "", t).replace("\n", " ")


def published(date):
    """오늘 호가 main 에 올라왔는가 — 기다리는 동안 작업 트리는 그대로라 origin/main 을 본다."""
    subprocess.run(["git", "-C", str(ROOT), "fetch", "-q", "origin", "main"], capture_output=True)
    r = subprocess.run(["git", "-C", str(ROOT), "cat-file", "-e", f"origin/main:{date}.html"], capture_output=True)
    return r.returncode == 0


def wait(date):
    """(계속할까, 이유) — 새벽 예약 실행이 08:05 까지 기다린다. GitHub 예약은 2~3시간 늦기 일쑤라(2026-09-30 08:07 예약이
    11:03 에 돌아 예비 호가 3시간 늦음) 새벽에 미리 시작해 두고 제시간에 판단한다. 기다리는 사이 오늘 호가 오면 일찍 끝낸다."""
    wd = weekday_ko(parse_date(date))
    if wd not in load_config()["publish_days"]:
        return False, f"{wd}요일은 발행일이 아님"
    now = now_kst()
    target = now.replace(hour=DEADLINE[0], minute=DEADLINE[1], second=30, microsecond=0)
    if target - now > MAX_WAIT:
        return False, f"아직 너무 이른 시각({now:%H:%M} KST) — 뒤 예약 실행에 맡김"
    while True:
        if published(date):
            return False, "오늘 호가 main 에 있음"
        left = (target - now_kst()).total_seconds()
        if left <= 0:
            return True, f"{DEADLINE[0]:02d}:{DEADLINE[1]:02d} 까지 오늘 호가 없음"
        time.sleep(min(POLL, left))


def reserve_on():
    """예비 호를 내는가(config.reserve_issue, 기본 true) — 2026-12-20~ false: 오늘 호가 없는 날은 아무것도 보내지 않는다."""
    return bool(load_config().get("reserve_issue", True))


def need(date, now=None, respect_deadline=True):
    """(필요한가, 이유)."""
    cfg = load_config()
    now = now or now_kst()
    wd = weekday_ko(parse_date(date))
    if wd not in cfg["publish_days"]:
        return False, f"{wd}요일은 발행일이 아님"
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if (ROOT / f"{date}.html").exists() or any(i["date"] == date for i in manifest["issues"]):
        return False, "오늘 호가 이미 있음"
    if respect_deadline and date == now.date().isoformat() and (now.hour, now.minute) < DEADLINE:
        return False, f"아직 {DEADLINE[0]:02d}:{DEADLINE[1]:02d} 전 — 제작 루틴을 기다림"
    return True, "오늘 호가 없음"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="")
    ap.add_argument("--wait", action="store_true", help="08:05 까지 기다린 뒤 이어갈지(GITHUB_OUTPUT 에 go=true/false)")
    ap.add_argument("--need", action="store_true", help="예비 호가 필요한지만 판단(GITHUB_OUTPUT 에 need=true/false)")
    ap.add_argument("--no-deadline", action="store_true", help="수동 실행: 08:05 기준을 보지 않음")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    date = args.date or now_kst().date().isoformat()
    if (args.wait or args.need) and not reserve_on():
        # 2026-12-20 운영자 '예비호 … 없애줘 … 그럴때는 그냥 보내지마' — 오늘 호가 없는 날은 아무것도 내보내지 않는다
        print(f"{date}: 예비 호 꺼짐(config.reserve_issue=false) — 만들지도 보내지도 않음. 발행 점검이 운영자에게만 알림")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                f.write("go=false\n" if args.wait else f"need=false\ndate={date}\n")
        return 0
    if args.wait:
        print(f"{date}: {DEADLINE[0]:02d}:{DEADLINE[1]:02d} KST 까지 기다리며 오늘 호를 지켜봄")
        ok, why = wait(date)
        print(f"{date}: {'예비 호 판단으로 이어감' if ok else '끝냄'} — {why}")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                f.write(f"go={'true' if ok else 'false'}\n")
        return 0
    if args.need:
        ok, why = need(date, respect_deadline=not args.no_deadline)
        print(f"{date}: 예비 호 {'필요' if ok else '불필요'} — {why}")
        if os.environ.get("GITHUB_OUTPUT"):
            with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as f:
                f.write(f"need={'true' if ok else 'false'}\ndate={date}\n")
        return 0
    try:
        data = build(date)
    except ValueError as e:
        print(f"✗ 예비 호를 만들 수 없습니다: {e}")
        return 2
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    print(f"예비 호 {date}: H PICK '{plain_title(data['big_issue']['title'])}' + 4가지 — " + " / ".join(
        [data["big_issue"]["tag"]] + [it["tag"] for it in data["items"]]))
    if args.dry_run:
        print(text[:1500])
        return 0
    (CONTENT_DIR / f"{date}.json").write_text(text, encoding="utf-8")
    print(f"✓ content/{date}.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
