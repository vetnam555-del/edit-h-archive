# 토요일 10:47 'WEEKLY EDIT' — 이번 주 소식 5개를 한 장에 (2026-12-06~)

운영자 12/06: 머니그라피 'WEEKLY RECAP' 같은 주간 정리를 우리도 — 시안을 보고 '주간은 그냥 이대로 해 줘'(시안 `automation/reviews/2026-12-06-weekly-edit/`).
인스타 피드 2장(WEEKLY EDIT · 구독 안내) + 스토리 1장. **새 취재 없이** 그 주(월~금) 호에서 고른다. 지켜보는 사람이 없으니 질문하지 말고 끝까지 한다(30분 안).

**2026-12-23~ 다시 토요일 10:47 에 올린다** — 저녁 카드 시험을 멈추면서(운영자 12/23 '네 가지 모두 진행') 위클리 요일 시험(12/18 금 · 12/27 일 · 1/3 일 · 1/8 금 18:30)도 끝냈다. 다음은 12/26(토).

**2026-12-26~ 새 모양** — 매일 카드와 같은 흰 바탕 '사진과 글'(운영자 12/23 'ai스러운 … 디자인' → '위클리와 메일 고치기'). 검정 바탕·주황 번호·영어 꼬리표(cat)·'이미지 = AI 생성' 을 뺐다.
도구가 알아서 그린다. 원고에 cat 을 쓰지 않는다.
**`rows` 의 첫 소식이 표지다** — 사진이 크게, 제목이 큰 글씨로 들어간다(운영자 12/23 '삭막해 보여'). 사람이 나오고 표정이 있는 사진의 소식을 맨 앞에 둔다. 제목을 두 줄로 나누려면 `hero`(예 "올리브영 가방 들고\n무신사에 줄 섰다").


0. 한 줄씩 따로: `git fetch origin main` → `git checkout main` → `git pull --ff-only origin main`. 날짜는 오늘(토, KST).
   **쉬는 날**: `instagram/{날짜}-recap/` 이 이미 있는 날(다른 실행이 함) · 그 주 정규 호가 3개 미만인 주.
1. **고르기(10분)** — 이번 주 월~금 `content/{날짜}.json` 의 H PICK·items 와 `automation/metrics/summary.md`(도달·저장 많았던 호)를 본다.
   5개 기준: ① 그 주 가장 큰 소식(여러 매체·지갑에 닿음) 2~3개 ② 서로 다른 갈래(증시·사람·AI·돈·소비…) — 같은 갈래 2개까지
   ③ 사건·사고·정치 다툼만인 소식은 빼고 ④ 월요일에 '그래서 이렇게 됐다'가 나온 소식은 최신 쪽 숫자로.
2. **원고(10분)** — `automation/recap/{날짜}.json` 을 견본(`automation/examples/recap.json`, `_comment` 빼고) 꼴로.
   - `issue` = 그 소식이 실린 호 날짜. 제목(20자)·한 줄 설명(24자)은 그 호의 제목·본문에서 — **원문에 없는 숫자·사실 금지**(그 호에서 확인된 것만).
   - `photo` = 그 호의 그림(`assets/photos/{issue}.jpg` 는 H PICK, `{issue}-0N.jpg` 는 N번 소식 — 카드를 Read 로 보고 맞는 그림). 실존 인물 얼굴 사진은 쓰지 않는다.
     그림 중심이 어긋나면 `pos`(CSS background-position, 예 "20% 80%").
   - 사진은 제목만 보고도 떠오르는 것으로 — 제목의 사물과 일어난 일이 사진에 있어야 한다(운영자 12/23 '내용과 이미지 매칭이 자연스러운가?'). 안 맞으면 그 소식의 제목을 고치거나 다른 소식으로 바꾼다.
   - `month`(숫자, 예 12)·`week`(그 달 몇째 주 — 그 주 월요일이 속한 달 기준)·`range`(예 12.01–12.05).
   - 캡션 `hook` 한 줄 + `body` 2~3문장(이번 주에 있었던 일을 사실대로. '~한 주였어요' 같은 정리 말고) + `tags` 4개(실제 검색되는 말).
   - 말투는 매일 카드와 같다(RUNBOOK '사람이 쓴 글') — 긴 줄표, 'A가 아니라 B', 틀에 박힌 말은 도구가 막는다(코드 2).
3. **만들기·보기(5분)** — `python3 automation/weekly_recap.py automation/recap/{날짜}.json` (0 이면 `instagram/{날짜}-recap/` 생김, 2 면 고쳐서 다시).
   만든 3장을 ffmpeg 로 붙여 Read — 글자 잘림·그림 어긋남·같은 그림 두 번이 있으면 고친다.
4. **올리기** — `git add automation/recap/{날짜}.json instagram/{날짜}-recap` → `git commit -m "Weekly recap {날짜}"` → `git push origin HEAD:main`
   (거절되면 `git pull --rebase origin main` 후 다시). Pages 에 `https://vetnam555-del.github.io/edit-h-archive/instagram/{날짜}-recap/ig/01_edit_h_{날짜}-recap.jpg`
   가 200 이 될 때까지 20초마다(최대 10분). 그다음 `gh api -X POST repos/vetnam555-del/edit-h-archive/actions/workflows/post-instagram.yml/dispatches
   -f ref=main -f inputs[mode]=post -f inputs[key]={날짜}-recap -f inputs[only]=carousel`. 끝나면 `automation/ig_posted/{날짜}-recap.json` 의 permalink 확인.
5. **보고** — PushNotification 한 줄: `WEEKLY EDIT: {5개 제목 앞 두 개} … {permalink}` (쉬었으면 이유). 마지막 답도 같은 줄.

지킬 것: 키에 'weekly' 를 넣지 않는다(`{날짜}-recap` — 'weekly' 가 들어가면 AI 라벨 규칙이 빠진다). 발송·게시 경로 코드는 고치지 않는다(문제는 learnings '시스템 개선 요청').
머니그라피 등 다른 계정의 문구·그림을 옮기지 않는다. 비밀값을 출력하지 않는다. 커밋에 AI 모델 이름을 쓰지 않는다.
