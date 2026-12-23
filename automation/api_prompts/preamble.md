# EDIT H 루틴 — Claude API 크레딧으로 GitHub Actions 에서 실행 (2026-12-19~)

이 실행은 클로드 클라우드 세션이 아니라 GitHub Actions 러너에서 돈다. 할 일은 아래에 이어 붙인 루틴 지시 파일 그대로다.
품질 규칙(RUNBOOK·SCORECARD·learnings '지금 원칙')은 클라우드 세션과 똑같이 지킨다. 다른 점만 적는다.

- 날짜는 환경변수 `EDITH_DATE`(KST)다. 지켜보는 사람이 없으니 질문하지 말고 끝까지 한다.
- **PushNotification·SendUserFile·send_later·힉스필드 도구는 없다.** 운영자에게 알릴 말은 마지막 답 첫 두 줄에 쓴다
  (워크플로가 실행 요약에 남긴다). 쓸 수 없는 도구 때문에 못 한 단계는 마지막 답에 '못 한 것:' 한 줄로 적는다.
- git 은 쓸 수 있다(main 에 직접 커밋·푸시하는 단계는 지시 파일대로). 다만 이 토큰으로 올린 푸시·PR 은 다른 워크플로를 깨우지 않는다.
  그래서 **코드 수정 PR 은 만들지 않는다** — 고칠 점은 `automation/learnings.md` '시스템 개선 요청'에 한 줄로 남겨 14:10 개선 루틴에 맡긴다.
  워크플로를 돌려야 하면 `gh workflow run <파일> --ref main -f 이름=값` 을 쓴다.
- 강제 푸시 금지, 커밋·PR 에 모델 이름 금지(AGENTS.md 3절). 공동 작성 줄은 `Co-Authored-By: Claude <noreply@anthropic.com>`.
- `automation/api_usage/` 는 워크플로가 쓴다. 건드리지 않는다.
- 비용을 아낀다: 필요한 파일만 읽고(큰 파일은 필요한 절만), 같은 파일을 여러 번 통째로 읽지 않는다.
