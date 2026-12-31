# '커피 내기 가위바위보' 바탕 1080x860 30fps — base.py <원본 폴더> <출력> <구간 번호>
import sys,subprocess,cv2,numpy as np
D,OUT=sys.argv[1:3]; dis=cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); yy,xx=np.mgrid[0:860,0:1080].astype(np.float32); sm=lambda q:(lambda p:p*p*(3-2*p))(min(1,max(0,q)))
class Clip:                                   # box: (x,y,w) 또는 두 개(처음→끝으로 천천히 당김). ss~se 초, 밝기·선명도 조금
    def __init__(s,f,ss,se,box,box2=None,sharp=0,gain=1.0,sat=1.0):
        c=cv2.VideoCapture(f'{D}/{f}'); fps=c.get(cv2.CAP_PROP_FPS); c.set(cv2.CAP_PROP_POS_FRAMES,int(ss*fps)); s.fps=fps; s.F=[]; n=int(np.ceil((se-ss)*fps))+2; box2=box2 or box
        for i in range(n):
            ok,g=c.read()
            if not ok: break
            q=sm(i/max(1,n-1)); x,y,w=[a+(b-a)*q for a,b in zip(box,box2)]; h=w*860/1080; z=1080/w
            g=cv2.warpAffine(g,np.array([[z,0,-x*z],[0,z,-y*z]]),(1080,860),flags=cv2.INTER_LANCZOS4 if z>1 else cv2.INTER_AREA,borderMode=cv2.BORDER_REFLECT)
            if sharp: g=cv2.addWeighted(g,1+sharp,cv2.GaussianBlur(g,(0,0),3),-sharp,0)
            if gain!=1 or sat!=1:
                v=cv2.cvtColor(g,cv2.COLOR_BGR2HSV).astype(np.float32); v[...,2]*=gain; v[...,1]*=sat; g=cv2.cvtColor(np.clip(v,0,255).astype(np.uint8),cv2.COLOR_HSV2BGR)
            s.F.append(g)
        s.fl={}
    def at(s,t):                              # t: 이 클립 안의 초
        k=min(max(t*s.fps,0),len(s.F)-1.001); i=int(k); a=np.float32(k-i)
        if a<.03: return s.F[i]
        if a>.97: return s.F[i+1]
        if i not in s.fl:
            s.fl.clear(); g=[cv2.cvtColor(s.F[j],cv2.COLOR_BGR2GRAY) for j in (i,i+1)]; s.fl[i]=(dis.calc(g[0],g[1],None),dis.calc(g[1],g[0],None))
        f,b=s.fl[i]; A=cv2.remap(s.F[i],xx-a*f[...,0],yy-a*f[...,1],cv2.INTER_LINEAR); B=cv2.remap(s.F[i+1],xx-(1-a)*b[...,0],yy-(1-a)*b[...,1],cv2.INTER_LINEAR)
        return cv2.addWeighted(A,float(1-a),B,float(a),0)
def mosaic(g,n):                              # 상대를 가리는 큰 네모칸
    h,w=g.shape[:2]; return cv2.resize(cv2.resize(g,(max(1,w//n),max(1,h//n)),interpolation=cv2.INTER_AREA),(w,h),interpolation=cv2.INTER_NEAREST)
def mos(c,N,ns):                              # 구호에 맞춰 네모칸이 서서히 작아진다(갑자기 바뀌면 화면이 끊겨 보인다)
    out=[]
    for i in range(N):
        g=c.at(i/30); q=[min(1,max(0,(i-k)/12)) for k in (20,38)]; m=mosaic(g,ns[0]).astype(np.float32)
        for n,u in zip(ns[1:],q):
            if u>0: m=m*(1-u)+mosaic(g,n).astype(np.float32)*u
        out.append(m.astype(np.uint8))
    return out
crab=lambda a,b,p=(400,0,1356),q=None: Clip('crab2.mp4',a,b,p,q or p,sharp=.15,gain=1.05)
isl=lambda a,b: Clip('isl.mp4',a,b,(ISL(a)),(ISL(b)),gain=1.1,sat=1.1)
def ISL(t):                                   # 섬이 멀어지는 만큼 당겨서 봉우리를 같은 자리에 둔다(3840 기준을 1920 으로)
    u=min(1,max(0,(t-1)/8.5)); w=1390-330*u; return (485+175*u,-90+92*u,w)
gek=lambda a,b,p=(420,270,640),q=None: Clip('gecko.mp4',a,b,p,q or p,sharp=.35)
R=[(0,3.6),(3.6,7.1),(7.1,9.2),(9.2,12.7),(12.7,14.8),(14.8,18.3),(18.3,21.5),(21.5,24.5),(24.5,25.1)]
def part(k):
    a,b=R[k]; N=int(round(b*30))-int(round(a*30)); d=b-a
    if k==0: c=crab(8.55,12.4); return [c.at(i/30*1.03) for i in range(N)]   # 8.47초에 카메라가 툭 흔들려서 그 뒤부터
    if k==1: c=crab(12.25,16.0,(400,0,1356),(560,130,960)); return [c.at(i/30*1.0) for i in range(N)]
    if k==2: c=isl(3.0,5.3); return mos(c,N,(216,172,135))
    if k==3: c=isl(5.1,8.8); return [c.at(i/30) for i in range(N)]
    if k==4: c=gek(0.2,2.5,(300,180,760)); return mos(c,N,(135,108,90))
    if k==5: c=gek(2.3,5.9,(420,270,640),(400,300,520)); return [c.at(i/30) for i in range(N)]
    if k==6:                                    # 셋을 나란히
        A=Clip('crab2.mp4',13.0,16.3,(640,250,940),sharp=.2,gain=1.05); B=isl(6.0,9.3); C=gek(3.0,6.4,(330,330,560)); out=[]
        for i in range(N):
            o=np.full((860,1080,3),255,np.uint8)
            for j,(c,x) in enumerate(((A,120),(B,362),(C,305))): o[:,j*362:j*362+356]=c.at(i/30)[:,x:x+356]
            out.append(o)
        return out
    if k==7: c=Clip('isl.mp4',6.0,9.2,(ISL(6)[0],ISL(6)[1]-150,ISL(6)[2]),(ISL(9.2)[0],ISL(9.2)[1]-150,ISL(9.2)[2]),gain=1.1,sat=1.1); return [c.at(i/30) for i in range(N)]
    c=Clip('crab2.mp4',14.0,14.8,(588,150,900),sharp=.25,gain=1.08); return [c.at(i/30) for i in range(N)]
K=int(sys.argv[3]); P=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s','1080x860','-r','30','-i','-','-c:v','libx264','-crf','13','-preset','veryfast','-pix_fmt','yuv420p',OUT],stdin=subprocess.PIPE); F=part(K)
for f in F: P.stdin.write(np.ascontiguousarray(f).tobytes())
P.stdin.close(); print(K,P.wait(),len(F))
