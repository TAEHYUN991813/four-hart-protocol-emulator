# 판정기 자체 시험: 모델로 만든 깨끗한 기록은 통과하고, 한 군데씩 망가뜨린 기록은 모두 잡히는지 확인하는 스크립트
"""judge_web.py selftest. Makes the records of small rows with web_model.py, checks that they pass, then spoils one thing at a time and
checks that the row fails for the reason that belongs to it. No simulation and no board."""
import json
import os
import random
import shutil
import struct
import tempfile

import judge_web
from web_model import Chip, ip_packet, tcp_packet, ones_sum, ME, PC, FIN, SYN, RST, PSH, ACK

HERE = os.path.dirname(os.path.abspath(__file__))
SNMP = "Tcp: RetransSegs InErrs InCsumErrors\nTcp: 0 %d %d\nIp: InHdrErrors\nIp: %d\n"


class Row:
    """The records of one row, as lists that a test can spoil before they are written."""
    def __init__(self, images, key, kind, flip="-", rate=3000000):
        self.row = dict(plan="selftest", name="r", key=key, flip=flip, kind=kind, rate=rate)
        self.images, self.chip = images, Chip(bytes.fromhex(images["page"]), bytes.fromhex(images["t404"]), images[key]["plant"])
        self.t, self.line, self.count, self.turned = 1.0, [], dict(drop=0, good=0, bad=0, other=0), 0
        self.files, self.links, self.late, self.linux = {}, ["7 00", "7 00"], (0, 0), (0, 0, 0)
        self.end = {}

    def send(self, p, lost=False, turned=False):
        """One packet to the chip; returns the answer."""
        self.t += 0.001
        self.line.append([self.t, 4, bytes(p)])
        self.turned += turned
        if lost:
            self.count["drop"] += 1
            return None
        k = self.chip.kind(p)
        if k != "ack":
            self.count[k] += 1
        if not self.chip.wants(p):
            return None
        a = self.chip.answer(p)
        self.t += 0.001
        self.line.append([self.t, 0, a])
        return a

    def get(self, r, sport, path="/", again=False, lose=False, turn=False):
        """One page as Linux and curl ask for it."""
        isn, req = r.randrange(1 << 32), b"GET " + path.encode() + b" HTTP/1.1\r\nHost: <private address>\r\n\r\n"

        def t(flags, seq, ack, data=b"", options=b""):
            return tcp_packet(PC, ME, sport, 80, seq, ack, flags, options, data)
        if turn:
            p = bytearray(t(SYN, isn, 0, options=b"\x02\x04\x05\xB4"))
            p[r.randrange(20, 44)] ^= 1 << r.randrange(8)
            self.send(p, turned=True)
        self.send(t(SYN, isn, 0, options=b"\x02\x04\x05\xB4"))
        self.send(t(ACK, isn + 1, isn + 1))
        if lose:
            self.send(t(PSH | ACK, isn + 1, isn + 1, req), lost=True)
        a = self.send(t(PSH | ACK, isn + 1, isn + 1, req))
        if again:
            self.send(t(PSH | ACK, isn + 1, isn + 1, req))
        n = len(a) - 40
        self.send(t(ACK, isn + 1 + len(req), isn + 1 + n + 1))
        self.send(t(FIN | ACK, isn + 1 + len(req), isn + 1 + n + 1))
        return a[40:]

    def ping(self, r, size, seq=1):
        d = struct.pack(">HH", 77, seq) + bytes(r.randrange(256) for _ in range(size))
        return self.send(ip_packet(PC, ME, 1, b"\x08\0" + struct.pack(">H", 0xFFFF - ones_sum(b"\x08\0\0\0" + d)) + d))

    def write(self, folder):
        os.makedirs(folder, exist_ok=True)
        with open(folder + "/line.pcap", "wb") as f:
            f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 113))
            for t, way, p in self.line:
                p = struct.pack(">HHH8xH", way, 256, 0, 0x0800) + p
                f.write(struct.pack("<IIII", int(t), int(t % 1 * 1e6), len(p), len(p)) + p)
        m = bytearray(128)
        c = self.count
        for a, k in ((0x0B, "drop"), (0x0D, "good"), (0x0F, "bad"), (0x11, "other")):
            m[a:a + 2] = struct.pack("<H", c[k])
        m[4] = 1
        m[96:102] = b"%06d" % self.chip.visits
        m[102], m[103] = 48 + self.chip.pin, min(32, self.chip.visits)
        pins = [(0, 1), (self.end.get("pin", self.chip.pin), 1)]
        for k, v in self.end.items():
            if k == "digits":
                m[96:102] = v
        with open(folder + "/board.txt", "w") as f:
            f.write("1.0 LINK %s\n1.0 PIN %d driven %d\n1.0 READY web setting 1002030e\n2.0 LINK %s\n2.0 PIN %d driven %d\n2.0 MEMORY %s\n2.0 LATE %d %d\n2.0 END after 1.0 s (END file)\n"
                    % (self.links[0], pins[0][0], pins[0][1], self.links[1], pins[1][0], pins[1][1], m.hex(), self.late[0], self.late[1]))
        sent = sum(w == 4 for _, w, _ in self.line)
        self.files.setdefault("slip_tun.txt", "SLIP_TUN end: %d packets to the line (%d with a turned bit), %d from the line (0 refused by the kernel)\n" % (sent, self.turned, len(self.line) - sent))
        self.files["linux_before.txt"], self.files["linux_after.txt"] = SNMP % (0, 0, 0), SNMP % self.linux
        for name, v in self.files.items():
            with open(folder + "/" + name, "wb") as f:
                f.write(v if isinstance(v, bytes) else v.encode())


