"""content/YYYY-MM-DD.json 을 읽고 검증한 뒤, 빌드에 필요한 파생값(VOL·요일·번호 등)을 채운다.

형식 2(2026-09-26~): H PICK 심층 1 + 아이템 4 = 5가지 + 한 줄 뉴스(최대 5). 최상위 `items`(4개)로 알아본다.
형식 1(~2026-09-25): 빅이슈 1 + `sections` 아이템 9 = 10가지. 지난 호 재빌드·주간 특집을 위해 그대로 읽는다.
"""
import json
import re

from . import claims, voice
from .common import AUTOMATION, CONTENT_DIR, MANIFEST, PLAIN_FROM, ROOT, SENSE_FROM, card_height, cover_photo_problem, load_config, parse_date, plain, source_label, weekday_ko

POLLS_DIR = AUTOMATION / "polls"


class ContentError(ValueError):
    pass


# 카드 한 장에 들어가는 글자 수 상한(공백·마크업 제외). 넘치면 렌더러가 폰트를 줄이는데,
# 그 전에 여기서 먼저 막아 '글이 빽빽한 카드'를 원천적으로 줄인다. 기준은 VOL.092 카드 + 개선안(B) 실측.
NUMBER_UNIT_FROM = "2026-11-04"   # 카드 큰 숫자의 '억$' 꼴을 막는 날(지난 호는 기록)
TAKEAWAY_LINK_FROM = "2026-11-04"  # 카드 '그래서 나는?'이 카드에 없는 돈 이야기로 튀는 것을 막는 날
# 11/03 카드 ① '주식 판 돈 다음 날 입금' → '급한 돈이면 담보대출 금리부터 보세요' — 뉴스레터에선 '판 돈을 미리 당겨 쓰는
# 매도대금담보대출 금리를 낮춘다'는 설명이 있었는데 카드로 줄이며 빠져, 카드만 본 사람에겐 왜 금리를 보라는지 끊겼다(운영자 지적).
CARD_MONEY_TERMS = ("대출", "금리", "담보", "적금", "예금", "보험", "청약", "연금", "세금", "세액", "공제", "환율", "이자",
                    "수수료", "증거금", "신용", "한도", "DSR", "ETF", "배당", "포인트", "적립", "쿠폰", "환급", "지원금", "보조금")


def takeaway_link_problem(it):
    """카드 takeaway 가 돈 관련 말을 2개 넘게 꺼내는데 그중 하나도 그 카드 제목·본문·숫자에 없으면 그 말들을 돌려준다.
    (한 개만 새로 나오는 건 '분양 → 청약'처럼 자연스러운 이어짐이 많아 그냥 둔다 — 9/24~11/03 카드 207장 중 걸리는 건 11/03 ① 하나.)"""
    tk = str(it.get("takeaway") or "")
    ctx = " ".join(str(it.get(k) or "") for k in ("headline", "body", "number", "ask", "tag"))
    ctx += " " + " ".join(f"{m.get('value', '')} {m.get('label', '')}" for m in it.get("metrics") or [])
    if it.get("compare"):
        ctx += " " + json.dumps(it["compare"], ensure_ascii=False)
    terms = [t for t in CARD_MONEY_TERMS if t in tk]
    return terms if len(terms) >= 2 and not any(t in ctx for t in terms) else None


TAKEAWAY_TOPIC_FROM = "2026-11-06"  # 카드 '그래서 나는?'이 제목 소식과 상관없는 기관·생활 팁으로 튀는 것을 막는 날(지난 호는 기록)
# 11/05 카드 ② '민주당 압승에 다우 3.03% 급등' → '주유 전 오피넷 최저가를 비교해요' — 본문 끝 'WTI 8.3% 급락'에서 따온, 오늘 소식이
# 없어도 맞는 팁이라 제목 소식과 따로 놀았다(운영자 '소식과 그 결과로 적합한지 전체적으로 검토한 거 맞아?' — 11/03 ①에 이어 사흘에 두 번).
# takeaway 에 왼쪽 말이 나오면 오른쪽 말(또는 왼쪽 말 그 자체) 하나가 그 카드 제목(headline)에 있어야 한다. 이어지는 곳은 제목이라
# 본문은 보지 않는다(②의 'WTI 8.3% 급락'은 본문 끝 곁가지였다). 9/24~11/05 카드 217장 중 걸리는 건 11/05 ② 하나다.
# 비 소식의 '비'만 — '전국에 비'·'비가 와요'·'비 소식'은 되고 '지난해에 비해'·'비용'·'비트코인'은 안 된다(Codex 리뷰)
_RAIN = re.compile(r"(?<![가-힣])비(?:(?![가-힣])|(?=가|는|도|와|소식|예보|구름|바람|오|온|내))")
TAKEAWAY_TOPICS = (
    (("오피넷", "주유"), ("휘발유", "경유", "유가", "기름", "유류세", "등유", "LPG")),
    (("고용센터", "고용24", "워크넷", "국민취업지원", "실업급여"),
     ("실업", "구직", "취업", "고용", "일자리", "채용", "일할", "일하", "쉬었음", "퇴사", "해고", "근로")),
    (("홈택스", "손택스", "국세청", "연말정산"),
     ("세금", "세액", "소득세", "환급", "원천징수", "종합소득", "부가세", "부가가치세", "신고", "공제", "세율", "납세", "국세",
      "양도세", "종부세", "증여", "상속", "프리랜서")),
    (("위택스",), ("지방세", "재산세", "자동차세", "취득세", "주민세", "환급")),
    (("정부24", "주민센터", "행정복지센터"), ("정부", "민원", "증명서", "행정", "주민등록", "신분증", "여권", "전입", "지원금", "신청")),
    (("어카운트인포",), ("계좌", "유출", "휴면", "은행", "금융", "샜", "해킹", "명의", "대출")),
    (("청약홈",), ("청약", "분양", "아파트", "주택", "입주", "특공")),
    (("복지로",), ("복지", "지원금", "수당", "급여", "바우처", "양육", "출산", "육아", "기초")),
    (("내보험찾아줌", "숨은 보험금", "숨은 금융자산"), ("보험", "금융", "예금", "적금", "숨은", "휴면", "환급")),
    (("최저가",), ("가격", "요금", "할인", "인상", "인하", "물가", "휘발유", "경유", "유가", "기름", "최저")),
    (("우산", "우비"), (_RAIN, "비구름", "장마", "태풍", "호우", "날씨", "강수", "소나기", "폭우")),
    (("패딩", "옷차림", "보온", "핫팩", "내복"), ("추위", "한파", "기온", "영하", "날씨", "추워", "쌀쌀", "겨울")),
    (("마스크",), ("미세먼지", "황사", "감기", "독감", "코로나", "감염", "호흡기", "바이러스")),
    (("선크림", "자외선"), ("자외선", "폭염", "더위", "햇빛", "여름")),
)


def _headline_text(it):
    return re.sub(r"\s+", " ", str(it.get("headline") or "").replace("==", "")).strip()


def takeaway_topic_problem(it):
    """카드 takeaway 가 할 곳(오피넷·홈택스…)이나 늘 맞는 생활 팁(최저가·우산…)을 꺼내는데 그 카드 제목에 그 소식이 없으면
    → [(꺼낸 말, 제목에 있어야 할 말들)], 아니면 None (RUNBOOK 4단계 cards.issues — 이어지는 곳은 headline)."""
    tk = str(it.get("takeaway") or "")
    raw = str(it.get("headline") or "").replace("==", "")
    heads = (raw.replace("\n", " "), raw.replace("\n", ""))   # 두 줄 제목의 줄바꿈이 낱말 가운데에 와도 찾는다
    out = []
    for said, topic in TAKEAWAY_TOPICS:
        hit = next((w for w in said if w in tk), None)
        if hit and not any((w.search(h) if hasattr(w, "search") else w in h) for h in heads for w in said + topic):
            out.append((hit, topic))
    return out or None


def card_rule_problems(it, day, w="cards.issues[?]"):
    """날짜로 켜진 카드 글 규칙에 걸리는 줄 목록 — 큰 숫자 '억$'(11/04~)·카드에 없는 돈 말(11/04~)·제목에 없는 소식의 기관·생활 팁(11/06~).
    prepare 가 이 줄로 빌드를 막고, 예비 호(build_rewind)는 이 규칙에 걸리는 지난 카드를 고르지 않는다 — 지난 카드를 그대로 다시 실으면
    그날 날짜로 검사를 받아 예비 호 빌드까지 멈춘다."""
    day = str(day or "")[:10]
    out = []
    # 2026-11-03 카드 ③ '63억$' — 한글 단위 뒤 '$'는 어색하다(바이낸스 해킹액이 국내 거래소 숫자처럼도 읽혔다, RUNBOOK 4단계 cards.issues)
    if "number" in it and day >= NUMBER_UNIT_FROM and re.search(r"[만억조]\s*[$€¥]", str(it["number"])):
        out.append(f"{w}.number '{it['number']}' — 돈 단위는 '63억 달러'처럼 한글로 쓰세요(9자 안)")
    if day >= TAKEAWAY_LINK_FROM and (cut := takeaway_link_problem(it)):
        out.append(f"{w}.takeaway '{it['takeaway']}' — '{'·'.join(cut)}'이(가) 카드 제목·본문에 없어요. 카드만 본 사람도 "
                   "이어지게 그 카드 소식에서 바로 나오는 한 문장으로 쓰세요(RUNBOOK 4단계 cards.issues)")
    if day >= TAKEAWAY_TOPIC_FROM and (off := takeaway_topic_problem(it)):
        said = "·".join(f"'{s}'({'·'.join(t if isinstance(t, str) else '비' for t in topic[:4])} 소식)" for s, topic in off)
        out.append(f"{w}.takeaway '{it['takeaway']}' — {said}이(가) 카드 제목 '{_headline_text(it)}'과(와) 이어지지 않아요. "
                   "제목의 소식 때문에 오늘 달라지는 할 일로 바꾸세요 — 본문 곁가지에서 따온 할 일·오늘 소식이 없어도 맞는 "
                   "생활 팁은 쓰지 않아요(RUNBOOK 4단계 cards.issues)")
    return out


def read_through(d):
    """카드마다 '제목 → 그래서 나는?' 한 줄(①~⑤) — 빌드가 끝에 보여 주어 제작이 '그래서'로 이어지는지 다시 읽게 한다(2026-11-06~)."""
    if d.get("format") != 2 or d.get("rewind") or d.get("format3") or str(d.get("date", ""))[:10] < TAKEAWAY_TOPIC_FROM:
        return []   # 형식 3 은 '그래서 나는?' 대신 '왜 중요해?'(모든 소식)·'할 일'(있을 때만)
    marks = "①②③④⑤⑥⑦⑧⑨⑩"
    return [f"{marks[(int(it.get('no') or i) - 1) % 10]} {_headline_text(it)} → {it.get('takeaway') or ''}"
            for i, it in enumerate(d.get("card_issues") or [], 1)]

CARD_LIMITS = {
    "cover_title": 34,       # 표지 두 줄 제목 합계
    "number": 9,             # 이슈 카드의 큰 숫자 (예: 300억원, 8.9조원, 82%)
    "headline": 26,          # 이슈 카드 제목 (두 줄)
    "body": 80,              # 이슈 카드 본문 — 1~2문장 (키트 본문 9 권장은 1문장)
    "keyword": 5,            # 표지 대형 핵심어 (예: 8월, 새벽배송, 82%)
    "metric_value": 8,       # 보조 수치 상자 값 (예: 11.9%)
    "metric_label": 16,      # 보조 수치 상자 설명
    "takeaway": 60,          # 인사이트 상자
    "cta_headline": 34,      # 마무리 카드 질문
    "observation": 90,       # H의 한 줄 관찰 카드(뉴스레터와 같은 문장)
    "lead_point_title": 22,  # 뉴스레터 '오늘의 편지' 핵심 3개
    "lead_point_text": 40,
    "deep_headline": 26,     # 형식 2: H PICK 심층 카드 제목
    "deep_point": 40,        # 형식 2: 심층 카드 요점(2~3개)
    "poll_option": 14,       # 투표 선택지 A·B
    "poll_question": 34,     # 투표 질문(마무리 카드에 크게)
    "poll_comment": 70,      # 투표 결과에 붙이는 에디터 H 한마디
    "brief_title": 32,       # 형식 2: 짧게 읽는 소식 제목(한 문장)
    "brief_body": 170,       # 형식 2: 짧게 읽는 소식 본문(2~3문장, 숫자 1개 이상 — 2026-10-16~, 예전 한 줄 뉴스는 1~2문장 100자)
    "todo": 40,              # 오늘 챙길 것 한 줄(동사로 끝나는 할 일, 마감·날짜가 있으면 넣는다)
    "ask": 16,               # H PICK 02·03 장 말풍선 질문(선택, 2026-11-02~ — 질문 사슬 '얼마나 팔렸나?' → '왜 잘 팔리나?')
    # 02~05 이슈 장 새 배치(cards.CARDS_V3_FROM 2026-11-19~) — 숫자 설명·보내기 줄·숫자 그림
    "number_label": 22,      # 큰 숫자 바로 밑 설명 한 줄(무엇의 숫자인지 — '15~29세 비정규직 비율')
    "send_to": 16,           # '○○에게 보내 주세요'의 ○○에게(하루 한 장 — '코인원 쓰는 친구에게')
    "visual_caption": 30,    # 숫자 그림 밑 한 줄
    "visual_label": 9,       # 막대 그림의 막대 이름
    "visual_text": 7,        # 막대 그림의 막대 값 글자
    # 딥다이브 카드(cards.dive, config.instagram.dive_card_from~ 연재 날) — 머니그라피 딥다이브 문법(2026-11-01 운영자)
    "dive_by": 14,           # 표지 이름표('H가 숫자로 읽어 주는')
    "dive_label": 8,         # 질문 장 머리표(없으면 Q1·Q2… — 비유 장은 '비유로 보면')
    "dive_q": 20,            # 질문 장 제목(질문 하나, 두 줄 안)
    "dive_say": 64,          # H 의 해석 한두 줄(쉬운 말 — '2023년 말의 1/3 수준이에요')
    "dive_box_title": 14,    # 개념 상자 제목
    "dive_box_text": 56,     # 개념 상자 풀이
    "dive_stat_value": 9,    # 큰 숫자 장의 숫자
    "dive_stat_label": 22,   # 큰 숫자 장의 설명
    "dive_point": 40,        # 요점 장의 요점(2~3개)
    "dive_verdict": 64,      # H의 판정(뉴스레터 노트 마지막 문장과 같은 생각)
}
CARD_ISSUES = {1: 6, 2: 5}   # 형식별 카드 이슈 수(형식 2 는 5가지 모두 카드로)
ITEMS = {1: 9, 2: 4}         # 형식별 H PICK(빅이슈) 뒤 아이템 수
# 형식 2 짧게 읽는 소식(옛 '한 줄 뉴스'): 메인 5가지(깊게) + 짧게 5개 = 하루 10개 주제(2026-09-26 사용자 결정 '절충안').
# 2026-10-15 운영자: '왜 5개냐' — 짧은 5개가 한 문장(평균 70자)이라 독자에겐 5개로 보였다 → 2~3문장·숫자 1개로 키우고 늘 5개(BRIEFS_FROM~).
# 확인된 소식이 모자란 날(주말 등)은 3개까지 줄여도 된다 — 빌드는 막지 않고 알려만 준다(build_issue.py).
BRIEFS_MAX, BRIEFS_TARGET, BRIEFS_MIN_OK = 5, 5, 3
# 2026-11-22 운영자 '5번(H 말투)·6번(이번 주 일정) 진행' — 경쟁 비교(어피티 '일정'·순살 '다음 주까지 일정'). 월요일 호에만 쓴다(빌드가 막지는 않는다).
WEEK_FROM, WEEK_LINES, WEEK_TEXT = "2026-11-23", (2, 4), 30
_WEEK_DAY = re.compile(r"^\d{1,2}/\d{1,2}\([월화수목금토일]\)$")
# 정한 요일의 정규 호에 넣기로 한 칸(운영자 11/22 '1~4번 진행'·'6번 진행') — 칸: (요일 월=0, 첫 호, 이름, 꼴). 없어도 빌드는 되니
# 이번 주 일정은 11/23 한 번, 퀴즈는 11/27·12/04 두 번 뒤로 말없이 빠졌다(2026-12-29). check_today 가 넣을 칸을 알려 주고 build_issue 가 빠진 칸을 알린다.
WEEKDAY_BOXES = {"week_ahead": (0, WEEK_FROM, "이번 주 일정", f"날짜가 정해진 일 {WEEK_LINES[0]}~{WEEK_LINES[1]}줄"),
                 "quiz": (4, "2026-11-27", "이번 주 퀴즈", "이번 주 호에 실린 소식으로 5문제")}
