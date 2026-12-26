#!/usr/bin/env python3
# v4 변이 시험의 단계 사이 처리(기준 시간, 대조군, 생존 변이 고르기, 표)를 맡는 도구 (34_MUT6SU_20261121 의 스크립트들을 옮겨 고친 것)
"""stage_v4.py <단계> TREE WORKROOT [인자]   TREE 는 커밋 사본, WORKROOT 는 출력 폴더 아래 mut/ 입니다."""
import collections, hashlib, json, os, random, re, subprocess, sys
sys.dont_write_bytecode = True
stage, tree, M = sys.argv[1:4]
T = tree + "/tools/mutation"
sys.path.insert(0, T)
W = M + "/work"


def rows(work=W):
    p = work + "/records.jsonl"
    if not os.path.exists(p):
        return []
    ls = open(p, encoding="utf8").read().split("\n")
    if ls.pop():   # 줄바꿈 없이 잘린 마지막 줄: 세지 않는다 (파일에서는 mutrun.py 가 다음에 열 때 지운다)
        print(f"WARNING {p}: 잘린 마지막 줄을 세지 않습니다", file=sys.stderr)
    return [json.loads(l) for l in ls if l.strip()]


def base():
    return {f"{c['module']}.{c['name']}": c for c in json.load(open(W + "/baseline.json"))["cases"] if c["verdict"] == "pass"}


def write(name, text):
    open(f"{M}/{name}", "w").write(text)


def regex(tags):
    return "^(" + "|".join(re.escape(t) for t in tags) + ")$"


def check_benches():
    """ci_shards.py 의 자기 bench run 이 mutrun.OWN_BENCH 에 모두 있는지. 합친 커밋에서 bench 가 늘면 여기서 멈춘다."""
    import mutrun
    sys.path.insert(0, tree + "/tools")
    import ci_shards
    bad = []
    for m, rs in ci_shards.RUNS.items():
        for name, args in rs:
            plain = args.replace("-f Makefile ", "").split("COCOTB_TEST_MODULES=")[0].split()
            mods = args.split("COCOTB_TEST_MODULES=")[1].split()[0].split(",") if "COCOTB_TEST_MODULES=" in args else [m]
            for x in mods:
                if x == "eth_pb_mode":
                    continue
                have = [[a for a in v[0] if not a.startswith("SIM_BUILD=")] for v in mutrun.OWN_BENCH.get(x, {"": ([], None)}).values()]
                if plain not in have:
                    bad.append(f"{name}: {x} {plain}")
    if bad:
        sys.exit("GATE FAIL OWN_BENCH: " + "; ".join(bad))
    print("own benches: all runs of ci_shards.py are known")


def survivors():
    fin = {}
    for r in rows():
        if r["kind"] == "final":
            fin[r["id"]] = r["verdict"]
    return [m for m in json.load(open(M + "/mutants.json"))["mutants"] if fin.get(m["id"]) not in ("killed", "invalid")]


