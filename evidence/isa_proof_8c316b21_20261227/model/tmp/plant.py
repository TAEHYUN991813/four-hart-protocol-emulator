# isa_step.v 에 결함을 하나씩 심어 isa_check.py 의 사례가 알아채는지 보는 도구
"""Plants one fault at a time in a copy of isa_step.v and runs the cases on it until the first case notices.
    taskset -c 1 nice -n 19 python3 plant.py [first [last]]
Faults: an operator, a constant, a bit index of the instruction word, a missing label of a case item.
The casez rows of the decoder are left out: cases_6_words.py compares all 65,536 words with the manual's layouts."""
import os
import re
import subprocess
import sys

sys.dont_write_bytecode = True
TMP = os.path.dirname(os.path.abspath(__file__))
HERE = os.path.dirname(TMP)
sys.path.insert(0, HERE)
import isa_check                                                                 # noqa: E402

SWAP = {'==': '!=', '!=': '==', '<=': '<', '>=': '>', '<<': '>>', '>>': '<<', '&': '|', '|': '&', '^': '|', '~': '', '+': '-',
        '-': '+', '<': '<=', '>': '>='}
TOKEN = re.compile(r"\d+'[bdh][0-9a-fA-F_]+|instr\[\d+(?::\d+)?\]|==|!=|<=|>=|<<|>>|[&|^~+\-]|(?<= )[<>](?= )")


def mutants(text):
    start = text.index('assign defined')
    pos = start
    for line in text[start:].split('\n'):
        code = line.split('//')[0]
        if 'for (' in code:                    # a fault in a loop header can make Icarus unroll without end
            pos += len(line) + 1
            continue
        for m in TOKEN.finditer(code):
            t = m.group(0)
            if '[' in code[max(0, m.start() - 12):m.start()] and ':' in code[m.end():m.end() + 6] and t in '+-':
                continue
            if t in SWAP:
                n = SWAP[t]
            elif t.startswith('instr['):
                hi, lo = (re.findall(r'\d+', t) + re.findall(r'\d+', t))[:2] if ':' not in t else re.findall(r'\d+', t)
                d = 1 if int(hi) < 15 else -1
                n = 'instr[%d]' % (int(hi) + d) if ':' not in t else 'instr[%d:%d]' % (int(hi) + d, int(lo) + d)
            else:
                size, base, val = re.match(r"(\d+)'([bdh])(\w+)", t).groups()
                num = int(val.replace('_', ''), {'b': 2, 'd': 10, 'h': 16}[base]) ^ 1
                n = "%s'd%d" % (size, num)
            yield pos + m.start(), pos + m.end(), n, line.strip()[:110]
        labels = re.match(r'(\s*)((?:F_\w+, )+F_\w+):', code)
        if labels:
            names = labels.group(2).split(', ')
            for x in names:
                rest = ', '.join(y for y in names if y != x)
                yield pos + labels.start(2), pos + labels.end(2), rest, '(without %s) ' % x + line.strip()[:90]
        pos += len(line) + 1


class Caught(Exception):
    pass


class Quick(isa_check.Check):
    def fail(self, name, text):
        raise Caught(name)


def same_function(path):
    """Yosys proves that the planted file has the same outputs for every input: then no case can notice the fault."""
    r = subprocess.run(isa_check.capped(300, 'yosys', '-p', 'read_verilog %s; rename isa_step gold; read_verilog %s; rename isa_step gate; '
                       'proc; miter -equiv -flatten gold gate both; hierarchy -top both; opt; sat -prove trigger 0 both' % (
                           os.path.join(HERE, 'isa_step.v'), path)), capture_output=True, text=True)
    return 'no model found: SUCCESS!' in r.stdout, 'model found: FAIL!' in r.stdout


def main():
    first, last = (list(map(int, sys.argv[1:3])) + [0, 10 ** 9][len(sys.argv) - 1:])[:2]
    text = open(os.path.join(HERE, 'isa_step.v'), encoding='utf-8').read()
    names = isa_check.form_names(os.path.join(HERE, 'isa_step.v'))
    groups = sorted(f[:-3] for f in os.listdir(HERE) if re.match(r'cases_\d+_\w+\.py$', f))
    path = os.path.join(TMP, 'planted.v')
    n = caught = broken = same = 0
    left = []
    for i, (a, b, new, line) in enumerate(mutants(text)):
        if not first <= i < last:
            continue
        with open(path, 'w', encoding='utf-8') as f:
            f.write(text[:a] + new + text[b:])
        try:
            m = isa_check.Model(path)
        except Exception:
            broken += 1
            continue
        n += 1
        ck = Quick(m)
        try:
            for g in groups:
                __import__(g).cases(ck)
            if len(ck.forms) != len(names) - 1:
                raise Caught('a form never ended')
            what = '%d: %r -> %r in  %s' % (i, text[a:b], new, line)
            proved, refuted = same_function(path)
            if proved:
                same += 1
            else:
                left.append(what)
            print('NO EFFECT, proved' if proved else 'NOT NOTICED' if refuted else 'NOT NOTICED, no proof', what, flush=True)
        except (Caught, RuntimeError, IndexError, KeyError):
            caught += 1
        m.close()                              # the end of its input ends vvp; its time limit ends one that hangs
    print('PLANTED %d, noticed %d, without effect %d, not noticed %d (and %d that do not compile)' % (n, caught, same, len(left), broken))


if __name__ == '__main__':
    main()
