#!/usr/bin/env python3
# KD240 TCP 시험(또는 같은 다리를 쓴 시뮬레이션 연습)의 단계별 판정기: 클라이언트 비교, tshark 외부 판정, 커널 계수기, pcap 규칙(창, 재전송 간격)을 서로 따로 읽음
"""usage: judge_kd240_tcp.py <run dir> [phase[=mode] ...]  (default: every phase folder that has a client or ping file;
       =mode names the kind of a folder whose name is not a phase name, as for a simulation rehearsal: tcp_try1=tcp)
Each phase folder <run>/<phase>/ holds what ns_board.sh wrote and <run>/<phase>.pcap (the card's capture, outside the
namespace; in an evidence folder <run>/../captures/<phase>.pcap or .pcap.xz; for a simulation rehearsal bridge.pcap in the folder). Judges, each from its own files:
  C  the client's own comparison (client.json / ping.txt / udp.json / nc_cmp.txt)
  T  heldout/judge_tcp_echo_tshark.py on the pcap (the external judge of the draw), TCP phases only
  K  the namespace kernel's counters (snmp_before/after.txt): checksum and header errors, retransmissions
  P  rules on the pcap read with struct here: no chip segment beyond the window the client offered (every TCP phase),
     chip retransmissions (loss), the intervals of the repeated segment: 2^k times the RTO (rto)
Prints one line per judge and phase, then KD_TCP_JUDGE AGREES / DIFFERS. For ctl_* phases the wanted outcome is
that at least one judge sees the planted bug (CAUGHT); MISSED otherwise. Exit 0 only for AGREES."""
import json
import os
import re
import struct
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TSHARK_JUDGE = os.environ.get("TSHARK_JUDGE", os.path.join(HERE, "..", "tree", "heldout", "judge_tcp_echo_tshark.py"))
CHIP_MAC = bytes.fromhex("02aabbccddee")
TAP_MAC = bytes.fromhex("0a0b0c0d0e0f")
RTO_S = float(os.environ.get("KD_RTO_MS", "1000")) / 1000   # the chip's RTO setting; a rehearsal with RTO_MS=1 judges with KD_RTO_MS=1
TICK_S = 0.0015            # the firmware repeats after RTO + one 1 ms tick (tcp_echo.pe header); 0.5 ms more for the wire and the capture
# repeat k (k = 0, 1, ...) must come 0.9 * 2^k * RTO to 1.1 * 2^k * RTO + TICK_S after the one before: the doubling of RFC 6298 5.5


def snmp(path):
    out, lines = {}, open(path).read().split("\n")
    for a, b in zip(lines, lines[1:]):
        ka, kb = a.split(), b.split()
        if len(ka) > 1 and len(ka) == len(kb) and ka[0] == kb[0] and not ka[1].lstrip("-").isdigit() and kb[1].lstrip("-").isdigit():
            for k, v in zip(ka[1:], kb[1:]):
                if v.lstrip("-").isdigit():
                    out[ka[0] + k] = int(v)
    return out


def kdiff(d):
    a, b = snmp(os.path.join(d, "snmp_before.txt")), snmp(os.path.join(d, "snmp_after.txt"))
    return {k: b[k] - a.get(k, 0) for k in b}


def frames(path):
    data = open(path, "rb").read(); off, out = 24, []
    us = struct.unpack("<I", data[:4])[0] in (0xA1B2C3D4,)
    while off + 16 <= len(data):
        sec, frac, n, _ = struct.unpack("<IIII", data[off:off + 16])
        out.append((sec + frac / (1e6 if us else 1e9), data[off + 16:off + 16 + n])); off += 16 + n
    return out


def tcp(f):
    if len(f) < 54 or f[12:14] != b"\x08\x00" or f[23] != 6:
        return None
    ihl = (f[14] & 15) * 4; t = 14 + ihl; tot = int.from_bytes(f[16:18], "big"); doff = (f[t + 12] >> 4) * 4
    return {"chip": f[6:12] == CHIP_MAC, "sport": int.from_bytes(f[t:t + 2], "big"), "dport": int.from_bytes(f[t + 2:t + 4], "big"),
            "seq": int.from_bytes(f[t + 4:t + 8], "big"), "ack": int.from_bytes(f[t + 8:t + 12], "big"), "flags": f[t + 13],
            "win": int.from_bytes(f[t + 14:t + 16], "big"), "len": tot - ihl - doff, "opts": f[t + 20:t + doff]}


