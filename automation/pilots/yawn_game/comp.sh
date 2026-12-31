cd "$1"   # 겹칠 그림은 2.0초(60번)부터
ffmpeg -nostdin -v error -y -framerate 30 -start_number 60 -i ov/%05d.png -vf format=bgra -c:v ffv1 -threads 4 ov.mkv
ffmpeg -nostdin -v error -y -i w/base.mp4 -i ov.mkv -i mix.wav -filter_complex "[1:v]setpts=PTS-STARTPTS+2.0/TB[o];[0:v][o]overlay=0:0:format=auto:eof_action=pass,format=yuv420p[v]" -map "[v]" -map 2:a -r 30 -c:v libx264 -crf 14 -preset veryfast -c:a aac -b:a 192k -af apad -t 27.8 game.mp4
