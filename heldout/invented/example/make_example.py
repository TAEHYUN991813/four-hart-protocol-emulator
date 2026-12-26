#!/usr/bin/env python3
# 지어낸 프로토콜의 고정 시험 하나를 Icarus 로 돌려 선과 구동 주체를 기록하고, 값을 규격대로 풀어 확인한 뒤 draw.io 파형 그림(영어·한국어)을 만드는 도구
"""Usage:
  make_example.py <repository> <out folder> [--id inv_cd] [--mode chip|model] [--tests DIR] [--fw FILE] [--record TSV]

  --mode chip   (default) the frozen tests of heldout/invented/<id>/tests run on the circuit in src/ with the firmware
                heldout/invented/<id>/<id>.pe, as heldout/invented/check.sh runs them (Icarus, cocotb).
  --mode model  the same tests run on class Node of node_<id>.py in the place of the chip (kit/model_chip.v and
                kit/node_model.py, as ./run model of the kit does). No firmware is needed.
  --tests DIR   where test_<id>.py, partner_<id>.py and node_<id>.py are (default heldout/invented/<id>/tests).
  --fw FILE     another firmware file in place of <id>.pe (chip mode).
  --record TSV  skip the simulation and draw from a record made before.

Writes into the out folder: wave_<id>.tsv (every change of the wires in the drawn span), check_<id>.txt, and
wave_<id>_en / _ko .drawio and .png. The decoded fields are compared with the command that the test sends; on any
difference no figure is written and the exit code is 1.

Everything that belongs to one protocol is in PROTO below. For another protocol add an entry there."""
import argparse
import ast
import os
import resource
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import docfig  # noqa: E402


# ---------------------------------------------------------------------------------------------------------------------
# Protocol settings: the only part to change for another protocol.
# ---------------------------------------------------------------------------------------------------------------------
def _bytes_with_parity(bits, names):
    """Splits wire bits into 9-bit bytes: 8 data bits, least significant first, then even parity."""
    out = []
    for i, name in enumerate(names):
        b = bits[9 * i:9 * i + 9]
        out.append(dict(name=name, value=sum(v << k for k, v in enumerate(b[:8])), parity=b[8], parity_ok=sum(b) % 2 == 0))
    return out


def _inv_cd_decode(bits):
    hdr, ln = _bytes_with_parity(bits, ["HDR", "LEN"])
    hdr["seed"], hdr["kind"] = hdr["value"] & 0x7F, hdr["value"] >> 7
    return [hdr, ln]


def _inv_cd_expect(cmd):
    """The fields that the command of the test asks for (spec section 10: 01, SEED, LEN, data; HDR = SEED)."""
    assert cmd[0] == 0x01, f"the first command of the test is not an exchange: {cmd}"
    return {"HDR": cmd[1], "LEN": cmd[2]}


PROTO = {
    "inv_cd": dict(
        test_module="test_inv_cd", test="example_1", send_call="send",
        rows=[("CLK", 0), ("DATA", 1)],
        clock="CLK", data="DATA", edge="fall",
        bits=18,
        groups=[(0, 8, "HDR"), (8, 9, "P"), (9, 17, "LEN"), (17, 18, "P")],
        setup_ns=625,
        before_ns=1250,
        after_ns=1700,
        decode=_inv_cd_decode,
        expect=_inv_cd_expect,
        text={
            "en": dict(
                chip="driven by the chip", partner="driven by the partner", released="released (high)",
                CLK="CLK\nfrom the chip", DATA="DATA\npulled low\nby either side",
                HDR="HDR = 0x{value:02X}: start value {seed:02X}, request", LEN="LEN = 0x{value:02X}: {value} payload bytes",
                P="P",
                foot="DATA is read at each CLK fall (marks). One bit = {bit_us} us, lowest bit first.\n"
                     "P = parity: it makes the number of ones in each 9 bits even."),
            "ko": dict(
                chip="칩이 구동", partner="상대가 구동", released="놓음 (high)",
                CLK="CLK\n칩이 냄", DATA="DATA\n양쪽이\nlow 로 당김",
                HDR="HDR = 0x{value:02X}: 시작값 {seed:02X}, 요청", LEN="LEN = 0x{value:02X}: 내용 {value} 바이트",
                P="P",
                foot="CLK 가 떨어질 때 DATA 를 읽습니다 (눈금). 1 비트 = {bit_us} us, 낮은 비트부터.\n"
                     "P = 패리티: 9 비트마다 1 의 개수를 짝수로 만듭니다."),
        }),
}


