# '치면 경보가 울리는 글자' 바탕 1080x860 30fps — base.py <원본 폴더> <출력> <구간 번호>
import sys,subprocess,cv2,numpy as np
D,OUT,I=sys.argv[1],sys.argv[2],int(sys.argv[3]); W,H,F=1080,860,30; BG=(0,5,0)
class Src:                                    # 원본을 앞에서부터 읽는다(25fps → 30fps, 가까운 장)
    def __init__(s,ss): s.c=cv2.VideoCapture(f'{D}/jw.mp4'); s.fps=s.c.get(cv2.CAP_PROP_FPS); s.i0=int(round(ss*s.fps)); s.c.set(cv2.CAP_PROP_POS_FRAMES,s.i0); s.k=-1; s.g=None
    def at(s,t):
        n=int(t*s.fps+1e-6)
        while s.k<n:
            ok,g=s.c.read()
            if not ok: break
            s.g=g; s.k+=1
        return s.g
ZOOM=lambda i,t: 1+.014*t if i in (0,3,4,5,6) else 1
def near(b,s): x,y,w=b; h=w*H/W; return (x+(w-w/s)/2,y+(h-h/s)/2,w/s)
def crop(g,b): x,y,w=b; z=W/w; return cv2.warpAffine(g,np.array([[z,0,-x*z],[0,z,-y*z]],float),(W,H),flags=cv2.INTER_LANCZOS4 if z>1 else cv2.INTER_AREA,borderMode=cv2.BORDER_CONSTANT,borderValue=BG)
yy,xx=np.mgrid[0:H,0:W].astype(np.float32)
def pip(o,g,face,q,c=(172,742),r=80):         # 발표자 얼굴 동그라미 — q: 0→1 나타나기
    q=max(0,min(1,q)); q=q*q*(3-2*q); r=r*q
    if r<4: return o
    fx,fy,fw=face; z=2*r/fw; p=cv2.warpAffine(g,np.array([[z,0,c[0]-fx*z],[0,z,c[1]-fy*z]],float),(W,H),flags=cv2.INTER_AREA)
    d=np.hypot(xx-c[0],yy-c[1]); a=np.clip(r-d+.5,0,1)[...,None]; ring=np.clip(r+6-d+.5,0,1)[...,None]
    return (o*(1-ring)+255*ring*(1-a)+p*a).astype(np.uint8)
# (길이, 원본 초, 자르기, [발표자 (원본 초, 나타나는 때, 사라지는 때, 얼굴)])
P1=(1655,475,430); P2=(1690,560,330)
R=[(3.0,514.0,(60,128,900),[]),(5.4,None,None,[]),(9.6,563.6,(-25,20,1640),[(575.62,2.6,5.7,P1),(631.88,6.6,9.6,P1)]),(2.6,632.7,(255,330,1120),[]),(5.1,646.9,(-14,118,1131),[(646.9,0,5.1,P1)]),(2.0,1521.1,(60,150,840),[(1521.1,0,2.0,P2)]),(2.0,1523.1,(870,240,600),[(1523.1,-1,2.0,P2)]),(.6,None,None,[])]
L,ss,box,ps=R[I]; T0=sum(r[0] for r in R[:I]); n0,n1=round(T0*F),round((T0+L)*F)
p=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(F),'-i','-','-c:v','libx264','-crf','12','-preset','veryfast','-pix_fmt','yuv420p',OUT],stdin=subprocess.PIPE)
if ss is None: g=np.zeros((H,W,3),np.uint8); g[:]=(58,33,18) if I==1 else BG
else: s=Src(ss); still=crop(s.at(0),box) if I==2 else None      # 자판 화면은 한 장으로 멈춰 두고 위에 글자를 친다
q=[(Src(a),b,c,f) for a,b,c,f in ps]
for n in range(n0,n1):
    t=(n-n0)/F
    if ss is not None: g=still.copy() if I==2 else crop(s.at(t),near(box,ZOOM(I,t)))
    for v,b,c,f in q:
        if max(b,0)-.001<=t<=c: g=pip(g,v.at(t-max(b,0)),f,min((t-b)*5,(c-t)*5 if I==2 and c<L else 1))
    p.stdin.write(g.tobytes())
p.stdin.close(); p.wait(); print(I,n1-n0,'장')