TODO_FROM, TODO_MAX = "2026-10-16", 3   # 메일 맨 위 '오늘 챙길 것'(10/15 운영자 선택) — content.todo, 없으면 결론 문장 앞 3개
BRIEFS_FROM = "2026-10-16"   # 이 날부터 짧은 소식은 2~3문장·숫자 1개 이상, 평일엔 늘 5개(style.brief_check 가 알린다)
BRIEF_BODY_OLD = 100         # BRIEFS_FROM 전 호(한 줄 뉴스 1~2문장)의 본문 한도 — 지난 호는 그때 기준으로 검증한다(Codex 리뷰)
# 2026-10-15 회고: 짧은 소식이 경고 뒤에도 4개로 나갔고(10/8·10/15), 메인 항목이 H PICK 과 같은 소식이었다(10/15 청년미래보금자리론 —
# 같은 원 기사 2건). 이 날부터 둘 다 빌드를 막는다 — 채우거나, 정말 확인된 소식이 없으면 briefs_short_reason 에 사유 한 줄.
STRICT_FROM = "2026-10-17"
# 2026-11-21~ H PICK 에 원문이 없으면 짧은 소식처럼 빌드가 막고 이유 한 줄(pick_primary_reason)을 받는다 — 경고만으로는 11/17~11/19 사흘 내리 ×였다
# (learnings 개선 요청 11/04·11/19 '이제 ② 할 때'). 원문 판정은 style.primary_check(정부·기관·거래소 주소 + 회사 뉴스룸·IR·보도자료).
PICK_REASON_FROM = "2026-11-21"
# 2026-11-22~ 메인 5가지(H PICK + 아이템 4)는 서로 다른 출처 2곳 이상이어야 빌드가 된다(원칙 — 숫자·고유명사는 두 곳에서 확인).
# 11/20 카드 ⑤ '수능 AI'(지디넷코리아 자체 실험, 출처 1곳)가 빌드를 통과해 07:45 웹툰 검수에서야 빠졌다(11/20 회고 개선 요청).
# 기사 주소가 거의 모두 n.news.naver.com 이라 주소가 아니라 출처 이름(매체)으로 센다. 짧은 소식(briefs)은 지금처럼 한 곳도 된다.
MAIN_SOURCES_FROM, MAIN_SOURCES_MIN = "2026-11-22", 2


_TRACKING = {"fbclid", "gclid", "ref", "from", "sns", "cmp"}   # 이름이 똑같을 때만 — 'ref_id'·'fromArticle'은 기사 번호일 수 있다(Codex 리뷰)


def _urls(story):
    """출처 URL 모음 — 추적용 쿼리(utm_·fbclid 등)·'#'·끝 '/'만 떼어 같은 기사를 같게 본다.
    'articleView.html?idxno=…'·'/view/?no=…'처럼 쿼리가 기사 번호인 곳이 있어 쿼리 전체는 지우지 않는다(Codex 리뷰)."""
    from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
    out = set()
    for s in story.get("sources") or []:
        u = ((s.get("url") if isinstance(s, dict) else s) or "").strip()
        if not u:
            continue
        p = urlsplit(u)
        q = urlencode(sorted((k, v) for k, v in parse_qsl(p.query, keep_blank_values=True) if not (k.lower().startswith("utm_") or k.lower() in _TRACKING)))
        host = p.netloc.lower().removeprefix("www.")   # http/https·www 유무는 같은 기사(Codex 리뷰)
        out.add(urlunsplit(("", host, p.path.rstrip("/"), q, "")))
    return out


def _outlets(story):
    """출처 매체 이름 모음 — 공백만 정리해 같은 이름은 한 곳으로 센다(이름이 없으면 주소의 호스트)."""
    from urllib.parse import urlsplit
    out = set()
    for s in story.get("sources") or []:
        name = re.sub(r"\s+", " ", str((s.get("name") if isinstance(s, dict) else "") or "")).strip()
        if not name:
            url = (s.get("url") if isinstance(s, dict) else s) or ""
            name = urlsplit(str(url).strip()).netloc.lower().removeprefix("www.")
        if name:
            out.add(name)
    return out


def _strict_checks(data, items, briefs, date_str, where, f3=False):
    """STRICT_FROM 부터 형식 2 정규 호: 짧은 소식 개수(평일 5·주말·공휴일 3)와 H PICK 중복을 빌드 전에 막는다.
    형식 3(12/02~)은 짧은 소식이 없고, 출처 2곳 검사가 10개 모두로 넓어진다."""
    from .style import _rest_day
    need = 0 if f3 else BRIEFS_MIN_OK if _rest_day(date_str) else BRIEFS_TARGET
    raw = data.get("briefs_short_reason")
    reason = raw.strip() if isinstance(raw, str) else ""
    if raw is not None and (not reason or "\n" in reason):   # 막는 점검을 푸는 칸이라 한 줄 문장만 받는다(Codex 리뷰)
        raise ContentError(f"{where}: briefs_short_reason 은 사유 한 줄(문장)이어야 합니다 — 지금 {raw!r}")
    if len(briefs) < need and not reason:
        raise ContentError(f"{where}: 짧게 읽는 소식이 {len(briefs)}개 — {'주말·공휴일' if need == BRIEFS_MIN_OK else '평일'}엔 {need}개 이상"
                           "(원칙 1, 2026-10-15 운영자). 안장출근길 남은 헤드라인·RUNBOOK 1-2 보강 소스에서 더 채우고, "
                           "정말 확인된 소식이 없으면 briefs_short_reason 에 사유 한 줄을 적으세요")
    if date_str >= PICK_REASON_FROM:
        from .style import primary_check
        raw = data.get("pick_primary_reason")
        if raw is not None and (not isinstance(raw, str) or not raw.strip() or "\n" in raw.strip()):
            raise ContentError(f"{where}: pick_primary_reason 은 사유 한 줄(문장)이어야 합니다 — 지금 {raw!r}")
        if primary_check(data):
            raise ContentError(f"{where}: H PICK 출처에 원문이 없어요(최근 7호 1/7, 목표 5/7 — 11/19 회고). 정부·기관 보도자료(`fetch_releases.py --grep`)나 "
                               "회사 뉴스룸·IR·보도자료를 직접 읽어 출처 1건으로 넣으세요(이름에 '보도자료'·'뉴스룸'·'IR'). "
                               "정말 원문이 없는 이야기면 pick_primary_reason 에 찾아본 곳 한 줄을 적으세요")
    if date_str >= MAIN_SOURCES_FROM:
        for label, story in [("H PICK", data.get("big_issue") or {})] + [(f"메인 「{str(it.get('title', ''))[:24]}」", it) for it in items]:
            got = _outlets(story)
            if len(got) < MAIN_SOURCES_MIN:
                raise ContentError(f"{where}: {label} — 출처가 {len(got)}곳({'·'.join(sorted(got)) or '없음'})이에요. {'10가지 모두' if f3 else '메인 5가지는'} 서로 다른 매체·기관 "
                                   f"{MAIN_SOURCES_MIN}곳 이상에서 확인한 소식만 씁니다(11/20 '수능 AI' 한 곳뿐). "
                                   "`read_article.py --search` 로 다른 매체 기사를 찾아 더하고, 없으면 짧은 소식으로 내리거나 다른 주제로 바꾸세요")
    big = _urls(data.get("big_issue") or {})
    for it in items:
        mine = _urls(it)
        same = mine & big
        if big and mine and (len(same) >= 2 or mine <= big):
            raise ContentError(f"{where}: 메인 「{str(it.get('title', ''))[:24]}」 — H PICK 과 같은 원 기사 {len(same)}건을 써요. "
                               "같은 소식을 두 번 싣지 말고 다른 주제로 바꾸세요(10/15 청년미래보금자리론)")


def _need(obj, key, where):
    if key not in obj or obj[key] in (None, "", []):
        raise ContentError(f"{where}: '{key}' 필드가 비어 있습니다")
    return obj[key]


def _check_sources(sources, where):
    if not sources:
        raise ContentError(f"{where}: sources 가 비어 있습니다 — 사실마다 원문 링크가 필요합니다")
    for s in sources:
        _need(s, "name", where)
        url = _need(s, "url", where)
        if not re.match(r"^https?://", url):
            raise ContentError(f"{where}: 출처 URL 형식이 이상합니다 ({url})")


def _len_check(text, limit, where, problems):
    n = len(plain(text))
    if n > limit:
        problems.append(f"{where}: {n}자 → {limit}자 이하로 줄여주세요")


def _card_issues(data, where):
    """cards.issues → 카드용 이슈 목록. no 로 뉴스레터 이슈(1=빅이슈/H PICK, 2~)를 가리키고,
    tag·출처는 그 이슈에서 가져온다(카드에 따로 쓰면 그 값을 쓴다).
    형식 1: 10개 중 6개를 고른다. 형식 2: 5가지 모두(1~5)를 카드로 만들고, 1번이 H PICK(검정 반전)이다."""
    cards = data.get("cards") or {}
    issues = cards.get("issues") or []
    fmt, total = data["format"], len(data["all_items"])
    want = CARD_ISSUES[fmt]
    if len(issues) != want:
        hint = "뉴스레터 10개 중 카드로 만들 6개를 고르세요" if fmt == 1 else "5가지(no 1~5)를 한 장씩 모두 쓰세요"
        raise ContentError(f"{where}: cards.issues 는 정확히 {want}개여야 합니다(지금 {len(issues)}개) — {hint}")
    if fmt == 2:
        if sorted(int(ci.get("no", 0)) for ci in issues) != list(range(1, 6)):
            raise ContentError(f"{where}: cards.issues 의 no 는 1~5 가 한 번씩이어야 합니다(형식 2 는 5가지 모두 카드)")
        issues = sorted(issues, key=lambda ci: int(ci["no"]))
        for ci in issues:
            ci["accent"] = int(ci["no"]) == 1   # H PICK = 1번, 하루 한 장
    by_no = {int(it["no"]): it for it in data["all_items"]}
    seen, out = set(), []
    for i, ci in enumerate(issues, 1):
        w = f"{where} cards.issues[{i}]"
        no = int(_need(ci, "no", w))
        if no not in by_no:
            raise ContentError(f"{w}: no={no} 인 뉴스레터 이슈가 없습니다(1~{total})")
        if no in seen:
            raise ContentError(f"{w}: no={no} 이슈가 두 번 들어갔습니다")
        seen.add(no)
        for key in ("headline", "body") if data.get("format3") else ("headline", "body", "takeaway"):
            _need(ci, key, w)
        if data.get("format3") and ci.get("send_to"):
            raise ContentError(f"{w}: send_to('○○에게 보내 주세요')는 형식 3(2026-12-02~)부터 쓰지 않습니다 — 10/20 E6 판정(권유 한 줄 효과 0)")
        pts = ci.get("points")
        if data.get("format3") and pts is not None and (not isinstance(pts, list) or not CARD_POINTS[0] <= len(pts) <= CARD_POINTS[1]
                                                        or any(not isinstance(p, str) or not 1 <= len(plain(p).strip()) <= CARD_POINT_MAX for p in pts)):
            raise ContentError(f"{w}: points(카드 요점)는 {CARD_POINTS[0]}~{CARD_POINTS[1]}줄, 줄마다 {CARD_POINT_MAX}자 이하")
        if data.get("format3") and ci.get("insight") is not None and not 1 <= len(plain(str(ci["insight"])).strip()) <= CARD_INSIGHT_MAX:
            raise ContentError(f"{w}: insight(카드 '왜 중요해?' 한 줄)는 1~{CARD_INSIGHT_MAX}자 — 비우면 그 소식 insight 를 씁니다")
        if ci.get("ask") is not None:
            _ask(ci["ask"], f"{w}.ask")
        cmp = ci.get("compare")
        if cmp:
            for side in ("from", "to"):
                if not (cmp.get(side) or {}).get("value") or not cmp[side].get("label"):
                    raise ContentError(f"{w}: compare.{side} 에 value·label 이 모두 필요합니다")
                if cmp[side].get("tag") is not None and not 1 <= len(str(cmp[side]["tag"]).strip()) <= 6:
                    raise ContentError(f"{w}: compare.{side}.tag(상자 머리 — 예상·실제·작년·올해)는 1~6자")
        else:
            _need(ci, "number", w)
        metrics = ci.get("metrics") or []
        if len(metrics) > 3:
            raise ContentError(f"{w}: metrics 는 3개 이하로 쓰세요(큰 숫자와 같은 값을 빼고 최대 2개가 상자로 나갑니다)")
        for m in metrics:
            if not m.get("value") or not m.get("label"):
                raise ContentError(f"{w}: metrics 의 각 항목에 value·label 이 모두 필요합니다")
        # 02~05 이슈 장 새 칸(2026-11-19~, 모두 선택) — 숫자 설명·숫자 그림·보내기 줄
        extra = [k for k in ("number_label", "visual", "send_to") if ci.get(k) not in (None, "")]
        from .cards import CARDS_V4_FROM
        if ci.get("accent") and str(data.get("date") or "")[:10] >= CARDS_V4_FROM:
            extra = [k for k in extra if k != "number_label"]   # v4 H PICK 장엔 숫자 설명 자리가 있다 — 11/30 호~ 매일(cards.PICK_LABEL_FROM)
        if extra and ci.get("accent"):
            raise ContentError(f"{w}: {'·'.join(extra)} 는 02~05 이슈 장에만 씁니다(H PICK 검정 카드에는 자리가 없어요)")
        if ci.get("number_label") and cmp:
            raise ContentError(f"{w}: compare 카드에는 number_label 을 쓰지 않습니다(상자에 설명이 이미 있어요)")
        if ci.get("visual") is not None:
            if cmp or metrics:
                raise ContentError(f"{w}: visual(숫자 그림)은 compare·metrics 와 같이 쓰지 않습니다(한 장에 그림 하나)")
            _visual(ci["visual"], f"{w}.visual")
        if ci.get("send_to") and not re.search(r"(에게|께)$", str(ci["send_to"]).strip()):
            raise ContentError(f"{w}: send_to 는 '○○에게'·'○○께'로 끝나야 합니다(뒤에 '보내 주세요'가 붙어요 — 예: '코인원 쓰는 친구에게')")
        src = by_no[no]
        out.append({**ci, "no": no, "tag": ci.get("tag") or src["tag"],
                    "source": ci.get("source") or source_label(src["sources"])})
    if sum(1 for it in out if it.get("accent")) > 1:
        raise ContentError(f"{where}: accent(H PICK)는 한 장에만 쓰세요")
    if sum(1 for it in out if it.get("send_to")) > 1:
        raise ContentError(f"{where}: send_to(보내 주세요)는 하루 한 장에만 — 가장 보낼 만한 소식 하나를 고르세요(행동 요청은 장마다 넣지 않는다)")
    return out


