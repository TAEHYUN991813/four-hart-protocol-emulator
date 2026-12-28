# 이름공간 안 tap 장치와 v4 칩 RTL 시뮬레이션(10BASE-T 선 모형)을 잇는 cocotb 다리: 진짜 커널 프레임을 칩 수신선에 싣고 칩 송신을 tap 으로 돌려줌
"""Board rehearsal for the KD240 TCP run. Run inside `unshare -Urn` after run_rehearsal.sh made the tap:
    ETH_PB=1 make -B COCOTB_TEST_MODULES=eth_pb_mode,test_tcp_linux
env: LINUX_MODE tcp|net, TAP (tap0), OUT (folder for the logs), WALL_S (longest bridge time, s), STOP_FILE,
     TCP_ECHO_FW (another tcp_echo firmware, controls), RTO_MS (chip RTO setting, 0 = 1000 ms of simulated time),
     DROP_SEED / DROP_RX / DROP_TX (drop frames on purpose: probability per frame towards the chip / from it),
     BLACKHOLE_S (after the chip's first TCP data, drop every frame to the chip for this many wall seconds).
The line helpers are those of test_eth.py / test_eth_rx.py / test_tcp_echo.py. A frame from the kernel is put
on the receive line as soon as the chip is not sending (a half-duplex card defers while it receives); it is
NOT held back until the chip's receiver is armed, as on the real wire. Writes OUT/setup_xfers.json (every host
SPI transfer of the setup, for the board), OUT/bridge.json (counts), OUT/bridge.pcap (both directions, the
simulated time) and OUT/bridge_wall.txt (wall time of each frame)."""
import fcntl
import json
import os
import random
import struct
import time

import cocotb
from cocotb.triggers import Timer
from cocotb.utils import get_sim_time

import test
from late_check import no_late_at_end
from tcp_echo_model import write_pcap
from test_eth import crc32_bitwise
from test_eth_rx import drive_line, manchester
from test_tcp_echo import CHIP_IP, CHIP_MAC, Link, start as tcp_start, words as tcp_words
from test_net import net_start, net_words

MODE = os.environ.get("LINUX_MODE", "tcp")
OUT = os.environ.get("OUT", ".")
TAP = os.environ.get("TAP", "tap0")
WALL_S = float(os.environ.get("WALL_S", "600"))
STOP = os.environ.get("STOP_FILE", os.path.join(OUT, "STOP"))
POLL_US = 5
XFERS = []
_note = test.note_xfer


def _log_xfer(b, data):
    XFERS.append([round(get_sim_time("ns")), list(data)])
    return _note(b, data)


test.note_xfer = _log_xfer


def open_tap(name):
    fd = os.open("/dev/net/tun", os.O_RDWR | os.O_NONBLOCK)
    fcntl.ioctl(fd, 0x400454CA, struct.pack("16sH", name.encode(), 0x0002 | 0x1000))   # TUNSETIFF, IFF_TAP | IFF_NO_PI
    return fd


def chip_sending(link, now_ps):
    """TD+/TD- changed in the last 2 us (a frame or a link pulse is on the line)."""
    ev = link.rec.events
    return bool(ev) and now_ps - ev[-1][0] < 2_000_000


@cocotb.test()
@no_late_at_end
async def test_tcp_linux_bridge(dut):
    os.makedirs(OUT, exist_ok=True)
    b = test.Bench(dut)
    await b.start()
    from test_eth import LineRecorder
    rec = LineRecorder(dut)
    if MODE == "tcp":
        await tcp_start(b, tcp_words(), rto_ms=int(os.environ.get("RTO_MS", "0")))
    else:
        await net_start(b, net_words(), CHIP_MAC, CHIP_IP)
    link = Link(dut, b, rec)
    with open(os.path.join(OUT, "setup_xfers.json"), "w") as f:
        json.dump({"mode": MODE, "fw": os.environ.get("TCP_ECHO_FW", "firmware/tcp_echo.pe" if MODE == "tcp" else "firmware/net.pe"),
                   "chip_mac": CHIP_MAC.hex(), "chip_ip": list(CHIP_IP), "xfers": XFERS}, f)
    n_setup = len(XFERS)
    fd = open_tap(TAP)
    rng = random.Random(int(os.environ.get("DROP_SEED", "1")))
    p_rx, p_tx = float(os.environ.get("DROP_RX", "0")), float(os.environ.get("DROP_TX", "0"))
    st = {"to_chip": 0, "from_chip": 0, "dropped_to_chip": 0, "dropped_from_chip": 0, "deferred": 0, "too_long_to_chip": 0}
    wall, queue, t_end = [], [], time.time() + WALL_S
    bh_s, bh_until = float(os.environ.get("BLACKHOLE_S", "0")), None   # rto: drop every frame to the chip this long after its first data
    open(os.path.join(OUT, "BRIDGE_READY"), "w").write("%.3f %d\n" % (time.time(), get_sim_time("ns")))
    cocotb.log.info(f"BRIDGE_READY mode {MODE}, setup {n_setup} transfers, sim {get_sim_time('us'):.0f} us")
    while time.time() < t_end and not os.path.exists(STOP):
        for t, f in link._new_frames():
            if p_tx and rng.random() < p_tx:
                st["dropped_from_chip"] += 1; wall.append("%.6f %d from_chip DROP %d %s" % (time.time(), t // 1000, len(f), f[:54].hex())); continue
            if bh_s and bh_until is None and len(f) > 54 and f[23] == 6 and int.from_bytes(f[16:18], "big") - 20 - (f[46] >> 4) * 4 > 0:
                bh_until = time.time() + bh_s; wall.append("%.6f BLACKHOLE to_chip for %.1f s" % (time.time(), bh_s))
            os.write(fd, f); st["from_chip"] += 1
            wall.append("%.6f %d from_chip %d %s" % (time.time(), t // 1000, len(f), f[:54].hex()))
        while True:
            try:
                queue.append(os.read(fd, 4096))
            except BlockingIOError:
                break
        now = get_sim_time("ps")
        if queue:
            if chip_sending(link, now):
                st["deferred"] += 1
            else:
                f = queue.pop(0)
                if bh_until is not None and time.time() < bh_until:
                    st["dropped_to_chip"] += 1; wall.append("%.6f %d to_chip BLACKHOLE %d" % (time.time(), now // 1000, len(f)))
                elif p_rx and rng.random() < p_rx:
                    st["dropped_to_chip"] += 1; wall.append("%.6f %d to_chip DROP %d %s" % (time.time(), now // 1000, len(f), f[:54].hex()))
                else:
                    f = f + bytes(max(0, 60 - len(f)))
                    st["too_long_to_chip"] += len(f) > 124
                    link.pcap.append((now / 1000, f))
                    wall.append("%.6f %d to_chip %d %s" % (time.time(), now // 1000, len(f), f[:54].hex()))
                    await drive_line(b, manchester(f + crc32_bitwise(f).to_bytes(4, "little")))
                    st["to_chip"] += 1
                    await Timer(1, unit="us")
                    continue
        await Timer(POLL_US, unit="us")
    os.close(fd)
    st["sim_us"] = round(get_sim_time("us")); st["late_xfers_after_setup"] = len(XFERS) - n_setup
    json.dump(st, open(os.path.join(OUT, "bridge.json"), "w"))
    open(os.path.join(OUT, "bridge_wall.txt"), "w").write("\n".join(wall) + "\n")
    write_pcap(os.path.join(OUT, "bridge.pcap"), sorted(link.pcap))
    cocotb.log.info(f"BRIDGE_END {st}")