def wscale(opts):
    i = 0
    while i < len(opts):
        k = opts[i]
        if k == 0:
            break
        if k == 1:
            i += 1; continue
        if i + 1 >= len(opts):
            break
        if k == 3:
            return opts[i + 2]
        i += max(2, opts[i + 1])
    return 0


def prules(fr):
    """Window rule, chip repeats, and the intervals of the repeats of each chip segment (by connection, seq, len)."""
    conn, bad, repeats, times = {}, [], 0, {}
    for t, f in fr:
        h = tcp(f)
        if not h:
            continue
        port = h["dport"] if h["chip"] else h["sport"]; c = conn.setdefault(port, {"ws": 0, "edge": None})
        if not h["chip"]:
            if h["flags"] & 0x02:
                c["ws"] = wscale(h["opts"]); c["edge"] = None   # the SYN's window is not scaled (RFC 7323 2.2)
                c["edge_syn"] = h["seq"]
            if h["flags"] & 0x10:
                w = h["win"] << (c["ws"] if not h["flags"] & 0x02 else 0)
                e = (h["ack"] + w) & 0xFFFFFFFF
                if c["edge"] is None or ((e - c["edge"]) & 0xFFFFFFFF) < 0x80000000:
                    c["edge"] = e      # the right edge never moves back (RFC 9293 3.8.6.2.1)
        else:
            key = (port, h["seq"], h["len"], h["flags"] & 0x03)
            times.setdefault(key, []).append(t)
            if len(times[key]) > 1 and (h["len"] > 0 or h["flags"] & 0x03):
                repeats += 1
            over = (h["seq"] + h["len"] - c["edge"]) & 0xFFFFFFFF if c["edge"] is not None else 0
            if h["len"] > 0 and 0 < over < 0x80000000:
                bad.append("port %d seq %d len %d beyond the edge %d" % (port, h["seq"], h["len"], c["edge"]))
    seqs = [v for k, v in times.items() if len(v) >= 3 and (k[2] > 0 or k[3])]
    return bad, repeats, seqs


