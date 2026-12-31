# '노란 선' 편 바탕 1080x860 30fps — base.py <원본.mp4> <w/st.npy> <출력.mp4>
import sys,subprocess,cv2,numpy as np
SRC,ST,OUT=sys.argv[1:4]; L=np.load(ST,mmap_mode='r'); G=np.load(ST.replace('.npy','_g.npy')); fps=1/np.diff(G[:,0]).mean(); t0=G[0,0]
dis=cv2.DISOpticalFlow_create(cv2.DISOPTICAL_FLOW_PRESET_MEDIUM); C={}; yy,xx=np.mgrid[0:860,0:1080].astype(np.float32)
def at(t):                                   # 나무를 고정한 화면의 t 초(원본 시각) — 사이 장면은 움직임을 따라 채운다
    k=(t-t0)*fps; i=int(min(max(k,0),len(L)-1)); a=np.float32(k-i)
    if a<.02 or i+1>=len(L): return L[i]
    if a>.98: return L[i+1]
    if i not in C:
        C.clear(); g=[cv2.cvtColor(L[j],cv2.COLOR_BGR2GRAY) for j in (i,i+1)]; C[i]=(dis.calc(g[0],g[1],None),dis.calc(g[1],g[0],None))
    f,b=C[i]; A=cv2.remap(L[i],xx-a*f[...,0],yy-a*f[...,1],cv2.INTER_LINEAR); B=cv2.remap(L[i+1],xx-(1-a)*b[...,0],yy-(1-a)*b[...,1],cv2.INTER_LINEAR)
    return cv2.addWeighted(A,float(1-a),B,float(a),0)
def zoom(f,cx,cy,z):
    w,h=1080/z,860/z; x=min(max(cx-w/2,0),1080-w); y=min(max(cy-h/2,0),860-h)
    return cv2.warpAffine(f,np.array([[z,0,-x*z],[0,z,-y*z]]),(1080,860),flags=cv2.INTER_CUBIC)
raw={}
def rawf(t,x,y,w):                           # 원본(사람이 헬기에서 찍은 그대로) 자른 화면
    if not raw:
        c=cv2.VideoCapture(SRC); k=0
        while True:
            ok,f=c.read()
            if not ok: break
            raw[k]=f; k+=1
    f=raw[min(len(raw)-1,int(round(t*29.97)))]; h=int(w*860/1080); return cv2.resize(f[int(y):int(y)+h,int(x):int(x)+int(w)],(1080,860),interpolation=cv2.INTER_CUBIC)
S0,S1=5.47,9.45
def src(T):                                  # 만든 영상의 T 초 → 원본 시각
    if T<3.8: return 5.40+(T-1.8)*.035
    return S0+(T-3.8)*(S1-S0)/8.0
def frame(T):
    if T<1.8: return rawf(3.15+T,360+40*T,400,640)
    if T<11.8: return at(src(T))
    if T<14.6: return at(S0+(T-11.8)*1.32)
    if T<17.2: return zoom(at(src(6.3+(T-14.6)*.9)),330,400,1.75)
    if T<19.6:                                # 처음과 끝 — 선 둘레만 나란히
        a,b=at(src(4.2+(T-17.2)*.25)),at(src(11.2+(T-17.2)*.22)); q=np.zeros((860,1080,3),np.uint8); q[:,:536]=a[:,LX-268:LX+268]; q[:,544:]=b[:,LX-268:LX+268]; q[:,536:544]=255; return q
    if T<22.0: return zoom(at(src(7.0+(T-19.6)*.7)),330,400,1.75)
    if T<24.4: return at(8.9+(T-22.0)*.3)
    return at(9.15+(T-24.4)*.16)
LX=562
if __name__=='__main__':
    P=subprocess.Popen(['ffmpeg','-nostdin','-v','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s','1080x860','-r','30','-i','-','-c:v','libx264','-crf','13','-preset','veryfast','-pix_fmt','yuv420p',OUT],stdin=subprocess.PIPE)
    N=int(round(27.2*30))
    for i in range(N): P.stdin.write(np.ascontiguousarray(frame(i/30+1e-4)).tobytes())
    P.stdin.close(); print(P.wait(),N)
