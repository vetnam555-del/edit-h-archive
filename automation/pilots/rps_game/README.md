# 가위바위보 세 판 — 만드는 법

농게(가위)·바위섬(바위)·도마뱀붙이(보)와 겨루는 릴스(`instagram/2027-01-04-news3`, 2027-01-04 12:30). 가위바위보 쇼츠가 3,326만 회였다(유튜브 12/31).

1. 영상: 농게 `archive.org/details/july-16th-2023-red-jointed-fiddler-crab-2`(Tinyel) · 모콜리이섬 `archive.org/details/chinamans-hat`(Darrell Foote), 둘 다 퍼블릭 도메인 · 도마뱀붙이 `lone.earth/videos/watch/b3932af5-a5c9-4491-8a17-19dbcba1097f`(Juan Rejas, CC BY). `w/crab2.mp4`·`w/isl.mp4`(1920 너비 30fps)·`w/gecko.mp4` 로 둔다.
2. `bash run.sh <작업> <파이썬> 0 1 2 3 4 5 6 7 8` → `node ov.js <ov.html> <작업>/ov 4 0-25.1` → `python3 snd.py <작업>/snd <작업>/mix.wav` → `bash comp.sh <작업>` → `python3 mk.py …`.
3. 소리: Freesound CC0 `218460`(나무토막)·`629513`(가위)·`331225`(파도)·`351301`(도마뱀붙이).

지킬 것
- 구호는 가위 0.9초 · 바위 1.5초 · 보 2.1초. '보!' 에 상대가 딱 드러난다(농게는 이때 집게를 내린다).
- 첫 상대는 뻔한 쪽으로, 다음부터는 네모칸으로 가리고 힌트 한 줄만. 네모칸은 12장에 걸쳐 서서히 작아진다.
- 상대가 가위·바위·보를 하나씩 내면 같은 손만 낸 사람은 언제나 1승 1무 1패다. 다른 순서로 바꿔도 이 말은 그대로 맞다.
