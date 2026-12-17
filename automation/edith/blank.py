"""카드 빈 띠 검사(2026-12-17~) — 렌더된 카드에서 글·그림 없이 한 색으로 이어진 가로 띠가 카드 높이의 몇 %인지 잰다.

2026-12-12 회고 '저녁 카드 빈 곳 자동 검사': 12/11 저녁 리드 카드 여러 장이 위쪽 24~31% 가 비어 운영자가 '전부 다 아쉽다'.
글자 넘침·작은 글자는 렌더러가 재지만 빈 곳은 아무도 안 쟀다. 경고만 하고 막지는 않는다(눈으로 보고 고친다).
스토리(9:16)는 아래쪽이 인스타 답장 칸 자리라 일부러 비워 두므로 피드 카드에만 쓴다.
"""
from pathlib import Path

BLANK_BAND_WARN = 0.20   # 12/11 저녁 카드 0.22~0.31(빈 곳) · 아침 v5 심층 장 0.11~0.16(정상)


def blank_band(path, tol=6):
    """(가장 긴 빈 띠 높이 비율, 시작 위치 비율). 좌우 6% 여백은 빼고, 4분의 1로 줄인 회색조에서 한 줄의 밝기 차가 tol 이하면 빈 줄.
    Pillow 가 없으면 None(검사를 건너뛴다 — 빌드는 그대로)."""
    try:
        from PIL import Image
    except ImportError:
        return None
    im = Image.open(path).convert("L")
    w, h = im.size
    im = im.resize((max(1, w // 4), max(1, h // 4)))
    sw, sh = im.size
    px = im.load()
    x0, x1 = int(sw * 0.06), max(int(sw * 0.94), int(sw * 0.06) + 1)
    best = cur = start = best_start = 0
    for y in range(sh):
        row = [px[x, y] for x in range(x0, x1)]
        if max(row) - min(row) <= tol:
            if cur == 0:
                start = y
            cur += 1
            if cur > best:
                best, best_start = cur, start
        else:
            cur = 0
    return best / sh, best_start / sh


def where(start, frac):
    mid = start + frac / 2
    return "위쪽" if mid < 0.34 else ("아래쪽" if mid > 0.66 else "가운데")


def blank_band_notes(paths, warn=BLANK_BAND_WARN):
    """빈 띠가 warn 보다 큰 장마다 경고 한 줄."""
    notes = []
    for p in paths:
        r = blank_band(p)
        if r and r[0] > warn:
            notes.append(f"{Path(p).name}: {where(r[1], r[0])} {round(r[0] * 100)}% 가 비어 있어요(빈 띠 {round(warn * 100)}% 넘음) — "
                         "그림 띠·요점·큰 숫자로 채우거나 글을 키우세요(12/12 회고 '저녁 카드 빈 곳')")
    return notes
