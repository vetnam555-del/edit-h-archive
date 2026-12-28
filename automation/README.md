# EDIT H 자동 발행 (클라우드)

노트북이 꺼져 있어도 매일(주말·공휴일 포함) 아침 뉴스레터와 카드뉴스가 발행되도록, 로컬에서 하던 작업을 이 저장소 안으로 옮겼다.
Claude 가 멈추면 GPT 에이전트(자비스·Codex)가 저장소 맨 위 [`AGENTS.md`](../AGENTS.md) 대로 이어서 한다(2026-10-25~).

```
07:05 KST  Claude 클라우드 루틴 시작(2026-11-14~, 평일 안장출근길 글은 07:30 까지만 기다림) ─ automation/RUNBOOK.md 대로
           ├ 안장출근길 확인 → 없으면 주요 매체 검색으로 메인 5가지(H PICK 심층 1 + 4) + 한 줄 뉴스 5개 선정·사실 확인
           ├ content/YYYY-MM-DD.json 작성
           ├ build_issue.py → 뉴스레터 HTML · 카드뉴스 10장 · manifest · index
           └ main 에 푸시 → GitHub Pages 에 게시
08:00 KST  GitHub Actions(send-newsletter.yml) → 구독자에게 메일 발송 + (post-instagram.yml) 인스타 게시
           (주 경로: 루틴이 오늘 호를 푸시하면 push 실행이 08:00 까지 기다렸다 발송 — 새벽 02:10 이후 푸시까지(작업 한도 6시간, 더 이른 푸시는 06:57 예약 실행이 보냄).
            예비: 06:57·08:05 예약 실행(GitHub 예약은 빠지기도 한다). 08:00 이후 푸시는 즉시 발송.
            마지막 보루: 매일 08:20 Claude 확인 루틴이 발송·게시 기록이 없으면 수동 실행하고 알린다)
```

- **금요일 주간 특집 'TOP5'**(2026-10-16부터): 그 주 데일리 카드 이슈 5개를 목록형 9장으로 다시 엮어 `instagram/YYYY-MM-DD-weekly/` 에 올린다(인스타 전용, 새 취재 없음). 설정은 `config.json` 의 `weekly_special`.
- 주말과 `holidays_kr.json` 의 공휴일은 건너뛴다(`config.json` 의 `publish_days` 로 요일 변경 가능).
- 카드뉴스는 `instagram/YYYY-MM-DD/` 에 PNG 10장 + 첫 댓글(`first_comment.txt`) + 캡션(`caption.txt`) + 휴대폰용 갤러리 페이지(PNG 는 표지만 공개 사이트에 올라간다 — `_config.yml`, 2026-12-28~)
  (`https://vetnam555-del.github.io/edit-h-archive/instagram/YYYY-MM-DD/`)로 올라간다.
  인스타그램 업로드는 이 페이지에서 저장·캡션 복사 후 직접 올리면 된다.

## 한 번만 해두면 되는 설정

### 1) 메일 발송용 GitHub Secrets

저장소 → **Settings → Secrets and variables → Actions → New repository secret**

| 이름 | 값 |
|---|---|
| `SMTP_USER` | 보내는 Gmail 주소 |
| `SMTP_PASSWORD` | Gmail **앱 비밀번호** 16자리 (Google 계정 → 보안 → 2단계 인증 → 앱 비밀번호) |
| `SUBSCRIBERS` | 구독자 이메일 목록. 쉼표나 줄바꿈으로 구분 |

선택: `MAIL_FROM`(보내는 주소가 로그인 계정과 다를 때), `SMTP_HOST`/`SMTP_PORT`(Gmail 이 아닐 때).
구독자 주소는 공개 저장소에 두면 안 되므로 **Secret 에만** 둔다. 신규 구독(Formspree 알림)·수신거부가 오면 `SUBSCRIBERS` 를 고쳐주면 된다.

설정 후 **Actions → Send EDIT H newsletter → Run workflow** 에서 `test_to` 에 내 주소를 넣어 테스트 발송해 보자
(테스트 발송은 발송 기록을 남기지 않는다).

### 2) 클라우드 환경 네트워크 (2026-09-24 설정 완료)

Claude 세션 상단 제목 옆 ⌄ → **클라우드 환경 편집** → 네트워크 액세스 **사용자 지정**, 허용된 도메인:

```
commons.wikimedia.org
upload.wikimedia.org
thumb.wikimedia.org      ← 표지 사진 썸네일(위키미디어는 봇에게 원본 대신 표준 크기 썸네일만 허용)
*.naver.com              ← 안장출근길(contents.premium.naver.com)·네이버 뉴스 기사·검색
```

'일반적인 패키지 매니저의 기본 목록도 포함'은 체크해 둔다(글꼴·도구 설치). 환경은 이 작업 세션과 아침 제작 세션이 함께 쓴다.
Claude 의 WebFetch 는 네이버를 열지 못하므로 루틴은 `fetch_anjang.py`(안장출근길)·`read_article.py`(기사 본문·네이버 뉴스 검색)로 읽는다.
안장출근길 글은 로그인 없이 헤드라인·요약·원 기사 링크까지 보인다(2026-09-24 확인). 주제 단서로만 쓰고 출처는 원 기사로 단다.
다른 언론사 도메인은 막혀 있어도 된다 — 같은 기사를 네이버 뉴스판으로 찾아 읽는다.

### 3) 인스타그램 자동 게시 — 카드 캐러셀 + 음악 릴스 (처음 한 번 설정)

