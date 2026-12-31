# 노루 눈(가장 어두운 덩어리)의 자리를 프레임마다 재서 고리가 따라가게 한다 → eye.json {T프레임: [x,y]}
import subprocess,json,sys,numpy as np
W=sys.argv[1]; out={}
def run(f,t0):
    x0,y0,w,h=120,260,170,150; r=subprocess.run(['ffmpeg','-nostdin','-v','error','-i',f'{W}/b/{f}.mp4','-vf',f'crop={w}:{h}:{x0}:{y0}','-f','rawvideo','-pix_fmt','gray','-'],capture_output=True).stdout
    a=np.frombuffer(r,np.uint8).reshape(-1,h,w).astype(float); yy,xx=np.mgrid[0:h,0:w]; P=[]
    for g in a:
        m=np.clip(38-g,0,None); P.append(((m*xx).sum()/m.sum()+x0,(m*yy).sum()/m.sum()+y0) if m.sum()>50 else (P[-1] if P else (195,326)))
    P=np.array(P); k=np.ones(9)/9; P=np.stack([np.convolve(np.pad(P[:,i],4,'edge'),k,'valid') for i in (0,1)],1)
    for i,p in enumerate(P): out[t0+i]=[round(float(p[0]),1),round(float(p[1]),1)]
    print(f,len(P),'x',P[:,0].min().round(),P[:,0].max().round(),'y',P[:,1].min().round(),P[:,1].max().round(), P[::60].round().tolist())
run('l1',72); run('l2',720); json.dump(out,open(f'{W}/eye.json','w'))
