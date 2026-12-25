# 칩 jtag.pe 로 G474 TAP 두 개의 IDCODE 64 비트와 BYPASS 길이를 읽는 host 순서(보드 jtag_board.py 와 시뮬 test_jtag_board.py 가 같이 씀, Python 3.6)
"""The host side of the G474 JTAG board run, shared by the board (jtag_board.py, pe_demo's
DemoChip) and the simulation (test_jtag_board.py, pehost.Chip on host_cocotb).

firmware/jtag.pe with TCK = P0, TMS = P2, TDI = P3, TDO = P1 (asm_jtag.py), hart 0 only.
FIFO commands: 0x01 n t... (n TCK cycles with TMS bits t, LSB first), 0x02 nl nh d... (shift
n bits of TDI d, TMS 1 on the last bit, reply ceil(n/8) TDO bytes, LSB first, last byte right
aligned). HALF (data memory 0, 1) is read once when the firmware starts, so each TCK speed
is a load of its own.

One run (run()) at one HALF:
  idcode  TAP reset (TMS 1 x 8), Run-Test/Idle, Shift-DR; 72 bits: TDI 0x5A then 64 ones.
          TDO bits 0..63 are the two IDCODEs (the TAP next to TDO first), bits 64..71 give
          back the first TDI byte 0x5A, so the DR path is 64 bits long.
  ir      TAP reset, Shift-IR; 9 bits (5 + 4) of ones = BYPASS in both TAPs. TDO = the two
          IR capture values.
  bypass  Update-IR, Run-Test/Idle, Shift-DR; 32 bits TDI 0xC35AFFFF. With both TAPs in
          BYPASS the DR path is 2 bits: TDO = TDI << 2, bits 0 and 1 = 0.
  err     data memory 2 (the firmware's unknown-command byte), 0 when all went well.
"""

HALVES = (10, 100)   # TCK half period in ticks of 2 clocks: 1.25 MHz and 125 kHz at 50 MHz
ERR = 2

TO_SHIFT_DR = [1] * 8 + [0, 1, 0, 0]       # reset, Run-Test/Idle, Select-DR, Capture-DR, Shift-DR
TO_SHIFT_IR = [1] * 8 + [0, 1, 1, 0, 0]    # reset, Run-Test/Idle, Select-DR, Select-IR, Capture-IR, Shift-IR
UPD_TO_SHIFT_DR = [1, 0, 1, 0, 0]          # Exit1-IR -> Update-IR, Run-Test/Idle, Select-DR, Capture-DR, Shift-DR
UPD_TO_IDLE = [1, 0]                       # Exit1-xR -> Update-xR, Run-Test/Idle

IDCODE_BITS, IDCODE_TDI = 72, [0x5A] + [0xFF] * 8
IR_BITS, IR_TDI = 9, [0xFF, 0x01]
BYPASS_BITS, BYPASS_TDI = 32, [0xFF, 0xFF, 0x5A, 0xC3]


def pack(bits):
    out = [0] * ((len(bits) + 7) // 8)
    for i, b in enumerate(bits):
        out[i >> 3] |= (b & 1) << (i & 7)
    return out


def tms(chip, bits):
    chip.fifo_write([0x01, len(bits)] + pack(bits))


def shift(chip, n, tdi):
    chip.fifo_write([0x02, n & 0xFF, n >> 8] + list(tdi))
    return chip.fifo_read((n + 7) // 8)


def run(chip, words, half):
    """Load jtag.pe with this HALF, run the three scans; returns {step: TDO bytes, 'err': n}."""
    chip.load(words, 0, {0: [half >> 8, half & 0xFF]}, harts=1)
    out = {"half": half}
    tms(chip, TO_SHIFT_DR)
    out["idcode"] = shift(chip, IDCODE_BITS, IDCODE_TDI)
    tms(chip, UPD_TO_IDLE)
    tms(chip, TO_SHIFT_IR)
    out["ir"] = shift(chip, IR_BITS, IR_TDI)
    tms(chip, UPD_TO_SHIFT_DR)
    out["bypass"] = shift(chip, BYPASS_BITS, BYPASS_TDI)
    tms(chip, UPD_TO_IDLE)
    chip.p.wait(16 * half + 400)   # 0x01 has no reply: let the last two TCK cycles finish
    out["err"] = chip.data_read(ERR, 1)[0]
    return out


def value(data):
    """TDO bytes (LSB first) as one integer."""
    v = 0
    for i, b in enumerate(data):
        v |= (b & 0xFF) << (8 * i)
    return v
