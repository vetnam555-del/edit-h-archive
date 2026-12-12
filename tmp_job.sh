NEED_BROWSER=1
sudo apt-get install -y ffmpeg > /dev/null 2>&1
mkdir -p tmp_out/eve4
B=https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM
dl() { curl -sfL "$B/$2" -o /tmp/p$1.png && ffmpeg -y -loglevel error -i /tmp/p$1.png -vf "scale=1600:-2" -q:v 3 assets/photos/2026-12-12-evening-$1.jpg && echo "photo $1 ok"; }
#dl 2 hf_20261212_130130_e1c089cb-8827-4988-84c3-9a604cff10ba.png
#dl 3 hf_20261212_130133_07d97f8b-f8d8-4cc7-b9c2-06b8d7aee524.png
#dl 5 hf_20261212_130130_0f9f5f55-a35b-46a8-9220-38fe529d3683.png
#dl 6 hf_20261212_130132_95368222-9e28-46fd-bb6c-a89142262001.png
#dl 7 hf_20261212_130131_836a437e-feb0-457b-8b04-6308e945aeff.png
#dl 8 hf_20261212_130132_76c26465-881f-4686-8304-6212b1eb0db9.png
python3 automation/evening_cards.py automation/evening/2026-12-12.json > tmp_out/eve4/build.log 2>&1 || echo "BUILD EXIT $?" >> tmp_out/eve4/build.log
rm -rf tmp_out/eve4/out; cp -r instagram/2026-12-12-evening tmp_out/eve4/out 2>/dev/null || true
cd tmp_out/eve4/out/ig && ffmpeg -y -loglevel error -i 01_edit_h_2026-12-12-evening.jpg -i 02_edit_h_2026-12-12-evening.jpg -i 03_edit_h_2026-12-12-evening.jpg -i 04_edit_h_2026-12-12-evening.jpg -i 05_edit_h_2026-12-12-evening.jpg -i 06_edit_h_2026-12-12-evening.jpg -i 07_edit_h_2026-12-12-evening.jpg -i 08_edit_h_2026-12-12-evening.jpg -filter_complex "[0][1][2][3]hstack=4[t];[4][5][6][7]hstack=4[b];[t][b]vstack,scale=2160:-2" -q:v 3 ../../montage.jpg; cd -
ls -R tmp_out/eve4 >> tmp_out/eve4/build.log
