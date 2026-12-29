# 매일 13:05 릴스 세 편 — 내일 올릴 아침·점심·저녁 (2026-12-29~)

운영자 2026-12-28: '인스타그램 릴스를 하루에 3개씩 만들어서 올려 줘. … 주제와 소재도 감이 아니라 데이터를 바탕으로 고르고, 왜 골랐는지 근거와 출처를 함께 알려 줘. 소스는 최대한 넓혀서 …
다른 사람의 영상이나 문구를 그대로 쓰지 말고, 같은 주제나 소재가 반복되지 않게 해 줘. 올린 뒤에는 조회수, 저장, 공유를 비교해서 다음 릴스에 반영해 줘.'
운영자 2026-12-29: '릴스 최신 트렌드로도 올려줘 밈이라던지 최근사람들에게 인기있는 트렌드라던지' · **'옛날영상 너무 주구장창올리지말고 옛날영상은 주 1회 올리고 나머지는 좀 최신 트렌드로 올려줘'**
→ 이 말들이 **만들고 올리는 승인**이다. 편마다 다시 묻지 않는다. 지켜보는 사람이 없으니 질문하지 말고 끝까지 한다(**2시간 안**).

**만드는 일만 한다. 올리는 일은 GitHub(`reels.yml`)이 예약표를 보고 제시간에 한다** — 이 세션이 `post-instagram.yml` 을 직접 부르지 않는다.
읽을 것: 이 파일 → `automation/reels/PLAYBOOK.md`(터진 영상에서 뽑은 규칙 한 장) → `automation/RUNBOOK_NEWS_CLIP.md`(운영자 기준·저작권·화면·검수). 셋이 부딪히면 운영자 기준이 먼저다.

## 0. 시작 (5분)
1. 한 줄씩 따로: `git fetch origin main` → `git checkout main` → `git pull --ff-only origin main`.
2. `python3 automation/reels.py plan` — 첫 줄이 **'쉼'이면 그 까닭 한 줄만 알리고 끝낸다**(오늘 뉴스레터가 못 나간 날은 남은 사용량을 뉴스레터에 쓴다).
   내일 칸이 이미 찼으면(운영 대화·어사이드가 만든 편) 빈 칸만 채운다. '놓친 편'이 있으면 `cancel` 하고 내일 빈 칸에 다시 `book` — 새로 만드는 것보다 먼저다.
3. `python3 automation/reels.py wake` — 오늘 남은 편을 올릴 실행이 기다리고 있는지 보고, 없으면 부른다.
4. 도구 준비: `python3 automation/reel_kit.py setup`(받아쓰기 — 새 컴퓨터에서 1분 20초) · `npm ls -g playwright ffmpeg` 이 없으면 AGENTS.md 5절.

## 1. 어제 숫자 읽기 (10분)
1. `gh api -X POST repos/vetnam555-del/edit-h-archive/actions/workflows/collect-metrics.yml/dispatches -f ref=main` → 끝나면 `git pull`.
2. `python3 automation/reels.py results` — 올린 지 하루 된 숫자로 견준 표. **조회(얼마나 퍼졌나) · 끝까지 본 비율(재미) · 저장(쓸모) · 공유(보내고 싶나)** 를 따로 본다.
3. `PLAYBOOK.md` 6절을 고친다 — 다섯 줄까지, 더하지 말고 바꿔 쓴다. 두 편으로 뒤집히는 이야기는 쓰지 않는다(한 형식에 세 편은 쌓인 뒤).

## 2. 소재 세 개 고르기 (25분) — 화제가 먼저, 화면은 그다음
**★ 옛날 영상(찍은 지 5년 넘은 화면)은 일주일에 한 편.** `plan` 끝 줄이 다음에 올릴 수 있는 날을 알려 준다. 나머지는 14일 안의 요즘 이야기에 올라탄 편만 `book` 이 받는다(`PLAYBOOK.md` 0절).
0. `python3 automation/reel_trends.py` — 숏폼에서 따라 하는 것·이번 주 밈·뜨는 검색어. 여기서 우리 독자(직장인·마케터)가 아는 화제 열 개를 고르고, 0절 표로 화면을 찾는다.
1. `python3 automation/reel_radar.py` — 채널마다 평소의 몇 배로 터졌는지. '새로 터졌거나 크게 는 편'에서 **무엇이 궁금하게 했는지**만 빌린다(제목·영상을 옮기지 않는다).
   일요일에는 https://www.hypenow.io/contents 의 새 주간 보고서도 읽는다(인스타 릴스 조회 상위, 갈래별 10편).
2. `automation/reels/ideas.md` 의 후보부터 본다. 쓴 것은 지우고, 오늘 찾은 새 후보를 근거와 함께 채워 **늘 여섯 개 넘게** 둔다.
3. 형식은 `plan` 끝 줄의 제안에서 시작한다. 하루 세 편은 형식이 모두 다르고, 지난 7일의 사람·회사와 겹치지 않아야 한다(어기면 `book` 이 막는다). 하려는 말이 같은 것도 중복이다 — 제목 목록을 눈으로 본다.
   칸에 맞추기: 아침 = 값·생활·지금 이슈(저장), 점심 = 유행·시연·실험(구경), 저녁 = 사람 반응·유명인·신기한 것(공유).
