mkdir -p tmp_out/e1
python3 automation/fetch_trends.py --hours 14 > tmp_out/e1/trends.txt 2>&1
python3 automation/fetch_headlines.py > tmp_out/e1/headlines.txt 2>&1
S(){ n=$1; shift; python3 automation/read_article.py --chars 700 --n 8 --search "$@" > tmp_out/e1/$n.txt 2>&1; }
S a1 "AI 에이전트 쇼핑 결제"
S a2 "생성형 AI 광고 마케팅 도구"
S a3 "오픈AI 챗GPT 신기능"
S a4 "구글 제미나이 한국"
S a5 "네이버 AI 브리핑 쇼핑"
S a6 "AI 광고 카카오"
S a7 "AI 저작권 생성형"
S a8 "AWS 쇼핑 에이전트"
git checkout -q -- automation/headlines automation/trends 2>/dev/null || true
