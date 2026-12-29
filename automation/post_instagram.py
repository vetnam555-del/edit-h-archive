#!/usr/bin/env python3
"""인스타그램 자동 게시 — 카드 캐러셀(10장) + 음악 릴스. post-instagram.yml 이 발송 시각(config.send_time_kst, 금 주간 특집은 18:00)에 돌린다.

공식 Instagram API(Instagram 로그인 방식, graph.instagram.com)만 쓴다. 비공식 자동화는 계정 정지 위험이 있어 쓰지 않는다.
  1) 캐러셀: GitHub Pages 에 올라간 JPEG(instagram/{키}/ig/*.jpg) 10장 → 캡션(caption.txt) → 게시 → 첫 댓글(first_comment.txt)
  2) 릴스: make_reel.py 로 만든 세로 영상(음악 포함)을 instagram/{키}/reel.mp4 로 커밋해 Pages 공개 주소(video_url)로 게시.
     음악 출처는 캡션에 자동으로 붙는다. 실패하면 영상·캡션을 운영자 메일로 보낸다(config.instagram.reel_delivery).
게시 결과는 automation/ig_posted/{키}.json 에 남겨 같은 호를 두 번 올리지 않는다(단계별로 기록 → 중간에 실패해도 이어서).

필요한 Secrets: IG_ACCESS_TOKEN(필수) · IG_APP_SECRET(권장 — 단기 토큰을 60일 토큰으로 자동 교환)
                · GH_ADMIN_TOKEN(권장 — 교환·연장한 토큰을 Secret 에 다시 저장. 없으면 60일마다 직접 새 토큰을 넣어야 함)
  python3 automation/post_instagram.py --key 2026-09-24                 # 게시
  python3 automation/post_instagram.py --key 2026-09-24 --dry-run       # 토큰·이미지·영상 확인만(게시하지 않음)
  python3 automation/post_instagram.py --check                          # 토큰이 어느 계정인지·계정 종류(BUSINESS/MEDIA_CREATOR)만 확인
"""
import argparse
import base64
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from edith.common import AUTOMATION, INSTAGRAM_DIR, ROOT, load_config, now_kst  # noqa: E402

LOG_DIR = AUTOMATION / "ig_posted"


class IGError(RuntimeError):
    pass


class LabelRejected(IGError):
    """인스타가 'AI 정보' 라벨 값을 받지 않았다 — 표시 없이 올리지 않는다. 카드는 carousel_held 로 남겨 사람에게 넘긴다(main)."""


class SourceUnknown(IGError):
    """원고 없이 만든 게시물의 사진 출처가 적혀 있지 않다(판정 불가) — 출처를 적고 다시 돌리면 올라간다(edith/ai_photos.py)."""


class Graph:
    def __init__(self, token, cfg):
        self.token = token
        self.version = cfg.get("api_version", "v23.0")
        self.base = f"https://graph.instagram.com/{self.version}"

    def call(self, method, path, **params):
        params["access_token"] = self.token
        url = path if path.startswith("https://") else f"{self.base}/{path.lstrip('/')}"
        data = None
        if method == "GET":
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        else:
            data = urllib.parse.urlencode(params).encode()
        req = urllib.request.Request(url, data=data, method=method)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            body = e.read().decode(errors="replace")
            try:
                err = json.loads(body).get("error", {})
                msg = err.get("error_user_msg") or err.get("message") or body
                raise IGError(f"{e.code} {err.get('type', '')} (code {err.get('code')}): {msg}") from None
            except ValueError:
                raise IGError(f"{e.code}: {body[:300]}") from None
        except urllib.error.URLError as e:
            raise IGError(f"접속 실패: {e.reason}") from None

    def wait_ready(self, container_id, what, timeout=600):
        """컨테이너 처리 완료(FINISHED)까지 기다린다. 영상은 몇 분 걸릴 수 있다."""
        start = time.time()
        while True:
            st = self.call("GET", container_id, fields="status_code,status")
            code = st.get("status_code")
            if code == "FINISHED":
                return
            if code in ("ERROR", "EXPIRED"):
                raise IGError(f"{what} 처리 실패: {st.get('status') or code}")
            if time.time() - start > timeout:
                raise IGError(f"{what} 처리가 {timeout // 60}분 안에 끝나지 않았습니다 (마지막 상태 {code})")
            time.sleep(8)


def publish(g, uid, creation_id, what, tries=6):
    """media_publish. 컨테이너가 FINISHED 여도 인스타가 잠시 '아직 준비 안 됨'(code 9007)으로 거절할 때가 있어
    (2026-09-28 캐러셀) 조금씩 더 기다리며 다시 시도한다. 다른 오류는 바로 올린다."""
    for i in range(tries):
        try:
            return g.call("POST", f"{uid}/media_publish", creation_id=creation_id)["id"]
        except IGError as e:
            if i == tries - 1 or not ("9007" in str(e) or "not ready" in str(e).lower()):
                raise
            print(f"  {what}: 인스타가 아직 준비 중이라고 해 {15 * (i + 1)}초 뒤 다시 게시")
            time.sleep(15 * (i + 1))


def load_log(key):
    p = LOG_DIR / f"{key}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_log(key, log):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    (LOG_DIR / f"{key}.json").write_text(json.dumps(log, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def _recorded():
    """게시 기록에 적힌 글을 모두 이은 것(바꿔 낸 날 치워 둔 기록도) — 여기에 번호가 있으면 이미 아는 게시물이다."""
    files = [*LOG_DIR.glob("*.json"), *(LOG_DIR.parent / "replaced").rglob("*.json")]
    return "\n".join(p.read_text(encoding="utf-8") for p in files)


def already_up(g, key, folder, kind):
    """계정에는 올라갔는데 기록이 없는 이 호의 게시물 → 게시 기록 한 칸. 없거나 못 읽으면 None(하던 대로 올린다).
    기록을 main 에 올리지 못했거나 인스타의 답이 끊긴 날, 다음 실행이 같은 게시물을 또 올리지 않게 한다(2026-12-29~).
    그날부터 올라온 같은 종류(CAROUSEL_ALBUM·REELS)이고 캡션 첫 줄이 같은 것 — 뒤쪽은 앱에서 고쳤거나 AI 안내가 붙었을 수 있다.
    어느 기록에든 번호가 있으면 뺀다: 같은 캡션으로 일부러 다시 올린 적이 있다(12/08·12/10·12/25)."""
    def first(text):
        return next(iter((text or "").strip().splitlines()), "").strip()
    try:
        want, known, tz = first((folder / "caption.txt").read_text(encoding="utf-8")), _recorded(), now_kst().tzinfo
        for m in g.call("GET", "me/media", fields="id,caption,timestamp,media_type,media_product_type,permalink", limit=30).get("data") or []:
            at = dt.datetime.strptime(m["timestamp"], "%Y-%m-%dT%H:%M:%S%z").astimezone(tz)
            if (kind in (m.get("media_type"), m.get("media_product_type")) and want and first(m.get("caption")) == want
                    and at.date().isoformat() >= key[:10] and m["id"] not in known):
                return {"id": m["id"], "at": at.isoformat(timespec="seconds"), "permalink": m.get("permalink")}
    except Exception as e:  # noqa: BLE001 — 확인하지 못해도 게시는 막지 않는다
        print(f"  계정에 올라간 게시물을 읽지 못함({type(e).__name__}) — 기록만 보고 올립니다")
    return None


def stories_up(g, since):
    """since(카드가 올라간 시각) 뒤에 올라간 사진 스토리 id. 스토리는 캡션이 없어 시각으로 가린다 — 카드 기록이 빠진 날에만 쓴다. 못 읽으면 []."""
    try:
        rows = g.call("GET", "me/stories", fields="id,media_type,timestamp").get("data") or []
        up = sorted((dt.datetime.strptime(r["timestamp"], "%Y-%m-%dT%H:%M:%S%z"), r["id"]) for r in rows if r.get("media_type") == "IMAGE")
        return [i for at, i in up if at >= dt.datetime.fromisoformat(since)]
    except Exception as e:  # noqa: BLE001
        print(f"  올라가 있는 스토리를 읽지 못함({type(e).__name__}) — 처음부터 올립니다")
        return []


def wait_public(urls, timeout=900, kind="jpeg", sizes=None):
    """GitHub Pages 배포가 끝나 이미지(또는 영상, kind="video")가 공개 주소로 열릴 때까지 기다린다(인스타 서버가 이 주소에서 가져간다).
    sizes={url: 바이트} 를 주면 공개 파일 크기가 같아질 때까지도 기다린다 — 12/11 사고: 영상을 다시 편집해 머지한 직후 게시했더니
    Pages 가 아직 옛 영상을 내주던 때라 인스타가 옛 편집본을 가져갔다(주소는 같고 내용만 옛것)."""
    start, pending, sizes = time.time(), list(urls), sizes or {}
    while pending:
        still = []
        for u in pending:
            try:
                req = urllib.request.Request(u, method="HEAD")
                with urllib.request.urlopen(req, timeout=20) as r:
                    length = r.headers.get("Content-Length")
                    if r.status != 200 or kind not in (r.headers.get("Content-Type") or ""):
                        still.append(u)
                    elif u in sizes and length is not None and int(length) != sizes[u]:
                        print(f"  … 공개 파일이 아직 옛 버전({length}B ≠ {sizes[u]}B) — Pages 배포 기다림")
                        still.append(u)
            except (urllib.error.URLError, OSError):
                still.append(u)
        pending = still
        if pending:
            if time.time() - start > timeout:
                raise IGError(f"공개 주소에서 이미지를 열 수 없습니다(Pages 배포 확인): {pending[0]}")
            time.sleep(20)


