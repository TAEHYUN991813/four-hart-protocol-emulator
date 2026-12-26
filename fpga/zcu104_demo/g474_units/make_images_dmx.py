#!/usr/bin/env python3
# DMX512 칩 프로그램(저장소 409b71f6 의 dmx512_tx.pe·dmx512_rx.pe 그대로, 결함 사본 dmx512_tx_bug_bit.pe)을 어셈블해 데이터 메모리 설정·universe 시드와 함께 images_dmx.json 으로 적는 스크립트
"""usage: python3 make_images_dmx.py <repository> <out json>   (repository: firmware/dmx512_tx.pe, firmware/dmx512_rx.pe and
tools/peasm.py of commit 409b71f6; their SHA-256 are checked)
Keys (all on core 0, harts 0 and 1, CTRL 3):
  dmx_tx            dmx512_tx.pe unchanged: 512 slots; the board script loads the universe of the seed through the FIFO
                    (two messages of 256, HOLD 2), so the first packet already carries it
  dmx_tx_ctl_slot   the same program; the board script loads slot 300 inverted (xor 0xFF): control of the G474 compare
  dmx_tx_bug_bit    chip/dmx512_tx_bug_bit.pe: planted bug, BIT 110 (4.4 us bits) in place of 100
  dmx_rx            dmx512_rx.pe unchanged: start address 1, 512 channels, counters cleared
Universe of a seed: start code 0, slot k = the k-th xorshift32 byte (low byte of each new x) of the seed, as
g474_dmx_unit.c computes it."""
import hashlib, json, os, sys
repo, out = sys.argv[1], sys.argv[2]
HERE = os.path.dirname(os.path.abspath(__file__))
SHA = {"dmx512_tx.pe": "fa0ca2f5d58492424da8a44f6bcc3ac50f55c713b8d87a7ff8a5cda7697e05cc",
       "dmx512_rx.pe": "c06c0d3219e2c567947c5837537f90d55ce3ef2db9d2be56cff24019e17e9db4"}
SEED = 0x0D3A5121
sys.path.insert(0, os.path.join(repo, "tools"))
sys.dont_write_bytecode = True
from peasm import assemble


def asm(path, sha=None):
    with open(path, "rb") as f:
        raw = f.read()
    if sha and hashlib.sha256(raw).hexdigest() != sha:
        sys.exit("%s is not the file of commit 409b71f6" % path)
    return assemble(raw.decode("utf8"))


tx = asm(os.path.join(repo, "firmware", "dmx512_tx.pe"), SHA["dmx512_tx.pe"])
rx = asm(os.path.join(repo, "firmware", "dmx512_rx.pe"), SHA["dmx512_rx.pe"])
bug = asm(os.path.join(HERE, "chip", "dmx512_tx_bug_bit.pe"))
# controller data memory: NSLOT 0 and NSLOTH 2 (512), BRK 0 (44 bits), MAB 0 (4 bits), MBB (written back), HOLD 2; start code 0
TXD = {"0": [0, 0, 0, 0, 2, 2], "31": [0]}
# fixture data memory: FADRH 0, FADRL 1, FCNT 0, FPKT, FALT, FERR 0; FCNTH 2 (512 channels)
RXD = {"4": [0, 1, 0, 0, 0, 0], "12": [2]}


def core(a, data):
    return {"words": a[0], "hart1": a[1]["hart1"], "harts": 3, "data": data}


img = {
    "dmx_tx": {"core0": core(tx, TXD), "mode": "tx", "nslot": 512, "seed": SEED, "change": None},
    "dmx_tx_ctl_slot": {"core0": core(tx, TXD), "mode": "tx", "nslot": 512, "seed": SEED, "change": 300},
    "dmx_tx_bug_bit": {"core0": core(bug, TXD), "mode": "tx", "nslot": 512, "seed": SEED, "change": None},
    "dmx_rx": {"core0": core(rx, RXD), "mode": "rx", "nslot": 512, "seed": SEED, "change": None},
}
with open(out, "w") as f:
    json.dump(img, f)
print(" ".join("%s:%d" % (k, len(v["core0"]["words"])) for k, v in img.items()), "seed %08x" % SEED)
