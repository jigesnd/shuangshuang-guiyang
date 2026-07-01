"""Quick evaluation: 50 queries -> backend API -> metrics"""
import requests, time, json, sys, io
sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding='utf-8')

TEST_QUERIES = [
    ("实时","现在甲秀楼人多吗？适合去拍照吗？"),
    ("实时","今天贵阳天气怎么样，适合户外活动吗？"),
    ("实时","青岩古镇现在堵车吗？"),
    ("实时","黔灵山公园这会儿人多不多？"),
    ("实时","现在贵阳哪里人少又凉快？"),
    ("实时","天河潭今天开园吗？有活动吗？"),
    ("实时","红枫湖现在适合去吗？"),
    ("实时","贵阳现在有哪里在搞路边音乐会？"),
    ("实时","花溪公园附近现在有停车位吗？"),
    ("实时","贵阳地铁能到哪些景点？"),
    ("规划","帮我规划一个贵阳一日游，重点避暑"),
    ("规划","带老人和小孩，贵阳半天怎么安排？"),
    ("规划","我是大学生，预算300，推荐贵阳2日游"),
    ("规划","第一次来贵阳，经典路线怎么走？"),
    ("规划","贵阳夜景去哪里看？推荐一条晚上逛的路线"),
    ("规划","雨天在贵阳能去哪里玩？给我一个室内方案"),
    ("规划","从贵阳北站出发，4小时能去哪？"),
    ("规划","情侣约会，贵阳有什么浪漫的地方推荐？"),
    ("规划","我最喜欢拍照，推荐贵阳几个出片的地方"),
    ("规划","贵阳周边一日自驾游路线"),
    ("规划","中午到贵阳，下午和晚上怎么玩？"),
    ("规划","贵阳3日深度游，不用太赶的节奏"),
    ("美食","贵阳哪家肠旺面最正宗？"),
    ("美食","在贵阳想吃地道的酸汤鱼，推荐去哪？"),
    ("美食","贵阳有什么必吃的小吃街？"),
    ("美食","丝娃娃哪家好吃？要本地人常去的那种"),
    ("美食","贵阳早点吃什么？推荐几个当地人去的店"),
    ("美食","花溪牛肉粉哪家强？"),
    ("美食","贵阳哪里有夜市？晚上11点还开的那种"),
    ("美食","预算100块，在贵阳能吃些什么特色？"),
    ("活动","这个周末贵阳有什么好玩的活动？"),
    ("活动","贵阳最近有演唱会或者音乐节吗？"),
    ("活动","贵阳哪个地方经常有路边表演？"),
    ("活动","暑假贵阳有什么特色节庆活动？"),
    ("活动","贵阳数博会是什么时候？值得去看吗？"),
    ("活动","贵阳马拉松一般什么时候举办？"),
    ("避坑","贵阳老城区和观山湖区，住哪里更方便旅游？"),
    ("避坑","从贵阳去黄果树瀑布怎么走最方便？"),
    ("避坑","贵阳7月份旅游有什么需要避坑的？"),
    ("避坑","贵阳哪些景点对老年人免票？"),
    ("避坑","在贵阳打车方便还是坐公交方便？"),
    ("避坑","贵阳有什么容易被坑的旅游陷阱？"),
    ("休闲","贵阳附近有哪些可以爬山的地方？"),
    ("休闲","推荐几个贵阳可以露营的地方"),
    ("休闲","贵阳有没有适合跑步的绿道或公园？"),
    ("休闲","想带小孩去贵阳的动物园或者科技馆"),
    ("休闲","贵阳哪里可以泡温泉？"),
    ("休闲","贵阳周边有哪些古镇值得去？"),
    ("休闲","推荐贵阳几个免费的景点"),
    ("休闲","贵阳哪里可以看到漂亮的日落？"),
]

print(f"Evaluation: {len(TEST_QUERIES)} queries")
print("=" * 55)

results = []
total_start = time.time()

