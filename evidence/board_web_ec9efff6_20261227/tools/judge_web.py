#!/usr/bin/env python3
# 웹 시험의 판정기: 날 기록(pcap, curl 과 ping 의 출력, 리눅스의 셈, 끝난 뒤 칩의 메모리)만 읽어 행마다 PASS/FAIL 을 내는 스크립트
"""usage: judge_web.py <run folder> | judge_web.py selftest
The run folder holds plan.tsv, images_web.json and run_main/<row>/ with the raw records of every row.

Rules
1. The line. The pcap file holds every packet in both directions. Every packet from the chip must be, byte for byte, the answer that
   web_model.py gives for a packet that was sent to the chip before, in the same order. No packet gets two answers, no packet with a wrong
   checksum gets one, and no other packet may come from the chip.
2. No answer missing. A packet that needs an answer and got none must be one that the chip counted as dropped (no room). With one client at a
   time the chip must drop nothing at all. (Chrome opens several connections at once, so it counts as several clients.)
3. The counters in the chip's memory at the end agree with the pcap file: right, wrong and other packets, and the number of visits, which is
   the number of different requests that were answered with the page. The late flags of both harts are 0.
4. Pages. curl got every page that it asked for, with the right status, and each is byte for byte the page that the chip has to send for that
   connection. The visit number goes up by exactly one from page to page; with several clients at the same time all numbers from the first to
   the last are there, each once, and every client sees them rise.
5. Pings. Every request was answered with the same data; ping itself reports no loss and no wrong data byte. A port where nobody listens
   refuses the connection: curl says so.
6. The pin. Its level at the end, read from a register of the FPGA and not from the chip, is the one that the last new request asked for.
7. The host link was silent while the row ran: the transfer counter of the FPGA's SPI engine is the same at both ends.
8. Broken packets (rows with flip). The number that the bridge turned is the number of packets with a wrong checksum in the pcap file, and at
   least MIN_BROKEN of them were sent.
9. Chrome. The page and the click on the link "1" are in the pcap file, the second page says that the pin is 1, and the text that headless
   Chrome read out holds the number of the last visit.
10. Controls. Each is a copy of the program with one planted mistake. Rules 1 to 3 hold with exactly this mistake added to every answer, so the
   chip did what was planted; no page arrives, and Linux counted the reason (or answered with a reset). The control without checksum test
   passes if rule 1 is broken, that is, if this judge finds an answer to a broken packet."""
import json
import os
import re
import statistics
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.dont_write_bytecode = True
sys.path.insert(0, HERE)
from web_model import Chip, Tcp, ACK, RST, SYN  # noqa: E402

MIN_BROKEN = 100


def read(name, mode="r"):
    try:
        with open(name, mode) as f:
            return f.read()
    except OSError:
        return b"" if "b" in mode else ""


def read_pcap(raw):
    """[(seconds, 1 = sent to the chip, packet)]"""
    if len(raw) < 24 or struct.unpack("<IHH", raw[:8]) != (0xA1B2C3D4, 2, 4) or struct.unpack("<I", raw[20:24])[0] != 113:
        raise ValueError("not the pcap file of the bridge")
    out, i = [], 24
    while i < len(raw):
        s, us, n, m = struct.unpack("<IIII", raw[i:i + 16])
        p = raw[i + 16:i + 16 + n]
        if n != m or len(p) != n or p[:2] not in (b"\0\0", b"\0\4"):
            raise ValueError("broken pcap file")
        out.append((s + us / 1e6, p[1] == 4, p[16:]))
        i += 16 + n
    return out


def match(chip, packets):
    """Rules 1 and 2: goes through the line once. Returns the problems, the answered packets and those without an answer."""
    problems, open_, done, lost = [], [], [], []
    count = dict(good=0, bad=0, other=0, ack=0, long=0, sent=0, came=0)
    for t, to_chip, p in packets:
        if to_chip:
            count["sent"] += 1
            count[chip.kind(p)] += 1
            if chip.wants(p):
                open_.append((t, p))
            continue
        count["came"] += 1
        for i, (t0, q) in enumerate(open_):
            keep = chip.visits, chip.pin, list(chip.last)
            a = chip.answer(q)
            if a == p:
                lost += open_[:i]
                del open_[:i + 1]
                done.append((t0, t, q, p))
                break
            chip.visits, chip.pin, chip.last = keep
        else:
            problems.append("packet %d of the pcap file is no answer that the rules allow: %s" % (count["sent"] + count["came"], p[:60].hex()))
            if len(problems) > 20:
                break
    lost += open_
    return problems, count, done, lost


