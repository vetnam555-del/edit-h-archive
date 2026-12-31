# 선(기준 프레임 x=LX)을 넘는 때를 하나씩 보기
import sys,cv2,numpy as np
L=np.load('w/st.npy',mmap_mode='r'); G=np.load('w/st_g.npy'); T=[]
lx=lambda i:(577.0-G[i,5])*1.8
for i in range(0,len(L),5):
    f=L[i].copy(); x=int(lx(i)); cv2.line(f,(x,0),(x,860),(0,210,255),4); q=cv2.resize(f[:,200:900],(350,430),interpolation=cv2.INTER_AREA); cv2.putText(q,f'{G[i,0]:.2f}',(6,424),0,.8,(0,0,255),2); T.append(q)
while len(T)%7: T.append(np.zeros_like(T[0]))
cv2.imwrite('w/cross.jpg',np.vstack([np.hstack(T[i:i+7]) for i in range(0,len(T),7)]),[cv2.IMWRITE_JPEG_QUALITY,88]); print(len(T),'선 x',[round(lx(i)) for i in (0,40,80,len(L)-1)])
