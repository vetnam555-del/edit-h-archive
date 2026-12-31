# '하품 참기' 바탕 1080x860 30fps — base.py <원본 폴더> <출력>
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
hook=lambda: Clip('hog.mp4',.5,2.2,(60,0,1300),(120,30,1150),gain=1.14)
hog=lambda: Clip('hog.mp4',2.2,5.75,(90,0,1240),(170,50,1040),gain=1.14)
pig=lambda: Clip('pig.mp4',6.25,8.5,(66,4,440),(84,14,380),sharp=.45)
ele=lambda: Clip('asia.mp4',17.5,22.75,(470,0,770),(480,0,730),sharp=.15,gain=1.12)
gel=lambda: Clip('gel.mp4',7.75,9.45,(196,300,500),(226,322,450),sharp=.3)
fem=lambda: Clip('gel.mp4',1.45,2.3,(575,95,455),(600,110,415),sharp=.3)
aft=lambda: Clip('hog.mp4',5.75,8.6,(170,50,1040),(260,60,940),gain=1.14)
cov=lambda: Clip('hog.mp4',3.02,3.3,(60,20,1120),gain=1.16)
SEG=[(0,2.0,hook,.85),(2.0,6.0,hog,.8875),(6.0,9.7,pig,.6),(9.7,14.0,ele,1.22),(14.0,18.2,gel,.4),(18.2,22.2,None,0),(22.2,25.0,aft,.6),(25.0,27.2,fem,.35),(27.2,27.8,cov,.2)]
if __name__=='__main__':
    K=int(sys.argv[3]); SEG=[SEG[K]]            # 한 구간씩 — 네 개를 동시에 돌린다
    P=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s','1080x860','-r','30','-i','-','-c:v','libx264','-crf','13','-preset','veryfast','-pix_fmt','yuv420p',OUT],stdin=subprocess.PIPE); n=0
    for a,b,mk,r in SEG:
        N=int(round(b*30))-int(round(a*30))
        if mk: C=mk(); fr=(C.at(i/30*r) for i in range(N))
        else:
            Q=[(hog(),.3,2.75),(pig(),.35,1.85),(ele(),1.4,3.7),(gel(),.15,1.5)]           # 네 마리가 같은 때 입을 벌린다: (클립, 시작, 길이)
            def grid(i):
                o=np.full((860,1080,3),255,np.uint8); q=i/30/4.0
                for j,(c,s0,L) in enumerate(Q):
                    f=cv2.resize(c.at(s0+L*q),(536,427),interpolation=cv2.INTER_AREA); x,y=(j%2)*544,(j//2)*433; o[y:y+427,x:x+536]=f
                return o
            fr=(grid(i) for i in range(N))
        for f in fr: P.stdin.write(np.ascontiguousarray(f).tobytes()); n+=1
    P.stdin.close(); print(P.wait(),n)
