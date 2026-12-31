import json,sys
G,SPEC,LOCAL=sys.argv[1:4]
B='https://upload.wikimedia.org/wikipedia/commons/3/38/Flexible_use_of_a_multi-purpose_tool_by_a_cow_z2_Tooling_techniques_by_body_region.webm'
y=lambda t:f'<span class=y>{t}</span>'; sh=lambda h,p,q:dict(show=True,html=h,a=p,z=q)
cut=[(2.4,[sh('솔 쪽일까요,<br>'+y('막대 쪽일까요?'),.05,2.37)]),
 (3.2,[sh('등이 가려울 땐<br>'+y('어느 쪽일까요?'),.03,3.17)]),
 (2.8,[sh('혀로 집은 빗자루를<br>입에 꽉 물더니',.03,2.77)]),
 (4.2,[sh('등 위로 휙',.03,.97),sh('등은 '+y('솔 쪽')+'으로<br>벅벅 긁어요',1.0,4.17)]),
 (2.0,[sh('그럼 '+y('배')+'를<br>긁을 때는요?',.03,2.0)]),
 (3.4,[sh('그럼 '+y('배')+'를<br>긁을 때는요?',0,.57),sh(y('거꾸로 물고')+'<br>막대로 살살',.6,3.37)]),
 (2.4,[sh('살이 여린 곳은<br>'+y('막대 끝')+'을 쓴대요',.03,2.37)]),
 (2.5,[sh('두 끝을 골라 쓴 건<br>동물 중 '+y('침팬지뿐')+'이었대요',.03,2.47)]),
 (2.5,[sh('소랑 '+y('1만 년')+' 살고도<br>지난해 처음 확인했대요',.03,2.47)])]
segs=[];t=0
for du,subs in cut: segs.append(dict(ss=round(t,1),du=du,frame='mid',fx=.5,fx2=.5,w=1.0,cy=.5,out=.03,subs=subs)); t+=du
spec=dict(src=G,title='소에게 빗자루를 주면<br><span class=a>어느 쪽으로 긁을까요?</span>',source='영상 Osuna-Mascaró·Auersperg(2026) · CC BY 4.0 · 편집 EDIT H',promo='두 문제 다 맞혀 보세요',segs=segs,
 end=dict(big='등 가려울 때<br>뭘로 긁어요?',small='댓글에 도구만<br>적어 주세요'),cover=dict(seg=9,ss=25.6,fx=.5,w=1.0,cy=.5),
 topic=dict(kind='물건',open='장면',who=['베로니카','빈 수의과대학교'],story='도구 쓰는 소 베로니카 — 빗자루를 주면 등은 솔로, 배는 거꾸로 물고 막대로 긁는다. 두 문제를 골라 맞히는 편',made='2025',
  now=dict(what='미국 공영라디오(WBUR·NPR)가 12월 28일 소의 지능 편에서 베로니카를 다시 다뤘다',date='2026-12-28',proof='https://www.wbur.org/hereandnow/2026/12/28/cow-bovine-intelligence'),
  why='2026년 1월 NPR·NBC·내셔널지오그래픽·뉴시스·동아사이언스가 다 다룬 소(이 소 영상의 조회수 숫자는 찾지 못했다). 고르고 맞히는 꼴은 가위바위보 쇼츠 3,326만 회(유튜브 12/31). 우리 릴스에서 한 물건·한 물음으로 이어진 편은 남은 사람이 58% 넘게 봤다(QR 88%·팀 쿡 77%, 12/31)',
  proof=['https://www.vetmeduni.ac.at/en/university/infoservice/press-releases/press/flexible-use-of-a-multi-purpose-tool-by-a-cow','https://v.daum.net/v/20260122043830133','https://v.daum.net/v/20260120154725559','https://www.npr.org/transcripts/nx-s1-5676281','https://commons.wikimedia.org/wiki/File:Flexible_use_of_a_multi-purpose_tool_by_a_cow_z2_Tooling_techniques_by_body_region.webm','https://www.wbur.org/hereandnow/2026/12/28/cow-bovine-intelligence','https://www.youtube.com/shorts/jPxBKjHE5Xw'],
  send='효자손 없이 못 사는 친구에게'))
json.dump(spec,open(LOCAL,'w',encoding='utf-8'),ensure_ascii=False,indent=1); json.dump(dict(spec,src=B),open(SPEC,'w',encoding='utf-8'),ensure_ascii=False,indent=1); print('길이',round(t+2.5,1),[s['ss'] for s in segs])
