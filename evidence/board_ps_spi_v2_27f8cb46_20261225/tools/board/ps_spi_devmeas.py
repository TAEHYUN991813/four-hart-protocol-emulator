#!/usr/bin/env python3
# SPI v2 개발 측정(도장 전, 창 측정·판정 없음): 칩에 pel_sweep_g474(offset 0)을 올리고, 두 분주(/64, /128)와 shim 대기(0, 40 us)마다 5 byte 읽기 200 번의 TXOW 시각·SR·받은 값·전송 사이 간격과 닫은 뒤 레지스터를 남기는 스크립트(zcu_exec mmio 로 root 실행)
"""usage: python3 ps_spi_devmeas.py <images_pel_sweep.json> <out file>
First access: one MOD_ID read in a child process with a 5 s timeout (nothing written). Then for each
(prescaler 5 = /64, 6 = /128) x (wait 0, 40 us): a lock read, 2 ms, 200 reads of 80 00 00 00 00, each
recording the time from the first TXD write to the first SR read with TXOW (shim), SR there and after the
wait, the 5 bytes (right = 00 a5 5a c3 3c) and the gap before the call. Expected 5-byte times:
81.9 us (/64) and 163.8 us (/128) at 62.5 MHz SPI0_REF."""
import ctypes
import json
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LIB = os.path.join(HERE, "libps_spi_bm.so")
sys.path.insert(0, HERE)


def main(images, out):
    f = open(out, "a")
    w = lambda s: (f.write(s + "\n"), f.flush(), print(s, flush=True))  # noqa: E731
    r = subprocess.run([sys.executable, "-c", "import ctypes; L = ctypes.CDLL(%r); L.ps_spi_modid.restype = ctypes.c_uint32; print('MODID 0x%%08x' %% L.ps_spi_modid())" % LIB],
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True, timeout=5)
    w("DEVMEAS first access (MOD_ID, child process): rc %d %s" % (r.returncode, r.stdout.strip()))
    if r.returncode != 0 or "MODID" not in r.stdout:
        w("DEVMEAS_STOP first access failed")
        return 3
    from pe_demo import open_chip
    img = json.load(open(images))["pel_sweep_g474"]
    chip = open_chip()
    chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False); chip.p.uio_drive(0, 0)
    chip.load(img["words"], img.get("hart1", 0), {0: [0]}, img.get("harts", 1))
    chip.p.preset(7)
    L = ctypes.CDLL(LIB)
    for fn in ("ps_spi_saved", "ps_spi_reg", "ps_spi_modid"):
        getattr(L, fn).restype = ctypes.c_uint32
    tx = (ctypes.c_uint8 * 5)(0x80, 0, 0, 0, 0)
    rx = (ctypes.c_uint8 * 5)()
    t, a, b, wu = ctypes.c_double(), ctypes.c_uint32(), ctypes.c_uint32(), ctypes.c_long()
    try:
        for pre in (5, 6):
            for wait in (0, 40):
                if L.ps_spi_open(pre):
                    w("DEVMEAS_STOP ps_spi_open(%d) failed" % pre)
                    return 4
                saved = [L.ps_spi_saved(i) for i in range(8)]
                L.ps_spi_set_wait(ctypes.c_long(wait))
                L.ps_spi_xfer(tx, rx, 5)                     # lock read
                time.sleep(0.002)
                rows, last = [], None
                for k in range(200):
                    t0 = time.perf_counter()
                    gap = (t0 - last) * 1e6 if last else 0.0
                    st = L.ps_spi_xfer(tx, rx, 5)
                    last = time.perf_counter()
                    L.ps_spi_meas(ctypes.byref(t), ctypes.byref(a), ctypes.byref(b), ctypes.byref(wu))
                    rows.append((st, t.value, a.value, b.value, bytes(rx).hex(), gap))
                    time.sleep(0.0001)
                L.ps_spi_close()
                after = [L.ps_spi_reg(i) for i in range(8)]
                right = sum(1 for r_ in rows if r_[4] == "00a55ac33c")
                txo = sorted(r_[1] for r_ in rows)
                fifth = {}
                for r_ in rows:
                    fifth[r_[4][8:10]] = fifth.get(r_[4][8:10], 0) + 1
                srs = {}
                for r_ in rows:
                    srs["%02x/%02x" % (r_[2] & 0xFF, r_[3] & 0xFF)] = srs.get("%02x/%02x" % (r_[2] & 0xFF, r_[3] & 0xFF), 0) + 1
                same = [i for i in (0, 3, 4, 5, 6, 7) if after[i] != saved[i]]
                w("DEVMEAS pre %d (/%d) wait %d us: right %d/200; start->TXOW us min %.1f median %.1f max %.1f (5 bytes = %.1f us); "
                  "SR at TXOW / after wait: %s; 5th byte: %s; longest gap %.0f us; status !=0: %d; regs after close vs before: %s" % (
                      pre, 1 << (pre + 1), wait, right, txo[0], txo[100], txo[-1], 40 * (1 << (pre + 1)) / 62.5, srs, fifth,
                      max(r_[5] for r_ in rows), sum(1 for r_ in rows if r_[0]), "same" if not same else "DIFFERENT at %s" % same))
                w("DEVMEAS regs before %s after %s (CR IMR ER DR SICR TXWR RXWR MOD_ID)" % (
                    " ".join("%08x" % v for v in saved), " ".join("%08x" % v for v in after)))
                for r_ in rows[:3] + rows[-2:]:
                    w("DEVMEAS sample st %d txow %.1f us sr %08x/%08x rx %s gap %.0f" % r_)
    finally:
        chip.p.preset(0)
        chip.stop()
    w("DEVMEAS_DONE")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
