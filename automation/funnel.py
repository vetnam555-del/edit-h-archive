#!/usr/bin/env python3
"""구독까지 가는 길을 단계마다 나눠 본다 — 도달 → 프로필 방문 → 링크 누름 → 리틀리 → 구독 페이지 → 신청(2026-12-27 검수).

2026-12-27: 14일 신청 0, 받는 사람 13명 그대로. 그런데 성과표에는 '방문 수 아직 재지 않음'과 '신청 0'만 있어 어디서 끊기는지 알 수 없었다.
이미 있는 숫자(인스타 28일 지표, 신청 알림 메일)와 리틀리 통계 화면에서 옮겨 적은 숫자를 한 표에 놓고, 재지 못하는 단계는 '미측정'으로 남긴다.
기간이 다른 숫자끼리는 나누지 않는다. 새 계정·새 추적 도구는 쓰지 않는다.

  python3 automation/funnel.py                                   # 지금 표
  python3 automation/funnel.py --judge                           # 1/16 판정 — 달라졌다/아직 모른다, 그다음에 할 일
  python3 automation/funnel.py add-littly --views 94 --clicks 28 --subscribe 5     # 리틀리 '전체기간' 숫자 적기(매주 월요일, 1/1, 1/16)

어디서 오나
  1~3  인스타 공식 지표 — ig_profile.py 가 매일 저장(metrics/profile.json, 날짜별 profile_log.csv)
  4~5  리틀리 통계 화면(app.litt.ly/report '전체기간') — 무료 요금제는 API 가 없어 손으로 적는다(metrics/littly.csv)
  6~7  구독 페이지 방문·이메일 칸 — visit_counter.py 가 켜져야 나온다(OWNER_TODO '방문 수 재기 켜기')
  8~9  신청 알림 메일 수·발송 명단 — collect_metrics.py 가 매일 저장(metrics/daily/)
"""
import argparse
import csv
import datetime as dt
import json
import sys
from math import exp, lgamma
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, now_kst  # noqa: E402

METRICS = AUTOMATION / "metrics"
LITTLY = "littly.csv"
LITTLY_FIELDS = ["date", "scope", "views", "clicks", "subscribe", "note"]
LITTLY_FROM = "2026-11-22"   # 리틀리를 연 날 — '전체기간'의 시작
# 1/16 판정에 쓰는 두 기간(인스타 지표). 12/24 에 소개 글·리틀리 문구를 바꿨다. API 는 한 번에 30일까지, 약 90일 전까지 읽힌다
JUDGE_DAY = "2027-01-16"
WINDOWS = {"before": ("2026-12-01", "2026-12-24"), "after": ("2026-12-25", "2027-01-15")}
PAGE_MIN = 100   # 구독 페이지 전환율은 방문이 이만큼 모인 뒤에만 말한다 — 100번에 신청 0이면 전환율은 3% 아래(95%)
WHO = "운영자가 GoatCounter 가입(1분, OWNER_TODO '방문 수 재기 켜기')"


def _json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def latest_daily(base=None):
    """가장 최근 스냅숏 — 메일 수집이 실패한 날(12/25)은 건너뛴다."""
    for p in sorted((Path(base or METRICS) / "daily").glob("20??-??-??.json"), reverse=True):
        snap = _json(p)
        if (snap.get("mail") or {}).get("signups_14d") is not None:
            return snap
    return {}


def littly_rows(base=None):
    try:
        with open(Path(base or METRICS) / LITTLY, encoding="utf-8", newline="") as f:
            rows = [r for r in csv.DictReader(f) if r.get("date")]
    except OSError:
        return []
    for r in rows:
        r.update({k: int(r[k]) for k in ("views", "clicks", "subscribe")})
    return sorted(rows, key=lambda r: r["date"])


def add_littly(views, clicks, subscribe, date=None, scope="all", note="", base=None):
    path = Path(base or METRICS) / LITTLY
    date = date or now_kst().date().isoformat()
    if not 0 <= subscribe <= clicks or views < 0:
        raise ValueError(f"숫자가 이상해요 — 구독 버튼 {subscribe} ≤ 전체 클릭 {clicks}, 방문 {views}")
    rows = littly_rows(base)
    prev = [r for r in rows if r["scope"] == "all" and r["date"] < date]
    if scope == "all" and prev and (views < prev[-1]["views"] or subscribe < prev[-1]["subscribe"]):
        raise ValueError(f"전체기간 숫자가 지난번({prev[-1]['date']} 방문 {prev[-1]['views']}·구독 {prev[-1]['subscribe']})보다 작아요 — 화면의 기간을 확인하세요")
    rows = [r for r in rows if (r["date"], r["scope"]) != (date, scope)]
    rows.append({"date": date, "scope": scope, "views": views, "clicks": clicks, "subscribe": subscribe, "note": note})
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, LITTLY_FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(sorted(rows, key=lambda r: (r["date"], r["scope"])))


def _pct(a, n):
    return f"{100 * a / n:.1f}%" if isinstance(a, int) and isinstance(n, int) and n else ""


def _n(v):
    return f"{v:,}" if isinstance(v, int) else "미측정"


