# EDIT H — AI 작업자 안내 (자비스·Codex 등 GPT 에이전트용)

이 저장소는 **EDIT H** — 바쁜 아침, 꼭 알아야 할 경제·트렌드·마케팅·테크 소식을 고르는 데일리 뉴스레터와 인스타그램 카드뉴스를 만드는 시스템이다
(대표 한 줄 '바쁜 아침을 편집합니다', 2026-11-23 호~ — 운영자 11/22 '꼭 2030이 아니더라도 다 포괄적으로'. 그 전 11/01~11/22 '2030의 아침을 편집합니다').
평소엔 Claude 가 정해진 시각에 일하고, **Claude 사용량이 바닥나 멈추면 자비스(GPT)가 이 문서대로 이어서 한다**(2026-10-25 운영자 결정).
모든 보고·문서·커밋 설명은 **한국어**로 쓴다. 운영자에게는 짧고 쉬운 말로 보고한다.

## 0. 먼저 알 것 — AI 없이도 도는 부분

아래는 GitHub Actions 가 알아서 한다. AI 가 멈춰도 독자에게 메일은 간다.

| 시각(KST) | 무엇 | 워크플로 |
|---|---|---|
| 08:00 | 그날 호 메일 발송(2026-11-14~ — 그 전 10/16~11/13 은 08:30) | `send-newsletter.yml` |
| 08:00 | 인스타 캐러셀 게시 | `post-instagram.yml` |
| 08:05 | ~~그날 호가 없으면 예비 호(지난 이야기 다시 보기)를 대신 발행~~ — **2026-12-20~ 꺼짐**(`config.reserve_issue=false`, 운영자 '그럴때는 그냥 보내지마'). 그날은 아무것도 나가지 않는다 | `rewind.yml` |
| 08:40 등 | 빠진 일 알림 메일 | `alerts.yml` |
| 17:30~21:30 | 주간 특집(금)·저녁 게시(웹툰 — 이미지를 이어 붙인 릴스는 2026-11-13~ 올리지 않는다)·성과 수집 | `evening.yml` |
| 월~목 08:40·12:30·19:30, 금 08:40·12:30·21:00, 토·일·공휴일 10:00·13:30·21:00 | **릴스 하루 두 편까지**(2027-01-02~, 운영자 1/2 — 새 릴스는 1/7 06:00 뒤에 만들고, 세 편으로 돌아갈지는 1/6 밤 숫자로 운영자가 정한다. 그 전에는 하루 세 편, 2026-12-29~, 운영자 12/28) — **옛날 영상은 일주일에 한 편, 나머지는 지금 유행·화제**(운영자 12/29). 예약표 `automation/reels/queue.json` 을 보고 올린다. 만드는 일은 13:05 작업 세션(`automation/routines/reels.md`) | `reels.yml` |
| 토 10:47 | 'WEEKLY EDIT' — 이번 주 소식 5개를 한 장에(인스타 피드 2장·스토리). Claude 루틴(`automation/routines/weekly_recap.md`, 2026-12-06~)이 `weekly_recap.py` 로 만들어 `post-instagram.yml` 로 올린다 | (루틴) |
| 18:30 | ~~저녁 카드 게시~~ — **2026-12-23~ 쉼**(운영자 12/23 '네 가지 모두 진행' — 토큰이 떨어져 발행이 빠지지 않게. 저녁 카드 11개 도달 중간값 11명·저장 0). 스위치 `config.json` `routines.daily_until.evening`, 다시 할 때 `automation/routines/evening_pick.md` | (쉼) |
| 09:17부터 하루 여섯 번(06~08시 빼고) | 업계지·종합지 유통면 RSS 를 '수집 창고'(`automation/trends/pool.json`, 48시간)에 모아 둠 — 아침 제작의 `fetch_trends.py` 가 합친다(2026-12-17~) | `trends-pool.yml` |
| 새 호 푸시 직후 | 네이버·빙에 새 호 페이지 알림(IndexNow) — **쉬는 중**(2026-12-29~, 운영자가 정하면 config `indexnow_on_push`) | `indexnow.yml` |
| 07~00시 20분마다 | 댓글 '에디트'·'구독' → 구독 링크 DM(공식 API 비공개 답장, 권한 없으면 공개 답글로 안내, 2026-11-02~) | `comment-dm.yml` |
| 일요일 12:00 | 경쟁 매체 인스타 지표(공식 API, 운영자 토큰을 넣은 뒤부터, 2026-11-01~) | `competitors-ig.yml` |
| 일요일 12:10 | 경쟁 매체 웹 — 이번 주 다룬 주제 vs 우리(토큰 없이, robots 지킴, 2026-11-01~) | `competitors-web.yml` |

