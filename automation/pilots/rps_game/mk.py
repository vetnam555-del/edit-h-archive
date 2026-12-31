import json,sys
G=sys.argv[1]; SPEC=sys.argv[2]; LOCAL=sys.argv[3]
B='https://archive.org/details/july-16th-2023-red-jointed-fiddler-crab-2'
y=lambda t:f'<span class=y>{t}</span>'
cut=[('첫 상대는 농게예요<br>'+y('손 내밀고 같이 해요'),3.6),('농게는 가위밖에 못 내요<br>'+y('바위 냈으면 1승'),3.5),('두 번째 상대는 비밀<br>'+y('하와이에 살아요'),2.1),('바위섬은 바위만 내요<br>'+y('보 냈으면 1승'),3.5),
 ('마지막 상대는<br>'+y('손가락이 다섯 개예요'),2.1),('도마뱀붙이는 보만 내요<br>'+y('가위 냈으면 1승'),3.5),('셋 다 같은 손이었다면<br>'+y('누구나 1승 1무 1패'),3.2),('사람은 바위를 많이 내요<br>'+y('진짜 커피 내기에는 보!'),3.0)]
segs=[];t=0
for h,du in cut:
    segs.append(dict(ss=round(t,1),du=du,frame='mid',fx=.5,fx2=.5,w=1.0,cy=.5,out=.03,subs=[dict(show=True,html=h,a=.05,z=round(du-.03,2))])); t+=du
spec=dict(src=G,title='커피 내기 가위바위보<br><span class=a>몇 판 이길까요?</span>',
 source='농게 Tinyel · 섬 Darrell Foote(퍼블릭 도메인) · 도마뱀붙이 Juan Rejas(CC BY) · 편집 EDIT H',promo='손 하나만 준비하세요',segs=segs,
 end=dict(big='몇 판<br>이겼어요?',small='0판이면 오늘 커피 당번<br>숫자로 적어 주세요'),cover=dict(seg=2,ss=24.8,fx=.5,w=1.0,cy=.5),
 topic=dict(kind='비법',open='장면',who=['가위바위보','GS25 커피'],story='가위밖에 못 내는 농게, 하와이 바위섬, 손가락을 쫙 편 도마뱀붙이와 하는 가위바위보 세 판. 셋이 가위·바위·보를 하나씩 내서 같은 손만 내면 누구나 1승 1무 1패다. 끝에는 1만 5천 판 실험에서 절반 넘는 사람이 바위를 제일 자주 냈다는 결과를 알려 준다',made='2023',
  now=dict(what='커피 프랜차이즈가 값을 올리는 가운데 GS25가 새해 첫날부터 아이스 아메리카노 라지를 1,800원에서 1,500원으로 내린다',date='2026-12-24',proof='https://www.mk.co.kr/article/12242426'),
  why='가위바위보 쇼츠가 유튜브에서 3,326만 회, 이기는 법이 202만 회, 길거리 챌린지가 160만 회(12/31). 직접 해 보는 QR 편은 조회 69,466회로 우리 릴스 1위(12/31 11:34)',
  proof=['https://www.youtube.com/shorts/jPxBKjHE5Xw','https://www.youtube.com/watch?v=8B67d22PLA4','https://www.youtube.com/watch?v=v5sqwUezNk8',B,'https://archive.org/details/chinamans-hat','https://lone.earth/videos/watch/b3932af5-a5c9-4491-8a17-19dbcba1097f',
   'https://www.westernsydney.edu.au/news-centre/stories/2025/even-in-a-simple-game-our-brains-keep-score-and-those-scores-shape-every-choice-we-make','https://www.sciencealert.com/?p=180533','https://freesound.org/s/629513/','https://freesound.org/s/351301/','https://freesound.org/s/331225/','https://freesound.org/s/218460/'],
  send='오늘 커피 내기 할 동료에게'))
json.dump(spec,open(LOCAL,'w',encoding='utf-8'),ensure_ascii=False,indent=1); json.dump(dict(spec,src=B),open(SPEC,'w',encoding='utf-8'),ensure_ascii=False,indent=1); print('길이',round(t+2.5,1),[s['ss'] for s in segs])
