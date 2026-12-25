# 시연에 쓰는 펌웨어(usb_dev, can_gen, net, bu_pins)를 PC 에서 어셈블해 ZCU104 로 보낼 images_demo.json 을 만드는 스크립트
import json
import os
import sys

ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from peasm import assemble  # noqa: E402

out = {}
for name, path, harts in (("usb_dev", "firmware/usb_dev.pe", 1), ("can_gen", "firmware/can_gen.pe", 3),
                          ("net", "firmware/net.pe", 1), ("bu_pins", "host/fw/bu_pins.pe", 1)):
    with open(os.path.join(ROOT, path), encoding="utf8") as f:
        words, labels = assemble(f.read(), {})
    out[name] = {"words": words, "hart1": labels.get("hart1", 0), "harts": harts}
    print(name, len(words), "words, hart1", labels.get("hart1", 0))
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "images_demo.json"), "w") as f:
    json.dump(out, f)
