# 찾기 옆 세 하트 시험의 칩 명령 순서(두 코어 적재, soft reset 과 run 한 바이트, deep capture 한 번, FIFO 재충전 한 바퀴)를 보드와 시뮬레이션이 함께 쓰는 모듈
"""The chip side sequence of the board test 'the search beside three harts', shared by the
board (beside_board.py, pe_demo's DemoChip, Python 3.6) and the simulation
(sim/test_beside_board.py, pehost.Chip on host_cocotb.CocotbPins).

Harts: core 0 hart 0 pel_auto2 (P0..P3), hart 1 UART transmitter (P4); core 1 hart 2 I2C
controller (P5 SCL, P6 SDA), hart 3 I2C target 0x42 on the same two pins (wired AND).

start():      load both cores (harts stopped), then one CTRL byte with soft reset and the
              run bits (the slot phase of the two harts of a core is then fixed, as in
              four_seq_v2.py of K2).
capture():    CAP_CFG (mask P4..P7, deep, prescale 0, a trigger), CAP_ARM, one round of
              traffic, wait until the 512 entries are full, STATUS of both cores, CAP_STOP,
              read the entries.
traffic():    one round: a UART burst of 4 bytes (core 0 FIFO), an I2C write of one
              register (0x84, 2, ptr, value) and its reply, an I2C read of three registers
              (0x85, 3) and its 4 reply bytes. Each command fits the 4-byte FIFO in one
              FIFO_W. The reply is checked against a model of the target's 4 registers.
"""
CTRL_SOFT_RESET = 4
H0, H1, H2, H3 = 1, 2, 8, 16
H_ALL = H0 | H1 | H2 | H3
# P4..P7
MASK = 0xF0
DEEP = 512
# UART start bit
TRIG_P4_FALL = (0x00, 0x00, 0x10 | 4)
# SDA (P6) falls while SCL (P5) is high
TRIG_I2C_START = (0x20, 0x20, 0x10 | 6)
# target 0x42
ADDR_W, ADDR_R = 0x84, 0x85
OK, NACK = 0xA0, 0xEE
# firmware/i2c_target.pe after reset
RESET_REGS = [0xA5, 0x5A, 0xC3, 0x3C]

# Capture runs: harts, image, trigger, which traffic.
RUNS = {
    "joint":     {"image": "beside", "harts": H_ALL, "trigger": TRIG_P4_FALL, "uart": True, "i2c": True},
    "solo_uart": {"image": "beside", "harts": H1, "trigger": TRIG_P4_FALL, "uart": True, "i2c": False},
    "solo_i2c":  {"image": "beside", "harts": H2 | H3, "trigger": TRIG_I2C_START, "uart": False, "i2c": True},
    "ctl_nop":   {"image": "ctl_ack_nop", "harts": H_ALL, "trigger": TRIG_P4_FALL, "uart": True, "i2c": True},
}


