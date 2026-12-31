# 합친 영상에서 갑자기 바뀌는 곳(ffmpeg scene 점수) — 구간 경계는 빼고 보여 준다: jump.py <영상> <경계 초,…> [기준]
import subprocess,sys,re
v,cuts,th=sys.argv[1],[float(x) for x in sys.argv[2].split(',')],float(sys.argv[3]) if len(sys.argv)>3 else .10
r=subprocess.run(['ffmpeg','-nostdin','-i',v,'-vf',f"select='gt(scene,{th})',metadata=print:file=-",'-an','-f','null','-'],capture_output=True,text=True).stdout
t=None
for l in r.splitlines():
    m=re.search(r'pts_time:([\d.]+)',l); t=float(m.group(1)) if m else t
    m=re.search(r'scene_score=([\d.]+)',l)
    if m and min(abs(t-c) for c in cuts)>.05: print(f'{t:6.2f}초 {float(m.group(1)):.3f}')
