# 지어낸 프로토콜의 시험이 칩을 시작하고 끝에 지각 깃발을 확인할 때 쓰는 도구
"""For the tests of an invented protocol.

  bench, pc = await start_node(dut)      reset, load the firmware, start it
      bench: drive(pin, level or None), line(pin), level(pin) for the partner's side of P0 to P7, and other(pin): what
             the chip drives on the wire (0, 1 or None)
      pc:    the computer behind the chip. pc.out is a list of bytes it still has to send (append to it), pc.got the list
             of bytes that came back, pc.got.at the times (us) at which they came; await pc.wait_got(n, timeout_us),
             await pc.wait_sent(timeout_us)
  await end_node(bench, pc)              call it last in every test: no hart was late

The firmware is firmware/<id>.pe for core 0 and, if it exists, firmware/<id>_core1.pe for core 1. A second hart runs if
the program has its label: hart1 in the file for core 0, hart3 in the file for core 1. The computer's bytes go to and come
from core 0. If firmware/<id>.host exists, the computer sends its commands before it starts the program: one command a
line, its bytes in hexadecimal digits, and a comment after #."""
import glob
import os

from cocotb.triggers import ClockCycles
from test import HERE, Bench          # first: it puts tools/ on the path
from fw_host import Host  # noqa: E402
from peasm import assemble  # noqa: E402
from wires import Stamped, driven  # noqa: E402


async def _load(b, path, prog, start1, label):
    words, labels = assemble(open(path, encoding="utf8").read(), None)
    data = [prog, 0]
    for w in words:
        data += [w >> 8, w & 0xFF]
    await b.xfer(data)
    h1 = labels.get(label)
    if h1 is not None:
        await b.xfer([start1] + ([h1 >> 8, h1 & 0xFF] if h1 > 255 else [h1]))
    return 1 if h1 is None else 3


async def start_node(dut):
    b = Bench(dut)
    b.other = lambda pin: driven(dut.uio_oe, dut.uio_out, pin)
    await b.start()
    main = [f for f in glob.glob(os.path.join(HERE, "..", "firmware", "*.pe")) if not f.endswith("_core1.pe")]
    assert len(main) == 1, main
    run = await _load(b, main[0], 0x10, 0x02, "hart1")
    second = main[0][:-3] + "_core1.pe"
    if os.path.exists(second):
        run |= await _load(b, second, 0x14, 0x04, "hart3") << 3
    await b.xfer([0x01, 4])
    if os.path.exists(main[0][:-3] + ".host"):
        for line in open(main[0][:-3] + ".host", encoding="utf8"):
            if line.split("#")[0].strip():
                await b.xfer(list(bytes.fromhex(line.split("#")[0])))
    await b.xfer([0x01, run])
    await ClockCycles(dut.clk, 2500)       # 50 us for the program to set up
    pc = Host(b)
    pc.got = Stamped()
    return b, pc


async def end_node(b, pc):
    await pc.stop()
    for cmd in (0x03, 0x05):
        late = (await b.xfer([cmd, 0, 0, 0, 0]))[4] & 0x88
        assert late == 0, f"a hart of core {(cmd - 3) // 2} was late (flags {late:#04x})"
