# 나무를 고정한 1080x860 화면(천천히 옆으로 움직임): crop.py <영상> <cam.npz> <출력.npy>
import sys,cv2,numpy as np
v,n,o=sys.argv[1:4]; d=np.load(n); M=d['M']; fps=float(d['fps']); T0=8.2; k0=int(round(T0*fps)); W=600; H=W*860/1080; s=1080/W; Y=430
A0,B0=5.2,9.62; ka,kb=int(round(A0*fps)),int(round(B0*fps)); TX=752.0                       # 기준 프레임에서 나무 줄기 x
sm=lambda q:q*q*(3-2*q); frac=lambda t:.80
c=cv2.VideoCapture(v); L=[]; k=0; G=[]
while k<=kb:
    ok,f=c.read()
    if not ok: break
    if k>=ka:
        t=k/fps; X=TX-frac(t)*W; Q=np.array([[1/s,0,X],[0,1/s,Y],[0,0,1]]); A=np.linalg.inv(M[k])@M[k0]@Q
        p=A@np.array([[0,1080,0,1080],[0,0,860,860],[1,1,1,1]]); G.append((t,p[0].min(),p[0].max(),p[1].min(),p[1].max(),X))
        L.append(cv2.warpAffine(f,A[:2],(1080,860),flags=cv2.INTER_CUBIC|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_CONSTANT))
    k+=1
L=np.array(L); np.save(o,L); G=np.array(G); np.save(o.replace('.npy','_g.npy'),G); print(L.shape,round(fps,3),'x',G[:,1].min().round(),G[:,2].max().round(),'y',G[:,3].min().round(),G[:,4].max().round())
ix=np.linspace(0,len(L)-1,12).astype(int); T=[]
for i in ix:
    q=cv2.resize(L[i],(630,502),interpolation=cv2.INTER_AREA); cv2.putText(q,f'{G[i,0]:.2f}',(8,28),0,.9,(0,0,255),2); T.append(q)
cv2.imwrite(o.replace('.npy','.jpg'),np.vstack([np.hstack(T[i:i+3]) for i in range(0,12,3)]),[cv2.IMWRITE_JPEG_QUALITY,88])
