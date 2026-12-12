mkdir -p tmp_out/pul
python3 - <<'PY'
import urllib.request,re,html,urllib.parse
q=urllib.parse.quote('풀무원 개인정보 유출 57만')
r=urllib.request.urlopen(urllib.request.Request(f'https://news.google.com/rss/search?q={q}&hl=ko&gl=KR&ceid=KR:ko',headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read().decode()
items=re.findall(r'<item>(.*?)</item>',r,re.S)[:15]
with open('tmp_out/pul/rss.txt','w') as f:
  for it in items:
    t=html.unescape(re.search(r'<title>(.*?)</title>',it).group(1)); d=re.search(r'<pubDate>(.*?)</pubDate>',it).group(1)
    f.write(f"{d} | {t}\n")
PY
python3 automation/read_article.py "https://www.econovill.com/news/articleView.html?idxno=760585" > tmp_out/pul/econovill.txt 2>&1
python3 - <<'PY'
import urllib.request,re,html,urllib.parse,subprocess
q=urllib.parse.quote('풀무원 개인정보 유출')
for sec in ['']:
  r=urllib.request.urlopen(urllib.request.Request(f'https://search.naver.com/search.naver?where=news&query={q}&sort=1',headers={'User-Agent':'Mozilla/5.0'}),timeout=30).read().decode('utf-8','ignore')
  urls=list(dict.fromkeys(re.findall(r'https://n\.news\.naver\.com/mnews/article/\d+/\d+',r)))[:6]
  open('tmp_out/pul/naver_urls.txt','w').write("\n".join(urls))
  for i,u in enumerate(urls):
    out=subprocess.run(['python3','automation/read_article.py',u],capture_output=True,text=True,timeout=90)
    open(f'tmp_out/pul/n{i}.txt','w').write(u+"\n"+out.stdout[:5000]+out.stderr[-500:])
PY
