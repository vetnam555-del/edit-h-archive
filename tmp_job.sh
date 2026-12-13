mkdir -p tmp_out/e9
for i in 1 2 3 4 5 6 7; do curl -s -o /dev/null -w "$i %{http_code}\n" "https://vetnam555-del.github.io/edit-h-archive/instagram/2026-12-13-evening/ig/0${i}_edit_h_2026-12-13-evening.jpg"; done > tmp_out/e9/pages.txt
