# notes.md 의 표와 본문, 모델과 시험 파일이 인용한 설명서 줄 번호가 맞는 줄을 가리키는지 보여 주는 점검 도구
"""python3 cites.py table        for each row of the table of forms: cited lines that do not name the instruction
python3 cites.py <file> ...     every cited line of the files with its beginning"""
import os
import re
import sys

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOC = {k: open(os.path.join(BASE, 'read', f), encoding='utf-8').read().split('\n') for k, f in
       dict(A='architecture.md', I='isa3.md', T='tickgen.md', D='dly.md', P='petime.md', O='overview.md', B='pblock.md').items()}
REF = re.compile(r'\b([AITDPOB])(\d{1,3})\b(?: to [AITDPOB]?(\d{1,3}))?')


def text(k, n):
    return DOC[k][int(n) - 1]


if sys.argv[1] == 'table':
    for row in open(os.path.join(BASE, 'notes.md'), encoding='utf-8'):
        m = re.match(r'\| (\d+) \| (.*?) \| .* \| [\d,]+ \| (.*?) \| ?(.*?) ?\|$', row.replace('\\|', '/'))
        if not m:
            continue
        name = re.search(r'`(\w+)', m.group(2))
        name = name.group(1) if name else 'nothing'
        odd = []
        for k, a, b in REF.findall(m.group(3)):
            lines = [text(k, n) for n in range(int(a), int(b or a) + 1)]
            if not any(re.search(r'\b%s\b' % name, x) for x in lines):
                odd.append('%s%s' % (k, a) + ('..' + b if b else ''))
        print('%3s %-9s %s' % (m.group(1), name, ' '.join(odd) or 'all name it'))
else:
    seen = {}
    for f in sys.argv[1:]:
        for n, line in enumerate(open(os.path.join(BASE, f), encoding='utf-8'), 1):
            for k, a, b in REF.findall(line):
                seen.setdefault((k, int(a)), []).append(n)
    for (k, a), where in sorted(seen.items()):
        print('%s%d (%s): %s' % (k, a, where[0], text(k, a)[:110]))
