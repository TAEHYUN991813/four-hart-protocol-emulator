# G6 보드 ILA 캡처의 SCK, MOSI, CS 를 샘플 단위 그대로 칩 RTL 에 넣어 MISO 를 보드와 비교하고, 전송 사이 SCK 가 high 로 뜨는지에 따라 lock 이 유지되는지 가르는 cocotb 판별 시험
"""Replay of the G6 board ILA capture (ila_pel6_gui.csv) on the chip RTL.

ILA clock = chip clock; pad_in bit 2 MOSI (to P0), bit 3 MISO (from P1), bit 4 CS (to P3),
bit 7 SCK (to P2). Each sample is applied for one clock, changed at the clock fall.
Firmware spi_device_pel_g474.pe, off 0 in data memory 0x00, as on the board.

Cases (REPLAY_CASE):
  fresh  the capture once, right after the load (launcher unlocked, as for a lock read)
  board  the capture as the lock read, SCK and CS held at the capture's last levels for
         GAP clocks (2 ms on the G474: SCK released, pulled high), the capture again as
         the judged read
  low    as board, but SCK held low wherever the capture has it high outside the 40
         SCK pulses (a host that drives its idle low between transfers)
The MISO bytes are taken as the G474 takes them: the chip's P1 one clock before each
SCK rise of the replayed SCK. Results are printed as 'G6R' lines.
"""
import csv
import os
import sys

import cocotb
from cocotb.triggers import ClockCycles, FallingEdge

HERE = os.path.dirname(os.path.abspath(__file__))
TEST = os.path.join(HERE, "..", "..", "..", "test")
sys.path.insert(0, os.path.join(TEST, "..", "tools"))
sys.path.insert(0, TEST)
from test import Bench  # noqa: E402

DATA_W = 0x12
MOSI, MISO, SCK, CS = 0, 1, 2, 3
GAP = int(os.environ.get("GAP", "100000"))


def load_ila(path):
    rows = list(csv.reader(open(path)))[2:]
    pad = [int(r[3], 16) for r in rows]
    uo = [int(r[5], 16) for r in rows]
    return pad, uo


def samples(pad, low_idle):
    s = [((p >> 7) & 1, (p >> 2) & 1, (p >> 4) & 1) for p in pad]   # SCK, MOSI, CS
    if low_idle:
        rises = [i for i in range(1, len(s)) if s[i][0] and not s[i - 1][0]]
        falls = [i for i in range(1, len(s)) if not s[i][0] and s[i - 1][0]]
        first, last = rises[0], falls[-1]
        s = [(0 if (i < first or i >= last) else v[0], v[1], v[2]) for i, v in enumerate(s)]
    return s


def decode(sck, miso):
    """bytes as the host reads them: MISO one sample before each SCK rise"""
    bits = [miso[i - 1] for i in range(1, len(sck)) if sck[i] and not sck[i - 1]]
    return [int("".join(map(str, bits[k:k + 8])), 2) for k in range(0, len(bits) - 7, 8)]


async def play(dut, b, s):
    miso, sck = [], []
    for v in s:
        await FallingEdge(dut.clk)
        b.drive(SCK, v[0])
        b.drive(MOSI, v[1])
        b.drive(CS, v[2])
        sck.append(v[0])
        miso.append((int(dut.uio_out.value) >> MISO) & 1)
    return sck, miso


async def hold(dut, b, v, n):
    await FallingEdge(dut.clk)
    b.drive(SCK, v[0])
    b.drive(MOSI, v[1])
    b.drive(CS, v[2])
    await ClockCycles(dut.clk, n)


@cocotb.test(timeout_time=2000, timeout_unit="ms")
async def test_g6_replay(dut):
    case = os.environ.get("REPLAY_CASE", "fresh")
    pad, uo = load_ila(os.environ["ILA_CSV"])
    s = samples(pad, case == "low")
    board_miso = [(p >> 3) & 1 for p in pad]
    board_uo1 = [(u >> 1) & 1 for u in uo]
    dut._log.info("G6R ILA pad MISO decodes to %s" % " ".join("%02x" % x for x in decode([v[0] for v in samples(pad, False)], board_miso)))

    b = Bench(dut)
    await b.start()
    b.drive(CS, 1)
    b.drive(SCK, s[0][0])
    b.drive(MOSI, s[0][1])
    with open(os.path.join(HERE, "spi_device_pel_g474.pe"), encoding="utf8") as f:
        text = f.read()
    await b.xfer([0x01, 0])
    await b.xfer([DATA_W, 0x00, 0])
    await b.run_program(text=text)
    await ClockCycles(dut.clk, 100)

    sck, miso = await play(dut, b, s)
    got = decode(sck, miso)
    ch_sim = [i for i in range(1, len(miso)) if miso[i] != miso[i - 1]]
    ch_ila = [i for i in range(1, len(board_uo1)) if board_uo1[i] != board_uo1[i - 1]]
    dut._log.info("G6R %s read 1: %s" % (case, " ".join("%02x" % x for x in got)))
    dut._log.info("G6R %s read 1 MISO (uio_out[1]) changes sim %s" % (case, ch_sim))
    dut._log.info("G6R %s read 1 MISO (uio_out[1]) changes ILA %s" % (case, ch_ila))
    if case == "fresh":
        return
    await hold(dut, b, s[-1], GAP)
    sck, miso = await play(dut, b, s)
    got = decode(sck, miso)
    ch_sim = [i for i in range(1, len(miso)) if miso[i] != miso[i - 1]]
    dut._log.info("G6R %s read 2 (after %d clocks): %s" % (case, GAP, " ".join("%02x" % x for x in got)))
    dut._log.info("G6R %s read 2 MISO changes sim %s" % (case, ch_sim))
