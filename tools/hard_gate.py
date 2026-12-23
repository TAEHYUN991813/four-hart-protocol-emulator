#!/usr/bin/env python3
# LibreLane 하드닝 결과를 판정 관문 항목별로 검사하는 도구
"""Gate a LibreLane hardening run on the items of plan A3 (PANEL_R1). Python 3, no other package.

  hard_gate.py check RUN [--tree DIR] [--src-rev REV] [--json FILE]
  hard_gate.py stamp RUN [--tree DIR] [--rev REV]
  hard_gate.py verify-src PATH [--tree DIR] [--src-rev REV]

RUN is a LibreLane run folder (resolved.json and the numbered step folders, runs/wokwi).
DIR is the git work tree the run is judged against (default: the parent of tools/).

check prints one line per item (PASS, FAIL or MISSING; ALARM, INFO and OPEN do not fail) and
its details, then
`HARD_GATE PASS` or `HARD_GATE FAIL (n checks failed)`; exit status 0 only on PASS.
An item that lacks a report file it needs is MISSING and counts as failed.

 1 config     resolved.json against the committed src/config.json of DIR (git show HEAD:...)
              for PNR_SDC_FILE, SIGNOFF_SDC_FILE, RSZ_DONT_TOUCH_RX, *_SLACK_MARGIN, every key
              with REPAIR, every CTS_* key, *_VIOLATION_CORNERS (the other half of the SDC
              choice), MANUAL_GLOBAL_PLACEMENTS, VERILOG_DEFINES, PL_SOFT_OBSTRUCTIONS and
              PL_TARGET_DENSITY_PCT, and meta.flow / meta.substituting_steps (the step list).
              A key the config does not set must hold the flow default
              (FLOW_DEFAULTS; a key missing from that table must be null). A string the
              config gives for a list variable is split as LibreLane splits it. An SDC file
              compares by file name and by sha256 of its content: the run's file as it is
              on disk now against the file committed in DIR. A *_SLACK_MARGIN the config
              sets below the flow default is listed ("below flow default"), as information
              only: it does not change the result.
 2 source     the src tree hash of the run (RUN/src_tree.txt from `stamp`, or the commit
              given by --src-rev) against `git rev-parse HEAD:src` of DIR; src must also be
              clean in DIR and in the stamp.
 3 sram_pins  no pin of a macro instance (MACROS of resolved.json) in the max slew or max
              capacitance table of checks.rpt, in any corner of the post-PnR STA step. Other
              cap violators are traced in final/nl through buffer cells (*_buf_N) and
              reported with the macro pins they reach (reported only).
 4 fanout     max fanout violators split into CTS leaf buffers (clkbuf_leaf_*) and the rest,
              with counts and fanout values per corner (the waiver table); any other fails.
 5 clock      slew below MACRO_CLK_SLEW at every macro clock pin (A_CLK, and A_BIST_CLK
              unless the netlist ties it or its A_BIST_EN to a tie cell) in every corner, read from the clock
              pins of the paths in max.rpt and min.rpt and from RUN/macro_clk.rpt (direct pin slew,
              tools/macro_clk_slew.sh, which must run first: the report paths keep only the 1000
              worst paths, so a macro with large slack is absent from them), the larger of the
              two; a pin found in neither is MISSING. macro_clk.rpt is used only if its header
              names this run's final odb, SPEF, signoff SDC (sha256) and STA step, every value is
              finite, positive and clocked, and no value is more than 1 ps below the report slew
              of the same pin; otherwise it is ignored as a whole; no GRT-0273 (NDR dropped; only
              clock nets carry NDR) in any step log; worst setup slack of the slow corner
              (ws.max.rpt) at least SLOW_SETUP_WS. Reported only: latest register clock pin
              minus earliest macro clock pin latency (clock.rpt and the paths), the clock
              skew of the worst setup path, the setup and hold slack into u_prog*/A_ADDR.
 6 routing    the last congestion report (GRT-0096) of each step that runs the global router
              (globalrouting and the *postgrt steps): total overflow 0. Metal3 usage above
              METAL3_MAX_PCT % is a warning read with the overflow, not a failure (director
              decision 2026-11-25: overflow is the real risk; F5j at 65.75 % had overflow
              0/1/6, the no-line-unit probe at 62.56 % overflow 0, e675104c at 66.34 % 315).
 7 pair_skew  regression alarm on the skew of each pair of PAIRS (status ALARM, not a failure,
              as the Metal3 warning of item 6), read from RUN/pair_skew.rpt (tools/pair_skew.sh,
              which must run first; header checked as in item 5, and its SOURCES line must be
              PAIR_SOURCES). A source is the registers whose Q net starts with its prefix or whose
              synthesis src file is its module's (registers that lost the name,
              tools/pair_skew_src.py; a register whose src names more than one file goes to no
              source by file). The mode of a pair is its first source with registers: the
              dedicated unit now; when it is gone (end of step 4), for USB D+/D- the last output
              registers of P0 and P1 (core_pin_out, core_pin_x, core_pin_oe bits 0 and 1), through
              which the Protocol Blocks drive those pins; a Protocol Block u_pblock or u_pblock1 named as a
              source counts only if its registers reach the pair's ports, and if neither does,
              "protocol source not present" (the pair is excluded: no value, not MISSING, not
              ALARM). TD+/TD- and SpW D/S are measured since step 4 on the Protocol Block's pins
              uio_out[4] (TD+, SpW D) and [5] (TD-, SpW S), source the last output registers of P4
              and P5 (pad_p45). Per corner,
              mode, launch event (one clk edge of the mode's registers) and
              transition polarity: max(A_late - B_early, B_late - A_early), with A_late/A_early
              the max/min arrival at port a, a conservative upper bound (no common-path credit).
              The pair value takes the opposite polarities (rise/fall, fall/rise) for the
              differential pairs (TD+/TD-, USB D+/D-), the same-polarity values listed apart, and
              all four for SpW D/S (one line changes per bit). A value at or above PAIR_SKEW is an
              ALARM. MISSING (counts as failed: the report cannot be read): a launch event that
              reaches one port only (missing arc), a missing transition, a mode with registers but
              no path, a pair with no source, an unnamed register no source holds in the fan-in of
              a pair port (UN line; add it to a source or to PAIR_UN_EXCLUDE). Each line says
              whether the late and the early path of the value start at the same register (a path
              difference) or at two (mixed registers, an upper bound). Changed 2026-11-27 (HARDEN_SLEW_20261127/PAIR_SKEW_def.md 5,
              director decisions): the per-port worst-slack comparison of max.rpt is gone, because
              the worst path of each port need not come from the same transmit event (PRESCR 0.329
              ns was core_pin_x[0] against u_usb.b[1]) and it missed ports outside the 2000
              endpoints. Each line also gives the physical side of the pair as an OPEN assumption
              (information only, not a limit).
 8 signoff    worst setup and hold slack per corner (ws.max.rpt, ws.min.rpt) and the counts
              the flow's own checker steps read (state_in.json of the setup, hold, max slew
              and max cap checkers); a setup, hold, max slew or max cap violation in any
              corner (any pin, not only macro pins), or one of these checker steps that did
              not finish, fails.
 9 antenna    the antenna check after detailed routing (the last openroad-checkantennas step
              numbered after openroad-detailedrouting, or_metrics_out.json): violating nets and
              pins must both be 0; a missing step or metric fails.
10 loops      no combinational loop: no "found logic loop" (Yosys check) or "Breaking loop"
              (ABC) line in any step log, and every "There are N combinational loops" line of
              OpenROAD (step logs, checks.rpt, sta.log) has N = 0; a run without a synthesis log
              is MISSING. Added 2026-11-26: the frame-rule loop of 2050ed26 passed items 1 to 9
              and was found by a board build; tools/loop_check.py is the same check without
              hardening.
11 half_cycle  the paths from one edge of clk to the other (falling-edge flip-flops: pin_x, the
              falling synchronizers), read from RUN/half_cycle.rpt (tools/half_cycle_paths.sh,
              which must run first: the STA reports keep only the 1000 worst paths, so these
              can be missing from them). The header must name this run's final odb, SPEF,
              signoff SDC and last post-PnR STA step, as for item 5. Per corner and direction
              the endpoint count and worst setup and hold slack are reported; a negative slack
              fails, a missing or foreign report is MISSING. Added 2026-11-26 (plan 28.14 (b)).
12 rmii_io    setup and hold slack of the RMII outputs of firmware/rmii_pb.pe (uio_out[0] TX_EN,
              uio_out[1] TXD0, uio_out[2] TXD1) with output delay max 4 + skew and min -(2 + skew) ns to clk (TI DP83848C
              SNLS266E T2.26.2 setup 4 ns, T2.26.3 hold 2 ns; RMII Spec 1.2 7.4), read from
              RUN/rmii_io.rpt (tools/rmii_io.sh; header checked as in item 5). The board skew is an
              assumption (default 1 ns, written in the report); REF_CLK is assumed to be the chip
              clock (one board clock, docs/rmii.md); the Tiny Tapeout clock and output paths in
              front of and behind the block are not in the STA (docs/rmii.md, Limits, the
              unverified risk at 100 Mbit/s). Information only (director decision 2026-11-27):
              status INFO, it never fails the gate; a negative slack is marked NEGATIVE. Added
              2026-11-27 (PAIR_SKEW_def.md 6).
              100 Mbit/s RMII on silicon is not claimed until setup and hold close over PVT with
              the PHY and the board.
13 pair_spec  each pair of PAIRS against its budget (status OPEN; never PASS while a budget is
              open, never a failure). No pair budget is closed yet (board, driver and receiver
              shares missing), so every pair is OPEN with the largest value of item 7. Added
              2026-11-27 (director decision).

Every violator table is counted against the report's own count line (`max slew violation
count N` ...), so an empty table means no violators, not a parser that missed them.

stamp writes RUN/src_tree.txt: the commit of REV (default HEAD) in DIR, the hash of its src
tree, the number of uncommitted paths under src and the date.

verify-src takes the stamp found at PATH or above it (PATH may be the run folder, a file in
it such as final/nl/*.nl.v, or a folder that holds runs/wokwi) or the commit of --src-rev,
and exits 1 unless the src hash equals HEAD:src of DIR and src is clean. A netlist file
outside the stamped run folder (gl/ of a tree whose run sits in runs/wokwi) must also have the md5
of that run's final/nl/<name>.nl.v, else it fails (a netlist of another run is not passed by the
stamp found above it); with no stamp (a clone without the run folder, --src-rev) it must have
the md5 of the netlist in the artifacts.md5 of the run recorded in evidence/ (RUN of
tools/hardening_input_check.py). With
HARD_GATE_ALLOW_SRC_MISMATCH=1 a mismatch only prints a warning (stdout and stderr), exit 0.
"""
import glob
import hashlib
import json
import math
import os
import posixpath
import re
import subprocess
import sys
from collections import Counter, defaultdict
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
STAMP = "src_tree.txt"
OVERRIDE = "HARD_GATE_ALLOW_SRC_MISMATCH"