# ---------------------------------------------------------------------------------------------------------------------
# The simulation: one frozen test, with a recorder of the wires around it.
# ---------------------------------------------------------------------------------------------------------------------
RECORDER = '''# 고정 시험 하나를 그대로 돌리며 선의 값과 칩·상대의 구동을 바뀔 때마다 기록하는 cocotb 모듈
import importlib
import os

import cocotb
from cocotb.triggers import First, Timer
from cocotb.utils import get_sim_time

MOD = importlib.import_module(os.environ["EX_MODULE"])
RUN = getattr(MOD, os.environ["EX_TEST"]).func


@cocotb.test()
async def record(dut):
    pins = [int(p) for p in os.environ["EX_PINS"].split(",")]
    sigs = [getattr(dut, f"p{p}") for p in pins] + [dut.uio_oe, dut.uio_out, dut.ext_oe, dut.ext_out]
    rows = []

    def bit(sig, pin):
        s = str(sig.value)
        return s[len(s) - 1 - pin]

    def sample():
        return tuple(str(getattr(dut, f"p{p}").value) + bit(dut.uio_oe, p) + bit(dut.uio_out, p) + bit(dut.ext_oe, p)
                     + bit(dut.ext_out, p) for p in pins)

    async def watch():
        last = None
        while True:
            row = sample()
            if row != last:
                rows.append((round(get_sim_time("ps")),) + row)
                last = row
            await First(*(s.value_change for s in sigs))
            await Timer(1, "step")

    task = cocotb.start_soon(watch())
    try:
        await RUN(dut)
    finally:
        task.cancel()
        with open(os.environ["EX_OUT"], "w") as f:
            f.write("ps\\t" + "\\t".join(f"P{p}" for p in pins) + "\\n")
            for r in rows:
                f.write("\\t".join(map(str, r)) + "\\n")
'''


def first_command(test_file, test, send_call):
    """The bytes of the first command that the test function hands to the computer (the first <x>.send([...]))."""
    tree = ast.parse(open(test_file, encoding="utf8").read())
    for fn in ast.walk(tree):
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and fn.name == test:
            calls = [c for c in ast.walk(fn) if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute)
                     and c.func.attr == send_call and c.args]
            calls.sort(key=lambda c: (c.lineno, c.col_offset))
            if calls:
                return list(ast.literal_eval(calls[0].args[0]))
    raise SystemExit(f"FAIL no call .{send_call}([...]) in {test} of {test_file}")


def _mem_limit():
    """The simulation stays under 2 GiB of address space (draw.io, an Electron program, cannot run under such a limit)."""
    resource.setrlimit(resource.RLIMIT_AS, (2_000_000 * 1024, 2_000_000 * 1024))


