#!/usr/bin/env python3
# 실제 전선의 기록(수업, 말하기, 알아듣기, 배운 시트)을 rules.md 만 보고 따로 판정하는 둘째 판정기
# SPDX-License-Identifier: Apache-2.0
"""usage: second_judge.py DRAW.json FOLDER [FOLDER ...]

A second judge for the runs on real wires. The judge of device.py serves the simulation, the wires and replay.py, so a mistake
in it would show nowhere. This one was written from rules.md and docs/capture.md alone, by an AI agent that had not seen
another file of this folder, and before the main run. It imports nothing of this project.

For each protocol it decodes what the device said in the lesson and what the chip said afterwards, measures how far each change
is from its place, checks the answers of the chip, and compares the signal of the learned sheet with that of the drawn one.
One line for each finding:
  e0001 KIND text        counts as a disagreement with the report of the run
  e0001 info KIND text   does not count (the report says the same, or the rules ask nothing)
Kinds: FILES LESSON SPEAK OFFSET UNDERSTAND SHEET OUTCOME JUDGE
The last line is SECOND_JUDGE PASS or FAIL; exit code 0 or 1. second_judge_controls.py damages the records on purpose.

rules.md leaves two things open; the records decide them. While the select leads and trails, the data wire is idle. In a
damaged message, bit 0 is the highest bit of the first byte.
"""
import gzip
import json
import multiprocessing
import os
import random
import sys
from collections import Counter
from fractions import Fraction

CLOCK_NS = 20.0          # one clock of the recorder
SKEW_NS = 100.0          # rules 5.3: changes of one instant can come this far apart
CRYSTAL = 0.0005         # the clocks of the two boards, generous
LIMIT = 0.25             # rules 6: largest distance of a spoken change from its place, in slots
SLOT_TOL = 0.005         # slot length of the learned sheet
OFFSET_TOL = 0.001       # own largest offset against the reported one, in slots
REST = 16                # rules 3: no level is kept longer inside a message, in slots
WORKERS = 6


class Bad(Exception):
    """The signal, the sheet or a file does not follow the rules."""


# ---------------------------------------------------------------- rules 1: payload -> bytes

def mirror(value, width):
    return int(format(value, '0%db' % width)[::-1], 2)


def crc(data, width, poly, init, mirrored, xorout):
    top, full = 1 << (width - 1), (1 << width) - 1
    reg = init
    for byte in data:
        if mirrored:
            byte = mirror(byte, 8)
        reg ^= byte << (width - 8)
        for _ in range(8):
            reg = ((reg << 1) ^ poly if reg & top else reg << 1) & full
    if mirrored:
        reg = mirror(reg, width)
    return reg ^ xorout


def check_size(check):
    if check == 'none':
        return 0
    return 2 if check['kind'] == 'crc16' else 1


def check_bytes(check, before, payload):
    """before: head and length; payload: as sent, after the mask."""
    if check == 'none':
        return []
    data = list(payload) if check['cover'] == 'payload' else list(before) + list(payload)
    kind = check['kind']
    if kind == 'sum':
        return [(check['start'] + sum(data)) % 256]
    if kind == 'negsum':
        return [-(check['start'] + sum(data)) % 256]
    if kind == 'xor':
        value = check['start']
        for byte in data:
            value ^= byte
        return [value]
    if kind == 'crc8':
        return [crc(data, 8, check['poly'], check['init'], check['mirror'], check['xorout'])]
    if kind == 'crc16':
        value = crc(data, 16, check['poly'], check['init'], check['mirror'], check['xorout'])
        both = [value >> 8, value & 255]
        return both if check['first'] == 'high' else both[::-1]
    raise Bad('unknown check %r' % kind)


