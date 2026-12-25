# M-Bus slave 펌웨어(mbus.pe)를 M-Bus 문서 Rev. 4.8 로 쓴 master 모형으로 판정하는 cocotb 시험: SND_NKE, REQ_UD2 와 RSP_UD, 주소, 오류 telegram, 응답 시간, 300/2400/9600 Baud
# SPDX-License-Identifier: Apache-2.0
"""Tests for the pick mbus of the fourth blind round (heldout/candidates_r4.tsv): an M-Bus
slave on the logic side of a level converter that answers SND_NKE with E5h and REQ_UD2 with
RSP_UD. Run from a private run directory, COCOTB_TEST_MODULES=test_mbus; MBUS_FW selects
another firmware file (controls); MBUS_SIDE=model runs every test against the slave model of
mbus_model.py in place of the chip, without a clock.

Source: "The M-Bus: A Documentation", Rev. 4.8 (MBDOC48.PDF, docs/sources.tsv, pick mbus);
"p. 25, 5.4" is its page and section. The model in mbus_model.py lists the rules it takes
from it. Every test runs all its answers through the same checks (Master.receive): each
character has a start bit, even parity and a stop bit (p.21, 5.1); the answer starts 11 bit
times to 330 bit times + 50 ms after the telegram (p.25, 5.4); there is no pause between its
characters (p.21, 5.1); it is a valid telegram (p.26, 5.4) with exactly the expected bytes;
and P0 stays at mark at every other time.

What the tests expect of the firmware (the interface, not from the source)
- firmware/mbus.pe runs on core 0: hart 0, and hart 1 too if the program has a label hart1.
- Pins: P0 is the slave's output (RX pin of a TSS721, p.19), P1 its input (TX pin of the
  TSS721); mark = 1. P1 repeats what the chip sends on P0, as the TSS721 does (p.19).
- The host writes the telegram's variable part into the data memory while the harts are
  stopped, starts them, and does nothing more. Four .equ lines of the firmware give the
  addresses: MB_ADDR (the slave's primary address), MB_CI (the CI field of the RSP_UD), MB_N
  (number n of user data bytes, 0 to 28 in these tests) and MB_DATA (the first of n
  consecutive bytes). The firmware makes everything else: start characters, the two L
  fields, C = 08h, the A field, check sum and stop character.
- Bit rates: for 300, 2400 and 9600 the firmware has one or more comment lines
      ; MBUS_BAUD 9600 NAME=value NAME=value ...
  and the test assembles it with these names overriding its .equ lines. Which names and
  values is up to the firmware (a timer step is 40 ns; 25e6 / 9600 = 2604.17 steps).
- The late flag stays 0 (late_check.py), as for every firmware of this repository.
- The first telegram comes 11 bit times (one character of mark) after the harts start; the
  next one 33 bit times after the end of an answer or of a telegram that gets none.

Where the source is open, and the choice (* marks the ones that ask more of the slave than
the loosest reading would)
- Bit accuracy: no figure (p.21 points to WG4N86R2.DOC, not among the files of m-bus.com). An
  edge may be 1/16 bit off the grid of its character, the start edges of two characters 11
  bit times +- 1/16 bit apart.
- * The 11 bit times run from the end of the last stop bit, not from its middle.
- * A telegram cut off in the middle ends with the pause (p.21: no pauses in a telegram), so
  the repeated telegram after it is a new one and gets its answer.
- * A start bit is faulty when it is a space for its first eighth only: p.26 lists the start
  bit among the checks and names no sampling point; an eighth is far from any middle.
- The pause before the next telegram is the idle time of p.26, 33 bit times.
- A slave with one RSP_UD telegram "may simply ignore the FCB" (p.27, 5.5.1): the data are
  constant here, so a repeated and a toggled FCB get the same telegram either way.
- Not tested, since the source makes them optional or gives no single answer: SND_UD and
  REQ_UD1 to the slave itself (p.26: all but REQ_UD2 and SND_NKE is optional), REQ_UD2 with
  FCV = 0 (not in Table 1), more than one RSP_UD telegram, secondary addressing (chapter 7),
  switching the bit rate by telegram (6.4.1), collision detection (6.7.2).

External judge: none (judge_rules_blind3.md, table, "no decoder": mbus). Signals for a
reader of the waveform: tb.p1 = uio_in[1] master to slave, tb.p0 = uio_out[0] with
uio_oe[0] slave to master (P0 also reads 1 while the chip has it released). A plain UART
decoder at the test's bit rate, 8 data bits LSB first, even parity, 1 stop bit, must show on
P0: snd_nke E5 E5; rsp_fixed E5 and the 25 bytes of FIXED; rsp_variable E5 and the 37 bytes
of VARIABLE; fcb E5 and three times 68 04 04 68 08 01 72 2F AA 16; addresses twice 68 03 03 68
08 FA 72 74 16; faults E5 E5 E5; foreign_telegram E5; repeat_after_time_limit E5; 2400 and
300 once 68 03 03 68 08 05 72 7F 16. P1 shows the same bytes after the telegrams of the
master.

Chip time per test in ms, with an answer time of 12 bit times: snd_nke 24, rsp_fixed 52,
rsp_variable 66, fcb 78, addresses 88, faults 100, foreign_telegram 38,
repeat_after_time_limit 101, 2400 75, 300 597. COCOTB_TEST_FILTER runs one test at a time.
"""
import os
import re
import sys

