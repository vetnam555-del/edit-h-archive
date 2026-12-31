import json
G='GAME_DIR/game.mp4'; K='2027-01-02-news5'; URL='https://www.usgs.gov/media/videos/november-23-2026-video-kilauea-summit-eruption-episode-57-v1cam'
y=lambda t:f'<span class=y>{t}</span>'
cut=[('화산이랑 '+y('숨 참기')+'<br>한판 붙어요',2.4),('숨 크게<br>'+y('들이마셔요'),2.4),('지금부터<br>'+y('참아요'),1.8),('아직<br>'+y('여유롭죠?'),2.1),('화면 속 1시간이<br>'+y('4초')+'예요',3.0),
 ('코로 몰래 쉬면<br>'+y('탈락이에요'),3.0),('옆 사람이랑<br>'+y('눈 마주치지 마세요'),3.0),('화산은 아직도<br>'+y('멀쩡해요'),3.0),('어지러우면<br>'+y('바로 쉬세요'),3.0),('거의<br>'+y('다 왔어요'),2.0),('마지막<br>'+y('30분!'),2.1),
 ('멈췄다!<br>'+y('이제 숨 쉬어요'),1.6),('6시간 가까이 뿜고<br>'+y('20일을 쉬었어요'),2.4),('12월 28일 월요일엔<br>'+y('2시간 만에 퇴근했어요'),2.2)]
segs=[];t=0
for h,du in cut:
    segs.append(dict(ss=round(t,1),du=du,frame='mid',fx=.5,fx2=.5,w=1.0,cy=.5,out=.03,subs=[dict(show=True,html=h,a=.05,z=round(du-.05,2))])); t+=du
spec=dict(src=G,title='용암이 멈출 때까지<br><span class=a>숨 참을 수 있어요?</span>',source='영상 USGS(미국 지질조사국) · 편집 EDIT H',promo='게이지가 끝까지 차면 이겨요',segs=segs,
 end=dict(big='새벽 몇 시까지<br>버텼어요?',small='댓글에 시간만<br>적어 주세요'),
 cover=dict(seg=10,ss=34.3,fx=.6,w=.85,cy=.5),
 topic=dict(kind='유행',open='장면',who=['킬라우에아 화산'],story='하와이 화산이 용암을 뿜은 5시간 45분을 23초로 줄여 멈출 때까지 숨을 참는 놀이',made='2026',
  now=dict(what='하와이 킬라우에아 화산이 12월 28일 59번째로 분화해 2시간 만에 멈추고 용암 분출 속도 기록을 새로 씀',date='2026-12-30',proof='https://zdnet.co.kr/view/?no=20261230094631'),
  why='숨 참기 쇼츠가 537만 회(3개월 전)와 345만 회(2개월 전), 12월 28일 분화 영상이 하루 만에 13만 8천 회(유튜브 12/31). 직접 해 보는 QR 편은 조회 69,466회로 우리 릴스 1위(12/31 11:34)',
  proof=['https://www.youtube.com/shorts/7iAtPOjIrCw','https://www.youtube.com/shorts/ndgQE1z3FXg','https://www.youtube.com/watch?v=TguS1Xa7lbg','https://www.usgs.gov/volcanoes/kilauea/science/eruption-information','https://www.usgs.gov/observatories/hvo/news/photo-video-chronology-kilauea-summit-eruption-episode-59','https://zdnet.co.kr/view/?no=20261230094631','https://www.usgs.gov/media/videos/june-1-2026-video-episode-48-lava-fountain-summit-kilauea','https://www.usgs.gov/media/videos/march-10-2026-video-kilauea-episode-43-lava-fountaining','https://freesound.org/s/717167/','https://freesound.org/s/688735/','https://freesound.org/s/757868/']))
json.dump(spec,open('local.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
json.dump(dict(spec,src=URL),open('spec.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
open(f'out/{K}/caption.txt','w',encoding='utf-8').write('''화산이랑 숨 참기 한판 붙어 보세요. 용암이 멈출 때까지 23초만 버티면 이겨요 🌋

11월 23일 하와이 킬라우에아 화산이 용암을 뿜은 5시간 45분을 23초로 줄였어요. 화면 속 1시간이 4초예요.

이날 6시간 가까이 뿜은 화산은 그 뒤 20일을 쉬었어요. 그러다 12월 28일 월요일에는 2시간 만에 퇴근했어요. 2024년 12월에 분화가 시작된 뒤로 가장 짧은 기록이래요.

어지러우면 바로 숨 쉬고, 물속에 있거나 운전할 때는 하지 마세요.

새벽 몇 시까지 버텼어요? 👇

영상: USGS(미국 지질조사국) · 소리: 6월 1일 분화 현장(USGS), 심장·숨·새 소리는 Freesound 효과음(CC0)
소식 열 가지는 아침 8시에 메일로도 보내요. 구독은 프로필 링크에 있어요.

#화산 #하와이 #숨참기챌린지 #EDITH
''')
print('길이',round(t+2.5,2))
