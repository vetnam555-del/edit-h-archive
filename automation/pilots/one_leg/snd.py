# 소리 — 백로 영상의 현장 소리(물새 우는 호수) + 똑딱(Freesound CC0) + 신호음·종은 직접 만든 음
import subprocess,sys,numpy as np,wave
F,W=sys.argv[1],sys.argv[2]; R=44100; TOT=32.7; N=int(TOT*R); F0=12.1
def rd(f,ss=0,t=None):
    r=subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',f,'-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True).stdout; return np.frombuffer(r,np.float32).copy()
db=lambda v:10**(v/20)
def fade(x,a,z):
    a,z=int(a*R),int(z*R)
    if a: x[:a]*=np.linspace(0,1,a)
    if z: x[-z:]*=np.linspace(1,0,z)
    return x
o=np.zeros(N,np.float32)
def put(x,t,g=1):
    i=int(t*R); x=x[:max(0,N-i)]; o[i:i+len(x)]+=(x*g).astype(np.float32)
bed=rd(f'{F}/egret.mp4',1.5,21.5); bed*=db(-24)/np.sqrt((bed**2).mean()); n=int(.8*R)      # 이어 붙인 자리는 겹쳐서 부드럽게
two=np.concatenate([bed[:-n],bed[-n:]*np.linspace(1,0,n)+bed[:n]*np.linspace(0,1,n),bed[n:]])[:N]; env=np.interp(np.arange(len(two))/R,[0,28.3,28.8,TOT],[1,1,.6,.6]); put(two*env,0)
def beep(f,d,v):
    t=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*t)+.35*np.sin(4*np.pi*f*t))*np.exp(-t*(3/d))*db(v)
for k in range(3): put(beep(660,.16,-12),10.32+.6*k)
put(beep(1046,.45,-9),F0)
def bell(f,v,d=.9):                                              # 실로폰
    t=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*t)*np.exp(-t*5)+.32*np.sin(2*np.pi*3.93*f*t)*np.exp(-t*14)+.12*np.sin(2*np.pi*9.2*f*t)*np.exp(-t*30))*db(v)
for t,f in ((2.0,523.25),(2.8,587.33),(4.8,659.26),(7.3,783.99)): put(bell(f,-9),F0+t)
for d,f in ((0,523.25),(.17,659.26),(.34,1046.5)): put(bell(f,-7,1.2),F0+9.4+d)
tk=rd(f'{W}/snd/tick.mp3'); tk=tk/abs(tk).max()
for s in range(1,17):
    if min(abs(s-x) for x in (2.0,2.8,4.8,7.3,9.4))>.12: put(np.interp(np.arange(0,len(tk),1.0 if s%2 else .84),np.arange(len(tk)),tk),F0+s,db(-10))
for i in range(6): put(bell([523.25,587.33,659.26,783.99,880,1046.5][i],-19,.4),28.55+.06*i)
o=np.tanh(o); print('최대',round(20*np.log10(abs(o).max()),1),'1초마다',[round(float(20*np.log10(np.sqrt((o[i*R:(i+1)*R]**2).mean())+1e-6))) for i in range(32)])
w=wave.open(f'{W}/mix.wav','wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); w.close()
