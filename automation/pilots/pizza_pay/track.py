# 피자 윗면을 프레임마다 따라가 네 모서리 자리를 구한다: track.py <프레임 폴더> <기준 번호> <출력 npy> 모서리(왼뒤 오뒤 오앞 왼앞: x,y …)
import cv2,sys,numpy as np,glob,os
from concurrent.futures import ProcessPoolExecutor
F,REF,OUT=sys.argv[1],int(sys.argv[2]),sys.argv[3]; C=np.float32([float(v) for v in sys.argv[4:12]]).reshape(4,2); cv2.setNumThreads(1)
fs=sorted(glob.glob(F+'/p*.jpg')); ref=cv2.imread(f'{F}/p{REF:03d}.jpg',0); m=np.zeros_like(ref); cv2.fillConvexPoly(m,C.astype(int),255); m=cv2.erode(m,np.ones((9,9)))
s=cv2.SIFT_create(4000,contrastThreshold=.02); kr,dr=s.detectAndCompute(ref,m)
def one(f):
    g=cv2.imread(f,0); k,d=s.detectAndCompute(g,None); mt=cv2.BFMatcher().knnMatch(dr,d,k=2); ok=[a for a,b in mt if a.distance<.72*b.distance]
    if len(ok)<20: return None
    H,q=cv2.findHomography(np.float32([kr[a.queryIdx].pt for a in ok]),np.float32([k[a.trainIdx].pt for a in ok]),cv2.USAC_MAGSAC,3.0,maxIters=5000,confidence=.999)
    if H is None: return None
    return cv2.perspectiveTransform(C[None],H)[0],int(q.sum()),len(ok)
if __name__=='__main__':
    with ProcessPoolExecutor(4) as ex: r=list(ex.map(one,fs,chunksize=8))
    P=np.full((len(fs),4,2),np.nan,np.float32)
    for i,x in enumerate(r):
        if x: P[i]=x[0]
    np.save(OUT,P); print('프레임',len(fs),'놓친 것',[i+1 for i,x in enumerate(r) if x is None][:40]); print('맞은 점',[x[1] if x else 0 for x in r][::12])
    for i in range(0,len(fs),14): print(i+1,P[i].round().tolist())