매일 08:00 에 카드 캐러셀(캡션·첫 댓글 포함)과, 같은 카드를 세로 영상으로 엮은 **음악 릴스**가 자동으로 올라간다.
Instagram 로그인 API(graph.instagram.com)는 영상 파일 직접 업로드를 받지 않고 공개 video_url 만 받으므로(2026-09-25 확인),
릴스 영상은 `instagram/{날짜}/reel.mp4` 로 main 에 커밋해 GitHub Pages 주소로 넘긴다(2026-09-25 사용자 허락, 일반 커밋·강제 푸시 없음).
영상은 `keep_jpeg_days`(14일) 뒤 사이트에서 정리된다(저장소 이력에는 남아 하루 약 2.5MB 씩 커진다).
자동 게시가 실패하면 영상+캡션을 운영자 메일(SMTP_USER)로 보낸다(`config.instagram.reel_delivery="email"`).
금요일 주간 특집(TOP5)은 18:00. 공식 Instagram API 만 쓴다(비공식 자동화는 계정 정지 위험).
**인스타 음악 라이브러리 곡은 API 로 넣을 수 없어서**, 릴스에는 재배포가 허용된 CC BY 곡(`assets/music/`)을 영상에 직접 넣고
출처(곡·작가·라이선스)는 캡션이 아니라 영상 위쪽에 작게 넣는다(2026-09-25~, Pillow 가 없으면 릴스 댓글로). 표지 사진 출처도 캡션에서 빼고 표지 카드 안에만 둔다. 릴스는 피드 격자에서 캐러셀과 겹치지 않게 릴스 탭에만 올렸다(`config.instagram.reel_share_to_feed`) — **`reel_feed_from` 날짜(E7, 2026-10-13~)부터는 이 값과 상관없이 피드에도 올린다**(`post_instagram.reel_to_feed`).

**① 인스타 계정을 프로페셔널로** — 인스타 앱 → 설정 → 계정 유형 및 도구 → 프로페셔널 계정으로 전환(크리에이터 또는 비즈니스).

**② Meta 개발자 앱 만들기** (PC 권장)
1. https://developers.facebook.com → 로그인 → **내 앱 → 앱 만들기**
2. 사용 사례: **Instagram 관련(메시지·콘텐츠 관리)** 항목, 없으면 **기타 → 비즈니스** → 앱 이름 `EDIT H Publisher` → 만들기
3. 왼쪽 메뉴 **Instagram → Instagram 로그인을 사용한 API 설정**(Facebook 로그인 아님)
4. **액세스 토큰 생성 → 계정 추가** → @edit.h.kr 로 로그인해 권한 허용 → 표시되는 **토큰 복사**(다시 볼 수 없다)
   - 테스터 초대 수락이 필요하다고 나오면: 인스타 앱 → 설정 → 웹사이트 권한 → 앱 및 웹사이트 → 테스터 초대 → 수락
5. 같은 화면(또는 앱 설정)의 **Instagram 앱 시크릿 코드** 복사

**③ GitHub 토큰(토큰 자동 연장용)** — https://github.com/settings/personal-access-tokens/new
- Repository access: **Only select repositories → edit-h-archive**, Permissions → Repository → **Secrets: Read and write** → Generate → 복사

**④ Secrets 3개 넣기** — 저장소 Settings → Secrets and variables → Actions → New repository secret

| 이름 | 값 |
|---|---|
| `IG_ACCESS_TOKEN` | ②-4 인스타 토큰 |
| `IG_APP_SECRET` | ②-5 앱 시크릿 코드 |
| `GH_ADMIN_TOKEN` | ③ GitHub 토큰 |

인스타 토큰은 60일짜리다. 두 값(`IG_APP_SECRET`·`GH_ADMIN_TOKEN`)이 있으면 워크플로가 단기 토큰을 60일 토큰으로 바꾸고,
주 1회 연장해 `IG_ACCESS_TOKEN` 을 스스로 갱신한다. 없으면 60일마다 ②-4 를 다시 해서 넣어야 한다.

**⑤ 확인** — Actions → **Post EDIT H to Instagram → Run workflow**
1. mode `check` → 로그에 `인스타 계정 @edit.h.kr` 이 보이면 토큰 정상
2. mode `dry-run` → 게시 없이 이미지 10장·릴스 영상·컨테이너까지 확인(토큰 교환도 이때 한 번 된다)
3. 끝. 다음 날 08:00 부터 자동 게시. 수동으로 특정 호를 올리려면 key 에 날짜, mode `post`.

**음악** — `assets/music/tracks.json` 의 곡을 날짜마다 돌려 쓴다(출처 `assets/music/CREDITS.md`).
곡 파일은 Actions **Fetch reel music** 가 위키미디어에서 받아 75초 클립으로 넣는다(tracks.json 이 바뀌면 자동 실행).
바꾸고 싶으면 위키미디어 커먼즈의 CC0·CC BY 곡을 tracks.json 에 추가하면 된다. 유료 스톡 음원은 공개 저장소에 둘 수 없어 넣지 않는다.
곡이 하나도 없으면 릴스만 건너뛰고 캐러셀은 올라간다.

## 수동으로 할 일이 생겼을 때

