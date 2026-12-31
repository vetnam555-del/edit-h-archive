import json,sys
G,SPEC,LOCAL=sys.argv[1:4]
B='https://dudelike.wtf/download/streaming-playlists/hls/videos/0c359210-5c92-48d9-a126-836034fd33b3-1080-fragmented.mp4'
y=lambda t:f'<span class=y>{t}</span>'; sh=lambda h,p,q:dict(show=True,html=h,a=p,z=q); sy=lambda h,p,q:dict(who='피자 만든 사람',html=h,a=p,z=q)
cut=[(4.0,[sy('자, 나왔습니다<br>우리 피자예요',.08,1.98),sh('월급 300만 원이면<br>한 조각에 '+y('15만 원'),2.05,3.97)]),
 (2.9,[sh('통장엔 '+y('몇 조각')+'<br>들어올까요?',.03,2.87)]),
 (2.7,[sh('국민연금이 '+y('한 조각')+'<br>1월부터 월급의 5%예요',.03,2.67)]),
 (2.6,[sh('건강·고용보험이<br>'+y('또 한 조각'),.03,2.57)]),
 (2.2,[sh('세금이 '+y('반 조각쯤')+'<br>부양가족 없을 때예요',.03,2.17)]),
 (3.2,[sh('그럼 남은 건<br>몇 조각일까요?',.03,1.5),sh('내 몫은 '+y('17조각 반')+'<br>260만 원 조금 넘어요',1.55,3.17)]),
 (3.4,[sy('꼭 직접 해 보세요<br>별로 안 어려워요',.05,3.37)]),
 (3.4,[sh('월급에서 '+y('0 하나')+'만 떼면<br>4대 보험료쯤 돼요',.03,3.37)]),
 (3.5,[sh('1월부터 '+y('셋이')+' 올라요<br>건강보험만 그대로예요',.03,3.47)]),
 (1.4,[sy('댓글로 알려 주세요',.05,1.37)])]
segs=[];t=0
for du,subs in cut: segs.append(dict(ss=round(t,1),du=du,frame='mid',fx=.5,fx2=.5,w=1.0,cy=.5,out=.03,subs=subs)); t+=du
spec=dict(src=G,title='월급이 피자 한 판이면<br><span class=a>나는 몇 조각 먹을까?</span>',source='영상 Tam and Funks Kitchen(2026) · CC BY · 편집 EDIT H',promo='끝에 내 월급 계산법이 나와요',segs=segs,
 end=dict(big='남은 조각, 누가<br>제일 많이 먹어요?',small='월세·카드값·배달<br>조각 수로 적어 주세요'),cover=dict(seg=10,ss=29.5,fx=.5,w=1.0,cy=.5),
 topic=dict(kind='비법',open='장면',who=['4대 보험','국민연금'],story='월급 300만 원을 피자 한 판(스무 조각)에 빗대 국민연금 한 조각·건강과 고용보험 또 한 조각·세금 반 조각을 떼고 남는 조각을 맞히는 편. 끝에 내 월급에서 0 하나를 떼 4대 보험료를 어림하는 법',made='2026',
  now=dict(what='실업급여 보험료율을 1.8%에서 2.0%로 올리는 시행령이 12월 29일 국무회의를 통과했다. 국민연금(9.5→10%)·장기요양보험료와 함께 2027년 1월 1일부터 오른다',date='2026-12-29',proof='https://www.etoday.co.kr/news/view/2666241'),
  why='1월 월급에서 세 가지가 함께 오르는 첫 주. 크랩 ‘2030이라면 꼭 챙겨야 할 2027년 혜택’ 쇼츠가 34만 회로 그 채널 평소의 36배, 어피티 ‘월 300 직장인도 할 수 있는 3단계 월급관리 루틴’이 16만 회로 13배(유튜브 12/31). 우리 릴스에서도 한 물건에 물음 하나인 편이 끝까지 보였다(QR 낙서 7만 4천 회)',
  proof=['https://eiec.kdi.re.kr/policy/materialView.do?num=292249&topic=C','https://www.etoday.co.kr/news/view/2666241','https://view.asiae.co.kr/article/2026122414595793021','https://mbiz.heraldcorp.com/article/10977215','https://www.ddaily.co.kr/page/view/2026090814390305108','https://tilnote.io/pages/6b2c45f07f628ca6a130591e','https://www.youtube.com/shorts/ViE9QG5VbKU','https://www.youtube.com/shorts/KzZzCnI_UeY'],
  send='월급날만 기다리는 동기에게'))
json.dump(spec,open(LOCAL,'w',encoding='utf-8'),ensure_ascii=False,indent=1); json.dump(dict(spec,src=B),open(SPEC,'w',encoding='utf-8'),ensure_ascii=False,indent=1); print('길이',round(t+2.5,1),[s['ss'] for s in segs])
