# 분수 틱 발생기(tfn, tfk, tfm, twait.f)의 손계산 시험 사례와 설명서 공식과의 긴 대조
"""Fractional tick generator. T = tickgen.md, A = architecture.md with the line.
A tick of the hart is clock A and clock B, and the generator counts in both. tg_left = 1 is the last clock of a period.
BEFORE of isa_check.py has tg_n 100, tg_left 50, k = M = acc = 0, nothing pending; r1 0x21, r2 0x32."""
from isa_check import w

PC = 0x0A5
NOP, TWAIT_F, TWAIT_FN = 0x0000, 0xF0E8, 0xF0E9


def tfn(a, b):
    return 0xF028 | a << 8 | b


def tfk(a, b):
    return 0xF068 | a << 8 | b


def tfm(a, b):
    return 0xF0A8 | a << 8 | b


def tg(**kw):
    return {'tg_' + k: v for k, v in kw.items()}


def cases(ck):
    one = ck.one

    # ---- the end of a period in clock A (left = 1) and in clock B (left = 2) (T12, T37, T50) ----
    one('the period ends in A', NOP, tg(left=1), after=tg(left=99, pend=1))
    one('the period ends in B', NOP, tg(left=2), after=tg(left=100, pend=1))
    one('one clock before', NOP, tg(left=3), after=tg(left=1))
    one('a second tick is lost: late (T52)', NOP, tg(left=1, pend=1), after=tg(left=99, pend=1, late=1))
    one('the same in B', NOP, tg(left=2, pend=1), after=tg(left=100, pend=1, late=1))
    one('late is sticky', NOP, tg(late=1), after=tg(left=48))
    one('N = 1: a tick in every clock', NOP, tg(n=1, left=1), after=tg(left=1, pend=1, late=1))
    one('N = 2', NOP, tg(n=2, left=1), after=tg(left=1, pend=1))                 # left 2 after A, 1 after B
    one('stopped', NOP, tg(n=0, left=0))
    # the fraction k / M: 80 + 30 = 110 is 100 or more: accumulator 10 and a period of 101
    one('a long period follows', NOP, tg(left=1, k=30, m=100, acc=80), after=tg(left=100, acc=10, pend=1))
    one('acc + k = M is a carry', NOP, tg(left=1, k=30, m=100, acc=70), after=tg(left=100, acc=0, pend=1))
    one('acc + k = M - 1 is none', NOP, tg(left=1, k=30, m=100, acc=69), after=tg(left=99, acc=99, pend=1))
    one('the largest k below M', NOP, tg(left=2, k=99, m=100, acc=50), after=tg(left=101, acc=49, pend=1))
    one('acc above M after a change (T71)', NOP, tg(left=2, k=1, m=3, acc=80), after=tg(left=101, acc=78, pend=1))
    one('12 bits', NOP, tg(left=2, k=4094, m=4095, acc=4094), after=tg(left=101, acc=4093, pend=1))
    one('N = 65535 and a carry', NOP, tg(n=0xFFFF, left=2, k=1, m=2, acc=1), after=tg(left=0x10000, acc=0, pend=1))
    # k = 0 or k >= M: every period is N (T24), CHOICE 29 for the accumulator
    for k, m in ((0, 0), (0, 50), (100, 100), (101, 100), (5, 0)):
        one('fraction off, k = %d, M = %d' % (k, m), NOP, tg(left=2, k=k, m=m, acc=80), after=tg(left=100, acc=80, pend=1))

    # ---- when it counts (A420, T47, T353) ----
    one('run bit cleared before clock B', NOP, world=dict(run_b=0), after=tg(left=49))
    one('run bit set before clock B', NOP, world=dict(run=0, run_b=1), after=dict(tg(left=49), pc=PC, count=0x123), exec=0, ends=0)
    one('halted, at the last clock', NOP, dict(tg(left=1), halted=1), after=dict(tg(left=1), pc=PC, count=0x123), exec=0, ends=0)
    one('halt with 2 clocks left', 0x0001, tg(left=2), after=dict(tg(left=1), halted=1))

    # ---- tfn, tfk, tfm (T58 to T60, T70) ----
    b = tg(k=7, m=9, acc=3, pend=1)
    one('tfn r1,r2', tfn(1, 2), b, after=tg(n=0x2132, left=0x2131, acc=7, pend=0))
    # N = 1: clock B is the whole first period. By T14 the second lasts 1 + floor(14 / 9) - floor(7 / 9) = 2 clocks.
    one('tfn 1: the first tick after 1 clock', tfn(1, 2), dict(b, r1=0, r2=1), after=tg(n=1, left=2, acc=5, pend=1))
    one('tfn 2', tfn(1, 2), dict(b, r1=0, r2=2), after=tg(n=2, left=1, acc=7, pend=0))
    one('tfn 65535', tfn(1, 2), dict(b, r1=0xFF, r2=0xFF), after=tg(n=0xFFFF, left=0xFFFE, acc=7, pend=0))
    one('tfn 0 stops', tfn(1, 2), dict(b, r1=0, r2=0), after=tg(n=0, left=0, acc=7, pend=0))
    one('tfn at an old tick', tfn(1, 2), tg(left=1, k=7), after=tg(n=0x2132, left=0x2131, acc=7, pend=0))
    one('tfn at an old tick, one pending (CHOICE 31)', tfn(1, 2), tg(left=1, pend=1), after=tg(n=0x2132, left=0x2131, pend=0, late=1))
    one('tfk r1,r2', tfk(1, 2), after=tg(k=0x132))
    one('tfk, the largest', tfk(1, 2), dict(r1=0xFF, r2=0xFF), after=tg(k=0xFFF))
    one('tfm r1,r2', tfm(1, 2), after=tg(m=0x132))
    one('tfm, the largest', tfm(1, 2), dict(r1=0xFF, r2=0xFF), after=tg(m=0xFFF))
    # 80 + 30 with M = 100: the old k at a period end in clock A (CHOICE 30); in clock B the new one: 800 + 306 with M = 1000
    one('tfk at a period end in A', tfk(1, 2), tg(left=1, k=30, m=100, acc=80), after=tg(left=100, k=0x132, acc=10, pend=1))
    one('tfk before a period end in B', tfk(1, 2), tg(left=2, k=30, m=1000, acc=800), after=tg(left=101, k=0x132, acc=106, pend=1))
    one('tfm before a period end in B', tfm(1, 2), tg(left=2, k=30, m=1000, acc=300), after=tg(left=101, m=0x132, acc=24, pend=1))

    # ---- twait.f, twait.f.nb (T61, T62, T75, T267 to T270) ----
    one('twait.f: a tick is pending', TWAIT_F, tg(pend=1), after=tg(pend=0))
    one('twait.f: none', TWAIT_F, after=dict(pc=PC), ends=0)
    one('twait.f: a tick in this clock is seen in the next tick', TWAIT_F, tg(left=1), after=dict(tg(left=99, pend=1), pc=PC), ends=0)
    one('twait.f: takes one, the new one stays', TWAIT_F, tg(left=1, pend=1), after=tg(left=99, pend=1))
    one('twait.f: takes one, a new one in B', TWAIT_F, tg(left=2, pend=1), after=tg(left=100, pend=1))
    one('twait.f: stopped', TWAIT_F, tg(n=0, left=0))
    one('twait.f.nb: a tick is pending', TWAIT_FN, tg(pend=1), after=dict(tg(pend=0), z=0))
    one('twait.f.nb: none', TWAIT_FN, after=dict(z=1))
    one('twait.f.nb: a tick in this clock', TWAIT_FN, tg(left=1), after=dict(tg(left=99, pend=1), z=1))
    one('twait.f.nb: stopped (CHOICE 23)', TWAIT_FN, tg(n=0, left=0), after=dict(z=0))
    programs(ck)


