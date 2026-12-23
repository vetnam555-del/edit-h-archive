#!/usr/bin/env python3
"""점수판 — 세 줄과 멈춤 기준(2026-12-17 운영자 '몇 개월째 왜 계속 개선 사항이 생기나' → '세 가지 진행').

매일 안장과 견주면 '저쪽엔 있고 우리엔 없는 것'이 늘 나와 할 일이 끝나지 않았다. 그래서 목표 세 줄을 정하고,
2주 연속 지키면 안장 비교를 매일에서 주 1회(월요일)로 줄인다. 새 규칙은 빨간 줄이 있을 때만, 그 줄을 위해서만 더한다.

  ① 놓친 중요 — 안장 헤드라인 중 마케터 갈래(광고·커머스·소비·플랫폼·AI)이고 '우리 후보 상위 20 안' 또는 '네이버 큰 소식(묶음 20건+)'인데
     우리 호에 없는 것(볼 수 있었는데 안 고른 것). 하루 평균 1개 이하. 안장과 겹침 5개 이하(RUNBOOK 1-1)와 부딪히지 않게 '중요'만 센다
  ② 마케터 갈래 — 우리 10가지 중 갈래 수(content.lane_hit). 주 평균 7개 이상
  ③ 발행 누락 — 정규 호가 아닌 날(호 없음·예비 호). 주 0일
  (참고) 안장 10개 중 우리 후보 상위 20 안 수 — 놓친 원인이 수집·순위·고르기 중 어디인지(rank_candidates.py)

  python3 automation/scoreboard.py update            # 어제·오늘(+ 기록이 빠진 날) 줄을 계산해 automation/metrics/scoreboard.csv 에 쓴다(08:20 점검)
  python3 automation/scoreboard.py update --from 2026-12-03   # 지난 날 채우기
  python3 automation/scoreboard.py status            # 최근 두 주 세 줄 + 지금 단계(매일 / 주 1회)

자동 계산이다(사람 판단 없음) — 틀린 날은 csv 에서 고치고 note 에 이유. 안장 유료 글(무료 목록에 없는 날)은 '안장 쉼'으로 센다.
"""
import argparse
import csv
import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, CONTENT_DIR, now_kst  # noqa: E402

CSV = AUTOMATION / "metrics" / "scoreboard.csv"
FIELDS = ["date", "issue", "lane", "anjang", "missed_lane", "anjang_top20", "note"]
MISSED_MAX, LANE_MIN, GAP_MAX = 1.0, 7.0, 0
STREAK_WEEKS = 2


def day_row(day, anjang_items=None):
    """하루 줄 — issue: 정규/예비/없음, lane: 갈래 수, anjang: 안장 개수, missed_lane: 놓친 중요, anjang_top20: 후보 20 안 수."""
    from edith.content import lane_hit
    import compare_anjang as ca
    import rank_candidates as rc
    row = {"date": day, "issue": "없음", "lane": "", "anjang": "", "missed_lane": "", "anjang_top20": "", "note": ""}
    p = CONTENT_DIR / f"{day}.json"
    content = json.loads(p.read_text(encoding="utf-8")) if p.exists() else None
    if content:
        row["issue"] = "예비" if content.get("rewind") else "정규"
        stories = [content.get("big_issue") or {}] + list(content.get("items") or [])
        row["lane"] = sum(1 for s in stories if lane_hit(s))
    if anjang_items is None:
        r = subprocess.run([sys.executable, str(AUTOMATION / "fetch_anjang.py"), "--date", day, "--json"], capture_output=True, text=True)
        posts = [x for x in json.loads(r.stdout or "[]") if x.get("date") == day] if r.returncode == 0 else []
        anjang_items = posts[0]["items"] if posts else []
    if not anjang_items:
        row["note"] = "안장 쉼"
        return row
    row["anjang"] = len(anjang_items)
    from datetime import datetime
    tr = rc._load(AUTOMATION / "trends" / f"{day}.json")
    hl = rc._load(AUTOMATION / "headlines" / f"{day}.json")
    top, where = [], {}
    if tr or hl:
        top, _, _ = rc.rank(tr, hl, day, datetime.fromisoformat(day + "T07:10:00+09:00"))
        where = dict(rc.where_anjang(anjang_items, top, rc.rows_from(tr, hl)))
        row["anjang_top20"] = sum(1 for w in where.values() if w == "상위")
    big = [c["title"] for c in (hl or {}).get("clusters") or [] if int(c.get("count") or 0) >= ca.BIG]

    def important(it):
        """'중요' = 마케터 갈래 + (우리 후보 상위 20 안 또는 네이버 큰 소식) — 우리가 볼 수 있었고 여러 신호가 큰 것."""
        h = it["headline"]
        return rc._tier(h)[1] >= 2.5 and (where.get(h) == "상위" or any(rc.near_story(h, b) for b in big))
    imp = [it for it in anjang_items if important(it)]
    if content and not content.get("rewind"):
        mine = ca.ours(content)
        row["missed_lane"] = sum(1 for it in imp if not any(ca._match(it, m) for m in mine))
    elif tr or hl:
        row["missed_lane"] = len(imp)   # 정규 호가 없으면 중요한 갈래 소식은 모두 놓친 것
    return row


def load(path=CSV):
    if not Path(path).exists():
        return {}
    with open(path, encoding="utf-8") as f:
        return {r["date"]: r for r in csv.DictReader(f)}


def save(rows, path=CSV):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        for d in sorted(rows):
            w.writerow({k: rows[d].get(k, "") for k in FIELDS})


