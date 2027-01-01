#!/usr/bin/env python3
# second_judge.py 가 일부러 망가뜨린 기록을 모두 알아채는지 확인하는 대조 시험
# SPDX-License-Identifier: Apache-2.0
"""usage: second_judge_controls.py DRAW.json FOLDER        (a run on real wires, such as results/draw.json results/wires_1)

Every control damages a copy of 14 protocols in one place and runs second_judge.py on it as a program. It holds if the judge
ends with exit code 1 and FAIL, names the damaged protocol with the expected kind, and no other one.
After them: known answers of CRCs, sweeps over all records, and other readings of the rules.
"""
import copy
import gzip
import json
import os
import random
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import second_judge as J

if len(sys.argv) != 3:
    sys.exit(__doc__)
DRAW, FOLDER = sys.argv[1:]
PROTOCOLS = {p['id']: p for p in json.load(open(DRAW))['protocols']}
RESULTS = {r['id']: r for r in J.read_lines(os.path.join(FOLDER, 'results.jsonl'))}
RECORDS = {r['id']: r for r in J.read_lines(os.path.join(FOLDER, 'records.jsonl.gz'))}
SUMS = ('sum', 'negsum', 'xor')
failed = 0


def report(good, text):
    global failed
    failed += not good
    print('%s %s' % ('ok  ' if good else 'MISS', text), flush=True)


def find(test, slow=0):
    """The first protocol that fits, with slots of at least `slow` ns."""
    for name in RESULTS:
        sheet = PROTOCOLS[name]['sheet']
        if sheet['slot_ns'] >= slow and RESULTS[name]['outcome'] == 'right' and test(sheet):
            return name
    sys.exit('the run holds no protocol for a control')


def has_check(*kinds):
    return lambda s: s['check'] != 'none' and (not kinds or s['check']['kind'] in kinds)


WIRE = find(lambda s: s['code'] == 'edges' and s['check'] != 'none', 5000)
STUFFED = find(lambda s: s['stuff'] != 'none' and 4 <= s['stuff']['after'] <= 6, 2000)
SUMMED = find(lambda s: has_check(*SUMS)(s) and s.get('select', 'none') == 'none', 2000)     # the chip speaks it: not three wires
CRC16 = find(has_check('crc16'), 2000)
TWO = find(lambda s: s['code'] == 'clocked' and s['select'] == 'none', 2000)
THREE = find(lambda s: s['code'] == 'clocked' and s['select'] != 'none', 2000)
LONG = next(i for i, text in enumerate(PROTOCOLS[WIRE]['understand']) if len(set(bytes.fromhex(text))) > 2)
SUBSET = list(dict.fromkeys([WIRE, STUFFED, SUMMED, CRC16, TWO, THREE]
                            + [next(n for n in RESULTS if PROTOCOLS[n]['shape'] == shape) for shape in
                               ('word', 'level', 'toggle', 'halves', 'edges', 'pulse', 'pairs', 'clock2', 'clock3')]))


def write(folder, results, records, started):
    os.makedirs(folder)
    with open(os.path.join(folder, 'started.txt'), 'w') as file:
        file.write('{"rule": "control"}\n' + ''.join('%s 0.0\n' % name for name in started))
    with open(os.path.join(folder, 'results.jsonl'), 'w') as file:
        file.writelines(json.dumps(result) + '\n' for result in results)
    with gzip.open(os.path.join(folder, 'records.jsonl.gz'), 'wt') as file:
        file.writelines(json.dumps(record) + '\n' for record in records)


def run(draw, *folders):
    done = subprocess.run([sys.executable, os.path.join(HERE, 'second_judge.py'), draw] + list(folders),
                          capture_output=True, text=True)
    return done.returncode, done.stdout.strip().split('\n'), done.stderr


