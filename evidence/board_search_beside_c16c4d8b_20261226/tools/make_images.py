# 찾기 옆 세 하트 보드 시험의 칩 이미지(core 0 = pel_auto2 + UART 송신, core 1 = I2C 제어기 + I2C target)와 대조 이미지를 만들어 images_beside.json 으로 적는 도구
# usage: python3 make_images.py <repo copy of 2a8d8f9a> <images_pel_auto2.json of the sealed test> <out json>
"""Images of the board test 'the search beside three harts' (bit c16c4d8b, chip tree 8c316b21).

core 0: hart 0 = fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe (unchanged, the first
        274 words must equal images_pel_auto2.json word for word),
        hart 1 = hart 0 of firmware/uart.pe (TX = P4), names prefixed U_ as
        test/test_four_protocols.py does.
core 1: hart 2 = firmware/i2c_master.pe (SCL = P5, SDA = P6), names prefixed I_,
        hart 3 = firmware/i2c_target.pe (SCL = P5, SDA = P6, address 0x42), names prefixed T_,
        with every 'gpi r3' replaced by 'ldi r3, 0' (skew N = 0). On this bit ui_in[7] is
        J87-2 (S0, the G474's MOSI), so GPI would change with the host's SPI traffic.
Control image 'ctl_ack_nop': the same with one nop in the target's ackl in front of
'low SDA' (its ACK fall comes 2 clocks later; nothing else of the target changes).
"""
import ast
import hashlib
import json
import os
import re
import sys

sys.dont_write_bytecode = True
repo, sealed_json, out = sys.argv[1], sys.argv[2], sys.argv[3]
sys.path.insert(0, os.path.join(repo, "tools"))
from peasm import assemble

UTX, SCL, SDA = 4, 5, 6

# prefixed() and uart_tx_fw() of test_four_protocols.py, taken from its source unchanged
src_path = os.path.join(repo, "test", "test_four_protocols.py")
tree = ast.parse(open(src_path, encoding="utf8").read())
keep = {"fw", "uart_tx_fw", "prefixed"}
body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in keep]
assert {n.name for n in body} == keep
ns = {"os": os, "re": re, "HERE": os.path.join(repo, "test")}
exec(compile(ast.Module(body=body, type_ignores=[]), src_path, "exec"), ns)


def rd(rel):
    return open(os.path.join(repo, rel), encoding="utf8").read()


def target_fw(ack_nop=False):
    t = rd("firmware/i2c_target.pe")
    assert len(re.findall(r"\bgpi r3\b", t)) == 4
    t = re.sub(r"\bgpi r3\b", "ldi r3, 0", t)
    if ack_nop:
        old = "al:     twait\n        djnz r3, al\n        low SDA\n"
        assert t.count(old) == 1
        t = t.replace(old, "al:     twait\n        djnz r3, al\n        nop\n        low SDA\n")
    return t


pel = rd("fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe")
assert "hart1:" not in pel
t0 = pel + "\nhart1:\n" + ns["prefixed"](ns["uart_tx_fw"](), "U_")
w0, l0 = assemble(t0, {"U_TX": UTX})
sealed = json.load(open(sealed_json))["pel_auto2"]["words"]
assert len(sealed) == 274
same274 = w0[:274] == sealed
assert same274, "the first 274 words of core 0 differ from images_pel_auto2.json"
assert l0["hart1"] == 274

images = {}
for name, nop in (("beside", False), ("ctl_ack_nop", True)):
    t1 = ns["prefixed"](rd("firmware/i2c_master.pe"), "I_") + "hart1:\n" + ns["prefixed"](target_fw(nop), "T_")
    w1, l1 = assemble(t1, {"I_SCL": SCL, "I_SDA": SDA, "T_SCL": SCL, "T_SDA": SDA})
    assert len(w0) <= 1024 and len(w1) <= 1024
    images[name] = {"core0": {"words": w0, "hart1": l0["hart1"]},
                    "core1": {"words": w1, "hart1": l1["hart1"]}}

sha_words = lambda w: hashlib.sha256(b"".join(x.to_bytes(2, "big") for x in w)).hexdigest()
doc = {"rule": "search-beside-board-v1",
       "pins": {"uart_tx": UTX, "i2c_scl": SCL, "i2c_sda": SDA, "i2c_addr": 0x42},
       "sealed_pel_auto2_sha256": hashlib.sha256(open(sealed_json, "rb").read()).hexdigest(),
       "core0_first274_equal_sealed": same274,
       "core0_first274_sha256": sha_words(w0[:274]),
       "sealed_words_sha256": sha_words(sealed),
       "images": images}
with open(out, "w") as f:
    json.dump(doc, f, indent=1)
    f.write("\n")
for k, v in images.items():
    print("%s: core0 %d words (hart1 at %d), core1 %d words (hart3 at %d)" % (
        k, len(v["core0"]["words"]), v["core0"]["hart1"], len(v["core1"]["words"]), v["core1"]["hart1"]))
print("core0 first 274 words equal images_pel_auto2.json: %s (sha256 of words %s)" % (same274, doc["core0_first274_sha256"][:16]))
print("out %s sha256 %s" % (out, hashlib.sha256(open(out, "rb").read()).hexdigest()))
