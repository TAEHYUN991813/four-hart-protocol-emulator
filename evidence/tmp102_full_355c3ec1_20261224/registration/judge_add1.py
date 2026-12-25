# ADD1 규칙으로 tmp102 세 조각의 results.xml 을 판정하는 스크립트
import xml.etree.ElementTree as ET, os, sys
D = os.path.dirname(os.path.abspath(__file__))
allt = [l.strip() for l in open(f"{D}/all_tests.txt") if l.strip()]
ran = {}
ok = True
for s in "ABC":
    want = [l.strip() for l in open(f"{D}/shard_{s}.txt") if l.strip()]
    f = f"{D}/tree_{s}/test/results.xml"
    if not os.path.exists(f):
        print(s, "NO_RESULTS_XML"); ok = False; continue
    st = {}
    for tc in ET.parse(f).getroot().iter("testcase"):
        kids = {c.tag for c in tc}
        st[tc.get("name")] = "failure" if "failure" in kids else "error" if "error" in kids else "skipped" if "skipped" in kids else "pass"
    bad = [(n, st.get(n, "missing")) for n in want if st.get(n) != "pass"]
    other = [(n, v) for n, v in st.items() if n not in want and (v != "skipped" or n not in allt)]
    for n in want:
        if st.get(n) == "pass": ran[n] = ran.get(n, 0) + 1
    print(s, "picked", len(want), "pass", sum(st.get(n) == "pass" for n in want), "bad", bad, "others_not_skipped", other)
    ok = ok and not bad and not other
cover = [n for n in allt if ran.get(n, 0) != 1]
print("coverage: each of", len(allt), "run once:", not cover, cover)
print("MIDREAD_FULL_ADD1", "PASS" if ok and not cover else "NOT_PASS")