def snmp(text):
    """/proc/net/snmp and netstat: {"Tcp.InCsumErrors": n, ...}"""
    d, lines = {}, text.splitlines()
    for a, b in zip(lines, lines[1:]):
        k, v = a.split(), b.split()
        if k and v and k[0] == v[0] and not re.match(r"-?\d", k[1]) and re.match(r"-?\d", v[1]):
            d.update({k[0][:-1] + "." + x: int(y) for x, y in zip(k[1:], v[1:])})
    return d


def chip_end(text):
    """What the board script wrote: the chip's memory at the end and the FPGA's own registers."""
    m = re.search(r" MEMORY ([0-9a-f]{256})$", text, re.M)
    late = re.search(r" LATE (\d+) (\d+)$", text, re.M)
    links, pins = re.findall(r" LINK (\d+ [0-9a-f]+)$", text, re.M), re.findall(r" PIN (\d) driven (\d)$", text, re.M)
    if not (m and late and len(links) == 2 and len(pins) >= 2 and re.search(r" END after ", text) and re.search(r" READY ", text)):
        return None
    b = bytes.fromhex(m.group(1))
    c = [b[a] | b[a + 1] << 8 for a in (0x0B, 0x0D, 0x0F, 0x11)]
    return dict(drop=c[0], good=c[1], bad=c[2], other=c[3], digits=b[96:102].decode("latin1"), pinc=b[102] - 48, ready=b[4], listed=b[103], late=late.groups(), links=links, pins=pins)


def curl_lines(folder, c):
    return [x.split() for x in read("%s/curl_%s.txt" % (folder, c)).splitlines()]


def pages(folder, chip, done, clients, each, mix, problems):
    """Rule 4. Returns the seconds of all pages."""
    by_port, seconds, numbers = {}, [], []
    for _, _, q, a in done:
        t = Tcp(a)
        if a[9] == 6 and t.data:                                     # the first answer with data of a connection; the same request once more gives another copy
            r = Tcp(q)
            by_port.setdefault(r.sport, {}).setdefault(r.seq, []).append(t.data)
    for c in range(clients):
        urls = re.findall(r'^url = "http://192\.168\.7\.2(\S+)"$', read("%s/urls_%d.txt" % (folder, c)), re.M)
        lines, raw, at, before = curl_lines(folder, c), read("%s/pages_%d.bin" % (folder, c), "rb"), 0, 0
        if len(urls) != each or len(lines) != each:
            problems.append("client %d asked for %d pages and has %d results, the plan says %d" % (c, len(urls), len(lines), each))
            continue
        if not mix and set(urls) != {"/"}:
            problems.append("client %d asked for other pages than /" % c)
        for i, (u, x) in enumerate(zip(urls, lines)):
            want, size = ("404", len(chip.t404)) if u not in ("/", "/0", "/1") else ("200", len(chip.page))
            part = raw[at:at + size]
            at += size
            copies = [a for v in by_port.get(int(x[1]), {}).values() for a in v]
            if x[0] != want or x[4] != "0" or part not in copies:
                problems.append("client %d, page %d (%s): status %s, exit code %s, %s" % (c, i + 1, u, x[0], x[4], "right" if part in copies else "not the page that the chip sent"))
                if len(problems) > 20:
                    return seconds
                continue
            seconds.append(float(x[3]))
            if want == "200":
                n = int(part[chip.num:chip.num + 6])
                if part != chip.text(n, part[chip.pinat] - 48) or n <= before or (clients == 1 and n != before + 1):
                    problems.append("client %d, page %d: visit number %d after %d, or a wrong text" % (c, i + 1, n, before))
                before = n
                numbers.append(n)
        if at != len(raw):
            problems.append("client %d has %d bytes, the pages have %d" % (c, len(raw), at))
    if sorted(numbers) != list(range(1, len(numbers) + 1)):
        problems.append("the visit numbers are not 1 to %d, each once" % len(numbers))
    if len(numbers) != chip.visits:
        problems.append("curl got %d counted pages, the chip answered %d requests with a page" % (len(numbers), chip.visits))
    return seconds


def pings(folder, done, times, sizes, problems):
    """Rule 5. Returns the milliseconds of all pings."""
    text, ms, echo = read(folder + "/ping.txt"), [], {}
    for _, _, q, a in done:
        if q[9] == 1:
            if a[28:] != q[28:]:
                problems.append("an echo reply with other data")
            echo[len(q) - 28] = echo.get(len(q) - 28, 0) + 1
    parts = re.split(r"^== size (\d+) pattern ([0-9a-f]{32})$", text, flags=re.M)[1:]
    got = {int(parts[i]): parts[i + 2] for i in range(0, len(parts), 3)}
    if sorted(got) != list(sizes):
        problems.append("ping was called with other sizes than the plan says")
    for size, t in got.items():
        ok = re.search(r"^%d packets transmitted, %d received, 0%% packet loss" % (times, times), t, re.M)
        if not ok or "wrong data" in t or "DUP" in t or echo.get(size) != times:
            problems.append("ping with %d bytes: %s" % (size, " ".join(re.findall(r"^\d+ packets.*$|.*wrong data.*", t, re.M))[:120]))
        ms += [float(x) for x in re.findall(r" time=([\d.]+) ms", t)]
    if "Connection refused" not in read(folder + "/closed.txt") or [Tcp(a).flags for _, _, _, a in done if a[9] == 6] != [RST | ACK]:
        problems.append("the closed port did not refuse the connection")
    return ms


