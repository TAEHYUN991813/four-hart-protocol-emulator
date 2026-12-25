#!/usr/bin/env python3
# KD240 에서 spi-xilinx 모듈(원본 또는 수정판)을 insmod 로 바꿔 끼우고 RX FIFO 잔류를 주입해 회복 여부를 재는 시험 도구
# Usage (on KD240, root): drvfix_test.py stock|<path to spi-xilinx.ko> [pairs_before] [pairs_after] [seed]
#                        drvfix_test.py stock|<ko> soak [max_pairs] [stop_after_timeouts] [seed]   (no injection)
# The module file on disk is never replaced: "stock" is modprobe of the installed module, a path is insmod.
# Injection: while the driver is idle (SPE = 0) one byte (0x80) is written to the Quad SPI DTR through /dev/mem.
# The next message then shifts 6 bytes but the driver reads only 5, so one byte stays in the RX FIFO
# (same state as the cosim STALE_N=1 injection).
# WARNING (11-05 18:09/18:11 board runs): struct.pack_into on the mmap became byte-lane writes and put 3 bytes
# into the TX FIFO (TXO=2), after which the core never set TX_EMPTY again: every transfer timed out with both
# the stock and the fixed module, so this injection does NOT reproduce the board's shifted-data failure.
# rmmod in that state left the KD240 unresponsive.
# 11-05 later: the cosim (+INJ_TX_AT) shows that ANY DTR byte written while the driver is idle wedges the core the same
# way (first byte goes out when SPE is set, TX_EMPTY never comes back), with or without the fix. This injection
# therefore cannot judge the fix; keep the tool only for module swapping until a real-failure trigger is found.
# Changed after that (not yet run on the board): the DTR write is one 32-bit store (wr32), the test stops if more
# than one byte got queued, and a wedged core gets an SRR software reset before the module is swapped.
import ctypes
import fcntl
import glob
import mmap
import os
import random
import struct
import subprocess
import sys
import time

BASE = 0xA0010000
DTR, SR = 0x68, 0x64
SPI_IOC_MESSAGE1 = 0x40206B00
SPI_HZ = 585937


def sh(cmd):
    return subprocess.run(cmd, shell=True, capture_output=True, text=True)


def load(mod):
    if mod != "loaded":  # "loaded": keep the module that is already in the kernel (no rmmod)
        sh("rmmod spi_xilinx")
        r = sh("modprobe spi-xilinx" if mod == "stock" else f"insmod {mod}")
        if r.returncode:
            sys.exit(f"LOAD_FAIL {mod} {r.stderr.strip()}")
    elif not os.path.exists("/sys/module/spi_xilinx"):
        sys.exit("NOT_LOADED spi_xilinx")
    for _ in range(100):
        devs = [d for d in glob.glob("/sys/bus/spi/devices/spi*") if "a0010000" in os.path.realpath(d)]
        if devs:
            break
        time.sleep(0.05)
    else:
        sys.exit("NO_SPI_DEVICE")
    d = devs[0]
    if not os.path.exists(d + "/driver"):
        with open(d + "/driver_override", "w") as f:
            f.write("spidev")
        with open("/sys/bus/spi/drivers/spidev/bind", "w") as f:
            f.write(os.path.basename(d))
    name = os.path.basename(d)[3:]  # spiB.C -> B.C
    path = f"/dev/spidev{name}"
    for _ in range(100):
        if os.path.exists(path):
            return path
        time.sleep(0.05)
    sys.exit(f"NO_SPIDEV {path}")


def xfer(fd, tx):
    t = ctypes.create_string_buffer(bytes(tx))
    r = ctypes.create_string_buffer(len(tx))
    msg = struct.pack("QQIIHBBBBBB", ctypes.addressof(t), ctypes.addressof(r), len(tx), SPI_HZ, 0, 8, 0, 0, 0, 0, 0)
    fcntl.ioctl(fd, SPI_IOC_MESSAGE1, msg)
    return list(r.raw)