4. **근거를 적는다** — 그 장면이나 같은 꼴의 영상 조회수, 다룬 기사 수, 우리 비슷한 편의 결과. 숫자와 출처 주소가 없으면 만들지 않는다.
5. 원본은 `find_assembly.py`(국회 — 받지 않고 `reel_kit.py skim` 으로 훑기)와 `python3 automation/find_clips.py --new` · `"<영어 낱말>"`(미국 상원·유럽연합·나사). 옛 필름은 이번 주 옛날 영상 차례일 때만. **쓸 수 있는 표시(퍼블릭 도메인·정부 저작물·CC BY)를 눈으로 확인한 것만.** 남의 쇼츠를 받아 다시 올리지 않는다.
   센 장면이 세 개 안 나오면 두 편만 만든다 — 약한 편으로 칸을 채우지 않는다.

## 3. 만들기 (한 편 20분)
1. 받기 `reel_kit.py fetch` → 펼쳐 보기 `sheet` → 받아쓰기 `hear --words`. 대사는 공식 자막·속기나 두 번째 받아쓰기로 맞춘다.
2. `spec.json` 을 쓴다(견본은 최근 `instagram/*-news*/spec.json`). 맨 위에 `topic` 을 꼭 넣는다(`made` = 중심 화면을 찍은 해, `now` = 올라탄 요즘 이야기 — 옛날 영상이면 `now` 는 비워도 된다):
   ```json
   "topic": {"kind": "유행", "open": "장면", "who": ["AI 안경", "김문수"], "story": "한 줄 이야기", "made": 2026,
             "now": {"what": "네덜란드 법원이 메타 AI 안경 판매를 막았다", "date": "2026-12-24", "proof": "https://…"},
             "why": "AI 안경으로 수능을 푼 유튜브 영상 사흘 만에 60만 회", "proof": ["https://…", "https://…"], "send": "누구에게 보낼까"}
   ```
3. `python3 automation/news_clip.py spec.json OUT --check` → 만들기 → `phone_preview.png` 와 장면표를 Read 로 본다. 얼굴·물건이 제목이나 자막에 가리지 않았는지, 말과 자막이 맞는지.
4. 사실(값·연도·회사)은 **서로 다른 두 곳**. 하나면 '○○가 전한 바로는'이라고 쓰거나 뺀다.
5. `instagram/{올릴 날짜}-news{n}/` 에 news_reel.mp4 · reel_cover.jpg · caption.txt · spec.json. 번호는 그날 비어 있는 것. **어사이드 몫 news1 은 쓰지 않는다.**

## 4. 예약 (10분)
0. `python3 automation/reels.py tidy` — 올린 지 하루 지난 영상 파일을 뺀다(인스타에는 그대로 있다). 공개 사이트가 1GB 를 넘으면 메일 사진까지 배포가 막힐 수 있다.
   다시 올려야 하면 `git log --diff-filter=D --format=%h -1 -- instagram/<키>/news_reel.mp4` 로 뺀 커밋을 찾아 `git checkout <그 커밋>~1 -- instagram/<키>/news_reel.mp4`.
   `plan` 끝 줄의 사이트 크기가 1,000MB 를 넘으면 보고 첫머리에 적는다(카드 그림 원본은 12/28 부터 사이트에 안 올린다 — `_config.yml`).
1. 커밋·푸시한 뒤 편마다 `python3 automation/reels.py book {키} --date {날짜} --slot 아침|점심|저녁`. 검수·중복·간격·근거를 다시 보고, 통과해야 예약표에 들어간다. 막히면 까닭을 고친다(검사를 끄지 않는다).
2. `git add automation/reels instagram/{키들}` → 커밋 `Book reels {날짜}` → `git push origin HEAD:main`(거절되면 `git pull --rebase origin main` 뒤 다시).
3. 푸시한 실행 `EDIT H reels chain` 이 떠서 기다리는지 한 번만 확인하고 끝낸다.

## 5. 보고
올라간 링크는 편마다 GitHub 이 운영자 메일로 바로 보낸다(운영자 12/29 '링크 메일 계속 받기' — `reels.link_mail_until` 이 빈 값이면 계속). 여기서는 PushNotification 한 줄(200자): `릴스: 어제 {제목} {조회}회가 1위 · 내일 08:40 {제목} / 12:30 {제목} / 19:30 {제목}`. 마지막 답에는 어제 세 편의 링크·조회·저장·공유, 내일 세 편의 제목·고른 근거·출처, 배운 것 한 줄을 쉬운 한국어로.

## 지킬 것
- 06:30~08:00 KST 에는 일하지 않는다. 한밤(0~6시)에는 올리지 않는다.
- 사용량이 모자라면 편수를 줄인다(세 편 → 두 편 → 한 편). 뉴스레터 제작이 항상 먼저다.
- 비밀값을 출력하지 않는다. 광고주·협업 자료를 저장소에 넣지 않는다. 커밋에 AI 모델 이름을 쓰지 않는다. 게시 경로 코드(reels.py chain·reels.yml·post_instagram.py)는 이 세션에서 고치지 않는다 — 문제는 `learnings.md` '시스템 개선 요청'에 한 줄.
- 운영자가 특정 편을 '올리지 마'라고 하면 `reels.py cancel <키>` 하고 **바로 커밋·푸시**(그래야 이미 뜬 게시 실행도 공개 직전에 멈춘다), 전체를 쉬자고 하면 `config.json` `reels.until` 에 그날 날짜를 적는다.