if stage == "baseline":   # 증거의 시간을 쓰고, 없거나 그 뒤에 바뀐 시험은 measure.txt 로 보낸다
    import mutrun
    check_benches()
    seed = json.load(open(sys.argv[4]))

    def blob(p):
        d = open(p, "rb").read()
        return hashlib.sha1(b"blob %d\0" % len(d) + d).hexdigest()

    changed = []
    for top in ("test", "firmware", "host", "macro", "tools", "src"):
        for r, ds, fs in os.walk(f"{tree}/{top}"):
            ds[:] = [d for d in ds if d not in ("__pycache__", "mutation")]
            for f in fs:
                p = os.path.join(r, f)
                rel = os.path.relpath(p, tree)
                if not os.path.islink(p) and seed["blobs"].get(rel) != blob(p):
                    changed.append(rel)
    src = [c for c in changed if c.startswith(("src/", "macro/")) and c.endswith(".v")]
    if src:
        sys.exit(f"GATE FAIL: 회귀 증거의 RTL 과 다른 파일이 있습니다 {src}. 증거의 시간을 쓸 수 없습니다")
    names = {os.path.basename(c) for c in changed if c.startswith("firmware/")} | \
            {os.path.basename(c)[:-3] for c in changed if c.startswith("test/") and c.endswith(".py")}
    hit = set()
    for f in os.listdir(tree + "/test"):
        if f.startswith("test") and f.endswith(".py"):
            text = open(f"{tree}/test/{f}", encoding="utf8").read()
            if f[:-3] in names or any(re.search(r"(?<![\w])" + re.escape(n) + r"(?![\w])", text) for n in names if n != "test"):
                hit.add(f[:-3])
    keep, meas = [], []
    for m, n in mutrun.list_tests(tree + "/test"):
        tag = f"{m}.{n}"
        s = seed["cases"].get(tag)
        if tag == "test_cbm_iec_edge.test_cbm_iec_edge_debug":
            # 시험이 아니다("Not a test"): CBM_IEC_CASE 가 있어야 돌고, case 하나를 골라 돌리면 cocotb 가 skip 을 무시해 실패한다
            keep.append({"module": m, "name": n, "verdict": "error", "time": 0.0, "detail": "skipped"})
        elif s is None or m.split(":")[0] in hit:
            meas.append(tag)
        else:
            keep.append({"module": m, "name": n, "verdict": s["verdict"], "time": s["time"], "detail": "evidence " + s["src"]})
    json.dump({"cases": keep}, open(M + "/baseline_kept.json", "w"), indent=1)
    write("changed_files.txt", "\n".join(changed) + "\n")
    write("measure.txt", regex(meas) if meas else "")
    print(f"kept {len(keep)} cases ({sum(c['verdict'] == 'pass' for c in keep)} pass, "
          f"{sum(c['time'] for c in keep if c['verdict'] == 'pass') / 3600:.1f} h), to measure {len(meas)} "
          f"({sum(seed['cases'].get(t, {}).get('time', 0) for t in meas) / 3600:.1f} h known); "
          f"changed files {len(changed)}, modules touched {sorted(hit)}")

elif stage == "baseline-merge":
    k = json.load(open(M + "/baseline_kept.json"))["cases"]
    p = M + "/bl_new/baseline.json"
    k += json.load(open(p))["cases"] if os.path.exists(p) else []
    os.makedirs(W, exist_ok=True)
    json.dump({"cases": k}, open(W + "/baseline.json", "w"), indent=1)
    bad = [f"{c['module']}.{c['name']}: {c['verdict']} {c['detail'][:60]}" for c in k if c["verdict"] != "pass"]
    write("baseline_excluded.txt", "\n".join(bad) + "\n")
    print(f"baseline {len(k)} cases, pass {len(k) - len(bad)}, excluded {len(bad)} (baseline_excluded.txt), "
          f"{sum(c['time'] for c in k if c['verdict'] == 'pass') / 3600:.1f} h serial")
    new = json.load(open(p))["cases"] if os.path.exists(p) else []
    fail = [f"{c['module']}.{c['name']} {c['verdict']} {c['detail'][:120]}" for c in new
            if c["verdict"] != "pass" and c["detail"] != "skipped"]
    if fail:   # 원본이 통과하지 못했다: 조용히 빼지 않고 멈춘다. 다시 부르면 이 case 들만 다시 잰다
        os.remove(p)
        sys.exit("GATE FAIL: 다시 잰 원본 가운데 통과하지 못한 case " + "; ".join(fail))

