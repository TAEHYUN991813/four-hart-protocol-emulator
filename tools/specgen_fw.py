# 사양표(spec/*.json)에서 칩 위 감시 hart(witness) 펌웨어를 만들고 처리 시간(tick)을 정적으로 세는 생성기 뒷단
# SPDX-License-Identifier: Apache-2.0
"""Witness backend of tools/specgen.py (docs/spec_tables.md).

Each protocol has one template. A rule of the table is recognised by its shape (kind,
from, to, when, after, unless, events, ...), not by its name; a rule whose shape the
template does not know is refused, so the firmware never claims to check what it does
not. Thresholds come from the table in ticks (40 ns): a minimum is rounded up, a maximum
down. The template keeps the data memory layout of the hand-written witnesses
(firmware/witness_i2c.pe, witness_uart.pe) so that test/test_witness.py can run on a
generated file.

handling() walks the assembled program from each event handler back to the poll loop
and returns the longest path in ticks (one instruction per tick, a waitp.to costs its
window, a call costs the longest path of the subroutine). The waveform generator keeps
edges at least that far apart, and a table whose shortest interval is below it gets no
witness for that rule (see feasible()).
"""
import math
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from peasm import assemble  # noqa: E402

TICK_NS = 40
POLL = 4            # ticks of one rdp/and/cmp/jz sample of the poll loop
REPORT_MAX = 1      # reports assumed on one event when the handling time is counted
MUTANT = os.environ.get("SPECGEN_MUTANT", "")


class FwError(Exception):
    pass


def ticks_min(ns):
    return math.ceil(ns / TICK_NS)


def ticks_max(ns):
    return math.floor(ns / TICK_NS)


def sig(r):
    """The shape of a rule, without its numbers, id, code and texts."""
    t = lambda v: tuple(v) if isinstance(v, list) else ((v,) if v is not None else ())
    return (r["kind"], t(r.get("from")), r.get("to"), r.get("when"), t(r.get("after")),
            t(r.get("unless")), t(r.get("events")), r.get("forbid"), r.get("event"),
            r.get("max"), t(r.get("reset")))


def S(kind, frm=(), to=None, when=None, after=(), unless=(), events=(), forbid=None,
      event=None, mx=None, reset=()):
    return (kind, tuple(frm), to, when, tuple(after), tuple(unless), tuple(events), forbid,
            event, mx, tuple(reset))


# ---------------------------------------------------------------------------------- I2C
I2C_SHAPES = {
    S("min", ["SCL_FALL"], "SCL_RISE", "busy"): "low",
    S("min", ["SCL_RISE"], "SCL_FALL", "busy", unless=["START", "SR"]): "high",
    S("min", ["SDA_LOW"], "SCL_RISE", "busy", after=["SCL_FALL"]): "sudat",
    S("order", events=["SR", "STOP"], forbid="in_byte"): "bytebreak",
    S("count", event="SDA_HIGH", mx=1, reset=["SCL_RISE", "STOP"]): "sdatwice",
    S("min", ["START", "SR"], "SCL_FALL", after=["SCL_FALL"]): "hdsta",
    S("min", ["SCL_RISE"], "SR"): "susta",
    S("min", ["SCL_RISE"], "STOP", "busy"): "susto",
    S("min", ["STOP"], "START"): "buf",
    S("max", ["SCL_FALL"], "SDA_LOW", "busy"): "vd",
    S("min", ["SCL_RISE"], "SCL_RISE", "busy", after=["START", "SR"]): "period",
}
# threshold byte of each I2C check. The first three are the hand-written witness's (data
# memory, the host may change them; 0 = the table's value). The others are written at
# start from the table into the frame buffer (0x20.., reached by an absolute ld/st; the
# witness arms neither the capture nor Ethernet, which would own it) and the host
# cannot change them.
I2C_THR = {"low": 0x18, "high": 0x19, "sudat": 0x1A, "hdsta": 0x20, "susta": 0x21,
           "susto": 0x22, "buf": 0x23, "vd": 0x24, "period": 0x25}
I2C_VAR = {"WHI": 0x28}   # WRT shares 0x1F with WSU: never live at the same time


def i2c_counter(code):
    return 0x10 + code - 1 if code <= 5 else 0xF0 + code - 6


