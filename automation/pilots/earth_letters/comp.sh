# 조각을 잇고(base) 겹칠 그림을 한 형식으로 모은 뒤(ov) 얹는다 — 투명한 장과 꽉 찬 장이 섞인 그림 묶음을 바로 얹으면 ffmpeg 가 장을 잃는다
cd GAME_DIR/v
L="b1 zero two b2 k l p1 c j b4 site b3"; I=""; F=""; n=0
for x in $L; do I="$I -i $x.mp4"; F="${F}[${n}:v]settb=1/30,setpts=N,setsar=1,format=yuv420p[c${n}];"; n=$((n+1)); done
C=""; for i in $(seq 0 $((n-1))); do C="${C}[c${i}]"; done
ffmpeg -nostdin -v error -y $I -filter_complex "${F}${C}concat=n=$n:v=1:a=0,settb=1/30,setpts=N[a]" -map "[a]" -r 30 -c:v libx264 -crf 12 -preset ultrafast base.mp4 &
ffmpeg -nostdin -v error -y -framerate 30 -i ../nf/%05d.png -vf format=bgra -c:v ffv1 -level 3 -slices 4 -pix_fmt bgra ov.mkv & wait
ffmpeg -nostdin -v error -y -i base.mp4 -i ov.mkv -i ../mix.wav -filter_complex "[0:v][1:v]overlay=0:0:format=auto,format=yuv420p[v]" -map "[v]" -map 2:a -t 28.1 -r 30 -c:v libx264 -crf 14 -preset veryfast -c:a aac -b:a 192k ../name.mp4
