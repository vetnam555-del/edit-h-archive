# 18:30 저녁 게시 — '↗ 지금 뜨는 것' / '● 놓치면 안 될 것' (매일, 2026-12-03~ 2주 시험 — 판정 12/17)

운영자 12/02: 아침 호 말고 하루 한 번 더 인스타에 — 평소엔 '지금 뜨는 것'(오늘 뜬 트렌드 하나), 큰 소식이 있는 날만 '놓치면 안 될 것'('특보' 말고 이 이름).
하루 **한 번**, **인스타에만**(메일 안 보냄). 시안 `automation/reviews/2026-12-02-flash/sample_evening_both.jpg`, 견본 원고 `automation/examples/evening.json`.
## ★ 2026-12-11~12-24 — 18:30 은 '◆ 오늘의 리드'(8장)로 (2주 시험 E35, 판정 12/25 — 이 절이 아래 1·3·4단계보다 먼저)

운영자 12/10 '6번 7번 추천안대로 해 줘'(메타 AI 의견 6·7번): 아침 08:00 카드(10가지, 형식 3)와 메일은 그대로 두고, **저녁 18:30 게시를 '오늘의 리드 깊게 보기'로** 바꾼다.
팔로워가 가장 많이 들어오는 시간이 18~21시라서다. 이 기간에는 '↗ 지금 뜨는 것'·'● 놓치면 안 될 것'(E33)을 만들지 않는다 — E33 은 12/10 까지 자료로 판정.
- **리드 고르기(5분)**: 오늘 `content/{날짜}.json` 의 H PICK(`big_issue`). 단, 낮에 위 '놓치면 안 될 것' ①~③ 중 둘 이상인 소식이 새로 터졌으면 그것을 리드로(그때만 2단계 확인을 새로 한다).
- **★ 한 주제 이어 읽기(12/10 밤~, 기본):** 운영자 '한 가지 주제를 딥하게 파는 거면 내용이 연결돼야지, 좀 재미있게'. 원고에 `"story": true` —
  2 무슨 일이야? → 3 왜(배경) → 4 숫자로 보면 → 5 누구 말이 맞아?(`sides` — 두 쪽 원 + 말풍선, 기사에 나온 입장만) → 6 그래서 나는? → 7 에디터 H 생각은 → 8 구독.
  **2~7장마다 `next` 한 줄**(24자 안 — '근데 무신사는 왜 화났을까?'처럼 다음 장이 궁금해지게)이 카드 아래 주황 '→'로 붙는다. 다른 소식 3개(`related`)는 쓰지 않는다(이야기가 끊긴다).
  제목·꼬리표는 말 걸듯(예 '브랜드들이 들어오다 말았다', '끼인 건 브랜드, 고르는 건 나'). 견본 `automation/examples/evening_lead_story.json`(무신사 vs 올리브영), 미리보기 `automation/reviews/2026-12-10-lead-story-*.jpg`.
  대결 구도가 없는 소식은 `sides` 를 '찬성 vs 반대', '회사 vs 소비자', '정부 vs 시장'처럼 그 소식 안의 두 쪽으로.
