"""문장 점검 — 토스 라이팅 8원칙을 뉴스레터·카드·캡션에 옮긴 것(2026-10-03, 토스·머니그라피 레퍼런스 조사).

토스는 모든 문구를 '군더더기 빼기 · 빈 문장 빼기 · 핵심만 · 쉬운 말 · 강요 대신 제안 · 모두에게 통하는 말 · 숨은 감정 ·
다음 화면 예고' 8원칙과 해요체·능동형으로 쓴다(automation/references.md '토스·머니그라피 심층').
이 중 기계로 잡을 수 있는 것만 경고한다 — 빌드를 막지 않는다. 제작 세션이 경고를 보고 문장을 고친다.

  군더더기   기사 요약체('~것으로 나타났다', '~에 따르면'(캡션·카드)), '다양한', '되어지다'
  해요체     '~습니다/~니다' 로 끝나는 문장
  강요 대신 제안   '놓치지 마세요', '반드시', '지금 바로', '충격', '!!'
  핵심만     한 문장이 너무 길면(카드 50자·본문 80자) 둘로
  쉬운 말    풀이 없는 금융·정책 약어(예 DSR → '대출 한도 규제(DSR)') — 브랜드 이름(CU·SKT 등)은 그대로 둔다
"""
import re

from .common import plain

STYLE_FROM = "2026-10-06"   # E2 편집 개편과 같은 날 시작(같은 '문장' 변수로 묶는다)
MAX_LINES = 8

# 처음 나올 때 풀어 써야 하는 금융·정책 약어(브랜드·회사 이름은 넣지 않는다 — 그건 이름이라 풀 게 없다).
JARGON = {"DSR", "DTI", "LTV", "ETF", "ETN", "ELS", "ISA", "IRP", "CMA", "MMF", "CPI", "PPI", "GDP", "PER", "PBR", "ROE", "EPS",
          "IPO", "PF", "FOMC", "CBDC", "STO", "ESG", "LNG", "VPN", "APR", "APY", "RWA", "SaaS", "B2B", "B2C", "D2C", "MAU", "DAU",
          "ARPU", "GMV", "KPI", "OKR", "TDF", "CDS", "REITs", "BNPL", "PG", "VAN", "OTA", "LLM", "GPU", "NPU", "HBM"}

_WEED = [
    (re.compile(r"것으로 (나타났|알려졌|전해졌|조사됐|집계됐|분석됐|보인다|예상된다|파악됐)"), "기사 요약체 — 사실을 바로 말하세요('~래요/~예요')"),
    (re.compile(r"다양한"), "'다양한' — 무엇이 몇 가지인지 구체적으로"),
    (re.compile(r"되어지|되어진|되어져"), "이중 피동 — '~돼요/~됐어요'"),
    (re.compile(r"할 수 있을 것으로|하는 것이 (중요|필요)"), "빈 문장 — 핵심만 남기세요"),
]
_WEED_SOCIAL = [(re.compile(r"에 따르면"), "'~에 따르면' — 캡션·카드는 입말로('~래요'), 출처는 출처 칸에")]
_FORCE = [(re.compile(p), why) for p, why in [
    (r"놓치지 마", "강요 — 제안으로('~해 보면 좋아요')"),
    (r"반드시", "강요 — 이유를 말하고 제안으로"),
    (r"지금 바로", "재촉 — 빼도 뜻이 같아요"),
    (r"충격", "겁주기·낚시 단어"),
    (r"!!", "느낌표 겹침"),
]]
_FORMAL = re.compile(r"[가-힣]+니다(?=[.!?)\s]|$)")
_SENT = re.compile(r"[^.?!\n]+[.?!]?")
_ACRONYM = re.compile(r"(?<![A-Za-z0-9])([A-Za-z0-9]{2,5})(?![A-Za-z0-9])")


