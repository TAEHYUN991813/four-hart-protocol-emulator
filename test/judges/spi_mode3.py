# spi_mode3: tools/specgen.py 가 사양표 spec/spi_mode3.json 에서 생성한 cocotb 판정기(손으로 고치지 말 것)
# SPDX-License-Identifier: Apache-2.0
"""Generated from spec/spi_mode3.json (sha256 d5fc54fe6008de72) by tools/specgen.py; docs/spec_tables.md.
SPI mode 3 (CPOL 1, CPHA 1), SCK up to 100 kHz. Source: NXP MC9S12XDP512 Data Sheet Rev. 2.21, chapter 12, Serial Peripheral Interface (S12SPIV4).
"""

TABLE = 'spi_mode3'
TABLE_SHA256 = 'd5fc54fe6008de72505ca02eaf017d6c23f9b3db31eb3c9544a817870580d328'
RULES = {
    't_lead': (1, 'min', 5000, '12.4.3.3, Figure 12-12 (tL, minimum 1/2 SCK)'),
    't_trail': (2, 'min', 5000, '12.4.3.3, Figure 12-12 (tT, minimum 1/2 SCK)'),
    't_idle': (3, 'min', 5000, '12.4.3.3, Figure 12-12 (tI, minimum 1/2 SCK: minimum SS high time)'),
    'sck_half': (4, 'min', 5000, "12.4.3.3, Figure 12-12 (one bit per SCK cycle); fSCK up to 100 kHz is this table's device class"),
    't_su': (5, 'min', 2500, "12.4.3.3 (even edges latch); the 1/4 SCK period is this table's choice (the chapter gives no number)"),
    'data_hold': (6, 'order', None, '12.4.3.3: data is latched on even numbered edges and shifted on odd numbered edges'),
    'cpol_idle': (7, 'order', None, '12.4.3.1; Figure 12-12 (SCK at its CPOL level outside a transfer)'),
    'partial_byte': (8, 'order', None, '12.4.3.3: a transfer is 16 SCK edges'),
}
PINS = (0, 1, 2, 3)   # cs, sck, mosi, miso
CPOL, CPHA = 1, 1
EDGE_FIRST = False

def events(rec):
    """rec: [(t ns, (cs, sck, mosi, miso)), ...] -> [(t, event, state before it)].
    Changes in one record: a SS fall comes first and a SS rise last (a data change with
    the rise is outside the transfer); a data change comes before a latching edge and after
    a shifting edge. LATCH or SHIFT comes before the SCK_EDGE of the same edge, so that
    `after: SCK_EDGE` names the edge before it."""
    out = []
    cs, sck, mo, mi = rec[0][1]
    edges, latched = 0, False

    def st():
        return {"frame": cs == 0, "latch_phase": latched, "value_latch_phase": edges,
                "sck_active": sck != CPOL, "value_sck_active": sck,
                "partial": edges % 16 != 0, "value_partial": edges}
    for t, (cs2, sck2, mo2, mi2) in rec[1:]:
        data = (mo2, mi2) != (mo, mi)
        if cs2 != cs and cs2 == 0:
            cs = 0
            out.append((t, "CS_FALL", st()))
            edges, latched = 0, False
        rising_cs = cs2 != cs and cs2 == 1
        if cs == 0:
            if sck2 != sck:
                lead = sck2 != CPOL
                latch = lead if CPHA == 0 else not lead
                if data and latch and not rising_cs:
                    out.append((t, "DATA", st()))
                sck = sck2
                if EDGE_FIRST:
                    out.append((t, "SCK_EDGE", st()))
                out.append((t, "LATCH" if latch else "SHIFT", st()))
                if not EDGE_FIRST:
                    out.append((t, "SCK_EDGE", st()))
                edges += 1
                latched = latch
                if data and not latch and not rising_cs:
                    out.append((t, "DATA", st()))
            elif data and not rising_cs:
                out.append((t, "DATA", st()))
        sck = sck2
        if rising_cs:
            out.append((t, "CS_RISE", st()))
            cs, latched = 1, False
        mo, mi = mo2, mi2
    return out


