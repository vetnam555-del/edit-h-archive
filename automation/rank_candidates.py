#!/usr/bin/env python3
"""오늘의 후보 상위 20 — 업계지 RSS(수집 창고 포함)·네이버 큰 소식에서 같은 이야기를 묶어 점수 순으로 줄 세운다(RUNBOOK 1-1e).

2026-12-17 운영자 '몇 개월째 왜 계속 개선 사항이 생기나' → '세 가지 진행'(규칙 정리·후보 자동 순위·멈춤 기준).
진단: 매일 450건 넘는 제목을 세션이 눈으로 훑어 고르다 보니, 안장이 다룬 소식이 우리 목록에 있었는데도 고르지 않은 날이 되풀이됐다
(12/10·12/11 점검 '놓친 것 모두 fetch_trends 목록에 있었다'). 그래서 프로그램이 먼저 줄을 세우고, 세션은 상위 20에서 고른다.
또 매일 '안장 10개 중 몇 개가 우리 상위 20에 있었나'를 재서, 놓친 원인이 수집(목록에 없음)·순위(목록엔 있는데 20 밖)·
고르기(20 안인데 안 고름) 중 무엇인지 가른다.

  python3 automation/rank_candidates.py --save           # 오늘 상위 20 + automation/candidates/{날짜}.json
  python3 automation/rank_candidates.py --top 30
  python3 automation/rank_candidates.py --anjang 2026-12-17   # 그날 안장 10개가 우리 후보 어디에 있었나(수집·순위·고르기)

점수(높을수록 위): 갈래(광고·커머스·소비 3 · 플랫폼 2 · AI 1.5 · 그 밖 0) + 다룬 매체 수(최대 4) + 네이버 묶음 기사 수(20건마다 1, 최대 3)
+ 저장형(리포트·전망·조사·1년 뒤) 1.5 + 18시간 안 1 + 이야기(경쟁·유행·환승·반토막 등) 2 − 보도자료 말(인증·주주·기증 등) 2.5
− 생활 경제만(세금·금리·증시 등, 갈래 낱말 없음) 2.
최근 7일 우리 호·저녁 게시와 같은 이야기는 뺀다(운영자 12/12 '중복은 피로도').
"""
import argparse
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, CONTENT_DIR, now_kst, plain  # noqa: E402
import fetch_trends as ft  # noqa: E402

TOP = 20
RECENT_DAYS = 7


import re  # noqa: E402

# 순위용 갈래 낱말 — 화면 묶음(fetch_trends.MKT_WORDS)보다 좁게. '매출·출시·가격'처럼 어디에나 나오는 말은 약한 가점만.
STRONG_MKT = re.compile(r"마케팅|마케터|광고|브랜드|커머스|쇼핑|유통|소비|팝업|굿즈|구독|결제|크리에이터|인플루언서|트렌드|MZ|매장|편의점|(?<!스)마트|백화점|리테일|"
                        r"캠페인|콜라보|협업|프로모션|할인|취향|체류|숏폼|라이브커머스|라이브 쇼핑")
WEAK_MKT = re.compile(r"매출|출시|가격|판매|앱|이용자|회원|가입자|고객|이모티콘|캐릭터|사명|간판|명절|선물")
# 마케터 독자에게 먼 소식 — 갈래 낱말이 약하면 감점(반도체·지배구조·재판·영화 평·인사)
FAR = re.compile(r"반도체|D램|HBM|메모리|임원|회장|선임|지분|공시|상장|수주|공장|무죄|1심|재판|구속|기소|영화 어때|관객평|별세|부고|LCK|어워드|"
                 r"뮤지컬|공연 예매|예매순위|박스오피스")
# 같은 이야기 묶기에서 빼는 흔한 말(이것만 겹쳐서는 같은 이야기가 아니다)
GENERIC = {"글로벌", "협력", "강화", "개최", "공개", "시장", "업계", "확대", "전략", "기업", "국내", "서비스", "플랫폼", "브랜드", "콘텐츠",
           "데이터", "기술", "사업", "생태계", "혁신", "성장", "개발", "지원", "운영", "진출", "도입", "선보", "선봬", "본격", "나선다", "나서",
           "추진", "돌파", "만에", "에이전트", "생성형", "인공지능", "출시", "마케팅", "광고", "이용자", "소비자", "고객", "매출", "투자", "결제"}


