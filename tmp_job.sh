NEED_BROWSER=1
sudo apt-get install -y ffmpeg > /dev/null 2>&1
mkdir -p tmp_out/eve
python3 automation/evening_cards.py automation/evening/2026-12-12.json > tmp_out/eve/build.log 2>&1 || echo "BUILD EXIT $?" >> tmp_out/eve/build.log
rm -rf tmp_out/eve/out; cp -r instagram/2026-12-12-evening tmp_out/eve/out 2>/dev/null || true
ls -R tmp_out/eve >> tmp_out/eve/build.log
# rebuild 1797077731
