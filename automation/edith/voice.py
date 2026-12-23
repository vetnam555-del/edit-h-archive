"""문체 점검 — 'AI 가 쓴 티'를 센다(2026-12-24 호~, 운영자 12/23 'ai스러운 문체 … 개선해줘').

왜 티가 났나: 12/23 까지 빌드가 소식 10개 모두에 결론 한 문장(insight)을, 01~05 에 질문 소제목을 '꼭' 쓰게 했다. 그러다 보니
'A가 아니라 B예요'·'~에서 ~로 바뀌었어요'·'~인 셈이에요' 같은 교훈이 소식마다 붙고, 문단마다 묻고 답하는 꼴이 되풀이됐다.
안장·고구마팜·큐레터에는 소식마다 붙는 교훈이 없다. 그래서 규칙을 더하는 대신 강제를 풀고, 남용만 막는다.

  problems(d)  빌드가 막는 것(고칠 자리를 그대로 보여 준다)
  notes(d)     알려만 주는 것
"""
import re

from .common import plain_on

SAY_MAX = 3        # 에디터 H 한마디(insight) — 할 말이 있는 소식에만, 호 전체 3개까지
CONTRAST_MAX = 2   # 'A가 아니라 B' — 호 전체 2번까지
STOCK_MAX = 2      # 틀에 박힌 말 — 호 전체 2번까지
HEADS_ASK_MAX = 2  # 물음표 소제목·제목
QUOTED_TITLES_MAX = 5

DASH = re.compile(r"\s[—–]\s|[—–]")
CONTRAST = re.compile(r"(?:이|가|은|는|게|건|만)\s?아니라|아니라,|(?:이|가) 아닌 ")
STOCK = re.compile(
    r"셈이에요|셈이죠|신호예요|신호탄|관건이|관건은|핵심은|핵심이에요|한마디로|한마디로 줄이면|진짜 (?:목표|성적표|이유|승부|경쟁|숙제|무기)|"
    r"시대가 (?:왔|열)|판이 바뀌|주목할|눈여겨볼|가장 눈에 띄는|단순한 |단순히 |그 이상|놀이터가|창구예요|무대가 됐|전쟁터|승부처|"
    r"(?:에서|에게서) [^.?!]{1,18}(?:로|으로) (?:바뀌|바꿨|옮겨|넘어)|(?:기준|잣대|규칙|공식|문법)(?:이|가) (?:바뀌|달라)|"
    r"질문은 하나|답은 간단|이유는 간단|정답은|뜻밖에|조용히|슬쩍")


def smart(x):
    """곧은 따옴표를 둥근 따옴표로 — 사람이 조판한 글처럼(주소·파일 이름에는 따옴표가 없다). 화면에 그릴 때만 바꾸고 원고는 그대로 둔다."""
    if isinstance(x, dict):
        return {k: v if k in ("url", "photo", "credit") else smart(v) for k, v in x.items()}
    if isinstance(x, list):
        return [smart(v) for v in x]
    if isinstance(x, str):
        x = re.sub(r'"([^"]*)"', "“\\1”", x)
        return re.sub(r"(?<![A-Za-z0-9])'([^'\n]{1,60})'", "‘\\1’", x)
    return x


def _p(x):
    return re.sub(r"\*\*|==", "", str(x or "")).replace("\n", " ").strip()


def _texts(d):
    """(자리, 보이는 글) — 할 일(takeaway·todo)의 '날짜 — 할 일' 줄표는 화면에서 저절로 쉼표가 되므로 뺀다."""
    big, cards, ig = d.get("big_issue") or {}, d.get("cards") or {}, d.get("instagram") or {}
    out = [("인사말(lead)", d.get("lead")), ("01 제목", big.get("title")), ("01 한마디(insight)", big.get("insight")), ("01 앞으로(next)", big.get("next"))]
    out += [(f"01 본문 {i}", p) for i, p in enumerate(big.get("paragraphs") or [], 1)]
    out += [(f"01 이유 {i}", p) for i, p in enumerate(big.get("why") if isinstance(big.get("why"), list) else [big.get("why")], 1)]
    out += [("01 영향(who)", w.get("text")) for w in big.get("who") or [] if isinstance(w, dict)]
    for i, it in enumerate(d.get("items") or [], 2):
        out += [(f"{i:02d} 제목", it.get("title")), (f"{i:02d} 본문", it.get("body")), (f"{i:02d} 한마디(insight)", it.get("insight"))]
    deep = cards.get("deep") or {}
    text = deep.get("text")
    out += [("표지 카드", (cards.get("cover") or {}).get("title")), ("표지 카드 설명", (cards.get("cover") or {}).get("sub")), ("심층 카드 제목", deep.get("headline"))]
    out += [("심층 카드 글", t) for t in (text if isinstance(text, list) else [text])]
    for ci in cards.get("issues") or []:
        out += [(f"카드 {ci.get('no')} 제목", ci.get("headline")), (f"카드 {ci.get('no')} 글", ci.get("body"))]
    out += [("캡션", ig.get("caption")), ("맺음말", (d.get("question") or {}).get("closing"))]
    return [(w, _p(t)) for w, t in out if _p(t)]