| 상황 | 방법 |
|---|---|
| 특정 호 다시 빌드 | `python3 automation/build_issue.py 2026-09-24` (JSON 수정 후) |
| 오늘 발행 여부 확인 | `python3 automation/check_today.py` |
| 구독자 수·메일 계정 확인 | Actions → Send EDIT H newsletter → Run workflow 에서 `check_only` 체크. 메일은 보내지 않고 로그에 발송 대상 인원과 SMTP 로그인 결과만 나온다(공개 저장소라 주소는 출력하지 않음) |
| 메일 재발송/특정 날짜 발송 | Actions → Send EDIT H newsletter → Run workflow (`date` 입력). 이미 보낸 날은 `automation/sent/날짜.json` 을 지워야 다시 보낸다 |
| 임시공휴일 추가 | `holidays_kr.json` 에 한 줄 추가 |
| 발송 시각 변경 | 함께 바꿀 것(2026-11-13 에 08:30 → 08:00 으로 바꾸며 정리 — selftest '발송 시각 이력'이 일부를 본다): ① `config.json` 의 `send_time_kst`(문구·대기 시각이 따라 바뀜)와 `edith/common.SEND_TIME_HISTORY`(지난 호의 시각) ② 예비 호 기한 `build_rewind.DEADLINE`·`alert.ISSUE_DEADLINE`(발송 5분 뒤), `codex_fallback` 의 START·LATEST·CODEX_WAIT_UNTIL·REWIND_DEADLINE, `build_issue.ANJANG_WAIT_UNTIL` ③ 워크플로 `cron`: send-newsletter·post-instagram(발송 1시간쯤 전 대기 실행 + 5분 뒤 예비), rewind(기한 뒤 예비 넷), codex-fallback(START 전 대기 실행), alerts(발송 40분 뒤 감시 — `--at` 과 cron) ④ Claude 예약 시각: 제작(발송 55분 전)·릴스(15분 전)·점검(20분 뒤) ⑤ 문서: AGENTS·RUNBOOK·RUNBOOK_REEL·routines·OWNER_TODO 의 시각과 머지 금지·조용한 시간대 |

## 파일 구조

```
automation/
  RUNBOOK.md            루틴이 따르는 절차(소스 우선순위·사실 확인 규칙 포함)
  config.json           사이트 URL·발송 시각·발행 요일·1순위 소스
  holidays_kr.json      쉬는 날
  check_today.py        오늘 발행해야 하는지 + 다음 VOL + 최근 주제
  build_issue.py        JSON → 뉴스레터·카드·manifest·index
  render_cards.cjs      카드 HTML → PNG (Playwright, 넘침 감지·자동 축소)
  preview_newsletter.cjs  검수용 뉴스레터 스크린샷
  send_newsletter.py    메일 발송(GitHub Actions 에서 실행)
  wait_until_send.py    예약 실행이 일찍 시작돼도 발송 시각까지 기다림
  sent/                 발송 기록(주소 없이 날짜·건수만)
  alert.py              운영 알림(실패 즉시 + 08:40 발행 감시) — alerts.yml
  request_metrics.py    성과표가 오래됐으면 수집을 요청하고 기다림(22:00 회고 첫 단계)
  edith/                템플릿 모듈(newsletter·cards·site·content·fonts)
content/YYYY-MM-DD.json 호마다의 원본 콘텐츠(출처 URL 포함)
.claude/settings.json   무인 발행 세션이 확인 창 없이 실행할 수 있는 명령 목록
                        (커밋·main 푸시·빌드 스크립트만. 지켜보는 사람이 없어 이 목록이 없으면 푸시 단계에서 멈춘다)
```

## 매일 발전하는 고리 (2026-09-25~)

```
21:30  collect-metrics.yml(저녁 일정 사슬 evening.yml 이 제시간에 실행 — 예약은 예비)  → automation/metrics/summary.md (최근 14호 성과표: 인스타 좋아요·댓글[권한 있으면 도달·저장·공유],
                               팔로워, 메일 답장·구독 신청·수신 거부, 발송 대상 수, 투표 참여, 제목 유형·표지·요일별 평균)
       (예약 실행이 늦으면 22:00 회고가 request_metrics.py 로 request.txt 를 푸시해 바로 돌리고 새 성과표를 기다린다)
22:00  편집 회고(Claude, 발행 세션) → automation/learnings.md: 회고 기록 + '지금 원칙'(근거 3호 이상일 때만 변경) + 가설 + 개선 요청
07:05  제작 루틴 → RUNBOOK 0단계에서 learnings.md·summary.md 를 읽고 주제·제목·표지에 반영
14:10  매일 개선 루틴(Claude, 작업 세션, 2026-10-04~) → RUNBOOK_IMPROVE.md: 어제 실패·'시스템 개선 요청'·판정일이 된 실험 중 1~2건을
          재현 → 수정 → selftest.py → PR(Codex 리뷰 + Actions 'EDIT H selftest') → 머지 → CHANGELOG.md(진화 일지)에 한 줄
일 21:00  주간 루틴(Claude, 작업 세션) → 레퍼런스·트렌드 조사(WebSearch) → references.md(진단·조사·'지금 시험 중'·다음 실험 후보),
          실험 판정, 큰 변경, 주간 리포트
```
- **자동 점검** `python3 automation/selftest.py`(빠르게: `--quick`): 게시 계획·알림 날짜·오늘 할 일·연재·문장 점검·예비 호·성과표·스레드 본문을 확인하고,
  최근 데일리 호 2개를 임시 폴더에서 다시 빌드해 뉴스레터·캡션이 발행본과 같은지 본다. 코드를 바꾸는 PR 마다 GitHub Actions 가 돌린다.