def rows(base=None):
    """[(단계, 숫자, 앞 단계에서, 기간, 어디서)] — 앞 단계 비율은 같은 기간·같은 출처일 때만."""
    base = Path(base or METRICS)
    prof, snap = _json(base / "profile.json"), latest_daily(base)
    m, days = prof.get("metrics") or {}, f"최근 {prof.get('days', 28)}일"
    reach, seen, link = m.get("reach"), m.get("profile_views"), m.get("website_clicks")
    ig = f"인스타 공식 지표({str(prof.get('collected_at') or '')[5:10]})"
    out = [("1 게시물·릴스를 본 계정", _n(reach), "", days, ig),
           ("2 프로필 방문", _n(seen), _pct(seen, reach), days, ig),
           ("3 프로필 링크 누름", _n(link), _pct(link, seen), days, ig)]
    lt = [r for r in littly_rows(base) if r["scope"] == "all"]
    if lt:
        r = lt[-1]
        span, src = f"{LITTLY_FROM[5:]}~{r['date'][5:]}", f"리틀리 통계 화면에서 옮겨 적음({r['date'][5:]})"
        out += [("4 리틀리 방문", _n(r["views"]), "기간이 달라 나누지 않음", span, src),
                ("5 리틀리 구독 버튼", _n(r["subscribe"]), _pct(r["subscribe"], r["views"]), span, src)]
    else:
        out += [("4 리틀리 방문", "미측정", "", "", "funnel.py add-littly 로 적는다"), ("5 리틀리 구독 버튼", "미측정", "", "", "〃")]
    v = snap.get("visits")
    if v:
        page = v.get("sub") or {}
        n, start, done = sum((page.get("visit") or {}).values()), page.get("start") or 0, page.get("done") or 0
        span = f"최근 {v.get('days', 7)}일"
        out += [("6 구독 페이지 방문", _n(n), "", span, "방문 집계(자동)"), ("7 이메일 칸 누름", _n(start), _pct(start, n), span, "방문 집계(자동)"),
                ("8 구독 신청(페이지)", _n(done), _pct(done, n), span, "방문 집계(자동)")]
    else:
        out += [("6 구독 페이지 방문", "미측정", "", "", WHO), ("7 이메일 칸 누름", "미측정", "", "", "〃")]
    out += [("8 구독 신청" if not v else "  신청 알림 메일", _n((snap.get("mail") or {}).get("signups_14d")), "", "최근 14일", f"신청 알림 메일({str(snap.get('collected_at') or '')[5:10]})"),
            ("9 메일 받는 사람", _n((snap.get("subscribers") or {}).get("sending")), "", "지금", "발송 명단")]
    return out


def table(base=None):
    return ["| 단계 | 숫자 | 앞 단계에서 | 기간 | 어디서 |", "|---|---|---|---|---|"] + ["| " + " | ".join(r) + " |" for r in rows(base)]


def line(base=None):
    """성과표 '한눈에' 한 줄."""
    got = {r[0][0]: r for r in rows(base) if r[0][0].isdigit()}

    def one(k, name):
        _, n, pct, _, _ = got[k]
        return f"{name} {n if n == '미측정' else f'**{n}**'}" + (f"({pct})" if pct.endswith("%") else "")
    return ("- 구독까지: " + " → ".join([one("1", "도달"), one("2", "프로필 방문"), one("3", "링크 누름")]) + f" ({got['1'][3]})"
            + " · " + " → ".join([one("4", "리틀리 방문"), one("5", "구독 버튼")]) + (f" ({got['4'][3]}, 손으로 적음)" if got["4"][3] else "")
            + " · " + " → ".join([one("6", "구독 페이지"), one("8", "신청")]) + f" ({got['8'][3]}) — 자세히 `python3 automation/funnel.py`")


# ── 판정 ──────────────────────────────────────────────────────────────────────────────────────────

def _lc(n, k):
    return lgamma(n + 1) - lgamma(k + 1) - lgamma(n - k + 1)


def chance(a, n, b, m):
    """두 비율(a/n, b/m)이 실제로 같을 때 이만큼 벌어질 확률 — 피셔 정확 검정(양쪽). 숫자가 작아도 쓸 수 있다."""
    k, total = a + b, n + m
    lo, hi = max(0, k - m), min(k, n)

    def p(x):
        return exp(_lc(n, x) + _lc(m, k - x) - _lc(total, k))
    here = p(a)
    return min(1.0, sum(q for x in range(lo, hi + 1) if (q := p(x)) <= here * (1 + 1e-9)))


def needed(a, n, m):
    """기준이 a/n 일 때, 비교 기간 분모가 m 이면 몇 번부터 '늘었다'고 말할 수 있나. 없으면 None."""
    return next((k for k in range(m + 1) if k * n > a * m and chance(a, n, k, m) < 0.05), None)


def verdict(a, n, b, m):
    """'늘었다'·'줄었다'·'아직 모른다' — 우연으로 보기 어려울 때(5% 아래)만 달라졌다고 말한다."""
    if not n or not m or None in (a, b):
        return "아직 모른다"
    if chance(a, n, b, m) >= 0.05:
        return "아직 모른다"
    return "늘었다" if b * n > a * m else "줄었다"


