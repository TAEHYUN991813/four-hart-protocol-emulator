# 칩 swd_host_gen 으로 SWD 에 이은 Cortex-M MCU 의 DP 를 켜고 MEM-AP 로 메모리(CPUID, DBGMCU_IDCODE)를 읽는 보드 쪽 스크립트
# usage (ZCU104): sudo python3 swd_mem_read.py images_swd.json [half_ticks]
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))["swd_host_gen"]
half = int(sys.argv[2]) if len(sys.argv) > 2 else 0          # 0 = default 10 (1.25 MHz)
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False)
chip.load(img["words"], 0, {0: [half & 0xFF, half >> 8]}, 1)
def cmd(c, data=None, nrep=None):
    chip.fifo_write([c] + (list(data.to_bytes(4, "little")) if data is not None else []))
    n = nrep if nrep is not None else (5 if (c & 2) and c < 0x10 else 1)
    b = []; t0 = time.time()
    while len(b) < n and time.time() - t0 < 2.0:
        b += list(chip.fifo_drain()); time.sleep(0.02)
    return b
def rd(c, name):
    b = cmd(c); v = int.from_bytes(bytes(b[:4]), "little") if len(b) >= 5 else None
    st = b[4] if len(b) >= 5 else None
    print("%-22s %s  ack %s%s" % (name, ("0x%08X" % v) if v is not None else "short %s" % b, (st & 7) if st is not None else "-", " PARITY-ERR" if st is not None and st & 8 else ""))
    return v, st
def wr(c, d, name):
    b = cmd(c, d); print("%-22s <- 0x%08X  ack %s" % (name, d, (b[0] & 7) if b else "none")); return b
print("JTAG-to-SWD", cmd(0x11, nrep=1))
rd(0x02, "DP DPIDR")
wr(0x00, 0x1E, "DP ABORT (clear)")
wr(0x08, 0x00000000, "DP SELECT AP0 bank0")
wr(0x04, 0x50000000, "DP CTRL/STAT pwrup req")
rd(0x06, "DP CTRL/STAT")
wr(0x01, 0x23000002, "AP CSW word")
for addr, name in ((0xE000ED00, "CPUID"), (0xE0042000, "DBGMCU_IDCODE")):
    wr(0x05, addr, "AP TAR")
    rd(0x0F, "AP DRW (posted)")
    v, st = rd(0x0E, "DP RDBUFF = " + name)
    if v is not None and name == "DBGMCU_IDCODE":
        print("  DEV_ID 0x%03X REV_ID 0x%04X" % (v & 0xFFF, v >> 16))
    if v is not None and name == "CPUID":
        print("  implementer 0x%02X partno 0x%03X r%dp%d" % (v >> 24, (v >> 4) & 0xFFF, (v >> 20) & 0xF, v & 0xF))
