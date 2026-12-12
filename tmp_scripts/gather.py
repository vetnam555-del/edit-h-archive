import sys, json
sys.path.insert(0, "automation")
import read_article as ra
Q = {
 "oil": ["석유 최고가격 60원 인하", "기름값 30주째 하락"],
 "flu": ["인플루엔자 입원환자 7년 만에 최다", "독감 입원 1738명"],
 "freeai": ["모두의 AI 출시", "전 국민 무료 AI 15일"],
 "bird": ["네이버 AI 에이전트 버드", "네이버 버드 출시"],
 "astra": ["GPT-6.3 아스트라", "오픈AI 아스트라 공개"],
 "liner": ["홍대입구 라이너AI역", "라이너 역명병기"],
 "bbq": ["BBQ 쏘이뿜 15만", "쏘이뿜"],
 "poe2": ["패스 오브 엑자일2 정식 출시 무료", "패스 오브 엑자일 2 무료화"],
 "sell": ["외국인 셀코리아 152.5억달러", "외국인 증권투자 10개월 연속 유출"],
 "watcha": ["왓챠 키노라이츠 인수 회생계획안", "왓챠 회생계획 인가"],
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
json.dump(out, open("tmp_out/articles.json","w"), ensure_ascii=False, indent=1)
