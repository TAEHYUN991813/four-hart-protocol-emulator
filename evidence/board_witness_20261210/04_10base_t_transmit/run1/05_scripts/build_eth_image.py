#!/usr/bin/env python3
# PB 10BASE-T 송신 내부 ILA 대조용 칩 이미지: board_b8d62230 의 eth_pb.pe 어셈블, 시험(test_eth_pb)과 같은 host line 설정, 보낼 프레임의 ETH_W/ETH_TX 바이트와 예상 선 바이트(prefix + 본문 + FCS)를 json 으로 쓰는 스크립트
import hashlib, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
WT = sys.argv[1] if len(sys.argv) > 1 else "/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/07_WT/board_b8d62230"
sys.path.insert(0, os.path.join(WT, "tools")); sys.path.insert(0, os.path.join(WT, "test"))
from peasm import assemble  # noqa: E402
from eth_frame import build_frame, spi_sequence  # noqa: E402
from test_eth import crc32_bitwise  # noqa: E402
from test_eth_pb import line_settings  # noqa: E402
text = open(os.path.join(WT, "firmware", "eth_pb.pe"), encoding="utf8").read()
words, labels = assemble(text)
# frames: an ARP request (broadcast) and a 64-byte frame with a counting payload, both with the chip's FCS
arp = bytes.fromhex("ffffffffffff" "020000000001" "0806" "0001080006040001" "020000000001" "c0a80264" "000000000000" "c0a80201") + bytes(18)
cnt = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x88B5, bytes(range(46)))[:-4]
frames = []
for name, data in (("arp", arp), ("count", cnt)):
    _, wr, tx = spi_sequence(data, link_pulses=False)
    wire = bytes([0x55] * 7 + [0xD5]) + data + crc32_bitwise(data).to_bytes(4, "little")
    frames.append({"name": name, "wr": list(wr), "tx": list(tx), "wire": wire.hex()})
out = {"words": words, "hart1": labels.get("hart1", 512), "src": "firmware/eth_pb.pe",
       "src_sha256": hashlib.sha256(text.encode()).hexdigest(),
       "line": [list(c) for c in line_settings(fcs=True)], "frames": frames}
json.dump(out, open(os.path.join(HERE, "eth_image.json"), "w"))
print("eth_pb", len(words), "words, hart1", out["hart1"], "sha", out["src_sha256"][:16])
print("line", out["line"])
for f in frames:
    print(f["name"], "wr", len(f["wr"]), "tx", f["tx"], "wire bytes", len(f["wire"]) // 2)
