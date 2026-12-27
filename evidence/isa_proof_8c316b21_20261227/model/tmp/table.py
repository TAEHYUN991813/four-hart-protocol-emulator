# notes.md 의 명령어 표(번호, 비트 배치, 단어 수)를 모델의 해독 결과와 65,536 개 단어 전부에서 대조하는 점검
"""python3 -B table.py : the table of notes.md, typed by hand, against the outputs form and defined of isa_step.v."""
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, BASE)
from isa_check import BEFORE, WORLD, Model                                       # noqa: E402

rows, bad = {}, 0
for line in open(os.path.join(BASE, 'notes.md'), encoding='utf-8'):
    m = re.match(r'\| (\d+) \| (.*?) \| (.*?) \| ([\d,]+) \| (.*?) \| ?(.*?) ?\|$', line.replace('\\|', '/'))
    if m:
        rows[int(m.group(1))] = (m.group(2), re.findall(r'`([01a-zA-Z ]{19})`', m.group(3)), int(m.group(4).replace(',', '')))
layouts = []
for form, (name, words, count) in rows.items():
    for x in words:
        x = x.replace(' ', '')
        assert len(x) == 16, (form, x)
        layouts.append((form, int(re.sub('[a-zA-Z]', '0', re.sub('[01]', '1', x)), 2), int(re.sub('[a-zA-Z]', '0', x), 2)))

model = Model(os.path.join(BASE, 'isa_step.v'))
names = [n for n, w in model.ins]
values = {n: 0 for n in names}
values.update({'s_' + k: v for k, v in BEFORE.items() if 's_' + k in names})
values.update({'w_' + k: v for k, v in WORLD.items() if 'w_' + k in names})
word = [n for n in names if n[:2] not in ('s_', 'w_')]
assert word == ['instr'], word
seen = {}
for w in range(65536):
    values['instr'] = w
    out = model.step(values)
    hits = [f for f, mask, val in layouts if w & mask == val]
    if w in (0xF0E8, 0xF0E9):
        hits.remove(102)                                # the row says "but 0xF0E8 and 0xF0E9"
    want = hits[0] if len(hits) == 1 else 0 if not hits else -1
    got = out['form'] if out['defined'] else 0
    seen[got] = seen.get(got, 0) + 1
    if want != got:
        bad += 1
        if bad < 10:
            print('%04X: table %s, model %s' % (w, hits, got))
model.close()
for form, (name, words, count) in rows.items():
    if seen.get(form, 0) != count:
        bad += 1
        print('form %d %s: the table says %d words, the model has %d' % (form, name, count, seen.get(form, 0)))
print('TABLE %s: %d rows, %d words claimed, %d not claimed' % ('PASS' if not bad else 'FAIL', len(rows), sum(r[2] for r in rows.values()), seen.get(0, 0)))
