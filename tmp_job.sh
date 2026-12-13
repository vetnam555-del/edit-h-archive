NEED_BROWSER=1
set -x
pip install -q pillow
sudo apt-get update -qq >/dev/null 2>&1; sudo apt-get install -y -qq ffmpeg >/dev/null 2>&1
mkdir -p tmp_out/e5
rm -rf instagram/2026-12-13-evening
python3 automation/evening_cards.py automation/evening/2026-12-13.json > tmp_out/e5/build.txt 2>&1; echo "exit $?" >> tmp_out/e5/build.txt
python3 - <<'P'
from PIL import Image
import glob
fs=sorted(glob.glob('instagram/2026-12-13-evening/ig/0*.jpg'))
for f in fs:
    im=Image.open(f).convert('RGB'); im.resize((im.width//2,im.height//2)).save('tmp_out/e5/'+f.split('/')[-1][:2]+'.jpg',quality=80)
P
ls -R instagram/2026-12-13-evening > tmp_out/e5/ls.txt
cp instagram/2026-12-13-evening/caption*.txt instagram/2026-12-13-evening/*comment* tmp_out/e5/ 2>/dev/null