def load_alts(folder):
    """build_issue.py 가 만든 alt_text.json {jpg 파일명: 대체 텍스트} — 없거나 깨졌으면 빈 dict(대체 텍스트 없이 올린다)."""
    try:
        alts = json.loads((folder / "alt_text.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: v for k, v in alts.items() if isinstance(v, str) and v.strip()} if isinstance(alts, dict) else {}


def card_photos_ai(key):
    """그 게시물의 카드에 AI 로 만든 사진이 있나(모르면 None) — 판별은 edith/ai_photos.py 한 곳(아침·다시 올린 판·저녁·위클리·주간 모음·한 번짜리)."""
    from edith.ai_photos import uses_ai_photos
    return uses_ai_photos(key)[0]


def card_ai_label(cfg, key):
    """카드 캐러셀에 인스타 'AI 정보' 라벨을 붙이나 — config.instagram.card_ai_label_from(날짜, 비어 있으면 끔)부터, AI 사진이 든 게시물만.
    2026-12-27: 영상·만화에는 11월부터 라벨을 붙였는데 카드에는 빠져 있었다(운영자 12/10 '게시할 때 자동으로 붙는다'와 다름).
    인스타 기준(2026-12-02 개정)은 실제 사진으로 착각할 수 있는 AI 이미지에도 표시를 요구하고, 없으면 추천에서 뺀다 — 켜는 날은 운영자가 정한다(OWNER_TODO).
    사진 출처를 모르는 게시물은 라벨을 켜기 전에도 올리지 않는다(SourceUnknown) — 나중에 되짚을 수 없다."""
    from edith.ai_photos import uses_ai_photos
    ai, why = uses_ai_photos(key)
    if ai is None:
        raise SourceUnknown(why)
    start = str(cfg.get("card_ai_label_from") or "")
    if not start or str(key)[:10] < start:
        return False
    print(f"  AI 정보 라벨: {'붙임' if ai else '안 붙임'} — {why}")
    return ai


def post_carousel(g, uid, key, folder, site_url, dry, label=None):
    """label 에 dict 를 주면 AI 정보 라벨을 붙여 만들고 결과를 label['ai_label'] 에 남긴다. 인스타가 라벨을 거절하면 올리지 않고 LabelRejected."""
    jpgs = sorted((folder / "ig").glob("*.jpg"))
    if not 2 <= len(jpgs) <= 10:
        raise IGError(f"캐러셀은 JPEG 2~10장이어야 합니다(지금 {len(jpgs)}장, {folder / 'ig'})")
    urls = [f"{site_url}/instagram/{key}/ig/{p.name}" for p in jpgs]
    wait_public(urls)
    alts = load_alts(folder)
    # 장별 캡션 시험(2026-12-03 운영자 — 앱은 2026-06-18~ 'Multiple captions'. 12/03 probe-captions: API 가 장 caption 을 오류 없이 받지만
    # 컨테이너에 남지 않음 → 실제 게시에서 보이는지 저녁 게시로 확인). slide_captions.json 이 있는 게시물만, 공용 캡션은 그대로 붙는다.
    slide_caps = {}
    try:
        slide_caps = json.loads((folder / "slide_captions.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    children = []
    for p, u in zip(jpgs, urls):
        params = {"image_url": u, "is_carousel_item": "true"}
        if alts.get(p.name):
            params["alt_text"] = alts[p.name]
        if slide_caps.get(p.name):
            params["caption"] = slide_caps[p.name]
        try:
            children.append(g.call("POST", f"{uid}/media", **params)["id"])
        except IGError as e:
            if "caption" in params:   # 장 캡션 때문에 막히면 빼고 다시 — 공용 캡션만으로 올린다
                print(f"  ⚠ 장 캡션을 받지 않아 빼고 올립니다({e})")
                slide_caps = {}
                params.pop("caption")
                children.append(g.call("POST", f"{uid}/media", **params)["id"])
                continue
            if "alt_text" not in params:
                raise
            # 대체 텍스트 때문에 게시가 막히면 안 된다 — 빼고 다시, 남은 장도 빼고 올린다
            print(f"  ⚠ 대체 텍스트를 받지 않아 빼고 올립니다({e})")
            alts = {}
            params.pop("alt_text")
            children.append(g.call("POST", f"{uid}/media", **params)["id"])
    for n, child in enumerate(children, 1):   # 장마다 처리가 끝난 뒤에 묶어야 게시가 거절되지 않는다
        g.wait_ready(child, f"캐러셀 {n}번째 장")
    caption = (folder / "caption.txt").read_text(encoding="utf-8").strip()
    params = dict(media_type="CAROUSEL", children=",".join(children), caption=caption)   # 라벨은 묶음(부모)에만 붙인다 — 장마다는 받지 않는다
    parent = create_with_ai_label(g, uid, params, label, required=True) if label is not None else g.call("POST", f"{uid}/media", **params)["id"]
    g.wait_ready(parent, "캐러셀")
    if dry:
        print(f"  (dry-run) 캐러셀 컨테이너 준비 완료 — {len(children)}장, 게시하지 않음")
        return None
    return publish(g, uid, parent, "캐러셀")


def reel_caption(folder, track=None):
    """릴스 캡션 = build_issue.py 가 만든 reel_caption.txt(훅·요약 한 문장·피드 안내·해시태그).
    음악 출처는 캡션에 쓰지 않는다(2026-09-25 요청) — 영상 위쪽에 들어가고(make_reel.py), 못 넣으면 댓글로(music_credit).
    파일이 없으면(주간 특집·예전 호) caption.txt 의 첫 줄과 해시태그로 같은 모양을 만든다."""
    ai = (track or {}).get("style") == "ai"
    path = folder / ("reel_ai_caption.txt" if ai and (folder / "reel_ai_caption.txt").exists() else "reel_caption.txt")
    if path.exists():
        text = path.read_text(encoding="utf-8").strip()
        from edith.site import with_today_link   # 2026-11-23~ 데일리 호 릴스: 해시태그 앞에 '오늘 호 전문은 프로필 링크' 한 줄(extra/ 소개 릴스는 폴더 이름이 날짜가 아니라 그대로)
        text = with_today_link(text, folder.name)
        return text   # 2026-11-22 운영자 '캡션의 「이 영상과 목소리는 AI로 만들었어요」 삭제' — AI 표시는 인스타 'AI 정보' 라벨이 한다(라벨이 거절되면 create_with_ai_label 이 그때만 캡션에 붙인다)
    from edith.site import _GENERIC_TAGS
    cap = (folder / "caption.txt").read_text(encoding="utf-8").strip().splitlines()
    line = next((x for x in reversed(cap) if x.startswith("#")), "")
    keep = [t.lstrip("#") for t in line.split() if t.startswith("#")]
    keep = [t for t in keep if t not in _GENERIC_TAGS and t.upper() != "EDITH"][:3] + ["EDITH"]
    return "\n".join([cap[0] if cap else "", "", "카드 전체는 피드 게시물에 있어요.", " ".join("#" + t for t in keep)]).strip()


def music_credit(track):
    """CC BY 곡의 출처 한 줄(영상에 넣지 못했을 때 릴스 댓글로 단다)."""
    line = f"음악 · {track['title']} — {track['artist']}"
    if track.get("license", "").upper() != "CC0":
        line += f" ({track['license']}, {track.get('source_name', 'Wikimedia Commons')})"
    return line


AI_REEL = "reel_ai.mp4"   # 2026-11-01 운영자: 힉스필드로 만든 AI 영상 릴스(대사·음악 포함) — 있으면 그날 릴스를 이것으로 올린다
AI_NOTE_KEY = "AI로 만들"   # 'AI 정보' 라벨이 거절된 때만 캡션에 붙이는 말(2026-11-22~ 평소엔 캡션에 쓰지 않는다 — 운영자)
AI_NOTE = "이 영상과 목소리는 AI로 만들었어요."


def ai_track(video, ffmpeg):
    """AI 영상 릴스의 게시 기록용 정보(성과표가 형식 'ai' 로 따로 비교한다). 소리는 영상 안에 있어 출처 댓글이 필요 없다."""
    seconds = None
    try:
        probe = subprocess.run([ffmpeg.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", str(video)], capture_output=True, text=True, timeout=60)
        seconds = round(float(probe.stdout.strip()), 1)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    return {"title": "AI 영상(자체 음악·목소리)", "artist": "EDIT H", "license": "CC0", "credit_in_video": True,
            "style": "ai", "seconds": seconds, "hook": True}


def build_reel(key, folder, ffmpeg):
    """make_reel.py 로 folder/reel.mp4 를 만든다. (영상 경로, 곡) — 쓸 곡이 없으면 (None, None).
    folder/reel_ai.mp4(AI 영상 릴스)가 있으면 만들지 않고 그것을 쓴다."""
    ai = folder / AI_REEL
    if ai.exists():
        track = ai_track(ai, ffmpeg)
        print(f"  AI 영상 릴스 {ai.stat().st_size // 1024}KB · {track['seconds']}초")
        return ai, track
    out = folder / "reel.mp4"
    proc = subprocess.run([sys.executable, str(AUTOMATION / "make_reel.py"), key, "--out", str(out), "--ffmpeg", ffmpeg],
                          capture_output=True, text=True)
    if proc.returncode == 3:
        print("  " + proc.stdout.strip())
        return None, None
    if proc.returncode != 0:
        raise IGError(f"릴스 영상 만들기 실패: {(proc.stderr or proc.stdout)[-800:]}")
    info = json.loads(proc.stdout.strip().splitlines()[-1])
    # style(vertical=세로 전용 프레임 · cards=카드)·seconds 는 게시 기록에 남겨 성과표가 형식별로 비교한다
    track = {**info["track"], "credit_in_video": bool(info.get("credit_in_video")),
             "style": info.get("style", "cards"), "seconds": info.get("seconds"), "hook": bool(info.get("hook"))}
    print(f"  릴스 영상 {out.stat().st_size // 1024}KB — 음악: {track['title']} / {track['artist']}"
          + (" (출처는 영상 안에)" if track["credit_in_video"] else ""))
    return out, track


def email_reel(key, folder, ffmpeg):
    """릴스 자동 게시를 못 하는 동안(config.instagram.reel=false, reel_delivery='email') 영상과 캡션을
    운영자 메일(SMTP_USER)로 보낸다 — 휴대폰에서 받아 인스타 앱으로 직접 올린다. 보낸 곡을 돌려준다."""
    import smtplib
    import ssl
    from edith.mail_head import new_mail
    user, pw = os.environ.get("SMTP_USER", ""), "".join(os.environ.get("SMTP_PASSWORD", "").split())
    if not user or not pw:
        raise IGError("SMTP_USER·SMTP_PASSWORD 가 없어 릴스 영상을 메일로 보낼 수 없습니다")
    out, track = build_reel(key, folder, ffmpeg)
    if not out:
        return None
    caption = reel_caption(folder, track)
    msg = new_mail()
    msg["Subject"] = f"[EDIT H] 오늘의 릴스 {key} — 휴대폰에서 올려주세요"
    msg["From"] = msg["To"] = user
    msg.set_content(
        "오늘 릴스 영상과 캡션이에요. 인스타 API 가 영상 직접 업로드를 받지 않아 자동 게시 대신 보내드려요.\n\n"
        "올리는 법: 첨부 영상 저장 → 인스타 앱 + → 릴스 → 영상 선택 → 아래 캡션 붙여넣기 → 공유\n"
        "(인기 음원으로 바꾸려면 편집에서 원래 소리를 끄고 음원을 고르세요. 캡션의 음악 출처 줄은 원곡을 쓸 때만 남기면 돼요.)\n\n"
        f"── 캡션 ──\n{caption}\n")
    msg.add_attachment(out.read_bytes(), maintype="video", subtype="mp4", filename=f"edit_h_reel_{key}.mp4")
    with smtplib.SMTP_SSL(os.environ.get("SMTP_HOST") or "smtp.gmail.com", int(os.environ.get("SMTP_PORT") or 465),
                          context=ssl.create_default_context()) as smtp:
        smtp.login(user, pw)
        smtp.send_message(msg)
    return track


def publish_video(out, key):
    """영상을 main 에 커밋·푸시해 GitHub Pages 공개 주소로 만든다(2026-09-25 사용자 허락).
    Instagram 로그인 API(graph.instagram.com)는 릴스 파일 직접 업로드를 받지 않고 공개 video_url 만 받는다.
    일반 커밋이고(강제 푸시 없음), 다른 변경(게시 기록 등)은 건드리지 않는다. 오래된 영상은 prune() 이 정리한다."""
    env = {**os.environ, "GIT_AUTHOR_NAME": "github-actions[bot]", "GIT_COMMITTER_NAME": "github-actions[bot]",
           "GIT_AUTHOR_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com",
           "GIT_COMMITTER_EMAIL": "41898282+github-actions[bot]@users.noreply.github.com"}
    rel = out.relative_to(ROOT).as_posix()

    def git(*a):
        return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, text=True, env=env)

    git("add", "--", rel)
    if git("diff", "--cached", "--quiet", "--", rel).returncode != 0:
        r = git("commit", "-m", f"Add reel video for {key}", "--", rel)
        if r.returncode != 0:
            raise IGError(f"릴스 영상 커밋 실패: {(r.stderr or r.stdout)[-300:]}")
    for i in range(4):
        if git("push", "origin", "HEAD:main").returncode == 0:
            return
        git("pull", "--rebase", "--autostash", "origin", "main")
        time.sleep(5 * (i + 1))
    raise IGError("릴스 영상을 main 에 푸시하지 못했습니다")


def probe_trial(g, uid, site_url):
    """트라이얼 릴스(비팔로워에게만 먼저 노출) 지원 확인(2026-10-02 — Meta 문서에는 trial_params 예시가 있고 Codex 는 앱 전용이라 봄).
    이미 공개된 지난 릴스 영상으로 컨테이너만 만들고 처리 상태를 본다. media_publish 를 부르지 않으므로 아무것도 게시되지 않는다
    (게시하지 않은 컨테이너는 24시간 뒤 사라진다). 결과는 automation/ig_posted/trial_probe.json 에 남긴다."""
    videos = sorted(f for f in INSTAGRAM_DIR.glob("20*/reel.mp4") if _tracked(f))
    if not videos:
        print("✗ 공개된 릴스 영상이 없어 확인할 수 없습니다")
        return
    v = videos[-1]
    url = f"{site_url}/instagram/{v.parent.name}/reel.mp4"
    result = {"at": now_kst().isoformat(timespec="seconds"), "video": url}
    try:
        cid = g.call("POST", f"{uid}/media", media_type="REELS", video_url=url, caption="trial probe (not published)",
                     share_to_feed="false", trial_params=json.dumps({"graduation_strategy": "SS_PERFORMANCE"}))["id"]
        g.wait_ready(cid, "트라이얼 릴스 확인용", timeout=600)
        result.update(supported=True, note="컨테이너 생성·처리 완료(게시 안 함)")
        print("✓ trial_params 를 받습니다 — 트라이얼 릴스를 API 로 올릴 수 있어요(이번 확인은 게시하지 않았습니다)")
    except IGError as e:
        result.update(supported=False, error=str(e)[:300])
        print(f"✗ trial_params 를 받지 않습니다 — 트라이얼 릴스는 앱에서만: {e}")
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    (LOG_DIR / "trial_probe.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


PROBE_IMAGE = "assets/probe/ratio-3x4.jpg"   # 1080×1440 시험 그림(내용 없음)


def probe_ratio(g, uid, site_url, image_url=None):
    """3:4(1080×1440) 카드를 API 가 받는지 확인(2026-10-30 — 운영자가 준 '슬라이드투티켓 템플릿 ver.3'이 3:4. 인스타 앱은 2025-05 부터
    3:4 게시를 받고 프로필 격자도 2025-01 부터 3:4 인데, 게시 API 문서에는 4:5~1.91:1 만 적혀 있다).
    시험 그림으로 캐러셀 장 2개와 캐러셀 컨테이너만 만들고 처리 상태를 본다. media_publish 를 부르지 않으므로 아무것도 게시되지 않는다
    (게시하지 않은 컨테이너는 24시간 뒤 사라진다). 결과는 출력과 GitHub 실행 요약(GITHUB_STEP_SUMMARY)에만 — 저장소엔 쓰지 않는다.
    받으면 config.instagram.card_ratio_from 에 날짜를 넣어 그날부터 3:4 카드를 만든다. True/False 를 돌려준다."""
    url = image_url or f"{site_url}/{PROBE_IMAGE}"
    note = ""
    try:
        wait_public([url], timeout=300)
        kids = [g.call("POST", f"{uid}/media", image_url=url, is_carousel_item="true")["id"] for _ in range(2)]
        for n, kid in enumerate(kids, 1):
            g.wait_ready(kid, f"3:4 시험 {n}번째 장")
        parent = g.call("POST", f"{uid}/media", media_type="CAROUSEL", children=",".join(kids),
                        caption="ratio probe (not published)")["id"]
        g.wait_ready(parent, "3:4 시험 캐러셀")
        ok = True
        print("✓ 3:4(1080×1440) 캐러셀 컨테이너가 만들어졌습니다 — API 로 3:4 카드를 올릴 수 있어요(이번 확인은 게시하지 않았습니다)")
    except IGError as e:
        ok, note = False, str(e)[:300]
        print(f"✗ 3:4 캐러셀을 받지 않습니다 — 카드는 4:5 그대로: {e}")
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write(f"### 3:4 비율 확인 — {'받음' if ok else '거절'}\n\n시험 그림: {url}\n\n" + (f"오류: `{note}`\n" if note else ""))
    return ok


def probe_captions(g, uid, site_url, image_url=None):
    """캐러셀 장마다 다른 캡션(인스타 앱 2026-06-18~ 'Multiple captions')을 게시 API 로 넣을 수 있는지 확인(2026-12-03 운영자 '자동게시로 장별캡션
    가능한지 테스트'). 시험 그림으로 caption 을 붙인 캐러셀 장 2개 → 장 컨테이너가 caption 을 돌려주는지 → 캐러셀 컨테이너까지 만들고 끝.
    media_publish 를 부르지 않으므로 아무것도 게시되지 않는다(24시간 뒤 사라짐). 결과는 출력·실행 요약에만. True = 장 컨테이너가 캡션을 받아 둠."""
    url = image_url or f"{site_url}/{PROBE_IMAGE}"
    lines, ok = [], False
    try:
        wait_public([url], timeout=300)
        kids = []
        for n in (1, 2):
            try:
                kid = g.call("POST", f"{uid}/media", image_url=url, is_carousel_item="true", caption=f"slide {n} caption probe")["id"]
                lines.append(f"{n}번째 장: caption 을 붙여 만들기 — 받음(id {kid})")
            except IGError as e:
                lines.append(f"{n}번째 장: caption 을 붙이면 거절 — {str(e)[:200]}")
                kid = g.call("POST", f"{uid}/media", image_url=url, is_carousel_item="true")["id"]
            kids.append(kid)
            g.wait_ready(kid, f"장별 캡션 시험 {n}번째 장")
        for n, kid in enumerate(kids, 1):
            try:
                got = g.call("GET", kid, fields="id,caption,status_code")
                lines.append(f"{n}번째 장 컨테이너 읽기: caption={got.get('caption')!r}")
                ok = ok or bool(got.get("caption"))
            except IGError as e:
                lines.append(f"{n}번째 장 컨테이너 caption 읽기 실패 — {str(e)[:200]}")
        parent = g.call("POST", f"{uid}/media", media_type="CAROUSEL", children=",".join(kids), caption="captions probe (not published)")["id"]
        g.wait_ready(parent, "장별 캡션 시험 캐러셀")
        lines.append("캐러셀 컨테이너 만들기 — 받음(게시하지 않음)")
    except IGError as e:
        lines.append(f"시험 중 오류 — {str(e)[:300]}")
    verdict = ("장 컨테이너가 캡션을 받아 둠 — 실제 게시에서 장별로 보이는지 한 번 더 확인 필요" if ok
               else "API 로는 장별 캡션을 넣을 수 없음(받지 않거나 저장하지 않음) — 공용 캡션 그대로")
    print("\n".join(["■ 장별 캡션 API 시험", *[f"  {x}" for x in lines], f"→ {verdict}"]))
    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if summary:
        with open(summary, "a", encoding="utf-8") as f:
            f.write("### 장별 캡션 API 시험\n\n" + "\n".join(f"- {x}" for x in lines) + f"\n\n**{verdict}**\n")
    return ok


REEL_COVER = "reel_cover.jpg"   # 2026-11-21 운영자 '썸네일도 엄청 중요하다' — 있으면 릴스 표지(cover_url)로(pilots/ai_reel/reel_cover.py 가 만든다)


def reel_cover_params(folder, key, site_url):
    """릴스 표지 — folder/reel_cover.jpg 가 있으면 {'cover_url': 공개 주소}, 없으면 예전처럼 영상 0.8초 프레임 {'thumb_offset': '800'}."""
    if (Path(folder) / REEL_COVER).exists():
        return {"cover_url": f"{site_url}/instagram/{key}/{REEL_COVER}"}
    return {"thumb_offset": "800"}


def post_reel(g, uid, key, folder, cfg, dry, ffmpeg, site_url):
    out, track = build_reel(key, folder, ffmpeg)
    if not out:
        return None, None
    if dry:
        print("  (dry-run) 릴스는 올리지 않음")
        return None, track
    publish_video(out, key)
    url = f"{site_url}/instagram/{key}/{out.name}"
    wait_public([url], timeout=900, kind="video", sizes={url: out.stat().st_size})
    print(f"  영상 공개 주소 {url}")
    feed = reel_to_feed(cfg, key)
    track["feed"] = feed
    cover = reel_cover_params(folder, key, site_url)
    if "cover_url" in cover:
        publish_video(Path(folder) / REEL_COVER, key)   # 보통 PR 로 이미 main 에 있다(없을 때만 커밋)
        wait_public([cover["cover_url"]], timeout=900)
        print(f"  릴스 표지 {cover['cover_url']}")
    params = dict(media_type="REELS", video_url=url, caption=reel_caption(folder, track),
                  share_to_feed="true" if feed else "false", **cover)

    def create(prm):
        return create_with_ai_label(g, uid, prm, track) if track.get("style") == "ai" else g.call("POST", f"{uid}/media", **prm)["id"]
    try:
        cid = create(params)
    except IGError as e:
        if "cover_url" not in params:
            raise
        print(f"  ⚠ 표지(cover_url)로 만들기 실패 — 영상 0.8초 프레임으로 다시: {e}")
        params = {k: v for k, v in params.items() if k != "cover_url"}
        params["thumb_offset"] = "800"
        cid = create(params)
    track["cover"] = "cover_url" in params
    g.wait_ready(cid, "릴스", timeout=900)
    media_id = publish(g, uid, cid, "릴스")
    if track.get("license", "").upper() != "CC0" and not track.get("credit_in_video"):
        try:  # 라이선스(CC BY)가 요구하는 출처 표시 — 영상에 못 넣었을 때만 댓글로
            g.call("POST", f"{media_id}/comments", message=music_credit(track))
            print("  ✓ 음악 출처 댓글")
        except IGError as e:
            print(f"  ⚠ 음악 출처 댓글 실패: {e}")
    return media_id, track


EXTRA_DIR = "extra"   # 2026-11-01 운영자 '나머지 4개는 내가 앱에서 무료로' — 메인 2~5번 AI 영상: instagram/{날짜}/extra/{n}/reel_ai.mp4


def post_extra(g, uid, key, n, cfg, dry, ffmpeg, site_url):
    """메인 n번 이슈의 AI 영상 릴스(운영자가 앱에서 만든 원본 + 대사·자막, qa.py 검수) — (게시 id, 정보).
    캡션은 그 폴더의 reel_ai_caption.txt 만 쓴다(검수한 캡션이 없으면 올리지 않는다). AI 정보 라벨, 스토리·만화는 H PICK 만."""
    folder = INSTAGRAM_DIR / key / EXTRA_DIR / str(n)
    video = folder / AI_REEL
    if not video.exists():
        raise IGError(f"{key} 메인 {n}번: {EXTRA_DIR}/{n}/{AI_REEL} 이 없습니다")
    if not (folder / "reel_ai_caption.txt").exists():
        raise IGError(f"{key} 메인 {n}번: reel_ai_caption.txt 가 없습니다 — 검수한 캡션 없이 올리지 않는다")
    track = ai_track(video, ffmpeg)
    if dry:
        print(f"  (dry-run) 메인 {n}번 AI 릴스는 올리지 않음 · {track['seconds']}초")
        return None, track
    publish_video(video, key)
    url = f"{site_url}/instagram/{key}/{EXTRA_DIR}/{n}/{AI_REEL}"
    wait_public([url], timeout=900, kind="video", sizes={url: video.stat().st_size})
    print(f"  영상 공개 주소 {url}")
    track["feed"] = reel_to_feed(cfg, key)
    params = dict(media_type="REELS", video_url=url, caption=reel_caption(folder, track),
                  share_to_feed="true" if track["feed"] else "false", thumb_offset="800")
    cid = create_with_ai_label(g, uid, params, track)
    g.wait_ready(cid, "릴스", timeout=900)
    return publish(g, uid, cid, "릴스"), track


NEWS_REEL = "news_reel.mp4"   # 2026-12-07 운영자 '기존 뉴스 편집해서 쇼츠로' — 공개(저작권 없는) 원본 영상 + 우리 번역 자막. AI 생성이 아니라 AI 라벨을 붙이지 않는다


def post_news(g, uid, key, folder, dry, site_url):
    """뉴스 클립 릴스 — instagram/{key}/news_reel.mp4 + caption.txt(검수한 캡션). AI 라벨 없음(실제 영상), 피드에도 공유."""
    video = folder / NEWS_REEL
    if not video.exists():
        raise IGError(f"{key}: {NEWS_REEL} 이 없습니다")
    if dry:
        print(f"  (dry-run) 뉴스 클립 릴스는 올리지 않음 — {video.relative_to(ROOT)}")
        return None
    url = f"{site_url}/instagram/{key}/{NEWS_REEL}"
    publish_video(video, key)
    wait_public([url], timeout=900, kind="video", sizes={url: video.stat().st_size})
    print(f"  영상 공개 주소 {url}")
    # 표지: reel_cover.jpg 가 있으면 그것(12/09 미래코드 — 격자 표지는 영상 첫 화면과 따로, 꽉 찬 장면+딱지+두 줄 제목), 없으면 1초 프레임
    cover = reel_cover_params(folder, key, site_url)
    if "cover_url" in cover:
        publish_video(Path(folder) / REEL_COVER, key)
        wait_public([cover["cover_url"]], timeout=900)
        print(f"  릴스 표지 {cover['cover_url']}")
    else:
        cover = {"thumb_offset": "1000"}
    params = dict(media_type="REELS", video_url=url, caption=(folder / "caption.txt").read_text(encoding="utf-8").strip(),
                  share_to_feed="true", **cover)
    try:
        cid = g.call("POST", f"{uid}/media", **params)["id"]
    except IGError as e:
        if "cover_url" not in params:
            raise
        print(f"  ⚠ 표지(cover_url)로 만들기 실패 — 영상 1초 프레임으로 다시: {e}")
        params = {k: v for k, v in params.items() if k != "cover_url"}
        params["thumb_offset"] = "1000"
        cid = g.call("POST", f"{uid}/media", **params)["id"]
    g.wait_ready(cid, "릴스", timeout=900)
    if reel_cancelled(key):
        return None
    return publish(g, uid, cid, "릴스")


def reel_cancelled(key):
    """예약을 취소한 릴스인가 — 준비를 시작하기 전과 공개 직전에 방금 푸시한 예약표를 다시 읽는다(12/29 08:41 — 취소했는데 이미 뜬 실행이 올렸다)."""
    import reels
    at = reels.load_stopped(fresh=True).get(key)
    if at:
        print(f"  {key} 는 {at} 에 예약을 취소해 올리지 않음")
    return bool(at)


def story_on(cfg, key):
    """E9 아침 스토리를 올리는 날인가 — config.instagram.story_from 부터(2026-10-22~, E7·E8 판정 뒤로 미룸). 데일리 호만(주간 특집 키 제외).
    2026-12-28 까지는 '크리에이터 계정은 API 스토리가 안 된다'고 보고 시도조차 하지 않았다. 12/28 19:33 크리에이터 계정에 5장이 실제로 올라가
    그 규칙을 없앴다(운영자 12/29 '응' — 매일 아침 자동으로)."""
    start = cfg.get("story_from")
    return bool(start and str(key)[:10] >= start and "weekly" not in str(key))


def ai_video_day(cfg, key):
    """그날 AI 릴스 영상을 만드는 날로 정해져 있나.
    - config.instagram.ai_video_weekly({from, weekday})의 from 부터는 **그 요일(월)만** — 2026-11-17 운영자 '일주일에 한 번, 월요일 아침 4주'.
    - config.instagram.ai_video_weekdays_from(날짜)부터는 **평일(월~금)만** — 2026-11-13 운영자 '릴스 영상은 주말만 제외하는 방향으로'.
      주말은 영상 없이 웹툰만 만드는 날이다(automation/RUNBOOK_REEL.md).
    - 그 전: config.instagram.ai_video_even_days({from, until}, 11월 크레딧 계획: 짝수 날만) 기간의 홀수 날이면 아니다.
    영상을 만들지 않기로 정한 날에 '스토리는 릴스만'을 적용하면 아침 카드 스토리가 건너뛰어져 19:30 대신 올리기만 나간다
    (11/05·11/07 회고: 첫 장 도달 약 2시간 6·0 — 아침 영상 스토리는 18~19). 그래서 그런 날은 아침 캐러셀 실행(발송 시각)이 카드 스토리를 올린다."""
    day = str(key)[:10]
    if cfg.get("ai_video_off_from") and day >= cfg["ai_video_off_from"]:   # 2026-12-11 운영자 '릴스 이제 올리지 말자' — 쉬는 동안엔 어느 날도 영상 날이 아니다
        return False
    days2 = cfg.get("ai_video_days_2") or {}
    if days2.get("from") and day >= days2["from"]:   # 2026-11-27 운영자 '앞으로 릴스는 월·금만' — 월·수·금 규칙보다 먼저
        try:
            return dt.date.fromisoformat(day).weekday() in set(days2.get("weekdays") or [])
        except ValueError:
            return True
    days = cfg.get("ai_video_days") or {}
    if days.get("from") and day >= days["from"]:   # 2026-11-22 운영자 '월·수·금 주 3회' — 매일 규칙보다 먼저
        try:
            return dt.date.fromisoformat(day).weekday() in set(days.get("weekdays") or [])
        except ValueError:
            return True
    daily = cfg.get("ai_video_daily_from")
    if daily and day >= daily:   # 2026-11-21 운영자 '조회수 1만 되도록 노력해 줘' — 매일 영상 날(주 1회 규칙보다 먼저)
        return True
    weekly = cfg.get("ai_video_weekly") or {}
    if weekly.get("from") and day >= weekly["from"]:
        try:   # 2026-11-17 운영자 '릴스는 일주일에 한 번, 월요일 아침' — 그 요일만 영상 날(평일 매일 규칙보다 먼저)
            return dt.date.fromisoformat(day).weekday() == int(weekly.get("weekday", 0))
        except ValueError:
            return True
    weekdays_from = cfg.get("ai_video_weekdays_from")
    if weekdays_from and day >= weekdays_from:
        try:
            return dt.date.fromisoformat(day).weekday() < 5   # 월 0 … 금 4
        except ValueError:   # 날짜로 읽히지 않는 키 — 예전처럼 영상 날로 본다
            return True
    plan = cfg.get("ai_video_even_days") or {}
    if plan.get("from") and plan["from"] <= day <= plan.get("until", "9999-12-31"):
        return int(day[8:10]) % 2 == 0
    return True


def image_reel_on(cfg, key):
    """이미지를 이어 붙여 만든 영상 릴스(make_reel.py — 카드·세로 프레임 슬라이드)를 올리는 호인가 — config.instagram.image_reel_until(날짜)까지만.
    2026-11-12 운영자 '릴스에서 이미지 붙여서 만드는 영상 릴스는 앞으로 하지 마' — 그 뒤 호(데일리·주간 특집)는 AI 영상 릴스(reel_ai.mp4)가
    있을 때만 릴스를 올린다. 날짜로 나눠 지난 호의 기록·다시 실행은 그대로다. 설정이 없으면 예전처럼 올린다."""
    until = cfg.get("image_reel_until")
    return not until or str(key)[:10] <= until


def reel_wanted(cfg, key, folder):
    """그 호에 올릴 릴스가 있나 — AI 영상 릴스 파일이 있거나, 이미지 릴스를 아직 올리는 날짜면."""
    return (Path(folder) / AI_REEL).exists() or image_reel_on(cfg, key)


def story_reel_only(cfg, key):
    """2026-11-02 운영자 '스토리에 올릴 때는 릴스만 올리는 건 어때?' — config.instagram.story_reel_only_from 부터 데일리 호의 스토리는
    그날 AI 릴스 영상 한 장만 올린다(아침 카드 스토리 4장은 안 올림). 근거: 카드 4장 + AI 영상 1장(하루 5장)이 된 10/31 부터
    카드 스토리 첫 장 도달이 23~36 → 13~14 로 줄었다. 예비 호 날·AI 릴스를 못 만든 날은 카드 스토리를 그대로(릴스 실행이 대신 올린다).
    AI 영상을 만들지 않기로 정한 날(ai_video_day 가 아님 — 2026-11-13~ 주말, 그 전 11월 홀수 날)은 처음부터 아침 카드 스토리를 올린다(2026-11-08~)."""
    start = cfg.get("story_reel_only_from")
    return bool(start and str(key)[:10] >= start and "weekly" not in str(key) and ai_video_day(cfg, key))


def cards_after_ai(cfg, key):
    """E21 판정(2026-11-09 되돌림) — config.instagram.story_cards_after_ai_from 부터 '스토리는 릴스만'(story_reel_only) 날에도
    AI 영상 스토리 바로 뒤에 아침 카드 스토리를 이어 올린다. 순서는 릴스 → 카드(11/03 운영자 '스토리는 릴스가 먼저') — 아침 캐러셀 실행은
    그대로 카드를 건너뛰고, AI 영상 스토리를 올리는 릴스 실행이 이어 올린다. 근거: AI 영상 스토리만 올린 날(11/03·11/04·11/06·11/08)
    첫 장 도달 19·18·10·5(평균 13) vs 카드 스토리 날(10/30~11/02) 23·13·14·17(평균 16.8), 최근 7일 팔로워 도달 63 → 51."""
    start = cfg.get("story_cards_after_ai_from")
    return bool(start and str(key)[:10] >= start and "weekly" not in str(key))


def is_rewind(key, kind="daily"):
    """그날 content 가 예비 호(다시 보기)인가."""
    content = ROOT / "content" / f"{str(key)[:10]}.json"
    return kind == "daily" and content.exists() and bool(json.loads(content.read_text(encoding="utf-8")).get("rewind"))


def story_image(folder, key, site_url):
    """스토리용 이미지 공개 주소 — 세로 릴스 첫 장(r1_hook.jpg, 1080×1920)이 있으면 그것, 없으면(예비 호) 표지 JPEG."""
    if (folder / "reel_frames" / "r1_hook.jpg").exists():
        return f"{site_url}/instagram/{key}/reel_frames/r1_hook.jpg"
    jpgs = sorted((folder / "ig").glob("*.jpg"))
    return f"{site_url}/instagram/{key}/ig/{jpgs[0].name}" if jpgs else None


def story_images(folder, key, site_url, hook=True):
    """스토리로 올릴 이미지 공개 주소들(올릴 순서). 2026-10-29 운영자 '훅 화면 한 장뿐이라 아무 내용이 없다':
    build_issue 가 만든 story/ 화면(H PICK 브리핑·오늘의 소식·관련 기사, 못 만들면 카드 화면 — 훅이 없는 호는 훅·표지부터)을 훅 화면 뒤에 잇는다.
    API 는 게시물·링크 스티커를 못 붙여 눌러서 피드로 보낼 수 없으니, 스토리만 넘겨도 오늘 내용이 보이게 한다.
    story/ 가 없는 호(그 전 호·화면 만들기 실패)는 예전처럼 한 장. hook=False 면 훅 화면을 빼고 브리핑 화면만 — AI 영상 스토리
    바로 뒤에 이어 올릴 때(E21 판정, 11/10~) AI 영상이 이미 훅이라 같은 역할의 정지 화면을 또 넣지 않는다(Codex 리뷰)."""
    frames = sorted((folder / "story").glob("s*.jpg"))
    if not frames:
        one = story_image(folder, key, site_url)
        return [one] if one else []
    hook = hook and (folder / "reel_frames" / "r1_hook.jpg").exists() and not frames[0].stem.endswith(("_cover", "_hook"))
    return ([f"{site_url}/instagram/{key}/reel_frames/r1_hook.jpg"] if hook else []) + \
        [f"{site_url}/instagram/{key}/story/{f.name}" for f in frames]


def create_with_ai_label(g, uid, params, info, required=False):
    """AI 영상 컨테이너 — 인스타 'AI 정보' 라벨(is_ai_generated, 2026-06-22 Content Publishing API)을 붙여 만든다.
    11/01 운영자: '영상 안 AI 표시는 빼 줘, 인스타에 올릴 때 표시하니까'. 이 계정 API 가 라벨 값을 안 받으면 라벨 없이 다시 만들고
    info['ai_label']=False 로 남기고, 그때만 캡션에 'AI로 만들었어요' 한 줄을 붙인다(2026-11-22 운영자 '캡션의 AI 줄 삭제' — 평소엔 라벨이 밝힌다).
    required=True 면 라벨 없이 다시 만들지 않고 LabelRejected — 스토리는 캡션이 없고, 카드·캡션에는 'AI 생성'을 적지 않아(운영자 12/10) 표시가 하나도 남지 않는다."""
    try:
        cid = g.call("POST", f"{uid}/media", is_ai_generated="true", **params)["id"]
        info["ai_label"] = True
        return cid
    except IGError as e:
        if "is_ai_generated" not in str(e) and "nvalid parameter" not in str(e) and "(code 100)" not in str(e):
            raise
        info["ai_label"] = False
        if required:   # 캡션도 화면 표시도 없는 스토리(Codex 리뷰)·카드(2026-12-27 재검수)는 라벨 없이 올리지 않는다
            raise LabelRejected(f"AI 라벨을 받지 않아 올리지 않음(AI 표시가 하나도 없게 됨): {e}")
        if "caption" in params and AI_NOTE_KEY not in params["caption"]:   # 라벨이 없을 때만 캡션 한 줄로 밝힌다(2026-11-22~)
            params = {**params, "caption": (params["caption"] + "\n\n" + AI_NOTE).strip()}
        print(f"  ⚠ AI 라벨 값을 받지 않음 — 라벨 없이 다시 만들고 캡션에 AI 한 줄을 붙임: {e}")
        return g.call("POST", f"{uid}/media", **params)["id"]


COMIC_DIR = "comic"   # 2026-11-01 운영자 '캐러셀도 재미있는 양식으로' → 'H 극장' 4컷 만화(AI 릴스 장면 + 말풍선), 아침 캐러셀과 따로


def post_comic(g, uid, key, folder, site_url, dry):
    """'H 극장' 만화 캐러셀(instagram/{키}/comic/*.jpg + comic_caption.txt + comic_alt.json) — (게시 id, 라벨 정보).
    그림이 AI 영상 장면이라 AI 정보 라벨을 붙이고(못 붙이면 캡션의 'AI로 만들었어요' 한 줄), 캡션에 그 줄이 없으면 붙인다."""
    # 파일명 숫자 순서 — 사전순이면 10장일 때 c10(끝 장)이 두 번째로 올라간다(11/01 Codex)
    jpgs = sorted((folder / COMIC_DIR).glob("*.jpg"), key=lambda p: (int(m.group()) if (m := re.search(r"\d+", p.stem)) else 0, p.name))
    if not 2 <= len(jpgs) <= 10:
        raise IGError(f"만화 캐러셀은 JPEG 2~10장이어야 합니다(지금 {len(jpgs)}장)")
    urls = [f"{site_url}/instagram/{key}/{COMIC_DIR}/{p.name}" for p in jpgs]
    wait_public(urls)
    alt_path = folder / "comic_alt.json"
    alts = json.loads(alt_path.read_text(encoding="utf-8")) if alt_path.exists() else {}
    children = []
    for p, u in zip(jpgs, urls):
        params = {"image_url": u, "is_carousel_item": "true"}
        if alts.get(p.name):
            params["alt_text"] = alts[p.name]
        try:
            children.append(g.call("POST", f"{uid}/media", **params)["id"])
        except IGError:
            if "alt_text" not in params:
                raise
            alts = {}
            params.pop("alt_text")
            children.append(g.call("POST", f"{uid}/media", **params)["id"])
    for n, child in enumerate(children, 1):
        g.wait_ready(child, f"만화 {n}번째 장")
    cap_path = folder / "comic_caption.txt"
    caption = cap_path.read_text(encoding="utf-8").strip() if cap_path.exists() else ""
    info = {}   # AI 표시는 'AI 정보' 라벨(라벨이 거절된 때만 캡션 한 줄 — create_with_ai_label, 2026-11-22 운영자)
    parent = create_with_ai_label(g, uid, dict(media_type="CAROUSEL", children=",".join(children), caption=caption), info)
    g.wait_ready(parent, "만화 캐러셀")
    if dry:
        print(f"  (dry-run) 만화 캐러셀 컨테이너 준비 완료 — {len(children)}장, 게시하지 않음")
        return None, info
    return publish(g, uid, parent, "만화 캐러셀"), info


def post_story_video(g, uid, url, dry, info=None):
    """AI 영상 릴스를 스토리로도(2026-11-01 운영자 '스토리에도 올리고') — 영상 스토리 한 장. 게시한 id(dry-run 이면 None).
    스토리엔 캡션이 없어 AI 정보 라벨이 꼭 붙어야 올린다(못 붙이면 IGError)."""
    cid = create_with_ai_label(g, uid, dict(media_type="STORIES", video_url=url), info if info is not None else {}, required=True)
    g.wait_ready(cid, "스토리 영상", timeout=900)
    if dry:
        print("  (dry-run) 스토리 영상 컨테이너 준비 완료 — 게시하지 않음")
        return None
    return publish(g, uid, cid, "스토리 영상")


def story_size_problems(folder, urls):
    """올리기 직전 크기 검사 — 스토리는 모두 1080×1920(운영자 12/23 '스토리 이미지 사이즈 안맞는다 검수좀하고 올려'). 주소의 끝 두 마디로 우리 파일을 찾아 읽는다."""
    from edith.common import image_size
    out = []
    for u in urls:
        f = Path(folder) / "/".join(u.split("/")[-2:])
        size = image_size(f) if f.exists() else None
        if size != (1080, 1920):
            out.append(f"{f.name} {'×'.join(map(str, size)) if size else '못 읽음'}")
    return out


def post_story(g, uid, key, folder, site_url, dry, done=(), hook=True, label=None, keep=None):
    """E9(2026-10-10~): 캐러셀을 올린 뒤 같은 날 스토리를 — 스토리는 팔로워 홈 맨 위에 뜬다.
    2026-10-09 진단: 팔로워 133명 중 이번 주 우리 게시물을 본 사람 36명. 스토리를 보고 프로필·피드로 오게.
    올린 스토리 id 목록을 돌려준다. done(이미 올린 장)은 건너뛰고, 중간에 실패하면 그때까지 올린 id 를 IGError.posted 에 담는다
    — 다음 실행이 같은 장을 두 번 올리지 않고 이어서 올린다. keep(ids) 은 한 장 올릴 때마다 부른다. label 에 dict 를 주면 사진이 든 장마다 'AI 정보' 표시를 붙인다
    (글만 있는 s*_rest 는 뺀다). 인스타가 표시를 거절하면 표시 없이 올리지 않는다(카드와 같은 기준)."""
    urls = story_images(folder, key, site_url, hook)
    ids = list(done)
    if not urls or len(ids) >= len(urls):
        return ids
    bad = story_size_problems(folder, urls)
    if bad:
        raise IGError(f"스토리 크기가 1080×1920 이 아니라 올리지 않음: {', '.join(bad)}")
    wait_public(urls[len(ids):])
    for i, url in enumerate(urls[len(ids):], len(ids) + 1):
        name = f"스토리 {i}/{len(urls)}"
        for attempt in range(2):
            try:
                params = dict(media_type="STORIES", image_url=url)
                photo = label is not None and not url.endswith("_rest.jpg")
                cid = create_with_ai_label(g, uid, params, label, required=True) if photo else g.call("POST", f"{uid}/media", **params)["id"]
                g.wait_ready(cid, name)
                if dry:
                    print(f"  (dry-run) {name} 컨테이너 준비 완료{' · AI 정보 표시' if photo else ''} — 게시하지 않음")
                    break
                ids.append(publish(g, uid, cid, name))
                if keep:
                    keep(ids)
                break
            except IGError as e:
                if attempt == 0 and media_not_found(e):
                    print(f"  {name}: 인스타가 방금 만든 컨테이너를 못 찾는다고 해(code 24) {STORY_RETRY_WAIT}초 뒤 새로 만들어 다시 올림")
                    time.sleep(STORY_RETRY_WAIT)
                    continue
                e.posted = ids
                raise
    return [] if dry else ids


# 2026-11-14 08:01: 스토리 게시가 '400 OAuthException (code 24): The media with … cannot be found' 로 실패했고
# 다시 시도하는 예비 예약은 09:07 에야 돌았다(GitHub 예약 지연) — 09:09 손으로 다시 돌리니 바로 올라갔다.
# 그래서 이 오류면 같은 실행 안에서 잠시 뒤 컨테이너를 새로 만들어 한 번만 더 시도한다(learnings 11/14 개선 요청).
STORY_RETRY_WAIT = 45


def media_not_found(e):
    s = str(e)
    return "(code 24)" in s and "cannot be found" in s


def reel_to_feed(cfg, key):
    """릴스를 피드(팔로워 홈·프로필 격자)에도 올리나 — reel_share_to_feed 이거나 reel_feed_from ~ reel_feed_until(E7, 2026-10-13~10-16).
    릴스 탭에만 올리면 팔로워 홈 피드엔 안 보여, 초반 반응이 비팔로워 시험 노출(110~150명)에서만 나온다(2026-10-09 진단).
    2026-10-16 회고: 피드에도 올린 뒤 도달이 4분의 1 아래(10/15 하루 28, 10/16 2시간 3)로 떨어져 10/17 부터 끈다(reel_feed_until)."""
    start, until = cfg.get("reel_feed_from"), cfg.get("reel_feed_until")
    day = str(key)[:10]
    return bool(cfg.get("reel_share_to_feed") or (start and day >= start and (not until or day <= until)))


def _tracked(path):
    return subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", str(path)],
                          capture_output=True).returncode == 0


def _save_secret(new_token, name="IG_ACCESS_TOKEN"):
    """GitHub Secret(기본 IG_ACCESS_TOKEN)을 새 값으로 바꾼다(GH_ADMIN_TOKEN 필요). 값은 절대 로그에 찍지 않는다.
    sync_subscribers.py 도 SUBSCRIBERS·SUBSCRIBERS_BACKUP 을 쓸 때 이걸 쓴다."""
    admin, repo = os.environ.get("GH_ADMIN_TOKEN"), os.environ.get("GITHUB_REPOSITORY")
    if not (admin and repo):
        return False
    from nacl import encoding, public  # pip install pynacl (워크플로에서 설치)
    api = f"https://api.github.com/repos/{repo}/actions/secrets"
    hdr = {"Authorization": f"Bearer {admin}", "Accept": "application/vnd.github+json"}
    with urllib.request.urlopen(urllib.request.Request(f"{api}/public-key", headers=hdr), timeout=30) as r:
        pk = json.loads(r.read())
    box = public.SealedBox(public.PublicKey(pk["key"].encode(), encoding.Base64Encoder()))
    body = json.dumps({"encrypted_value": base64.b64encode(box.encrypt(new_token.encode())).decode(),
                       "key_id": pk["key_id"]}).encode()
    req = urllib.request.Request(f"{api}/{name}", data=body, method="PUT",
                                 headers={**hdr, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30):
        pass
    return True


def _token_call(url, params):
    try:
        with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(params), timeout=30) as r:
            return json.loads(r.read())["access_token"]
    except urllib.error.HTTPError as e:
        raise IGError(f"{e.code} {e.read().decode(errors='replace')[:200]}") from None


def maintain_token(token):
    """토큰 관리. 돌려준 토큰으로 이번 실행을 한다.
    1) IG_APP_SECRET 이 있고 아직 확인 전이면 단기 토큰(1~2시간)을 60일 장기 토큰으로 바꿔 Secret 에 저장한다.
    2) 장기 토큰은 7일마다 연장(60일 재시작)해 Secret 에 저장한다 — 사람이 60일마다 새로 넣지 않아도 되게."""
    state_path = LOG_DIR / "_token.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {}
    today = now_kst().date()

    def save_state():
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        state_path.write_text(json.dumps(state) + "\n", encoding="utf-8")

    app_secret = os.environ.get("IG_APP_SECRET", "").strip()
    if app_secret and not state.get("long_lived"):
        try:
            new = _token_call("https://graph.instagram.com/access_token",
                              {"grant_type": "ig_exchange_token", "client_secret": app_secret, "access_token": token})
            if _save_secret(new):
                print("  ✓ 단기 토큰을 60일 장기 토큰으로 바꿔 Secret 에 저장했습니다")
            else:
                print("  ⚠ 장기 토큰으로 바꿨지만 GH_ADMIN_TOKEN 이 없어 저장하지 못했습니다 — 다음 실행 때 토큰이 만료될 수 있습니다")
            token = new
            state.update(long_lived=True, refreshed=today.isoformat())
            save_state()
            return token
        except IGError:
            state["long_lived"] = True  # 교환이 거절되면 이미 장기 토큰이다
            save_state()

    last = dt.date.fromisoformat(state["refreshed"]) if state.get("refreshed") else None
    if last and (today - last).days < 7:
        return token
    if not (os.environ.get("GH_ADMIN_TOKEN") and os.environ.get("GITHUB_REPOSITORY")):
        print("  ⚠ GH_ADMIN_TOKEN 이 없어 토큰 자동 연장을 건너뜀 — 60일마다 IG_ACCESS_TOKEN 을 새로 넣어야 합니다")
        return token
    try:
        new = _token_call("https://graph.instagram.com/refresh_access_token",
                          {"grant_type": "ig_refresh_token", "access_token": token})
        _save_secret(new)
        state.update(long_lived=True, refreshed=today.isoformat())
        save_state()
        print("  ✓ 인스타 토큰을 60일 연장하고 Secret 을 갱신했습니다")
        return new
    except Exception as e:  # 연장 실패(발급 24시간 안 된 토큰 등)는 게시를 막지 않는다
        print(f"  ⚠ 토큰 연장은 다음에 다시 시도합니다({type(e).__name__})")
        return token


def prune(days):
    """게시가 끝난 지 오래된 호의 게시용 JPEG(ig/)·릴스 영상(reel.mp4·reel_ai.mp4)·세로 릴스 프레임(reel_frames/)·스토리 화면(story/)은 지운다 — Pages 용량(1GB) 관리.
    카드 PNG·갤러리는 그대로 둔다(PNG 는 표지 말고는 공개 사이트에 안 올린다 — _config.yml, 12/28~)."""
    cutoff = now_kst().date() - dt.timedelta(days=days)
    for d in INSTAGRAM_DIR.glob("*/ig"):
        m = re.match(r"(\d{4}-\d{2}-\d{2})", d.parent.name)
        if m and dt.date.fromisoformat(m.group(1)) < cutoff and (LOG_DIR / f"{d.parent.name}.json").exists():
            for f in d.glob("*.jpg"):
                f.unlink()
            d.rmdir()
    for f in INSTAGRAM_DIR.glob(f"*/{EXTRA_DIR}/*/{AI_REEL}"):   # 메인 2~5번 AI 영상(instagram/{날짜}/extra/{n}/)도 같은 보관 기간
        folder = f.parents[2]
        m = re.match(r"(\d{4}-\d{2}-\d{2})", folder.name)
        if m and dt.date.fromisoformat(m.group(1)) < cutoff and (LOG_DIR / f"{folder.name}.json").exists():
            f.unlink()
    for f in [*INSTAGRAM_DIR.glob("*/reel.mp4"), *INSTAGRAM_DIR.glob(f"*/{AI_REEL}"),   # AI 영상 릴스도 같은 보관 기간(Codex 리뷰)
              *INSTAGRAM_DIR.glob("*/reel_frames/*.jpg"), *INSTAGRAM_DIR.glob("*/story/*.jpg"),
              *INSTAGRAM_DIR.glob(f"*/{COMIC_DIR}/*.jpg")]:
        folder = f.parent.parent if f.parent.name in ("reel_frames", "story", COMIC_DIR) else f.parent
        m = re.match(r"(\d{4}-\d{2}-\d{2})", folder.name)
        if m and dt.date.fromisoformat(m.group(1)) < cutoff and (LOG_DIR / f"{folder.name}.json").exists():
            f.unlink()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", help="instagram/ 폴더 이름 — YYYY-MM-DD 또는 YYYY-MM-DD-weekly (기본: 오늘 KST)")
    ap.add_argument("--kind", choices=["daily", "weekly"], default="daily")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--only", choices=["carousel", "reel", "news"])
    ap.add_argument("--extra", type=int, choices=range(2, 11), metavar="N",
                    help="메인 N번 이슈의 AI 영상 릴스만 올린다(instagram/{키}/extra/N/, 2026-11-01~ 운영자가 앱에서 만든 영상)")
    ap.add_argument("--ffmpeg", default="ffmpeg")
    ap.add_argument("--event", default="manual", help="schedule | push | workflow_dispatch | manual")
    ap.add_argument("--probe-trial", action="store_true",
                    help="트라이얼 릴스(trial_params)를 API 가 받는지 확인만 — 게시하지 않는 컨테이너 하나를 만들고 끝낸다")
    ap.add_argument("--probe-ratio", action="store_true",
                    help="3:4(1080×1440) 캐러셀을 API 가 받는지 확인만 — 게시하지 않는 컨테이너를 만들고 끝낸다(PROBE_IMAGE_URL 로 그림 주소를 바꿀 수 있다)")
    ap.add_argument("--probe-captions", action="store_true",
                    help="캐러셀 장마다 다른 캡션을 API 가 받는지 확인만 — 게시하지 않는 컨테이너를 만들고 끝낸다(2026-12-03)")
    args = ap.parse_args()
    if args.key and args.key.endswith("-weekly"):
        args.kind = "weekly"   # 수동 실행·저녁 일정 사슬이 key 로 주간 특집을 지정해도 주간 규칙(weekly_reel 등)을 따른다

    cfg_all = load_config()
    cfg = cfg_all.get("instagram") or {}
    if args.event == "push" and not args.key and args.kind == "daily":
        hh, mm = map(int, cfg_all["send_time_kst"].split(":"))
        now = now_kst()
        if (now.hour, now.minute) < (hh, mm):  # 일찍 올라온 호는 예약 실행이 발송 시각에 올린다
            print(f"push 로 올라온 오늘 호: 게시 시각({cfg_all['send_time_kst']}) 전이라 예약 게시에 맡깁니다")
            return
    token = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if not token:
        print("✗ IG_ACCESS_TOKEN Secret 이 없습니다 — automation/README.md '인스타그램 자동 게시' 설정을 먼저 하세요. 건너뜁니다.")
        return
    g = Graph(token, cfg)
    try:
        me = g.call("GET", "me", fields="user_id,username")
    except IGError as e:
        hint = ("graph.instagram.com 에 접속하지 못했습니다(네트워크)" if str(e).startswith("접속 실패")
                else "토큰이 만료됐거나 잘못됐습니다. README 의 순서로 새 토큰을 받아 IG_ACCESS_TOKEN 에 넣으세요")
        sys.exit(f"✗ 토큰 확인 실패: {e}\n  {hint}.")
    uid = me.get("user_id") or me.get("id")
    print(f"인스타 계정 @{me.get('username')} (id {uid})")
    if args.check:
        try:   # 못 읽어도 토큰 확인은 통과
            print(f"계정 종류 {g.call('GET', 'me', fields='account_type').get('account_type')}")
        except IGError as e:
            print(f"계정 종류를 읽지 못했습니다: {e}")
        return
    if args.probe_trial:
        probe_trial(g, uid, cfg_all["site_url"].rstrip("/"))
        return
    if args.probe_captions:
        probe_captions(g, uid, cfg_all["site_url"].rstrip("/"), os.environ.get("PROBE_IMAGE_URL"))
        return
    if args.probe_ratio:
        if not probe_ratio(g, uid, cfg_all["site_url"].rstrip("/"), os.environ.get("PROBE_IMAGE_URL")):
            sys.exit(2)
        return
    if not cfg.get("auto_post", True) and not args.key:
        print("config.instagram.auto_post 가 꺼져 있어 예약 게시를 건너뜁니다")
        return
    token = maintain_token(token)
    g.token = token

    key = args.key or now_kst().date().isoformat() + ("-weekly" if args.kind == "weekly" else "")
    folder = INSTAGRAM_DIR / key
    if not (folder / "caption.txt").exists():
        print(f"{key}: 게시할 카드가 없습니다(발행하지 않은 날) — 건너뜀")
        return
    log = load_log(key)
    site_url = cfg_all["site_url"].rstrip("/")
    failures = []

    if args.extra:   # 메인 2~5번 AI 영상 — 이것만 올리고 끝낸다(한 번만, 예비 호 날은 안 올림)
        content = ROOT / "content" / f"{key}.json"
        if content.exists() and json.loads(content.read_text(encoding="utf-8")).get("rewind"):
            print("예비 호(다시 보기) — 메인 AI 영상은 올리지 않습니다")
            return
        if not (cfg.get("reel", True) and (args.kind == "daily" or cfg.get("weekly_reel", True))):
            print("릴스 게시 설정(config.instagram.reel·weekly_reel)이 꺼져 있어 메인 AI 릴스를 올리지 않습니다")
            return   # 다른 릴스와 같은 설정을 따른다(Codex 리뷰)
        slot = f"reel_ai_x{args.extra}"
        if log.get(slot):
            print(f"메인 {args.extra}번 AI 릴스는 이미 올렸습니다 — 건너뜀")
            return
        try:
            print(f"메인 {args.extra}번 AI 영상 릴스 게시 중…")
            media_id, track = post_extra(g, uid, key, args.extra, cfg, args.dry_run, args.ffmpeg, site_url)
        except IGError as e:
            sys.exit(f"✗ 메인 {args.extra}번 AI 릴스: {e}")
        if media_id:
            log[slot] = {"id": media_id, "at": now_kst().isoformat(timespec="seconds"), "style": "ai",
                         "seconds": track.get("seconds"), "ai_label": track.get("ai_label")}
            save_log(key, log)
            try:
                log[slot]["permalink"] = g.call("GET", media_id, fields="permalink").get("permalink")
                save_log(key, log)
            except IGError:
                pass
            print(f"  ✓ 메인 {args.extra}번 AI 릴스 게시 {log[slot].get('permalink') or media_id}")
        return

    if args.only == "news":   # 뉴스 클립 릴스만 — 이것만 올리고 끝낸다(한 번만)
        if log.get("news_reel"):
            print("뉴스 클립 릴스는 이미 올렸습니다 — 건너뜀")
            return
        up = None if args.dry_run else already_up(g, key, folder, "REELS")
        if up:
            log["news_reel"] = up
            save_log(key, log)
            print(f"뉴스 클립 릴스는 계정에 이미 올라가 있어 기록만 채움 — {up['permalink']}")
            return
        if not args.dry_run and reel_cancelled(key):
            return
        try:
            print("뉴스 클립 릴스 게시 중…")
            media_id = post_news(g, uid, key, folder, args.dry_run, site_url)
        except IGError as e:
            sys.exit(f"✗ 뉴스 클립 릴스: {e}")
        if media_id:
            log["news_reel"] = {"id": media_id, "at": now_kst().isoformat(timespec="seconds")}
            save_log(key, log)
            try:
                log["news_reel"]["permalink"] = g.call("GET", media_id, fields="permalink").get("permalink")
                save_log(key, log)
            except IGError:
                pass
            print(f"  ✓ 뉴스 클립 릴스 게시 {log['news_reel'].get('permalink') or media_id}")
        return

    up = None if args.dry_run or args.only == "reel" or log.get("carousel") else already_up(g, key, folder, "CAROUSEL_ALBUM")
    if up:
        log["carousel"] = up
        log.pop("carousel_held", None)   # 사람이 앱에서 올린 카드
        save_log(key, log)
        print("캐러셀은 계정에 이미 올라가 있어 기록만 채움")
    held = None if args.dry_run else log.get("carousel_held")   # dry-run 은 보류했거나 이미 올린 카드도 다시 물어본다(게시·기록 없음 — 라벨을 켠 날 미리 확인)
    if held and held.get("need") == "source":   # 출처만 적으면 되는 카드는 다시 물어본다(인스타에는 아직 아무것도 보내지 않았다)
        held = None
    if args.only != "reel" and held and not log.get("carousel"):   # 사람이 앱에서 올렸을 수 있어 자동으로는 다시 올리지 않는다
        print(f"캐러셀은 보류 중({str(held.get('at'))[:16]}) — 운영자가 앱에서 올릴 카드라 건너뜀(푸는 법: automation/routines/check.md 2번)\n  {held.get('why')}")
    elif args.only != "reel" and (args.dry_run or not log.get("carousel")):
        try:
            print("캐러셀 게시 중…")
            label = {} if card_ai_label(cfg, key) else None
            media_id = post_carousel(g, uid, key, folder, site_url, args.dry_run, label)
            if media_id:
                log["carousel"] = {"id": media_id, "at": now_kst().isoformat(timespec="seconds"),
                                   **({"ai_label": label.get("ai_label")} if label is not None else {})}
                log.pop("carousel_held", None)   # 출처를 적어 풀린 카드
                save_log(key, log)
                try:
                    link = g.call("GET", media_id, fields="permalink").get("permalink")
                    log["carousel"]["permalink"] = link
                    save_log(key, log)
                    print(f"  ✓ 캐러셀 게시 {link}")
                except IGError:
                    print(f"  ✓ 캐러셀 게시 (id {media_id})")
                comment = (folder / "first_comment.txt")
                if comment.exists() and comment.read_text(encoding="utf-8").strip():
                    try:
                        g.call("POST", f"{media_id}/comments", message=comment.read_text(encoding="utf-8").strip())
                        log["carousel"]["first_comment"] = True
                        save_log(key, log)
                        print("  ✓ 첫 댓글")
                    except IGError as e:
                        print(f"  ⚠ 첫 댓글 실패: {e}")
        except LabelRejected as e:   # 이 카드만 멈추고 사람에게 넘긴다(메일·릴스는 그대로). 잠깐 끊긴 오류는 아래 IGError 라 다음 실행이 다시 올린다
            if not args.dry_run:
                log["carousel_held"] = {"at": now_kst().isoformat(timespec="seconds"), "why": str(e)[:300]}
                save_log(key, log)
            failures.append(f"캐러셀 보류(사람 확인): {e}")
        except SourceUnknown as e:
            if not args.dry_run:
                log["carousel_held"] = {"at": now_kst().isoformat(timespec="seconds"), "need": "source", "why": str(e)[:300]}
                save_log(key, log)
            failures.append(f"캐러셀 멈춤(사진 출처 확인): {e}")
        except IGError as e:
            failures.append(f"캐러셀: {e}")
    elif log.get("carousel"):
        print(f"캐러셀은 이미 게시됨 ({log['carousel'].get('permalink') or log['carousel']['id']})")

    # 아침 스토리(E9) — 캐러셀이 올라간 뒤에만. 실패해도 게시 작업은 실패로 치지 않는다(기록만, 다음 실행이 다시 시도)
    # 11/03~ '스토리는 릴스만'(story_reel_only) 날은 아침 카드 스토리를 건너뛴다 — 예비 호 날은 그대로(그날은 릴스가 없다)
    reel_only = args.kind == "daily" and story_reel_only(cfg, key) and not is_rewind(key, args.kind)
    want_story = args.only != "reel" and args.kind == "daily" and log.get("carousel") and not log.get("story") and not reel_only
    if reel_only and args.only != "reel" and log.get("carousel") and not log.get("story"):
        print("아침 카드 스토리는 AI 영상 스토리 뒤에 릴스 실행이 이어 올린다(E21 — 릴스 → 카드)" if cards_after_ai(cfg, key)
              else "스토리는 그날 AI 릴스 영상만(story_reel_only_from) — 아침 카드 스토리는 건너뜀")

    def note_story():   # 게시 없는 확인(--dry-run)은 스토리 상태도 적지 않는다 — 12/27 카드로 라벨을 미리 물어볼 때 그날 기록이 바뀌지 않게
        if not args.dry_run:
            save_log(key, log)

    def card_story(hook=True):
        try:
            print("스토리 게시 중…")
            label = {} if card_ai_label(cfg, key) else None   # 카드와 같은 기준 — AI 사진이 든 장에는 'AI 정보' 표시
            done = log.get("story_partial") or (stories_up(g, up["at"]) if up else [])   # 카드 기록이 빠졌던 날은 스토리 기록도 같이 빠졌다
            if done:
                print(f"  이미 올라간 {len(done)}장은 건너뜀")

            def keep(ids):   # 올리다 멈춰도 다음 실행이 남은 장부터 올린다
                log["story_partial"] = list(ids)
                save_log(key, log)
            ids = post_story(g, uid, key, folder, site_url, args.dry_run, done=done, hook=hook, label=label, keep=keep)
            if ids:   # id 는 첫 장(도달·조회는 첫 장이 가장 크다 — 성과표 '(스토리 N)')
                log["story"] = {"id": ids[0], "ids": ids, "at": now_kst().isoformat(timespec="seconds"),
                                **({"ai_label": label.get("ai_label")} if label else {})}
                log.pop("story_error", None)
                log.pop("story_manual", None)
                log.pop("story_partial", None)
                save_log(key, log)
                print(f"  ✓ 스토리 {len(ids)}장")
        except IGError as e:
            if getattr(e, "posted", None):
                log["story_partial"] = e.posted
            log["story_error"] = str(e)[:200]
            note_story()
            print(f"  ⚠ 스토리 실패(게시는 계속): {e}")

    if want_story and story_on(cfg, key):
        if str(key)[:10] == now_kst().date().isoformat():
            card_story()
        else:   # 지난 날짜를 다시 돌린 실행 — '오늘의 소식' 화면이 하루 늦게 나가지 않게
            print("지난 호 — 스토리는 그날만 올립니다")

    # 예비 호(다시 보기)는 릴스를 올리지 않는다 — 이미 올린 카드를 다시 엮은 영상은 재게시로 잡혀 추천을 깎을 수 있다.
    # 어느 경로(예약·수동·rewind.yml)로 돌든 여기서 막는다.
    content = ROOT / "content" / f"{key}.json"
    rewind = args.kind == "daily" and content.exists() and bool(json.loads(content.read_text(encoding="utf-8")).get("rewind"))
    if rewind and args.only != "carousel":
        print("예비 호(다시 보기) — 릴스는 올리지 않습니다")
    want_reel = cfg.get("reel", True) and (args.kind == "daily" or cfg.get("weekly_reel", True)) and not rewind
    if args.only != "carousel" and want_reel and not log.get("reel") and reel_wanted(cfg, key, folder):
        try:
            print("릴스 준비 중…")
            media_id, track = post_reel(g, uid, key, folder, cfg, args.dry_run, args.ffmpeg, site_url)
            if media_id:
                log["reel"] = {"id": media_id, "at": now_kst().isoformat(timespec="seconds"), "track": track["title"],
                               "style": track.get("style"), "seconds": track.get("seconds"), "feed": track.get("feed"),
                               "hook": track.get("hook"), **({"ai_label": track["ai_label"]} if "ai_label" in track else {})}
                save_log(key, log)
                try:
                    log["reel"]["permalink"] = g.call("GET", media_id, fields="permalink").get("permalink")
                    save_log(key, log)
                except IGError:
                    pass
                print(f"  ✓ 릴스 게시 {log['reel'].get('permalink') or media_id}")
        except IGError as e:
            failures.append(f"릴스: {e}")
            if cfg.get("reel_delivery") == "email" and not log.get("reel_emailed") and not args.dry_run:
                try:  # 자동 게시가 막히면 영상·캡션을 운영자 메일로 보내 사람이 올릴 수 있게 한다
                    track = email_reel(key, folder, args.ffmpeg)
                    if track:
                        log["reel_emailed"] = {"at": now_kst().isoformat(timespec="seconds"), "track": track["title"]}
                        save_log(key, log)
                        print("  ↪ 릴스 영상·캡션을 SMTP_USER 로 대신 보냄")
                except (IGError, OSError) as e2:
                    failures.append(f"릴스 메일: {e2}")
        finally:
            reel = folder / "reel.mp4"
            if not _tracked(reel):  # 사이트에 올린(커밋된) 영상은 두고, 못 올린 임시 파일만 지운다
                reel.unlink(missing_ok=True)
    elif log.get("reel"):
        print("릴스는 이미 게시됨")
    elif args.only != "carousel" and want_reel:
        print("AI 영상 릴스가 없는 날 — 이미지를 이어 붙인 릴스는 올리지 않습니다(2026-11-12 운영자 결정, config.instagram.image_reel_until)")
    elif (args.only != "carousel" and not rewind and not cfg.get("reel", True) and cfg.get("reel_delivery") == "email"
          and (args.kind == "daily" or cfg.get("weekly_reel", True)) and not log.get("reel_emailed") and not args.dry_run):
        try:
            print("릴스 영상을 운영자 메일로 보내는 중…(자동 게시 대신)")
            track = email_reel(key, folder, args.ffmpeg)
            if track:
                log["reel_emailed"] = {"at": now_kst().isoformat(timespec="seconds"), "track": track["title"]}
                save_log(key, log)
                print("  ✓ 릴스 영상·캡션을 SMTP_USER 로 보냄")
        except (IGError, OSError) as e:
            failures.append(f"릴스 메일: {e}")
        finally:
            (folder / "reel.mp4").unlink(missing_ok=True)

    # AI 영상 릴스(2026-11-01 운영자 '바로 올려줘 … 스토리에도'): 그날 릴스가 이미 다른 영상으로 올라간 호(시험판 10/31)는
    # 한 번 더 올려 log['reel_ai'] 에, 그리고 AI 영상을 스토리 영상으로 한 장(log['story_ai']). 둘 다 한 번만.
    ai = folder / AI_REEL
    if args.only != "carousel" and ai.exists() and want_reel:   # want_reel: 릴스 게시 설정(reel·weekly_reel)·예비 호 규칙을 그대로(Codex 리뷰)
        if log.get("reel") and log["reel"].get("style") != "ai" and not log.get("reel_ai"):
            try:
                print("AI 영상 릴스 게시 중…(그날 릴스는 이미 있음)")
                media_id, track = post_reel(g, uid, key, folder, cfg, args.dry_run, args.ffmpeg, site_url)
                if media_id:
                    log["reel_ai"] = {"id": media_id, "at": now_kst().isoformat(timespec="seconds"), "style": "ai",
                                      "seconds": track.get("seconds"), "ai_label": track.get("ai_label")}
                    save_log(key, log)
                    try:
                        log["reel_ai"]["permalink"] = g.call("GET", media_id, fields="permalink").get("permalink")
                        save_log(key, log)
                    except IGError:
                        pass
                    print(f"  ✓ AI 영상 릴스 게시 {log['reel_ai'].get('permalink') or media_id}")
            except IGError as e:
                failures.append(f"AI 릴스: {e}")
        ai_posted = (log.get("reel") or {}).get("style") == "ai" or log.get("reel_ai")
        if ai_posted and not log.get("story_ai") and not args.dry_run:
            try:
                print("AI 영상 스토리 게시 중…")
                url = f"{site_url}/instagram/{key}/{AI_REEL}"
                wait_public([url], timeout=900, kind="video")
                label = {}
                sid = post_story_video(g, uid, url, args.dry_run, label)
                if sid:
                    log["story_ai"] = {"id": sid, "at": now_kst().isoformat(timespec="seconds"), "ai_label": label.get("ai_label")}
                    log.pop("story_ai_error", None)
                    save_log(key, log)
                    print("  ✓ AI 영상 스토리")
            except IGError as e:   # 스토리는 실패해도 게시 작업을 실패로 치지 않는다(기록만, 다음 실행이 다시 시도)
                log["story_ai_error"] = str(e)[:200]
                save_log(key, log)
                print(f"  ⚠ AI 영상 스토리 실패(게시는 계속): {e}")

    # E21 판정(11/09 되돌림): AI 영상 스토리 바로 뒤에 아침 카드 스토리 — 아침 캐러셀 실행은 '스토리는 릴스만'이라 카드를 건너뛰었으니
    # 여기서 이어 올린다(순서 릴스 → 카드). AI 영상 스토리가 실패한 날은 위 줄이 다음 실행에서 다시 시도한 뒤에 올린다.
    if (reel_only and args.only != "carousel" and log.get("story_ai") and log.get("carousel") and not log.get("story")
            and not args.dry_run and story_on(cfg, key) and cards_after_ai(cfg, key)):
        print("AI 영상 스토리 뒤에 아침 카드 스토리를 이어 올립니다(E21 판정 — 릴스 → 카드, 훅 화면은 빼고 브리핑만)")
        card_story(hook=False)   # AI 영상이 이미 훅 — 카드 릴스 훅 정지 화면(r1_hook)을 또 넣지 않는다(Codex 리뷰)

    # '스토리는 릴스만' 날인데 AI 릴스를 못 만들었으면(영상 파일 없음) 릴스 실행(저녁 사슬 19:30 등)이 아침 카드 스토리를 대신 올린다
    # — 스토리가 하나도 없는 날을 만들지 않는다(E9: 스토리가 팔로워 도달을 약 2배로).
    if (reel_only and args.only != "carousel" and not ai.exists() and log.get("carousel") and not log.get("story")
            and not log.get("story_ai") and not args.dry_run and story_on(cfg, key)):
        print("AI 릴스가 없는 날 — 아침 카드 스토리를 대신 올립니다")
        card_story()

    # 'H 극장' 만화 캐러셀 — 아침 캐러셀 실행(only=carousel)이 아니라 AI 릴스와 함께(수동·저녁 실행) 한 번만
    if (args.only != "carousel" and not rewind and cfg.get("comic", True) and any((folder / COMIC_DIR).glob("*.jpg"))
            and not log.get("comic")):
        try:
            print("H 극장 만화 캐러셀 게시 중…")
            media_id, info = post_comic(g, uid, key, folder, site_url, args.dry_run)
            if media_id:
                log["comic"] = {"id": media_id, "at": now_kst().isoformat(timespec="seconds"), "ai_label": info.get("ai_label")}
                save_log(key, log)
                try:
                    log["comic"]["permalink"] = g.call("GET", media_id, fields="permalink").get("permalink")
                    save_log(key, log)
                except IGError:
                    pass
                print(f"  ✓ 만화 캐러셀 게시 {log['comic'].get('permalink') or media_id}")
        except IGError as e:
            failures.append(f"만화 캐러셀: {e}")

    if not args.dry_run:
        prune(int(cfg.get("keep_jpeg_days", 14)))
    if failures:
        sys.exit("✗ 일부 실패:\n  - " + "\n  - ".join(failures))


if __name__ == "__main__":
    main()
