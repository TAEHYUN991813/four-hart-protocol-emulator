# ZCU104 보드 쪽: 칩이 디버그 포트의 host 가 되어 STM32F446 에 보낸 FIFO 명령과 돌아온 바이트를 시험 목록의 줄마다 모두 적는 스크립트 (판정 없음, Python 3.6)
"""usage (board, in the folder of pe_demo.py, PE_PRESET=6):  python3 -B f446dbg_board.py <images.json> <plan.tsv> <row id> [<row id> ...]

The program in the chip makes every clock edge and samples every bit; this script only hands it one command after the other
through the chip's host FIFO (both SWD and JTAG allow the clock to stop between two commands) and writes down what came back.

Lines written, one record of a few lines per row of the plan:
  ROW <id> <settings>          what runs
  S <command>:<reply> ...      setup of the port: at the start of a row, after a unit that went wrong (so that one error does not
                               spoil the next) and before every unit of the kinds that provoke errors
  U <k>.<try> <command>:<reply> ...      unit k: every command byte sent and every byte that came back, in hex; '!' = time-out
  END <id> ...                 number of units, seconds, the firmware's ERR byte (jtag), the chip's late flag
Nothing is repeated unless the plan's column 'tries' is above 1; then every try has its own line."""
import hashlib, json, os, sys, time

# commands of swd_host_gen.pe (docs/swd.md): bit 0 APnDP, bit 1 RnW, bits 3..2 A[3:2]; 0x10 line reset, 0x11 JTAG-to-SWD
RST, J2S = 0x10, 0x11
R_DPIDR, W_ABORT, R_CTRL, W_CTRL, W_SELECT, R_RDBUFF = 0x02, 0x00, 0x06, 0x04, 0x08, 0x0E
W_CSW, W_TAR, R_TAR, W_DRW, R_DRW = 0x01, 0x05, 0x07, 0x0D, 0x0F
BAD_REQ, BAD_DAT = 0x20, 0x40            # swd_ctl_parity.pe only: wrong parity in the request, in the write data
A_DCRDR, A_IDCODE = 0xE000EDF8, 0xE0042000
CSW_WORD = 0x23000002                    # 32-bit accesses, no address increment
S2J_CODE = 0xE73C                        # SWD-to-JTAG select sequence, sent LSB first on TMS
MAX_TIMEOUTS = 20                        # of one row; then the row ends early


def xs(x):
    x ^= (x << 13) & 0xFFFFFFFF
    x ^= x >> 17
    x ^= (x << 5) & 0xFFFFFFFF
    return x


def le(v):
    return [(v >> s) & 0xFF for s in (0, 8, 16, 24)]


def val(b):
    return b[0] | b[1] << 8 | b[2] << 16 | b[3] << 24