# 누구나 쓰는 서비스·매장 — 독자가 '내 얘기'로 읽는다(안장 12/15·12/17 헤드라인 대부분이 이 이름으로 시작)
EVERYDAY = re.compile(r"카톡|카카오톡|카카오|네이버|쿠팡|배민|토스|당근|올리브영|무신사|다이소|스타벅스|이마트|홈플러스|롯데|CU|GS25|세븐일레븐|"
                      r"유튜브|인스타|넷플릭스|티빙|틱톡|챗GPT|제미나이|피클|뮤즈|애플|삼성페이|요기요|컬리|에이블리|지그재그|"
                      r"맥도날드|버거킹|이케아|나이키|에버랜드|롯데온|11번가|G마켓|알리|테무|쉬인")
# 소비자가 바로 겪는 일 — 유출·장애·오픈런·품절(안장이 자주 고른다: 12/11 롯데온 유출·치이카와 오픈런, 12/15 메타 장애)
CONSUMER = re.compile(r"개인정보|유출|장애|먹통|오픈런|품절|대란|줄섰|줄 서|완판|사칭|피싱|환불")
HOOK = re.compile(r"단독|처음|최초|역대|\d+배|\d[\d,.]*만\s?명|돌파|급증|껑충|\d+%|1위|N년 만|\d+년 만")
B2B = re.compile(r"B2B|솔루션|파트너십|파트너로|라운드테이블|개최|선정|인증|MOU|맞손|성료|설명회|컨퍼런스|세미나|데모데이|투자 유치|시리즈[A-C]")


# 이야기가 있는 기사(2026-12-24 호~, 운영자 12/23 '비교하고 고치기') — 겨루거나, 뜨거나, 줄거나, 이름이 붙은 현상. 안장 12월 헤드라인에 되풀이된 꼴이다.
# 보도자료는 여러 매체가 그대로 실어 '다룬 매체 수'가 많아져서 이런 기사를 밀어냈다(12/23 '삼성전자 스마트빌딩 인증' 5위, '올리브영·무신사 앱 361만명' 36위).
STORY = re.compile(r"쟁탈|경쟁(?!력|사)|맞붙|맞불|저격|신경전|환승|갈아타|유행|열풍|붐|인기(?! ?메뉴| ?상품)|플레이션|반토막|혜택 줄|줄이고|사라|되살|살렸|비결|세대교체|바통|달라진|뒤집|제쳤|앞섰|"
                   r"재방문|함께 쓰|같이 쓰|몰렸|몰려|줄 ?섰|새벽부터|왜 |진짜|밈")
PR_WORDS = re.compile(r"장학금|기증|기부|주주|노조|권고사직|인증|수상|상생|동반성장|채용|서밋|포럼|개소|취임|선임|물적 분할|수료|봉사|플래티넘|고도화")


def _tier(title):
    from edith.content import AI_WORDS
    bonus = (1.0 if WEAK_MKT.search(title) else 0.0) + (1.5 if EVERYDAY.search(title) else 0.0) + (1.0 if HOOK.search(title) else 0.0)
    bonus -= 1.5 if B2B.search(title) else 0.0
    bonus += 1.5 if CONSUMER.search(title) else 0.0
    bonus += 1.0 if (AI_WORDS.search(title) and STRONG_MKT.search(title)) else 0.0   # 'AI 검색에 제품 띄우기'처럼 AI × 마케팅
    bonus += 2.0 if STORY.search(title) else 0.0
    bonus -= 2.5 if PR_WORDS.search(title) else 0.0
    if STRONG_MKT.search(title):
        return "광고·커머스·소비", 4.0 + bonus
    if ft.PLATFORM_WORDS.search(title) or EVERYDAY.search(title) or CONSUMER.search(title):
        return "플랫폼", 3.0 + bonus
    if AI_WORDS.search(title):
        return "AI", 2.5 + bonus
    return ("그 밖", bonus)


def _keys(title):
    from compare_anjang import _words, _strong
    return {w for w in _words(title) if _strong(w) and w not in GENERIC}


