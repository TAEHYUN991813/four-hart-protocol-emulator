# AM2302 장치 쪽 펌웨어(fw/am230x.pe)를 Aosong AM2302 데이터시트의 시간 범위로 쓴 호스트 모델로 판정하고 sigrok 기대값(expect.json)을 남기는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""sigrok row am230x (heldout/sigrok_list/PLAN_sigrok_list.md, row 43). The chip is the
sensor; the test is the host. The model is written from the Aosong AM2302 datasheet
(single-bus timing table and data format), not from the firmware and not from the sigrok
decoder: host start low 1 ms (Tbe 0.8 to 20 ms), then the sensor answers after Tgo 20 to
200 us with low Trel 75 to 85 us, high Treh 75 to 85 us, 40 bits of low TLOW 48 to 55 us and
high TH0 22 to 30 us (0) or TH1 68 to 75 us (1), MSB first, end low Ten 45 to 55 us. Data =
RH x10 (16 bits), T x10 (16 bits, bit 15 = negative), checksum = low byte of the sum of the
four bytes. Two readings: the data from DATA_W, then four new bytes from the host FIFO."""
import json
import os
import sys

import cocotb
from cocotb.triggers import Timer
from late_check import no_late_at_end

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "tools"))
sys.path.insert(0, HERE)
from fw_host import Edges, Host, load, now_clk  # noqa: E402
from test import Bench  # noqa: E402

FW = os.environ.get("ROW_FW", os.path.join(HERE, "..", "heldout", "sigrok_list", "fw", "am230x.pe"))
OUT = os.environ.get("ROW_OUT")
SDA = 0
CLK_NS = 20
# Datasheet ranges, us (min, max)
TGO, TREL, TREH = (20, 200), (75, 85), (75, 85)
TLOW, TH0, TH1, TEN = (48, 55), (22, 30), (68, 75), (45, 55)


def us(clocks):
    return clocks * CLK_NS / 1000


def within(name, value, rng):
    assert rng[0] <= value <= rng[1], f"{name} = {value:.2f} us, datasheet {rng[0]} to {rng[1]} us"


def read_answer(ev, t_rel):
    """The 40 bits of the sensor's answer after the host released at clock t_rel, with
    every length checked against the datasheet. Returns (bytes, edge clocks)."""
    e = [(c, v) for c, v in ev if c > t_rel]
    lv = [v for _, v in e]
    n = 2 + 2 * 40 + 2
    assert len(e) >= n, f"only {len(e)} edges after the release"
    assert lv[:n] == [0, 1] * (n // 2), "the answer does not alternate low/high"
    c = [x for x, _ in e[:n]]
    within("Tgo", us(c[0] - t_rel), TGO)
    within("Trel", us(c[1] - c[0]), TREL)
    within("Treh", us(c[2] - c[1]), TREH)
    bits = []
    for i in range(40):
        f, r, f2 = c[2 + 2 * i], c[3 + 2 * i], c[4 + 2 * i]
        within(f"bit {i} TLOW", us(r - f), TLOW)
        h = us(f2 - r)
        if TH0[0] <= h <= TH0[1]:
            bits.append(0)
        else:
            within(f"bit {i} TH1", h, TH1)
            bits.append(1)
    within("Ten", us(c[n - 1] - c[n - 2]), TEN)
    data = [int("".join(map(str, bits[8 * k:8 * k + 8])), 2) for k in range(5)]
    return data, c


def values(d):
    rh = (d[0] << 8 | d[1]) / 10
    t = ((d[2] & 0x7F) << 8 | d[3]) / 10
    return rh, -t if d[2] & 0x80 else t


def expect_texts(d):
    """sigrok annotation texts for one reading, in the order of their start samples."""
    rh, t = values(d)
    b = ["Byte: %#04x" % x for x in d]
    return ["Start", "Response", b[0], "Humidity: %.1f %%" % rh, b[1], b[2],
            "Temperature: %.1f °C" % t, b[3], b[4], "Checksum: OK", "End"]


async def reading(b, key, low_us=1000):
    """Host start: low for low_us, release, then wait for the whole answer."""
    t_fall = now_clk()
    b.drive(SDA, 0)
    await Timer(low_us, unit="us")
    t_rel = now_clk()
    b.drive(SDA, None)
    await Timer(5000, unit="us")
    data, c = read_answer(key.ev, t_rel)
    return data, c, t_fall


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_am230x(dut):
    """Two readings: 65.2 %RH / -10.1 C from DATA_W, then 50.0 %RH / 25.0 C from four host
    bytes; every length inside the datasheet ranges, the checksum the sum of the bytes."""
    b = Bench(dut)
    await b.start()
    b.drive(SDA, None)
    first = [0x02, 0x8C, 0x80, 0x65]
    with open(FW, encoding="utf8") as f:
        await load(b, f.read(), 1, data=dict(enumerate(first)))
    host = Host(b)
    key = Edges(b, SDA)
    await Timer(200, unit="us")
    rows, expect, flip = [], [], None
    second = [0x01, 0xF4, 0x00, 0xFA]
    for k, want in enumerate((first, second)):
        if k == 1:
            host.out += second
            await host.wait_sent(timeout_us=2000)
            await Timer(500, unit="us")
        data, c, _ = await reading(b, key)
        csum = sum(want) & 0xFF
        assert data[:4] == want, f"reading {k}: data {data[:4]} != {want}"
        assert data[4] == csum, f"reading {k}: checksum {data[4]:#04x} != {csum:#04x} (sum of the bytes)"
        rows.append((values(data), [hex(x) for x in data]))
        expect += expect_texts(data)
        if flip is None:
            # the high part of the first data bit, inverted
            flip = {"ch": "p0", "t_ns": c[3] * CLK_NS, "dur_ns": (c[4] - c[3]) * CLK_NS}
        await Timer(2000, unit="us")
    await host.stop()
    dut._log.info(f"AM2302 readings (RH, T), bytes: {rows}")
    if OUT:
        with open(os.path.join(OUT, "expect.json"), "w") as f:
            json.dump({"pd": "am230x:sda=p0", "ann": "am230x=start:response:byte:humidity:temperature:checksum:end",
                       "expect": expect, "flip": flip, "speed": "규격"}, f, ensure_ascii=False, indent=1)
