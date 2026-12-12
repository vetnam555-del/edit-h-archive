mkdir -p tmp_out
python3 automation/fetch_headlines.py > tmp_out/eve_headlines.txt 2>&1
python3 automation/fetch_trends.py --hours 14 > tmp_out/eve_trends.txt 2>&1
