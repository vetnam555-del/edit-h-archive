NEED_BROWSER=1
mkdir -p tmp_out
python3 - <<'PY' > tmp_out/korea_kr.txt 2>&1
import re,urllib.request,html
for u in ['156793439','156793326']:
  try:
    r=urllib.request.urlopen(urllib.request.Request('https://www.korea.kr/briefing/pressReleaseView.do?newsId='+u,headers={'User-Agent':'Mozilla/5.0'}),timeout=90).read().decode('utf-8','ignore')
    t=re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',r)))
    for k in ['1차','1,724','1724','1,738','2020','년 만','2주']:
      for m in list(re.finditer(re.escape(k),t))[:3]: print(u,k,'|',t[max(0,m.start()-120):m.start()+80])
  except Exception as e: print(u,'ERR',e)
PY
set -x
python3 automation/build_issue.py 2026-12-12 --check
python3 automation/build_issue.py 2026-12-12
ls instagram/2026-12-12/ig/
