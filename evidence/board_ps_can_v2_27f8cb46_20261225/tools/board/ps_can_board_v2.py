#!/usr/bin/env python3
# ZCU104 보드 쪽 CAN v2: 리눅스 드라이버 대신 embeddedsw canps 드라이버(수정 없음)를 담은 사용자 프로그램 ps_can_bm 을 띄워, 칩의 can_gen.pe 와 양방향 프레임을 주고받고 SR·ECR 로 상태와 오류 계수를 남기는 스크립트(ps_hosts)
"""Run on the ZCU104 as root through zcu_exec_y03.sh mmio ps_hosts ..., next to pe_demo.py, pehost/,
ps_can_board.py (v1, unchanged: its up, frame and record helpers are reused) and ps_can_bm.

  python3 ps_can_board_v2.py test  <can0_ref Hz> <kbit/s> <n> <out prefix>   n frames each way (as v1 test)
  python3 ps_can_board_v2.py send1 <can0_ref Hz> <kbit/s> <out prefix>       control C2: one PS frame, nobody ACKs
  python3 ps_can_board_v2.py down                                            preset 0, chip stopped
The chip is loaded with `python3 ps_can_board.py up <images.json> <kbit/s> [stopped]` (v1). Every ps_can_bm
start resets CAN0 (XCanPs_CfgInitialize), so each run begins with error counters 0, and every run ends with
`quit` (configuration mode: the controller stops). The lines and the CAN_SUMMARY format are those of v1, so
judge_can.py reads them unchanged; the state comes from SR ESTAT (active -> ERROR-ACTIVE, passive ->
ERROR-PASSIVE, busoff -> BUS-OFF) and the counters from ECR (TEC, REC).
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ps_can_board as v1   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = {"active": "ERROR-ACTIVE", "passive": "ERROR-PASSIVE", "busoff": "BUS-OFF", "config": "STOPPED"}


class Bm:
    def __init__(self, ref, kbit, log):
        self.log = log
        self.p = subprocess.Popen([os.path.join(HERE, "ps_can_bm"), str(ref), str(kbit)], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=log, universal_newlines=True, bufsize=1)
        self.init = self.line()
        if not self.init.startswith("BM_INIT OK"):
            self.p.wait(5)
            raise SystemExit("PS_CAN_V2_STOP ps_can_bm: %s" % self.init)
        self.first = self.line()

    def line(self):
        l = self.p.stdout.readline().strip()
        self.log.write(l + "\n")
        self.log.flush()
        return l

    def cmd(self, c):
        self.log.write("> " + c + "\n")
        self.p.stdin.write(c + "\n")
        self.p.stdin.flush()
        return self.line()

    def status(self):
        f = dict(kv.split("=", 1) for kv in self.cmd("status").split()[1:] if "=" in kv)
        return "state %s berr tx %s rx %s" % (STATE.get(f.get("estat"), f.get("estat", "?")), f.get("tec", "?"), f.get("rec", "?"))

    def quit(self):
        try:
            self.cmd("quit")
        finally:
            self.p.wait(5)


def main(a):
    mode = a[0]
    if mode == "test":
        ref, kb, n, pre = int(a[1]), int(a[2]), int(a[3]), a[4]
        c = v1.chip()
        out, ok = [], 0
        with open(pre + "_bm.txt", "a") as log:
            bm = Bm(ref, kb, log)
            out.append("CAN_BM %s" % bm.init)
            try:
                for k, (ident, ide, data) in enumerate(v1.frames(n, 1)):          # chip -> PS
                    got, st, bits = None, -1, []
                    try:
                        c.fifo_write(v1.request(ident, data, ide))
                        r = bm.cmd("recv 500").split()
                        if len(r) >= 4 and r[1] != "none":
                            got = (int(r[1], 16), int(r[2]), list(bytes.fromhex(r[4])) if len(r) > 4 else [])
                    except Exception:
                        pass
                    try:
                        st, bits = v1.record_bits(c.fifo_read(v1.REC_LEN, polls=500))
                    except Exception:
                        pass
                    want = v1.frame_fields(ident, data, ide)
                    good = got == (ident, ide, data) and st == 0x81 and bits[:len(want)] == want
                    ok += good
                    out.append("CAN_TX %02d id %08x ide %d dlc %d -> PS %s, chip status %s %s" % (
                        k, ident, ide, len(data), "got" if got else "NOTHING", "0x%02x" % st if st >= 0 else "none", "OK" if good else "BAD"))
                for k, (ident, ide, data) in enumerate(v1.frames(n, 2)):          # PS -> chip
                    st, bits, sent = -1, [], "?"
                    try:
                        sent = bm.cmd("send %x %d %s" % (ident, ide, bytes(data).hex())).split()[1]
                        st, bits = v1.record_bits(c.fifo_read(v1.REC_LEN, polls=500))
                    except Exception:
                        pass
                    want = v1.frame_fields(ident, data, ide)
                    good = sent == "ok" and st == 0x01 and bits[:len(want)] == want
                    ok += good
                    out.append("CAN_RX %02d id %08x ide %d dlc %d -> PS sent %s, chip status %s %s" % (
                        k, ident, ide, len(data), sent, "0x%02x" % st if st >= 0 else "none", "OK" if good else "BAD"))
                out.append("CAN_SUMMARY %d/%d frames right; %s" % (ok, 2 * n, bm.status()))
            finally:
                bm.quit()
        open(pre + ".txt", "a").write("\n".join(out) + "\n")
        print("\n".join(out[-3:]))
    elif mode == "send1":
        ref, kb, pre = int(a[1]), int(a[2]), a[3]
        with open(pre + "_bm.txt", "a") as log:
            bm = Bm(ref, kb, log)
            try:
                before = bm.status()
                sent = bm.cmd("send 123 0 55aa").split()[1]
                time.sleep(1.0)
                after = bm.status()
            finally:
                bm.quit()
        line = "CAN_NOACK one PS frame with the chip stopped (send %s): before %s; after 1 s %s" % (sent, before, after)
        open(pre + ".txt", "a").write(line + "\n")
        print(line)
    elif mode == "down":
        c = v1.chip()
        c.p.preset(0)
        c.stop()
        print("PS_CAN_V2_DOWN")
    else:
        print(__doc__)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
