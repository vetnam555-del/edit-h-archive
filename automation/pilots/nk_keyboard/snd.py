# '치면 경보가 울리는 글자' 소리 — 발표자 목소리는 그대로, 키보드 소리는 Freesound CC0(660387), 경보·종소리는 직접 만든 음: snd.py <작업 폴더> <출력 wav>
import subprocess,sys,numpy as np,wave
D,O=sys.argv[1:3]; R=44100; TOT=30.3; N=int(TOT*R); o=np.zeros(N,np.float32); db=lambda v:10**(v/20)
def rd(f,ss=0,t=None): return np.frombuffer(subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',f,'-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True).stdout,np.float32).copy()
def put(x,t,g=1):
    i=int(t*R); x=x[:max(0,N-i)]; o[i:i+len(x)]+=(x*g).astype(np.float32)
def fade(x,a=.02,b=.05):
    n=len(x); q=np.arange(n)/R; return x*np.minimum(1,np.minimum(q/a,(n/R-q)/b))
def bell(f,v,d=.9):
    q=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*q)*np.exp(-q*5)+.32*np.sin(2*np.pi*3.93*f*q)*np.exp(-q*14)+.12*np.sin(2*np.pi*9.2*f*q)*np.exp(-q*30))*db(v)
def thud(v,d=.7):
    q=np.arange(int(d*R))/R; f=150*np.exp(-q*5)+62; ph=2*np.pi*np.cumsum(f)/R; x=sum(np.sin(k*ph)/k for k in (1,2,3,4,5))*np.exp(-q*7); return x/abs(x).max()*db(v)
V=f'{D}/w/jw.mp4'
def voice(ss,t,at):
    x=rd(V,ss,t); r=np.sqrt((x[np.abs(x)>db(-38)]**2).mean()); put(fade(x),at,db(-17.5)/r)
room=rd(V,565.7,1.1); room=np.concatenate([room,room[::-1]]); room/=np.sqrt((room**2).mean()); put(np.tile(room,int(np.ceil(N/len(room))))[:N],0,db(-46))
for a,l,at in ((567.36,2.40,8.5),(575.60,3.12,10.98),(631.86,2.84,14.98),(646.90,5.08,20.6),(1521.10,3.98,25.7)): voice(a,l,at)
k=rd(f'{D}/snd/660387.mp3'); e=np.convolve(np.abs(k),np.ones(220)/220,'same'); on=[]; i=0
while i<len(k):
    if e[i]>.25*e.max(): on.append(i); i+=int(.3*R)
    else: i+=60
K=[]
for i in on:
    x=k[max(0,i-200):i+int(.24*R)]; 
    if len(x)>.2*R: K.append(fade(x/abs(x).max(),.001,.08))
print('키 소리',len(K))
rng=np.random.default_rng(7)
def clack(t,v): x=K[int(rng.integers(len(K)))]; p=1+rng.uniform(-.06,.06); put(np.interp(np.arange(0,len(x)-1,p),np.arange(len(x)),x),t,db(v))
for i in range(9): clack(.3+.24*i,-7)
for i in range(9): clack(3.4+.36*i,-5)
for j in range(11): clack(8.52+.07*j,-21)
for t,v in zip([9.72,10.06,10.4,15.32,15.66,16.0,16.34,16.68,17.02],[-13]*3+[-11]*5+[-6]): clack(t,v)
put(bell(659.26,-15,.5),6.45); put(bell(987.77,-14,.7),6.62)
put(bell(659.26,-17,.6),12.55); put(bell(783.99,-19,.5),13.5); put(bell(783.99,-17,.4),14.05); put(bell(783.99,-17,.4),14.5)
put(thud(-9),17.03); put(bell(523.25,-15,1.0),17.04); put(bell(392.0,-17,1.0),17.04)
[clack(18.42+.17*j,-10) for j in range(9)]; put(bell(880,-16,.7),19.98)
for j in range(4): put(bell(440*2**(j/12*2),-25,.25),20.85+.5*j)
q=np.arange(int(1.25*R))/R; f=np.where((q*4.4)%1<.5,932.3,698.5); ph=2*np.pi*np.cumsum(f)/R; al=(np.sin(ph)+.35*np.sin(2*ph)+.2*np.sin(3*ph))*np.minimum(1,np.minimum(q/.01,(1.25-q)/.2)); put(al,24.4,db(-25))
clack(26.25,-9); put(bell(587.33,-19,.5),27.95)
o=np.tanh(o*1.0); print('최대',round(20*np.log10(abs(o).max()),1),[round(float(20*np.log10(np.sqrt((o[int(i*R):int((i+1)*R)]**2).mean())+1e-6))) for i in range(30)])
x=wave.open(O,'wb'); x.setnchannels(1); x.setsampwidth(2); x.setframerate(R); x.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); x.close()
