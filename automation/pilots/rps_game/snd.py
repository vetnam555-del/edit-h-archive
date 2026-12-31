# '커피 내기 가위바위보' 소리 — 나무토막·가위·파도·도마뱀붙이 모두 Freesound CC0, 종소리는 직접 만든 음: snd.py <소리 폴더> <출력 wav>
import subprocess,sys,numpy as np,wave
D,O=sys.argv[1:3]; R=44100; TOT=25.1; N=int(TOT*R); o=np.zeros(N,np.float32); db=lambda v:10**(v/20)
def rd(f,ss=0,t=None):
    r=subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',f'{D}/{f}','-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True).stdout; return np.frombuffer(r,np.float32).copy()
def put(x,t,g=1):
    i=int(t*R); x=x[:max(0,N-i)]; o[i:i+len(x)]+=(x*g).astype(np.float32)
def spd(x,p): return np.interp(np.arange(0,len(x)-1,p),np.arange(len(x)),x)
def pk(x,v): return x/(np.sort(np.abs(x))[int(len(x)*.995)]+1e-9)*db(v)
def fade(x,a=.01,b=.12):
    n=len(x); q=np.arange(n)/R; return x*np.minimum(1,np.minimum(q/a,(n/R-q)/b))
def bell(f,v,d=.9):
    q=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*q)*np.exp(-q*5)+.32*np.sin(2*np.pi*3.93*f*q)*np.exp(-q*14)+.12*np.sin(2*np.pi*9.2*f*q)*np.exp(-q*30))*db(v)
def thud(v,d=.7):                              # 바위: 휴대폰에서도 들리게 배음을 넣은 '쿵'
    q=np.arange(int(d*R))/R; f=150*np.exp(-q*5)+62; ph=2*np.pi*np.cumsum(f)/R; x=sum(np.sin(k*ph)/k for k in (1,2,3,4,5))*np.exp(-q*7); return x/abs(x).max()*db(v)
w=rd('wave.mp3',2,30); w=w/np.sqrt((w**2).mean()); amb=np.interp(np.arange(N)/R,[0,7,9.2,9.6,12.4,13,21.2,21.8,25.1],[db(-37),db(-37),db(-31),db(-25),db(-27),db(-38),db(-38),db(-27),db(-30)]); o+=(np.resize(w,N)*amb).astype(np.float32)
wb=pk(rd('wb.mp3'),-7); low=spd(wb,.8)
put(bell(783.99,-15,.5),.08)
for b in (1.5,7.1,12.7):
    put(low,b+.9); put(low,b+1.5); put(spd(wb,1.25),b+2.1,1.15); put(bell(1046.5,-12,.9),b+2.1)
    for k,f in enumerate((1318.5,987.77,739.99)): put(bell(f,-13-2*k,.45),b+2.95+.16*k)
sn=pk(rd('snip2.mp3',.0,2.0),-10)
put(fade(sn),3.72); put(fade(sn),5.9,.45)
put(thud(-6),9.22); put(thud(-16,.5),9.46)
g=pk(rd('gek.mp3',.95,.85),-9); put(fade(g),14.95); put(fade(g),16.9,.5)
for k in range(3):
    t=18.3+1.06*k; put(low,t+.02,.8)
    for j in range(3): put(bell(659.26*2**([0,4,7][j]/12),-17,.3),t+.14+.12*j)
for t,f in ((21.92,587.33),(22.32,739.99),(22.72,987.77)): put(low,t,.7); put(bell(f,-13,.7),t)
o=np.tanh(o*.8); print('최대',round(20*np.log10(abs(o).max()),1),[round(float(20*np.log10(np.sqrt((o[int(i*R):int((i+1)*R)]**2).mean())+1e-6))) for i in range(25)])
x=wave.open(O,'wb'); x.setnchannels(1); x.setsampwidth(2); x.setframerate(R); x.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); x.close()