elif stage == "check-list":   # 원본으로 사본(sandbox)을 점검할 case: 10 s 이하 전부와, 모듈마다 가장 짧은 것(300 s 이하)
    b, best = base(), {}
    for t, c in b.items():
        if c["module"] not in best or c["time"] < b[best[c["module"]]]["time"]:
            best[c["module"]] = t
    pick = sorted({t for t, c in b.items() if c["time"] <= 10} | {t for t in best.values() if b[t]["time"] <= 300})
    write("check.rx", regex(pick))
    print(f"sandbox check {len(pick)} cases, {sum(b[t]['time'] for t in pick) / 3600:.1f} h; modules without a check case "
          f"{sorted(m for m, t in best.items() if b[t]['time'] > 300)}")

elif stage == "check-gate":   # 하나라도 원본에서 통과하지 못하면 그 bench 는 모든 변이를 잡은 것으로 만들므로 멈춘다
    c = json.load(open(M + "/bl_chk/baseline.json"))["cases"]
    bad = [f"{x['module']}.{x['name']} {x['verdict']} {x['detail'][:80]}" for x in c if x["verdict"] != "pass"]
    print(f"sandbox check pass {len(c) - len(bad)}/{len(c)}", bad)
    sys.exit(3 if bad else 0)

elif stage == "controls":   # test/controls_su.sh 의 약화 사본을 변이 꼴로 옮긴다
    src = open(tree + "/src/pe_pblock.v", encoding="utf8").read()
    lines = open(tree + "/test/controls_su.sh", encoding="utf8").read().split("<<'LIST'", 1)[1].split("\n", 1)[1].split("\nLIST", 1)[0]
    # rxs_end_sample_data: 5ef6c02e 뒤로 sed 가 emode 3 줄이 아니라 emode 2 줄에 걸려 지정 시험이 통과한다
    # rxn_snap_wrong: sed 가 쓰는 rq0, rq1, rqh0, rqh1 이 이제 없어 컴파일되지 않는다
    REPL = {"rxs_end_sample_data": ("s_r <= c_data && !c_end && !v_lo2 && !v_lo2_q;", "s_r <= c_data && !v_lo2 && !v_lo2_q;"),
            "rxn_snap_wrong": ("else if (rxn_pop) begin snap <= {rhead_h, rhead};",
                               "else if (rxn_pop) begin snap <= {rqhv[2*((rrp + 1'b1) & (RXD - 1)) +: 2], rqv[8*((rrp + 1'b1) & (RXD - 1)) +: 8]};")}
    out, bad = [], []
    for ln in lines.splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        name, script = ln.split("@", 1)[0], ln.split("@", 1)[1].rsplit("@", 1)[0]
        new = subprocess.run(["sed", "-e", script], input=src, capture_output=True, text=True, check=True).stdout
        if name in REPL:   # 이 커밋의 RTL 에 맞지 않는 sed 를 같은 뜻의 약화로 바꾼다
            o, w = REPL[name]
            assert src.count(o) == 1, name
            new = src.replace(o, w)
        if new == src:
            bad.append(name)
            continue
        a = b = 0
        while src[a] == new[a]:
            a += 1
        while src[-1 - b] == new[-1 - b] and len(src) - b > a and len(new) - b > a:
            b += 1
        out.append({"module": "pe_pblock", "file": "pe_pblock.v", "line": src.count("\n", 0, a) + 1, "op": "CTRL",
                    "edits": [[a, len(src) - b, new[a:len(new) - b]]], "olds": [src[a:len(src) - b]], "where": "control",
                    "desc": f"controls_su.sh {name}", "reset": False, "id": f"c_su_{name}", "rank": 0.0})
    json.dump({"mutants": out}, open(M + "/controls.json", "w"), indent=0)
    print(f"controls {len(out)}, not applied {bad}")
    if bad or not out:
        sys.exit("GATE FAIL controls")