def control(text, name, kind, damage):
    """damage(protocol, result, record) changes the copies in place."""
    protocols = {n: copy.deepcopy(PROTOCOLS[n]) for n in SUBSET}
    results = {n: copy.deepcopy(RESULTS[n]) for n in SUBSET}
    records = {n: copy.deepcopy(RECORDS[n]) for n in SUBSET}
    if damage:
        damage(protocols[name], results[name], records[name])
    with tempfile.TemporaryDirectory(dir=HERE) as place:
        draw = os.path.join(place, 'draw.json')
        with open(draw, 'w') as file:
            json.dump({'protocols': list(protocols.values())}, file)
        write(os.path.join(place, 'run'), results.values(), records.values(), SUBSET)
        code, lines, errors = run(draw, os.path.join(place, 'run'))
    found = [line.split() for line in lines[:-1] if not line.startswith('info') and ' info ' not in line]
    if kind is None:
        good = code == 0 and not found and lines[-1].startswith('SECOND_JUDGE PASS')
    else:
        good = (code == 1 and lines[-1].startswith('SECOND_JUDGE FAIL') and {line[0] for line in found} == {name}
                and kind in {line[1] for line in found} and 'JUDGE' not in {line[1] for line in found})
    first = next((line for line in lines if line.startswith('%s %s ' % (name, kind))), lines[-1])
    report(good, '%-62s %s' % (text, first[:110] + errors[-200:]))


# ---------------------------------------------------------------- damages

