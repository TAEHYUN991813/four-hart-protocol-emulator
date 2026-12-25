#!/usr/bin/env python3
# 두 LibreLane 판(패키지 기본값과 PDK config.tcl)의 FLOW_DEFAULTS 키 값을 hard_gate 표와 키마다 대조하는 표 생성기
"""Key-by-key table of tools/hard_gate.py FLOW_DEFAULTS against two LibreLane installs.

  python3 defaults_table.py NAME=VENV_PYTHON,PDK_DIR [NAME=VENV_PYTHON,PDK_DIR ...]
                           [--run RESOLVED_JSON --config CONFIG_JSON] > table.md

VENV_PYTHON is the python of a venv with that LibreLane installed; PDK_DIR is the PDK root
(the folder holding ihp-sg13cmos5l/libs.tech/librelane). A key's value in a flow is the PDK's
`set ::env(KEY)` in libs.tech/librelane/config.tcl or sg13cmos5l_stdcell/config.tcl if set
there, else the package default (Classic flow and its steps). Values are compared as
hard_gate compares them (norm, split_list). --run adds the values a run's resolved.json holds;
keys its --config sets are shown but not judged (the gate compares those with the config).
Exit 1 if any value differs from FLOW_DEFAULTS.
"""
import importlib.util, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("hard_gate", os.path.join(HERE, "..", "..", "tools", "hard_gate.py"))
hg = importlib.util.module_from_spec(spec); spec.loader.exec_module(hg)

DUMP = r"""
import json, sys, librelane
from librelane.flows.classic import Classic
vs = {}
for v in list(Classic.config_vars) + [v for st in Classic.Steps for v in st.config_vars]:
    vs.setdefault(v.name, v)
out = {"_version": getattr(librelane, "__version__", "?")}
for k in json.loads(sys.argv[1]):
    v = vs.get(k)
    if v is None: out[k] = None; continue
    d = getattr(v.default, "value", v.default)
    try: json.dumps(d)
    except TypeError: d = str(d)
    out[k] = d
print(json.dumps(out))
"""
SET = re.compile(r'^\s*set\s+::env\((\w+)\)\s+"?([^"]*)"?\s*$')


def pdk_values(root):
    out = {}
    base = os.path.join(root, "ihp-sg13cmos5l", "libs.tech", "librelane")
    for rel in ("config.tcl", os.path.join("sg13cmos5l_stdcell", "config.tcl")):
        for line in open(os.path.join(base, rel)):
            m = SET.match(line)
            if m:
                out[m.group(1)] = m.group(2)
    return out


def flow_values(py, root, keys):
    pkg = json.loads(subprocess.check_output([py, "-c", DUMP, json.dumps(keys)], text=True))
    pdk = pdk_values(root)
    return pkg.pop("_version"), {k: (pdk[k], "pdk") if k in pdk else (pkg.get(k), "package") for k in keys}


def same(got, want):
    return hg.norm(hg.split_list(got) if isinstance(want, list) else got) == hg.norm(want)


def main(argv):
    run, cfg = None, {}
    for opt in ("--run", "--config"):
        if opt in argv:
            i = argv.index(opt); d = json.load(open(argv[i + 1])); del argv[i:i + 2]
            run, cfg = (d, cfg) if opt == "--run" else (run, d)
    keys = sorted(hg.FLOW_DEFAULTS)
    cols = []
    for a in argv:
        name, rest = a.split("=", 1); py, root = rest.split(",", 1)
        ver, vals = flow_values(py, root, keys)
        cols.append((f"{name} ({ver})", vals))
    head = ["key", "hard_gate FLOW_DEFAULTS"] + [c[0] for c in cols] + (["run resolved.json"] if run else [])
    print("| " + " | ".join(head) + " | same |"); print("|" + "---|" * (len(head) + 1))
    bad = 0
    for k in keys:
        want = hg.FLOW_DEFAULTS[k]
        cells = [f"`{k}`", f"`{json.dumps(want)}`"]
        ok = True
        for _, vals in cols:
            v, src = vals[k]
            ok &= same(v, want); cells.append(f"`{json.dumps(v)}` ({src})")
        if run:
            if k in cfg:
                cells.append(f"`{json.dumps(run.get(k))}` (set by config, not judged)")
            else:
                ok &= same(run.get(k), want); cells.append(f"`{json.dumps(run.get(k))}`")
        bad += not ok
        print("| " + " | ".join(cells) + f" | {'yes' if ok else '**no**'} |")
    print(f"\n{len(keys)} keys, {bad} differ")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