CHART_POINTS, CHART_TITLE, CHART_LABEL, CHART_TEXT = (3, 6), 22, 6, 7


def _visual(v, where):
    """02~05 이슈 장의 숫자 그림(선택, 2026-11-19~) — 숫자가 아래 세 모양에 맞는 날만 쓴다. 맞지 않으면 쓰지 않는다(억지 그림은 같은 숫자를 두 번 말할 뿐).
    calendar {month 'YYYY-MM', days [1~3개], caption} · dots {value 1~99, caption} · bars {rows 2~3개 [{label, value, text}], caption, highlight?}.
    그림 속 숫자도 숫자 원칙 그대로(서로 다른 출처 2곳) — check_sources 가 caption·rows 글자를 같이 본다."""
    import calendar as _cal
    if not isinstance(v, dict) or v.get("type") not in ("calendar", "dots", "bars"):
        raise ContentError(f"{where}: type 은 calendar(날짜)·dots(100 중 N)·bars(막대 2~3개) 중 하나")
    cap = str(v.get("caption") or "").strip()
    if not 1 <= len(plain(cap)) <= CARD_LIMITS["visual_caption"]:
        raise ContentError(f"{where}: caption 은 1~{CARD_LIMITS['visual_caption']}자(그림이 뜻하는 것 한 줄)")
    kind = v["type"]
    if kind == "calendar":
        m = re.fullmatch(r"(\d{4})-(\d{2})", str(v.get("month") or ""))
        if not m or not 1 <= int(m.group(2)) <= 12:
            raise ContentError(f"{where}: month 는 'YYYY-MM'")
        last = _cal.monthrange(int(m.group(1)), int(m.group(2)))[1]
        days = v.get("days")
        if (not isinstance(days, list) or not 1 <= len(days) <= 3
                or any(isinstance(x, bool) or not isinstance(x, int) or not 1 <= x <= last for x in days)):
            raise ContentError(f"{where}: days 는 그 달의 날짜 1~3개(숫자 목록, 1~{last})")
    elif kind == "dots":
        n = v.get("value")
        if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 99:
            raise ContentError(f"{where}: value 는 1~99 의 정수(100 중 몇 — 46.0% 는 46)")
    else:
        rows = v.get("rows")
        if not isinstance(rows, list) or not 2 <= len(rows) <= 3:
            raise ContentError(f"{where}: rows 는 2~3개({{label, value, text}})")
        for i, r in enumerate(rows, 1):
            val = r.get("value") if isinstance(r, dict) else None
            if isinstance(val, bool) or not isinstance(val, (int, float)) or val < 0:
                raise ContentError(f"{where}.rows[{i}]: value 는 0 이상의 숫자(막대 길이)")
            if not 1 <= len(str(r.get("label") or "").strip()) <= CARD_LIMITS["visual_label"]:
                raise ContentError(f"{where}.rows[{i}]: label 은 1~{CARD_LIMITS['visual_label']}자")
            if not 1 <= len(str(r.get("text") or "").strip()) <= CARD_LIMITS["visual_text"]:
                raise ContentError(f"{where}.rows[{i}]: text(막대 옆 숫자)는 1~{CARD_LIMITS['visual_text']}자")
        if not any(float(r["value"]) > 0 for r in rows):
            raise ContentError(f"{where}: 막대 값이 모두 0 입니다")
        hi = v.get("highlight")
        if hi is not None and (isinstance(hi, bool) or not isinstance(hi, int) or not 0 <= hi < len(rows)):
            raise ContentError(f"{where}: highlight 는 0~{len(rows) - 1} 사이의 줄 번호")


def _chart(ch, where):
    """H PICK 심층 카드의 막대 차트(선택, config.instagram.chart_card_from~ — 2026-10-31 경쟁 비교 '자기만의 재료').
    같은 잣대의 확인된 숫자 3~6개(숫자 원칙 그대로 — 서로 다른 출처 2곳), 출처는 그림 안에. 값은 막대 길이라 0 이상."""
    if not isinstance(ch, dict):
        raise ContentError(f"{where}: 차트는 객체여야 합니다")
    pts = ch.get("points")
    if not isinstance(pts, list) or not CHART_POINTS[0] <= len(pts) <= CHART_POINTS[1]:
        raise ContentError(f"{where}: points 는 {CHART_POINTS[0]}~{CHART_POINTS[1]}개({{label, value}})여야 합니다")
    for i, pt in enumerate(pts, 1):
        v = pt.get("value") if isinstance(pt, dict) else None
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
            raise ContentError(f"{where}.points[{i}]: value 는 0 이상의 숫자여야 합니다(막대 길이 — 감소는 '낙폭'처럼 크기로)")
        if not 1 <= len(str(pt.get("label") or "").strip()) <= CHART_LABEL:
            raise ContentError(f"{where}.points[{i}]: label 은 1~{CHART_LABEL}자")
        if pt.get("text") is not None and not 1 <= len(str(pt["text"])) <= CHART_TEXT:
            raise ContentError(f"{where}.points[{i}]: text(막대 위 숫자)는 1~{CHART_TEXT}자")
    if not 1 <= len(plain(str(ch.get("title") or ""))) <= CHART_TITLE:
        raise ContentError(f"{where}: title 은 1~{CHART_TITLE}자(주장 하나)")
    if not str(ch.get("source") or "").strip():
        raise ContentError(f"{where}: source(자료 출처)가 필요합니다")
    hi = ch.get("highlight")
    if hi is not None and (isinstance(hi, bool) or not isinstance(hi, int) or not 0 <= hi < len(pts)):
        raise ContentError(f"{where}: highlight 는 0~{len(pts) - 1} 사이의 칸 번호입니다")


def _ask(text, where):
    """질문 사슬 말풍선(선택, 2026-11-02~) — H PICK 02 장(cards.issues 1번)·03 장(cards.deep) 말풍선을 질문으로. 한 줄, 물음표로 끝난다."""
    t = plain(str(text or "")).strip()
    if not t or "\n" in str(text) or not t.endswith("?"):
        raise ContentError(f"{where}: ask 는 물음표로 끝나는 한 줄 질문이어야 합니다(예 '왜 잘 팔릴까?')")


# 딥다이브 카드(cards.dive) — 2026-11-01 운영자 '딥다이브 카드 지금 바로 만들어줘'. 머니그라피 인스타 딥다이브 캐러셀 문법
# (reviews/2026-11-01-moneygraphy.md '인스타 화면' A): 질문 장 3~5개(장마다 그림 하나 + H 의 해석 + 출처) + H의 판정.
# 표지·H PICK·판정·5가지 한눈에·마무리 5장을 더해 10장(인스타 캐러셀 API 한도) 안.
DIVE_STEPS = (3, 5)
DIVE_VISUALS = ("table", "line", "chart", "stat", "points")
DIVE_POSES = ("hello", "point", "newspaper", "surprised", "thinking", "celebrate", "checklist", "calendar", "coffee")
TABLE_COLS, TABLE_ROWS, TABLE_HEAD, TABLE_CELL = (2, 4), (2, 4), 8, 10   # 4줄 × 4칸 + 개념 상자 + 해석이 4:5 한 장에 드는 한도(자동 점검이 렌더링으로 본다)
LINE_POINTS, LINE_LABEL, LINE_TEXT, LINE_UNIT = (2, 7), 6, 9, 4   # 점 2개면 '그때 → 지금' 두 값(사이는 점선 — 재지 않은 구간)


def _table(tb, where):
    """표 하나 — head(열 이름 2~4개, 첫 열은 빈 칸도 된다) + rows(2~4줄, 줄마다 열 수 같게). 칸은 짧게(숫자·기간). highlight = 강조할 줄 번호(선택)."""
    if not isinstance(tb, dict):
        raise ContentError(f"{where}: 표는 객체여야 합니다")
    head, rows = tb.get("head"), tb.get("rows")
    if not isinstance(head, list) or not TABLE_COLS[0] <= len(head) <= TABLE_COLS[1]:
        raise ContentError(f"{where}: head 는 열 이름 {TABLE_COLS[0]}~{TABLE_COLS[1]}개 목록이어야 합니다")
    for j, h in enumerate(head, 1):
        if not isinstance(h, str) or len(plain(h)) > TABLE_HEAD:
            raise ContentError(f"{where}.head[{j}]: 열 이름은 {TABLE_HEAD}자 이하 글자(첫 열은 빈 칸 \"\" 도 된다)")
    if not isinstance(rows, list) or not TABLE_ROWS[0] <= len(rows) <= TABLE_ROWS[1]:
        raise ContentError(f"{where}: rows 는 {TABLE_ROWS[0]}~{TABLE_ROWS[1]}줄이어야 합니다")
    for i, row in enumerate(rows, 1):
        if not isinstance(row, list) or len(row) != len(head):
            raise ContentError(f"{where}.rows[{i}]: 칸 수가 head({len(head)}개)와 같아야 합니다")
        for j, cell in enumerate(row, 1):
            if isinstance(cell, bool) or not isinstance(cell, (str, int, float)) or not 1 <= len(plain(str(cell))) <= TABLE_CELL:
                raise ContentError(f"{where}.rows[{i}][{j}]: 칸은 1~{TABLE_CELL}자(숫자·기간을 짧게 — 예 2만137대)")
    hi = tb.get("highlight")
    if hi is not None and (isinstance(hi, bool) or not isinstance(hi, int) or not 0 <= hi < len(rows)):
        raise ContentError(f"{where}: highlight 는 0~{len(rows) - 1} 사이의 줄 번호입니다")


def _line(ln, where):
    """선 그래프 — 같은 잣대의 확인된 숫자 2~7개(시간 순서). 꼭대기·마지막 값에 이름표가 자동으로 붙는다(머니그라피 '136,000원 → 39,400원').
    두 점이면 사이를 점선으로 그린다 — 그 사이 값은 재지 않았으니 지어내지 않는다."""
    if not isinstance(ln, dict):
        raise ContentError(f"{where}: 선 그래프는 객체여야 합니다")
    pts = ln.get("points")
    if not isinstance(pts, list) or not LINE_POINTS[0] <= len(pts) <= LINE_POINTS[1]:
        raise ContentError(f"{where}: points 는 {LINE_POINTS[0]}~{LINE_POINTS[1]}개({{label, value}}, 시간 순서)여야 합니다")
    for i, pt in enumerate(pts, 1):
        v = pt.get("value") if isinstance(pt, dict) else None
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise ContentError(f"{where}.points[{i}]: value 는 숫자여야 합니다")
        if not 1 <= len(str(pt.get("label") or "").strip()) <= LINE_LABEL:
            raise ContentError(f"{where}.points[{i}]: label 은 1~{LINE_LABEL}자(예 2023·3분기·9월)")
        if pt.get("text") is not None and not 1 <= len(str(pt["text"])) <= LINE_TEXT:
            raise ContentError(f"{where}.points[{i}]: text(이름표 숫자)는 1~{LINE_TEXT}자")
    if ln.get("unit") is not None and len(str(ln["unit"])) > LINE_UNIT:
        raise ContentError(f"{where}: unit 은 {LINE_UNIT}자 이하")
    if ln.get("title") is not None and not 1 <= len(plain(str(ln["title"]))) <= CHART_TITLE:
        raise ContentError(f"{where}: title 은 1~{CHART_TITLE}자")


def _dive(data, where):
    """딥다이브 카드 원고 검사 — 형식 2 정규 연재 날에만, 질문 장 3~5개(장마다 그림 하나·해석·출처) + H의 판정."""
    dv = (data.get("cards") or {}).get("dive")
    if dv is None:
        return
    w = f"{where} cards.dive"
    if data["format"] != 2 or data.get("rewind"):
        raise ContentError(f"{w}: 딥다이브 카드는 형식 2 정규 호에서만 씁니다")
    if not data.get("series"):
        raise ContentError(f"{w}: 딥다이브 카드는 연재 날(series — 수요일 「H의 장부」)에만 씁니다. "
                           "다른 날에 쓰면 E4(연재 편 vs 그 밖의 호) 비교가 섞인다 — E10(단일 주제 캐러셀) 전까지")
    if not isinstance(dv, dict):
        raise ContentError(f"{w}: {{\"steps\": [...], \"verdict\": {{...}}}} 꼴이어야 합니다")
    steps = dv.get("steps")
    if not isinstance(steps, list) or not DIVE_STEPS[0] <= len(steps) <= DIVE_STEPS[1]:
        raise ContentError(f"{w}: steps(질문 장)는 {DIVE_STEPS[0]}~{DIVE_STEPS[1]}개 — 표지·H PICK·판정·5가지 한눈에·마무리를 더해 10장 안")
    for i, st in enumerate(steps, 1):
        sw = f"{w}.steps[{i}]"
        if not isinstance(st, dict):
            raise ContentError(f"{sw}: 객체여야 합니다")
        _need(st, "q", sw)
        _need(st, "say", sw)
        kinds = [k for k in DIVE_VISUALS if st.get(k) not in (None, "", [], {})]
        if len(kinds) != 1:
            raise ContentError(f"{sw}: 그림은 하나만 — {'·'.join(DIVE_VISUALS)} 중 하나(지금 {'·'.join(kinds) or '없음'})")
        kind = kinds[0]
        if kind == "table":
            _table(st["table"], f"{sw}.table")
        elif kind == "line":
            _line(st["line"], f"{sw}.line")
        elif kind == "chart":
            if isinstance(st["chart"], dict) and not st["chart"].get("source"):
                st["chart"]["source"] = st.get("source")   # 막대 차트 출처 = 장 출처(두 번 쓰지 않게)
            _chart(st["chart"], f"{sw}.chart")
        elif kind == "stat":
            if not isinstance(st["stat"], dict) or not st["stat"].get("value") or not st["stat"].get("label"):
                raise ContentError(f"{sw}.stat: value·label 이 모두 필요합니다")
        elif (not isinstance(st["points"], list) or not 2 <= len(st["points"]) <= 3
              or not all(isinstance(x, str) and x.strip() for x in st["points"])):
            raise ContentError(f"{sw}.points: 요점은 2~3개 문장 목록이어야 합니다")
        if not str(st.get("source") or "").strip():
            raise ContentError(f"{sw}: source(자료 출처)가 필요합니다 — 숫자는 서로 다른 출처 2곳에서 확인한 것만(원칙 2)")
        box = st.get("box")
        if box is not None and (not isinstance(box, dict) or not box.get("title") or not box.get("text")):
            raise ContentError(f"{sw}.box: 개념 상자는 title·text 가 모두 필요합니다")
        if st.get("pose") is not None and st["pose"] not in DIVE_POSES:
            raise ContentError(f"{sw}: pose 는 {'·'.join(DIVE_POSES)} 중 하나")
    verdict = dv.get("verdict")
    if not isinstance(verdict, dict) or not str(verdict.get("text") or "").strip():
        raise ContentError(f"{w}: verdict.text(H의 판정 한 줄)가 필요합니다")
    if verdict.get("pose") is not None and verdict["pose"] not in DIVE_POSES:
        raise ContentError(f"{w}.verdict: pose 는 {'·'.join(DIVE_POSES)} 중 하나")
    if dv.get("by") is not None and not str(dv["by"]).strip():
        raise ContentError(f"{w}: by(표지 이름표)를 비우려면 필드를 빼세요(기본 'H가 숫자로 읽어 주는')")


