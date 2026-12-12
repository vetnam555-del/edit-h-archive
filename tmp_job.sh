NEED_BROWSER=1
set -x
B=https://d8j0ntlcm91z4.cloudfront.net/user_393frgdfobPEaoW5VmHQW6B6OLM
mkdir -p tmp_out/hf
curl -sSf -o tmp_out/hf/0.png "$B/hf_20261212_025959_1bcc8393-5e11-4d35-8973-7efcaa484c8d.png"
curl -sSf -o tmp_out/hf/1.png "$B/hf_20261212_025957_a00ce695-aff6-4277-821e-cec32b3dcfab.png"
curl -sSf -o tmp_out/hf/2.png "$B/hf_20261212_025957_a885e970-6681-4c0e-a8f3-4d5e8a34de60.png"
curl -sSf -o tmp_out/hf/3.png "$B/hf_20261212_025959_b522c27e-2a82-4e8d-9fe0-4b1cc79a73eb.png"
curl -sSf -o tmp_out/hf/4.png "$B/hf_20261212_025959_696859e0-8195-4ce1-8673-87d619815234.png"
curl -sSf -o tmp_out/hf/5.png "$B/hf_20261212_025958_ca4c9153-1ada-461f-817c-bf0a962e84be.png"
sudo apt-get install -y -qq ffmpeg >/dev/null 2>&1 || true
ffmpeg -y -loglevel error -i tmp_out/hf/0.png -q:v 3 assets/photos/2026-12-12.jpg
for n in 1 2 3 4 5; do ffmpeg -y -loglevel error -i tmp_out/hf/$n.png -q:v 3 assets/photos/2026-12-12-0$n.jpg; done
rm -rf tmp_out/hf
ls -la assets/photos/2026-12-12*
python3 automation/build_issue.py 2026-12-12 --check
python3 automation/build_issue.py 2026-12-12
grep -c pretendardvariable-dynamic-subset 2026-12-12.html
ls instagram/2026-12-12/ig/
rm -rf tmp_out/cards tmp_out/nl_*.png
node automation/preview_newsletter.cjs 2026-12-12.html tmp_out/nl
