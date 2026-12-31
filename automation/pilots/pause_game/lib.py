import os,cv2,numpy as np
K=os.environ.get('GAME_DIR','.')+'/'; M=K+'kp/m4k.mp4'; B=K+'kp/b4k.mp4'; E=K+'src/bang4k.mp4'
W,H,F=1080,860,30
def frames(v,a,b):
    c=cv2.VideoCapture(v); c.set(1,a); r=[]
    for _ in range(a,b):
        ok,f=c.read()
        if not ok: break
        r.append(f)
    return r
def streak(v,n,p0,p1,wid=15,k=2,before=False):
    """n 번째 장면에만 있는 줄을 떼어 낸다. p0=시작, p1=끝(4K 좌표). → (층 int16, 진행 0~1 지도, x0,y0)"""
    fs=frames(v,n-5,n+1) if before else frames(v,n-k,n+k+1); at=5 if before else k; f=fs[at].astype(np.int16); nb=np.maximum.reduce([cv2.dilate(x,np.ones((3,3),np.uint8)) for i,x in enumerate(fs) if i!=at and not (before and i>2)]).astype(np.int16)
    d=np.clip(f-nb-4,0,255); pad=60; x0,x1=int(max(min(p0[0],p1[0])-pad,0)),int(min(max(p0[0],p1[0])+pad,3840)); y0,y1=int(max(min(p0[1],p1[1])-pad,0)),int(min(max(p0[1],p1[1])+pad,2160))
    yy,xx=np.mgrid[y0:y1,x0:x1].astype(np.float32); v0=np.array(p1,float)-np.array(p0,float); L=np.hypot(*v0); u=v0/L; s=((xx-p0[0])*u[0]+(yy-p0[1])*u[1])/L; q=np.abs((xx-p0[0])*u[1]-(yy-p0[1])*u[0])
    m=np.clip((wid*1.7-q)/(wid*.7),0,1)*np.clip((s+.10)/.05,0,1)*np.clip((1.10-s)/.05,0,1)
    return d[y0:y1,x0:x1]*m[...,None],s,x0,y0
def crop(f,x,y,w,ow=W,oh=H):
    h=w*oh/ow; Mx=np.float32([[ow/w,0,-x*ow/w],[0,oh/h,-y*oh/h]])
    if w>ow*1.35: f=cv2.GaussianBlur(f,(0,0),.32*w/ow)
    return cv2.warpAffine(f,Mx,(ow,oh),flags=cv2.INTER_LINEAR if w>ow else cv2.INTER_CUBIC)
def layer(S,x,y,w,ow=W,oh=H):
    """떼어 낸 줄을 자른 화면에 맞춰 옮긴다 → (층, 진행 지도)"""
    d,s,x0,y0=S; k=ow/w; Mx=np.float32([[k,0,(x0-x)*k],[0,k,(y0-y)*k]]); 
    dd=cv2.GaussianBlur(d.astype(np.float32),(0,0),.4) if k<.8 else d.astype(np.float32)
    return cv2.warpAffine(dd,Mx,(ow,oh),flags=cv2.INTER_LINEAR),cv2.warpAffine(s,Mx,(ow,oh),flags=cv2.INTER_LINEAR,borderValue=9.)
G=(np.clip((np.arange(256)/255.)**.80*1.20-.035,0,1)*255)
def grade(f):
    g=G[f] if f.dtype==np.uint8 else np.interp(f,np.arange(256),G); m=g.mean(2,keepdims=True); return np.clip(m+(g-m)*1.28,0,255)
png=lambda n:cv2.imread(K+'g/'+n+'.png',cv2.IMREAD_UNCHANGED)
def put(im,L,cx,cy,sc=1.,a=1.):
    if sc!=1: L=cv2.resize(L,None,fx=sc,fy=sc,interpolation=cv2.INTER_AREA)
    h,w=L.shape[:2]; x,y=int(cx-w/2),int(cy-h/2); x0,y0=max(x,0),max(y,0); x1,y1=min(x+w,im.shape[1]),min(y+h,im.shape[0])
    if x1<=x0 or y1<=y0: return
    l=L[y0-y:y1-y,x0-x:x1-x]; k=l[:,:,3:]/255.*a; im[y0:y1,x0:x1]=im[y0:y1,x0:x1]*(1-k)+l[:,:,:3]*k
def lit(im,D,s,u,gain=1.5,a=1.,tail=9.):
    """u=머리가 간 거리(0~1.1). 머리 뒤쪽만 보이고 머리는 더 밝다"""
    m=np.clip((u-s)/.05,0,1)*np.clip(1-(u-s)/tail,0,1); head=np.exp(-((s-u)/.045)**2)*(u<1.02); return np.clip(im+D*((m*gain+head*1.2)*a)[...,None],0,255)
