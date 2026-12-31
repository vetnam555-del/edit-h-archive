# 우주에서 한 자리로 내려가며 글자가 바로 서게 돌리는 화면: zoom.py <이름> <길이초> [시험]
import cv2,numpy as np,sys,glob,os,subprocess
W,H,F=1080,860,1.62
P=dict(zero=('0_0',10.5,1.43,-43.6,(544,425)),two=('2_2',10.5,1.117,112.9,(539,415)),k=('k_0',9.5,2.32,117.0,(535,492)),l=('l_0',12.5,.572,17.3,(553,429)),
       p1=('p_1',10.5,1.804,-.1,(578,497)),c=('c_0',12.5,1.633,-42.1,(512,465)),j=('j_0',9.5,1.185,19.5,(508,413)))
name,du=sys.argv[1],float(sys.argv[2]); test=len(sys.argv)>3
tile,zc,s,r,c=P[name]; zf=zc+np.log2(F/s); IN=1.2
lv=sorted((float(os.path.basename(f).split('_')[1][:-4]),f) for f in glob.glob(f'z/{name}_*.png')); L=[(z,cv2.imread(f).astype(np.float32)) for z,f in lv]
off=np.array([c[0]-540,c[1]-430.]); yy,xx=np.mgrid[0:H,0:W]; m=np.minimum(np.minimum(xx,W-1-xx),np.minimum(yy,H-1-yy)).astype(np.float32); FE=np.clip(m/90,0,1)[...,None]
ez=lambda u:4*u**3 if u<.5 else 1-(-2*u+2)**3/2
def frame(z,rot):
    a=np.radians(rot); out=None
    for k,im in L:
        if k>z+1: break
        q=2**(z-k); ck=np.array([540,430])+off*2**(k-zc); R=np.array([[np.cos(a),-np.sin(a)],[np.sin(a),np.cos(a)]])*q; t=np.array([540,430])-R@ck; M=np.hstack([R,t[:,None]]).astype(np.float32)
        if out is not None and k<z-3: continue
        src=im if q>=.72 else cv2.GaussianBlur(im,(0,0),.55/q*.7)
        w=cv2.warpAffine(src,M,(W,H),flags=cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE if out is None else cv2.BORDER_CONSTANT)
        if out is None: out=w; continue
        al=cv2.warpAffine(FE,M,(W,H),flags=cv2.INTER_LINEAR)[...,None]*(1 if k<=z else 1-(k-z)); out=out*(1-al)+w*al
    return out
z0=L[0][0]+.02; n=int(round(du*30)); T=cv2.imread(f'n/im/{tile}.jpg').astype(np.float32)
def at(t):
    u=min(1,t/IN); z=z0+(zf-z0)*ez(u); rot=-r*(lambda x:x*x*(3-2*x))(np.clip((u-.4)/.6,0,1)); 
    if t>IN: z+=.05*(t-IN)/(du-IN)
    im=frame(z,rot); sc=F*2**(z-zf); 
    # 나사 글자 그림이 같은 자리에 겹쳐 나타난다
    a=1. if t>=IN-1e-6 else 0.   # 찰칵 소리와 함께 한 번에
    if a>0:
        im=im*(1-.52*a); th,tw=T.shape[:2]; M=np.float32([[sc,0,540-sc*tw/2],[0,sc,430-sc*th/2]]); w=cv2.warpAffine(T,M,(W,H),flags=cv2.INTER_CUBIC); mk=cv2.warpAffine(np.ones((th,tw),np.float32),M,(W,H))[...,None]*a
        b=8; M2=np.float32([[sc,0,540-sc*tw/2],[0,sc,430-sc*th/2]]); x0,y0,x1,y1=[int(round(v)) for v in(540-sc*tw/2-b,430-sc*th/2-b,540+sc*tw/2+b,430+sc*th/2+b)]
        im[max(0,y0):y1,x0:x1]=im[max(0,y0):y1,x0:x1]*(1-a)+255*a; im=im*(1-mk)+w*mk
        fl=np.clip(1-(t-IN)/.24,0,1)*.6; im=im+(255-im)*fl
    return np.clip(im,0,255).astype(np.uint8)
if test:
    ts=[.0,.45,.7,.95,1.2,1.24,1.6]; cv2.imwrite(f'v/t_{name}.jpg',np.hstack([cv2.resize(at(t),(330,263),interpolation=cv2.INTER_AREA) for t in ts])); print(name,'zf',round(zf,2)); sys.exit()
p=subprocess.Popen(['ffmpeg','-nostdin' if False else '-loglevel','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r','30','-i','-','-c:v','libx264','-crf','13','-preset','fast','-pix_fmt','yuv420p',f'v/{name}.mp4'],stdin=subprocess.PIPE)
for i in range(n): p.stdin.write(at(i/30).tobytes())
p.stdin.close(); p.wait(); print(name,n,'장')