def shift(part, tell=False):
    def damage(protocol, result, record):
        moves = record['spoken'][3][3]
        moves[len(moves) // 2][0] += part * protocol['sheet']['slot_ns']
        if tell:
            result['speak'][3][2] = J.judge_spoken(protocol['sheet'], bytes.fromhex(protocol['speak'][3]),
                                                   record['spoken'][3], record['pins'])[1]
    return damage


def drop(count):
    def damage(protocol, result, record):
        moves = record['spoken'][2][3]
        del moves[len(moves) // 2:len(moves) // 2 + count]
    return damage


def wrong_check_byte(protocol, result, record):
    """The chip speaks message 1 with the last byte wrong, perfectly in time; the report says that all is well."""
    sheet = protocol['sheet']
    data = J.to_bytes(sheet, bytes.fromhex(protocol['speak'][1]))
    data[-1] ^= 0x10
    record['spoken'][1][3] = [[slot * sheet['slot_ns'], record['pins'][wire], level]
                              for slot, wire, level in J.changes_of(sheet, data)]
    result['speak'][1] = [True, '', 0.0]


def swapped_bytes(protocol, result, record):
    answer = bytearray.fromhex(result['understand'][LONG][1])
    i = next(i for i in range(2, len(answer) - 1) if answer[i] != answer[i + 1])
    answer[i], answer[i + 1] = answer[i + 1], answer[i]
    result['understand'][LONG][1] = answer.hex()


def put(path, value):
    """Sets one field of the learned sheet; value may be a function of the old one."""
    def damage(protocol, result, record):
        at = result['sheet']
        for key in path[:-1]:
            at = at[key]
        at[path[-1]] = value(at[path[-1]]) if callable(value) else value
    return damage


def lesson_entry(change):
    """change(list of [pins, dt], index of a change in the middle of the message, entries per slot)"""
    def damage(protocol, result, record):
        entry = record['heard'][0]
        raw = bytearray.fromhex(entry[3])
        pairs = [[raw[i], raw[i + 1]] for i in range(0, len(raw), 2)]
        moved = [i for i in range(1, len(pairs)) if pairs[i][0] != pairs[i - 1][0]]
        step = 2 ** entry[0] * J.CLOCK_NS
        change(pairs, moved[len(moved) // 2], protocol['sheet']['slot_ns'] / step)
        entry[3] = bytes(value for pair in pairs for value in pair).hex()
    return damage


def lose_entry(pairs, i, slot):
    pairs[i][0] = pairs[i - 1][0]


def late_entry(pairs, i, slot):
    shift = round(0.3 * slot)
    while pairs[i][0] == pairs[i - 1][0] or pairs[i][1] + shift >= 255 or pairs[i + 1][1] < shift:
        i += 1                                                      # the next change with room for the shift
    pairs[i][1] += shift
    pairs[i + 1][1] -= shift


def other_idle(protocol, result, record):
    for entry in record['spoken']:
        entry[0] ^= 1 << record['pins'][0]


def seven(protocol, result, record):
    record['spoken'].pop()
    result['speak'].pop()


def edit(text):
    """One statement over p (protocol), r (result), c (record)."""
    return lambda p, r, c: exec(text, {'p': p, 'r': r, 'c': c})


code, lines, errors = run(DRAW, FOLDER)
report(code == 0 and 'PASS' in lines[-1], '%-62s %s' % ('the untouched data', lines[-1] + errors[-200:]))
control('the untouched subset of %d protocols' % len(SUBSET), None, None, None)

control('spoken: one change moved by 0.3 slots', WIRE, 'SPEAK', shift(0.3))
control('the same, and the report tells that offset but says right', WIRE, 'SPEAK', shift(0.3, True))
control('spoken: one change moved by 0.15 slots', WIRE, 'OFFSET', shift(0.15))
control('spoken: one change dropped', WIRE, 'SPEAK', drop(1))
control('spoken: two changes in a row dropped', WIRE, 'SPEAK', drop(2))
control('spoken: one clock pulse dropped', TWO, 'SPEAK', drop(3))
control('spoken: a wrong check byte, in time', SUMMED, 'SPEAK', wrong_check_byte)
control('spoken: a wrong byte of a CRC of 16 bits, in time', CRC16, 'SPEAK', wrong_check_byte)
control('spoken: the wire rests at the other level', WIRE, 'SPEAK', other_idle)
control('spoken: a message not wholly recorded', WIRE, 'SPEAK', edit("c['spoken'][5][1] = False"))
control('spoken: two messages change places', WIRE, 'SPEAK',
        edit("c['spoken'][0], c['spoken'][1] = c['spoken'][1], c['spoken'][0]"))
control('"right" with seven spoken messages', WIRE, 'SPEAK', seven)
control('report: the largest offset 0.01 too small', WIRE, 'OFFSET', edit("r['speak'][4][2] -= 0.01"))
control('report: two payload bytes swapped', WIRE, 'UNDERSTAND', swapped_bytes)
control('report: a damaged message passes as good', SUMMED, 'UNDERSTAND',
        edit("r['understand'][9][1] = '00' + r['understand'][9][1][2:]"))
control('report: a good message counts as damaged', SUMMED, 'UNDERSTAND',
        edit("r['understand'][2][1] = '01' + r['understand'][2][1][2:]"))
control('report: eleven answers for twelve messages', SUMMED, 'UNDERSTAND', edit("r['understand'].pop()"))
control('report: no answer, but the verdict is true', WIRE, 'UNDERSTAND', edit("r['understand'][7][1] = ''"))
control('report: false for a right answer', WIRE, 'UNDERSTAND', edit("r['understand'][1][0] = False"))
control('three wires: one payload bit wrong in an answer', THREE, 'UNDERSTAND',
        edit("r['understand'][0][1] = r['understand'][0][1][:-1] + '%x' % (int(r['understand'][0][1][-1], 16) ^ 1)"))
control('learned sheet: the order of the bits turned round', WIRE, 'SHEET',
        put(['order'], lambda old: 'lsb' if old == 'msb' else 'msb'))
control('learned sheet: another mask', WIRE, 'SHEET', put(['mask'], lambda old: old ^ 0x40))
control('learned sheet: stuffing one bit later', STUFFED, 'SHEET', put(['stuff', 'after'], lambda old: old + 1))
control('learned sheet: no stuffing', STUFFED, 'SHEET', put(['stuff'], 'none'))
control('learned sheet: the select has the other level', THREE, 'SHEET', put(['select', 'active'], lambda old: 1 - old))
control('learned sheet: the select leaves one slot later', THREE, 'SHEET', put(['select', 'trail'], lambda old: old + 1))
control('learned sheet: the check starts one higher', SUMMED, 'SHEET',
        put(['check', 'start'], lambda old: (old + 1) % 256))
control('learned sheet: the two bytes of the CRC swapped', CRC16, 'SHEET',
        put(['check', 'first'], lambda old: 'low' if old == 'high' else 'high'))
control('learned sheet: slots 1 % too long', WIRE, 'SHEET', put(['slot_ns'], lambda old: old * 1.01))
control('lesson: one change lost', WIRE, 'LESSON', lesson_entry(lose_entry))
control('lesson: one change 0.3 slots late', WIRE, 'LESSON', lesson_entry(late_entry))
control('lesson: the draw holds another payload', WIRE, 'LESSON',
        edit("p['lesson'][r['asked'][0][0]] = '00' + p['lesson'][r['asked'][0][0]][2:]"))
control('lesson: the device spoke slots 2 % longer than drawn', WIRE, 'LESSON', edit("p['sheet']['slot_ns'] /= 1.02"))
control('lesson: two wires swapped', THREE, 'LESSON', edit(
    "c['pins'][1:] = c['pins'][:0:-1]; r['pins'] = r['sheet']['pins'] = c['pins']"))
control('lesson: one message heard five times', WIRE, 'LESSON',
        edit("r['asked'] += [r['asked'][0]] * 4; c['heard'] += [c['heard'][0]] * 4"))
control('report: "wrong" for a protocol without a fault', WIRE, 'OUTCOME', edit("r['outcome'] = 'wrong'"))
control('report: "right" without a learned sheet', WIRE, 'OUTCOME',
        edit("r['sheet'] = None; r['speak'] = []; r['understand'] = []; c['spoken'] = []"))


def told_wrong(protocol, result, record):
    """The chip really speaks one message wrong, and the report says so."""
    shift(0.3, True)(protocol, result, record)
    result['speak'][3][:2] = [False, 'late']
    result['outcome'] = 'wrong'


control('agreement: one message wrong, and the report says "wrong"', WIRE, None, told_wrong)
control('agreement: no sheet, and the report says "not sure"', WIRE, None,
        edit("r['sheet'] = None; r['speak'] = []; r['understand'] = []; c['spoken'] = []; r['outcome'] = 'not sure'"))


# ---------------------------------------------------------------- two folders

def folders(text, first, second, kind, extra=()):
    """The protocol WIRE ends with `first` in one folder and, if not None, with `second` in the next."""
    with tempfile.TemporaryDirectory(dir=HERE) as place:
        names = []
        for number, outcome in enumerate((first, second)):
            if outcome:
                mine = SUBSET if number == 0 else [WIRE]
                results = [dict(RESULTS[n], outcome=outcome) if n == WIRE else RESULTS[n] for n in mine]
                names.append(os.path.join(place, 'run%d' % number))
                write(names[-1], results, [RECORDS[n] for n in mine], mine + list(extra))
        code, lines, _ = run(DRAW, *names)
    found = [line for line in lines if line.startswith('e') and ' info ' not in line]
    good = (code == 0 and not found) if kind is None else (code == 1 and len(found) == 1 and kind in found[0])
    report(good, '%-62s %s' % (text, (found or lines[-1:])[0][:110]))


folders('run again after "bench"', 'bench', 'right', None)
folders('run again after "right"', 'right', 'right', 'run again')
folders('"bench" and not run again', 'bench', None, 'not run again')
folders('started, but no result', 'right', None, 'not in', [next(n for n in PROTOCOLS if n not in SUBSET)])

# ---------------------------------------------------------------- known answers of CRCs, "123456789"

KNOWN = [('SMBUS', 8, 0x07, 0, False, 0, 0xF4), ('MAXIM', 8, 0x31, 0, True, 0, 0xA1),
         ('AUTOSAR', 8, 0x2F, 0xFF, False, 0xFF, 0xDF), ('TECH-3250', 8, 0x1D, 0xFF, True, 0, 0x97),
         ('IBM-3740', 16, 0x1021, 0xFFFF, False, 0, 0x29B1), ('ARC', 16, 0x8005, 0, True, 0, 0xBB3D),
         ('IBM-SDLC', 16, 0x1021, 0xFFFF, True, 0xFFFF, 0x906E), ('A', 16, 0x1021, 0xC6C6, True, 0, 0xBF05),
         ('RIELLO', 16, 0x1021, 0xB2AA, True, 0, 0x63D0), ('GENIBUS', 16, 0x1021, 0xFFFF, False, 0xFFFF, 0xD64E)]
wrong = [name for name, width, poly, init, mirrored, xorout, value in KNOWN
         if J.crc(b'123456789', width, poly, init, mirrored, xorout) != value]
report(not wrong, 'known answers of %d CRCs, two of them with an init that is no palindrome %s' % (len(KNOWN), wrong))

# ---------------------------------------------------------------- all 600 drawn protocols, without a record

count = bad = damaged = quiet = 0
for protocol in PROTOCOLS.values():
    sheet = protocol['sheet']
    for text in protocol['lesson'] + protocol['speak'] + protocol['understand']:
        changes = J.changes_of(sheet, J.to_bytes(sheet, bytes.fromhex(text)))
        count += 1
        bad += J.read_signal(sheet, changes) != bytes.fromhex(text)
        if sheet['code'] != 'clocked':
            quiet = max(quiet, max(b[0] - a[0] for a, b in zip(changes, changes[1:])))
    for text, bit in protocol['damaged']:
        try:
            J.read_signal(sheet, J.changes_of(sheet, J.to_bytes(sheet, bytes.fromhex(text), bit)))
        except J.Bad as error:
            damaged += str(error).startswith('check')
report(not bad and damaged == sum(len(p['damaged']) for p in PROTOCOLS.values()) and quiet <= J.REST,
       '%d drawn messages made and read back, %d wrong; %d damaged ones found; longest level %d slots'
       % (count, bad, damaged, quiet))

# ---------------------------------------------------------------- sweeps over all records

rng = random.Random(2027)
tries = missed = 0
for name, record in RECORDS.items():                     # one random change of every spoken message moved by 0.3 slots
    protocol = PROTOCOLS[name]
    for text, entry in zip(protocol['speak'], record['spoken']):
        for part in (-0.3, 0.3):
            other = copy.deepcopy(entry)
            other[3][rng.randrange(len(other[3]))][0] += part * protocol['sheet']['slot_ns']
            faults, _ = J.judge_spoken(protocol['sheet'], bytes.fromhex(text), other, record['pins'])
            # the signal has its own offset, up to 0.16 slots, so 0.3 can leave 0.14: then the offset tells
            tries += 1
            old = J.judge_spoken(protocol['sheet'], bytes.fromhex(text), entry, record['pins'])[1]
            new = J.judge_spoken(protocol['sheet'], bytes.fromhex(text), other, record['pins'])[1]
            missed += not faults and abs(new - old) <= J.OFFSET_TOL
report(not missed, 'sweep: %d spoken messages with one change moved by 0.3 slots, %d not noticed' % (tries, missed))

tries = missed = 0
for name, record in RECORDS.items():                     # one random change of every lesson record lost
    protocol, asked = PROTOCOLS[name], RESULTS[name]['asked']
    for (number, _, _), entry in zip(asked, record['heard']):
        raw = bytearray.fromhex(entry[3])
        moved = [i for i in range(2, len(raw), 2) if raw[i] != raw[i - 2]]
        # two wires that change in one instant may come 100 ns apart (rules 5.3): to lose the time between them
        # is no damage, so a change that another wire follows at once is not taken
        tick = 2 ** entry[0]
        alone = [i for i, after in zip(moved, moved[1:])
                 if after > i + 2 or (raw[after + 1] * tick + 1) * J.CLOCK_NS > J.SKEW_NS + tick * J.CLOCK_NS]
        for i in rng.sample(alone, 5):
            other = bytearray(raw)
            other[i] = other[i - 2]
            fault = J.judge_lesson(protocol['sheet'], protocol['jitter'], bytes.fromhex(protocol['lesson'][number]),
                                   entry[:3] + [other.hex()], record['pins'])[0]
            tries += 1
            missed += fault is None
report(not missed, 'sweep: %d times one change lost in a lesson record, %d not noticed' % (tries, missed))


def variants(sheet):
    """Sheets that differ from the given one in one field."""
    def other(**fields):
        return dict(copy.deepcopy(sheet), **fields)
    yield 'idle', other(idle=1 - sheet['idle'])
    yield 'mask', other(mask=sheet['mask'] ^ 1 << rng.randrange(8))
    yield 'order', other(order='lsb' if sheet['order'] == 'msb' else 'msb')
    if sheet['check'] != 'none' or sheet['length'] != 'rest':    # without a check `rest` and `payload` are the same
        yield 'length', other(length={'none': 'rest', 'rest': 'payload', 'payload': 'none'}[sheet['length']])
    yield 'head', other(head=sheet['head'] + [0])
    if sheet['code'] != 'pairs':
        yield 'parity', other(parity={'none': 'even', 'even': 'odd', 'odd': 'none'}[sheet['parity']])
    for field in ('one', 'on'):
        if sheet.get(field) in (0, 1):
            yield field, other(**{field: 1 - sheet[field]})
    if sheet['code'] == 'halves':
        yield 'one', other(one=sheet['one'][::-1])
    if sheet['code'] == 'word':
        yield 'stop', other(stop=3 - sheet['stop'])
    elif sheet['code'] != 'clocked':
        yield 'tail', other(tail=sheet['tail'] + 1)
        if sheet['start']:
            yield 'start', other(start=sheet['start'][:-1] + [sheet['start'][-1] + 1])
    if sheet['code'] == 'pulse':
        yield 'zero', other(zero=[sheet['zero'][0], sheet['zero'][1] + 1])
    if sheet['stuff'] != 'none':
        yield 'after', other(stuff=dict(sheet['stuff'], after=sheet['stuff']['after'] + 1))
        yield 'of', other(stuff=dict(sheet['stuff'], of='ones' if sheet['stuff']['of'] == 'equal' else 'equal'))
    if sheet['code'] == 'clocked':
        yield 'clock idle', other(clock=dict(sheet['clock'], idle=1 - sheet['clock']['idle']))
        yield 'clock edge', other(clock=dict(sheet['clock'], edge='late' if sheet['clock']['edge'] == 'early' else 'early'))
        if sheet['select'] != 'none':
            yield 'lead', other(select=dict(sheet['select'], lead=sheet['select']['lead'] + 1))
    check = sheet['check']
    if check != 'none':
        yield 'cover', other(check=dict(check, cover='all' if check['cover'] == 'payload' else 'payload'))
        for field in ('start', 'init', 'xorout', 'poly'):
            if field in check:
                yield field, other(check=dict(check, **{field: check[field] ^ 1 << rng.randrange(1, 8)}))
        if 'mirror' in check:
            yield 'mirror', other(check=dict(check, mirror=not check['mirror']))
        if 'first' in check:
            yield 'first', other(check=dict(check, first='low' if check['first'] == 'high' else 'high'))


tries, same = 0, {}
for name in RESULTS:
    sheet = PROTOCOLS[name]['sheet']
    for field, changed in variants(sheet):
        tries += 1
        if J.judge_sheet(sheet, changed, name) is None:
            same.setdefault(field, []).append(name)
# cover can be the same signal: with a length of `none`, the fixed head can go into the start value, or there is none
real = {field: [n for n in names if not (field == 'cover' and PROTOCOLS[n]['sheet']['length'] == 'none'
                                         and not any(PROTOCOLS[n]['sheet']['head']))] for field, names in same.items()}
report(not any(real.values()), 'sweep: %d sheets with one field changed; the same signal for %s, all without head and length'
       % (tries, same) if not any(real.values()) else 'sweep over sheets, not noticed: %s' % real)

# ---------------------------------------------------------------- other readings of the rules

to_bits, to_bytes, crc = J.to_bits, J.to_bytes, J.crc


def put_in_not_counted(sheet, data):
    """An inserted bit does not count as the first bit of the next run."""
    if sheet['stuff'] == 'none':
        return to_bits(sheet, data)
    after, ones, out, last, run = sheet['stuff']['after'], sheet['stuff']['of'] == 'ones', [], None, 0
    for bit in (bit for byte in data for bit in J.byte_bits(sheet, byte)):
        run = run + 1 if bit == last else 1
        last = bit
        out.append(bit)
        if run == after and (bit or not ones):
            out.append(1 - bit)
            last, run = None, 0
    return out


def no_bit_at_the_end(sheet, data):
    """A message that ends on a full run gets no extra bit."""
    bits = to_bits(sheet, data)
    try:
        J.from_bits(sheet, bits[:-1])
    except J.Bad as error:
        if str(error).startswith('no extra bit'):
            return bits[:-1]
    return bits


def check_before_mask(sheet, payload, turned=None):
    data, size = to_bytes(sheet, payload, turned), J.check_size(sheet['check'])
    before = data[:len(data) - size - len(payload)]
    return data[:len(data) - size] + J.check_bytes(sheet['check'], before, payload)


def rest_without_check(sheet, payload, turned=None):
    if sheet['length'] != 'rest':
        return to_bytes(sheet, payload, turned)
    return to_bytes(dict(sheet, length='payload'), payload, turned)


READINGS = [
    ('the rules as read by second_judge.py', {}),
    ('an inserted bit does not count in the next run', {'to_bits': put_in_not_counted}),
    ('no extra bit at the end of a message', {'to_bits': no_bit_at_the_end}),
    ('the check is taken before the mask', {'to_bytes': check_before_mask}),
    ('`rest` leaves the check out', {'to_bytes': rest_without_check}),
    ('with `mirror`, `init` is given mirrored',
     {'crc': lambda d, w, p, i, m, x: crc(d, w, p, J.mirror(i, w) if m else i, m, x)}),
    ('with `mirror`, `xorout` comes before the mirroring',
     {'crc': lambda d, w, p, i, m, x: crc(d, w, p, i, m, J.mirror(x, w) if m else x)})]
for text, other in READINGS:
    for field, function in other.items():
        setattr(J, field, function)
    against = set()
    for name, record in RECORDS.items():
        protocol = PROTOCOLS[name]
        for (number, _, _), entry in zip(RESULTS[name]['asked'], record['heard']):
            gaps, silence = J.heard_changes(entry, record['pins'], J.rest_levels(protocol['sheet']))
            changes, _ = J.place(gaps, protocol['sheet']['slot_ns'], protocol['jitter'])
            ideal = J.changes_of(protocol['sheet'], J.to_bytes(protocol['sheet'],
                                                               bytes.fromhex(protocol['lesson'][number])))
            if silence > 16.5 * protocol['sheet']['slot_ns'] and changes != ideal:
                against.add(name)
    J.to_bits, J.to_bytes, J.crc = to_bits, to_bytes, crc
    report(bool(against) == bool(other), 'reading: %-52s contradicts the device in %d of %d protocols'
           % (text, len(against), len(RECORDS)))

print('SECOND_JUDGE_CONTROLS %s, %d missed' % ('FAIL' if failed else 'PASS', failed))
sys.exit(bool(failed))