MACRO_CLK_SLEW = 0.2   # ns, every macro clock pin in every corner (P-2)
SLOW_SETUP_WS = 0.2    # ns, worst setup slack of the slow corner (P-6)
METAL3_MAX_PCT = 60.0  # usage of Metal3, the only horizontal signal layer (P-5); warning only since 2026-11-25
# 0.3 ns came in with 9fb3b36b (2026-11-14, the first hard_gate.py) citing panel round 1 P-10
# (05_REFERENCE/improve_20261114/PANEL_R1.md line 47: "the quantities that bind are the
# half-cycle ports and the pair skew"); neither gives a numeric basis. It is kept as a project
# gate, below the physical limits (PAIR_SKEW_def.md 5.2: SpW tens of ns, USB FS about 2 ns,
# 10BASE-T several ns) and above the H5 pair differences (docs/reset_clock.md: slow TD 0.140,
# USB 0.085 ns).
PAIR_SKEW = 0.3        # ns (P-10)
# Pair sources as Q net prefix[,prefix...][@file of the module]; the same text as
# tools/pair_skew.sh SOURCES. pad_uio is the last output registers of P0 and P1 (pe_pad of
# core 0), pad_p45 those of P4 and P5, through which the Protocol Block drives 10BASE-T TD+ and
# TD- and SpaceWire D and S out (firmware/eth_pb.pe, firmware/spw_pb.pe; since step 4 no unit drives
# uo_out[7:6]).
# uo_out[7:6] has no such pad pair: it is gpo[5:4], two independent GPIO bits
# (src/project.v, assign uo_out), so gpo is not a pair source.
PAIR_SOURCES = (("u_pblock", "u_pblock.@pe_pblock.v"), ("u_pblock1", "u_pblock1.@pe_pblock.v"),
                ("pad_uio", "core_pin_out[0],core_pin_out[1],core_pin_x[0],core_pin_x[1],core_pin_oe[0],core_pin_oe[1]"),
                ("pad_p45", "core_pin_out[4],core_pin_out[5],core_pin_x[4],core_pin_x[5],core_pin_oe[4],core_pin_oe[5]"))
# The Protocol Blocks: a candidate source of a pair only if their registers reach one of its
# ports; with registers but no such path the pair is "protocol source not present" (excluded).
# Since step 4 they reach every pair through the pad registers (pad_uio, pad_p45) and are
# listed only.
PROTOCOL_SOURCES = ("u_pblock", "u_pblock1")
# Unnamed fan-in registers (UN lines, Q net name) known not to be a pair source; empty so far.
PAIR_UN_EXCLUDE = ()
# (pair, port a, port b, candidate sources in order: the dedicated unit of the current RTL
# (90786402), then the source used when it is gone (end of step 4); differential: the two
# lines move opposite, so the pair value is the opposite-polarity one and the same-polarity
# values are listed apart (SpW D/S: one line per bit, all four count); an open assumption on
# the physical side, information only, not a limit (PAIR_SKEW_def.md 5.2)).
# info.yaml pin names. RMII TXD0/TXD1 is not a pair (director decision; item 12). P0/P1 as
# general pins are not a pair. USB: the path goes through u_dly, whose tap paths are false
# paths in the SDC (set_false_path -through *u_byp.dlyb/A1), so this is the skew of the bypass
# path (fine edge off); the tap delay is pe_dly's calibration (u_cal).
PAIRS = (("TD+/TD-", "uio_out[4]", "uio_out[5]", ("pad_p45",), True,
          "OPEN: 10BASE-T zero-crossing +-11 ns is a different quantity from pin arrival (regression metric only)"),
         ("SpW D/S (PB)", "uio_out[4]", "uio_out[5]", ("pad_p45",), False,
          "OPEN: SpW about 34 ns back-computed from ECSS 5.3.7.2 l with Table 5-10 example values (assumed)"),
         ("USB D+/D-", "uio_out[0]", "uio_out[1]", ("pad_uio",), True,
          "OPEN: USB FS pair transition about 1 ns, consecutive about 2 ns (assumed, test reference plane not mapped)"))
RMII_PORTS = ("uio_out[0]", "uio_out[1]", "uio_out[2]")
LEAF = re.compile(r"^clkbuf_leaf_\d+_")
BUF = re.compile(r"_buf_\d+$")

CONFIG_KEYS = re.compile(r"^(PNR_SDC_FILE|SIGNOFF_SDC_FILE|RSZ_DONT_TOUCH_RX|CTS_\w+|\w*REPAIR\w*"
                         r"|\w+_SLACK_MARGIN|\w+_VIOLATION_CORNERS"
                         r"|MANUAL_GLOBAL_PLACEMENTS|VERILOG_DEFINES|PL_SOFT_OBSTRUCTIONS|PL_TARGET_DENSITY_PCT"
                         r"|SYNTH_STRATEGY)$")
SDC_KEYS = ("PNR_SDC_FILE", "SIGNOFF_SDC_FILE")
# Repair margins (slack the repair steps keep above 0): item 1 lists those set below the flow default.
MARGIN_KEYS = re.compile(r"^\w+_SLACK_MARGIN$")
# Values a run holds for the keys above when the config does not set them: LibreLane
# 3.1.0.dev4 defaults with the sg13cmos5l PDK of the dev4 flow (CTS buffers,
# TIMING_VIOLATION_CORNERS), read from the package in 04_LOCAL_FLOW/venv_dev4 and the PDK
# config.tcl in 04_LOCAL_FLOW/pdk_dev4, and equal to run L4d (23b8785) for every key its config
# leaves out. The same reading of venv and pdk gives the former 3.1.0.dev3 table. Keys not
# listed default to null.
# 3.1.0rc1 (the ttihp27a flow since 2026-12-08) gives the same table: the same reading of the
# package in 04_LOCAL_FLOW/venv_rc1 and of config.tcl in 04_LOCAL_FLOW/pdk_rc1 (PDK e73adb40)
# differs from dev4 in no key, and run reh_rc1_Cp_A (02469ed2) holds these values for every
# key its config leaves out. Key-by-key table, the script that writes it and a control:
# evidence/hard_gate_flow_defaults_rc1_20261214.
DEFAULTS_VERSION = "3.1.0.dev4"
DEFAULTS_VERSIONS = (DEFAULTS_VERSION, "3.1.0rc1")
FLOW_DEFAULTS = {
    "CTS_APPLY_NDR": "half", "CTS_CLK_MAX_WIRE_LENGTH": 0, "CTS_DISABLE_POST_PROCESSING": False,
    "CTS_CLK_BUFFERS": ["sg13cmos5l_buf_8", "sg13cmos5l_buf_4", "sg13cmos5l_buf_2"],
    "CTS_DISTANCE_BETWEEN_BUFFERS": 0, "CTS_ROOT_BUFFER": "sg13cmos5l_buf_16",
    "CTS_SINK_CLUSTERING_ENABLE": True, "SYNTH_STRATEGY": "DELAY 4",
    "DESIGN_REPAIR_BUFFER_INPUT_PORTS": True, "DESIGN_REPAIR_BUFFER_OUTPUT_PORTS": True,
    "DESIGN_REPAIR_MAX_CAP_PCT": 20, "DESIGN_REPAIR_MAX_SLEW_PCT": 20, "DESIGN_REPAIR_MAX_WIRE_LENGTH": 0,
    "DESIGN_REPAIR_MAX_UTILIZATION": 0, "DESIGN_REPAIR_PRE_PLACEMENT": False,
    "DESIGN_REPAIR_REMOVE_BUFFERS": False, "DESIGN_REPAIR_TIE_FANOUT": True,
    "DESIGN_REPAIR_TIE_SEPARATION": False,
    "DRT_ANTENNA_REPAIR_DIODE_ONLY": False, "DRT_ANTENNA_REPAIR_ITERS": 3,
    "DRT_ANTENNA_REPAIR_JUMPER_ONLY": False, "DRT_ANTENNA_REPAIR_MARGIN": 10,
    "GRT_ANTENNA_REPAIR_DIODE_ONLY": False, "GRT_ANTENNA_REPAIR_ITERS": 3,
    "GRT_ANTENNA_REPAIR_JUMPER_ONLY": False, "GRT_ANTENNA_REPAIR_MARGIN": 10,
    "GRT_DESIGN_REPAIR_MAX_CAP_PCT": 10, "GRT_DESIGN_REPAIR_MAX_SLEW_PCT": 10,
    "GRT_DESIGN_REPAIR_MAX_UTILIZATION": 0,
    "GRT_DESIGN_REPAIR_MAX_WIRE_LENGTH": 0, "GRT_DESIGN_REPAIR_RUN_GRT": True,
    "GRT_RESIZER_HOLD_SLACK_MARGIN": 0.05, "GRT_RESIZER_SETUP_SLACK_MARGIN": 0.025,
    "PL_RESIZER_HOLD_SLACK_MARGIN": 0.1, "PL_RESIZER_SETUP_SLACK_MARGIN": 0.05,
    "RSZ_DONT_TOUCH_RX": "$^", "RUN_ANTENNA_REPAIR": True, "RUN_POST_GPL_DESIGN_REPAIR": True,
    "RUN_POST_GRT_DESIGN_REPAIR": False,
    "TIMING_VIOLATION_CORNERS": ["*"], "HOLD_VIOLATION_CORNERS": ["*"],
    "MAX_SLEW_VIOLATION_CORNERS": [""], "MAX_CAP_VIOLATION_CORNERS": [""],
}


