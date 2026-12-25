# ILA 로 받은 USB LS 송신 파형을 sigrok 과 자체 NRZI 복호로 판정하고 edge 격자 오차를 재는 스크립트
import csv, json, os, subprocess, sys

R = os.environ.get("SIGROK_ROOT", "/")          # sigrok-cli 0.7.2 unpacked with dpkg -x, or /
CLK_NS = 20.0
BIT_NS = 1000.0 / 1.5            # 666.67 ns
GRID_NS = {"usb_ls": 80.0 / 3, "usb_ls_h": 20.0 / 3}
LOGS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), "../logs/usbtx")


def load(path):
    """bus D+/D- per sample. The chip's uio_oe is not probed, so the driven stretch is
    taken from the first to the last sample with D+ or D- high in uio_out (the packet
    opens with J and closes with SE0, J, release). Outside it the bus is the idle J the
    board model holds (D+ low by the host pull-down, D- high by the device pull-up)."""
    rows = list(csv.reader(open(path) if isinstance(path, str) else path))
    io = rows[0].index("uio_out[7:0]")
    o = [int(r[io], 16) & 3 for r in rows[2:]]
    hi = [i for i, v in enumerate(o) if v]
    a, z = (hi[0], hi[-1]) if hi else (len(o), -1)
    return [(v & 1, v >> 1, 3) if a <= i <= z else (0, 1, 0) for i, v in enumerate(o)]


def sigrok(bus, tag):
    b = os.path.join(LOGS, tag + ".bin")
    open(b, "wb").write(bytes(dp | (dm << 1) for dp, dm, _ in bus))
    env = dict(os.environ, LD_LIBRARY_PATH=R + "/usr/lib/x86_64-linux-gnu",
               SIGROKDECODE_DIR=R + "/usr/share/libsigrokdecode/decoders")
    cmd = [R + "/usr/bin/sigrok-cli", "-i", b, "-I", "binary:numchannels=2:samplerate=50000000",
           "-P", "usb_signalling:dp=0:dm=1:signalling=low-speed,usb_packet:signalling=low-speed",
           "-A", "usb_packet"]
    p = subprocess.run(cmd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True)
    os.remove(b)
    return p.stdout


PIDS = {0x2D: "SETUP", 0xD2: "ACK", 0x4B: "DATA1", 0xC3: "DATA0", 0x69: "IN", 0xE1: "OUT"}


def sigrok_match(sg, pkt):
    """the fields sigrok usb_packet printed against the packet sent: PID, address and
    endpoint (tokens) or data bytes (DATA), and no CRC error."""
    lines = [l.split(": ", 1)[1] for l in sg.splitlines() if l.startswith("usb_packet")]
    if "ERROR" in sg.upper() or ("PID: %s" % PIDS.get(pkt[0], "?")) not in lines:
        return False
    if pkt[0] in (0x2D, 0x69, 0xE1):
        f = pkt[1] | (pkt[2] << 8)
        return ("Address: %d" % (f & 0x7F)) in lines and ("Endpoint: %d" % ((f >> 7) & 0xF)) in lines \
            and ("CRC5: 0x%02X" % (pkt[2] >> 3)) in lines
    if pkt[0] in (0x4B, 0xC3):
        got = [int(l.split(": ")[1], 16) for l in lines if l.startswith("Databyte")]
        return got == pkt[1:-2] and any(l.startswith("CRC16") for l in lines)
    return True


def own_decode(bus):
    """first driven stretch: NRZI with bit stuffing on D+ edges, bits sampled mid-bit on
    the ideal 1.5 Mb/s grid from the first SYNC edge. Returns bytes after SYNC and the
    edge grid errors in ns."""
    drv = [i for i, (_, _, e) in enumerate(bus) if e == 3]
    if not drv:
        return None, None, None
    a, z = drv[0], drv[-1]
    st = [(dp, dm) for dp, dm, _ in bus[a:z + 1]]
    edges = [i for i in range(1, len(st)) if st[i] != st[i - 1]]
    t0 = edges[0]                                   # J -> K, start of SYNC
    errs, ivals = [], []
    for k in range(1, len(edges)):
        ivals.append(edges[k] - edges[k - 1])
    for e in edges:
        if st[e] == (0, 0) or st[e - 1] == (0, 0):  # EOP edges are not data edges
            continue
        n = round((e - t0) * CLK_NS / BIT_NS)
        errs.append((e - t0) * CLK_NS - n * BIT_NS)
    bits, prev, ones, i = [], st[t0 - 1], 0, 0
    while True:
        s = t0 + int((i + 0.5) * BIT_NS / CLK_NS)
        if s >= len(st) or st[s] == (0, 0):
            break
        cur = st[s]
        b = 1 if cur == prev else 0
        prev = cur
        i += 1
        if ones == 6:                              # stuffed bit
            ones = 0
            continue
        ones = ones + 1 if b else 0
        bits.append(b)
    sync, data = bits[:8], bits[8:]
    by = [sum(data[j + k] << k for k in range(8)) for j in range(0, len(data) - 7, 8)]
    return sync, by, (errs, ivals, a, z)


def main():
    img = json.load(open(LOGS + "/images_usbtx.json"))
    L = LOGS
    lines = []
    for fw in ("usb_ls", "usb_ls_h"):
        for i in range(5):
            name, pkt = img["cases"][i]
            path = "%s/ila_%s_%d.csv" % (L, fw, i)
            if not os.path.exists(path) and os.path.exists(path + ".gz"):
                import gzip
                path = gzip.open(path + ".gz", "rt")
            if isinstance(path, str) and not os.path.exists(path):
                lines.append("%s %d: no capture" % (fw, i)); continue
            bus = load(path)
            sync, by, ex = own_decode(bus)
            if by is None:
                lines.append("%s %d: chip never drove the pins" % (fw, i)); continue
            errs, ivals, a, z = ex
            sg = sigrok(bus, "%s_%d" % (fw, i))
            open("%s/sigrok_%s_%d.txt" % (L, fw, i), "w").write(sg)
            hexs = " ".join("%02X" % b for b in pkt)
            sg_ok = sigrok_match(sg, pkt)
            iv = sorted(set(ivals))
            # design edge grid: usb_ls bit times 34/34/32 clocks (2/3 tick, 26.7 ns), usb_ls_h
            # half ticks (6.7 ns); a larger error is a stall or a timing fault even when the
            # bytes still decode
            gmax = max(abs(e) for e in errs)
            gok = gmax <= (GRID_NS[fw] + 0.1)
            lines.append("%s %d %-14s want [%s] own [%s] %s | SYNC %s | sigrok %s | edge grid max %.1f ns over %d edges %s | intervals(clk) %s | driven %d..%d of %d"
                         % (fw, i, name, hexs, " ".join("%02X" % b for b in by),
                            "OK" if by == pkt else "DIFF",
                            "OK" if sync == [0, 0, 0, 0, 0, 0, 0, 1] else "BAD %s" % sync,
                            "OK" if sg_ok else "FAIL",
                            gmax, len(errs), "GRID OK" if gok else "GRID FAIL (design %.1f ns)" % GRID_NS[fw],
                            iv[:12], a, z, len(bus)))
    out = "\n".join(lines)
    print(out)
    open(L + "/judge.txt", "w").write(out + "\n")


if __name__ == "__main__":
    main()
