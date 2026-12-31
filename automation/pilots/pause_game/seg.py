import sys,subprocess
from lib import *
name=sys.argv[1]; X0,X1,YT=120,880,742
STAR,PAUSE=png('star'),png('pause')
def write(fr,out):
    p=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r','30','-i','-','-c:v','libx264','-preset','veryfast','-crf','13','-pix_fmt','yuv420p',out],stdin=subprocess.PIPE); n=0
    for f in fr: p.stdin.write(np.clip(f,0,255).astype(np.uint8).tobytes()); n+=1
    p.stdin.close(); p.wait(); print(out,n,n/30)
def tone(im,cool):
    g=grade(im).astype(np.float32); return np.clip((g*np.float32([1.30,1.04,.90]) if cool else g*np.float32([1.05,1.02,1.04]))*1.08,0,255)
class Sky:
    """원본 장면을 잘라 두고, 소수 번호로 이어 부드럽게 흐르게"""
    def __init__(s,v,a,b,c,skip=(),z=1.07):
        x,y,w=c; s.c,s.z,s.cool=c,z,v!=E; s.w,s.h=int(W*z),int(H*z); f=frames(v,a,b); s.k=[a+i for i in range(len(f)) if a+i not in skip]; s.f=[crop(f[k-a],x,y,w,s.w,s.h) for k in s.k]
    def at(s,p,zoom=1.,ax=.5,ay=.5):
        p=min(max(p,s.k[0]),s.k[-1]-1e-3); i=int(np.searchsorted(s.k,p,side='right'))-1; j=min(i+1,len(s.k)-1); u=(p-s.k[i])/max(s.k[j]-s.k[i],1); im=cv2.addWeighted(s.f[i],1-u,s.f[j],u,0) if u>.02 else s.f[i]
        w=s.w/(s.z)/zoom*s.z; h=w*H/W; return tone(cv2.warpAffine(im,np.float32([[W/w,0,-(s.w-w)*ax*W/w],[0,H/h,-(s.h-h)*ay*H/h]]),(W,H),flags=cv2.INTER_AREA if w>W else cv2.INTER_LINEAR),s.cool)
def zmap(P,zoom,ax=.5,ay=.5):
    """층도 화면과 같은 만큼 키운다"""
    A,s=P; w,h=W/zoom,H/zoom; Mx=np.float32([[zoom,0,-(W-w)*ax*zoom],[0,zoom,-(H-h)*ay*zoom]]); return cv2.warpAffine(A,Mx,(W,H)),cv2.warpAffine(s,Mx,(W,H),borderValue=9.)
def track(im,u,hot=0.,miss=False):
    """타이밍 줄 — 점이 별에 닿는 순간이 멈출 때"""
    x=int(X0+(X1-X0)*min(max(u,0),1)); ov=im.copy(); cv2.line(ov,(X0,YT),(X1,YT),(0,0,0),26,cv2.LINE_AA); cv2.line(ov,(X0,YT),(X1,YT),(255,255,255),10,cv2.LINE_AA); im[:]=im*.45+ov*.55
    if u>0: cv2.line(im,(X0,YT),(x,YT),(59,217,255),12,cv2.LINE_AA)
    for q in (1/3,2/3): cv2.circle(im,(int(X0+(X1-X0)*q),YT),13,(59,217,255) if u>=q else (255,255,255),-1,cv2.LINE_AA)
    put(im,STAR,X1,YT-4,1.+.45*hot,.38 if miss else 1.)
    if 0<u<1: cv2.circle(im,(x,YT),25,(255,255,255),-1,cv2.LINE_AA); cv2.circle(im,(x,YT),17,(51,82,255),-1,cv2.LINE_AA)
def ring(im,cx,cy,u):
    if 0<=u<1:
        o=im.copy(); cv2.circle(o,(cx,cy),int(30+120*u),(255,255,255),int(14*(1-u))+2,cv2.LINE_AA); im[:]=im*(u*.9)+o*(1-u*.9)
ease=lambda u:(lambda v:v*v*(3-2*v))(min(1,max(0,u)))
def rnd(T,hit,fall,win,go,sky,p_of,S,c,card,cxy,t0,gain=1.7,sc=.86):
    """한 단계. fall=별이 떨어지는 장면 수, win=그 뒤 복이 보이는 장면 수(톡 친 뒤 멈추기까지 조금 늦어서), go=줄이 움직이기 시작하는 때"""
    P=layer(S,*c); C=png(card); N=int(round(T*30)); h=int(round(hit*30))
    for i in range(N):
        t=i/30; zo=1+.045*ease(t/hit); im=sky.at(p_of(t),zo); D,s=zmap(P,zo); j=i-h
        if j>=0:
            u=min(1.15,(j+1)/fall*1.15); a=1. if j<fall+win+3 else max(0,1-(j-fall-win-3)/9); im=lit(im,cv2.dilate(D,np.ones((2,2),np.uint8)) if a>0 else D,s,u,gain,a) if a>0 else im
        track(im,(t-go)/(hit-go),hot=1. if 0<=j<fall+win else 0.,miss=j>=fall+win)
        if fall<=j<fall+win: put(im,C,*cxy,sc)
        yield im