def pair(fd, data):
    try:
        xfer(fd, [0x00] + data)
        got = xfer(fd, [0x80, 0, 0, 0, 0])[1:]
    except OSError as e:
        return f"err{e.errno}"
    return "ok" if got == data else "x" + "".join(f"{v:02x}" for v in got)


def regs_allowed():
    """Read /dev/mem only when the device tree has the AXI Quad SPI node whose reg range covers BASE..BASE+0x7f
    and the pe-host app is active (reading a PL address that has no slave can hang the AXI bus on ZynqMP)."""
    import glob as g
    ok_node = False
    for n in g.glob("/proc/device-tree/**/spi@a0010000", recursive=True):
        try:
            cells = open(n + "/reg", "rb").read()
        except OSError:
            continue
        v = [int.from_bytes(cells[i:i + 4], "big") for i in range(0, len(cells), 4)]
        base, size = (v[0] << 32 | v[1], v[2] << 32 | v[3]) if len(v) >= 4 else (v[0], v[1])
        ok_node = ok_node or (base <= BASE and BASE + 0x80 <= base + size)
    active = any("pe-host" in l and l.rstrip().endswith("0,") for l in sh("xmutil listapps").stdout.splitlines())
    return ok_node and active, f"dt_node={ok_node} pe_host_active={active}"


def regs():
    fd = os.open("/dev/mem", os.O_RDONLY | os.O_SYNC)
    m = mmap.mmap(fd, 0x1000, mmap.MAP_SHARED, mmap.PROT_READ, offset=BASE)
    v = {n: struct.unpack_from("<I", m, o)[0] for n, o in
         (("DGIER", 0x1C), ("IISR", 0x20), ("IIER", 0x28), ("CR", 0x60), ("SR", 0x64), ("SSR", 0x70), ("TXO", 0x74), ("RXO", 0x78))}
    m.close()
    os.close(fd)
    return " ".join(f"{k}={x:x}" for k, x in v.items())


def wr32(off, val):
    # one 32-bit store (struct.pack_into on the mmap became byte-lane writes on the board)
    fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
    m = mmap.mmap(fd, 0x1000, offset=BASE)
    w = ctypes.c_uint32.from_buffer(m, off)
    w.value = val
    del w
    m.close()
    os.close(fd)


def rd32(off):
    fd = os.open("/dev/mem", os.O_RDWR | os.O_SYNC)
    m = mmap.mmap(fd, 0x1000, offset=BASE)
    w = ctypes.c_uint32.from_buffer(m, off)
    v = w.value
    del w
    m.close()
    os.close(fd)
    return v


def inject():
    sr0 = rd32(SR)
    wr32(DTR, 0x80)
    return sr0, rd32(SR)


TR = "/sys/kernel/tracing"


def trace_setup():
    """SOAK_TRACE=1: record the spi irq handler entries and spi transfer events on the monotonic clock."""
    irq = next(l.split(":")[0].strip() for l in open("/proc/interrupts") if "a0010000" in l or "xilinx_spi" in l)
    w = lambda f, v: open(f"{TR}/{f}", "w").write(v)
    w("tracing_on", "0")
    w("trace", "")
    w("trace_clock", "mono")
    w("buffer_size_kb", "8192")
    w("events/irq/irq_handler_entry/filter", f"irq == {irq}")
    w("events/irq/irq_handler_entry/enable", "1")
    for e in ("spi_transfer_start", "spi_transfer_stop"):
        if os.path.exists(f"{TR}/events/spi/{e}"):
            w(f"events/spi/{e}/enable", "1")
    w("tracing_on", "1")
    return irq


