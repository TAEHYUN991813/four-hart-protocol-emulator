# 시연 비트 DBG 레지스터로 SPI 전송 횟수, 마지막 송신 바이트, MISO 표본을 읽어 칩 응답 0 의 원인을 가르는 점검 스크립트
from pe_demo import Mmio, R_CTRL, R_SPI, R_STAT, R_TICK
import time
R_DBG = 0x14
io = Mmio()
def dbg():
    v = io.rd(R_DBG)
    return "xfers=%d last_tx=%02x miso_now=%d miso_ones=%d" % (v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 1, v >> 24)
print("start", dbg(), "ctrl", hex(io.rd(R_CTRL)), "stat", hex(io.rd(R_STAT)))
io.wr(R_CTRL, 0x100); time.sleep(0.01); io.wr(R_CTRL, 0x101); time.sleep(0.01)   # chip reset pulse
io.wr(R_CTRL, 0x001)                                                             # CS low
rx = []
for k, b in enumerate([0x03] + [0] * 12):
    io.wr(R_SPI, b)
    rx.append(io.rd(R_SPI) & 0xFF)
io.wr(R_CTRL, 0x101)
print("rx", " ".join("%02x" % x for x in rx))
print("end  ", dbg(), "stat", hex(io.rd(R_STAT)))
