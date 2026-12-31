import json,sys
G=sys.argv[1]; SPEC=sys.argv[2]; LOCAL=sys.argv[3]
B='https://www.usgs.gov/media/videos/wild-horses-warm-springs-reservation'
y=lambda t:f'<span class=y>{t}</span>'
cut=[('8초만 집중해서<br>'+y('말을 세 보세요'),1.8),(y('노란 선')+'을 넘는<br>말만 세세요',2.0),('소리 내서<br>'+y('세어 보세요'),8.0),('모두 '+y('7마리')+'예요<br>위쪽 한 마리도 셌어요?',2.8),('그런데 혹시<br>'+y('양도 봤어요?'),2.6),
 ('노란 선은 어느새<br>'+y('초록 선')+'이 됐고요',2.4),('제목도 다시<br>'+y('읽어 보세요'),2.4),('말의 해도 어느새<br>'+y('양의 해')+'가 됐어요',2.4),('1999년 실험에서는<br>'+y('절반이 고릴라')+'를 놓쳤어요',2.8)]
segs=[];t=0
for h,du in cut:
    segs.append(dict(ss=round(t,1),du=du,frame='mid',fx=.5,fx2=.5,w=1.0,cy=.5,out=.03,subs=[dict(show=True,html=h,a=.05,z=round(du-.03,2))])); t+=du
spec=dict(src=G,title='노란 선 넘는 말이<br><span class=a>몇 마리일까요?</span>',title2=dict(html='초록 선 넘는 양이<br><span class=a>몇 마리일까요?</span>',at=6.6,fade=3.0),
 source='USGS 야생마 조사 헬기 영상(2025.8.1) · 퍼블릭 도메인 · 편집 EDIT H',promo='눈 깜빡이지 말고 보세요',segs=segs,
 end=dict(big='몇 개나<br>알아챘어요?',small='양 · 선 · 제목<br>0~3개로 적어 주세요'),cover=dict(seg=3,ss=5.15,fx=.5,w=.92,cy=.5),
 topic=dict(kind='시연',open='장면',who=['양의 해','고릴라 실험'],story='노란 선을 넘는 야생마를 세는 동안 양이 끼어들고 선 색과 제목이 몰래 바뀌는 관찰 놀이. 답은 7마리. 말의 해에서 양의 해로 바뀐 것에 빗댔다',made='2025',
  now=dict(what='2027년은 60년 만에 돌아온 붉은 양의 해(정미년). 서울꿈새김판이 12월 31일 양 그림으로 새로 단장했다',date='2026-12-31',proof='https://www.yna.co.kr/view/AKR20261230136800004'),
  why='보는 사람의 관찰력을 시험하는 영상이 유튜브에서 3,439만 회, 1,647만 회, 366만 회, 156만 회(12/31). 직접 해 보는 QR 편은 조회 69,466회로 우리 릴스 1위(12/31 11:34)',
  proof=['https://www.youtube.com/watch?v=vJG698U2Mvo','https://www.youtube.com/watch?v=IGQmdoK_ZfY','https://www.youtube.com/watch?v=_bnnmWYI0lM','https://www.youtube.com/watch?v=xNSgmm9FX2s',B,'https://www.scientificamerican.com/article/how-blind-are-we/','https://journals.sagepub.com/doi/pdf/10.1068/i0386','https://freesound.org/s/479736/','https://freesound.org/s/710300/','https://freesound.org/s/847402/'],
  send='눈썰미 좋다고 자랑하는 동료에게'))
json.dump(spec,open(LOCAL,'w',encoding='utf-8'),ensure_ascii=False,indent=1); json.dump(dict(spec,src=B),open(SPEC,'w',encoding='utf-8'),ensure_ascii=False,indent=1); print('길이',round(t+2.5,1),[s['ss'] for s in segs])