def trace_collect(irq, spans, res):
    w = lambda f, v: open(f"{TR}/{f}", "w").write(v)
    w("tracing_on", "0")
    lines = open(f"{TR}/trace").read().splitlines()
    open("/tmp/drvfix_trace.txt", "w").write("\n".join(lines))
    ev = []
    for l in lines:
        if l.startswith("#") or ": " not in l:
            continue
        try:
            ts = float(l.split(": ")[0].split()[-1])
        except ValueError:
            continue
        kind = "irq" if "irq_handler_entry" in l else ("start" if "spi_transfer_start" in l else ("stop" if "spi_transfer_stop" in l else None))
        if kind:
            ev.append((ts, kind))
    out = []
    for i, r in enumerate(res):
        if not r.startswith("err"):
            continue
        t0, t1 = spans[i]
        k = [e for t, e in ev if t0 <= t <= t1]
        out.append(f"pair{i}:irq={k.count('irq')},start={k.count('start')},stop={k.count('stop')},dt={t1 - t0:.3f}s")
    ok_irq = [len([1 for t, e in ev if spans[i][0] <= t <= spans[i][1] and e == "irq"]) for i, r in enumerate(res) if r == "ok"]
    for e in ("irq/irq_handler_entry", "spi/spi_transfer_start", "spi/spi_transfer_stop"):
        if os.path.exists(f"{TR}/events/{e}"):
            w(f"events/{e}/enable", "0")
    w("events/irq/irq_handler_entry/filter", "0")
    print(f"TRACE irq={irq} events={len(ev)} ok_pairs_irq_counts={sorted(set(ok_irq))} timeout_pairs={' '.join(out)}")


def irq_info():
    try:
        irq = next(l.split(":")[0].strip() for l in open("/proc/interrupts") if "a0010000" in l or "xilinx_spi" in l)
    except StopIteration:
        return None, "no spi irq"
    line = next(l for l in open("/proc/interrupts") if l.split(":")[0].strip() == irq)
    aff = open(f"/proc/irq/{irq}/smp_affinity").read().strip()
    eff = open(f"/proc/irq/{irq}/effective_affinity").read().strip() if os.path.exists(f"/proc/irq/{irq}/effective_affinity") else "?"
    return irq, f"irq{irq} affinity={aff} effective={eff} counts={' '.join(line.split()[1:5])} type={' '.join(line.split()[5:7])}"


def timerlat_setup():
    """SOAK_TIMERLAT=1: timerlat tracer on CPU0 only (1 ms period) to see long irq-off windows; returns the values to restore."""
    rd = lambda f: open(f"{TR}/{f}").read().strip()
    w = lambda f, v: open(f"{TR}/{f}", "w").write(v)
    old = {"tracing_cpumask": rd("tracing_cpumask"), "osnoise/timerlat_period_us": rd("osnoise/timerlat_period_us"),
           "trace_clock": rd("trace_clock").split("[")[1].split("]")[0] if "[" in rd("trace_clock") else "local",
           "current_tracer": rd("current_tracer"), "tracing_on": rd("tracing_on")}
    print("TIMERLAT_SAVED " + " ".join(f"{k}={v}" for k, v in old.items()))
    w("tracing_on", "0")
    w("current_tracer", "nop")
    w("trace", "")
    w("trace_clock", "mono")
    w("buffer_size_kb", "16384")
    w("tracing_cpumask", "1")
    w("osnoise/timerlat_period_us", "1000")
    w("current_tracer", "timerlat")
    w("tracing_on", "1")
    return old


def timerlat_collect(old, spans, res):
    w = lambda f, v: open(f"{TR}/{f}", "w").write(v)
    w("tracing_on", "0")
    lines = open(f"{TR}/trace").read().splitlines()
    w("current_tracer", "nop")
    w("trace", "")
    for k in ("tracing_cpumask", "osnoise/timerlat_period_us", "trace_clock", "current_tracer", "tracing_on"):
        w(k, old[k])
    rd = lambda f: open(f"{TR}/{f}").read().strip()
    print("TIMERLAT_RESTORED " + " ".join(f"{k}={rd(k)}" for k in ("tracing_cpumask", "current_tracer", "tracing_on", "osnoise/timerlat_period_us")))
    lat = []  # (timestamp s, irq latency ns)
    for l in lines:
        if "context" in l and " irq " in l and "timer_latency" in l:
            try:
                ts = float(l.split(": ")[0].split()[-1])
                lat.append((ts, int(l.split("timer_latency")[1].split()[0])))
            except (ValueError, IndexError):
                continue
    if not lat:
        print(f"TIMERLAT no samples ({len(lines)} lines)")
        return
    mx = max(lat, key=lambda x: x[1])
    per_tmo = []
    for i, r in enumerate(res):
        if r.startswith("err"):
            t0, t1 = spans[i]
            v = [n for t, n in lat if t0 <= t <= t1]
            per_tmo.append(f"pair{i}:samples={len(v)},max={max(v) / 1e6 if v else -1:.3f}ms")
    gaps = sorted((lat[k + 1][0] - lat[k][0], lat[k][0]) for k in range(len(lat) - 1))[-3:]
    print(f"TIMERLAT samples={len(lat)} max_irq_lat={mx[1] / 1e6:.3f}ms over1ms={sum(n > 1e6 for _, n in lat)} "
          f"over100ms={sum(n > 1e8 for _, n in lat)} largest_sample_gaps_s={[round(g, 3) for g, _ in gaps]} timeouts={' '.join(per_tmo)}")