def _poll(data, where):
    """투표(형식 2, 주 첫 호) 와 투표 결과(주 마지막 호) 검증. 결과 숫자는 사람이 적지 않고
    automation/polls/{id}.json(tally_poll.py 가 메일·인스타 댓글로 집계)에서 읽는다."""
    poll = data.get("poll")
    paused = (load_config().get("poll") or {}).get("paused_from")
    if poll and paused and str(data.get("date", "")) >= paused:
        raise ContentError(f"{where}: 독자 투표는 {paused} 부터 쉽니다(세 번 모두 참여 0명) — poll 을 빼고 question(일반 질문)을 넣으세요")
    if poll:
        if data["format"] != 2:
            raise ContentError(f"{where}: poll 은 형식 2(5가지) 호에서만 씁니다")
        _need(poll, "question", f"{where} poll")
        opts = _need(poll, "options", f"{where} poll")
        if len(opts) != 2 or any(not str(o).strip() for o in opts):
            raise ContentError(f"{where} poll: options 는 정확히 2개(A·B)여야 합니다")
        poll["id"] = data["date"]
    res = data.get("poll_result")
    if res:
        pid = _need(res, "id", f"{where} poll_result")
        path = POLLS_DIR / f"{pid}.json"
        if not path.exists():
            raise ContentError(f"{where} poll_result: {path.relative_to(ROOT)} 집계 파일이 없습니다 — "
                               "check_today.py 의 poll_result 가 있을 때만 결과를 싣습니다")
        tally = json.loads(path.read_text(encoding="utf-8"))
        total = sum(tally["votes"].values())
        res["tally"] = {**tally, "total": total,
                        "pct": {k: round(v * 100 / total) if total else 0 for k, v in tally["votes"].items()}}


def next_vol(date_str):
    """manifest 기준 다음 VOL. 같은 날짜가 이미 있으면 그 VOL 을 그대로 쓴다(재빌드)."""
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    for issue in manifest["issues"]:
        if issue["date"] == date_str:
            return issue["vol"]
    last = max(int(i["vol"]) for i in manifest["issues"])
    return f"{last + 1:03d}"


def series_no(name, date_str):
    """연재(content.series.name) 회차 — 이 날짜 전에 같은 이름으로 나간 호 수 + 1."""
    n = 0
    for p in sorted(CONTENT_DIR.glob("*.json")):
        if p.stem >= date_str or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem):
            continue
        try:
            s = json.loads(p.read_text(encoding="utf-8")).get("series") or {}
        except ValueError:
            continue
        n += isinstance(s, dict) and s.get("name") == name
    return n + 1


def _series(data, where):
    """연재 표시(2026-10-21~ 수요일 'H의 장부'): series = {"name": …}. 회차(no)는 비우면 자동. 표지·H PICK 카드·뉴스레터·캡션에 붙는다."""
    s = data.get("series")
    if not s:
        return
    if not isinstance(s, dict) or not s.get("name"):
        raise ContentError(f"{where}: series 는 {{\"name\": \"연재 이름\"}} 꼴이어야 합니다")
    s.setdefault("no", series_no(s["name"], data["date"]))
    s["label"] = f"{s['name']} #{s['no']}"


def _previous_cover(date_str):
    """이 날짜 바로 전 정규 호(예비 호 빼고)의 사진 표지 H 자세 — (날짜, 자세). 사진 표지가 아니었으면 None(COVER_POSE_ROTATE_FROM)."""
    from .cards import COVER_H_FROM, cover_h_pose
    for p in sorted(CONTENT_DIR.glob("*.json"), reverse=True):
        if p.stem >= date_str or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", p.stem):
            continue
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if d.get("rewind"):
            continue
        cov = (d.get("cards") or {}).get("cover") or {}
        if not cov.get("photo") or p.stem < COVER_H_FROM:
            return None
        return p.stem, cover_h_pose(cov, p.stem, d.get("hero_title", ""))
    return None


def load(date_str):
    path = CONTENT_DIR / f"{date_str}.json"
    if not path.exists():
        raise ContentError(f"{path} 가 없습니다")
    data = json.loads(path.read_text(encoding="utf-8"))
    return prepare(data, date_str)


def _icon_problems(it, data, date_str, where):
    """카드 v4(2026-11-25~ cards.CARDS_V4_FROM): 소식마다 3D 아이콘 2~3개(assets/icons3d/index.json 이름) — 그 장 장면과 '5가지 한눈에' 줄 아이콘.
    예비 호·딥다이브 날은 v4 카드가 아니라 묻지 않는다."""
    from .cards import CARDS_V4_FROM, _COVER_H_POSES, icon_names
    if date_str < CARDS_V4_FROM or data.get("rewind") or (data.get("cards") or {}).get("dive") or data.get("format3"):
        return []   # 형식 3(12/02~) 카드 v5 엔 3D 아이콘이 없다
    icons, out = it.get("icons"), []
    if not isinstance(icons, list) or not 2 <= len(icons) <= 3:
        out.append(f"{where}.icons: 3D 아이콘 이름 2~3개가 필요하다(assets/icons3d/index.json — 소식 장면·'5가지 한눈에' 줄 아이콘, RUNBOOK cards.issues)")
    else:
        names = icon_names()
        bad = [x for x in icons if x not in names]
        if bad:
            out.append(f"{where}.icons: 없는 아이콘 {', '.join(map(str, bad))} — assets/icons3d/index.json 에서 고른다")
    if it.get("pose") and it["pose"] not in _COVER_H_POSES:
        out.append(f"{where}.pose: '{it['pose']}' 는 3D H 자세가 아니다 — {', '.join(_COVER_H_POSES)}")
    return out


# 2026-11-27 14:10 휴대폰 화면 점검(운영자 피드백 장부 #5·#7 '같은 아이콘 반복'·'중복') — 11/27 호 캐러셀 첫 세 장(표지 → '5가지 한눈에' 1번 →
# H PICK 장)이 같은 문장 '경기 좋다며, 금리는 또 올렸다'를 세 번 보여 줬고(빌드 경고 'H PICK 제목이 표지 제목과 같은 말'은 떴지만 그대로 나감),
# '5가지 한눈에' 4·5번 줄이 같은 로봇 아이콘이었다. 이 날짜 호부터 빌드가 막는다: ① 카드 1번(H PICK) 제목 ≠ 표지 제목(띄어쓰기·문장부호만 다른 것도 같은 말)
# ② 소식 장 첫 아이콘(= '5가지 한눈에' 줄 아이콘)은 다섯 줄 모두 다르게. 지난 호는 그대로.
CARD_REPEAT_FROM = "2026-12-02"   # PR #240 — 머지가 12/01 로 늦어 11/28~12/01 호는 이 규칙 없이 나갔다


# 2026-12-06 14:10 휴대폰 화면 점검(장부 #7 '카드뉴스도 중복 없는지') — 12/06 호 H PICK 장이 제목 '미국 장 23시간' 바로 밑에 큰 숫자 '23시간'을
# 또 보여 줬다(12/05 '코스피 5% 급락' + '-5.01%', 12/04 '비트코인 14% 급락' + '14%'도 같은 꼴 — 11/17~12/06 소식 장 약 24장).
# 큰 숫자 칸은 제목에 없는 두 번째 사실을 보여 줄 자리다. 이 날짜 호부터 소식 장 큰 숫자(number)의 숫자가 같은 장 제목(headline)에도 있으면 빌드가 막는다.
NUMBER_TITLE_FROM = "2026-12-11"   # PR #249 — 머지가 늦어 12/07~12/10 호는 이 규칙 없이 나갔다(12/08 ② '6억'·12/09 ⑤ '100조' 두 번)
# 2026-12-11 14:10 휴대폰 화면 점검(장부 #7) — 12/11 호 표지 '자정에 주문하면 새벽 도착, ==네이버도 한다==' 다음 H PICK 장
# '새벽배송 하면 쿠팡? ==네이버도 한다==' — 강조 줄이 두 장 연속 같은 말. CARD_REPEAT_FROM 은 제목 전체가 같을 때만 막아 빠졌다
# (11/06·11/14·11/15·11/19·11/27 도 한 줄이 같았다). 이 날짜 호부터 표지 제목과 H PICK 장 제목에 같은 줄(띄어쓰기·문장부호 빼고 4자 이상)이 있으면 막는다.
LINE_REPEAT_FROM = "2026-12-12"
LINE_REPEAT_MIN = 4


# 2026-12-13 주간 루틴 — H PICK 큰 숫자가 날짜·기간인 호가 12/01~12/12 열두 호 중 넷('12월 4일' 두 번·'28일'·'2주'). 큰 숫자 칸은
# 독자의 돈·자리(얼마, 몇 %, 몇 명)를 1초에 보여 줄 자리인데 날짜는 '그래서 나는?'을 못 준다(owner_feedback 12/08 '다음 후보'). 이 날짜 호부터 빌드가
# 경고한다(막지는 않는다 — 마감 날짜 자체가 소식인 날도 있다). 날짜는 number_label 이나 제목으로, 큰 숫자는 금액·비율·사람 수로.
BIG_DATE_WARN_FROM = "2026-12-14"
_DATE_NUMBER = re.compile(r"(\d{1,2}월\s*)?\d{1,2}일|\d+\s*(주|개월|달)|\d{4}년|\d{1,2}월")


def card_number_is_date(it):
    """소식 장 큰 숫자가 날짜·기간('12월 4일'·'28일'·'2주'·'3개월')뿐이면 True. compare 장은 묻지 않는다."""
    if it.get("compare"):
        return False
    n = plain(str(it.get("number") or "")).replace("==", "").strip()
    return bool(n) and bool(_DATE_NUMBER.fullmatch(n))


def shared_title_line(cover, headline):
    """표지 제목과 H PICK 장 제목에 같은 줄이 있으면 그 줄(원래 글자) — 없으면 None. 줄 = 제목의 \n 으로 나뉜 한 줄."""
    k = lambda s: re.sub(r"[^0-9A-Za-z가-힣]", "", plain(str(s or "")))   # noqa: E731
    cov = {k(x) for x in str(cover or "").split("\n")}
    for line in str(headline or "").split("\n"):
        if len(k(line)) >= LINE_REPEAT_MIN and k(line) in cov:
            return plain(line).strip()
    return None


_NUM_TOKEN = re.compile(r"\d[\d,]*(?:\.\d+)?(?:[만억조천]\d*)?")


def _num_tokens(text):
    """'-5.01%' → {'5'}, '1만5000P' → {'1만5000', '1만'}, '23시간' → {'23'} — 쉼표·소수점 아래는 뺀다(5.01% 와 '5%'는 같은 숫자로 읽힌다)."""
    out = set()
    for t in _NUM_TOKEN.findall(str(text or "").replace("==", "")):
        t = re.sub(r"\.\d+", "", t.replace(",", ""))
        out.add(t)
        m = re.match(r"\d+[만억조천]", t)   # '4조3000' 도 앞자리 '4조'로 읽힌다(12/09 H PICK 제목 '4조 매출로' + 큰 숫자 '4조3000억')
        if m:
            out.add(m.group(0))
    return out


def card_number_in_title(it):
    """소식 장 큰 숫자가 같은 장 제목에도 있으면 그 숫자 — 없으면 None. compare 장(이전→이후)은 묻지 않는다."""
    if it.get("compare"):
        return None
    hit = _num_tokens(it.get("number")) & _num_tokens(it.get("headline"))
    return sorted(hit)[0] if hit else None


def card_repeat_problems(data, date_str):
    """카드 묶음 안 되풀이 — 11/28~ 표지 제목 = H PICK 장 제목(12/12~ 한 줄이라도), '5가지 한눈에' 같은 아이콘 두 줄, 12/11~ 큰 숫자 = 제목 숫자를 막는다."""
    if date_str < CARD_REPEAT_FROM or data.get("rewind") or (data.get("cards") or {}).get("dive"):
        return []
    from .newsletter import _same_words
    issues, out = data.get("card_issues") or [], []
    cover = ((data.get("cards") or {}).get("cover") or {}).get("title") or data.get("hero_title") or data.get("title")
    if issues and _same_words(issues[0].get("headline"), cover):
        out.append("cards.issues[1].headline: 표지 제목과 같은 말 — 표지 → '5가지 한눈에' → H PICK 장에서 같은 문장이 세 번 읽힌다(11/27 호). "
                   "H PICK 장 제목은 더 구체적으로(날짜·범위·숫자 — 예: '내일부터 홈플러스 마트 전 점포 휴업')")
    elif issues and date_str >= LINE_REPEAT_FROM and shared_title_line(cover, issues[0].get("headline")):
        line = shared_title_line(cover, issues[0].get("headline"))
        out.append(f"cards.issues[1].headline: 표지 제목과 같은 줄 '{line}' — 표지를 넘기자마자 같은 강조 줄이 또 읽힌다(12/11 호 '네이버도 한다' 두 번). "
                   "H PICK 장은 표지에 없는 사실로(시각·범위·숫자 — 예: '자정 주문, 서울 전역 새벽 도착') — 운영자 피드백 장부 #7")
    firsts = [] if data.get("format3") else [(it.get("icons") or [None])[0] for it in issues]
    dup = sorted({x for x in firsts if x and firsts.count(x) > 1})
    if dup:
        rows = ", ".join(f"{x}({'·'.join(str(i) for i, f in enumerate(firsts, 1) if f == x)}번)" for x in dup)
        out.append(f"cards.issues[].icons: 첫 아이콘이 겹친다 {rows} — '5가지 한눈에' 줄 아이콘이 같아 보인다. "
                   "겹치는 장의 icons 순서를 바꾸거나 다른 아이콘을 첫째로(assets/icons3d/index.json)")
    if date_str >= NUMBER_TITLE_FROM:
        for i, it in enumerate(issues, 1):
            n = card_number_in_title(it)
            if n:
                hint = " — H PICK 은 big_issue.numbers 의 다른 숫자(예: 시작 시각·곳 수)를" if i == 1 else ""
                out.append(f"cards.issues[{i}]: 큰 숫자와 제목에 같은 숫자 {n}(number '{it.get('number')}' · headline '{plain(it.get('headline'))}') — 같은 장에 같은 숫자가 두 번 읽힌다"
                           f"(12/06 H PICK '미국 장 23시간' + '23시간'). 제목에서 숫자를 빼 훅·각도로 쓰거나, 큰 숫자를 제목에 없는 사실로 바꾼다{hint}"
                           "(number_label 도 맞춰서 — 운영자 피드백 장부 #7)")
    return out


# ── 2026-12-24 호~ 문장·숫자 검사(common.SENSE_FROM, 운영자 12/23 '네 가지 모두 진행') ─────────────────────────────
# 12/23 호 점검: ① 심층 장 '외국인 덕에 얼마 남았나? — 18.0% 더 남았다'의 18.0% 는 회사 전체 누적 영업이익 증가율(외국인 매출 비중 2.5%)이고 메일 본문엔 없던 숫자
# ② H PICK 1,046자·단위 붙은 숫자 19개(12/02~12/19 열여섯 호는 642~965자·0~14개) ③ insight 10개 중 5개가 '~해 보세요'(그 전 호는 0~1개).
# 막는 기준은 그 열여섯 호가 모두 통과하는 선이다. 원인을 말하는 문장('~덕에'·'이제 ~가 아니라')은 기계가 못 가려 확인 목록으로 보여 준다.
PICK_TEXT_MAX, PICK_NUMBERS_MAX = 1000, 15
CARD_BODY_PLAIN = 150          # 12/24 호~ '사진과 글' 카드(plain_cards) — 소식 장 본문 2~3문장
DEEP_TEXT_RANGE = (90, 300)    # 심층 장 글(cards.deep.text)
ITEM_NUMBERS_MAX = 8   # 02~10 한 소식의 단위 붙은 숫자(12/23 비교 — 12/17 은 한 소식에 16개, 12/07 은 18개였다)
ASK_ENDING_MAX = 2
READ_CHARS_PER_MIN = 500   # 한국어 글 읽기 흔한 기준(분당 500자)
_UNIT_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?\s?(?:[만억조천]\d*)?\s?(?:%p?|퍼센트|원|달러|건|명|배|곳|개|회|점|대|만|억|조|↑|↓)")
_ASK_ENDING = re.compile(r"(세요|봐요|봅시다|합시다)[.!]?$")
_CLAIM = re.compile(r"덕(?:에|분에|택에)|때문에|탓에|이제[^.]{0,40}(?:아니라|아니에요)|끝났|사라졌|유일|최초")


