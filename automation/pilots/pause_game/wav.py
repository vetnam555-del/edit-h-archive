import os,subprocess,numpy as np,wave
S=os.environ.get('GAME_DIR','.')+'/snd/'; R=48000
def rd(f,ss=0,t=None): return np.frombuffer(subprocess.run(['ffmpeg','-nostdin','-v','error','-ss',str(ss),'-i',S+f,*(['-t',str(t)] if t else []),'-f','f32le','-ac','1','-ar',str(R),'-'],capture_output=True).stdout,np.float32).astype(np.float64)
bowl=rd('473813_2979910.mp3',2.0,5); on=int(np.argmax(np.abs(bowl)>.02*1.5)); bowl=bowl[max(on-60,0):]; bowl/=np.abs(bowl).max(); bell=rd('668647_1431924.mp3'); on=int(np.argmax(np.abs(bell)>.06)); bell=bell[max(on-60,0):]; bell/=np.abs(bell).max()
wind=rd('165526_1661766.mp3',20,40); wind-=wind.mean(); wind/=np.sqrt((wind**2).mean())
def tone(x,r,L,fade): 
    n=int(L*R); i=np.arange(n)*r; y=np.interp(i,np.arange(len(x)),x,right=0); return y*np.exp(-np.arange(n)/R/fade)*np.clip((n-np.arange(n))/(R*.05),0,1)
T=27.2; mix=np.zeros(int((T+1.2)*R)); 
def add(t,y,g): a=int(t*R); y=y[:len(mix)-a]; mix[a:a+len(y)]+=y*g
def hit(t,g=1.): add(t,tone(bell,1.,3.2,1.6),.62*g); add(t,tone(bowl,1.5,1.6,.7),.34*g)
hit(.03,.8)
for off,go,h in ((2.8,1.0,3.4),(7.8,1.1,3.3),(12.4,1.4,3.5)):
    for k in range(3): add(off+go+(h-go)*k/3,tone(bowl,1.,.9,.35),.30+.05*k)
    hit(off+h)
for t in (17.42,18.72,20.02): hit(t,.6)
sc=[1,1.125,1.25,1.5,1.6667,2.,1.6667,1.5,1.25,1.5,1.6667,2.,2.25,2.,1.6667,1.5,1.6667,2.]
for r in range(18): add(21.4+.25+r*.155,tone(bowl,sc[r],1.1,.4),.20)
bed=wind[:len(mix)]*.022; f=int(.25*R); bed[:f]*=np.linspace(.3,1,f); mix+=bed; pk=np.abs(mix).max(); mix*=.84/pk
with wave.open('mix.wav','wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(R); w.writeframes((mix*32767).astype(np.int16).tobytes())
e=np.sqrt(np.mean(mix[:len(mix)//4800*4800].reshape(-1,4800)**2,1)); print('0.1초마다 가장 작은 소리 dB',round(float(20*np.log10(e.min()+1e-9)),1),'중간',round(float(20*np.log10(np.median(e))),1),'가장 큰',round(float(20*np.log10(e.max())),1),'원래 꼭대기',round(float(pk),2))
