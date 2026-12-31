# 진짜 피자 화면에 칼선을 긋고 조각을 떼어 내는 장면: pan.py <작업 폴더> <출력 폴더> <처음 장> <끝 장> [한 장만 볼 T…]
import cv2,sys,json,os,numpy as np
D,O,A,B=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]); cv2.setNumThreads(1); TL=json.load(open(D+'/tl.json')); W,HH,F=1080,860,30; CW=1200.; SC=W/CW
C=np.load(D+'/w/c0.npy').astype(np.float64); I0,I1=28,140
def sg(x,w=5):                                                    # 손떨림 잡음만 살짝 고른다
    k=w//2; y=x.copy()
    for i in range(I0-1,I1):
        a=max(I0-1,i-k); b=min(I1,i+k+1); t=np.arange(a,b)-i; y[i]=np.linalg.lstsq(np.vander(t,3),x[a:b].reshape(b-a,-1),rcond=None)[0][2].reshape(4,2)
    return y
C=sg(C); cx=C.mean(1)[:,0]
g=np.exp(-.5*(np.arange(-30,31)/11.)**2); g/=g.sum(); cc=np.pad(cx[I0-1:I1],30,mode='edge'); cxs=np.full(len(C),np.nan); cxs[I0-1:I1]=np.convolve(cc,g,'valid')
ease=lambda q:(lambda q:q*q*(3-2*q))(min(1,max(0,q)))
def src(T):                                                       # 만든 영상의 시각 → 원본 프레임(실수). 들어 올린 장면을 거꾸로 돌려 내려앉힌 뒤 천천히 오간다
    L=TL['land']+.2
    if T<L: q=T/L; return 137-(137-111)*(1-(1-q)**1.7)
    P=(TL['pan_end']-L)/2; q=(T-L)/P; k=q if q<=1 else 2-q; k=(1-np.cos(np.pi*k))/2*.5+k*.5; return 111-(111-30)*k
cache={}
def fr(i):
    if i not in cache:
        if len(cache)>4: cache.pop(next(iter(cache)))
        cache[i]=cv2.imread(f'{D}/fr/p{i:03d}.jpg')
    return cache[i]