def counts(rec):
    return {"transfers": sum(1 for _, n, _ in events(rec) if n == "CS_RISE")}

def judge(rec):
    """Violations (code, rule, time ns, value) in time order; value in ns for the
    interval rules, else the count or position named by the rule."""
    ev = events(rec)
    last, tt, cnt, out = {}, [], {}, []
    for i, (t, name, st) in enumerate(ev):
        tt.append(t)
        # t_lead: min 5000 ns from CS_FALL to SCK_EDGE, after SCK_EDGE  [12.4.3.3, Figure 12-12 (tL, minimum 1/2 SCK)]
        if name == 'SCK_EDGE':
            f = max((last[e] for e in ('CS_FALL',) if e in last), default=None)
            if f is not None and f > last.get('SCK_EDGE', -1):
                d = t - tt[f]
                if d < 5000:
                    out.append((1, 't_lead', t, d))
        # t_trail: min 5000 ns from SCK_EDGE to CS_RISE, after CS_FALL  [12.4.3.3, Figure 12-12 (tT, minimum 1/2 SCK)]
        if name == 'CS_RISE':
            f = max((last[e] for e in ('SCK_EDGE',) if e in last), default=None)
            if f is not None and f > last.get('CS_FALL', -1):
                d = t - tt[f]
                if d < 5000:
                    out.append((2, 't_trail', t, d))
        # t_idle: min 5000 ns from CS_RISE to CS_FALL  [12.4.3.3, Figure 12-12 (tI, minimum 1/2 SCK: minimum SS high time)]
        if name == 'CS_FALL':
            f = max((last[e] for e in ('CS_RISE',) if e in last), default=None)
            if f is not None:
                d = t - tt[f]
                if d < 5000:
                    out.append((3, 't_idle', t, d))
        # sck_half: min 5000 ns from SCK_EDGE to SCK_EDGE when frame, after CS_FALL  [12.4.3.3, Figure 12-12 (one bit per SCK cycle); fSCK up to 100 kHz is this table's device class]
        if name == 'SCK_EDGE' and st['frame']:
            f = max((last[e] for e in ('SCK_EDGE',) if e in last), default=None)
            if f is not None and f > last.get('CS_FALL', -1):
                d = t - tt[f]
                if d < 5000:
                    out.append((4, 'sck_half', t, d))
        # t_su: min 2500 ns from DATA to LATCH when frame, after SCK_EDGE/CS_FALL  [12.4.3.3 (even edges latch); the 1/4 SCK period is this table's choice (the chapter gives no number)]
        if name == 'LATCH' and st['frame']:
            f = max((last[e] for e in ('DATA',) if e in last), default=None)
            if f is not None and f > last.get('SCK_EDGE', -1) and f > last.get('CS_FALL', -1):
                d = t - tt[f]
                if d < 2500:
                    out.append((5, 't_su', t, d))
        # data_hold: DATA while latch_phase  [12.4.3.3: data is latched on even numbered edges and shifted on odd numbered edges]
        if name in ('DATA',) and st['latch_phase']:
            out.append((6, 'data_hold', t, st['value_latch_phase']))
        # cpol_idle: CS_FALL/CS_RISE while sck_active  [12.4.3.1; Figure 12-12 (SCK at its CPOL level outside a transfer)]
        if name in ('CS_FALL', 'CS_RISE') and st['sck_active']:
            out.append((7, 'cpol_idle', t, st['value_sck_active']))
        # partial_byte: CS_RISE while partial  [12.4.3.3: a transfer is 16 SCK edges]
        if name in ('CS_RISE',) and st['partial']:
            out.append((8, 'partial_byte', t, st['value_partial']))
        last[name] = i
    return out