def _texts(d):
    """(위치, 글, 종류) — 종류: card(카드·제목) / body(뉴스레터 본문) / social(캡션)."""
    out = [("제목", d.get("title"), "card"), ("부제", d.get("subtitle"), "body"), ("에디터 H 노트", d.get("lead"), "body"),
           ("H의 한 줄", d.get("observation"), "obs")]
    big = d.get("big_issue") or {}
    out += [(f"H PICK 무슨 일이야 {i}", p, "body") for i, p in enumerate(big.get("paragraphs") or [], 1)]
    why = big.get("why") or []
    out += [(f"H PICK 왜 중요해 {i}", p, "body") for i, p in enumerate([why] if isinstance(why, str) else why, 1)]
    out.append(("H PICK 그래서", big.get("takeaway"), "body"))
    for it in d.get("items") or []:
        t = plain(it.get("title") or "")[:14]
        out += [(f"'{t}' 본문", it.get("body"), "body"), (f"'{t}' 그래서", it.get("takeaway"), "body")]
    for b in d.get("briefs") or []:
        out.append((f"한 줄 뉴스 '{plain(b.get('title') or '')[:14]}'", f"{b.get('title', '')} {b.get('body', '')}", "body"))
    cards = d.get("cards") or {}
    for i, it in enumerate(cards.get("issues") or [], 1):
        out += [(f"카드 {i} 제목", it.get("headline"), "card"), (f"카드 {i} 본문", it.get("body"), "card"),
                (f"카드 {i} 그래서", it.get("takeaway"), "card")]
    deep = cards.get("deep") or {}
    out += [(f"심층 카드 요점 {i}", p, "card") for i, p in enumerate(deep.get("points") or [], 1)]
    dive = cards.get("dive") if isinstance(cards.get("dive"), dict) else {}
    for i, st in enumerate(dive.get("steps") or [], 1):   # 딥다이브 질문 장(2026-11-04~ 연재 날)
        if isinstance(st, dict):
            out += [(f"딥다이브 {i} 질문", st.get("q"), "card"), (f"딥다이브 {i} 해석", st.get("say"), "card"),
                    (f"딥다이브 {i} 개념 상자", (st.get("box") or {}).get("text") if isinstance(st.get("box"), dict) else None, "card")]
            out += [(f"딥다이브 {i} 요점 {j}", p, "card") for j, p in enumerate(st.get("points") or [], 1) if isinstance(p, str)]
    out.append(("H의 판정", (dive.get("verdict") or {}).get("text") if isinstance(dive.get("verdict"), dict) else None, "card"))
    ig = d.get("instagram") or {}
    out += [("인스타 캡션", ig.get("caption"), "social"), ("인스타 질문", ig.get("ask"), "social")]
    return [(w, plain(str(t)).replace("\n", " ").strip(), k) for w, t, k in out if t]


def _clip(text, m, width=18):
    a, b = max(0, m.start() - 6), min(len(text), m.end() + width - 6)
    return ("…" if a else "") + text[a:b] + ("…" if b < len(text) else "")


FIRST_LINE_KEYWORD_FROM = "2026-12-04"   # 이 날짜 호부터 핵심어(hashtags 첫째)를 캡션 첫 줄에서 찾는다
FOLD = 125   # 인스타 캡션이 '더 보기' 전에 보여 주는 대략의 글자 수


