# uart_8e1_230400: tools/specgen.py 가 사양표 spec/uart_8e1_230400.json 에서 생성한 cocotb 판정기(손으로 고치지 말 것)
# SPDX-License-Identifier: Apache-2.0
"""Generated from spec/uart_8e1_230400.json (sha256 e7d4e06f412c798f) by tools/specgen.py; docs/spec_tables.md.
UART 8E1, 230400 bit/s. Source: TI TL16C550C data sheet (SLLS177I, March 2021); NXP MC9S12XDP512 Data Sheet Rev. 2.21, chapter 11 (S12SCIV5).
"""

TABLE = 'uart_8e1_230400'
TABLE_SHA256 = 'e7d4e06f412c798f3c56a14af44b75b47ecf6a97294c5de9168257ebf768d70b'
RULES = {
    'framing': (1, 'framing', None, 'S12SCIV5 11.4.6.4; TL16C550C 7.7.8 (LSR bit 3, FE)'),
    'stop': (2, 'stop', 0.25, 'TL16C550C 7.7.7 (LCR bit 2) and Table 7-7; S12SCIV5 11.4.3 and Figure 11-15'),
    'start_glitch': (3, 'start_glitch', None, 'S12SCIV5 11.4.6.3 and Table 11-16 (start bit verification); TL16C550C 1 Features (false-start bit detection)'),
    'noise': (3, 'noise', None, 'S12SCIV5 11.4.6.3 and Table 11-17 (noise inside a bit)'),
    'parity': (4, 'parity', None, 'TL16C550C 7.7.7 (LCR bits 3 and 4), 7.7.8 (LSR bit 2, PE); S12SCIV5 11.4.3, Table 11-3 (PE, PT)'),
}
PINS = (0,)
BIT = 4340.277777777777             # ns, 230400 bit/s
PARITY = True
PARITY_ODD = 0                  # even
STOPS = 1
N1 = 10                         # sample index of the first stop bit
STOP_WINDOW = 0.25           # bits after the first stop sample
FRAMING = 1   # S12SCIV5 11.4.6.4; TL16C550C 7.7.8 (LSR bit 3, FE)
STOP_CODE = 2   # TL16C550C 7.7.7 (LCR bit 2) and Table 7-7; S12SCIV5 11.4.3 and Figure 11-15
START_GLITCH = 3   # S12SCIV5 11.4.6.3 and Table 11-16 (start bit verification); TL16C550C 1 Features (false-start bit detection)
NOISE = 3   # S12SCIV5 11.4.6.3 and Table 11-17 (noise inside a bit)
PARITY_CODE = 4   # TL16C550C 7.7.7 (LCR bits 3 and 4), 7.7.8 (LSR bit 2, PE); S12SCIV5 11.4.3, Table 11-3 (PE, PT)

def _walk(rec):
    """rec: [(t ns, (level,)), ...] -> (good frames, violations). The frame model of the
    table: a start edge, samples in the middle of each bit (half a bit, then one bit
    time), the parity bit if any, the first stop bit. After a false start the next fall
    after the rise starts a frame; after noise or a framing error the line must be high,
    then a fall starts one; after a short stop the fall that cut it starts the next frame."""
    ev = [(t, v[0]) for t, v in rec]
    out, frames = [], 0

    def level(x):
        lv = ev[0][1]
        for ti, v in ev:
            if ti > x:
                break
            lv = v
        return lv

    def edges(a, b):                    # edge times in (a, b]
        return [ti for ti, _ in ev[1:] if a < ti <= b]

    def fall_after(x):
        return next((ti for ti, v in ev[1:] if ti > x and v == 0), None)

    def high_then_fall(x):
        if level(x) == 0:
            x = next((ti for ti, v in ev[1:] if ti > x and v == 1), None)
            if x is None:
                return None
        return fall_after(x)
    t0 = fall_after(ev[0][0]) if ev[0][1] == 1 else high_then_fall(ev[0][0])
    while t0 is not None:
        mid0 = t0 + BIT / 2
        e0 = edges(t0, mid0)
        if e0:                              # high again before the middle of the start bit
            if START_GLITCH:
                out.append((START_GLITCH, "start_glitch", e0[0], 0))
            t0 = fall_after(e0[0])
            continue
        bad, ones = None, 0
        for k in range(1, N1 + 1):          # data bits, parity, the first stop bit
            tk = mid0 + k * BIT
            ek = edges(tk - BIT, tk)
            if len(ek) > 1:
                bad = (k, ek[1])
                break
            if k <= 8:
                ones += level(tk)
            elif PARITY and k == 9 and (ones + level(tk)) % 2 != PARITY_ODD and PARITY_CODE:
                out.append((PARITY_CODE, "parity", tk, 9))
        if bad:
            if NOISE:
                out.append((NOISE, "noise", bad[1], bad[0]))
            t0 = high_then_fall(bad[1])
            continue
        ts = mid0 + N1 * BIT
        if level(ts) == 0:
            if FRAMING:
                out.append((FRAMING, "framing", ts, N1))
            t0 = high_then_fall(ts)
            continue
        f = fall_after(ts)
        if f is not None and f <= ts + STOP_WINDOW * BIT:
            if STOP_CODE:
                out.append((STOP_CODE, "stop", f, N1 + STOPS - 1))
            t0 = f
        else:
            frames += 1
            t0 = fall_after(ts + STOP_WINDOW * BIT)
    return frames, out


def judge(rec):
    """Violations (code, rule, time ns, bit at the sample point) in time order."""
    return _walk(rec)[1]


def counts(rec):
    return {"frames": _walk(rec)[0]}
