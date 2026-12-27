"""캐러셀에 'AI 정보' 라벨을 붙일지 — 그 게시물의 원고에 적힌 사진 출처로 가린다.

인스타그램은 2026-12-02 부터 실제 사진처럼 보이는 AI 사진에도 라벨을 요구한다(라벨이 없으면 팔로워가 아닌 사람에게 추천하지 않음).
post_instagram.card_photos_ai 한 곳을 거쳐 게시와 성과 수집이 함께 쓴다. 기사·무료 사진만 쓴 게시물에는 붙이지 않는다.

가리는 순서: ① 원고 맨 위 `ai_photos`(true/false)가 있으면 그대로 ② 'AI 생성' 출처 사진이 한 장이라도 있으면 붙임
③ 출처가 '사진 = …'이면 실제 사진 ④ 출처를 알 수 없는 사진은 같은 원고의 표지 출처를 따르고, 그것도 없으면 AI 로 본다
  (카드 사진은 AI 장면이 기본이고, 12/19 저녁처럼 '그림 = EDIT H' 로만 적은 AI 장면도 있다).
"""
import json
import re

from edith.common import AUTOMATION, CONTENT_DIR, ROOT

AI_MARKS = ("AI 생성", "Higgsfield")
SOURCES = {"": lambda d: CONTENT_DIR / f"{d}.json", "weekly": lambda d: CONTENT_DIR / "weekly" / f"{d}.json",
           "evening": lambda d: AUTOMATION / "evening" / f"{d}.json", "recap": lambda d: AUTOMATION / "recap" / f"{d}.json"}


def _load(path):
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return d if isinstance(d, dict) else {}


def source_of(key):
    """instagram/ 폴더 이름 → 원고 dict. 다시 올린 판(-v2)은 그날 호. 원고가 없는 한 번짜리 게시물(-intro 등)은 None."""
    m = re.fullmatch(r"(\d{4}-\d{2}-\d{2})(?:-(.+))?", key)
    if not m:
        return None
    kind = re.sub(r"^v\d+$", "", m.group(2) or "")
    path = SOURCES[kind](m.group(1)) if kind in SOURCES else None
    return (_load(path) or None) if path else None


def _walk(x):
    """원고 안의 (사진 경로, 출처) 모두 — 표지·소식 장·심층 장·저녁 장면·위클리 줄을 가리지 않는다."""
    if isinstance(x, dict):
        if isinstance(x.get("photo"), str) and x["photo"]:
            yield x["photo"], str(x.get("credit") or "")
        for v in x.values():
            yield from _walk(v)
    elif isinstance(x, list):
        for v in x:
            yield from _walk(v)


def _known_credits():
    """{사진: 출처} — 저녁·위클리는 아침 호 사진을 출처 없이 다시 쓰므로 지난 호·사진 선반·대체 사진 목록에서 찾는다."""
    out = {}
    for name in ("library.json", "shelf.json"):
        for photo, meta in _load(ROOT / "assets" / "photos" / name).items():
            if isinstance(meta, dict):
                out[photo] = str(meta.get("credit") or ("AI 생성" if meta.get("ai") else ""))
    for f in sorted(CONTENT_DIR.glob("20??-??-??.json")):
        for photo, credit in _walk(_load(f)):
            if credit:
                out[photo] = credit
    return {p: c for p, c in out.items() if c}


def uses_ai_photos(key, source=None, known=None):
    """(붙일지, 까닭 한 줄). 원고를 못 찾으면 (False, …) — 게시를 막지 않고 기록만 남긴다."""
    d = source_of(key) if source is None else source
    if d is None:
        return False, "원고를 찾지 못해 라벨을 붙이지 않음 — AI 사진이면 앱에서 직접 켜야 함"
    if isinstance(d.get("ai_photos"), bool):
        return d["ai_photos"], f"원고 ai_photos={str(d['ai_photos']).lower()}"
    photos = list(_walk(d))
    if not photos:
        return False, "사진 없음"
    known = _known_credits() if known is None else known
    cover = str((d.get("cover") or {}).get("credit") or "") if isinstance(d.get("cover"), dict) else ""
    ai = real = 0
    for photo, credit in photos:
        credit = credit or known.get(photo) or cover
        if credit.startswith("사진") and not any(m in credit for m in AI_MARKS):
            real += 1
        else:
            ai += 1
    return ai > 0, f"AI 사진 {ai}장 · 실제 사진 {real}장"