def caption_keyword(d):
    """캡션 첫 화면('더 보기' 전 약 125자)에 오늘 핵심어(해시태그 앞 3개)가 있는가 — 없으면 경고 한 줄.
    2026-10-09 운영자 공유 자료: 인스타 대표(Mosseri)는 해시태그가 도달을 늘리는 수단이 아니라 분류용이라 했고(2025-12 부터 5개 제한),
    검색은 이름·소개글·캡션 글을 읽는다 — 핵심어는 해시태그 나열 대신 첫 문장에 자연스럽게."""
    ig = d.get("instagram") or {}
    tags = [t for t in (re.sub(r"\s+", "", plain(str(t)).lstrip("#")) for t in (ig.get("hashtags") or [])[:3]) if t]
    head = plain(ig.get("caption") or "")[:FOLD]
    if not tags or not head:
        return []
    compact = re.sub(r"\s+", "", head)
    words = re.findall(r"[0-9A-Za-z]+|[가-힣]+", head)
    if str(d.get("date", ""))[:10] >= FIRST_LINE_KEYWORD_FROM:
        # 운영자 12/03 공유 자료(hannnalap '인스타 치트키 3대장' ② 캡션 첫 줄 = 키워드) — 알고리즘이 첫 줄의 키워드로 보낼 사람을 고른다
        first = re.sub(r"\s+", "", plain(ig.get("caption") or "").strip().split("\n")[0])
        if tags[0] not in first:
            return [f"인스타 캡션: 첫 줄에 오늘 핵심어 '{tags[0]}'(hashtags 첫째)가 없어요 — 첫 줄에 '누가 + 핵심어'로(RUNBOOK '표지 3대장' ②)"]
        return []
    if any(t in compact or any(len(w) > 1 and w in t for w in words) for t in tags):
        return []
    return [f"인스타 캡션: 첫 {FOLD}자('더 보기' 전)에 오늘 핵심어({', '.join(tags)})가 없어요 — 검색에 걸리게 첫 줄이나 둘째 문장에 자연스럽게"]


def _rest_day(date):
    """주말·공휴일(holidays_kr.json) — 안장출근길이 쉬고 확인된 소식이 적은 날."""
    import datetime as _dt
    import json as _json
    from .common import AUTOMATION
    try:
        day = _dt.date.fromisoformat(date)
    except ValueError:
        return False
    if day.weekday() >= 5:
        return True
    data = _json.loads((AUTOMATION / "holidays_kr.json").read_text(encoding="utf-8"))
    return any(date in v for k, v in data.items() if not k.startswith("_") and isinstance(v, dict))


def brief_check(d):
    """짧게 읽는 소식(2026-10-16~): 5개, 소식마다 본문 2문장 이상·숫자 1개 이상 — 한 문장짜리면 독자에겐 '5가지 호'로 보인다(10/15 운영자)."""
    from .content import BRIEFS_FROM, BRIEFS_TARGET
    if str(d.get("date", ""))[:10] < BRIEFS_FROM:
        return []
    from .content import BRIEFS_MIN_OK
    briefs = d.get("briefs") or []
    # 주말·공휴일은 확인된 소식이 적어 RUNBOOK 이 3개까지 허용한다(Codex 리뷰) — 평일만 5개를 요구
    need = BRIEFS_MIN_OK if _rest_day(str(d.get("date", ""))[:10]) else BRIEFS_TARGET
    # STRICT_FROM 부터는 content.prepare 가 개수 부족을 막는다(사유를 적은 날만 통과) — 여기선 그 전 호만 알린다
    from .content import STRICT_FROM
    short = len(briefs) < need and str(d.get("date", ""))[:10] < STRICT_FROM
    out = [f"짧게 읽는 소식 {len(briefs)}개 — {need}개 이상 채우세요(평일엔 안장출근길 남은 헤드라인에서)"] if short else []
    for b in briefs:
        body = b.get("body") or ""
        if not re.search(r"\d", body):   # 본문(2~3문장)에 숫자 — 제목에만 있으면 안 된다(Codex 리뷰)
            out.append(f"짧게 읽는 소식 '{plain(b.get('title') or '')[:14]}': 숫자가 없어요 — 원 기사에서 숫자 1개를 더하세요")
        # '주요·필요'의 '요'는 문장 끝이 아니다. 굵게(**…**)·닫는 따옴표가 마침표 뒤에 와도 문장 끝으로 센다(Codex 리뷰)
        n = len([s for s in re.split(r"[.!?][\"'”’」』)\]]*\s+", plain(body).strip()) if s.strip()])
        if not 2 <= n <= 3:   # 2~3문장 — 넘치면 '짧게'가 아니다. 숫자 점검과 따로 본다(한쪽이 다른 쪽을 가리지 않게 — Codex 리뷰)
            out.append(f"짧게 읽는 소식 '{plain(b.get('title') or '')[:14]}': 본문이 {n}문장 — 2~3문장(무엇이·얼마나·언제)으로")
    return out


