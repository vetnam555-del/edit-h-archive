NEED_BROWSER=1
set -e
mkdir -p tmp_out/eve
curl -sSL --max-time 90 -o tmp_out/eve/hf.png "https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM/hf_20261212_115715_54bc2a7b-0020-4d17-a00b-e0334b17db21.png"
ffmpeg -y -loglevel error -i tmp_out/eve/hf.png -q:v 3 assets/photos/2026-12-12-evening.jpg
cp assets/photos/2026-12-12-evening.jpg tmp_out/eve/
python3 automation/evening_cards.py automation/evening/2026-12-12.json > tmp_out/eve/build.log 2>&1 || true
cp -r instagram/2026-12-12-evening tmp_out/eve/out 2>/dev/null || true
ls -R tmp_out/eve >> tmp_out/eve/build.log
