# 이더넷 프레임(목적지, 출발지, 타입, payload, 60 바이트 채움, FCS)과 칩에 적재해 보내는 SPI 바이트열을 만드는 도구
# SPDX-License-Identifier: Apache-2.0
"""Build an Ethernet II frame and the host SPI transactions that send it.

    python3 eth_frame.py [payload text]

prints the frame and the SPI byte sequences, one transaction per line.
"""
import struct
import sys
import zlib

FRAME_W, FRAME_TX, LINE_CFG = 0x40, 0x41, 0x42
MAX_LEN = 128  # the chip frame buffer


def build_frame(dst, src, ethertype, payload):
    """Return header + payload padded to 60 bytes + FCS (CRC-32, low byte first)."""
    body = bytes(dst) + bytes(src) + struct.pack(">H", ethertype) + bytes(payload)
    body = body.ljust(60, b"\x00")
    return body + struct.pack("<I", zlib.crc32(body))


def spi_sequence(frame, link_pulses=True, auto_fcs=False):
    """SPI transactions: the LINE_CFG byte, write the buffer, start sending. With auto_fcs
    the frame is given without its FCS and the sending unit appends it (bit 2). Bits 0 (send on
    the 10BASE-T pins) and 1 (link pulses) are reserved on the chip since step 4: 10BASE-T is
    firmware/eth_pb.pe on the Protocol Block (docs/ethernet_pb.md), and the tests' host
    procedure test/eth_pb_mode.py reads these two bits as its own settings."""
    assert len(frame) <= MAX_LEN, "the chip buffer holds 128 bytes"
    data = bytes(frame) + (b"\x00" if len(frame) % 2 else b"")
    cfg = 1 | (2 if link_pulses else 0) | (4 if auto_fcs else 0)
    return [[LINE_CFG, cfg], [FRAME_W, 0] + list(data), [FRAME_TX, len(frame)]]


def main():
    payload = (sys.argv[1] if len(sys.argv) > 1 else "hello from tiny tapeout").encode()
    frame = build_frame(b"\xff" * 6, bytes.fromhex("020000000001"), 0x88B5, payload)
    print("frame", frame.hex())
    for t in spi_sequence(frame):
        print(" ".join(f"{b:02x}" for b in t))


if __name__ == "__main__":
    main()
