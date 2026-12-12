set -u
mkdir -p tmp_out/src
python3 - <<'PY'
import json,re,urllib.request,html
d=json.load(open('content/2026-12-12.json'))
urls=[]
for s in d['big_issue']['sources']: urls.append(('pick',s['url']))
for i,it in enumerate(d['items']):
  for s in it['sources']: urls.append((f'i{i}',s['url']))
for n,(tag,u) in enumerate(urls):
  try:
    r=urllib.request.urlopen(urllib.request.Request(u,headers={'User-Agent':'Mozilla/5.0'}),timeout=20).read().decode('utf-8','ignore')
    t=re.search(r'<meta property="og:title" content="([^"]*)"',r); 
    dt=re.findall(r'data-date-time="([^"]+)"',r)[:1] or re.findall(r'(20\d\d[.-]\d\d[.-]\d\d)',r)[:1]
    body=re.search(r'id="dic_area"[^>]*>(.*?)</article>',r,re.S) or re.search(r'class="view_cont"[^>]*>(.*?)<div class="(?:file|btn)',r,re.S)
    txt=re.sub(r'<[^>]+>',' ',body.group(1) if body else r); txt=html.unescape(re.sub(r'\s+',' ',txt))
    open(f'tmp_out/src/{n:02d}_{tag}.txt','w').write(f"URL {u}\nTITLE {t.group(1) if t else ''}\nDATE {dt}\n{txt[:6000]}\n")
  except Exception as e:
    open(f'tmp_out/src/{n:02d}_{tag}.txt','w').write(f"URL {u}\nERR {e}\n")
PY