def todo_check(d):
    """오늘 챙길 것(2026-10-16~): content.todo 3줄을 직접 쓰게 — 없으면 결론 문장 앞 3개로 채워져 길고 겹친다."""
    from .content import TODO_FROM, TODO_MAX
    if str(d.get("date", ""))[:10] < TODO_FROM or d.get("rewind") or d.get("format") != 2 or d.get("format3"):
        return []   # 형식 3(12/02~)은 할 일이 있는 날만 0~3줄 — 비워도 된다(자동으로 채우지 않는다)
    todo = [x for x in d.get("todo") or [] if str(x).strip()]
    if not todo:
        return ["오늘 챙길 것(todo)이 없어 결론 문장 앞 3개로 채웠어요 — 10가지 중 오늘 할 일 3줄(마감·신청·확인, 40자 안)을 직접 쓰세요"]
    if len(todo) < TODO_MAX:   # 1~2줄만 쓴 것도 알린다(Codex 리뷰)
        return [f"오늘 챙길 것(todo)이 {len(todo)}줄 — {TODO_MAX}줄을 채우세요(10가지 중 오늘 할 일)"]
    return []


SHARE_FROM = "2026-10-10"   # E6 — 이 날부터 데일리 호는 instagram.share_to 를 쓴다
_BROAD_WHO = {"친구", "지인", "모두", "여러분", "누구나", "가족", "사람", "주변 사람"}


def share_check(d):
    """instagram.share_to(누구에게 보낼지) — 비었거나 너무 넓으면 경고 한 줄. E6 기간(SHARE_FROM~site.SHARE_UNTIL)만."""
    from .site import SHARE_UNTIL
    if not SHARE_FROM <= str(d.get("date", ""))[:10] <= SHARE_UNTIL:
        return []
    who = plain((d.get("instagram") or {}).get("share_to") or "").strip()
    if not who:
        return ["인스타 share_to 가 비었어요 — 이 소식이 꼭 필요한 사람(예: '프리랜서 친구', '청약 준비하는 친구')을 적으세요"]
    if who in _BROAD_WHO or len(who) > 14:
        return [f"인스타 share_to '{who}' — 너무 넓거나 길어요. 이 소식이 꼭 필요한 사람을 2~14자로 콕 집어 주세요"]
    return []


# 한 호 안에서 같은 회사·주제를 두 칸에 쓰지 않는다 — 10/16 회고: 스타벅스가 H PICK(e-프리퀀시)과 짧은 소식 08(에스프레소 런)에 함께 나가
# '10가지'가 9가지로 보였다. 칸마다 tag(주제 이름, 짧은 소식은 제목의 주어)의 낱말이 다른 칸의 제목·태그에 또 나오면 알린다. 흔한 낱말·날짜는 뺀다(같은 소식이 아니어도 나온다).
REPEAT_FROM = "2026-10-19"
_TOPIC_STOP = {"AI", "정부", "시장", "서비스", "가격", "금리", "매출", "실적", "투자", "고객", "혜택", "국내", "해외", "신청", "출시", "확대",
               "소비", "소비자", "이용자", "기업", "오늘", "내일", "이번", "지난", "올해", "내년", "청년", "직장인", "연말", "주식", "대출",
               "은행", "카드", "서울", "정책", "지원", "할인", "인상", "인하", "전망", "발표", "분기", "물가", "세금",
               "연휴", "명절", "주말", "날씨", "일정", "정보", "소식", "뉴스", "기간", "마감", "시작", "기준", "최대", "무료", "이번주", "다음주"}