def page_row(images, key="web", clients=1, each=4, mix=0, flip="-", seed=5, **o):
    r, s = random.Random(seed), Row(images, key, "pages %d %d %d" % (clients, each, mix), flip)
    port = 40000
    out = {c: [b"", "", ""] for c in range(clients)}
    for _ in range(each):
        for c in range(clients):
            port += 1
            path = r.choice(["/", "/1", "/0", "/x"]) if mix else "/"
            d = s.get(r, port, path, turn=flip != "-", **o)
            out[c][0] += d
            out[c][1] += 'url = "http://<private address>%s"\n' % path
            out[c][2] += "%s %d %d 0.004 0\n" % (d[9:12].decode(), port, len(d))
    for c in range(clients):
        s.files["pages_%d.bin" % c], s.files["urls_%d.txt" % c], s.files["curl_%d.txt" % c] = out[c]
    return s


def ping_row(images, times=2, last=6, step=3):
    r, s, text = random.Random(3), Row(images, "web", "ping %d 0 %d %d" % (times, last, step)), ""
    for size in range(0, last + 1, step):
        for k in range(times):
            s.ping(r, size, k + 1)
        text += "== size %d pattern %s\n%d packets transmitted, %d received, 0%% packet loss, time 1ms\n" % (size, "ab" * 16, times, times)
    s.files["ping.txt"] = text
    s.send(tcp_packet(PC, ME, 40000, 81, 12345, 0, SYN, b"\x02\x04\x05\xB4"))
    s.files["closed.txt"] = "curl: (7) Failed to connect to <private address> port 81 after 3 ms: Connection refused\n"
    return s


def refuse_row(images, key):
    r, s = random.Random(9), Row(images, key, "refuse 2")
    ok = key != "bug_ipsum"
    for k in range(3):
        s.ping(r, 56, k)
    s.files["ping.txt"] = "3 packets transmitted, %d received, %d%% packet loss" % (3 if ok else 0, 0 if ok else 100)
    n = bad = 0
    for c in range(2):
        isn = r.randrange(1 << 32)
        for _ in range(2):
            a = s.send(tcp_packet(PC, ME, 40000 + c, 80, isn, 0, SYN, b"\x02\x04\x05\xB4"))
            n += 1
            if key == "bug_ack":
                s.send(tcp_packet(PC, ME, 40000 + c, 80, struct.unpack(">I", a[28:32])[0], 0, RST))
        if key == "bug_char":
            for _ in range(2):
                s.send(tcp_packet(PC, ME, 40000 + c, 80, isn + 1, isn + 1, PSH | ACK, b"", b"GET / HTTP/1.1\r\n\r\n"))
                bad += 1
    s.files["curl_0.txt"], s.files["pages_0.bin"] = "000 0 0 3.0 28\n" * 2, b""
    s.linux = {"bug_ipsum": (0, 0, n + 3), "bug_tcpsum": (n, n, 0), "bug_ack": (0, 0, 0), "bug_char": (bad, bad, 0)}[key]
    return s