def issue_state(day):
    """기록이 없는 날 — 원고로 정규·예비·없음을 가른다(네트워크 없이)."""
    f = CONTENT_DIR / f"{day}.json"
    if not f.exists():
        return "없음"
    return "예비" if json.loads(f.read_text(encoding="utf-8")).get("rewind") else "정규"


def _over(day):
    """발행이 끝났다고 볼 날인가 — 오늘은 09시부터 센다(아침 제작 전에 '없음'으로 세지 않게)."""
    now = now_kst()
    return day < now.date().isoformat() or (day == now.date().isoformat() and now.hour >= 9)


def week(rows, end):
    """end 를 끝으로 7일 — (놓친 중요 평균, 갈래 평균, 누락 일수, 안장 있던 날 수, 정규 호 수, 날짜 수).
    누락은 기록(csv 줄)이 없는 날도 원고를 보고 센다 — 12/20~12/22 처럼 점검까지 멈춘 날에 줄이 없어 '누락 0일 ✓'로 나왔다(2026-12-23 고침)."""
    days = [(end - timedelta(days=i)).isoformat() for i in range(7)]
    rs = [rows[d] for d in days if d in rows]
    missed = [float(r["missed_lane"]) for r in rs if r.get("missed_lane") not in ("", None)]
    lanes = [float(r["lane"]) for r in rs if r.get("issue") == "정규" and r.get("lane") not in ("", None)]
    gaps = sum(1 for d in days if (rows[d].get("issue") if d in rows else issue_state(d) if _over(d) else "정규") != "정규")
    return (sum(missed) / len(missed) if missed else None, sum(lanes) / len(lanes) if lanes else None, gaps, len(missed), len(lanes), len(rs))


def green(w):
    m, l, g, nm, nl, n = w
    return n >= 7 and (m is None or m <= MISSED_MAX) and l is not None and l >= LANE_MIN and g <= GAP_MAX


def stage(rows, today):
    """'주 1회' — 최근 STREAK_WEEKS 주가 모두 초록. 아니면 '매일'."""
    ends = [today - timedelta(days=7 * i) for i in range(STREAK_WEEKS)]
    return "주 1회" if all(green(week(rows, e)) for e in ends) else "매일"


def status_lines(rows, today):
    out = []
    for i, label in ((0, "이번 7일"), (1, "그 전 7일")):
        m, l, g, nm, nl, n = week(rows, today - timedelta(days=7 * i))
        mark = lambda ok: "✓" if ok else "✗"   # noqa: E731
        out.append(f"{label}({(today - timedelta(days=7 * i + 6)).strftime('%m/%d')}~{(today - timedelta(days=7 * i)).strftime('%m/%d')}, 기록 {n}일{'' if n >= 7 else ' — 빠진 날은 update 가 채운다'}): "
                   f"{mark(m is None or m <= MISSED_MAX)} 놓친 중요 {'-' if m is None else f'{m:.1f}'}/일(≤{MISSED_MAX:g}) · "
                   f"{mark(l is not None and l >= LANE_MIN)} 마케터 갈래 {'-' if l is None else f'{l:.1f}'}/10(≥{LANE_MIN:g}) · "
                   f"{mark(g <= GAP_MAX)} 발행 누락 {g}일(={GAP_MAX})")
    st = stage(rows, today)
    out.append(f"지금 단계: 안장 비교 {st}" + (" — 2주 연속 초록. 월요일에만 안장 대결 판정, 새 규칙은 빨간 줄이 생길 때만"
                                         if st == "주 1회" else " — 빨간 줄(✗)을 위한 변경만 한다. 규칙은 하나 더하면 하나 뺀다(RUNBOOK '꼭 지킬 10개')"))
    tops = [int(r["anjang_top20"]) for r in rows.values() if r.get("anjang_top20") not in ("", None) and r["date"] > (today - timedelta(days=7)).isoformat()]
    if tops:
        out.append(f"(참고) 안장 소식 중 우리 후보 상위 20 안: 하루 평균 {sum(tops) / len(tops):.1f}개 — 낮으면 수집·순위 문제(rank_candidates.py --anjang)")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="점수판 세 줄 + 멈춤 기준")
    ap.add_argument("cmd", choices=["update", "status"])
    ap.add_argument("--from", dest="since")
    ap.add_argument("--date")
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.date) if a.date else now_kst().date()
    rows = load()
    if a.cmd == "update":
        yesterday = today - timedelta(days=1)   # 점검이 멈췄던 날까지 채운다 — 마지막 기록 다음 날부터(많아야 두 주)
        last = date.fromisoformat(max(rows)) if rows else yesterday
        start = date.fromisoformat(a.since) if a.since else max(min(yesterday, last + timedelta(days=1)), today - timedelta(days=13))
        span = [start + timedelta(days=i) for i in range((today - start).days + 1)]
        with ThreadPoolExecutor(4) as ex:
            got = list(ex.map(lambda x: day_row(x.isoformat()), span))
        for d, new in zip(span, got):
            old = rows.get(d.isoformat(), {})
            if old.get("note") and old.get("note") != "안장 쉼":
                new["note"] = old["note"]   # 사람이 고친 날은 이유를 남긴다
            rows[d.isoformat()] = new
            print(f"{d} {new['issue']} 갈래 {new['lane'] or '-'} · 안장 {new['anjang'] or '-'} · 놓친 중요 {new['missed_lane'] if new['missed_lane'] != '' else '-'}"
                  f" · 후보20 안 {new['anjang_top20'] if new['anjang_top20'] != '' else '-'} {new['note']}")
        save(rows)
    for line in status_lines(rows, today):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