import cocotb
from cocotb.triggers import Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import load  # noqa: E402
from mbus_model import (BROADCAST, BUGS, CHAR_BITS, E5, FAST, MIDDLE, REPLY_MAX_BITS, REPLY_MAX_PS,  # noqa: E402
                        REPLY_MIN_BITS, REQ_UD2, RSP_UD, RX, SLOW, SND_NKE, SND_UD, TEST_ADDR, TICK_PS,
                        Char, Master, Slave, checksum, long_frame, parse, short_frame)
from peasm import assemble  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("MBUS_FW", os.path.join(HERE, "..", "firmware", "mbus.pe"))
SIDE = os.environ.get("MBUS_SIDE", "chip")
START_BITS = CHAR_BITS  # mark before the first telegram, own choice

# The two RSP_UD telegrams that the source prints in full for a slave's answer.
FIXED = bytes.fromhex(  # p.35, 6.2: slave 5, fixed data structure
    "68131368 080573 78563412 0A 00 E97E 01000000 35010000 3C16")
VARIABLE = bytes.fromhex(  # p.43 and 44, 6.3.3: slave 2, variable data structure
    "681F1F68 080272 78563412 24400107 55000000 0313153100 DA023B1301 8B6004371802 1816")
# Other telegrams of the source, for the check of the telegram builder.
PRINTED = [
    (FIXED, "p.35"), (VARIABLE, "p.43"),
    (bytes.fromhex("68151568 080272 78563412 24400107 13000000 0C7804030201 9D16"), "p.57"),
    (bytes.fromhex("68040468 53FE50 10 B116"), "p.33"),
    (bytes.fromhex("68030368 53FEBD 0E16"), "p.45"),
    (bytes.fromhex("68060668 53FE51 017A08 2516"), "p.47, 1"),
    (bytes.fromhex("680D0D68 53FE51 07790403020124400104 9516"), "p.47, 2"),
    (bytes.fromhex("680F0F68 53FE51 0C7978563412 0C0607010000 5516"), "p.47, 3"),
    (bytes.fromhex("68070768 530751 0813085A 2816"), "p.50, 1"),
    (bytes.fromhex("68060668 530151 C83F7E 2A16"), "p.50, 2"),
    (bytes.fromhex("68040468 530351 7F 2616"), "p.50, 3"),
]


# ---------------------------------------------------------------- the two sides of the bench
class ChipSide:
    """The chip with the firmware."""

    def __init__(self, dut):
        self.dut, self.master = dut, None

    async def open(self, baud, addr, ci, data):
        with open(FW, encoding="utf8") as f:
            text = f.read()
        defines = {}
        for line in re.findall(rf"^\s*;\s*MBUS_BAUD\s+{baud}\s+(.*)$", text, re.M):
            defines.update((k, int(v, 0)) for k, v in re.findall(r"(\w+)=(\w+)", line))
        assert defines, f"{FW}: no line '; MBUS_BAUD {baud} NAME=value ...'"

        def equ(name):
            m = re.search(rf"^\s*\.equ\s+{name}\s*,\s*(\w+)", text, re.M)
            assert m, f"{FW}: no .equ {name}"
            return int(m.group(1), 0)

        mem = {equ("MB_ADDR"): addr, equ("MB_CI"): ci, equ("MB_N"): len(data)}
        mem.update((equ("MB_DATA") + i, x) for i, x in enumerate(data))
        b = Bench(self.dut)
        await b.start()
        b.drive(RX, 1)
        self.master = Master(b, baud, self.dut._log)
        _, labels = assemble(text, defines)
        words, _ = await load(b, text, 3 if "hart1" in labels else 1, defines, mem)
        self.dut._log.info(f"MBUS {baud} Bd: {len(words)} words, {defines}")
        self.master.end = round(cocotb.utils.get_sim_time("ps"))
        await self.master.idle(START_BITS, what="idle after the start")
        return self.master

    def close(self):
        if self.master:
            self.master.close()


