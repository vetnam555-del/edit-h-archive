# '월요일 지우는 법' 바탕 1080x860 — base.sh <노루 원본.mp4> <작업 폴더>
V=$1; cd "$2"
FC="crop=930:740:144:714"; FW="lutrgb=r='clip((val-10)*1.95,0,255)':g='clip((val-16)*1.62,0,255)':b='clip((val-10)*1.62,0,255)',eq=gamma=1.16:saturation=1.12,hqdn3d=2:2:4:4,scale=1080:860:flags=lanczos,unsharp=5:5:0.6,setsar=1"
BC="crop=1080:860:0:900"; BW="lutrgb=r='clip((val-28)*1.62,0,255)':g='clip((val-38)*1.42,0,255)':b='clip((val-32)*1.40,0,255)',eq=gamma=1.02:saturation=1.15,hqdn3d=2:2:4:4,unsharp=5:5:0.5,setsar=1"
E="-an -c:v libx264 -crf 14 -preset veryfast -pix_fmt yuv420p"
ffmpeg -nostdin -v error -y -ss 24.9 -t 2.4 -i $V -vf "$FC,$FW,framerate=fps=30" -t 2.4 $E b/a.mp4 &
# 가만히 있는 얼굴 27.3~32.2초를 0.7배로 늦춰 앞으로 7초, 거꾸로 7초
ffmpeg -nostdin -v error -y -ss 27.3 -t 4.9 -i $V -filter_complex "[0:v]$FC,$FW,setpts=PTS/0.7,framerate=fps=30,trim=end_frame=209,setpts=N/30/TB,split[p][q];[q]reverse,setpts=N/30/TB[r];[p][r]concat=n=2:v=1,fps=30" $E b/loop.mp4 & wait
ffmpeg -nostdin -v error -y -ss 18.5 -t 2.6 -i $V -vf "$BC,$BW,framerate=fps=30" -t 2.6 $E b/j.mp4 & wait
ffmpeg -nostdin -v error -y -ss 15.25 -t 2.6 -i $V -vf "$BC,$BW,framerate=fps=30" -t 2.6 $E b/h.mp4 &
ffmpeg -nostdin -v error -y -stream_loop 1 -i b/loop.mp4 -vf "trim=end_frame=570,setpts=N/30/TB" $E b/l1.mp4 &
ffmpeg -nostdin -v error -y -ss 26.0 -t 6.5 -i $V -vf "$FC,$FW,setpts=PTS/0.914,framerate=fps=30,trim=end_frame=210,setpts=N/30/TB" $E b/l2.mp4 &   # 두 번째는 고개를 다시 드는 데서 시작(가만히만 있으면 검수가 정지 사진으로 본다)
ffmpeg -nostdin -v error -y -i b/loop.mp4 -vf "trim=start_frame=20:end_frame=38,setpts=N/30/TB" $E b/cov.mp4 & wait
for k in a l1 h l2 j cov; do echo "file '$k.mp4'"; done > b/l.txt
