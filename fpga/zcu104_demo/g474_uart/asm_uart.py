#!/usr/bin/env python3
# uart_gen.pe 를 define 없이(TX P0, RX P1) 어셈블해 보드 이미지(images_uart.json)로 만드는 스크립트
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
T = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(T, "tools"))
from peasm import assemble
words, labels = assemble(open(os.path.join(T, "firmware", "uart_gen.pe"), encoding="utf8").read())
json.dump({"uart_gen": {"words": words, "hart1": labels["hart1"]}}, open(os.path.join(HERE, "images_uart.json"), "w"))
print(len(words), "words, hart1 at", labels["hart1"])
