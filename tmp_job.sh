NEED_BROWSER=1
pip install -q pillow
sudo apt-get install -y -qq fonts-nanum >/dev/null 2>&1
mkdir -p tmp_out/e8
python3 tmp_mock.py > tmp_out/e8/log.txt 2>&1