- **진화 일지** `automation/CHANGELOG.md` — 날마다 무엇을 왜 바꿨는지.
- 릴스(2026-10-03~): `build_issue.py` 가 같은 원고로 **세로 전용 프레임 4장**(1080×1920, `instagram/{날짜}/reel_frames/`, `edith/reel_frames.py` —
  질문 훅 → H PICK 숫자 → 결론 → 에디터 H)을 만들고, `make_reel.py` 가 그걸로 약 10초 영상을 만든다(`config.instagram.reel_vertical_timing`).
  프레임이 없거나 넘치면 예전처럼 카드 7장 약 20초(`REEL_PARTS`·`reel_timing`). 게시 기록에 형식(style)·길이(seconds)가 남고,
  성과표 '릴스' 칸에 평균 시청 시간과 길이 대비 비율, '비교'에 릴스 형식·시각대 줄이 붙는다. 예비 호 날엔 캐러셀만 올린다.
- 릴스 저녁 게시(2026-10-08~, `config.instagram.reel_evening_from`·`reel_time_kst`): 아침 08:00 엔 캐러셀만, 릴스는 18:20 예약이 19:30 까지
  기다렸다 올린다(20:35 예비). `automation/ig_plan.py` 가 실행마다 무엇을 올릴지 정하고, 운영 알림은 그날 릴스를 20:40 이후에 확인한다(22:25 점검).
- 카드 순서(2026-10-06~): 두 번째 장에 H PICK(`cards.PICK_FIRST_FROM`). 트라이얼 릴스 확인: Actions → Post EDIT H to Instagram → mode `probe-trial`(게시 안 함).
- 숫자만 모은다(주소·계정 이름 없음). 인스타 도달·저장·공유는 토큰에 `instagram_business_manage_insights` 권한이 있어야 나온다 —
  없으면 좋아요·댓글만으로 비교한다(성과표 첫 줄에 표시).

## RSS·사이트맵·환영 메일 (2026-09-26~)

- `feed.xml`(RSS, 최근 30호)·`sitemap.xml` 은 `build_issue.py` 가 매 호 다시 쓴다(`site.write_feeds`). 아카이브 첫 화면 아래에 RSS 링크.
  검색 노출을 빨리 하려면 Google Search Console 에 사이트를 등록하고 `…/edit-h-archive/sitemap.xml` 을 제출한다(선택).
- 새 구독자 환영 메일(`sync_subscribers.welcome_message`): 첫 메일이 오늘/내일 언제 오는지, 먼저 읽어볼 지난 호 3개
  (성과표 점수가 높은 순 — 점수가 아직 없으면 최근 호), 인스타 링크, 스팸함 방지 부탁. 텍스트 + HTML.

## 예비 호 — 제작 루틴이 멈춘 날 (2026-09-26~)

- `rewind.yml`(새벽 03:13·05:13·06:43 KST 에 시작해 08:05 까지 기다림 + 예비로 08:07·08:37·09:07·09:47): 발행일인데 08:05 까지 오늘 호가 없으면 `build_rewind.py` 가 최근 3주 호에서
  이야기 5개(형식 2 H PICK 1 + 카드가 있던 이야기 4, 태그가 겹치지 않게, 성과표 점수·최신 순, '오늘·내일' 같은 시점 표현이 든 것과 앞선 예비 호에 실린 것은 되도록 뺌)를
  다시 엮어 '놓쳤다면, 다시 볼 만한 5가지'를 만들고, 빌드 → main 푸시 → 발송·인스타 게시 실행 → 운영 알림 메일까지 한다(Claude 없이 GitHub 만으로).
- 새로 취재하지 않으니 틀린 사실이 나갈 위험이 가장 낮다. 출처 옆 날짜가 처음 실린 날이고, 에디터 H 노트가 '다시 보기'임을 밝힌다.
- 시험: Actions → EDIT H reserve issue → Run workflow(`dry_run` 켠 채, 날짜 비우거나 넣기) — 빌드까지만 하고 아무것도 올리지 않는다.
- 새벽에 미리 시작하는 이유: GitHub 예약 실행은 2~3시간씩 늦는다(2026-09-30 첫 실전 — 사용량 한도로 제작 루틴이 멈춘 날, 08:07 예약이 11:03 에 돌아
  메일이 11:05 에 나감). 새벽 실행의 `wait` 작업이 5분마다 main 을 보며 08:05 까지 기다리고(오늘 호가 올라오면 일찍 끝남), 08:05 에 `rewind` 작업이 새로 시작해 판단한다.
  기다리는 동안에는 같은 워크플로의 수동 실행도 줄을 서서 기다린다.

## 추천·구독 경로·다크 모드 (2026-09-26~)

- 뉴스레터 맨 아래 **친구에게 추천하기** 버튼: 받는 사람 칸만 빈 메일을 연다(오늘 호 웹 주소 + 구독 링크 `?ref=share`).
  구독자 개인 링크(수신 거부 등)는 넣지 않는다. 그 아래 **EDIT H 구독하기**는 `?ref=letter`(전달받은 사람·웹에서 본 사람).
- `subscribe.html` 은 `ref`(share·letter·web·ig·direct)를 숨은 칸으로 Formspree 에 함께 보내고, `collect_metrics.py` 가
  신청 알림에서 **숫자로만** 세어 성과표 '한눈에'에 `구독 경로(최근 14일)` 줄을 단다. 아카이브(index.html)의 구독 링크는 `?ref=web`.
  인스타 경유를 세려면 인스타 프로필의 웹사이트 링크를 `…/edit-h-archive/subscribe.html?ref=ig` 로 바꿔 둔다(인스타 앱에서 직접 — API 로는 못 바꾼다).
