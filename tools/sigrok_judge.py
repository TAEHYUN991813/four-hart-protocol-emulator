#!/usr/bin/env python3
# cocotb 핀 기록과 보드 ILA CSV 를 VCD 로 바꿔 sigrok 프로토콜 decoder 로 다시 해독하고 우리 시험 모델의 판정과 바이트 단위로 대조하는 제3자 판정 도구
"""Third-party judge: re-decode the chip's pins with sigrok (docs/sigrok.md).

The cocotb models and the board's ILA decoder were written by the same author as the
firmware. This tool hands the same waveforms to the protocol decoders of libsigrokdecode
(sigrok-cli), which nobody on this project wrote, and compares what they decode with what
our models judged, byte by byte.

Sources of waveforms:
  sim    test/edge_log.v records every change of the protocol pins P0..P7 and uo[2..7] with
         its clock number (make EDGE_LOG=<file>). The line level written to the VCD is the
         bench's bus expression (test/tb.v): the chip's level where it drives, else the
         test's, else 1 (pull-up). One clock is 20 ns. Cases marked fst also read the
         bench's FST dump with exact times (lines the test changes inside a clock).
  board  An ILA CSV of the ZCU104 chip pins (pin_in = the level the chip sees, 50 MHz).

Commands (sim, board and all take --work DIR; sim and all take --rerun to run the tests again):
  sigrok_judge.py vcd-edges EDGE_LOG OUT.vcd        edge log -> VCD (one bit per wire)
  sigrok_judge.py vcd-ila   ILA.csv  OUT.vcd        ILA CSV  -> VCD
  sigrok_judge.py sim  [CASE ...]                   the cases below (default: all of them)
  sigrok_judge.py board ILA_DIR [ILA_DIR ...]       decode zcu_{uart,spi,i2c}.csv
  sigrok_judge.py all  [CASE ...] --ila ILA_DIR ... cases, board captures and the controls
                                                    (broken waveforms sigrok must flag)

sigrok-cli is found through $SIGROK_CLI (default: sigrok-cli on PATH). docs/sigrok.md shows
how to unpack the Ubuntu packages without root and which variables that needs.
"""
import argparse
import csv
import os
import random
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEST = os.path.join(ROOT, "test")
SIGROK = os.environ.get("SIGROK_CLI", "sigrok-cli")
CLK_NS = 20           # chip clock period in the simulation (50 MHz)
VCD_UNIT_NS = 10      # VCD time unit: sigrok derives its sample rate from it (100 MHz)


# ------------------------------------------------------------------ waveforms to VCD
def write_vcd(path, names, samples, unit_ns=VCD_UNIT_NS, t_end=0):
    """samples: iterable of (time in units, tuple of 0/1 per name), times increasing.
    Writes only changes; one 1-bit wire per name (libsigrok 0.5 skips vectors). The dump
    lasts until t_end (units), or one unit after the last change."""
    ids = [chr(33 + i) for i in range(len(names))]
    with open(path, "w") as f:
        f.write(f"$timescale {unit_ns} ns $end\n$scope module chip $end\n")
        for i, n in zip(ids, names):
            f.write(f"$var wire 1 {i} {n} $end\n")
        f.write("$upscope $end\n$enddefinitions $end\n")
        last = None
        last_t = 0
        for t, vals in samples:
            if vals != last:
                f.write(f"#{t}\n")
                for k, v in enumerate(vals):
                    if last is None or v != last[k]:
                        f.write(f"{v}{ids[k]}\n")
                last = vals
            last_t = t
        f.write(f"#{max(t_end, last_t + 1)}\n")


EDGE_NAMES = [f"p{i}" for i in range(8)] + [f"uo{i}" for i in range(2, 8)]


def edge_records(path):
    """(clock, rst_n, run, soft_rst, uo[7:2], oe, out, ext_oe, ext_out) per log line."""
    recs = []
    for line in open(path):
        p = line.split()
        if len(p) != 9:
            continue
        try:
            recs.append((int(p[0]), *[int(x, 16) for x in p[1:]]))
        except ValueError:  # x before the reset
            continue
    return recs


def bus_level(oe, out, ext_oe, ext_out):
    """test/tb.v: wire bus = (uio_out & uio_oe) | (ext_out & ext_oe & ~uio_oe) | (~uio_oe & ~ext_oe)."""
    return ((out & oe) | (ext_out & ext_oe & ~oe) | (~oe & ~ext_oe)) & 0xFF


def edges_to_samples(recs, t_from=None, t_to=None):
    """Line levels from t_from (the level then is that of the last record before it)."""
    held = None
    for clock, _rst, _run, _soft, uo, oe, out, eoe, eout in recs:
        if t_to is not None and clock > t_to:
            break
        bus = bus_level(oe, out, eoe, eout)
        vals = tuple((bus >> i) & 1 for i in range(8)) + tuple((uo >> i) & 1 for i in range(6))
        if t_from is not None and clock < t_from:
            held = vals
            continue
        if held is not None:
            if clock > t_from:
                yield t_from * CLK_NS // VCD_UNIT_NS, held
            held = None
        yield clock * CLK_NS // VCD_UNIT_NS, vals


