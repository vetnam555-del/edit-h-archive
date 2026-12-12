import sys, json
sys.path.insert(0, "automation")
import read_article as ra
Q = {
 "bithumb": ["빗썸 콜드월렛 새 주소 양자", "빗썸 비트코인 지갑 교체 1월"],
 "hyundai": ["현대차그룹 협력사 8조5천억 48만명", "현대차 협력사 미래차 전환 8.5조"],
 "freeai": ["모두의 AI 3종 15일", "모두의 AI 출시 무료"],
}
out = {}
for k, qs in Q.items():
    seen, arts = set(), []
    for q in qs:
        try:
            links = ra.search(q, 8)
        except Exception as e:
            print(k, q, "search fail", e); continue
        for u in links:
            if len(arts) >= 4: break
            try:
                a = ra.read(u)
            except Exception as e:
                continue
            if a["press"] in seen: continue
            seen.add(a["press"])
            arts.append({k2: a[k2] for k2 in ("url","title","press","date")} | {"body": a["body"][:3500]})
    out[k] = arts
    print(k, len(arts), [a["press"] for a in arts])
json.dump(out, open("tmp_out/articles2.json","w"), ensure_ascii=False, indent=1)
