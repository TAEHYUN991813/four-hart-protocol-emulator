# POCSAG(ITU-R M.584-2 부속서 1) 부호와 형식을 원문에서 옮긴 시험 모형: BCH(31,21)+짝수 parity, 묶음·frame 배치 규칙 검사, 숫자·영숫자 문자 꾸리기
# SPDX-License-Identifier: Apache-2.0
"""POCSAG model for test_pocsag_tx.py and test_pocsag_rx.py, written from Recommendation
ITU-R M.584-2 (11/1997), Annex 1 "Radio-paging code No. 1" (docs/sources.tsv, pick pocsag),
not from any firmware. Section numbers below are those of Annex 1.

- 1.1 A transmission is a preamble of reversals 101010... of at least 576 bits, then batches.
- 1.2 A batch is a synchronization codeword (SC) and 8 frames of 2 codewords; a pager of
  identity I is in frame I & 7 and looks for its address codewords only there. Message
  codewords follow their address directly, may run into the next batch (the SC is not
  displaced) and end at the next address or idle codeword. At least one address or idle
  codeword separates the end of one message from the address of the next message. Unused
  places carry the idle codeword; the last codeword of a transmission is an idle codeword;
  a transmission may end at the end of a batch.
- 1.3 Codewords are 32 bits, most significant (bit 1) first. Address codeword: bit 1 = 0,
  bits 2-19 the 18 high bits of the 21-bit identity, bits 20-21 the function bits. Message
  codeword: bit 1 = 1, bits 2-21 message bits. Table 1 gives the SC, Table 2 the idle
  codeword ("a valid address codeword, which must not be allocated to pagers").
- 1.4 Bits 1-21 are the information bits of a BCH(31,21) code with generator
  x^10 + x^9 + x^8 + x^6 + x^5 + x^3 + 1 (bits 22-31 the remainder), bit 32 makes the parity
  of the whole codeword even.
- 2.1 Numeric format: function bits 00, 4-bit characters of Table 3, each sent bit 1
  (the least significant bit of the code) first, 5 per message codeword, the unused part of
  the last codeword filled with spaces (1100).
- 2.2 Alphanumeric format: function bits 11, 7-bit IA5 characters sent bit 1 first, cut into
  contiguous 20-bit blocks (a character may be split between codewords); the unused part of
  the last codeword is filled with non-printing characters such as EOT, ETX or NUL; all
  characters except NUL are complete.
- 2.3 A receiver that starts after the preamble should still synchronize.
- 2.5.1 A pager stops decoding a message at an idle or address codeword, or when two
  successive message codewords are indecipherable.

The source gives no bit rate (the rate is left to the radio system); the tests set it in
clocks per bit through the host command CONFIG.
"""
from itertools import permutations

GEN = 0b11101101001  # x^10 + x^9 + x^8 + x^6 + x^5 + x^3 + 1 (1.4)
TABLE1_SC = "01111100110100100001010111011000"     # Table 1, bits 1..32
TABLE2_IDLE = "01111010100010011100000110010111"   # Table 2, bits 1..32
SC = int(TABLE1_SC, 2)
IDLE = int(TABLE2_IDLE, 2)
NUM_SPACE = 0b1100                      # Table 3
ALPHA_FILL = (0x00, 0x03, 0x04)         # 2.2: NUL, ETX ("end of Text"), EOT ("End of Message")
BATCH_CW = 16
BATCH_BITS = 32 * (1 + BATCH_CW)        # 544


def parity(x):
    return bin(x).count("1") & 1


def bch_check(info21):
    """Remainder of info21 * x^10 divided by GEN: bits 22..31 (1.4)."""
    r = info21 << 10
    for i in range(30, 9, -1):
        if (r >> i) & 1:
            r ^= GEN << (i - 10)
    return r & 0x3FF


def codeword(info21):
    cw31 = (info21 << 10) | bch_check(info21)
    return (cw31 << 1) | parity(cw31)