- 다크 모드: `color-scheme: light only` + 표 `bgcolor` — 애플 메일처럼 이 표시를 따르는 앱은 색을 뒤집지 않는다.
  Gmail 앱(iOS)처럼 무조건 뒤집는 앱도 있어 완전히 막을 수는 없다. 장식용 안경 마크는 `aria-hidden`(화면 낭독기에서 건너뜀).

## 토스·머니그라피에서 옮긴 것 (2026-10-03, `references.md` '토스·머니그라피 심층')

- **문장 점검**(10/06~): 빌드가 토스 라이팅 8원칙 중 기계로 잡을 수 있는 것(기사 요약체·합니다체·강요 문구·긴 문장·풀이 없는 금융 약어)을
  `↘ 문장 점검` 으로 알려 준다(`edith/style.py`, 경고만 — 빌드는 막지 않는다).
- **수요일 연재 「H의 장부」**(10/21~): `check_today.py` 의 `series_due` → 그날 H PICK 이 연재 편(소비 하나를 그 회사 숫자로).
  content 에 `"series": {"name": "H의 장부"}` 만 쓰면 회차·표지 머리말·H PICK 카드·릴스 첫 화면·뉴스레터 칩·캡션 '다음 편 예고'가 자동.
  끄기: `config.series.from` 을 먼 미래로.
- **저녁 릴스 캡션**(10/08~): '나머지 4가지는 아침에 올린 카드에' — 짧은 영상에서 카드·뉴스레터로 이어지게.

## 저녁 일정 사슬 (2026-10-05~, `.github/workflows/evening.yml` · `automation/evening.py`)

GitHub 예약(cron)은 아침(05~09시)엔 0~3시간, 낮·저녁엔 3~6시간 늦게 돈다(10/1~10/5 실측). 그래서 시각이 중요한 저녁 일은
**오늘 호 push(07:20 안팎, 제시간)** 에서 출발한 사슬이 17:30 까지 기다렸다가(작업 하나 6시간 제한이라 대기 작업 둘)
18:00 금요일 주간 특집 · 19:30 저녁 릴스 · 20:45 저녁 점검 · 21:30 성과 수집을 workflow_dispatch 로 바로 실행한다.
기존 예약은 예비로 남고, 이미 한 일은 기록을 보고 건너뛴다. 확인: `python3 automation/evening.py run --date YYYY-MM-DD --dry-run`.

## 구독 선물 (2026-10-05~, 실험 E5)

- `automation/gifts/{slug}.json`(발행한 호의 확인된 사실만, 항목마다 그 호 날짜) → `python3 automation/build_gift.py` → `gift/{slug}.html`.
- `config.gift`(slug·from·until) 기간 안이면 환영 메일 맨 앞(`sync_subscribers.welcome_message`)·인스타 캡션 마지막 안내 줄(`site.instagram_caption`)에 붙고,
  `subscribe.html` 의 선물 상자는 until 이 지나면 스스로 숨는다. 내용을 고치면 build_gift.py 를 다시 돌린다(selftest 가 어긋남을 잡는다).

## 댓글 키워드 → 구독 링크 DM (2026-11-02~, `automation/comment_dm.py` · `.github/workflows/comment-dm.yml`)

낮 동안(07~00시 KST) 20분마다 최근 7일 게시물의 댓글을 읽어, **짧은 댓글에 '에디트'·'구독'이 있으면**
① 공식 API '비공개 답장'(댓글 단 사람에게 DM 한 통)으로 구독 링크(`subscribe.html?ref=ig-dm`)를 보내고 ② 댓글에 'DM 보내드렸어요' 공개 답글을 단다.
- 같은 사람은 30일 안에 DM 한 번(그 뒤 댓글엔 'DM에 링크 있어요' 공개 답글만). 우리 계정 댓글·긴 댓글(대화)·7일 지난 댓글은 건드리지 않는다(비공개 답장은 댓글 7일 안에만 된다).
- **DM 권한이 없거나 막히면** 공개 답글로 '프로필 링크에서 구독'을 안내한다(댓글 권한만으로 된다). 권한 확인: Actions → EDIT H comment DM → mode `probe`.
- 기록 `automation/comment_dm/state.json` — 댓글·사람은 해시 16자리, 날짜별 숫자(키워드 댓글·DM·공개 답글·실패)만. 아이디·이름·댓글 글은 남기지 않는다. 바뀐 때만 커밋.
- 캡션의 '댓글 남기면 DM' 약속은 실제로 DM 이 한 번 나간 뒤(`state.json` 의 `dm.ok: true`) `config.instagram.dm_auto_reply_from` 에 날짜를 넣어 그날 호부터 켠다(지난 호를 다시 빌드해도 캡션 그대로). 자동 답장을 끌 때는 `comment_dm.enabled=false` 와 함께 `dm_auto_reply_until` 에 마지막 약속 날짜를 넣는다(selftest 가 빠뜨림을 막는다).
- 효과: 성과표 '구독 경로'의 **인스타 댓글→DM**(ref `ig-dm`) 신청 수.

## 스레드(Threads) 자동 게시 (준비됨 — 토큰을 넣으면 시작)

- `post-threads.yml`(매일 11:45 시작 → 12:30 게시, 13:40 예비) → `automation/post_threads.py`: 그날 호를 글(500자 안 — 질문 제목 →
  H PICK 숫자·결론 → 나머지 4가지 → 독자 질문) + 카드 앞 5장 캐러셀로 올리고, 구독 링크(`?ref=threads`)는 답글로 단다.
