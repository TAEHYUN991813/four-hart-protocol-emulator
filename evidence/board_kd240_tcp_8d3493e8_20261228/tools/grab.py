# 켜져 있는 ILA 서버에 녹화를 시키고, 풀어 본 프레임이 바라는 차례(예: ping request, ping reply)일 때까지 다시 잡는 도구
"""grab.py <port> <out .csv> <trigger position> <trigger of pin_in> <kinds on the wire, in time order, 'a;b;c'> [tries]"""
import json, os, socket, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ila_eth import bits, frames
port, out, pos, trig, want = int(sys.argv[1]), os.path.abspath(sys.argv[2]), sys.argv[3], sys.argv[4], [w for w in sys.argv[5].split(";") if w]
tries = int(sys.argv[6]) if len(sys.argv) > 6 else 30


def ax(line):
    s = socket.create_connection(("127.0.0.1", port), timeout=90); f = s.makefile("rw"); f.write(line + "\n"); f.flush(); r = f.readline().strip(); s.close(); return r


for n in range(1, tries + 1):
    a, g = ax(f"arm {pos} pin_in {trig}"), ax("ilaget " + out)
    if g != "ILA_DONE": print("try", n, a, g); continue
    got = sorted([dict(f, line="from the PC") for f in frames(bits(out, 7))] + [dict(f, line="from the chip") for f in frames(bits(out, 1))], key=lambda f: f["start"])
    kinds = [f["kind"] for f in got]
    if all(f["fcs"] for f in got) and len(kinds) >= len(want) and all(k.startswith(w) for k, w in zip(kinds, want)):
        json.dump(got, open(out[:-4] + ".frames.json", "w"), indent=1); print("GRAB_OK", os.path.basename(out), "try", n)
        for f in got: print("  %6d-%6d %4d bytes FCS %s %s: %s" % (f["start"], f["end"], f["bytes"], f["fcs"], f["line"], f["kind"]))
        sys.exit(0)
    print("try", n, kinds)
sys.exit("GRAB_NONE")
