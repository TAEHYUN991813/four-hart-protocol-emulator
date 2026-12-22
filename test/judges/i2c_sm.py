# i2c_sm: tools/specgen.py 가 사양표 spec/i2c_sm.json 에서 생성한 cocotb 판정기(손으로 고치지 말 것)
# SPDX-License-Identifier: Apache-2.0
"""Generated from spec/i2c_sm.json (sha256 421e7deae2f99a29) by tools/specgen.py; docs/spec_tables.md.
I2C Standard-mode (Sm, fSCL up to 100 kHz). Source: NXP UM10204, I2C-bus specification and user manual, Rev. 7.0, 1 October 2021.
"""

TABLE = 'i2c_sm'
TABLE_SHA256 = '421e7deae2f99a29a5d0d3c023b1195081bf444631b115df83d7021cc8a8e95d'
RULES = {
    'tLOW': (1, 'min', 4700, 'Table 11, tLOW'),
    'tHIGH': (2, 'min', 4000, 'Table 11, tHIGH'),
    'tSU;DAT': (3, 'min', 250, 'Table 11, tSU;DAT; 3.1.3'),
    'byte_break': (4, 'order', None, '3.1.4, 3.1.5'),
    'sda_twice': (5, 'count', None, '3.1.3, 3.1.4'),
    'tHD;STA': (6, 'min', 4000, 'Table 11, tHD;STA'),
    'tSU;STA': (7, 'min', 4700, 'Table 11, tSU;STA'),
    'tSU;STO': (8, 'min', 4000, 'Table 11, tSU;STO'),
    'tBUF': (9, 'min', 4700, 'Table 11, tBUF'),
    'tVD;DAT': (10, 'max', 3450, 'Table 11, tVD;DAT and tVD;ACK, note [3]'),
    'fSCL': (11, 'min', 10000, 'Table 11, fSCL'),
}
PINS = (0, 1)   # scl, sda

def events(rec):
    """rec: [(t ns, (scl, sda)), ...] -> [(t, event, state before the event)].
    Changes in one record: an SDA change with an SCL rise is in the LOW before it (setup
    0), with an SCL fall in the LOW after it."""
    out = []
    s, d = rec[0][1]
    busy, pulses = False, None          # pulses: None after a START until the first fall

    def st():
        ib = busy and pulses is not None and 1 <= pulses <= 8
        return {"busy": busy, "in_byte": ib, "value_in_byte": pulses}
    for t, (s2, d2) in rec[1:]:
        if s and s2 and d2 != d:
            out.append((t, "SDA_HIGH", st()))
            if d2 == 0:
                out.append((t, "SR" if busy else "START", st()))
                busy, pulses = True, None
            else:
                out.append((t, "STOP", st()))
                busy, pulses = False, None
        elif s2 != s and s2:
            if d2 != d:
                out.append((t, "SDA_LOW", st()))
            out.append((t, "SCL_RISE", st()))
        elif s2 != s:
            out.append((t, "SCL_FALL", st()))
            if busy:
                pulses = 0 if pulses is None else (pulses + 1) % 9
            if d2 != d:
                out.append((t, "SDA_LOW", st()))
        elif d2 != d:
            out.append((t, "SDA_LOW", st()))
        s, d = s2, d2
    return out


def counts(rec):
    """Bytes (nine pulses) and STARTs (with repeated STARTs), as the witness counts them."""
    n_b = n_s = 0
    for _, name, st in events(rec):
        if name in ("START", "SR"):
            n_s += 1
        if name == "SCL_FALL" and st["busy"] and st["value_in_byte"] == 8:
            n_b += 1
    return {"bytes": n_b, "starts": n_s}