def _flat(x):
    """원고 조각의 글자만 이어 붙인다(출처 이름·주소·날짜는 뺀다)."""
    if isinstance(x, dict):
        return " ".join(_flat(v) for k, v in x.items() if k not in ("url", "date", "name", "sources", "photo", "credit"))
    if isinstance(x, (list, tuple)):
        return " ".join(_flat(v) for v in x)
    return plain(x).replace("==", "").replace("**", "").strip() if isinstance(x, str) else ""


def _pick_text(big):
    return " ".join(t for t in (_flat(big.get(k)) for k in ("paragraphs", "why", "next", "who")) if t)


def _values(text):
    """단위 붙은 숫자의 앞 숫자만 — '18.0%' 와 '18%' 는 같은 값으로."""
    return {float(re.match(r"[\d,.]+", t).group(0).replace(",", "").rstrip(".")) for t in _UNIT_NUMBER.findall(text)}


def sense_problems(data):
    """12/24 호~ 빌드가 막는 세 가지 — 메일에 없는 심층 장 숫자 · 빽빽한 H PICK · 똑같은 끝맺음."""
    if not data.get("format3") or data.get("rewind") or str(data.get("date", ""))[:10] < SENSE_FROM:
        return []
    out, big = [], data.get("big_issue") or {}
    deep = (data.get("cards") or {}).get("deep") or {}
    body = _pick_text(big)
    known = _values(" ".join((body, _flat(big.get("numbers")), _flat(big.get("stat")), _flat(big.get("title")), _flat(big.get("insight")))))
    stray = [t.strip() for t in _UNIT_NUMBER.findall(_flat(deep.get("headline"))) if not _values(t) <= known]
    if stray:
        out.append(f"cards.deep.headline '{_flat(deep.get('headline'))}' 의 숫자 {', '.join(stray)} 이(가) 메일 H PICK 본문에 없다 — 카드에만 있는 숫자는 "
                   f"무엇의 숫자인지 확인되지 않는다. 카드 질문('{_flat(deep.get('ask'))}')에 바로 답하는 본문 숫자로 바꾼다"
                   "(12/23 '외국인 덕에 … 18.0%' 는 회사 전체 이익 증가율이었다)")
    n = len(_UNIT_NUMBER.findall(body))
    if len(body) > PICK_TEXT_MAX:
        out.append(f"big_issue 본문(paragraphs·why·next·who)이 {len(body)}자 — {PICK_TEXT_MAX}자 안으로. 덜 중요한 숫자·곁가지부터 뺀다")
    if n > PICK_NUMBERS_MAX:
        out.append(f"big_issue 본문에 단위 붙은 숫자가 {n}개 — {PICK_NUMBERS_MAX}개 안으로. 핵심 숫자 3개는 numbers 칸에 두고 본문에선 이야기로 푼다")
    for it in data.get("items") or []:
        k = len(_UNIT_NUMBER.findall(_flat(it.get("body"))))
        if k > ITEM_NUMBERS_MAX:
            out.append(f"{int(it.get('no') or 0):02d} '{_flat(it.get('title'))[:24]}' 본문에 단위 붙은 숫자가 {k}개 — {ITEM_NUMBERS_MAX}개 안으로. 이야기를 끌고 가는 숫자 2~3개만 남긴다")
    asks = [f"{int(it['no']):02d}" for it in data.get("all_items") or [] if _ASK_ENDING.search(_flat(it.get("insight")))]
    if len(asks) > ASK_ENDING_MAX:
        out.append(f"insight(결론 한 문장) {len(asks)}개({'·'.join(asks)})가 '~해 보세요' 꼴로 끝난다 — {ASK_ENDING_MAX}개까지. "
                   "나머지는 무엇이 왜 달라지는지를 말하는 문장으로 바꾼다(할 일은 takeaway 칸에)")
    return out


def sense_notes(data):
    """막지 않고 한눈에 보여 주는 두 줄 — 제목 ↔ 큰 숫자 짝, 원인·단정 문장. 읽고 안 맞으면 고친다."""
    if not data.get("format3") or data.get("rewind") or str(data.get("date", ""))[:10] < SENSE_FROM:
        return []
    cards, big, out = data.get("cards") or {}, data.get("big_issue") or {}, voice.notes(data)
    deep = cards.get("deep") or {}
    pairs = [f"{int(ci['no']):02d} '{_flat(ci.get('headline'))}' ↔ {_flat(ci.get('number'))}({_flat(ci.get('number_label'))})"
             for ci in data.get("card_issues") or [] if ci.get("number")]
    if deep.get("ask"):
        pairs.insert(1, f"심층 '{_flat(deep['ask'])}' ↔ {_flat(deep.get('headline'))}")
    if pairs:
        out.append("큰 숫자가 그 장 제목에 답하나요?(딴 얘기면 바꾸기 — 예 '통신사가 줄 섰다' ↔ '누적 투자 유치액') " + " · ".join(pairs))
    lines = [_flat(deep.get("ask")), _flat(deep.get("headline")), _flat((cards.get("cover") or {}).get("title")), *(_flat(v) for v in (big.get("heads") or {}).values())]
    lines += [_flat(it.get("insight")) for it in data.get("all_items") or []]
    claims = [t for t in dict.fromkeys(lines) if t and _CLAIM.search(t)]
    if claims:
        out.append("원인·단정을 말하는 문장 — 기사가 그렇게 말했나요? 숫자가 그 원인의 숫자인가요?(아니면 약하게 고치기) " + " / ".join(f"'{t[:60]}'" for t in claims[:4]))
    return out


def reading_minutes(data):
    """메일 '읽는 시간' — 본문 글자 수 ÷ 분당 500자(반올림, 3분 이상). 12/24 호 전에는 길이와 상관없이 8분이었다."""
    items = data.get("all_items") or []
    text = " ".join([_flat(data.get("lead")), _pick_text(data.get("big_issue") or {})]
                    + [_flat(it.get(k)) for it in items for k in ("title", "body", "summary", "insight", "takeaway")])
    return max(3, round(len(text) / READ_CHARS_PER_MIN))


WEEKEND_WORD_FROM = "2026-11-27"
# 2026-11-26 운영자 '안장출근길보다 왜 항상 인사이트나 내용이 부족해 보일까?' → '그래 이대로 진행해 줘'. 11/24~26 을 재 보니 안장 하루 약 13,500자 · 소식당
# 3~4문단(600~1,000자, 배경 숫자·업계 대응·구조 해석)인데 우리는 하루 약 1,500자 · 02~05 본문 140~190자(2~3문장, '해석·전망 없이')이고 마무리는
# 늘 맞는 생활 팁. 이 날짜 호부터 02~05 는 4~6문장(DEEP_BODY_MIN 자 이상: 무슨 일 → 왜(배경 숫자) → 누가 어떻게 움직이나)과
# `insight`(해석 한 줄 — 업계·돈의 흐름에서 무엇이 바뀌나, 메일 '그래서 뭐가 달라져?' 상자)를 쓴다. 카드는 그대로 짧게(cards.issues).
DEEP_FROM = "2026-11-27"
DEEP_BODY_MIN = 280
INSIGHT_MAX = 90
# 2026-11-26 운영자 '뉴닉이랑도 비교해서 부족한 점 체크해 줘' → '1~4번도 진행해 줘'. 같은 홈플러스 휴업을 뉴닉은 약 2,100자로 — 지난 흐름(7월 휴업 →
# 2000억 → 9월 인가), 누가 피해 보나(소비자·직원 8천 명 급여 25%·납품업체), '앞으로 어떻게 될까?'(인수의향서 → 실사·법원, 안 되면 파산 선고 가능),
# 어려운 말 괄호 풀이(DIP), 독자 질문 소제목('또 임시휴업을 한다고?')으로 썼고, 우리 H PICK 은 약 340자 + 숫자 3칸에 '앞으로'·'누가'가 없었다.
# 이 날짜 호부터 H PICK 에 `next`(앞으로 어떻게 될까? 1~2문장 — 다음 날짜·갈림길·조건)와 `who`(누가 영향받나 2~3줄 {label, text})가 필수,
# `heads`(소제목을 그날 독자 질문으로 — {what, why}, 선택). 어려운 말은 처음 나올 때 괄호로 푼다(RUNBOOK).
PICK_PLUS_FROM = "2026-11-27"
# 2026-11-26 운영자 '더 개선할 부분은 없어?' → 3번 '놓친 주제를 제작 때 잡는 장치' '응'. 11/26 안장 '피클(AI 쇼핑 비서)'·뉴닉 'ICO 9년 만에 허용'·
# '인구총조사 30대 절반 비혼'처럼 독자에게 맞는 흐름 소식을 놓쳤는데, 경쟁 비교(12:10)는 제작(07:05)보다 늦어 그날엔 못 쓴다. 이 날짜 호부터 원고에
# `trends` — 제작 때 본 '흐름' 후보 3~5개(안장출근길·큰 소식 목록·보도자료에서)와 고른 자리(pick '01'~'05') 또는 뺀 이유(why) — 를 적고,
# 그중 2개 이상은 메인 5가지에 들어가야 한다(RUNBOOK 1-4 '깊이'의 '흐름 소식 2개'를 빌드가 본다). 메일·카드엔 나가지 않는다(회고·주간이 읽는다).
TRENDS_FROM = "2026-11-28"
TRENDS_MIN, TRENDS_MAX, TRENDS_PICKED = 3, 5, 2
NEXT_MAX = 160
WHO_TEXT_MAX = 80

# ── 형식 3(2026-12-02 호~, 운영자 12/01 결정 — automation/reviews/2026-12-01-redesign/SPEC.md) ─────────────────────────
# '우리 소스가 부족한 것 같아' · '기존 5개에서 10개로 늘리자' → 메인 소식 10개(H PICK 1 + items 9), 한 줄 뉴스(briefs)는 없앤다. 10개 모두 출처 2곳.
# 02~05 는 지금처럼 깊게(본문 280자 이상), 06~10 은 2~3문장 120~220자(숫자 1개 이상). 모든 소식에 insight('왜 중요해?' 한 줄).
# takeaway('할 일')는 진짜 할 일이 있을 때만(하루 3개 이하 — 빌드 경고). '그래서 나는?'을 모든 소식에 쓰게 하던 규칙은 억지 할 일 10개를 낳았다
# (11/28·11/29·12/01 15개 중 쓸모 있던 건 5개). send_to·표지 H 혼잣말·자세·3D 아이콘 필수 규칙은 이 날부터 없다(카드 v5 에 캐릭터 없음).
# 지난 호·예비 호(rewind)는 형식 2 규칙 그대로 — 예비 호는 지난 형식 2 호에서 고른다.
FORMAT3_FROM = "2026-12-02"   # 운영자 12/02 0시 "오늘부터 적용해 줘"(처음 계획 12/03)
FORMAT3_ITEMS, FORMAT3_DEEP = 9, 4          # items 9개 중 앞 4개(02~05)가 깊게
SHORT_BODY_MIN, SHORT_BODY_MAX = 120, 220   # 06~10 본문(2~3문장)
TAKEAWAY_DAY_MAX = 3                        # '할 일'(takeaway)은 하루 3개 이하 — 넘으면 경고
HEADS_RANGE, HEAD_MAX = (1, 2), 20             # 02~05 메일 질문 소제목(items[].heads) — 12/01 오후 운영자 '이름표 짜치지 않아?'
CARD_POINTS, CARD_POINT_MAX = (2, 3), 40      # 카드 D-2 요점(cards.issues[].points, 선택 — 없으면 body 를 나눈다)
COVER_TARGET_MAX = 18                       # 표지 타겟 한 줄(cards.cover.target, 12/04~) — 넘으면 경고
PICK_TITLE_MAX = 34                         # 메일 H PICK 제목(big_issue.title) — 넘으면 경고(휴대폰 3줄, 12/02 첫 호 점검)
TODAY_TITLE_MAX = 24                        # 카드 '오늘의 10가지' 목록 한 줄(short) — 넘으면 short 를 쓰게 막는다
CARD_INSIGHT_MAX = 90                       # 카드 '왜 중요해?' 한 줄(없으면 그 소식 insight)
# 막연한 할 일 — 숫자·날짜·장소 없이 '한 번 ~해 봐요' 꼴(12/01 '음원 앱 곡 소개란을 열어 봐요'·'종사자 수가 느는지 견줘 봐요')
VAGUE_TODO = re.compile(r"(한\s*번\s*\S+\s*봐요|부터\s*봐요|비교해\s*봐요|견줘\s*봐요|확인해\s*봐요)\s*[.!]?$")
_TODO_ANCHOR = re.compile(r"\d|월|일|앱|센터|홈페이지|사이트|누리집|정부24|홈택스|창구|매장|고객센터")


def is_format3(data, date_str=None):
    """형식 3 정규 호인가 — FORMAT3_FROM 이후 날짜의 형식 2 꼴(items) 원고이고 예비 호가 아님."""
    day = str(date_str or data.get("date") or "")[:10]
    return day >= FORMAT3_FROM and "items" in data and "sections" not in data and not data.get("rewind")


def _sentences(text):
    return [s for s in re.split(r"[.!?][\"'”’」』)\]]*\s+", plain(str(text or "")).strip()) if s.strip()]


def vague_takeaway(text):
    """숫자·날짜·장소 없이 '한 번 ~해 봐요'로 끝나는 막연한 할 일인가."""
    t = plain(str(text or "")).strip()
    return bool(t and VAGUE_TODO.search(t) and not _TODO_ANCHOR.search(t))


def today_rows(data):
    """카드 '오늘의 10가지'·캡션·스토리 목록 — [{no, tag, title, pick}] (01 H PICK + 02~10). title = short → 카드 제목(01~05) → 제목."""
    cards = {int(ci["no"]): ci for ci in data.get("card_issues") or []}
    out = []
    for it in data.get("all_items") or []:
        no = int(it["no"])
        ci = cards.get(no) or {}
        raw = it.get("short") or ci.get("short") or ci.get("headline") or it.get("title") or ""
        title = re.sub(r"\s+", " ", plain(str(raw)).replace("\n", " ")).strip()
        out.append({"no": f"{no:02d}", "tag": ci.get("tag") or it.get("tag") or "", "title": title, "pick": no == 1})
    return out


def deep_dropped_note(data):
    """심층 장 요점이 '앞으로' 줄과 겹쳐 카드에서 조용히 빠지면 알린다(12/13 호 — 첫 요점(왜·판단)이 빠진 채 빌드가 통과했다).
    빼는 규칙은 cards.deep_points_without_next 그대로 — 여기선 빠질 요점을 미리 보여 주기만 한다."""
    deep = (data.get("cards") or {}).get("deep") or {}
    pts = [p for p in deep.get("points") or [] if str(p).strip()]
    if not pts or deep.get("chart"):
        return []
    from . import cards as _cards
    if not _cards._v5_next(data):
        return []
    kept = _cards.deep_points_without_next(data, list(pts))
    if len(kept) == len(pts):
        return []
    # 위치로 찾는다 — 같은 문장이 두 번 있으면 값으로는 못 찾는다(PR #262 리뷰)
    i = next((j for j, (a, b) in enumerate(zip(pts, kept)) if a != b), len(pts) - 1)
    why = "첫 요점(왜·판단)이라 장의 결론이 사라져요. " if i == 0 else ""
    return [f"심층 장 요점 {i + 1} '{plain(str(pts[i]))[:30]}' 이 바로 아래 '앞으로' 줄과 겹쳐 카드에서 빠져요 — {why}'앞으로'에 없는 말로 바꾸세요"]