elif stage == "controls-cases":   # 대조군마다 controls_su.sh 가 지정한 시험을 모두 만나게 하는 --first 정규식
    lines = open(tree + "/test/controls_su.sh", encoding="utf8").read().split("<<'LIST'", 1)[1].split("\n", 1)[1].split("\nLIST", 1)[0]
    flt = {ln.split("@", 1)[0]: ln.rsplit("@", 1)[1] for ln in lines.splitlines() if ln.strip() and not ln.startswith("#")}
    unit = [t for t in base() if re.match(r"test_su\w*:unit\.", t)]
    hit = {n: [t for t in unit if re.search(f, t.split(".", 1)[1])] for n, f in flt.items()}
    none = [n for n, ts in hit.items() if not ts]
    tags = sorted({t for ts in hit.values() for t in ts})
    write("controls.rx", regex(tags))
    print(f"controls {len(hit)}, named cases {len(tags)}, {sum(base()[t]['time'] for t in tags):.0f} s; without a case {none}")
    sys.exit(3 if none else 0)

elif stage == "controls-gate":
    rs = rows(M + "/ctrl")
    cv = {(x["id"], x["case"]): x["verdict"] for x in rs if x["kind"] == "case" and x["verdict"] != "cancelled"}
    r = {x["id"]: cv.get((x["id"], x["killer"]), "none") if x["verdict"] == "killed" else x["verdict"] for x in rs if x["kind"] == "final"}
    ids = [m["id"] for m in json.load(open(M + "/controls.json"))["mutants"]]
    bad = {i: r.get(i, "no final") for i in ids if r.get(i) != "fail"}   # 시간 초과나 오류로 잡힌 것은 통과가 아니다
    print(f"controls killed by a failing case {len(ids) - len(bad)}/{len(ids)}")
    if bad:
        sys.exit(f"GATE FAIL controls (다시 재려면 {M}/ctrl 을 지웁니다): {bad}")

elif stage == "first":   # parked 변이를 묶음별 강한 시험(기준 60 s 이하)으로 다시 돌릴 목록
    SU = (r"^test_su\w*(:unit|:adv0)?\.|^test_pe_(frule|pulse|sym):unit\.|^test_iss_chip\.test_iss_chip_random_su$|"
          r"^test_iss_diff\.test_iss_random_su$")
    CORE = (r"^test_iss_diff\.|^test_isa2\.|^test_isa3\.|^test_reset_state\.|^test_reset_sync\.|^test_outputs\.|"
            r"^test_core1\.|^test_shm\.|^test_shm_unit:unit\.|^test_mem512\.|^test_symmetry\.|^test_int6_cross\.|"
            r"^test_inject\.|^test_status_ext\.|^test_petime\.|^test\.|^test_su_chip\.|^test_iss_chip\.")
    HOST = r"|^test_bridge\.|^test_witness\.|^test_margin\.|^test_miso_margin\.|^test_spi\.|^test_dbg\."
    REST = (r"|^test_pel_model\.|^test_pel\.|^test_dly\.|^test_dly_train\.|^test_mbist:\w+\.|^test_mbist_chip\.|"
            r"^test_tickgen:unit\.|^test_tickgen_chip\.|^test_capture_deep\.|^test_reset_release\.")
    groups = {"su": (("pe_pblock", "pe_frule", "pe_pulse", "pe_sym"), SU), "host": (("pe_hostif",), CORE + HOST),
              "core": (("pe_core", "project"), CORE), "rest": (None, CORE + REST)}
    left, b, out = survivors(), base(), {}
    for g, (mods, rx) in groups.items():
        ids = [m["id"] for m in left if mods is None or m["module"] in mods]
        left = [m for m in left if m["id"] not in set(ids)]
        cs = [t for t, c in b.items() if re.search(rx, t) and c["time"] <= 60]
        out[g] = ids
        write(f"first_{g}.ids", " ".join(ids))
        write(f"first_{g}.rx", regex(cs))
        print(f"{g}: mutants {len(ids)}, cases {len(cs)}, worst case {len(ids) * sum(b[t]['time'] for t in cs) / 3600:.0f} CPU-h")

elif stage == "survivors":
    s = [m["id"] for m in survivors()]
    write("survivors.txt", " ".join(s))
    print(f"survivors {len(s)}")