그래서 **가장 중요한 일은 07:05 '제작'** 이다. 이게 빠지면 그날은 메일·인스타가 나가지 않는다(2026-12-20~ 예비 호 없음).

### 0-1. 자동 대체 — ChatGPT Codex 가 GitHub Actions 에서 (`.github/workflows/codex-fallback.yml`, 2026-10-25~)

`OPENAI_API_KEY` 시크릿이 있으면 사람이 부르지 않아도 Codex 가 이어받는다:
- **제작**: Claude 제작 루틴은 시작하자마자 `run-claim/{날짜}-claude` 표시를 남긴다(RUNBOOK 0단계). **07:25 까지 그 표시도 오늘 호도 없으면**
  Codex 가 `run-claim/{날짜}-codex` 를 남기고 `automation/codex_prompts/produce.md` 대로 RUNBOOK 0~4단계를 한다. 워크플로가 허용 경로 밖 변경을
  되돌리고 다시 빌드해 main 에 올린 뒤 발송·인스타·저녁 사슬을 돌리고 알림 메일을 보낸다. 예비 호는 Codex 표시가 있으면 08:45 까지 기다린다.
- **회고**: 2026-12-23~ 매일 회고는 쉬므로 대체하지 않는다(일요일 주간 루틴이 한 번에). 다시 매일 하면 22:00 회고 커밋이 23:30 까지 없을 때 Codex 가 `automation/codex_prompts/retro.md` 대로 쓴다.
- 08:20 점검·일요일 주간 루틴은 자동 대체하지 않는다(발송·게시는 GitHub Actions 가 한다. 주간 회고가 빠지면 월요일 08:40 점검이 메일로 알린다).
- 수동으로 시험: Actions → 'EDIT H Codex fallback' → Run workflow(task, dry_run=true 면 만들고 검사까지만).

### 0-1b. 자동 대체 — Claude API 크레딧이 GitHub Actions 에서 (`.github/workflows/claude-api-produce.yml`, 2026-12-25~)

운영자 12/23 '네 가지 모두 진행'. `ANTHROPIC_API_KEY` 시크릿(또는 저장소 변수 `ANTHROPIC_FEDERATION_RULE_ID`·`ANTHROPIC_ORGANIZATION_ID`)이 있으면 켜진다(Codex 보다 먼저 본다):
- **07:18 까지** `run-claim/{날짜}-claude` 표시도 오늘 호도 없으면 바로, **표시는 있는데 08:05 까지 호가 없으면**(만들다 멈춤) 그때 `run-claim/{날짜}-api` 를 남기고
  `automation/api_prompts/produce.md` 대로 만든다. 09:30 뒤에는 시작하지 않는다. 한 번에 10달러까지·하루 한 번(`config.json` `api_fallback`). 08:00 뒤에 끝나면 끝나는 대로 보낸다.
- 힉스필드가 없어 카드 사진은 **사진 선반**(`assets/photos/shelf.json`, `automation/photo_shelf.py`)에서 고른다. 모델은 원고만 쓰고, 새 서버에서 우리 코드로 다시 빌드해 올린다.
- GitHub 예약이 밀리면 08:40 발행 점검(`alerts.yml`)이 대신 부른다. **제작하는 쪽은 누구든 시작하자마자 `python3 automation/codex_fallback.py claim claude` 를 남겨야 한다** — 없으면 07:18 에 겹쳐 만든다.
- 시험: Actions → 'EDIT H API production' → `fixture`(모델 없이 0원) 또는 `dry_run`(만들고 올리지 않음). 늦게라도 내려면 dry_run 을 끄고 `force`.

### 0-2. Claude 루틴은 매번 새 세션에서 (2026-11-12~)