def i2c_witness(t, rules):
    """rules: [(rule, check name)] of the table that the template implements."""
    scl, sda = t["pins"]["scl"], t["pins"]["sda"]
    C = {name: r for r, name in rules}
    code = {name: r["code"] for r, name in rules}
    thr = {}
    for name, r in C.items():
        if name in I2C_THR:
            v = ticks_max(r["ns"]) if r["kind"] == "max" else ticks_min(r["ns"])
            if MUTANT == "fw_tick50":
                v = ticks_min(r["ns"] * TICK_NS / 50)
            if not 1 <= v <= 255:
                raise FwError(f"{r['id']}: {v} ticks does not fit the witness's 8-bit times")
            thr[name] = v
    for name, c in code.items():
        if not 1 <= c <= 15:
            raise FwError(f"code {c} out of 1..15")
    if name_clash(code):
        raise FwError("two I2C checks share a code")
    L = []
    E = L.append
    lt = "jnc" if MUTANT != "fw_min_flip" else "jc"     # min checks: no report while value >= threshold
    E(f"; {t['table']}: tools/specgen.py 가 사양표 spec/{t['table']}.json 에서 생성한 I2C 감시 hart 펌웨어(손으로 고치지 말 것)")
    E(f"; {t['title']}. Source: {t['source']}.")
    E("; Generated file; docs/spec_tables.md. Hart 1 reads SCL and SDA and never drives them;")
    E("; hart 0 halts (append this file to a hart-0 firmware to watch that firmware's lines).")
    E("; Checks (code: rule, threshold in ticks of 40 ns, data memory address of the threshold):")
    for r, name in rules:
        a = I2C_THR.get(name)
        E(f";   {r['code']:2d} {r['id']:<10s} {r['kind']:<5s} "
          + (f"{thr[name]:3d} ticks at 0x{a:02X} ({r['ns']} ns)" if a else "-")
          + f"  [{r['src']}]")
    E("; Counters: code 1..5 at 0x10 + code - 1, code 6.. at 0xF0 + code - 6 (stop at 255);")
    E("; 0x15 FIFO reports dropped, 0x16 bytes (nine pulses), 0x17 STARTs and repeated STARTs.")
    E("; Log: code, value pairs in a ring of 8 at 0xE0..0xEF, 0x1D the next entry; with 0x1E")
    E("; nonzero each pair also goes to the host FIFO. Values are ticks, pulses of the byte")
    E("; (byte_break) or SDA changes in the HIGH (sda_twice). A threshold byte of 0 means the")
    E("; table's value. Sampling and the tSU;DAT window are those of firmware/witness_i2c.pe.")
    E(f".equ WSCL, {scl}")
    E(f".equ WSCLM, {1 << scl}")
    E(f".equ WSDAM, {1 << sda}")
    E(f".equ WM, {(1 << scl) | (1 << sda)}")
    for k, v in (("WC", 0x10), ("WC0", 0x0F), ("WCN", -15), ("WTL", 0x18), ("WTH", 0x19),
                 ("WTS", 0x1A), ("WHC", 0x1B), ("WLO", 0x1C), ("WLI", 0x1D), ("WFIFO", 0x1E),
                 ("WSU", 0x1F), ("WRT", 0x1F), ("WLOG", 0xE0), ("WTSW", 24), ("WTSD", 12), ("WTRES", 224)):
        E(f".equ {k}, {v}")
    for name, a in I2C_THR.items():
        if name in thr and a >= 0x20:
            E(f".equ WT_{name.upper()}, 0x{a:02X}")
    for k, a in I2C_VAR.items():
        E(f".equ {k}, 0x{a:02X}")
    E("")
    E("        halt                    ; hart 0: nothing (when this file runs alone)")
    E("; r0 timer, r1 state (0xFE bus free, 0xFF after START before the first fall, 0..8")
    E("; pulses of the byte), r2 value, r3 mask, r4 low time before the last SDA change or")
    E("; code, r5 WSCLM, r6 last sample, r7 this sample")
    first = True
    for name in I2C_THR:
        if name not in thr:
            continue
        a = I2C_THR[name]
        lab = "hart1:  " if first else "        "
        first = False
        if a < 0x20:
            E(f"{lab}ld r0, 0x{a:02X}")
            E("        cmpi r0, 0")
            E(f"        jnz wi_{name}")
            E(f"        ldi r0, {thr[name]}")
            E(f"        st r0, 0x{a:02X}")
        else:
            E(f"{lab}ldi r0, {thr[name]}")
            E(f"        st r0, WT_{name.upper()}")
            continue
        E(f"wi_{name}:")
    E(("hart1:  " if first else "        ") + "ldi r0, 0")
    E("        ldi r2, WC+8")
    E("wi4:    addi r2, 0xFF")
    E("        st r0, [r2]")
    E("        cmpi r2, WC")
    E("        jnz wi4")
    hi = [c for c in code.values() if c >= 6]
    if hi:
        E(f"        ldi r2, 0x{0xF0 + max(hi) - 5:02X}")
        E("wi5:    addi r2, 0xFF")
        E("        st r0, [r2]")
        E("        cmpi r2, 0xF0")
        E("        jnz wi5")
    E("        st r0, WHC")
    if "period" in C:
        E("        st r0, WHI")
    E("        ldi r0, WLOG")
    E("        st r0, WLI")
    E("        ldi r3, WM")
    E("        ldi r5, WSCLM")
    E("        rdp r6")
    E("        and r6, r3")
    E("        ldi r1, 0xFE")
    E("        ldi r4, 0")
    E("        tset 255                ; counts down from 255 ticks and stops at 0")
    E("wl:     rdp r7")
    E("        and r7, r3")
    E("        cmp r7, r6")
    E("        jz wl")
    E("wdet:   tgetl r0                ; 255 - ticks since the last change")
    E("        tset 255                ; restart at every change")
    E("        test r6, r5")
    E("        jz wlow")
    E("        test r7, r5")
    E("        jz wfall")
    E("; SDA changed while SCL stayed high: a START (SDA fell) or a STOP (rose).")
    E("wsda:")
    if "susta" in C or "susto" in C:
        E("        ldi r2, 255")
        E("        sub r2, r0")
        E("        ld r4, WRT")
        E("        add r4, r2")
        E("        jnc wh0")
        E("        ldi r4, 255")
        E("wh0:    st r4, WRT              ; ticks since the SCL rise")
    if "sdatwice" in C:
        E("        ld r2, WHC")
        E("        addi r2, 1")
        E("        st r2, WHC")
        E("        cmpi r2, 2")
        E("        jc wh1")
        E(f"        ldi r4, {code['sdatwice']}               ; a second change in this high")
        E("        call wrep")
    E("wh1:")
    if "bytebreak" in C:
        E("        cmpi r1, 9")
        E("        jnc wh2                 ; bus free, or a START not followed by a fall yet")
        E("        cmpi r1, 0")
        E("        jz wh2                  ; at a byte boundary")
        E("        mov r2, r1")
        E(f"        ldi r4, {code['bytebreak']}               ; inside a byte")
        E("        call wrep")
    E("wh2:    ldi r2, WSDAM")
    E("        and r2, r7")
    E("        jnz wstp")
    if "buf" in C or "susta" in C:
        E("        cmpi r1, 0xFE")
        E("        jnz wsr                 ; busy: a repeated START")
    if "buf" in C:
        E("        ldi r2, 255")
        E("        sub r2, r0              ; ticks since the last change (the STOP)")
        E("        ld r4, WT_BUF")
        E("        cmp r2, r4")
        E(f"        {lt} wst1")
        E(f"        ldi r4, {code['buf']}")
        E("        call wrep")
    if "buf" in C or "susta" in C:
        E("        jmp wst1")
    E("wsr:")
    if "susta" in C:
        E("        ld r2, WRT")
        E("        ld r4, WT_SUSTA")
        E("        cmp r2, r4")
        E(f"        {lt} wst1")
        E(f"        ldi r4, {code['susta']}")
        E("        call wrep")
    E("wst1:   ldi r1, 0xFF            ; START")
    E("        ld r2, WC+7")
    E("        addi r2, 1")
    E("        jc wnx0")
    E("        st r2, WC+7")
    E("wnx0:")
    if "period" in C:
        E("        ldi r4, 0")
        E("        st r4, WHI              ; no clock period across a START")
    E("        jmp wnx")
    E("wstp:")
    if "susto" in C:
        E("        cmpi r1, 0xFE")
        E("        jz wsp1")
        E("        ld r2, WRT")
        E("        ld r4, WT_SUSTO")
        E("        cmp r2, r4")
        E(f"        {lt} wsp1")
        E(f"        ldi r4, {code['susto']}")
        E("        call wrep")
    E("wsp1:   ldi r1, 0xFE            ; STOP: the bus is free; a START may follow in the")
    E("        ldi r2, 0               ; same SCL high")
    E("        st r2, WHC")
    E("        jmp wnx")
    E("; SCL fell: tHIGH (not the hold time of a START), one pulse.")
    E("wfall:  ldi r4, 0")
    E("        cmpi r1, 0xFE")
    E("        jz wnx")
    E("        cmpi r1, 0xFF")
    E(f"        jz {'wfs' if 'hdsta' in C else 'wf8'}")
    E("        ldi r2, 255")
    E("        sub r2, r0              ; tHIGH")
    if "period" in C:
        E("        st r2, WHI")
    if "high" in C:
        E("        ld r4, WTH")
        E("        cmp r2, r4")
        E(f"        {lt} wf1")
        E(f"        ldi r4, {code['high']}")
        E("        call wrep")
    E("wf1:    ldi r4, 0")
    E("        addi r1, 1")
    E("        cmpi r1, 9")
    E("        jnz wnx")
    E("        ld r2, WC+6             ; nine pulses: a byte and its ACK")
    E("        addi r2, 1")
    E("        jc wf8")
    E("        st r2, WC+6")
    E("wf8:    ldi r1, 0")
    E("        jmp wnx")
    if "hdsta" in C:
        E("wfs:")
        E("        ldi r2, 255")
        E("        sub r2, r0              ; tHD;STA")
        E("        ld r4, WT_HDSTA")
        E("        cmp r2, r4")
        E(f"        {lt} wfs1")
        E(f"        ldi r4, {code['hdsta']}")
        E("        call wrep")
        E("wfs1:   ldi r4, 0")
        E("        jmp wf8")
    E("; SCL was low.")
    E("wlow:   test r7, r5")
    E("        jnz wrise")
    E("wsdl:   tset WTSW               ; SDA changed with SCL low: wait for the rise")
    E("        waitp.to WSCL, 1        ; @wait 24")
    E("        jz wsl2")
    E("wwin:   tgetl r2                ; SCL rose in the window")
    E("        tset 255                ; tHIGH from here")
    E("        ldi r7, WTSW+9")
    E("        sub r7, r2              ; ticks from the SDA change seen to the rise (11 when SCL")
    E("                                ; was already high at the first look)")
    E("        mov r2, r7")
    E("        ldi r7, 255")
    E("        sub r7, r0              ; the low up to the SDA change")
    E("        add r4, r7              ; tVD of this change")
    if "vd" not in C:                    # as firmware/witness_i2c.pe
        E("        jc wsr1")
        E("        add r4, r2              ; tLOW")
        E("        jnc wsr2")
        E("wsr1:   ldi r4, 255")
    else:
        E("        jnc wsv")
        E("        ldi r4, 255")
        E("wsv:")
    if "vd" in C:
        E("        cmpi r1, 0xFE")
        E("        jz wsv1")
        E("        ld r7, WT_VD")
        E("        cmp r7, r4")
        E(f"        {'jnc' if MUTANT != 'fw_max_flip' else 'jc'} wsv1                ; tVD;DAT at most the threshold")
        E("        st r2, WSU")
        E("        mov r2, r4")
        E("        st r4, WLO")
        E(f"        ldi r4, {code['vd']}")
        E("        call wrep")
        E("        ld r4, WLO")
        E("        ld r2, WSU")
    if "vd" in C:
        E("wsv1:   add r4, r2              ; tLOW")
        E("        jnc wsr2")
        E("        ldi r4, 255")
    E("wsr2:   rdp r7                  ; the sample after the rise")
    E("        and r7, r3")
    E("        ldi r0, 0")
    E("        st r0, WHC")
    if "susta" in C or "susto" in C:
        E("        st r0, WRT")
    E("        cmpi r1, 0xFE")
    E("        jz wnx")
    if "sudat" in C:
        E("        cmpi r2, WTSD")
        E("        jnc wr2                 ; tSU;DAT r2 against WTS, then tLOW r4")
        E("        st r4, WLO              ; risen before the first look: too fast to time")
        E(f"        ldi r4, {code['sudat']}")
        E("        call wrep")
        E("        jmp wr5")
    else:
        E("        jmp wr4")
    E("wsl2:   tset WTRES              ; no rise in the window: the low goes on")
    E("        ldi r2, 255")
    E("        sub r2, r0")
    E("        add r4, r2              ; the low up to the SDA change")
    E(f"        jnc {'wsl3' if 'vd' in C else 'wnx'}")
    E("        ldi r4, 255")
    E("wsl3:")
    if "vd" in C:
        E("        cmpi r1, 0xFE")
        E("        jz wnx")
        E("        ld r2, WT_VD")
        E("        cmp r2, r4")
        E(f"        {'jnc' if MUTANT != 'fw_max_flip' else 'jc'} wnx")
        E("        mov r2, r4")
        E("        st r4, WLO")
        E(f"        ldi r4, {code['vd']}")
        E("        call wrep")
        E("        ld r4, WLO")
    E("        jmp wnx")
    E("; SCL rose: tLOW, and tSU;DAT when SDA changed in the same sample.")
    E("wrise:  ldi r2, 255")
    E("        sub r2, r0              ; ticks since the fall, or since the last SDA change")
    E("        add r4, r2              ; tLOW")
    E("        jnc wr0")
    E("        ldi r4, 255")
    E("wr0:    ldi r0, 0")
    E("        st r0, WHC")
    if "susta" in C or "susto" in C:
        E("        st r0, WRT")
    E("        cmpi r1, 0xFE")
    E("        jz wnx")
    E("        mov r0, r6")
    E("        xor r0, r7")
    E("        cmp r0, r5")
    E("        jz wr4                  ; only SCL changed")
    if "vd" in C:
        E("        ld r2, WT_VD           ; SDA changed in this sample: its tVD is the whole low")
        E("        cmp r2, r4")
        E(f"        {'jnc' if MUTANT != 'fw_max_flip' else 'jc'} wr1")
        E("        mov r2, r4")
        E("        st r4, WLO")
        E(f"        ldi r4, {code['vd']}")
        E("        call wrep")
        E("        ld r4, WLO")
    E("wr1:    ldi r2, 0               ; tSU;DAT 0")
    E("wr2:    st r4, WLO")
    if "sudat" in C:
        E("        ld r4, WTS")
        E("        cmp r2, r4")
        E(f"        {lt} wr5")
        E(f"        ldi r4, {code['sudat']}")
        E("        call wrep")
    E("wr5:    ld r4, WLO")
    E("wr4:    mov r2, r4              ; tLOW")
    if "low" in C:
        E("        ld r4, WTL")
        E("        cmp r2, r4")
        E(f"        {lt} wr6")
        E(f"        ldi r4, {code['low']}")
        E("        call wrep")
    E("wr6:")
    if "period" in C:
        E("        ld r4, WHI")
        E("        cmpi r4, 0")
        E("        jz wr7                  ; first clock after a START")
        E("        add r2, r4              ; the HIGH before and this LOW")
        E("        jnc wr6a")
        E("        ldi r2, 255")
        E("wr6a:   ld r4, WT_PERIOD")
        E("        cmp r2, r4")
        E(f"        {lt} wr7")
        E(f"        ldi r4, {code['period']}")
        E("        call wrep")
    E("wr7:    ldi r4, 0")
    E("wnx:    mov r6, r7")
    E("        jmp wl")
    E("")
    E("; A violation: code r4, value r2: the log, its counter, the FIFO if asked.")
    E("wrep:   ld r0, WLI")
    E("        st r4, [r0]")
    E("        addi r0, 1")
    E("        st r2, [r0]")
    E("        addi r0, 1")
    E("        cmpi r0, WLOG+16")
    E("        jnz wrl")
    E("        ldi r0, WLOG")
    E("wrl:    st r0, WLI")
    if hi:
        E("        cmpi r4, 6")
        E("        jnc wrx                 ; codes 6 and up")
    E("        addi r4, WC0            ; counter address WC + code - 1")
    E("        ld r0, [r4]")
    E("        addi r0, 1")
    E("        jc wrp1")
    E("        st r0, [r4]")
    E("wrp1:   addi r4, WCN            ; back to the code")
    if hi:
        E("        jmp wrf")
        E("wrx:    addi r4, 0xEA           ; counter 0xF0 + code - 6")
        E("        ld r0, [r4]")
        E("        addi r0, 1")
        E("        jc wrx1")
        E("        st r0, [r4]")
        E("wrx1:   addi r4, 0x16           ; back to the code")
    E("wrf:    ld r0, WFIFO")
    E("        cmpi r0, 0")
    E("        jz wrp3")
    E("        txb.nb r4")
    E("        jz wrp2")
    E("        txb r2")
    E("        ret")
    E("wrp2:   ld r0, WC+5")
    E("        addi r0, 1")
    E("        jc wrp3")
    E("        st r0, WC+5")
    E("wrp3:   ret")
    text = "\n".join(L) + "\n"
    counters = {r["code"]: i2c_counter(r["code"]) for r, _ in rules}
    meta = {
        "counters": counters, "log": 0xE0, "next": 0x1D, "fifo_flag": 0x1E,
        "thresholds": {C[n]["id"]: [I2C_THR[n], thr[n]] for n in thr},
        "extra": {"dropped": 0x15, "bytes": 0x16, "starts": 0x17},
        "zero": sorted(set([I2C_THR[n] for n in thr if I2C_THR[n] < 0x20] + list(range(0x10, 0x18))
                           + [0xF0 + c - 6 for c in hi])),
        "entries": {"SCL_RISE": "wrise", "SCL_RISE_WIN": "wwin", "SCL_FALL": "wfall",
                    "SDA_LOW": "wsdl", "SDA_HIGH": "wsda"},
        "loop": "wl", "det": "wdet", "window": 24,
    }
    return text, meta


