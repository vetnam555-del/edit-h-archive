"""편집 검증 — 원인 하나로 몰기 · 기준 없는 증감률 · 본문에만 있는 표본(2026-12-27 검수 지적).

12/27 호 표지·캡션이 '알바생 영상 하나에 매장 매출 71.5%↑' 였다. 그 숫자는 카드 매출을 연동한 매장 가운데 250곳의 12월 셋째 주를 10월 마지막 주와
비교한 것이고, 출처로 단 서울경제에는 본사가 '신제품 판매와 배달 플랫폼 프로모션, 영상으로 커진 관심이 함께 작용'했다고 본다는 문장이 있었다.
메일 본문은 표본과 기간을 썼지만 사람들이 먼저 보는 표지·카드·캡션에는 없었다. content.sense_notes 의 '원인·단정' 목록은 '덕에·때문에'만 찾고
H PICK 제목·표지 설명·캡션을 보지 않아 지나갔다.

  problems(d)             빌드가 막는 것 — 먼저 보이는 자리(메일 제목·H PICK 제목·표지·카드 01·캡션)만 본다. 기사가 정말 그렇게 말했으면
                          content `pick_claim_reason` 에 한 줄(어느 기사가 원인·기준·표본을 어떻게 말했나)을 적으면 통과한다(pick_primary_reason 과 같은 꼴)
  notes(d)                알려만 주는 것 — 02~10 카드·심층 카드·인사말
  other_causes(d, arts)   H PICK 출처 기사에서 '여러 이유가 겹쳤다'고 말한 문장(check_sources.py 가 읽어 둔 기사로, 네트워크 없이)

맞춰 본 것(2026-12-02~12-27 정규호 21개): 막히는 호 2개 — 12/27, 그리고 12/05 '오픈AI 한 줄에 코스피 5% 급락'. 알림이 붙는 호 5개.
"""
import re

from .voice import _p

# 이 날짜 호부터 본다. main 에 넣는 날의 다음 호로 맞춘다 — 지난 호는 나간 그대로 다시 만들어진다
CLAIMS_FROM = "2026-12-29"

_NUM = r"\d[\d,]*(?:\.\d+)?"
_MOVE = r"(?:늘|올랐|올라|오른|올린|뛰|뛴|급증|증가|감소|줄었|줄어|줄고|줄인|내렸|내린|내려|떨어|급락|급등|하락|상승|껑충|폭증|불어|빠졌|↑|↓)"
# '71.5% 늘었다' · '3배로 늘렸다' · '증가율은 1.6%'. '%p'(금리 한 번 조정)와 '96.2%가 …'(비율)는 증감률이 아니다
CHANGE = re.compile(rf"({_NUM})\s?(?:%(?!p|포인트)|퍼센트(?!포인트)|배)(?:대|쯤|가량|\s?넘게|\s?가까이|\s?정도)?(?:로|나|까지|씩)?(?:\s(?:더|넘게|가까이|이상))?\s?{_MOVE}"
                    rf"|(?:증가|감소|상승|하락)(?:율|률|폭|세)(?:은|는|이|가|도)?\s?(?:약\s?)?({_NUM})\s?(?:%(?!p|포인트)|퍼센트(?!포인트))")
# 원인 하나 — '영상 하나에', '한 줄에', '덕에'. '하루에·한 달에'처럼 때를 말하는 '에'는 이름씨 목록에 없어 걸리지 않는다
CAUSE = re.compile(r"(?:하나|한 편|한 줄|한 장|한 컷|한마디|한 마디|한 방|한 사람|한 명)(?:에|로|만으로|으로|이|가)(?=[\s/]|$)"
                   r"|(?:영상|광고|글|사진|댓글|후기|릴스|쇼츠)\s(?:하나|한 편|한 줄|한 장),(?=[\s/])"
                   r"|(?:영상|광고|릴스|쇼츠|숏폼|밈|챌린지|캠페인|이벤트|사진|후기|댓글|발언|입소문|드라마|방송|콘텐츠|굿즈|협업)(?:에|만으로|으로|로|만에)(?=[\s/])"
                   r"|덕(?:에|분에|택에|분이|이었|이에요)|때문(?:에|이|이에요)|탓(?:에|이)|힘입|영향으로|효과로|여파로|이끌었|끌어올")
