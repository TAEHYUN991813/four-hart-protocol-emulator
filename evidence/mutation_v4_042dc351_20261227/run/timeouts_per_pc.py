#!/usr/bin/env python3
# 변이 시험에서 시간 초과로 잡힌 변이와 재확인에서 통과로 뒤집힌 변이를 단계 x PC 표로 세는 도구 (PREREG_mut_v4_ADD2 의 PC 별 시간 초과 수; build_mut_evidence.sh 가 부름)
"""timeouts_per_pc.py MUT_OUT [--pool MODE=OUTDIR]... > timeouts_per_pc.tsv

Counts, it does not judge: a mutant is "caught by timeout" when its final row is killed and its killing
case has a row with verdict timeout (the rule of stage_v4.py report); "flipped" when its tverify row
(the 20 x + 600 s recheck) is pass. Each caught mutant is put under the stage and the PC of the row of its
killing case:
  pool stages (first, cheap of ADD2): the pool's rows.jsonl, {"seat": "<host>:<core>", "row": {...}};
      a mutant that two seats ran is put under the first seat by name (merge-mut takes that one)
  main-run stages: MUT_OUT/mut/work/records.jsonl in file order; for each mutant its rows up to its
      first parked or final row are quick, its later case rows before the first weakgroup row are first,
      those after it are cheap. The PC is the host of the runner call under which run.log has
      'start <stage>' (all of them, joined with '|', when the stage was started on more than one PC).
      Rows of mutants listed in split_hosts_first.tsv / split_hosts_cheap.tsv for that stage are taken
      from the pool instead (the main records hold the merged copy).
Last line: '# total caught N, flipped F; status.json killed_timeout K, timeout_not_confirmed T' (a check).
"""
import collections, json, os, re, sys

out = sys.argv[1]; M = out + "/mut"; W = M + "/work"
pools = dict(a.split("=", 1) for a in sys.argv[2:] if "=" in a)


def jl(p):
    with open(p, encoding="utf8") as fh:
        return [json.loads(l) for l in fh if l.endswith("\n") and l.strip()]


log = open(out + "/run.log").read() if os.path.exists(out + "/run.log") else ""
stage_hosts, cur = collections.defaultdict(list), "?"
for ln in log.splitlines():
    m = re.search(r"^\S+ \S+ commit \w+, cores \S+, jobs \d+, host ([^,]+),", ln)
    if m: cur = m.group(1)
    m = re.search(r"^\S+ \S+ start (\w+)", ln)
    if m and cur not in stage_hosts[m.group(1)]: stage_hosts[m.group(1)].append(cur)
host_of = lambda st: "|".join(stage_hosts.get(st) or ["?"])

split = collections.defaultdict(set)
for g in ("first", "cheap"):
    p = W + "/split_hosts_%s.tsv" % g
    if os.path.exists(p):
        for ln in open(p):
            if "\t" in ln: split[g].add(ln.split("\t")[0])

rows = jl(W + "/records.jsonl")
tv = {r["id"]: r["verdict"] for r in rows if r.get("kind") == "tverify"}
first_weak = next((i for i, r in enumerate(rows) if r.get("kind") == "weakgroup"), len(rows))
where = {}                                        # (id, case) -> (stage, host) of the timeout row
main_run = {}                                     # the same for a mutant of a pool whose timeout is in no row of the pool: the main run found it after the merge
closed = set()
for i, r in enumerate(rows):
    k, mid = r.get("kind"), r.get("id")
    if k in ("parked", "final") and mid not in closed:
        closed.add(mid); continue
    if k != "case" or r.get("verdict") != "timeout":
        continue
    st = "quick" if mid not in closed else ("first" if i < first_weak else "cheap")
    if mid in split.get(st, ()):
        main_run[(mid, r["case"])] = (st, host_of(st)); continue   # merged from a pool: counted from the pool's rows if it is there
    where[(mid, r["case"])] = (st, host_of(st))
for mode, od in pools.items():
    seats = collections.defaultdict(lambda: collections.defaultdict(list))
    for x in jl(od + "/rows.jsonl"):
        r = x.get("row") or {}
        if r.get("id"): seats[r["id"]][x["seat"]].append(r)
    for mid, by in seats.items():
        s0 = sorted(s for s, rs in by.items() if any(r.get("kind") in ("parked", "final") for r in rs)) or sorted(by)
        for r in by[s0[0]]:
            if r.get("kind") == "case" and r.get("verdict") == "timeout":
                where[(mid, r["case"])] = (mode, s0[0].rsplit(":", 1)[0])
for k_, v_ in main_run.items(): where.setdefault(k_, v_)
fin = {}
for r in rows:
    if r.get("kind") == "final": fin[r["id"]] = r
tab = collections.defaultdict(lambda: [0, 0])
for mid, r in fin.items():
    if r.get("verdict") != "killed" or not r.get("killer"): continue
    loc = where.get((mid, r["killer"]))
    if loc is None: continue
    tab[loc][0] += 1
    tab[loc][1] += tv.get(mid) == "pass"
order = {s: i for i, s in enumerate(("quick", "first", "cheap"))}
print("stage\tpc\tcaught_by_timeout\tflipped_to_pass_in_recheck")
for (st, h), (n, f) in sorted(tab.items(), key=lambda x: (order.get(x[0][0], 9), x[0][1])):
    print("%s\t%s\t%d\t%d" % (st, h, n, f))
stc = collections.Counter(json.load(open(M + "/status.json")).values()) if os.path.exists(M + "/status.json") else {}
print("# total caught %d, flipped %d; status.json killed_timeout %d, timeout_not_confirmed %d" % (
    sum(v[0] for v in tab.values()), sum(v[1] for v in tab.values()), stc.get("killed_timeout", 0), stc.get("timeout_not_confirmed", 0)))