def near_story(a, b):
    """안장 제목 ↔ 우리 후보 맞대기용(재기만 한다) — 흔한 말을 뺀 낱말 2개 이상 겹침(비율은 보지 않는다: 안장 제목이 길고 말투가 달라서)."""
    return len(_keys(a) & _keys(b)) >= 2


def same_story(a, b):
    """같은 이야기인가 — 흔한 말을 뺀 낱말이 2개 이상 겹치고, 짧은 쪽 낱말의 40% 이상이 겹칠 때."""
    ka, kb = _keys(a), _keys(b)
    common = ka & kb
    return len(common) >= 2 and len(common) >= 0.4 * min(len(ka), len(kb))


def rows_from(trends, headlines):
    """[{title, source, url, at, count}] — 업계지 RSS 글과 네이버 큰 소식(묶음·많이 본)을 한 모양으로."""
    rows = [{"title": r["title"], "source": r["source"], "url": r["url"], "at": r.get("at") or "", "count": 0}
            for r in (trends or {}).get("feeds") or [] if not ft.NOISE_WORDS.search(r["title"])]
    for c in (headlines or {}).get("clusters") or []:
        rows.append({"title": c["title"], "source": c.get("press") or "네이버 묶음", "url": c.get("url") or "", "at": "",
                     "count": int(c.get("count") or 0), "section": c.get("section")})
    for g in (headlines or {}).get("popular") or []:
        rows.append({"title": g["title"], "source": "많이 본 " + "·".join(p.split()[0] for p in g.get("presses") or [])[:40],
                     "url": g.get("url") or "", "at": "", "count": 10 * len(g.get("presses") or [])})
    return rows


def cluster(rows):
    """같은 이야기끼리 묶는다(same_story — 흔한 말 빼고 2낱말·40% 이상 겹침)."""
    groups = []
    for r in rows:
        for g in groups:
            if any(same_story(r["title"], x["title"]) for x in g[:4]):
                g.append(r)
                break
        else:
            groups.append([r])
    return groups


def recent_titles(day, days=RECENT_DAYS):
    """최근 days 일 우리 호(H PICK·10가지)와 저녁 게시 주제 — 같은 이야기는 후보에서 뺀다."""
    out, d0 = [], datetime.fromisoformat(day)
    for i in range(1, days + 1):
        d = (d0 - timedelta(days=i)).date().isoformat()
        p = CONTENT_DIR / f"{d}.json"
        if p.exists():
            c = json.loads(p.read_text(encoding="utf-8"))
            out += [plain(str((c.get("big_issue") or {}).get("title") or ""))] + [plain(str(it.get("title") or "")) for it in c.get("items") or []]
        e = AUTOMATION / "evening" / f"{d}.json"
        if e.exists():
            out.append(str(json.loads(e.read_text(encoding="utf-8")).get("topic") or ""))
    return [t for t in out if t]


