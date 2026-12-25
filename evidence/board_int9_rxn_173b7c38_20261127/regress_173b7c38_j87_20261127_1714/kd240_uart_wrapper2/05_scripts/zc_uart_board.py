#!/usr/bin/env python3
# ZCU104 쪽: 래퍼 비트 preset 3(P0 <- J87-1, P1 -> J87-3)에 핀을 바꾼 uart_gen(TX P1, RX P0)을 정한 bit tick 으로 싣고, 칩이 보낼 바이트를 큐에 넣은 뒤 칩이 받은 바이트를 읽어 출력하는 도구
# usage: sudo env PE_PRESET=3 python3 zc_uart_board.py <images.json> <bit ticks> <hex bytes the chip sends> <seconds>
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))["uart_gen_swap"]; ticks = int(sys.argv[2]); tx = list(bytes.fromhex(sys.argv[3])); secs = float(sys.argv[4])
chip = open_chip()
chip.load(img["words"], img["hart1"], {0: [ticks >> 8, ticks & 0xFF, 8, 0, 1, 0]}, 3)
for _ in range(300):
    if chip.data_read(6, 1)[0] == 1:
        break
    time.sleep(0.001)
print("ZC_UART ready %d ticks" % ticks, flush=True)
got = []; t0 = time.time(); queued = False
while time.time() - t0 < secs:       # read all the time (the chip's FIFO to the host holds 4 bytes)
    if not queued and time.time() - t0 > 7.0:
        chip.fifo_write(tx); queued = True     # the KD240 side has opened, flushed and sent by now (its flush at about 3.5 s would drop earlier bytes)
    try:
        got += chip.fifo_read(1, polls=200)
    except Exception:
        pass
print("ZC_UART sent %s got %s OVR %d" % (bytes(tx).hex(), bytes(got).hex(), chip.data_read(7, 1)[0]), flush=True)
chip.stop()
