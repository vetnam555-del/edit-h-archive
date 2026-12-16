pip install -q pillow
python3 automation/read_article.py "https://n.news.naver.com/mnews/article/468/0001287359" --photo /tmp/t1.jpg
python3 automation/read_article.py --search "연말정산 학원비" --n 2 | head -6
u=$(python3 automation/read_article.py --search "코스피" --n 1 | grep -o 'https://n.news[^ ]*' | head -1); echo $u
python3 automation/read_article.py "$u" --photo /tmp/t2.jpg
python3 -c "from PIL import Image;[print(f,Image.open(f).size) for f in ['/tmp/t1.jpg','/tmp/t2.jpg']]"