class GitError(Exception):
    pass


def git(tree, *args):
    r = subprocess.run(["git", "-C", tree] + list(args), capture_output=True, text=True)
    if r.returncode:
        raise GitError(f"git {' '.join(args)} in {tree}: {r.stderr.strip()}")
    return r.stdout


def rev_src(tree, rev):
    """(commit, hash of its src tree) of rev in the repository of tree."""
    commit = git(tree, "rev-parse", "--verify", rev + "^{commit}").strip()
    return commit, git(tree, "rev-parse", commit + ":src").strip()


def src_changes(tree):
    return [l for l in git(tree, "status", "--porcelain", "--", "src").splitlines() if l]


class Item:
    def __init__(self, n, name):
        self.n, self.name, self.summary = n, name, ""
        self.bad, self.missing, self.lines, self.data = [], [], [], {}
        self.info_only = False   # INFO: printed, never fails the gate (item 12)
        self.open_only = False   # OPEN: a budget not closed, never PASS, never fails the gate (item 13)
        self.alarms = []         # ALARM: a regression alarm, does not fail the gate (item 7)

    def info(self, s):
        self.lines.append("    " + s)

    def fail(self, s):
        self.bad.append(s)
        self.lines.append("    FAIL " + s)

    def alarm(self, s):
        self.alarms.append(s)
        self.lines.append("    ALARM " + s)

    def miss(self, s):
        self.missing.append(s)
        self.lines.append("    MISSING " + s)

    @property
    def status(self):
        if self.info_only:
            return "INFO"
        if self.open_only:
            return "OPEN"
        return "MISSING" if self.missing else "FAIL" if self.bad else "ALARM" if self.alarms else "PASS"

    def text(self):
        head = self.missing[0] if self.missing else self.summary or (self.bad or ["ok"])[0]
        return "\n".join([f"[{self.n}] {self.name:<9} {self.status:<7} {head}"] + self.lines)


# ----------------------------------------------------------------------------- run reports
PIN = re.compile(r"^\s*(?:\d+\s+-?[\d.]+\s+)?(-?[\d.]+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+[\^v]\s+(\S+)")
EDGE = re.compile(r"^\s*-?[\d.]+\s+(-?[\d.]+)\s+clock \S+ \((?:rise|fall) edge\)")
# the slack column can be empty (seen for a fanout of 9 against 8)
ROW = re.compile(r"^(\S+)\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(?:(-?[\d.]+)\s+)?\(VIOLATED\)")
SECTIONS = {"max slew": "slew", "max capacitance": "cap", "max fanout": "fanout"}
COUNT = re.compile(r"^max (slew|fanout|cap) violation count (\d+)")
GRT = re.compile(r"^(\w+)\s+(\d+)\s+(\d+)\s+([\d.]+)%\s+(\d+)\s*/\s*(\d+)\s*/\s*(\d+)")


def read_paths(fn):
    """Paths of an OpenSTA report_checks file: start, end, slack, arrival, the clock pin of
    the startpoint and of the endpoint (pin, slew, latency from its clock edge), the last
    pin of the data path."""
    out, p = [], None
    for line in open(fn):
        if line.startswith("Startpoint: "):
            p = {"start": line.split()[1], "edges": [], "arrival": None, "lclk": None, "cclk": None,
                 "last": None}
        elif p is None:
            continue
        elif line.startswith("Endpoint: "):
            p["end"] = line.split()[1]
        elif EDGE.match(line):
            p["edges"].append(float(EDGE.match(line).group(1)))
        elif PIN.match(line):
            slew, _, t, pin = PIN.match(line).groups()
            side = len(p["edges"])
            if side == 1:
                p["last"] = pin
                if p["lclk"] is None and pin.startswith(p["start"] + "/"):
                    p["lclk"] = (pin, float(slew), float(t) - p["edges"][0])
            elif side == 2 and p["cclk"] is None and pin.startswith(p["end"] + "/"):
                p["cclk"] = (pin, float(slew), float(t) - p["edges"][1])
        elif line.rstrip().endswith("data arrival time") and p["arrival"] is None:
            p["arrival"] = float(line.split()[0])
        elif "slack (" in line:
            p["slack"] = float(line.split()[0])
            out.append(p)
            p = None
    return out


def read_checks(fn):
    """Violator tables {slew|cap|fanout: [(pin, limit, value, slack)]} and count lines."""
    rows, counts, sec = defaultdict(list), {}, None
    for line in open(fn):
        s = line.strip()
        if s in SECTIONS:
            sec = SECTIONS[s]
        elif s.startswith("==="):
            sec = None
        elif COUNT.match(s):
            counts[COUNT.match(s).group(1)] = int(COUNT.match(s).group(2))
        elif sec and ROW.match(s):
            pin, limit, value, slack = ROW.match(s).groups()
            slack = float(limit) - float(value) if slack is None else float(slack)
            rows[sec].append((pin, float(limit), float(value), slack))
    return rows, counts


def read_clock_rpt(fn):
    """rise -> rise block of report_clock_latency: (min pin, min, max pin, max, skew)."""
    lines = open(fn).read().splitlines()
    i = lines.index("rise -> rise")
    lat = [l.split() for l in lines[i:i + 12] if "network latency" in l]
    skew = next(float(l.split()[0]) for l in lines[i:i + 12] if l.strip().endswith(" skew"))
    return lat[0][-1], float(lat[0][0]), lat[1][-1], float(lat[1][0]), skew


def read_ws(fn):
    m = re.search(r":\s*(-?[\d.eE+-]+)\s*$", open(fn).read().strip())
    return float(m.group(1)) if m else None


def read_netlist(fn):
    """{instance: (cell, {pin: [nets]})} of a flat Verilog netlist; names without escape."""
    txt = open(fn).read()
    out = {}
    for cell, name, body in re.findall(r"^\s*(\w+)\s+(\\\S+|\w+)\s*\((.*?)\);", txt, re.M | re.S):
        if cell in ("module", "input", "output", "inout", "wire", "assign"):
            continue
        pins = {}
        for pin, net in re.findall(r"\.(\w+)\s*\(\s*(\{[^}]*\}|[^()]*?)\s*\)", body, re.S):
            nets = net[1:-1].split(",") if net.startswith("{") else [net]
            pins[pin] = [n.strip().lstrip("\\") for n in nets]
        out[name.lstrip("\\")] = (cell, pins)
    return out


