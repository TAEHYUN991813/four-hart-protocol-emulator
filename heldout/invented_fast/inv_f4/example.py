# spec.md 의 검사값 예와 두 예제를 본문 규칙만으로 계산해 출력하는 스크립트
ZERO, DATA, ACK = 0x60, 0x30, 0x50         # section 3: Kind without S
REVERSED = int(f"{0x1651:016b}"[::-1], 2)  # section 4: 0x1651 with its bits in reverse order
GAP = 30500      # ns from the end of a node frame to its answer frame
PAUSE = 50000    # ns from the end of a bad answer to the repeat
assert 20000 <= GAP <= 40000 and 20000 <= PAUSE <= 100000  # section 5
seq = 0          # S of the command before (section 7)
zero = None      # end of the last ZERO frame in ns (section 8)


def register(data, r=0xFFFF):
    """Section 4: R after the bytes of data."""
    for byte in data:
        for i in range(8):
            odd = (r ^ (byte >> i)) & 1
            r = (r >> 1) ^ (REVERSED if odd else 0)
    return r


def low_high(value):
    return bytes([value & 0xFF, value >> 8])


def check(body):
    return low_high(register(body) ^ 0xFFFF)


def frame(kind, count, payload=b""):
    """Section 3: Kind, Count, Payload, Check."""
    body = bytes([kind]) + low_high(count) + payload
    return body + check(body)


def count(now):
    """Section 8: whole microseconds since the end of the last ZERO frame."""
    return 65535 if zero is None else min(65535, (now - zero) // 1000)


def text(data):
    return " ".join(f"{byte:02X}" for byte in data)


def us(ns):
    return f"{ns / 1000:.2f}"


def show(title, start, data):
    """Section 2: print one frame and return the time of its end."""
    fields = [data[:1], data[1:3], data[3:-2], data[-2:]]
    nibbles = [n for byte in data for n in (byte & 15, byte >> 4)]
    end = start + 140 + 280 * len(data)
    print(f"\n{title}: {' | '.join(text(f) for f in fields if f)}")
    print(f"FR falls at {us(start)}, CK first rises at {us(start + 140)}, "
          f"CK last falls at {us(end - 70)}, FR rises at {us(end)}")
    print("k       " + " ".join(f"{k:2}" for k in range(len(nibbles))))
    print("nibble  " + " ".join(f"{n:2X}" for n in nibbles))
    for wire in (3, 2, 1, 0):
        print(f"D{wire}      " + " ".join(f"{n >> wire & 1:2}" for n in nibbles))
    return end


def exchange(command, sent, start, heard):
    """Sections 5 to 7: one command; heard[i] tells whether node frame i is good for the partner."""
    global seq, zero
    assert 0 <= start - sent <= 200000 + 10000 * len(command)  # section 5
    seq = 0 if command[0] == 0 else 1 - seq
    kind = (DATA if command[0] else ZERO) + seq
    print(f"Computer to node: {text(command)}, last byte sent at {us(sent)}")
    for repeats, ok in enumerate(heard):
        title = f"Node frame, repeat {repeats}" if repeats else "Node frame"
        end = show(title, start, frame(kind, count(start), command[1:]))
        if kind == ZERO:
            zero = end
        start = end + GAP
        answer = frame(ACK + seq, count(start)) if ok else b"\xFF" * 5
        end = show("Answer frame, " + ("ACK" if ok else "data wires released"), start, answer)
        if answer[0] == ACK + seq and answer[3:] == check(answer[:3]):
            print(f"\nNode to computer: {text(bytes([repeats]) + answer[1:3])}, "
                  f"from {us(end)} to {us(end + 230000)}")
            return
        start = end + PAUSE


print("== Check")
sample = bytes([0x31, 0x02, 0x01, 0xA7])
print("bytes", text(sample))
print("R", " ".join(f"0x{register(sample[:i]):04X}" for i in range(len(sample) + 1)))
print(f"inverted 0x{register(sample) ^ 0xFFFF:04X}, sent as {text(check(sample))}")
print("== Example 1")
exchange(bytes([0]), 0, 100000, [True])
print("== Example 2")
exchange(bytes([3, 0x12, 0x34, 0x56]), 1000000, 1102000, [False, True])
