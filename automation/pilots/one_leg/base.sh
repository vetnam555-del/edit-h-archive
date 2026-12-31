# '눈 감고 한 발로' 바탕 1080x860 — base.sh <원본 폴더> <작업 폴더>. 줄마다: 이름 원본 시작 길이 자를 자리
F=$1; cd "$2"; EQ="eq=saturation=1.08:contrast=1.03"
cut(){ ffmpeg -nostdin -v error -y -ss $3 -t $4 -i $F/$2.mp4 -an -vf "crop=$5,scale=1080:860:flags=lanczos,fps=30,setsar=1,$EQ,format=yuv420p${6:+,$6}" -t $4 -c:v libx264 -crf 13 -preset veryfast b/$1.mp4; }
cut a1 egret 2.0 1.3 1356:1080:290:0 & cut a2 egret 13.0 1.5 1300:1035:230:45 & cut b egret 8.3 1.9 760:605:470:475 & cut c carabo 12.25 1.8 1130:900:355:60 & wait
cut d espa 26.3 1.9 1306:1040:260:40 & cut d2 egret 6.6 1.9 1356:1080:324:0 & cut e egret 8.6 1.8 1356:1080:324:0 & cut cov egret 14.0 0.6 1356:1080:250:0 & wait
cut f1 egret 1.8 10.5 1356:1080:324:0 & cut f2 egret 12.5 5.9 1356:1080:250:0 & cut g egret 18.4 3.6 1356:1080:250:0 "gblur=sigma=16,eq=brightness=-0.16:saturation=0.9" & wait
for k in a1 a2 b c d d2 e f1 f2 g cov; do echo "file '$k.mp4'"; done > b/l.txt
