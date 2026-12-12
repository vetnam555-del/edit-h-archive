set -x
python3 automation/fetch_headlines.py --save > tmp_out/head.txt 2>&1
python3 automation/fetch_trends.py --save > tmp_out/trends.txt 2>&1
python3 automation/fetch_trends.py --hours 30 --grep 단독 AI 에이전트 커머스 광고 플랫폼 구독 종료 출시 앱 > tmp_out/trends_grep.txt 2>&1
python3 automation/fetch_releases.py > tmp_out/rel.txt 2>&1
python3 automation/fetch_anjang.py --since 2026-12-11 > tmp_out/anjang.txt 2>&1