class Traffic(object):
    """Round k: UART bytes [0x55, k, ~k, 0x0F ^ k] (mod 256), I2C write reg[k % 4] = (0x30 + 7k) mod 256,
    then a read of the three registers after it. Keeps the model of the target's registers."""

    def __init__(self):
        self.k = 0
        self.regs = list(RESET_REGS)
        self.uart_sent = []
        self.i2c_ok = 0
        self.i2c_bad = []
        # clocks between FIFO polls (the simulation uses more, to save host operations)
        self.gap = 200

    def uart_bytes(self, k):
        return [0x55, k & 0xFF, (~k) & 0xFF, (0x0F ^ k) & 0xFF]

    def round(self, chip, uart=True, i2c=True, timeout_polls=2000, k=None, pause=None):
        """pause: the run bits of the capture run. The four bytes of the I2C write then go
        into the FIFO while hart 2 (the I2C controller) is stopped: CTRL with the same run
        bits but hart 2's, the FIFO_W, CTRL with all the run bits again (no soft reset bit).
        A stopped hart only skips its instructions (exec in src/pe_core.v), its PC, FIFO and
        pins stay. So the controller finds all four bytes when it starts and never waits for
        a host byte inside the transaction, however slow the host's bytes are (the board's
        SPI engine takes about 25 us a byte, the controller reads the pointer byte about
        24 us after START). None: the refill rounds, which only check the reply values."""
        if k is None:
            k = self.k
            self.k += 1
        if uart:
            b = self.uart_bytes(k)
            chip.fifo_write(b, core=0)
            self.uart_sent.append(b)
        if not i2c:
            return True
        ptr, val = k % 4, (0x30 + 7 * k) & 0xFF
        if pause is not None:
            chip.ctrl(pause & ~H2)
        chip.fifo_write([ADDR_W, 2, ptr, val], core=1)
        if pause is not None:
            chip.ctrl(pause)
        r1 = chip.fifo_read(1, polls=timeout_polls, gap=self.gap, core=1)
        self.regs[ptr] = val
        chip.fifo_write([ADDR_R, 3], core=1)
        r2 = chip.fifo_read(4, polls=timeout_polls, gap=self.gap, core=1)
        want = [OK, OK] + [self.regs[(ptr + i) % 4] for i in (1, 2, 3)]
        got = list(r1) + list(r2)
        if got == want:
            self.i2c_ok += 1
            return True
        if len(self.i2c_bad) < 20:
            self.i2c_bad.append({"round": k, "want": want, "got": got})
        else:
            self.i2c_bad.append(None)
        return False


    def restore(self, chip, timeout_polls=2000):
        """Write the four registers back to their reset values (before a capture, not recorded)."""
        bad = 0
        for ptr, val in enumerate(RESET_REGS):
            chip.fifo_write([ADDR_W, 2, ptr, val], core=1)
            if list(chip.fifo_read(1, polls=timeout_polls, gap=self.gap, core=1)) != [OK]:
                bad += 1
            self.regs[ptr] = val
        return bad == 0


# the round number whose bytes every capture sends
CAP_K = 0


def start(chip, images, image, harts):
    img = images["images"][image]
    c0, c1 = img["core0"], img["core1"]
    chip.load(c0["words"], c0["hart1"], None, harts=0, core=0)
    chip.load(c1["words"], c1["hart1"], None, harts=0, core=1)
    v0 = chip.verify(c0["words"], core=0)
    v1 = chip.verify(c1["words"], core=1)
    chip.ctrl(CTRL_SOFT_RESET | harts)
    return v0, v1


def capture(chip, run, traffic, polls=4000, gap=200, restore=True, fill=True, settle=3000, pause=True):
    """One capture with one round of traffic. Returns what the host read.
    The board uses the defaults. pause=False is the order of the first version (the I2C
    write sent while the controller runs), kept only for the simulation that shows why. The simulation skips the restore right after a soft reset
    (the registers already hold their reset values) and, with fill=False, stops the capture
    `settle` clocks after the round instead of waiting for 512 entries (the idle fillers)."""
    r = RUNS[run]
    restored = traffic.restore(chip) if (r["i2c"] and restore) else True
    chip.cap_cfg(MASK, 0, True, 0, r["trigger"])
    chip.cap_arm()
    ok = traffic.round(chip, r["uart"], r["i2c"], k=CAP_K, pause=r["harts"] if pause else None) and restored
    full = True
    if fill:
        try:
            chip.cap_wait(polls, gap)
        except Exception:
            full = False
    else:
        chip.p.wait(settle)
        full = False
    st0 = chip.status_raw(16, 0)
    st1 = chip.status_raw(16, 1)
    chip.cap_stop()
    n = ((st0[7] & 3) << 8) | st0[8]
    entries = chip.cap_read_deep(min(n, DEEP)) if n else []
    return {"kind": "capture", "run": run, "image": r["image"], "harts": r["harts"],
            "full": full, "cap_count": n, "cap_state": st0[0] & 3,
            "status0": list(st0), "status1": list(st1),
            "late0": st0[3] & 0x88, "late1": st1[3] & 0x88,
            "entries": [list(e) for e in entries], "traffic_ok": ok,
            "uart_sent": traffic.uart_sent[-1] if r["uart"] else None}
