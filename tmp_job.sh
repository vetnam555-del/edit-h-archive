set -x
python3 tmp_scripts/gather.py
python3 automation/fetch_releases.py --read "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156793439" > tmp_out/rel_oil.txt 2>&1
python3 automation/fetch_releases.py --read "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156793326" > tmp_out/rel_flu.txt 2>&1
