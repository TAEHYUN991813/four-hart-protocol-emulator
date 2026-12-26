#!/usr/bin/env python3
# 변이 시험 덧붙임 3 의 도구: 느린 PC(linux-mini)에서 벽시계 한도로 끝난 결과를 골라내 다른 PC 에서 다시 돌릴 pool 을 만들고, 새 줄과 합쳐 고정 합치기 도구에 줄 폴더를 만듦
"""usage:
  first_redo.py list <pool> <pool out> <redo.tsv>            the rule: seat on linux-mini, final row, and the killer's last case row is `timeout` or `error`
  first_redo.py pool <pool> <redo.tsv> <new pool> <id,id,...|-id,id,...>   one unit for each named mutant (with "-": every mutant but the named)
  first_redo.py join <pool out> <redo.tsv> <joined out> <redo out>...      rows of the listed (mutant, seat) pairs go to rows_not_used.jsonl, all others and the new rows to rows.jsonl
The files of the first run are only read. The merge itself is mut_split.py merge-mut of addendum 2, unchanged."""
import collections, filecmp, glob, json, os, shutil, sys

SLOW = "linux-mini"


def rows(p):
    data = open(p, encoding="utf8").read()
    if data and not data.endswith("\n"):
        sys.exit(f"ERROR {p} ends with a cut line")
    return [json.loads(l) for l in data.splitlines()]


def attempts(rs):
    """(mutant, seat) -> rows of the last attempt, as merge-mut reads them"""
    by = collections.defaultdict(list)
    for x in rs:
        k = (x["row"]["id"], x["seat"])
        if x["row"]["kind"] == "compile":
            by[k] = []
        by[k].append(x["row"])
    return by


def cmd_list(pool, out, tsv):
    ln = []
    for (i, seat), rs in sorted(attempts(rows(out + "/rows.jsonl")).items()):
        f = [r for r in rs if r["kind"] == "final"]
        if seat.split(":")[0] != SLOW or not f:
            continue
        c = [r for r in rs if r["kind"] == "case" and r["case"] == f[-1].get("killer")]
        if c and c[-1]["verdict"] in ("timeout", "error"):
            ln.append(f"{i}\t{seat}\t{f[-1]['killer']}\t{c[-1]['verdict']}\t{c[-1]['time']:.1f}\n")
    open(tsv, "w").writelines(ln)
    print(f"REDO_LIST {len(ln)} mutants")


def cmd_pool(pool, tsv, new, names):
    ids = [l.split("\t")[0] for l in open(tsv)]
    sel = set(names.lstrip("-").split(",")); sel = [i for i in ids if (i not in sel) == names.startswith("-")]
    if os.path.exists(new):
        sys.exit(f"ERROR {new} exists")
    os.makedirs(new)
    for f in ("baseline.json", "mutants.json", "expected_stamp.json", "mut_rows.jsonl"):
        shutil.copy2(f"{pool}/{f}", new)
    shutil.copytree(pool + "/tools", new + "/tools")
    U = json.load(open(pool + "/units.json")); home = {i: u for u in U["units"] if not u.get("dup") for i in u["cases"]}
    U["units"] = [dict(home[i], id="redo_" + i, cases=[i]) for i in sel]
    U["rule"] = "addendum 3: one unit for each mutant whose result on linux-mini rested on a wall-clock limit"
    json.dump(U, open(new + "/units.json", "w"), indent=1)
    print(f"REDO_POOL {len(sel)} units")


def cmd_join(out, tsv, new, *redo):
    drop = {tuple(l.split("\t")[:2]) for l in open(tsv)}; ids = {i for i, _ in drop}
    if os.path.exists(new):
        sys.exit(f"ERROR {new} exists")
    os.makedirs(new + "/stamps"); keep, un, add = [], [], []
    for x in rows(out + "/rows.jsonl"):
        (un if (x["row"]["id"], x["seat"]) in drop else keep).append(x)
    for r in redo:
        for x in rows(r + "/rows.jsonl"):
            if x["row"]["id"] not in ids or x["seat"].split(":")[0] == SLOW:
                sys.exit(f"ERROR {r}: a row that is not of this redo: {x['row']['id']} {x['seat']}")
            add.append(x)
    for d in (out, *redo):
        for s in glob.glob(d + "/stamps/*.json"):
            t = new + "/stamps/" + os.path.basename(s)
            if os.path.exists(t) and not filecmp.cmp(s, t, shallow=False):
                sys.exit(f"ERROR the seat {os.path.basename(s)} has two different stamps")
            shutil.copy2(s, t)
    for name, rs in (("rows.jsonl", keep + add), ("rows_not_used.jsonl", un)):
        open(f"{new}/{name}", "w").writelines(json.dumps(x) + "\n" for x in rs)
    got = {k[0] for k in attempts(add)}
    print(f"REDO_JOIN kept {len(keep)} rows, not used {len(un)} rows of {len({(x['row']['id'], x['seat']) for x in un})} runs, new {len(add)} rows of {len(got)} mutants; listed without a new run: {sorted(ids - got)}")


{"list": cmd_list, "pool": cmd_pool, "join": cmd_join}[sys.argv[1]](*sys.argv[2:])
