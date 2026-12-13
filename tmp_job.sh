mkdir -p tmp_out/src
python3 automation/fetch_headlines.py --save > tmp_out/src/headlines.txt 2>&1
python3 automation/fetch_trends.py --save > tmp_out/src/trends.txt 2>&1
python3 automation/fetch_trends.py --hours 30 --grep 단독 AI 에이전트 커머스 광고 플랫폼 구독 종료 출시 앱 > tmp_out/src/trends_grep.txt 2>&1
python3 automation/fetch_releases.py > tmp_out/src/releases.txt 2>&1
cp automation/headlines/2026-12-13.json automation/trends/2026-12-13.json tmp_out/src/ 2>/dev/null