def name_clash(code):
    v = list(code.values())
    return len(v) != len(set(v))


# --------------------------------------------------------------------------------- UART
UART_KINDS = ("framing", "stop", "start_glitch", "noise", "parity")


def uart_witness(t, rules):
    f = t["frame"]
    pin, stops, par = f["pin"], f["stop_bits"], f["parity"]
    bit = round(1e9 / f["baud"] / TICK_NS)
    if MUTANT == "fw_tick50":
        bit = round(1e9 / f["baud"] / 50)
    if f["data_bits"] != 8 or f["order"] != "lsb" or f["idle"] != 1:
        raise FwError("the UART template handles 8 data bits, LSB first, idle high")
    if bit < 50:
        raise FwError(f"bit time {bit} ticks: the UART template needs at least 50")
    if stops not in (1, 2):
        raise FwError("stop bits 1 or 2")
    C = {name: r for r, name in rules}
    code = {name: r["code"] for r, name in rules}
    if "stop" in C and abs(C["stop"]["bits"] - (stops - 1 + 0.25)) > 1e-9:
        raise FwError("the UART template's stop window is (stop bits - 1 + 1/4) bit after the first stop sample")
    if "parity" in C and par == "none":
        raise FwError("parity rule without parity in the frame")
    p = 0 if par == "none" else 1
    n1 = 9 + p                     # index of the first stop bit (0 = start)
    L = []
    E = L.append
    E(f"; {t['table']}: tools/specgen.py 가 사양표 spec/{t['table']}.json 에서 생성한 UART 감시 hart 펌웨어(손으로 고치지 말 것)")
    E(f"; {t['title']}. Source: {t['source']}.")
    E("; Generated file; docs/spec_tables.md. Hart 1 reads WPIN and never drives it; hart 0 halts.")
    E(f"; Frame: start bit, 8 data bits LSB first, {'no parity' if not p else par + ' parity'}, "
      f"{stops} stop bit{'s' if stops > 1 else ''}; bit time {bit} ticks (0x00, 0x01; 0 = this).")
    E("; Checks (code: rule):")
    for r, name in rules:
        E(f";   {r['code']} {r['id']:<12s} [{r['src']}]")
    E("; Values: the bit at the sample point where the check fails (0 start, 1..8 data,"
      + (" 9 parity, 10.. stop)" if p else " 9.. stop)") + "; short stop: the last stop bit.")
    E("; Counters: 0x10 good frames, 0x10 + code (stop at 255), 0x17 FIFO pairs dropped.")
    E("; Log: code, value pairs in a ring of 8 at 0xE0..0xEF, 0x1D the next entry; each pair also")
    E("; goes to the host FIFO. Sampling as in firmware/witness_uart.pe: half a bit from the start")
    E("; edge, then one bit time; each period ends in a waitp.to time-out, the branch and the tsetr")
    E("; after it take two more ticks, so the periods are loaded two (the first three) ticks short.")
    E(f".equ WPIN, {pin}")
    E(f".equ D_BIT, {bit}")
    for k, v in (("S_BH", 0), ("S_BL", 1), ("WFR", 0x10), ("WDR", 0x17), ("WLI", 0x1D),
                 ("WLOG", 0xE0), ("WWH", 0x1B), ("WWL", 0x1C), ("WTMP", 0x1A)):
        E(f".equ {k}, {v}")
    E("")
    E("        halt                    ; hart 0: nothing")
    E("; r0 sample / temp, r1 samples left, r2:r3 bit time - 2, r4:r5 half a bit - 3,")
    E("; r6 parity of the data bits, r7 code")
    E("hart1:  ld r2, S_BH")
    E("        ld r3, S_BL")
    E("        mov r0, r2")
    E("        or r0, r3")
    E("        jnz wd1")
    E(f"        ldi r2, {bit >> 8}")
    E(f"        ldi r3, {bit & 0xFF}")
    E("        st r2, S_BH")
    E("        st r3, S_BL")
    E("wd1:    ldi r0, 0")
    E("        ldi r1, WDR+1")
    E("wd5:    addi r1, 0xFF")
    E("        st r0, [r1]")
    E("        cmpi r1, WFR")
    E("        jnz wd5")
    E("        mov r4, r2              ; r4:r5 = bit / 2 - 3, r2:r3 = bit - 2 (16 bit)")
    E("        mov r5, r3")
    E("        shr r5")
    E("        shr r4")
    E("        jnc wd6")
    E("        addi r5, 0x80")
    E("wd6:    addi r5, 0xFD")
    E("        jc wd7")
    E("        addi r4, 0xFF")
    E("wd7:    addi r3, 0xFE")
    E("        jc wd8")
    E("        addi r2, 0xFF")
    E("wd8:    mov r0, r4              ; stop window: a quarter bit (from the half), plus a bit")
    E("        mov r7, r5              ; for a second stop bit")
    E("        shr r7")
    E("        shr r0")
    E("        jnc wd9")
    E("        addi r7, 0x80")
    E("wd9:")
    if stops == 2:
        E("        add r7, r3")
        E("        jnc wd11")
        E("        addi r0, 1")
        E("wd11:   add r0, r2")
    # The window starts at the tsetr of wsw, 7 ticks after the stop bit is read (addi, jz,
    # cmpi, jnz, ld, ld, tsetr): without this the window ends about 7 ticks past the rule's
    # (stop bits - 1 + 1/4) bit, as in firmware/witness_uart.pe (docs/spec_tables.md).
    over = 6 if stops == 1 else 4
    if MUTANT == "fw_uart_window":
        over = 0
    if over:
        E(f"        addi r7, {-over}               ; less the ticks before the window starts")
        E("        jc wd12")
        E("        addi r0, 0xFF")
        E("wd12:")
    E("        st r0, WWH")
    E("        st r7, WWL")
    E("        ldi r0, WLOG")
    E("        st r0, WLI")
    E("widle:  waitp WPIN, 1")
    E("wfall:  waitp WPIN, 0           ; a start edge")
    E("        tsetr r4, r5")
    E("        waitp.to WPIN, 1        ; high again before the middle of the start bit")
    E("        jz wsb")
    E("        ldi r1, 0")
    E(f"        ldi r7, {code.get('start_glitch', 0)}")
    if "start_glitch" in C:
        E("        call wrep")
    E("        jmp widle")
    E("wsb:    tsetr r2, r3            ; the middle of the start bit")
    E(f"        ldi r1, {n1}               ; samples to come: data bits"
      + (", parity" if p else "") + ", the first stop bit")
    E("        ldi r6, 0")
    E("w0:     waitp.to WPIN, 1        ; the line is low: to the next middle, one change at most")
    E("        jz ws")
    E("        waitp.to WPIN, 0")
    E("        jz ws")
    E("        jmp wgl")
    E("w1:     waitp.to WPIN, 0        ; the line is high")
    E("        jz ws")
    E("        waitp.to WPIN, 1")
    E("        jz ws")
    E(f"wgl:    ldi r7, {code.get('noise', 0)}               ; two changes between two samples")
    E(f"        ldi r0, {n1 + 1}")
    E("        sub r0, r1")
    E("        mov r1, r0")
    if "noise" in C:
        E("        call wrep")
    E("        jmp widle")
    E("ws:     tsetr r2, r3            ; the middle of a bit")
    E("        ldi r0, 0")
    E("        shin r0, WPIN           ; r0 = the level")
    E("        addi r1, 0xFF")
    E("        jz wstop")
    if p:
        E("        cmpi r1, 1")
        E("        jz wpar")
    E("        xor r6, r0")
    E("wsn:    cmpi r0, 0")
    E("        jz w0")
    E("        jmp w1")
    if p:
        pexp = 0 if par == "even" else 1
        if MUTANT == "fw_parity_sense":
            pexp ^= 1
        E("wpar:   xor r6, r0              ; data bits and the parity bit")
        E(f"        cmpi r6, {pexp}               ; {par} parity")
        E("        jz wsn")
        if "parity" in C:
            E("        st r0, WTMP")
            E(f"        ldi r7, {code['parity']}")
            E("        ldi r1, 9")
            E("        call wrep")
            E("        ldi r1, 1")
            E("        ld r0, WTMP")
        E("        jmp wsn")
    E("wstop:  cmpi r0, 0")
    E("        jnz wsw")
    E(f"        ldi r7, {code.get('framing', 0)}               ; the first stop bit low: a framing error")
    E(f"        ldi r1, {n1}")
    if "framing" in C:
        E("        call wrep")
    E("        jmp widle")
    E("wsw:    ld r0, WWH              ; high to the end of the stop bits")
    E("        ld r7, WWL")
    E("        tsetr r0, r7")
    E("        waitp.to WPIN, 0")
    E("        jz wok")
    E("        tsetr r4, r5            ; fell early: a short stop, and the start of a new frame")
    if "stop" in C:
        E(f"        ldi r7, {code['stop']}")
        E(f"        ldi r1, {n1 + stops - 1}")
        E("        call wrep")
    E("        jmp wst2b")
    E("wok:    ld r0, WFR              ; the line was high at the end of the window: the first")
    E("        addi r0, 1              ; fall since then is the next start edge")
    E("        jc wfall")
    E("        st r0, WFR")
    E("        jmp wfall")
    E("wst2b:  waitp.to WPIN, 1        ; (the half bit runs since the fall)")
    E("        jz wsb")
    E("        ldi r1, 0")
    if "start_glitch" in C:
        E(f"        ldi r7, {code['start_glitch']}")
        E("        call wrep")
    E("        jmp widle")
    E("")
    E("; A violation: code r7, bit r1: the log, its counter, the FIFO.")
    E("wrep:   ld r0, WLI")
    E("        st r7, [r0]")
    E("        addi r0, 1")
    E("        st r1, [r0]")
    E("        addi r0, 1")
    E("        cmpi r0, WLOG+16")
    E("        jnz wrl")
    E("        ldi r0, WLOG")
    E("wrl:    st r0, WLI")
    E("        mov r0, r7")
    E("        addi r0, WFR")
    E("        mov r7, r0")
    E("        ld r0, [r7]")
    E("        addi r0, 1")
    E("        jc wrp1")
    E("        st r0, [r7]")
    E("wrp1:   addi r7, 0xF0           ; back to the code (WFR = 0x10)")
    E("        txb.nb r7")
    E("        jz wrp2")
    E("        txb r1")
    E("        ret")
    E("wrp2:   ld r0, WDR")
    E("        addi r0, 1")
    E("        jc wrp3")
    E("        st r0, WDR")
    E("wrp3:   ret")
    text = "\n".join(L) + "\n"
    counters = {}
    for r, _ in rules:
        counters[r["code"]] = 0x10 + r["code"]
    meta = {"counters": counters, "frames": 0x10, "log": 0xE0, "next": 0x1D,
            "extra": {"dropped": 0x17}, "bit_ticks": bit,
            "zero": list(range(0x00, 0x02)) + list(range(0x10, 0x18)), "fifo": True}
    return text, meta