class Run:
    def __init__(self, path):
        self.path = os.path.abspath(path)
        f = os.path.join(self.path, "resolved.json")
        self.resolved = json.load(open(f)) if os.path.isfile(f) else None
        self.macros = sorted(i for m in (self.resolved or {}).get("MACROS", {}).values()
                             for i in m.get("instances", {}))
        sta = self.steps("openroad-stapostpnr")
        self.sta = sta[-1] if sta else None
        self.corners = sorted(os.path.basename(d) for d in glob.glob(os.path.join(self.sta or "/-", "*"))
                              if os.path.isfile(os.path.join(d, "checks.rpt")))
        self._cache = {}

    def steps(self, name):
        """Step folders whose name (after the number) starts with name, in flow order."""
        ds = [d for d in glob.glob(os.path.join(self.path, "[0-9]*-" + name + "*")) if os.path.isdir(d)]
        return sorted(ds, key=lambda d: int(os.path.basename(d).split("-")[0]))

    def report(self, corner, name):
        f = os.path.join(self.sta, corner, name)
        return f if os.path.isfile(f) else None

    def paths(self, corner, name):
        key = (corner, name)
        if key not in self._cache:
            f = self.report(corner, name)
            self._cache[key] = read_paths(f) if f else None
        return self._cache[key]

    def macro_clk(self):
        """({corner: {pin: slew}}, [warning counts], None) of RUN/macro_clk.rpt, or (None, None, why
        it is not used). The header must name this run's final odb, final SPEF, signoff SDC (sha256)
        and last post-PnR STA step; every MCLK value must be finite and positive with a clock at
        the pin, each (corner, pin) once. Any other line or value rejects the whole file."""
        f = os.path.join(self.path, "macro_clk.rpt")
        if not os.path.isfile(f):
            return None, None, f"no {f}"

        def sha(path):
            return hashlib.sha256(open(path, "rb").read()).hexdigest() if path and os.path.isfile(path) else None
        odb = sorted(glob.glob(os.path.join(self.path, "final", "odb", "*.odb")))
        spef = sorted(glob.glob(os.path.join(self.path, "final", "spef", "nom", "*.spef")))
        want = {"ODB": sha(odb[0]) if odb else None, "SPEF": sha(spef[0]) if spef else None,
                "SDC": sha((self.resolved or {}).get("SIGNOFF_SDC_FILE")),
                "STA": os.path.basename(self.sta) if self.sta else None}
        got, out, warn = {}, defaultdict(dict), []
        for n, line in enumerate(open(f).read().splitlines(), 1):
            w = line.split()
            if len(w) >= 2 and w[0] in want and w[0] not in got:
                got[w[0]] = w[1]
            elif len(w) == 3 and w[0] == "WARN" and w[2].isdigit():
                warn.append(f"{w[1]} {w[2]}")
            elif len(w) == 5 and w[0] == "MCLK":
                try:
                    v = float(w[3])
                except ValueError:
                    return None, None, f"{f}:{n}: slew {w[3]!r} is not a number"
                if not (math.isfinite(v) and v > 0):
                    return None, None, f"{f}:{n}: slew {w[3]} is not finite and positive"
                if w[4] == "-":
                    return None, None, f"{f}:{n}: no clock at {w[2]}"
                if w[2] in out[w[1]]:
                    return None, None, f"{f}:{n}: {w[1]} {w[2]} appears twice"
                out[w[1]][w[2]] = v
            else:
                return None, None, f"{f}:{n}: unexpected line {line[:60]!r}"
        for k, h in want.items():
            if h is None or got.get(k) != h:
                return None, None, f"{f}: {k} {str(got.get(k))[:16]} is not this run's {str(h)[:16]}"
        return out, warn, None

    def half_cycle(self):
        """([(corner, dir, check, count, worst or None)], None) of RUN/half_cycle.rpt, or (None, why
        it is not used); the header is checked as in macro_clk."""
        f = os.path.join(self.path, "half_cycle.rpt")
        if not os.path.isfile(f):
            return None, f"no {f} (run tools/half_cycle_paths.sh first)"

        def sha(path):
            return hashlib.sha256(open(path, "rb").read()).hexdigest() if path and os.path.isfile(path) else None
        odb = sorted(glob.glob(os.path.join(self.path, "final", "odb", "*.odb")))
        spef = sorted(glob.glob(os.path.join(self.path, "final", "spef", "nom", "*.spef")))
        want = {"ODB": sha(odb[0]) if odb else None, "SPEF": sha(spef[0]) if spef else None,
                "SDC": sha((self.resolved or {}).get("SIGNOFF_SDC_FILE")),
                "STA": os.path.basename(self.sta) if self.sta else None}
        got, rows = {}, []
        for n, line in enumerate(open(f).read().splitlines(), 1):
            w = line.split()
            if len(w) >= 2 and w[0] in want and w[0] not in got:
                got[w[0]] = w[1]
            elif len(w) == 3 and w[0] == "WARN":
                continue
            elif len(w) == 6 and w[0] == "HC" and w[2] in ("rf", "fr") and w[3] in ("max", "min") and w[4].isdigit():
                try:
                    v = None if w[5] == "-" else float(w[5])
                except ValueError:
                    return None, f"{f}:{n}: slack {w[5]!r} is not a number"
                rows.append((w[1], w[2], w[3], int(w[4]), v))
            else:
                return None, f"{f}:{n}: unexpected line {line[:60]!r}"
        for k, h in want.items():
            if h is None or got.get(k) != h:
                return None, f"{f}: {k} {str(got.get(k))[:16]} is not this run's {str(h)[:16]}"
        if not rows:
            return None, f"{f}: no HC line"
        return rows, None

    def bound_lines(self, name, extra):
        """(lines after the header, None) of RUN/name, or (None, why it is not used). The header
        must name this run's final odb, SPEF, signoff SDC (sha256) and last post-PnR STA step, as
        for macro_clk; extra {key: value} are further header lines that must match exactly (the
        rest of the line after the key)."""
        f = os.path.join(self.path, name)
        if not os.path.isfile(f):
            return None, f"no {f}"

        def sha(path):
            return hashlib.sha256(open(path, "rb").read()).hexdigest() if path and os.path.isfile(path) else None
        odb = sorted(glob.glob(os.path.join(self.path, "final", "odb", "*.odb")))
        spef = sorted(glob.glob(os.path.join(self.path, "final", "spef", "nom", "*.spef")))
        want = {"ODB": sha(odb[0]) if odb else None, "SPEF": sha(spef[0]) if spef else None,
                "SDC": sha((self.resolved or {}).get("SIGNOFF_SDC_FILE")),
                "STA": os.path.basename(self.sta) if self.sta else None}
        got, body, head = {}, [], {}
        for n, line in enumerate(open(f).read().splitlines(), 1):
            w = line.split(None, 1)
            if len(w) == 2 and w[0] in want and w[0] not in got:
                got[w[0]] = w[1].split()[0]
            elif len(w) == 2 and w[0] in extra and w[0] not in head:
                head[w[0]] = w[1]
            else:
                body.append((n, line.split()))
        for k, h in want.items():
            if h is None or got.get(k) != h:
                return None, f"{f}: {k} {str(got.get(k))[:16]} is not this run's {str(h)[:16]}"
        for k, v in extra.items():
            if v is not None and head.get(k) != v:
                return None, f"{f}: {k} {head.get(k)!r} is not {v!r}"
        return (f, head, body), None

    def pair_skew(self):
        """({"file": [...], "src": {(corner, source): (rise, fall)}, "ps": {(corner, source,
        edge, port, rise|fall, max|min): (arrival or None, startpoint, Q net)}, "un": [(corner,
        port, register, Q net)]}, None) of RUN/pair_skew.rpt, or (None, why)."""
        rep, why = self.bound_lines("pair_skew.rpt", {"SOURCES": ";".join(f"{k}={v}" for k, v in PAIR_SOURCES),
                                                     "PORTS": None})
        if rep is None:
            return None, why + ("" if os.path.isfile(os.path.join(self.path, "pair_skew.rpt"))
                                else " (run tools/pair_skew.sh first; the max.rpt method was dropped 2026-11-27)")
        f, head, body = rep
        out = {"file": [], "src": {}, "ps": {}, "un": []}
        for n, w in body:
            try:
                if w[0] == "FILE" and len(w) == 5:
                    out["file"].append(" ".join(w[1:]))
                elif w[0] == "MULTI" and len(w) == 2 and w[1].isdigit():
                    out["file"].append(f"{w[1]} registers with a src of more than one file, in no source")
                elif w[0] == "SRC" and len(w) == 5:
                    out["src"][(w[1], w[2])] = (int(w[3]), int(w[4]))
                elif w[0] == "PS" and len(w) == 10 and w[3] in "rf" and w[5] in ("rise", "fall") \
                        and w[6] in ("max", "min"):
                    v = None if w[7] == "-" else float(w[7])
                    if v is not None and not math.isfinite(v):
                        raise ValueError
                    key = tuple(w[1:7])
                    if key in out["ps"]:
                        return None, f"{f}:{n}: {' '.join(key)} appears twice"
                    out["ps"][key] = (v, w[8], w[9])
                elif w[0] == "UN" and len(w) == 5:
                    out["un"].append(tuple(w[1:]))
                elif not (w[0] == "WARN" and len(w) == 3):
                    raise ValueError
            except ValueError:
                return None, f"{f}:{n}: unexpected line {' '.join(w)[:60]!r}"
        ports = head["PORTS"].split(",")
        for _, a, b, _, _, _ in PAIRS:
            if a not in ports or b not in ports:
                return None, f"{f}: PORTS {head['PORTS']} lacks {a} or {b}"
        return out, None

    def rmii_io(self):
        """({(corner, port, max|min): (slack or None, arrival, startpoint, Q net)}, header, None) of
        RUN/rmii_io.rpt, or (None, None, why)."""
        rep, why = self.bound_lines("rmii_io.rpt", {"PORTS": ",".join(RMII_PORTS), "BOARD_SKEW": None,
                                                   "OUTPUT_DELAY": None})
        if rep is None:
            return None, None, why + ("" if os.path.isfile(os.path.join(self.path, "rmii_io.rpt"))
                                      else " (run tools/rmii_io.sh first)")
        f, head, body = rep
        out = {}
        for n, w in body:
            try:
                if w[0] == "RIO" and len(w) == 8 and w[3] in ("max", "min"):
                    v = None if w[4] == "-" else float(w[4])
                    if (v is not None and not math.isfinite(v)) or tuple(w[1:4]) in out:
                        raise ValueError
                    out[tuple(w[1:4])] = (v, w[5], w[6], w[7])
                elif not (w[0] == "WARN" and len(w) == 3):
                    raise ValueError
            except ValueError:
                return None, None, f"{f}:{n}: unexpected or repeated line {' '.join(w)[:60]!r}"
        return out, head, None

    def netlist(self):
        """(file, {instance: (cell, {pin: [nets]})}, {net: [(instance, pin)]}) of final/nl."""
        if "nl" not in self._cache:
            fs = sorted(glob.glob(os.path.join(self.path, "final", "nl", "*.nl.v")))
            nl, by_net = (read_netlist(fs[0]) if fs else None), defaultdict(list)
            for name, (cell, pins) in (nl or {}).items():
                for p, nets in pins.items():
                    for net in nets:
                        by_net[net].append((name, p))
            self._cache["nl"] = (fs[0] if fs else None, nl, by_net)
        return self._cache["nl"]


# ----------------------------------------------------------------------------- 1 config
def norm(v):
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (int, float)):
        return float(v)
    if isinstance(v, list):
        return tuple(norm(x) for x in v)
    if isinstance(v, dict):  # resolved.json adds null fields (e.g. "array": null) to placement entries
        return tuple(sorted((k, norm(x)) for k, x in v.items() if x is not None))
    return v


def split_list(v):
    """A string the config gives for a list variable, split as LibreLane resolves it
    (librelane/config/variable.py: on ',' if present, else ';', else whitespace; a
    trailing empty item dropped). Any other value is returned as it is."""
    if not isinstance(v, str):
        return v
    out = v.split(",") if "," in v else v.split(";") if ";" in v else v.split()
    if out and out[-1] == "":
        out.pop()
    return out


def sdc_side(path):
    """(name, sha256 or None) of an SDC file on disk."""
    if not path:
        return None, None
    data = open(path, "rb").read() if os.path.isfile(path) else None
    return os.path.basename(path), hashlib.sha256(data).hexdigest() if data is not None else None


