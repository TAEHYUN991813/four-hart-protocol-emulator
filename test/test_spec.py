# 사양표(spec/*.json)에서 생성한 witness 펌웨어를 칩 위에서 돌리고 같은 무작위 파형을 생성 cocotb 판정기로도 판정해 사건 단위로 대조하는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""Three judges from one table (docs/spec_tables.md), run on the RTL.

For each table the test generates, at run time and from the table, the witness firmware
and the cocotb judge (tools/specgen.py), then drives seeded random waveforms
(tools/specwave.py) onto the protocol pins from outside, as another device would. The
witness runs on hart 1 and reads the same pins; the test records every pin change and
hands the record to the cocotb judge. For a waveform spaced for the witness, the
witness's counters and its log of (code, value) pairs must equal the cocotb judge's
violations, rule by rule and moment by moment (tools/speccheck.py, cmp_witness). Every
record goes to spec_<table>.jsonl in the run folder; tools/speccheck.py records then
runs the sigrok judge on the same pins for the three-way comparison.

Environment: SPEC_TABLES (comma-separated table names, default all of the protocol),
SPEC_DIR (folder of the tables, default ../spec), SPEC_JUDGE_DIR (folder of the tables the
witness and the judge are generated from, default SPEC_DIR: the control with one table
value changed judges the waveforms of the real table), SPEC_SEED (default 20261112),
SPEC_SCALE (multiplies the waveform counts, default 1), SPECGEN_MUTANT (a planted
generator bug, docs/spec_tables.md), SPEC_CONTROL_BLIND_JUDGE (control: the judge's
violations are dropped, the run must fail). Results are printed as 'SPEC ...' lines.
"""
import json
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, Edge, First, Timer
from cocotb.utils import get_sim_time
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402
import specgen  # noqa: E402
import specwave  # noqa: E402
import speccheck  # noqa: E402

SPEC_DIR = os.environ.get("SPEC_DIR", os.path.join(ROOT, "spec"))
JUDGE_DIR = os.environ.get("SPEC_JUDGE_DIR", SPEC_DIR)    # tables of the judges (a control)
SEED = os.environ.get("SPEC_SEED", "20261112")
SCALE = float(os.environ.get("SPEC_SCALE", "1"))
OUT = os.getcwd()
# waveforms per table: (spaced for the witness, at the table's own speed)
COUNTS = {"i2c_sm": (60, 20), "i2c_fm": (30, 30), "i2c_fmp": (30, 30),
          "uart_8n1_115200": (40, 20), "uart_8e1_230400": (40, 20), "uart_8o2_460800": (40, 20),
          "spi_mode0": (30, 10), "spi_mode1": (30, 10), "spi_mode2": (30, 10), "spi_mode3": (30, 10),
          "onewire_std": (40, 20)}
TAIL_NS = {"i2c": 20000, "spi": 20000, "uart": 2000, "onewire": 20000}


# Control only (test/controls_spec.sh): the cocotb judge's violations are thrown away, so a
# run must fail because the planted violations are not reported.
BLIND = os.environ.get("SPEC_CONTROL_BLIND_JUDGE", "") not in ("", "0")


def now_ns():
    return get_sim_time("ns")


def tables(protocol):
    """Tables of one protocol to run. A name in SPEC_TABLES that is no table at all, or a
    selection that leaves this protocol without a table, is an error: a test that judges
    nothing must not pass (select the tests of the other protocols out with
    COCOTB_TEST_FILTER instead)."""
    names = os.environ.get("SPEC_TABLES")
    every = sorted(f[:-5] for f in os.listdir(SPEC_DIR) if f.endswith(".json"))
    all_ = [n for n in every if n.startswith(protocol)]
    if names:
        unknown = [n for n in names.split(",") if n not in every]
        assert not unknown, f"SPEC_TABLES names no table of {SPEC_DIR}: {unknown}"
        all_ = [n for n in names.split(",") if n in all_]
    assert all_, f"no {protocol} table selected (SPEC_TABLES={names!r}, SPEC_DIR={SPEC_DIR}): nothing would be judged"
    return all_


class Recorder:
    """Every change of the watched pins, as (ns since start(), levels)."""

    def __init__(self, b, pins):
        self.b, self.pins = b, pins
        self.t0 = None
        self.ev = []
        cocotb.start_soon(self._run())

    def levels(self):
        return tuple(self.b.level(p) for p in self.pins)

    def start(self):
        self.t0 = now_ns()
        self.ev = [(0, self.levels())]

    async def _run(self):
        lines = [self.b.line(p) for p in self.pins]
        while True:
            await First(*[Edge(x) for x in lines])
            if self.t0 is None:
                continue
            lv = self.levels()
            t = round(now_ns() - self.t0)
            if lv != self.ev[-1][1]:
                if self.ev[-1][0] == t:
                    self.ev[-1] = (t, lv)
                else:
                    self.ev.append((t, lv))


def put(b, protocol, pin, level):
    if protocol in ("i2c", "onewire"):
        b.drive(pin, 0 if level == 0 else None)       # open drain, pull-up
    else:
        b.drive(pin, level)


async def drive(b, protocol, w):
    pins = w["pins"]
    t = 0
    for tm, lv in w["edges"][1:]:
        if tm > t:
            await Timer(tm - t, unit="ns")
            t = tm
        for p, v in zip(pins, lv):
            put(b, protocol, p, v)
    if w["end"] > t:
        await Timer(w["end"] - t, unit="ns")


async def mem(b, addr, n):
    return (await b.xfer([0x13, addr] + [0] * n))[2:]


async def boot(b, hart1, zero, fifo_flag=None):
    """Stop, clear the witness's counters, log and settings (0 = the table's value), soft
    reset, run both harts (hart 0 halts)."""
    await b.xfer([0x01, 0])
    for a in zero:
        await b.xfer([0x12, a, 0])
    await b.xfer([0x12, 0xE0] + [0] * 16)
    if fifo_flag is not None:
        await b.xfer([0x12, fifo_flag, 0])
    await b.xfer([0x02] + ([hart1 >> 8, hart1 & 0xFF] if hart1 > 255 else [hart1]))
    await b.xfer([0x01, 4])
    await b.xfer([0x01, 3])
    await ClockCycles(b.dut.clk, 600)


async def witness_state(b, meta):
    raw = await mem(b, 0xE0, 16)
    nxt = (await mem(b, 0x1D, 1))[0]
    k = (nxt - 0xE0) // 2 if 0xE0 <= nxt < 0xF0 else 0
    pairs = [(raw[2 * i], raw[2 * i + 1]) for i in range(8)]
    pairs = pairs[k:] + pairs[:k]
    log = [p for p in pairs if p != (0, 0)]
    cnt = {}
    for code, addr in meta["counters"].items():
        cnt[int(code)] = (await mem(b, int(addr), 1))[0]
    extra = {}
    for name, addr in meta.get("extra", {}).items():
        extra[name] = (await mem(b, int(addr), 1))[0]
    if "frames" in meta:
        extra["frames"] = (await mem(b, int(meta["frames"]), 1))[0]
    return log, cnt, extra


async def run_protocol(dut, protocol):
    b = Bench(dut)
    await b.start()
    os.makedirs(os.path.join(OUT, "judges"), exist_ok=True)
    summary = []
    failures = []
    for name in tables(protocol):
        path = os.path.join(SPEC_DIR, name + ".json")
        tw = specgen.load(path)                               # the waveforms' table
        t = specgen.load(os.path.join(JUDGE_DIR, name + ".json"))
        files = specgen.generate_all(t)
        jb, _ = speccheck.load_module(f"judge_{name}", files["cocotb"], os.path.join(OUT, "judges"))
        meta = json.loads(files["meta"]) if "meta" in files else None
        n_wit, n_fast = COUNTS.get(name, (20, 10))
        n_wit, n_fast = max(1, round(n_wit * SCALE)), max(1, round(n_fast * SCALE))
        meta_w = json.loads(specgen.generate_all(tw)["meta"]) if meta else None
        ws = specwave.waves(tw, meta_w, n_wit, SEED, True) if meta else []
        ws += specwave.waves(tw, meta_w or {}, n_fast, SEED, False)
        words = 0
        if meta:
            with open(os.path.join(OUT, f"witness_{name}.pe"), "w") as f:
                f.write(files["fw"])
            code_words, labels = assemble(files["fw"])
            words = len(code_words)
            await b.xfer([0x01, 0])
            await b.load(code_words)
        pins = specwave.PINS[protocol](t)
        rec = Recorder(b, pins)
        out = open(os.path.join(OUT, f"spec_{name}.jsonl"), "w")
        agree = n_w = bad_rec = viol = n_planted = n_planted_seen = 0
        codes = sorted(int(c) for c in meta["counters"]) if meta else []
        sud = next((r["code"] for r in t["rules"] if r["id"] == "tSU;DAT"), None)
        kinds = {r["id"]: r["kind"] for r in t["rules"]}
        for w in ws:
            for p, v in zip(pins, w["edges"][0][1]):
                put(b, protocol, p, v)
            await ClockCycles(dut.clk, 50)
            if meta and w["witness"]:
                await boot(b, labels["hart1"], meta["zero"], meta.get("fifo_flag"))
            rec.start()
            await drive(b, protocol, w)
            await Timer(TAIL_NS[protocol], unit="ns")
            r = list(rec.ev)
            rec.t0 = None
            same = [(x[0], tuple(x[1])) for x in r] == [(x[0], tuple(x[1])) for x in w["edges"]]
            if not same:
                bad_rec += 1
            vb = jb.judge(r)
            if BLIND:
                vb = []
            cb = jb.counts(r)
            viol += len(vb)
            n_planted += bool(w["planted"])
            n_planted_seen += bool(w["planted"]) and bool(vb)
            row = {"table": name, "table_path": t["_path"], "sha256": t["_sha"], "seed": SEED,
                   "index": w["index"], "witness": w["witness"], "planted": w["planted"],
                   "pins": pins, "edges": r, "end": w["end"], "as_generated": same,
                   "cocotb": vb, "counts": cb}
            if meta and w["witness"]:
                n_w += 1
                log, cnt, extra = await witness_state(b, meta)
                own = [e for e in vb if e[0] in codes]
                d = speccheck.cmp_witness(own, log, cnt, kinds, codes, sud, units=meta.get("units"))
                row.update({"wlog": log, "wcount": cnt, "wextra": extra, "diffs": [str(x) for x in d]})
                if "units" in meta:
                    row["wunits"] = meta["units"]
                if d:
                    failures.append(f"{name} wave {w['index']} planted {w['planted']}: {d}; "
                                    f"cocotb {own}; witness log {log} counters {cnt}")
                    dut._log.warning(f"SPEC {name} wave {w['index']}: {d}")
                else:
                    agree += 1
            out.write(json.dumps(row) + "\n")
        out.close()
        line = (f"SPEC {name}: {len(ws)} waveforms ({n_w} with the witness, {words} words), "
                f"{viol} violations by the cocotb judge, witness = cocotb on {agree}/{n_w}, "
                f"records as generated {len(ws) - bad_rec}/{len(ws)}")
        dut._log.info(line)
        summary.append(line)
        # a table whose waveforms were not driven, or whose planted violations the judge
        # never reports, has judged nothing
        assert ws, f"{name}: no waveform"
        # the pins as recorded are the waveform as generated: nothing else moved them
        assert not bad_rec, f"{name}: {bad_rec} of {len(ws)} records differ from the generated waveform"
        assert not n_planted or n_planted_seen, f"{name}: {n_planted} waveforms with a planted violation, the cocotb judge reported none"
    assert summary, f"{protocol}: no table was run"
    assert not failures, "\n".join(failures[:20])
    return summary


@cocotb.test(timeout_time=4000, timeout_unit="ms")
@no_late_at_end
async def test_spec_i2c(dut):
    """I2C Sm, Fm, Fm+ tables: generated witness on hart 1 against the generated cocotb
    judge on the same random waveforms (UM10204 Rev. 7.0 Table 11, 3.1.3 to 3.1.5)."""
    await run_protocol(dut, "i2c")


@cocotb.test(timeout_time=4000, timeout_unit="ms")
@no_late_at_end
async def test_spec_uart(dut):
    """UART 8N1 115200, 8E1 230400, 8O2 460800 tables (TL16C550C, S12SCIV5)."""
    await run_protocol(dut, "uart")


@cocotb.test(timeout_time=4000, timeout_unit="ms")
@no_late_at_end
async def test_spec_spi(dut):
    """SPI mode 0 to 3 tables at 100 kHz (S12SPIV4 12.4.3)."""
    await run_protocol(dut, "spi")


@cocotb.test(timeout_time=4000, timeout_unit="ms")
@no_late_at_end
async def test_spec_onewire(dut):
    """1-Wire standard speed link layer: reset, presence and time slots on DQ, open drain
    (DS18B20 AC table: tRSTL, tRSTH, tPDHIGH, tPDLOW, tSLOT, tLOW1, tREC; Maxim AN126)."""
    await run_protocol(dut, "onewire")

