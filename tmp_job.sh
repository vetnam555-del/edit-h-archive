mkdir -p tmp_out/e2
R(){ n=$1; shift; python3 automation/read_article.py --chars 4000 "$@" > tmp_out/e2/$n.txt 2>&1; }
S(){ n=$1; shift; python3 automation/read_article.py --chars 800 --n 8 --search "$@" > tmp_out/e2/$n.txt 2>&1; }
R g1 "https://n.news.naver.com/mnews/article/468/0001287359"
R g2 "https://n.news.naver.com/mnews/article/658/0000163794"
S s1 "젠틀몬스터 인텔리전트 아이웨어 가격"
S s2 "젠틀몬스터 구글 삼성 AI 안경 출시"
S s3 "와비파커 AI 안경 구글"
