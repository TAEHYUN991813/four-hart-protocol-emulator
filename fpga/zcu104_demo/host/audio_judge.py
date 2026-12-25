# ILA 로 받은 S/PDIF, I2S 파형을 sigrok 으로 복호해 쓴 표본(fb)과 루프 순서로 대조하고 I2S 표본율을 재는 판정
# usage: python3 audio_judge.py spdif|i2s <log dir with ila_<fs>.csv[.gz] and images_<kind>.json>
# SIGROK_ROOT: sigrok-cli 0.7.2 unpacked with dpkg -x (or /). Samples at 50 MHz, uio_out bits:
# S/PDIF P0; I2S P0 SCK, P1 WS, P2 SD.
import csv, gzip, json, os, subprocess, sys

R = os.environ.get("SIGROK_ROOT", "/")
CLK_NS = 20.0


def uio(path):
    f = gzip.open(path + ".gz", "rt") if not os.path.exists(path) else open(path)
    rows = list(csv.reader(f))
    i = rows[0].index("uio_out[7:0]")
    return [int(r[i], 16) for r in rows[2:]]


def sigrok(bits, nch, pd, tmp):
    open(tmp, "wb").write(bytes(bits))
    env = dict(os.environ, LD_LIBRARY_PATH=R + "/usr/lib/x86_64-linux-gnu",
               SIGROKDECODE_DIR=R + "/usr/share/libsigrokdecode/decoders")
    p = subprocess.run([R + "/usr/bin/sigrok-cli", "-i", tmp, "-I",
                        "binary:numchannels=%d:samplerate=50000000" % nch, "-P", pd],
                       env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       universal_newlines=True)
    os.remove(tmp)
    return p.stdout


def in_loop(got, ring):
    """got appears in ring (cyclic) as one contiguous run"""
    n = len(ring)
    return any(all(got[j] == ring[(s + j) % n] for j in range(len(got))) for s in range(n))


def main():
    kind, d = sys.argv[1], sys.argv[2]
    img = json.load(open(os.path.join(d, "images_%s.json" % kind)))
    ok_all = True
    out = []
    for fs in sorted(img, key=int, reverse=True):
        path = os.path.join(d, "ila_%s.csv" % fs)
        if not os.path.exists(path) and not os.path.exists(path + ".gz"):
            continue
        u = uio(path)
        tmp = os.path.join(d, ".audio_%s.bin" % fs)
        if kind == "spdif":
            ring = [x & 0xFFFF for pair in img[fs]["samples"] for x in pair]
            sg = sigrok([v & 1 for v in u], 1, "spdif:data=0", tmp)
            aud = [int(l.split("0x")[1], 16) for l in sg.splitlines() if ": Audio 0x" in l]
            got = aud[1:-1]                       # the ends may be cut subframes
            ok = len(got) >= 10 and in_loop([a >> 8 for a in got], ring) and all(a & 0xFF == 0 for a in got)
            line = "%s Hz: S/PDIF subframes %d (ends dropped), audio >> 8 in the written loop order %s, low 8 bits zero %s" % (
                fs, len(got), in_loop([a >> 8 for a in got], ring), all(a & 0xFF == 0 for a in got))
        else:
            ring = [x & 0xFFFF for pair in img[fs]["frames"] for x in pair]
            sg = sigrok([v & 7 for v in u], 3, "i2s:sck=0:ws=1:sd=2", tmp)
            words = [int(l.split(": ")[-1], 16) for l in sg.splitlines() if "channel:" in l]
            got = words[1:-1]
            ws = [(v >> 1) & 1 for v in u]
            falls = [i for i in range(1, len(ws)) if ws[i - 1] and not ws[i]]
            span = (falls[-1] - falls[0]) * CLK_NS
            nfr = len(falls) - 1
            meas = nfr / (span * 1e-9)
            ppm = (meas / int(fs) - 1) * 1e6
            # docs/tickgen.md: pin edges after twait.f lie within 2 clocks peak to peak of the
            # ideal line. Residuals of the WS falls against the nominal fs grid:
            per = 50e6 / int(fs)
            res = [f - falls[0] - i * per for i, f in enumerate(falls)]
            p2p = max(res) - min(res)
            ok = len(got) >= 10 and in_loop(got, ring) and p2p <= 2.0 + 1e-6
            line = "%s Hz: I2S words %d (ends dropped), in the written loop order %s; WS falls %d on the nominal %s Hz grid %.2f clocks peak to peak (design 2) %s, mean %.1f Hz (%+.0f ppm over %d frames)" % (
                fs, len(got), in_loop(got, ring), len(falls), fs, p2p,
                "GRID OK" if p2p <= 2.0 + 1e-6 else "GRID FAIL", meas, ppm, nfr)
        open(os.path.join(d, "sigrok_%s.txt" % fs), "w").write(sg)
        out.append(line + (" PASS" if ok else " FAIL"))
        ok_all &= ok
    out.append("RESULT %s" % ("PASS" if ok_all and out else "FAIL"))
    print("\n".join(out))
    open(os.path.join(d, "judge.txt"), "w").write("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