Claude 가 하는 일은 **매일 07:05 제작 · 08:20 점검 · 13:05 릴스 세 편(12/29~, 내일 것 만들기), 토 10:47 WEEKLY EDIT, 일 21:00 주간(회고·개선 포함)** 이고, 그날 새로 뜬 작업 세션이 한다
(2026-12-23~ 운영자 '네 가지 모두 진행' — 매일 14:10 개선 · 18:30 저녁 카드 · 22:00 회고는 쉰다. 토큰을 제작에 남겨 두려는 것이니 다시 늘리지 않는다. 예외는 12/28 운영자가 직접 정한 릴스 세 편이고, 그날 호가 못 나가면 릴스는 쉰다).
지시 파일은 `automation/routines/`(README 에 구조·공통 규칙), 릴스/웹툰은 `automation/RUNBOOK_REEL.md`. 기억이 없는 세션이 읽고 하므로 **절차는 모두 저장소 문서에 적는다**.

## 1. 이어받을 때 순서

1. `git fetch origin main && git checkout main && git pull --ff-only origin main`
2. 지금 시각(KST)과 아래 2절 표를 보고 **놓친 일 중 아직 의미 있는 것**부터 한다.
   - 07:45 전이면 오늘 제작(2-1). 08:05 가 지났으면 이 자리에서 그날 제작을 새로 시작하지 않는다(2026-12-20~ 예비 호도 없다 — API 크레딧 대체 제작(0-1b)이 09:30 까지 맡고, 그것도 없으면 그날은 쉰다. 운영자가 직접 내 달라고 하면 `automation/routines/late_issue.md`).
   - 그다음 08:20 점검(2-2) → 일요일 21:00 주간(2-5). 14:10 개선·18:30 저녁 카드·22:00 회고는 2026-12-23~ 하지 않는다.
3. 한 일은 `automation/CHANGELOG.md` 맨 위에 `(자비스)` 를 붙여 한 줄씩 남긴다 — Claude 가 돌아오면 여기서 이어받는다.

## 2. 매일 하는 일 (원래 Claude 예약 작업의 내용 그대로)

### 2-1. 07:05 제작 — 가장 중요
- `automation/RUNBOOK.md` 를 **처음부터 읽고 0~6단계를 그대로** 한다. 시작은 `python3 automation/check_today.py`. `publish: false` 면 사유만 보고하고 끝.
- 목표: **07:45 전에 main 에 직접 푸시**(`git push origin HEAD:main`, 거절되면 `git pull --rebase origin main` 후 다시). PR 은 만들지 않는다.
  푸시할 수 없는 환경(PR 만 되는 경우)이면 PR 을 만들고 운영자에게 "08:00 전에 머지해 주세요"라고 알린다.
- 빌드(`automation/build_issue.py`)에는 Node + Playwright Chromium + 글꼴(npm 에서 받음)이 필요하다. **빌드가 안 되는 환경이면 반쯤 만든 호를 올리지 말고**
  그날은 내지 않고(2026-12-20~ 예비 호 없음) 이유를 보고한다.
- 소스(RUNBOOK 1-1~1-3): 안장출근길(`fetch_anjang.py`, 평일 — 07:30 까지만 기다린다. 없으면 먼저 대체 소스로) · 보도자료 원문(`fetch_releases.py`) · 큰 소식(`fetch_headlines.py --save`) · 트렌드·업계지(`fetch_trends.py --save`, 2026-12-01~ 메인 1개 이상 — 운영자 11/30 '맨날 같은 소스로 하지 말고') · 원 기사(`read_article.py`).
  숫자·날짜·고유명사는 **서로 다른 출처 2건** 이상, 통신사 2건으로 채우지 않는다. 확인 못 한 사실은 쓰지 않는다.
  빌드 전에 `python3 automation/check_sources.py`(숫자 2곳 대조, 2026-11-05 호~) — 원 기사 한 곳에만 있는 숫자는 빌드(`build_issue.py`)가 막는다(RUNBOOK 3단계).
- **2026-12-02 호~ 형식 3**(운영자 12/01): 메인 10가지(H PICK + items 9, 한 줄 뉴스 없음) · 10개 모두 출처 2곳 · 할 일(takeaway)은 진짜 있을 때만 · **12/24~ 에디터 H 한마디(insight)는 3개까지, 소제목은 선택(운영자 12/23 'ai스러운 문체, 디자인' — RUNBOOK '사람이 쓴 글', 검사 `edith/voice.py`)** ·
  12/24~ 카드 9장은 흰 바탕 '사진과 글'(`plain_cards.py`), 메일은 '편지' 양식(`plain_mail.py`). 견본 `automation/examples/format3_sample.json`, 설계 `automation/reviews/2026-12-01-redesign/SPEC.md`.