def _stems(text):
    return {t[:2] for t in re.findall(r"[가-힣A-Za-z0-9]{2,}", plain(str(text)))}


def deep_repeat_note(data):
    """12/20 호~ 심층 장 요점 두 개가 같은 말을 되풀이하면 알린다(운영자 12/19 No.176 4/9 — 01 '남에겐 교환권, 나에겐 명품'과
    02 '남에겐 실용, 나에겐 사치 — 교환권과 명품 뷰티'가 사실상 같은 말이라 한 줄이 빈다). 낱말 앞 두 글자가 3개 이상·절반 이상 겹치면 같은 말로 본다."""
    from .cards import DEEP_PLAIN_FROM
    if str(data.get("date", ""))[:10] < DEEP_PLAIN_FROM:
        return []
    pts = [p for p in (((data.get("cards") or {}).get("deep") or {}).get("points") or []) if str(p).strip()]
    out = []
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            a, b = _stems(pts[i]), _stems(pts[j])
            hit = len(a & b)
            if hit >= 3 and hit >= 0.5 * min(len(a), len(b) or 1):
                out.append(f"심층 장 요점 {i + 1}·{j + 1} 이 같은 말을 되풀이해요('{plain(str(pts[j]))[:24]}') — 하나는 왜·누가·그래서 중 다른 말로 바꾸세요")
    return out


def format3_notes(data):
    """형식 3 빌드 경고(막지 않음) — 고르는 기준 표(SPEC 2-2)·할 일 개수·막연한 할 일. 6단계 보고에 한 줄씩."""
    if not data.get("format3"):
        return []
    out = []
    from .cards import COVER_TARGET_FROM
    if str(data.get("date", ""))[:10] >= COVER_TARGET_FROM:
        tg = plain(str(((data.get("cards") or {}).get("cover") or {}).get("target") or "")).strip()
        if not tg:
            out.append("표지 타겟 한 줄(cards.cover.target)이 없어요 — '누가 겪는 일인지 + 고민·상황'(예 '주담대 있는 직장인이라면')을 제목 위에(RUNBOOK '표지 3대장')")
        elif len(tg) > COVER_TARGET_MAX:
            out.append(f"표지 타겟 한 줄 '{tg}' {len(tg)}자 — {COVER_TARGET_MAX}자 안으로")
    out += deep_dropped_note(data)
    out += deep_repeat_note(data)
    from .style import original_hint
    out += sense_notes(data) + claims.notes(data) + original_hint(data)
    bt =plain(str((data.get("big_issue") or {}).get("title") or ""))
    if len(bt) > PICK_TITLE_MAX:   # 12/02 첫 호 49자 — 메일 H PICK 제목이 휴대폰에서 3줄로 늘어졌다
        out.append(f"H PICK 제목(big_issue.title)이 {len(bt)}자 — 메일 휴대폰 화면에서 3줄이 돼요. {PICK_TITLE_MAX}자 안(두 줄)으로 줄이세요: '{bt[:40]}…'")
    out += pick_lane_note(data)
    out += items_lane_note(data)
    items = data.get("all_items") or []
    tks = [(it["no"], it.get("takeaway")) for it in items if str(it.get("takeaway") or "").strip()]
    if len(tks) > TAKEAWAY_DAY_MAX:
        out.append(f"할 일(takeaway)이 {len(tks)}개 — 하루 {TAKEAWAY_DAY_MAX}개 이하(진짜 할 일이 있는 소식만, 나머지는 '왜 중요해?'만). "
                   f"지금: {', '.join(no for no, _ in tks)}")
    for no, tk in tks:
        if " — " not in plain(str(tk)):
            out.append(f"{no} 할 일 '{plain(tk)[:30]}' — '날짜·대상 — 할 일' 꼴 한 줄로(예 '12월 5일까지 — 올영세일 마지막 날'). 이름표 없이 그대로 나가요")
        if vague_takeaway(tk):
            out.append(f"{no} 할 일 '{plain(tk)[:30]}' — 날짜·금액·장소(앱·센터 이름) 없이 '~해 봐요'로 끝나요. 진짜 할 일이 아니면 빼고 insight 만")
    auto = [f"{int(ci['no']):02d}" for ci in data.get("card_issues") or [] if ci.get("photo_auto")]
    if (data.get("cards") or {}).get("cover", {}).get("photo_auto"):
        auto.insert(0, "표지")
    if auto:
        out.append(f"이미지: {'·'.join(auto)} 사진을 대체 목록에서 자동으로 골랐어요 — 사람이 고르지 않은 사진이에요. 사진만 봐도 무슨 소식인지 짐작되게 "
                   "fetch_photo.py \"영어 검색어\" --pick N --date {날짜} --slot NN 으로 장면·사물 사진을 찾아 넣으세요(RUNBOOK '사진 7장', SPEC 3-3b)")
    # 고르는 기준(10개 중) — tag·제목 낱말로 대략 센다(애매하면 보고 줄만)
    text = [f"{it.get('tag', '')} {plain(str(it.get('title', '')))}" for it in items]
    econ = sum(bool(re.search(r"금리|증시|코스피|코스닥|주가|부동산|아파트|집값|전세|세금|세액|물가|환율|대출|예금|적금|배당|채권|ETF", t)) for t in text)
    trend = sum(bool(re.search(r"트렌드|소비|쇼핑|마케팅|광고|브랜드|유통|커머스|구매|선물|팝업|MZ|Z세대|콘텐츠|음악|영상|여행|외식|패션|뷰티", t)) for t in text)
    event = sum(bool(re.search(r"유출|금지|시행|소송|사고|제재|과징금|해킹|규제|파업|리콜", t)) for t in text)
    ai = sum(bool(AI_WORDS.search(t)) for t in text)
    try:
        import fetch_trends
        trade = sum(any(fetch_trends.is_trade(s) for s in it.get("sources") or [] if isinstance(s, dict)) for it in items)
    except Exception:  # noqa: BLE001 — 경고 줄은 덤
        trade = None
    if econ > 4:
        out.append(f"고르는 기준: 경제·재테크 {econ}/10 — 4개 이하로(SPEC 2-2)")
    if trend < 3:
        out.append(f"고르는 기준: 트렌드·소비·마케팅 {trend}/10 — 3개 이상으로")
    if trade is not None and trade < 2:
        out.append(f"고르는 기준: 업계지 출처 {trade}/10 — 2개 이상(fetch_trends.py)")
    if event > 3:
        out.append(f"고르는 기준: 사건·규제·사고 {event}/10 — 3개 이하로")
    if str(data.get("date", ""))[:10] >= AI_FROM:
        if ai < AI_MIN:
            out.append(f"고르는 기준: AI 소식 {ai}/10 — {AI_MIN}~{AI_MAX}개로(운영자 12/12 '뉴스파트를 ai쪽으로도 넓히자' — 마케팅·광고 AI 도구, 플랫폼 AI 기능, AI 업계 발표)")
        elif ai > AI_MAX:
            out.append(f"고르는 기준: AI 소식 {ai}/10 — {AI_MAX}개 넘으면 다른 갈래가 줄어요({AI_MIN}~{AI_MAX}개)")
    return out


# AI 소식 칸(2026-12-13 호~, 운영자 12/12 '우리 뉴스파트를 ai쪽으로도 넓히자') — 10가지 중 2~3개. tag·제목 낱말로 대략 센다(경고만).
AI_FROM = "2026-12-13"
AI_MIN, AI_MAX = 2, 3
AI_WORDS = re.compile(r"(?<![A-Za-z])AI(?![A-Za-z])|인공지능|생성형|챗GPT|ChatGPT|오픈AI|OpenAI|제미나이|Gemini|클로드|Claude|LLM|AI에이전트|에이전트|코파일럿|Copilot|딥시크|퍼플렉시티|Sora")


# H PICK 갈래(2026-12-18 호~, 운영자 12/17 '오늘 태권도가 메인 맞아?'·'기준 손봐') — 마케팅·광고·플랫폼·커머스·AI 먼저.
# 생활 경제가 H PICK 이면 big_issue.lane_why(마케터 일·소비 흐름 연결 한 줄)가 있어야 경고가 없다. 막지는 않는다(채점표 7번 감점).
PICK_LANE_FROM = "2026-12-18"
PICK_LANE_WHY_MAX = 60
PICK_LANE_WORDS = re.compile(r"마케팅|마케터|광고|브랜드|매체|플랫폼|커머스|쇼핑|유통|판매|구매|소비|트렌드|크리에이터|인플루언서|콘텐츠|검색|SNS|(?<!스)마트|매장|리테일|편의점|백화점|"
                             r"카카오|카톡|네이버|쿠팡|배민|토스|구글|유튜브|메타|인스타|틱톡|애플|아마존|오픈AI|"
                             r"결제|구독|페이|앱|개인정보|넷플릭스|무신사|올리브영|컬리|당근|이커머스|e커머스|팝업|굿즈|MZ|소비자")
PICK_ECON_WORDS = re.compile(r"연말정산|세금|세액|공제|금리|증시|코스피|코스닥|주가|부동산|아파트|집값|전세|월세|물가|환율|대출|예금|적금|배당|채권|"
                             r"취업자|고용|실업|연금|건강보험|최저임금")


def pick_lane_note(data):
    if str(data.get("date", ""))[:10] < PICK_LANE_FROM:
        return []
    bi = data.get("big_issue") or {}
    text = f"{bi.get('tag', '')} {plain(str(bi.get('title') or ''))}"
    why = plain(str(bi.get("lane_why") or "")).strip()
    if len(why) > PICK_LANE_WHY_MAX:
        return [f"H PICK lane_why {len(why)}자 — {PICK_LANE_WHY_MAX}자 안으로"]
    if AI_WORDS.search(text) or PICK_LANE_WORDS.search(text) or why:
        return []
    kind = "생활 경제" if PICK_ECON_WORDS.search(text) else "마케팅·광고·플랫폼·AI 밖"
    return [f"H PICK 갈래: '{plain(str(bi.get('title') or ''))[:30]}' 는 {kind} 소식이에요 — 마케팅·광고·플랫폼·커머스·AI 소식을 H PICK 으로 올리고 "
            "이건 아래 꼭지로(RUNBOOK 1-4 'H PICK 갈래'). 마케터 일·소비 흐름에 바로 닿으면 big_issue.lane_why 에 그 연결 한 줄"]


# 10가지 갈래 비율(2026-12-18 호~, 운영자 12/17 안장 12/16 호 분석 뒤 '수집 구멍과 주제 비율') — 안장은 10개 모두 광고·플랫폼·AI·소비였고
# 우리 12/03~12/17 호는 10개 중 4~6개였다(연말정산·청년 고용·증시·날씨 등). H PICK + 9 꼭지 중 7개 이상을 마케터 갈래로. 막지는 않는다(채점표 7번 감점).
ITEMS_LANE_FROM = "2026-12-18"
ITEMS_LANE_MIN = 7


def lane_hit(story):
    """한 소식이 마케터 갈래(광고·플랫폼·커머스·AI·소비 흐름)인가 — tag·제목 낱말, 또는 lane_why(마케터 일·소비 흐름 연결 한 줄)."""
    text = f"{story.get('tag', '')} {plain(str(story.get('title') or ''))}"
    return bool(AI_WORDS.search(text) or PICK_LANE_WORDS.search(text) or plain(str(story.get("lane_why") or "")).strip())


def items_lane_note(data):
    if str(data.get("date", ""))[:10] < ITEMS_LANE_FROM:
        return []
    stories = [data.get("big_issue") or {}] + list(data.get("items") or [])
    out_lane = [plain(str(s.get("title") or ""))[:18] for s in stories if not lane_hit(s)]
    hit = len(stories) - len(out_lane)
    if hit >= ITEMS_LANE_MIN:
        return []
    return [f"10가지 갈래: 마케터 갈래(광고·플랫폼·커머스·AI·소비) {hit}/{len(stories)} — {ITEMS_LANE_MIN}개 이상으로(RUNBOOK 1-4). "
            f"갈래 밖: {' · '.join(out_lane)}. 생활 경제는 마케터 일·소비 흐름에 닿을 때만 남기고 그 꼭지에 lane_why 한 줄, 아니면 "
            "fetch_trends 맨 위 '마케터 갈래 후보'에서 바꾸기"]


def _format3_items(items, where, free=False):
    """형식 3 items 검사 — 정확히 9개, 02~05 깊게(지금 규칙), 06~10 짧게(2~3문장 120~220자·숫자), 모두 insight."""
    if len(items) != FORMAT3_ITEMS:
        raise ContentError(f"{where}: 형식 3(2026-12-02~)은 items 가 정확히 {FORMAT3_ITEMS}개(02~10)여야 합니다. 지금 {len(items)}개 — "
                           "H PICK 1 + 소식 9 = 10가지, 한 줄 뉴스(briefs)는 없어요(RUNBOOK 2단계)")
    for i, it in enumerate(items):
        w = f"{where} items[{i + 2:02d}] '{str(it.get('title', '?'))[:20]}'"
        n = len(plain(str(it.get("body") or "")))
        if i < FORMAT3_DEEP:
            if n < DEEP_BODY_MIN:
                raise ContentError(f"{w}: body {n}자 — 02~05 는 4~6문장 {DEEP_BODY_MIN}자 이상(무슨 일 → 왜·배경 숫자 → 누가 어떻게 움직이나)")
            # 메일 질문 소제목(운영자 12/01 오후 — 고정 이름표 대신 소식마다 다른 질문, 뉴닉·토스피드·캐릿 방식)
            # 12/24 호~(free) 소제목은 선택 — 쓰면 지금처럼 문단 수를 맞춘다. 모든 소식이 묻고 답하는 꼴이 AI 티의 하나였다(voice.py)
            heads, paras = it.get("heads"), [p for p in str(it.get("body") or "").split("\n\n") if p.strip()]
            if free and not heads:
                pass
            elif (not isinstance(heads, list) or not HEADS_RANGE[0] <= len(heads) <= HEADS_RANGE[1]
                    or any(not isinstance(h, str) or not 1 <= len(plain(h).strip()) <= HEAD_MAX for h in heads)):
                raise ContentError(f"{w}: heads(메일 질문 소제목 {HEADS_RANGE[0]}~{HEADS_RANGE[1]}개, 각 {HEAD_MAX}자 — 예 [\"영상 보다가 바로 산다고?\", "
                                   "\"티빙까지 쇼핑을 여는 이유는?\"])가 필요해요(형식 3 02~05)")
            if heads and len(paras) != len(heads):
                raise ContentError(f"{w}: body 문단 {len(paras)}개 ≠ heads {len(heads)}개 — body 를 빈 줄(\\n\\n)로 나눠 소제목마다 한 문단")
        else:
            if not SHORT_BODY_MIN <= n <= SHORT_BODY_MAX:
                raise ContentError(f"{w}: body {n}자 — 06~10 은 2~3문장 {SHORT_BODY_MIN}~{SHORT_BODY_MAX}자(무엇이·얼마나·언제)")
            if not re.search(r"\d", plain(str(it.get("body") or ""))):
                raise ContentError(f"{w}: body 에 숫자가 없어요 — 06~10 도 숫자 1개 이상(서로 다른 출처 2곳에서 확인한 것)")
            if not 2 <= len(_sentences(it.get("body"))) <= (5 if free else 3):   # 12/24~ 짧은 문장을 섞어 쓴다
                raise ContentError(f"{w}: body {len(_sentences(it.get('body')))}문장 — 06~10 은 2~3문장")
        ins = plain(str(it.get("insight") or "")).strip()
        if not ins and not free:   # 12/24 호~ 선택(호 전체 3개까지 — voice.SAY_MAX)
            raise ContentError(f"{w}: insight('왜 중요해?' 한 줄 — 출처에 있는 사실·분석으로만)가 없어요. 형식 3 은 10개 모두 씁니다")
        if len(ins) > INSIGHT_MAX:
            raise ContentError(f"{w}: insight {len(ins)}자 — {INSIGHT_MAX}자 이하 한 줄로")
        if it.get("short") is not None and not 1 <= len(plain(str(it["short"])).strip()) <= TODAY_TITLE_MAX:
            raise ContentError(f"{w}: short(오늘의 10가지 목록 한 줄)는 1~{TODAY_TITLE_MAX}자")