def pack(bits):
    out = [0] * ((len(bits) + 7) // 8)
    for i, b in enumerate(bits):
        out[i >> 3] |= (b & 1) << (i & 7)
    return out


def tms(bits):                           # jtag.pe command 0x01: TCK cycles with these TMS bits, no reply
    return ([0x01, len(bits)] + pack(bits), 0)


def shift(n, tdi):                       # jtag.pe command 0x02: n bits of TDI, TMS 1 on the last one; TDO comes back
    return ([0x02, n & 0xFF, n >> 8] + list(tdi), (n + 7) // 8)


def rd(c):
    return ([c], 5)


def wr(c, v):
    return ([c] + le(v), 1)


TO_DR = [1] * 8 + [0, 1, 0, 0]           # Test-Logic-Reset, Run-Test/Idle, Select-DR, Capture-DR, Shift-DR
TO_IR = [1] * 8 + [0, 1, 1, 0, 0]        # Test-Logic-Reset, Run-Test/Idle, Select-DR, Select-IR, Capture-IR, Shift-IR
IR_TO_DR = [1, 0, 1, 0, 0]               # Update-IR, Run-Test/Idle, Select-DR, Capture-DR, Shift-DR
TO_IDLE = [1, 0]                         # Update-xR, Run-Test/Idle
RESET = [([RST], 1), rd(R_DPIDR)]        # line reset, then the read of DPIDR that RM0390 33.8.3 asks for
AP_SETUP = [([J2S], 1), rd(R_DPIDR), wr(W_ABORT, 0x1E), wr(W_SELECT, 0), wr(W_CTRL, 0x50000000), rd(R_CTRL), rd(R_CTRL), wr(W_CSW, CSW_WORD), rd(R_CTRL)]
S2J = [tms([1] * 56 + [(S2J_CODE >> i) & 1 for i in range(16)] + [1] * 8)]


def unit(kind, w):
    """The commands of one unit; w is the unit's random word."""
    n = w ^ 0xFFFFFFFF
    return {
        "jraw": lambda: unit("jid", w),
        "jid": lambda: [tms(TO_DR), shift(72, [w & 0xFF] + [0xFF] * 8), tms(TO_IDLE)],
        "jby": lambda: [tms(TO_IR), shift(9, [0xFF, 0x01]), tms(IR_TO_DR), shift(34, le(w) + [0]), tms(TO_IDLE)],
        "swid": lambda: RESET,
        "star": lambda: RESET + [wr(W_TAR, w), rd(R_TAR), rd(R_RDBUFF), rd(R_CTRL)],
        "sdcr": lambda: RESET + [wr(W_TAR, A_DCRDR), wr(W_DRW, w), rd(R_DRW), rd(R_RDBUFF), rd(R_CTRL)],
        "smcu": lambda: RESET + [wr(W_TAR, A_IDCODE), rd(R_DRW), rd(R_RDBUFF), rd(R_CTRL)],
        "creq": lambda: RESET + [wr(W_TAR, w), wr(W_TAR | BAD_REQ, n)] + RESET + [rd(R_TAR), rd(R_RDBUFF), rd(R_CTRL)],
        "cdat": lambda: RESET + [wr(W_TAR, w), wr(W_TAR | BAD_DAT, n), rd(R_CTRL), rd(R_TAR), wr(W_ABORT, 0x08), rd(R_CTRL), rd(R_TAR), rd(R_RDBUFF), rd(R_CTRL)],
        "cnod": lambda: [([RST], 1), rd(R_CTRL), rd(R_DPIDR), rd(R_CTRL)],
    }[kind]()


PROVOKED = ("creq", "cdat", "cnod")       # units that provoke errors: the port is set up again before each of them
SETUP = {"jraw": [], "jid": S2J, "jby": S2J, "swid": [([J2S], 1), rd(R_DPIDR)]}      # every other kind: AP_SETUP. jraw: no setup, it shows in which mode the port is found


def plausible(kind, w, got):
    """What a debugger can see without knowing the answer: all ACKs OK, parity right, what was written comes back."""
    if None in got:
        return False
    if kind in ("jid", "jraw"):
        return got[1][8] == w & 0xFF
    if kind == "jby":
        return got[1] == [0x11, 0] and sum(b << 8 * i for i, b in enumerate(got[3])) == w << 2      # IEEE 1149.1: each instruction scan starts with 1, 0
    regs = [g for g in got if len(g) == 5] + [g for g in got[1:] if len(g) == 1]
    if any(g[-1] & 0x0F != 1 for g in regs):
        return False
    return kind not in ("star", "sdcr") or val(got[-2]) == w


class Row:
    def __init__(self, chip, img, row, say, timeout_exc):
        self.chip, self.img, self.r, self.say, self.exc = chip, img, row, say, timeout_exc
        self.jtag = row["prog"].startswith("jtag")
        self.timeouts = 0

    def load(self):
        h, r = self.r["half"], self.r
        data = {0: [h >> 8, h & 0xFF]} if self.jtag else {0: [h & 0xFF, h >> 8, 0, r["idle"]]}   # jtag.pe: high byte first; swd_host_gen.pe: low byte first
        self.chip.stop()
        self.chip.fifo_drain()          # nothing of an earlier command may be taken for the next reply
        self.chip.load(self.img[r["prog"]]["words"], 0, data, 1)

    def run_list(self, tag, cmds):
        """Send the commands one after the other; a time-out ends the list and loads the program again."""
        got, txt = [], []
        for c, n in cmds:
            try:
                self.chip.fifo_write(c)
                b = list(self.chip.fifo_read(n)) if n else []
                txt.append("%s:%s" % (bytes(bytearray(c)).hex(), bytes(bytearray(b)).hex()))
                got.append(b)
            except self.exc:
                txt.append("%s:!" % bytes(bytearray(c)).hex())
                got += [None] * (len(cmds) - len(got))
                self.timeouts += 1
                self.load()
                break
        self.say("%s %s" % (tag, " ".join(txt)))
        return got

    def run(self):
        r = self.r
        self.say("ROW %s kind=%s prog=%s words=%s half=%d idle=%d n=%d seed=%08x tries=%d role=%s ntrst=%d t=%d" % (
            r["id"], r["kind"], r["prog"], self.img[r["prog"]]["words_sha256"][:16], r["half"], r["idle"], r["n"], r["seed"], r["tries"], r["role"], r["ntrst"], time.time()))
        setup = SETUP.get(r["kind"], AP_SETUP)
        self.load()
        if setup:
            self.run_list("S", setup)
        x, t0, done, again = r["seed"], time.time(), 0, 0
        for k in range(r["n"]):
            x = xs(x)
            if r["kind"] in PROVOKED and k:
                self.run_list("S", setup)
            for t in range(r["tries"]):
                ok = plausible(r["kind"], x, self.run_list("U %d.%d" % (k, t), unit(r["kind"], x)))
                if not ok and setup and r["kind"] not in PROVOKED and r["ntrst"]:
                    self.run_list("S", setup)
                    again += 1
                if ok:
                    break
            done += 1
            if self.timeouts > MAX_TIMEOUTS:
                break
        if self.jtag:                    # 0x01 has no reply: let the last TCK cycles finish before ERR is read
            self.chip.p.wait(16 * r["half"] + 400)
        late, err = self.chip.late(0), self.chip.data_read(2, 1)[0] if self.jtag else 0
        self.say("END %s units=%d seconds=%.1f setups=%d timeouts=%d err=%d late=%d%d" % (r["id"], done, time.time() - t0, again, self.timeouts, err, late[0], late[1]))


COLUMNS = ("id", "kind", "prog", "half", "idle", "n", "seed", "tries", "ntrst", "role")


def read_plan(path):
    rows = []
    for line in open(path):
        if line.strip() and not line.startswith("#"):
            f = line.rstrip("\n").split("\t")
            assert len(f) == len(COLUMNS), line
            r = dict(zip(COLUMNS, f))
            for c in ("half", "idle", "n", "tries", "ntrst"):
                r[c] = int(r[c])
            r["seed"] = int(r["seed"], 16)
            rows.append(r)
    return rows


def main():
    if os.environ.get("PE_PRESET") != "6":
        sys.exit("PE_PRESET=6 required")
    from pe_demo import open_chip
    from pehost.chip import HostTimeout
    img = json.load(open(sys.argv[1]))
    for name, i in img.items():
        assert hashlib.sha256(b"".join(x.to_bytes(2, "big") for x in i["words"])).hexdigest() == i["words_sha256"], name
    rows = {r["id"]: r for r in read_plan(sys.argv[2])}
    chip = open_chip()
    say = lambda s: print(s, flush=True)
    try:
        chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
        say("BOARD_READY rtl_rev=0x%02x rows=%s" % (chip.status().rtl_rev or 0, ",".join(sys.argv[3:])))
        for i in sys.argv[3:]:
            Row(chip, img, rows[i], say, HostTimeout).run()
    finally:                             # both harts stopped and a soft reset: the chip lets go of its pins
        chip.stop()
        chip.soft_reset()
        time.sleep(0.002)
        oe = chip.p.io.rd(0x08) >> 16 & 0xFF
        say("CHIP_RELEASED uio_oe=0x%02x %s" % (oe, "OK" if oe == 0 else "NOT_RELEASED"))
    say("BOARD_END")


if __name__ == "__main__":
    main()
