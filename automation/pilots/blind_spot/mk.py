import json,sys
G=sys.argv[1]; OUT=sys.argv[2]; URL='https://wingeds.world/videos/001457.MP4'
y=lambda t:f'<span class=y>{t}</span>'
cut=[('새해 첫 월요일이<br>'+y('와 버렸어요'),2.4),('① '+y('왼쪽 눈')+'을<br>손으로 가리세요',2.0),('② 오른쪽 눈으로<br>'+y('노루 눈만')+' 보세요',2.2),('③ 폰을 '+y('한 뼘 앞')+'까지<br>천천히 당기세요',2.0),('노루 눈만 보면<br>'+y('월요일이 사라져요'),4.0),('아직 보이면<br>'+y('조금 더 가까이'),4.0),(y('사라졌어요?')+'<br>거기가 딱 맞아요',2.2),
 ('눈마다 '+y('안 보이는 점')+'이<br>하나씩 있어요',2.6),('빈자리는 뇌가<br>'+y('옆 풍경으로')+' 메워요',2.6),('한 번 더!<br>이번엔 '+y('아침 알람'),2.0),(y('노루 눈만')+' 보면서<br>한 뼘까지 천천히',5.0),('노루한테는<br>'+y('월요일이 없어요'),2.6)]
segs=[];t=0
for h,du in cut:
    segs.append(dict(ss=round(t,1),du=du,frame='mid',fx=.5,fx2=.5,w=1.0,cy=.5,out=.03,subs=[dict(show=True,html=h,a=.05,z=round(du-.03,2))])); t+=du
spec=dict(src=G,title='새해 첫 월요일<br><span class=a>눈앞에서 지우는 법</span>',source='영상 wingeds.world(2026.2.6) · CC BY 4.0 · 편집 EDIT H',promo='한쪽 눈만 가리면 돼요',segs=segs,
 end=dict(big='월요일 말고<br>뭐 지울래요?',small='댓글에 하나만<br>적어 주세요'),cover=dict(seg=1,ss=33.9,fx=.5,w=.85,cy=.5),
 topic=dict(kind='유행',open='장면',who=['맹점 착시'],story='한쪽 눈을 가리고 노루 눈만 보며 폰을 당기면 1월 4일 월요일 달력이 눈앞에서 사라지는 맹점 놀이. 두 번째는 아침 6시 30분 알람',made='2026',
  now=dict(what='새해 첫날(금)부터 사흘 쉬고 1월 4일이 새해 첫 월요일. 2027년 연휴를 정리한 뉴스와 영상이 이어짐',date='2026-12-22',proof='https://www.youtube.com/watch?v=Qurg3Fot0Sk'),
  why='맹점 놀이만 담은 새 쇼츠는 거의 1천 회 안팎(유튜브 12/31)이라, 지우는 것을 새해 첫 월요일로 바꿨다. 점을 보면 둘레가 사라지는 착시 영상이 764만 회, 긱블의 착시 영상이 965만 회와 석 달 전 편 51만 회, 월요일 출근 쇼츠가 33만 회(유튜브 12/31). 직접 해 보는 QR 편은 조회 69,466회로 우리 릴스 1위(12/31 11:34)',
  proof=['https://www.youtube.com/watch?v=AkK3Z0i4mME','https://www.youtube.com/watch?v=6NxALSEp6O4','https://www.youtube.com/watch?v=lKkD9yUjyNg','https://www.exploratorium.edu/snacks/blind-spot','https://www.wikitree.co.kr/articles/1143785','https://freesound.org/s/670307/','https://freesound.org/s/613849/','https://freesound.org/s/743963/'],
  send='월요일 싫어하는 동료에게'))
json.dump(spec,open(f'{OUT}/../local.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
json.dump(dict(spec,src=URL),open(f'{OUT}/../spec.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
print('길이',round(t+2.5,1),[s['ss'] for s in segs])