_TOPIC_WORD = re.compile(r"[가-힣A-Za-z0-9]{2,}")
_TOPIC_TAIL = re.compile(r"(?:으로|에서|까지|부터|이라|에게|이|가|을|를|은|는|에|의|도|로|와|과|만)$")
_TOPIC_NUM = re.compile(r"\d+(?:월|일|년|주|분기|차|시|만|억|원|개|명|곳|배)?")  # '10월'·'2차'·'16일' — 날짜·숫자는 주제가 아니다


def _tokens(text):
    """낱말 그대로와 끝의 조사 하나를 뗀 것 둘 다('카카오뱅크가' → '카카오뱅크', '11번가가' → '11번가' — '11번가' 자체도 남는다)."""
    out = set()
    for w in _TOPIC_WORD.findall(plain(text or "")):
        out |= {w, _TOPIC_TAIL.sub("", w) if len(w) > 2 else w}
    return out


def _topic_words(words):
    return {w for w in words if len(w) >= 2 and w not in _TOPIC_STOP and not _TOPIC_NUM.fullmatch(w)}


def _subject(title):
    """짧은 소식엔 태그가 없어 제목 첫 낱말(주어 — '스타벅스가', '이마트24가')을 주제 이름으로 본다(조사를 뗀 것과 그대로 둘 다).
    조사를 떼면 흔한 말·날짜인 주어('정부가'·'오늘은'·'은행이')는 아예 뺀다."""
    first = _TOPIC_WORD.findall(plain(title or ""))[:1]
    if not first:
        return set()
    bare = _TOPIC_TAIL.sub("", first[0]) if len(first[0]) > 2 else first[0]
    return set() if bare in _TOPIC_STOP or _TOPIC_NUM.fullmatch(bare) else {first[0], bare}


def _mentions(word, tokens):
    """한글 낱말은 붙여 쓴 합성어('카카오뱅크')까지, 영문·숫자 약칭은 낱말 전체로만('KT' 와 'KTX' 는 다르다)."""
    if re.fullmatch(r"[가-힣]+", word):
        return any(t.startswith(word) for t in tokens)
    return any(t.lower() == word.lower() for t in tokens)


def repeat_check(d):
    """같은 회사·주제가 두 칸(H PICK·메인 02~05·짧은 소식 06~10)에 나오면 칸 쌍마다 한 번 알린다 — 뒤 칸을 바꾸라고(REPEAT_FROM~, 경고만)."""
    if str(d.get("date", ""))[:10] < REPEAT_FROM:
        return []
    big, items = d.get("big_issue") or {}, d.get("items") or []
    slots = [("H PICK", big.get("tag", ""), d.get("title", ""))]
    slots += [(f"{n:02d}", it.get("tag", ""), it.get("title", "")) for n, it in enumerate(items, 2)]
    slots += [(f"{n:02d}", "", b.get("title", "")) for n, b in enumerate(d.get("briefs") or [], 2 + len(items))]
    # 태그는 이름이라 조사를 떼지 않는다('11번가'), 짧은 소식은 제목의 주어로
    words = [_topic_words(_TOPIC_WORD.findall(plain(tag))) if tag else _topic_words(_subject(title)) for _, tag, title in slots]
    tokens = [_tokens(title) | _tokens(tag) for _, tag, title in slots]  # 제목이 태그를 풀어 써도 태그끼리 견준다
    out = []
    for i in range(len(slots)):
        for j in range(i + 1, len(slots)):
            hit = sorted(w for w in words[i] if _mentions(w, tokens[j])) or sorted(w for w in words[j] if _mentions(w, tokens[i]))
            if hit:
                a, b = slots[i][0], slots[j][0]
                out.append(f"{a}·{b} 두 칸에 '{hit[0]}' — 한 호에선 같은 회사·주제를 한 칸에만(10/16 회고). {b} 자리에 다른 소식을")
    return out