def check_config(run, tree):
    it = Item(1, "config")
    if run.resolved is None:
        it.miss(f"no resolved.json in {run.path}")
        return it
    try:
        cfg = json.loads(git(tree, "show", "HEAD:src/config.json"))
    except (GitError, ValueError) as e:
        it.miss(f"committed src/config.json of {tree}: {e}")
        return it
    version = (run.resolved.get("meta") or {}).get("librelane_version")
    if version not in DEFAULTS_VERSIONS:
        it.fail(f"run made by LibreLane {version}, FLOW_DEFAULTS is for {', '.join(DEFAULTS_VERSIONS)}: "
                "keys the config leaves out cannot be judged")
    keys = sorted(k for k in set(run.resolved) | set(cfg) if CONFIG_KEYS.match(k))
    diff = 0
    for k in keys:
        got = run.resolved.get(k)
        src = "config" if k in cfg else "flow default"
        want = cfg[k] if k in cfg else FLOW_DEFAULTS.get(k)
        if k in SDC_KEYS:
            if isinstance(want, str) and want.startswith("dir::"):
                rel = posixpath.normpath(posixpath.join("src", want[5:]))
                try:
                    data = git(tree, "show", "HEAD:" + rel).encode()
                    w = (posixpath.basename(rel), hashlib.sha256(data).hexdigest())
                except GitError:
                    w = (posixpath.basename(rel), None)
                shown_want = f"{want} -> {rel}"
            else:
                w, shown_want = sdc_side(want), want
            g = sdc_side(got)
            same = g[0] == w[0] and (g[1] == w[1] or g[1] is None)
            note = ", run file not on disk: name only" if got and g[1] is None else ""
            line = (f"{k}: run {got} (sha256 {str(g[1])[:12]}), {src} {shown_want} "
                    f"(sha256 {str(w[1])[:12]}){note}")
        else:
            same = norm(got) == norm(split_list(want) if isinstance(got, list) else want)
            line = f"{k}: run {got!r}, {src} {want!r}"
        if same:
            if k in SDC_KEYS:
                it.info("same " + line)
        else:
            diff += 1
            it.fail(line)
    # meta.flow and meta.substituting_steps change the step list itself; compared as JSON
    # (a substitution to null removes a step, so None values must not be dropped).
    for k in ("flow", "substituting_steps"):
        got = (run.resolved.get("meta") or {}).get(k)
        want = (cfg.get("meta") or {}).get(k)
        line = f"meta.{k}: run {json.dumps(got)}, config {json.dumps(want)}"
        if json.dumps(got, sort_keys=True) != json.dumps(want, sort_keys=True):
            diff += 1
            it.fail(line)
        elif got is not None:
            it.info("same " + line)
    # Information only (no effect on PASS/FAIL): a repair margin the config sets below the
    # flow default keeps less slack than LibreLane would, and the comparison with the
    # committed config above cannot show that.
    below = []
    for k in keys:
        got, d = run.resolved.get(k), FLOW_DEFAULTS.get(k)
        if (k in cfg and MARGIN_KEYS.match(k) and isinstance(got, (int, float))
                and not isinstance(got, bool) and isinstance(d, (int, float)) and got < d):
            below.append(k)
            it.info(f"below flow default: {k} {got} (default {d})")
    it.summary = f"{len(keys)} keys and meta compared with {tree}/src/config.json (HEAD), {diff} differ"
    if below:
        it.summary += f", {len(below)} margin below flow default"
    it.data = {"keys": len(keys), "differ": diff, "below_default": below}
    return it


# ----------------------------------------------------------------------------- 2 source
def read_stamp(fn):
    out = {}
    for line in open(fn):
        if ":" in line and not line.startswith("#"):
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return out


def find_stamp(path):
    d = os.path.abspath(path if os.path.isdir(path) else os.path.dirname(path))
    while True:
        for c in (os.path.join(d, STAMP), os.path.join(d, "runs", "wokwi", STAMP)):
            if os.path.isfile(c):
                return c
        if os.path.dirname(d) == d:
            return None
        d = os.path.dirname(d)


def check_source(n, stamp_file, tree, src_rev):
    it = Item(n, "source")
    want = []
    try:
        if stamp_file:
            st = read_stamp(stamp_file)
            it.info(f"stamp {stamp_file}: commit {st.get('commit', '?')[:12]}, src "
                    f"{st.get('src_tree', '?')[:12]}, {st.get('src_dirty', '?')} uncommitted paths "
                    f"under src, {st.get('date', '?')}")
            want.append(("stamp", st.get("src_tree")))
            if st.get("src_dirty") != "0":
                it.fail("src had uncommitted changes when the run was stamped")
        if src_rev:
            commit, tree_hash = rev_src(tree, src_rev)
            it.info(f"--src-rev {src_rev}: commit {commit[:12]}, src {tree_hash[:12]}")
            want.append(("--src-rev " + src_rev, tree_hash))
        if not want:
            it.miss(f"no {STAMP} for this run and no --src-rev")
            return it
        head, cur = rev_src(tree, "HEAD")
        changes = src_changes(tree)
    except GitError as e:
        it.miss(str(e))
        return it
    it.info(f"tree {tree}: HEAD {head[:12]}, src {cur[:12]}, {len(changes)} uncommitted paths under src")
    for what, h in want:
        if h != cur:
            it.fail(f"{what} src {str(h)[:12]} is not HEAD:src {cur[:12]} of {tree}")
    if changes:
        it.fail(f"src of {tree} has uncommitted changes: {', '.join(c[3:] for c in changes[:5])}")
    it.summary = f"run src {str(want[0][1])[:12]} vs HEAD:src {cur[:12]}"
    it.data = {"run_src": want[0][1], "tree_src": cur, "tree_head": head}
    return it


# ----------------------------------------------------------------------------- 3, 4 checks.rpt
def trace_to_macros(nl, by_net, macros, driver):
    """Follow the net of driver pin inst/PIN through buffer cells (*_buf_N, pins A and X; the
    delay cells of the lines are not followed): (macro pins, buffers, other loads)."""
    inst, pin = driver.rsplit("/", 1)
    if inst not in nl or pin not in nl[inst][1]:
        return None
    hits, ends, bufs = [], [], 0
    todo, seen = [(inst, pin)], set()
    while todo:
        i, p = todo.pop()
        for net in nl[i][1][p]:
            for j, q in by_net[net]:
                if j == i or (j, q) in seen:
                    continue
                seen.add((j, q))
                if j in macros:
                    hits.append(f"{j}/{q}")
                elif BUF.search(nl[j][0]) and set(nl[j][1]) == {"A", "X"} and q == "A":
                    bufs += 1
                    todo.append((j, "X"))
                else:
                    ends.append(f"{j}/{q}")
    return hits, bufs, ends


def corner_tables(run, it):
    """{corner: (rows, counts)} with the count cross-check; MISSING for an absent file."""
    out = {}
    if not run.corners:
        it.miss(f"no post-PnR STA corner with checks.rpt under {run.path}")
    for c in run.corners:
        rows, counts = read_checks(run.report(c, "checks.rpt"))
        for sec in ("slew", "cap", "fanout"):
            if sec not in counts:
                it.miss(f"{c}: no 'max {sec} violation count' line in checks.rpt")
            elif counts[sec] != len(rows[sec]):
                it.fail(f"{c}: parsed {len(rows[sec])} max {sec} rows, report count says {counts[sec]}")
        out[c] = (rows, counts)
    return out


def check_sram_pins(run, tables):
    it = Item(3, "sram_pins")
    if not run.macros:
        it.miss("no MACROS instances in resolved.json")
        return it
    nl_file, nl, by_net = run.netlist()
    hits = 0
    for c, (rows, counts) in tables.items():
        it.info(f"{c}: max slew {len(rows['slew'])} rows (count line {counts.get('slew')}), "
                f"max cap {len(rows['cap'])} rows (count line {counts.get('cap')})")
        for sec, unit in (("slew", "ns"), ("cap", "pF")):
            for pin, limit, value, slack in rows[sec]:
                what = f"{c} max {sec} {pin} {value:.6f} {unit} (limit {limit:.6f}, slack {slack:.6f})"
                if pin.rsplit("/", 1)[0] in run.macros:
                    hits += 1
                    it.fail(what)
                elif sec == "slew":
                    it.info("not a macro pin: " + what)
                else:
                    t = trace_to_macros(nl, by_net, set(run.macros), pin) if nl else None
                    if t is None:
                        it.info(f"not a macro pin: {what}; not traced ({'no' if not nl else 'pin not in'} netlist)")
                    else:
                        reach = ", ".join(t[0]) if t[0] else "no macro pin"
                        it.info(f"not a macro pin: {what}; through {t[1]} buffers its net reaches "
                                f"{reach}, ends at {', '.join(t[2][:4])}{' ...' if len(t[2]) > 4 else ''}")
    it.summary = f"{hits} macro pin violations in {len(tables)} corners ({len(run.macros)} macros)"
    it.data = {"macro_pin_violations": hits}
    return it


def check_fanout(tables):
    it = Item(4, "fanout")
    other_n = 0
    it.info(f"{'corner':<22} {'leaf':>5} {'other':>5}  limit  fanout x count")
    for c, (rows, _) in tables.items():
        leaf = [r for r in rows["fanout"] if LEAF.match(r[0])]
        other = [r for r in rows["fanout"] if not LEAF.match(r[0])]
        dist = " ".join(f"{int(v)}x{n}" for v, n in sorted(Counter(r[2] for r in leaf).items()))
        limits = ",".join(sorted({f"{r[1]:g}" for r in rows["fanout"]}))
        it.info(f"{c:<22} {len(leaf):>5} {len(other):>5}  {limits:>5}  {dist}")
        it.data[c] = {"leaf": len(leaf), "other": len(other)}
        for pin, limit, value, slack in other:
            other_n += 1
            it.fail(f"{c} {pin} fanout {value:g} (limit {limit:g})")
    it.summary = (f"clock leaf buffers {'/'.join(str(it.data[c]['leaf']) for c in tables)}, "
                  f"other {other_n} ({', '.join(tables)})")
    return it