- `THREADS_ACCESS_TOKEN` Secret 이 없으면 아무것도 하지 않는다. 발급 순서: `automation/OWNER_TODO.md`. 장기 토큰(60일)은 일주일마다 자동 연장.
- 기록 `automation/threads_posted/{날짜}.json`. 예비 호는 올리지 않는다. 실패하면 운영 알림.

운영자가 직접 해야 하는 일(계정 상태 확인·지인 테스트·토큰·광고 결정)은 `automation/OWNER_TODO.md` 에 모아 둔다.

## 운영 알림 (2026-09-26~)

문제가 생기면 운영자 메일(SMTP_USER)로 `EDIT H 운영 알림 · …` 메일이 온다(`alerts.yml` → `automation/alert.py`, 추가 설정 없음).
- **곧바로**: 발송·인스타 게시·구독 반영·투표 집계·성과 수집·음원 받기 워크플로가 실패로 끝나면(workflow_run — 예약 실행과 달리 늦지 않는다).
  무슨 작업이 어느 단계에서 실패했는지, 다음에 무슨 일이 일어나는지·할 일을 적는다.
- **발행 감시(08:40·09:40)**: 오늘 호가 안 올라왔거나(제작 루틴이 사용량 한도·오류로 멈춘 날 — 다른 워크플로는 '실패'하지 않아 이걸로만 잡힌다),
  메일 발송·인스타 캐러셀·릴스 기록이 없거나, 웹 페이지가 안 열리거나, 성과 수집이 36시간 넘게 멈췄거나, 인스타 토큰이 14일 넘게 연장되지 않았을 때.
  아직 돌고 있는 발송·게시는 다음 점검으로 미루고, 같은 날 같은 알림은 한 번만 보낸다(`automation/alerts/날짜.json` 에 종류만).
- 시험: Actions → EDIT H alerts → Run workflow → mode `test`(시험 메일 한 통) 또는 `watch`(오늘 흐름 점검).

## 구독 신청·수신 거부 자동 반영 (2026-09-25~)

subscribe.html·unsubscribe.html 은 Formspree 로 보내고, Formspree 가 폼 주인 메일로 알림을 보낸다. `sync-subscribers.yml`(오늘 호를 푸시한 직후 + 다른 작업이 끝날 때마다 + 예비로 매시간·07:10)이
그 알림을 Gmail IMAP 으로 읽어(기존 SMTP 앱 비밀번호, 읽기 전용) Secret `SUBSCRIBERS` 에 더하고 빼며, 새 구독자에게 환영 메일을 보낸다.
- **Formspree 알림이 SMTP_USER 와 같은 Gmail 로 와야** 한다(Formspree 대시보드 → 폼 → Settings → 알림 받는 이메일).
- Formspree 가 '접수했다'고 답했는데 알림이 안 올 때가 있다(2026-12-28 시험, 까닭은 접수처 기록을 봐야 안다). 그래서 신청마다 보낸 시각(`message`)을 적고, 수신 거부는 두 폼에 같이 보낸다.
- 알림이 온 순서가 아니라 신청을 **낸 순서**로 따진다(`sync_subscribers.latest_only`). 화면은 누를 때마다 번호(`press_id`)를 새로 뽑아 싣는다. 번호가 같고, 함께 적힌 시각도 서로 다르지 않고, 낸 때로 볼 수 있는 폭도 겹치는 알림끼리만 한 번의 신청으로 본다(`_same`). 번호가 없는 알림(답장, 번호를 싣기 전에 열어 둔 화면에서 낸 신청 등)은 적힌 시각이 똑같아도 저마다 다른 신청이다. 늦게 온 둘째 알림과 시계가 느린 기기로 한 새 해지가 글자까지 똑같을 수 있어서다.
- 앞뒤는 우리 사이트 서버의 시계로 가린다(`assets/clock.js` 가 신청에 싣는 `pressed_between`, `sync_subscribers._order`). 기기 시계는 틀릴 수 있고, 접수처는 분까지만 적고('Submitted …'), 알림은 늦게 올 수 있어서다. 어느 신청이든 알림을 받은 때에서 2초보다 더 뒤에 냈을 수는 없다. 그보다 좁게는 기록끼리 맞을 때만 잡는다. 잰 때와 접수처가 적은 분이 1분 넘게 어긋나면 둘을 다 품게 넓힌다. 못 잰 신청은 접수처가 적은 분의 14시간 앞부터로 보되, 기기 시계가 그 분과 2분 안으로 맞고 알림도 10분 안에 왔으면 둘 중 이른 쪽의 2분 앞부터로 본다. 답장은 받은 때로만 견준다. 어느 기록이 맞는지 골라 쓰지 않는다. 잘못 고르면 해지한 분을 다시 넣는다.
- 수신 거부를 마친 화면에서 첫 화면이나 구독 페이지로 가면 그 해지의 번호를 넘긴다(`?after=` → 신청의 `after_unsub`). 두 페이지를 오가도 번호는 이어진다. 이렇게 이어 낸 구독은 시각을 못 재도 그 해지보다 뒤로 본다. 그 뒤에 다시 해지하면 해지를 따른다. 이어 냈다는데 적힌 시각은 해지보다 확실히 앞이면 기록이 어긋난 것이라 해지로 둔다.
- 다시 구독한 것인지 가릴 수 없으면 해지를 따르고, 반영 로그에 '앞뒤를 가릴 수 없는 구독 신청 n건은 해지로 둠'이라고 남긴다. 그 뒤에 같은 해지의 둘째 알림이 와서 순서가 확인되면 저절로 명단에 넣고 '해지로 뒀던 구독 신청 n건은 뒤에 온 알림으로 순서가 확인돼 되살림'이라고 남긴다. 알림을 한꺼번에 읽든 나눠 읽든 명단이 같아야 해서다. 환영 메일은 처음 넣을 때만 보낸다. 매일 아침 점검이 지난 하루의 이 줄들을 찾아 운영자에게 알린다. 아직 해지로 남은 것은 받은편지함에서 두 알림을 견줘 보고 다시 받으려던 것 같으면, 구독 신청 알림에 답장해(신청한 분께 간다) 구독 페이지에서 한 번 더 신청해 달라고 한다. 확인 없이 명단에 손으로 넣지 않는다.
- 구독을 마친 화면도 다음 날 아침까지 메일이 없으면 한 번 더 신청하거나 메일로 알려 달라고 안내한다. 한 번 더 신청하면 대개 앞선 해지보다 뒤로 가려진다. 늘 그렇지는 않다. 그 신청도 시각을 못 쟀고, 알림이 10분 넘게 늦거나 기기 시계가 2분 넘게 틀렸으면 해지하고 14시간은 지난 뒤에 낸 것이어야 가려진다.
- 받은편지함에 남은 60일치 알림과 견주니 알림 메일은 지우거나 보관하지 않는다. 해지 알림을 보관한 뒤에 그보다 먼저 낸 구독 알림이 늦게 오면 해지한 분을 다시 넣는다.
- 뉴스레터에 '수신 거부'라고 답장해도 빠진다(`reply_stop`). 다른 말이 섞인 답장은 건드리지 않는다. 성과표도 같은 판정(`asked`)으로 센다 — 답장으로 한 해지는 답장이 아니라 수신 거부다. 메일함을 읽지 못한 날은 0건이 아니라 '수집 실패'로 남는다.
- 바꾸기 전 값은 `SUBSCRIBERS_BACKUP` 에 남는다. 되돌리려면 그 값을 `SUBSCRIBERS` 에 붙여넣는다(Secret 은 되읽을 수 없어 이렇게 둔다).
- 수신 거부가 아닌 기존 항목이 사라지거나 지금 목록이 비어 있으면 쓰지 않는다. 기존 항목은 적힌 그대로('이름 <주소>') 둔다.
- 첫 실행은 지금 시점을 기준점으로만 잡는다. 밀린 신청을 한 번에 반영하려면 Run workflow 에서 `since` 날짜를 넣고 `dry_run` 을 끈다.
- 손으로 넣고 빼도 된다. 자동 반영은 이후 알림만 처리하므로 손으로 고친 값을 덮지 않는다(그 값을 바탕으로 더하고 뺀다).

