#!/usr/bin/env python3
"""매일 성과 수집 — '매일 발전하는 시스템'의 재료. collect-metrics.yml 이 매일 21:30(KST)에 돌린다.

모으는 것(공개 저장소라 **숫자만**, 주소·계정 이름은 저장·출력하지 않는다):
- 인스타그램: 팔로워 수, 최근 14일 캐러셀마다 좋아요·댓글(기본 권한). 도달·저장·공유·조회는 인사이트 권한
  (instagram_business_manage_insights)이 있을 때만 — 없으면 'insights: false' 로 적고 넘어간다.
- 메일: 발송 대상 수(SUBSCRIBERS − 수신 제외), 호마다 받은 답장 수, 최근 14일 구독 신청·수신 거부 알림 수(Gmail IMAP 읽기 전용).
- 투표: automation/polls/ 의 참여 수.
- 콘텐츠: 호마다 H PICK 태그·제목 유형(질문형/숫자형)·표지(사진/핵심어)·요일.

결과: automation/metrics/daily/{날짜}.json(그날 스냅숏) + automation/metrics/summary.md(최근 14호 성과표·순위).
07:05 제작 루틴과 22:00 편집 회고가 summary.md 를 읽는다(RUNBOOK 0단계, automation/learnings.md).

  python3 automation/collect_metrics.py            # 수집 + 저장
  python3 automation/collect_metrics.py --dry-run  # 수집만(파일 안 씀)
"""
import argparse
import datetime as dt
import email
import imaplib
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import day_status  # noqa: E402
import funnel  # noqa: E402
import visit_counter  # noqa: E402
from edith.common import AUTOMATION, CONTENT_DIR, INSTAGRAM_DIR, load_config, now_kst, weekday_ko  # noqa: E402
from edith.mailbox import open_mailbox  # noqa: E402

METRICS = AUTOMATION / "metrics"
WEEKLY_DAYS = 28   # 주간 특집 표 — 금요일 4편(E13 판정: 저장각 4편 vs 그 전 특집)
DAYS = 14
FRESH_HOUR = "21"   # 이 시각(KST) 이후 스냅숏이 오늘 성과표(22:00 회고가 읽는다)
INSIGHT_METRICS = "reach,saved,shares,views"
REEL_WATCH_METRICS = "ig_reels_avg_watch_time,ig_reels_video_view_total_time"   # 밀리초 — 릴스 완주 정도를 가늠
REEL_SKIP_METRIC = "reels_skip_rate"   # 첫 3초 안에 넘긴 비율(%) — 첫 장면이 약한지 중간이 늘어지는지 가른다(공식 지표, 2026-12-31~)
STORY_METRICS = "reach,views,replies"   # 스토리 인사이트는 올린 지 24시간까지만 열린다 — 21:30 수집이 그날 아침 스토리를 잡는다
FEED_EXTRA_METRICS = "profile_visits,follows"   # 캐러셀(피드)만 — 게시물을 보고 프로필에 오고 팔로우했나(2026-10-09~)
ACCOUNT_DAYS = 7
# 계정 단위 최근 7일(2026-10-09 진단: 팔로워 47→130 인데 캐러셀 도달 10~28 그대로 — 도달이 팔로워에게서 오는지, 새 팔로워가 보는지 가린다).
# 하나가 막혀도 나머지는 남게 지표마다 따로 부른다.
# follows_and_unfollows 의 follow_type 구분은 FOLLOWER = 새로 팔로우, NON_FOLLOWER = 언팔로우(Meta IG User Insights).
# profile_links_taps 는 연락 버튼(전화·메일 등) 탭이라 소개글 링크 유입이 아니고(링크 유입은 구독 페이지 ?ref=ig), profile_views 는
# v21 부터 없어졌다 — 프로필 방문은 캐러셀별 profile_visits 로 본다(Codex 리뷰).
ACCOUNT_METRICS = (("reach", "follow_type"), ("follows_and_unfollows", "follow_type"), ("accounts_engaged", None))


def _num(v):
    try:
        return int(v)
    except (TypeError, ValueError):
        return None


def cover_kind(cover):
    """표지 갈래: 실사 '사진' · AI 로 만든 '그림(AI)' · 사진 없는 '핵심어'(마스코트 말풍선).
    2026-11-02~ AI 생성 표지(credit '이미지 = AI 생성(…)')가 '사진'으로 섞여 원칙 9(실사 표지) 재판정이 흐려졌다(11/15 회고)."""
    if not cover.get("photo"):
        return "핵심어"
    return "그림(AI)" if "AI 생성" in (cover.get("credit") or "") else "사진"


def issue_facts(day):
    """content 에서 성과와 비교할 특징만 뽑는다."""
    p = CONTENT_DIR / f"{day}.json"
    if not p.exists():
        return None
    c = json.loads(p.read_text(encoding="utf-8"))
    title = re.sub(r"[=*]", "", c.get("title", ""))
    cover = (c.get("cards") or {}).get("cover") or {}
    return {
        "title": title,
        "format": (3 if c.get("date", day) >= "2026-12-02" and not c.get("rewind") and len(c.get("items") or []) == 9 else 2)
                  if "items" in c and "sections" not in c else 1,   # 형식 3(12/03~ 10가지) — 메인 수로 가른다
        "main": 1 + len(c.get("items") or [c for s in c.get("sections") or [] for c in s.get("items") or []]),
        "pick_tag": (c.get("big_issue") or {}).get("tag"),
        "title_style": "질문형" if title.rstrip().endswith("?") else ("숫자형" if re.search(r"\d", title) else "서술형"),
        "cover": cover_kind(cover),
        "weekday": weekday_ko(dt.date.fromisoformat(day)),
        "poll": bool(c.get("poll")),
        "source_mode": c.get("source_mode"),
        # 실험 축(2026-10-02 성장 검토): 독자 축(content.audience)과 릴스 형식·게시 시각(게시 기록)
        "audience": {"all": "전체"}.get(c.get("audience"), c.get("audience") or "전체"),   # 11/23~ 연령 한정 없음 — 'all' 도 '전체'로
        "series": (c.get("series") or {}).get("name") or "없음",   # 고정 연재(수요일 'H의 장부', 2026-10-21~)
        **_reel_facts(day),
        **_source_facts(day, c),
    }


def _source_facts(day, c):
    """출처 품질과 큰 소식 다룸(2026-10-23 운영자 '경쟁사와 비교해도 부족함 없이') — 형식 2 데일리 호만."""
    if "items" not in c or c.get("rewind"):
        return {}
    from compare_anjang import compare_big
    from edith import style
    out = {"src": style.source_quality(c)}
    snap = AUTOMATION / "headlines" / f"{day}.json"
    if snap.exists():
        data = json.loads(snap.read_text(encoding="utf-8"))
        clusters, popular, _ = compare_big(data, c)   # 사회·세계(사건·정치)는 점수 밖
        # 일부 섹션을 못 읽은 기록은 표에 표시만 하고 평균에서는 뺀다(Codex 리뷰 — 분모가 작아 다룸 비율이 부풀 수 있다)
        out["big"] = [sum(1 for _, w in clusters + popular if w), len(clusters) + len(popular), bool(data.get("failed"))]
    return out


