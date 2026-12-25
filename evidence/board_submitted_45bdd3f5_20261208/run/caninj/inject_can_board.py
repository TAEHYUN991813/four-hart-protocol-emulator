# ZCU104 에서 칩에 inject_can.pe 를 올려 주입 표 한 단계를 실행하고 칩 기록(결과, 시도 수, LOG, CNT)을 한 줄로 내는 구동기
# usage (board, through zcu_exec mmio): python3 inject_can_board.py images_inject_can.json plan_can_inject.json <bit ticks 50|100> <step name>
#        offline: INJ_FAKE=<sim log> python3 inject_can_board.py ... (replays the chip record of the simulation, no pehost)
import json, os, sys, time

img_path, plan_path, bit, name = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
plan = json.load(open(plan_path))
step = [s for s in plan["steps"] if s["name"] == name][0]
TAB, FRM, LOG = 0x10, 0xA0, 0xB0


def frame_fields(ident, data):
    bits = [0] + [(ident >> (10 - i)) & 1 for i in range(11)] + [0, 0, 0]
    bits += [(len(data) >> (3 - i)) & 1 for i in range(4)]
    for byte in data:
        bits += [(byte >> (7 - i)) & 1 for i in range(8)]
    return bits


frame = frame_fields(plan["ident"], plan["data"])
assert len(frame) == plan["nb"]
fb = [0] * 10
for i, v in enumerate(frame):
    fb[i // 8] |= v << (7 - i % 8)
sp = bit * 72 // 100
tab = []
for i in range(4):
    tab += list(step["entries"][i]) if i < len(step["entries"]) else [0, 0, 0, 0]
data = {0: [sp - 1, bit - sp - 1, plan["nb"], step["maxtry"]], TAB: tab, FRM: fb}

if os.environ.get("INJ_FAKE"):
    c = step["chip"]
    if os.environ.get("INJ_FAKE_BREAK") == name:          # negative control of the judge
        c = dict(c, log=[[c["log"][0][0], c["log"][0][1] + 1]] + c["log"][1:])
    print("CHIP %s bit %d data %s answer 0x%02x try %d log %s cnt %s" % (
        name, bit, json.dumps({str(k): v for k, v in data.items()}), c["answer"], len(c["log"]),
        json.dumps(c["log"]), json.dumps(c["cnt"])), flush=True)
    sys.exit(0)

sys.argv = ["pe_demo.py"]
import pe_demo as P  # noqa: E402
import pehost.chip as C  # noqa: E402

words = json.load(open(img_path))["inject_can"]["words"]
chip = P.open_chip()
chip.p.usb_detach(False)
chip.p.route_can(True)
chip.load(words, 0, data, 1)
back = [chip.data_read(a, len(v)) for a, v in sorted(data.items())]
if [list(x) for x in back] != [v for _, v in sorted(data.items())]:
    print("CHIP %s SETTINGS_BAD %s" % (name, back), flush=True)
    chip.stop(); sys.exit(4)
chip.xfer([chip._cmd(C.CMD_FIFO_W, 0), 1])   # the FIFO_W call can_sp.py used on this board (11-30)
ans, t0 = [], time.time()
while not ans and time.time() - t0 < 2.0:
    ans = chip.fifo_drain()
if not ans:
    print("CHIP %s NO_ANSWER" % name, flush=True)
    chip.stop(); sys.exit(5)
ntry = chip.data_read(4, 1)[0]
lg = chip.data_read(LOG, 2 * ntry) if ntry else []
cnt = [chip.data_read(TAB + 4 * i + 3, 1)[0] for i in range(4)]
chip.stop()
print("CHIP %s bit %d data %s answer 0x%02x try %d log %s cnt %s" % (
    name, bit, json.dumps({str(k): v for k, v in data.items()}), ans[0], ntry,
    json.dumps([[lg[2 * i], lg[2 * i + 1]] for i in range(ntry)]), json.dumps(cnt)), flush=True)