def _hits(d, rx):
    """[(자리, 걸린 곳 앞뒤 글)] — 카드가 메일 문장을 옮겨 쓴 것은 한 번만 센다."""
    out, seen = [], set()
    for w, t in _texts(d):
        for m in rx.finditer(t):
            bit = t[max(0, m.start() - 12):m.end() + 10].strip()
            key = re.sub(r"\W", "", t[max(0, m.start() - 5):m.end()])
            if "카드" in w or w == "캡션":
                if key in seen:
                    continue
            seen.add(key)
            out.append((w, bit))
    return out


def _show(hits, n=6):
    return " / ".join(f"{w} '…{b}…'" for w, b in hits[:n]) + (f" 밖에 {len(hits) - n}곳" if len(hits) > n else "")


def says(d):
    """에디터 H 한마디가 붙은 소식 번호."""
    out = ["01"] if _p((d.get("big_issue") or {}).get("insight")) else []
    return out + [f"{i:02d}" for i, it in enumerate(d.get("items") or [], 2) if _p(it.get("insight"))]


def problems(d):
    if not plain_on(d):
        return []
    out, s = [], says(d)
    if len(s) > SAY_MAX:
        out.append(f"에디터 H 한마디(insight)가 {len(s)}개({'·'.join(s)}) — {SAY_MAX}개까지. 소식마다 교훈을 달면 AI 가 쓴 글처럼 읽힌다. "
                   "정말 할 말이 있는 소식만 남기고 나머지는 insight 칸을 지운다(본문에서 끝나도 된다)")
    dash = _hits(d, DASH)
    if dash:
        out.append(f"긴 줄표(—)가 {len(dash)}곳 — 쉼표나 마침표로 끊는다: {_show(dash)}")
    con = _hits(d, CONTRAST)
    if len(con) > CONTRAST_MAX:
        out.append(f"'A가 아니라 B' 꼴이 {len(con)}번 — {CONTRAST_MAX}번까지. B 만 바로 말한다: {_show(con)}")
    stock = _hits(d, STOCK)
    if len(stock) > STOCK_MAX:
        out.append(f"틀에 박힌 말이 {len(stock)}번 — {STOCK_MAX}번까지. 빼거나 기사에 있는 구체적인 사실로 바꾼다: {_show(stock)}")
    return out


def photo_match(d):
    """사진과 글이 같은 이야기를 하나(운영자 12/23 '내용과 이미지 매칭이 자연스러운가?') — 사진 칸마다 `scene`('글의 무엇을 그렸나' 한 줄)을 쓰고,
    그 줄의 낱말 하나가 그 카드 글(제목·본문)에 나와야 한다. [(자리, 이유)]"""
    cards = d.get("cards") or {}
    slots = [("표지", cards.get("cover") or {})] + [(f"카드 {c.get('no')}", c) for c in cards.get("issues") or []]
    deep = cards.get("deep") or {}
    if deep.get("photo"):
        slots.append(("04 장", dict(deep, body=" ".join(deep["text"]) if isinstance(deep.get("text"), list) else deep.get("text"))))
    out = []
    for name, c in slots:
        scene = _p(c.get("scene"))
        if not c.get("photo"):
            continue
        if not scene:
            out.append((name, "scene 이 없다"))
            continue
        text = re.sub(r"\s", "", " ".join(_p(c.get(k)) for k in ("headline", "title", "body", "target", "sub")))
        words = [re.sub(r"(?:으로|에서|들이|들은|이|가|은|는|을|를|의|에|로|와|과|도|들)$", "", w) or w for w in re.findall(r"[가-힣A-Za-z0-9]{2,}", scene)]
        if not any(len(w) >= 2 and w in text for w in words):
            out.append((name, f"사진('{scene}')의 낱말이 카드 글에 하나도 없다"))
    return out