# ----------------------------------------------------------------------------- 5 clock
def check_clock(run):
    it = Item(5, "clock")
    ndr = 0
    for f in sorted(glob.glob(os.path.join(run.path, "*", "*.log"))):
        nets = [line.split(":")[-1].strip() for line in open(f, errors="replace") if "GRT-0273" in line]
        if nets:
            ndr += len(nets)
            it.fail(f"GRT-0273 (NDR dropped) x{len(nets)} in {os.path.basename(os.path.dirname(f))}, "
                    f"clock nets {', '.join(dict.fromkeys(nets))}")
    if not ndr:
        it.info("no GRT-0273 in any step log")
    it.summary = f"{ndr} GRT-0273"
    if not run.macros or not run.corners:
        it.miss("no MACROS in resolved.json or no post-PnR STA corners")
        return it
    nl_file, nl, by_net = run.netlist()
    clk_pins, tied = [], []
    if nl is None:
        it.miss(f"no netlist in {run.path}/final/nl (needed to tell a tied A_BIST_CLK); A_CLK only")
        clk_pins = [m + "/A_CLK" for m in run.macros]
    for m in run.macros if nl else []:
        if m not in nl:
            it.miss(f"macro {m} not in {nl_file}")
            continue
        for p in ("A_CLK", "A_BIST_CLK"):
            nets = nl[m][1].get(p)
            if not nets:
                continue
            ties = [i for i, q in by_net[nets[0]] if "tie" in nl[i][0]]
            if p == "A_BIST_CLK" and not ties:
                # BIST mux held off (A_BIST_EN on a tie cell): A_BIST_CLK clocks nothing
                en = nl[m][1].get("A_BIST_EN")
                ties = [i for i, q in by_net[en[0]] if "tie" in nl[i][0]] if en else []
            (tied if ties else clk_pins).append(f"{m}/{p}")
    it.info(f"{len(clk_pins)} macro clock pins; tied, not checked: {', '.join(tied) or 'none'}")
    worst_slew, slow_ws = 0.0, None
    direct, warn, why = run.macro_clk()
    if direct is not None:
        # the direct value must not read below the slew STA reports for the same pin (1 ps)
        for c in run.corners:
            for p in (run.paths(c, "max.rpt") or []) + (run.paths(c, "min.rpt") or []):
                for k in ("lclk", "cclk"):
                    if p[k] and p[k][0] in direct.get(c, {}) and direct[c][p[k][0]] < p[k][1] - 0.001:
                        why = (f"{c} {p[k][0]}: macro_clk.rpt {direct[c][p[k][0]]:.4f} below "
                               f"the report slew {p[k][1]:.4f} ns")
                        direct = None
                        break
                if direct is None:
                    break
            if direct is None:
                break
    if direct is None:
        it.info(f"direct macro clock pin slew not used: {why}")
    else:
        it.info(f"direct macro clock pin slew from macro_clk.rpt, OpenROAD warnings per corner: {', '.join(warn)}")
    only_direct = 0
    for c in run.corners:
        mx, mn = run.paths(c, "max.rpt"), run.paths(c, "min.rpt")
        if not mx or not mn:
            it.miss(f"{c}: max.rpt or min.rpt missing or without paths")
            continue
        seen = defaultdict(list)
        for p in mx + mn:
            for k in ("lclk", "cclk"):
                if p[k]:
                    seen[p[k][0]].append(p[k])
        slews, src = {}, {}
        for pin in clk_pins:
            got = [s for _, s, _ in seen.get(pin, [])]
            if direct is not None and pin in direct.get(c, {}):
                got.append(direct[c][pin])
            if not got:
                it.miss(f"{c}: no path through {pin} in max.rpt or min.rpt"
                        + ("" if direct is None else " and no line in macro_clk.rpt"))
                continue
            slews[pin] = max(got)
            if not seen.get(pin):
                only_direct += 1
                src[pin] = " (direct only)"
            worst_slew = max(worst_slew, slews[pin])
            if slews[pin] >= MACRO_CLK_SLEW:
                it.fail(f"{c} {pin} slew {slews[pin]:.4f} ns (gate below {MACRO_CLK_SLEW} ns)")
        it.info(f"{c} macro clock pin slew (ns): "
                + ", ".join(f"{p.replace('.u_sram', '').replace('/A_', ' ')} {s:.4f}{src.get(p, '')}"
                           for p, s in slews.items()))
        # latency: latest register clock pin against earliest macro clock pin
        mlat = {pin: min(l for _, _, l in v) for pin, v in seen.items() if pin in clk_pins}
        rlat = {pin: max(l for _, _, l in v) for pin, v in seen.items()
                if pin.rsplit("/", 1)[0] not in run.macros}
        crpt = run.report(c, "clock.rpt")
        line = ""
        try:
            p0, l0, p1, l1, skew = read_clock_rpt(crpt) if crpt else (None,) * 5
        except (ValueError, IndexError, StopIteration):
            crpt = None
        if crpt:
            if p0 in clk_pins:
                mlat[p0] = min(mlat.get(p0, l0), l0)
            if p1.rsplit("/", 1)[0] not in run.macros:
                rlat[p1] = max(rlat.get(p1, l1), l1)
            line = f"; clock.rpt rise->rise earliest {p0} {l0:.6f}, latest {p1} {l1:.6f}, skew {skew:.6f}"
        else:
            it.miss(f"{c}: clock.rpt missing or without a rise -> rise latency block")
        if mlat and rlat:
            em = min(mlat, key=mlat.get)
            lr = max(rlat, key=rlat.get)
            d = rlat[lr] - mlat[em]
            it.info(f"{c} latency: macro clock pins {min(mlat.values()):.6f}..{max(mlat.values()):.6f} ns, "
                    f"latest register {lr} {rlat[lr]:.6f}, minus earliest macro {em} {mlat[em]:.6f} = "
                    f"{d:.6f} ns{line}")
            it.data.setdefault(c, {})["macro_reg_latency_diff"] = round(d, 6)
        # worst setup path skew
        w = min(mx, key=lambda p: p["slack"])
        if w["lclk"] and w["cclk"]:
            sk = w["lclk"][2] - w["cclk"][2]
            it.info(f"{c} worst setup path {w['start']} -> {w['last']}: slack {w['slack']:.6f}, "
                    f"launch clock {w['lclk'][2]:.6f} - capture clock {w['cclk'][2]:.6f} = skew {sk:.6f} ns")
            it.data.setdefault(c, {})["worst_path_skew"] = round(sk, 6)
        # u_prog address paths
        for m in [m for m in run.macros if m.startswith("u_prog")]:
            r = []
            for kind, ps in (("setup", mx), ("hold", mn)):
                a = [p for p in ps if (p["last"] or "").startswith(m + "/A_ADDR")]
                b = min(a, key=lambda p: p["slack"]) if a else None
                r.append(f"{kind} {b['slack']:.6f} ({b['last'].split('/')[-1]} from {b['start']})" if b
                         else f"{kind} above {max(p['slack'] for p in ps):.6f} (not among the "
                              f"{len(ps)} reported paths)")
            it.info(f"{c} {m} A_ADDR: " + ", ".join(r))
        if "slow" in c:
            f = run.report(c, "ws.max.rpt")
            slow_ws = read_ws(f) if f else None
            if slow_ws is None:
                it.miss(f"{c}: ws.max.rpt missing or unreadable")
            elif slow_ws < SLOW_SETUP_WS:
                it.fail(f"{c} worst setup slack {slow_ws:.6f} ns (gate {SLOW_SETUP_WS} ns)")
            else:
                it.info(f"{c} worst setup slack {slow_ws:.6f} ns (gate {SLOW_SETUP_WS} ns)")
    if slow_ws is None and not any("slow" in c for c in run.corners):
        it.miss("no slow corner")
    it.summary = (f"{len(clk_pins)} macro clock pins, worst slew {worst_slew:.4f} ns, "
                  f"slow setup WS {slow_ws if slow_ws is None else round(slow_ws, 4)}, {ndr} GRT-0273")
    it.data["worst_macro_clk_slew"] = worst_slew
    return it


# ----------------------------------------------------------------------------- 6 routing
def check_routing(run):
    it = Item(6, "routing")
    steps = run.steps("openroad-globalrouting") + run.steps("openroad-repairdesignpostgrt") + \
        run.steps("openroad-resizertimingpostgrt")
    if not run.steps("openroad-globalrouting"):
        it.miss(f"no globalrouting step in {run.path}")
    for d in sorted(steps, key=lambda d: int(os.path.basename(d).split("-")[0])):
        reports, cur = [], None
        for f in glob.glob(os.path.join(d, "*.log")):
            for line in open(f, errors="replace"):
                if "GRT-0096" in line:
                    cur = {}
                    reports.append(cur)
                elif cur is not None and GRT.match(line):
                    g = GRT.match(line).groups()
                    cur[g[0]] = (float(g[3]), int(g[6]))
                    if g[0] == "Total":
                        cur = None
        name = os.path.basename(d)
        if not reports or "Total" not in reports[-1] or "Metal3" not in reports[-1]:
            it.miss(f"{name}: no complete congestion report (GRT-0096) in its log")
            continue
        for k, r in enumerate(reports[:-1]):
            if r.get("Total", (0, 0))[1]:
                it.info(f"{name} report {k + 1} of {len(reports)}: overflow {r['Total'][1]} (not the last)")
        last = reports[-1]
        m3, ovf = last["Metal3"][0], last["Total"][1]
        line = f"{name} (last of {len(reports)} reports): overflow {ovf}, Metal3 {m3:.2f} %"
        if ovf:
            it.fail(line + " (gate: overflow 0)")
        elif m3 > METAL3_MAX_PCT:
            it.info("WARN " + line + f" (Metal3 above {METAL3_MAX_PCT:g} %, read with the overflow)")
        else:
            it.info(line)
        it.data[name] = {"overflow": ovf, "metal3_pct": m3}
    it.summary = ", ".join(f"{k.split('-')[0]}: ovf {v['overflow']} M3 {v['metal3_pct']:.2f}%"
                           for k, v in it.data.items())
    return it


def check_half_cycle(run):
    it = Item(11, "half_cycle")
    rows, why = run.half_cycle()
    if rows is None:
        it.miss(why)
        return it
    for c, d, pd, n, v in rows:
        line = f"{c} {d} {pd}: {n} endpoints, worst slack {'-' if v is None else f'{v:.3f} ns'}"
        (it.fail if v is not None and v < 0 else it.info)(line)
        it.data[f"{c} {d} {pd}"] = {"endpoints": n, "worst": v}
    ws = [v for *_, v in rows if v is not None]
    it.summary = f"{len(rows)} lines, worst {min(ws):.3f} ns" if ws else f"{len(rows)} lines"
    return it


def check_loops(run):
    it = Item(10, "loops")
    pat = re.compile(r"found logic loop|Breaking loop|There are (\d+) combinational loops")
    hits, files = Counter(), 0
    if not glob.glob(os.path.join(run.path, "*-yosys-synthesis", "*.log")):
        it.miss(f"no yosys-synthesis log in {run.path}")
    for f in sorted(glob.glob(os.path.join(run.path, "*", "**", "*.log"), recursive=True) +
                    glob.glob(os.path.join(run.path, "*", "**", "checks.rpt"), recursive=True)):
        files += 1
        for line in open(f, errors="replace"):
            m = pat.search(line)
            if m and not (m.group(1) is not None and int(m.group(1)) == 0):
                hits[(os.path.relpath(f, run.path).split(os.sep)[0], m.group(0))] += 1
    for (step, what), n in sorted(hits.items()):
        it.fail(f"{step}: {what} ({n} lines)")
    it.summary = f"{sum(hits.values())} loop lines in {files} logs and checks.rpt"
    it.data = {"loop_lines": sum(hits.values()), "files": files}
    return it