def check(folder, row, images):
    """One row. Returns (problems, line of numbers)."""
    problems = []
    key, kind, args = row["key"], row["kind"].split()[0], [int(x) for x in row["kind"].split()[1:]]
    plant = images[key].get("plant", {})
    chip = Chip(bytes.fromhex(images["page"]), bytes.fromhex(images["t404"]), plant)
    try:
        packets = read_pcap(read(folder + "/line.pcap", "rb"))
    except ValueError as e:
        return ["the pcap file: %s" % e], ""
    problems, count, done, lost = match(chip, packets)
    end = chip_end(read(folder + "/board.txt"))
    if end is None:
        return problems + ["the board script did not write its lines"], ""
    alone = kind != "chrome" and not (kind == "pages" and args[0] > 1) and row["flip"] == "-"
    # rules 2 and 3
    n = {k: count[k] for k in ("good", "bad", "other")}
    total = end["good"] + end["bad"] + end["other"] + end["drop"]
    if count["sent"] >= 65536:
        problems.append("too many packets for the counters of the chip")
    if not count["sent"] - count["ack"] <= total <= count["sent"] or any(end[k] > n[k] for k in n):
        problems.append("the counters of the chip do not agree with the pcap file: %s, %s" % ({k: end[k] for k in ("good", "bad", "other", "drop")}, count))
    if len(lost) > end["drop"]:
        problems.append("%d packets got no answer, the chip counted only %d without room" % (len(lost), end["drop"]))
    if alone and (end["drop"] or lost or any(end[k] != n[k] for k in n)):
        problems.append("a packet was lost, with one client at a time")
    if end["late"] != ("0", "0") or end["ready"] != 1:
        problems.append("late flags %s, ready %d" % (end["late"], end["ready"]))
    if end["digits"] != "%06d" % (chip.visits % 1000000) or end["listed"] != min(32, chip.visits):
        problems.append("the chip counted %s visits, the pcap file has %d" % (end["digits"], chip.visits))
    # rules 6 and 7
    if (end["pins"][-1] != (str(chip.pin), "1")) or end["pinc"] != chip.pin:
        problems.append("the pin is %s at the end (and %d in the chip's memory), the requests say %d" % (end["pins"][-1], end["pinc"], chip.pin))
    if end["links"][0] != end["links"][1]:
        problems.append("the host link was not silent: %s" % end["links"])
    # rule 8
    turned = re.search(r"SLIP_TUN end: (\d+) packets to the line \((\d+) with a turned bit\), (\d+) from the line \((\d+) refused", read(folder + "/slip_tun.txt"))
    if not turned or (int(turned.group(1)), int(turned.group(3))) != (count["sent"], count["came"]) or turned.group(4) != "0":
        problems.append("the bridge and its pcap file do not agree")
    else:
        broken = sum(chip.kind(p) == "bad" or (chip.kind(p) == "ack" and tcp_broken(p)) for _, to, p in packets if to)
        if int(turned.group(2)) != broken or (row["flip"] == "-") != (broken == 0) or (row["flip"] != "-" and row["plan"] == "main" and broken < MIN_BROKEN):
            problems.append("%s packets with a turned bit, %d with a wrong checksum" % (turned.group(2), broken))
    before, after = snmp(read(folder + "/linux_before.txt")), snmp(read(folder + "/linux_after.txt"))
    d = {k: after.get(k, 0) - before.get(k, 0) for k in after}
    line = "packets to the chip %d, from the chip %d, no room %d, broken %d, visits %d, Linux sent again %d" % (count["sent"], count["came"], end["drop"], n["bad"], chip.visits, d.get("Tcp.RetransSegs", -1))
    refused = d.get("Tcp.InErrs", 0) + d.get("Ip.InHdrErrors", 0) + d.get("Icmp.InCsumErrors", 0)
    # rules 4, 5, 9, 10
    if kind == "pages":
        s = pages(folder, chip, done, args[0], args[1], args[2], problems)
        if s:
            line += ", pages %d, median %.1f ms, longest %.0f ms" % (len(s), 1000 * statistics.median(s), 1000 * max(s))
    elif kind == "ping":
        ms = pings(folder, done, args[0], range(args[1], args[2] + 1, args[3]), problems)
        if ms:
            line += ", pings %d, median %.2f ms, longest %.1f ms" % (len(ms), statistics.median(ms), max(ms))
    elif kind == "chrome":
        chrome(folder, chip, done, problems)
    elif kind == "refuse":
        refuse(folder, key, args[0], packets, done, d, problems)
    if kind != "refuse" and "nocheck" not in plant and refused:
        problems.append("Linux refused %d packets from the chip" % refused)
    if "nocheck" in plant:                                           # the control for this judge
        found = [p for p in problems if "no answer that the rules allow" in p]
        return ([] if found else ["no answer to a broken packet was found"]), line + ", answers that the rules do not allow: found"
    return problems, line