# ---------------------------------------------------------------------------------- SPI
SPI_SHAPES = {
    S("min", ["CS_FALL"], "SCK_EDGE", after=["SCK_EDGE"]): "lead",
    S("min", ["SCK_EDGE"], "CS_RISE", after=["CS_FALL"]): "trail",
    S("min", ["CS_RISE"], "CS_FALL"): "idle",
    S("min", ["SCK_EDGE"], "SCK_EDGE", "frame", after=["CS_FALL"]): "half",
    S("min", ["DATA"], "LATCH", "frame", after=["SCK_EDGE", "CS_FALL"]): "su",
    S("order", events=["DATA"], forbid="latch_phase"): "hold",
    S("order", events=["CS_FALL", "CS_RISE"], forbid="sck_active"): "cpol",
    S("order", events=["CS_RISE"], forbid="partial"): "partial",
}
SPI_THR = {"lead": 0x00, "trail": 0x01, "idle": 0x02, "half": 0x03, "su": 0x04}


def spi_witness(t, rules):
    f = t["frame"]
    cs, sck, mosi, miso, cpol, cpha = f["cs"], f["sck"], f["mosi"], f["miso"], f["cpol"], f["cpha"]
    C = {name: r for r, name in rules}
    code = {name: r["code"] for r, name in rules}
    if name_clash(code):
        raise FwError("two SPI checks share a code")
    for c in code.values():
        if not 1 <= c <= 8:
            raise FwError("SPI codes 1..8")
    thr = {}
    for name, r in C.items():
        if name in SPI_THR:
            v = ticks_min(r["ns"])
            if MUTANT == "fw_tick50":
                v = ticks_min(r["ns"] * TICK_NS / 50)
            if not 1 <= v <= 255:
                raise FwError(f"{r['id']}: {v} ticks does not fit the witness's 8-bit times")
            thr[name] = v
    lt = "jnc" if MUTANT != "fw_min_flip" else "jc"
    lead_latch = cpha == 0
    if MUTANT == "fw_cpha":
        lead_latch = not lead_latch
    L = []
    E = L.append

    def edge_check(x):
        """tL (first edge) or the half period (later edges) on r2 = r5."""
        E("        mov r2, r5")
        E("        cmpi r1, 0")
        E(f"        jnz we{x}1")
        if "lead" in C:
            E("        ld r4, WTLD             ; tL: SS fall to the first edge")
            E("        cmp r2, r4")
            E(f"        {lt} we{x}2")
            E(f"        ldi r4, {code['lead']}")
            E("        call wrep")
        E(f"        jmp we{x}2")
        E(f"we{x}1:")
        if "half" in C:
            E("        ld r4, WTHF             ; half period")
            E("        cmp r2, r4")
            E(f"        {lt} we{x}2")
            E(f"        ldi r4, {code['half']}")
            E("        call wrep")
        E(f"we{x}2:")

    def hold_check(skip):
        if "hold" in C:
            E("        ld r2, WLP")
            E("        cmpi r2, 0")
            E(f"        jz {skip}")
            E("        mov r2, r1")
            E(f"        ldi r4, {code['hold']}")
            E("        call wrep")

    def cpol_check(skip):
        if "cpol" in C:
            E("        ldi r2, SCKM")
            E("        and r2, r7")
            E("        cmpi r2, CPOLM")
            E(f"        jz {skip}")
            E(f"        ldi r2, {1 - cpol}")
            E(f"        ldi r4, {code['cpol']}")
            E("        call wrep")

    E(f"; {t['table']}: tools/specgen.py 가 사양표 spec/{t['table']}.json 에서 생성한 SPI 감시 hart 펌웨어(손으로 고치지 말 것)")
    E(f"; {t['title']}. Source: {t['source']}.")
    E("; Generated file; docs/spec_tables.md. Hart 1 reads SS, SCK, MOSI and MISO and never drives")
    E(f"; them; hart 0 halts. CPOL {cpol}, CPHA {cpha}: the {'leading' if cpha == 0 else 'trailing'} SCK edge latches.")
    E("; Checks (code: rule, threshold in ticks at its data memory address; 0 = the table's value):")
    for r, name in rules:
        a = SPI_THR.get(name)
        E(f";   {r['code']} {r['id']:<12s} " + (f"{thr[name]:3d} ticks at 0x{a:02X} ({r['ns']} ns)" if a is not None else "-")
          + f"  [{r['src']}]")
    E("; Values: ticks; SCK edges of the transfer so far (data_hold, partial_byte); the SCK level")
    E("; (cpol_idle). Counters: 0x10 + code - 1 (stop at 255), 0x18 transfers, 0x19 FIFO pairs")
    E("; dropped. Log: code, value pairs in a ring of 8 at 0xE0..0xEF, 0x1D the next entry; with")
    E("; 0x1E nonzero each pair also goes to the host FIFO. SS, SCK and the data lines are read")
    E("; together every 4 ticks. In one sample: a SCK change with a SS change is not seen; a")
    E("; data change with a SS fall belongs to the transfer (0 ticks after the fall), with a SS")
    E("; rise to the idle line; a data change comes before a latching edge and after a")
    E("; shifting edge.")
    E(f".equ CSM, {1 << cs}")
    E(f".equ SCKM, {1 << sck}")
    E(f".equ DM, {(1 << mosi) | (1 << miso)}")
    E(f".equ WM, {(1 << cs) | (1 << sck) | (1 << mosi) | (1 << miso)}")
    E(f".equ CPOLM, {(1 << sck) if cpol else 0}")
    for k, v in (("WTLD", 0x00), ("WTTR", 0x01), ("WTID", 0x02), ("WTHF", 0x03), ("WTSU", 0x04),
                 ("WCH", 0x08), ("WDP", 0x09), ("WDF", 0x0A), ("WLP", 0x0B), ("WC", 0x10),
                 ("WC0", 0x0F), ("WCN", -15), ("WFRM", 0x18), ("WDR", 0x19), ("WLI", 0x1D),
                 ("WFIFO", 0x1E), ("WLOG", 0xE0)):
        E(f".equ {k}, {v}")
    E("")
    E("        halt                    ; hart 0: nothing")
    E("; r0 timer, r1 SCK edges in this transfer, r2 value / temp, r3 mask, r4 temp / code,")
    E("; r5 ticks since the last SCK edge or SS change, r6 last sample, r7 this sample")
    first = True
    for name, a in SPI_THR.items():
        if name not in thr:
            continue
        lab = "hart1:  " if first else "        "
        first = False
        E(f"{lab}ld r0, 0x{a:02X}")
        E("        cmpi r0, 0")
        E(f"        jnz wi_{name}")
        E(f"        ldi r0, {thr[name]}")
        E(f"        st r0, 0x{a:02X}")
        E(f"wi_{name}:")
    E(("hart1:  " if first else "        ") + "ldi r0, 0")
    E("        ldi r2, WDR+1")
    E("wi4:    addi r2, 0xFF")
    E("        st r0, [r2]")
    E("        cmpi r2, WC")
    E("        jnz wi4")
    E("        st r0, WDF")
    E("        st r0, WLP")
    E("        ldi r0, WLOG")
    E("        st r0, WLI")
    E("        ldi r3, WM")
    E("        rdp r6")
    E("        and r6, r3")
    E("        ldi r1, 0")
    E("        ldi r5, 255")
    E("        tset 255")
    E("wl:     rdp r7")
    E("        and r7, r3")
    E("        cmp r7, r6")
    E("        jz wl")
    E("wdet:   tgetl r0                ; 255 - ticks since the last change")
    E("        tset 255")
    E("        ldi r2, 255")
    E("        sub r2, r0")
    E("        add r5, r2              ; ticks since the last SCK edge or SS change")
    E("        jnc wc0")
    E("        ldi r5, 255")
    E("wc0:    mov r2, r6")
    E("        xor r2, r7              ; the lines that changed")
    E("        st r2, WCH")
    E("        ldi r4, CSM")
    E("        test r2, r4")
    E("        jnz wcs")
    E("        test r7, r4")
    E("        jnz wnx                 ; SS high: no transfer")
    E("        ldi r4, SCKM")
    E("        test r2, r4")
    E("        jz wdat                 ; a data change only")
    E("        ldi r4, SCKM")
    E("        and r4, r7")
    E("        cmpi r4, CPOLM")
    E(f"        {'jnz' if lead_latch else 'jz'} wlat              ; this edge latches")
    E("; a shifting edge, then a data change of the same sample")
    E("wsh:")
    edge_check("s")
    E("        ldi r2, 0")
    E("        st r2, WLP")
    E("        st r2, WDF")
    E("        addi r1, 1")
    E("        ldi r5, 0")
    E("        ld r2, WCH")
    E("        ldi r4, DM")
    E("        test r2, r4")
    E("        jz wnx")
    E("        ldi r2, 1               ; data changed with the shifting edge")
    E("        st r2, WDF")
    E("        st r5, WDP")
    E("        jmp wnx")
    E("; a latching edge, after a data change of the same sample")
    E("wlat:   ld r2, WCH")
    E("        ldi r4, DM")
    E("        test r2, r4")
    E("        jz wla2")
    E("        ldi r2, 1")
    E("        st r2, WDF")
    E("        st r5, WDP              ; at the edge: setup 0")
    hold_check("wla2")
    E("wla2:")
    edge_check("l")
    if "su" in C:
        E("        ld r2, WDF")
        E("        cmpi r2, 0")
        E("        jz wla3")
        E("        mov r2, r5")
        E("        ld r4, WDP")
        E("        sub r2, r4              ; setup: the data change to this edge")
        E("        ld r4, WTSU")
        E("        cmp r2, r4")
        E(f"        {lt} wla3")
        E(f"        ldi r4, {code['su']}")
        E("        call wrep")
    E("wla3:   ldi r2, 1")
    E("        st r2, WLP")
    E("        ldi r2, 0")
    E("        st r2, WDF")
    E("        addi r1, 1")
    E("        ldi r5, 0")
    E("        jmp wnx")
    E("; a data change only (SS low)")
    E("wdat:   ldi r2, 1")
    E("        st r2, WDF")
    E("        st r5, WDP              ; ticks after the last SCK edge or the SS fall")
    hold_check("wnx")
    E("        jmp wnx")
    E("; SS changed")
    E("wcs:    test r7, r4")
    E("        jnz wcsr")
    if "idle" in C:
        E("        mov r2, r5              ; tI: SS high time")
        E("        ld r4, WTID")
        E("        cmp r2, r4")
        E(f"        {lt} wcf1")
        E(f"        ldi r4, {code['idle']}")
        E("        call wrep")
    E("wcf1:")
    cpol_check("wcf2")
    E("wcf2:   ldi r1, 0")
    E("        ldi r5, 0")
    E("        ldi r2, 0")
    E("        st r2, WDF")
    E("        st r2, WLP")
    if MUTANT != "fw_cs_data":
        # MOSI/MISO set with the SS fall (CPHA 0, S12SPIV4 12.4.3.2) is a data change of
        # the transfer, 0 ticks after the fall: the first latching edge's setup
        E("        ld r2, WCH")
        E("        ldi r4, DM")
        E("        test r2, r4")
        E("        jz wnx")
        E("        ldi r2, 1               ; data changed with the SS fall")
        E("        st r2, WDF")
        E("        st r5, WDP")
    E("        jmp wnx")
    E("wcsr:")
    if "trail" in C:
        E("        cmpi r1, 0")
        E("        jz wcr1")
        E("        mov r2, r5              ; tT: the last SCK edge to the SS rise")
        E("        ld r4, WTTR")
        E("        cmp r2, r4")
        E(f"        {lt} wcr1")
        E(f"        ldi r4, {code['trail']}")
        E("        call wrep")
    E("wcr1:")
    if "partial" in C:
        E("        mov r2, r1")
        E("        ldi r4, 15")
        E("        and r2, r4")
        E("        jz wcr2")
        E("        mov r2, r1")
        E(f"        ldi r4, {code['partial']}")
        E("        call wrep")
    E("wcr2:")
    cpol_check("wcr3")
    E("wcr3:   ld r2, WFRM")
    E("        addi r2, 1")
    E("        jc wcr4")
    E("        st r2, WFRM")
    E("wcr4:   ldi r5, 0")
    E("        ldi r2, 0")
    E("        st r2, WLP")
    E("wnx:    mov r6, r7")
    E("        jmp wl")
    E("")
    E("; A violation: code r4, value r2: the log, its counter, the FIFO if asked.")
    E("wrep:   ld r0, WLI")
    E("        st r4, [r0]")
    E("        addi r0, 1")
    E("        st r2, [r0]")
    E("        addi r0, 1")
    E("        cmpi r0, WLOG+16")
    E("        jnz wrl")
    E("        ldi r0, WLOG")
    E("wrl:    st r0, WLI")
    E("        addi r4, WC0            ; counter address WC + code - 1")
    E("        ld r0, [r4]")
    E("        addi r0, 1")
    E("        jc wrp1")
    E("        st r0, [r4]")
    E("wrp1:   addi r4, WCN            ; back to the code")
    E("        ld r0, WFIFO")
    E("        cmpi r0, 0")
    E("        jz wrp3")
    E("        txb.nb r4")
    E("        jz wrp2")
    E("        txb r2")
    E("        ret")
    E("wrp2:   ld r0, WDR")
    E("        addi r0, 1")
    E("        jc wrp3")
    E("        st r0, WDR")
    E("wrp3:   ret")
    text = "\n".join(L) + "\n"
    meta = {"counters": {r["code"]: 0x10 + r["code"] - 1 for r, _ in rules}, "log": 0xE0,
            "next": 0x1D, "fifo_flag": 0x1E, "frames": 0x18, "extra": {"dropped": 0x19},
            "thresholds": {C[n]["id"]: [SPI_THR[n], thr[n]] for n in thr},
            "zero": sorted(set([SPI_THR[n] for n in thr] + list(range(0x10, 0x1A)))),
            "entries": {"CS": "wcs", "SHIFT": "wsh", "LATCH": "wlat", "DATA": "wdat"},
            "loop": "wl", "det": "wdet"}
    return text, meta


