# 결정 4 둘째 판: MUT6 최종 표(원래)와 sub2 공백 시험·빠진 41 case weak·300 s 이하 감염 쌍 실변이를 반영한 재집계 표를 모듈별로 나란히 쓰는 도구(원래 결과 파일은 고치지 않음)
import json, os, sys, collections, io, contextlib
JS = "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102"
M, G, X = JS + "/32_MUT6_20261119", JS + "/35_MUT6GAP_20261121", JS + "/36_MUT6_MISSED41_20261121"
os.chdir(M)
sys.argv = ["final_tables.py", JS + "/07_WT/mut6/tools/mutation"]
src = open("final_tables.py").read().split("\nout = []")[0].replace('mr.report(', 'None and mr.report(')
g = {"__file__": M + "/final_tables.py"}
with contextlib.redirect_stdout(io.StringIO()):
    exec(src, g)
rows = {i: v for i, v in g["rows"].items() if v[0]["tier"] != "control"}
gk = set(json.load(open(G + "/gap_result.json"))["killed"])
inf41 = json.load(open(X + "/infected_pairs.json"))
r300 = [json.loads(l) for l in open(X + "/work300/records.jsonl") if l.strip()]
k300 = {r["id"] for r in r300 if r["kind"] == "final" and r["verdict"] == "killed"}
b300 = {c["module"] + "." + c["name"]: c["time"] for c in json.load(open(X + "/work/baseline.json"))["cases"]}
new = {}
for i, (m, s) in rows.items():
    new[i] = "killed_gap" if i in gk else ("killed_m41" if i in k300 else s)
left = {i: [c for c in cs if b300[c] > 300] for i, cs in inf41.items() if i not in k300}
left = {i: cs for i, cs in left.items() if cs}
left_h = sum(b300[c] for cs in left.values() for c in cs) / 3600
K = ["killed", "equiv_formal", "equiv_manual", "gap", "unreached", "undetermined", "invalid"]
def cnt(st, sel):
    c = collections.Counter(st[i] for i in sel)
    kil = c["killed"] + c["killed_timeout"] + c["killed_gap"] + c["killed_m41"]
    return [kil, c["equiv_formal"], c["equiv_manual"], c["gap"], c["unreached"], c["undetermined"], c["invalid"]]
def score(v, n):
    kil, ef, em, gp, un, ud, inv = v
    p = lambda a, b: f"{100 * a / b:.1f} %" if b else "-"
    return p(kil, n - inv), p(kil, n - inv - ef - em)
old = {i: s for i, (m, s) in rows.items()}
mods = [k for k, _ in collections.Counter(m["module"] for m, _ in rows.values()).most_common()]
out = ["<!-- MUT6 재집계 둘째 판: 원래 표(d7342af)와 sub2 공백 시험·빠진 41 case weak·300 s 이하 실변이 반영 표를 나란히 둔 파일(첫 판 MUT6_recount.md 는 그대로) -->",
       "# MUT6 재집계 둘째 판 (2026-11-22)", "",
       "원래 결과 파일(evidence/mutation_mut6_c74b3267)은 고치지 않았습니다. 각 칸은 `원래 -> 재집계` 입니다.", "",
       "- 반영 1: sub2 공백 시험이 MUT6 생존 153개 가운데 109개를 잡았습니다(gap 재실행 153/153 일치).",
       "- 반영 2: 빠진 41 case 를 sandbox 에서 41/41 pass 로 확인하고, 남은 생존 127개에 weak 를 돌렸습니다.",
       f"  - 감염 {len(inf41)}개(판정 불가 99개 전부, 공백 1개), 감염 쌍 4,009개입니다.",
       "- 반영 3: 지휘 결정으로 case 기준 시간 300 s 이하 감염 쌍(38 case, 3,712쌍, 상한 68.7 CPU-h)을 실변이로 돌렸습니다(work300, 첫 실패에서 그 변이 중지).",
       f"  - 실제 실행 3,668회(79.1 CPU-h, 부하로 기준보다 김), 새로 잡힌 변이 {len(k300)}개: " + ", ".join(f"{i}({old[i]})" for i in sorted(k300)) + ", 모두 test_iss_chip_isa3_tick 실패입니다.",
       f"  - 돌리지 않은 300 s 초과 case(test_can_gen_limit, test_can_gen_rates, test_mdio_sta_speed): 남은 감염 쌍 {sum(map(len, left.values()))}개, 변이 {len(left)}개, 남은 비용 {left_h:.1f} CPU-h 입니다.",
       "  - 11-22 04:28 디스크 부족(Errno 28)으로 스레드 2개가 끝났으나 해당 case 는 다시 돌아 pass 로 기록됐고, 04:30 에 동시 6 으로 다시 시작했습니다. 공간 부족으로 결과를 잃은 변이는 없습니다.",
       "  - 미감염 27개(공백 26, 미도달 1)는 41 case 를 더해도 분류가 그대로입니다.",
       "- 등가는 formal 로 증명한 것과 읽어서 분류한 것을 따로 셉니다.", "",
       "| | 변이 | invalid | 잡힘 | 등가(formal) | 등가(판독) | 공백 | 미도달 | 판정 불가 | 원점수 | 보정 점수 |",
       "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
for name, sel in [(k, [i for i, (m, _) in rows.items() if m["module"] == k]) for k in mods] + [("**합계**", list(rows))]:
    a, b = cnt(old, sel), cnt(new, sel)
    if a == b and name != "**합계**":
        cells = [str(x) for x in a]
    else:
        cells = [str(x) if x == y else f"{x} -> {y}" for x, y in zip(a, b)]
    sa, sb = score(a, len(sel)), score(b, len(sel))
    kil, ef, em, gp, un, ud, inv = cells
    out.append(f"| {name} | {len(sel)} | {inv} | {kil} | {ef} | {em} | {gp} | {un} | {ud} | "
               + " | ".join(x if x == y else f"{x} -> {y}" for x, y in zip(sa, sb)) + " |")
open(X + "/MUT6_recount_v2.md", "w").write("\n".join(out) + "\n")
print("\n".join(out[-3:]))
print(collections.Counter(old.values()), collections.Counter(new.values()))