elif stage == "weak-group":   # 끝나지 않은 본 weak 묶음이 있으면 이름을, 다 끝났으면 done 을 쓴다
    rs = rows()
    g = [r for r in rs if r["kind"] == "weakgroup" and len(r["cases"]) == len(base())]
    if g:
        n = len({r["case"] for r in rs if r["kind"] == "weakcase" and r["group"] == g[-1]["group"]})
        print("done" if n == len(g[-1]["cases"]) else g[-1]["group"])

elif stage == "cheap":   # 형식 등가가 아닌 생존 변이
    eq = {r["id"] for r in rows() if r["kind"] == "equiv" and r["result"] == "equivalent"}
    s = [m["id"] for m in survivors() if m["id"] not in eq]
    write("cheap.txt", " ".join(s))
    print(f"cheap10 mutants {len(s)}")

elif stage == "weakcheck":   # 죽은 변이 표본(모듈과 case 마다 3개까지, 모듈마다 40개까지)과 그 killing case
    b, muts = base(), {m["id"]: m for m in json.load(open(M + "/mutants.json"))["mutants"]}
    kill = sorted((r["id"], r["killer"]) for r in rows() if r["kind"] == "final" and r["verdict"] == "killed"
                  and r.get("killer") in b and b[r["killer"]]["time"] <= 30)
    random.seed(6)
    random.shuffle(kill)
    n, per, pick = collections.Counter(), collections.Counter(), []
    for i, c in kill:
        k = muts[i]["module"]
        if n[(k, c)] < 3 and per[k] < 40:
            n[(k, c)] += 1
            per[k] += 1
            pick.append((i, c))
    write("weakcheck.ids", " ".join(sorted(i for i, _ in pick)))
    write("weakcheck.rx", regex(sorted({c for _, c in pick})))
    print(f"weak-check sample {len(pick)} mutants, {len({c for _, c in pick})} cases")

