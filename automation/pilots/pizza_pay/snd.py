# '월급이 피자 한 판이면' 소리 — 말은 피자 영상을 찍은 사람의 진짜 목소리, 퐁(882265)은 Freesound CC0, 칼질·쿵·바삭·똑딱·딩동댕은 직접 만든 음: snd.py <원본 mp4> <퐁.mp3> <출력 wav>
import subprocess,sys,json,numpy as np,wave
SRC,P,O=sys.argv[1:4]; R=48000; TOT=29.3; N=int(TOT*R); o=np.zeros(N,np.float32); vo=np.zeros(N,np.float32); db=lambda v:10**(v/20); rng=np.random.default_rng(5); TL=json.load(open('tl.json'))
def rd(f,ss=0,t=None,af='anull'): return np.frombuffer(subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(ss)]+(['-t',str(t)] if t else [])+['-i',f,'-vn','-af',af,'-ac','1','-ar',str(R),'-f','f32le','-'],capture_output=True,check=True).stdout,np.float32)
def put(x,t,g=1,b=None):
    b=o if b is None else b; i=int(t*R); x=x[:max(0,N-i)]; b[i:i+len(x)]+=(x*g).astype(np.float32)
def fade(x,a=.02,b=.05):
    q=np.arange(len(x))/R; return x*np.minimum(1,np.minimum(q/a,(len(x)/R-q)/b))
pk=lambda x,v: x*db(v)/abs(x).max(); rms=lambda x,v: x*db(v)/np.sqrt((x**2).mean()+1e-9)
def band(n,lo,hi):
    X=np.fft.rfft(rng.standard_normal(n)); f=np.fft.rfftfreq(n,1/R); X*=1/(1+np.exp(-(np.log(f+1)-np.log(lo))*9))*1/(1+np.exp((np.log(f+1)-np.log(hi))*9)); return np.fft.irfft(X,n)
def bell(f,v,d=.9):
    q=np.arange(int(d*R))/R; return (np.sin(2*np.pi*f*q)*np.exp(-q*5)+.32*np.sin(2*np.pi*3.93*f*q)*np.exp(-q*14)+.12*np.sin(2*np.pi*9.2*f*q)*np.exp(-q*30))*db(v)
def tick(v,f=1900):
    q=np.arange(int(.05*R))/R; return (np.sin(2*np.pi*f*q)+.5*np.sin(2*np.pi*2.7*f*q))*np.exp(-q*110)*db(v)
def chop(v,k=0):                                                 # 바삭한 빵을 써는 칼질 한 번
    n=int(.16*R); q=np.arange(n)/R; x=band(n,1700,7600)*np.exp(-q*62)*1.2+band(n,500,2200)*np.exp(-q*40)*.6; x=x/abs(x).max()+.75*np.sin(2*np.pi*(205+9*k)*q)*np.exp(-q*46); return pk(x,v)
def thud(v):                                                      # 피자가 팬에 툭
    n=int(.7*R); q=np.arange(n)/R; x=1.2*np.sin(2*np.pi*(62*q+18*(1-np.exp(-q*22))/22*2))*np.exp(-q*13)+.16*sum(np.sin(2*np.pi*f*q+i)*np.exp(-q*(16+3*i)) for i,f in enumerate((611,1187,1743,2510)))+band(n,250,1800)*.09*np.exp(-q*30); return pk(x,v)
def crunch(v,d=.34):                                              # 한 입 바삭
    n=int(d*R); x=np.zeros(n)
    for t in np.sort(rng.random(13))*(d-.05):
        m=int(.035*R); i=int(t*R); y=band(m,700,5200)*np.exp(-np.arange(m)/R*120)*(.5+rng.random()); x[i:i+m]+=y[:max(0,n-i)]
    return pk(x,v)
def swish(d,lo,hi,v):
    n=int(d*R); return pk(band(n,lo,hi)*np.sin(np.pi*np.linspace(0,1,n)**.8)**1.6,v)
# 말
hp='highpass=f=85,lowpass=f=11500,afftdn=nr=8'
for a,b,t in ((558.62,559.46,.10),(560.76,561.42,1.36),(576.86,580.30,17.70),(583.64,584.80,27.96)): put(rms(fade(rd(SRC,a,b-a,hp),.03,.06),-17),t,b=vo)
# 지글지글(갓 구운 피자)
n=N; bed=band(n,2600,9000)*.12; k=rng.random(n)<16/R; im=np.where(k,rng.random(n),0); q=np.arange(int(.012*R))/R; bed+=np.convolve(im,np.sin(2*np.pi*4300*q)*np.exp(-q*420),'same')*1.1; put(rms(fade(bed,.4,.5),-37),0)
put(swish(1.2,300,1600,-19),.05); put(thud(-4),TL['land']-.02)
for i in range(7): put(chop(-7,i),TL['cut0']+i*TL['cutd'])
for i in range(20): put(tick(-21,1500+35*i),3.0+i*.022)
pl=rd(P); pop=lambda t,v:put(pk(pl,v),t)
for t in (4.12,4.22,4.32): pop(t,-12)
for t in (4.2,5.1,6.0): put(tick(-7),t); put(tick(-15,1500),t+.45)
for t0,t1 in ((TL['p1'],7.62),(TL['p2'],10.32),(TL['p3'],13.17)): put(crunch(-9,.22),t0-.02); put(swish(.5,700,3200,-15),t0+.18); pop(t1,-8)
put(chop(-7,3),TL['half'])
for i in range(17): put(bell(440*2**(i/12),-15,.22),TL['cnt']+i*TL['cntd'])
put(bell(440*2**(17/12),-14,.25),TL['cnt']+17*.07+.08)
for i,(f,d) in enumerate(((783.99,0),(987.77,.13),(1318.51,.27))): put(bell(f,-9,1.1 if i==2 else .7),TL['ans']+d)
put(swish(.4,500,3000,-15),17.45)
for i in range(9): put(tick(-23,1150),17.97+i*.189)
put(tick(-9,2100),21.26); put(tick(-9,2100),21.62); put(crunch(-4,.38),22.10); put(swish(.45,900,4000,-15),22.16); pop(22.24,-10); pop(22.95,-9); pop(23.35,-9)
put(swish(.35,500,3000,-17),24.28)
for i,t in enumerate((24.55,24.82,25.09)): pop(t,-10); put(bell((659.26,739.99,830.61)[i],-14,.4),t)
for i in range(10): put(tick(-19,1500+60*i),25.5+i*.05)
for f,d in ((987.77,0),(1318.51,.12)): put(bell(f,-11,.9),26.0+d)
for i in range(5): pop(27.94+i*.1,-19)
v=vo*1.0; e=np.sqrt(np.convolve(v**2,np.ones(int(.12*R))/int(.12*R),'same')); o=o*(1-.45*np.clip(e/.05,0,1)); o=np.tanh(o+v*1.15)
print('최대',round(20*np.log10(abs(o).max()),1),[round(float(20*np.log10(np.sqrt((o[int(i*R):int((i+1)*R)]**2).mean())+1e-6))) for i in range(29)])
x=wave.open(O,'wb'); x.setnchannels(1); x.setsampwidth(2); x.setframerate(R); x.writeframes((np.clip(o,-1,1)*32767).astype('<i2').tobytes()); x.close()