def valid(cw):
    """The 31-bit block divides by GEN and the 32 bits have even parity."""
    if parity(cw):
        return False
    r = cw >> 1
    for i in range(30, 9, -1):
        if (r >> i) & 1:
            r ^= GEN << (i - 10)
    return r == 0


def address_cw(identity, func):
    return codeword(((identity >> 3) & 0x3FFFF) << 2 | (func & 3))


def message_cw(bits20):
    return codeword(1 << 20 | (bits20 & 0xFFFFF))


def is_idle_identity(identity, func):
    """The identity and function bits that would make the idle codeword (Table 2)."""
    return address_cw(identity, func) == IDLE


def char_bits(code, width):
    """Bits of one character in the order sent: bit 1 (least significant) first."""
    return [(code >> i) & 1 for i in range(width)]


def pack(chars, func):
    """Message codewords (20-bit fields) of a message: 2.1 for func 0, 2.2 for func 3."""
    width = 4 if func == 0 else 7
    stream = []
    for c in chars:
        stream += char_bits(c, width)
    n_cw = -(-len(stream) // 20)
    if func == 0:
        while len(stream) < 20 * n_cw:
            stream += char_bits(NUM_SPACE, 4)
    else:
        while len(stream) < 20 * n_cw:
            stream += char_bits(0x04, 7)        # EOT, then a NUL cut short at the end
        stream = stream[:20 * n_cw]
        tail = len(stream) % 7
        if tail:
            stream[-tail:] = [0] * tail
    fields = []
    for k in range(n_cw):
        v = 0
        for bit in stream[20 * k:20 * k + 20]:
            v = v << 1 | bit
        fields.append(v)
    return fields


def unpack(fields, func):
    """Characters of the message codewords' fields, as a pager reads them: 5 per codeword
    for func 0; for func 3 every complete 7-bit character (the partial one at the end is
    dropped)."""
    width = 4 if func == 0 else 7
    stream = []
    for v in fields:
        stream += [(v >> (19 - i)) & 1 for i in range(20)]
    out = []
    for k in range(len(stream) // width):
        out.append(sum(b << i for i, b in enumerate(stream[width * k:width * k + width])))
    return out, stream[width * (len(stream) // width):]


def msg_len(chars, func):
    if func in (1, 2) or not chars:
        return 0
    return -(-len(chars) * (4 if func == 0 else 7) // 20)


def schedule(calls, order=None):
    """Codeword indices (SCs not counted) of each call's address, placing the calls in
    `order` at the earliest place the rules of 1.2 allow: the address in the call's frame,
    the message directly after it, one idle or address codeword after a message before the
    next address of a message, an idle codeword last. Returns (places, codewords used)."""
    order = list(range(len(calls))) if order is None else list(order)
    places = [0] * len(calls)
    nxt, prev_msg_end = 0, -10
    for i in order:
        ident, func, chars = calls[i]
        m = msg_len(chars, func)
        p = nxt
        if m:
            p = max(p, prev_msg_end + 2)
        while (p % BATCH_CW) // 2 != (ident & 7):
            p += 1
        places[i] = p
        nxt = p + 1 + m
        prev_msg_end = p + m if m else -10
    return places, nxt + 1           # +1: the idle codeword that ends the transmission


def batches_in_order(calls, order=None):
    return -(-schedule(calls, order)[1] // BATCH_CW)


def min_batches(calls):
    return min(batches_in_order(calls, o) for o in permutations(range(len(calls))))


def build(calls, order=None, second_half=False):
    """Codewords (SCs not counted) of a transmission carrying `calls` [(identity, func,
    chars)], placed by schedule(); second_half moves every address to the second codeword
    of its frame where that is free (also allowed by 1.2 and 1.3.3)."""
    places, used = schedule(calls, order)
    n = -(-used // BATCH_CW) * BATCH_CW
    cws = [IDLE] * n
    for i, (ident, func, chars) in enumerate(calls):
        p = places[i]
        cws[p] = address_cw(ident, func)
        for k, f in enumerate(pack(chars, func) if msg_len(chars, func) else []):
            cws[p + 1 + k] = message_cw(f)
    if second_half:
        for p in range(n - 1):
            if p % 2 == 0 and cws[p] != IDLE and not (cws[p] >> 31) and cws[p + 1] == IDLE \
                    and (p == 0 or cws[p - 1] == IDLE):
                cws[p], cws[p + 1] = IDLE, cws[p]
    return cws


def bits_of(cws, preamble_bits):
    """The bit stream: preamble (starting with 1), then SC + 16 codewords per batch."""
    out = [(i + 1) & 1 for i in range(preamble_bits)]
    for k, cw in enumerate(cws):
        if k % BATCH_CW == 0:
            out += [(SC >> (31 - i)) & 1 for i in range(32)]
        out += [(cw >> (31 - i)) & 1 for i in range(32)]
    return out


def word(bits):
    v = 0
    for b in bits:
        v = v << 1 | b
    return v


def check_transmission(bits, min_preamble, calls):
    """Judge a sent transmission against Annex 1 and the requested calls. bits is the whole
    stream from the first bit of the preamble to the last bit. Returns a summary dict;
    raises AssertionError naming the rule on any violation."""
    # preamble: reversals starting with 1, at least min_preamble bits (1.1)
    j = 0
    while j < len(bits) and bits[j] == (j + 1) & 1:
        j += 1
    # the SC may begin inside the alternation (its first bit 0 continues it after a 1)
    start = None
    for s in range(max(0, j - 2), min(j + 1, len(bits) - 31)):
        if word(bits[s:s + 32]) == SC and all(bits[k] == (k + 1) & 1 for k in range(s)):
            start = s
            break
    assert start is not None, f"1.1/1.2: no SC after the reversals ({j} alternating bits)"
    assert start >= min_preamble, f"1.1: preamble {start} bits, less than {min_preamble}"
    body = bits[start:]
    assert len(body) % BATCH_BITS == 0, \
        f"1.2: {len(body)} bits after the preamble is not a whole number of batches of {BATCH_BITS}"
    nb = len(body) // BATCH_BITS
    cws = []
    for b in range(nb):
        blk = body[b * BATCH_BITS:(b + 1) * BATCH_BITS]
        assert word(blk[:32]) == SC, f"1.2/1.3.1: batch {b} does not start with the SC (Table 1)"
        for k in range(BATCH_CW):
            cws.append(word(blk[32 * (k + 1):32 * (k + 2)]))
    for p, cw in enumerate(cws):
        assert valid(cw), f"1.4: codeword {p} ({cw:08X}) fails the BCH(31,21) or the even parity"
    assert cws[-1] == IDLE, "1.2: the last codeword of a transmission is not the idle codeword"
    got, cur, last_msg_end = [], None, None
    for p, cw in enumerate(cws):
        if cw == IDLE or not (cw >> 31):
            if cur is not None:
                last_msg_end = p - 1 if cur[3] else last_msg_end
                got.append(cur)
                cur = None
            if cw == IDLE:
                continue
            frame = (p % BATCH_CW) // 2
            ident = ((cw >> 13) & 0x3FFFF) << 3 | frame
            func = (cw >> 11) & 3
            cur = [ident, func, p, []]
        else:
            assert cur is not None, f"1.3.3: message codeword {p} does not follow an address codeword"
            cur[3].append((cw >> 11) & 0xFFFFF)
    if cur is not None:
        got.append(cur)
    # one address or idle codeword between a message and the address of the next message
    ends = set()
    for ident, func, p, fields in got:
        if fields:
            ends.add(p + len(fields))
    for ident, func, p, fields in got:
        if fields:
            assert p - 1 not in ends, f"1.2: address at {p} follows the end of a message directly"
    want = {(c[0], c[1]): c for c in calls}
    seen = []
    for ident, func, p, fields in got:
        key = (ident, func)
        assert key in want, f"codeword {p}: address of identity {ident:#x} function {func}, not requested"
        chars = want[key][2]
        m = msg_len(chars, func)
        assert len(fields) == m, f"2.1/2.2: {len(fields)} message codewords for {key}, {m} needed"
        if m:
            dec, rest = unpack(fields, func)
            assert dec[:len(chars)] == list(chars), f"message of {key}: {dec[:len(chars)]} != {list(chars)}"
            fill = dec[len(chars):]
            if func == 0:
                assert all(c == NUM_SPACE for c in fill), f"2.1: fill {fill} is not spaces"
            else:
                assert all(c in ALPHA_FILL for c in fill), f"2.2: fill {fill} is not NUL, ETX or EOT"
                assert not any(rest), "2.2: a partial character at the end that is not NUL"
        seen.append(key)
    assert sorted(seen) == sorted(want), f"calls sent {seen}, requested {sorted(want)}"
    # 1.3.3: a displaced address goes in the next available frame. The calls are requested
    # in order; an encoder may also reorder them, so the bound is the in-order placement.
    mb = batches_in_order(calls)
    assert nb <= mb, f"1.3.3: {nb} batches where placing the calls in order needs {mb} (an address waited past its first free frame)"
    return {"preamble": start, "batches": nb, "places": [g[2] for g in got]}


def corrupt(cw, positions):
    """Flip codeword bits (1..32, bit 1 sent first)."""
    for b in positions:
        cw ^= 1 << (32 - b)
    return cw


def selftest():
    """Checks of the model against the source alone; run: python3 test/pocsag_model.py."""
    # Table 2: the idle codeword is a valid codeword (1.3.4 "a valid address codeword")
    assert valid(IDLE) and not (IDLE >> 31)
    assert codeword(IDLE >> 11) == IDLE, "BCH and parity of Table 2"
    assert valid(SC), "Table 1 is a codeword of the same code"
    assert codeword(SC >> 11) == SC
    # every single and double error is detected; triple errors too (minimum distance 6)
    import random
    rnd = random.Random(584)
    for _ in range(2000):
        cw = codeword(rnd.getrandbits(21))
        assert valid(cw)
        for n in (1, 2, 3):
            assert not valid(corrupt(cw, rnd.sample(range(1, 33), n)))
    # packing round trips and fills
    for func, chars in ((0, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 11, 12, 13]), (3, list(b"POCSAG test 123"))):
        f = pack(chars, func)
        d, tail = unpack(f, func)
        assert d[:len(chars)] == chars and len(f) == msg_len(chars, func)
    # bit order: numeric "1" sent as 1000 (bit 1 first); the first transmitted message bit
    # is codeword bit 2, the most significant bit of the 20-bit field
    assert pack([1], 0)[0] >> 16 == 0b1000
    assert pack([ord("A")], 3)[0] >> 13 == 0b1000001      # 'A' = 0x41, bit 1 first
    # a transmission built by the model passes its own judge, in both halves of the frame
    calls = [(0x12345, 0, [1, 2, 3, 4, 5, 6]), (0x1FFFF8, 3, list(b"HELLO WORLD, THIS IS A LONG ONE")),
             (0x000003, 1, [])]
    for half in (False, True):
        r = check_transmission(bits_of(build(calls, second_half=half), 64), 64, calls)
        assert min_batches(calls) <= r["batches"] <= batches_in_order(calls)
    # negative controls of the judge
    good = build(calls)
    for name, mut, msg in (
            ("SC", lambda b: b[:64] + [1 - b[64]] + b[65:], "SC"),
            ("parity", lambda b: b[:96 + 31] + [1 - b[96 + 31]] + b[96 + 32:], "1.4"),
            ("preamble", lambda b: b[2:], "preamble"),
            ("extra batch", lambda b: b + bits_of([IDLE] * 16, 0), "batches where")):
        try:
            check_transmission(mut(bits_of(good, 64)), 64, calls)
        except AssertionError as e:
            assert msg in str(e), (name, str(e))
        else:
            raise AssertionError(f"judge accepted the {name} control")
    assert is_idle_identity(((IDLE >> 13) & 0x3FFFF) << 3, (IDLE >> 11) & 3)
    return "pocsag_model selftest PASS"


if __name__ == "__main__":
    print(selftest())