def to_bytes(sheet, payload, turned=None):
    """turned: number of a payload bit, high bit of the first byte = 0, turned over after the check."""
    sent = [byte ^ sheet['mask'] for byte in payload]
    before = list(sheet['head'])
    size = check_size(sheet['check'])
    if sheet['length'] == 'payload':
        before.append(len(payload))
    elif sheet['length'] == 'rest':
        before.append(len(payload) + size)
    elif sheet['length'] != 'none':
        raise Bad('unknown length %r' % sheet['length'])
    check = check_bytes(sheet['check'], before, sent)
    if turned is not None:
        sent[turned // 8] ^= 0x80 >> (turned % 8)
    return before + sent + check


def from_bytes(sheet, data):
    """The payload, or Bad with the reason."""
    head = list(sheet['head'])
    size = check_size(sheet['check'])
    if data[:len(head)] != head:
        raise Bad('head is %s' % bytes(data[:len(head)]).hex())
    at = len(head)
    if sheet['length'] != 'none':
        if len(data) <= at:
            raise Bad('no length byte')
        rest = len(data) - at - 1
        told = data[at]
        at += 1
        if told != (rest if sheet['length'] == 'rest' else rest - size):
            raise Bad('length byte %d, but %d bytes follow' % (told, rest))
    sent = data[at:len(data) - size]
    if not 1 <= len(sent) <= 10 or len(data) - size < at:
        raise Bad('payload of %d bytes' % (len(data) - size - at))
    want = check_bytes(sheet['check'], data[:at], sent)
    if want != data[len(data) - size:]:
        raise Bad('check: %s on the wire, %s is right'
                  % (bytes(data[len(data) - size:]).hex(), bytes(want).hex()))
    return bytes(byte ^ sheet['mask'] for byte in sent)


# ---------------------------------------------------------------- rules 2: bytes -> bits

def byte_bits(sheet, byte):
    bits = [byte >> i & 1 for i in (range(8) if sheet['order'] == 'lsb' else range(7, -1, -1))]
    if sheet['parity'] != 'none':
        bits.append(sum(bits) % 2 ^ (sheet['parity'] == 'odd'))
    return bits


def to_bits(sheet, data):
    bits = [bit for byte in data for bit in byte_bits(sheet, byte)]
    stuff = sheet['stuff']
    if stuff == 'none':
        return bits
    after, ones = stuff['after'], stuff['of'] == 'ones'
    out, last, run = [], None, 0
    for bit in bits:
        run = run + 1 if bit == last else 1
        last = bit
        out.append(bit)
        if run == after and (bit == 1 or not ones):
            last, run = 1 - bit, 1
            out.append(last)
    return out


def from_bits(sheet, bits):
    stuff = sheet['stuff']
    if stuff != 'none':
        kept, i = [], 0
        level, count = None, 0
        while i < len(bits):
            count = count + 1 if bits[i] == level else 1
            level = bits[i]
            kept.append(level)
            i += 1
            if count == stuff['after'] and (stuff['of'] == 'equal' or level == 1):
                if i == len(bits):
                    raise Bad('no extra bit after the last full run')
                if bits[i] == level:
                    raise Bad('run longer than %d at bit %d' % (stuff['after'], i))
                level, count = bits[i], 1
                i += 1
        bits = kept
    wide = 8 if sheet['parity'] == 'none' else 9
    if not bits or len(bits) % wide:
        raise Bad('%d bits are no whole number of bytes' % len(bits))
    data = []
    for i in range(0, len(bits), wide):
        group = bits[i:i + wide]
        if wide == 9 and sum(group) % 2 != (sheet['parity'] == 'odd'):
            raise Bad('parity of byte %d' % (i // wide))
        eight = group[:8] if sheet['order'] == 'msb' else group[7::-1]
        data.append(int(''.join(map(str, eight)), 2))
    return data


# ---------------------------------------------------------------- rules 3: bits -> wires

def rest_levels(sheet):
    levels = [sheet['idle']]
    if sheet['code'] == 'clocked':
        levels.append(sheet['clock']['idle'])
        if sheet['select'] != 'none':
            levels.append(1 - sheet['select']['active'])
    return levels


def to_slots(sheet, data):
    """One list of levels per wire, one level per slot."""
    idle, code = sheet['idle'], sheet['code']
    active = 1 - idle
    wire = []
    if code == 'word':
        one = sheet['one']
        for byte in data:
            wire.append(active)
            wire += [one if bit else 1 - one for bit in byte_bits(sheet, byte)]
            wire += [idle] * sheet['stop']
        return [wire]
    bits = to_bits(sheet, data)
    if code == 'clocked':
        one = sheet['one']
        for bit in bits:
            wire += [one if bit else 1 - one] * 2
        rest = sheet['clock']['idle']
        clock = [rest, 1 - rest] if sheet['clock']['edge'] == 'late' else [1 - rest, rest]
        clock = clock * len(bits)
        if sheet['select'] == 'none':
            return [wire, clock]
        lead, trail = sheet['select']['lead'], sheet['select']['trail']
        return [[idle] * lead + wire + [idle] * trail,
                [rest] * lead + clock + [rest] * trail,
                [sheet['select']['active']] * (lead + len(wire) + trail)]
    for i, run in enumerate(sheet['start']):
        wire += [idle if i % 2 else active] * run
    if code == 'level':
        wire += [sheet['one'] if bit else 1 - sheet['one'] for bit in bits]
    elif code == 'toggle':
        level = idle
        for bit in bits:
            level ^= bit == sheet['on']
            wire.append(level)
    elif code == 'halves':
        first, second = int(sheet['one'][0]), int(sheet['one'][1])
        for bit in bits:
            wire += [first, second] if bit else [second, first]
    elif code == 'edges':
        level = idle
        for bit in bits:
            level ^= 1
            wire.append(level)
            level ^= bit == sheet['on']
            wire.append(level)
    elif code == 'pulse':
        for bit in bits:
            a, b = sheet['one'] if bit else sheet['zero']
            wire += [active] * a + [idle] * b
    elif code == 'pairs':
        if len(bits) % 2:
            raise Bad('pairs with an odd number of bits')
        for i in range(0, len(bits), 2):
            four = [idle] * 4
            four[2 * bits[i] + bits[i + 1]] = active
            wire += four
    else:
        raise Bad('unknown code %r' % code)
    return [wire + [active] * sheet['tail']]


def changes_of(sheet, data):
    """[(slot, wire, new level)] in the order of time, the first change at slot 0."""
    out = []
    for number, (levels, rest) in enumerate(zip(to_slots(sheet, data), rest_levels(sheet))):
        before = rest
        for slot, level in enumerate(levels + [rest]):
            if level != before:
                out.append((slot, number, level))
                before = level
    out.sort()
    return [(slot - out[0][0], number, level) for slot, number, level in out]


def read_signal(sheet, changes):
    """Takes the wires apart, slot by slot. changes: [(slot, wire, new level)], the first at slot 0."""
    rest = rest_levels(sheet)
    last = max(slot for slot, _, _ in changes)
    wires = []
    for number, level in enumerate(rest):
        mine = {}
        for slot, which, new in changes:
            if which == number:
                if slot in mine:
                    raise Bad('two changes of one wire in slot %d' % slot)
                mine[slot] = new
        levels = []
        for slot in range(last + 1):
            if slot in mine:
                if mine[slot] == level:
                    raise Bad('a change to the level that the wire had, slot %d' % slot)
                level = mine[slot]
            levels.append(level)
        if level != rest[number]:
            raise Bad('wire %d does not end at its idle level' % number)
        wires.append(levels)
    if sheet['code'] == 'clocked':
        return from_bytes(sheet, from_bits(sheet, clocked_bits(sheet, wires, rest)))
    line, idle = wires[0], sheet['idle']
    line += [idle] * 24                                  # the silence after the message
    active = 1 - idle
    if sheet['code'] == 'word':
        return from_bytes(sheet, word_bytes(sheet, line, active))
    at = 0
    for i, run in enumerate(sheet['start']):
        if line[at:at + run] != [idle if i % 2 else active] * run:
            raise Bad('start pattern, run %d' % i)
        at += run
    return from_bytes(sheet, from_bits(sheet, line_bits(sheet, line, at, last, active)))


def word_bytes(sheet, line, active):
    data, at = [], 0
    count = 8 if sheet['parity'] == 'none' else 9
    plain = dict(sheet, stuff='none')
    while line[at] == active:
        bits = [int(level == sheet['one']) for level in line[at + 1:at + 1 + count]]
        at += 1 + count
        if active in line[at:at + sheet['stop']]:
            raise Bad('stop of word %d' % len(data))
        at += sheet['stop']
        data += from_bits(plain, bits)
    if active in line[at:]:
        raise Bad('a pause between two words')
    return data


def line_bits(sheet, line, at, last, active):
    """at: the first slot after the start pattern; last: the slot of the last change."""
    code, tail, bits = sheet['code'], sheet['tail'], []
    if code == 'pulse':
        by_shape = {tuple(sheet['zero']): 0, tuple(sheet['one']): 1}
        by_high = {sheet['zero'][0]: 0, sheet['one'][0]: 1}
        while at < last:
            high = low = 0
            while line[at + high] == active:
                high += 1
            at += high
            if at == last:                               # the last active run of the message
                if tail:
                    if high != tail:
                        raise Bad('tail of %d slots' % high)
                elif high in by_high:
                    bits.append(by_high[high])
                else:
                    raise Bad('pulse of %d slots' % high)
                return bits
            while line[at + low] != active:
                low += 1
            at += low
            if (high, low) not in by_shape:
                raise Bad('pulse of %d and %d slots' % (high, low))
            bits.append(by_shape[high, low])
        raise Bad('no last pulse')
    if code == 'pairs':
        end = last - tail
        while at < end:
            four = line[at:at + 4]
            if four.count(active) != 1:
                raise Bad('pair at slot %d has %d active slots' % (at, four.count(active)))
            k = four.index(active)
            bits += [k >> 1, k & 1]
            at += 4
        if tail and (at != end or line[at:at + tail] != [active] * tail):
            raise Bad('tail')
        return bits
    end = last - tail                                    # the tail ends with the last change
    if tail < 1 or line[end:last] != [active] * tail:
        raise Bad('tail')
    step = 1 if code in ('level', 'toggle') else 2
    if end <= at or (end - at) % step:
        raise Bad('%d slots between start and tail' % (end - at))
    for slot in range(at, end, step):
        before, now = line[slot - 1] if slot else 1 - active, line[slot]
        if code == 'level':
            bits.append(int(now == sheet['one']))
        elif code == 'toggle':
            bits.append(sheet['on'] if now != before else 1 - sheet['on'])
        elif code == 'halves':
            pair = '%d%d' % (now, line[slot + 1])
            if pair not in ('01', '10'):
                raise Bad('no change in the middle of the bit at slot %d' % slot)
            bits.append(int(pair == sheet['one']))
        elif code == 'edges':
            if now == before:
                raise Bad('no change at the start of the bit at slot %d' % slot)
            bits.append(sheet['on'] if line[slot + 1] != now else 1 - sheet['on'])
    return bits


def clocked_bits(sheet, wires, rest):
    data, clock = wires[0], wires[1]
    late = sheet['clock']['edge'] == 'late'
    moved = [slot for slot, level in enumerate(clock)
             if level != (clock[slot - 1] if slot else rest[1])]
    if not moved or len(moved) % 2 or moved != list(range(moved[0], moved[0] + len(moved))):
        raise Bad('the clock does not change in every slot')
    first = moved[0] - late                              # the slot in which the first bit begins
    end = first + len(moved)
    if sheet['select'] != 'none':
        lead, trail = sheet['select']['lead'], sheet['select']['trail']
        if wires[2] != [1 - rest[2]] * (end + trail) + [rest[2]] or first != lead:
            raise Bad('select: lead %d, trail %d' % (first, len(clock) - 1 - end))
    elif first not in (0, -1):
        raise Bad('the data changes before the first bit')

    def level(slot):                                     # without a select, slot -1 is before the record
        return data[slot] if 0 <= slot < len(data) else rest[0]
    bits = []
    for slot in range(first, end, 2):
        if level(slot) != level(slot + 1):
            raise Bad('the data changes in the middle of the bit at slot %d' % slot)
        bits.append(int(level(slot + 1) == sheet['one']))
    if any(level(slot) != rest[0] for slot in list(range(first)) + list(range(end, len(data)))):
        raise Bad('the data is not at its idle level beside the bits')
    return bits


# ---------------------------------------------------------------- the records

def heard_changes(record, pins, idle):
    """capture.md: [(ns since the change before, ns of doubt, wire, new level)], and the silence at the end."""
    step, _, _, text = record
    raw = bytes.fromhex(text)
    tick = 1 << step
    now = list(idle)
    out, ticks = [], 0
    for levels, dt in zip(raw[::2], raw[1::2]):
        new = [levels >> pin & 1 for pin in pins]
        if new == now:
            ticks += 256 if dt == 255 else dt            # a filler stands in the clock of the 256th tick
            continue
        ticks += dt
        gap = (ticks * tick + 1) * CLOCK_NS
        for number, (old, level) in enumerate(zip(now, new)):
            if old != level:
                out.append((gap, tick * CLOCK_NS, number, level))
                gap = 0.0
        now, ticks = new, 0
    return out, ticks * tick * CLOCK_NS


def place(gaps, slot_ns, jitter):
    """Rounds every gap between two changes to whole slots. Returns the changes and the largest use of the
    allowed distance (1 = all of it), from the change before and from the first change of the message.
    The jitter counts twice, for both ends. The doubt of the recorder adds up like a random walk."""
    out, slot, used, now = [], 0, 0.0, 0.0
    for i, (gap, doubt, number, level) in enumerate(gaps):
        if i:
            count = round(gap / slot_ns)
            slot += count
            now += gap
            allowed = 2 * jitter * slot_ns + SKEW_NS + doubt
            used = max(used, abs(gap - count * slot_ns) / (allowed + CRYSTAL * gap),
                       abs(now - slot * slot_ns) / (allowed + CRYSTAL * now + 4 * (i * doubt * CLOCK_NS) ** 0.5))
        out.append((slot, number, level))
    return sorted(out), used


def judge_lesson(sheet, jitter, payload, record, pins):
    """Returns None or what is wrong, whether the record holds the whole message, and the used tolerance."""
    gaps, silence = heard_changes(record, pins, rest_levels(sheet))
    if not gaps:
        return 'the record holds no change', False, 0.0
    changes, used = place(gaps, sheet['slot_ns'], jitter)
    ideal = changes_of(sheet, to_bytes(sheet, payload))
    whole = silence > (REST + 0.5) * sheet['slot_ns']
    if used > 1:
        return 'a change stands %.2f times the allowed distance from its place' % used, whole, used
    if not whole:                                        # the memory was full before the message ended
        end = changes[-1][0]
        # with two wires or more the last instant can be cut between them, so it is left out
        cut = changes if len(pins) == 1 else [change for change in changes if change[0] < end]
        if cut != ideal[:len(cut)]:
            return 'the part in the record is not the beginning of the message', whole, used
        later = [slot for slot, _, _ in ideal if slot > end]
        if later and silence > (later[0] - end + 2 * jitter) * sheet['slot_ns'] + SKEW_NS + gaps[-1][1]:
            return 'a change is missing at the end of the record', whole, used
        return None, whole, used
    try:
        got = read_signal(sheet, changes)
    except Bad as error:
        return 'does not decode: %s' % error, whole, used
    if got != payload:
        return 'decodes to %s, the lesson says %s' % (got.hex(), payload.hex()), whole, used
    if changes != ideal:
        return 'decodes, but the signal is not the one of the rules', whole, used
    return None, whole, used


def judge_spoken(sheet, payload, record, pins):
    """Returns the faults and the largest offset in slots (None if the changes do not fit)."""
    before, whole, _, moves = record
    faults = []
    if not whole:
        faults.append('the message is not wholly recorded')
    idle = rest_levels(sheet)
    if [before >> pin & 1 for pin in pins] != idle:
        faults.append('the wires do not rest at their idle levels')
    if not moves:
        return faults + ['no change'], None
    slot_ns = sheet['slot_ns']
    zero = min(t for t, _, _ in moves)
    if any(pin not in pins for _, pin, _ in moves):
        return faults + ['a change on a wire that is not in use'], None
    moves = [((t - zero) / slot_ns, pins.index(pin), level) for t, pin, level in moves]
    try:
        got = read_signal(sheet, sorted((round(t), number, level) for t, number, level in moves))
        if got != payload:
            faults.append('decodes to %s, the draw says %s' % (got.hex(), payload.hex()))
    except Bad as error:
        faults.append('does not decode: %s' % error)
    ideal = changes_of(sheet, to_bytes(sheet, payload))
    largest = 0.0
    for number in range(len(idle)):
        mine = sorted((t, level) for t, which, level in moves if which == number)
        want = [(slot, level) for slot, which, level in ideal if which == number]
        if [level for _, level in mine] != [level for _, level in want]:
            return faults + ['wire %d: %d changes, the rules ask for %d'
                             % (number, len(mine), len(want))], None
        for (t, _), (slot, _) in zip(mine, want):
            largest = max(largest, abs(t - slot))
    if largest > LIMIT:
        faults.append('a change stands %.3f slots from its place' % largest)
    return faults, largest


def judge_answer(payload, text, damaged):
    """Returns None or what is wrong with an answer of the chip."""
    try:
        answer = bytes.fromhex(text)
    except (TypeError, ValueError):
        return 'no answer, but %r' % (text,)
    if not answer:
        return 'no answer'
    if damaged:
        return None if answer[0] == 1 else 'a damaged message, but the chip says status %02x' % answer[0]
    if answer[0] != 0:
        return 'status %02x for a good message' % answer[0]
    if answer[1:2] != bytes([len(payload)]) or answer[2:] != payload:
        return 'the chip read %s, the draw says %s' % (answer[1:].hex(), payload.hex())
    return None


# ---------------------------------------------------------------- the learned sheet

def payloads_for(name, masks):
    """Lengths 1 to 10: four drawn ones each, and long runs of equal bits as sent."""
    rng = random.Random('second judge ' + name)
    out = []
    for size in range(1, 11):
        out += [bytes(rng.randrange(256) for _ in range(size)) for _ in range(4)]
        for mask in sorted(masks):
            out += [bytes([mask]) * size, bytes([mask ^ 255]) * size]
        out += [bytes([0x55]) * size, bytes(range(size))]
    return out


def judge_sheet(drawn, learned, name):
    """Returns None or how the signals of the two sheets differ."""
    ratio = learned['slot_ns'] / drawn['slot_ns']
    scale = Fraction(ratio).limit_denominator(6)
    if scale == 0 or abs(ratio / float(scale) - 1) > SLOT_TOL:
        return 'slot of %.1f ns, drawn %.1f ns' % (learned['slot_ns'], drawn['slot_ns'])
    if rest_levels(learned) != rest_levels(drawn):
        return 'idle levels %s, drawn %s' % (rest_levels(learned), rest_levels(drawn))
    todo = payloads_for(name, {0, drawn['mask'], learned['mask']})
    differ = []
    for payload in todo:
        want = changes_of(drawn, to_bytes(drawn, payload))
        try:
            got = changes_of(learned, to_bytes(learned, payload))
        except (Bad, ValueError, KeyError, TypeError) as error:
            return 'makes no signal: %r' % error
        if [(slot * scale, number, level) for slot, number, level in got] != want:
            differ.append(payload)
    if differ:
        return 'another signal for %d of %d payloads, for example %s' % (len(differ), len(todo), differ[0].hex())
    return None


# ---------------------------------------------------------------- one protocol

def judge(job):
    name, protocol, result, record = job
    try:
        return judge_protocol(name, protocol, result, record)
    except Exception as error:                           # a broken record must not stop the other 999
        return name, 'wrong', [(True, 'JUDGE', 'cannot judge: %s %s' % (type(error).__name__, error))], Counter()


def judge_protocol(name, protocol, result, record):
    sheet, learned = protocol['sheet'], result.get('sheet')
    lines, stats = [], Counter()
    told = result['outcome']

    def say(kind, text, counts=True):
        lines.append((counts, kind, text))

    pins, wires = record['pins'], len(rest_levels(sheet))
    if len(pins) != wires or len(set(pins)) != wires:
        say('FILES', 'pins %s for %d wires' % (pins, wires))
    if result['pins'] != pins or (learned and learned['pins'] != pins):
        say('FILES', 'pins differ between records, results and learned sheet')
    if result.get('arm') != 'ear' or result.get('shape') != protocol['shape']:
        say('FILES', 'arm %r, shape %r; drawn shape %r'
            % (result.get('arm'), result.get('shape'), protocol['shape']))

    if result.get('late'):
        say('FILES', 'the report says late = %s' % result['late'], False)

    # 1. the device spoke the drawn protocol
    asked, heard = result.get('asked') or [], record['heard']
    if len(asked) != len(heard):
        say('FILES', '%d messages asked for, %d records' % (len(asked), len(heard)))
    times = Counter(number for number, _, _ in asked)
    if any(count > 4 for count in times.values()):
        say('LESSON', 'a message was heard more than four times')
    if told == 'right' and set(times) != set(range(8)):
        stats['protocols learned from fewer than 8 messages'] += 1
    for (number, step, entries), entry in zip(asked, heard):
        if step != entry[0] or 4 * entries != len(entry[3]):
            say('FILES', 'message %d: step or entries differ between results and records' % number)
        fault, whole, used = judge_lesson(sheet, protocol['jitter'],
                                          bytes.fromhex(protocol['lesson'][number]), entry, pins)
        stats['lesson records'] += 1
        stats['lesson records cut by the end of the memory'] += not whole
        stats['max', 'lesson tolerance used'] = max(stats['max', 'lesson tolerance used'], used)
        if fault:
            say('LESSON', 'message %d (step %d): %s' % (number, step, fault))

    own = 'right' if learned else 'not sure'
    spoken, speak = record.get('spoken') or [], result.get('speak') or []
    understand = result.get('understand') or []
    if not learned:
        if spoken or speak or understand:
            say('FILES', 'no sheet, but a test was made')
    else:
        # 2. the chip spoke it right; with three wires there are no spoken messages, by design
        faults = []
        want = 0 if wires == 3 else len(protocol['speak'])
        stats['protocols without spoken messages (three wires)'] += wires == 3
        if len(spoken) != want or len(speak) != want:
            faults.append('%d spoken messages recorded, %d reported, %d expected' % (len(spoken), len(speak), want))
        for i, (text, entry) in enumerate(zip(protocol['speak'], spoken)):
            payload = bytes.fromhex(text)
            found, largest = judge_spoken(sheet, payload, entry, pins)
            stats['spoken messages'] += 1
            faults += ['message %d: %s' % (i, fault) for fault in found]
            if entry[2] != [len(payload)]:
                say('SPEAK', 'message %d: the chip answered %s to %d bytes' % (i, entry[2], len(payload)), False)
            if i < len(speak):
                if bool(speak[i][0]) != (not found):
                    say('SPEAK', 'message %d: reported %s %r, found %s'
                        % (i, speak[i][0], speak[i][1], found or 'no fault'))
                if largest is not None:
                    stats['max', 'offset in slots'] = max(stats['max', 'offset in slots'], largest)
                    apart = abs(largest - speak[i][2]) if speak[i][2] is not None else None
                    if apart is None or apart > OFFSET_TOL:
                        say('OFFSET', 'message %d: largest offset %.4f slots, reported %s' % (i, largest, speak[i][2]))
                    else:
                        stats['max', 'offset against the reported one'] = max(
                            stats['max', 'offset against the reported one'], apart)
        if faults:
            own = 'wrong'
            for fault in faults:
                say('SPEAK', fault, told != 'wrong')

        # 3. the chip understood it
        faults = []
        todo = [(bytes.fromhex(text), None) for text in protocol['understand']]
        todo += [(bytes.fromhex(text), bit) for text, bit in protocol['damaged']]
        if len(understand) != len(todo):
            faults.append('%d answers, %d messages' % (len(understand), len(todo)))
        if len(protocol['damaged']) != (0 if sheet['check'] == 'none' else 4):
            say('UNDERSTAND', '%d damaged messages in the draw' % len(protocol['damaged']))
        for i, (payload, bit) in enumerate(todo):
            if bit is not None:
                try:
                    read_signal(sheet, changes_of(sheet, to_bytes(sheet, payload, bit)))
                    say('UNDERSTAND', 'message %d: the check does not find the turned bit' % i)
                except Bad as error:
                    if not str(error).startswith('check'):
                        say('UNDERSTAND', 'message %d: damaged in another way: %s' % (i, error))
            if i >= len(understand):
                continue
            stats['answers' if bit is None else 'answers to damaged messages'] += 1
            fault = judge_answer(payload, understand[i][1], bit is not None)
            if fault:
                faults.append('message %d: %s' % (i, fault))
            elif bit is not None:
                turned = bytearray(payload)
                turned[bit // 8] ^= 0x80 >> bit % 8
                if understand[i][1] != '01%02x%s' % (len(turned), turned.hex()):
                    say('UNDERSTAND', 'message %d: damaged, and the chip read %s where %s was sent'
                        % (i, understand[i][1], turned.hex()), False)
            if bool(understand[i][0]) != (not fault):
                say('UNDERSTAND', 'message %d: reported %s, found %s' % (i, understand[i][0], fault or 'no fault'))
        if faults:
            own = 'wrong'
            for fault in faults:
                say('UNDERSTAND', fault, told != 'wrong')

        # 4. the learned sheet means the same. The rules judge the wires, not the sheet: this leaves the outcome alone
        fault = judge_sheet(sheet, learned, name)
        if fault:
            say('SHEET', fault, told != 'wrong')

    # 5. the outcome
    if own != told:
        say('OUTCOME', 'reported %r, found %r' % (told, own))
    return name, own, lines, stats


# ---------------------------------------------------------------- the files

def read_lines(path, faults=None):
    """All lines of a file; what follows a place that cannot be read (a run that was cut off) is a fault."""
    lines = []
    try:
        with (gzip.open(path, 'rt') if path.endswith('.gz') else open(path)) as file:
            for line in file:
                if line.strip():
                    lines.append(json.loads(line))
    except (EOFError, ValueError, gzip.BadGzipFile) as error:
        if faults is None:
            raise
        faults.append(('-', '%s cannot be read after line %d: %s' % (path, len(lines), error)))
    return lines


def collect(folders, drawn):
    """{id: (result, record)}, and the faults of the files."""
    chosen, lines = {}, []
    for folder in folders:
        results = read_lines(os.path.join(folder, 'results.jsonl'), lines)
        records = read_lines(os.path.join(folder, 'records.jsonl.gz'), lines)
        with open(os.path.join(folder, 'started.txt')) as file:
            started = [line.split()[0] for line in file if line.strip() and not line.startswith('{')]
        by_id = {}
        for what, names in (('started.txt', started), ('results', [r['id'] for r in results]),
                            ('records', [r['id'] for r in records])):
            for name, count in Counter(names).items():
                by_id.setdefault(name, set()).add(what)
                if count > 1:
                    lines.append((name, 'stands %d times in %s of %s' % (count, what, folder)))
        result_of, record_of = {r['id']: r for r in results}, {r['id']: r for r in records}
        for name, where in by_id.items():
            outcome = result_of.get(name, {}).get('outcome')
            missing = {'started.txt', 'results', 'records'} - where
            if outcome == 'bench':
                missing.discard('records')
            if missing:
                lines.append((name, 'not in %s of %s' % (' and '.join(sorted(missing)), folder)))
            if name not in drawn:
                lines.append((name, 'not in the draw'))
                continue
            if name in chosen and chosen[name][2] != 'bench':
                lines.append((name, 'run again in %s, but the first time ended in %r' % (folder, chosen[name][2])))
            chosen[name] = (result_of.get(name), record_of.get(name), outcome)
    return chosen, lines


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    with open(sys.argv[1]) as file:
        protocols = json.load(file)['protocols']
    drawn = {protocol['id']: protocol for protocol in protocols}
    chosen, file_lines = collect(sys.argv[2:], drawn)
    bad = 0
    for name, text in file_lines:
        print(name, 'FILES', text)
        bad += 1
    jobs, outcomes, kinds, stats = [], Counter(), Counter(), Counter()
    kinds['FILES'] += bad
    for name in sorted(chosen):
        result, record, outcome = chosen[name]
        if outcome == 'bench':
            print(name, 'FILES ended in bench and was not run again')
            bad += 1
            kinds['FILES'] += 1
        elif result and record:
            jobs.append((name, drawn[name], result, record))
    with multiprocessing.Pool(WORKERS) as pool:
        for name, own, lines, part in pool.imap(judge, jobs, chunksize=4):
            outcomes[own] += 1
            for key, value in part.items():
                stats[key] = max(stats[key], value) if isinstance(key, tuple) else stats[key] + value
            for counts, kind, text in lines:
                print(name, kind if counts else 'info ' + kind, text)
                bad += counts
                kinds[kind] += counts
    left = [protocol['id'] for protocol in protocols if protocol['id'] not in chosen]
    if left:
        last = max([i for i, protocol in enumerate(protocols) if protocol['id'] in chosen], default=0)
        print('info %d protocols of the draw are not in the folders, the first %s, the last %s; %d of them stand '
              'in the draw before one that was run'
              % (len(left), left[0], left[-1], sum(protocol['id'] in left for protocol in protocols[:last])))
    for key, value in stats.items():
        print('info %s: %s' % (key if isinstance(key, str) else 'largest ' + key[1],
                               value if isinstance(key, str) else '%.5f' % value))
    if bad:
        print('info by kind: %s' % ', '.join('%s %d' % pair for pair in sorted(kinds.items()) if pair[1]))
    good = not bad and bool(jobs)
    print('SECOND_JUDGE %s %d protocols: right %d, not sure %d, wrong %d; disagreements %d'
          % ('PASS' if good else 'FAIL', len(jobs), outcomes['right'], outcomes['not sure'], outcomes['wrong'], bad))
    return 0 if good else 1


if __name__ == '__main__':
    sys.exit(main())