class ModelSide:
    """The slave model on the same pins; the chip is held in reset and its clock stands."""

    def __init__(self, dut, **kw):
        self.dut, self.kw, self.master, self.slave = dut, kw, None, None

    async def open(self, baud, addr, ci, data):
        dut = self.dut
        dut.ena.value, dut.ui_in.value, dut.rst_n.value = 1, 2, 0
        dut.ext_oe.value = dut.ext_out.value = 0
        for _ in range(10):
            for v in (0, 1):
                dut.clk.value = v
                await Timer(10, unit="ns")
        b = Bench(dut)
        b.drive(RX, 1)
        self.slave = Slave(b, baud, addr, ci, data, **self.kw)
        await Timer(1, unit="ns")
        self.master = Master(b, baud, dut._log)
        await self.master.idle(START_BITS, what="idle after the start")
        return self.master

    def close(self):
        if self.master:
            self.master.close()
        if self.slave:
            self.slave.close()


# ---------------------------------------------------------------- the cases, for either side
def nke(a):
    return short_frame(SND_NKE, a)


def req(a, fcb=1):
    return short_frame(REQ_UD2[fcb], a)


async def snd_nke(side):
    m = await side.open(FAST, 5, 0x72, [])
    await m.ask(nke(5), [E5], "SND_NKE to 5")
    await m.ask(nke(TEST_ADDR), [E5], "SND_NKE to 254")


async def rsp_fixed(side):
    m = await side.open(FAST, 5, 0x73, FIXED[7:-2])
    await m.ask(nke(5), [E5], "SND_NKE to 5")
    await m.ask(req(5), FIXED, "REQ_UD2 to 5, the answer of p.35")


async def rsp_variable(side):
    m = await side.open(FAST, 2, 0x72, VARIABLE[7:-2])
    await m.ask(nke(2), [E5], "SND_NKE to 2")
    await m.ask(req(2), VARIABLE, "REQ_UD2 to 2, the answer of p.43")


async def fcb(side):
    m = await side.open(FAST, 1, 0x72, [0x2F])
    answer = long_frame(RSP_UD, 1, 0x72, [0x2F])
    await m.ask(nke(1), [E5], "SND_NKE to 1")
    await m.ask(req(1, 1), answer, "REQ_UD2, FCB 1")
    await m.ask(req(1, 1), answer, "REQ_UD2, FCB 1 again (repeated telegram)")
    await m.ask(req(1, 0), answer, "REQ_UD2, FCB 0 (toggled)")


async def addresses(side):
    m = await side.open(FAST, 250, 0x72, [])
    answer = long_frame(RSP_UD, 250, 0x72)
    await m.ignored(req(249), "REQ_UD2 to 249")
    await m.ignored(req(0), "REQ_UD2 to 0")
    await m.ignored(req(253), "REQ_UD2 to 253")
    await m.ignored(nke(BROADCAST), "SND_NKE to 255")
    await m.ignored(req(BROADCAST), "REQ_UD2 to 255")
    await m.ask(req(TEST_ADDR), answer, "REQ_UD2 to 254")
    await m.ask(req(250, 0), answer, "REQ_UD2 to 250")


async def faults(side):
    m = await side.open(FAST, 5, 0x72, [])
    good = nke(5)

    def bad(k, **fault):
        """The good telegram with one fault in character k."""
        return [Char(**{"byte": x, **fault}) if i == k else x for i, x in enumerate(good)]

    await m.ignored(bad(2, flip_parity=True), "parity bit of the A field inverted")
    await m.ignored(bad(4, flip_parity=True), "parity bit of the stop character inverted")
    await m.ignored(bad(4, stop=0), "stop bit of the last character a space")
    await m.ask(good, [E5], "SND_NKE after the stop bit fault")
    await m.ignored(bad(3, byte=good[3] ^ 0x03), "check sum with two bits inverted")
    await m.ignored(bad(4, byte=0x17), "stop character 17h")
    await m.ignored(bad(0, byte=0x12), "start character 12h")
    await m.ask(good, [E5], "SND_NKE after the start character fault")
    await m.ignored(bad(0, start=1 / 8), "first start bit a mark but for its first eighth")
    await m.ask(good, [E5], "SND_NKE after the start bit fault")


