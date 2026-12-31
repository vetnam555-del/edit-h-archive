# 나사 사이트를 쓰는 화면 3.4초(102장): 실제로 찍은 장을 실제 걸린 시간에 맞춰 놓고, 톡 친 뒤에는 땅 이름 쪽으로 다가간다
import cv2,json,numpy as np,subprocess
D='site/k/'; J=json.load(open(D+'t.json')); im=[cv2.imread(f'{D}{i:03d}.png') for i in range(J['n'])]; T=J['T']; n0=J['n0']; W,H=1080,860
def pick(t):
    if t<.15: return 0
    if t<.6: return 1+min(2,int((t-.15)/.15))
    if t<1.85:
        ms=(t-.6)*1000*1.6; k=3
        for a,i in T:
            if a<=ms: k=i
        return min(k,n0-1)
    return min(J['n']-1,n0+int((t-1.85)/.05))
p=subprocess.Popen(['ffmpeg','-loglevel','error','-y','-f','rawvideo','-pix_fmt','bgr24','-s',f'{W}x{H}','-r','30','-i','-','-c:v','libx264','-crf','12','-preset','fast','-pix_fmt','yuv420p','v/site.mp4'],stdin=subprocess.PIPE)
for f in range(102):
    t=f/30; a=im[pick(t)]; a=np.vstack([a[60:],np.full((60,W,3),244,np.uint8)]); u=np.clip((t-2.1)/.45,0,1); u=u*u*(3-2*u); q=1+.5*u
    # 다가가는 자리: 땅 이름(가로 가운데, 세로 710)과 첫 글자가 함께 보이게
    cx,cy=540-60*u,430+170*u; M=np.float32([[q,0,540-q*cx],[0,q,430-q*cy]]); b=cv2.warpAffine(a,M,(W,H),flags=cv2.INTER_CUBIC,borderMode=cv2.BORDER_CONSTANT,borderValue=(244,244,244)); p.stdin.write(b.tobytes())
p.stdin.close(); p.wait()
