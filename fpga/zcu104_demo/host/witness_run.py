# 보드에서 생성 witness 를 hart 1 에 올리고 PADS 파형을 낸 뒤 witness 카운터와 log 를 JSON 으로 내는 실행기
# usage (on the ZCU104): sudo python3 witness_run.py images_witness.json <name> <meta.json> <wave.txt> <mask hex>
import json
import subprocess
import sys
import time

sys.argv, args = ["pe_demo.py"], sys.argv[1:]
import pe_demo as P  # noqa: E402

img_path, name, meta_path, wave_path, mask = args
img = json.load(open(img_path))[name]
meta = json.load(open(meta_path))
chip = P.open_chip()
chip.p.io.wr(P.R_PADS, 0)
chip.p.loop(True)
chip.p.uio_drive(int(mask, 16), 0xFF)            # driven pins idle high
# the host order of test/test_spec.py boot(): stop, program, clear, start of hart 1, reset, run
chip.xfer([0x01, 0])
chip.xfer([0x10, 0] + [x for w in img["words"] for x in (w >> 8, w & 0xFF)])
for a in meta["zero"]:
    chip.xfer([0x12, a, 0])
chip.xfer([0x12, 0xE0] + [0] * 16)
h1 = img["hart1"]
chip.xfer([0x02] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
chip.xfer([0x01, 4])
chip.xfer([0x01, 3])
time.sleep(0.01)
# the reference waveform: the chip's capture block records the pin with clock timing
# (deep mode, prescale 2 = 80 ns ticks, trigger on the first falling edge of the first
# driven pin, no pre-trigger), independent of the witness firmware and of the host's timing
pin0 = (int(mask, 16) & -int(mask, 16)).bit_length() - 1
chip.cap_cfg(int(mask, 16), prescale=2, deep=True, pre=0, trigger=(0, 0, 0x10 | pin0))
chip.cap_arm()
out = subprocess.run(["nice", "-n", "-20", "taskset", "-c", "3", "./pad_wave", mask], stdin=open(wave_path), stdout=subprocess.PIPE,
                     universal_newlines=True).stdout
time.sleep(0.01)
chip.cap_stop()
st = list(chip.status_raw(16))
ncap = ((st[7] & 3) << 8) | st[8]
cap = []
for k in range(0, ncap, 32):
    cap += chip.cap_read_deep(min(32, ncap - k), k)


def mem(a, n):
    return list(chip.data_read(a, n))


raw = mem(0xE0, 16)
nxt = mem(meta["next"], 1)[0]
k = (nxt - 0xE0) // 2 if 0xE0 <= nxt < 0xF0 else 0
pairs = [(raw[2 * i], raw[2 * i + 1]) for i in range(8)]
pairs = pairs[k:] + pairs[:k]
res = {
    "frames": mem(meta["frames"], 1)[0],
    "counters": {c: mem(int(a), 1)[0] for c, a in meta["counters"].items()},
    "extra": {n: mem(int(a), 1)[0] for n, a in meta.get("extra", {}).items()},
    "log": [p for p in pairs if p != (0, 0)],
    "status": [b for b in chip.status_raw(4)],
    "driven": out.split("\n"),
    "cap_status": st[:11],
    "capture": cap,
}
print(json.dumps(res))
