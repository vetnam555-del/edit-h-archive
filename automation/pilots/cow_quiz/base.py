# '소에게 빗자루를 주면' 바탕 1080x860 30fps — 논문 영상(1920x1080)을 소를 따라가며 자른다: base.py <원본 폴더> <출력> <구간 번호>
import sys,subprocess,cv2,numpy as np
D,OUT,I=sys.argv[1],sys.argv[2],int(sys.argv[3]); W,H,F=1080,860,30
# (길이, 원본 초, 빠르기, 길 이름)
R=[(2.4,5.55,1,'A'),(3.2,7.95,1,'A'),(2.8,11.15,1.7,'A'),(4.2,15.91,1,'Z'),(2.0,20.11,1,'Z'),(3.4,97.62,1,'B'),(2.4,101.05,1,'E'),(2.5,24.95,1,'C'),(2.5,31.35,1,'D'),(.6,99.0,1,'K')]
# 원본 초 → 자를 가운데(x,y)와 너비. 사이는 부드럽게 잇는다
K=dict(A=[(5.3,960,560,1010),(6.3,975,560,1000),(8.3,1000,560,1000),(9.3,960,545,1000),(10.3,1000,540,1010),(11.3,1030,535,1030),(12.3,1000,525,1050),(13.3,1020,510,1060),(14.3,1120,500,1080),(15.3,1110,490,1080),(15.91,1040,480,1080)],
 Z=[(15.91,1040,480,1080),(16.6,990,470,1040),(17.6,940,455,1000),(18.6,930,440,960),(19.6,940,430,940),(21.3,890,425,950),(22.3,880,425,960)],
 B=[(97.6,985,585,1060),(99.5,985,585,1040),(102,960,575,1030),(104.7,945,575,1030)],
 E=[(101,1090,650,720),(103.5,1100,650,660)],K=[(98.9,965,590,1150),(99.7,965,590,1150)],
 C=[(24.9,960,470,1120),(25.6,1010,480,1200),(27.6,1010,480,1200)],D=[(31.3,820,470,1080),(34.0,850,460,1060)])
L,ss,sp,kn=R[I]; T0=sum(r[0] for r in R[:I]); n0,n1=round(T0*F),round((T0+L)*F); k=np.array(K[kn],float)
def path(t):                                                    # 한 결로 이어지게(코사인 보간)
    j=min(max(int(np.searchsorted(k[:,0],t))-1,0),len(k)-2); q=min(max((t-k[j,0])/(k[j+1,0]-k[j,0]),0),1); q=q*q*(3-2*q); return k[j,1:]*(1-q)+k[j+1,1:]*q
c=cv2.VideoCapture(f'{D}/z2.webm'); fps=c.get(cv2.CAP_PROP_FPS); i0=int(round(ss*fps)); c.set(cv2.CAP_PROP_POS_FRAMES,i0); G=[]
for _ in range(int(L*sp*fps)+4):
    ok,g=c.read()
    if not ok: break
    G.append(g)
p=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(F),'-i','-','-c:v','libx264','-crf','12','-preset','veryfast','-pix_fmt','yuv420p',OUT],stdin=subprocess.PIPE)
for n in range(n0,n1):
    t=(n-n0)/F; x=t*sp*fps; j=min(int(round(x)),len(G)-1); g=G[j]; cx,cy,w=np.mean([path(ss+(x/fps)+d) for d in(-.3,-.15,0,.15,.3)],axis=0); z=W/w; h=H/z
    cx=min(max(cx,w/2),1920-w/2); cy=min(max(cy,h/2),1080-h/2)
    o=cv2.warpAffine(g,np.array([[z,0,W/2-cx*z],[0,z,H/2-cy*z]],float),(W,H),flags=cv2.INTER_LANCZOS4)
    p.stdin.write(o.tobytes())
p.stdin.close(); p.wait(); print(I,n1-n0,'장')
