#!/usr/bin/env python3
# UART 되돌림(결함 사본 둘 포함), encoder 발생기, PWM 의 칩 프로그램을 어셈블해 보드 스크립트가 읽는 images_uart.json 으로 적는 스크립트
"""usage: python3 make_images_uart.py <repository> <out json>
Keys: uart, uart_bug_parity, uart_bug_bit (UN/chip; the same words in both cores: harts 0 and 1 of core 0, hart 3 of core 1),
enc (firmware/abz.pe, the generator hart only), pwm (firmware/servo.pe, the PWM hart only).
"harts": bit 0 the first hart of that core, bit 1 the second one; "hart1": the start word of the second hart of that core."""
import json, os, sys
repo, out = sys.argv[1], sys.argv[2]
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble
HERE = os.path.dirname(os.path.abspath(__file__))
def asm(path):
    with open(path, encoding="utf8") as f: words, labels = assemble(f.read())
    return words, labels
img = {}
for key, name in (("uart", "uart_echo.pe"), ("uart_bug_parity", "uart_echo_bug_parity.pe"), ("uart_bug_bit", "uart_echo_bug_bit.pe")):
    w, l = asm(os.path.join(HERE, "chip", name))
    # BITH BITL NBITS PAR STOP AUTO READY OVR scratch: 1 Mbaud 8N1 (25 ticks); another setting: "0=<9 bytes hex>" on the command line
    img[key] = {"core0": {"words": w, "hart1": l["hart1"], "harts": 3, "data": {"0": [0, 25, 8, 0, 1, 0, 0, 0, 0]}},
                "core1": {"words": w, "hart1": l["hart3"], "harts": 2}, "watch": [0, 13]}
w, l = asm(os.path.join(repo, "firmware", "abz.pe"))
# CPR4 = 1000 states a turn, GDIR, GDONE = 0; moves: [1 = reverse, ticks a state, states]
img["enc"] = {"core0": {"words": w, "hart1": l["hart1"], "harts": 1, "data": {"0": [1000 >> 8, 1000 & 255, 0, 0]}},
              "moves": [[0, 1000, 1234], [1, 100, 5000], [0, 31, 20000], [1, 31, 7]], "watch": [0, 4]}
w, l = asm(os.path.join(repo, "firmware", "servo.pe"))
# PER = 1000 ticks (40 us), DUTY = 300 ticks (12 us), PMODE = 1 (push-pull)
img["pwm"] = {"core0": {"words": w, "hart1": l["hart1"], "harts": 2, "data": {"20": [1000 >> 8, 1000 & 255, 300 >> 8, 300 & 255, 1]}}, "watch": [20, 5]}
with open(out, "w") as f: json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()))
