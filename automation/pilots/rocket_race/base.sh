# '로켓 출근길' 바탕 1080x860 — base.sh <원본 폴더> <작업 폴더>  (lapse=나사 저속 촬영, rocket=나사 실시간 촬영)
F=$1; cd "$2"
cut(){ ffmpeg -nostdin -v error -y -ss $3 -t $4 -i $F/$2.mp4 -an -vf "crop=$5,scale=1080:860:flags=lanczos,fps=30,setsar=1,${6:+$6,}format=yuv420p" -t $4 -c:v libx264 -crf 14 -preset veryfast b/$1.mp4; }
cut a lapse 25.5 2.4 "1356:1080:min(400\,40+170*t):0" & cut b lapse 17.2 2.2 1356:1080:100:0 "eq=brightness=0.03:saturation=1.12" & cut c rocket 250.2 4.0 1356:1080:300:0 "eq=brightness=0.05:saturation=1.2" & wait
cut r1 lapse 28.0 4.0 1356:1080:500:0 & cut r2 lapse 52.2 2.4 1356:1080:520:0 & cut r3 lapse 59.9 1.6 1356:1080:282:0 & wait
cut e lapse 65.5 2.8 1356:1080:282:0 & cut f rocket 245.0 2.6 1356:1080:300:0 "eq=brightness=0.05:saturation=1.1" & cut g lapse 76.4 2.4 1356:1080:400:0 & cut cov rocket 268.0 0.6 1356:1080:560:0 "eq=brightness=0.05:saturation=1.25" & wait
for k in a b c r1 r2 r3 e f g cov; do echo "file '$k.mp4'"; done > b/l.txt
