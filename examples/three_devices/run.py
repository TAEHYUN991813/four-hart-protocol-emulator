#!/usr/bin/env python3
# 세 장치 예제의 경우들을 차례로 시뮬레이션하고 결과 표를 만드는 실행기
"""Simulate every case of this example on the chip's RTL and write the table.

    python3 examples/three_devices/run.py                   all cases, three at a time
    python3 examples/three_devices/run.py --case swap_0     one case (its output on the screen)
    python3 examples/three_devices/run.py --keep            also write results/ of this folder again
    python3 examples/three_devices/run.py --done            no simulation: the cases that already ran

A case counts as done only while the circuit, the programs and the test are the ones it ran with.
It needs what the other simulations of the repository need: iverilog and test/requirements.txt.
The last line is THREE_DEVICES PASS or THREE_DEVICES FAIL, and the exit status follows it.
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
TEST = os.path.join(ROOT, "test")
WORK = os.path.join(TEST, "sim_build", "three_devices")       # in .gitignore
CASES = ["scan_all", "scan_thermometer", "scan_expander", "scan_eeprom", "devices", "alarm", "show"] \
    + [f"swap_{g}" for g in range(10)] + [f"cut_{g}" for g in range(6)] + ["control_reset", "control_no_jump", "control_wrong_address"]


def make(*args, **env):
    e = dict(os.environ, PWD=TEST, PYTHONPATH=HERE, PYTHONWARNINGS="ignore", **env)
    return subprocess.run(["make", "NODUMP=1", "SIM_BUILD=" + WORK, *args], cwd=TEST, env=e, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def stamp():
    """One hash over everything a case depends on: the circuit, the memories, the programs, the tests."""
    h = hashlib.sha256()
    names = [os.path.join(ROOT, d, n) for d in ("src", "firmware", "test") for n in os.listdir(os.path.join(ROOT, d)) if n.endswith((".v", ".pe", ".py"))]
    for n in sorted(names) + [os.path.join(HERE, n) for n in ("expander_eeprom.pe", "test_three_devices.py")]:
        h.update(open(n, "rb").read())
    return h.hexdigest()


def run(case):
    """(passed, seconds, what the case measured). The planted fault must fail, for its own reason."""
    t0, s, plant = time.time(), stamp(), case == "control_wrong_address"
    out, name = os.path.join(WORK, "out", "planted" if plant else ""), "scan_all" if plant else case
    p = make("COCOTB_TEST_MODULES=test_three_devices", "COCOTB_RESULTS_FILE=" + os.path.join(WORK, case + ".xml"),
             THREE_CASE=name, THREE_OUT=out, **({"THREE_PLANT": "1"} if plant else {}))
    text = p.stdout.replace(ROOT, ".")
    keep = [l for l in text.splitlines() if " INFO " in l or "Error" in l or l.lstrip().startswith("**")]
    with open(os.path.join(WORK, "out", case + ".log"), "w", encoding="utf8") as f:
        f.write("\n".join(l for l in keep if "FWLOAD name=test text" not in l and "site-packages" not in l) + "\n")
    with open(os.path.join(WORK, case + ".full.log"), "w", encoding="utf8") as f:
        f.write(p.stdout)
    path = os.path.join(out, name + ".json")
    r = json.load(open(path)) if os.path.exists(path) else {}
    ok = p.returncode == 0
    if plant: ok = not ok and "AssertionError: addresses" in text and len(r.get("answering", [])) == 9
    x = (ok, time.time() - t0, r)
    with open(os.path.join(WORK, case + ".done.json"), "w") as f: json.dump([s, x], f)
    return x


def done(case):
    """What run() gave for this case, if nothing has changed since."""
    path = os.path.join(WORK, case + ".done.json")
    s, x = json.load(open(path)) if os.path.exists(path) else (None, None)
    return x if s == stamp() else None


def table(res):
    """The tables of results/table.md from what the cases measured."""
    out, w = [], lambda *c: out.append("| " + " | ".join(str(x) for x in c) + " |")
    def head(*c): w(*c); w(*["---"] * len(c))
    say = lambda ok: "pass" if ok else "FAIL"

    out += ["# Results", "", "Written by `run.py --keep`. All times are times on the simulated bus. The rows of every transfer are in the `.tsv` files beside this one.", "",
            "## Who answers", ""]
    head("Harts that run", "Addresses that answer, of 0x08 to 0x77", "Case")
    for c, what in (("scan_all", "all four"), ("scan_thermometer", "0 and 1, the thermometer"), ("scan_expander", "2, the expander"), ("scan_eeprom", "3, the EEPROM")):
        if c in res: w(what, " ".join(res[c][2].get("answering", [])), say(res[c][0]))
    if "control_wrong_address" in res:
        ok, _, r = res["control_wrong_address"]
        w("all four, and a fault planted in the EEPROM's address", " ".join(r.get("answering", [])), "pass: the test reports it" if ok else "FAIL")

    out += ["", "## Each device does its work", ""]
    head("What the host does", "What it gets", "Case")
    if "devices" in res:
        ok, _, r = res["devices"]
        w("reads the thermometer in the order of the Linux driver, the room at 23.5 °C", ", ".join(map(str, r.get("temp1_input", []))), say(ok))
        w("writes two pages of the EEPROM and reads them back", r.get("eeprom"), say(ok))
        w("sets four outputs of the expander to 1, 0, 1, 0", "pins P1 to P4: " + ", ".join(map(str, r.get("port_pins_0_to_4", [])[1:])), say(ok))
    if "alarm" in res:
        ok, _, r = res["alarm"]
        w("reads the thermometer's alarm through the expander: before, at 30 °C, after it has read the temperature", ", ".join(map(str, r.get("input_0", []))), say(ok))

    swaps = [(c, res[c]) for c in CASES if c.startswith("swap_") and c in res]
    cuts = [(c, res[c]) for c in CASES if c.startswith("cut_") and c in res]
    show = [(c, res[c]) for c in CASES if c == "show" and c in res]
    ctl = [(c, res[c]) for c in ("control_reset", "control_no_jump") if c in res]
    out += ["", "## The thermometer while two devices change", ""]
    head("Record", "Changes", "Temperature reads", "No answer", "Wrong value", "Longest read, otherwise", "Longest read, during a change", "Longest wait for a free bus, otherwise", "during a change",
         "First right answer of the new device after", "Case")
    def add(name, rows, passed="pass"):
        rs = [r for _, (_, _, r) in rows if "normal" in r]
        if not rs: return
        s = lambda k: sum(r[p][k] for r in rs for p in ("normal", "change"))
        m = lambda p, k: f"{max(r[p][k] for r in rs):.1f} µs"
        first = [e.get("first_right_us") for r in rs for e in r.get("changes", [dict(first_right_us=r.get("first_right_ends_us", 0) - r.get("change_starts_us", 0))])]
        times = "never" if None in first else f"{min(first):.1f} µs" + (f" to {max(first):.1f} µs" if len(first) > 1 else "")
        w(name, sum(len(r.get("changes", [0])) for r in rs), f"{s('reads')}, {sum(r['change']['reads'] for r in rs)} of them during a change", s("missing"), s("wrong"),
          m("normal", "longest_us"), m("change", "longest_us"), m("normal", "longest_wait_us"), m("change", "longest_wait_us"), times, passed if all(ok for _, (ok, _, _) in rows) else "FAIL")
    add("core 1 stops and starts inside temperature reads", swaps)
    add("core 1 stops inside a transfer with a device that goes", cuts)
    add("the host asks all four addresses in turn, the record of the picture", show)
    for c, x in ctl:
        if c == "control_reset": add("control: the same change by a reset of the chip", [(c, x)], "pass: the test sees the lost reads")
        else: add("control: the change without the jump to the first word", [(c, x)], "pass: the test sees that the new device is missing")

    out += ["", "## Every change", "", "The time runs from the first SPI edge of the change to the STOP of the first right answer of the new device.", ""]
    head("Case", "New on core 1", "Words", "Core 1 stops in", "Core 1 starts in", "Core 1 stands", "First right answer after", "Afterwards: supply, expander, EEPROM")
    for c, (_, _, r) in swaps:
        for e in r.get("changes", []):
            w(c, e["to"], e["words"], e["stop"][1], e["start"][1], f"{e['stands_us']} µs", f"{e['first_right_us']} µs", ", ".join(e["answers"].values()))

    out += ["", "## Stops and starts in the middle of a transfer with core 1", ""]
    head("Case", "Core 1", "What the host reads in that transfer", "The host waits for a free bus", "Next temperature", "It starts after", "First right answer of the new device after")
    for c, (_, _, r) in cuts:
        for e in r.get("changes", []):
            x = e["cut_transfer"]
            w(c, e["cut"], (x["read"] or "nothing") + (f" ({x['result']})"), f"{e['host_waited_us']} µs", e["next_temperature"], f"{e['next_temperature_us']} µs", f"{e['first_right_us']} µs")
    return "\n".join(out) + "\n"


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--case", action="append", choices=CASES)
    a.add_argument("--jobs", type=int, default=3)
    a.add_argument("--keep", action="store_true")
    a.add_argument("--done", action="store_true")
    a = a.parse_args()
    wanted = a.case or CASES
    cases = [c for c in wanted if not a.done or done(c)]
    os.makedirs(os.path.join(WORK, "out", "planted"), exist_ok=True)
    p = make(os.path.join(WORK, "sim.vvp"))
    if p.returncode: sys.exit(p.stdout[-3000:] + "\nTHREE_DEVICES FAIL: the simulation does not build")
    res = {}
    with ThreadPoolExecutor(a.jobs) as pool:
        jobs = {c: pool.submit(done if a.done else run, c) for c in cases}
        for c, j in jobs.items():
            res[c] = j.result()
            print(f"{'ok  ' if res[c][0] else 'FAIL'} {c:22s} {res[c][1]:4.0f} s", flush=True)
            if a.case or not res[c][0]: print("\n".join("     " + l[:400] for l in open(os.path.join(WORK, "out", c + ".log"), encoding="utf8").read().splitlines()[-14:]))
    ok = cases == wanted and all(r[0] for r in res.values())
    if cases != wanted: print("not run yet: " + " ".join(c for c in wanted if c not in cases))
    t = table(res)
    with open(os.path.join(WORK, "out", "table.md"), "w", encoding="utf8") as f: f.write(t)
    if a.keep:
        if cases != CASES: sys.exit("THREE_DEVICES FAIL: --keep wants all cases")
        dst = os.path.join(HERE, "results")
        shutil.rmtree(dst, ignore_errors=True)
        os.makedirs(dst)
        names = ["table.md"] + [c + ".log" for c in CASES] + [c + ".tsv" for c in CASES if c != "control_wrong_address"] + ["show.json", "show.wires.tsv"]
        for n in names: shutil.copy(os.path.join(WORK, "out", n), dst)
        with open(os.path.join(dst, "files.sha256"), "w") as f:
            f.write("".join(f"{hashlib.sha256(open(os.path.join(dst, n), 'rb').read()).hexdigest()}  {n}\n" for n in sorted(names)))
    print(f"table: {os.path.relpath(os.path.join(HERE, 'results', 'table.md') if a.keep else os.path.join(WORK, 'out', 'table.md'), ROOT)}")
    print("THREE_DEVICES " + ("PASS" if ok else "FAIL") + f" ({sum(r[0] for r in res.values())} of {len(wanted)} cases)")
    sys.exit(not ok)


if __name__ == "__main__":
    main()
