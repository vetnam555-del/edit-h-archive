# '하품 참기' 편 소리 — 하품은 Freesound CC0 네 개, 개코원숭이는 연구 영상의 현장 소리를 함께, 신호음은 직접 만든 음: snd.py <소리 폴더> <출력 wav>
import subprocess,sys,numpy as np,wave
D,O=sys.argv[1:3]; R=44100; TOT=27.2; N=int(TOT*R); o=np.zeros(N,np.float32); db=lambda v:10**(v/20)
def rd(f,ss=0,t=None):
    r=subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',f'{D}/{f}','-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True).stdout; return np.frombuffer(r,np.float32).copy()
def put(x,t,g=1):
    i=int(t*R); x=x[:max(0,N-i)]; o[i:i+len(x)]+=(x*g).astype(np.float32)
def spd(x,p): return np.interp(np.arange(0,len(x)-1,p),np.arange(len(x)),x)
def pk(x,v): return x/ (np.sort(np.abs(x))[int(len(x)*.995)]+1e-9)*db(v)
def fade(x,a=.05,b=.15):
    n=len(x); q=np.arange(n)/R; return x*np.minimum(1,np.minimum(q/a,(n/R-q)/b))
def band(x,a,b):
    S=np.fft.rfft(x); q=np.fft.rfftfreq(len(x),1/R); return np.fft.irfft(S*(1/(1+(a/np.maximum(q,1))**4))*(1/(1+(q/b)**4)),len(x))
def bell(f,v,d=.9):
    q=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*q)*np.exp(-q*5)+.32*np.sin(2*np.pi*3.93*f*q)*np.exp(-q*14)+.12*np.sin(2*np.pi*9.2*f*q)*np.exp(-q*30))*db(v)
rng=np.random.default_rng(4); room=band(rng.standard_normal(N),150,1600); put(room/np.sqrt((room**2).mean())*db(-43),0)
hog=fade(pk(spd(rd('long.mp3',.05,2.1),1.45),-7)); pig=fade(pk(rd('y3.mp3',.1,2.6),-7)); ele=fade(pk(spd(rd('man.mp3',.2,2.75),.74),-6)); gel=fade(pk(band(rd('gelslow.wav'),140,7000),-6),.1,.25)   # 연구 영상의 진짜 하품 소리를 화면과 같은 느리기(0.4배)로, 높낮이는 그대로
print('길이',[round(len(x)/R,2) for x in (hog,pig,ele,gel)])
put(bell(783.99,-13,.5),.08)
ST=[(2.0,6.0),(6.0,9.7),(9.7,14.0),(14.0,18.2),(18.2,22.2)]
for i,(a,b) in enumerate(ST):
    put(bell([587.33,659.26,739.99,880.0,987.77][i],-13,.6),a+.02)
    put(bell(1046.5,-12,.5),b-.6); put(bell(1396.9 if i<4 else 1568.0,-11,.8),b-.46)
put(hog,3.05); put(pig,6.65); put(ele,10.0); put(gel,14.5)
for x,t,g in ((hog,18.75,.55),(pig,19.0,.6),(ele,18.9,.6),(gel,18.5,.7)): put(x,t,g)
for i in range(10): put(bell(1174.7,-24,.12),22.25+.05*i)
for i in range(7): put(bell(523.25*2**(i/12*1.0),-17,.25),22.95+.13*i)
put(fade(pk(rd('dog.mp3',0,.8),-15)),25.35); put(bell(659.26,-13,.7),25.05)
o=np.tanh(o); print('최대',round(20*np.log10(abs(o).max()),1),[round(float(20*np.log10(np.sqrt((o[int(i*R):int((i+1)*R)]**2).mean())+1e-6))) for i in range(27)])
w=wave.open(O,'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); w.close()
