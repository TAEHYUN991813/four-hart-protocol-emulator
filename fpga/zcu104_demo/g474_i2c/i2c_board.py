# ZCU104 에서 i2c_cases.json 의 단계마다 칩에 smbus_host 또는 inject_i2c 를 적재해 한 거래를 시키고 칩의 응답(데이터와 STATUS, 또는 TRY, RES, CNT)을 출력하는 보드 쪽 스크립트
# usage (ZCU104 PS, from the folder of pe_demo.py): sudo python3 i2c_board.py images_i2c.json i2c_cases.json
# Wiring A: P0 SCL on J55-5, P1 SDA on J55-7, open drain with the board's 1.5 k pull-ups; no PADS mode bit.
# stdin: STEP <name>, END.
import json, sys, time
from pe_demo import open_chip
img = json.load(open(sys.argv[1]))
C = json.load(open(sys.argv[2]))
chip = open_chip(); chip.p.route_can(False); chip.p.usb_detach(False); chip.p.spi_out(False); chip.p.spi_slave(False)
print("BOARD_READY", flush=True)
for line in sys.stdin:
    w = line.split()
    if not w:
        continue
    if w[0] == "END":
        break
    if w[0] == "STEP":
        st = [s for s in C["steps"] if s["name"] == w[1]][0]
        if st["fw"] == "smbus_host":
            chip.load(img["smbus_host"]["words"], 0, {0: [0] * 7}, 1)     # 0: the firmware's defaults (100 kHz)
            time.sleep(0.01)
            chip.fifo_write([0x81 if st["pec"] else 0x01, st["addr"], len(st["w"]), st["rlen"]] + st["w"])
            r = chip.fifo_read(st["rlen"] + 1, polls=5000)
            out = {"data": r[:-1], "status": r[-1]}
        else:
            tab = []
            for i in range(4):
                e = st["table"][i] if i < len(st["table"]) else [0, 0, 0, 0, 0]
                tab += [e[0], e[1] | (e[2] << 4), e[3], e[4]]
            chip.load(img["inject_i2c"]["words"], 0, {0: [st["q"], len(st["wl"]), st["rl"], st["max"], 0, 0, st["pec"]], 8: st["wl"], 0x10: tab}, 1)
            chip.fifo_write([1])
            res = chip.fifo_read(1, polls=5000)[0]
            out = {"try": chip.data_read(4, 1)[0], "res": res, "cnt": chip.data_read(0x13, 1)[0]}
        out["late"] = list(chip.late())
        print("%.3f CHIP %s %s" % (time.time(), w[1], json.dumps(out)), flush=True)
chip.stop()
print("BOARD_END", flush=True)