def soak(mod, maxp, stop_tmo, seed):
    """No injection: run write/read pairs until stop_tmo natural host timeouts (about 1 in 100 pairs on 11-05),
    then report, for each timeout, how many of the next 10 pairs passed. Stock is expected to stay wrong
    after a timeout (RX FIFO residue), the fixed module to recover on the next pair."""
    rnd = random.Random(seed)
    dev = load(mod)
    print("ENV cmdline=" + open("/proc/cmdline").read().strip() + " irqbalance=" + sh("systemctl is-active irqbalance").stdout.strip()
          + " default_affinity=" + open("/proc/irq/default_smp_affinity").read().strip())
    irq, info = irq_info()
    aff = os.environ.get("SOAK_AFFINITY", "")
    aff0 = open(f"/proc/irq/{irq}/smp_affinity").read().strip() if irq else ""
    if aff and irq:
        open(f"/proc/irq/{irq}/smp_affinity", "w").write(aff)  # temporary, restored below
    idle_saved = {}
    if os.environ.get("SOAK_NOIDLE") == "1":  # disable cpuidle states >= 1 on every CPU, restored in finally
        for f in sorted(glob.glob("/sys/devices/system/cpu/cpu*/cpuidle/state*/disable")):
            idle_saved[f] = open(f).read().strip()
        names = sorted({open(os.path.dirname(f) + "/name").read().strip() + "@" + os.path.basename(os.path.dirname(f))
                        for f in idle_saved})
        print(f"NOIDLE saved={len(idle_saved)} states={names}")
        for f in idle_saved:
            if not f.split("/cpuidle/")[1].startswith("state0"):
                open(f, "w").write("1")
    stopped = os.environ.get("SOAK_IRQBAL_STOP") == "1" and sh("systemctl is-active irqbalance").stdout.strip() == "active"
    if stopped:
        sh("systemctl stop irqbalance")
    print(f"IRQ before {info} -> set_affinity={aff or '-'} irqbalance_stopped={stopped}")
    try:
        _soak_loop(dev, rnd, maxp, stop_tmo, mod)
    finally:
        for f, v in idle_saved.items():
            open(f, "w").write(v)
        if idle_saved:
            print("NOIDLE restored " + str(all(open(f).read().strip() == v for f, v in idle_saved.items())))
        if aff and irq:
            open(f"/proc/irq/{irq}/smp_affinity", "w").write(aff0)
        if stopped:
            sh("systemctl start irqbalance")
        print(f"IRQ after {irq_info()[1]} irqbalance={sh('systemctl is-active irqbalance').stdout.strip()}")


