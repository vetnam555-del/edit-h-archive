mkdir -p tmp_out/r3 tmp_out/img
S(){ n=$1; shift; python3 automation/read_article.py --chars 1500 --n 5 --search "$@" > tmp_out/r3/$n.txt 2>&1; }
S aws1 "에이전트코어 페이먼츠"
S aws2 "AWS 쇼핑 에이전트 결제 승인"
S job1 "직장갑질119 구조조정 설문"
S phone1 "카운터포인트 중고폰 할부"
S muse1 "뮤즈 코레일 예매"
S taxi1 "상암 무인 자율주행택시 라이드플럭스"
python3 automation/read_article.py --chars 2500 "https://n.news.naver.com/mnews/article/092/0002449328" > tmp_out/r3/nf1.txt 2>&1
python3 automation/read_article.py --chars 2500 "https://n.news.naver.com/mnews/article/020/0003769324" > tmp_out/r3/taxi2.txt 2>&1
python3 automation/read_article.py --chars 2500 "https://n.news.naver.com/mnews/article/648/0000053480" > tmp_out/r3/dep2.txt 2>&1
python3 automation/read_article.py --chars 2500 "https://n.news.naver.com/mnews/article/015/0005362800" > tmp_out/r3/st2.txt 2>&1
python3 automation/read_article.py --chars 2500 "https://n.news.naver.com/mnews/article/001/0016495840" > tmp_out/r3/muse2.txt 2>&1
python3 automation/read_article.py --chars 3000 "https://n.news.naver.com/mnews/article/422/0000935805" > tmp_out/r3/sm2.txt 2>&1
while read name url; do curl -sSL -o tmp_out/img/raw.png "$url" && ffmpeg -loglevel error -y -i tmp_out/img/raw.png -q:v 3 tmp_out/img/$name; done <<'L'
2026-12-13.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052756_b58950e9-9a6e-4890-a69b-5d8d15600cb7.png
2026-12-13-01.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052755_dcd79e7a-583f-4195-b5ff-99fbc12c0be6.png
2026-12-13-02.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052755_22479869-b50a-45a8-9436-efb7efc0676c.png
2026-12-13-03.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052755_288f5c8e-cc30-4bf7-936c-51273e31ffe5.png
2026-12-13-04.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052757_d41252a9-9af3-4da8-9aae-2c87d8f25155.png
2026-12-13-05.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052756_339970e8-3597-44fe-8dda-0ae8e8a6e1a5.png
L
rm -f tmp_out/img/raw.png
ls -la tmp_out/img > tmp_out/img/ls.txt