- 마지막에 RUNBOOK 6단계 형식으로 보고.

### 2-2. 08:20 점검
- 오늘 `{날짜}.html` 이 main 에 있나. 없고 08:05 가 지났으면 제작이 왜 멈췄는지 운영자에게 알린다. 예비 호는 2026-12-20~ 꺼져 있다(`config.reserve_issue=false`) — `rewind.yml` 을 돌리지 않는다.
- `automation/sent/{날짜}.json` 이 없으면 `send-newsletter.yml` 을 workflow_dispatch(date={날짜}).
- `automation/ig_posted/{날짜}.json` 에 carousel permalink 가 없으면 `post-instagram.yml` 을 mode=post, key={날짜}, only=carousel.
  **어제** AI 영상 릴스(`instagram/{어제}/reel_ai.mp4`)가 있는데 reel permalink 가 없거나, 웹툰(`instagram/{어제}/comic/`)이 있는데 comic permalink 가 없으면
  mode=post, key={어제}, only=reel. 예비 호 날과 화·수·목·토·일은 릴스가 없는 게 정상이다(11/28~ 월요일만 — 운영자 11/27 '매주 한 개만', 그 전 11/23~11/27 월·수·금만 — 그 전 11/21~11/22 매일, 11/18~11/20 월요일만). 어제가 영상 날(11/28~ 월) 정규 호인데 `reel_ai.mp4` 가 없으면 이유를 찾아 보고에 한 줄
  (2026-11-18~ AI 영상은 주 1회 월요일 — 22:25 알림 메일도 온다). 이미 돌고 있는 실행이 있으면 기다린다(중복 실행 금지).
- `instagram/{날짜}/reel_frames/` 에 r1~r4 JPEG 가 있나, 어제 `evening.yml` 이 성공했나, 어제 성과 스냅숏(`automation/metrics/daily/`)이 21:00 뒤에 모였나.
- 평일이면 `python3 automation/compare_anjang.py` 의 '겹침 N/10' 과 '큰 소식 다룸 N/M' 을 붙여 **모두 정상이면 한 줄**로 보고.
- **점수판**(2026-12-17~): `python3 automation/scoreboard.py update` — 세 줄(놓친 중요 ≤1/일 · 마케터 갈래 ≥7/10 · 발행 누락 0)과 단계(2주 연속 초록이면 안장 비교 월요일만)를 보고 첫머리에.
  RUNBOOK 에 규칙을 직접 더하지 않는다 — `learnings.md` '시스템 개선 요청'에 한 줄(주간 루틴이 빨간 줄일 때만, 하나 더하면 하나 빼서 고친다).

### 2-3. 14:10 개선 · 2-4. 22:00 편집 회고 — 2026-12-23~ 매일 하지 않는다
- 운영자 12/23 '네 가지 모두 진행': 토큰이 떨어져 발행이 빠지는 일을 막으려고 둘을 **일요일 주간 루틴(2-5)** 으로 합쳤다.
  확인은 `python3 automation/routine_on.py improve` · `retro`(코드 3 = 쉼 — 다른 문서를 읽지 말고 끝낸다).
- 점검(08:20)에서 본 아쉬운 점·놓친 것은 `automation/learnings.md` '시스템 개선 요청'에 한 줄만 남긴다. 발행이 막히는 고장만 그날 고친다.

