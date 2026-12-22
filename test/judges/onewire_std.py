# onewire_std: tools/specgen.py 가 사양표 spec/onewire_std.json 에서 생성한 cocotb 판정기(손으로 고치지 말 것)
# SPDX-License-Identifier: Apache-2.0
"""Generated from spec/onewire_std.json (sha256 e999e91bcb18181c) by tools/specgen.py; docs/spec_tables.md.
1-Wire standard speed, link layer: reset, presence and time slots on DQ. Source: Maxim DS18B20 data sheet, AC Electrical Characteristics and 1-Wire signaling (Initialization Procedure: Reset and Presence Pulses; Read/Write Time Slots); Maxim application note 126, 1-Wire Communication Through Software (standard speed timing A to J). Editions not recorded, as in docs/onewire.md and docs/ds18b20.md.
"""

TABLE = 'onewire_std'
TABLE_SHA256 = 'e999e91bcb18181cfe2b85e4b50b2cee1c069c72ec3898647046044f049af37c'
RULES = {
    'tRSTL': (1, 'min', 480000, 'DS18B20 AC table, tRSTL (reset time low, 480 us minimum); Initialization Procedure'),
    'tPDHIGH_min': (2, 'min', 15000, 'DS18B20 AC table, tPDHIGH (presence-detect high, 15 us minimum); Initialization Procedure'),
    'tPDHIGH_max': (3, 'max', 60000, 'DS18B20 AC table, tPDHIGH (presence-detect high, 60 us maximum); Initialization Procedure'),
    'tPDLOW_min': (4, 'min', 60000, 'DS18B20 AC table, tPDLOW (presence-detect low, 60 us minimum); Initialization Procedure'),
    'tPDLOW_max': (5, 'max', 240000, 'DS18B20 AC table, tPDLOW (presence-detect low, 240 us maximum); Initialization Procedure'),
    'tRSTH': (6, 'min', 480000, "DS18B20 AC table, tRSTH (reset time high, 480 us minimum: the master's receive time after a reset); Initialization Procedure"),
    'tSLOT': (7, 'min', 60000, "DS18B20 AC table, tSLOT (time slot, 60 us minimum); Read/Write Time Slots (every slot at least 60 us). Measured fall to fall: the table's choice (see source_note)"),
    'tLOW1': (8, 'min', 1000, 'DS18B20 AC table, tLOW1 and tLOWR (write-1 and read low time, 1 us minimum; a write 0, tLOW0, is longer); Read/Write Time Slots'),
    'tREC': (9, 'min', 1000, 'DS18B20 AC table, tREC (recovery time, 1 us minimum); Read/Write Time Slots (at least 1 us of recovery between slots)'),
}
PINS = (0,)   # dq
SLOT_LOW_MAX = 120000       # ns: a longer master low is a reset pulse
PRESENCE_WINDOW = 480000   # ns after a reset pulse's rise

def events(rec):
    """rec: [(t ns, (dq,)), ...] -> [(t, event, state before it)]. Every edge is FALL or
    RISE, followed at the same time by its kind. The first low that starts less than
    PRESENCE_WINDOW ns after the rise of a reset pulse is a presence pulse (PD_FALL,
    PD_RISE); every other low is the master's (SLOT_FALL), and its rise is RST_RISE when
    the low lasted more than SLOT_LOW_MAX ns (a reset pulse), else SLOT_RISE. A record that
    begins low has no kind for its first rise."""
    out = []
    lv = rec[0][1][0]
    rst = None            # time of the last reset pulse's rise
    window = False        # after that rise, no low yet
    low, fall = None, None

    for t, (v,) in rec[1:]:
        if v == lv:
            continue
        if v == 0:
            out.append((t, "FALL", {}))
            if window and t - rst < PRESENCE_WINDOW:
                out.append((t, "PD_FALL", {}))
                low = "pd"
            else:
                out.append((t, "SLOT_FALL", {}))
                low = "slot"
            window, fall = False, t
        else:
            out.append((t, "RISE", {}))
            if low == "pd":
                out.append((t, "PD_RISE", {}))
            elif low == "slot" and t - fall > SLOT_LOW_MAX:
                out.append((t, "RST_RISE", {}))
                rst, window = t, True
            elif low == "slot":
                out.append((t, "SLOT_RISE", {}))
            low = None
        lv = v
    return out