if name=='hook':
    c=(1610,400,1290); sky=Sky(E,112,127,c); S=streak(E,128,(2345,560),(2512,1190),before=True); P=layer(S,*c); C=png('c0')
    def g():
        for i in range(84):
            t=i/30; zo=1+.05*t/2.8; im=sky.at(113+t*4.2,zo); D,s=zmap(P,zo); im=lit(im,D,s,.35+i/9.,2.0)
            if t>=.55: im*=1-.28*ease((t-.55)/.15)
            ring(im,400,400,(t-.5)/.5); ring(im,400,400,(t-.62)/.5)
            if .6<=t<1.42: put(im,PAUSE,400,400,.7+.3*ease((t-.6)/.12),min(1,(1.42-t)/.12))
            if t>=1.38: e=ease((t-1.38)/.18); put(im,C,350,395,.62+.30*e,e)
            yield im
    write(g(),'s0.mp4')
if name=='r1':
    c=(60,330,1560); sky=Sky(B,24,127,c,skip=(112,)); S=streak(B,112,(1126,752),(440,950)); hit=3.4
    write(rnd(5.0,hit,6,18,1.0,sky,lambda t:112+(t-hit)*22 if t<hit else 113+(t-hit)*8,S,c,'c1',(640,560),0,gain=2.3),'s1.mp4')
if name=='r2':
    c=(0,900,1560); sky=Sky(M,450,590,c,skip=(517,549,553)); S=streak(M,553,(414,1410),(56,1774),wid=20); hit=3.3
    write(rnd(4.6,hit,3,9,1.1,sky,lambda t:553+(t-hit)*28 if t<hit else 554+(t-hit)*20,S,c,'c2',(560,330),0,gain=1.5),'s2.mp4')
if name=='r3':
    c=(1330,340,1600); sky=Sky(E,111,152,c,skip=(127,128)); S=streak(E,128,(2345,560),(2512,1190),before=True); hit=3.5
    write(rnd(4.9,hit,3,3,1.4,sky,lambda t:111+(t/hit)*15 if t<hit else 129+(t-hit)*14,S,c,'c3',(350,350),0,gain=2.0),'s3.mp4')
if name=='rep':
    def one(sky,S,c,T,p,gain,back=None):
        P=layer(S,*c)
        for i in range(int(round(T*30))):
            t=i/30; zo=1+.06*t/T; im=sky.at(p(t),zo); D,s=zmap(P,zo); u=(t-.12)/.62*1.15; a=1 if t<.95 else max(0,1-(t-.95)/.4); yield lit(im,D,s,min(u,1.15),gain,a) if a>0 else im
    def g():
        c=(60,330,1560); yield from one(Sky(B,96,127,c,skip=(112,)),streak(B,112,(1126,752),(440,950)),c,1.3,lambda t:97+t*20,1.8)
        c=(0,900,1560); yield from one(Sky(M,535,575,c,skip=(549,553)),streak(M,553,(414,1410),(56,1774),wid=20),c,1.3,lambda t:537+t*24,1.6)
        c=(1610,400,1290); yield from one(Sky(E,118,150,c,skip=(127,128)),streak(E,128,(2345,560),(2512,1190),before=True),c,1.5,lambda t:119+t*10 if t<.75 else 129+(t-.75)*16,2.0)
    write(g(),'s4.mp4')
if name=='all':
    L=[(714,54,258,270,48,-9),(553,36,706,182,168,-43),(549,418,958,68,122,-63),(389,158,590,80,84,-47),(784,1694,530,102,52,26),(612,1570,860,58,78,54),(106,426,794,34,90,-72),(361,1258,752,30,84,72),(873,378,168,80,18,9),(94,1632,730,34,72,66),(215,684,420,26,76,-74),(718,98,1026,56,54,-45),(91,430,676,28,72,-71),(404,166,852,20,64,-76),(811,1728,278,64,10,4),(796,200,850,48,40,-39),(517,610,550,28,44,-60),(640,1424,318,44,28,29)]
    ST=[]
    for n,x,y,w,h,a in L:
        q=[(x,y+h),(x+w,y)] if a<0 else [(x,y),(x+w,y+h)]; q.sort(key=lambda o:np.hypot(o[0]-850,o[1]-150)); a0,a1=[np.array(o,float)*2 for o in q]; d=a1-a0; ST.append(streak(M,n,tuple(a0-d*.08),tuple(a1+d*.05),wid=13))
    print('모은 별똥별',len(ST),[int(s[0].max()) for s in ST])
    bad={n for n,*_ in L}; T=5.8; w=2712; order=sorted(range(18),key=lambda i:ST[i][2]); vid=cv2.VideoCapture(M); vid.set(1,400); src=399
    def g():
        global src
        last=None
        for i in range(int(T*30)):
            t=i/30; want=400+int(t*30*.9)
            while src<want:
                ok,f=vid.read(); src+=1
                if src not in bad: last=f
            x=(3840-w)*ease((t-.2)/4.6); im=tone(crop(last,x,0,w),True)
            for r,k in enumerate(order):
                t1=.25+r*.155; u=(t-t1)/.22*1.15
                if u<=0: continue
                D,s=layer(ST[k],x,0,w); D=cv2.dilate(D,np.ones((2,2),np.uint8)); im=lit(im,D,s,min(u,1.15),2.6)
            if i==int(T*30)-1: cv2.imwrite('last.png',np.clip(im,0,255).astype(np.uint8))
            yield im
    write(g(),'s5.mp4')
if name=='cover':
    c=(0,900,1560); f=frames(M,554,555)[0]; im=tone(crop(f,*c),True); D,s=layer(streak(M,553,(414,1410),(56,1774),wid=20),*c); im=lit(im,D,s,1.15,1.9); put(im,png('c0'),560,310,.86)
    cv2.imwrite('cover.png',np.clip(im,0,255).astype(np.uint8)); write((im for _ in range(30)),'s6.mp4')