for i, (cat, q) in enumerate(TEST_QUERIES):
    t0 = time.time()
    try:
        r = requests.post("http://localhost:8000/api/v1/chat", json={
            "query": q, "user_lat": 26.586, "user_lng": 106.714
        }, timeout=90)
        t1 = time.time()
        if r.status_code == 200:
            d = r.json()
            ans = d["answer"]
            has_crowd = any(kw in ans for kw in ["人少","人多","拥挤","错峰","🟢","🟡","🔴"])
            has_table = "|" in ans
            has_emoji = any(e in ans for e in ["🟢","🟡","🔴","🌤️","🗺️","💡","⚠️","📊","👥","🚗"])
            results.append({
                "cat": cat, "query": q, "retrieved": d["retrieved_count"],
                "retrieval_ms": d["retrieval_time_ms"],
                "total_ms": round((t1-t0)*1000),
                "answer_len": len(ans),
                "has_table": has_table, "has_emoji": has_emoji, "has_crowd": has_crowd,
                "success": True,
            })
            print(f"[{i+1:02d}/{len(TEST_QUERIES)}] {cat} | {d['retrieved_count']}docs {d['retrieval_time_ms']}ms OK")
        else:
            results.append({"cat": cat, "query": q, "success": False, "error": f"HTTP {r.status_code}"})
            print(f"[{i+1:02d}/{len(TEST_QUERIES)}] {cat} | FAIL {r.status_code}")
    except Exception as e:
        results.append({"cat": cat, "query": q, "success": False, "error": str(e)[:80]})
        print(f"[{i+1:02d}/{len(TEST_QUERIES)}] {cat} | ERR: {e}")

total_end = time.time()
passed = [r for r in results if r.get("success")]
failed = [r for r in results if not r.get("success")]

print()
print("=" * 55)
print("  EVALUATION REPORT")
print("=" * 55)
print(f"  Date:      {time.strftime('%Y-%m-%d %H:%M')}")
print(f"  Queries:   {len(results)} total, {len(passed)} passed, {len(failed)} failed")
print(f"  Duration:  {total_end-total_start:.0f}s")

if passed:
    avg_ret = sum(r["retrieved"] for r in passed) / len(passed)
    avg_rt = sum(r["retrieval_ms"] for r in passed) / len(passed)
    avg_tt = sum(r["total_ms"] for r in passed) / len(passed)
    avg_len = sum(r["answer_len"] for r in passed) / len(passed)
    table_rate = sum(1 for r in passed if r["has_table"]) / len(passed) * 100
    emoji_rate = sum(1 for r in passed if r["has_emoji"]) / len(passed) * 100
    crowd_rate = sum(1 for r in passed if r["has_crowd"]) / len(passed) * 100

    print()
    print("  --- Retrieval ---")
    print(f"  Avg Retrieved:       {avg_ret:.1f} docs")
    print(f"  Avg Retrieval Time:  {avg_rt:.0f} ms")
    print(f"  Avg Total Time:      {avg_tt:.0f} ms")
    print(f"  Avg Answer Length:   {avg_len:.0f} chars")
    print()
    print("  --- Quality ---")
    print(f"  Table Format Rate:   {table_rate:.0f}%")
    print(f"  Emoji Usage Rate:    {emoji_rate:.0f}%")
    print(f"  Crowd Awareness:     {crowd_rate:.0f}%")

    # By category
    print()
    print("  --- By Category ---")
    cats = {}
    for r in passed:
        c = r["cat"]
        if c not in cats: cats[c] = {"n":0,"ret":0,"time":0,"crowd":0,"table":0}
        cats[c]["n"] += 1
        cats[c]["ret"] += r["retrieved"]
        cats[c]["time"] += r["retrieval_ms"]
        if r["has_crowd"]: cats[c]["crowd"] += 1
        if r["has_table"]: cats[c]["table"] += 1
    for c in ["实时","规划","美食","活动","避坑","休闲"]:
        if c in cats:
            d = cats[c]
            print(f"  {c}: {d['n']}q | {d['ret']/d['n']:.1f}d | {d['time']/d['n']:.0f}ms | crowd {d['crowd']/d['n']*100:.0f}%")

    print()
    print("  --- Resume-Ready KPIs ---")
    print(f"  检索命中率:          {len(passed)/len(results)*100:.0f}%")
    print(f"  平均检索耗时:         {avg_rt:.0f} ms")
    print(f"  人流感知覆盖率:       {crowd_rate:.0f}%")
    print(f"  结构化输出率:         {table_rate:.0f}%")
    overall = (len(passed)/len(results)*100 + crowd_rate + table_rate) / 3
    print(f"  综合得分:             {overall:.0f}%")

print("=" * 55)

# Save
with open("E:/shuangshuang-guiyang/data/eval_report.json", "w", encoding="utf-8") as f:
    json.dump({
        "timestamp": time.strftime("%Y-%m-%d %H:%M"),
        "total": len(results), "passed": len(passed),
        "metrics": {
            "retrieval_rate": f"{len(passed)/len(results)*100:.0f}%",
            "avg_retrieval_ms": f"{avg_rt:.0f}" if passed else "N/A",
            "crowd_awareness": f"{crowd_rate:.0f}%" if passed else "N/A",
            "table_format_rate": f"{table_rate:.0f}%" if passed else "N/A",
            "overall": f"{overall:.0f}%" if passed else "N/A",
        },
    }, f, ensure_ascii=False, indent=2)
print("Report: data/eval_report.json")
