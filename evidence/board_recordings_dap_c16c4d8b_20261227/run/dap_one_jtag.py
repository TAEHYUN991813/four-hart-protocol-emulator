#!/usr/bin/env python3
# G474 의 ARM CMSIS-DAP 에 DAP 명령 패킷 하나로 SWD 의 라인 리셋+DPIDR 읽기, 또는 JTAG 의 TAP 리셋+IDCODE 읽기를 보내는 녹화용 PC 프로그램(설정 명령은 클록을 내지 않음)
"""usage: python3 -B dap_one.py <serial port> swd|jtag <kHz> <log> [<expected value, hex>]

Uses Probe of board_dap_director_20261227/pc/dap_bridge.py (the same serial framing as the runs). Before the one packet only commands that
do not clock the wires: DAP_Connect, DAP_SWJ_Clock, DAP_TransferConfigure (0 idle cycles, no retry), DAP_SWD_Configure or
DAP_JTAG_Configure (one device, IR 4 bits). So the first rising edge of SWCLK/TCK after the ILA is armed is the first bit of the packet.
  swd:  DAP_ExecuteCommands (0x7F) with DAP_SWJ_Sequence of 64 bits (56 high = line reset, 8 low = idle) and DAP_Transfer of one DP read
        of address 0 (DPIDR): 110 clocks in one packet, SWCLK on S0.
  jtag: one DAP_JTAG_Sequence (0x14) of eight parts: TMS high 6 (Test-Logic-Reset, IDCODE selected), 0, 1, 0, 0 (Shift-DR), 31 clocks
        TMS 0 and one with TMS 1 with TDO captured (the 32 bits of the IDCODE), then 1, 0 (Update-DR, Run-Test/Idle): 44 clocks.
At the end, also after a failure, DAP_Disconnect (0x03): ARM's code then calls PORT_OFF, which lets S0 and S1 go and drives S2 and S3 low, the
state that the check of the pins wants. It makes no rising edge on S0: the pull-up holds the wire high.
Last line: DAP_ONE <item> OK <value> | DAP_ONE <item> FAIL <why>. Exit 0 on OK (and the expected value, if given), else 1."""
import os
import sys

sys.path.insert(0, os.environ.get("DAP_PC", "<work>/GATE/v3v4_20261222/board_dap_director_20261227/pc"))
from dap_bridge import Probe

port, item, khz, logf = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
want = int(sys.argv[5], 16) if len(sys.argv) > 5 else None
le = lambda v, n=4: v.to_bytes(n, "little")
p = Probe(port, open(logf, "a"), float(os.environ.get("DAP_PATIENCE", 5)))


def ask(q, what):
    a = p.command(q)
    if a is None or a[0][:1] != q[:1]:
        print(f"DAP_ONE {item} FAIL no answer to {what}: {q.hex()}"); sys.exit(1)
    return a[0]


jt = item == "jtag"


def one():
    """the settings, the one packet; the value that was read"""
    if not jt:
        p.swclk(0)
    a = ask(bytes([0x02, 2 if jt else 1]), "DAP_Connect")
    if a[1] != (2 if jt else 1):
        print(f"DAP_ONE {item} FAIL DAP_Connect answered port {a[1]}"); sys.exit(1)
    ask(b"\x11" + le(khz * 1000), "DAP_SWJ_Clock")
    ask(bytes.fromhex("040000000000"), "DAP_TransferConfigure")
    ask(b"\x15\x01\x04" if jt else b"\x13\x00", "DAP_JTAG_Configure" if jt else "DAP_SWD_Configure")
    if not jt:
        seq = b"\x12\x40" + b"\xff" * 7 + b"\x00"
        tr = b"\x05\x00\x01\x02"
        a = ask(b"\x7f\x02" + seq + tr, "DAP_ExecuteCommands")
        # answer: 7F 02 | 12 status | 05 count response data[4]
        if len(a) < 10 or a[2] != 0x12 or a[3] != 0 or a[4] != 0x05:
            print(f"DAP_ONE swd FAIL answer {a.hex()}"); sys.exit(1)
        count, resp = a[5], a[6]
        if count != 1 or resp != 1:
            print(f"DAP_ONE swd FAIL transfer count {count} response {resp} (1 = OK): {a.hex()}"); sys.exit(1)
        v = int.from_bytes(a[7:11], "little")
    else:
        parts = [(0x46, 1), (0x01, 1), (0x41, 1), (0x02, 1), (0x80 | 31, 4), (0xC1, 1), (0x41, 1), (0x01, 1)]
        q = bytes([0x14, len(parts)]) + b"".join(bytes([i]) + b"\x00" * n for i, n in parts)
        a = ask(q, "DAP_JTAG_Sequence")
        if len(a) < 7 or a[1] != 0:
            print(f"DAP_ONE jtag FAIL answer {a.hex()}"); sys.exit(1)
        v = (int.from_bytes(a[2:6], "little") & 0x7FFFFFFF) | (a[6] & 1) << 31
    return v


try:
    v = one()
finally:
    a = p.command(b"\x03")
    if a is None or a[0][:2] != b"\x03\x00":
        print(f"DAP_ONE {item} FAIL DAP_Disconnect was not answered: the pins may still be driven"); sys.exit(1)
ok = want is None or v == want
print(f"DAP_ONE {item} {'OK' if ok else 'FAIL'} {v:08X}" + ("" if ok else f" (expected {want:08X})"))
sys.exit(0 if ok else 1)