def phase(run, ph):
    ph, _, given = ph.partition("=")
    d = os.path.join(run, ph); lines, res = [], {}
    pc = next((c for c in (os.path.join(run, ph + ".pcap"), os.path.join(run, "..", "captures", ph + ".pcap"), os.path.join(d, "bridge.pcap"))
               if os.path.exists(c)), os.path.join(run, ph + ".pcap"))
    xz = os.path.join(run, "..", "captures", ph + ".pcap.xz")   # the evidence folder keeps a capture over 1 MB compressed
    if not os.path.exists(pc) and os.path.exists(xz):
        import lzma, tempfile
        pc = os.path.join(tempfile.mkdtemp(), ph + ".pcap"); open(pc, "wb").write(lzma.decompress(open(xz, "rb").read()))
    kd = kdiff(d) if os.path.exists(os.path.join(d, "snmp_after.txt")) else {}
    csum = sum(kd.get(k, 0) for k in ("Ip:InHdrErrors", "Icmp:InCsumErrors", "Tcp:InCsumErrors", "Udp:InCsumErrors", "Tcp:InErrs"))
    mode = {"ctl_txsum": "tcp", "ctl_nopseudo": "tcp", "ctl_nowindow": "window", "ctl_nodouble": "rto"}.get(ph, given or ph)
    if mode == "net":
        p = open(os.path.join(d, "ping.txt")).read(); m = re.search(r"(\d+) packets transmitted, (\d+) received", p)
        u = json.load(open(os.path.join(d, "udp.json")))
        neigh = open(os.path.join(d, "neigh_after.txt")).read()
        arp = bool(re.search(r"192\.168\.10\.2 .*lladdr 02:aa:bb:cc:dd:ee", neigh)) and "PERMANENT" not in neigh
        res["C"] = bool(m) and m.group(1) == m.group(2) and int(m.group(1)) > 0 and u["same"] == u["n"] and arp
        lines.append("C ping %s, udp %d of %d, kernel ARP entry %s" % (m.group(0) if m else "?", u["same"], u["n"], "learned" if arp else "missing"))
    elif mode == "nc":
        res["C"] = "NC_SAME" in open(os.path.join(d, "nc_cmp.txt")).read(); lines.append("C " + open(os.path.join(d, "nc_cmp.txt")).read().strip().split("\n")[-1])
    else:
        c = json.load(open(os.path.join(d, "client.json"))); ok = sum(r["ok"] for r in c["conns"])
        res["C"] = ok == len(c["conns"]) and all(x == "refused" for x in c["closed"])
        lines.append("C %d of %d connections right, closed port %s" % (ok, len(c["conns"]), c["closed"] or "not tried"))
    if mode != "net" and not os.path.exists(pc):
        res["T"] = res["P"] = False; lines.append("T, P no capture %s" % pc)
    if mode != "net" and os.path.exists(pc):
        r = subprocess.run([sys.executable, TSHARK_JUDGE, pc], capture_output=True, text=True)
        m = re.search(r"\((\d+) from the chip", r.stdout)   # an empty or chip-less capture must not pass
        res["T"] = "JUDGE PASS" in r.stdout and bool(m) and int(m.group(1)) > 0
        lines.append("T " + (r.stdout.strip().split("\n")[-1] if r.stdout.strip() else r.stderr.strip()[-200:]) + ("" if res["T"] or "JUDGE PASS" not in r.stdout else " -> no chip frame in the capture: BAD"))
    res["K"] = csum == 0
    lines.append("K errors %d (checksum and header); TcpRetransSegs %d, TcpOutRsts %d, TCPZeroWindowDrop %d, IcmpInEchoReps %d" % (
        csum, kd.get("Tcp:RetransSegs", 0), kd.get("Tcp:OutRsts", 0), kd.get("TcpExt:TCPZeroWindowDrop", 0), kd.get("Icmp:InEchoReps", 0)))
    if mode != "net" and os.path.exists(pc):
        fr = frames(pc); nchip = sum(1 for _, f in fr if f[6:12] == CHIP_MAC)
        others = {}
        for _, f in fr:   # frames of neither the chip nor the tap: the host's own traffic on the same wire (NetworkManager address, mDNS, IPv6)
            if f[6:12] not in (CHIP_MAC, TAP_MAC):
                others[f[6:12].hex(":")] = others.get(f[6:12].hex(":"), 0) + 1
        bad, rep, seqs = prules(fr); ok = not bad and nchip > 0
        txt = "P %d chip frames, %d of other senders %s; window %s; chip repeats %d" % (nchip, sum(others.values()), others or "", "kept" if not bad else "BROKEN %d times (%s)" % (len(bad), bad[0]), rep)
        if mode == "loss":
            ok = ok and rep > 0 and kd.get("Tcp:RetransSegs", 0) > 0
        if mode == "rto":
            if not seqs:
                ok = False; txt += "; no segment repeated three times"
            else:
                v = max(seqs, key=len); iv = [round(b - a, 3) for a, b in zip(v, v[1:])]
                lim = [(round(0.9 * 2 ** k * RTO_S, 4), round(1.1 * 2 ** k * RTO_S + TICK_S, 4)) for k in range(len(iv))]
                okr = len(iv) >= 3 and all(a <= x <= b for x, (a, b) in zip(iv, lim))
                ok = ok and okr; txt += "; repeat intervals %s s against %s" % (iv, lim)
        res["P"] = ok; lines.append(txt)
    return res, lines


def main():
    run = sys.argv[1]
    phs = sys.argv[2:] or sorted(p for p in os.listdir(run) if os.path.isdir(os.path.join(run, p)) and
                                 any(os.path.exists(os.path.join(run, p, f)) for f in ("client.json", "ping.txt", "nc_cmp.txt")))
    verdict = bool(phs)
    for ph in phs:
        res, lines = phase(run, ph); ph = ph.partition("=")[0]
        for l in lines:
            print("%-12s %s" % (ph, l))
        if ph.startswith("ctl_"):
            caught = not all(res.values()); verdict &= caught
            print("%-12s %s (judges that saw it: %s)" % (ph, "CAUGHT" if caught else "MISSED", ",".join(k for k, v in res.items() if not v) or "none"))
        else:
            good = all(res.values()); verdict &= good
            print("%-12s %s (%s)" % (ph, "AGREES" if good else "DIFFERS", " ".join("%s=%s" % (k, "ok" if v else "BAD") for k, v in res.items())))
    print("KD_TCP_JUDGE %s phases %d" % ("AGREES" if verdict else "DIFFERS", len(phs)))
    sys.exit(0 if verdict else 1)


if __name__ == "__main__":
    main()
