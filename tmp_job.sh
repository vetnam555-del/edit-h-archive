NEED_BROWSER=1
set -x
pip install -q pillow
mkdir -p tmp_out/e3 tmp_dl
B=https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM
dl(){ curl -sSfL -o tmp_dl/$1.png "$B/$2" ; }
dl c hf_20261213_062951_0318fde5-9168-499e-9db1-c7f0019e7db8.png
dl 2 hf_20261213_062949_cd64baa4-c30c-4ca7-a77f-99752972b041.png
dl 3 hf_20261213_062948_37dea2b2-c1e0-489d-b3f3-7cc24cc8d955.png
dl 5 hf_20261213_062952_c23d9b7a-a1f2-4bb0-8fef-35d01bf53482.png
dl 6 hf_20261213_062951_d2f5fcdd-909a-4977-b454-b53186d8610e.png
dl 7 hf_20261213_062949_c4c3ea02-824c-419a-9e54-a6fe55ebe79a.png
python3 - <<'P'
from PIL import Image
m={'c':('assets/photos/2026-12-13-evening.jpg',(1200,1600))}
for k in '23567': m[k]=(f'assets/photos/2026-12-13-evening-{k}.jpg',(1600,900))
for k,(out,sz) in m.items():
    im=Image.open(f'tmp_dl/{k}.png').convert('RGB')
    w,h=im.size; tw,th=sz; r=max(tw/w,th/h); im=im.resize((round(w*r),round(h*r)),Image.LANCZOS)
    x=(im.size[0]-tw)//2; y=(im.size[1]-th)//2; im.crop((x,y,x+tw,y+th)).save(out,quality=88)
    print(out, im.size)
P
rm -rf tmp_dl
python3 automation/evening_cards.py automation/evening/2026-12-13.json > tmp_out/e3/build.txt 2>&1; echo "exit $?" >> tmp_out/e3/build.txt
python3 - <<'P'
from PIL import Image
import glob
fs=sorted(glob.glob('instagram/2026-12-13-evening/ig/0*.jpg')) or sorted(glob.glob('instagram/2026-12-13-evening/*.png'))
print(fs)
ims=[Image.open(f).convert('RGB') for f in fs]
for i,im in enumerate(ims):
    im.resize((im.width//2,im.height//2)).save(f'tmp_out/e3/card{i+1}.jpg',quality=80)
P
ls -R instagram/2026-12-13-evening > tmp_out/e3/ls.txt