# ----------------------------------------------------------------------------- 7 pair skew
TR = ("rise", "fall")
SAME = (("rise", "rise"), ("fall", "fall"))
OPPOSITE = (("rise", "fall"), ("fall", "rise"))


def check_pair_skew(run):
    """Regression alarm on the pair skew (status ALARM, not a failure). The value of a pair is
    taken per corner, mode (the source that drives the pair), launch event (one clk edge of that
    source's registers) and transition polarity of the pair: max(A_late - B_early, B_late -
    A_early), a conservative upper bound (no common-path credit). The per-port worst-slack
    comparison of max.rpt used before 2026-11-27 is gone: the worst path of each port need not
    come from the same transmit event (PRESCR 0.329 ns was core_pin_x[0] against u_usb.b[1])."""
    it = Item(7, "pair_skew")
    it.data = {"pairs": {}}
    rep, why = run.pair_skew()
    if rep is None:
        it.miss(why)
        return it
    if not run.corners:
        it.miss("no post-PnR STA corners")
    it.info("value = max(A_late - B_early, B_late - A_early) per corner, mode, launch event and polarity, "
            f"a conservative upper bound (no common-path credit); regression alarm at {PAIR_SKEW} ns, "
            "not a failure")
    for line in rep["file"]:
        it.info("registers named by file: " + line)
    worst = None
    for c in run.corners:
        info = [f"{k} {'/'.join(map(str, rep['src'][(c, k)]))}" for k in PROTOCOL_SOURCES if (c, k) in rep["src"]]
        it.info(f"{c} Protocol Blocks (rise/fall registers; listed only, the pairs come from the pad registers): {', '.join(info) or 'no SRC line'}")
        for label, a, b, srcs, diff, phys in PAIRS:
            cnt = {k: rep["src"].get((c, k)) for k in srcs}
            if None in cnt.values():
                it.miss(f"{c} {label}: no SRC line for {', '.join(k for k in srcs if cnt[k] is None)}")
                continue
            def reaches(k):
                return any(v[0] is not None for kk, v in rep["ps"].items()
                           if kk[0] == c and kk[1] == k and kk[3] in (a, b))
            # the first candidate with registers; a Protocol Block only if it reaches a or b
            use, proto_idle = None, []
            for k in srcs:
                if not sum(cnt[k]):
                    it.info(f"{c} {label}: {k} not present (0 registers)")
                elif use is not None:
                    it.info(f"{c} {label}: {k} ({sum(cnt[k])} registers) not used, {use} is present "
                            f"(source order {', '.join(srcs)})")
                elif k in PROTOCOL_SOURCES and not reaches(k):
                    proto_idle.append(k)
                else:
                    use = k
            if use is None and proto_idle:
                it.info(f"{c} {label}: protocol source not present ({', '.join(proto_idle)} have registers but no "
                        f"path to {a} or {b}; no dedicated unit), pair excluded")
                it.data["pairs"].setdefault(label, [])
                continue
            if use is None:
                it.miss(f"{c} {label}: no source of the pair has registers ({', '.join(srcs)})")
                continue
            for u in rep["un"]:
                if u[0] == c and u[1] in (a, b):
                    if u[3] in PAIR_UN_EXCLUDE:
                        it.info(f"{c} {label}: UN {u[2]} {u[3]} reaches {u[1]}, in PAIR_UN_EXCLUDE")
                    else:
                        it.miss(f"{c} {label}: UN: {u[2]} {u[3]} (unnamed register reaching {u[1]}): add it to "
                                "a source (PAIR_SOURCES of tools/hard_gate.py and SOURCES of tools/pair_skew.sh) "
                                "or to the exclusion list PAIR_UN_EXCLUDE in tools/hard_gate.py")
            n_edge = 0
            for e, n in zip("rf", cnt[use]):
                if not n:
                    continue
                get = {(p, t, d): rep["ps"].get((c, use, e, p, t, d)) for p in (a, b) for t in TR for d in ("max", "min")}
                if None in get.values():
                    it.miss(f"{c} {label} {use} edge {e}: PS lines missing")
                    continue
                has = {p: any(get[(p, t, d)][0] is not None for t in TR for d in ("max", "min")) for p in (a, b)}
                if not has[a] and not has[b]:
                    it.info(f"{c} {label} {use} edge {e} ({n} registers): no path to {a} or {b}, not a pair event")
                    continue
                if not (has[a] and has[b]):
                    it.miss(f"{c} {label} {use} edge {e}: a path to {a if has[a] else b} but none to {b if has[a] else a}")
                    continue
                vals, gap, regs = {}, [], {}
                for ta, tb in SAME + OPPOSITE:
                    xa, na, xb, nb = (get[(a, ta, "max")][0], get[(a, ta, "min")][0],
                                      get[(b, tb, "max")][0], get[(b, tb, "min")][0])
                    if None in (xa, na, xb, nb):
                        gap.append(f"{ta}/{tb}")
                        continue
                    vals[f"{ta}/{tb}"] = max(xa - nb, xb - na)
                    # the late and the early path of the larger term: one register or two
                    late, early = (((a, ta, "max"), (b, tb, "min")) if xa - nb >= xb - na
                                   else ((b, tb, "max"), (a, ta, "min")))
                    regs[f"{ta}/{tb}"] = (get[late][1].split("/")[0], get[early][1].split("/")[0])
                if gap:
                    it.miss(f"{c} {label} {use} edge {e}: no path for {', '.join(gap)}")
                    continue
                counted = [f"{x}/{y}" for x, y in (OPPOSITE if diff else SAME + OPPOSITE)]
                w, wk = max((vals[k], k) for k in counted)
                ra, rb = regs[wk]
                kind = ("same register, path difference" if ra == rb
                        else f"mixed registers ({ra} late, {rb} early), upper bound")
                n_edge += 1
                worst = w if worst is None else max(worst, w)
                it.data["pairs"].setdefault(label, []).append((w, c, use, e))
                starts = {p: sorted({f"{get[(p, t, d)][1]}({get[(p, t, d)][2]})" for t in TR for d in ("max", "min")})
                          for p in (a, b)}
                line = (f"{c} {label} mode {use} launch edge {e}: "
                        + ", ".join(f"{k} {vals[k]:.6f}" for k in counted)
                        + f", pair value {w:.6f} ns ({wk}; conservative upper bound; {kind})"
                        + ("; same polarity, listed apart (the lines move opposite): "
                           + ", ".join(f"{x}/{y} {vals[f'{x}/{y}']:.6f}" for x, y in SAME) if diff else "")
                        + f"; {a} from " + " ".join(starts[a]) + f", {b} from " + " ".join(starts[b])
                        + f"; {phys}")
                (it.alarm if w >= PAIR_SKEW else it.info)(line)
                it.data.setdefault(c, {})[f"{label} {use} {e}"] = {k: round(v, 6) for k, v in vals.items()}
            if not n_edge and not any(m.startswith(f"{c} {label}") for m in it.missing):
                it.miss(f"{c} {label}: {use} has registers but no path to the pair")
    it.summary = (f"worst pair value {worst:.6f} ns (conservative upper bound), {len(it.alarms)} at or "
                  f"above the {PAIR_SKEW} ns alarm" if worst is not None else "no pair value")
    return it


# ----------------------------------------------------------------------------- 13 pair spec
def check_pair_spec(ps):
    """The pair skew against the pair's budget. No budget is closed yet (the physical figures of
    PAIR_SKEW_def.md 5.2 still lack the board, driver and receiver shares), so every pair is OPEN
    with its measured value; the item never says PASS and never fails the gate."""
    it = Item(13, "pair_spec")
    it.open_only = True
    for label, _, _, _, _, phys in PAIRS:
        v = ps.data.get("pairs", {}).get(label)
        if v:
            w, c, use, e = max(v)
            it.info(f"OPEN {label}: measured {w:.6f} ns ({c}, mode {use}, launch edge {e}; conservative upper "
                    f"bound); budget open; {phys}")
        elif v is not None:
            it.info(f"OPEN {label}: protocol source not present in this RTL, no value; budget open")
        else:
            it.info(f"OPEN {label}: no measured value (item 7 {ps.status}); budget open")
    it.summary = f"{len(PAIRS)} pairs, budget open for all"
    return it


# ----------------------------------------------------------------------------- 12 rmii io
def check_rmii_io(run):
    it = Item(12, "rmii_io")
    it.info_only = True
    rows, head, why = run.rmii_io()
    if rows is None:
        it.summary = "no value: " + why
        it.info(it.summary)
        return it
    it.info(f"BOARD_SKEW {head['BOARD_SKEW']}; OUTPUT_DELAY {head['OUTPUT_DELAY']}")
    it.info("information only, never fails the gate; REF_CLK assumed to be the chip clock (one board "
            "clock); the Tiny Tapeout clock and output paths are not in this STA (docs/rmii.md, Limits: "
            "unverified risk at 100 Mbit/s)")
    ws = {}
    for c in run.corners:
        for p in RMII_PORTS:
            for pd, chk in (("max", "setup"), ("min", "hold")):
                r = rows.get((c, p, pd))
                if r is None or r[0] is None:
                    it.info(f"{c} {p} {chk}: {'no RIO line' if r is None else 'no path'}")
                    continue
                line = f"{c} {p} {chk} slack {r[0]:.6f} ns (arrival {r[1]}, from {r[2]} {r[3]})"
                it.info(("NEGATIVE " if r[0] < 0 else "") + line)
                ws[chk] = min(ws.get(chk, r[0]), r[0])
                it.data.setdefault(c, {})[f"{p} {chk}"] = r[0]
    it.summary = ", ".join(f"worst {k} slack {v:.6f} ns" for k, v in ws.items()) or "no value"
    return it


# ----------------------------------------------------------------------------- 8 signoff
CHECKERS = (("setupviolations", "timing__setup_vio__count", True),
            ("holdviolations", "timing__hold_vio__count", True),
            ("maxslewviolations", "design__max_slew_violation__count", True),
            ("maxcapviolations", "design__max_cap_violation__count", True))


