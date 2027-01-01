# 일요일 21:00 주간 루틴 — 한 주 회고 + 고치기 + 리포트 (2026-12-23~ 매일 하던 회고·개선을 여기서 한 번에)

운영자 12/23 '네 가지 모두 진행': 토큰이 떨어져 발행이 빠지는 일을 막으려고 매일 22:00 회고와 14:10 개선을 멈추고 주 1회로 합쳤다
(그 전 요청 — 10/01 '원인을 파악하고 레퍼런스를 조사해 개선', 10/03 '매일매일 진화·개선' — 은 이 루틴이 이어받는다).
지켜보는 사람이 없으니 질문하지 말고 끝까지 한다. **90분 안, 고치는 건 3건까지.** 남은 것은 다음 주로 넘긴다.

**읽는 양이 곧 비용이다** — 아래 명령에 적힌 부분만 본다. `CHANGELOG.md`·`learnings.md`·`references.md`·`RUNBOOK.md` 를 통째로 읽지 않는다(네 파일이 65만 바이트).

## 1. 모으기 (20분)

한 줄씩 따로: `git fetch origin main` → `git checkout main` → `git pull --ff-only origin main`

1. 성과표 새로 받기: `python3 automation/request_metrics.py`(Bash timeout 600000 — 코드 2 면 있는 성과표로 진행하고 회고에 '성과표 지연').
2. 점수판: `python3 automation/scoreboard.py update` → `python3 automation/scoreboard.py status`(빠진 날은 스스로 채운다). 세 줄을 리포트 첫머리에 그대로.
3. 숫자: `sed -n 1,70p automation/metrics/summary.md`
   릴스(12/29~ 하루 세 편): `python3 automation/reels.py results` — 형식·칸마다 세 편 넘게 쌓인 줄만 믿는다. 밀리는 칸은 `config.json` `reels.slots` 를, 안 되는 형식은 `reels/PLAYBOOK.md` 를 고친다. 표 끝 '조회수와 같이 움직인 것'이 바뀌었으면 `PLAYBOOK.md` 맨 위 절의 목표 숫자(3초에 넘김 35%·남은 사람 60%)도 고친다 — 스무 편이 넘을 때까지는 짐작이라고 적어 둔다.
   하루 뒤 조회 중간값이 두 주 이어 줄면 운영자에게 편수를 제안한다(운영자가 정한 편수라 스스로 바꾸지 않는다. **1/2~ 하루 두 편까지**, 세 편으로 돌아갈지는 1/6 밤 숫자를 보고 운영자가 정한다).
4. 이번 주 바뀐 것: `git log --since='7 days ago' --format='%ad %s' --date=short | grep -viE 'subscriber|tally|metrics|record|pool'`
5. 실패: `ls automation/alerts | tail -7` 의 이번 주 파일 · `gh api "repos/vetnam555-del/edit-h-archive/actions/runs?status=failure&per_page=15" --jq '.workflow_runs[]|"\(.created_at) \(.name)"'`
6. 고칠 거리: `awk '/^## 시스템 개선 요청/,/^## 회고 기록/' automation/learnings.md | cut -c1-300` · `grep -n '열림' automation/owner_feedback.md | cut -c1-300`
7. 시험 중인 실험: `awk '/^## 지금 시험 중/,/^\*\*조사 요약/' automation/references.md | cut -c1-500 | head -40`(판정일이 지난 줄만 자세히 연다)
   판정이 끝나 자리가 난 실험이 있으면 `awk '/^## 5\./,/^## 6\./' automation/reference_notes.md` 의 후보에서 하나를 골라 리포트 '운영자 결정이 필요한 것'에 올린다(정해지기 전엔 시작하지 않는다).
8. 경쟁사: `sed -n 1,45p automation/competitors/web/summary.md | cut -c1-260`
9. 화면: 이번 주 호 하나를 골라 카드 9장을 3×3 한 장으로 붙여 Read(글자 넘침·엉뚱한 사진·같은 숫자 되풀이).

## 2. 주간 회고 (15분) — `automation/learnings.md`

- '회고 기록' 맨 위에 `### {월요일}~{일요일} 주간` + **잘된 것 / 약했던 것 / 다음 주 시도할 것** 세 줄. 숫자는 성과표·점수판에서 옮긴다(추측은 '가설').
- 약했던 것에는 이번 주 `안장 놓침` 줄을 고르기·순위·수집으로 세어 한 번에 적는다.
- '지금 원칙'은 같은 방향 근거가 3호 이상일 때만 바꾼다(최대 10개). 처리한 개선 요청은 지운다. 독자 개인 정보는 적지 않는다.
- `git add automation/learnings.md automation/metrics/scoreboard.csv` → `git commit -m "Weekly review {일요일 날짜}"` → `git push origin HEAD:main`
  (거절되면 `git pull --rebase origin main` 후 다시). **커밋 제목이 이 꼴이어야 월요일 아침 점검이 '주간 회고 빠짐' 알림을 보내지 않는다.**

## 3. 고치기 (40분) — 많아야 3건, PR 하나

우선순위: ① 이번 주 발행·발송·게시가 빠진 원인 ② 점수판 ✗ 줄을 움직일 변경(놓침은 순위 → `rank_candidates.py` 점수, 수집 → `fetch_trends.FEEDS`·검색어)
③ 운영자 피드백 장부의 `열림` ④ 구독자 길에서 가장 좁은 칸 ⑤ 개선 요청 가운데 되풀이된 것 ⑥ 판정일이 된 실험의 유지·되돌림.
- **빌드가 막거나 도구가 대신 하는 변경만.** RUNBOOK '★ 꼭 지킬 10개'는 10개로 둔다 — 점수판에 ✗ 가 있을 때만, 하나 넣으면 하나 빼거나 합친다.
  이번 주 쓰지 않게 된 절(끝난 실험·멈춘 기능)은 `RUNBOOK_ARCHIVE.md` 로 옮겨 RUNBOOK 을 줄인다.
- 하는 법은 `automation/RUNBOOK_IMPROVE.md` 2~5단계(재현 → 수정 → `python3 automation/selftest.py` → PR(`routine/weekly`) → Actions 초록 → 머지).
  발송·게시 경로 머지는 06:00~08:30·18:00~20:00 KST 를 피한다. CHANGELOG 에 한 줄(바꾼 것 — 왜 — 어떻게 확인).
- 비용·개인정보·발송 시각·공개 호스팅 변경은 하지 말고 `OWNER_TODO.md` 에 제안만.

## 4. 조사 (10분 — 매달 첫 일요일만 20분)

WebSearch 로 이번 주 우리 주제와 비슷한 반응 큰 게시물·알고리즘 변화 한두 가지만. `references.md` '조사 요약'에 출처 링크·날짜와 한 줄씩. 광고·유료 도구 가입은 하지 않는다.

## 5. 리포트 (마지막 답 + PushNotification 한 줄 '주간 리포트가 준비됐어요')

첫 줄은 **구독자 1만 목표 줄**(성과표 '한눈에' 그대로) → 점수판 세 줄 → 한 주 변화와 가장 좁은 칸 → 이번 주 발행·발송·게시 결과 →
숫자가 오르내린 원인 → 경쟁사 대비 3줄 → 고친 것 → 다음 주 시도할 것 → 운영자 결정이 필요한 것. 휴대폰에서 읽히게 짧은 한국어로.