dis=cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_FAST); gx,gy=np.meshgrid(np.arange(W,dtype=np.float32),np.arange(HH,dtype=np.float32))
def lerp(a,s): i=int(np.floor(s)); q=s-i; return a[i-1]*(1-q)+a[min(i,len(a)-1)]*q
def view(T):
    s=float(src(T)); i=int(s); a=float(s-i); j=min(i+1,I1); x0=lerp(cxs,s)-.565*CW; y0=22*ease((137-s)/20.); d=T-TL['land']; sh=(0,0)
    if 0<=d<.5: sh=(3*np.sin(d*70)*np.exp(-d*9),11*np.cos(d*52)*np.exp(-d*8)*(1 if d>.0 else 0))
    M=np.float64([[SC,0,-x0*SC+sh[0]],[0,SC,-y0*SC+sh[1]]]); w=lambda k:cv2.warpAffine(fr(k),M,(W,HH),flags=cv2.INTER_AREA if SC<1 else cv2.INTER_CUBIC,borderMode=cv2.BORDER_REPLICATE)
    p=w(i)
    if a>.02 and j!=i:
        q=w(j); ga,gb=[cv2.resize(cv2.cvtColor(z,cv2.COLOR_BGR2GRAY),(W//2,HH//2),interpolation=cv2.INTER_AREA) for z in (p,q)]
        up=lambda f:cv2.resize(f,(W,HH))*2; f1=up(dis.calc(ga,gb,None)); f0=up(dis.calc(gb,ga,None))
        P=cv2.remap(p,gx-a*f1[...,0],gy-a*f1[...,1],cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE); Q=cv2.remap(q,gx-(1-a)*f0[...,0],gy-(1-a)*f0[...,1],cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE); p=cv2.addWeighted(P,1-a,Q,a,0)
    k=lerp(C,s); return p,k@M[:,:2].T+M[:,2]
PW,PH=1000,1250; PL=np.float32([[0,0],[PW,0],[PW,PH],[0,PH]]); rng=np.random.default_rng(7)
def wob(n,s,a):                                                   # 칼자국의 삐뚤빼뚤함
    x=np.convolve(rng.standard_normal(n+8*s),np.exp(-.5*(np.arange(-4*s,4*s+1)/s)**2),'same')[4*s:4*s+n]; return x/abs(x).max()*a
CR=np.float32([150,208,246]); DK=np.float32([10,18,44])           # 빵 속·칼 틈(BGR)
def line(vert,pos):                                               # 칼선 한 줄(색, 투명도)
    n=PH if vert else PW; m=PW if vert else PH; c=pos+wob(n,60,3); th=(10.5+wob(n,18,2.0))[:,None]; d=np.arange(m)[None,:]-c[:,None]; e=abs(d)
    ink=np.clip(1-(e-3.6)/1.6,0,1); al=np.clip(1-(e-th)/2.,0,1); sd=np.clip(1-abs(d-12)/11,0,1)*.45*(e>4)
    col=CR[None,None]*(1-ink[...,None])*(.86+.14*np.clip(-d/8,-1,1))[...,None]+DK*ink[...,None]; a=np.maximum(al,sd); col=np.where((al>.02)[...,None],col,DK)
    if not vert: col,a=col.transpose(1,0,2),a.T
    return col.astype(np.float32),a.astype(np.float32)
CUT=[(1,250),(0,1000),(1,500),(0,750),(1,750),(0,500),(0,250)]; LN=[line(*c) for c in CUT]; HF=line(1,625)
def cuts(T,gone):                                                 # 그 시각까지 그어진 칼선을 피자 윗면 그림 한 장으로
    col=np.zeros((PH,PW,3),np.float32); al=np.zeros((PH,PW),np.float32)
    for k,((v,_),(c,a)) in enumerate(zip(CUT,LN)):
        q=ease((T-TL['cut0']-k*TL['cutd'])/.13)
        if q<=0: continue
        a=a.copy()
        if v: a[:int(PH*(1-q))]=0
        else: a[:,int(PW*q):]=0
        t=a>al; col[t]=c[t]; al=np.maximum(al,a)
    q=ease((T-TL['half'])/.13)
    if q>0:
        c,a=HF; a=a.copy(); a[:int(PH-250*q)]=0; a[:1000]=0; t=a>al; col[t]=c[t]; al=np.maximum(al,a)
    if gone>0: al[1000:,:int(gone*PW)]=0
    return col,al
fz=cv2.imread(f'{D}/fr/p152.jpg'); q15=lambda z:np.float32(z)*1.5
BOT=cv2.warpPerspective(fz,cv2.getPerspectiveTransform(q15([[352,425],[716,447],[690,668],[266,610]]),np.float32([[0,0],[1000,0],[1000,420],[0,420]])),(1000,420),flags=cv2.INTER_CUBIC); BOT=cv2.resize(BOT[165:420,330:960],(760,308),interpolation=cv2.INTER_CUBIC).astype(np.float32)
CRS=cv2.warpPerspective(fz,cv2.getPerspectiveTransform(q15([[322,236],[966,296],[956,350],[330,284]]),np.float32([[0,0],[1000,0],[1000,90],[0,90]])),(1000,90),flags=cv2.INTER_CUBIC).astype(np.float32)
nz=cv2.GaussianBlur(rng.standard_normal((90,1000)).astype(np.float32),(0,0),2.2); nz/=abs(nz).max(); po=cv2.GaussianBlur(rng.standard_normal((90,1000)).astype(np.float32),(0,0),sigmaX=6.5,sigmaY=3.2); po/=abs(po).max(); nz=nz*.55-.95*np.clip((po-.3)/.22,0,1)+.1; yy=np.linspace(0,1,90)[:,None]
WALL=np.float32([128,186,226])[None,None]*(1.02-.34*yy+.32*nz)[...,None]*(1-np.clip((po-.3)/.22,0,1)[...,None]*np.float32([.16,.05,-.06])); tp=np.clip(1-yy/.17,0,1)[...,None]; WALL=WALL*(1-tp)+np.float32([26,52,168])*tp*(1+.3*nz[...,None]); bt=np.clip((yy-.84)/.12,0,1)[...,None]; WALL=np.clip(WALL*(1-bt)+np.float32([24,48,92])*bt,0,255).astype(np.float32)
def put(im,tex,al,H):                                             # 그림을 비스듬히 눕혀 얹는다
    c=cv2.warpPerspective(tex,H,(W,HH),flags=cv2.INTER_LINEAR); a=cv2.warpPerspective(al,H,(W,HH),flags=cv2.INTER_LINEAR)[...,None]; im[:]=im*(1-a)+c*a
def quad(tex,q): h,w=tex.shape[:2]; return cv2.getPerspectiveTransform(np.float32([[0,0],[w,0],[w,h],[0,h]]),np.float32(q))
def pts(H,uv): return cv2.perspectiveTransform(np.float64(uv)[None],H)[0]
def left():                                                       # 빵 단면이 시작하는 왼쪽 끝(프레임마다 잰 뒤 고르게)
    f=D+'/w/ul.npy'
    if os.path.exists(f): return np.load(f)
    r=np.zeros(len(C)+2)
    for i in range(I0,115):
        z=cv2.GaussianBlur(cv2.imread(f'{D}/fr/p{i:03d}.jpg'),(0,0),1.5).astype(float); H=cv2.getPerspectiveTransform(PL,np.float32(C[i-1])); U=np.arange(0,-61,-2); v=[]
        for y in (960,975,988):
            q=np.int32(pts(H,[[u,y] for u in U])); k=0
            for (x,yy) in q:
                if not(0<=x<1920 and 0<=yy<1080) or z[yy,x,2]-z[yy,x,0]<16: break
                k+=1
            v.append(-2*max(0,k-1))
        r[i]=np.median(v)
    x=r[I0:115]; m=np.array([np.median(x[max(0,j-4):j+5]) for j in range(len(x))]); g=np.exp(-.5*(np.arange(-12,13)/5.)**2); g/=g.sum(); r[I0:115]=np.convolve(np.pad(m,12,mode='edge'),g,'valid'); r[115:]=r[114]; np.save(f,r); return r
def hole(im,H,u1,TH,ul=-14):                                             # 조각이 빠진 자리: 팬 바닥 + 뒤 조각의 빵 단면
    p=pts(H,[[-60,1000],[u1,1000],[u1,1250],[0,1250]]); poly=lambda uv:cv2.fillConvexPoly(np.zeros((HH,W),np.float32),np.int32(pts(H,uv)*16),1.,cv2.LINE_AA,4); d=np.float64([0,TH]); lay=im.copy()
    core=poly([[6,1000],[u1,1000],[u1,1238],[6,1238]]); ext=poly([[-62,1002],[u1,1000],[u1,1300],[-62,1300]])>.5; z=cv2.GaussianBlur(im,(0,0),1.); pz=(((z[...,2]-z[...,0])>20)&ext)|(core>.5); _,lb=cv2.connectedComponents(pz.astype(np.uint8),connectivity=4); c0=pts(H,[[u1/2,1120]])[0]; pz=(lb==lb[int(c0[1]),int(c0[0])]).astype(np.uint8)
    pz=cv2.morphologyEx(pz,cv2.MORPH_CLOSE,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(11,11))); pz=cv2.dilate(pz,cv2.getStructuringElement(cv2.MORPH_ELLIPSE,(5,5)))&ext; m=cv2.GaussianBlur(np.maximum(core,pz.astype(np.float32)),(0,0),1.); m=np.where(poly([[-70,1000],[u1,1000],[u1,1340],[-70,1340]])>.5,m,0)
    b=pts(H,[[-60,960],[u1,960],[u1,1340],[-60,1340]])+[0,TH*.35]; k=int(np.clip(u1+60,8,760)); t=BOT[:,:k].copy(); t*=np.linspace(.42,1.02,t.shape[0])[:,None,None]; put(lay,t,np.ones(t.shape[:2],np.float32),quad(t,b)); g=np.zeros((8,60,3),np.float32)+np.float32([38,39,37]); ga=np.repeat(np.concatenate([np.ones(34),np.linspace(1,0,26)])[None],8,0).astype(np.float32); put(lay,g,ga,quad(g,pts(H,[[-90,960],[40,960],[40,1340],[-90,1340]])))
    k=max(8,int(u1)); w=WALL[:,:k]; w0=pts(H,[[ul,1000]])[0]; put(lay,w,np.ones(w.shape[:2],np.float32),quad(w,[w0,p[1],p[1]+d*.93,w0+d*.93])); s=np.zeros((60,8,3),np.float32); sa=np.repeat(np.linspace(.62,0,60)[:,None],8,1).astype(np.float32); put(lay,s,sa,quad(s,[p[0]+d*.93,p[1]+d*.93,p[1]+d*1.55,p[0]+d*1.55])); m=m[...,None]; im[:]=im*(1-m)+lay*m
def piece(im,tex,al,q,th,cr,o=1.):                                # 떠 있는 조각: 그림자·옆면·윗면
    q=np.float64(q); s=np.zeros((HH,W),np.float32); cv2.fillConvexPoly(s,np.int32((q+[th*.25,th*1.5])*16),.5*o,cv2.LINE_AA,4); s=cv2.GaussianBlur(s,(0,0),max(1.,th*.3))[...,None]; im*=1-s
    f=[q[3],q[2],q[2]+[0,th],q[3]+[0,th]]; put(im,cr,np.ones(cr.shape[:2],np.float32)*o,quad(cr,f)); put(im,tex,al*o,quad(tex,q))
PC=[(TL['p1'],0,250,(131,112),(92,78)),(TL['p2'],250,500,(131,212),(92,78)),(TL['p3'],500,625,(131,312),(50,78))]; tex={}
def grab(k):                                                      # 떼는 순간의 조각 그림
    if k not in tex:
        t0,a,b,_,_=PC[k]; im,q=view(t0); H=cv2.getPerspectiveTransform(PL,np.float32(q)); t=cv2.warpPerspective(im,np.linalg.inv(H),(PW,PH),flags=cv2.INTER_CUBIC)[1000:1250,a:b].astype(np.float32); al=np.ones(t.shape[:2],np.float32); r=16
        if k<2:
            m=np.zeros(t.shape[:2],np.uint8); cv2.rectangle(m,(5,5),(b-a-6,244),255,-1); al=cv2.GaussianBlur(m,(0,0),2.).astype(np.float32)/255
        tex[k]=(t,al,CRS[:,a:b].copy(),pts(H,[[a,1000],[b,1000],[b,1250],[a,1250]]))
    return tex[k]
def draw(T):
    im,q=view(T); im=im.astype(np.float32); H=cv2.getPerspectiveTransform(PL,np.float32(q)); gone=0
    for t0,a,b,_,_ in PC:
        if T>=t0: gone=b/1000
    TH=.098*np.linalg.norm(q[2]-q[3])
    if gone: s_=float(src(T)); i_=int(s_); hole(im,H,gone*1000,TH,UL[i_]*(1-s_+i_)+UL[i_+1]*(s_-i_))
    if T>=TL['cut0']:
        c,a=cuts(T,gone); put(im,c,a,H)
    for k,(t0,a,b,(x,y),(w,h)) in enumerate(PC):
        if T<t0: continue
        o=1-ease((T-TL['cnt']+.22)/.2)
        if o<=.01: continue
        t,al,cr,q0=grab(k); d=T-t0; m0=q0.mean(0); u=ease(d/.28); q1=(q0-m0)*(1+.2*u)+m0+[0,-74*u]; f=ease((d-.24)/.5); r=np.radians(-7+3*k); e=np.float64([[-w/2,-h/2],[w/2,-h/2],[w/2,h/2],[-w/2,h/2]])@np.float64([[np.cos(r),np.sin(r)],[-np.sin(r),np.cos(r)]])
        b2=1+.18*np.exp(-(d-.74)*8)*np.cos((d-.74)*22) if d>.74 else 1; tq=e*b2+[x,y]; Q=q1*(1-f)+tq*f; Q=Q+[0,-60*np.sin(np.pi*f)]; piece(im,t,al,Q-[90*(1-o),0],TH*(1-f)*1.05+17*f,cr,o)
    return np.clip(im,0,255).astype(np.uint8),q
UL=left()
if len(sys.argv)>5:
    for t in sys.argv[5:]: cv2.imwrite(f'{O}/v{float(t):05.2f}.jpg',draw(float(t))[0],[1,92])
else:
    K={}
    for n in range(A,B):
        im,q=draw(n/F); cv2.imwrite(f'{O}/{n:05d}.jpg',im,[1,97]); K[n]=[[round(float(v),2) for v in p] for p in q]
    json.dump(K,open(f'{O}/k{A:05d}.json','w'))