elif stage == "report":
    import mutreport as mr
    muts = json.load(open(M + "/mutants.json"))["mutants"]
    mr.ORDER = [k for k, _ in collections.Counter(m["module"] for m in muts).most_common()]
    mr.report(W, M + "/mutants.json", out=M + "/report_final.md")
    rs, b = rows(), base()
    fin, per = mr.finals(W), mr.cases(W)
    cov = mr.coverage(W, len(b))
    tv = {r["id"]: r["verdict"] for r in rs if r["kind"] == "tverify"}
    tvd = {r["id"]: r["detail"] for r in rs if r["kind"] == "tverify"}
    seen, inf = set(), collections.defaultdict(set)
    grp = {r["group"]: set(r["ids"]) for r in rs if r["kind"] == "weakgroup"}
    for r in rs:
        if r["kind"] == "weakcase":
            seen |= grp.get(r["group"], set())
            for i in r["infected"]:
                inf[i].add(r["case"])

    def status(m):
        i = m["id"]
        f, c = fin.get(i), cov.get(i)
        if f and f["verdict"] == "invalid":
            return "invalid"
        if (f and f["verdict"] == "killed") or (c and c[2]):
            if tv.get(i) == "pass":
                return "timeout_not_confirmed"   # 다시 돌려 통과한 timeout 이나 error: 잡힘으로 세지 않는다
            k = (f or {}).get("killer") or ""
            return "killed_timeout" if any(r["case"] == k and r["verdict"] == "timeout" for r in per.get(i, [])) else "killed"
        if (c and c[4]) or (f and f["verdict"] == "equivalent"):
            return "equiv_formal"
        if f is None and c is None:
            return "pending"
        if c and c[3] == 0:
            return "gap" if inf.get(i) else "unreached"
        return "undecided"
    st = {m["id"]: status(m) for m in muts}
    # 잡은 case 는 모두 원본(감시 코드만 넣은 weak 실행)에서 통과했어야 한다
    wv = {r["case"]: r["verdict"] for r in rs if r["kind"] == "weakcase"}
    killers = {r["killer"] for r in fin.values() if r["verdict"] == "killed" and r.get("killer")}
    badk = sorted(k for k in killers if wv.get(k) != "pass")
    pct = lambda a, n: f"{100.0 * a / n:.1f} %" if n else "-"
    out = ["| | mutants | invalid | killed | (by timeout) | equivalent (formal) | gap | unreached | undecided | pending | raw score | adjusted score |",
           "|---|" + "---:|" * 11]
    noff = "**total without pe_ffmem**"   # pe_ffmem 은 이 커밋에서 인스턴스되지 않아 잡힐 수 없다
    for name in mr.ORDER + ["**total**", noff]:
        c = collections.Counter(st[m["id"]] for m in muts if name == "**total**" or m["module"] == name
                                or (name == noff and m["module"] != "pe_ffmem"))
        n, k, e = sum(c.values()), c["killed"] + c["killed_timeout"], c["equiv_formal"]
        und = c["undecided"] + c["timeout_not_confirmed"]
        out.append(f"| {name} | {n} | {c['invalid']} | {k} | {c['killed_timeout']} | {e} | {c['gap']} | {c['unreached']} | {und} | {c['pending']} | "
                   f"{pct(k, n - c['invalid'])} | {pct(k, n - c['invalid'] - e)} |")
    cpu = sum(r.get("time") or 0 for r in rs if r["kind"] in ("case", "tverify", "weakcase")) / 3600
    # 시간 초과나 오류로 잡힌 변이는 모두 다시 돌린 기록이 있어야 하고, 다시 돌려도 $stop 이 아닌 오류면 사람이 본다
    kv = {}
    for i, s in st.items():
        if s in ("killed", "killed_timeout"):
            k = (fin.get(i) or {}).get("killer")
            vs = [r["verdict"] for r in per.get(i, []) if r["case"] == k]
            kv[i] = vs[-1] if vs else "none"
    errs = sorted(i for i, v in kv.items() if v == "error")
    open_ = sorted(i for i, v in kv.items() if v not in ("fail", "timeout", "error") or (v != "fail" and (
        tv.get(i) not in ("fail", "timeout", "error")
        or (tv[i] == "error" and not tvd[i].startswith("simulation stopped by $stop")))))
    out += ["", f"Kills by an error of the case {len(errs)}: {errs or 'none'}. "
            f"Timeout and error kills not settled by the rerun {len(open_)}: {open_ or 'none'}."]
    le = {r["id"]: r for r in rs if r["kind"] == "equiv"}
    ee = sorted(i for i, r in le.items() if r["result"] == "error" or r["detail"].startswith("equiv_error"))
    out += ["", f"Formal check ended by an error of yosys, counted as not proven {len(ee)}: {ee or 'none'}."]
    out += ["", f"Cases of the baseline {len(b)}; CPU time of cases {cpu:.1f} h; timeout and error kills that passed when run again "
            f"{sum(v == 'timeout_not_confirmed' for v in st.values())} (counted as undecided).",
            f"Killing cases {len(killers)}; not passing on the original in the weak run: {badk or 'none'}.",
            "gap and unreached are assigned by rule (every infected case run and passed; no case infected), not by reading."]
    write("final_tables.md", "\n".join(out) + "\n")
    json.dump(st, open(M + "/status.json", "w"), indent=0)
    print("\n".join(out[-12:]))
    if open_:
        sys.exit(f"GATE FAIL: 환경 문제일 수 있는 잡힘 {len(open_)} 개가 남았습니다 {open_}")

elif stage == "instrument-check":   # 시뮬레이션 없이 감염 감시 코드가 모든 변이에 붙는지만 본다
    import mutinf
    muts = json.load(open(M + "/mutants.json"))["mutants"]
    k = mutinf.instrument(tree + "/src", M + "/instr_check", muts)
    print("monitors", collections.Counter(k.values()))
else:
    sys.exit("unknown stage " + stage)
