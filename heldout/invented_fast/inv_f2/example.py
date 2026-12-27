# 스펙 본문의 규칙만으로 두 예제의 프레임, 검사값, 시각을 계산해 출력하는 스크립트
# Prints sections 12 and 13 of spec.md; every rule and number comes from sections 2 to 10.

DATA, LIFE, ANSWER = 0x11, 0x22, 0x33
SETUP = [0xC1, 0x35, 0x64, 0xE7]                 # own address, group, mask
END = 95 * 130 + 65                              # ns from the first change to the end of bit 95


def wire(byte):                                  # section 3: least significant bit first
    return [byte >> i & 1 for i in range(8)]


def header_check(values):                        # section 4: bit 7 of each byte goes in first
    c = 0x7FF
    for byte in values:
        for i in range(7, -1, -1):
            x = (byte >> i ^ c >> 10) & 1
            c = c << 1 & 0x7FF
            if x:
                c ^= 0x595
    return c


def hexa(values):
    return ' '.join(f'{v:02X}' for v in values)


def frame(wire_name, name, address, kind, data):
    c, total = header_check([address, kind]), sum(data)
    fields = [('run', 0xAA), ('run', 0xAA), ('start word', 0xD8), ('address', address), ('kind', kind),
              ('header check, low', c & 0xFF), ('header check, high', c >> 8)]
    fields += [(f'd{i + 1}', d) for i, d in enumerate(data)] + [('payload check', total % 255)]
    bits = [b for _, value in fields for b in wire(value)]
    assert len(bits) == 96
    assert [bits[k:k + 8] == wire(0xD8) for k in range(17)] == [False] * 16 + [True]
    borders = [k * 130 - 65 for k in range(1, 96) if bits[k] == bits[k - 1]] + [END] * (bits[95] == 0)
    assert borders[0] > 16 * 130                 # one change per bit in the whole run
    print(f'\n{name} on {wire_name}. Header check {c:03X}, sent as {hexa([c & 0xFF, c >> 8])}; '
          f'payload check {total} modulo 255 = {total % 255}, sent as {total % 255:02X}.\n')
    print('```\nbits   field               hex  bits as sent     halves (H high, L low)')
    for n, (field, value) in enumerate(fields):
        halves = ' '.join('LH' if b else 'HL' for b in wire(value))
        print(f'{8 * n:2}-{8 * n + 7:2}  {field:18}  {value:02X}   {" ".join(map(str, wire(value)))}  {halves}')
    print('Middle changes at 0, 130, 260 and so on to 12350 ns. Border changes, in ns:')
    for i in range(0, len(borders), 14):
        print(' '.join(f'{t:5}' for t in borders[i:i + 14]))
    print('```')


def us(ns):
    return f'{ns / 1000:.3f}'.rstrip('0').rstrip('.')


def event(first, last, who, what):               # times in ns after the last byte of SETUP
    print(f'{us(first)}{" to " + us(last) if last > first else ""} | {who} | {what}')


def head(title):
    print(f'{title}\n\nTimes in us after the last byte of SETUP; bytes in hexadecimal digits; '
          'the first bit sent is on the left.\n\nTime | Where | What\n---|---|---')


assert (header_check([0x35]), header_check([0x35, DATA])) == (0x506, 0x12B)     # worked example, section 4
assert 0x6C & SETUP[3] == SETUP[2] & SETUP[3]                                   # 6C is in the group, section 6

sent, loaded = [0xA1, 0xB2, 0xC3, 0xD4], [0x12, 0x34, 0x56, 0x78]
start = 400_000
end = start + END
head('## 12. Example 1: DATA to the own address, answered with a LOAD')
event(0, 0, 'computer to node', f'`{hexa(SETUP)}` SETUP: own address 35, group 64, mask E7')
event(100_000, 100_000, 'computer to node', f'`{hexa([0xC2] + loaded)}` LOAD (its last byte)')
event(start, start, 'DOWN', f'first change of DATA, which ends at {us(end)}')
event(end + 10_000, end + 50_000, 'UP', f'first change of ANSWER, which ends {us(END)} later')
event(end, end + 320_000, 'node to computer', f'`{hexa([0xD1, 0x35] + sent)}` GOT')
frame('DOWN', 'DATA', 0x35, DATA, sent)
frame('UP', 'ANSWER', 0x00, ANSWER, loaded)

sent = [0xF0, 0x0F, 0x80, 0x7F]
head('\n## 13. Example 2: DATA to the group, signs of life, then silence')
event(0, 0, 'computer to node', f'`{hexa(SETUP)}` SETUP, no LOAD')
event(start, start, 'DOWN', f'first change of DATA to 6C, a group address; it ends at {us(end)} and gets no answer')
event(end, end + 320_000, 'node to computer', f'`{hexa([0xD1, 0x6C] + sent)}` GOT')
start = 1_000_000
end = start + END
event(start, start, 'DOWN', f'first change of LIFE, which ends at {us(end)}; then the partner falls silent')
event(end + 10_000, end + 50_000, 'UP', 'first change of LIFE; no report')
event(end + 2_400_000, end + 2_800_000, 'node to computer', f'`{hexa([0xD3])}` LOST')
frame('DOWN', 'DATA', 0x6C, DATA, sent)
frame('DOWN', 'LIFE', 0x35, LIFE, [0] * 4)
frame('UP', 'LIFE', 0x00, LIFE, [0] * 4)
