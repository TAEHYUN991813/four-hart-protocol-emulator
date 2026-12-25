# B1 보드 쪽 스크립트: 칩 SCK(P2)와 CS(P3)를 J55 로 내보낸 채 구동(D), 놓음(R), PADS 끔(O) 상태를 stdin 명령대로 바꾸는 도구
# usage (ZCU104, from ~/pe_spis): sudo python3 b1_board.py /home/xilinx/pe_su/images_su_spi_map.json
# stdin: D (load su_spi_d2_smp1 and run until halted), R (stop + soft reset), O (spi_out off), ON (spi_out on), END
import json, sys, time
from pe_demo import open_chip, R_PADS
img = json.load(open(sys.argv[1]))["su_spi_d2_smp1"]
chip = open_chip(); p = chip.p
p.route_can(False); p.usb_detach(False); p.io.wr(R_PADS, 0); p.spi_out(True)
print("BOARD_READY pads 0x%08X" % p.io.rd(R_PADS), flush=True)
for line in sys.stdin:
    c = line.strip()
    if c == "D":
        chip.load(img["words"], img.get("hart1", 0), None, img.get("harts", 1))
        time.sleep(0.2)
    elif c == "R":
        chip.stop(); chip.soft_reset()
    elif c == "O":
        p.spi_out(False)
    elif c == "ON":
        p.spi_out(True)
    elif c == "END":
        break
    print("%.3f STATE %s pads 0x%08X stat 0x%08X" % (time.time(), c, p.io.rd(R_PADS), p.io.rd(0x08)), flush=True)
p.spi_out(False)
print("BOARD_END", flush=True)
