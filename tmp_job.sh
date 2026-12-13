mkdir -p tmp_out/r4 tmp_out/img
R(){ n=$1; shift; python3 automation/read_article.py --chars 2600 "$@" > tmp_out/r4/$n.txt 2>&1; }
S(){ n=$1; shift; python3 automation/read_article.py --chars 1500 --n 5 --search "$@" > tmp_out/r4/$n.txt 2>&1; }
R ai1 "https://n.news.naver.com/mnews/article/421/0009341913"
R ai2 "https://n.news.naver.com/mnews/article/138/0002251890"
S ai3 "모두의 AI 010 전화 카카오톡 15일"
R nv1 "https://n.news.naver.com/article/366/0001211284"
S nv2 "엔비디아 신입 주식 추가 지급"
R nf2 "https://n.news.naver.com/mnews/article/082/0001411528"
R nf1 "https://n.news.naver.com/mnews/article/092/0002449328"
R job2 "https://n.news.naver.com/mnews/article/656/0000195349"
R kf2 "https://n.news.naver.com/mnews/article/052/0002446098"
python3 - <<'P' > tmp_out/img/log.txt 2>&1
import urllib.request, io
from PIL import Image
L = """2026-12-13.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052756_b58950e9-9a6e-4890-a69b-5d8d15600cb7.png
2026-12-13-01.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052755_dcd79e7a-583f-4195-b5ff-99fbc12c0be6.png
2026-12-13-02.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052755_22479869-b50a-45a8-9436-efb7efc0676c.png
2026-12-13-03.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052755_288f5c8e-cc30-4bf7-936c-51273e31ffe5.png
2026-12-13-04.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052757_d41252a9-9af3-4da8-9aae-2c87d8f25155.png
2026-12-13-05.jpg https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261213_052756_339970e8-3597-44fe-8dda-0ae8e8a6e1a5.png"""
for line in L.splitlines():
    name, url = line.split()
    try:
        data = urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
        im = Image.open(io.BytesIO(data)).convert("RGB")
        im.save("tmp_out/img/" + name, quality=88)
        print(name, im.size)
    except Exception as e:
        print(name, "FAIL", e)
P