def vcd_from_edges(log, out_vcd, t_from=None, t_to=None, pad=0):
    """The edge log holds changes only, so the end of the dump is t_to (clocks), or the end
    of the simulation from the results.xml next to the log; pad (clocks) holds the last
    levels that much longer, for a decoder that closes a frame only after idle time."""
    if t_to is None:
        t_to = sim_end_clock(os.path.join(os.path.dirname(log), "results.xml"))
    write_vcd(out_vcd, EDGE_NAMES, edges_to_samples(edge_records(log), t_from, t_to),
              t_end=((t_to or 0) + pad) * CLK_NS // VCD_UNIT_NS)


def sim_end_clock(results):
    """Simulated time of the tests that ran, in clocks (0 if unknown)."""
    try:
        tcs = ET.parse(results).getroot().iter("testcase")
    except (OSError, ET.ParseError):
        return 0
    ns = sum(float(c.get("sim_time_ns", 0)) for c in tcs if c.find("skipped") is None)
    return int(ns // CLK_NS)


def vcd_from_fst(fst, out_vcd, unit_ns=1):
    """Exact-time source for lines that the test changes less than a clock after a chip edge
    (the edge log rounds those to the clock): the bench's own FST dump (test/tb.v), read
    through GTKWave's fst2vcd, keeping only tb.p0..tb.p7, written with 1 ns steps."""
    proc = subprocess.Popen(["fst2vcd", "-f", fst], stdout=subprocess.PIPE, text=True, bufsize=1 << 20)
    ids, scope, scale, cur, out, t = {}, [], 1.0, None, [], 0
    for line in proc.stdout:
        if line.startswith("$timescale"):
            while "$end" not in line:
                line += next(proc.stdout)
            m = re.search(r"(\d+)\s*(s|ms|us|ns|ps|fs)", line)
            scale = int(m.group(1)) * {"s": 1e9, "ms": 1e6, "us": 1e3, "ns": 1, "ps": 1e-3, "fs": 1e-6}[m.group(2)]
        elif line.startswith("$scope"):
            scope.append(line.split()[2])
        elif line.startswith("$upscope"):
            scope.pop()
        elif line.startswith("$var"):
            f = line.split()
            if scope == ["tb"] and f[4] in [f"p{i}" for i in range(8)] and f[2] == "1":
                ids[f[3]] = int(f[4][1:])
        elif line.startswith("$enddefinitions"):
            cur = [1] * 8
        elif cur is None:
            continue
        elif line[0] == "#":
            t = round(int(line[1:]) * scale / unit_ns)
        elif line[0] in "01xzXZ" and line[1:].strip() in ids:
            k = ids[line[1:].strip()]
            v = 1 if line[0] in "1zZ" else 0
            if cur[k] != v or not out:
                cur[k] = v
                if out and out[-1][0] == t:
                    out[-1] = (t, tuple(cur))
                else:
                    out.append((t, tuple(cur)))
    proc.wait()
    write_vcd(out_vcd, [f"p{i}" for i in range(8)], out, unit_ns=unit_ns, t_end=round(t))
    return len(out)


def ila_rows(path):
    rows = list(csv.reader(open(path)))
    head = [h.strip() for h in rows[0]]
    col = next(i for i, h in enumerate(head) if h.startswith("pin_in"))
    return [int(r[col], 16) for r in rows[2:]]


def vcd_from_ila(path, out_vcd, clk_ns=20):
    """One ILA sample per chip clock (50 MHz on the ZCU104)."""
    pins = ila_rows(path)
    step = clk_ns // VCD_UNIT_NS
    write_vcd(out_vcd, [f"p{i}" for i in range(8)],
              ((k * step, tuple((v >> i) & 1 for i in range(8))) for k, v in enumerate(pins)))
    return len(pins)


# ------------------------------------------------------------------ sigrok
def sigrok_version():
    out = subprocess.run([SIGROK, "--version"], capture_output=True, text=True).stdout
    lib = re.search(r"libsigrokdecode (\S+)", out)
    return f"sigrok-cli {out.split()[1]}, libsigrokdecode {lib.group(1) if lib else '?'}"


def decode(vcd, pd, ann, extra_in=""):
    """Run sigrok-cli with the decoder stack `pd` (sigrok -P syntax) and return the list of
    (start sample, end sample, decoder, text) for the annotation classes in `ann`
    (sigrok -A syntax)."""
    cmd = [SIGROK, "-i", vcd, "-I", "vcd" + extra_in, "-P", pd, "-A", ann,
           "--protocol-decoder-samplenum"]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"sigrok-cli failed: {' '.join(cmd)}\n{r.stderr}")
    out = []
    for line in r.stdout.splitlines():
        m = re.match(r"(\d+)-(\d+) (\S+): (.*)", line)
        if m:
            out.append((int(m.group(1)), int(m.group(2)), m.group(3), m.group(4)))
    return out


def hexbytes(anns, pat=r"^([0-9A-Fa-f]{2})$"):
    """Bytes from annotations whose text is two hex digits (the 'hex' format)."""
    out = []
    for _s, _e, _d, txt in anns:
        m = re.match(pat, txt.strip())
        if m:
            out.append(int(m.group(1), 16))
    return out


def ann_bytes(vcd, pd, dec, cls, extra_in=""):
    """Bytes of one annotation class (hex format), in time order."""
    return hexbytes(sorted(decode(vcd, pd, f"{dec}={cls}", extra_in)))


def i2c_tokens(vcd, scl, sda, extra_in=""):
    """sigrok's I2C decode as tokens: S, Sr, P, and '<byte><a|n>' for every address or data
    byte with its acknowledge (address byte = 7-bit address << 1 | R/W)."""
    anns = sorted(decode(vcd, f"i2c:scl={scl}:sda={sda}", "i2c=start:repeat-start:stop:ack:nack:"
                         "address-read:address-write:data-read:data-write:warnings", extra_in))
    toks, pend = [], None
    for _s, _e, _d, txt in anns:
        if txt in ("Start", "Start repeat"):
            toks.append("S" if txt == "Start" else "Sr")
        elif txt == "Stop":
            toks.append("P")
        elif txt in ("ACK", "NACK") and pend is not None:
            toks.append(f"{pend:02x}{'a' if txt == 'ACK' else 'n'}")
            pend = None
        else:
            m = re.match(r"Address (read|write): ([0-9A-Fa-f]+)", txt)
            if m:
                pend = (int(m.group(2), 16) << 1) | (m.group(1) == "read")
                continue
            m = re.match(r"Data (read|write): ([0-9A-Fa-f]+)", txt)
            if m:
                pend = int(m.group(2), 16)
            elif not re.match(r"^[01]$|^(Read|Write)$", txt):
                toks.append(f"?{txt}")
    return toks


# ------------------------------------------------------------------ board ILA
BOARD_UART = []  # UART VCDs written by board(), for the controls
def house_decode(ila_dir):
    """The same-author ILA decoder fpga/board/decode_ila.py, for comparison."""
    r = subprocess.run([sys.executable, os.path.join(ROOT, "fpga", "board", "decode_ila.py"), ila_dir],
                       capture_output=True, text=True)
    out = {}
    for line in r.stdout.splitlines():
        if line.startswith("UART chip TX"):
            out["uart_chip"] = [int(x, 16) for x in re.findall(r"'(0x[0-9a-f]+)'", line)]
        elif line.startswith("UART peer TX"):
            out["uart_peer"] = [int(x, 16) for x in re.findall(r"'(0x[0-9a-f]+)'", line)]
        elif line.startswith("SPI MOSI"):
            a, b = line.split("MISO")
            out["spi_mosi"] = [int(x, 16) for x in re.findall(r"'(0x[0-9a-f]+)'", a)]
            out["spi_miso"] = [int(x, 16) for x in re.findall(r"'(0x[0-9a-f]+)'", b)]
        elif line.startswith("I2C chip side"):
            out["i2c"] = re.findall(r"'([^']+)'", line)
    return out


def board(ila_dirs, work):
    """Self test sections 2 to 4 (fpga/gen_script.py): UART 500 kbaud 8N1 on P0 (chip TX)
    and P1 (peer answers byte + 1); SPI mode 0 on P2 SCK, P3 MOSI, P4 MISO, P5 CS_N
    (MOSI 12 FE 70, peer answers A5 ED 01); I2C about 100 kHz on P6 SCL, P7 SDA (write
    5A C3 to 0x42)."""
    rows, ok = [], True
    for d in ila_dirs:
        tag = os.path.basename(os.path.normpath(d))
        if tag == "ila":  # evidence/<run>/ila
            tag = os.path.basename(os.path.dirname(os.path.normpath(d)))
        h = house_decode(d)
        v = {k: os.path.join(work, f"{tag}_{k}.vcd") for k in ("uart", "spi", "i2c")}
        for k in v:
            vcd_from_ila(os.path.join(d, f"zcu_{k}.csv"), v[k])
        BOARD_UART.append(v["uart"])
        uart = "uart:tx=p0:rx=p1:baudrate=500000"
        s = {
            "uart_chip": ann_bytes(v["uart"], uart, "uart", "tx-data"),
            "uart_peer": ann_bytes(v["uart"], uart, "uart", "rx-data"),
            "spi_mosi": ann_bytes(v["spi"], "spi:clk=p2:mosi=p3:miso=p4:cs=p5", "spi", "mosi-data"),
            "spi_miso": ann_bytes(v["spi"], "spi:clk=p2:mosi=p3:miso=p4:cs=p5", "spi", "miso-data"),
            "i2c": i2c_tokens(v["i2c"], "p6", "p7"),
        }
        warn = decode(v["uart"], uart, "uart=rx-warnings:tx-warnings") + \
            decode(v["i2c"], "i2c:scl=p6:sda=p7", "i2c=warnings")
        # Expected from the frame definitions of fpga/gen_script.py, not from either decoder.
        exp_ok = {
            "uart_chip": all(c in (0x41, 0x7E, 0x00) for c in s["uart_chip"]) and s["uart_chip"],
            "uart_peer": s["uart_peer"] == [(c + 1) & 0xFF for c in s["uart_chip"]],
            "spi_mosi": s["spi_mosi"] == [0x12, 0xFE, 0x70],
            "spi_miso": s["spi_miso"] == [0xA5, 0xED, 0x01],
            "i2c": s["i2c"] == ["S", "84a", "5aa", "c3a", "P"],
        }
        for k in s:
            same = s[k] == h.get(k)
            good = bool(exp_ok[k]) and same and not warn
            ok &= good
            fmt = (lambda x: " ".join(f"{b:02X}" for b in x)) if k != "i2c" else (lambda x: " ".join(x))
            rows.append((tag, k, fmt(s[k]), fmt(h.get(k, [])), "yes" if same else "NO",
                         "yes" if exp_ok[k] else "NO", "PASS" if good else "FAIL"))
    print(f"{'ILA':24} {'item':10} {'sigrok':22} {'house decoder':22} same  expected  verdict")
    for r in rows:
        print(f"{r[0]:24} {r[1]:10} {r[2]:22} {r[3]:22} {r[4]:5} {r[5]:9} {r[6]}")
    return ok


# ------------------------------------------------------------------ broken waveforms
def read_vcd(path):
    """(names, [(time, vals)]) of a VCD written by write_vcd()."""
    names, ids, out, cur, t = [], {}, [], None, None
    for line in open(path):
        line = line.strip()
        m = re.match(r"\$var wire 1 (\S+) (\S+) \$end", line)
        if m:
            ids[m.group(1)] = len(names)
            names.append(m.group(2))
        elif line.startswith("#"):
            if t is not None and cur is not None:
                out.append((t, tuple(cur)))
            t = int(line[1:])
            if cur is None:
                cur = [1] * len(names)
        elif line[:1] in "01" and line[1:] in ids:
            cur[ids[line[1:]]] = int(line[0])
    return names, out


def force(samples, ch, a, b, level):
    """The same waveform with channel `ch` held at `level` from time a to time b."""
    out, true = [], None
    for t, vals in samples:
        if true is not None and t > a and (not out or out[-1][0] < a):
            out.append((a, true[:ch] + (level,) + true[ch + 1:]))
        if true is not None and t > b and out[-1][0] < b:
            out.append((b, true))
        true = vals
        v = vals[:ch] + (level,) + vals[ch + 1:] if a <= t < b else vals
        out.append((t, v))
    return out


def flip(samples, ch, a, b):
    """The same waveform with channel `ch` inverted from time a to time b."""
    out, last = [], None
    pts = sorted({t for t, _ in samples} | {a, b})
    it = iter(samples)
    nxt = next(it, None)
    for t in pts:
        while nxt is not None and nxt[0] <= t:
            last = nxt[1]
            nxt = next(it, None)
        if last is None:
            continue
        v = last[:ch] + (1 - last[ch],) + last[ch + 1:] if a <= t < b else last
        out.append((t, v))
    return out


# ------------------------------------------------------------------ simulation cases
def run_sim(case, work, rerun):
    """Run one cocotb test with the edge log (test/edge_log.v). Returns (edge log, sim log,
    tests passed, tests run)."""
    d = os.path.join(work, case["name"])
    os.makedirs(d, exist_ok=True)
    edges, slog, res = (os.path.join(d, x) for x in ("edges.log", "sim.log", "results.xml"))
    if rerun or not os.path.exists(res):
        env = dict(os.environ, **case.get("env", {}))
        cmd = ["make", "-B", f"COCOTB_TEST_MODULES={case['module']}", f"EDGE_LOG={edges}",
               "FST=-fst" if case.get("fst") else "FST=-none"]
        if case.get("test"):
            sel = "COCOTB_TESTCASE" if case.get("testcase") else "COCOTB_TEST_FILTER"
            cmd.append(f"{sel}={case['test']}")
        with open(slog, "w") as f:
            subprocess.run(cmd, cwd=TEST, env=env, stdout=f, stderr=subprocess.STDOUT)
        shutil.move(os.path.join(TEST, "results.xml"), res)
        if case.get("fst"):
            shutil.move(os.path.join(TEST, "tb.fst"), os.path.join(d, "tb.fst"))
    cases = ET.parse(res).getroot().iter("testcase")
    n = p = 0
    for c in cases:
        if c.find("skipped") is not None:
            continue
        n += 1
        p += c.find("failure") is None and c.find("error") is None
    return edges, slog, p, n


def model_lines(slog, pattern):
    """Lines the cocotb test printed, matched by `pattern` (the model's own view)."""
    return [m for m in (re.search(pattern, l) for l in open(slog, errors="replace")) if m]


def fmt(x):
    if isinstance(x, (list, tuple)):
        return " ".join(fmt(v) for v in x)
    return f"{x:02X}" if isinstance(x, int) else str(x)


def soft_resets(edges):
    """Clocks of the soft resets in an edge log (each protocol run of a test starts with one)."""
    out, prev = [], 0
    for r in edge_records(edges):
        if r[3] == 1 and prev == 0:
            out.append(r[0])
        prev = r[3]
    return out


def segment_vcd(edges, path, t_from=None, t_to=None, pad=0):
    vcd_from_edges(edges, path, t_from, t_to, pad)
    return path


CASES = {}


def case(name, module, test, protocol, model, testcase=False, fst=False):
    """Register a judge: f(edges, sim_log, work_dir) -> rows (item, sigrok, model, ok).
    testcase: select the test by exact name (COCOTB_TESTCASE) where it is a prefix of
    another test's name. fst: also keep the bench's FST dump (exact times) as tb.fst."""
    def reg(f):
        CASES[name] = dict(name=name, module=module, test=test, testcase=testcase, fst=fst,
                           protocol=protocol, model=model, judge=f)
        return f
    return reg


def parse_dict(slog, prefix):
    import ast
    out = []
    for line in open(slog, errors="replace"):
        i = line.find(prefix)
        if i >= 0:
            j = line.find("{", i)
            out.append((line[i:j].strip(), ast.literal_eval(line[j:].strip())))
    return out


@case("uart", "test_uart", "test_uart_formats", "uart (9 formats: 8N1 500k ... 5N2 83.3k)",
      "test_uart.py LineMonitor decode of P0; chip's own report of P1")
def judge_uart(edges, slog, work):
    rows = []
    sr = soft_resets(edges)
    lines = parse_dict(slog, "UART format")
    assert len(lines) == len(sr) == 9, (len(lines), len(sr))
    for k, (head, d) in enumerate(lines):
        m = re.match(r"UART format (\d)([NEO])(\d) bit (\d+)", head)
        nb, par, bit = int(m.group(1)), {"N": "none", "E": "even", "O": "odd"}[m.group(2)], int(m.group(4))
        vcd = segment_vcd(edges, os.path.join(work, f"uart_{k}.vcd"), sr[k], sr[k + 1] if k + 1 < len(sr) else None)
        pd = f"uart:tx=p0:rx=p1:baudrate={round(25e6 / bit)}:data_bits={nb}:parity={par}"
        tx = ann_bytes(vcd, pd, "uart", "tx-data")
        rx = ann_bytes(vcd, pd, "uart", "rx-data")
        warn = decode(vcd, pd, "uart=tx-warnings:rx-warnings:tx-parity-err:rx-parity-err")
        # The chip's report stream: c, or FF FF for c = FF (docs/uart.md); no errors here.
        rep, i = [], 0
        while i < len(d["rx"]):
            rep.append(d["rx"][i + 1] if d["rx"][i] == 0xFF else d["rx"][i])
            i += 2 if d["rx"][i] == 0xFF else 1
        tag = f"{nb}{m.group(2)}{m.group(3)} {round(25e6 / bit)} Bd"
        rows.append((f"{tag} P0 chip TX", tx, d["tx"], tx == d["tx"] and not warn))
        rows.append((f"{tag} P1 chip RX", rx, rep, rx == rep and not warn))
    return rows


@case("spi", "test", "test_spi_master", "spi mode 0, MSB first, P0 SCK P1 MOSI P2 MISO P3 CS",
      "test.py test_spi_master slave model (asserted bytes)")
def judge_spi(edges, slog, work):
    vcd = segment_vcd(edges, os.path.join(work, "spi.vcd"))
    pd = "spi:clk=p0:mosi=p1:miso=p2:cs=p3"
    mosi = ann_bytes(vcd, pd, "spi", "mosi-data")
    miso = ann_bytes(vcd, pd, "spi", "miso-data")
    return [("MOSI (chip)", mosi, [0x12, 0xFE, 0x70], mosi == [0x12, 0xFE, 0x70]),
            ("MISO (model)", miso, [0xC3, 0x5A, 0x81], miso == [0xC3, 0x5A, 0x81])]


def test_module(name):
    """Import a cocotb test module for its constants and generators (no simulator needed)."""
    if TEST not in sys.path:
        sys.path.insert(0, TEST)
        sys.path.insert(0, os.path.join(ROOT, "tools"))
    import importlib
    return importlib.import_module(name)


def anns_sorted(vcd, pd, ann, extra_in=""):
    return sorted(decode(vcd, pd, ann, extra_in), key=lambda a: (a[0], a[1]))


@case("i2c", "test_i2c", "test_i2c_master_default_100k", "i2c 100 kHz, P0 SCL P1 SDA",
      "test_i2c.py bus monitor tokens (asserted at test_i2c.py:561)")
def judge_i2c(edges, slog, work):
    vcd = segment_vcd(edges, os.path.join(work, "i2c.vcd"))
    got = [t.upper() for t in i2c_tokens(vcd, "p0", "p1")]
    want = "S 54A 03A C1A C2A P S 55A 15A 16N P S 54A 02A Sr 55A 12A C1A C2N P".upper().split()
    return [("chip master + target model", got, want, got == want)]


def can_frames(vcd, rx, rate, sp=75):
    """Frames from sigrok's CAN decoder: (id, dlc, data, crc, ack) and the warnings."""
    anns = anns_sorted(vcd, f"can:can_rx={rx}:nominal_bitrate={rate}:sample_point={sp}", "can")
    frames, warn, f = [], [], None
    for _s, _e, _d, txt in anns:
        if txt == "Start of frame":
            f = {"data": []}
            frames.append(f)
        elif f is None:
            continue
        elif m := re.match(r"Identifier: \d+ \(0x([0-9a-f]+)\)", txt):
            f["id"] = int(m.group(1), 16)
        elif m := re.match(r"Data length code: (\d+)", txt):
            f["dlc"] = int(m.group(1))
        elif m := re.match(r"Data byte \d+: 0x([0-9a-f]+)", txt):
            f["data"].append(int(m.group(1), 16))
        elif m := re.match(r"CRC-15 sequence: 0x([0-9a-f]+)", txt):
            f["crc"] = int(m.group(1), 16)
        elif m := re.match(r"ACK slot: (\w+)", txt):
            f["ack"] = m.group(1)
        elif re.search(r"invalid|error|Warning", txt, re.I):
            warn.append(txt)
    return [(f.get("id"), f.get("dlc"), f["data"], f.get("crc"), f.get("ack")) for f in frames], warn


@case("can", "test_can", "test_can_tx", "can 125 kbit/s, bus line P1 (chip TXD on P0 through the bus model)",
      "test_can.py model node decode, printed per frame")
def judge_can(edges, slog, work):
    vcd = segment_vcd(edges, os.path.join(work, "can.vcd"))
    got, warn = can_frames(vcd, "p1", 125000)
    rows = []
    model = []
    for m in model_lines(slog, r"CAN TX (.+?): model got id 0x([0-9a-f]+) dlc (\d+) ([0-9a-f]*) crc 0x([0-9a-f]+) ok=(\w+) .*trailer 0x([0-9a-f]+)"):
        data = list(bytes.fromhex(m.group(4)))
        ack = "ACK" if int(m.group(7), 16) & 1 == 0 else "NACK"
        model.append((m.group(1), (int(m.group(2), 16), int(m.group(3)), data, int(m.group(5), 16), ack)))
    for k, (name, want) in enumerate(model):
        g = got[k] if k < len(got) else None
        show = lambda f: "-" if f is None else f"id {f[0]:03X} dlc {f[1]} [{fmt(f[2])}] crc {f[3]:04X} {f[4]}"
        rows.append((f"frame {name}", show(g), show(want), g == want and not warn))
    if len(got) != len(model):
        rows.append(("frame count", str(len(got)), str(len(model)), False))
    return rows


USB_PID = {"OUT": 0xE1, "IN": 0x69, "SOF": 0xA5, "SETUP": 0x2D, "DATA0": 0xC3, "DATA1": 0x4B,
           "ACK": 0xD2, "NAK": 0x5A, "STALL": 0x1E}


def usb_packets(vcd, dp, dm, speed="low-speed"):
    """Packets from sigrok's usb_packet decoder as wire bytes (PID, fields, CRC low byte
    first), and the error annotations."""
    anns = anns_sorted(vcd, f"usb_signalling:dp={dp}:dm={dm}:signalling={speed},usb_packet:signalling={speed}",
                       "usb_packet=sync-ok:sync-err:pid:addr:ep:crc5-ok:crc5-err:data:crc16-ok:crc16-err")
    pk, cur, err = [], None, []
    for _s, _e, _d, txt in anns:
        if txt.startswith("SYNC"):
            cur = {"b": [], "addr": None}
            pk.append(cur)
            if "ERR" in txt.upper():
                err.append(txt)
        elif cur is None:
            continue
        elif m := re.match(r"PID: (\w+)", txt):
            cur["b"].append(USB_PID.get(m.group(1), -1))
        elif m := re.match(r"Address: (\d+)", txt):
            cur["addr"] = int(m.group(1))
        elif m := re.match(r"Endpoint: (\d+)", txt):
            cur["ep"] = int(m.group(1))
        elif m := re.match(r"CRC5: 0x([0-9A-F]+)", txt):
            ep, c5 = cur["ep"], int(m.group(1), 16)
            cur["b"] += [cur["addr"] | (ep & 1) << 7, (ep >> 1) | c5 << 3]
        elif m := re.match(r"Databyte: ([0-9A-F]+)", txt):
            cur["b"].append(int(m.group(1), 16))
        elif m := re.match(r"CRC16: 0x([0-9A-F]+)", txt):
            c = int(m.group(1), 16)
            cur["b"] += [c & 0xFF, c >> 8]
        if re.search(r"error|ERROR", txt):
            err.append(txt)
    return [p["b"] for p in pk], err


@case("usb", "test_usb", "test_usb_tx", "usb low speed 1.5 Mb/s, P0 D+ P1 D-",
      "test_usb.py line model decode (asserted equal to the packets of the USB CRC note)", testcase=True)
def judge_usb(edges, slog, work):
    u = test_module("test_usb")
    want = [("SETUP 15/e", u.PUB_SETUP), ("ACK", [0xD2]), ("DATA1 23..89", u.PUB_DATA1),
            ("DATA0 8xFF", u.data_packet(u.PID_DATA0, [0xFF] * 8)),
            ("DATA0 7E..", u.data_packet(u.PID_DATA0, [0x7E, 0xFC, 0x3F, 0xFF, 0x00, 0x80, 0x01, 0xFE]))]
    vcd = segment_vcd(edges, os.path.join(work, "usb.vcd"))
    got, err = usb_packets(vcd, "p0", "p1")
    rows = [(f"packet {n}", got[k] if k < len(got) else [], list(p),
             k < len(got) and got[k] == list(p) and not err) for k, (n, p) in enumerate(want)]
    if len(got) != len(want):
        rows.append(("packet count", str(len(got)), str(len(want)), False))
    return rows


def ps2_pad(samples, clk=0, gap=1000, width=200):
    """libsigrokdecode 0.5.3's ps2 decoder emits a frame only at the twelfth falling CLK
    edge and drops that edge, so in back-to-back frames it eats the next start bit. This
    adds one short CLK pulse (width units, gap units after the rising edge that ends each
    frame of 11 falling edges), inside the idle time, where DATA is high."""
    wins, n, last = [], 0, None
    for t, v in samples:
        if last is not None and last[clk] == 1 and v[clk] == 0:
            n += 1
        if last is not None and last[clk] == 0 and v[clk] == 1 and n == 11:
            wins.append((t + gap, t + gap + width))
            n = 0
        last = v
    out = samples
    for a, b in wins:
        out = flip(out, clk, a, b)
    return out, len(wins)


def ps2_words(vcd):
    anns = anns_sorted(vcd, "ps2:clk=p0:data=p1", "ps2=word:parity-err")
    got = [int(m.group(1), 16) for m in (re.match(r"Data: ([0-9a-f]{2})$", a[3]) for a in anns) if m]
    return got, [a for a in anns if a[3].startswith("Parity error")]


@case("ps2", "test_ps2", "test_ps2_device_keys", "ps2 device to host, 12.5 kHz, P0 CLK P1 DATA",
      "test_ps2.py host model decode, printed")
def judge_ps2(edges, slog, work):
    vcd = segment_vcd(edges, os.path.join(work, "ps2.vcd"))
    m = model_lines(slog, r"PS2 device keys ((?:[0-9a-f]{2} ?)+);")
    want = [int(x, 16) for x in m[0].group(1).split()] if m else []
    raw, _ = ps2_words(vcd)
    names, smp = read_vcd(vcd)
    padded, n = ps2_pad(smp)
    pvcd = os.path.join(work, "ps2_padded.vcd")
    write_vcd(pvcd, names, padded)
    got, perr = ps2_words(pvcd)
    return [("keyboard to host, as recorded (decoder limit)", raw, want, None),
            (f"keyboard to host, one CLK pulse after each of {n} frames", got, want,
             got == want and bool(want) and not perr)]


@case("modbus", "test_modbus", "test_modbus_19200", "uart 19200 8E1 + modbus RTU, P1 requests (model) P0 responses (chip)",
      "test_modbus.py master model: requests built by adu(), responses printed")
def judge_modbus(edges, slog, work):
    mb = test_module("test_modbus")
    vcd = segment_vcd(edges, os.path.join(work, "modbus.vcd"))
    pd = "uart:tx=p0:rx=p1:baudrate=19200:parity=even"
    resp = ann_bytes(vcd, pd, "uart", "tx-data")
    req = ann_bytes(vcd, pd, "uart", "rx-data")
    uwarn = decode(vcd, pd, "uart=tx-warnings:rx-warnings:tx-parity-err:rx-parity-err")
    regs = [0x1000 + 0x0101 * k for k in range(mb.NREG)]
    want_req = mb.adu([0x11, 3, 0, 4, 0, 2]) + mb.adu([0x11, 6, 0, 7, 0x55, 0xAA]) + mb.adu([0x11, 6, 0, 8, 0x55, 0xAA])
    want_resp = []
    for m in model_lines(slog, r"MODBUS 19200 .*?: response ((?:[0-9a-f]{2} ?)+),"):
        want_resp += [int(x, 16) for x in m.group(1).split()]
    model_resp = mb.adu([0x11, 3, 4] + [x for v in regs[4:6] for x in (v >> 8, v & 0xFF)]) + \
        mb.adu([0x11, 6, 0, 7, 0x55, 0xAA])
    # The modbus decoder on top: frames and their CRC verdicts (it has no t1.5 rule).
    mods = anns_sorted(vcd, pd + ",modbus:scchannel=TX:cschannel=RX", "modbus")
    crc = [a[3] for a in mods if "CRC" in a[3]]
    return [("P1 requests (model)", req, want_req, req == want_req and not uwarn),
            ("P0 responses (chip)", resp, want_resp, resp == want_resp == model_resp and not uwarn),
            ("modbus decoder CRC verdicts", crc, "all correct", None)]


@case("ws2812", "test_ws2812", "test_ws2812_frames", "rgb_led_ws281x, P0 DIN, 800 kbit/s",
      "test_ws2812.py frame data (asserted equal to the LED chain model)")
def judge_ws2812(edges, slog, work):
    vcd = segment_vcd(edges, os.path.join(work, "ws2812.vcd"))
    anns = anns_sorted(vcd, "rgb_led_ws281x:din=p0", "rgb_led_ws281x")
    got = []
    for _s, _e, _d, txt in anns:
        m = re.match(r"#([0-9a-f]{6})$", txt)
        if m:
            rgb = int(m.group(1), 16)
            got += [(rgb >> 8) & 0xFF, rgb >> 16, rgb & 0xFF]   # wire order G, R, B
    rng = random.Random(2812)
    want = []
    for colours in ([(0x00, 0xFF, 0x00), (0xFF, 0x00, 0x00), (0x00, 0x00, 0xFF), (0xFF, 0xFF, 0xFF)],
                    [(0, 0, 0)] * 4, [tuple(rng.randrange(256) for _ in range(3)) for _ in range(4)]):
        want += [c for led in colours for c in led]
    # libsigrokdecode 0.5.3 takes a bit as 1 when its high time is more than half the bit
    # ("ideal T0H 33 %, T1H 66 %"), but only for the last bit of a frame does it use a
    # high time of at least 625 ns. ws2812.pe sends a 1 as 640 ns high, 640 ns low, inside
    # the WS2812B-V5 windows (T1H, T1L 580 ns to 1 us) and exactly at 50 %, so the decoder
    # reads every 1 except the last bit of a frame as 0: a decoder heuristic, not a check.
    return [("3 frames x 4 LEDs, wire bytes (decoder's 50 % rule)", got, want, None)]


@case("dmx", "test_dmx", "test_dmx_controller_timing", "dmx512 break/MAB + uart 250 kbit/s 8N2 slots, P0 controller TX",
      "test_dmx.py receiver model: break 176 us, MAB 16 us, start code and slots asserted")
def judge_dmx(edges, slog, work):
    """libsigrokdecode 0.5.3's dmx512 decoder takes the first run of either level longer
    than 88 us as the break, looks for a break again only after slot 512, and reads each
    bit at the end of its 4 us (the bit boundary), not in its middle. With clock-exact
    edges and no time between slots that gives wrong slot values, so it is used only for
    the break and the mark after break, each packet in its own window (from 10 us before
    its break to the next break); the slots, which are UART frames (250 kbit/s, 8N2), are
    read with the uart decoder from the mark after break on."""
    recs = edge_records(edges)
    lv = [(r[0], bus_level(r[5], r[6], r[7], r[8]) & 1) for r in recs]
    brk = [(c, c2) for (c, v), (c2, _) in zip(lv, lv[1:]) if v == 0 and (c2 - c) * CLK_NS > 88000]
    pk, times, err = [], [], []
    for k, (c, c2) in enumerate(brk):
        end = brk[k + 1][0] - 1 if k + 1 < len(brk) else None
        vcd = segment_vcd(edges, os.path.join(work, f"dmx_{k}.vcd"), c - 500, end)
        anns = anns_sorted(vcd, "dmx512:dmx=p0", "dmx512=break:mab")
        if len(anns) < 2 or anns[0][3] != "Break" or anns[1][3] != "MAB":
            err.append(f"packet {k}: no break/MAB")
            continue
        times.append(((anns[0][1] - anns[0][0]) // 100, (anns[1][1] - anns[1][0]) // 100))
        uvcd = segment_vcd(edges, os.path.join(work, f"dmx_{k}_slots.vcd"), c2, end)
        pd = "uart:tx=p0:baudrate=250000"
        vals = ann_bytes(uvcd, pd, "uart", "tx-data")
        if end is None and len(vals) < 9:
            continue  # the simulation ended inside this packet
        pk.append(vals[:9])
        err += [a[3] for a in decode(uvcd, pd, "uart=tx-warnings") if a[0] < 400 * 11 * 9 + 2000]
    rng = random.Random(1)
    uni = [0] + [rng.randrange(256) for _ in range(224)]
    want = uni[:9]
    return [(f"{len(pk)} packets: start code + 8 slots (uart)", pk, [want] * len(pk),
             bool(pk) and all(p == want for p in pk) and not err),
            ("break / MAB in us (dmx512)", [f"{a}/{b}" for a, b in times], ["176/16"] * len(times),
             bool(times) and all(x == (176, 16) for x in times))]


@case("midi", "test_midi", "test_midi_tx", "uart 31250 8N1 + midi, P0 chip TX",
      "test_midi.py line model bytes (asserted equal to the song stream)")
def judge_midi(edges, slog, work):
    md = test_module("test_midi")
    rng = random.Random(4)
    msgs = md.song(rng)
    want = md.with_realtime(md.encode(msgs), rng, 6)
    vcd = segment_vcd(edges, os.path.join(work, "midi.vcd"))
    pd = "uart:tx=p0:baudrate=31250"
    got = ann_bytes(vcd, pd, "uart", "tx-data")
    warn = decode(vcd, pd, "uart=tx-warnings")
    mid = [a[3] for a in anns_sorted(vcd, pd + ",midi", "midi")]
    rt = sum(1 for x in mid if x.startswith("System Realtime"))
    n = [len(mid) - rt, rt]
    return [("P0 bytes", got, want, got == want and not warn),
            ("midi decoder: messages, real-time bytes", n, [len(msgs), 6], n == [len(msgs), 6])]


@case("rc5", "test_ir", "test_rc5_tx", "ir_rc5 extended on P1 (ENV, active low), 36 kHz carrier on P0",
      "test_ir.py rc5_bits() frames (asserted on the envelope)", testcase=True)
def judge_rc5(edges, slog, work):
    """libsigrokdecode 0.5.3's ir_rc5 decoder ends a frame at the middle of its 14th bit and
    takes the next edge as the start of a new frame. When the last bit is a 1, that edge is
    the end of the frame's own last burst; the test's second frame starts 1 ms later, so
    the decoder loses it. Each frame is therefore decoded in its own window, from 0.4 ms
    before its first edge (the middle of bit 1) to 24.3 ms after it (its last edge is at
    most 13.5 bits, 24.0 ms, later; the next frame starts 25.0 ms after it here)."""
    lv = [(r[0], (bus_level(r[5], r[6], r[7], r[8]) >> 1) & 1) for r in edge_records(edges)]
    falls = [c for (c, v), (c2, v2) in zip(lv, lv[1:]) if v == 1 and v2 == 0 for c in [c2]]
    starts, ms = [], 1e6 / CLK_NS
    for c in falls:
        if not starts or c > starts[-1] + 24.3 * ms:
            starts.append(c)
    got = []
    for k, c in enumerate(starts):
        vcd = segment_vcd(edges, os.path.join(work, f"rc5_{k}.vcd"), c - int(0.4 * ms), c + int(24.3 * ms))
        anns = anns_sorted(vcd, "ir_rc5:ir=p1:polarity=active-low:protocol=extended", "ir_rc5")
        cur = {}
        for _s, _e, _d, txt in anns:
            if m := re.match(r"Togglebit: (\d)", txt):
                cur = {"t": int(m.group(1))}
            elif m := re.match(r"Address: (\d+)", txt):
                cur["a"] = int(m.group(1))
            elif m := re.match(r"Command: (\d+)", txt):
                got.append((cur.get("t"), cur.get("a"), int(m.group(1))))
    whole = []
    for _s, _e, _d, txt in anns_sorted(segment_vcd(edges, os.path.join(work, "rc5.vcd")),
                                        "ir_rc5:ir=p1:polarity=active-low:protocol=extended", "ir_rc5"):
        if m := re.match(r"Command: (\d+)", txt):
            whole.append(int(m.group(1)))
    want = [(1, 5, 0x35), (0, 17, 100), (0, 17, 100)]
    show = lambda fr: [f"t{t} a{a} c{c}" for t, a, c in fr]
    return [("frames (toggle, address, command), one window each", show(got), show(want), got == want),
            ("commands decoded from the whole line (decoder limit)", whole, [c for _t, _a, c in want], None)]


@case("nec", "test_ir", "test_nec_rx_real", "ir_nec on P2 (receiver output, active low)",
      "the chip's own decode (NDAT bytes, printed)", testcase=True)
def judge_nec(edges, slog, work):
    vcd = segment_vcd(edges, os.path.join(work, "nec.vcd"))
    anns = anns_sorted(vcd, "ir_nec:ir=p2:polarity=active-low", "ir_nec")
    got = [int(m.group(1), 16) for m in (re.match(r"(?:Address|Address#|Command|Command#): 0x([0-9A-F]{2})", a[3])
                                          for a in anns) if m]
    rep = sum(1 for a in anns if a[3].startswith("Repeat"))
    m = model_lines(slog, r"IR nec real times 0x10/0xEF: ((?:[0-9a-f]{2} ?)+)")
    want = [int(x, 16) for x in m[0].group(1).split()] if m else []
    return [("frame bytes (sigrok vs chip)", got, want, got == want and bool(want)),
            ("repeat codes", rep, 1, rep == 1)]


@case("swd", "test_swd", "test_swd_host", "swd 1.25 MHz, P0 SWCLK (chip host) P1 SWDIO",
      "test_swd.py ADIv5 SW-DP model (DPIDR printed)")
def judge_swd(edges, slog, work):
    vcd = segment_vcd(edges, os.path.join(work, "swd.vcd"))
    anns = [a[3] for a in anns_sorted(vcd, "swd:swclk=p0:swdio=p1", "swd")]
    got = [x for x in anns if x in ("LINERESET", "JTAG->SWD", "IDCODE", "OK", "WAIT", "FAULT")
           or re.match(r"0x[0-9a-f]{8}$", x) or "ERROR" in x]
    m = model_lines(slog, r"SWD host read DPIDR (0x[0-9a-f]{8}) ACK (\d{3}) parity")
    want = ["LINERESET", "JTAG->SWD", "LINERESET", "IDCODE", "OK" if m and m[0].group(2) == "001" else "?",
            m[0].group(1) if m else "?"]
    return [("line reset, switch, DPIDR read", got, want, got == want)]


@case("jtag", "test_jtag", "test_jtag_single_tap", "jtag 1.25 MHz, P0 TCK P1 TMS P2 TDI (chip) P3 TDO (TAP model)",
      "test_jtag.py IEEE 1149.1 TAP model; scans rebuilt from its seed and register rules")
def judge_jtag(edges, slog, work):
    tj = test_module("test_jtag")
    a = tj.tap_a()
    rng = random.Random(3)
    want = [("DR", [0] * 32, tj.bits_of(a.idcode, 32)), ("IR", tj.bits_of(a.op_user, 4), tj.bits_of(a.ir_capture, 4))]
    user = [0] * a.user_len
    for n in (1, 7, 8, 9, 15, 16, 17, 31, 33, 64, 76, 77, 78, 100, 255, 256, 300):
        tdi = [rng.randrange(2) for _ in range(n)]
        stream = user + tdi
        want.append(("DR", tdi, stream[:n]))
        user = stream[n:n + a.user_len]
    for op in (a.op_bypass, 0b0000, 0b0110):
        want.append(("IR", tj.bits_of(op, 4), tj.bits_of(a.ir_capture, 4)))
        for n in (1, 8, 13, 40):
            tdi = [rng.randrange(2) for _ in range(n)]
            want.append(("DR", tdi, [0] + tdi[:-1]))
    want.append(("IR", tj.bits_of(a.op_idcode, 4), tj.bits_of(a.ir_capture, 4)))
    want.append(("DR", [1] * 40, tj.bits_of(a.idcode, 32) + [1] * 8))
    vcd = segment_vcd(edges, os.path.join(work, "jtag.vcd"))
    anns = anns_sorted(vcd, "jtag:tck=p0:tms=p1:tdi=p2:tdo=p3", "jtag=bitstring-tdi:bitstring-tdo")
    got, cur = [], {}
    for _s, _e, _d, txt in anns:
        m = re.match(r"(DR|IR) (TDI|TDO): ([01]+) ", txt)
        if m:
            cur[m.group(2)] = [int(c) for c in reversed(m.group(3))]   # printed last bit first
            if len(cur) == 2:
                got.append((m.group(1), cur["TDI"], cur["TDO"]))
                cur = {}
    nb = lambda sc: sum(len(x[1]) + len(x[2]) for x in sc)
    rows = [(f"{len(want)} scans, TDI and TDO bits ({nb(want)} bits)", [nb(got)], [nb(want)], got == want)]
    if got != want:
        k = next((i for i, (x, y) in enumerate(zip(got, want)) if x != y), min(len(got), len(want)))
        rows.append((f"first difference at scan {k}", str(got[k:k + 1]), str(want[k:k + 1]), False))
    return rows


def spi_frames(vcd, pd):
    """(MOSI bytes, MISO bytes) per CS# assertion, from the transfer annotations."""
    anns = anns_sorted(vcd, pd, "spi=mosi-transfer:miso-transfer")
    by = {}
    for s, e, _d, txt in anns:
        by.setdefault((s, e), []).append([int(x, 16) for x in txt.split()])
    out = []
    for k in sorted(by):
        v = by[k]
        if len(v) == 2:
            # Both lists have the same length; MOSI is the one the host drives. The decoder
            # prints MISO first (annotation class order), so keep that order.
            out.append((v[1], v[0]))
    return out


@case("w25q", "test_w25q", "test_w25q_linux_order", "spi mode 0 + spiflash, P2 CLK P3 DI P5 CS# (host model), P4 DO (chip)",
      "test_w25q.py W25Q128JV model; read bytes printed per frame")
def judge_w25q(edges, slog, work):
    vcd = segment_vcd(edges, os.path.join(work, "w25q.vcd"))
    frames = spi_frames(vcd, "spi:clk=p2:mosi=p3:miso=p4:cs=p5")
    model = []
    for m in model_lines(slog, r"W25Q ((?:probe )?([0-9A-F]{2})h[^:]*): (\[[^\]]*\])? ?ok"):
        shown = [int(x, 16) for x in re.findall(r"0x([0-9a-f]+)", m.group(3) or "")]
        model.append((m.group(1), int(m.group(2), 16), shown))
    cmds = [f for f in frames if f[0] and f[0][0] != 0x05]
    polls = [f for f in frames if f[0] and f[0][0] == 0x05]
    rows = []
    for k, (name, cmd, shown) in enumerate(model):
        g = cmds[k] if k < len(cmds) else ([], [])
        tail = g[1][len(g[1]) - len(shown):] if shown else []
        rows.append((f"{name}: command byte and read data", [g[0][:1]] + tail if g[0] else [],
                     [[cmd]] + shown, bool(g[0]) and g[0][0] == cmd and tail == shown))
    busy = [f[1][1:] for f in polls]
    rows.append((f"{len(polls)} status polls (05h): last of each run ready",
                 f"{sum(1 for b in busy if b and b[-1] & 1 == 0)} ready", "", None))
    if len(cmds) != len(model):
        rows.append(("frame count (05h left out)", str(len(cmds)), str(len(model)), False))
    return rows


@case("mdio", "test_mdio", "test_mdio_sta", "mdio clause 22, 2.5 MHz, P2 MDC (chip STA) P3 MDIO",
      "test_mdio.py PHY models and bus reader; frame list rebuilt from its seed", testcase=True, fst=True)
def judge_mdio(edges, slog, work):
    """The PHY models drive MDIO 10 ns after the MDC rise, inside one clock, which the edge
    log rounds to the clock edge. So this case reads the bench's FST dump (exact times)."""
    rng = random.Random(2522)
    regs = {5: [rng.randrange(65536) for _ in range(32)], 17: [rng.randrange(65536) for _ in range(32)]}
    want = [(phy, "READ", reg, regs[phy][reg]) for phy in (5, 17) for reg in (0, 1, 2, 3, 0x10, 0x1F)]
    for phy in (5, 17):
        for reg, v in ((0, 0x8000), (4, 0x01E1), (0x11, 0xA55A), (0x1F, 0x0001)):
            want += [(phy, "WRITE", reg, v), (phy, "READ", reg, v)]
    for phy in (6, 0, 31):
        want += [(phy, "READ", 1, 0xFFFF), (phy, "WRITE", 2, 0x1234)]
    rows = []
    for src in ("fst", "edges"):
        if src == "fst":
            vcd = os.path.join(work, "mdio_exact.vcd")
            vcd_from_fst(os.path.join(work, "tb.fst"), vcd)
        else:
            vcd = segment_vcd(edges, os.path.join(work, "mdio.vcd"))
        anns = anns_sorted(vcd, "mdio:mdc=p2:mdio=p3", "mdio=decode")
        got, err = [], []
        for _s, _e, _d, txt in anns:
            m = re.match(r"(READ|WRITE):\s+([0-9A-F]{4}) PHYAD: (\d+) REGAD: (\d+)( ERROR)?", txt)
            if m:
                got.append((int(m.group(3)), m.group(1), int(m.group(4)), int(m.group(2), 16)))
                # A read of an absent PHY has no turnaround zero (the line floats): the
                # decoder marks it ERROR, as it should.
                if m.group(5) and not (m.group(1) == "READ" and int(m.group(2), 16) == 0xFFFF and int(m.group(3)) in (6, 0, 31)):
                    err.append(txt)
        show = lambda fr: [f"{p}.{r} {o[0]} {d:04X}" for p, o, r, d in fr]
        if src == "fst":
            rows.append((f"{len(want)} frames from the FST dump (phy.reg op data)", show(got), show(want),
                         got == want and not err))
        else:
            rows.append(("same from the clock-rounded edge log (read data one bit late)", show(got), show(want), None))
    return rows


@case("onewire", "test_onewire", "test_ow_rom_and_scratchpad", "onewire_link standard speed, P0 DQ (chip master, device model)",
      "test_onewire.py DS18B20 model: ROM and scratchpad bytes (printed and asserted)")
def judge_onewire(edges, slog, work):
    ow = test_module("test_onewire")
    rom = ow.with_crc([0x02, 0x1C, 0xB8, 0x01, 0x00, 0x00, 0x00])
    s0 = [0x50, 0x05, 0x4B, 0x46, 0x7F, 0xFF, 0x00, 0x10]   # Device(..., 0x0550).scratch
    s1 = s0[:2] + [0x5A, 0xA5, 0x3F] + s0[5:]
    bad = ow.with_crc(s1)
    bad[3] ^= 1                                              # dev.corrupt = 3: sent bit 0 flipped
    want = [[0x33] + rom, [0xCC, 0xBE] + ow.with_crc(s0), [0xCC, 0x4E, 0x5A, 0xA5, 0x3F],
            [0xCC, 0xBE] + ow.with_crc(s1), [0xCC, 0xBE] + bad]
    m = model_lines(slog, r"OW Read ROM ([0-9a-f]+) ")
    m2 = model_lines(slog, r"OW scratchpad after write ([0-9a-f]+) ")
    printed_ok = (m and list(bytes.fromhex(m[0].group(1))) == rom and m2
                  and list(bytes.fromhex(m2[0].group(1))) == ow.with_crc(s1))
    vcd = segment_vcd(edges, os.path.join(work, "onewire.vcd"))
    anns = anns_sorted(vcd, "onewire_link:owr=p0", "onewire_link")
    got, bits, pres, warn = [], [], [], []
    for _s, _e, _d, txt in anns:
        if txt == "Reset":
            if bits:
                got[-1:] = [got[-1] + [sum(b << k for k, b in enumerate(bits[i:i + 8])) for i in range(0, len(bits) - 7, 8)]]
            got.append([])
            bits = []
        elif m := re.match(r"Presence: (\w+)", txt):
            pres.append(m.group(1))
        elif m := re.match(r"Bit: ([01])", txt):
            bits.append(int(m.group(1)))
        elif re.search(r"too|Erroneous|not long enough", txt):
            warn.append(txt)
    if bits and got:
        got[-1] = got[-1] + [sum(b << k for k, b in enumerate(bits[i:i + 8])) for i in range(0, len(bits) - 7, 8)]
    return [(f"{len(want)} resets: presence", pres, ["true"] * len(want), pres == ["true"] * len(want)),
            ("bytes after each reset (bits LSB first)", got, want, got == want and not warn and bool(printed_ok))]


@case("wiegand", "test_wiegand", "test_wiegand_reader_default", "wiegand 26 bit, P0 DATA0 P1 DATA1 (chip reader)",
      "test_wiegand.py message(26, facility 123, card 45678) asserted on the panel model", testcase=True)
def judge_wiegand(edges, slog, work):
    wg = test_module("test_wiegand")
    want = "".join(str(b) for b in wg.message(26, 123 << 16 | 45678))
    vcd = segment_vcd(edges, os.path.join(work, "wiegand.vcd"))
    # bitwidth_ms is how long the decoder waits for the next pulse before it closes the
    # message; at exactly the 1 ms pulse interval every bit closes its own message, so 2.
    anns = anns_sorted(vcd, "wiegand:d0=p0:d1=p1:bitwidth_ms=2", "wiegand")
    got = [m.group(1) for m in (re.match(r"\d+ bits ([01]+)", a[3]) for a in anns) if m]
    return [("26-bit message", got, [want], got == [want])]


@case("cec", "test_cec", "test_cec_realtime", "cec real time, one line on P0 (chip address 4, TV model 0)",
      "test_cec.py follower and initiator models (asserted frames)")
def judge_cec(edges, slog, work):
    # The test ends 0.9 ms after the last ACK bit, and without more idle time the decoder
    # emits no ACK for the last block; the released line (idle high) is held 5 ms longer.
    vcd = segment_vcd(edges, os.path.join(work, "cec.vcd"), pad=5000 * 1000 // CLK_NS)
    anns = anns_sorted(vcd, "cec:cec=p0", "cec")
    got, cur, warn = [], None, []
    for _s, _e, _d, txt in anns:
        if m := re.match(r"0x([0-9a-f]{2})$", txt):
            cur = [int(m.group(1), 16)]
        elif txt in ("EOM=N", "EOM=Y") and cur is not None:
            cur.append(txt[-1])
        elif txt in ("ACK", "NACK") and cur is not None and len(cur) == 2:
            cur.append(txt)
            got.append(tuple(cur))
            cur = None
        elif re.search(r"Invalid|ERROR|below", txt):
            warn.append(txt)
    want = [(0x40, "N", "ACK"), (0x83, "Y", "ACK"), (0x04, "Y", "ACK")]
    show = lambda fr: [f"{b:02X} EOM={e} {a}" for b, e, a in fr]
    return [("blocks: chip 40 83 to TV, TV 04 to chip", show(got), show(want), got == want and not warn)]


@case("dali", "test_dali", "test_dali_realtime", "dali 1200 bit/s, one line on P0 (master model, chip gear)",
      "test_dali.py master model and GearModel (answers asserted)")
def judge_dali(edges, slog, work):
    td = test_module("test_dali")
    gm = td.GearModel(sa=9)
    fwd = [(9 << 1, 128), ((9 << 1) | 1, 0xA0), ((9 << 1) | 1, 0x90)]
    ans = [gm.frame(a, o, 1e9 if k == 0 else 9.2) for k, (a, o) in enumerate(fwd)]
    vcd = segment_vcd(edges, os.path.join(work, "dali.vcd"))
    # A backward frame is annotated twice, in hex (class raw) and in decimal (class reply).
    raws = anns_sorted(vcd, "dali:dali=p0", "dali=raw")
    got_f, raw = [], []
    for _s, _e, _d, txt in raws:
        if m := re.match(r"Raw data: ([0-9A-F]{2})$", txt):
            raw.append(int(m.group(1), 16))
            if len(raw) == 2:
                got_f.append(tuple(raw))
                raw = []
    got_b = [int(m.group(1)) for m in (re.match(r"Reply: (\d+)$", a[3])
                                       for a in anns_sorted(vcd, "dali:dali=p0", "dali=reply")) if m]
    want_b = [x for x in ans if x is not None]
    return [("forward frames (address, opcode)", [f"{a:02X} {o:02X}" for a, o in got_f],
             [f"{a:02X} {o:02X}" for a, o in fwd], got_f == fwd),
            ("backward frames (chip)", got_b, want_b, got_b == want_b)]


@case("eeprom", "test_eeprom24", "test_eeprom_linux_at24", "i2c 100 kHz + eeprom24xx, P6 SCL P7 SDA (controller model, chip target)",
      "test_eeprom24.py Linux at24 order against the 24LC02B model (asserted), array from its seed")
def judge_eeprom(edges, slog, work):
    rng = random.Random(2402)
    data = [rng.randrange(256) for _ in range(256)]
    A = lambda x: f"{x:02X}A"
    want = ["S", A(0xA0), A(0x00), "SR", A(0xA1), f"{data[0]:02X}N", "P"]
    want += ["S", A(0xA0), A(0x10)] + [A(0x30 + i) for i in range(8)] + ["P"]
    want += ["S", A(0xA0), A(0x18)] + [A(0x38 + i) for i in range(8)] + ["P"]
    want += ["S", A(0xA0), A(0x10), "SR", A(0xA1)] + [A(0x30 + i) for i in range(15)] + ["3FN", "P"]
    for off, v in ((0x2E, 0xDE), (0x2F, 0xAD), (0x30, 0xBE)):
        want += ["S", A(0xA0), A(off), A(v), "P"]
    vcd = segment_vcd(edges, os.path.join(work, "eeprom.vcd"))
    tok = [x.upper() for x in i2c_tokens(vcd, "p6", "p7")]
    # Retries while the write cycle runs: the control byte is not acknowledged (S A0 NACK
    # ... P; the at24 read retry still clocks its word address and restart).
    got, polls, cur = [], 0, []
    for x in tok:
        cur.append(x)
        if x == "P":
            if cur[:2] == ["S", "A0N"]:
                polls += 1
            else:
                got += cur
            cur = []
    got += cur
    m = model_lines(slog, r"EEPROM at24: \[(.*?)\];")
    tries = sum(int(x) - 1 for x in re.findall(r"(\d+) tries", m[0].group(1))) if m else -1
    return [("acknowledged transfers (tokens)", got, want, got == want),
            ("address polls not acknowledged", [polls], [tries], polls == tries)]


@case("lin", "test_lin", "test_lin_loopback", "uart 19200 + lin, one open-drain wire P0 (chip master, chip slave, slave model)",
      "test_lin.py frame reader (asserted per frame); bytes rebuilt from its table and seed")
def judge_lin(edges, slog, work):
    tl = test_module("test_lin")
    rng = random.Random(1907)
    d11 = [rng.randrange(128, 256) for _ in range(4)]
    d3c = [rng.randrange(256) for _ in range(8)]
    fr = [(0x10, tl.SLAVE_TABLE[0][3], False), (0x11, d11, False), (0x3D, tl.SLAVE_TABLE[2][3], True),
          (0x3C, d3c, True), (0x05, [0xFF], True), (0x22, [0x5A, 0xA5], False), (0x20, [], False),
          (0x11, [1, 2, 3, 4], True)]
    want = []
    for fid, data, classic in fr:
        p = tl.pid_of(fid)
        want.append([0x55, p] + (data + [tl.checksum(data, None if classic else p)] if data else []))
    vcd = segment_vcd(edges, os.path.join(work, "lin.vcd"))
    pd = "uart:rx=p0:baudrate=19200"
    anns = anns_sorted(vcd, pd, "uart=rx-data:rx-warnings")
    # The break (13 bits low) reads as a 00 byte with a frame error: split the byte
    # stream there and drop that 00.
    seq = []
    for _s, _e, _d, txt in anns:
        if txt == "Frame error":
            if seq and seq[-1] == 0x00:
                seq.pop()
            seq.append("BRK")
        elif re.match(r"^[0-9A-F]{2}$", txt):
            seq.append(int(txt, 16))
    got = []
    for x in seq:
        if x == "BRK":
            got.append([])
        elif got:
            got[-1].append(x)
    lin = [a[3] for a in anns_sorted(vcd, pd + ",lin", "lin") if "invalid" in a[3].lower()]
    show = lambda fs: [" ".join(f"{b:02X}" for b in f) for f in fs]
    return [("8 frames: sync, PID, data, checksum", show(got), show(want), got == want),
            ("lin decoder (LIN 2) checksum verdicts", lin, "classic 0x05 and the bad 0x11", None)]


# ------------------------------------------------------------------ controls
def vcd_start(vcd):
    """sigrok's sample 0 is the first time stamp of the VCD (input option skip = -1)."""
    for line in open(vcd):
        if line.startswith("#"):
            return int(line[1:])
    return 0


def broken(vcd, out, how, ch, a, b):
    """Write `out`: `vcd` with channel `ch` forced low ('low') or inverted ('flip') from
    sample a to sample b of sigrok's numbering."""
    names, smp = read_vcd(vcd)
    t0 = vcd_start(vcd)
    k = names.index(ch)
    smp = force(smp, k, a + t0, b + t0, 0) if how == "low" else flip(smp, k, a + t0, b + t0)
    write_vcd(out, names, smp)
    return out


def first(anns, pat):
    return next(((s, e) for s, e, _d, txt in anns if re.match(pat, txt)), None)


def controls(work):
    """Each control breaks a waveform that decodes cleanly (the sim cases above, run first in
    the same work folder, or the board ILA) and must make sigrok report an error. Returns rows (name, what was broken,
    clean decode, broken decode, flagged)."""
    rows = []
    d = os.path.join(work, "controls")
    os.makedirs(d, exist_ok=True)

    def run(name, what, vcd, pd, ann, how, ch, span, bad):
        clean = [a[3] for a in decode(vcd, pd, ann) if re.search(bad, a[3])]
        out = broken(vcd, os.path.join(d, name + ".vcd"), how, ch, *span)
        hit = [a[3] for a in decode(out, pd, ann) if re.search(bad, a[3])]
        rows.append((name, what, clean or ["no error"], hit or ["no error"], bool(hit) and not clean))

    # 1. UART stop bit held low, chip TX of the 8N1 segment (sim) and of the board ILA. Only
    # the TX channel is given, so every uart annotation is about TX (in 0.5.3 the stop bit
    # shares an annotation class with "parity OK", so it is found by its text).
    for tag, vcd in [("sim", os.path.join(work, "uart", "uart_0.vcd"))] + [("board", v) for v in BOARD_UART[:1]]:
        pd = "uart:tx=p0:baudrate=500000"
        stop = first(anns_sorted(vcd, pd, "uart"), r"Stop bit$")
        run(f"uart_stop_low_{tag}", "first TX stop bit held low", vcd, pd, "uart",
            "low", "p0", stop, r"Frame error")
    # 2. UART parity: one data bit of the first TX frame of the 8E1 segment inverted.
    vcd = os.path.join(work, "uart", "uart_1.vcd")
    pd = "uart:tx=p0:baudrate=1250000:parity=even"
    bit = first(anns_sorted(vcd, pd, "uart"), r"[01]$")
    run("uart_parity_8e1", "one data bit of the first TX frame inverted", vcd, pd, "uart",
        "flip", "p0", bit, r"Parity error|PARITY ERROR")
    # 3. Modbus RTU: one data bit of the chip's first response byte after the header
    # inverted: the UART parity (8E1) and the Modbus CRC must both report it.
    vcd = os.path.join(work, "modbus", "modbus.vcd")
    pd = "uart:tx=p0:rx=p1:baudrate=19200:parity=even"
    tx = [a for a in anns_sorted(vcd, pd, "uart=tx-data")]
    s, e = tx[3][0], tx[3][1]                      # 4th TX byte: first data byte of the read answer
    w = round(100e6 / 19200)
    run("modbus_data_bit", "one data bit of the first response data byte inverted", vcd,
        pd + ",modbus:scchannel=TX:cschannel=RX", "modbus", "flip", "p0", (s + w, s + 2 * w),
        r"CRC should be")
    rows.append(rows[-1][:2] + (rows[-1][2], rows[-1][3] + [a[3] for a in decode(
        os.path.join(d, "modbus_data_bit.vcd"), pd, "uart") if a[3] == "Parity error"], rows[-1][4]))
    del rows[-2]
    # 4. CAN: one bit inside the first data byte inverted on the bus line. Not a control:
    # the can decoder of libsigrokdecode 0.5.3 does not check the CRC (is_valid_crc()
    # returns True, "TODO") nor stuffing, so it cannot flag this. Kept to show the limit.
    vcd = os.path.join(work, "can", "can.vcd")
    pd = "can:can_rx=p1:nominal_bitrate=125000:sample_point=75"
    s, e = first(anns_sorted(vcd, pd, "can"), r"Data byte 0")
    w = 800  # one bit, 8 us
    run("can_data_bit", "one bit of the first data byte inverted (decoder has no CRC check)", vcd, pd,
        "can", "flip", "p1", (s + w, s + 2 * w), r"CRC is invalid|[Ss]tuff|rror")
    rows[-1] = rows[-1][:4] + (None,)  # informational, see above
    # 5. USB: D+ and D- both inverted for one bit (J and K swapped) inside DATA1's first
    # data byte, so the NRZI decode changes and the CRC16 must fail.
    vcd = os.path.join(work, "usb", "usb.vcd")
    pd = "usb_signalling:dp=p0:dm=p1:signalling=low-speed,usb_packet:signalling=low-speed"
    s, e = first(anns_sorted(vcd, pd, "usb_packet=data"), r"Databyte: 23")
    b = round(100e6 / 1.5e6)
    tmp = broken(vcd, os.path.join(d, "usb_tmp.vcd"), "flip", "p0", s + 2 * b, s + 3 * b)
    out = broken(tmp, os.path.join(d, "usb_data_bit.vcd"), "flip", "p1", s + 2 * b, s + 3 * b)
    ann = "usb_packet=crc16-err:crc16-ok:crc5-err:sync-err"
    clean = [a[3] for a in decode(vcd, pd, ann) if "rror" in a[3] or "ERR" in a[3]]
    hit = [a[3] for a in decode(out, pd, ann) if "rror" in a[3] or "ERR" in a[3]]
    rows.append(("usb_data_bit", "one bit of DATA1's first data byte as K instead of J (both lines)",
                 clean or ["no error"], hit or ["no error"], bool(hit) and not clean))
    return rows


# ------------------------------------------------------------------ command line
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("vcd-edges"); p.add_argument("log"); p.add_argument("vcd")
    p = sub.add_parser("vcd-ila"); p.add_argument("csv"); p.add_argument("vcd")
    p = sub.add_parser("sim"); p.add_argument("cases", nargs="*")
    p.add_argument("--work", default="sigrok_work"); p.add_argument("--rerun", action="store_true")
    p = sub.add_parser("board"); p.add_argument("ila_dirs", nargs="+"); p.add_argument("--work", default="sigrok_work")
    p = sub.add_parser("all", help="sim cases (default: all), board ILA and controls in one report")
    p.add_argument("cases", nargs="*")
    p.add_argument("--ila", nargs="*", default=[]); p.add_argument("--work", default="sigrok_work")
    p.add_argument("--rerun", action="store_true")
    a = ap.parse_args()
    if a.cmd == "vcd-edges":
        vcd_from_edges(a.log, a.vcd)
        return 0
    if a.cmd == "vcd-ila":
        print(vcd_from_ila(a.csv, a.vcd), "samples")
        return 0
    os.makedirs(a.work, exist_ok=True)
    print(sigrok_version())
    ok = True
    if a.cmd in ("sim", "all"):
        names = getattr(a, "cases", None) or list(CASES)
        print(f"\n{'case':8} {'item':44} {'sigrok':>8} {'model':>8}  verdict   (bytes compared)")
        for n in names:
            c = CASES[n]
            edges, slog, p_, n_ = run_sim(c, a.work, a.rerun)
            vok = p_ == n_ and n_ > 0
            rows = c["judge"](edges, slog, os.path.join(a.work, n))
            for item, got, want, good in rows:
                nb = len(got) if isinstance(got, (list, tuple)) else "-"
                verdict = "info" if good is None else ("PASS" if good and vok else "FAIL")
                ok &= good is None or (good and vok)
                print(f"{n:8} {item[:44]:44} {nb!s:>8} {len(want) if isinstance(want, (list, tuple)) else '-'!s:>8}  {verdict}")
                if verdict == "FAIL" or os.environ.get("SIGROK_JUDGE_VERBOSE"):
                    print(f"           sigrok: {fmt(got)}\n           model:  {fmt(want)}")
            print(f"{n:8} {'cocotb test ' + c['test']:44} {'':>8} {'':>8}  {p_}/{n_} passed")
    if a.cmd in ("board", "all"):
        dirs = a.ila_dirs if a.cmd == "board" else a.ila
        if dirs:
            print()
            ok &= board(dirs, a.work)
    if a.cmd == "all":
        print(f"\n{'control':22} {'broken':58} clean decode -> broken decode")
        for name, what, clean, hit, good in controls(a.work):
            ok &= good is None or good
            v = "info" if good is None else ("FLAGGED" if good else "NOT FLAGGED")
            print(f"{name:22} {what[:58]:58} {clean[0]} -> {hit[0]}  {v}")
    print("\nSIGROK_JUDGE", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