# ------------------------------------------------------------------------------ 1-Wire
ONEWIRE_SHAPES = {
    S("min", ["SLOT_FALL"], "RST_RISE"): "rstl",
    S("min", ["RST_RISE"], "PD_FALL"): "pdh_min",
    S("max", ["RST_RISE"], "PD_FALL"): "pdh_max",
    S("min", ["PD_FALL"], "PD_RISE"): "pdl_min",
    S("max", ["PD_FALL"], "PD_RISE"): "pdl_max",
    S("min", ["RST_RISE"], "SLOT_FALL"): "rsth",
    S("min", ["SLOT_FALL"], "SLOT_FALL", after=["RST_RISE"]): "slot",
    S("min", ["SLOT_FALL"], "SLOT_RISE"): "low",
    S("min", ["RISE"], "SLOT_FALL", after=["RST_RISE"]): "rec",
}
# checks whose violations are timed in the short window after an edge (all of their
# violating values are below the window); the others are timed in the long phase
OW_SHORT = ("low", "rec")
OW_SHORT_MIN = 6        # ticks: an edge sooner than this after the last one is read as 4
OW_SP_MAX = 240         # the short count is one byte, and the long phase's offset too
# edge that opens each check, for the handling time it needs
OW_FROM = {"rstl": "FALL", "pdh_min": "RISE", "pdh_max": "RISE", "pdl_min": "FALL",
           "pdl_max": "FALL", "rsth": "RISE", "slot": "FALL", "low": "FALL", "rec": "RISE"}
