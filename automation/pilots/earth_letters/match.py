# 나사 글자 그림이 실제 위성사진의 어디에, 몇 도 돌아가 있는지 찾는다
import cv2,numpy as np,sys
def g(im): 
    a=cv2.cvtColor(im,cv2.COLOR_BGR2GRAY); return cv2.createCLAHE(3,(8,8)).apply(a)
sift=cv2.SIFT_create(6000,contrastThreshold=.01)
for tile,caps in (('p_1',['p1_12.5','p1_11.5','p1_10.5','p1_9.5','p1_8.5']),('k_0',['k_10.5','k_9.5','k_8.5','k_7.5'])):
    T=cv2.imread(f'n/im/{tile}.jpg'); best=None
    for c in caps:
        C=cv2.imread(f'z/{c}.png')
        if C is None: continue
        for inv in (0,1):
            a=g(T); a=255-a if inv else a; k1,d1=sift.detectAndCompute(a,None); k2,d2=sift.detectAndCompute(g(C),None)
            m=[x for x,y in cv2.BFMatcher().knnMatch(d1,d2,k=2) if x.distance<.8*y.distance]
            if len(m)<6: continue
            M,ok=cv2.estimateAffinePartial2D(np.float32([k1[x.queryIdx].pt for x in m]),np.float32([k2[x.trainIdx].pt for x in m]),method=cv2.RANSAC,ransacReprojThreshold=4,maxIters=8000)
            if M is None: continue
            s=float(np.hypot(M[0,0],M[1,0])); r=float(np.degrees(np.arctan2(M[1,0],M[0,0]))); ctr=M@np.array([T.shape[1]/2,T.shape[0]/2,1])
            q=(int(ok.sum()),len(m),c,inv,round(s,3),round(r,1),[round(float(v)) for v in ctr])
            if best is None or q[0]>best[0]: best=q
    print(tile,T.shape[:2],best)