def simulate(args, P, rec):
    repo, pid = os.path.abspath(args.repo), args.id
    inv = os.path.join(repo, "heldout", "invented")
    tests = os.path.abspath(args.tests or os.path.join(inv, pid, "tests"))
    kit = os.path.join(inv, "kit")
    work = tempfile.mkdtemp(prefix=f"example_{pid}.", dir=os.environ.get("TMPDIR", "/tmp"))
    try:
        t = os.path.join(work, "test")
        if args.mode == "chip":
            for x in ("src", "macro", "tools", "info.yaml"):
                os.symlink(os.path.join(repo, x), os.path.join(work, x))
            shutil.copytree(os.path.join(repo, "test"), t, ignore=shutil.ignore_patterns("sim_build", "results.xml"))
            for f in ("node.py", "wires.py"):
                shutil.copy(os.path.join(kit, f), t)
            os.mkdir(os.path.join(work, "firmware"))
            fw = args.fw or os.path.join(inv, pid, pid + ".pe")
            if not os.path.exists(fw):
                raise SystemExit(f"FAIL no firmware {fw} (use --mode model before the firmware exists)")
            shutil.copy(fw, os.path.join(work, "firmware", pid + ".pe"))
            core1 = os.path.join(inv, pid, pid + "_core1.pe")
            if not args.fw and os.path.exists(core1):
                shutil.copy(core1, os.path.join(work, "firmware"))
            make = ["make", "-B", "NODUMP=1", "COCOTB_TEST_MODULES=rec_example"]
        else:
            os.mkdir(t)
            os.symlink(os.path.join(repo, "tools"), os.path.join(work, "tools"))
            for f in os.listdir(os.path.join(repo, "test")):
                if f.endswith(".py") or f == "tb.v":
                    shutil.copy(os.path.join(repo, "test", f), t)
            shutil.copy(os.path.join(kit, "model_chip.v"), t)
            shutil.copy(os.path.join(kit, "wires.py"), t)
            shutil.copy(os.path.join(kit, "node_model.py"), os.path.join(t, "node.py"))
            with open(os.path.join(t, "Makefile"), "w") as f:
                f.write(f"SIM=icarus\nTOPLEVEL_LANG=verilog\nCOMPILE_ARGS=-DGL_TEST -DNODUMP\n"
                        f"VERILOG_SOURCES={t}/tb.v {t}/model_chip.v\nTOPLEVEL=tb\nCOCOTB_TEST_MODULES=rec_example\n"
                        "include $(shell cocotb-config --makefiles)/Makefile.sim\n")
            make = ["make", "-B"]
        for f in os.listdir(tests):
            if f.endswith(".py"):
                shutil.copy(os.path.join(tests, f), t)
        if args.mode == "model" and not os.path.exists(os.path.join(t, f"node_{pid}.py")):
            raise SystemExit(f"FAIL no node_{pid}.py in {tests}")
        open(os.path.join(t, "rec_example.py"), "w").write(RECORDER)
        env = dict(os.environ, EX_MODULE=P["test_module"], EX_TEST=P["test"], EX_OUT=rec, INV_ID=pid,
                   EX_PINS=",".join(str(p) for _, p in P["rows"]))
        log = rec[:-4] + ".log"
        with open(log, "w") as lf:
            r = subprocess.run(make, cwd=t, env=env, stdout=lf, stderr=subprocess.STDOUT, preexec_fn=_mem_limit)
        text = open(log, errors="replace").read()
        ok = r.returncode == 0 and "TESTS=1 PASS=1 FAIL=0" in text
        print(f"{'PASS' if ok else 'FAIL'} {P['test']} on the {args.mode} ({pid}), log {log}")
        if not ok:
            for line in text.splitlines():
                if "Error" in line or "FAIL" in line or "TESTS=" in line:
                    print("   ", line.strip()[:200])
            raise SystemExit(1)
    finally:
        shutil.rmtree(work, ignore_errors=True)


# ---------------------------------------------------------------------------------------------------------------------
# From the record to bits, fields and the span to draw.
# ---------------------------------------------------------------------------------------------------------------------
def load(rec, P):
    rows = []
    for line in open(rec):
        if line.startswith("ps"):
            continue
        f = line.split()
        rows.append((int(f[0]), {name: f[1 + i] for i, (name, _) in enumerate(P["rows"])}))
    return rows


def who(state):
    """state = line, chip enable, chip out, partner enable, partner out (characters of the record)."""
    line, coe, cout, poe, pout = state
    chip = cout if coe == "1" else None
    partner = pout if poe == "1" else None
    if chip is not None and partner is not None:
        return "both", line
    if chip is not None:
        return "chip", line
    if partner is not None:
        return "partner", line
    return "released", line


def analyse(rows, P):
    clk, data, edge = P["clock"], P["data"], P["edge"]
    want = "0" if edge == "fall" else "1"
    edges = []
    for (t0, a), (t1, b) in zip(rows, rows[1:]):
        if a[clk][0] != b[clk][0] and b[clk][0] == want and who(b[clk])[0] == "chip":
            edges.append(t1)
    if len(edges) < P["bits"] + 1:
        raise SystemExit(f"FAIL only {len(edges)} clock edges in the record")
    edges = edges[:P["bits"] + 1]

    def at(t):
        st = rows[0][1]
        for tt, s in rows:
            if tt > t:
                break
            st = s
        return st

    bits = []
    for e in edges[:P["bits"]]:
        line = at(e)[data][0]
        if line not in "01":
            raise SystemExit(f"FAIL DATA is {line!r} at the edge at {e / 1e6:.4f} us")
        bits.append(int(line))
    periods = [b - a for a, b in zip(edges, edges[1:])]
    t0 = edges[0] - P["before_ns"] * 1000
    t1 = edges[P["bits"] - 1] + P["after_ns"] * 1000
    span = [(t, s) for t, s in rows if t0 < t < t1]
    span = [(t0, at(t0))] + span
    return dict(edges=edges[:P["bits"]], bits=bits, periods=periods, t0=t0, t1=t1, span=span)


