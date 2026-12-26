# 찾기 옆 세 하트 보드 시험의 capture 를 보드와 같은 칩 명령 순서(beside_seq.py)로 칩 RTL 에서 돌려 예측 파일(prediction_beside_board.json)을 만드는 cocotb 시험
"""Prediction of the board test 'the search beside three harts' on the RTL of src/ (tree 8c316b21).

The host side is pehost.Chip on host_cocotb.CocotbPins running beside_seq.py, the sequence
the board script runs with pe_demo's DemoChip. Lines P4..P7 are released and pulled up, as
the board's pad model with PADS[15:8] = 0. P0..P3 are released (no SPI host): the board's
capture runs happen while the G474 is idle.

To fit one shared CPU core the simulation loads each program once (the board loads before
every run), writes its words straight into the SRAM model and reads part of them back
through PROG_R (the board writes them with PROG_W and reads all back), polls the FIFO every
1,500 clocks instead of 200, and starts every run with the same CTRL byte the board sends
(soft reset and the run bits); a soft reset keeps the program memory and the start addresses. It stops each
capture 6,000 clocks (BESIDE_SETTLE; 3,000 in the first prediction) after the round of
traffic instead of waiting for the 512 idle fillers, and skips the register restore right after a soft reset. None of this changes an
edge inside a UART frame or an I2C transaction, which is what the judge compares.

Runs, in this order:
  joint, solo_uart, solo_i2c, joint_d1 (the starting CTRL byte one clock later),
  joint_r2 (two rounds of traffic and the register restore before the capture, as the end
  capture of the board run), then core 1 loaded with the control image: ctl_nop.

The capture round sends its I2C write with hart 2 stopped (beside_seq.py, pause). BESIDE_GAP
spaces the host's bytes inside each SPI transaction (none, a clock count, or rand 200 to 6,000
from a fixed seed) to show that the edges do not depend on the host's speed;
BESIDE_NOPAUSE=1 runs the order of the first version (the write sent while the controller
runs), BESIDE_RUNS picks runs.

Environment: BESIDE_DIR (folder of beside_seq.py and images_beside.json), BESIDE_OUT (the
prediction json), BESIDE_LOG (progress lines).
"""
import json
import os
import sys
import time

import cocotb
from cocotb.task import resume
from cocotb.triggers import ClockCycles

HERE = os.path.dirname(os.path.abspath(__file__))
BD = os.environ["BESIDE_DIR"]
sys.path.insert(0, BD)
sys.path.insert(0, HERE)
from host_cocotb import CocotbPins, in_thread
from pehost.chip import Chip
from pehost.pins import UI_CS_N, UI_SCK, UI_MOSI, UO_MISO
import beside_seq as S
import random

# Host byte spacing inside one SPI transaction (BESIDE_GAP): "none" the bit-banged host as
# fast as host_cocotb goes, a number of clocks, or "rand" 200 to 6,000 clocks per byte from
# a fixed seed (BESIDE_SEED, default 20261226). The board's SPI engine takes about 25 us
# (1,250 clocks) a byte. BESIDE_NOPAUSE=1: the I2C write of the capture round sent while
# the controller runs (the order of the first version).
GAP = os.environ.get("BESIDE_GAP", "none")
RNG = random.Random(int(os.environ.get("BESIDE_SEED", "20261226")))
PAUSE = os.environ.get("BESIDE_NOPAUSE") != "1"
# BESIDE_GAP_MAXLEN: gaps only in transactions of at most this many bytes (CTRL, FIFO_W, STATUS,
# CAP_CFG) and not in the long reads (PROG_R, CAP_R), which only make the run slower
GAP_MAXLEN = int(os.environ.get("BESIDE_GAP_MAXLEN", "100000"))


class GapChip(Chip):
    def xfer(self, data, gpi_at=None):
        if GAP == "none" or len(data) < 2 or len(data) > GAP_MAXLEN:
            return Chip.xfer(self, data, gpi_at)
        p = self.p
        ui = self._ui & ~(UI_CS_N | UI_SCK | UI_MOSI) & 0xFF
        p.ui(ui)
        rx = []
        for k, byte in enumerate(data):
            if k:
                p.wait(RNG.randint(200, 6000) if GAP == "rand" else int(GAP))
            value = 0
            for bit in (0x80, 0x40, 0x20, 0x10, 0x08, 0x04, 0x02, 0x01):
                want = (ui & ~UI_MOSI) | (UI_MOSI if byte & bit else 0)
                if want != ui:
                    ui = want
                    p.ui(ui)
                value = (value << 1) | (p.uo() & UO_MISO)
                p.ui(ui | UI_SCK)
                p.ui(ui)
            rx.append(value)
        ui = (ui & ~UI_MOSI) | UI_CS_N
        self._ui = ui
        p.ui(ui)
        self.xfers += 1
        return rx