def source_lines(rows, n=7):
    """'## 출처 품질' 칸 — 호마다 한 줄 + 최근 n호 평균과 목표. 경쟁 뉴스레터와 견주는 잣대(RUNBOOK 1-1b·1-1c·1-3)."""
    rows = [(d, f["src"], f.get("big")) for d, f, *_ in rows if f.get("src")]
    if not rows:
        return []
    out = ["", "## 출처 품질 (경쟁 잣대 — 원문·여러 매체·큰 소식, 2026-10-23~)", "",
           "| 날짜 | 원문(메인 5 중) | H PICK 원문 | 매체·기관 수 | 통신사 비율 | 출처 한 곳뿐 | 큰 소식 다룸 |",
           "|---|---|---|---|---|---|---|"]
    for d, q, big in rows:
        out.append(f"| {d} | {q['primary']}/{q['main']} | {'○' if q['pick_primary'] else '×'} | {q['outlets']} | {q['wire']}% | {q['solo']} | "
                   f"{f'{big[0]}/{big[1]}' + ('(일부 못 읽음)' if big[2:3] == [True] else '') if big else '–'} |")
    last = rows[:n]
    bigs = [b for _, _, b in last if b and b[1] and b[2:3] != [True]]
    out += ["", f"- 최근 {len(last)}호: H PICK 원문 **{sum(q['pick_primary'] for _, q, _ in last)}/{len(last)}**(목표 5/7 이상) · "
            f"메인 원문 평균 {sum(q['primary'] for _, q, _ in last) / len(last):.1f}개 · 매체 평균 {sum(q['outlets'] for _, q, _ in last) / len(last):.0f}곳 · "
            f"통신사 평균 {sum(q['wire'] for _, q, _ in last) / len(last):.0f}%(목표 30% 아래) · 출처 한 곳뿐 {sum(q['solo'] for _, q, _ in last)}건(목표 0)"
            + (f" · 큰 소식 다룸 {sum(b[0] for b in bigs)}/{sum(b[1] for b in bigs)}" if bigs else "")]
    return out


def _reel_facts(day):
    """게시 기록에서 릴스 형식(세로·카드)·길이(초)·게시 시각대(아침·저녁)."""
    log_path = AUTOMATION / "ig_posted" / f"{day}.json"
    reel = (json.loads(log_path.read_text(encoding="utf-8")).get("reel") or {}) if log_path.exists() else {}
    if not reel.get("id"):
        return {"reel_style": None, "reel_seconds": None, "reel_slot": None, "reel_feed": None, "reel_hook": None}
    style = reel.get("style") or ("cards" if day < "2026-10-03" else None)
    hour = int(reel["at"][11:13]) if reel.get("at") else None
    slot = None if hour is None else ("아침" if hour < 12 else "낮" if hour < 17 else "저녁")
    seconds = reel.get("seconds") or (32.3 if day < "2026-10-01" else 19.6 if day < "2026-10-03" else None)
    return {"reel_style": {"vertical": "세로", "cards": "카드", "ai": "AI 영상"}.get(style, style), "reel_seconds": seconds, "reel_slot": slot,
            "reel_feed": bool(reel.get("feed")),   # E7 — 피드에도 올렸나(2026-10-13~)
            "reel_hook": bool(reel.get("hook"))}   # E8 — 첫 장 훅(짧게 + 확 다가오기, 2026-10-13~)


def _values(data):
    """인사이트 응답 → {지표: 값}. total_value 에 구분(breakdown)이 있으면 {구분값: 값}."""
    out = {}
    for d in data or []:
        if not d.get("name"):
            continue
        tv = d.get("total_value") or {}
        results = ((tv.get("breakdowns") or [{}])[0] or {}).get("results")
        if results:
            out[d["name"]] = {"/".join(r.get("dimension_values") or []) or "?": _num(r.get("value")) for r in results}
        else:
            out[d["name"]] = _num(tv.get("value", (d.get("values") or [{}])[0].get("value")))
    return out


def account_week(g, now=None):
    """최근 7일 계정 단위 — 도달(팔로워/비팔로워)·팔로우/언팔로우·반응한 계정. 실패한 지표는 errors 에."""
    from post_instagram import IGError
    now = now or now_kst()
    span = {"since": int((now - dt.timedelta(days=ACCOUNT_DAYS)).timestamp()), "until": int(now.timestamp()) - 300}
    out = {"days": ACCOUNT_DAYS}
    for metric, breakdown in ACCOUNT_METRICS:
        params = {"metric": metric, "period": "day", "metric_type": "total_value", **span}
        if breakdown:
            params["breakdown"] = breakdown
        try:
            out.update(_values(g.call("GET", "me/insights", **params).get("data")))
        except IGError as e:
            out.setdefault("errors", {})[metric] = _clean_error(e, getattr(g, "token", ""))
    return out


def _story_row(g, day, log):
    """E9 스토리 도달·조회·답장(첫 장). 여러 장이면(2026-10-30~) 장마다 도달도 frames 에 — 끝 장까지 남는 비율을 본다.
    24시간이 지나 인사이트가 닫혔으면 지난 스냅숏에 남긴 값을 그대로 쓴다."""
    from post_instagram import IGError
    story = log.get("story") or log.get("story_ai") or {}   # 11/03~ '스토리는 릴스만' 날은 AI 영상 스토리 한 장(story_ai)
    video = not log.get("story") and bool(log.get("story_ai"))
    sid = story.get("id")
    if not sid:
        return None
    try:
        got = _values(g.call("GET", f"{sid}/insights", metric=STORY_METRICS).get("data"))
        if got and video:
            got["video"] = True
        if got:
            ids = story.get("ids") or []
            if len(ids) > 1:
                frames = []
                for i in ids:
                    try:
                        frames.append(got.get("reach") if i == sid else
                                      _values(g.call("GET", f"{i}/insights", metric="reach").get("data")).get("reach"))
                    except IGError:
                        frames.append(None)
                got["frames"] = frames
            return got
    except IGError:
        pass
    for p in sorted((METRICS / "daily").glob("20*.json"), reverse=True):
        try:
            old = ((json.loads(p.read_text(encoding="utf-8")).get("instagram") or {}).get("posts") or {}).get(day, {}).get("story")
        except ValueError:
            continue
        if old:
            return old
    return None


def _media_row(g, media_id, own_comments, out):
    """게시물 하나의 좋아요·댓글(+ 권한이 있으면 도달·저장·공유·조회)."""
    from post_instagram import IGError
    m = g.call("GET", media_id, fields="like_count,comments_count")
    row = {"likes": _num(m.get("like_count")), "comments": max((_num(m.get("comments_count")) or 0) - own_comments, 0)}
    if out["insights"] is not False:
        try:
            data = g.call("GET", f"{media_id}/insights", metric=INSIGHT_METRICS).get("data", [])
            for d in data:
                vals = d.get("values") or [{}]
                row[d["name"]] = _num(d.get("total_value", {}).get("value", vals[0].get("value")))
            out["insights"] = True
        except IGError as e:
            out["insights"] = False
            out["insights_error"] = _clean_error(e, os.environ.get("IG_ACCESS_TOKEN", "").strip())
    return row


def _ai_label(g, media_id):
    """그 게시물에 인스타 'AI 정보' 라벨이 붙어 있나(True/False) — 못 읽으면 None. API 로 붙였든 앱에서 켰든 게시물에 남은 값을 본다."""
    from post_instagram import IGError
    try:
        v = g.call("GET", media_id, fields="is_ai_generated").get("is_ai_generated")
        return v if isinstance(v, bool) else None
    except IGError:
        return None


