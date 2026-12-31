# 멈추기 놀이 릴스 — 만드는 법

톡 쳐서 멈춘 사람만 글자를 읽는 릴스(`instagram/2027-01-01-news5`, 2027-01-01 21:00). 1만 회를 넘기면 이 틀로 2편을 만든다.

1. `GAME_DIR` 폴더에 받는다.
   - `kp/m4k.mp4` ← `https://storage.noirlab.edu/media/archives/videos/ultra_hd/Mayall-Timelapse-Location-2-12-13-23-CC.mp4`
   - `kp/b4k.mp4` ← 같은 곳 `Mayall-Bok-Timelapse-12-13-23-CC.mp4` (둘 다 KPNO/NOIRLab/NSF/AURA/R.T. Sparks, CC BY 4.0)
   - `src/bang4k.mp4` ← `https://cdn.eso.org/videos/ultra_hd/potw2401a.mp4` (ESO/B. Häußler, CC BY 4.0)
   - `snd/` ← Freesound CC0 미리듣기: 473813(명상 그릇), 668647(종), 165526(산속 밤바람)
2. `GAME_DIR/g` 에서 `node lab.js`(종이·아이콘) → `python seg.py hook|r1|r2|r3|rep|all|cover`(넷까지 나란히) → `python wav.py` → 이어 붙여 `game.mp4`.
3. 대본은 `instagram/2027-01-01-news5/spec.json` 의 구간을 본으로 쓰고 `news_clip.py` 로 굽는다.

지킬 것: 종이는 별이 다 떨어진 뒤에 나온다(톡 친 뒤 조금 늦게 멈춘다). 종이가 몇 장면 동안 보이는지 완성본에서 센다. 종이가 커서 장면이 바뀐 것으로 잡히면 그 자리에서 구간을 나눈다. 별똥별은 진짜만 쓰고, 속도와 색을 바꿨다고 캡션에 적는다.
