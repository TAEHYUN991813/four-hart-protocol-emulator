# spec.md 의 글만 보고 두 예제의 비트열과 보고 바이트를 계산하는 스크립트
RUN, START = '01' * 12, 0x27
REQUEST, FULL, EMPTY = 0xF0, 0xA0, 0x50          # kinds, the sequence bit is added
REPORT_FULL, REPORT_EMPTY = 0x61, 0x60


def header_check(header):
    register = 0x000
    for byte in header:
        for place in range(7, -1, -1):
            differ = (register >> 10) != (byte >> place & 1)
            register = (register << 1) & 0x7FF
            if differ:
                register ^= 0x5F3
    return [register >> 8, register & 0xFF]      # five zero bits, then the 11 bits


def payload_check(payload):
    return sum(payload) % 255


def text(data):
    return ' '.join(f'{byte:02X}' for byte in data)


def show_frame(title, kind, tag, payload):
    """Print a frame field by field and in one line; return its length in us."""
    fields = [('start word', START), ('kind', kind), ('tag', tag)]
    fields += [('header check', byte) for byte in header_check([kind, tag])]
    fields += [('payload', byte) for byte in payload]
    fields += [('payload check', payload_check(payload))]
    print(f'{title}\n   k  field          hex  bits\n   0  run                 {RUN}')
    wire, last, count = RUN, '', 0
    for name, byte in fields:
        first, shown = len(wire), ''
        for bit in f'{byte:08b}':
            count = count + 1 if bit == last else 1
            last, wire, shown = bit, wire + bit, shown + bit
            if count == 7:                       # the stuffed bit is the first of the next equal bits
                last, count = '10'[int(bit)], 1
                wire, shown = wire + last, shown + f'[{last}]'
        print(f'{first:4}  {name:<13}  {byte:02X}   {shown}')
    print(f'{len(wire):4}  end, {len(wire) * 0.15:.2f} us after the start; the bits in one line:\n{wire}\n')
    return len(wire) * 0.15


def exchange(bit, load, tag, payload):
    """Print request, answer, report and their times; return the end of the request in us."""
    end = show_frame(f'partner to node: request, sequence bit {bit}', REQUEST + bit, tag, payload)
    if load:
        show_frame(f'node to partner: full answer, sequence bit {bit}', FULL + bit, load[0], load[1:])
    else:
        show_frame(f'node to partner: empty answer, sequence bit {bit}', EMPTY + bit, 0x00, [0x00] * 8)
    print(f'node to computer: {text([REPORT_FULL if load else REPORT_EMPTY, tag] + payload)}\n')
    print('times in us, counted from the start of the request:')
    print(f'{end:7.2f}            end of the request')
    print(f'{end + 10:7.2f} to {end + 20:6.2f}  start of the answer')
    print(f'{end:7.2f} to {end + 300:6.2f}  report')
    return end


print('''EXAMPLE 1: a load, the first request after power-on, a full answer

Bytes are hexadecimal; k is the number of the first bit in a line; [x] is a stuffed bit.
The bits are the levels of P. N has the opposite level in each bit.
''')
LOAD = [0x5A, 0xFF, 0x00, 0xFF, 0x00, 0x00, 0x00, 0x00, 0x80]
print(f'computer to node, at least 500 us before the request: {text(LOAD)}\n')
end = exchange(0, LOAD, 0x3C, [0x01, 0x23, 0x45, 0x67, 0x89, 0xAB, 0xCD, 0xEF])
print(f'{end + 500:7.2f} or later   start of the next new request')

print('\nEXAMPLE 2: the next new request, an empty answer that gets lost, a repeat\n')
print('computer to node: nothing since example 1\n')
end = exchange(1, [], 0x3D, [0x10, 0x20, 0x30, 0x40, 0x50, 0x0F, 0x00, 0x00])
print(f'{end + 500:7.2f} to {end + 600:6.2f}  start of the second copy of the request, the same bits')
print('''
10 to 20 us after the end of the second copy the node sends the same answer again, the same bits.
node to computer after the second copy: nothing''')
