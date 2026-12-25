# 승인받은 릴스를 정해진 시각에 올리기 (2026-12-24~)

운영자가 대화에서 **승인한 릴스만**, 아래 표에 '예약'으로 적힌 것만 올린다. 운영 대화에는 예약을 걸 수 없어(운영자 컴퓨터에 묶인 대화)
배차 세션이 만든 작업 세션이 대신 올린다. 15분 안에 끝낸다. 새로 만들거나 고치지 않는다.

| 키 | 언제 | 운영자 승인 | 승인받은 영상(sha256 앞 16자리) | 상태 |
|---|---|---|---|---|
| 2026-12-25-news2 | 2026-12-25 12:30쯤 | 12/24 '내일 낮에 릴스 올리기' | 6791c8627618be23 | 게시 12:25 https://www.instagram.com/reel/DhWzjCgBKMQ/ |
| 2026-12-30-news2 | 2026-12-30 12:30쯤 | 12/26 '릴스 30일에 올리기' | a484798179151e9c | 예약 |

**올리기 전에 한 번 볼 것**(만든 지 며칠 지난 편만)
- `2026-12-30-news2`(틱톡 과징금, 12/26 에 만듦) — ① '틱톡 과징금' 최근 기사 제목을 본다. 과징금이 취소·정지됐거나 틱톡이 항소를 접어 끝 화면('틱톡은 항소하겠대요')이
  틀리게 됐으면 올리지 않고 알린다. 항소를 실제로 냈다는 소식이면 그대로 올린다. ② 12/27~12/30 에 같은 이야기(SNS 중독·무한 스크롤) 릴스가 이미 올라갔으면 올리지 않고 알린다
  (운영자 '중복이어서 재미없다'. `python3 automation/news_clip.py instagram/2026-12-30-news2/spec.json instagram/2026-12-30-news2 --check` 가 지난 7일 제목과 올렸는지를 보여 준다).

1. 오늘 날짜의 줄을 고른다. 상태가 '예약'이 아니거나(취소·게시) 날짜가 다르면 올리지 않고 끝낸다.
2. `automation/ig_posted/{키}.json` 이 있으면 이미 올라간 것이다 — 링크만 알리고 끝낸다.
3. 오늘 `automation/ig_posted/{오늘}*.json` 의 `at` 이 30분 안이면, 그때부터 30분이 지날 때까지 기다린다(30분 안에 두 번이면 인스타가 막는다).
4. **검수 먼저**(운영자 12/10 '정상적으로 작동하는지 이상 없는지 검수하고 올려 줘') — 공개 파일
   `https://vetnam555-del.github.io/edit-h-archive/instagram/{키}/news_reel.mp4` 를 받아 sha256 이 표와 같은지, `python3 automation/check_reel.py <받은 파일>` 이
   '✓ 검수 통과'인지 본다. 하나라도 아니면 올리지 않고 이유를 알린다.
5. 올리기는 **한 번만**: `gh api -X POST repos/vetnam555-del/edit-h-archive/actions/workflows/post-instagram.yml/dispatches -f ref=main -f 'inputs[mode]=post' -f 'inputs[key]={키}' -f 'inputs[only]=news'`
   (gh 가 없으면 GitHub 도구의 workflow 실행). 이미 도는 실행이 있으면 새로 돌리지 않는다.
6. 실행이 끝나면 `git pull` 로 `ig_posted/{키}.json` 의 permalink 를 읽는다. 실패면 로그의 이유를 적고 **다시 돌리지 않는다**(두 번 올라갈 수 있다).
7. 표의 상태를 `게시 {시각} {링크}` 로 바꿔 main 에 올린다(커밋 제목 `Posted approved reel {키}`).
8. 알리기 — PushNotification 한 줄('릴스 올라갔어요 {링크}'), 그리고 SendMessage 로 운영 대화 `뉴스레터 및 카드뉴스 자동화`(session_01ERT3EipEoswRZZJYwfnxsr)에
   올라간 시각과 링크를 한 번 보낸다. 못 보냈으면 마지막 답에 적는다. 올리지 못했으면 그 이유를 같은 방법으로 알린다.
