import json,sys
G,SPEC,LOCAL=sys.argv[1:4]
B='https://archive.org/download/1964RemcosMr.KellysCarWash/1964%20Remco%27s%20Mr.%20Kelly%27s%20Car%20Wash.mp4'
y=lambda t:f'<span class=y>{t}</span>'; sh=lambda h,p,q:dict(show=True,html=h,a=p,z=q)
w42=y('42개')+'가 걸어가라고<br>답했어요'; near='가깝다는 말만 보고<br>걷기를 고른 거예요'; ask='지금 쓰는 AI에게<br>'+y('똑같이 물어보세요')
cut=[(2.7,[sh('세차하러 가는데<br>'+y('50m 앞이에요'),.05,2.67)]),
 (4.0,[sh('걸어갈까요,<br>'+y('차로 갈까요?'),.03,3.97)]),
 (3.1,[sh('지난 2월 AI 53개에게<br>물어봤더니',.03,1.7),sh(w42,1.76,3.1)]),(1.4,[sh(w42,0,1.37)]),
 (1.6,[sh('걸어가면…',.03,1.57)]),(1.1,[sh(y('씻을 차가<br>없는데요?'),.0,1.07)]),
 (2.0,[sh('차를 몰고 가야<br>'+y('차를 씻죠'),.03,1.97)]),(.8,[sh(near,0,.8)]),(1.5,[sh(near,0,1.47)]),
 (2.1,[sh('사람 1만 명에게도<br>물어봤더니',.03,2.07)]),(2.2,[sh(y('열 명 중 세 명')+'꼴로<br>걸어간대요',.0,2.17)]),
 (1.8,[sh(ask,.03,1.8)]),(2.5,[sh(ask,0,2.47)])]
segs=[];t=0
for du,subs in cut: segs.append(dict(ss=round(t,1),du=du,frame='mid',fx=.5,fx2=.5,w=1.0,cy=.5,out=.03,subs=subs)); t+=du
spec=dict(src=G,title='AI 53개 중 42개가<br><span class=a>틀린 세차장 문제</span>',source='Remco 장난감 광고(1964) · 퍼블릭 도메인 · 인터넷 아카이브 · 편집 EDIT H',promo='‘모두의 AI’도 첫날 틀린 문제예요',segs=segs,
 end=dict(big='여러분 AI는<br>뭐래요?',small='걸어서인지 차로인지<br>댓글에 적어 주세요'),cover=dict(seg=13,ss=27.0,fx=.5,w=1.0,cy=.5),
 topic=dict(kind='유행',open='장면',who=['모두의 AI','Opper','Remco'],story='세차장이 50m 앞인데 걸어갈까 차로 갈까 — AI 53개 중 42개가 걸어가라고 답한 문제. 사람도 열 명 중 세 명꼴로 틀렸다. 1964년 장난감 세차장 광고 위에서 푼다',made='1964',
  now=dict(what='12월 27일 SK텔레콤·KT·카카오가 세차장 오답으로 화제가 된 ‘모두의 AI’를 고치는 중이라고 밝혔다',date='2026-12-27',proof='https://news.sbs.co.kr/news/endPage.do?newsId=N1008911402'),
  why='이달 내내 화제가 된 문제다 — 12/15 나온 ‘모두의 AI’ 3종 중 2종이 첫날 오답(뉴시스 12/16), 12/27 개선 발표(SBS). 원조 실험은 AI 53개 중 42개 오답, 사람 1만 명 중 28.5%도 오답(오퍼). 물건 하나로 이어지는 옛 광고였던 달걀 편은 4,036회·남은 사람이 64% 를 봤다(12/31)',
  proof=['https://opper.ai/blog/carwash','https://www.fnnews.com/news/202612160602244249','https://news.sbs.co.kr/news/endPage.do?newsId=N1008911402','https://www.wikitree.co.kr/articles/1183614','https://archive.org/details/1964RemcosMr.KellysCarWash','https://freesound.org/s/833470/'],
  send='챗GPT 답을 그대로 믿는 동료에게'))
json.dump(spec,open(LOCAL,'w',encoding='utf-8'),ensure_ascii=False,indent=1); json.dump(dict(spec,src=B),open(SPEC,'w',encoding='utf-8'),ensure_ascii=False,indent=1); print('길이',round(t+2.5,1),[s['ss'] for s in segs])
