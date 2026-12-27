# 주기 타이머와 기다리는 명령(twait, waitp, waitp2, waitm, waite)의 손계산 시험 사례
"""Period timer, prescaler, late flag, freeze and the waits. A = architecture.md, I = isa3.md, P = petime.md.
BEFORE of isa_check.py has count 0x0123, period 0x0456, prescale 0, PC 0x0A5."""
from isa_check import w

PC = 0x0A5
STAY = dict(pc=PC)                                    # the hart stays at the instruction
NOP, TWAIT = 0x0000, 0x0002


def tset(p):
    return 0x9000 | p


def tpre(n):
    return 0x000C | n << 4


def cases(ck):
    one, run = ck.one, ck.run

    # ---- set and read (A123, A99, A106) ----
    one('tset 0', w('1001 000000000000'), after=dict(count=0, period=0))
    one('tset 4095', w('1001 111111111111'), after=dict(count=0xFFF, period=0xFFF))
    one('tset unfreezes, unit restarts', tset(5), dict(freeze=1, prescale=3, unit=6), after=dict(count=5, period=5, freeze=0, unit=0))
    one('tsetr 0xFFFF', w('1010 001 010 000000'), dict(r1=0xFF, r2=0xFF, freeze=1), after=dict(count=0xFFFF, period=0xFFFF, freeze=0))
    one('tsetr {ra, rb}', w('1010 001 010 000000'), after=dict(count=0x2132, period=0x2132))
    one('tpre 0', tpre(0), dict(prescale=5, unit=3), after=dict(prescale=0, unit=0, count=0x123))
    one('tpre 7', tpre(7), after=dict(prescale=7, unit=0))                       # CHOICE 11: the count still drops
    one('tgeth', w('0000 011 0 0000 0011'), after=dict(r3=0x01))
    one('tgetl', w('0000 011 0 0000 0100'), after=dict(r3=0x23))
    one('halt', 0x0001, after=dict(halted=1, tg_left=49))                        # A148: the timer counts in this tick
    one('halted: nothing moves', w('0001 011 0 11111111'), dict(halted=1), after=dict(pc=PC, count=0x123, tg_left=50), exec=0, ends=0)
    one('run bit 0: nothing moves', w('0001 011 0 11111111'), world=dict(run=0, run_b=0),
        after=dict(pc=PC, count=0x123, tg_left=50), exec=0, ends=0)

    # ---- twait (A97, A99, P28 to P30) ----
    one('twait, count 0x123', TWAIT, after=STAY, ends=0)
    one('twait, count 2', TWAIT, dict(count=2), after=dict(pc=PC, count=1), ends=0)
    one('twait, count 1: in time', TWAIT, dict(count=1), after=dict(count=0x456))
    one('twait, count 0: late', TWAIT, dict(count=0), after=dict(count=0x456, late=1))
    one('the late flag is sticky', TWAIT, dict(count=1, late=1), after=dict(count=0x456))
    one('twait, not the last tick of the unit', TWAIT, dict(count=1, prescale=3, unit=6), after=dict(pc=PC, count=1, unit=7), ends=0)
    one('twait, last tick of the unit', TWAIT, dict(count=1, prescale=3, unit=7), after=dict(count=0x456, unit=0))
    one('twait late, not the last tick', TWAIT, dict(count=0, prescale=7, unit=126), after=dict(pc=PC, unit=127), ends=0)
    one('twait late, last tick', TWAIT, dict(count=0, prescale=7, unit=127), after=dict(count=0x456, unit=0, late=1))
    one('twait while frozen above 1', TWAIT, dict(count=5, freeze=1), after=dict(pc=PC, count=5), ends=0)              # P91
    one('twait while frozen at 1', TWAIT, dict(count=1, freeze=1), after=dict(count=0x456))                           # CHOICE 8
    one('twait while frozen at 0', TWAIT, dict(count=0, freeze=1), after=dict(count=0x456, late=1))
    run('tset 4, twait: after 4 ticks', [tset(4), TWAIT], 4, want=dict(pc=1))
    run('tset 4, twait: after 5 ticks', [tset(4), TWAIT], 5, want=dict(pc=2, count=4, late=0))
    run('3 instructions in 4', [tset(4)] + [NOP] * 3 + [TWAIT], 5, want=dict(pc=5, late=0))                            # P100
    run('4 instructions in 4', [tset(4)] + [NOP] * 4 + [TWAIT], 6, want=dict(pc=6, late=1))
    loop = [tset(5), TWAIT, NOP, NOP, NOP, 0x5001]                               # twait and 4 others in a period of 5
    run('4 in 5, a loop', loop, 1 + 5 * 9, want=dict(pc=2, late=0))              # the 9th twait ends in tick 45
    run('5 in 5, a loop', loop[:5] + [NOP, 0x5001], 20, want=dict(late=1))
    run('period 1', [tset(1)] + [TWAIT] * 5, 6, want=dict(pc=6, late=0))
    run('twait without tset', [TWAIT], 1, want=dict(pc=1, late=1))
    run('tset 0, twait', [tset(0), TWAIT], 2, want=dict(pc=2, late=1))
    # tpre 2 in tick 0, tset 3 in tick 1: the period of 3 units of 4 ticks ends in tick 13 (P100: 11 and 12 instructions)
    run('11 in 3 units of 4', [tpre(2), tset(3)] + [NOP] * 11 + [TWAIT], 14, want=dict(pc=14, late=0))
    late = [tpre(2), tset(3)] + [NOP] * 12 + [TWAIT]                             # reached in tick 14, next unit edge tick 17
    run('12 in 3 units of 4, still there', late, 17, want=dict(pc=14, late=0))
    run('12 in 3 units of 4', late, 18, want=dict(pc=15, late=1, count=3))
    run('longest period: 65535 units', [w('1010 000 001 000000'), TWAIT], 2, dict(r0=0xFF, r1=0xFF), want=dict(pc=1, count=0xFFFE))
    run('tgeth, tgetl', [tset(0x123), w('0000 001 0 0000 0011'), w('0000 010 0 0000 0100')], 3, want=dict(r1=0x01, r2=0x22))
    waits(ck)