# 사진 속 사람 — 운영자 12/23 '이미지가 삭막해 보여, 후킹이나 흥미를 느끼게끔'. 상위 계정 표지 18장 중 10장에 사람, 우리는 11장 중 0장이었다(12/19 조사)
PEOPLE = re.compile(r"사람|손님|직원|사장|주인|회사원|직장인|여자|남자|여성|남성|부부|커플|가족|친구|학생|아이|엄마|아빠|할머니|할아버지|기사|배달원|점원|요리사|의사|누군가|표정|얼굴|손들|두 손|양손")
PEOPLE_MIN = 4


def notes(d):
    if not plain_on(d):
        return []
    out, big = [], d.get("big_issue") or {}
    if not says(d):
        out.append("에디터 H 한마디(insight)가 하나도 없다 — 한두 소식에는 편집자의 생각을 한 문장 남긴다(겪지 않은 일은 지어내지 않는다)")
    asks = [h for it in d.get("items") or [] for h in it.get("heads") or [] if _p(h).endswith("?")]
    asks += [v for v in (big.get("heads") or {}).values() if _p(v).endswith("?")]
    if len(asks) > HEADS_ASK_MAX:
        out.append(f"물음표 소제목이 {len(asks)}개 — 소식마다 묻고 답하면 틀이 보인다. {HEADS_ASK_MAX}개까지만 남기고 지운다(소제목 없이 문단만 나눠도 된다)")
    titles = [_p(big.get("title"))] + [_p(it.get("title")) for it in d.get("items") or []]
    quoted = [t for t in titles if re.search(r"['‘’\"“”]", t)]
    if len(quoted) > QUOTED_TITLES_MAX:
        out.append(f"따옴표가 든 제목이 {len(quoted)}개 — {QUOTED_TITLES_MAX}개 안으로(이름은 따옴표 없이 써도 읽힌다)")
    off = photo_match(d)
    if off:
        out.append("사진과 글이 따로 논다 — " + " / ".join(f"{n}: {w}" for n, w in off) + ". 제목의 사물이나 일어난 일을 그대로 찍은 사진으로 바꾸거나, 사진 속 사물을 글에 쓴다")
    cards = d.get("cards") or {}
    shots = [_p(c.get("scene")) for c in [cards.get("cover") or {}, *(cards.get("issues") or [])]]
    people = sum(bool(PEOPLE.search(s)) for s in shots)
    if shots and all(shots) and (people < PEOPLE_MIN or not PEOPLE.search(shots[0])):
        out.append(f"사람이 나오는 사진이 {people}장{'(표지에 없음)' if not PEOPLE.search(shots[0]) else ''} — 표지는 꼭, 여섯 장 중 {PEOPLE_MIN}장 이상은 "
                   "사람이 제목의 일을 몸으로 보여 주는 장면으로(RUNBOOK '사진 7장'). 사망·사고·범죄 피해 소식만 차분한 사물 사진으로 둔다")
    if not (cards.get("deep") or {}).get("photo") and not (cards.get("deep") or {}).get("chart"):
        out.append("04 장에 사진(cards.deep.photo)이 없다 — 글만 있는 장은 삭막하다")
    if not (cards.get("deep") or {}).get("text"):
        out.append("심층 카드(04)에 문단(cards.deep.text, 1~3개 90~300자)이 없다 — 요점(points)만 있으면 토막말로 나간다. 사람이 말하듯 두세 문장으로 쓴다")
    short = [f"{ci.get('no')}번" for ci in cards.get("issues") or [] if len(_p(ci.get("body"))) < 60]
    if short:
        out.append(f"카드 글(body)이 60자보다 짧다({', '.join(short)}) — 사진 아래 두세 문장(150자까지)으로. 짧으면 points 를 이어 붙여 토막말이 된다")
    ends = [re.sub(r"[^가-힣]", "", _p(it.get("body")))[-3:] for it in d.get("items") or []]
    same = max((ends.count(e) for e in ends if e), default=0)
    if same >= 4:
        out.append(f"본문 {same}개가 같은 말끝으로 끝난다 — 길이와 말끝을 섞는다")
    return out
