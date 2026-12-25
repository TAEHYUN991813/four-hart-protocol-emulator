# ds18b20 scratchpad 를 읽는 도중 변환 결과가 저장될 때, CRC 가 맞으면서 온도가 옛 값도 새 값도 아닌 읽기가 있는지 모두 세는 계산
import itertools, random
def crc(bs):
    c = 0
    for b in bs:
        c ^= b
        for _ in range(8): c = (c >> 1) ^ 0x8C if c & 1 else c >> 1
    return c
assert crc([0x02, 0x1C, 0xB8, 0x01, 0, 0, 0]) == 0xA2          # 양성 대조: Maxim AN27 의 예제
rest = [0x4B, 0x46, 0x7F, 0xFF, 0x0C, 0x10]
def run(weak):
    random.seed(1); n = bad = 0
    chk = (lambda b: crc(b) & 0x03) if weak else crc            # 음성 대조: CRC 를 2 비트로 줄임
    same = [(a, b) for a in range(1, 256) for b in range(1, 256) if crc([a, b] + [0] * 6) == 0]
    P = [((0, 0), t) for t in same] + [tuple((random.randrange(256), random.randrange(256)) for _ in 'on') for _ in range(20000)]
    for o, x in P:
        co, cn = chk(list(o) + rest), chk(list(x) + rest)
        for t0, t1, t8 in itertools.combinations_with_replacement(range(4), 3):   # 각 바이트를 읽을 때까지 끝난 쓰기(b0, b1, CRC)의 수
            b0 = x[0] if t0 >= 1 else o[0]; b1 = x[1] if t1 >= 2 else o[1]; c = cn if t8 >= 3 else co
            n += 1; bad += chk([b0, b1] + rest) == c and (b0, b1) not in (o, x)
    return n, bad
one = sum(crc([e if p == 0 else 0, e if p == 1 else 0] + [0] * 6) == 0 for p in (0, 1) for e in range(1, 256))
print("one-byte errors missed", one, "of 510")
print("reads", *run(False), "| weak check (control)", *run(True))
