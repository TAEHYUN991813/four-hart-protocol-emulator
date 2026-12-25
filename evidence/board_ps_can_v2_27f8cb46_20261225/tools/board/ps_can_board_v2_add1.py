#!/usr/bin/env python3
# ZCU104 보드 쪽 CAN v2 ADD1: 대조군 C1(칩 125, PS 250, 프레임 하나)과 C2(칩 멈춤)만 다시 하는 스크립트. 호스트 FIFO 호출마다 시간 제한, 스크립트 전체 제한, 끝나면 칩 정지(ps_hosts, ps_can_board_v2.py 의 새 이름 사본)
"""Run on the ZCU104 as root through zcu_exec_y03.sh mmio ps_hosts ..., next to pe_demo.py, pehost/,
ps_can_board.py (v1) and ps_can_board_v2.py (stamped v2; only its Bm class is used, unchanged) and ps_can_bm.

  python3 ps_can_board_v2_add1.py c1 <can0_ref Hz> <PS kbit/s> <out prefix>
        the chip runs can_gen.pe at another rate (loaded by `ps_can_board.py up ... 125`); ONE chip -> PS frame:
        fifo_write of the request (limit 5 s), ps_can_bm recv 500 ms, fifo_read of one record (limit 5 s),
        DATA_R 18..23 (TXREQ, TEC low/high, REC, state, OVR), then both harts stopped and preset 0.
        A time limit counts as "DIFFERS: the chip got no ACK".
  python3 ps_can_board_v2_add1.py c2 <can0_ref Hz> <PS kbit/s> <out prefix>
        the chip loaded but stopped: one PS frame (as v2 send1), then preset 0 and the chip stopped again.
The whole script is limited to TOTAL_S seconds (a watchdog thread raises in the main thread, the cleanup runs);
the runner adds `timeout` on the board (shorter than its ZE_TIMEOUT), so no command keeps the board lock.
"""
import os
import signal
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps_can_board as v1        # noqa: E402
import ps_can_board_v2 as v2     # noqa: E402

TOTAL_S = 60
CALL_S = 5.0


class Limit(Exception):
    pass


class Total(BaseException):        # the whole-script limit or SIGTERM: not caught by limited()
    pass


def _raise(signum, frame):
    raise Limit("signal %d" % signum)


def _total(signum, frame):
    raise Total("signal %d" % signum)


def limited(fn, seconds):
    """fn() with a time limit (ITIMER_REAL -> SIGALRM -> Limit in this thread). Returns (result, None) or (None, reason)."""
    signal.setitimer(signal.ITIMER_REAL, seconds)
    try:
        return fn(), None
    except Limit:
        return None, "TIME LIMIT %.0f s" % seconds
    except Exception as e:                       # HostTimeout of pehost and the like
        return None, "%s: %s" % (type(e).__name__, e)
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)


def watchdog():
    signal.signal(signal.SIGALRM, _raise)
    signal.signal(signal.SIGTERM, _total)
    signal.signal(signal.SIGUSR1, _total)
    pid = os.getpid()
    t = threading.Timer(TOTAL_S, lambda: os.kill(pid, signal.SIGUSR1))
    t.daemon = True
    t.start()
    return t


def chip_state(c):
    d = c.data_read(18, 6)
    return "TXREQ %d TEC %d REC %d STATE %d OVR %d" % (d[0], d[2] * 256 + d[1], d[3], d[4], d[5])


def chip_off(c, out):
    for what, fn in (("stop", c.stop), ("preset 0", lambda: c.p.preset(0))):
        _, err = limited(fn, CALL_S)
        if err:
            out.append("CAN_ADD1_CLEANUP %s failed: %s" % (what, err))


def main(a):
    mode = a[0]
    if mode not in ("c1", "c2"):
        print(__doc__)
        return 2
    ref, kb, pre = int(a[1]), int(a[2]), a[3]
    wd = watchdog()
    out = []
    c = v1.chip()
    bm = None
    try:
        with open(pre + "_bm.txt", "a") as log:
            try:
                bm = v2.Bm(ref, kb, log)
                if mode == "c1":
                    out.append("CAN_BM %s" % bm.init)
                    before = bm.status()
                    ident, ide, data = v1.frames(1, 1)[0]
                    _, werr = limited(lambda: c.fifo_write(v1.request(ident, data, ide)), CALL_S)
                    got = None
                    if not werr:
                        r = bm.cmd("recv 500").split()
                        if len(r) >= 4 and r[1] != "none":
                            got = (int(r[1], 16), int(r[2]), list(bytes.fromhex(r[4])) if len(r) > 4 else [])
                        rec, rerr = limited(lambda: c.fifo_read(v1.REC_LEN, polls=500), CALL_S)
                    else:
                        rec, rerr = None, "not read (request not written)"
                    st, bits = v1.record_bits(rec) if rec else (-1, [])
                    cs, cerr = limited(lambda: chip_state(c), CALL_S)
                    chip_off(c, out)
                    after = bm.status()
                    want = v1.frame_fields(ident, data, ide)
                    good = got == (ident, ide, data) and st == 0x81 and bits[:len(want)] == want
                    if werr or rerr:
                        verdict = "DIFFERS: the chip got no ACK (%s)" % (werr or rerr)
                    elif not good:
                        verdict = "DIFFERS: chip record status %s, PS %s" % ("0x%02x" % st, "got" if got else "NOTHING")
                    else:
                        verdict = "SAME: the frame went through at mismatched rates"
                    out.append("CAN_C1 one chip -> PS frame id %08x: fifo_write %s; PS recv %s; chip record %s; chip %s" % (
                        ident, werr or "ok", "got" if got else "NOTHING", rerr or "status 0x%02x" % st, cerr or cs))
                    out.append("CAN_SUMMARY %d/1 frames right; %s" % (good, after))
                    out.append("CAN_C1_VERDICT %s; PS before %s" % (verdict, before))
                else:
                    before = bm.status()
                    sent = bm.cmd("send 123 0 55aa").split()[1]
                    time.sleep(1.0)
                    after = bm.status()
                    out.append("CAN_NOACK one PS frame with the chip stopped (send %s): before %s; after 1 s %s" % (sent, before, after))
            except (Limit, Total) as e:
                out.append("CAN_ADD1_STOP script limit %d s reached (%s)" % (TOTAL_S, e))
            finally:
                if bm is not None:
                    try:
                        bm.cmd("quit")
                    except Exception:
                        pass
                    try:
                        bm.p.wait(2)
                    except Exception:
                        bm.p.kill()
    finally:
        chip_off(c, out)
        wd.cancel()
        open(pre + ".txt", "a").write("\n".join(out) + "\n")
        print("\n".join(out))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