async def foreign_telegram(side):
    # Like example 2 of p.47 (set the complete identification), to slave 9: ID 45054010,
    # manufacturer 4016h, generation 1, medium 4. Its bytes hold a whole SND_NKE to slave 5.
    data = [0x07, 0x79, *nke(5), 0x40, 0x01, 0x04]
    m = await side.open(FAST, 5, 0x72, [])
    await m.ignored(long_frame(SND_UD, 9, 0x51, data), "SND_UD to 9 that contains 10 40 05 45 16")
    await m.ask(nke(5), [E5], "SND_NKE to 5")


async def repeat_after_time_limit(side):
    m = await side.open(FAST, 5, 0x72, [])
    await m.ignored(nke(5)[:3], "SND_NKE cut off after the A field, full time limit",
                    bits=REPLY_MAX_BITS, ps=REPLY_MAX_PS)
    await m.ask(nke(5), [E5], "the same telegram repeated")


async def one_answer(side, baud):
    """The shortest RSP_UD (a control frame, Table 1), since 300 Baud takes long to simulate."""
    m = await side.open(baud, 5, 0x72, [])
    await m.ask(req(5), long_frame(RSP_UD, 5, 0x72), "REQ_UD2 to 5", last=True)


async def one_ack(side, baud):
    """SND_NKE and its single-character answer E5h (p.25, 5.4): a whole exchange at a rate
    that takes long to simulate, shorter than one_answer."""
    m = await side.open(baud, 5, 0x72, [])
    await m.ask(nke(5), [E5], "SND_NKE to 5", last=True)


CASES = {f.__name__: f for f in (snd_nke, rsp_fixed, rsp_variable, fcb, addresses, faults, foreign_telegram,
                                 repeat_after_time_limit)}


async def run(dut, case, *args):
    side = ModelSide(dut) if SIDE == "model" else ChipSide(dut)
    try:
        await case(side, *args)
    finally:
        side.close()


# ---------------------------------------------------------------- the model alone
@cocotb.test(timeout_time=60, timeout_unit="sec")
@no_late_at_end
async def test_mbus_model(dut):
    """No chip. The telegram builder and the telegram check reproduce the eleven long and
    control frames printed in the source; then the master model and the slave model hold the
    exchanges of every test below, also with the shortest and the longest answer time."""
    for raw, where in PRINTED:
        assert parse(raw), where
        c, a, ci, data = parse(raw)
        assert bytes(long_frame(c, a, ci, data)) == raw, where
        for i in range(len(raw)):
            changed = bytearray(raw)
            changed[i] ^= 1
            assert parse(changed) is None, f"{where}: byte {i} changed and still taken"
    assert nke(5) == [0x10, 0x40, 0x05, 0x45, 0x16] and checksum([0x7B, 0xFE]) == 0x79
    dut._log.info(f"MBUS model: {len(PRINTED)} printed telegrams rebuilt byte for byte")

    async def talk(case, *args, **kw):
        side = ModelSide(dut, **kw)
        try:
            await case(side, *args)
        finally:
            side.close()

    for case in CASES.values():
        await talk(case)
    for baud in (MIDDLE, SLOW):
        await talk(one_answer, baud)
    await talk(snd_nke, delay_bits=REPLY_MIN_BITS)
    await talk(rsp_fixed, delay_bits=REPLY_MIN_BITS)
    await talk(snd_nke, delay_bits=REPLY_MAX_BITS, delay_ps=REPLY_MAX_PS - TICK_PS)
    await talk(one_answer, SLOW, delay_bits=REPLY_MAX_BITS, delay_ps=REPLY_MAX_PS - TICK_PS)


@cocotb.test(timeout_time=60, timeout_unit="sec")
@no_late_at_end
async def test_mbus_model_bugs(dut):
    """No chip. Each planted error of the slave model (mbus_model.BUGS) makes the case named
    for it fail, so each check of the tests below can fail."""
    for bug, name in BUGS.items():
        side = ModelSide(dut, bug=bug)
        try:
            await CASES[name](side)
        except AssertionError as e:
            dut._log.info(f"MBUS planted {bug}: {name} fails: {str(e).splitlines()[0]}")
        else:
            raise AssertionError(f"planted {bug}: {name} passes")
        finally:
            side.close()