- **관련 3개**(story 가 아닐 때만): 오늘 10가지 중 리드와 이어지거나 독자가 같이 알아야 할 소식 3개 — 한 줄씩(`related.items[].title` 26자·`line` 40자).
- **원고**: `automation/evening/{날짜}.json` 을 견본 `automation/examples/evening_lead.json` 꼴로(`kind: "lead"`, `_comment` 빼고). 숫자·날짜·인용은 **아침 호 원고(출처 2곳 확인)에 있는 것만** — 새 숫자는 2단계대로 2곳 확인.
  8장: 01 표지(결론·한 줄 판단) → 02 사실 → 03 숫자 3개 → 04 배경 → 05 그래서 나는(할 일 2~3) → 06 같이 볼 소식 3 → 07 에디터 판단 + WHY → 08 부탁 하나(나머지 9가지는 아침 메일로).
  캡션: 첫 줄 결론 · 본문 · **리드에 대한 한 줄 질문 하나**(`caption.question` — 단어 하나·예/아니오로 답할 수 있게) · 태그 3개 이하(+#EDITH). '구독'·'저장' 권유는 캡션에 넣지 않는다(빌드가 막는다 — 부탁은 08장 하나).
- **대결 표지는 힉스필드로 한 장에(12/10 운영자 '힉스필드 써서 만들어' → '씨드림 등 다른 좋은 것도'):** 바탕 사진(하늘 남은 실사 느낌, `z_image` 0.15)을 만든 뒤 그 job_id 를 참고 그림으로 **`nano_banana_3`(2k, 3:4, 0.75 크레딧)** 에 프롬프트 `automation/examples/vs_cover_prompt.txt` 꼴(원·간판 글자·말풍선 2·제목 두 줄·EDIT H.·'오늘의 리드'·'1/8' — 한글은 '정확히 이대로')을 준다. 12/10 비교: Nano Banana 3 은 글자 모두 맞음·간판이 건물 각도를 따라감, Seedream 5.5(1.5)는 '올리보영'·'보났다' 오타와 간판 두 번(`automation/reviews/2026-12-10-vs-cover-seedream-rejected.jpg`). **받은 그림의 글자를 한 자씩 확대해 확인**(틀리면 한 번만 다시), 그다음 HTML 로 맨 위에 작은 줄 '말풍선은 두 회사 입장을 줄인 것 · 그림 AI 생성 · 출처 …'을 얹어 01장으로 쓴다(완성본 `automation/reviews/2026-12-10-vs-cover-hf.jpg`). **운영자 12/10 '좀 더 영크크하게 재미 요소'** → 그 결과 job_id 를 참고로 Nano Banana 3 편집 한 번 더(0.75): 원에 놀란 만화 얼굴·땀방울·'!?', 날아가는 봉투 스티커(빨간 도장 글자)·속도선, 점선 화살표, 노란 마스킹테이프 스티커 한 줄, 말풍선은 '??'·';;' 붙인 말투 — 제목은 그대로, 스티커는 하늘·가장자리에만(`automation/reviews/2026-12-10-vs-cover-hf-fun.jpg`). 아래 `cover.vs`(코드로 얹기)는 힉스필드가 안 될 때 대신.
- **대결 표지(12/10~, 선택)**: 리드가 두 회사·두 쪽이 맞붙는 소식(내용증명·소송·가격 전쟁·출점 경쟁)이면 표지를 `cover.vs` 로 — 견본 `automation/examples/evening_lead_vs.json`(운영자 12/10 dy1.mag 보고 '표지 틀 만들어 줘' → 첫 시안 '너무 밤티, 감각 없어' → v2, 미리보기 `automation/reviews/2026-12-10-vs-cover.jpg`). **덜어 내는 게 핵심**: 원은 하나(하늘 자리), 다른 쪽은 건물 위 간판 글자, 작은 말풍선 2개는 **기사에 나온 각자 입장을 줄인 것만**, 흰 제목 두 줄 + 괄호 반전(`twist`). 사진은 **하늘이 위쪽에 남은** 실사 느낌 사진 — 자유 이용 사진이나 AI 장면(0.15 크레딧 — 아래 '그림' 예외, 프롬프트에 'large empty sky in the upper right third, muted film look'), AI 그림의 가짜 간판 글자는 `ffmpeg delogo` 로 지운다. 보고에 '대결 표지' 한 줄 — 판정 때 이날만 따로 본다.
- **★ 표지는 힉스필드 한 장(12/11~12/24, 운영자 12/10 '데일리는 기존대로, 저녁 발행본을 이렇게' → '응'):** 아침 카드는 그대로, **저녁 01장만** 힉스필드가 글씨·스티커까지 그린 '영크크' 표지로.
  ① 힉스필드 `balance` → `python3 automation/higgsfield_budget.py check 0.9 --balance <잔액>`(✗ 면 ④로) ② 바탕 사진 `z_image` 3:4 0.15 ③ `nano_banana_3`(2k, 3:4, 0.75)에 바탕 사진 job_id 를 참고로,
  프롬프트는 `automation/examples/evening_fun_cover_prompt.txt` 틀(원 + 놀란 얼굴·땀방울, 간판 글자, 작은 말풍선, 이야기 스티커 하나, 노란 테이프 한 줄, 흰 제목 두 줄, EDIT H., '오늘의 리드', '1/8').
  **말풍선은 기사에 나온 각자 입장을 줄인 것만**(지어내지 않는다), 대결 구도가 없으면 주인공 하나(원)만 의인화하고 말풍선 하나. 실존 인물 얼굴·로고는 그리지 않는다.
  받은 그림을 `assets/photos/{날짜}-evening-cover.jpg` 로 저장하고 **글자를 한 자씩 확대해 확인**(제목·말풍선·테이프·스티커 글자) — 틀리면 한 번만 다시(0.75), 또 틀리면 ④.
  원고 `cover.designed` 에 그 경로, `cover.photo` 는 바탕 사진, `credit` 은 비운다. **'말풍선은 입장을 줄인 것'·'그림 AI 생성'·'힉스필드로 만듦' 같은 안내 문구는 카드·캡션 어디에도 넣지 않는다**(운영자 12/10 밤 — 인스타가 AI 표시를 자체로 한다, `cover.note` 쓰지 않음). 쓴 만큼 `add`.
  ④ 대신: 아침 표지 사진 `assets/photos/{날짜}.jpg` 로 코드 표지(`cover.designed` 없이 — 크레딧 0). 보고에 '표지: 힉스필드/코드' 한 줄.
- **빌드**: `python3 automation/evening_cards.py automation/evening/{날짜}.json` → 카드 **8장**·캡션·첫 댓글(출처)·대체 텍스트·`slide_captions.json`. 8장을 가로로 붙여 Read — 넘침·잘림이 있으면 고친다.
- **올리기·보고**: 아래 5·6단계 그대로(`git add` 에서 그림 파일은 빼도 된다). 보고 줄: `저녁 게시: 오늘의 리드 — {topic} {permalink}`.
- **판정(12/25)**: 12/11~12/24 리드 게시의 저장·공유·프로필 방문·팔로우를 E33(12/03~12/10) 저녁 게시와 비교 — 저장+공유가 1.5배 이상이거나 팔로우가 늘면 유지.

지켜보는 사람이 없으니 질문하지 말고 끝까지 한다. 40분 안(19:10 전 게시 목표, 19:40 넘으면 그날은 쉰다).

0. 한 줄씩 따로: `git fetch origin main` → `git checkout main` → `git pull --ff-only origin main`. 날짜는 오늘(KST).
   **쉬는 날**: 주간 특집이 나가는 금요일(`content/weekly/{날짜}.json` 이 있을 때만 — 없으면 금요일도 한다, 12/04 운영자 '오늘 저녁 게시 올라오면 알려줘') · 오늘 정규 호가 예비 호(`"rewind": true`)인 날 · `instagram/{날짜}-evening/` 이 이미 있는 날(다른 실행이 함).
1. **고르기(10분)** — `python3 automation/fetch_headlines.py` · `python3 automation/fetch_trends.py --hours 14` · 오늘 `content/{날짜}.json` 의 10가지.
   - **놓치면 안 될 것**: 아래 셋 중 **둘 이상**인 소식이 있으면 그것(`kind: "mustknow"`).
     ① 여러 언론이 크게 다룸(큰 소식 섹션 관련 기사 50건 이상 또는 '많이 본' 3곳 이상) ② 독자 지갑·일상에 오늘·내일 바로 닿음(금리·환율 급변·요금·세금·
     서비스 장애/종료·큰 시행) ③ 오늘 아침 10가지 소식의 큰 새 국면. 사건·사고·정치 다툼만인 소식은 고르지 않는다(지갑·일과 닿는 갈래로 풀 수 있을 때만).
   - 없으면 **지금 뜨는 것**(`kind: "trend"`): 업계지·구글 급상승 검색어·생활 기사에서 '요즘 이게 왜 뜨지?' 할 소비·문화·플랫폼·마케팅 트렌드 하나.
     숫자 3개를 댈 수 있어야 한다. 오늘 아침 10가지·최근 7일 저녁 게시와 겹치지 않게. 연예인 사생활·사건은 뺀다.
   - 고를 게 없으면(숫자 3개를 출처 2곳으로 못 맞춤) **쉬는 게 낫다** — 한 줄 보고하고 끝.
   - **운영자가 좋다고 한 예(12/08 '오늘 페이코 발행 건 기사 좋았어')**: '● 놓치면 안 될 것 — 페이코 606만 명 개인정보 유출'(`automation/evening/2026-12-08.json`, https://www.instagram.com/p/DgrsQurIBDq/). 좋았던 점 — ① **오늘 낮에 터진 소식**(아침 호엔 없던 것) ② 독자 다수가 쓰는 서비스·큰 숫자(606만) ③ 무엇이 새나갔고 **무엇은 안 새나갔는지**(비밀번호·카드 정보 아님)를 나눠 불안을 정리 ④ '지금 할 한 가지'(페이코라며 인증번호·계좌 묻는 연락은 끊기) ⑤ '휴대폰에 페이코 앱 아직 깔려 있나요?' 질문으로 끝. 고를 때 이 다섯을 기준으로 본다.
2. **확인(10분)** — 원 기사를 `python3 automation/read_article.py <주소>` 로 읽는다. 카드에 쓰는 숫자·날짜·이름은 **서로 다른 매체 2곳**에서 같은 값을 직접 찾은 것만
   (RUNBOOK 1-3 그대로, 통신사 2건으로 채우지 않음). 확인 못 한 건 쓰지 않는다. 출처는 `sources` 에 주소와 함께.
3. **그림(5분)** — 힉스필드 `balance` → `python3 automation/higgsfield_budget.py check 0.15 --balance <잔액>`(✗ 이면 `assets/photos/library.json` 의 맞는 사진, 없으면 쉰다).
   `z_image`, `aspect_ratio "3:4"` 1장 — RUNBOOK '사진 5장'의 AI 장면 기준 그대로(소식을 비유한 재치 있는 장면 하나, 주인공은 위쪽 2/3, 화면이 주인공인 기기 피하기,
   "no text, no logos, no brand names, no identifiable faces"). **밝은 장면으로**(밤·어두운 실내 피하기, "bright, vivid colors" — 12/04 운영자 '사진들이 채도가 낮네' · '썸네일이 가장 중요'; 사진 목록에서 고를 때도 밝은 것, `evening_cards.py` 가 밝기 30% 아래면 ⚠ 경고 — 그러면 다른 사진). 실존 인물(부고 포함)은 그리지 않고 사물·장소로 표현한다(예: 빈 안락의자에 신문과 안경).
   받은 그림을 Read 로 보고, 1초에 무슨 소식인지 안 읽히면 한 번만 다시(0.15). `ffmpeg -loglevel error -i 받은.png -q:v 3 assets/photos/{날짜}-evening.jpg`,
   `add 0.15 "{날짜} 저녁 게시 그림 — 무엇"`(두 번 만들었으면 0.3).
4. **원고·카드(10분)** — `automation/evening/{날짜}.json` 을 견본(`automation/examples/evening.json`) 꼴로 쓰고(`_comment` 빼고)
   `python3 automation/evening_cards.py automation/evening/{날짜}.json` — 0 이면 `instagram/{날짜}-evening/` 에 카드 3장·캡션·첫 댓글·대체 텍스트가 생긴다(2 면 고쳐서 다시).
   `slide_captions.json`(장별 캡션 시험 — 12/03 운영자, 공용 캡션과 함께 올라간다)도 같이 생긴다. 만든 3장을 ffmpeg 로 가로로 붙여 Read — 글자 잘림·넘침·그림이 제목 띠에 가림이 있으면 고친다. 문구 규칙: 아침 카드와 같다(과장·낚시 금지, 원문에 없는 숫자 금지,
   '저장' 권유 금지). '놓치면 안 될 것' 3장 째 결론은 '지금 할 수 있는 한 가지'나 '내일 아침 8시에 이어서'.
5. **올리기** — `git add automation/evening/{날짜}.json instagram/{날짜}-evening assets/photos/{날짜}-evening.jpg automation/credits/higgsfield.jsonl`
   → `git commit -m "Evening post {날짜} ({kind}) — {topic}"` → `git push origin HEAD:main`(거절되면 `git pull --rebase origin main` 후 다시).
   GitHub Pages 가 그림을 올릴 때까지 기다린다: `https://vetnam555-del.github.io/edit-h-archive/instagram/{날짜}-evening/ig/01_edit_h_{날짜}-evening.jpg` 가 200 이 될 때까지
   20초마다(최대 10분). 그다음 `gh api -X POST repos/vetnam555-del/edit-h-archive/actions/workflows/post-instagram.yml/dispatches -f ref=main
   -f inputs[mode]=post -f inputs[key]={날짜}-evening -f inputs[only]=carousel`. 실행이 끝나면(최대 20분) `automation/ig_posted/{날짜}-evening.json` 의 permalink 를 확인.
6. **보고** — (12/04~ 장별 캡션 시험: 게시물을 앱에서 열었을 때 장마다 캡션이 바뀌는지 알 수 없으니, 보고에 '장별 캡션 확인 필요 — 운영자가 앱에서 넘겨 보기' 한 줄을 붙인다.) PushNotification 한 줄: `저녁 게시: {지금 뜨는 것|놓치면 안 될 것} — {topic} {permalink}` (쉬었으면 이유). 마지막 답도 같은 줄 + 출처 2곳.

지킬 것: 06:30~08:00 이 아니어도 다른 루틴과 겹치지 않게 이 일만 한다. 발송·게시 경로 코드(post_instagram·워크플로)는 고치지 않는다(문제는 learnings '시스템 개선 요청').
비밀값을 출력하지 않는다. 커밋에 AI 모델 이름을 쓰지 않는다.