OW_STATES = {"H_INIT": 0, "H_RST": 1, "H_PD": 2, "H_SLOT": 3, "L_PD": 4, "L_SLOT": 5}


def ow_ticks(r):
    """Threshold of a rule in ticks: a minimum rounded up, a maximum down."""
    tick = 50 if MUTANT == "fw_tick50" else TICK_NS
    return math.ceil(r["ns"] / tick) if r["kind"] == "min" else math.floor(r["ns"] / tick)


def ow_unit(r, thr):
    """Shift of the logged value: the largest value worth logging (below a minimum, or
    twice a maximum) fits in a byte of 2^shift ticks."""
    bound = thr - 1 if r["kind"] == "min" else 2 * thr
    s = 0
    while (bound >> s) > 255:
        s += 1
    return s


def onewire_witness(t, rules):
    """rules: [(rule, check name)] of the table that the template implements."""
    f = t["frame"]
    pin = f["pin"]
    C = {name: r for r, name in rules}
    code = {name: r["code"] for r, name in rules}
    if name_clash(code):
        raise FwError("two 1-Wire checks share a code")
    for c in code.values():
        if not 1 <= c <= 9:
            raise FwError("1-Wire codes 1..9")
    thr = {name: ow_ticks(r) for name, r in C.items()}
    for name, v in thr.items():
        if not 1 <= v <= (0xFFFF if C[name]["kind"] == "min" else 0xFFFE):
            raise FwError(f"{C[name]['id']}: {v} ticks does not fit the witness's 16-bit times")
    unit = {name: ow_unit(C[name], v) for name, v in thr.items()}
    smax = math.floor(f["slot_low_max_ns"] / TICK_NS)      # a longer master low is a reset
    win = math.ceil(f["presence_window_ns"] / TICK_NS)      # presence pulse: a fall sooner
    if not 1 <= smax < win <= 0xFFFF:
        raise FwError("slot_low_max_ns and presence_window_ns must fit 16-bit times")
    sp = 8 + max([thr[n] for n in OW_SHORT if n in thr] + [8])
    if sp > OW_SP_MAX:
        raise FwError(f"short window of {sp} ticks: at most {OW_SP_MAX}")
    ofl = sp + 6                       # the long phase starts this many ticks after the edge
    ofs = 4                            # ... after an edge timed in the short window
    lt = "jnc" if MUTANT != "fw_min_flip" else "jc"
    L = []
    E = L.append
    uniq = [0]

    def lab(p):
        uniq[0] += 1
        return f"{p}{uniq[0]}"

    def below(k, skip, flip=False):
        """Fall through when r2:r3 < k, else jump to skip (k 1..65536); with flip the other
        way round (a minimum check of the planted bug fw_min_flip)."""
        hi, lo = k >> 8, k & 0xFF
        go = lab("wv")
        if flip:
            E(f"        cmpi r2, {hi}")
            E(f"        jc {skip}")
            E(f"        jnz {go}")
            E(f"        cmpi r3, {lo}")
            E(f"        jc {skip}")
        else:
            E(f"        cmpi r2, {hi}")
            E(f"        jc {go}")
            E(f"        jnz {skip}")
            E(f"        cmpi r3, {lo}")
            E(f"        {lt} {skip}")
        E(f"{go}:")

    def chk(name, reload=None):
        """The check of one rule on r2:r3; a violation logs r2:r3 >> shift with its code.
        reload: (hi, lo) addresses r2:r3 are loaded from again after a report."""
        if name not in C:
            return
        r = C[name]
        skip = lab("wk")
        E(f"; {r['id']}: {r['kind']} {thr[name]} ticks ({r['ns']} ns), logged in units of {1 << unit[name]} ticks")
        if r["kind"] == "min":
            below(thr[name], skip, MUTANT == "fw_min_flip")
        else:                                          # a maximum: from thr + 1 on
            rep = lab("wr")
            k = thr[name] + 1
            E(f"        cmpi r2, {k >> 8}")
            E(f"        jc {skip}")
            E(f"        jnz {rep}")
            E(f"        cmpi r3, {k & 0xFF}")
            E(f"        jc {skip}")
            E(f"{rep}:")
        for _ in range(unit[name]):
            E("        shr r2")
            E("        rrc r3")
        if not (MUTANT == "fw_ow_no_low_report" and name == "low"):
            E(f"        ldi r4, {code[name]}")
            E("        call wrep")
        if reload:
            E(f"        ld r2, {reload[0]}")
            E(f"        ld r3, {reload[1]}")
        E(f"{skip}:")

    def count(addr):
        k = lab("wn")
        E(f"        ld r0, {addr}")
        E("        addi r0, 1")
        E(f"        jc {k}")
        E(f"        st r0, {addr}")
        E(f"{k}:")

    def age(x):
        """Time since the reset pulse's rise += r2:r3, while it is below tRSTH."""
        if "rsth" not in C:
            return
        k1, k0, k2 = f"{x}y1", f"{x}y0", f"{x}y2"
        E("        ld r0, VYG")
        E("        cmpi r0, 0")
        E(f"        jz {k1}")
        E("        ld r4, VRH")
        E("        ld r5, VRL")
        E("        add r5, r3")
        E("        adc r4, r2")
        E(f"        jnc {k0}")
        E("        ldi r4, 0xFF")
        E("        ldi r5, 0xFF")
        E(f"{k0}:   st r4, VRH")
        E("        st r5, VRL")
        k = thr["rsth"]
        E(f"        cmpi r4, {k >> 8}             ; still below tRSTH?")
        E(f"        jc {k1}")
        E(f"        jnz {k2}")
        E(f"        cmpi r5, {k & 0xFF}")
        E(f"        jc {k1}")
        E(f"{k2}:   ldi r0, 0               ; no longer: tRSTH holds from here")
        E("        st r0, VYG")
        E(f"{k1}:")

    def fall_proc(x):
        E("; A fall; r2:r3 = the high before it in ticks, r6 the state. Then lw, or hs2 when")
        E("; r1 is 1 (the low after this fall was short).")
        E(f"f{x}:")
        E("        st r2, VHH")
        E("        st r3, VHL")
        age(f"f{x}")
        E("        cmpi r6, H_RST")
        E(f"        jnz f{x}s")
        E(f"        cmpi r2, {win >> 8}           ; after a reset pulse: within the presence window?")
        E(f"        jc f{x}p")
        E(f"        jnz f{x}n")
        E(f"        cmpi r3, {win & 0xFF}")
        E(f"        jnc f{x}n")
        E(f"f{x}p:                           ; PD_FALL")
        chk("pdh_min", ("VHH", "VHL"))
        chk("pdh_max", None)
        count("WPD")
        E("        ldi r6, L_PD")
        E(f"        jmp f{x}x")
        E(f"f{x}s:  cmpi r6, H_INIT")
        E(f"        jz f{x}e                 ; no rise seen yet")
        chk("rec", ("VHH", "VHL"))
        E("        cmpi r6, H_SLOT")
        E(f"        jnz f{x}n")
        if "slot" in C:
            E("        ld r4, VLL              ; the last slot's low and this high")
            E("        add r3, r4")
            E("        ld r4, VLH")
            E("        adc r2, r4")
            E(f"        jnc f{x}t")
            E("        ldi r2, 0xFF")
            E("        ldi r3, 0xFF")
            E(f"f{x}t:")
            chk("slot", None)
        E(f"f{x}n:                           ; SLOT_FALL")
        if "rsth" in C:
            E("        ld r0, VYG")
            E("        cmpi r0, 0")
            E(f"        jz f{x}e")
            E("        ld r2, VRH")
            E("        ld r3, VRL")
            chk("rsth", None)
        E(f"f{x}e:  ldi r6, L_SLOT")
        E(f"f{x}x:  cmpi r1, 0")
        E("        jz lw")
        E("        jmp hs2")

    def rise_proc(x):
        E("; A rise; r2:r3 = the low before it in ticks, r6 the state. Then hw, or ls2 when")
        E("; r1 is 1 (the high after this rise was short).")
        E(f"r{x}:")
        age(f"r{x}")
        E("        cmpi r6, L_PD")
        E(f"        jnz r{x}s")
        E("        st r2, VHH              ; PD_RISE")
        E("        st r3, VHL")
        chk("pdl_min", ("VHH", "VHL"))
        chk("pdl_max", None)
        E("        ldi r6, H_PD")
        E(f"        jmp r{x}x")
        k = smax + 1
        E(f"r{x}s:  cmpi r2, {k >> 8}           ; a master low: longer than a slot's?")
        E(f"        jc r{x}l")
        E(f"        jnz r{x}t")
        E(f"        cmpi r3, {k & 0xFF}")
        E(f"        jc r{x}l")
        E(f"r{x}t:                           ; RST_RISE")
        chk("rstl", None)
        count("WRS")
        if "rsth" in C:
            E("        ldi r0, 0")
            E("        st r0, VRH")
            E("        st r0, VRL")
            E("        ldi r0, 1")
            E("        st r0, VYG")
        E("        ldi r6, H_RST")
        E(f"        jmp r{x}x")
        E(f"r{x}l:                           ; SLOT_RISE")
        if "slot" in C:
            E("        st r2, VLH")
            E("        st r3, VLL")
        chk("low", None)
        count("WSL")
        E("        ldi r6, H_SLOT")
        E(f"r{x}x:  cmpi r1, 0")
        E("        jz hw")
        E("        jmp ls2")

    E(f"; {t['table']}: tools/specgen.py 가 사양표 spec/{t['table']}.json 에서 생성한 1-Wire 감시 hart 펌웨어(손으로 고치지 말 것)")
    E(f"; {t['title']}. Source: {t['source']}.")
    E("; Generated file; docs/spec_tables.md. Hart 1 reads DQ and never drives it; hart 0 halts.")
    E("; Checks (code: rule, threshold in ticks of 40 ns, unit of the logged value in ticks):")
    for r, name in rules:
        E(f";   {r['code']} {r['id']:<12s} {r['kind']:<3s} {thr[name]:5d} ticks ({r['ns']} ns), "
          f"value in {1 << unit[name]:2d}  [{r['src']}]")
    E(f"; A master low longer than {smax} ticks is a reset pulse; the first low that starts less")
    E(f"; than {win} ticks after a reset pulse's rise is its presence pulse (the table's frame).")
    E("; Counters: 0x10 + code - 1 (stop at 255); 0x19 reset pulses, 0x1A presence pulses, 0x1B")
    E("; time slots, 0x1C FIFO pairs dropped. Log: code, value pairs in a ring of 8 at")
    E("; 0xE0..0xEF, 0x1D the next entry; with 0x1E nonzero each pair also goes to the host FIFO.")
    E("; Timing: every edge is caught by a waitp.frz, which stops the timer in the tick it sees")
    E("; the edge, so the time is read whole and exact to the tick. Then a short window of SP")
    E("; ticks (waitp.to.frz) times an interval below 1 us, the checks of tLOW1 and tREC; when")
    E("; it ends the timer restarts for the long phase, loaded with 65535 less the ticks since")
    E("; the edge, so 65535 less the count read at the next edge is the interval (65535 when")
    E("; the timer ran out), and the edge just caught is handled while the interval runs.")
    E(f".equ WPIN, {pin}")
    E(f".equ SP, {sp}")
    E(f".equ OFL, {ofl}")
    E(f".equ OFS, {ofs}")
    for k, v in (("WC", 0x10), ("WC0", 0x0F), ("WCN", -15), ("WRS", 0x19), ("WPD", 0x1A),
                 ("WSL", 0x1B), ("WDR", 0x1C), ("WLI", 0x1D), ("WFIFO", 0x1E), ("WLOG", 0xE0),
                 ("VRH", 0x00), ("VRL", 0x01), ("VLH", 0x02), ("VLL", 0x03), ("VYG", 0x04),
                 ("VSC", 0x05), ("VHH", 0x06), ("VHL", 0x07)):
        E(f".equ {k}, {v}")
    for k, v in OW_STATES.items():
        E(f".equ {k}, {v}")
    E("")
    E("        halt                    ; hart 0: nothing")
    E("; r0 temp, r1 continuation (1: a short interval follows), r2:r3 the interval (ticks) or the logged value, r4 code / temp,")
    E("; r5 temp, r6 state (H_* while the line is high, L_* while low), r7 0xFF")
    E("hart1:  ldi r0, 0")
    E("        ldi r2, WDR+1")
    E("wi1:    addi r2, 0xFF           ; counters 0x10..0x1C")
    E("        st r0, [r2]")
    E("        cmpi r2, WC")
    E("        jnz wi1")
    E("        ldi r2, VHL+1")
    E("wi2:    addi r2, 0xFF           ; variables 0x00..0x07")
    E("        st r0, [r2]")
    E("        cmpi r2, 0")
    E("        jnz wi2")
    E("        ldi r0, WLOG")
    E("        st r0, WLI")
    E("        ldi r7, 0xFF")
    E("        ldi r6, H_INIT")
    E("        waitp WPIN, 1           ; the line high")
    E("        tsetr r7, r7")
    E("; The line is high: the high runs until the fall.")
    E("hw:     waitp.frz WPIN, 0")
    E("hwg:    tgeth r2                ; the high: 65535 less it")
    E("        tgetl r3")
    E("        tset SP                 ; the short window of the low")
    E("        waitp.to.frz WPIN, 1    ; @wait " + str(sp))
    E("hwj:    jz hwl")
    E("        tgetl r4                ; a short low: SP + 3 less it")
    E(f"        ldi r5, {0xFF - ofs}            ; 255 - OFS")
    E("        tsetr r7, r5            ; the high from its rise")
    E("        st r4, VSC")
    E("        xor r2, r7")
    E("        xor r3, r7")
    E("        ldi r1, 1")
    E("        jmp fp                  ; the fall, then the short low")
    E("hs2:    ld r4, VSC")
    E("        ldi r3, SP+3")
    E("        sub r3, r4")
    E("        ldi r2, 0")
    E("        ldi r1, 0")
    E("        jmp rp                  ; then the next fall")
    E(f"hwl:    ldi r5, {0xFF - ofl}            ; 255 - OFL: the low goes on")
    E("        tsetr r7, r5            ; the low from its fall")
    E("        xor r2, r7")
    E("        xor r3, r7")
    E("        ldi r1, 0")
    E("        jmp fp")
    E("; The line is low: the low runs until the rise.")
    E("lw:     waitp.frz WPIN, 1")
    E("lwg:    tgeth r2                ; the low: 65535 less it")
    E("        tgetl r3")
    E("        tset SP                 ; the short window of the high")
    E("        waitp.to.frz WPIN, 0    ; @wait " + str(sp))
    E("lwj:    jz lwl")
    E("        tgetl r4                ; a short high: SP + 3 less it")
    E(f"        ldi r5, {0xFF - ofs}            ; 255 - OFS")
    E("        tsetr r7, r5            ; the low from its fall")
    E("        st r4, VSC")
    E("        xor r2, r7")
    E("        xor r3, r7")
    E("        ldi r1, 1")
    E("        jmp rp                  ; the rise, then the short high")
    E("ls2:    ld r4, VSC")
    E("        ldi r3, SP+3")
    E("        sub r3, r4")
    E("        ldi r2, 0")
    E("        ldi r1, 0")
    E("        jmp fp                  ; then the next rise")
    E(f"lwl:    ldi r5, {0xFF - ofl}            ; 255 - OFL: the high goes on")
    E("        tsetr r7, r5            ; the high from its rise")
    E("        xor r2, r7")
    E("        xor r3, r7")
    E("        ldi r1, 0")
    E("        jmp rp")
    fall_proc("p")
    rise_proc("p")
    E("")
    E("; A violation: code r4, value r2:r3 (more than 255 logs 255): the log, its counter,")
    E("; the FIFO if asked.")
    E("wrep:   cmpi r2, 0")
    E("        jz wrv")
    E("        ldi r3, 255")
    E("wrv:    ld r0, WLI")
    E("        st r4, [r0]")
    E("        addi r0, 1")
    E("        st r3, [r0]")
    E("        addi r0, 1")
    E("        cmpi r0, WLOG+16")
    E("        jnz wrl")
    E("        ldi r0, WLOG")
    E("wrl:    st r0, WLI")
    E("        addi r4, WC0            ; counter address WC + code - 1")
    E("        ld r0, [r4]")
    E("        addi r0, 1")
    E("        jc wrp1")
    E("        st r0, [r4]")
    E("wrp1:   addi r4, WCN            ; back to the code")
    E("        ld r0, WFIFO")
    E("        cmpi r0, 0")
    E("        jz wrp3")
    E("        txb.nb r4")
    E("        jz wrp2")
    E("        txb r3")
    E("        ret")
    E("wrp2:   ld r0, WDR")
    E("        addi r0, 1")
    E("        jc wrp3")
    E("        st r0, WDR")
    E("wrp3:   ret")
    text = "\n".join(L) + "\n"
    meta = {"counters": {r["code"]: 0x10 + r["code"] - 1 for r, _ in rules}, "log": 0xE0,
            "next": 0x1D, "fifo_flag": 0x1E,
            "extra": {"resets": 0x19, "presence": 0x1A, "slots": 0x1B, "dropped": 0x1C},
            "thresholds": {C[n]["id"]: thr[n] for n in thr},
            "units": {C[n]["code"]: 1 << unit[n] for n in thr},
            "zero": list(range(0x00, 0x08)) + list(range(0x10, 0x1D)),
            "window": sp, "short": [OW_SHORT_MIN, sp]}
    return text, meta


