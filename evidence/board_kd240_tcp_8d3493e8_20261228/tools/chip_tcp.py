#!/usr/bin/env python3
# KD240 칩 비트에 axi_server(jtag_axi 소켓)로 붙어 시뮬레이션에서 기록한 host SPI 설정 전송을 그대로 다시 보내고, TD 쌍을 연 채 late 표시를 읽어 두는 칩 쪽 실행기
"""usage: chip_tcp.py <setup_xfers.json> <out dir> <phase name>
Needs axi_server.tcl on 127.0.0.1:$KD_AXI_PORT with the rxsel bit of the submitted RTL loaded.
1. AXI ID must be 0x50E0DE01; PADS 0 (TD pair closed); hard reset of the chip (pe_demo.DemoChip, 50 clocks).
2. Every host SPI transfer of the setup that the simulation made (setup_xfers.json, written by sim/test_tcp_linux.py)
   is sent again in the same order; the replies are kept. The simulation proved this order on the same RTL.
3. PADS bit 24 opens the TD pair (link pulses, frames). Prints 'CHIP_READY <phase>' and then reads STATUS and STATUS2
   every POLL_S seconds until <out>/chip_stop_<phase> exists, keeping the late bits (byte 3 & 0x88 of each).
4. PADS 0 again, a last STATUS, writes <out>/chip_<phase>.json. Closes PADS on any error too."""
import hashlib
import json
import os
import signal
import socket
import sys
import time

WT = "<work>/07_WT/v4_demo_readme_director_20261225"   # read only: pe_demo.py and the pehost package of the v4 tree
sys.path.insert(0, os.environ.get("KD_HOST_PEHOST", WT + "/host"))
sys.path.insert(0, os.environ.get("KD_HOST_DEMO", WT + "/fpga/zcu104_demo/host"))
import pe_demo  # noqa: E402

PADS_TD = 1 << 24
POLL_S = float(os.environ.get("KD_POLL_S", "5"))


class JtagIo:
    def __init__(self, port=int(os.environ.get("KD_AXI_PORT", "25790"))):
        self.s = socket.create_connection(("127.0.0.1", port)); self.f = self.s.makefile("rw")

    def cmd(self, line):
        self.f.write(line + "\n"); self.f.flush(); r = self.f.readline().strip()
        if r.startswith("err") or not r:
            raise RuntimeError("axi server: %r for %r" % (r, line))
        return r

    def rd(self, off):
        return int(self.cmd("rd 0x%X" % off), 16)

    def wr(self, off, value):
        self.cmd("wr 0x%X %d" % (off, value & 0xFFFFFFFF))


def say(*a):
    print("%.3f" % time.time(), *a, flush=True)


def main():
    setup, out, phase = sys.argv[1], sys.argv[2], sys.argv[3]
    im = json.load(open(setup)); raw = open(setup, "rb").read()
    signal.signal(signal.SIGTERM, lambda *a: sys.exit(143))
    io = JtagIo(); rec = {"phase": phase, "setup": setup, "setup_sha256": hashlib.sha256(raw).hexdigest(), "fw": im["fw"],
                          "replies": [], "status": [], "late_seen": 0}
    ident = io.rd(pe_demo.R_ID)
    if ident != pe_demo.ID_VALUE:
        sys.exit("CHIP_STOP AXI ID 0x%08X, want 0x%08X" % (ident, pe_demo.ID_VALUE))
    io.wr(pe_demo.R_PADS, 0)
    try:
        chip = pe_demo.DemoChip(pe_demo.DemoPins(io)); chip.hard_reset(50)
        t0 = time.time()
        for _, data in im["xfers"]:
            rec["replies"].append(chip.xfer(data))
        rec["setup_s"] = round(time.time() - t0, 1)
        io.wr(pe_demo.R_PADS, PADS_TD)
        say("CHIP_READY", phase, "setup", len(im["xfers"]), "transfers in", rec["setup_s"], "s, fw", im["fw"])

        def status():
            s1 = chip.xfer([0x03, 0, 0, 0, 0, 0, 0])[1:]; s2 = chip.xfer([0x05, 0, 0, 0, 0])[1:]
            rec["late_seen"] |= (s1[3] & 0x88) | (s2[3] & 0x88) << 8
            rec["status"].append([round(time.time(), 1), s1, s2])
            return s1, s2
        while not os.path.exists(os.path.join(out, "chip_stop_" + phase)):
            status(); time.sleep(POLL_S)
        io.wr(pe_demo.R_PADS, 0)
        s1, s2 = status()
        say("CHIP_END", phase, "STATUS", " ".join("%02x" % x for x in s1), "STATUS2", " ".join("%02x" % x for x in s2),
            "late_seen 0x%04x" % rec["late_seen"])
    finally:
        try:
            io.wr(pe_demo.R_PADS, 0)
        except Exception:
            pass
        json.dump(rec, open(os.path.join(out, "chip_%s.json" % phase), "w"))


if __name__ == "__main__":
    main()