## 형식 2 — 메인 5가지 + 짧게 읽는 소식 5개(옛 한 줄 뉴스) + H PICK 심층 + 에디터 H 노트 + 주간 투표 (2026-09-26~)

2026-09-25 경쟁 매체 비교(뉴닉·어피티·캐릿·순살브리핑) 뒤 '많이가 아니라 깊게'로 바꿨고, 2026-09-26 사용자 결정(절충안)으로
한 줄 뉴스를 5개로 늘려 하루 10개 주제를 다시 다룬다(메인 5가지는 깊게, 한 줄 뉴스 5개는 짧게). 읽는 시간 약 5분.
- **2026-10-16~ '짧게 읽는 소식'**(옛 한 줄 뉴스, 10/15 운영자 결정): 소식마다 본문 **2~3문장 · 숫자 1개 이상 · 170자 이하**,
  평일 5개(주말·공휴일은 3개~), 원 기사 1건으로 확인. 메일 맨 위(노트 인사 아래)에 **'오늘 챙길 것'** 3줄(`content.todo`, 줄마다 40자 이하)이 붙고,
  목차는 '오늘의 10가지 · 깊게 5 · 짧게 5'로 10개를 모두 보여 준다. 자세한 규칙은 RUNBOOK 6번·JSON 표, 점검은 `style.brief_check`·`todo_check`.
- **뉴스레터**: 에디터 H 노트(안경 마크 · 1인칭 2~3문장 · (10/16~) 오늘 챙길 것 · 오늘의 5가지/10가지 · H의 한 줄) → 01 H PICK 심층(무슨 일이야 → 큰 숫자 →
  숫자로 보면 → 왜 중요해 → 그래서 뭐가 달라져 → 알아두면 좋은 것) → 02~05 → 짧게 읽는 소식 06~10(10/15까지는 '한 줄 뉴스' 1~2문장·100자) → (금) 투표 결과 → Q 또는 (월) 투표.
  짧은 소식은 메일 전용(카드뉴스는 메인 5가지만).
- **카드 10장**: 표지 → 5가지 요약 → H PICK(검정) → 심층 '왜 중요해?' → 이슈 4장 → 에디터 H 노트(금요일엔 투표 결과 막대) → 마무리(월요일엔 A/B).
- **주간 독자 투표**: 월요일(그 주 첫 호)에 A/B 로 묻고 금요일 호에 결과. 메일은 A·B 버튼(보낼 때 `mailto:발신주소?subject=[EDIT H POLL 날짜] A` 로 바뀜 —
  웹 아카이브에선 `poll.html` 안내로 간다)과 A/B 답장, 인스타는 댓글 A/B 를 `tally-poll.yml`(매일 06:20)이 Gmail IMAP(읽기 전용, 기존 SMTP 앱 비밀번호)과
  Instagram API 로 센다. `automation/polls/{날짜}.json` 에 **숫자만** 남긴다. 참여가 `config.poll.min_votes`(5) 미만이면 결과를 싣지 않는다.