def ow_gaps(text, calls=(0, 1, 2), calls2=(0, 1, 2, 3)):
    """Ticks from an edge to the next one that the 1-Wire witness times exactly.
    gaps[kind][k]: after an edge of this kind caught in the long phase, when the interval
    after it is longer than the short window (the window, then the handling of the edge
    with k reports). gaps_short[kind][k]: after an edge of this kind caught in the short
    window (the handling of that edge and of the one before it, k reports in all). Each is
    the longest path to the next waitp.frz and 3 ticks: that waitp's own tick and the
    synchroniser."""
    g = {"FALL": [handling(text, "hwg", "lw", k, others=["hw", "hs2"]) + 3 for k in calls],
         "RISE": [handling(text, "lwg", "hw", k, others=["lw", "ls2"]) + 3 for k in calls]}
    gs = {"RISE": [handling(text, "hwj", "hw", k, others=["lw", "ls2", "hwl"]) + 3 for k in calls2],
          "FALL": [handling(text, "lwj", "lw", k, others=["hw", "hs2", "lwl"]) + 3 for k in calls2]}
    return {"gaps": g, "gaps_short": gs}


# ------------------------------------------------------------------- handling time
def program(text):
    """(mnemonic with flags, operands, comment) for each word, in order, as peasm reads it."""
    out = []
    for raw in text.splitlines():
        code, _, comment = raw.partition(";")
        line = code.strip()
        if not line or line.startswith(".equ"):
            continue
        m = re.match(r"(\w+):\s*(.*)", line)
        if m:
            line = m.group(2)
        if line:
            head, _, rest = line.partition(" ")
            out.append((head.lower(), [x.strip() for x in rest.split(",")] if rest.strip() else [], comment))
    return out


