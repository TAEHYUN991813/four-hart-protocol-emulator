#!/usr/bin/env python3
# late flag 를 끝에서 읽지 않는 칩 전체 시험에 @no_late_at_end 를 더한 시험 사본을 만드는 도구
"""usage: add_read.py <copy of the repository> <ci_shards runs list> <jobs.tsv to write>
Adds @no_late_at_end (test/late_check.py) to every @cocotb.test of the copy that carries none of the three
decorators and whose run simulates the whole chip (its make arguments name no block Makefile). Nothing else changes.
jobs.tsv: module, make arguments, test."""
import ast, os, re, sys, glob
R, runs, out = sys.argv[1:4]; T = os.path.join(R, 'test'); args = {}
for l in open(runs, encoding='utf8'):
    n, a = l.rstrip('\n').split('\t')[:2]; args.setdefault(n.split('.')[0], a.replace('make -B NODUMP=1 ', ''))
jobs = []; unit = 0
for p in sorted(glob.glob(T + '/test*.py')):
    m = os.path.basename(p)[:-3]; s = open(p, encoding='utf8').read(); L = s.split('\n'); add = []
    for n in ast.parse(s).body:
        if not isinstance(n, ast.AsyncFunctionDef): continue
        d = [ast.unparse(x) for x in n.decorator_list]
        if not any('cocotb.test' in x for x in d) or any(k in x for x in d for k in ('no_late_at_end', 'late_only_by_wait', 'late_on_purpose')): continue
        a = args.get(m, '')
        if re.search(r'-f Makefile\.\w+', a): unit += 1; continue
        add.append(n.lineno); jobs.append((m, a, n.name))   # n.lineno: the line of 'async def'; the decorator goes just above it, below @cocotb.test
    if not add: continue
    for k in sorted(add, reverse=True): L.insert(k - 1, '@no_late_at_end')
    if not re.search(r'^from late_check import .*\bno_late_at_end\b', s, re.M):
        i = next(i for i, l in enumerate(L) if re.match(r'(import|from) cocotb', l)); L.insert(i, 'from late_check import no_late_at_end')
    t = '\n'.join(L); ast.parse(t); open(p, 'w', encoding='utf8').write(t)
open(out, 'w').write(''.join('\t'.join(j) + '\n' for j in jobs)); print('ADDED', len(jobs), 'tests in', len({j[0] for j in jobs}), 'modules; left alone: tests of one block', unit)
