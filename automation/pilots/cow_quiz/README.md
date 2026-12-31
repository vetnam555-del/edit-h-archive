# 소에게 빗자루를 주면 — 만드는 법

빗자루 양 끝에 번호를 붙여 고르게 하고, 등은 솔로·배는 거꾸로 물고 막대로 긁는 반전까지 두 문제를 푸는 릴스(`instagram/2027-01-03-news6`, 2027-01-03 13:30). 동물 한 마리·물건 하나로 끝까지 간다.

1. 영상: 위키미디어 공용 `Flexible use of a multi-purpose tool by a cow z2 Tooling techniques by body region.webm`(3분 29초, 1080p, CC BY 4.0, Osuna-Mascaró·Auersperg, Current Biology 2026)를 `<작업>/src/z2.webm` 으로.
2. `bash run.sh <작업> <python> 0 1 2 3 4 5 6 7 8 9`(소를 따라가며 자르기) · `node ov.js <ov.html> <작업>/ov 4 0-18` · `python3 snd.py <작업> <퐁.mp3> <작업>/mix.wav`(Freesound CC0 882265) · `bash comp.sh <작업>` · `python3 mk.py <작업>/game.mp4 <폴더>/spec.json <로컬.json>` · `news_clip.py`

지킬 것
- 고를 것은 화면 속 **진짜 물건의 끝**에 이름표로 붙인다(자리는 0.5초마다 재서 따라간다). 물건을 들어 올린 뒤에는 아래쪽 버튼 두 개로 옮긴다.
- 답을 짚는 동그라미는 움직임이 빠르면 따라다니게 하지 말고 그 자리를 다 덮는 크기로 하나만.
- 2분 57초부터는 엉덩이를 긁는 장면이라 쓰지 않는다. 비슷한 구도가 5초를 넘으면 가까이 당긴 화면으로 바꾼다.
- 소리는 현장 소리(아주 작아서 -33dB 로 올렸다)에 솔질 소리를 직접 만들어 얹었다.