NEXT = {   # 판정마다 할 일 하나 — 프로필·리틀리는 앱에서만 바꿀 수 있어 모두 운영자 결정이다
    "follow": ("프로필 방문 → 팔로우", {"늘었다": "지금 소개 글을 그대로 둔다", "줄었다": "소개 글 첫 두 줄만 12/24 전으로 되돌려 3주 더 본다",
                                "아직 모른다": "소개 글은 두고 고정 게시물 세 개를 채운다(OWNER_TODO)"}),
    "link": ("프로필 방문 → 링크 누름", {"늘었다": "지금 소개 글과 리틀리 연결을 그대로 둔다", "줄었다": "소개 글 마지막 줄(선물)만 바꿔 3주 더 본다",
                                "아직 모른다": "프로필 링크를 구독 페이지(`subscribe.html?ref=ig`)로 바로 걸어 3주 시험한다 — 단계 하나를 줄인다"}),
    "littly": ("리틀리 방문 → 구독 버튼", {"늘었다": "리틀리를 그대로 둔다", "줄었다": "구독 버튼 문구를 이전 것으로 되돌린다",
                                 "아직 모른다": "구독 버튼을 맨 위 하나만 크게 두고 다른 버튼은 아래로 내린다"}),
}


def judge(base=None):
    base = Path(base or METRICS)
    win = _json(base / "profile.json").get("windows") or {}
    before, after = ((win.get(k) or {}).get("metrics") or {} for k in ("before", "after"))
    (b0, b1), (a0, a1) = WINDOWS["before"], WINDOWS["after"]
    out = [f"판정일 {JUDGE_DAY} · 기준 {b0[5:]}~{b1[5:]} · 비교 {a0[5:]}~{a1[5:]} (인스타), 리틀리는 첫 기록까지와 그 뒤", ""]

    def one(key, a, n, b, m):
        name, todo = NEXT[key]
        if None in (a, n, b, m):
            return f"- {name}: 숫자가 아직 없다 — ig_profile.py 가 다음 수집 때 두 기간을 채운다"
        v, k = verdict(a, n, b, m), needed(a, n, m)
        need = f" · 방문 {m}번이면 {k}번부터 '늘었다'" if k and v == "아직 모른다" else ""
        return f"- {name}: {a}/{n}({_pct(a, n)}) → {b}/{m}({_pct(b, m) or '–'}) = **{v}**{need}\n  - 그러면: {todo[v]}"
    out.append(one("link", before.get("website_clicks"), before.get("profile_views"), after.get("website_clicks"), after.get("profile_views")))
    out.append(one("follow", before.get("follows"), before.get("profile_views"), after.get("follows"), after.get("profile_views")))
    lt = [r for r in littly_rows(base) if r["scope"] == "all"]
    if len(lt) >= 2:
        first, last = lt[0], lt[-1]
        out.append(one("littly", first["subscribe"], first["views"], last["subscribe"] - first["subscribe"], last["views"] - first["views"]))
    else:
        out.append("- 리틀리 방문 → 구독 버튼: 기준 하나뿐 — 1/16 에 `add-littly` 로 한 번 더 적으면 판정한다")
    v = latest_daily(base).get("visits")
    n = sum(((v or {}).get("sub") or {}).get("visit", {}).values()) if v else None
    done = ((v or {}).get("sub") or {}).get("done") if v else None
    if n is None:
        out.append(f"- 구독 페이지 → 신청: 방문을 재지 않아 판정하지 않는다 — {WHO}")
    elif n < PAGE_MIN:
        out.append(f"- 구독 페이지 → 신청: 방문 {n}번 — {PAGE_MIN}번이 모일 때까지 페이지를 탓하지 않는다")
    else:
        out.append(f"- 구독 페이지 → 신청: {done}/{n}({_pct(done, n)})" + ("" if done else f" — 전환율은 {100 * (1 - 0.05 ** (1 / n)):.0f}% 아래. 페이지 문구·입력 칸을 고칠 차례"))
    out += ["", "한 번에 하나만 바꾼다. '아직 모른다'는 실패가 아니라 숫자가 모자란다는 뜻이다."]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", choices=["add-littly"])
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--views", type=int)
    ap.add_argument("--clicks", type=int)
    ap.add_argument("--subscribe", type=int)
    ap.add_argument("--date")
    ap.add_argument("--scope", choices=["all", "week"], default="all", help="리틀리 화면의 기간 — 전체기간(all)·일주일(week)")
    ap.add_argument("--note", default="")
    args = ap.parse_args()
    if args.cmd:
        if None in (args.views, args.clicks, args.subscribe):
            ap.error("--views --clicks --subscribe 가 모두 필요합니다")
        try:
            if args.date:
                dt.date.fromisoformat(args.date)
            add_littly(args.views, args.clicks, args.subscribe, args.date, args.scope, args.note)
        except ValueError as e:
            sys.exit(f"✗ {e}")
    print("\n".join(judge() if args.judge else table()))


if __name__ == "__main__":
    main()
