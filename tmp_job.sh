NEED_BROWSER=1
pip install -q pillow > /dev/null 2>&1
mkdir -p tmp_out/b7
python3 - <<'P' > tmp_out/b7/img.txt 2>&1
import urllib.request, io
from PIL import Image
B="https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/"
L = """2026-12-13.jpg hf_20261213_052756_b58950e9-9a6e-4890-a69b-5d8d15600cb7.png
2026-12-13-01.jpg hf_20261213_052755_dcd79e7a-583f-4195-b5ff-99fbc12c0be6.png
2026-12-13-02.jpg hf_20261213_052755_22479869-b50a-45a8-9436-efb7efc0676c.png
2026-12-13-03.jpg hf_20261213_053323_5ad5f0e8-bec6-45bd-ae14-85a3f1958759.png
2026-12-13-04.jpg hf_20261213_052757_d41252a9-9af3-4da8-9aae-2c87d8f25155.png
2026-12-13-05.jpg hf_20261213_052756_339970e8-3597-44fe-8dda-0ae8e8a6e1a5.png"""
for line in L.splitlines():
    name, f = line.split()
    data = urllib.request.urlopen(urllib.request.Request(B+f, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
    im = Image.open(io.BytesIO(data)).convert("RGB")
    im.save("assets/photos/" + name, quality=88)
    print(name, im.size)
P
python3 automation/check_sources.py --date 2026-12-13 > tmp_out/b7/sources.txt 2>&1; echo "exit $?" >> tmp_out/b7/sources.txt
python3 automation/build_issue.py 2026-12-13 > tmp_out/b7/build.txt 2>&1; echo "exit $?" >> tmp_out/b7/build.txt
python3 - <<'P' > tmp_out/b7/montage.txt 2>&1
from PIL import Image
import glob
fs=sorted(glob.glob("instagram/2026-12-13/0*_edit_h_*.png"))
print(fs)
ims=[Image.open(f).convert("RGB") for f in fs]
w=540; h=int(ims[0].height*w/ims[0].width)
for half,group in enumerate([ims[:5],ims[5:]]):
    M=Image.new("RGB",(w*len(group),h),"white")
    for i,im in enumerate(group): M.paste(im.resize((w,h)),(i*w,0))
    M.save(f"tmp_out/b7/cards{half}.jpg",quality=80)
P
cp instagram/2026-12-13/04_edit_h_2026-12-13_deep.png tmp_out/b7/deep.png
npx playwright screenshot --viewport-size=420,2400 --full-page "file://$PWD/2026-12-13.html" tmp_out/b7/mail.png > /dev/null 2>&1 || true