def tcp_broken(p):
    from web_model import ones_sum, tcp_sum
    return ones_sum(p[:20]) != 0xFFFF or tcp_sum(p[12:16], p[16:20], p[20:]) != 0xFFFF


def chrome(folder, chip, done, problems):
    asked = []
    for _, _, q, a in done:
        t = Tcp(q)
        if q[9] == 6 and t.data and (t.seq, t.data) not in asked:
            asked.append((t.seq, t.data))
            if b"Chrome/" not in t.data:
                problems.append("a request that is not from Chrome")
    path = [d.split(b" ")[1] for _, d in asked]
    path = [p for p in path if p != b"/favicon.ico"]
    if path != [b"/", b"/1", b"/"]:
        problems.append("Chrome asked for %s, not for / and /1 and /" % path)
    dom = read(folder + "/chrome_dom.txt")
    if "visit number <b>%06d</b>" % chip.visits not in dom or "Pin P2 is <b>%d</b>" % chip.pin not in dom or chip.visits != 3 or chip.pin != 1:
        problems.append("the text that Chrome read out does not hold visit %d and pin %d" % (chip.visits, chip.pin))
    for name in ("chrome_1.png", "chrome_2.png"):
        if read(folder + "/" + name, "rb")[:4] != b"\x89PNG":
            problems.append("no picture " + name)


def refuse(folder, key, number, packets, done, d, problems):
    """Rule 10."""
    lines = curl_lines(folder, 0)
    if len(lines) != number or any(x[0] != "000" or x[4] == "0" for x in lines) or read(folder + "/pages_0.bin", "rb"):
        problems.append("a page arrived: %s" % lines)
    tcp, icmp = [a for _, _, _, a in done if a[9] == 6], [a for _, _, _, a in done if a[9] == 1]
    ping_ok = "3 packets transmitted, 3 received, 0% packet loss" in read(folder + "/ping.txt")
    if not tcp or len(icmp) != 3:
        problems.append("%d TCP answers and %d echo replies from the chip" % (len(tcp), len(icmp)))
    data = [a for a in tcp if len(a) > 100]
    if key == "bug_ipsum":
        ok = not ping_ok and d.get("Ip.InHdrErrors") == len(tcp) + len(icmp) and not data
    elif key == "bug_tcpsum":
        ok = ping_ok and d.get("Tcp.InCsumErrors") == len(tcp) and not data
    elif key == "bug_ack":                                           # Linux answers a SYN+ACK that acknowledges too much with a reset
        resets = sum(p[9] == 6 and Tcp(p).flags == RST for _, to, p in packets if to)
        ok = ping_ok and resets == len(tcp) and all(Tcp(a).flags & SYN for a in tcp) and not data
    elif key == "bug_char":                                          # the connection is made, every page is thrown away
        ok = ping_ok and data and d.get("Tcp.InCsumErrors") == len(data)
    else:
        ok = False
    if not ok:
        problems.append("Linux did not refuse for the planted reason: ping %s, %d TCP answers, %d with data, %s" % ("right" if ping_ok else "refused", len(tcp), len(data), {k: v for k, v in d.items() if "Err" in k and v}))


def rows(folder):
    lines = read(folder + "/plan.tsv").splitlines()
    head = lines[0].split("\t")
    return [dict(zip(head, x.split("\t"))) for x in lines[1:]]


def judge(folder):
    images = json.loads(read(folder + "/images_web.json"))
    plan, good = rows(folder), 0
    for row in plan:
        problems, line = check(folder + "/run_main/" + row["name"], row, images)
        good += not problems
        print("WEB_ROW %-10s %s  %s" % (row["name"], "FAIL" if problems else "PASS", line))
        for p in problems[:5]:
            print("    " + p)
    print("WEB_JUDGE %s %d of %d rows" % ("PASS" if good == len(plan) and plan else "FAIL", good, len(plan)))
    return good != len(plan)


if __name__ == "__main__":
    if sys.argv[1] == "selftest":
        import judge_selftest
        sys.exit(judge_selftest.main())
    sys.exit(judge(sys.argv[1]))
