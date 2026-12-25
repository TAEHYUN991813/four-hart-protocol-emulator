# tcp_echo 시뮬 프레임 덤프(pcap)를 외부 판정기 tshark 로 읽어 체크섬과 필드, echo 내용을 판정하는 스크립트
# SPDX-License-Identifier: Apache-2.0
"""External judge of blind round 3 task tcp_echo (heldout/judge_rules_blind3.md: tshark).

    python3 heldout/judge_tcp_echo_tshark.py <pcap> [...]          judge each file
    python3 heldout/judge_tcp_echo_tshark.py --flip <in> <out>     negative control: copy with one
                                                                   byte of the first chip TCP payload
                                                                   (or header) changed after its checksum

For every frame tshark decodes (checksum validation on): ip.checksum.status and tcp.checksum.status
must be 1 (good). For every frame the chip sent (eth.src 02:aa:bb:cc:dd:ee) tshark's fields must equal
the bytes read independently with struct (addresses, ports, raw seq/ack, flags, payload). Per
connection (client port), the chip's payload bytes put in sequence order must equal the client's.
Prints one line per file: JUDGE PASS / JUDGE FAIL with the reason."""
import struct
import subprocess
import sys

TSHARK = "/usr/bin/tshark"
CHIP_MAC = "02:aa:bb:cc:dd:ee"
FIELDS = ["frame.number", "eth.src", "ip.src", "ip.dst", "ip.checksum.status", "tcp.srcport",
          "tcp.dstport", "tcp.seq_raw", "tcp.ack_raw", "tcp.flags", "tcp.checksum.status", "tcp.len",
          "tcp.payload", "_ws.expert.message"]


def read_pcap(path):
    data = open(path, "rb").read()
    off, frames = 24, []
    while off < len(data):
        _, _, n, _ = struct.unpack("<IIII", data[off:off + 16])
        frames.append(data[off + 16:off + 16 + n])
        off += 16 + n
    return data[:24], frames


def tshark(path):
    cmd = [TSHARK, "-r", path, "-o", "tcp.check_checksum:TRUE", "-o", "ip.check_checksum:TRUE",
           "-o", "tcp.relative_sequence_numbers:FALSE", "-T", "fields", "-E", "separator=\t",
           "-E", "occurrence=f"] + sum((["-e", f] for f in FIELDS), [])
    r = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return cmd, [dict(zip(FIELDS, line.split("\t"))) for line in r.stdout.splitlines()]


def judge(path):
    _, frames = read_pcap(path)
    cmd, rows = tshark(path)
    if len(rows) != len(frames):
        return f"JUDGE FAIL {path}: tshark {len(rows)} rows, pcap {len(frames)} frames"
    chip, client, acked = {}, {}, {}
    nchip = nbad_client = 0
    for f, row in zip(frames, rows):
        mine = row["eth.src"] == CHIP_MAC
        good = row["ip.checksum.status"] == "1" and row["tcp.checksum.status"] == "1"
        if not good:
            if mine:
                return (f"JUDGE FAIL {path}: chip frame {row['frame.number']} checksum status ip "
                        f"{row['ip.checksum.status']} tcp {row['tcp.checksum.status']} ({row['_ws.expert.message']})")
            nbad_client += 1               # the tests' own spoiled frames (test_tcp_echo_errors)
            continue
        ihl = (f[14] & 15) * 4
        tlen = struct.unpack("!H", f[16:18])[0]
        seg = f[14 + ihl:14 + tlen]
        sp, dp, seq, ack, offb, flags = struct.unpack("!HHIIBB", seg[:14])
        pay = seg[(offb >> 4) * 4:]
        want = {"ip.src": ".".join(map(str, f[26:30])), "ip.dst": ".".join(map(str, f[30:34])),
                "tcp.srcport": str(sp), "tcp.dstport": str(dp), "tcp.seq_raw": str(seq),
                "tcp.ack_raw": str(ack), "tcp.flags": f"0x{flags:04x}", "tcp.len": str(len(pay)),
                "tcp.payload": pay.hex()}
        for k, v in want.items():
            got = row[k].replace(":", "") if k == "tcp.payload" else row[k]
            if got != v:
                return f"JUDGE FAIL {path}: frame {row['frame.number']} {k} tshark {row[k]!r} bytes {v!r}"
        if mine:
            nchip += 1
            if pay:
                chip.setdefault(dp, {})[seq] = pay
            if flags & 0x10 and not flags & 0x04:
                acked.setdefault(dp, []).append(ack)
        elif pay and row["ip.dst"] == "<private address>":
            client.setdefault(sp, {})[seq] = pay
    for port, segs in client.items():
        acks = acked.get(port, [])
        # client bytes the chip acknowledged: segments that end at one of the chip's ACK numbers
        # or before the highest (sequence numbers of one connection, in order, no wrap test here)
        ok = {s: d for s, d in segs.items()
              if any(((a - s) % 2**32) >= len(d) and ((a - s) % 2**32) < 2**31 for a in acks)}
        # segments in the order first seen (a dict keeps it; a repeat keeps its place): the
        # sequence numbers of a connection may wrap past 2^32 (test_tcp_echo_session)
        want = b"".join(ok.values())
        got = b"".join(chip.get(port, {}).values())
        if want != got:
            return f"JUDGE FAIL {path}: port {port} echo {got[:40]!r}.. != acknowledged {want[:40]!r}.."
    return (f"JUDGE PASS {path}: {len(frames)} frames ({nchip} from the chip, all checksums good; "
            f"{nbad_client} spoiled client frames reported bad), fields equal, echo equal on "
            f"{len(client)} client port(s) with data")


def flip(src, dst):
    head, frames = read_pcap(src)
    out, done = bytearray(head), False
    data = open(src, "rb").read()
    off = 24
    for f in frames:
        rec = bytearray(data[off:off + 16 + len(f)])
        off += 16 + len(f)
        if not done and bytes(f[6:12]).hex() == CHIP_MAC.replace(":", ""):
            k = 16 + (54 if len(f) > 60 and (f[47] & 0x08) else 38)   # a payload byte, else the seq field
            rec[k] ^= 0x01
            done = True
            print(f"flipped byte {k - 16} of the first chip frame")
        out += rec
    open(dst, "wb").write(bytes(out))


if __name__ == "__main__":
    if sys.argv[1] == "--flip":
        flip(sys.argv[2], sys.argv[3])
    else:
        bad = 0
        for p in sys.argv[1:]:
            line = judge(p)
            bad += line.startswith("JUDGE FAIL")
            print(line)
        sys.exit(1 if bad else 0)
