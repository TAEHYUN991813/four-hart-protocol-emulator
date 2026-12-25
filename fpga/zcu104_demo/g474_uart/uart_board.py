# ZCU104 에서 형식마다 칩에 uart_gen 을 적재해 정해진 바이트를 보내게 하고, G474 가 보낸 문자의 보고 바이트와 OVR 을 출력하는 보드 쪽 스크립트
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 uart_board.py images_uart.json uart_cases.json
# Wiring A: P0 TX on J55-5, P1 RX on J55-7; no PADS mode bit. Both harts run.
# stdin: CASE <name> (load, queue the chip's bytes, print LOADED), READ <name> (wait for the reply), END.
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))["uart_gen"]
C = json.load(open(sys.argv[2]))
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
print("BOARD_READY", flush=True)
cur = None
for line in sys.stdin:
    w = line.split()
    if not w:
        continue
    if w[0] == "END":
        break
    f = [x for x in C["formats"] if x["name"] == w[1]][0] if len(w) > 1 else None
    if w[0] == "CASE":
        mask = (1 << f["nbits"]) - 1
        tx = [(0xC3 + 0x29 * i) & mask for i in range(C["n"])]
        chip.load(img["words"], img["hart1"], {0: [f["bit"] >> 8, f["bit"] & 0xFF, f["nbits"], f["par"], f["stop"], 0]}, 3)
        for _ in range(200):
            if chip.data_read(6, 1)[0] == 1:
                break
            time.sleep(0.001)
        chip.fifo_write(tx)
        print("%.3f LOADED %s" % (time.time(), w[1]), flush=True)
    if w[0] == "READ":
        k = f.get("g474_n", C["n"])
        try:
            got = chip.fifo_read(k, polls=5000)
        except Exception as e:                      # HostTimeout: report what came
            got = [int(x, 16) for x in str(e).split(":")[-1].split()] if ":" in str(e) else []
        time.sleep(0.01)
        print("%.3f CHIP %s %s" % (time.time(), w[1], json.dumps({"report": got, "ovr": chip.data_read(7, 1)[0], "late": list(chip.late())})), flush=True)
chip.stop()
print("BOARD_END", flush=True)
