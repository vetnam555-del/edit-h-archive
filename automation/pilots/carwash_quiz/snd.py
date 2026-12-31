# '세차장 문제' 소리 — 세차장 안(833470)·진흙(841538)·퐁(882265)·장난감 모터(536339)·자판(660387) 모두 Freesound CC0, 똑딱·딩동·삑은 직접 만든 음: snd.py <작업 폴더> <출력 wav>
import subprocess,sys,numpy as np,wave
D,O=sys.argv[1:3]; R=44100; TOT=27.4; N=int(TOT*R); o=np.zeros(N,np.float32); db=lambda v:10**(v/20)
def rd(f,ss=0,t=None): return np.frombuffer(subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',f'{D}/snd/{f}.mp3','-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True).stdout,np.float32).copy()
def put(x,t,g=1):
    i=int(t*R); x=x[:max(0,N-i)]; o[i:i+len(x)]+=(x*g).astype(np.float32)
def fade(x,a=.02,b=.05):
    n=len(x); q=np.arange(n)/R; return x*np.minimum(1,np.minimum(q/a,(n/R-q)/b))
rms=lambda x,v: x*db(v)/np.sqrt((x**2).mean()+1e-9); pk=lambda x,v: x*db(v)/abs(x).max()
def bell(f,v,d=.9):
    q=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*q)*np.exp(-q*5)+.32*np.sin(2*np.pi*3.93*f*q)*np.exp(-q*14)+.12*np.sin(2*np.pi*9.2*f*q)*np.exp(-q*30))*db(v)
def tick(v,f=1900):
    q=np.arange(int(.05*R))/R; return (np.sin(2*np.pi*f*q)+.5*np.sin(2*np.pi*2.7*f*q))*np.exp(-q*110)*db(v)
def buzz(v,d=.5):
    q=np.arange(int(d*R))/R; return fade(sum(np.sin(2*np.pi*k*155*q)/k for k in range(1,9)),.01,.06)/2.2*db(v)
W=rd('833470',8,34); mo=rd('536339'); mo=np.concatenate([fade(mo,.05,.1)]*3)
put(rms(fade(W[:int(27.4*R)],.4,.5),-34),0)                                                    # 바닥에 깔리는 세차장
for t,l,v in ((6.7,4.5,-27),(13.9,4.3,-20),(22.5,4.3,-27)): put(rms(fade(W[int(3*R):int((3+l)*R)],.25,.4),v),t)
sp=rd('841538')
for t,v in ((.05,-4),(.95,-8),(1.8,-6)): put(pk(sp,v),t)
put(rms(fade(mo[:int(3.9*R)],.2,.3),-29),2.75)
pl=rd('882265')
put(pk(pl,-9),2.74); put(pk(pl,-9),2.88)
for i in range(3): put(tick(-7),3.45+i); put(tick(-13,1500),3.95+i)
put(bell(880,-12,.8),6.42)
for i in range(0,53,2): put(tick(-20,900+22*i),6.76+.019*i)
for r in range(42): put(tick(-15,1500-19*r),8.45+.031*r)
put(buzz(-14),9.82)
for r in range(11): put(tick(-13,1300+90*r),10.0+.05*r)
put(pk(pl,-7),11.22); put(pk(pl,-9),11.57); put(bell(1174.7,-17,.5),12.82); put(pk(pl,-6),12.82)
for f,t in ((659.3,13.92),(880,14.04)): put(bell(f,-11,1.0),t)
put(tick(-10,1200),15.9); put(bell(783.99,-19,.4),16.25); put(buzz(-20,.25),17.1); put(pk(pl,-9),17.23)
for i in range(10): put(tick(-15,900+70*i),18.32+.07*i)
for i in range(3): put(pk(pl,-6),20.36+.16*i)
put(buzz(-17,.35),20.86); put(bell(880,-17,.6),20.98)
k=rd('660387') if __import__('os').path.exists(f'{D}/snd/660387.mp3') else None
if k is not None:
    e=np.convolve(np.abs(k),np.ones(220)/220,'same'); on=[]; i=0
    while i<len(k):
        if e[i]>.25*e.max(): on.append(i); i+=int(.3*R)
        else: i+=60
    K=[fade(pk(k[max(0,i-200):i+int(.2*R)],0),.001,.08) for i in on if i+int(.2*R)<len(k)]; rng=np.random.default_rng(5)
    for j in range(14): put(K[int(rng.integers(len(K)))]*db(-12),22.55+.088*j)
put(bell(1046.5,-15,.6),23.85); put(pk(pl,-10),24.15)
for t in (24.7,25.4,26.1): put(tick(-20,700),t)
o=np.tanh(o); print('최대',round(20*np.log10(abs(o).max()),1),[round(float(20*np.log10(np.sqrt((o[int(i*R):int((i+1)*R)]**2).mean())+1e-6))) for i in range(27)])
x=wave.open(O,'wb'); x.setnchannels(1); x.setsampwidth(2); x.setframerate(R); x.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); x.close()
