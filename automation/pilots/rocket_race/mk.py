import json,sys
G=sys.argv[1]; OUT=sys.argv[2]
B='https://images-assets.nasa.gov/video/KSC-20261228-MH--CSH01-0001-Artemis_III_Short_Stack_Rollout_M28755/KSC-20261228-MH--CSH01-0001-Artemis_III_Short_Stack_Rollout_M28755~large.mp4'
y=lambda t:f'<span class=y>{t}</span>'
cut=[('탱크처럼 생긴 이게<br>'+y('로켓 운반차')+'예요',2.4),('12월 28일 '+y('아침 6시')+'<br>로켓이 출근했어요',2.2),('셋 중에 하나<br>'+y('골라 보세요'),2.0),('나는 걸어서<br>'+y('같이 가 볼게요'),2.0),('걷는 나와 로켓<br>'+y('동시에 출발!'),1.2),('나는 '+y('1시간 반')+' 만에<br>도착했어요',2.8),
 ('점심 먹으러 가도<br>로켓은 '+y('아직 가는 중'),2.4),('어, 저기<br>'+y('오는 것 같아요'),1.6),('아침 6시부터<br>'+y('꼬박 10시간')+' 걸렸어요',2.8),('1,500톤 로켓을 싣고<br>가장 빨라야 '+y('시속 1.3km'),2.6),('새해 첫 출근길<br>'+y('로켓보단 빨라요'),2.4)]
segs=[];t=0
for h,du in cut:
    segs.append(dict(ss=round(t,1),du=du,frame='mid',fx=.5,fx2=.5,w=1.0,cy=.5,out=.03,subs=[dict(show=True,html=h,a=.05,z=round(du-.03,2))])); t+=du
spec=dict(src=G,title='로켓 출근길 6.4km<br><span class=a>몇 시간 걸릴까요?</span>',source='NASA · 2026.12.28 케네디 우주센터 · 미국 정부 저작물 · 편집 EDIT H',promo='하나만 골라 두고 보세요',segs=segs,
 end=dict(big='내 출근길은<br>몇 분이에요?',small='댓글에 분만<br>적어 주세요'),cover=dict(seg=1,ss=24.7,fx=.5,w=.85,cy=.5),
 topic=dict(kind='물건',open='장면',who=['아르테미스 3호','크롤러-트랜스포터'],story='아르테미스 3호 로켓이 발사대까지 6.4km를 가는 데 걸린 시간을 셋 중에서 고르는 퀴즈. 걷는 나와 로켓이 경주하고, 시계가 지나가면 틀린 보기가 지워진다. 정답 10시간',made='2026',
  now=dict(what='나사 아르테미스 3호 로켓(코어 단과 부스터)이 12월 28일 발사대 39B로 옮겨졌다. 이 장면 쇼츠가 하루 만에 138만 회',date='2026-12-28',proof='https://www.nasa.gov/blogs/missions/2026/12/28/artemis-iii-sls-short-stack-arrives-at-pad-for-tanking-test/'),
  why='같은 로켓 이동을 담은 쇼츠가 하루 만에 138만 회(유튜브 12/31). 고르고 답을 기다리는 참여형. 직접 해 보는 QR 편은 조회 69,466회로 우리 릴스 1위(12/31 11:34)',
  proof=['https://www.youtube.com/shorts/Af4rOZy_YWQ','https://www.nasa.gov/blogs/missions/2026/12/28/artemis-iii-sls-short-stack-rolls-to-pad-for-tanking-test/','https://www.nasa.gov/blogs/missions/2026/12/28/artemis-iii-sls-short-stack-arrives-at-pad-for-tanking-test/','https://www.spokesman.com/stories/2026/dec/28/nasas-big-rocket-begins-to-roll-artemis-iii-pushes/'],
  send='출근길 긴 동료에게'))
json.dump(spec,open(f'{OUT}/../local.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
json.dump(dict(spec,src=B),open(f'{OUT}/../spec.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
print('길이',round(t+2.5,1),[s['ss'] for s in segs])
