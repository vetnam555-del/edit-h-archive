# 월요일 편 소리 — 솔숲 바람·눈 밟는 소리·따르릉은 Freesound CC0(670307·613849·743963), 신호음은 직접 만든 음(노루 원본은 소리가 없다)
import subprocess,sys,numpy as np,wave
W=sys.argv[1]; R=44100; TOT=34.2; N=int(TOT*R)
def rd(n,ss=0,t=None):
    r=subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',f'{W}/snd/{n}.mp3','-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True).stdout; return np.frombuffer(r,np.float32).copy()
db=lambda v:10**(v/20); o=np.zeros(N,np.float32); rms=lambda x,v:x*db(v)/np.sqrt((x**2).mean()+1e-12)
def put(x,t,g=1):
    i=int(t*R); x=x[:max(0,N-i)]; o[i:i+len(x)]+=(x*g).astype(np.float32)
def fade(x,a,z):
    a,z=int(a*R),int(z*R); x=x.copy(); x[:a]*=np.linspace(0,1,a); x[-z:]*=np.linspace(1,0,z); return x
bed=rd(670307,40,34.2); put(fade(rms(bed,-29),.3,.4),0)
def bell(f,v,d=.9):
    q=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*q)*np.exp(-q*5)+.32*np.sin(2*np.pi*3.93*f*q)*np.exp(-q*14)+.12*np.sin(2*np.pi*9.2*f*q)*np.exp(-q*30))*db(v)
def thud(v):                                                       # 달력이 툭 떨어지는 소리
    q=np.arange(int(.35*R))/R; rng=np.random.default_rng(1); return (np.sin(2*np.pi*(150*np.exp(-q*7)+70)*q)*np.exp(-q*13)+.5*np.sin(2*np.pi*310*q)*np.exp(-q*22)+.35*rng.standard_normal(len(q))*np.exp(-q*60))*db(v)
put(thud(-4),.42)
for i,f in enumerate((130.8,123.5,110)):                           # 두둥두둥 — 월요일이 왔다
    q=np.arange(int(.5*R))/R; put(sum(np.sin(2*np.pi*f*k*q)/k for k in (1,2,3,4,5))*np.exp(-q*6)*db(-13),.8+.32*i)
for t,f in ((2.45,523.25),(4.45,587.33),(6.65,659.26)): put(bell(f,-9,.8),t)      # ① ② ③
for i in range(8): put(bell(880,-21,.16),8.6+i)                    # 1초마다 작은 똑
for d,f in ((0,659.26),(.16,880.0)): put(bell(f,-8,1.0),16.62+d)   # 이제 봐도 돼요
q=np.arange(int(1.1*R))/R; put(np.sin(2*np.pi*(900*q-330*q*q))*np.exp(-q*2.2)*db(-14),21.95)                                      # 스르륵 사라짐
al=rd(743963,3,1.35); al=al/abs(al).max(); put(fade(al,.01,.25),24.02,db(-9))
for i in range(5): put(bell(880,-21,.16),26.0+i)
st=rd(613849,.3,2.7); st=st/abs(st).max(); put(fade(st,.05,.3),31.0,db(-7))
put(bell(523.25,-10),31.5); put(bell(783.99,-10),31.66)
o=np.tanh(o); print('최대',round(20*np.log10(abs(o).max()),1),[round(float(20*np.log10(np.sqrt((o[i*R:(i+1)*R]**2).mean())+1e-6))) for i in range(34)])
w=wave.open(f'{W}/mix.wav','wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); w.close()
