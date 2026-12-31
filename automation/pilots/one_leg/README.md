# 눈 감고 한 발로 — 만드는 법

발이 닿아 눈을 뜨는 순간 보이는 나이가 '내 균형 나이'인 릴스(`instagram/2027-01-03-news4`, 2027-01-03 10:00). 1만 회를 넘기면 다른 몸 나이(앉았다 일어서기, 손 안 짚고 일어나기)로 2편.

1. 새 영상: `ids.txt` 의 번호로 `https://lone.earth/download/web-videos/{번호}-1080.mp4`(CC BY, Juan Rejas). 백로는 `482c0a8c-0e14-44b4-8ad9-3219e3a1ae05`.
2. `bash base.sh <영상 폴더> <작업 폴더>` → 자르기 · `node ov.js <ov.html> <작업>/ov 4 8.4-29.6 32.0-32.1` → 나이판·초·표 그림 · `python3 snd.py <영상 폴더> <작업>` → 소리(똑딱 Freesound CC0 668355) · `bash comp.sh <작업>` → `game.mp4`
3. `python3 mk.py <작업>/game.mp4 <작업>/out/<키> ids.txt` → `local.json`(굽기)·`spec.json`(저장소). 굽기는 `news_clip.py`.

지킬 것
- 나이대별 초는 연구 숫자 그대로(549명, 눈 감고, 세 번 평균, 2007년 미국). 나이대 이름만 바뀌고 초는 진짜 초와 같이 흐른다.
- '벽 옆에서'를 화면과 캡션에 꼭 넣는다.
- 원본에는 1.7초와 5.5초에 장면이 겹쳐 넘어가는 자리가 있다 — 자를 때 피한다.
