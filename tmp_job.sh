NEED_BROWSER=1
set -x
python3 automation/build_issue.py 2026-12-12 --check
python3 automation/check_sources.py
python3 automation/build_issue.py 2026-12-12
grep -c pretendardvariable-dynamic-subset 2026-12-12.html
ls instagram/2026-12-12/ig/
mkdir -p tmp_out/nl tmp_out/cards
node automation/preview_newsletter.cjs 2026-12-12.html tmp_out/nl
cp instagram/2026-12-12/ig/* tmp_out/cards/ 2>/dev/null
git status --short | head -40