# 원문(1차 자료) 출처 — 2026-10-22 운영자 '기사 소스가 부족하다': 정규 11호 메인·H PICK 55건이 모두 기사 출처, 원문 0건.
# 허용 도메인을 연 뒤(같은 날) H PICK 출처에 정부·기관 주소가 하나도 없으면 알린다(경고만 — 회사 소식처럼 원문이 없는 이야기도 있다).
PRIMARY_FROM = "2026-10-23"
# 2026-11-17~ 거래소·공시·협회 통계도 원문으로 센다(11/04 회고 — 놓친 H PICK 넷이 한국거래소·예탁결제원 발표, SEC 제출 실적, 수입차협회 등록 통계였다).
PRIMARY_HOSTS = ("korea.kr", "go.kr", "bok.or.kr", "fss.or.kr", "kosis.kr", "kdi.re.kr",   # 정부·기관 주소(fetch_releases 도 쓴다)
                 "krx.co.kr", "ksd.or.kr", "seibro.or.kr", "sec.gov", "kaida.co.kr")      # 거래소(KIND 포함)·예탁결제원·SEC 공시·수입차협회


# 2026-11-20~ 회사 공식 발표(뉴스룸·IR·보도자료 페이지)도 원문으로 센다 — 11/18 H PICK 이 'NVIDIA 뉴스룸'(nvidianews.nvidia.com)을 읽어 출처에 넣었는데
# 성과표 'H PICK 원문'이 ×였다(주소 목록에 회사 주소가 없어서). 회사 주소는 끝이 없어 목록으로 못 담으니 출처 이름이 공식 발표임을 밝히고
# 주소가 기사 모음(포털·통신사)이 아닐 때만 센다. 이름 예: 'NVIDIA 뉴스룸'·'카카오뱅크 보도자료'·'Anthropic 공식 발표'·'삼성전자 IR'.
# 2026-12-27~ 회사가 자기 사이트에 낸 채용 공고도 원문이다(12/26 H PICK 오픈AI 채용 — 공고가 공개돼 있었다). 채용 포털은 세지 않는다.
OFFICIAL_NAME = re.compile(r"(뉴스룸|newsroom|보도자료|발표문|공식\s*(발표|블로그|공지)|\bIR\b|투자자\s*정보|공시|채용\s*공고)", re.I)
NOT_OFFICIAL_HOSTS = ("naver.com", "daum.net", "kakao.com", "google.com", "nate.com", "yna.co.kr", "newsis.com", "news1.kr",
                      "youtube.com", "x.com", "twitter.com", "facebook.com", "instagram.com", "threads.net", "tistory.com", "brunch.co.kr",
                      "saramin.co.kr", "jobkorea.co.kr", "wanted.co.kr", "incruit.com", "jobplanet.co.kr", "linkedin.com")


def _host(url):
    return re.sub(r"^https?://", "", str(url or "").strip()).split("/")[0].split(":")[0].lower()


def is_primary(url, name=None):
    host = _host(url)
    if any(host == h or host.endswith("." + h) for h in PRIMARY_HOSTS):
        return True
    return bool(name and host and "." in host and OFFICIAL_NAME.search(str(name))
                and not any(host == h or host.endswith("." + h) for h in NOT_OFFICIAL_HOSTS))


def _src_primary(s):
    return isinstance(s, dict) and is_primary(s.get("url"), s.get("name"))


def pick_primary_reason(d):
    """H PICK 에 원문이 없을 때 그 이유 한 줄(content `pick_primary_reason`) — 문자열이 아니면 ''."""
    raw = d.get("pick_primary_reason")
    return raw.strip() if isinstance(raw, str) else ""


