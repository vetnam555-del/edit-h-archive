set -x
python3 tmp_scripts/gather.py
python3 automation/fetch_releases.py --read "https://www.korea.kr/briefing/pressReleaseView.do?newsId=156793345" > tmp_out/rel_hyundai.txt 2>&1