def score(group, now):
    from edith.content import PICK_ECON_WORDS
    lead = max(group, key=lambda r: (r["count"], len(r["title"])))
    titles = " ".join(r["title"] for r in group)
    tier, pts = max(_tier(r["title"]) for r in group[:4])
    sources = {r["source"] for r in group}
    big = max(r["count"] for r in group)
    s = pts + min(len(sources), 4) + (min(big // 20, 2) if pts >= 2.5 else min(big // 40, 1))
    if ft.SAVE_WORDS.search(titles):
        s += 1.5
    ats = [r["at"] for r in group if r["at"]]
    if ats and datetime.fromisoformat(max(ats)) >= now - timedelta(hours=18):
        s += 1
    if pts < 2.5 and PICK_ECON_WORDS.search(lead["title"]):
        s -= 2
    if FAR.search(lead["title"]) and not STRONG_MKT.search(lead["title"]):   # 마케팅 낱말 없이 먼 소식(반도체·재판·공연 순위 등)
        s -= 2.5
    return {"score": round(s, 1), "tier": tier, "title": lead["title"], "outlets": len(sources), "big": big,
            "save": bool(ft.SAVE_WORDS.search(titles)), "sources": sorted(sources)[:6],
            "urls": [r["url"] for r in group if r["url"]][:3], "titles": [r["title"] for r in group][:4]}


def rank(trends, headlines, day, now, top=TOP):
    """(상위 top, 전체 묶음 점수표, 최근 호와 겹쳐 뺀 수)."""
    recent = recent_titles(day)
    groups = cluster(rows_from(trends, headlines))
    scored, dropped = [], 0
    for g in groups:
        if any(same_story(r["title"], t) for r in g[:3] for t in recent):
            dropped += 1
            continue
        scored.append(score(g, now))
    scored.sort(key=lambda x: (-x["score"], -x["outlets"], x["title"]))
    return scored[:top], scored, dropped


def where_anjang(items, top, allrows):
    """안장 소식마다 '상위'(후보 20 안)·'목록'(수집은 됐는데 20 밖)·'없음'(수집 목록에도 없음)."""
    out = []
    for it in items:
        h = it["headline"]
        if any(near_story(h, t) for c in top for t in c["titles"] + [c["title"]]):
            out.append((h, "상위"))
        elif any(near_story(h, r["title"]) for r in allrows):
            out.append((h, "목록"))
        else:
            out.append((h, "없음"))
    return out


def _load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="오늘의 후보 상위 20(업계지·큰 소식 묶어 점수 순)")
    ap.add_argument("--date")
    ap.add_argument("--top", type=int, default=TOP)
    ap.add_argument("--save", action="store_true", help="automation/candidates/{날짜}.json 에 저장")
    ap.add_argument("--anjang", metavar="YYYY-MM-DD", help="그날 안장 10개가 우리 후보 어디에 있었나")
    a = ap.parse_args(argv)
    day = a.anjang or a.date or now_kst().date().isoformat()
    now = now_kst() if not (a.anjang or a.date) else datetime.fromisoformat(day + "T07:10:00+09:00")
    live = not (a.anjang or a.date)
    trends = ft.collect(36, now=now) if live else _load(AUTOMATION / "trends" / f"{day}.json")
    headlines = _load(AUTOMATION / "headlines" / f"{day}.json")
    if not trends and not headlines:
        print(f"✗ {day} 수집 기록이 없습니다(automation/trends·headlines/{day}.json) — 그날 제작이 없었거나 --save 를 빠뜨림")
        return 3
    top, allc, dropped = rank(trends, headlines, day, now, a.top)
    if a.anjang:
        import subprocess
        r = subprocess.run([sys.executable, str(AUTOMATION / "fetch_anjang.py"), "--date", day, "--json"], capture_output=True, text=True)
        posts = [p for p in json.loads(r.stdout or "[]") if p.get("date") == day] if r.returncode == 0 else []
        if not posts:
            print(f"… {day} 안장 글이 없습니다(주말·공휴일이면 정상)")
            return 3
        res = where_anjang(posts[0]["items"], top, rows_from(trends, headlines))
        n = {k: sum(1 for _, w in res if w == k) for k in ("상위", "목록", "없음")}
        print(f"■ {day} 안장 {len(res)}개 — 우리 후보 상위 {a.top} 안 {n['상위']} · 수집은 됐지만 {a.top} 밖 {n['목록']} · 수집 목록에도 없음 {n['없음']}")
        for h, w in res:
            print(f"  {'◎' if w == '상위' else '○' if w == '목록' else '×'} {h}  ({w})")
        print("  ◎ 상위인데 우리 호에 없으면 '고르기' · ○ 는 '순위'(점수 손볼 곳) · × 는 '수집'(매체·검색어 더할 곳)")
        return 0
    print(f"■ {day} 후보 상위 {len(top)} — 전체 {len(allc)}개 이야기(최근 {RECENT_DAYS}일 우리 호·저녁과 같은 {dropped}개 뺌)"
          + (f" · 수집 창고 {trends.get('from_pool', 0)}건 합침" if trends and trends.get("from_pool") else ""))
    for i, c in enumerate(top, 1):
        tags = f"{c['tier']}" + (" · 저장형" if c["save"] else "") + (f" · 네이버 {c['big']}건" if c["big"] >= 20 else "")
        print(f"{i:2d}. [{c['score']}] {c['title']}\n     {tags} · 매체 {c['outlets']}곳({', '.join(c['sources'][:4])})  {c['urls'][0] if c['urls'] else ''}")
    if a.save:
        p = AUTOMATION / "candidates" / f"{day}.json"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps({"date": day, "made_at": now.isoformat(timespec="minutes"), "top": top}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        print(f"→ {p.relative_to(AUTOMATION.parent)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
