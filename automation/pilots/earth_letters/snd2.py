import subprocess,numpy as np,wave
R=44100;N=int(28.1*R);D='GAME_DIR/snd/'
def rd(f,ss=0,t=None):
    r=subprocess.run(['ffmpeg','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',D+f,'-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True).stdout; return np.frombuffer(r,np.float32).copy()
db=lambda v:10**(v/20)
def rms(x,v): return x*db(v)/np.sqrt((x**2).mean()+1e-12)
def pk(x,v): return x*db(v)/(abs(x).max()+1e-9)
def fade(x,a,z):
    a,z=int(a*R),int(z*R)
    if a: x[:a]*=np.linspace(0,1,a)
    if z: x[-z:]*=np.linspace(1,0,z)
    return x
def hp(x,f):
    S=np.fft.rfft(x); q=np.fft.rfftfreq(len(x),1/R); return np.fft.irfft(S*(1/(1+(f/np.maximum(q,1))**6)),len(x)).astype(np.float32)
o=np.zeros(N,np.float32)
def put(x,t,g=1):
    i=int(t*R); x=x[:max(0,N-i)]; o[i:i+len(x)]+=x*g
wind=hp(rd('450143_612689.mp3',20,29),120); put(fade(rms(wind,-29)[:N].copy(),.1,.6),0)          # 바닥에 깔리는 바람
wh=pk(rd('877978_19512113.mp3'),-7); wh2=pk(rd('886840_19512113.mp3'),-9); sh=rd('271010_2276808.mp3'); i0=int(np.argmax(abs(sh)>.3*abs(sh).max())); sh=pk(sh[max(0,i0-200):i0+int(.35*R)].copy(),-6)
place=[('523392_2010973.mp3',5,2.6,2.4,-17),('457960_2841496.mp3',8,5.0,2.4,-21),('450143_612689.mp3',3,9.2,2.5,-19),('333225_2364707.mp3',12,11.7,2.5,-18),('653743_8323061.mp3',9,14.2,2.5,-18),('703643_15247766.mp3',20,16.7,2.5,-18),('384218_1661766.mp3',None,19.2,2.5,-17)]
for f,ss,a,du,v in place:
    if ss is None:   # 물속 소리는 가장 또렷한 대목을 쓴다
        y=rd(f); w=int(2*R); e=[(y[i:i+w]**2).mean() for i in range(0,len(y)-w,int(.25*R))]; ss=int(np.argmax(e))*.25; print('물속 소리',ss)
    x=hp(rd(f,ss,du-.55+.5),150); x=np.clip(rms(x,v),-.6,.6); put(fade(x,.35,.3),a+.55)
    put(wh,a+.02); put(wh2,a+.55,.8); put(sh,a+1.19)
# 자판 소리: 처음 네 글자, 검색창, 사이트에 치는 다섯 글자
ty=rd('489424_5487341.mp3',0,30); e=abs(ty); th=.35*np.percentile(e,99.97); pk0=[]; last=-R
for i in np.flatnonzero(e>th):
    if i-last>int(.12*R): pk0.append(int(i)); last=i
    if len(pk0)>=40: break
keys=[fade(pk(ty[max(0,p-250):p+int(.09*R)].copy(),-10),.001,.03) for p in pk0]; print('자판',len(keys))
for k in range(4): put(keys[k%len(keys)],.06+.12*k,1.7); put(sh,.52+.3*k,.7)
for k in range(17): put(keys[(k+4)%len(keys)],21.78+.85*k/17,1.5)
put(wh2,22.72,.8); put(sh,23.05,.7)
for k in range(3): put(keys[(k+9)%len(keys)],24.22+.15*k,1.6)
put(wh2,24.8,.9); put(sh,25.95,1); put(wh2,26.15,.8)
for k in range(5): put(wh,7.42+.09*k,.55)
o=np.tanh(o*1.02); print('최대',round(20*np.log10(abs(o).max()),1))
w=wave.open(D+'../mix.wav','wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); w.close()
print('1초마다',[round(float(20*np.log10(np.sqrt((o[int(i*R):int((i+1)*R)]**2).mean())+1e-6))) for i in range(28)])