def _stories_today(g, now=None):
    """오늘 올라가 지금 떠 있는 스토리 수 — 사람이 앱에서 올린 것도 센다(2026-12-27~).
    못 읽으면 None. 남의 스토리를 다시 나눈 것은 인스타가 주지 않는다."""
    from post_instagram import IGError
    now = now or now_kst()
    try:
        rows = g.call("GET", "me/stories", fields="timestamp").get("data")
        return sum(dt.datetime.strptime(r["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(now.tzinfo).date() == now.date() for r in rows)
    except (IGError, KeyError, TypeError, ValueError):
        return None


def _clean_error(e, token=""):
    """오류 글 — 로그·스냅숏에 남겨도 되게 토큰을 지우고 짧게(12/08~ 'IGError' 이름만 남아 원인을 못 찾았다)."""
    msg = str(e) if e.__class__.__name__ == "IGError" else type(e).__name__
    if token:
        msg = msg.replace(token, "***")
    return re.sub(r"access_token=[^&\s]+", "access_token=***", msg)[:160]


def _watch_s(g, media_id):
    """릴스 평균 시청 시간(초) — 없거나 막히면 None."""
    data = g.call("GET", f"{media_id}/insights", metric=REEL_WATCH_METRICS).get("data", [])
    ms = {d["name"]: _num(d.get("total_value", {}).get("value", (d.get("values") or [{}])[0].get("value"))) for d in data}
    v = ms.get("ig_reels_avg_watch_time")
    return None if v is None else round(v / 1000, 1)


def _skip_rate(g, media_id, token=""):
    """(첫 3초 안에 넘긴 비율 %, 막힌 까닭) — 따로 부른다. 막혀도 조회·저장·시청 시간은 그대로 남는다."""
    from post_instagram import IGError
    try:
        data = g.call("GET", f"{media_id}/insights", metric=REEL_SKIP_METRIC).get("data", [])
    except IGError as e:
        return None, _clean_error(e, token)
    for d in data:
        if d.get("name") == REEL_SKIP_METRIC:
            v = d.get("total_value", {}).get("value", (d.get("values") or [{}])[0].get("value"))
            try:
                return round(float(v), 1), None
            except (TypeError, ValueError):
                return None, None
    return None, None


def _extra_posts(g, days, out, token=""):
    """그날 호 기록({날짜}.json) 밖의 게시 — 뉴스 영상 릴스({날짜}-newsN.json, 12/08~)·저녁 게시({날짜}-evening.json, 12/03~).
    2026-12-11 전에는 어디서도 재지 않아 '릴스 조회 1만' 목표(운영자 12/11)의 주력 형식을 숫자로 못 봤다."""
    from post_instagram import IGError
    for day in days:
        for path in sorted((AUTOMATION / "ig_posted").glob(f"{day}-*.json")):
            key = path.stem
            kind = "news_reels" if re.fullmatch(r"\d{4}-\d{2}-\d{2}-news\w*", key) else (
                "evening" if key.endswith("-evening") else None)
            if not kind:
                continue
            log = json.loads(path.read_text(encoding="utf-8"))
            item = log.get("news_reel") if kind == "news_reels" else log.get("carousel")
            mid = (item or {}).get("id")
            if not mid:
                continue
            try:
                row = _media_row(g, mid, 1 if (item or {}).get("first_comment") else 0, out)
                if kind == "news_reels":
                    try:
                        row["avg_watch_s"] = _watch_s(g, mid)
                    except IGError as e:
                        row["watch_error"] = _clean_error(e, token)
                    row["skip"], why = _skip_rate(g, mid, token)
                    if why:
                        row["skip_error"] = why
                    row["seconds"] = _clip_seconds(key)
            except IGError as e:
                row = {"error": _clean_error(e, token)}
                print(f"  인스타 {key}: {row['error']}")
            row["at"] = (item or {}).get("at")
            out.setdefault(kind, {})[key] = row


LENGTHS = Path(__file__).resolve().parent / "reels" / "lengths.json"   # 뺀 영상의 길이(초)


def _clip_seconds(key):
    """뉴스 영상 릴스 길이(초) — instagram/{key}/news_reel.mp4 의 mvhd 상자에서(ffprobe 없이). 없거나 못 읽으면 None.
    올린 영상 파일은 하루 뒤에 뺀다(reels.py tidy, 12/28~) — 그때 적어 둔 길이를 쓴다. 없으면 끝까지 본 비율이 사라진다."""
    f = INSTAGRAM_DIR / key / "news_reel.mp4"
    try:
        data = f.read_bytes()
    except OSError:
        try:
            return json.loads(LENGTHS.read_text(encoding="utf-8")).get(key)
        except (OSError, ValueError):
            return None
    i = data.find(b"mvhd")
    if i < 4:
        return None
    ver = data[i + 4]
    try:
        if ver == 1:
            scale, dur = int.from_bytes(data[i + 24:i + 28], "big"), int.from_bytes(data[i + 28:i + 36], "big")
        else:
            scale, dur = int.from_bytes(data[i + 16:i + 20], "big"), int.from_bytes(data[i + 20:i + 24], "big")
    except IndexError:
        return None
    return round(dur / scale, 1) if scale else None


def instagram(days, weekly_days=()):
    """{'followers': n, 'insights': bool, 'posts': {날짜: {...}}, 'weekly': {금요일: {...}}} 또는 None(토큰 없음).
    weekly_days — 금요일 주간 특집을 찾아볼 날짜들(main 이 최근 WEEKLY_DAYS 일을 준다)."""
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        print("  인스타: IG_ACCESS_TOKEN 이 없어 건너뜀")
        return None
    from post_instagram import Graph, IGError, card_photos_ai
    g = Graph(token, load_config().get("instagram") or {})
    me = g.call("GET", "me", fields="followers_count,media_count")
    out = {"followers": _num(me.get("followers_count")), "media": _num(me.get("media_count")), "insights": None, "posts": {}, "stories_today": _stories_today(g)}
    for day in days:
        log_path = AUTOMATION / "ig_posted" / f"{day}.json"
        if not log_path.exists():
            continue
        log = json.loads(log_path.read_text(encoding="utf-8"))
        cid = (log.get("carousel") or {}).get("id")
        if not cid:
            continue
        own = 1 if (log.get("carousel") or {}).get("first_comment") else 0   # 우리 계정이 단 첫 댓글은 뺀다
        try:   # 2026-12-11~ 게시물 하나가 막혀도(지워짐·API 오류) 그 칸만 비우고 나머지는 모은다 — 12/08~12/10 사흘 인스타 성과가 통째로 비었다
            row = _media_row(g, cid, own, out)
        except IGError as e:
            row = {"error": _clean_error(e, token)}
            print(f"  인스타 {day} 캐러셀: {row['error']}")
        if card_photos_ai(day):   # 2026-12-27~ AI 사진이 든 카드에 AI 표시가 실제로 남았나(card_ai_label_from 을 켜기 전에도 잰다)
            row["ai_label"] = _ai_label(g, cid)
        try:   # 프로필 방문·팔로우 — 게시물 기본 지표와 따로(그쪽이 막혀도 시도), 지원 안 되면 이 두 칸만 빠진다(Codex 리뷰)
            row.update(_values(g.call("GET", f"{cid}/insights", metric=FEED_EXTRA_METRICS).get("data")))
        except Exception as e:  # noqa: BLE001 — 덤 지표가 이상해도 그 게시물의 기본 성과는 남긴다
            row["extra_error"] = _clean_error(e, token)
        rid = (log.get("reel") or {}).get("id")
        if rid:   # 릴스는 피드 격자에 안 올려(릴스 탭 전용) 도달이 따로 잡힌다 — 호 점수에는 둘을 합친다
            try:
                row["reel"] = _media_row(g, rid, 0, out)
                row["reel"]["seconds"] = _reel_facts(day)["reel_seconds"]   # 시청 비율(평균 시청 ÷ 길이)용
            except IGError as e:
                row["reel_error"] = _clean_error(e, token)
            if row.get("reel"):
                try:   # 릴스 도달을 가르는 건 시청 시간 — 평균 시청 시간(초)을 함께 본다(2026-10-01~)
                    data = g.call("GET", f"{rid}/insights", metric=REEL_WATCH_METRICS).get("data", [])
                    ms = {d["name"]: _num(d.get("total_value", {}).get("value", (d.get("values") or [{}])[0].get("value"))) for d in data}
                    if ms.get("ig_reels_avg_watch_time") is not None:
                        row["reel"]["avg_watch_s"] = round(ms["ig_reels_avg_watch_time"] / 1000, 1)
                except IGError as e:
                    row["reel"]["watch_error"] = _clean_error(e, token)
        aid = (log.get("reel_ai") or {}).get("id")
        if aid:   # 그날 릴스와 따로 올린 AI 영상 릴스(10/31 시험판) — 형식 'AI 영상' 비교에 넣는다(Codex 리뷰)
            try:
                row["reel_ai"] = _media_row(g, aid, 0, out)
                row["reel_ai"]["seconds"] = (log.get("reel_ai") or {}).get("seconds")
                data = g.call("GET", f"{aid}/insights", metric=REEL_WATCH_METRICS).get("data", [])
                ms = {d["name"]: _num(d.get("total_value", {}).get("value", (d.get("values") or [{}])[0].get("value"))) for d in data}
                if ms.get("ig_reels_avg_watch_time") is not None:
                    row["reel_ai"]["avg_watch_s"] = round(ms["ig_reels_avg_watch_time"] / 1000, 1)
            except IGError as e:
                row["reel_ai_error"] = _clean_error(e, token)
        for slot in sorted(k for k in log if re.fullmatch(r"reel_ai_x\d+", k)):   # 메인 2~5번 AI 영상(운영자가 앱에서, 2026-11-01~)
            xid = (log.get(slot) or {}).get("id")
            if not xid:
                continue
            try:
                row[slot] = _media_row(g, xid, 0, out)
                row[slot]["seconds"] = (log.get(slot) or {}).get("seconds")
                data = g.call("GET", f"{xid}/insights", metric=REEL_WATCH_METRICS).get("data", [])
                ms = {d["name"]: _num(d.get("total_value", {}).get("value", (d.get("values") or [{}])[0].get("value"))) for d in data}
                if ms.get("ig_reels_avg_watch_time") is not None:
                    row[slot]["avg_watch_s"] = round(ms["ig_reels_avg_watch_time"] / 1000, 1)
            except IGError as e:
                row[f"{slot}_error"] = _clean_error(e, token)
        mid = (log.get("comic") or {}).get("id")
        if mid:   # 'H 극장' 만화 캐러셀(2026-11-01~) — 아침 캐러셀과 따로 잰다
            try:
                row["comic"] = _media_row(g, mid, 0, out)
            except IGError as e:
                row["comic_error"] = _clean_error(e, token)
        story = _story_row(g, day, log)
        if story:
            row["story"] = story
        out["posts"][day] = row
    for day in weekly_days:   # 금요일 주간 특집(18:00) — E13 저장각 판정(도달당 저장·공유, 2026-11-06~). 그 전 특집과 견주려고 4주를 본다
        wlog_path = AUTOMATION / "ig_posted" / f"{day}-weekly.json"
        if not wlog_path.exists():
            continue
        wcar = json.loads(wlog_path.read_text(encoding="utf-8")).get("carousel") or {}
        if wcar.get("id"):
            try:
                out.setdefault("weekly", {})[day] = _media_row(g, wcar["id"], 1 if wcar.get("first_comment") else 0, out)
            except Exception as e:  # noqa: BLE001 — 주간 특집 값이 이상해도 데일리 성과·계정 지표는 남긴다
                out.setdefault("weekly", {})[day] = {"error": _clean_error(e, token)}
    _extra_posts(g, days, out, token)
    try:   # 게시물 인사이트와 따로 — 게시가 쉬었거나 게시물 지표가 막혀도 계정 지표는 모은다(Codex 리뷰)
        out["account"] = account_week(g)
    except Exception as e:  # noqa: BLE001 — 계정 지표가 이상해도 게시물 성과는 남긴다
        out["account"] = {"errors": {"account": type(e).__name__}}
    return out


def _signup_ref(text):
    """구독 신청 알림 본문의 'ref' 칸(subscribe.html 숨은 칸) — 없으면 'direct'."""
    m = re.search(r"(?im)^\s*ref\s*[:：]?\s*\n?\s*([a-z0-9_-]{1,20})\s*$", text)
    return m.group(1).lower() if m else "direct"


def mailbox(days, titles):
    """{'replies': {날짜: n}, 'signups': n, 'unsubs': n} — 최근 DAYS 일. 주소는 세기만 한다.
    메일이 신청인지 해지인지 답장인지는 명단을 고치는 sync_subscribers 의 판정(asked)을 그대로 쓴다 — 명단과 숫자가 어긋나지 않게."""
    from sync_subscribers import _plain, _subject, asked, mail_kind
    user, pw = os.environ.get("SMTP_USER", ""), "".join(os.environ.get("SMTP_PASSWORD", "").split())
    if not user or not pw:
        print("  메일: SMTP_USER·SMTP_PASSWORD 가 없어 건너뜀")
        return None
    imap = open_mailbox()
    imap.login(user, pw)

    def read(mid, what):
        """메일 한 통. 그사이 지워졌으면 None. 메일함이 거절하면 멈춘다 — 못 센 것을 0건으로 적지 않는다(main 이 '수집 실패'로 남기고 다음 실행이 다시 모은다)."""
        typ, got = imap.fetch(mid, what)
        if typ != "OK":
            raise imaplib.IMAP4.error(f"FETCH {typ}")
        return email.message_from_bytes(got[0][1]) if got and isinstance(got[0], tuple) else None
    try:
        imap.select("INBOX", readonly=True)
        since = (now_kst().date() - dt.timedelta(days=DAYS)).strftime("%d-%b-%Y")
        typ, data = imap.search(None, f'(SINCE {since} SUBJECT "[EDIT H]")')
        if typ != "OK":
            raise imaplib.IMAP4.error(f"SEARCH {typ}")
        ids = data[0].split() if data and data[0] else []
        replies, senders, signups, unsubs = {d: 0 for d in days}, {d: set() for d in days}, 0, set()
        refs = {}   # 구독 경로별 신청 수(subscribe.html 의 숨은 칸 ref) — 숫자만
        for mid in ids:
            head = read(mid, "(BODY.PEEK[HEADER.FIELDS (SUBJECT)])")
            subj = _subject(head) if head else ""
            msg = read(mid, "(BODY.PEEK[])") if mail_kind(subj) else None   # 우리 알림·뉴스레터 사본은 본문까지 받지 않는다
            if not msg:
                continue
            kind, who = asked(msg, user.lower())
            if kind == "sub":
                signups += 1
                ref = _signup_ref(_plain(msg))
                refs[ref] = refs.get(ref, 0) + 1
            elif kind == "unsub":
                unsubs.add(who)   # 한 번의 신청이 두 폼으로 오고(2026-12-28~) 답장으로도 온다 — 사람 수로 센다
            elif kind == "reply" and who and who != user.lower():
                for d, t in titles.items():
                    if t and t in subj:
                        senders[d].add(who)
        for d in days:
            replies[d] = len(senders[d])
        return {"replies": replies, "signups_14d": signups, "unsubs_14d": len(unsubs), "signup_refs_14d": refs}
    finally:
        try:
            imap.logout()
        except Exception:  # noqa: BLE001
            pass


def subscribers():
    raw = os.environ.get("SUBSCRIBERS")
    if not raw:
        return None
    from send_newsletter import excluded, parse_recipients
    addrs = parse_recipients(raw)[0]
    kept, n_ex = excluded(addrs)
    return {"listed": len(addrs), "sending": len(kept), "excluded": n_ex}


def score(row):
    """비교용 한 숫자. 저장·공유는 '다시 볼 가치'라 무겁게, 댓글은 대화라 좋아요보다 무겁게. 릴스 반응도 더한다."""
    if not row or row.get("error"):   # 캐러셀 수집이 막힌 칸은 '반응 0'이 아니라 '못 잼' — 평균을 끌어내리지 않게 뺀다(2026-12-12 Codex)
        return None
    s = (row.get("likes") or 0) + 2 * (row.get("comments") or 0) + 3 * (row.get("saved") or 0) + 3 * (row.get("shares") or 0)
    return s + (score(row["reel"]) or 0 if row.get("reel") else 0)


def _reel_cell(p):
    """'조회 120·도달 80 · 평균 6.2초 (반응 2)' — 릴스 기록이 없으면 '–'. 좋아요·댓글·저장은 점수에 합쳐지고 여기엔 반응이 있을 때만 붙인다."""
    r = p.get("reel") or {}
    if not r:
        return "–"
    cell = f"{r.get('views', '–')}·{r.get('reach', '–')}"
    if r.get("avg_watch_s") is not None:
        cell += f" · 평균 {r['avg_watch_s']}초"
        if r.get("seconds"):
            cell += f"/{r['seconds']:g}초({round(100 * r['avg_watch_s'] / r['seconds'])}%)"
    extra = (r.get("likes") or 0) + (r.get("comments") or 0) + (r.get("saved") or 0) + (r.get("shares") or 0)
    return cell + (f" (반응 {extra})" if extra else "")


def _at_age(day, snap, hours=24, kind="carousel"):
    """그 호 캐러셀의 '게시 hours 시간 뒤 첫 스냅숏' 숫자({reach, views, …}). 아직 그만큼 안 지났으면 {}.
    스냅숏은 하루 1~2번이라 실제 나이는 24~48시간 사이 — 누적 숫자를 그대로 비교하는 것보다 공정하다.
    kind='comic'·'reel_ai' 면 따로 올린 그 게시물의 게시 시각(ig_posted 의 at)으로 재고 그 칸만 돌려준다 —
    캐러셀 시각으로 고르면 늦게 올린 만화가 24시간이 안 된 채 비교되거나 영영 빠진다(2026-11-01 Codex)."""
    log = AUTOMATION / "ig_posted" / f"{day}.json"
    entry = (json.loads(log.read_text(encoding="utf-8")).get(kind) or {}) if log.exists() else {}
    at = entry.get("at") or (f"{day}T08:00:00+09:00" if kind == "carousel" else None)
    if not at:
        return {}
    due = dt.datetime.fromisoformat(at) + dt.timedelta(hours=hours)
    snaps = [json.loads(q.read_text(encoding="utf-8")) for q in sorted((METRICS / "daily").glob("*.json"))] + [snap]
    for s in sorted(snaps, key=lambda s: s.get("collected_at") or ""):
        row = ((s.get("instagram") or {}).get("posts") or {}).get(day)
        if kind != "carousel":
            row = (row or {}).get(kind)
        if row and not row.get("error") and s.get("collected_at") and dt.datetime.fromisoformat(s["collected_at"]) >= due:
            # 막혀서 못 잰 스냅숏은 건너뛰고 다음 스냅숏을 쓴다 — 하루 막혔다고 그 호가 비교에서 영영 빠지지 않게(2026-12-12 Codex)
            return row
    return {}


def _comic_compare(scored, snap):
    """'H 극장' 만화 캐러셀(2026-11-01~) vs 같은 날 아침 캐러셀 — 각자 게시 24시간 뒤 도달·저장·공유(호 수)."""
    pairs = [(c, a) for d, _, _, a in scored if a.get("reach") is not None
             for c in [_at_age(d, snap, kind="comic")] if c.get("reach") is not None]
    if not pairs:
        return []
    avg = lambda rows, k: sum((r.get(k) or 0) for r in rows) / len(rows)  # noqa: E731
    comic, main = [c for c, _ in pairs], [a for _, a in pairs]
    return [f"- H 극장 만화: 도달 {avg(comic, 'reach'):.0f}·저장 {avg(comic, 'saved'):.1f}·공유 {avg(comic, 'shares'):.1f}"
            f" vs 같은 날 캐러셀 도달 {avg(main, 'reach'):.0f}·저장 {avg(main, 'saved'):.1f}·공유 {avg(main, 'shares'):.1f}({len(pairs)}호)"]


def _reel_compare(scored, snap):
    """릴스 형식(세로·카드)·게시 시각대별 — 게시 24시간 뒤 도달, 평균 시청 시간과 길이 대비 비율(2026-10-02 실험 축)."""
    groups = {}
    for d, f, sc, a in scored:
        x = _at_age(d, snap, kind="reel_ai")   # 그날 릴스와 따로 올린 AI 영상 릴스 — 그 게시 시각에서 24시간
        if x.get("reach") is not None:
            groups.setdefault("AI 영상·따로", []).append((x.get("reach"), x.get("avg_watch_s"), x.get("seconds")))
        for n in range(2, 11):   # 메인 2~5번 AI 영상(운영자 앱 제작) — 각자 게시 시각에서 24시간
            x = _at_age(d, snap, kind=f"reel_ai_x{n}")
            if x.get("reach") is not None:
                groups.setdefault("AI 영상·메인2~5", []).append((x.get("reach"), x.get("avg_watch_s"), x.get("seconds")))
        r = a.get("reel") or {}
        if not f.get("reel_style") or r.get("reach") is None:
            continue
        key = f["reel_style"] + (f"·{f['reel_slot']}" if f.get("reel_slot") else "") + ("·피드" if f.get("reel_feed") else "") + ("·훅" if f.get("reel_hook") else "")
        groups.setdefault(key, []).append((r.get("reach"), r.get("avg_watch_s"), f.get("reel_seconds")))
    if not groups:
        return []
    parts = []
    for k, v in sorted(groups.items()):
        reach = sum(x[0] for x in v) / len(v)
        watch = [x[1] for x in v if x[1] is not None]
        ratio = [x[1] / x[2] for x in v if x[1] is not None and x[2]]
        part = f"{k} 도달 {round(reach)}"
        if watch:
            part += f"·평균 시청 {sum(watch) / len(watch):.1f}초"
        if ratio:
            part += f"(길이의 {round(100 * sum(ratio) / len(ratio))}%)"
        parts.append(part + f"({len(v)}호)")
    return ["- 릴스 형식: " + ", ".join(parts)]


def _series_compare(snap):
    """고정 연재(E4, 수요일 'H의 장부') — 14일 창과 상관없이 config.series.from 부터 모든 호를 '게시 24시간 뒤' 숫자로 비교한다.
    연재는 주 1편이라 14일 창에는 2편만 들어간다 — 4편을 다 내고 판정하려면 창 밖의 편도 지난 스냅숏에서 읽어야 한다."""
    start = (load_config().get("series") or {}).get("from")
    if not start:
        return []
    groups = {}
    for p in sorted(CONTENT_DIR.glob("*.json")):
        day = p.stem
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day) or day < start:
            continue
        f = issue_facts(day)
        if not f or f.get("source_mode") == "rewind":
            continue
        a = _at_age(day, snap)
        if a:
            groups.setdefault(f["series"], []).append((score(a), a.get("reach"), a.get("views")))
    if len(groups) < 2:
        return []

    def avg(vals, nd=0):
        vals = [v for v in vals if v is not None]
        return "–" if not vals else f"{sum(vals) / len(vals):.{nd}f}"

    parts = [f"{k} 점수 {avg([x[0] for x in v], 1)}·도달 {avg([x[1] for x in v])}·조회 {avg([x[2] for x in v])}({len(v)}호)"
             for k, v in sorted(groups.items(), key=lambda kv: kv[0] == "없음")]
    return [f"- 연재({start}부터 모든 호, 게시 24시간 뒤): " + ", ".join(parts)]


def _story_cell(p):
    """도달 칸 뒤 '(스토리 N)' — E9 아침 스토리의 도달. 여러 장이면 '(스토리 첫 장→끝 장)'(2026-10-30~)."""
    st = p.get("story") or {}
    if st.get("reach") is None:
        return ""
    last = (st.get("frames") or [None])[-1]
    name = "스토리 영상" if st.get("video") else "스토리"   # 11/03~ AI 릴스 영상 한 장 스토리
    return f" ({name} {st['reach']}→{last})" if len(st.get("frames") or []) > 1 and last is not None else f" ({name} {st['reach']})"


def _account_lines(ig, posts):
    """한눈에: 최근 7일 계정 도달의 팔로워/비팔로워·팔로우 증감·반응한 계정, 14일 캐러셀 프로필 방문·팔로우 합."""
    acc = ig.get("account") or {}
    out = []
    reach, fol = acc.get("reach"), acc.get("follows_and_unfollows")
    if isinstance(reach, dict) or isinstance(fol, dict) or acc.get("accounts_engaged") is not None:
        reach = reach if isinstance(reach, dict) else {}
        fol = fol if isinstance(fol, dict) else {}

        def other(buckets):   # FOLLOWER·NON_FOLLOWER 밖의 구분(UNKNOWN 등)도 버리지 않고 보인다(Codex 리뷰)
            rest = sum(v or 0 for k, v in buckets.items() if k not in ("FOLLOWER", "NON_FOLLOWER"))
            return f"(미분류 {rest})" if rest else ""

        out.append(f"- 최근 {acc.get('days', ACCOUNT_DAYS)}일 계정: 도달 팔로워 {reach.get('FOLLOWER', '–')} · 비팔로워 {reach.get('NON_FOLLOWER', '–')}{other(reach)}"
                   f" · 팔로우 +{fol.get('FOLLOWER', '–')} / 언팔로우 −{fol.get('NON_FOLLOWER', '–')}{other(fol)}"
                   f" · 반응한 계정 {acc.get('accounts_engaged', '–')}")
    visits = [p.get("profile_visits") for p in posts.values() if p.get("profile_visits") is not None]
    follows = [p.get("follows") for p in posts.values() if p.get("follows") is not None]
    if visits or follows:
        out.append(f"- 캐러셀 보고 프로필 방문 {sum(visits)} · 팔로우 {sum(follows)} (최근 {DAYS}일 {len(visits)}개 게시물 누적)")
    return out


def _goal_lines(snap):
    """북극성 — 구독자 1만(2026-11-01 운영자 '매일매일 발전해서 구독자 1만 명 달성할 수 있게끔'). config.goal.
    뉴스레터 발송 대상·인스타 팔로워 지금 숫자, 7일 전 스냅숏과의 차이, 목표일까지 닿으려면 필요한 주간 성장률, 지금 속도로 닿는 날."""
    import math
    goal = load_config().get("goal") or {}
    target, by = goal.get("subscribers"), goal.get("by")
    if not target or not by:
        return []
    try:
        now = dt.datetime.fromisoformat(str(snap.get("collected_at")))
        days_left = (dt.date.fromisoformat(str(by)) - now.date()).days
    except ValueError:
        return []
    old, gap = None, None
    for q in sorted((METRICS / "daily").glob("*.json")):
        s = json.loads(q.read_text(encoding="utf-8"))
        at = s.get("collected_at")
        if not at:
            continue
        days = (now - dt.datetime.fromisoformat(at)).total_seconds() / 86400
        # 약 7일 전(6.5~10일)만 비교한다 — 수집이 빠져 2주 전 것을 쓰면 2주 증가를 한 주로 셈하게 된다(11/01 Codex)
        if 6.5 <= days <= 10 and (gap is None or abs(days - 7) < abs(gap - 7)):
            old, gap = s, days
    cur = {"뉴스레터": (snap.get("subscribers") or {}).get("sending"), "인스타": (snap.get("instagram") or {}).get("followers")}
    prev = {"뉴스레터": ((old or {}).get("subscribers") or {}).get("sending"), "인스타": ((old or {}).get("instagram") or {}).get("followers")}
    parts, needs, eta = [], [], []
    for k, v in cur.items():
        if not isinstance(v, int) or v <= 0:
            continue
        pv = prev.get(k)
        delta = v - pv if isinstance(pv, int) else None
        parts.append(f"{k} **{v:,}**" + (f"({round(gap)}일 {delta:+d})" if delta is not None else "(7일 전 자료 없음)"))
        if days_left > 0 and v < target:
            needs.append(f"{k} {100 * ((target / v) ** (7 / days_left) - 1):.1f}%")
        if v >= target:
            continue
        if delta is None:
            eta.append(f"{k} 알 수 없음(7일 전 자료 없음)")
        elif delta > 0 and pv > 0:
            days_to = math.log(target / v) / math.log(v / pv) * gap   # 실제 경과 일수로 나눈 성장 속도
            eta.append(f"{k} {(now.date() + dt.timedelta(days=days_to)).isoformat()}")
        else:
            eta.append(f"{k} 닿지 않음(늘지 않음)")
    if not parts:
        return []
    out = [f"- **목표 구독자 {target:,}명**({by}까지) — 지금 " + " · ".join(parts)]
    if needs:
        out.append("  - 닿으려면 매주 " + " · ".join(needs) + " 늘어야 한다 · 지금 속도로 닿는 날: " + " · ".join(eta))
    return out


REEL_GOAL = 10_000   # 운영자 12/11 '단기적으로 릴스에서 조회수 1만이 넘게'


def reel_lines(snap):
    """'## 릴스 (조회 1만 목표)' — 아침 AI 영상 릴스·뉴스 영상 릴스를 조회 순으로. 시청 비율 = 평균 시청 ÷ 길이."""
    ig = snap.get("instagram") or {}
    reels = []
    for day, p in (ig.get("posts") or {}).items():
        r = p.get("reel")
        if isinstance(r, dict) and r.get("views") is not None:
            reels.append((day, "AI 영상", r))
    for key, r in (ig.get("news_reels") or {}).items():
        if r.get("views") is not None:
            reels.append((key, "뉴스 영상", r))
    if not reels and not ig.get("news_reels"):
        return []
    reels.sort(key=lambda x: -(x[2].get("views") or 0))
    best = reels[0][2].get("views") if reels else 0
    out = ["", f"## 릴스 (조회 {REEL_GOAL:,} 목표 — 최근 {DAYS}일)", "",
           f"- 가장 많이 본 릴스 **{best:,}**회" + (f" · 목표까지 {REEL_GOAL / best:.0f}배" if best else "")
           + f" · 잰 릴스 {len(reels)}편", "",
           "| 릴스 | 형식 | 조회 | 도달 | 평균 시청 | 시청 비율 | 공유 | 저장 |", "|---|---|---|---|---|---|---|---|"]
    for key, kind, r in reels[:12]:
        sec, w = r.get("seconds"), r.get("avg_watch_s")
        ratio = f"{w / sec:.0%}" if sec and w is not None else "–"
        out.append(f"| {key} | {kind} | {r.get('views', '–')} | {r.get('reach', '–')} | "
                   f"{'–' if w is None else f'{w}초'} | {ratio} | {r.get('shares', '–')} | {r.get('saved', '–')} |")
    errs = [k for k, r in (ig.get("news_reels") or {}).items() if r.get("error")]
    if errs:
        out.append(f"- 못 잰 뉴스 릴스: {', '.join(errs)}")
    return out


def summary_md(snap):
    ig = snap.get("instagram") or {}
    posts = ig.get("posts") or {}
    mb = snap.get("mail") or {}
    rows = []
    for day, f in sorted(snap["issues"].items(), reverse=True):
        p = posts.get(day) or {}
        rows.append((day, f, p, score(p)))
    lines = [f"# EDIT H 성과표 (최근 {DAYS}일, {snap['collected_at']} 수집)", "",
             "자동 생성 — automation/collect_metrics.py. 숫자만 있고 개인 정보는 없다. 07:05 제작·22:00 회고가 읽는다.", ""]
    sub = snap.get("subscribers") or {}
    lines += ["## 한눈에", "",
              f"- 인스타 팔로워 **{ig.get('followers', '–')}** · 게시물 {ig.get('media', '–')}"
              # None 은 '살펴본 게시물 없음'(게시 쉼) — 권한이 없다는 뜻은 False 뿐(Codex 리뷰)
              + (" · 도달·저장 인사이트 권한 없음(좋아요·댓글만)" if ig.get("insights") is False else ""),
              f"- 메일 발송 대상 **{sub.get('sending', '–')}**명 (명단 {sub.get('listed', '–')} · 수신 제외 {sub.get('excluded', '–')})"
              f" · 최근 {DAYS}일 구독 신청 {mb.get('signups_14d', '–')} · 수신 거부 {mb.get('unsubs_14d', '–')}"]
    if "visits" in snap and "visits" not in (snap.get("failed") or []):
        lines.append(visit_counter.line(snap["visits"]))
    lines.append(funnel.line())   # 2026-12-27~ 구독까지 가는 길을 단계마다(재지 못하는 단계는 '미측정') — 방문 수집이 실패한 날에도 나머지 단계는 보인다
    for name, why in (snap.get("failed_why") or {}).items():
        lines.append(f"- ⚠ {name} 수집 실패: {why}")
    lines += _goal_lines(snap)
    lines += _account_lines(ig, posts)
    refs = mb.get("signup_refs_14d") or {}
    if refs:
        names = {"share": "공유(카톡·링크 — 11/19 전엔 추천 메일)", "letter": "뉴스레터 속 버튼", "letter_top": "메일 맨 위 상자", "web": "웹 아카이브", "ig": "인스타", "threads": "스레드", "direct": "직접·알 수 없음",
                 # 2026-11-01~ 첫 화면(index.html)에서 바로 구독 — 들어온 길 + '-home'
                 "web-home": "웹 첫 화면", "ig-home": "인스타→첫 화면", "share-home": "추천 메일→첫 화면", "letter-home": "뉴스레터→첫 화면",
                 # 2026-11-02~ 댓글 키워드 → DM 으로 보낸 구독 링크(comment_dm.py)
                 "ig-dm": "인스타 댓글→DM", "ig-story": "인스타 스토리", "ig-qr": "릴스 끝 화면 QR", "ig-qr2": "릴스 새해 운세 QR", "ig-qr3": "릴스 얼굴 넣은 QR",
                 # 2026-12-23~ 주소에 ref 가 없어도 이전 페이지로 가른다(assets/visit.js guess)
                 "littly": "리틀리(인스타 프로필)", "littly-home": "리틀리→첫 화면", "search": "검색", "search-home": "검색→첫 화면"}
        lines.append("- 구독 경로(최근 %d일): " % DAYS + " · ".join(
            f"{names.get(k, k)} {v}" for k, v in sorted(refs.items(), key=lambda kv: -kv[1])))
    lines.append("")
    lines += ["## 호별 성과", "",
              "| 날짜 | 요일 | 제목 | 유형 | 표지 | H PICK | 좋아요 | 댓글 | 저장 | 공유 | 도달 | 릴스 조회·도달 | 답장 | 점수 |",
              "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for day, f, p, sc in rows:
        rep = (mb.get("replies") or {}).get(day, "–")
        lines.append(f"| {day} | {f['weekday']} | {f['title'][:28]} | {f['title_style']} | {f['cover']} | {f['pick_tag'] or '–'} | "
                     f"{p.get('likes', '–')} | {p.get('comments', '–')} | {p.get('saved', '–')} | {p.get('shares', '–')} | "
                     f"{p.get('reach', '–')}{_story_cell(p)} | {_reel_cell(p)} | {rep} | {sc if sc is not None else '–'} |")
    lines += day_status.summary_lines(snap["issues"])
    lines += reel_lines(snap)
    lines += source_lines(rows)
    # 예비 호(다시 보기)는 편집 선택이 아니라 비교에서 뺀다. 좋아요·저장이 아직 0 인 날이 많아 캐러셀 도달·조회도 함께 보되,
    # 누적 숫자는 오래된 게시물일수록 커지므로 '게시 24시간 뒤 첫 스냅숏'의 값으로 나이를 맞춘다(없으면 그 호는 도달 비교에서 빠진다).
    scored = [(d, f, sc, _at_age(d, snap)) for d, f, p, sc in rows if sc is not None and f.get("source_mode") != "rewind"]
    if len(scored) >= 3:
        def _mean(vals):
            vals = [v for v in vals if v is not None]
            return (sum(vals) / len(vals), len(vals)) if vals else (None, 0)

        def avg_by(key):
            groups = {}
            for d, f, sc, a in scored:
                groups.setdefault(f[key], []).append((sc, a.get("reach"), a.get("views")))
            out = []
            for k, v in groups.items():
                (sc, _), (r, nr), (vw, _) = _mean([x[0] for x in v]), _mean([x[1] for x in v]), _mean([x[2] for x in v])
                out.append((k, sc, r, vw, len(v), nr))
            out.sort(key=lambda x: (-x[1], -(x[2] or 0)))
            return ", ".join(f"{k} {sc:.1f}점({n}호)·도달 {'–' if r is None else round(r)}·조회 {'–' if vw is None else round(vw)}({nr}호)"
                             for k, sc, r, vw, n, nr in out)
        measured = [x for x in scored if x[3].get("reach") is not None] or scored
        rank = lambda x: (x[2], x[3].get("reach") or 0)  # noqa: E731 — 점수가 같으면 24시간 도달로 가린다(도달을 잰 호끼리만)
        best = max(measured, key=rank)
        worst = min(measured, key=rank)
        lines += ["", "## 비교 (평균 점수(호 수) · 게시 24시간 뒤 캐러셀 도달·조회(잰 호 수) — 예비 호 제외)", "",
                  f"- 제목 유형: {avg_by('title_style')}",
                  f"- 표지: {avg_by('cover')}",
                  f"- 요일: {avg_by('weekday')}",
                  *([f"- 독자 축: {avg_by('audience')}"] if len({f.get('audience') for _, f, _, _ in scored}) > 1 else []),
                  *_series_compare(snap),
                  *_reel_compare(scored, snap),
                  *_comic_compare(scored, snap),
                  f"- 가장 좋았던 호: {best[0]} 「{best[1]['title']}」 {best[2]}점·도달 {best[3].get('reach', '–')}"
                  f" · 가장 약했던 호: {worst[0]} 「{worst[1]['title']}」 {worst[2]}점·도달 {worst[3].get('reach', '–')}",
                  "", "※ 호 수가 적을 때의 차이는 우연일 수 있다. 원칙은 같은 방향의 근거가 3호 이상 쌓였을 때만 바꾼다."]
    else:
        lines += ["", "(비교는 인스타 성과가 3호 이상 쌓이면 나온다)"]
    lines += weekly_lines(snap)
    rates = snap.get("ratings") or {}
    if rates:   # 2026-11-22~ 맨 끝 '좋았어요/아쉬웠어요'(메일) — 열람률을 못 보는 우리에게 '읽혔다'는 신호
        lines += ["", "## 오늘 레터 평가(메일 버튼)", ""] + [f"- {k}: 좋았어요 {v.get('good', 0)} · 아쉬웠어요 {v.get('meh', 0)}"
                                                       for k, v in sorted(rates.items())[-14:]]
    polls = snap.get("polls") or {}
    if polls:
        lines += ["", "## 투표 참여", ""] + [f"- {k}: {v}명" for k, v in sorted(polls.items())]
    return "\n".join(lines) + "\n"


def weekly_lines(snap):
    """금요일 주간 특집 표 — 형식(저장각 날짜 장 / 한 줄로)·도달·저장·공유·도달당 (저장+공유). E13 판정 잣대(2026-11-06~)."""
    weekly = (snap.get("instagram") or {}).get("weekly") or {}
    if not weekly:
        return []
    out = ["", "## 주간 특집 (금 18:00 · E13 저장각 판정 — 도달당 저장·공유, 판정은 다음 날 21:30 수집 값)", "",
           "| 날짜 | 08 장 | 도달 | 저장 | 공유 | 좋아요 | (저장+공유)/도달 |", "|---|---|---|---|---|---|---|"]
    for day, w in sorted(weekly.items(), reverse=True):
        kind = "날짜(저장각)" if any((INSTAGRAM_DIR / f"{day}-weekly").glob("*_dates.png")) else "한 줄로"
        reach, keep = w.get("reach"), (w.get("saved") or 0) + (w.get("shares") or 0)
        rate = f"{keep / reach:.0%}" if reach else "–"
        out.append(f"| {day} | {kind} | {reach if reach is not None else '–'} | {w.get('saved', '–')} | {w.get('shares', '–')} | "
                   f"{w.get('likes', '–')} | {rate} |")
    return out


def latest_fresh(now=None):
    """(collected_at, failed) — 가장 최근 '21:00(KST) 경계' 뒤에 모은 스냅숏이 있으면. 없으면 None.
    자정을 넘겨 도는 늦은 예약 실행도 전날 밤 수집을 알아보게 날짜 파일이 아니라 수집 시각으로 본다(10/4 01:54 중복 수집)."""
    now = now or now_kst()
    edge = now.replace(hour=int(FRESH_HOUR), minute=0, second=0, microsecond=0)
    if now < edge:
        edge -= dt.timedelta(days=1)
    for p in sorted((METRICS / "daily").glob("*.json"), reverse=True)[:3]:
        snap = json.loads(p.read_text(encoding="utf-8"))
        at = snap.get("collected_at") or ""
        if at and dt.datetime.fromisoformat(at) >= edge:
            return at, snap.get("failed") or []
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--skip-if-fresh", action="store_true",
                    help="마지막 21:00(KST) 이후 스냅숏이 이미 있으면 건너뛴다 — 늦게 도는 예약 실행이 겹칠 때")
    args = ap.parse_args()
    today = now_kst().date()
    if args.skip_if_fresh and (fresh := latest_fresh()):
        at, failed = fresh
        if not failed:
            print(f"{at[5:16]} 에 이미 모았습니다(마지막 21:00 이후) — 건너뜀")
            return
        print(f"{at[5:16]} 수집에서 {', '.join(failed)} 이(가) 실패했었습니다 — 다시 모읍니다")
    days = [(today - dt.timedelta(days=i)).isoformat() for i in range(DAYS)]
    issues = {d: f for d in days if (f := issue_facts(d))}
    snap = {"collected_at": now_kst().isoformat(timespec="minutes"), "issues": issues}
    weekly_days = [(today - dt.timedelta(days=i)).isoformat() for i in range(WEEKLY_DAYS)]
    for name, fn in (("instagram", lambda: instagram(sorted(issues), weekly_days)),
                     ("mail", lambda: mailbox(sorted(issues), {d: f["title"] for d, f in issues.items()})),
                     ("subscribers", subscribers),
                     ("visits", visit_counter.collect)):   # 구독 길 방문 수(12/23~) — 집계 코드가 없으면 None
        try:
            snap[name] = fn()
        except Exception as e:  # noqa: BLE001 — 한 곳이 막혀도 나머지는 모은다
            why = _clean_error(e, os.environ.get("IG_ACCESS_TOKEN", "").strip())
            print(f"  {name}: 수집 실패({type(e).__name__}: {why}) — 이번엔 빼고 저장")
            snap[name] = None
            snap.setdefault("failed", []).append(name)   # 다음 예약 실행·회고 수집 요청이 다시 모으게
            snap.setdefault("failed_why", {})[name] = why   # 12/11~ 이유도 남긴다 — 회고·점검이 로그를 열지 않고 본다
    polls = {}
    for p in sorted((AUTOMATION / "polls").glob("20*.json")):
        t = json.loads(p.read_text(encoding="utf-8"))
        polls[p.stem] = sum(t["votes"].values())
    snap["polls"] = polls
    snap["ratings"] = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((AUTOMATION / "ratings").glob("20*.json"))}
    ig = snap.get("instagram") or {}
    print(f"호 {len(issues)}개 · 인스타 {len(ig.get('posts') or {})}개 게시물(인사이트 {ig.get('insights')}) · "
          f"팔로워 {ig.get('followers')} · 발송 대상 {(snap.get('subscribers') or {}).get('sending')}")
    if args.dry_run:
        print(summary_md(snap))
        return
    (METRICS / "daily").mkdir(parents=True, exist_ok=True)
    (METRICS / "daily" / f"{today.isoformat()}.json").write_text(json.dumps(snap, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    (METRICS / "summary.md").write_text(summary_md(snap), encoding="utf-8")


if __name__ == "__main__":
    main()