def handling(text, start, stop, calls=REPORT_MAX, defines=None, others=()):
    """Longest path in ticks from label `start` to label `stop`, with at most `calls`
    reports (subroutine calls) on the way; paths that reach a label of `others` first do
    not count. A waitp.to costs the window written as '@wait N' in its comment."""
    words, labels = assemble(text, defines)
    prog = program(text)
    assert len(prog) == len(words)
    target = labels[stop]
    dead = {labels[o] for o in others} - {target}
    memo = {}

    def dest(op):
        return labels[op] if op in labels else int(op, 0)

    def sub(a, seen=()):
        """Longest path from a to ret."""
        best = 0
        stack = [(a, 0, seen)]
        res = -1
        while stack:
            pc, cost, path = stack.pop()
            if pc in path:
                raise FwError(f"loop at word {pc} inside a subroutine")
            m, ops, com = prog[pc]
            base = m.split(".")[0]
            path = path + (pc,)
            if base == "ret":
                res = max(res, cost + 1)
                continue
            for n, c in step(pc, m, ops, com):
                stack.append((n, cost + c, path))
        return res

    def step(pc, m, ops, com):
        base = m.split(".")[0]
        if base == "jmp":
            return [(dest(ops[0]), 1)]
        if base in ("jz", "jnz", "jc", "jnc"):
            return [(dest(ops[0]), 1), (pc + 1, 1)]
        if base == "djnz":
            return [(dest(ops[1]), 1), (pc + 1, 1)]
        if base == "waitp":
            if "to" not in m:
                raise FwError(f"unbounded waitp at word {pc}")
            w = re.search(r"@wait\s+(\d+)", com)
            if not w:
                raise FwError(f"waitp.to without '@wait N' at word {pc}")
            return [(pc + 1, int(w.group(1)) + 1)]
        if base in ("halt",):
            return []
        return [(pc + 1, 1)]

    def longest(pc, left, path):
        if pc == target and path:
            return 0
        if pc in dead and path:
            return -10 ** 9
        key = (pc, left)
        if key in memo:
            return memo[key]
        if pc in path:
            raise FwError(f"loop at word {pc} before the poll loop")
        m, ops, com = prog[pc]
        base = m.split(".")[0]
        best = -10 ** 9
        if base == "call":
            # a path through a call is a path with one more report; paths with more
            # reports than `left` are not counted
            if left > 0:
                best = 1 + sub(dest(ops[0])) + longest(pc + 1, left - 1, path + (pc,))
        elif base == "ret":
            raise FwError(f"ret reached at word {pc}")
        else:
            for n, c in step(pc, m, ops, com):
                best = max(best, c + longest(n, left, path + (pc,)))
        memo[key] = best
        return best

    return longest(labels[start], calls, ())


def gaps(text, meta, calls=(0, 1, 2)):
    """Ticks from an edge to the next one that the witness measures exactly: the
    dispatch from the poll to the handler, the handler with k reports, the poll period and
    one tick of synchroniser, for each event handler and k."""
    ent = meta["entries"]
    out = {}
    for ev, lab in ent.items():
        if lab == meta.get("entries", {}).get("SCL_RISE_WIN"):
            pre = 0
        else:
            pre = handling(text, meta["det"], lab, 0, others=[meta["loop"]] + [x for x in ent.values() if x != lab]) + POLL
        out[ev] = [pre + handling(text, lab, meta["loop"], k) + POLL + 2 for k in calls]
    return out
