# 로켓 편 소리 — 새소리·발소리는 Freesound CC0, 무한궤도 울림·신호음·종은 직접 만든 음(현장 소리에는 행사 음악이 섞였을 수 있어 쓰지 않는다)
import subprocess,sys,numpy as np,wave
W=sys.argv[1]; BIRD=sys.argv[2]; TICK=sys.argv[3]; R=44100; TOT=25.0; N=int(TOT*R); rng=np.random.default_rng(3)
def rd(f,ss=0,t=None):
    r=subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',f,'-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True).stdout; return np.frombuffer(r,np.float32).copy()
db=lambda v:10**(v/20); o=np.zeros(N,np.float32)
def put(x,t,g=1):
    i=int(t*R); x=x[:max(0,N-i)]; o[i:i+len(x)]+=(x*g).astype(np.float32)
def band(x,a,b):
    S=np.fft.rfft(x); q=np.fft.rfftfreq(len(x),1/R); return np.fft.irfft(S*(1/(1+(a/np.maximum(q,1))**4))*(1/(1+(q/b)**4)),len(x))
def rms(x,v): return x*db(v)/np.sqrt((x**2).mean()+1e-12)
t=np.arange(N)/R
rum=rms(band(rng.standard_normal(N),70,520),-24)*(1+.35*np.sin(2*np.pi*2.6*t))                        # 무한궤도 울림
put(rum*np.interp(t,[0,.2,2.3,2.6,4.5,4.7,8.5,8.7,16.5,16.8,19.3,19.6,21.9,22.2,TOT],[1.2,1.6,1.6,.9,.9,.55,.55,.95,.95,.35,.35,1.5,1.5,.3,.25]),0)
def clank(v):
    n=int(.12*R); q=np.arange(n)/R; return sum(np.sin(2*np.pi*f*q)*np.exp(-q*k) for f,k in ((412,38),(983,55),(1720,80)))*db(v)
for a,b in ((.1,2.3),(19.5,21.9)):
    x=a
    while x<b: put(clank(-25+rng.uniform(-2,2)),x); x+=.36
bi=rd(BIRD,2,30); bi=rms(band(bi,300,9000),-31); put(bi[:int(24.4*R)]*np.interp(np.arange(int(24.4*R))/R,[0,.5,23.8,24.4],[0,1,1,.6]),0)
def beep(f,d,v):
    q=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*q)+.35*np.sin(4*np.pi*f*q))*np.exp(-q*(3/d))*db(v)
def bell(f,v,d=.9):
    q=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*q)*np.exp(-q*5)+.32*np.sin(2*np.pi*3.93*f*q)*np.exp(-q*14)+.12*np.sin(2*np.pi*9.2*f*q)*np.exp(-q*30))*db(v)
for i,f in enumerate((523.25,587.33,659.26)): put(bell(f,-12,.5),4.75+.16*i)      # 보기 세 개
put(beep(1046,.45,-9),8.6)                                                          # 출발
tk=rd(TICK); tk/=abs(tk).max()
def tick(p,v,t): put(np.interp(np.arange(0,len(tk),p),np.arange(len(tk)),tk),t,db(v))
for i in range(8): tick(.62 if i%2 else .55,-11,8.66+.13*i)                         # 내 발소리
put(bell(783.99,-8),9.74); put(bell(1046.5,-9),9.86)                              # 나 도착
for h in range(1,10): tick(1.0,-14,8.6+.8*h)                                           # 한 시간마다
for d,f in ((0,523.25),(.17,659.26),(.34,1046.5)): put(bell(f,-7,1.2),16.72+d)      # 딩동댕
def buzz(t0):                                                                       # 틀린 보기가 지워질 때
    for d in (0,.13):
        n=int(.1*R); q=np.arange(n)/R; x=sum(np.sin(2*np.pi*233*k*q)/k for k in (1,3,5,7)); x*=np.minimum(1,np.minimum(q/.006,(n/R-q)/.02)); put(x,t0+d,db(-13))
buzz(9.4); buzz(11.8)
o=np.tanh(o); print('최대',round(20*np.log10(abs(o).max()),1),[round(float(20*np.log10(np.sqrt((o[i*R:(i+1)*R]**2).mean())+1e-6))) for i in range(25)])
w=wave.open(f'{W}/mix.wav','wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); w.close()