- 지난 호(형식 1: 빅이슈 + 9개)는 그대로 재빌드된다(`content.py` 가 최상위 `items` 유무로 가른다). 견본: `automation/examples/format2.json`.

## 디자인 — 최신호(VOL.092) 양식 기준 (형식 1)

**뉴스레터** — VOL.092 양식을 그대로 따른다: 흰 바탕, 먹색(#282F38) 글자, 피치색 칩·형광펜(#FFDCCB/#FFC9AD), 회색 박스.
`@edit.h.kr` 머리 → `#VOL` `요일의` `트렌드` `브리프` 칩 → 두 줄 제목(첫 줄 굵게) → 오늘의 편지(핵심 3개·H의 한 줄 관찰)
→ 번호 배지 빅이슈(큰 숫자 박스·'그래서 뭐가 달라져?'·알아두면 좋은 것) → `#1` `#2` 섹션별 02~10 → 짧게 볼 것 → Q 오늘의 질문
→ 프로필 카드·구독 버튼. VOL.092 대비 바꾼 점은 출처를 원문 링크로 건 것과 '카드뉴스 보기' 링크를 더한 것뿐이다.

**카드뉴스(1080×1350, 10장)** — VOL.092 정식 발행에 쓴 로컬 '매거진 엔진'(`마케팅카드뉴스_260703/templates/magazine/cards.js`,
디자인엠 키트 '매거진 세트' 표지 24 → 본문 9 → 마무리 9 재현)을 옮긴 뒤, 2026-09-24 시안 비교로 개선안(B)을 채택했다.
표지(칩 + 핵심어 대형 형광 마커 + 두 줄 제목) · 오늘의 6가지 요약 · 이슈 6장(말풍선 태그 → 형광 숫자 → 보조 수치 → 번호 → 제목 →
1~2문장 본문 → 인사이트 상자, H PICK 1장은 검정 반전, 이전→이후는 BEFORE/AFTER 상자) · 마무리(프로필 카드).

| 시안 비교(같은 VOL.093 내용, 휴대폰 피드 390px·프로필 그리드 130px 크기로 측정) | A 현재 | **B 채택** | C 블랙 |
|---|---|---|---|
| 그리드 썸네일 표지 최대 글자 | 10.4px | **36px** | 12.5px |
| 카드당 글자 수(평균) | 127자 | **90자** | 90자 |
| 피드 본문 글자 | 10.5px | **11.9px** | 10.8px |
| 뉴스레터와 디자인 통일 | ○ | ○ | ✕ |
| 저장 유도 장치 | 마무리 | **요약 + 마무리** | 마무리 |

2026-09-24 뉴닉(@newneek.official) 게시물 비교 후 보강: 표지 제목을 줄마다 띠 상자로(그리드에서 읽히게), 표지에 다른 이슈
스티커 3개, 인사이트를 대화 말풍선으로('그래서 뭐가 달라져?' — 2026-09-24 독자를 마케터에서 누구나로 넓힘), 캡션을 '질문형 훅 → 오늘의 목록 → 저장·댓글 유도 → 댓글 키워드 DM 안내'로.
표지 실사 사진은 위키미디어 커먼즈의 CC0·퍼블릭 도메인·CC BY 사진만(`automation/fetch_photo.py`, 네트워크 허용 필요) 쓰고,
못 구하면 핵심어 표지로 자동 전환한다. 2026-09-24 실사 원본 크기 점검 후: 사진 위 흰 막(사진의 40%를 가림)을 없애고
뉴닉식 풀블리드(위·아래만 어둡게, 사진 표지에서는 스티커 제외)로 바꿨고, 표지를 채울 때 10% 넘게 확대되는 저해상도 사진은 빌드가 막는다. 비스킷(@biscit.co.kr) 비교 후: 표지 상단 `EDIT H.` 워드마크(모든 표지 같은 자리 — 공유·저장돼도 브랜드가 보이게), 쓸모형 목록 제목 유형, 캡션에 표지 사진 출처와 브랜드 서명 줄.
마트(@mart_eting) 비교 후: 표지 밖 모든 장에 작은 `EDIT H.` 워드마크(한 장만 캡처돼 퍼져도 브랜드가 보이게), 마무리 앞 'H의 한 줄 관찰' 장(마트 '시식후기'식 에디터 결론 — 뉴스레터 관찰 문장 재사용), 캡션 번호 목록(❶~❻)과 '/ 에디터. H' 서명, 올린 직후 달아 고정할 첫 댓글(팔로우·DM 안내, 갤러리 페이지에서 복사). 댓글 키워드는 `config.json` 의 `instagram.dm_keyword`(기본 '에디트') — 2026-11-02 부터 DM 은 `automation/comment_dm.py` 가 보낸다(아래 '댓글 키워드 → 구독 링크 DM').
출처 글자는 흰 배경에서 #767676(대비 4.5:1)로 올렸다(키트 실측색 #939393 은 3.1:1 이라 접근성 기준 미달).
키트 원본 파일·이미지는 쓰지 않는다. 프로필 마크는 VOL.092 발행 뒤 바뀐 최신 버전(버밀리언 원 + 안경).