def counts(rec):
    """Reset pulses, presence pulses and time slots (master lows that are not resets)."""
    n = {"RST_RISE": 0, "PD_FALL": 0, "SLOT_RISE": 0}
    for _, name, _ in events(rec):
        if name in n:
            n[name] += 1
    return {"resets": n["RST_RISE"], "presence": n["PD_FALL"], "slots": n["SLOT_RISE"]}

def judge(rec):
    """Violations (code, rule, time ns, value) in time order; value in ns for the
    interval rules, else the count or position named by the rule."""
    ev = events(rec)
    last, tt, cnt, out = {}, [], {}, []
    for i, (t, name, st) in enumerate(ev):
        tt.append(t)
        # tRSTL: min 480000 ns from SLOT_FALL to RST_RISE  [DS18B20 AC table, tRSTL (reset time low, 480 us minimum); Initialization Procedure]
        if name == 'RST_RISE':
            f = max((last[e] for e in ('SLOT_FALL',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d < 480000:
                    out.append((1, 'tRSTL', t, d))
        # tPDHIGH_min: min 15000 ns from RST_RISE to PD_FALL  [DS18B20 AC table, tPDHIGH (presence-detect high, 15 us minimum); Initialization Procedure]
        if name == 'PD_FALL':
            f = max((last[e] for e in ('RST_RISE',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d < 15000:
                    out.append((2, 'tPDHIGH_min', t, d))
        # tPDHIGH_max: max 60000 ns from RST_RISE to PD_FALL  [DS18B20 AC table, tPDHIGH (presence-detect high, 60 us maximum); Initialization Procedure]
        if name == 'PD_FALL':
            f = max((last[e] for e in ('RST_RISE',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d > 60000:
                    out.append((3, 'tPDHIGH_max', t, d))
        # tPDLOW_min: min 60000 ns from PD_FALL to PD_RISE  [DS18B20 AC table, tPDLOW (presence-detect low, 60 us minimum); Initialization Procedure]
        if name == 'PD_RISE':
            f = max((last[e] for e in ('PD_FALL',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d < 60000:
                    out.append((4, 'tPDLOW_min', t, d))
        # tPDLOW_max: max 240000 ns from PD_FALL to PD_RISE  [DS18B20 AC table, tPDLOW (presence-detect low, 240 us maximum); Initialization Procedure]
        if name == 'PD_RISE':
            f = max((last[e] for e in ('PD_FALL',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d > 240000:
                    out.append((5, 'tPDLOW_max', t, d))
        # tRSTH: min 480000 ns from RST_RISE to SLOT_FALL  [DS18B20 AC table, tRSTH (reset time high, 480 us minimum: the master's receive time after a reset); Initialization Procedure]
        if name == 'SLOT_FALL':
            f = max((last[e] for e in ('RST_RISE',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d < 480000:
                    out.append((6, 'tRSTH', t, d))
        # tSLOT: min 60000 ns from SLOT_FALL to SLOT_FALL, after RST_RISE  [DS18B20 AC table, tSLOT (time slot, 60 us minimum); Read/Write Time Slots (every slot at least 60 us). Measured fall to fall: the table's choice (see source_note)]
        if name == 'SLOT_FALL':
            f = max((last[e] for e in ('SLOT_FALL',) if e in last), default=None)
            if f is not None and f > last.get('RST_RISE', -1):
                d = t - tt[f]
                if d < 60000:
                    out.append((7, 'tSLOT', t, d))
        # tLOW1: min 1000 ns from SLOT_FALL to SLOT_RISE  [DS18B20 AC table, tLOW1 and tLOWR (write-1 and read low time, 1 us minimum; a write 0, tLOW0, is longer); Read/Write Time Slots]
        if name == 'SLOT_RISE':
            f = max((last[e] for e in ('SLOT_FALL',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d < 1000:
                    out.append((8, 'tLOW1', t, d))
        # tREC: min 1000 ns from RISE to SLOT_FALL, after RST_RISE  [DS18B20 AC table, tREC (recovery time, 1 us minimum); Read/Write Time Slots (at least 1 us of recovery between slots)]
        if name == 'SLOT_FALL':
            f = max((last[e] for e in ('RISE',) if e in last), default=None)
            if f is not None and f > last.get('RST_RISE', -1):
                d = t - tt[f]
                if d < 1000:
                    out.append((9, 'tREC', t, d))
        last[name] = i
    return out
