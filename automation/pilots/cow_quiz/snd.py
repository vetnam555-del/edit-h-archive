# '소에게 빗자루를 주면' 소리 — 바탕은 논문 영상의 현장 소리, 퐁(882265)은 Freesound CC0, 똑딱·딩동댕·솔질은 직접 만든 음: snd.py <작업 폴더> <퐁.mp3> <출력 wav>
import subprocess,sys,numpy as np,wave
D,P,O=sys.argv[1:4]; R=44100; TOT=25.4; N=int(TOT*R); o=np.zeros(N,np.float32); db=lambda v:10**(v/20); rng=np.random.default_rng(3)
def rd(f,ss=0,t=None,af='anull'): return np.frombuffer(subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',f,'-vn','-af',af,'-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True).stdout,np.float32).copy()
def put(x,t,g=1):
    i=int(t*R); x=x[:max(0,N-i)]; o[i:i+len(x)]+=(x*g).astype(np.float32)
def fade(x,a=.02,b=.05):
    q=np.arange(len(x))/R; return x*np.minimum(1,np.minimum(q/a,(len(x)/R-q)/b))
rms=lambda x,v: x*db(v)/np.sqrt((x**2).mean()+1e-9); pk=lambda x,v: x*db(v)/abs(x).max()
def bell(f,v,d=.9):
    q=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*q)*np.exp(-q*5)+.32*np.sin(2*np.pi*3.93*f*q)*np.exp(-q*14)+.12*np.sin(2*np.pi*9.2*f*q)*np.exp(-q*30))*db(v)
def tick(v,f=1900):
    q=np.arange(int(.05*R))/R; return (np.sin(2*np.pi*f*q)+.5*np.sin(2*np.pi*2.7*f*q))*np.exp(-q*110)*db(v)
def scrub(d,lo,hi,v):                                           # 솔질 한 번 — 거른 잡음이 스르륵 커졌다 작아진다
    n=int(d*R); X=np.fft.rfft(rng.standard_normal(n)); f=np.fft.rfftfreq(n,1/R); X*=np.exp(-((np.log(f+1)-np.log((lo*hi)**.5))**2)/(2*(np.log(hi/lo)/2.6)**2)); x=np.fft.irfft(X,n)
    q=np.linspace(0,1,n); g=1+.35*np.sin(2*np.pi*46*q*d+rng.random()*6); return pk(x*np.sin(np.pi*q**.72)**1.3*g,v)
hp='highpass=f=110,lowpass=f=9000'
for ss,l,t in ((5.55,14.75,0),(97.62,5.95,14.55),(24.95,2.65,20.35),(31.35,2.6,22.85)): put(rms(fade(rd(f'{D}/src/z2.webm',ss,l,hp),.1,.12),-33),t)
pl=rd(P)
for t,v in ((.12,-7),(.55,-7),(3.3,-9),(3.42,-9),(12.6,-9),(12.72,-9),(20.42,-10),(22.92,-10)): put(pk(pl,v),t)
for t in (2.4,3.4,4.4,12.62,13.6): put(tick(-6),t); put(tick(-14,1500),t+.5)
put(scrub(.55,500,2600,-15),7.75)                                # 빗자루를 등 위로 휙
for t in (9.4,15.2):
    for k,(f,d) in enumerate(((523.25,0),(659.26,.15),(783.99,.3))): put(bell(f,-10,1.1 if k==2 else .7),t+d)
t=9.95
while t<12.5: put(scrub(.24,900,5200,-9),t); put(scrub(.2,1200,6500,-12),t+.27); t+=.58
t=15.85
while t<20.2: put(scrub(.42,700,3000,-19),t); t+=.72
o=np.tanh(o); print('최대',round(20*np.log10(abs(o).max()),1),[round(float(20*np.log10(np.sqrt((o[int(i*R):int((i+1)*R)]**2).mean())+1e-6))) for i in range(25)])
x=wave.open(O,'wb'); x.setnchannels(1); x.setsampwidth(2); x.setframerate(R); x.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); x.close()