def _story_photo_words(it, ci):
    return " ".join(str(x) for x in (it.get("tag"), plain(str(it.get("title") or "")), plain(str(ci.get("headline") or "")),
                                      plain(str(ci.get("body") or ""))) if x)


def _format3_photos(data, date_str, where):
    """형식 3 표지·소식 장 사진 — 비었으면 대체 사진 목록(assets/photos/library.json)에서 자동으로 고른다(SPEC 3-3).
    고른 것은 photo_auto=True 로 표시해 build_issue 가 원고에 적어 둔다(다시 빌드해도 같고, 다음 날 '최근 7일' 판정에 쓰인다)."""
    import sys
    if str(AUTOMATION) not in sys.path:
        sys.path.insert(0, str(AUTOMATION))
    import fetch_photo
    cards = data["cards"]
    cov = cards.setdefault("cover", {})
    if not cov.get("photo"):
        words = " ".join(str(x) for x in (data.get("title"), cov.get("title"), cov.get("keyword"), (data.get("big_issue") or {}).get("tag")) if x)
        cands = fetch_photo.library(date_str, words)
        best = ([c for c in cands if c["score"]] or [c for c in cands if c.get("neutral")] or cands)[:1]
        if not best:
            raise ContentError(f"{where}: 표지 사진(cards.cover.photo)이 없고 대체 사진 목록에도 쓸 사진이 없어요 — 형식 3 표지는 사진이 꼭 있어야 해요"
                               "(python3 automation/fetch_photo.py 로 위키미디어에서 찾기)")
        c = best[0]
        cov.update({"photo": c["photo"], "credit": c["credit"], "photo_auto": True, **({"focus": c["focus"]} if c.get("focus") else {})})
    taken = {cov["photo"]}
    for ci in data["card_issues"]:
        if ci.get("photo") and ci["photo"] in taken:   # SPEC 3-3b — 표지와 같은 사진·한 호에 두 번은 막는다
            raise ContentError(f"{where}: cards.issues no={ci['no']} photo {ci['photo']} — 표지나 다른 소식 장과 같은 사진이에요. 장마다 다른 사진으로")
        if ci.get("photo"):
            if not (ROOT / ci["photo"]).exists():
                raise ContentError(f"{where}: cards.issues no={ci['no']} photo 파일이 없습니다 ({ci['photo']})")
            if not ci.get("credit"):
                raise ContentError(f"{where}: cards.issues no={ci['no']} 사진을 쓰면 credit(출처·라이선스)이 필요합니다")
            taken.add(ci["photo"])
    deep = cards.get("deep") or {}
    if deep.get("photo"):   # 04 장 사진(선택, 2026-12-24~ — 글만 있는 장은 삭막하다, 운영자 12/23)
        if deep["photo"] in taken:
            raise ContentError(f"{where}: cards.deep.photo {deep['photo']} — 다른 장과 같은 사진이에요. 장마다 다른 사진으로")
        if not (ROOT / deep["photo"]).exists() or not deep.get("credit"):
            raise ContentError(f"{where}: cards.deep.photo 는 파일과 credit(출처)이 함께 있어야 해요 ({deep['photo']})")
        taken.add(deep["photo"])
    by_no = {int(it["no"]): it for it in data["all_items"]}
    for ci in data["card_issues"]:
        if ci.get("photo"):
            continue
        pick = fetch_photo.story_photo(date_str, _story_photo_words(by_no[int(ci["no"])], ci), taken)
        if not pick:
            raise ContentError(f"{where}: cards.issues no={ci['no']} — 소식 장 사진을 자동으로 고르지 못했어요(대체 사진 목록이 비었나요?)")
        ci.update({"photo": pick["photo"], "credit": pick["credit"], "photo_auto": True, **({"focus": pick["focus"]} if pick.get("focus") else {})})
        taken.add(pick["photo"])


def boxes_due(date_str):
    """그날 정규 호에 넣기로 한 요일 칸(content 의 칸 이름)."""
    wd = parse_date(date_str).weekday()
    return [k for k, (day, since, *_) in WEEKDAY_BOXES.items() if day == wd and date_str >= since]


def box_notes(data):
    """요일 칸이 빠진 정규 호에 붙일 말(막지는 않는다). 비운 까닭을 {칸}_reason 에 적었으면 그 말을 그대로 알린다."""
    out = []
    for k in () if data.get("rewind") else boxes_due(str(data.get("date"))):
        name, shape = WEEKDAY_BOXES[k][2:]
        why = " ".join(str(data.get(f"{k}_reason") or "").split())
        if not data.get(k):
            out.append(f"↘ '{name}' 비움: {why}" if why else f"⚠ '{name}' 칸({k})이 비었다 — {shape}(RUNBOOK 3단계 표). 채울 게 없으면 {k}_reason 에 이유 한 줄")
    return out