### 2-6. 07:45 AI 릴스 '오늘 아침 5가지' + 5가지 웹툰
- **⛔ AI 영상 릴스는 2026-12-11~ 쉰다(운영자 '릴스 이제 올리지 말자 — 토큰 부족')** — 아래는 다시 할 때를 위한 기록. **실제 영상으로 만드는 뉴스 클립 릴스는 2026-12-18~ 다시**(운영자 12/18 '릴스는 매일 올려줘') — 어사이드가 `automation/RUNBOOK_NEWS_CLIP.md` 대로 만든다. Claude 루틴은 만들지 않는다.
- `automation/RUNBOOK_REEL.md` 를 처음부터 읽고 그대로. **2026-11-28~ AI 영상 릴스는 주 1회 월요일만**(운영자 11/27 '월·금만' → 같은 날 힉스필드 몫을 보고 '매주 한 개만', `config.instagram.ai_video_days_2`), 그 전 **2026-11-23~11-27 은 월·수·금만, 웹툰은 만들지 않는다**(운영자 11/22 — `config.instagram.ai_video_days`·`comic_until`, 웹툰 13편 도달 2~9·저장 0). 그 전 11/21~11/22 은 매일 AI 영상 릴스 + 웹툰(아침 게시) — 운영자 11/21 '조회수 1만 되도록 노력해 줘'(`config.instagram.ai_video_daily_from`). 그 전 11/18~11/20 은 월요일만, 화~일 웹툰만(19:30 저녁 사슬)
  — 2026-11-17 운영자 '릴스는 일주일에 한 번, 월요일 아침으로 4주 — 대신 퀄리티(내용·소스 전체)가 높아져야 한다'(RUNBOOK_REEL (Q)).
  그 전: 11/13~11/17 평일 매일, 11/05~11/12 짝수 날만.
- **영상·그림은 힉스필드 도구로 — 영상 모델은 MAGI-2(`magi_2`, 2026-11-27~ 운영자 '씨댄스 2.5보다 가성비'), (2026-11-21~ 운영자 '드롭샷 말고 힉스필드로 다시' — 11/15~11/20 은 드롭샷), 목소리(Hana·Knox)는 무료 복제(`automation/pilots/ai_reel/clone_voice.py` — CosyVoice 3)로 만든다**
  (2026-11-14 운영자 '드롭샷', 11/16 운영자 '무료 목소리로 하되 원래 목소리랑 똑같이 → Hana·Knox 똑같다' — edge-tts·Supertonic 은 '다 별로'라 쓰지 않는다). 힉스필드 도구가 없는 환경이면 하지 않는다(그날은 릴스·웹툰 없이 08:00 카드·스토리만 나간다).
  드롭샷으로 영상·그림을 대신 만들지 않는다. **힉스필드는 친구와 나눠 써서 한 달 1,500 — 연동된 계정 전체 기준**(운영자 11/22, 11/27 '다른 프로젝트 것도 포함') — 만들기 전 `balance` 를 불러 `python3 automation/higgsfield_budget.py check 50 --balance <잔액>`, 쓴 뒤 `add`(RUNBOOK_REEL '크레딧 계획').
- **이미지를 이어 붙인 릴스(카드 릴스)는 올리지 않는다**(2026-11-12 운영자 결정, `config.instagram.image_reel_until`). 릴스는 AI 영상만.

### 2-5. 일요일 21:00 주간 루틴 — 한 주 회고 + 고치기(3건까지) + 리포트
`automation/routines/weekly.md` 그대로(90분 안, 큰 파일은 적힌 절만 읽는다). 점수판·성과표 → 주간 회고(`learnings.md`, 커밋 제목 `Weekly review {날짜}`) →
고치기 많아야 3건 PR 하나 → 짧은 조사 → 운영자에게 한국어 주간 리포트.
리포트 첫 줄은 **구독자 1만 목표 줄**(성과표 '한눈에' 그대로 — 2026-11-01 운영자 결정, `automation/reviews/2026-11-01-growth-10k.md`)과 한 주 변화, 가장 좁은 칸.

## 3. 꼭 지킬 것

- **비밀값**(토큰·비밀번호)을 출력·커밋하지 않는다. 운영자에게도 채팅으로 붙여 넣지 말라고 안내한다(GitHub Secrets 에만).
- **구독자 이메일 주소**를 저장소·로그·보고에 넣지 않는다. Design M 키트 파일·프롬프트를 옮기지 않는다.
- 발송·게시 경로(send_newsletter·post_instagram·post_threads·워크플로)를 바꾸는 머지는 **06:00~08:30, 18:00~20:00 KST 에 하지 않는다**.
- **06:30~08:00 KST 에는 제작 세션만 일한다**(발송 08:00 — 2026-11-14~. 2026-11-13 사고 — 제작 시간에 큰 세션 둘이 같이 돌아 Claude 5시간 사용량 한도가 07:55 에 바닥났고 예비 호가 나갔다).
  운영 대화(운영자와 이야기하는 긴 세션)와 다른 루틴은 그 시간에 일하지 않는다 — 운영자 요청이 와도 '8시 뒤에 할게요' 한 줄만 답하고 08:00 뒤에 처리한다
  (꼭 필요한 문서 한 줄만 예외). 같은 일을 두 세션이 겹쳐 하지 않는다(보험은 예비 호·Codex 대체에 둔다). 자세히: `automation/routines/README.md` '사용량'.