LOG = os.environ.get("BESIDE_LOG", "/dev/null")
# clocks from the end of the round to CAP_STOP
SETTLE = int(os.environ.get("BESIDE_SETTLE", "6000"))
# comma list: only these runs (a rerun of some)
ONLY = os.environ.get("BESIDE_RUNS")


def say(text):
    mem = " ".join(l.split()[0] + l.split()[1] for l in open("/proc/self/status") if l.startswith(("VmSize", "VmRSS")))
    with open(LOG, "a") as f:
        f.write("%s %s [%s]\n" % (time.strftime("%H:%M:%S"), text, mem))


DUT = None


async def _poke(core, words):
    """Program memory words written straight into the SRAM model of the core (u_prog, u_prog1)."""
    mem = getattr(DUT.user_project, "u_prog1" if core else "u_prog").u_sram.i_SRAM_1P_behavioral_bm_bist.memory
    for i, w in enumerate(words):
        mem[i].value = w
    await ClockCycles(DUT.clk, 1)


def load(chip, img, cores):
    """As Chip.load(harts=0) but the words go in through the SRAM model instead of PROG_W
    (8,000 host bits less per image on a starved CPU core). The host then reads words 0..3
    and from word 250 (or the last four) to the end back through PROG_R, sets the start address of the second hart and soft
    resets, as Chip.load does."""
    for c in cores:
        part = img["core%d" % c]
        w = part["words"]
        chip.stop()
        resume(_poke)(c, w)
        assert chip.prog_read(4, 0, core=c) == w[:4], "PROG_R 0..3 of core %d" % c
        a = min(250, len(w) - 4)
        assert chip.prog_read(len(w) - a, a, core=c) == w[a:], "PROG_R %d..%d of core %d" % (a, len(w) - 1, c)
        (chip.start3 if c else chip.start1)(part["hart1"])
        chip.soft_reset()
        say("loaded core %d (%d words, through the SRAM model, PROG_R check ok)" % (c, len(w)))


def one(chip, name, run, pre_wait=0, rounds_before=0):
    say("run %s begins" % name)
    r = S.RUNS[run]
    if pre_wait:
        chip.p.wait(pre_wait)
    chip.ctrl(S.CTRL_SOFT_RESET | r["harts"])
    t = S.Traffic()
    t.gap = 1500
    for _ in range(rounds_before):
        t.round(chip, r["uart"], r["i2c"])
    res = S.capture(chip, run, t, restore=rounds_before > 0, fill=False, settle=SETTLE, pause=PAUSE)
    res["name"] = name
    res["i2c_ok"], res["i2c_bad"] = t.i2c_ok, t.i2c_bad
    chip.stop()
    say("%s: %d entries late %#x %#x traffic %s i2c ok %d bad %s" % (
        name, res["cap_count"], res["late0"], res["late1"], res["traffic_ok"], t.i2c_ok, t.i2c_bad))
    return res


def dump(images, got, final):
    out = os.environ.get("BESIDE_OUT")
    if out:
        with open(out + ("" if final else ".part"), "w") as f:
            json.dump({"rule": images["rule"], "source": "sim/test_beside_board.py, RTL src/ of 2a8d8f9a (tree 8c316b21), icarus",
                       "results": got}, f, indent=1)
            f.write("\n")


def all_runs(chip, images):
    got = {}
    load(chip, images["images"]["beside"], (0, 1))
    for name, run, pre, rb in (("joint", "joint", 0, 0), ("solo_uart", "solo_uart", 0, 0),
                               ("solo_i2c", "solo_i2c", 0, 0), ("joint_d1", "joint", 1, 0),
                               ("joint_r2", "joint", 0, 2)):
        if ONLY and name not in ONLY.split(","):
            continue
        got[name] = one(chip, name, run, pre, rb)
        dump(images, got, False)
    if not ONLY or "ctl_nop" in ONLY.split(","):
        load(chip, images["images"]["ctl_ack_nop"], (1,))
        got["ctl_nop"] = one(chip, "ctl_nop", "ctl_nop")
    dump(images, got, True)
    return got


@cocotb.test(timeout_time=30000, timeout_unit="ms")
async def test_beside_board(dut):
    with open(os.path.join(BD, "images_beside.json")) as f:
        images = json.load(f)
    global DUT
    DUT = dut
    say("start")
    pins = CocotbPins(dut, pulldown=0)
    await in_thread(pins.clock, 50_000_000)
    chip = GapChip(pins)
    say("gap %s pause %s settle %d" % (GAP, PAUSE, SETTLE))
    await in_thread(chip.hard_reset, 50)
    await in_thread(all_runs, chip, images)
    say("done")
