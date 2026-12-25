# Commodore 직렬 버스(IEC) 장치 펌웨어(fw/iec.pe = firmware/cbm_iec.pe)를 저장소 시험의 C64 모형으로 판정하고 sigrok iec 기대값(expect.json)을 남기는 cocotb 시험
# SPDX-License-Identifier: Apache-2.0
"""sigrok row iec (heldout/sigrok_list/PLAN_sigrok_list.md, row 32). The chip is one device on
the Commodore serial bus (P0 = ATN, P1 = CLK, P2 = DATA, open collector); the Commodore 64 is
the model of test/cbm_iec_model.py, written from the Commodore 64 Programmer's Reference Guide
(1982, pp. 362 to 366, docs/sources.tsv) and the KERNAL source. This file reuses the repository
test test/test_cbm_iec.py unchanged: its rig (ChipRig), its case `session` (open channel 2,
send "HI", read "OK\\r", close, as the KERNAL does it) and its table SESSION of the 14 bytes on
the bus. The model judges the times and the bytes; sigrok is only the outside reader.

expect.json: for every byte of SESSION the three annotations of the iec decoder (items = hex
byte, gpib = the decoder's GPIB name or character, eoi = EOI or blank), in the order judge_row.py
sorts them (by start sample, then text; the three of one byte share their samples). The flip is
DATA during bit 0 of the first byte the chip sends as a talker ($4F 'O', bit 0 = 1)."""
import json
import os
import sys

if os.environ.get("ROW_FW"):
    os.environ["CBM_IEC_FW"] = os.environ["ROW_FW"]   # read by test_cbm_iec at import

import cocotb  # noqa: E402
from late_check import no_late_at_end  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from cbm_iec_model import US, now  # noqa: E402
from test_cbm_iec import SESSION, ChipRig, case_session  # noqa: E402

OUT = os.environ.get("ROW_OUT")
TALK_BYTE = 7          # SESSION index of $4F, the chip's first byte as a talker
BLANK = " "            # the decoder's text for "no EOI" (and for a byte with no GPIB name)


def texts(row):
    _b, items, gpib, eoi = row
    return sorted([items, gpib, eoi or BLANK])


@cocotb.test(timeout_time=200, timeout_unit="ms")
@no_late_at_end
async def test_iec_session(dut):
    """The chip goes through open, name, read and close of a channel with the Commodore 64 model;
    the model checks every time of the table and the reports; the bytes on the bus are SESSION."""
    rig = ChipRig(dut)
    await rig.boot()
    spans = {}
    get = rig.ctl.get

    async def timed_get(*a, **k):
        t0 = now()
        r = await get(*a, **k)
        spans[len(rig.ctl.wire) - 1] = (t0, now())
        return r

    rig.ctl.get = timed_get
    await case_session(rig)
    await rig.finish("session")
    assert [(b, e) for b, _a, e in rig.ctl.wire] == [(r[0], r[3] == "EOI") for r in SESSION], rig.ctl.wire

    # bit 0 of $4F: from the fall of CLK that starts the byte to the fall that ends bit 0
    t0, t1 = spans[TALK_BYTE]
    falls = [t for t, v in rig.bus.CLK.edges(t0, t1) if v == 0]
    assert len(falls) >= 2, f"CLK edges of byte {TALK_BYTE}: {rig.bus.CLK.edges(t0, t1)}"
    a, b = falls[0] / US * 1000 + 200, falls[1] / US * 1000 - 200   # ns, 200 ns inside the cell
    expect = [t for row in SESSION for t in texts(row)]
    if OUT:
        with open(os.path.join(OUT, "expect.json"), "w") as f:
            json.dump({"pd": "iec:data=p2:clk=p1:atn=p0", "ann": "iec", "expect": expect,
                       "flip": {"ch": "p2", "t_ns": round(a), "dur_ns": round(b - a)},
                       "speed": "규격"}, f, ensure_ascii=False, indent=1)
