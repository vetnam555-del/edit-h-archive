import json,sys
G=sys.argv[1]; SPEC=sys.argv[2]; LOCAL=sys.argv[3]
B='https://archive.org/details/20221214-115130'
y=lambda t:f'<span class=y>{t}</span>'
cut=[('이거 보고 하품하면<br>'+y('바로 탈락이에요'),2.0),('아기 고슴도치<br>'+y('혀 길이에 놀라지 마세요'),4.0),('누워 있는 돼지<br>'+y('월요일 제 모습이에요'),3.7),('코끼리는 하품할 때<br>'+y('상아까지 번쩍 들어요'),4.3),
 ('겔라다개코원숭이<br>'+y('송곳니까지 보여 줘요'),4.2),('마지막은 넷이<br>'+y('한꺼번에 하품해요'),4.0),('동물 하품 사진만 봐도<br>'+y('10명 중 7명이 하품했대요'),2.8),('5단계까지 참았다면<br>'+y('지금 이 표정이죠?'),2.2)]
segs=[];t=0
for h,du in cut:
    segs.append(dict(ss=round(t,1),du=du,frame='mid',fx=.5,fx2=.5,w=1.0,cy=.5,out=.03,subs=[dict(show=True,html=h,a=.05,z=round(du-.03,2))])); t+=du
P='https://pmc.ncbi.nlm.nih.gov/articles/'
spec=dict(src=G,title='하품 참기 5단계<br><span class=a>몇 단계까지 버텨요?</span>',
 source='고슴도치 Darrell Foote(2022, 퍼블릭 도메인) · 동물 하품 연구 영상 3편(CC BY 4.0) · 편집 EDIT H',promo='출근길에 보면 더 위험해요',segs=segs,
 end=dict(big='몇 단계에서<br>하품했어요?',small='숫자로 적어 주세요<br>다 참았으면 0이에요'),cover=dict(seg=2,ss=27.5,fx=.5,w=1.0,cy=.5),
 topic=dict(kind='유행',open='장면',who=['하품 참기','겔라다개코원숭이'],story='아기 고슴도치, 돼지, 코끼리, 겔라다개코원숭이가 차례로 하품하는 5단계 참기 놀이. 동물 하품 사진만 봐도 10명 중 7명이 하품했다는 2022년 연구로 끝난다. 화면의 절반 넘게 공개 논문 영상이고 끝판인 겔라다개코원숭이는 2023년 4~5월 독일 동물원에서 찍었다. 고슴도치는 2022년, 돼지는 2018년, 코끼리는 2017년 논문 영상이다',made='2023',
  now=dict(what='성탄절과 새해 첫날이 모두 금요일이라 나흘 쉬면 열흘 연휴. 새해 첫 근무일은 1월 4일',date='2026-12-28',proof='https://www.dt.co.kr/article/12102761'),
  why='하품 참기 영상이 유튜브에서 1,725만 회와 870만 회(12/31). 직접 해 보는 QR 편은 조회 69,466회로 우리 릴스 1위(12/31 11:34)',
  proof=['https://www.youtube.com/shorts/VcPWluy93iA','https://www.youtube.com/watch?v=nv2wQvn6Wxc',B,P+'PMC7817675',P+'PMC5328991',P+'PMC11652820',P+'PMC9332820',P+'PMC10772098','https://www.sedaily.com/article/20131013','https://freesound.org/s/701091/','https://freesound.org/s/566324/','https://freesound.org/s/125419/','https://freesound.org/s/511188/'],
  send='월요일 회의에서 늘 하품하는 동료에게'))
json.dump(spec,open(LOCAL,'w',encoding='utf-8'),ensure_ascii=False,indent=1); json.dump(dict(spec,src=P+'PMC11652820'),open(SPEC,'w',encoding='utf-8'),ensure_ascii=False,indent=1); print('길이',round(t+2.5,1),[s['ss'] for s in segs])
