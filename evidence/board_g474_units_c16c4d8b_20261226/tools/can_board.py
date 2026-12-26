# ZCU104 보드 쪽: 칩에 can_gen(코어 0)과 relay2(코어 1)를 올리고 난수 프레임 목록을 보내면서 받은 기록을 G474 의 목록과 비교해 개수를 찍는 스크립트
# usage (board, from the folder of pe_demo.py):
#   python3 -B can_board.py <images.json> <key> <seconds> <kbit> <n_tx> <seed_tx> <n_rx> <seed_rx> [f0=<value>/<mask>]
#   tx: the frames the chip sends, rx: the frames the G474 sends (n_rx at least 1)
#   f0: the chip's receive filter (hex, docs/can.md, Filter) on SOF and the first seven identifier bits: the host gets only the
#   frames of the G474 with (byte & mask) = value, and every frame that won against one of the chip's (status 0x21)
# The first frame of the G474 is the start signal: before it nobody would acknowledge the chip's frames.
# Host time: a record is 18 bytes through a FIFO of 4, so 5 x (STATUS of 5 bytes + FIFO_R) = 48 SPI bytes. DemoChip.xfer
# needs at least 4 register accesses a byte, about 6 us each: 1.2 ms a record, about 1 ms a request. The chip keeps two
# finished records (docs/can.md, Overrun count). Between two frames of the G474 the host reads at most two records and
# writes one request, 3.4 ms, so gap_us = 10000 leaves 6 ms for the other work of Python and Linux. loop_max_ms below
# is the longest time between two looks at the FIFO, to check that on the board.
# No gap prevents one documented loss: when a frame of the G474 ends while a request is being written, hart 0 still holds
# its record when the chip starts its own frame, and the 0x81 record of that own frame is dropped. The frame itself is sent
# and acknowledged (TXREQ 0, OVR one higher). It is counted as tx_drop, not as an error; the G474 checks the frame.
import json, os, sys, time
from pe_demo import CAN_RATES, CAN_REC, can_request, can_settings, open_chip
from can_frames import CHIP, G474, can_frames

TXREQ, TEC, LOST = 18, 19, 26   # data memory of can_gen.pe; 19 to 23: TEC, bus off, REC, STATE, OVR; can_gen_join.pe: 26 and 27, lost arbitrations
path, key, limit = sys.argv[1], sys.argv[2], float(sys.argv[3])
kbit, n_tx, seed_tx, n_rx, seed_rx = [int(a) for a in sys.argv[4:9]]
f0 = [int(a, 16) for a in sys.argv[9][3:].split("/")] if len(sys.argv) > 9 else [0, 0]
here = os.path.dirname(os.path.abspath(__file__))
ready, end = os.path.join(here, "K3B_READY"), os.path.join(here, "K3B_END")
for f in (ready, end):
    if os.path.exists(f):
        os.remove(f)
img = json.load(open(path))[key]
mine, theirs = can_frames(n_tx, seed_tx, CHIP), can_frames(n_rx, seed_rx, G474)
passes = [((f[1] >> 22 if f[0] else f[1] >> 4) ^ f0[0]) & f0[1] == 0 for f in theirs]    # the byte: SOF 0, then identifier bits 10 to 4
last_pass = max([i for i, x in enumerate(passes) if x] or [-1])
own_wait = 2 * 160 / (kbit * 1e3)               # two longest frames: after that the rule of docs/can.md for a dropped 0x81 record
count, diffs = {}, []                           # records by status, differences as text
tx_ok = tx_drop = tx_bad = rx_ok = rx_miss = rx_filt = rx_bad = lost_low = lost_high = 0       # lost_*: lost arbitrations by the identifier that won
sent = got = 0                                  # own frames finished, place in the G474's list
busy = None                                     # own frame on its way: (time, OVR before the request, done and without a record at the last look)
state_done = done_s = None
loop_max = 0.0


def rec_frame(rec):
    """The frame of a complete record as (extended, identifier, data), else None (docs/can.md, Host framing)."""
    full, left = rec[0] - 0x43, rec[1]
    bits = "".join("{:08b}".format(b) for b in rec[3:3 + full])
    if full < 15 and left < 8:
        bits += "{:08b}".format(rec[3 + full])[left:]
    if len(bits) < 35:
        return None
    ide = int(bits[13])
    h = 39 if ide else 19
    n = int(bits[h - 4:h], 2)
    if len(bits) != h + 8 * n + 16 or bits[32 if ide else 12] == "1":   # 15 CRC bits and the delimiter; no remote frame
        return None
    return ide, int(bits[1:12] + (bits[14:32] if ide else ""), 2), [int(bits[h + 8 * k:h + 8 * k + 8], 2) for k in range(n)]


def order(f):
    """The bits that decide an arbitration, first bit first; the smaller one wins (Bosch CAN 2.0, 3.1.1)."""
    return ("{:011b}11{:018b}0".format(f[1] >> 18, f[1] & 0x3FFFF) if f[0] else "{:011b}000".format(f[1])) + "0" * 20


def text(f):
    return "none" if f is None else "%s %X [%s]" % ("ext" if f[0] else "std", f[1], " ".join("%02X" % b for b in f[2]))


