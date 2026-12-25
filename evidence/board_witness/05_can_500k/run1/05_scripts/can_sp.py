# 송신 readback 을 sample point 로 옮긴 새 can_gen(306d136)을 새 설정 배치(26 바이트)로 돌리는 보드 실행기
# usage (ZCU104): sudo python3 can_sp.py images_can_sp.json <secs> <kbps 125|250|500> [ID:HEX ...]
import sys
args = sys.argv[1:]
sys.argv = ["pe_demo.py"]
import pe_demo as P  # noqa: E402
import pehost.chip as C  # noqa: E402

P.CAN_RATES = {125: (200, 150, 25), 250: (100, 75, 16), 500: (50, 38, 6)}   # BIT, SP, SJW in 40 ns ticks


def can_settings(bit, sp, sjw):
    """firmware/can_gen.pe at 306d136: TS1, WIN, RST, TT1 = SP-3, BIT, filter, TXREQ, 19..23 = 0, TT2 = BIT-SP-8"""
    win = bit - sp + sjw - 4
    rst = bit - 7 - win
    img = []
    for v in (sp - 6, win, rst, sp - 3, bit):
        img += [v >> 8, v & 0xFF]
    img += [0] * 8 + [0] + [0] * 5
    tt2 = bit - sp - 8
    return img + [tt2 >> 8, tt2 & 0xFF]


P.can_settings = can_settings


def write_draining(chip, data, polls=2000):
    """Request bytes to the input FIFO; while it has no room, take the output FIFO bytes so the
    core is never left waiting to send a record while the host waits to send a request."""
    data, i, got = list(data), 0, []
    while i < len(data):
        room = C.FIFO_DEPTH - ((chip.status_raw(4)[3] >> 4) & 7)
        if room > 0:
            chip.xfer([chip._cmd(C.CMD_FIFO_W, 0)] + data[i:i + room])
            i += room
            continue
        got += chip.fifo_drain()
        polls -= 1
        if polls < 0:
            raise C.HostTimeout("input FIFO stays full (%d of %d bytes sent)" % (i, len(data)))
    return got


def cmd_can2(path, seconds, kbps, tx):
    """cmd_can with the docs/can.md host rule: when 0x81 does not come within two longest frames
    (160 bits each), read TXREQ (data 18) and OVR (data 23); TXREQ 0 with OVR above its value
    before the request means "acked, record dropped"."""
    import json, time
    img = json.load(open(path))["can_gen"]
    chip = P.open_chip()
    chip.p.usb_detach(False)
    chip.p.route_can(True)
    sett = P.can_settings(*P.CAN_RATES[kbps])
    chip.load(img["words"], img["hart1"], {0: sett}, 3)
    back = chip.data_read(0, len(sett))
    print("can_gen loaded, %d kbit/s, settings %s" % (kbps, "ok" if list(back) == sett else "BAD %s" % back), flush=True)
    time.sleep(0.01)
    wait = 2 * 160 * P.CAN_RATES[kbps][0] * 40e-9 + 0.002
    queue, buf, counts, t0, busy = list(tx), [], {}, time.time(), None
    while time.time() - t0 < seconds:
        if queue and busy is None:
            ident, data, ide = queue.pop(0)
            ovr0 = chip.data_read(23, 1)[0]
            buf += write_draining(chip, P.can_request(ident, data, ide))
            busy = (time.time(), ovr0, ident)
            print("%8.3f TX request %s id=0x%X data=%s" % (time.time() - t0, "ext" if ide else "std",
                                                          ident, " ".join("%02X" % d for d in data)), flush=True)
        buf += chip.fifo_drain()
        while len(buf) >= P.CAN_REC:
            rec, buf = buf[:P.CAN_REC], buf[P.CAN_REC:]
            status, text = P.can_decode(rec)
            counts[status] = counts.get(status, 0) + 1
            if status == 0x81:
                busy = None
            print("%8.3f REC %02x %-16s %s" % (time.time() - t0, status, P.CAN_STATUS.get(status, "?"), text), flush=True)
        if busy is not None and time.time() - busy[0] > wait:
            txreq, ovr = chip.data_read(18, 1)[0], chip.data_read(23, 1)[0]
            if txreq == 0 and ovr != busy[1]:
                counts["dropped"] = counts.get("dropped", 0) + 1
                print("%8.3f id=0x%X acked, record dropped (OVR %d -> %d)" % (time.time() - t0, busy[2], busy[1], ovr), flush=True)
                busy = None
            else:
                busy = (time.time(), busy[1], busy[2])
    st = chip.data_read(19, 5)
    print("TEC %d bus-off %d REC %d STATE %d OVR %d" % tuple(st))
    print("RESULT " + " ".join("%s:%d" % ((("%02x" % k) if isinstance(k, int) else k), v) for k, v in sorted(counts.items(), key=str)), flush=True)
    chip.stop()


cmd_can2(args[0], int(args[1]), int(args[2]), [P._can_arg(x) for x in args[3:]])
