# run.sh <폴더> <python> <구간 번호…> — 구간을 나눠 굽고 이어 붙인다
cd "$1"; P=$2; shift 2; printf '%s\n' "$@" | xargs -P 3 -I{} $P -I base.py $PWD/w w/b{}.mp4 {}; for i in 0 1 2 3 4 5 6 7 8 9 10 11 12; do echo "file 'b$i.mp4'"; done > w/l.txt; ffmpeg -nostdin -v error -y -f concat -safe 0 -i w/l.txt -c copy w/base.mp4; ffprobe -v error -show_entries stream=nb_frames -of csv=p=0 w/base.mp4
