# '세차장 문제' 바탕 1080x860 30fps — 1964년 장난감 세차장 광고(4:3)를 장면마다 잘라 붙인다: base.py <원본 폴더> <출력> <구간 번호>
import sys,subprocess,cv2,numpy as np
D,OUT,I=sys.argv[1],sys.argv[2],int(sys.argv[3]); W,H,F=1080,860,30
# (길이, 원본 초, 빠르기, 어둡게 0~1)
R=[(2.7,3.5,.96,0),(4.0,19.62,.79,0),(3.1,10.0,1,.76),(1.4,45.66,.95,.76),(1.6,48.87,.85,0),(1.1,28.2,1,0),(2.8,22.85,1.05,0),(1.5,36.27,.98,0),(2.1,52.0,.95,0),(2.2,16.32,.73,0),(1.8,37.8,.74,.18),(2.5,39.28,.66,.18),(.6,21.9,1,0)]
L,ss,sp,dk=R[I]; T0=sum(r[0] for r in R[:I]); n0,n1=round(T0*F),round((T0+L)*F)
c=cv2.VideoCapture(f'{D}/toy.mp4'); fps=c.get(cv2.CAP_PROP_FPS); i0=int(round(ss*fps)); c.set(cv2.CAP_PROP_POS_FRAMES,i0); G=[]
for _ in range(int(L*sp*fps)+4):
    ok,g=c.read()
    if not ok: break
    G.append(g)
p=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r',str(F),'-i','-','-c:v','libx264','-crf','12','-preset','veryfast','-pix_fmt','yuv420p',OUT],stdin=subprocess.PIPE)
for n in range(n0,n1):
    t=(n-n0)/F; x=t*sp*fps; k=min(int(x),len(G)-1); a=x-int(x); g=G[k]
    if sp<.97 and k+1<len(G) and a>.02: g=cv2.addWeighted(G[k],1-a,G[k+1],a,0)          # 늦춘 장면은 두 장을 섞어 부드럽게
    s=1+.012*t; w=600/s; z=W/w; cx,cy=356,239
    o=cv2.warpAffine(g,np.array([[z,0,W/2-cx*z],[0,z,H/2-cy*z]],float),(W,H),flags=cv2.INTER_LANCZOS4)
    b=cv2.GaussianBlur(o,(0,0),2.2); o=cv2.addWeighted(o,1.55,b,-.55,0)                    # 옛 화면이라 살짝 또렷하게
    if dk: o=(o*(1-dk)).astype(np.uint8)
    p.stdin.write(o.tobytes())
p.stdin.close(); p.wait(); print(I,n1-n0,'장')