def _soak_loop(dev, rnd, maxp, stop_tmo, mod):
    res = []
    t0 = time.time()
    batch = int(os.environ.get("SOAK_BATCH", "0"))  # >0: reopen spidev every batch pairs and idle 0.5..1.5 s (sweep-like)
    tirq = trace_setup() if os.environ.get("SOAK_TRACE") == "1" else None
    tl_old = timerlat_setup() if os.environ.get("SOAK_TIMERLAT") == "1" else None
    spans = []
    tmo_regs = []
    can_read, why = regs_allowed()
    print(f"REGS_GUARD {why}")
    fd = os.open(dev, os.O_RDWR)
    while len(res) < maxp:
        if batch and res and len(res) % batch == 0:
            os.close(fd)
            time.sleep(0.5 + rnd.random())
            fd = os.open(dev, os.O_RDWR)
        ts = time.clock_gettime(time.CLOCK_MONOTONIC)
        res.append(pair(fd, [rnd.randrange(256) for _ in range(4)]))
        spans.append((ts, time.clock_gettime(time.CLOCK_MONOTONIC)))
        if can_read and res[-1].startswith("err") and len(tmo_regs) < 5:
            tmo_regs.append(f"pair{len(res) - 1}: {regs()}")  # read only: ip2intc_irpt = GIE & |(IISR & IIER)
        tmo = [i for i, r in enumerate(res) if r.startswith("err")]
        if len(tmo) >= stop_tmo and len(res) >= tmo[-1] + 11:
            break
    os.close(fd)
    if tirq is not None:
        trace_collect(tirq, spans, res)
    if tl_old is not None:
        timerlat_collect(tl_old, spans, res)
    tmo = [i for i, r in enumerate(res) if r.startswith("err")]
    after = [sum(r == "ok" for r in res[i + 1:i + 11]) for i in tmo]
    first_fail = next((i for i, r in enumerate(res) if r != "ok"), -1)
    srcv = sh("cat /sys/module/spi_xilinx/srcversion").stdout.strip()
    print(f"SOAK batch={batch} mod={os.path.basename(mod)} srcversion={srcv} pairs={len(res)} ok={sum(r == 'ok' for r in res)} "
          f"timeouts_at={tmo} ok_in_next10={after} first_fail={first_fail} "
          f"fail_kinds={sorted(set(r[:3] for r in res if r != 'ok'))} secs={time.time() - t0:.0f}")
    for r in tmo_regs:
        print(f"TMOREGS {r}")


def main():
    mod = sys.argv[1]
    if len(sys.argv) > 2 and sys.argv[2] == "soak":  # drvfix_test.py <mod> soak [max_pairs] [stop_after_timeouts] [seed]
        soak(mod, int(sys.argv[3]) if len(sys.argv) > 3 else 1500, int(sys.argv[4]) if len(sys.argv) > 4 else 3,
             int(sys.argv[5]) if len(sys.argv) > 5 else 1)
        return
    nb = int(sys.argv[2]) if len(sys.argv) > 2 else 5
    na = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    rnd = random.Random(int(sys.argv[4]) if len(sys.argv) > 4 else 1)
    dev = load(mod)
    fd = os.open(dev, os.O_RDWR)
    before = [pair(fd, [rnd.randrange(256) for _ in range(4)]) for _ in range(nb)]
    r_idle = regs()
    sr0, sr1 = inject()
    r_inj = regs()
    txo = rd32(0x74)
    if sr1 & 0x04 or txo != 0:  # TX_EMPTY still set, or more than one byte queued
        wr32(0x40, 0x0A)        # SRR software reset so the module can be swapped safely
        os.close(fd)
        sys.exit(f"INJECT_BAD sr={sr0:08x}->{sr1:08x} txo={txo} (IP reset, test stopped)")
    after = []
    for i in range(na):
        after.append(pair(fd, [rnd.randrange(256) for _ in range(4)]))
        if i == 0:
            r_first = regs()
    r_end = regs()
    os.close(fd)
    if after[-1] != "ok":
        wr32(0x40, 0x0A)        # SRR software reset before the next rmmod (rmmod on a wedged core hung the KD240)
    srcv = sh("cat /sys/module/spi_xilinx/srcversion").stdout.strip()
    print(f"DRVFIX mod={os.path.basename(mod)} srcversion={srcv} dev={dev} "
          f"before={sum(r == 'ok' for r in before)}/{nb} inject_sr={sr0:08x}->{sr1:08x} "
          f"after={' '.join(after)}")
    print(f"REGS idle: {r_idle}\nREGS injected: {r_inj}\nREGS after first pair: {r_first}\nREGS end: {r_end}")
    print("DMESG " + " | ".join(sh("dmesg | grep -iE 'spi|a0010000' | tail -6").stdout.strip().splitlines()))


main()