- 테스트·점검을 끄거나 건너뛰어 초록을 만들지 않는다. 강제 푸시하지 않는다. 하루에 PR 을 여러 개 열지 않는다.
- 비용이 드는 가입·광고, 발송 시각, 공개 호스팅 방식, 구독자 명단 변경은 **하지 말고** `automation/OWNER_TODO.md` 에 제안만.
- 커밋·PR 에 AI 모델 이름을 쓰지 않는다(공동 작성 줄은 `Co-Authored-By: Claude <noreply@anthropic.com>` — 'Claude Opus 5.5'처럼 이름·버전을 붙이지 않는다). 지난 호의 html·카드·content 는 다시 만들지 않는다(기록이다).

## 4. 상태를 어디서 보나

| 파일 | 내용 |
|---|---|
| `automation/RUNBOOK.md` | 제작 절차 — 맨 위 '★ 꼭 지킬 10개'가 먼저(2026-12-18 호~). 지난 형식·끝난 절차는 `RUNBOOK_ARCHIVE.md` |
| `automation/metrics/scoreboard.csv` | 점수판 — 날마다 갈래 수·안장 놓친 중요·후보 20 안 수·발행 누락(`scoreboard.py status`) |
| `automation/routines/` | Claude 루틴 지시 파일(제작·점검·개선·회고·주간)과 '매번 새 세션' 구조 |
| `automation/reels/PLAYBOOK.md` | 릴스 규칙 한 장(터진 영상에서 뽑음)·지금 우리 숫자. 예약표 `queue.json`, 후보 `ideas.md`, 성과 `results.md`, 분석 `automation/reviews/2026-12-28-reels-3x/` |
| `automation/RUNBOOK_REEL.md` | 07:45 AI 릴스·5가지 웹툰 절차 |
| `automation/learnings.md` | 지금 원칙·가설·시스템 개선 요청·회고 기록 |
| `automation/references.md` | 지금 시험 중인 실험(판정일)·조사·다음 실험 후보 |
| `automation/reference_notes.md` | 다른 계정에서 빌릴 점(카드·글·릴스·신뢰)과 운영자가 정할 후보. 규칙이 아니라 재료 |
| `automation/CHANGELOG.md` | 날마다 무엇을 바꿨나(최신이 위) |
| `automation/OWNER_TODO.md` | 운영자만 할 수 있는 일 |
| `automation/owner_feedback.md` | 운영자가 되풀이한 불만(재미·가독성·릴스…)과 휴대폰 화면 점검 점수 — 일요일 주간 루틴이 위에서부터 고친다 |
| `automation/HANDOVER.md` | 운영 대화를 새 대화로 옮길 때 처음 읽는 인수인계(구조·운영자 결정·사용량 규칙·열린 일) |
| `automation/metrics/summary.md` | 최근 14호 성과표·출처 품질 |
| `automation/competitors/ig/summary.md` | 경쟁 매체 인스타 지표(주 1회, 토큰을 넣은 뒤부터) |
| `automation/competitors/web/summary.md` | 경쟁 매체 웹 — 이번 주 다룬 주제·우리와 겹친 글·여러 매체가 다뤘는데 우리는 안 다룬 말(주 1회) |
| `automation/codex_fallback.py` | Codex 자동 대체의 판단(표시·기다림·회고 빠짐·허용 경로) |

## 5. 실행 환경이 갖춰야 할 것

- Python 3.11, Node 20, `npm i -g playwright` + Chromium(`npx playwright install chromium`), git, GitHub CLI(`gh`) 또는 GitHub 웹 화면(workflow_dispatch·PR 머지).
- 인터넷 허용: `*.naver.com`(기사·안장출근길·큰 소식), `www.korea.kr` `www.fsc.go.kr` `www.moel.go.kr` `www.fss.or.kr` `www.mofe.go.kr`(보도자료),
  `*.wikimedia.org`(표지 사진), `registry.npmjs.org`(글꼴), `github.com`.
- 저장소 푸시 권한(main). 없으면 PR 로 올리고 운영자에게 머지를 부탁한다.