# 숫자는 없지만 '무엇이 무엇을 움직였다'는 말 — '꾸미지 않은 영상에 식빵 공장도 바빠졌다'
_RESULT = re.compile(r"(?:매출|주문|판매|예약|방문|가입|주가|손님|물량|공장|거래액)[^.?!]{0,16}(?:움직|바빠|늘|뛰|살렸|몰렸|폭발|터졌|매출로)|\d[\d,.]*\s?[조억만]\s?원?\s?매출로")
# 비교 기준 — 문장 어디에 있어도 되는 것(STRONG)과 그 숫자와 같은 토막에 있어야 하는 것(NEAR — '한 달 만에 2760만회가 나왔고, 공급도 20%대 늘었대요')
STRONG = re.compile(r"보다|대비|비해|견줘|견주|전년|작년|지난해|재작년|동기|전월|전\s?분기|전주|직전|(?:\d+|한|두|세|몇)\s?(?:년|달|개월|주|분기)\s?(?:전|새|사이)|올해|올 들어|상반기|하반기|(?:\d+|한|두|세)\s?분기")
NEAR = re.compile(r"(?:\d+|한|두|세|네|몇)\s?(?:년|달|개월|주|일|시간|분)\s?(?:만에|동안)|하루|이틀|일주일|지난달|지난주|이번 달|장중|오전|오후|마감|개장|어제|이후|뒤")
MARKET = re.compile(r"코스피|코스닥|나스닥|다우|S&P|주가|증시|비트코인|이더리움|환율|달러|금값|유가|시가총액")   # 시세는 '하루 등락'이 약속이라 묻지 않는다
PRICE_STEP = re.compile(r"(?:가격|값|요금|수수료|금리|보험료|임금|수당|한도|상한)[^.?!]{0,16}(?:올리|올린|올렸|내리|내린|내렸|인상|인하|낮추|낮춘|높이|높인)")   # 값 조정은 지금 값이 기준
SAMPLE = re.compile(r"(?:매장|점포|가맹점|기업|회사|업체|브랜드|가구|소비자|이용자|직장인|마케터|응답자|성인|남녀|학생|사람)?\s?\d[\d,]*(?:만|천)?\s?(?:여\s?)?(?:곳|명|개사|가구|개 매장|개 점포|개 기업|개 브랜드)")
_SAMPLED = re.compile(r"봤대요|봤어요|본 결과|분석|조사|설문|물었|물어|응답|표본|연동|집계한|추린")
_SAMPLE_SAID = re.compile(r"조사|설문|응답|답했|답한|표본|연동|가운데")
JOINT = re.compile(r"(?:함께|같이|동시에|복합적으로|맞물|겹치|겹쳐|겹친|더해지|더해져|아울러|외에도|뿐만? 아니라)[^.]{0,40}(?:작용|영향|효과|덕분|결과로|때문|풀이|분석|견인|이끌)")
_SENT = re.compile(r"(?<=[.!?])\s+|\s/\s|\n+")
_CLAUSE = re.compile(r"(?<=[가-힣]),\s|(?<=[가-힣])(?:고|며|는데|지만|면서)\s")
SHOWN = ("표지", "카드 01", "캡션")   # 인스타에서 카드만 보는 사람에게 보이는 자리


def _join(*xs):
    return " / ".join(t for t in (_p(x) for x in xs) if t)


def _by_no(issues):
    """카드 번호 순 [(번호, 카드)] — 실제 카드도 원고에 적힌 차례가 아니라 `no` 로 놓인다(content._card_issues). no 가 없으면 적힌 차례."""
    rows = [(int(ci["no"]) if str(ci.get("no", "")).isdigit() else i, ci) for i, ci in enumerate(issues or [], 1)]
    return sorted(rows, key=lambda r: r[0])


def units(d):
    """[(자리, 먼저 보이는 자리인가, 한눈에 같이 읽히는 글)] — 표지는 제목+설명, 카드는 제목+글+숫자 설명, 캡션은 전체."""
    big, cards, ig = d.get("big_issue") or {}, d.get("cards") or {}, d.get("instagram") or {}
    cover, deep = cards.get("cover") or {}, cards.get("deep") or {}
    text = deep.get("text")
    out = [("메일 제목", True, _join(d.get("title"))), ("인사말", False, _join(*str(d.get("lead") or "").split("\n"))),
           ("H PICK 제목", True, _join(big.get("title"))), ("H PICK 한 줄", True, _join(big.get("short"))),
           ("표지", True, _join(cover.get("title"), cover.get("sub"))),
           ("캡션", True, _join(*str(ig.get("caption") or "").split("\n")))]
    out += [(f"카드 {no:02d}", no == 1, _join(ci.get("headline"), ci.get("body"), ci.get("number_label"))) for no, ci in _by_no(cards.get("issues"))]
    out.append(("심층 카드", False, _join(deep.get("ask"), deep.get("headline"), *(text if isinstance(text, list) else [text]))))
    return [(w, top, t) for w, top, t in out if t]


def _sentences(text):
    return [s.strip(" /") for s in _SENT.split(text or "") if s and s.strip(" /")]


def _numbers(sentence):
    return [next(g for g in m.groups() if g) for m in CHANGE.finditer(sentence)]


def causal(sentence):
    """원인 하나와 증감률이 한 문장에 있나."""
    return bool(CHANGE.search(sentence) and CAUSE.search(sentence))


def based(sentence):
    """그 증감률이 언제와 비교한 것인지 문장이 말하나."""
    if any(rx.search(sentence) for rx in (MARKET, PRICE_STEP, STRONG)):
        return True
    return any(CHANGE.search(c) and NEAR.search(c) for c in _CLAUSE.split(sentence) if c)


def unbased(text):
    """기준이 없는 증감률 문장들 — 같은 자리의 다른 문장이 그 숫자를 기준과 함께 말하면 괜찮다."""
    if MARKET.search(text):
        return []
    sents = _sentences(text)
    ok = {n for s in sents if based(s) for n in _numbers(s)}
    return [s for s in sents if not based(s) and any(n not in ok for n in _numbers(s))]