def programs(ck):
    run = ck.run
    # r1 = k = 1, r2 = M = 3, r3 = N = 10; tfk, tfm, tfn in ticks 0, 1, 2; then twait.f and jmp in a loop.
    # Tick i ends at clock 10 i + floor(i / 3) after the start: 10, 20, 31, 41, 51, 62 (T21). The hart's own clocks are the
    # even ones, and it sees a tick from the clock after its edge on: clocks 12, 22, 32, 42, 52, 64, that is
    # 6, 11, 16, 21, 26, 32 ticks after the tfn: ticks 8, 13, 18, 23, 28, 34.
    prog = [tfk(0, 1), tfm(0, 2), tfn(0, 3), TWAIT_F, 0x5003]
    tr = run('N 10, k 1, M 3', prog, 35, dict(r1=1, r2=3, r3=10), want=dict(tg_late=0, late=0))
    ends = [t for t, (st, o) in enumerate(tr) if o['form'] == 98 and o['ends']]
    ck.same('N 10, k 1, M 3', ends, [8, 13, 18, 23, 28, 34])

    # The same for other N, k, M over 400 ticks of the generator, against the formula of T21 (T24: k >= M is off).
    for n, k, m in ((5, 1, 2), (7, 3, 7), (16, 4094, 4095), (33, 1, 3), (100, 0, 0), (9, 5, 5), (9, 6, 5), (4, 2, 3), (434, 1, 36)):
        name = 'N %d, k %d, M %d against i N + floor(i k / M)' % (n, k, m)
        edge = [i * n + (i * k // m if 0 < k < m else 0) for i in range(1, 401)]
        regs = dict(r0=n >> 8, r1=n & 255, r2=k >> 8, r3=k & 255, r4=m >> 8, r5=m & 255)
        tr = run(name, [tfk(2, 3), tfm(4, 5), tfn(0, 1), TWAIT_F, 0x5003], edge[-1] // 2 + 4, regs, want=dict(tg_late=0, late=0))
        ck.same(name, [t - 2 for t, (st, o) in enumerate(tr) if o['form'] == 98 and o['ends']], [e // 2 + 1 for e in edge])

    # N = 3 and nobody takes: ticks at clocks 3 and 6 after the tfn of tick 0: pending after tick 1, lost in tick 3
    tr = run('nobody takes', [tfn(0, 3)], 5, dict(r3=3))
    ck.same('nobody takes', [(s['tg_pend'], s['tg_late'], o['late_status'], s['late']) for s, o in tr],
            [(0, 0, 0, 0), (1, 0, 0, 0), (1, 0, 0, 0), (1, 1, 1, 0), (1, 1, 1, 0)])
    run('never started: twait.f passes', [TWAIT_F, TWAIT_F], 2, want=dict(pc=2))
    run('a halt stops it', [tfn(0, 3), 0x0001], 9, dict(r3=100), want=dict(tg_left=98, halted=1, pc=2))   # 99, then 98 in A