def prepare(data, date_str):
    where = f"content/{date_str}.json"
    if data.get("date") != date_str:
        raise ContentError(f"{where}: date 필드({data.get('date')})가 파일명과 다릅니다")
    d = parse_date(date_str)
    fmt = 2 if "items" in data and "sections" not in data else 1
    data["format"] = fmt
    f3 = fmt == 2 and is_format3(data, date_str)
    data["format3"] = f3   # 형식 3(12/02~)도 format 은 2 — H PICK·items 꼴은 같고, 개수·필수 칸·카드가 다르다
    free = f3 and date_str >= PLAIN_FROM   # 12/24 호~ 결론 문장·질문 소제목·영향 줄을 강제하지 않는다(voice.py)
    for key in ("title", "subtitle", "lead", "observation", "big_issue", "question", "sections" if fmt == 1 else "items"):
        _need(data, key, where)

    if fmt == 1:
        three = _need(data, "three_lines", where)
        if len(three) != 3:
            raise ContentError(f"{where}: three_lines 는 정확히 3개여야 합니다")

    big = data["big_issue"]
    for key in ("tag", "paragraphs", "stat") + (() if f3 else ("takeaway",)) + (("why", "numbers") if fmt == 2 else ()):
        _need(big, key, f"{where} big_issue")
    if f3:
        ins = plain(str(big.get("insight") or "")).strip()
        if not ins and not free:
            raise ContentError(f"{where} big_issue: insight('왜 중요해?' 한 줄 — H PICK 장·메일에 나가요)가 없어요(형식 3, 2026-12-02~)")
        if len(ins) > INSIGHT_MAX:
            raise ContentError(f"{where} big_issue: insight {len(ins)}자 — {INSIGHT_MAX}자 이하 한 줄로")
        bh = big.get("heads")
        if not (free and not bh) and (not isinstance(bh, dict) or not all(str(bh.get(k) or "").strip() for k in ("what", "why"))):
            raise ContentError(f"{where} big_issue: heads({{\"what\": \"뭐가 막혀?\", \"why\": \"쿠팡은 왜 막아?\"}} — 그날 독자 질문 소제목)가 필요해요. "
                               "형식 3 은 '무슨 일이야?·왜 중요해?' 같은 고정 이름표를 쓰지 않아요(운영자 12/01)")
        if (data.get("cards") or {}).get("dive"):
            raise ContentError(f"{where}: 형식 3(2026-12-02~)엔 딥다이브 카드(cards.dive)를 쓰지 않습니다 — 카드는 v5 9장 하나")
        for k in ("briefs", "briefs_short_reason"):
            if data.get(k) not in (None, [], ""):
                raise ContentError(f"{where}: {k} — 형식 3(2026-12-02~)엔 한 줄 뉴스가 없어요. 짧은 소식은 items 06~10(2~3문장·출처 2곳)으로")
    if fmt == 2 and date_str >= TRENDS_FROM and not data.get("rewind"):
        tr = data.get("trends")
        if not isinstance(tr, list) or not TRENDS_MIN <= len(tr) <= TRENDS_MAX:
            raise ContentError(f"{where}: trends(제작 때 본 '흐름' 후보 {TRENDS_MIN}~{TRENDS_MAX}개 — 안장출근길·큰 소식·보도자료에서, "
                               "고른 자리 pick 또는 뺀 이유 why)가 필요해요(2026-11-28~, RUNBOOK 1-4 '깊이')")
        picked = set()   # 서로 다른 메인 자리(같은 자리를 두 후보가 가리키면 한 번 — PR #234 리뷰)
        for i, t in enumerate(tr):
            if not isinstance(t, dict) or not str(t.get("title") or "").strip():
                raise ContentError(f"{where} trends[{i}]: title(후보 소식 제목)이 필요해요")
            pick = str(t.get("pick") or "").strip()
            if pick:
                slots = [f"{n:02d}" for n in range(1, 11 if f3 else 6)]
                if pick not in slots:
                    raise ContentError(f"{where} trends[{i}]: pick 은 메인 자리 '01'(H PICK)~'{slots[-1]}' — 지금 {pick!r}")
                picked.add(pick)
            elif not str(t.get("why") or "").strip():
                raise ContentError(f"{where} trends[{i}] '{t['title']}': 고르지 않았으면 why(뺀 이유 한 줄)를 적어요")
        if len(picked) < TRENDS_PICKED:
            raise ContentError(f"{where}: trends 중 메인 5가지(서로 다른 자리)에 든 흐름 소식이 {len(picked)}개 — {TRENDS_PICKED}개 이상(오늘 사건만 다섯이면 하나를 흐름 소식으로)")
    if fmt == 2 and date_str >= PICK_PLUS_FROM and not data.get("rewind"):
        nxt = plain(str(big.get("next") or "")).strip()
        if not nxt and not free:
            raise ContentError(f"{where} big_issue: next('앞으로 어떻게 될까?' 1~2문장 — 다음 날짜·갈림길·조건)가 없어요(2026-11-27~, RUNBOOK '깊이')")
        if len(nxt) > NEXT_MAX:
            raise ContentError(f"{where} big_issue: next {len(nxt)}자 — {NEXT_MAX}자 이하 1~2문장")
        who = big.get("who")
        if free and not who:
            who = []
        elif not isinstance(who, list) or not 2 <= len(who) <= 3 or any(
                not isinstance(w, dict) or not str(w.get("label") or "").strip() or not str(w.get("text") or "").strip() for w in who):
            raise ContentError(f"{where} big_issue: who('누가 영향받나' 2~3줄 — [{{\"label\": \"🛒 장 보던 사람\", \"text\": \"…\"}}])가 필요해요(2026-11-27~)")
        for i, w in enumerate(who):
            if len(plain(str(w["text"]))) > WHO_TEXT_MAX:
                raise ContentError(f"{where} big_issue who[{i}]: text {len(plain(str(w['text'])))}자 — {WHO_TEXT_MAX}자 이하")
        heads = big.get("heads")
        if heads is not None and (not isinstance(heads, dict) or any(k not in ("what", "why") or not str(v).strip() for k, v in heads.items())):
            raise ContentError(f"{where} big_issue: heads 는 {{\"what\": \"독자 질문\", \"why\": \"독자 질문\"}} 꼴(선택)")
    _check_sources(big.get("sources"), f"{where} big_issue")
    if fmt == 2:
        if isinstance(big["why"], str):
            big["why"] = [big["why"]]
        if not 2 <= len(big["numbers"]) <= 3 or any(not n.get("value") or not n.get("label") for n in big["numbers"]):
            raise ContentError(f"{where} big_issue: numbers 는 value·label 을 갖춘 2~3개여야 합니다('숫자로 보면')")

    def _item_ok(it, w):
        for key in ("tag", "title", "body") if f3 else ("tag", "title", "body", "takeaway"):
            _need(it, key, w)
        _check_sources(it.get("sources"), w)

    items = []
    if fmt == 1:
        for si, sec in enumerate(data["sections"], 1):
            _need(sec, "label", f"{where} sections[{si}]")
            _need(sec, "title", f"{where} sections[{si}]")
            for it in _need(sec, "items", f"{where} sections[{si}]"):
                _item_ok(it, f"{where} sections[{si}] '{it.get('title', '?')}'")
                items.append(it)
    else:
        for it in data["items"]:
            _item_ok(it, f"{where} items '{it.get('title', '?')}'")
            if date_str >= DEEP_FROM and not data.get("rewind") and not f3:   # 형식 3 은 _format3_items 가 본다(02~05 깊게·06~10 짧게)
                w = f"{where} items '{it.get('title', '?')}'"
                n = len(plain(str(it.get("body") or "")))
                if n < DEEP_BODY_MIN:
                    raise ContentError(f"{w}: body {n}자 — 2026-11-27~ 02~05 는 4~6문장 {DEEP_BODY_MIN}자 이상(무슨 일 → 왜·배경 숫자 → 누가 어떻게 움직이나, "
                                       "RUNBOOK '깊이'). 업계 분석·대응은 한 기사에만 있어도 '~라는 분석이에요(매체)'처럼 밝히고 쓴다")
                ins = plain(str(it.get("insight") or "")).strip()
                if not ins:
                    raise ContentError(f"{w}: insight(해석 한 줄)가 없어요 — 2026-11-27~ 메일 '그래서 뭐가 달라져?' 상자는 생활 팁 대신 "
                                       "'업계·돈의 흐름에서 무엇이 바뀌나' 한 줄(RUNBOOK '깊이')")
                if len(ins) > INSIGHT_MAX:
                    raise ContentError(f"{w}: insight {len(ins)}자 — {INSIGHT_MAX}자 이하 한 줄로")
            items.append(it)
    if f3:
        _format3_items(items, where, free)
    elif len(items) != ITEMS[fmt]:
        what = "섹션 아이템은 모두 9개(빅이슈 01 + 02~10)" if fmt == 1 else "items 는 정확히 4개(H PICK 01 + 02~05)"
        raise ContentError(f"{where}: {what}여야 합니다. 지금 {len(items)}개")
    briefs = data.get("briefs") or []
    if fmt == 2:
        if len(briefs) > BRIEFS_MAX:
            raise ContentError(f"{where}: briefs(한 줄 뉴스)는 {BRIEFS_MAX}개 이하로 — 메인 5가지 + 한 줄 뉴스 {BRIEFS_MAX}개가 하루 분량입니다")
        for i, b in enumerate(briefs, 1):
            for key in ("title", "body", "source", "url"):
                _need(b, key, f"{where} briefs[{i}]")
        if date_str >= STRICT_FROM and not data.get("rewind"):
            _strict_checks(data, items, briefs, date_str, where, f3)
        todo = data.get("todo")
        if todo is not None and (not isinstance(todo, list) or len(todo) > TODO_MAX or not all(isinstance(x, str) and x.strip() for x in todo)):
            raise ContentError(f"{where}: todo(오늘 챙길 것)는 {TODO_MAX}줄 이하의 문장 목록이어야 합니다")

    if data.get("quiz") is not None:   # 금요일 '이번 주 퀴즈'(2026-11-27~, edith/quiz.py)
        from . import quiz as quiz_mod
        try:
            quiz_mod.check(data["quiz"], date_str, where, lambda day: (CONTENT_DIR / f"{day}.json").exists())
        except ValueError as e:
            raise ContentError(f"{where}: {e}")
    week = data.get("week_ahead")
    if week is not None:
        if date_str < WEEK_FROM:
            raise ContentError(f"{where}: week_ahead(이번 주 일정)는 {WEEK_FROM} 호부터 씁니다")
        if not isinstance(week, list) or not WEEK_LINES[0] <= len(week) <= WEEK_LINES[1]:
            raise ContentError(f"{where}: week_ahead(이번 주 일정)는 {WEEK_LINES[0]}~{WEEK_LINES[1]}줄 — "
                               '[{"day": "11/26(목)", "text": "한은 금통위, 올해 마지막 금리 결정"}]')
        for i, w in enumerate(week, 1):
            if not isinstance(w, dict) or not _WEEK_DAY.match(str(w.get("day", ""))) or not str(w.get("text", "")).strip():
                raise ContentError(f"{where} week_ahead[{i}]: day 는 '11/26(목)' 꼴, text 는 할 말 한 줄")
            if len(plain(w["text"])) > WEEK_TEXT:
                raise ContentError(f"{where} week_ahead[{i}]: text 는 {WEEK_TEXT}자 이하(지금 {len(plain(w['text']))}자)")

    # 번호: 빅이슈(H PICK)가 01, 나머지가 02~ (빅이슈를 목록에서 다시 반복하지 않는다)
    big["no"] = "01"
    for n, it in enumerate(items, 2):
        it["no"] = f"{n:02d}"

    data["vol"] = data.get("vol") or next_vol(date_str)
    data["weekday"] = weekday_ko(d)
    data["date_obj"] = d
    if date_str >= WEEKEND_WORD_FROM and data["weekday"] not in ("금", "토", "일"):   # 11/26 맺음말 '오늘 주말에'(목요일) — 운영자 점검 중 발견
        for path, text in [("question.closing", (data.get("question") or {}).get("closing", ""))] + [(f"todo[{i}]", t) for i, t in enumerate(data.get("todo") or [])]:
            if re.search(r"오늘\s*(이\s*)?주말", plain(str(text or ""))):
                raise ContentError(f"{where} {path}: '오늘 주말'이라고 썼는데 이 호는 {data['weekday']}요일이에요 — '이번 주말'처럼 고치기")
    data.setdefault("briefs", [])
    if f3 and date_str >= SENSE_FROM:   # 원고(견본)에 적힌 8 을 그대로 쓰지 않고 글자 수로 — 12/02~12/23 은 길이가 달라도 늘 8분이었다
        data["read_minutes"] = reading_minutes({**data, "all_items": [big] + items})
    data.setdefault("read_minutes", 8 if f3 else 7 if fmt == 1 or (date_str >= DEEP_FROM and not data.get("rewind")) else (5 if len(data["briefs"]) > 2 else 4))
    data.setdefault("emoji", "🧭")
    data.setdefault("keywords", [big["tag"]] + [it["tag"] for it in items[:4]])
    if "hero_title" not in data:
        # '토스가 이번엔, 새벽배송을 품었다고?' → 쉼표 뒤에서 줄바꿈
        t = data["title"]
        data["hero_title"] = t.replace(", ", ",\n", 1) if ", " in t else t
    data["items"] = items
    data["all_items"] = [big] + items

    data["card_issues"] = _card_issues(data, where)
    if f3:
        _format3_photos(data, date_str, where)
        data["today10"] = today_rows(data)
        long = [f"{r['no']} '{r['title']}'({len(r['title'])}자)" for r in data["today10"] if len(r["title"]) > TODAY_TITLE_MAX]
        if long:
            raise ContentError(f"{where}: 카드 '오늘의 10가지' 목록 줄이 길어요 — {', '.join(long)}. 그 소식에 short(목록 한 줄, "
                               f"{TODAY_TITLE_MAX}자 안 — 예 '자발적 이직 1년 새 30.2%↑')를 쓰세요")
    _series(data, where)
    if data.get("series") and data["card_issues"]:
        data["card_issues"][0]["series_label"] = data["series"]["label"]
    cards = data["cards"]
    if fmt == 2:
        deep = cards.get("deep") or {}
        _need(deep, "headline", f"{where} cards.deep")
        if free and deep.get("text"):   # 12/24 호~ 심층 장은 문단(text) — 요점은 선택
            deep.setdefault("points", [])
        pts = deep["points"] if free and deep.get("text") else _need(deep, "points", f"{where} cards.deep")
        if not (free and deep.get("text")) and not 2 <= len(pts) <= 3:
            raise ContentError(f"{where} cards.deep: points 는 2~3개여야 합니다('왜 중요해?' 요점)")
        if deep.get("chart") is not None:
            _chart(deep["chart"], f"{where} cards.deep.chart")
        if deep.get("ask") is not None:
            _ask(deep["ask"], f"{where} cards.deep.ask")
        _dive(data, where)
    _poll(data, where)
    cards.setdefault("cover", {})
    cards["cover"].setdefault("title", data["hero_title"])
    if not cards["cover"].get("keyword"):
        # 표지 핵심어 기본값: hero_title 의 ==강조== 첫 단어, 없으면 첫 카드의 큰 숫자
        m = re.search(r"==(.+?)==", data["hero_title"])
        first = data["card_issues"][0]
        cards["cover"]["keyword"] = m.group(1) if m else (first.get("number") or first["compare"]["to"]["value"])
    if cards["cover"].get("photo") and not (ROOT / cards["cover"]["photo"]).exists():
        raise ContentError(f"{where}: cards.cover.photo 파일이 없습니다 ({cards['cover']['photo']})")
    if cards["cover"].get("photo") and not cards["cover"].get("credit"):
        raise ContentError(f"{where}: 표지 사진을 쓰면 cards.cover.credit(출처·라이선스)이 필요합니다")
    if cards["cover"].get("photo") and (why := cover_photo_problem(cards["cover"]["photo"], card_height(date_str))):
        raise ContentError(f"{where}: {why}")
    cta = cards.setdefault("cta", {})
    cta.setdefault("kick", "오늘의 저장각")
    cta.setdefault("headline", data["question"]["text"])
    cta.setdefault("sub", "하나만 알아둬도 대화가 달라져요.")
    cta.setdefault("pill", "팔로우 + 저장해두기")

    problems = []
    _len_check(cards["cover"]["title"], CARD_LIMITS["cover_title"], "cards.cover.title(없으면 hero_title)", problems)
    if not f3:   # 카드 v5 표지엔 핵심어 칸이 없다
        _len_check(cards["cover"]["keyword"], CARD_LIMITS["keyword"], "cards.cover.keyword(없으면 hero_title 의 ==강조==)", problems)
    cov = cards["cover"]
    from .cards import COVER_H_FROM
    if cov.get("photo") and not data.get("rewind") and not f3 and date_str >= COVER_H_FROM and not str(cov.get("say") or "").strip():
        problems.append("cards.cover.say 가 없다 — 사진 표지 H 혼잣말 14자 이하를 쓴다(RUNBOOK 2-0 ⑥ 재미 점검: 독자가 제목 보고 속으로 할 말)")
    from .cards import MASCOT_SAY_FROM
    if not cov.get("photo") and not data.get("rewind") and not f3 and date_str >= MASCOT_SAY_FROM and not str(cov.get("say") or "").strip():
        problems.append("cards.cover.say 가 없다 — 사진 없는 표지도 큰 말풍선은 H 혼잣말 14자 이하(용어 keyword 는 작은 스티커로 간다, "
                        "운영자 피드백 장부 #1 — 11/23 '증안펀드')")
    if (cov.get("say") or cov.get("pose")) and not f3:   # 사진 표지 H 혼잣말(2026-11-24~ cards.COVER_H_FROM) — 숫자는 표지 제목에 있는 것만
        from .cards import COVER_SAY_MAX, _COVER_H_POSES
        _len_check(cov.get("say") or "", COVER_SAY_MAX, "cards.cover.say(H 혼잣말)", problems)
        stray = [n for n in re.findall(r"\d[\d,.]*", plain(cov.get("say") or "")) if n not in plain(cov["title"])]
        if stray:
            problems.append(f"cards.cover.say: 표지 제목에 없는 숫자 {', '.join(stray)} — 혼잣말은 반응만, 사실·숫자는 제목에")
        if cov.get("pose") and cov["pose"] not in _COVER_H_POSES:
            problems.append(f"cards.cover.pose: '{cov['pose']}' 는 3D H 자세가 아니다 — {', '.join(_COVER_H_POSES)}")
    from .cards import COVER_POSE_ROTATE_FROM, PICK_LABEL_FROM, _COVER_H_POSES as _poses, cover_h_pose
    if cov.get("photo") and not data.get("rewind") and not f3 and date_str >= COVER_POSE_ROTATE_FROM:
        prev = _previous_cover(date_str)
        if prev and prev[1] == cover_h_pose(cov, date_str, data.get("hero_title", "")):
            problems.append(f"cards.cover.pose: 표지 H 자세 '{prev[1]}' 가 지난 호({prev[0]})와 같다 — 피드에서 두 장이 한 장처럼 보인다. "
                            f"다른 자세를 pose 로 고른다({', '.join(p for p in _poses if p != prev[1])}) — 운영자 피드백 장부 #1")
    problems += card_repeat_problems(data, date_str)
    problems += sense_problems(data) + voice.problems(data) + claims.problems(data)
    for i, it in enumerate(data["card_issues"], 1):
        w = f"cards.issues[{i}]"
        if f3 and not free and not it.get("compare") and not str(it.get("number_label") or "").strip():
            problems.append(f"{w}.number_label 이 없다 — 큰 숫자 '{it.get('number', '')}' 바로 밑 '무엇의 숫자인지' 한 줄(22자 이하) — 카드 v5 는 모든 소식 장에 나간다")
        elif (it.get("accent") and not it.get("compare") and not data.get("rewind") and not cards.get("dive")
                and date_str >= PICK_LABEL_FROM and not str(it.get("number_label") or "").strip()):
            problems.append(f"{w}.number_label 이 없다 — H PICK 큰 숫자 '{it.get('number', '')}' 바로 밑 '무엇의 숫자인지' 한 줄(22자 이하, "
                            "예 '삼성전자 주당 분기 배당금'·'한국은행 기준금리') — 숫자만 덩그러니면 1초 안에 안 읽힌다(운영자 피드백 장부 #2)")
        if "number" in it:
            _len_check(it["number"], CARD_LIMITS["number"], f"{w}.number", problems)
        _len_check(it["headline"], CARD_LIMITS["headline"], f"{w}.headline", problems)
        _len_check(it["body"], CARD_BODY_PLAIN if free else CARD_LIMITS["body"], f"{w}.body", problems)
        if it.get("takeaway"):
            _len_check(it["takeaway"], CARD_LIMITS["takeaway"], f"{w}.takeaway", problems)
        problems += card_rule_problems(it, data.get("date", ""), w)
        problems += _icon_problems(it, data, date_str, w)
        for j, m in enumerate(it.get("metrics") or [], 1):
            _len_check(m["value"], CARD_LIMITS["metric_value"], f"{w}.metrics[{j}].value", problems)
            _len_check(m["label"], CARD_LIMITS["metric_label"], f"{w}.metrics[{j}].label", problems)
        if it.get("ask"):
            _len_check(it["ask"], CARD_LIMITS["ask"], f"{w}.ask", problems)
        if it.get("number_label"):
            _len_check(it["number_label"], CARD_LIMITS["number_label"], f"{w}.number_label", problems)
        if it.get("send_to") and not f3:
            _len_check(it["send_to"], CARD_LIMITS["send_to"], f"{w}.send_to", problems)
    _len_check(cta["headline"], CARD_LIMITS["cta_headline"], "cards.cta.headline(없으면 question.text)", problems)
    _len_check(data["observation"], CARD_LIMITS["observation"], "observation(관찰 카드)", problems)
    if fmt == 2:
        _len_check(cards["deep"]["headline"], CARD_LIMITS["deep_headline"], "cards.deep.headline", problems)
        if free and cards["deep"].get("text"):
            n = len(plain(" ".join(cards["deep"]["text"]) if isinstance(cards["deep"]["text"], list) else str(cards["deep"]["text"])))
            if not DEEP_TEXT_RANGE[0] <= n <= DEEP_TEXT_RANGE[1]:
                problems.append(f"cards.deep.text(심층 장 글, 문단 1~3개)가 {n}자 — {DEEP_TEXT_RANGE[0]}~{DEEP_TEXT_RANGE[1]}자")
        for i, pt in enumerate(cards["deep"].get("points") or [], 1):
            _len_check(pt, CARD_LIMITS["deep_point"], f"cards.deep.points[{i}]", problems)
        if cards["deep"].get("ask"):
            _len_check(cards["deep"]["ask"], CARD_LIMITS["ask"], "cards.deep.ask", problems)
        dv = cards.get("dive")
        if dv:
            if dv.get("by"):
                _len_check(dv["by"], CARD_LIMITS["dive_by"], "cards.dive.by", problems)
            for i, st in enumerate(dv["steps"], 1):
                w = f"cards.dive.steps[{i}]"
                _len_check(st["q"], CARD_LIMITS["dive_q"], f"{w}.q", problems)
                _len_check(st["say"], CARD_LIMITS["dive_say"], f"{w}.say", problems)
                if st.get("label"):
                    _len_check(st["label"], CARD_LIMITS["dive_label"], f"{w}.label", problems)
                if st.get("box"):
                    _len_check(st["box"]["title"], CARD_LIMITS["dive_box_title"], f"{w}.box.title", problems)
                    _len_check(st["box"]["text"], CARD_LIMITS["dive_box_text"], f"{w}.box.text", problems)
                if st.get("stat"):
                    _len_check(st["stat"]["value"], CARD_LIMITS["dive_stat_value"], f"{w}.stat.value", problems)
                    _len_check(st["stat"]["label"], CARD_LIMITS["dive_stat_label"], f"{w}.stat.label", problems)
                for j, pt in enumerate(st.get("points") or [], 1):
                    _len_check(pt, CARD_LIMITS["dive_point"], f"{w}.points[{j}]", problems)
            _len_check(dv["verdict"]["text"], CARD_LIMITS["dive_verdict"], "cards.dive.verdict.text", problems)
        for j, n in enumerate(big["numbers"], 1):
            _len_check(n["value"], CARD_LIMITS["metric_value"], f"big_issue.numbers[{j}].value", problems)
            _len_check(n["label"], CARD_LIMITS["metric_label"], f"big_issue.numbers[{j}].label", problems)
        for i, b in enumerate(data["briefs"], 1):
            _len_check(b["title"], CARD_LIMITS["brief_title"], f"briefs[{i}].title", problems)
            _len_check(b["body"], CARD_LIMITS["brief_body"] if date_str >= BRIEFS_FROM else BRIEF_BODY_OLD,
                       f"briefs[{i}].body", problems)
        for i, x in enumerate(data.get("todo") or [], 1):
            _len_check(x, CARD_LIMITS["todo"], f"todo[{i}](오늘 챙길 것)", problems)
    if data.get("poll"):
        _len_check(data["poll"]["question"], CARD_LIMITS["poll_question"], "poll.question", problems)
        for j, o in enumerate(data["poll"]["options"], 1):
            _len_check(o, CARD_LIMITS["poll_option"], f"poll.options[{j}]", problems)
    if data.get("poll_result"):
        _len_check(data["poll_result"].get("comment", ""), CARD_LIMITS["poll_comment"], "poll_result.comment", problems)
    for i, p in enumerate(data.get("lead_points") or [], 1):
        _len_check(p["title"], CARD_LIMITS["lead_point_title"], f"lead_points[{i}].title", problems)
        _len_check(p["text"], CARD_LIMITS["lead_point_text"], f"lead_points[{i}].text", problems)
    if problems:
        raise ContentError("글자 수·카드 글 점검:\n  - " + "\n  - ".join(problems))
    return data