def verify(A, P, cmd):
    """Compares the decoded fields with the command of the test, and checks who drove the wires in the span."""
    fields = P["decode"](A["bits"])
    want = P["expect"](cmd)
    lines, ok = [], True
    for f in fields:
        good = f["value"] == want.get(f["name"], f["value"]) and f["parity_ok"]
        ok &= good
        lines.append(f"{'ok  ' if good else 'BAD '} {f['name']} = 0x{f['value']:02X} (test 0x{want[f['name']]:02X}), "
                     f"parity {f['parity']} {'right' if f['parity_ok'] else 'WRONG'}")
    if "kind" in fields[0]:
        good = fields[0]["kind"] == 0
        ok &= good
        lines.append(f"{'ok  ' if good else 'BAD '} HDR bit 7 = {fields[0]['kind']} (0 = request)")
    seen = {}
    for _, s in A["span"]:
        for name, _ in P["rows"]:
            seen.setdefault(name, set()).add(who(s[name]))
    for name, kinds in seen.items():
        bad = [k for k in kinds if k[0] == "both" or k[1] not in "01" or (name == P["data"] and k == ("chip", "1"))]
        ok &= not bad
        lines.append(f"{'ok  ' if not bad else 'BAD '} {name}: " + ", ".join(f"{k[0]} {k[1]}" for k in sorted(kinds)))
    per = sorted(A["periods"])[len(A["periods"]) // 2]
    lines.append(f"info edge to edge {min(A['periods']) / 1e3:.0f} to {max(A['periods']) / 1e3:.0f} ns, median {per / 1e3:.0f} ns")
    return ok, fields, lines, per


# ---------------------------------------------------------------------------------------------------------------------
# The figure.
# ---------------------------------------------------------------------------------------------------------------------
COL = {"chip": "#1B7F3B", "partner": "#1F4E9E", "released": "#808080"}
X0, X1 = 200, 990


def draw(f, t, A, P, fields, per):
    sx = (X1 - X0) / (A["t1"] - A["t0"])

    def x(ps):
        return round(X0 + (min(max(ps, A["t0"]), A["t1"]) - A["t0"]) * sx, 1)

    present = {who(st[name])[0] for _, st in A["span"] for name, _ in P["rows"]}
    for i, k in enumerate(k for k in ("chip", "partner", "released") if k in present):
        lx = X0 + i * 265
        f.poly([(lx, 15), (lx + 36, 15)], COL[k], 3)
        f.lab(lx + 42, 0, 215, 30, t[k], 16, align="left")

    def trace(name, y, h):
        pts = A["span"] + [(A["t1"], A["span"][-1][1])]
        runs = []
        for (ta, sa), (tb, _) in zip(pts, pts[1:]):
            k, v = who(sa[name])
            yy = y + 3 if v == "1" else y + h - 3
            if runs and runs[-1][0] == k:
                runs[-1][1] += [(x(ta), yy), (x(tb), yy)]
            else:
                start = [(x(ta), runs[-1][1][-1][1])] if runs else []
                runs.append([k, start + [(x(ta), yy), (x(tb), yy)]])
        for k, p in runs:
            f.poly(p, COL.get(k, "#FF0000"), 2.5)

    f.blk(0, 52, 180, 76, t["CLK"], "green")
    trace(P["clock"], 70, 40)
    yl, yh, yd = 140, 172, 214
    f.blk(0, 166, 180, 96, t["DATA"], "white")
    lo = [e - P["setup_ns"] * 1000 for e in A["edges"]] + [A["edges"][-1] + per - P["setup_ns"] * 1000]
    by = {fl["name"]: fl for fl in fields}
    for a, b, g in P["groups"]:
        txt = t[g].format(**by[g]) if g in by else t[g]
        f.lab(x(lo[a]), yl, x(lo[b]) - x(lo[a]), 28, txt, 16)
    for i, v in enumerate(A["bits"]):
        par = any(g == "P" and a <= i < b for a, b, g in P["groups"])
        f.hexa(x(lo[i]), x(lo[i + 1]), yh, 30, str(v), "yellow" if par else "white")
    trace(P["data"], yd, 40)
    for e in A["edges"]:
        f.poly([(x(e), yd + 46), (x(e), yd + 62)], "#000000", 2)
    f.lab(X0 - 20, yd + 74, X1 - X0 + 30, 56, t["foot"].format(bit_us=f"{per / 1e6:g}"), 16)


def export(name, out, fn, langs):
    res, ok = [], True
    for lang in langs:
        fig = docfig.Fig(lang)
        fn(fig, lang)
        bad, W, H, n = docfig.check(fig)
        bad += [f"the word host: {item[5]!r}" for item in fig.t if "host" in item[5].lower()]
        d = os.path.join(out, f"{name}_{lang}.drawio")
        png = d[:-7] + ".png"
        open(d, "w", encoding="utf8").write(fig.xml(name))
        if os.path.exists(png):
            os.remove(png)
        subprocess.run(["xvfb-run", "-a", "drawio", "-x", "-f", "png", "-s", "2", "-b", "12", "-o", png, d],
                       capture_output=True, timeout=180)
        made = os.path.exists(png)
        small = min(z for *_, z in fig.t)
        res.append(f"{'OK  ' if made and not bad else 'FAIL'} {png} width {W:.0f} px, height {H:.0f} px, "
                   f"smallest text {small} px" + (f", {n} words" if lang == "en" else "")
                   + ("" if made else ", no PNG") + "".join("\n     " + b for b in bad))
        ok &= made and not bad
    return ok, res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("repo")
    ap.add_argument("out")
    ap.add_argument("--id", default="inv_cd")
    ap.add_argument("--mode", choices=("chip", "model"), default="chip")
    ap.add_argument("--tests")
    ap.add_argument("--fw")
    ap.add_argument("--record")
    args = ap.parse_args()
    P = PROTO[args.id]
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)
    tests = args.tests or os.path.join(args.repo, "heldout", "invented", args.id, "tests")
    cmd = first_command(os.path.join(tests, P["test_module"] + ".py"), P["test"], P["send_call"])
    rec = args.record or os.path.join(out, f"record_{args.id}_{args.mode}.tsv")
    if not args.record:
        simulate(args, P, os.path.abspath(rec))
    A = analyse(load(rec, P), P)
    ok, fields, lines, per = verify(A, P, cmd)
    name = f"wave_{args.id}"
    with open(os.path.join(out, f"{name}.tsv"), "w") as f:
        f.write(f"# {name}: the wires in the span of {name}_en.png, from {os.path.basename(rec)} ({args.mode}), "
                f"test {P['test']} of {P['test_module']}.py\n# time in ps; per wire: line, chip enable, chip out, "
                "partner enable, partner out\n")
        f.write("ps\t" + "\t".join(n for n, _ in P["rows"]) + "\n")
        for tt, s in A["span"]:
            f.write(f"{tt}\t" + "\t".join(s[n] for n, _ in P["rows"]) + "\n")
    lines = [f"command of the test: {' '.join(f'{b:02X}' for b in cmd)}",
             "bits on the wire: " + " ".join("".join(map(str, A["bits"][i:i + 9])) for i in range(0, len(A["bits"]), 9))] + lines
    if not ok:
        lines.append("CHECK FAIL: no figure")
        open(os.path.join(out, f"check_{args.id}.txt"), "w").write("\n".join(lines) + "\n")
        print("\n".join(lines))
        return 1
    good, res = export(name, out, lambda fig, lang: draw(fig, P["text"][lang], A, P, fields, per), P["text"].keys())
    lines += res + [f"CHECK {'PASS' if good else 'FAIL'} {args.id} {args.mode}"]
    open(os.path.join(out, f"check_{args.id}.txt"), "w").write("\n".join(lines) + "\n")
    print("\n".join(lines))
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