def take(rec):
    """Count one record and compare it with the list it belongs to."""
    global tx_ok, tx_bad, rx_ok, rx_miss, rx_filt, rx_bad, sent, got, busy, lost_low, lost_high
    status, f = rec[2], rec_frame(rec)
    count[status] = count.get(status, 0) + 1
    if status == 0x81:                          # own frame, acknowledged
        if busy is not None and f == mine[sent]:
            tx_ok += 1
        else:
            tx_bad += 1
            diffs.append("tx %d: want %s, record %s" % (sent, text(mine[sent]) if busy is not None else "none", text(f)))
        if busy is not None:
            sent, busy = sent + 1, None
    elif status in (0x01, 0x21):                # a frame of the G474; 0x21: the chip lost the arbitration against it
        if status == 0x21 and f and sent < n_tx:
            low = order(f) < order(mine[sent])
            lost_low, lost_high = lost_low + low, lost_high + (not low)
        if f in theirs[got:]:
            k = theirs.index(f, got)
            skip = sum(passes[got:k])
            rx_filt += k - got - skip
            if skip:
                rx_miss += skip
                diffs.append("rx %d to %d: no record" % (got, k - 1))
            if status == 0x01 and not passes[k]:
                rx_bad += 1
                diffs.append("rx %d: %s should not have passed the filter" % (k, text(f)))
            rx_ok, got = rx_ok + 1, k + 1
        else:
            rx_bad += 1
            diffs.append("rx %d: want %s, record %s" % (got, text(theirs[got]) if got < n_rx else "none", text(f)))


def state(chip):
    v, w = chip.data_read(TEC, 5), chip.data_read(LOST, 2)
    return "TEC=%d BUSOFF=%d REC=%d STATE=%d OVR=%d LOST=%d late=%d%d%d%d" % (tuple(v) + (w[0] | w[1] << 8,) + chip.late(0) + chip.late(1))


chip = open_chip()
t0 = time.time()
try:
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
    c0, c1, sett = img["core0"], img["core1"], can_settings(*CAN_RATES[kbit])
    sett[10:12] = f0
    chip.load(c0["words"], c0["hart1"], {0: sett, LOST: [0, 0]}, 0, 0)
    chip.load(c1["words"], c1["hart1"], None, c0["harts"] | c1["harts"], 1)
    back = list(chip.data_read(0, len(sett)))
    sett_ok = back[:18] + back[24:] == sett[:18] + sett[24:]     # 18 to 23 are the chip's own
    chip.p.spi_slave(True)
    open(ready, "w").write("%.3f %s %d words\n" % (time.time(), key, len(c0["words"]) + len(c1["words"])))
    print("%.3f CAN_BOARD_READY %s %d kbit/s, settings %s, tx %d seed %d, rx %d seed %d" % (
        time.time(), key, kbit, "ok" if sett_ok else "DIFFER", n_tx, seed_tx, n_rx, seed_rx), flush=True)
    buf, t0 = [], time.time()
    last = first = None
    while time.time() - t0 < limit and not os.path.exists(end):
        now = time.time()
        loop_max, last = max(loop_max, now - last if last else 0), now
        buf += chip.fifo_drain()
        while len(buf) >= CAN_REC:
            first = first or now
            take(buf[:CAN_REC])
            buf = buf[CAN_REC:]
        if busy is None and sent < n_tx and first:
            ide, ident, data = mine[sent]
            ovr = chip.data_read(TEC + 4)[0]
            chip.fifo_write(can_request(ident, data, ide))
            busy = (time.time(), ovr, False)
        elif busy is not None and not buf and now - busy[0] > own_wait:
            v = chip.data_read(TXREQ, 6)
            buf += chip.fifo_drain()            # a record that came in between shows here
            gone = v[0] == 0 and not buf        # sent and acknowledged, and no record of it here
            if gone and (v[5] != busy[1] or busy[1] == 255 and busy[2]):       # its record was dropped
                tx_drop, sent, busy = tx_drop + 1, sent + 1, None
            else:
                busy = (now, busy[1], gone)     # OVR stops at 255: from there on, two looks own_wait apart without a record
        if state_done is None and sent == n_tx and got > last_pass:
            state_done, done_s = state(chip), now - first
finally:
    try:
        for i, d in enumerate(diffs[:10]):
            print("CAN_DIFF %d %s" % (i + 1, d))
        print("CAN_COUNT records " + " ".join("%02x:%d" % kv for kv in sorted(count.items())))
        print("CAN_LIST tx_ok=%d tx_drop=%d tx_bad=%d tx_left=%d rx_ok=%d rx_miss=%d rx_bad=%d rx_left=%d diffs=%d lost_low=%d lost_high=%d rx_filt=%d" % (
            tx_ok, tx_drop, tx_bad, n_tx - sent, rx_ok, rx_miss, rx_bad, sum(passes[got:]), len(diffs), lost_low, lost_high, rx_filt + (n_rx - got) - sum(passes[got:])))
        print("CAN_STATE done %s, done_s=%s loop_max_ms=%.1f" % (state_done, "%.3f" % done_s if state_done else None, loop_max * 1e3))
        print("CAN_STATE end  %s" % state(chip))
    finally:
        chip.p.spi_slave(False)
        chip.stop()
        print("%.3f CAN_BOARD_END after %.1f s (%s)" % (time.time(), time.time() - t0,
              "END file" if os.path.exists(end) else "time limit or error"), flush=True)