def waits(ck):
    one, run = ck.one, ck.run
    hold = dict(after=STAY, ends=0)

    # ---- waitp pin,level: 1000 000p pp00 0zev (A121, A173) ----
    one('waitp 0,1: high', w('1000 000 000 00 0 001'), world=dict(pins=0x01))
    one('waitp 0,1: low', w('1000 000 000 00 0 001'), world=dict(pins=0xFE), **hold)
    one('waitp 7,0: low', w('1000 000 111 00 0 000'), world=dict(pins=0x7F))
    one('waitp 7,0: high', w('1000 000 111 00 0 000'), world=dict(pins=0x80), **hold)
    one('waitp, bits 11:9 and 4 ignored', w('1000 111 111 01 0 000'), world=dict(pins=0x7F))                          # A192
    one('waitp at the end of the period', w('1000 000 111 00 0 000'), dict(count=1), dict(pins=0x80), dict(pc=PC, count=0), ends=0)
    one('waitp.to: match', w('1000 000 011 00 0 011'), world=dict(pins=0x08), after=dict(z=0))
    one('waitp.to: match at the end', w('1000 000 011 00 0 011'), dict(count=1), dict(pins=0x08), dict(z=0, count=0))
    one('waitp.to: time left', w('1000 000 011 00 0 011'), dict(count=2), after=dict(pc=PC, count=1), ends=0)
    one('waitp.to: gives up', w('1000 000 011 00 0 011'), dict(count=1), after=dict(z=1, count=0))
    one('waitp.to: again after it gave up', w('1000 000 011 00 0 011'), dict(count=0), after=dict(z=1, count=0))
    one('waitp.to: next unit', w('1000 000 011 00 0 011'), dict(count=0, prescale=1, unit=0), after=dict(pc=PC, unit=1), ends=0)
    one('waitp.to: gives up at the unit', w('1000 000 011 00 0 011'), dict(count=0, prescale=1, unit=1), after=dict(z=1, unit=0))
    one('waitp.frz: match', w('1000 000 011 00 0 101'), world=dict(pins=0x08), after=dict(freeze=1))                 # A148: counts
    one('waitp.frz: no match', w('1000 000 011 00 0 101'), after=STAY, ends=0)
    one('waitp.to.frz: gives up', w('1000 000 011 00 0 111'), dict(count=1), after=dict(z=1, count=0))               # no freeze
    one('a frozen timer stands', NOP, dict(freeze=1), after=dict(count=0x123))
    one('a frozen timer stands inside a unit (CHOICE 34)', NOP, dict(freeze=1, prescale=3, unit=2), after=dict(count=0x123))
    one('twait while frozen inside a unit', TWAIT, dict(count=1, freeze=1, prescale=1, unit=0), after=dict(pc=PC, count=1), ends=0)
    one('tpre while frozen', tpre(2), dict(freeze=1, prescale=3, unit=5), after=dict(prescale=2, unit=0, count=0x123))
    run('a pulse of 3 ticks', [tset(100), w('1000 000 000 00 0 101'), w('0000 001 0 0000 0100'), NOP], 6,
        world=lambda t, st: dict(pins=int(t >= 4)), want=dict(freeze=1, count=96, r1=96, pc=3))
    # tset in tick 0; ticks 1 to 3 wait, tick 4 matches and counts: 100 - 4 = 96

    # ---- waitp2 pa,la,pb,lb: 1000 qqqp pp1w 0zev (A122, A209) ----
    p2 = 0x8020 | 2 << 6 | 1 | 5 << 9 | 0 << 4                                   # P2 at 1 or P5 at 0
    one('waitp2: neither', p2, world=dict(pins=0x20), **hold)
    one('waitp2: pa', p2, world=dict(pins=0x24), after=dict(c=0))
    one('waitp2: pb', p2, world=dict(pins=0x00), after=dict(c=1))
    one('waitp2: both', p2, world=dict(pins=0x04), after=dict(c=1))
    one('waitp2.to: pa', p2 + 2, world=dict(pins=0x24), after=dict(c=0, z=0))
    one('waitp2.to: pb at the end', p2 + 2, dict(count=1), dict(pins=0x00), dict(c=1, z=0, count=0))
    one('waitp2.to: gives up', p2 + 2, dict(count=1), dict(pins=0x20), dict(c=0, z=1, count=0))
    one('waitp2.frz: pb', p2 + 4, world=dict(pins=0x00), after=dict(c=1, freeze=1))
    one('waitp2 7,1,7,0', 0x8020 | 7 << 6 | 1 | 7 << 9, world=dict(pins=0x7F), after=dict(c=1))
    one('waitp2 0,0,1,1', 0x8020 | 0 << 6 | 0 | 1 << 9 | 1 << 4, world=dict(pins=0x03), after=dict(c=1))

    # ---- waitm ra,rb: 1000 aaab bb00 1zen (I12) ----
    m = w('1000 001 010 00 1 000')
    regs = dict(r1=0x0F, r2=0xA5)                                                # mask 0x0F, pattern xxxx0101
    one('waitm: equal', m, regs, dict(pins=0x75))
    one('waitm: other', m, regs, dict(pins=0x74), **hold)
    one('waitm: mask 0', m, dict(r1=0), dict(pins=0x74))                         # 0 == 0 at once
    one('waitm.ne: equal', m + 1, regs, dict(pins=0xF5), **hold)
    one('waitm.ne: other', m + 1, regs, dict(pins=0xA4))
    one('waitm.to: equal at the end', m + 2, dict(regs, count=1), dict(pins=0x05), dict(z=0, count=0))
    one('waitm.to: gives up', m + 2, dict(regs, count=1), dict(pins=0x04), dict(z=1, count=0))
    one('waitm.frz', m + 4, regs, dict(pins=0x05), dict(freeze=1))
    one('waitm.ne.to.frz: gives up', m + 7, dict(regs, count=1), dict(pins=0x05), dict(z=1, count=0))

    # ---- waite ra: 1000 aaa0 0010 1ze0 (I13, I29 to I35); event flags of BEFORE are 0101: 6 and 4 are set ----
    e = w('1000 011 0 0010 1 000')
    quiet = dict(in_empty=1, out_full=1)
    one('waite: flag 6', e, dict(r3=0x40), quiet)
    one('waite: flag 4', e, dict(r3=0x10), quiet)
    one('waite: flags 7 and 5 are 0', e, dict(r3=0xA0), quiet, **hold)
    one('waite: end of the period', e, dict(r3=0x08, count=1), quiet, dict(count=0))                                 # I18: not loaded
    one('waite: period over', e, dict(r3=0x08, count=0), quiet)
    one('waite: period not over', e, dict(r3=0x08, count=2), quiet, dict(pc=PC, count=1), ends=0)
    one('waite: room in the output FIFO', e, dict(r3=0x04), dict(in_empty=1, out_full=0))
    one('waite: a byte from the host', e, dict(r3=0x02), dict(in_empty=0, out_full=1))
    one('waite: bits 2 and 1, neither', e, dict(r3=0x06), quiet, **hold)
    one('waite: bit 0 never', e, dict(r3=0x01, ev=0b1111, count=0), dict(in_empty=0, out_full=0), dict(pc=PC, count=0), ends=0)
    one('waite.to: gives up', e + 2, dict(r3=0xA0, count=1), quiet, dict(z=1, count=0))
    one('waite.to: end of the period is the event', e + 2, dict(r3=0x08, count=1), quiet, dict(z=0, count=0))
    one('waite.to: flag', e + 2, dict(r3=0x40), quiet, dict(z=0))
    one('waite.frz: flag', e + 4, dict(r3=0x40), quiet, dict(freeze=1))
    one('evs 7', 0x000D | 7 << 8, after=dict(ev=0b1101))
    one('evs 5', 0x000D | 5 << 8, after=dict(ev=0b0111))
    one('evs 4, set before', 0x000D | 4 << 8)
    one('evc 6', 0x000E | 6 << 8, after=dict(ev=0b0001))
    one('evc 4', 0x000E | 4 << 8, after=dict(ev=0b0100))
    one('evc 7, clear before', 0x000E | 7 << 8)
    # A129: two .to waits after one tset: the second gives up at once, a twait after it is late
    p = [tset(3), w('1000 000 000 00 0 011'), w('1000 000 000 00 0 011'), TWAIT, NOP]
    run('two .to waits and a twait', p, 5, want=dict(pc=3, z=1, late=0, count=0))   # tset 0, first ends in 3, second in 4
    run('the twait is late', p, 6, want=dict(pc=4, late=1, count=3))
