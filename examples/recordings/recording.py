# 녹음 파일(.sr) 하나의 선 이름, 표본 속도, 길이와 모든 선의 변화를 읽는 모듈
# SPDX-License-Identifier: Apache-2.0
"""A recording of sigrok-dumps: a zip file with a text "metadata" and the samples, `size` bytes each, bit 0 = wire 0.

A file of changes holds one pair of 64 bit numbers for sample 0 and for every sample at which a wire changes: the number of the
sample and the levels of all wires. bench/changes.cpp writes it, bench/main.cpp plays it to the chip."""
import configparser
import copy
import csv
import os
import re
import struct
import subprocess
import tempfile
import zipfile
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.environ.get("RECORDINGS_BUILD", os.path.join(HERE, "bench", "build"))
HZ = {"hz": 1, "khz": 1e3, "mhz": 1e6, "ghz": 1e9}
FIXED = {"ir_nec": 562.5e-6, "ir_rc5": 889e-6, "ir_rc6": 444e-6, "qi": 250e-6, "rc": 350e-6}   # seconds of the unit that the protocol fixes
CLOCK = {"i2c": "scl", "i2s": "sck", "ps2": "clk", "graycode": "a"}
Row = namedtuple("Row", "path cls rate seconds levels wires decoder settings source unit items program reason")


def census():
    """The lines of census.tsv."""
    with open(os.path.join(HERE, "census.tsv"), encoding="utf-8") as f:
        return [Row(*x) for x in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)][1:]


class Recording:
    def __init__(self, root, path, cls=None, wires=None, settings=None):
        """wires: {role: number of the wire}, for example {"scl": 0, "sda": 1}."""
        self.path, self.cls, self.wires, self.settings = path, cls, wires, settings
        self.file, self.changed, self.tmp = os.path.join(root, path), False, tempfile.TemporaryDirectory()
        with zipfile.ZipFile(self.file) as z:
            meta = configparser.ConfigParser(interpolation=None, strict=False)
            meta.optionxform = str
            meta.read_string(z.read("metadata").decode("utf8", "replace"))
            dev = meta[next(s for s in meta.sections() if s.startswith("device"))]
            name, rate = dev.get("capturefile", ""), re.match(r"\s*([\d.]+)\s*([kMG]?Hz)?", dev.get("samplerate", "0"), re.I)
            parts = [i for i in z.infolist() if name and re.fullmatch(re.escape(name) + r"(-\d+)?", i.filename)]
        self.parts = [i.filename for i in sorted(parts, key=lambda i: int(i.filename[len(name) + 1:] or 0))]
        self.size = int(dev.get("unitsize", "1"))
        self.rate = round(float(rate[1]) * HZ[(rate[2] or "Hz").lower()]) if rate else 0
        self.samples = sum(i.file_size for i in parts) // self.size
        self.names = {int(k[5:]) - 1: dev[k] for k in dev if re.fullmatch(r"probe\d+", k)}

    @classmethod
    def of(cls, root, row):
        """The recording of a line of census.tsv."""
        return cls(root, row.path, row.cls, {k: int(v) for k, v in (x.split("=") for x in row.wires.split())}, row.settings)

    @property
    def seconds(self):
        return self.samples / self.rate

    def count(self, out="/dev/null"):
        """[(changes, shortest pulse in samples, -1 without one)] of every wire; writes the file of changes `out`."""
        with subprocess.Popen([os.path.join(BUILD, "changes"), str(self.size), str(max(self.names) + 1), out],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p, zipfile.ZipFile(self.file) as z:
            for name in self.parts:
                with z.open(name) as f:
                    while block := f.read(1 << 20):
                        p.stdin.write(block)
            p.stdin.close()
            r = [tuple(map(int, x.split(b":"))) for x in p.stdout.read().split()]
        if p.returncode or len(r) <= max(self.names):
            raise RuntimeError(f"bench/build/changes ended with {p.returncode}")
        return r

    def changes_file(self):
        f = os.path.join(self.tmp.name, "changes")
        if not os.path.exists(f):
            self.count(f)
        return f

    def levels(self):
        """[(sample, levels of all wires)], sample 0 first."""
        with open(self.changes_file(), "rb") as f:
            return list(struct.iter_unpack("<QQ", f.read()))

    def changes(self, wire):
        """[(sample, level)] of one wire, its level at sample 0 first."""
        r = []
        for k, v in self.levels():
            if not r or r[-1][1] != v >> wire & 1:
                r.append((k, v >> wire & 1))
        return r

    def unit(self):
        """Seconds of one bit, or the median period of the clock of a bus."""
        if self.cls in ("uart", "dmx512", "can"):
            return 1 / int(self.settings.split()[0])
        if self.cls in FIXED:
            return FIXED[self.cls]
        if self.cls == "wiegand":                          # the protocol fixes no time: the shortest pulse
            at = [[k for k, _ in self.changes(w)[1:]] for w in self.wires.values()]
            return min(b - a for t in at for a, b in zip(t, t[1:])) / self.rate
        up = [k for k, v in self.changes(self.wires[CLOCK[self.cls]]) if v][1:]
        d = sorted(b - a for a, b in zip(up, up[1:]))
        return d[len(d) // 2] / self.rate if d else 0

    def raw(self):
        """A file with the samples alone, made from the changes."""
        f, now = os.path.join(self.tmp.name, "raw"), self.levels()
        with open(f, "wb") as h:
            for (k, v), (end, _) in zip(now, now[1:] + [(self.samples, 0)]):
                block = v.to_bytes(8, "little")[:self.size]
                for n in range(k, end, 1 << 20):
                    h.write(block * min(end - n, 1 << 20))
        return f

    def with_edges(self, wire, at):
        """A copy of the recording in which this wire changes at the samples `at`."""
        r = copy.copy(self)
        r.tmp, r.changed = tempfile.TemporaryDirectory(), True
        old, level, last = dict(self.levels()), self.changes(wire)[0][1], 0
        with open(os.path.join(r.tmp.name, "changes"), "wb") as f:
            for k in sorted({*old, *at}):
                last, level = old.get(k, last), level ^ (k in at)
                f.write(struct.pack("<QQ", k, last & ~(1 << wire) | level << wire))
        return r
