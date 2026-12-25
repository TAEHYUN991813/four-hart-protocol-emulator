# PC 에서 받은 칩 10BASE-T 송신 pcap 을 pe_demo.udp_broadcast 기대 프레임과 바이트 단위로 대조하는 판정
# usage: python3 eth_judge.py <capture.pcap> [count]
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "../../../host"))   # pehost, imported by pe_demo


def frames(path):
    with open(path, "rb") as f:
        hdr = f.read(24)
        endian = "<" if struct.unpack("<I", hdr[:4])[0] == 0xA1B2C3D4 else ">"
        while True:
            h = f.read(16)
            if len(h) < 16:
                return
            _, _, incl, _ = struct.unpack(endian + "IIII", h)
            yield f.read(incl)


def main():
    from pe_demo import udp_broadcast
    path = sys.argv[1]
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 50
    got, bad, seqs = 0, [], []
    for fr in frames(path):
        if fr[6:12] != bytes([0x02, 0, 0, 0, 0, 0x01]):
            continue
        tag = fr.find(b"PE chip 10BASE-T #")
        if tag < 0:
            bad.append(("no payload", got)); continue
        n = int(fr[tag + 18:tag + 22])
        want = bytes(udp_broadcast(list(b"PE chip 10BASE-T #%04d" % n)))
        # the NIC may strip the FCS and keeps the padding: compare the frame as built
        if fr[:len(want)] != want:
            bad.append(n)
        seqs.append(n)
        got += 1
        ip = fr[14:34]
        s = sum((ip[i] << 8) | ip[i + 1] for i in range(0, 20, 2))
        while s >> 16:
            s = (s & 0xFFFF) + (s >> 16)
        if s != 0xFFFF:
            bad.append(("ip checksum", n))
    print("frames %d byte-exact %d bad %s" % (got, got - len(bad), bad))
    print("sequence complete %s" % (sorted(seqs) == list(range(count))))
    print("RESULT %s" % ("PASS" if got == count and not bad and sorted(seqs) == list(range(count)) else "FAIL"))


if __name__ == "__main__":
    main()