# ---------------------------------------------------------------- the chip
@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_mbus_snd_nke(dut):
    """9600 Baud, slave 5. Passes when the chip answers a SND_NKE to its own address and one
    to the test address 254 with the single character E5h (p.25, 5.4; p.24, A field)."""
    await run(dut, snd_nke)


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_mbus_rsp_fixed(dut):
    """9600 Baud, slave 5. Passes when the chip answers REQ_UD2 with the 25 characters of the
    RSP_UD example of p.35 (6.2), made from the address, CI field and 16 user data bytes."""
    await run(dut, rsp_fixed)


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_mbus_rsp_variable(dut):
    """9600 Baud, slave 2. Passes when the chip answers REQ_UD2 with the 37 characters of the
    RSP_UD example of p.43 (6.3.3), so with another address, CI field and data length."""
    await run(dut, rsp_variable)


@cocotb.test(timeout_time=500, timeout_unit="ms")
@no_late_at_end
async def test_mbus_fcb(dut):
    """9600 Baud, slave 1. Passes when the chip answers REQ_UD2 as 7Bh, as the same 7Bh again
    (the master repeats a telegram with the same FCB, p.23, 5.3) and as 5Bh, each time with
    its telegram."""
    await run(dut, fcb)


@cocotb.test(timeout_time=500, timeout_unit="ms")
@no_late_at_end
async def test_mbus_addresses(dut):
    """9600 Baud, slave 250. Passes when the chip stays silent on telegrams to 249, 0, 253 and
    255 (p.24, A field; p.26: no answer when the address does not match; 253 only after a
    selection, p.63) and answers those to 254 and 250 with A = 250 (p.30, 5.5.2)."""
    await run(dut, addresses)


@cocotb.test(timeout_time=600, timeout_unit="ms")
@no_late_at_end
async def test_mbus_faults(dut):
    """9600 Baud, slave 5. Passes when the chip gives no answer to a SND_NKE with one fault of
    the list of p.26 (5.4): start, parity or stop bit of a character, start character, check
    sum or stop character, and still answers a good SND_NKE 33 bit times later."""
    await run(dut, faults)


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_mbus_foreign_telegram(dut):
    """9600 Baud, slave 5. Passes when the chip follows a long frame to slave 9 to its end by
    the L field (p.22 and 23, 5.2) and so does not take the 10 40 05 45 16 inside its user
    data for a SND_NKE, then answers a real one."""
    await run(dut, foreign_telegram)


@cocotb.test(timeout_time=500, timeout_unit="ms")
@no_late_at_end
async def test_mbus_repeat_after_time_limit(dut):
    """9600 Baud, slave 5. Passes when the chip stays silent after a SND_NKE cut off after its
    A field for the master's whole time limit of 330 bit periods + 50 ms and answers the
    telegram that the master then repeats (p.26, 5.4)."""
    await run(dut, repeat_after_time_limit)


@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_mbus_2400(dut):
    """2400 Baud (p.45, 6.4.1, Fig. 24), slave 5. Passes when the chip, assembled for this
    rate, answers REQ_UD2 with the 9 characters of its RSP_UD, with bits of 1/2400 s."""
    await run(dut, one_answer, MIDDLE)


@cocotb.test(timeout_time=1000, timeout_unit="ms")
@no_late_at_end
async def test_mbus_300_ack(dut):
    """300 Baud, which every slave must be able to use (p.45, 6.4.1), slave 5. Passes when the
    chip, assembled for this rate, answers a SND_NKE with the single character E5h, with bits of
    1/300 s. The longer exchange at this rate, REQ_UD2 and RSP_UD, is test_mbus_300, which the
    default shard plan of test_all.yaml does not run (LONG of tools/ci_shards.py)."""
    await run(dut, one_ack, SLOW)


@cocotb.test(timeout_time=2000, timeout_unit="ms")
@no_late_at_end
async def test_mbus_300(dut):
    """300 Baud, which every slave must be able to use (p.45, 6.4.1), slave 5. Passes when the
    chip, assembled for this rate, answers REQ_UD2 with the 9 characters of its RSP_UD, with
    bits of 1/300 s."""
    await run(dut, one_answer, SLOW)
