# isa_step.v 가 모든 상태에서 지키는 일반 규칙(멈춘 hart, 기다리는 틱, 상태 범위)을 Yosys SAT 로 증명하는 보조 점검
"""General rules of the manual, proved for every state, world and word on isa_step.v (combinational: one SAT query each).
    taskset -c 1 nice -n 19 bash -c 'export PATH=<oss-cad-suite>/bin:$PATH; python3 -B props.py'
Each query runs with at most 2 GB of memory and 300 s."""
import os
import re
import subprocess
import sys

TMP = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(TMP))
from isa_check import capped                                                     # noqa: E402

SRC = os.path.join(os.path.dirname(TMP), 'isa_step.v')
ports = re.findall(r'^\s*(input|output)\s+(?:wire|reg)\s*(\[\d+:\d+\])?\s*(\w+)', open(SRC, encoding='utf-8').read(), re.M)
state = [n[2:] for d, r, n in ports if d == 'input' and n.startswith('s_')]
fields = ['q_mem_we', 'q_arm_val', 'q_pelsel_pol', 'q_pelsel_oe', 'q_pb_nb']
asks = [n for d, r, n in ports if n.startswith('q_') and not r and n not in fields]
TIMER = ['count', 'unit']                                       # what moves in a tick in which the hart stays (A148, A287)
GEN = ['tg_left', 'tg_acc', 'tg_pend', 'tg_late']               # the generator counts in every clock (A420)
PINS = ['out', 'oe']


def same(names):
    return ' & '.join('(n_%s == s_%s)' % (n, n) for n in names)


def but(*groups):
    return [n for n in state if not any(n in g for g in groups)]


def in_range(p):
    return ("({0}_unit <= ~(7'h7F << {0}_prescale)) & (({0}_tg_n == 0) ? ~{0}_tg_pend : "
            "({0}_tg_left >= 1 & {0}_tg_left <= 17'd65536))").format(p)


pairs = [(a, b) for i, a in enumerate(asks) for b in asks[i + 1:]
         if (a, b) not in (('q_mem', 'q_mem_drop'), ('q_mem', 'q_steal'), ('q_mem_drop', 'q_steal'))]
RULES = [
    ('a hart that does not run: only generator and launches move, nothing is asked (A95, A148)',
     '~exec', same(but(GEN, PINS)) + ' & ~|{%s}' % ', '.join(asks)),
    ('stopped in both clocks: the generator stands (A420)', '(~w_run & ~w_run_b) | s_halted', same(GEN)),
    ('no launch and no instruction that ends: the pins stand',
     '~ends & ~w_fire_a & ~w_fire_b', same(PINS) + ' & (a_out == s_out) & (a_oe == s_oe)'),
    ('a tick in which the hart stays moves only timer, generator and launches (A287)',
     'exec & ~ends', same(but(GEN, PINS, TIMER)) + ' & ~|{%s}' % ', '.join(
         a for a in asks if a not in ('q_mem', 'q_mem_drop', 'q_steal', 'q_pb_rd', 'q_pb_wr'))),
    ('the late flags are sticky (A97, T52)', "1'b1", '(n_late | ~s_late) & (n_tg_late | ~s_tg_late) & (late_status == (n_late | n_tg_late))'),
    ('the ranges of the state hold after every tick', in_range('s'), in_range('n')),
    ('an instruction asks for one thing at most', "1'b1", ' & '.join('~(%s & %s)' % p for p in pairs)),
    ('at most one register changes', "1'b1", ' & '.join(
        '~((n_r[{0}:{1}] != s_r[{0}:{1}]) & (n_r[{2}:{3}] != s_r[{2}:{3}]))'.format(8 * i + 7, 8 * i, 8 * j + 7, 8 * j)
        for i in range(8) for j in range(i + 1, 8))),
    ('control, must fail: the PC stands', "1'b1", same(['pc'])),
    ('control, must fail: the ranges hold after any state', "1'b1", in_range('n')),
]


def main():
    path, good = os.path.join(TMP, 'props.v'), True
    decl = ['    %s wire %s %s' % p for p in ports] + ['    output wire ok_%d' % i for i in range(len(RULES))]
    with open(path, 'w', encoding='utf-8') as f:
        f.write('// props.py 가 만드는 증명용 껍데기: 규칙마다 출력 ok_n 하나\nmodule props (\n%s\n);\n    isa_step dut (%s);\n%s\nendmodule\n' % (
            ',\n'.join(decl), ', '.join('.%s(%s)' % (n, n) for d, r, n in ports),
            '\n'.join('    assign ok_%d = ~(%s) | (%s);' % (i, pre, post) for i, (name, pre, post) in enumerate(RULES))))
    for i, (name, pre, post) in enumerate(RULES):
        r = subprocess.run(capped(300, 'yosys', '-p', 'read_verilog %s %s; hierarchy -top props; proc; flatten; opt; sat -prove ok_%d 1' % (
            SRC, path, i)), capture_output=True, text=True)
        said = 'proved' if 'SAT proof finished - no model found: SUCCESS!' in r.stdout else \
            'refuted' if 'SAT proof finished - model found: FAIL!' in r.stdout else 'NO ANSWER'
        ok = said == ('refuted' if 'must fail' in name else 'proved')
        good &= ok
        print('%-9s %s%s' % (said, name, '' if ok else '   <<<<'), flush=True)
        if said == 'NO ANSWER':
            print((r.stdout + r.stderr)[-1200:])
    print('PROPS ' + ('PASS' if good else 'FAIL'))


if __name__ == '__main__':
    main()