def check_signoff(run):
    it = Item(8, "signoff")
    for c in run.corners:
        ws = [read_ws(f) if f else None for f in (run.report(c, "ws.max.rpt"), run.report(c, "ws.min.rpt"))]
        if None in ws:
            it.miss(f"{c}: ws.max.rpt or ws.min.rpt missing")
            continue
        it.info(f"{c}: worst setup slack {ws[0]:.6f}, worst hold slack {ws[1]:.6f} ns")
        it.data[c] = {"setup_ws": ws[0], "hold_ws": ws[1]}
    if not run.corners:
        it.miss("no post-PnR STA corners")
    for step, metric, judged in CHECKERS:
        d = run.steps("checker-" + step)
        if not d or not os.path.isfile(os.path.join(d[-1], "state_in.json")):
            it.miss(f"no checker-{step} step with state_in.json")
            continue
        m = json.load(open(os.path.join(d[-1], "state_in.json"))).get("metrics", {})
        per = {k.split("corner:")[1]: v for k, v in m.items() if k.startswith(metric + "__corner:")}
        if not per:
            it.miss(f"{os.path.basename(d[-1])}: no {metric} metrics in state_in.json")
            continue
        done = os.path.isfile(os.path.join(d[-1], "state_out.json"))
        line = (f"{os.path.basename(d[-1])} ({'finished' if done else 'did not finish'}): "
                + ", ".join(f"{k} {v}" for k, v in sorted(per.items())))
        it.data[step] = per
        if judged and (not done or any(v for v in per.values())):
            it.fail(line)
        else:
            it.info(line)
    s = it.data.get("setupviolations", {})
    h = it.data.get("holdviolations", {})
    it.summary = f"setup violations {sum(s.values())}, hold violations {sum(h.values())} (flow checkers)"
    return it


# ----------------------------------------------------------------------------- 9 antenna
def check_antenna(run):
    it = Item(9, "antenna")
    drt = run.steps("openroad-detailedrouting")
    after = int(os.path.basename(drt[-1]).split("-")[0]) if drt else None
    ds = [d for d in run.steps("openroad-checkantennas")
          if after is not None and int(os.path.basename(d).split("-")[0]) > after]
    if not drt:
        it.miss("no openroad-detailedrouting step")
    elif not ds:
        it.miss("no openroad-checkantennas step after detailed routing")
    else:
        f = os.path.join(ds[-1], "or_metrics_out.json")
        m = json.load(open(f)) if os.path.isfile(f) else {}
        nets, pins = m.get("antenna__violating__nets"), m.get("antenna__violating__pins")
        if nets is None or pins is None:
            it.miss(f"{os.path.basename(ds[-1])}: antenna metrics missing")
        else:
            line = f"{os.path.basename(ds[-1])}: violating nets {nets}, pins {pins}"
            it.data = {"nets": nets, "pins": pins}
            rpt = os.path.join(ds[-1], "reports", "antenna_summary.rpt")
            if nets or pins:
                it.fail(line)
                if os.path.isfile(rpt):
                    for l in open(rpt):
                        if l.startswith("\u2502"):
                            it.info("    " + " ".join(x.strip() for x in l.strip("\u2502\n").split("\u2502")))
            else:
                it.info(line)
    it.summary = (f"post-route antenna violating nets {it.data.get('nets')}, pins {it.data.get('pins')}"
                  if it.data else "post-route antenna check not found")
    return it


# ----------------------------------------------------------------------------- commands
def cmd_check(args):
    run = Run(args.run)
    tree = os.path.abspath(args.tree)
    print(f"hard_gate: run {run.path}")
    print(f"hard_gate: tree {tree}, STA {run.sta}, corners {', '.join(run.corners) or 'none'}")
    stamp = os.path.join(run.path, STAMP)
    tables_item = Item(0, "tables")
    tables = corner_tables(run, tables_item)
    items = [check_config(run, tree), check_source(2, stamp if os.path.isfile(stamp) else None, tree, args.src_rev)]
    for it in (check_sram_pins(run, tables), check_fanout(tables)):
        it.bad[:0], it.missing[:0] = tables_item.bad, tables_item.missing
        it.lines[:0] = tables_item.lines
        items.append(it)
    items += [check_clock(run), check_routing(run), check_pair_skew(run), check_signoff(run), check_antenna(run), check_loops(run), check_half_cycle(run),
              check_rmii_io(run)]
    items.append(check_pair_spec(next(it for it in items if it.n == 7)))
    # ALARM (item 7), INFO (item 12) and OPEN (item 13) are reported, not failures
    failed = [it for it in items if it.status not in ("PASS", "INFO", "ALARM", "OPEN")]
    for it in items:
        print(it.text())
    verdict = "HARD_GATE PASS" if not failed else f"HARD_GATE FAIL ({len(failed)} checks failed)"
    print(verdict)
    if args.json:
        with open(args.json, "w") as f:
            json.dump({"run": run.path, "tree": tree, "result": verdict, "failed": len(failed),
                       "items": [{"n": it.n, "name": it.name, "status": it.status, "summary": it.summary,
                                  "details": [l.strip() for l in it.lines], "data": it.data}
                                 for it in items]}, f, indent=1)
            f.write("\n")
    return 1 if failed else 0


def cmd_stamp(args):
    tree = os.path.abspath(args.tree)
    if not os.path.isdir(args.run):
        sys.exit(f"hard_gate stamp: no run folder {args.run}")
    commit, tree_hash = rev_src(tree, args.rev)
    changes = src_changes(tree)
    fn = os.path.join(args.run, STAMP)
    with open(fn, "w") as f:
        f.write(f"# source of this hardening run (tools/hard_gate.py stamp)\nrev: {args.rev}\n"
                f"commit: {commit}\nsrc_tree: {tree_hash}\nsrc_dirty: {len(changes)}\ntree: {tree}\n"
                f"date: {datetime.now().isoformat(timespec='seconds')}\n")
    print(f"hard_gate stamp: {fn}: commit {commit[:12]}, src {tree_hash[:12]}, "
          f"{len(changes)} uncommitted paths under src")
    if changes:
        print("WARNING: src has uncommitted changes; verify-src will refuse this run")
    return 0


def bind_netlist(it, path, stamp, tree):
    """A netlist file outside the stamped run folder (e.g. gl/ of the tree, whose stamp is found in
    runs/wokwi above it) must be that run's netlist: its md5 equals final/nl/<name>.nl.v of the run.
    Without this the stamp of whatever run sits above PATH would pass a netlist of another run.
    Without a stamp (a clone with no run folder, --src-rev), the netlist must have the md5 that the
    run recorded in the tree's evidence (RUN of tools/hardening_input_check.py, its artifacts.md5)."""
    if not os.path.isfile(path):
        return
    if not stamp:
        md5 = lambda f: hashlib.md5(open(f, "rb").read()).hexdigest()
        hic = os.path.join(tree, "tools", "hardening_input_check.py")
        m = re.search(r'^RUN = "([^"]+)"', open(hic).read(), re.M) if os.path.isfile(hic) else None
        rec = os.path.join(tree, m.group(1), "artifacts.md5") if m else None
        name = os.path.basename(path); stem = name[:-len(".nl.v")] if name.endswith(".nl.v") else name[:-len(".v")]
        want = None
        if rec and os.path.isfile(rec):
            for line in open(rec):
                f = line.split()
                if len(f) == 2 and f[1] == f"nl/{stem}.nl.v":
                    want = f[0]
        if want is None:
            it.fail(f"no stamp for {path} and no recorded run netlist md5 for {stem} in the tree's evidence")
            return
        a = md5(path)
        it.info(f"netlist {path} md5 {a[:8]}, recorded run netlist ({m.group(1)}) md5 {want[:8]}")
        if a != want:
            it.fail(f"{path} is not the netlist recorded for the hardening run (md5 {a[:8]} vs {want[:8]})")
        return
    run = os.path.dirname(os.path.abspath(stamp))
    p = os.path.abspath(path)
    if p.startswith(run + os.sep):
        return
    name = os.path.basename(p)
    stem = name[:-len(".nl.v")] if name.endswith(".nl.v") else name[:-len(".v")] if name.endswith(".v") else name
    ref = os.path.join(run, "final", "nl", stem + ".nl.v")
    md5 = lambda f: hashlib.md5(open(f, "rb").read()).hexdigest()
    if not os.path.isfile(ref):
        it.fail(f"{path} is outside the stamped run {run} and the run has no final/nl/{stem}.nl.v to compare it with")
        return
    a, b = md5(p), md5(ref)
    it.info(f"netlist {path} md5 {a[:8]}, stamped run final/nl/{stem}.nl.v md5 {b[:8]}")
    if a != b:
        it.fail(f"{path} is not the netlist of the stamped run {run} (md5 {a[:8]} vs {b[:8]})")


def cmd_verify_src(args):
    tree = os.path.abspath(args.tree)
    stamp = find_stamp(args.path)
    it = check_source(2, stamp, tree, args.src_rev)
    bind_netlist(it, args.path, stamp, tree)
    print(it.text())
    if it.status == "PASS":
        print("VERIFY_SRC PASS")
        return 0
    if os.environ.get(OVERRIDE) == "1":
        msg = (f"WARNING WARNING WARNING: {OVERRIDE}=1, source check {it.status} IGNORED: "
               f"the netlist under {args.path} may not be made from src of {tree}")
        print(msg)
        print(msg, file=sys.stderr)
        print("VERIFY_SRC OVERRIDDEN")
        return 0
    print(f"VERIFY_SRC FAIL (set {OVERRIDE}=1 to go on anyway)")
    return 1


def main(argv):
    import argparse
    ap = argparse.ArgumentParser(description="Gate a LibreLane hardening run (see the module docstring).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("check")
    a.add_argument("run")
    a.add_argument("--tree", default=ROOT)
    a.add_argument("--src-rev")
    a.add_argument("--json")
    a = sub.add_parser("stamp")
    a.add_argument("run")
    a.add_argument("--tree", default=ROOT)
    a.add_argument("--rev", default="HEAD")
    a = sub.add_parser("verify-src")
    a.add_argument("path")
    a.add_argument("--tree", default=ROOT)
    a.add_argument("--src-rev")
    args = ap.parse_args(argv[1:])
    return {"check": cmd_check, "stamp": cmd_stamp, "verify-src": cmd_verify_src}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
