import json,sys
G,SPEC,LOCAL=sys.argv[1:4]
B='https://cdn.media.ccc.de/congress/2026/h264-hd/40c3-3595-eng-Jucheware_Inside_the_Everyday_Software_of_North_Korean_IT_Workers.mp4'; P='https://media.ccc.de/v/40c3-3595-jucheware-inside-the-everyday-software-of-north-korean-it-workers'
y=lambda t:f'<span class=y>{t}</span>'; a=lambda t:f'<span class=a>{t}</span>'; sh=lambda h,p,q:dict(show=True,html=h,a=p,z=q); wh=lambda h,p,q,w='발표자':dict(who=w,html=h,a=p,z=q)
cut=[(3.0,[sh('이 글자,<br>'+y('읽을 수 있어요?'),.05,2.97)]),
 (5.4,[sh('우리 자판으로<br>치면',.05,3.27),sh(y('낮먕일')+'이<br>나와요',3.37,5.37)]),
 (5.6,[wh('세 글자만 쳐 보죠<br>S, K, W',.05,2.5),wh(a('김')+'이라는<br>글자가 돼요',2.6,5.57)]),
 (1.0,[sh('다음 글자는<br>'+y('뭘까요?'),.03,.97)]),
 (3.0,[wh('이렇게 다 치면',.03,1.95),wh(a('김정은')+'<br>이름이 돼요',2.0,2.97)]),
 (2.6,[sh('우리 자판으로 친 것도<br>'+y('코드에 같이 있었어요'),.05,2.57)]),
 (5.1,[wh('이 이름들을 치면<br>프로그램이',.03,3.3),wh(a('경보를 울려요'),3.36,5.07)]),
 (2.0,[wh('전화를 걸려고 하면<br>창이 하나 떠요',.03,1.97,'다른 발표자')]),
 (2.0,[wh(a('승인을 기다리래요'),.03,1.97,'다른 발표자')])]
segs=[];t=0
for du,subs in cut: segs.append(dict(ss=round(t,1),du=du,frame='mid',fx=.5,fx2=.5,w=1.0,cy=.5,out=.03,subs=subs)); t+=du
spec=dict(src=G,title='북한 직원이 이걸 치면<br><span class=a>경보가 울린다</span>',source='40C3 · 2026.12.27 · Peter Kálnai, Ettore Bordoni · CC BY 4.0 · 번역·편집 EDIT H',promo='북한 재택근무 프로그램 코드예요',segs=segs,
 end=dict(big='우리 회사라면<br>어떤 말에 울릴까요?',small='댓글에 한 단어만<br>적어 주세요'),cover=dict(seg=9,ss=30.0,fx=.5,w=1.0,cy=.5),
 topic=dict(kind='이유',open='장면',who=['북한 IT 인력','ESET'],story='북한 재택 개발자들이 쓰는 프로그램이 지도자 이름을 치면 경보를 울리고 전화도 승인받게 한다는 보안 연구원들의 발표. 북한 자판은 글자 자리가 달라 코드에는 암호 같은 영문이 적혀 있다',made='2026',
  now=dict(what='12월 27~30일 독일 함부르크 기술 행사 40C3에서 처음 공개된 발표. 행사 영상 214편 가운데 조회수 1위(12/31)',date='2026-12-27',proof=P),
  why='행사 영상 214편 가운데 조회수 1위(25,955회, 12/31 18:35)로, 같은 행사 6위였던 QR 발표로 만든 우리 릴스가 74,380회였다. 남은 사람이 끝까지 본 편(59% 이상)은 모두 890회를 넘겼는데, 이 편은 질문 하나(무슨 글자일까)를 끝까지 끌고 가고 보는 사람이 직접 쳐 볼 수 있다',
  proof=[P,'https://api.media.ccc.de/public/conferences/40c3','https://technewsreel.com/software-and-development/researchers-uncover-jucheware-used-by-north-korean-remote-workers','https://hn.today/s/jucheware-the-everyday-software-of-north-korean-it-workers-video','https://freesound.org/s/660387/'],
  send='회사 메신저로 이직 얘기하는 동료에게'))
json.dump(spec,open(LOCAL,'w',encoding='utf-8'),ensure_ascii=False,indent=1); json.dump(dict(spec,src=B),open(SPEC,'w',encoding='utf-8'),ensure_ascii=False,indent=1); print('길이',round(t+2.5,1),[s['ss'] for s in segs])
