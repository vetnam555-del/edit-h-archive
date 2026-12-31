import json,os
K='2027-01-01-news7'; D=f'GAME_DIR/{K}'; os.makedirs(D,exist_ok=True)
G='GAME_DIR/name.mp4'
y=lambda s:f'<span class=y>{s}</span>'
S=lambda h,a,z:{'show':True,'html':h,'a':a,'z':z}
def seg(ss,du,subs,tag=None):
    d={'ss':ss,'du':du,'frame':'mid','fx':.5,'fx2':.5,'w':1.0,'cy':.5,'out':.03,'subs':subs}
    if tag: d['tags']=[{'html':tag,'a':0,'z':du}]
    return d
land=lambda ss,tag,a,b:[seg(ss,1.2,[S(a,.05,1.15)],tag),seg(round(ss+1.2,1),1.3,[S(b,.05,1.25)],tag)]
segs=[seg(0,2.6,[S(f"나사 사이트에<br>{y('2027')}을 쳤어요",.05,1.3),S(f"전부 진짜<br>{y('있는 땅')}이에요",1.35,2.55)]),
 seg(2.6,1.2,[S(f"{y('0')}부터<br>찾아가 볼게요",.05,1.15)],'미국'),seg(3.8,1.2,[S(f"0은<br>{y('호수')}였어요",.05,1.15)],'미국'),
 seg(5.0,1.2,[S(f"{y('2')}는<br>어디 있을까요?",.05,1.15)],'남아공'),seg(6.2,1.2,[S(f"2는<br>{y('강')}이었어요",.05,1.15)],'남아공'),
 seg(7.4,1.8,[S(f"그럼 {y('조상 땅')}도<br>찾아볼까요?",.05,1.75)])]
segs+=land(9.2,'캐나다',f"김씨 땅은<br>{y('캐나다 빙하')}",f"에어컨은<br>{y('필요 없겠어요')}")
segs+=land(11.7,'인도네시아',f"이씨 땅은<br>{y('새 수도 공사장')}",f"공사 소음은<br>{y('각오하세요')}")
segs+=land(14.2,'볼리비아',f"박씨 땅은<br>{y('아마존 숲 강가')}",f"{y('리버뷰')}<br>당첨이에요")
segs+=land(16.7,'미국',f"최씨 땅은<br>{y('사막 축제장')}",f"1년에 한 번<br>{y('도시로 변해요')}")
segs+=land(19.2,'호주',f"정씨 땅은<br>{y('산호초')}",f"가려면 {y('수영부터')}<br>배워야 해요")
segs+=[seg(21.7,1.1,[S(f"다른 성씨는<br>이렇게 {y('검색해요')}",.05,1.05)]),seg(22.8,1.3,[S(f"{y('nasa.gov')} 주소를<br>고르세요",.05,1.25)]),
 seg(24.1,3.4,[S(f"이름은 {y('영어로')}<br>쳐야 해요",.05,1.8),S(f"글자를 톡 치면<br>{y('땅 이름')}도 나와요",1.85,3.35)])]
spec={'src':'https://science.nasa.gov/specials/your-name-in-landsat/','title':'2027을 쳤더니<br><span class=a>지구가 써 줬다</span>',
 'source':'위성사진 NASA·USGS, 구글 어스 · 편집 EDIT H','promo':'내 이름도 지구에 있어요',
 'end':{'big':'내 땅은<br>어디였어요?','small':'찾았으면 댓글로<br>자랑해 주세요'},'cover':{'seg':len(segs),'ss':27.8,'fx':.5,'w':.95,'cy':.5},
 'topic':{'kind':'시연','open':'장면','who':['나사 이름 쓰기 사이트'],'story':'나사 사이트에 2027과 김이박최정 첫 글자를 쳐서 위성사진 속 그 땅까지 내려가 보기','made':'2024',
  'now':{'what':'포천시가 2027년 새해 인사용 모바일 연하장을 공개(새해 인사 이미지를 주고받는 때)','date':'2026-12-31','proof':'https://www.m-i.kr/news/articleView.html?idxno=2037279'},
  'why':'같은 사이트로 이름을 써 보는 쇼츠가 8만 7천 회와 5만 3천 회(유튜브 12/31). 보고 바로 따라 하는 QR 편은 조회 69,466회로 우리 릴스 1위(12/31 11:34)','proof':[]},'segs':segs}
CAP="""2027을 쳤더니 지구가 써 줬어요. 조상 땅까지 찾아봤어요 🌍

나사 사이트에 영어나 숫자를 치면 위성이 찍은 땅 모양으로 바꿔 줘요. 0은 미국 노스캐롤라이나의 호수, 2는 남아프리카공화국의 강이에요.

김 K 캐나다 북쪽 빙하
이 L 인도네시아 새 수도 공사장
박 P 볼리비아 아마존 숲의 강
최 C 미국 네바다 사막의 버닝맨 축제장
정 J 호주 그레이트배리어리프 산호초

거의 모든 글자에 사진이 두 장 넘게 있어서 다시 치면 다른 땅이 나와요. 2027을 쳐서 저장하면 새해 인사 이미지로 보내기도 좋아요.

해 보려면 your name in landsat 을 검색하고 nasa.gov 주소를 고르세요. 이름만 같은 다른 사이트도 있어요.

내 땅은 어디였어요? 👇

영상: NASA·USGS Landsat, Google Earth Timelapse(Google, Landsat, Copernicus) · 소리: Freesound 효과음(CC0), 그 자리에서 녹음한 소리는 아니에요
소식 열 가지는 아침 8시에 메일로도 보내요. 구독은 프로필 링크에 있어요.

#나사 #위성사진 #새해인사 #EDITH
"""
if __name__=='__main__':
    import sys
    spec['topic']['proof']=json.load(open('GAME_DIR/proof.json'))
    json.dump(spec,open(f'{D}/spec.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
    loc=dict(spec,src=G); json.dump(loc,open(f'{D}/../local4.json','w',encoding='utf-8'),ensure_ascii=False,indent=1)
    open(f'{D}/caption.txt','w',encoding='utf-8').write(CAP); print(len(segs),'조각',round(sum(s['du'] for s in segs),1),'초, 캡션',len(CAP))