def main():
    with open(HERE + "/chip/images_web.json") as f:
        images = json.load(f)
    top = tempfile.mkdtemp(prefix="judge_web_")
    results = []

    def expect(name, s, good, reason=""):
        folder = top + "/" + name.replace(" ", "_").replace("/", "_")
        s.write(folder)
        problems, _ = judge_web.check(folder, s.row, images)
        ok = not problems if good else any(reason in p for p in problems)
        results.append(ok)
        print("%s %-52s %s" % ("ok  " if ok else "MISS", name, "" if good and ok else (problems or ["no problem found"])[0][:110]))

    def change(s, k, f):
        """Spoils answer number k (counted over the packets from the chip)."""
        at = [i for i, x in enumerate(s.line) if x[1] == 0][k]
        s.line[at][2] = f(s.line[at][2])
        return s
    flip = lambda n: lambda p: p[:n] + bytes([p[n] ^ 1]) + p[n + 1:]
    expect("one client", page_row(images), True)
    expect("eight clients, all kinds of pages", page_row(images, clients=8, each=6, mix=1), True)
    expect("a request that was sent again", page_row(images, again=True), True)
    expect("no room, with four clients", page_row(images, clients=4, lose=True), True)
    expect("broken packets, no answer", page_row(images, clients=4, flip="8"), True)
    expect("pings", ping_row(images), True)
    for k in ("bug_ipsum", "bug_tcpsum", "bug_ack", "bug_char"):
        expect("control " + k, refuse_row(images, k), True)
    for n, what in ((0, "version"), (10, "IP checksum"), (25, "sequence number"), (31, "acknowledgment number"), (33, "flags"), (36, "TCP checksum"), (300, "one character of the page")):
        expect("wrong bit: " + what, change(page_row(images), 1, flip(n)), False, "no answer that the rules allow")
    s = page_row(images)
    at = [i for i, x in enumerate(s.line) if x[1] == 0][1]
    s.line.insert(at, list(s.line[at]))
    expect("an answer that came twice", s, False, "no answer that the rules allow")
    s = page_row(images)
    del s.line[[i for i, x in enumerate(s.line) if x[1] == 0][4]]
    expect("an answer is missing", s, False, "packets got no answer")
    expect("no room, but only one client", page_row(images, lose=True), False, "with one client at a time")
    s = page_row(images)
    s.count["good"] += 1
    expect("a counter of the chip is wrong", s, False, "do not agree with the pcap file")
    s = page_row(images)
    s.end["digits"] = b"000005"
    expect("the number of visits in the memory is wrong", s, False, "the chip counted")
    s = page_row(images)
    s.late = (1, 0)
    expect("a late flag", s, False, "late flags")
    s = page_row(images)
    s.links[1] = "9 00"
    expect("something on the host link", s, False, "host link")
    s = page_row(images, clients=2, each=6, mix=1)
    s.end["pin"] = 1 - s.chip.pin
    expect("the pin is at the wrong level", s, False, "the pin is")
    s = page_row(images)
    s.files["pages_0.bin"] = flip(500)(s.files["pages_0.bin"])
    expect("curl got one wrong bit", s, False, "not the page that the chip sent")
    s = page_row(images)
    s.files["pages_0.bin"] = s.files["pages_0.bin"][:-460]
    expect("curl got one page less", s, False, "not the page that the chip sent")
    s = page_row(images)
    s.files["curl_0.txt"] = s.files["curl_0.txt"].replace(" 0.004 0\n", " 0.004 28\n", 1)
    expect("curl gave up once", s, False, "exit code 28")
    s = page_row(images)
    s.linux = (1, 1, 0)
    expect("Linux threw one packet away", s, False, "Linux refused")
    # a program that takes broken packets: the rows control of the judge, and the same records must fail as a normal row
    class Blind(Chip):
        def kind(self, p):
            return "good" if len(p) != 40 or p[33] != ACK else "ack"
    for key, good, reason in (("bug_nocheck", True, ""), ("web", False, "no answer that the rules allow")):
        s = page_row(images, key, clients=4, flip="8")
        b = Row(images, key, s.row["kind"], "8")
        b.chip = Blind(bytes.fromhex(images["page"]), bytes.fromhex(images["t404"]))
        for t, way, p in s.line:
            if way == 4:
                b.send(p)
        b.turned, b.files = s.turned, s.files
        expect("no checksum test, judged as " + key, b, good, reason)
    s = page_row(images, "bug_nocheck", clients=4, flip="8")
    expect("a control that made no mistake", s, False, "no answer to a broken packet")
    s = page_row(images, clients=4, flip="8")
    s.turned -= 1
    expect("the bridge turned another number of bits", s, False, "with a wrong checksum")
    s = ping_row(images)
    s.files["ping.txt"] = s.files["ping.txt"].replace("2 received, 0%", "1 received, 50%", 1)
    expect("ping lost one", s, False, "ping with 0 bytes")
    s = ping_row(images)
    s.files["closed.txt"] = "curl: (28) Connection timed out"
    expect("the closed port did not answer", s, False, "closed port")
    expect("wrong data in an echo reply", change(ping_row(images), 5, flip(30)), False, "no answer that the rules allow")
    s = refuse_row(images, "bug_tcpsum")
    s.files["pages_0.bin"] = b"HTTP/1.1 200 OK"
    expect("a page arrived in a control", s, False, "a page arrived")
    s = refuse_row(images, "bug_char")
    s.linux = (0, 0, 0)
    expect("Linux did not count the reason", s, False, "planted reason")
    s, t = refuse_row(images, "bug_tcpsum"), refuse_row(images, "bug_ack")
    s.line = t.line
    expect("another mistake than the planted one", s, False, "no answer that the rules allow")
    shutil.rmtree(top)
    print("JUDGE_SELFTEST %s %d of %d" % ("PASS" if all(results) else "FAIL", sum(results), len(results)))
    return not all(results)
