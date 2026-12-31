import json,sys
G=sys.argv[1]; OUT=sys.argv[2]; URL='https://lone.earth/videos/watch/482c0a8c-0e14-44b4-8ad9-3219e3a1ae05'
y=lambda t:f'<span class=y>{t}</span>'
cut=[('얘는 지금<br>'+y('한 발')+'로 서 있어요',1.3),('그 자세로<br>'+y('목도 긁어요'),1.5),('① 벽 옆에서 팔짱 끼고<br>'+y('한 발')+' 들기',1.9),('② '+y('눈')+'은 이렇게<br>꼭 감기',1.8),('③ 발이 닿으면<br>'+y('눈 뜨기'),1.9),
 ('그때 보이는 나이가<br>'+y('내 균형 나이')+'예요',1.9),(y('딩동댕')+' 들리면<br>20·30대 통과!',1.8),('발이 닿으면<br>'+y('눈을 뜨세요'),2.0),('눈 뜬 백로는<br>'+y('여유롭네요'),2.8),('흔들려도 괜찮아요<br>'+y('안 닿으면')+' 계속이에요',2.5),
 (y('2초만 더!')+'<br>20·30대가 보여요',2.1),(y('20·30대 평균')+'<br>넘었어요!',1.1),('백로는 또<br>'+y('목 긁는 중'),2.9),('아직도<br>'+y('서 있어요?'),1.8),('혹시<br>'+y('백로세요?'),1.2),('톡 치면 멈춰요<br>'+y('저장')+'하고 또 해 봐요',3.6)]
segs=[];t=0
for i,(h,du) in enumerate(cut):
    sb=dict(show=True,html=h,a=.05,z=round(du-.03,2))
    if '백로세요' in h: sb['snd']='두둥'
    segs.append(dict(ss=round(t,1),du=du,frame='mid',fx=.5,fx2=.5,w=1.0,cy=.5,out=.03,subs=[sb])); t+=du
spec=dict(src=G,title='눈 감고 한 발로<br><span class=a>몇 초 버텨요?</span>',source='영상 Juan Rejas(lone.earth) · CC BY · 편집 EDIT H',promo='눈 뜨면 내 균형 나이가 보여요',segs=segs,
 end=dict(big='몇 초<br>버텼어요?',small='댓글에 초만<br>적어 주세요'),cover=dict(seg=13,ss=32.35,fx=.5,w=.85,cy=.5),
 topic=dict(kind='비법',open='장면',who=['플라밍고 테스트'],story='눈 감고 한 발로 서서 버틴 초를 나이대별 평균과 맞춰 보는 놀이. 쇠백로가 한 발로 서서 시범을 보인다',made='2026',
  now=dict(what='직장인이 내년 자기계발에 돈을 가장 많이 쓸 곳으로 운동을 꼽은 조사가 나옴. 플라밍고가 한 발로 서는 까닭을 다룬 쇼츠는 사흘 만에 21만 회',date='2026-12-22',proof='https://www.newsis.com/view/NISX20261221_0003916820'),
  why='따라 하는 신체 나이 테스트 쇼츠가 284만 회(1년 전), 한 발 서기로 노화를 재는 채널A 영상이 126만 회(1년 전), 플라밍고 한 발 서기 쇼츠가 사흘 만에 21만 회(유튜브 12/31). 직접 해 보는 QR 편은 조회 69,466회로 우리 릴스 1위(12/31 11:34)',
  proof=['https://www.youtube.com/watch?v=2sBxsM0-qKc','https://www.youtube.com/watch?v=FLlOkAnqtAQ','https://www.youtube.com/shorts/71qsMWaHtBw','https://geriatrictoolkit.missouri.edu/balance/Normative_Values_for_the_Unipedal_Stance_Test_Springer-JGPT.pdf','https://www.vogue.co.kr/?p=856724','https://www.newsis.com/view/NISX20261221_0003916820',
   'https://lone.earth/videos/watch/482c0a8c-0e14-44b4-8ad9-3219e3a1ae05','https://lone.earth/videos/watch/CARABO','https://lone.earth/videos/watch/ESPA','https://freesound.org/s/668355/']))
ids=dict(l.split() for l in open(sys.argv[3])); spec['topic']['proof']=[p.replace('CARABO',ids['carabo']).replace('ESPA',ids['espa']) for p in spec['topic']['proof']]
json.dump(spec,open(f'{OUT}/../local.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
json.dump(dict(spec,src=URL),open(f'{OUT}/../spec.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
print('길이',round(t+2.5,1),[round(s['ss'],1) for s in segs])