def judge(rec):
    """Violations (code, rule, time ns, value) in time order; value in ns for the
    interval rules, else the count or position named by the rule."""
    ev = events(rec)
    last, tt, cnt, out = {}, [], {}, []
    for i, (t, name, st) in enumerate(ev):
        tt.append(t)
        # tLOW: min 4700 ns from SCL_FALL to SCL_RISE when busy  [Table 11, tLOW]
        if name == 'SCL_RISE' and st['busy']:
            f = max((last[e] for e in ('SCL_FALL',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d < 4700:
                    out.append((1, 'tLOW', t, d))
        # tHIGH: min 4000 ns from SCL_RISE to SCL_FALL when busy, unless START/SR  [Table 11, tHIGH]
        if name == 'SCL_FALL' and st['busy']:
            f = max((last[e] for e in ('SCL_RISE',) if e in last), default=None)
            if f is not None and last.get('START', -1) < f and last.get('SR', -1) < f:
                d = t - tt[f]
                if d < 4000:
                    out.append((2, 'tHIGH', t, d))
        # tSU;DAT: min 250 ns from SDA_LOW to SCL_RISE when busy, after SCL_FALL  [Table 11, tSU;DAT; 3.1.3]
        if name == 'SCL_RISE' and st['busy']:
            f = max((last[e] for e in ('SDA_LOW',) if e in last), default=None)
            if f is not None and f > last.get('SCL_FALL', -1):
                d = t - tt[f]
                if d < 250:
                    out.append((3, 'tSU;DAT', t, d))
        # byte_break: SR/STOP while in_byte  [3.1.4, 3.1.5]
        if name in ('SR', 'STOP') and st['in_byte']:
            out.append((4, 'byte_break', t, st['value_in_byte']))
        # sda_twice: more than 1 SDA_HIGH since SCL_RISE/STOP  [3.1.3, 3.1.4]
        if name == 'SDA_HIGH':
            cnt['sda_twice'] = cnt.get('sda_twice', 0) + 1
            if cnt['sda_twice'] > 1:
                out.append((5, 'sda_twice', t, cnt['sda_twice']))
        if name in ('SCL_RISE', 'STOP'):
            cnt['sda_twice'] = 0
        # tHD;STA: min 4000 ns from START/SR to SCL_FALL, after SCL_FALL  [Table 11, tHD;STA]
        if name == 'SCL_FALL':
            f = max((last[e] for e in ('START', 'SR') if e in last), default=None)
            if f is not None and f > last.get('SCL_FALL', -1):
                d = t - tt[f]
                if d < 4000:
                    out.append((6, 'tHD;STA', t, d))
        # tSU;STA: min 4700 ns from SCL_RISE to SR  [Table 11, tSU;STA]
        if name == 'SR':
            f = max((last[e] for e in ('SCL_RISE',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d < 4700:
                    out.append((7, 'tSU;STA', t, d))
        # tSU;STO: min 4000 ns from SCL_RISE to STOP when busy  [Table 11, tSU;STO]
        if name == 'STOP' and st['busy']:
            f = max((last[e] for e in ('SCL_RISE',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d < 4000:
                    out.append((8, 'tSU;STO', t, d))
        # tBUF: min 4700 ns from STOP to START  [Table 11, tBUF]
        if name == 'START':
            f = max((last[e] for e in ('STOP',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d < 4700:
                    out.append((9, 'tBUF', t, d))
        # tVD;DAT: max 3450 ns from SCL_FALL to SDA_LOW when busy  [Table 11, tVD;DAT and tVD;ACK, note [3]]
        if name == 'SDA_LOW' and st['busy']:
            f = max((last[e] for e in ('SCL_FALL',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d > 3450:
                    out.append((10, 'tVD;DAT', t, d))
        # fSCL: min 10000 ns from SCL_RISE to SCL_RISE when busy, after START/SR  [Table 11, fSCL]
        if name == 'SCL_RISE' and st['busy']:
            f = max((last[e] for e in ('SCL_RISE',) if e in last), default=None)
            if f is not None and f > last.get('START', -1) and f > last.get('SR', -1):
                d = t - tt[f]
                if d < 10000:
                    out.append((11, 'fSCL', t, d))
        last[name] = i
    return out