def primary_check(d):
    if str(d.get("date", ""))[:10] < PRIMARY_FROM:
        return []
    srcs = (d.get("big_issue") or {}).get("sources") or []
    if any(_src_primary(s) for s in srcs) or pick_primary_reason(d):
        return []
    return ["원문: H PICK 출처에 원문(보도자료·통계·공시 — 정부·기관·거래소 주소, 또는 회사 뉴스룸·IR·보도자료)이 없어요. 발표에서 나온 이야기면 "
            "`python3 automation/fetch_releases.py --grep 핵심어` 로, 상장사 실적·투자·합병이면 `python3 automation/fetch_disclosure.py 회사이름` 으로 DART 공시 본문을 읽어 출처 1건으로(이름 '{회사} 공시(DART)', 2026-11-26~ 키 없이 읽힌다), 그 밖의 회사 소식은 그 회사 뉴스룸·IR 을 직접 읽어 출처 1건으로(이름에 '뉴스룸'·'보도자료'·'IR'). "
            "원문이 정말 없으면 pick_primary_reason 에 찾아본 곳 한 줄(2026-11-21~ 없으면 빌드가 막힌다)"]


def original_hint(d):
    """H PICK 원문을 못 찾았다고 적었는데(pick_primary_reason) 그 회사 뉴스룸 읽는 법을 이미 아는 경우 — 한 번 더 찾아보라고 알린다(막지 않음).
    2026-12-27: 최근 7호 가운데 '찾지 못해'로 나간 다섯 중 넷은 공개돼 있었다(신세계·카카오·무신사·오픈AI)."""
    if not pick_primary_reason(d) or d.get("rewind"):
        return []
    import find_original
    big = d.get("big_issue") or {}
    rooms = find_original.known(" ".join(str(x or "") for x in (big.get("title"), d.get("title"))))
    return [f"원문: {r['label']} 은(는) " + ("`python3 automation/find_original.py " + r["names"][0] + (" 영어낱말" if r.get("en") else " 핵심어") + "` 로 바로 읽혀요"
                                           if r["kind"] != "screen" else f"브라우저로 보여요({r['home']})")
            + " — '못 찾음'으로 내기 전에 한 번 더" + (f". {r['also']}" if r.get("also") else "") for r in rooms[:2]]


WIRE = ("연합뉴스", "연합뉴스TV", "뉴시스", "뉴스1")   # 통신사 — 다른 매체가 받아 쓰는 일이 많아 '두 번째 출처'로는 약하다


HEADLINES_FROM = "2026-10-24"


def headlines_check(d):
    """그날 큰 소식 기록(RUNBOOK 1-1c `fetch_headlines.py --save`)이 없으면 알린다 — 없으면 22:00 회고가 '큰 소식 다룸'을 못 잰다
    (10/23 첫날 빠짐, 10/23 회고). 경고만 — 기록이 없어도 발행은 한다."""
    from .common import ROOT
    day = str(d.get("date", ""))[:10]
    if day < HEADLINES_FROM or (ROOT / "automation" / "headlines" / f"{day}.json").exists():
        return []
    return [f"큰 소식: automation/headlines/{day}.json 이 없어요 — `python3 automation/fetch_headlines.py --save` 로 오늘 목록을 남기고"
            " 5단계 커밋에 함께 넣어요(회고가 '큰 소식 다룸'을 잰다)"]


def source_quality(d):
    """출처 품질(경쟁 잣대, 2026-10-23 운영자 '경쟁사와 비교해도 부족함 없이') — 성과표가 호마다 적는다.
    main: 메인 5가지(H PICK 포함) 수 · primary: 그중 원문(정부·기관 주소) 출처가 있는 것 · pick_primary: H PICK 원문 여부 ·
    outlets: 서로 다른 매체·기관 수(짧은 소식 포함) · wire: 기사 출처 중 통신사 비율(%) · solo: 출처가 한 곳뿐인 메인."""
    main = [d.get("big_issue") or {}] + list(d.get("items") or [])
    names, articles, wires, primary, solo = set(), 0, 0, 0, 0
    for i, x in enumerate(main):
        srcs = [s for s in x.get("sources") or [] if isinstance(s, dict)]
        prim = any(_src_primary(s) for s in srcs)
        primary += prim
        solo += len({s.get("name") for s in srcs}) < 2
        if i == 0:
            pick = prim
    for x in main + list(d.get("briefs") or []):
        srcs = [s for s in x.get("sources") or [] if isinstance(s, dict)] or ([{"name": x.get("source"), "url": x.get("url")}] if x.get("source") else [])
        for s in srcs:
            names.add(s.get("name"))
            if not _src_primary(s):
                articles += 1
                wires += s.get("name") in WIRE
    return {"main": len(main), "primary": primary, "pick_primary": pick, "outlets": len(names - {None, ""}),
            "wire": round(100 * wires / articles) if articles else 0, "solo": solo}


