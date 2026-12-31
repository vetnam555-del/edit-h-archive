# '노란 선' 편 소리 — 말발굽·양 울음은 Freesound CC0, 신호음과 종은 직접 만든 음: snd.py <소리 폴더> <출력 wav>
import subprocess,sys,numpy as np,wave
D,O=sys.argv[1:3]; R=44100; TOT=27.2; N=int(TOT*R); o=np.zeros(N,np.float32); db=lambda v:10**(v/20)
def rd(f,ss=0,t=None):
    r=subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',f'{D}/{f}.mp3','-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True).stdout; return np.frombuffer(r,np.float32).copy()
def put(x,t,g=1):
    i=int(t*R); x=x[:max(0,N-i)]; o[i:i+len(x)]+=(x*g).astype(np.float32)
def rms(x,v): return x*db(v)/np.sqrt((x**2).mean()+1e-12)
def env(x,*p):
    q=np.arange(len(x))/R; return x*np.interp(q,[a for a,_ in p],[b for _,b in p])
def band(x,a,b):
    S=np.fft.rfft(x); q=np.fft.rfftfreq(len(x),1/R); return np.fft.irfft(S*(1/(1+(a/np.maximum(q,1))**4))*(1/(1+(q/b)**4)),len(x))
h=rd('herd_r'); w=int(.05*R); e=np.sqrt(np.convolve(h**2,np.ones(w)/w,'same')); k=np.argmax(np.convolve(e,np.ones(int(9*R))/int(9*R),'valid')[::200])*200; print('말발굽 고른 자리',round(k/R,2))
h=band(h,90,7000); h=rms(h[k:k+int(9.6*R)],-17)
put(env(h[:int(1.9*R)],(0,1),(1.7,1.1),(1.9,.2)),0)                                    # 말 떼
rng=np.random.default_rng(5); wind=rms(band(rng.standard_normal(N),120,900),-41); put(wind,0)
slow=np.interp(np.arange(0,int(8*R)*.82,.82),np.arange(len(h)),h).astype(np.float32); put(env(slow[:int(8*R)],(0,.5),(.2,1),(7.2,1),(7.9,.15)),3.8)   # 세는 동안(조금 느리게)
put(env(h[int(.4*R):int(3.3*R)],(0,.4),(.1,.62),(2.6,.62),(2.9,.1)),11.8)
def beep(f,d,v):
    q=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*q)+.35*np.sin(4*np.pi*f*q))*np.minimum(1,q/.004)*np.exp(-q*(3/d))*db(v)
def bell(f,v,d=.9):
    q=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*q)*np.exp(-q*5)+.32*np.sin(2*np.pi*3.93*f*q)*np.exp(-q*14)+.12*np.sin(2*np.pi*9.2*f*q)*np.exp(-q*30))*db(v)
for i in range(3): put(beep(660,.16,-10),2.1+.55*i)                                      # 3 2 1
put(beep(1320,.5,-9),3.8)                                                                # 시작
for d in (0,.16): put(beep(990,.3,-9),11.05+d)                                           # 끝
S0=5.47; H=[5.68,6.20,6.82,7.72,7.98,8.62,8.64]; P=[523.25,587.33,659.26,783.99,880.0,1046.5,1318.5]
for t,f in zip(H,P): put(bell(f,-9),11.8+(t-S0)/1.32)                                      # 한 마리에 한 음
b1,b2=rd('baa_n'),rd('lamb')
def trim(x):
    e=np.abs(x)>abs(x).max()*.04; i=np.argmax(e); j=len(e)-np.argmax(e[::-1]); return x[max(0,i-300):j]
b1,b2=trim(b1),trim(b2); print('울음 길이',round(len(b1)/R,2),round(len(b2)/R,2))
put(rms(b1,-13),14.95)                                                                   # 양은 봤어요?
put(bell(659.26,-10,.6),17.28); put(bell(987.77,-9,.9),17.78)                               # 처음 / 끝
def boing(v,f0=260,f1=620,d=.28):
    q=np.arange(int(d*R))/R; f=f0+(f1-f0)*np.sin(np.pi*q/d); return np.sin(2*np.pi*np.cumsum(f)/R)*np.exp(-q*6)*db(v)
for i in range(4): put(boing(-15),19.65+i/1.7)                                              # 폴짝
put(rms(b2,-14),20.1)
put(env(h[int(1*R):int(3.4*R)],(0,.35),(1.0,.3),(2.4,.03)),22.0); put(rms(b2,-13),23.2); put(bell(1046.5,-10),23.15)
for i in range(9): put(rms(band(rng.standard_normal(int(.07*R)),70,420)*np.exp(-np.arange(int(.07*R))/R*45),-8),25.05+i*.2)     # 고릴라 가슴 치기
o=np.tanh(o); L=[round(float(20*np.log10(np.sqrt((o[int(i*R):int((i+1)*R)]**2).mean())+1e-6))) for i in range(27)]; print('최대',round(20*np.log10(abs(o).max()),1),L)
w=wave.open(O,'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); w.close()
