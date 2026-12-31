import subprocess,numpy as np,wave
R=44100;N=int(34.0*R);D='GAME_DIR/'
def rd(f,ss=0,t=None):
    r=subprocess.run(['ffmpeg','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',D+f,'-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True).stdout; return np.frombuffer(r,np.float32).copy()
db=lambda v:10**(v/20)
def rms(x,v): return x*db(v)/np.sqrt((x**2).mean()+1e-12)
def pk(x,v): return x*db(v)/(abs(x).max()+1e-9)
def fade(x,a,z):
    a,z=int(a*R),int(z*R); 
    if a: x[:a]*=np.linspace(0,1,a)
    if z: x[-z:]*=np.linspace(1,0,z)
    return x
def hp(x,f):
    S=np.fft.rfft(x); q=np.fft.rfftfreq(len(x),1/R); return np.fft.irfft(S*(1/(1+(f/np.maximum(q,1))**6)),len(x)).astype(np.float32)
o=np.zeros(N,np.float32)
def put(x,t,g=1):
    i=int(t*R); x=x[:max(0,N-i)]; o[i:i+len(x)]+=x*g
# 용암 분수 현장 소리(6월 1일): 처음~6시, 마지막 사진 자리
roar=rd('lava/rt_ju3.mp4',3,46); roar=hp(roar,70); roar=rms(roar,-21)
a=roar[:int(28.6*R)].copy(); env=np.ones(len(a)); t=np.arange(len(a))/R
env*=np.interp(t,[0,2.4,4.8,5.6,20,27.6,27.8,28.6],[1.25,1.0,1.0,.72,.9,1.1,.5,0]); put(a*env,0)
put(fade(roar[int(30*R):int(32.6*R)].copy(),.25,.3),31.7,.85)
# 3·2·1 신호음과 시작음
def beep(f,d,v):
    t=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*t)+.35*np.sin(4*np.pi*f*t))*np.exp(-t*(3/d))*db(v)
for k in range(3): put(beep(660,.16,-13),2.42+.8*k)
put(beep(1046,.42,-11),4.8)
# 들이마시기, 내쉬기
br=rd('snd/717167_2631525.mp3'); put(fade(pk(br[:int(1.35*R)].copy(),-11),.02,.2),3.35); put(fade(pk(br[int(1.86*R):int(3.35*R)].copy(),-5),.01,.25),27.82)
# 심장 소리: 갈수록 빨라진다. 휴대폰에서도 들리게 높은 배음을 더한다
hb=rd('snd/688735_10403690.mp3'); e=np.abs(hb); s0=int(np.argmax(e>.25*e.max())); one=hb[max(0,s0-int(.03*R)):s0+int(.5*R)].copy()
one=np.tanh(7*one/abs(one).max()); one=fade(hp(one,140),.004,.12); one=pk(one,-9); T=5.35
while T<27.6:
    p=(T-4.8)/23; put(one,T,.55+.45*p); T+=.95-.47*p
# 여섯 시: 아침 새소리
bi=rd('snd/757868_13504080.mp3',10,8); bi=hp(bi,300); bi=fade(rms(bi,-27)[:int(4.2*R)].copy(),.5,.5); put(bi,28.2)
o=np.tanh(o*1.02); print('최대',round(20*np.log10(abs(o).max()),1))
w=wave.open(D+'mix.wav','wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); w.close()
E=[round(float(20*np.log10(np.sqrt((o[int(i*R):int((i+1)*R)]**2).mean())+1e-6))) for i in range(34)]; print('1초마다 크기',E)