_DATE_MARK = re.compile(r"^(?:\d{1,2}월\s*)?\d{1,2}일(?:\s*\(?[^)]*\)?)?(?:\s*[오전후]{2}\s*\d{1,2}시.*)?$")


def highlight_check(d):
    """메일 본문 형광펜(**굵게**)이 날짜에만 칠해졌나 — 2026-11-18 운영자 분석: 11/16~11/18 세 호의 형광펜이 모두 날짜('17일·18일')였고
    정작 그 소식의 숫자(103%·66.5%)는 묻혔다. 소식마다 형광펜은 핵심 숫자·낱말 하나에. 경고만(날짜가 핵심인 소식도 있다)."""
    bodies = [(d.get("big_issue") or {}).get("paragraphs") or []] + [[it.get("body")] for it in d.get("items") or []]
    marks = [m.strip() for texts in bodies for t in texts if t for m in re.findall(r"\*\*(.+?)\*\*", str(t))]
    dates = [m for m in marks if _DATE_MARK.match(m)]
    if len(marks) >= 2 and len(dates) == len(marks):
        return [f"형광펜 {len(marks)}곳이 모두 날짜예요({'·'.join(dates[:4])}) — 소식마다 핵심 숫자·낱말 하나에 칠하세요(예: '**103%** 늘어'). 날짜는 그냥 두세요"]
    return []


def lint(d):
    """경고 문장 목록(최대 MAX_LINES 개 + 남은 개수). 형식 2·데일리·STYLE_FROM 이후 호만."""
    if d.get("format") != 2 or d.get("rewind") or str(d.get("date", ""))[:10] < STYLE_FROM:
        return []
    found, seen_acr = caption_keyword(d) + share_check(d) + brief_check(d) + todo_check(d) + repeat_check(d) + primary_check(d) + headlines_check(d) + highlight_check(d), set()
    for where, text, kind in _texts(d):
        rules = _WEED + _FORCE + (_WEED_SOCIAL if kind in ("social", "card", "obs") else [])
        for rx, why in rules:
            m = rx.search(text)
            if m:
                found.append(f"{where}: '{_clip(text, m)}' — {why}")
        m = _FORMAL.search(text)
        if m:
            found.append(f"{where}: '{_clip(text, m)}' — 해요체로('~해요/~예요')")
        limit = {"card": 50, "obs": 90}.get(kind, 80)
        for s in _SENT.findall(text):
            s = s.strip()
            if len(s) > limit:
                found.append(f"{where}: 한 문장 {len(s)}자 — {limit}자 안으로 나누세요('{s[:16]}…')")
                break
        for m in _ACRONYM.finditer(text):
            a = m.group(1)
            if a not in JARGON or a in seen_acr:
                continue
            seen_acr.add(a)
            near = text[max(0, m.start() - 16):m.end() + 2]
            if f"({a})" in near or re.search(rf"{a}\s*\(", text[m.start():m.end() + 3]):
                continue
            found.append(f"{where}: '{a}' — 처음 나올 때 쉬운 말로 풀어 주세요(예: 대출 한도 규제(DSR))")
    if len(found) > MAX_LINES:
        found = found[:MAX_LINES] + [f"… 그 밖에 {len(found) - MAX_LINES}곳"]
    return found