def samples(big):
    """H PICK 본문이 '매장 250곳을 봤대요'처럼 표본을 밝힌 숫자 → {숫자: 표본}. 표본을 말한 문장과 그 뒤 두 문장까지."""
    out = {}
    why = big.get("why")
    for p in [*(big.get("paragraphs") or []), *(why if isinstance(why, list) else [why])]:
        sents = _sentences(_p(p))
        for i, s in enumerate(sents):
            m = SAMPLE.search(s)
            if m and _SAMPLED.search(s):
                for n in (n for t in sents[i:i + 3] for n in _numbers(t)):
                    out.setdefault(n, m.group(0).strip())
    return out


def _on(d):
    return bool(d.get("format3")) and not d.get("rewind") and str(d.get("date", ""))[:10] >= CLAIMS_FROM


def _quote(rows, n=4):
    return " / ".join(f"{w} '{s[:60]}'" for w, s in rows[:n]) + (f" 밖에 {len(rows) - n}곳" if len(rows) > n else "")


def _where(rows):
    return "·".join(dict.fromkeys(w for w, _ in rows))


def problems(d):
    if not _on(d):
        return []
    raw = d.get("pick_claim_reason")
    if raw is not None:
        if not isinstance(raw, str) or not raw.strip() or "\n" in raw.strip():
            return [f"pick_claim_reason 은 한 줄(문장)이어야 한다 — 어느 기사가 원인·기준·표본을 어떻게 말했나. 지금 {raw!r}"]
        return []
    out, rows = [], units(d)
    cause = [(w, s) for w, top, t in rows if top for s in _sentences(t) if causal(s)]
    if cause:
        out.append(f"원인 하나와 증감률을 한 문장에 묶었다: {_quote(cause)}. 일어난 일과 숫자를 따로 말한다"
                   "(예: '영상이 한 달에 2760만 번 재생됐어요. 매장 250곳의 주간 매출은 10월 말보다 71.5% 늘었고요')")
    shown = [(w, t) for w, _, t in rows if w in SHOWN]
    bare = [(w, s, n) for w, t in shown for s in unbased(t) for n in _numbers(s)]
    told = {n for _, t in shown for s in _sentences(t) if based(s) or MARKET.search(t) for n in _numbers(s)}
    lost = [(w, s) for w, s, n in bare if n not in told]
    if lost:
        out.append(f"언제와 비교한 숫자인지 표지·카드 01·캡션 어디에도 없다: {_quote(list(dict.fromkeys(lost)))}. "
                   "'작년 같은 기간보다'처럼 기준을 붙이고, 기준을 모르는 숫자는 빼 둔다")
    for n, who in samples(d.get("big_issue") or {}).items():
        used = [(w, t) for w, t in shown if any(n in _numbers(s) for s in _sentences(t))]
        if used and not any(who.split()[-1] in t or _SAMPLE_SAID.search(t) for _, t in used):
            out.append(f"{n}%는 '{who}'만 본 숫자인데 본문에만 적혀 있다 — {_where(used)} 가운데 한 곳에 '{who}'을(를) 넣는다")
    if out:
        out[-1] += ". 기사가 정말 그렇게 말했으면 pick_claim_reason 에 어느 기사가 어떻게 말했는지 한 줄을 적으면 통과한다(12/27 이삭토스트)"
    return out


def notes(d):
    if not _on(d):
        return []
    out, rows = [], units(d)
    if d.get("pick_claim_reason"):
        out.append(f"원인·기준·표본 사유(pick_claim_reason): {_p(d['pick_claim_reason'])[:160]} — 6단계 보고에 그대로 옮긴다")
    cause = [(w, s) for w, top, t in rows for s in _sentences(t) if (causal(s) and not top) or (CAUSE.search(s) and _RESULT.search(s) and not causal(s))]
    if cause:
        out.append(f"한 가지 이유로 읽히는 문장 — 기사가 다른 이유도 말했나요?: {_quote(cause)}")
    bare = [(w, s) for w, _, t in rows if w not in SHOWN and w.startswith(("카드", "심층")) for s in unbased(t)]
    if bare:
        out.append(f"언제와 비교했는지 없는 증감률(카드만 보는 사람은 알 수 없다): {_quote(bare)}")
    return out


def other_causes(d, articles, n=3):
    """H PICK 출처 기사에서 여러 이유를 함께 든 문장 [(매체, 문장)] — 먼저 보이는 자리에 증감률이 있을 때만."""
    if d.get("rewind") or not any(top and CHANGE.search(t) for _, top, t in units(d)):
        return []
    out = []
    for s in (d.get("big_issue") or {}).get("sources") or []:
        body = re.sub(r"\s+", " ", str(((articles or {}).get(s.get("url")) or {}).get("body") or ""))
        out += [(s.get("name"), x.strip()) for x in re.split(r"(?<=[다요]\.)\s*", body) if JOINT.search(x)]
    return out[:n]
