<!-- 칩과 G474 가 서로에게 보내는 난수 CAN 프레임 목록의 정의(C, 보드 Python 3.6, PC 가 같은 정의를 씀) -->
# The two lists of CAN frames

One seed gives one list. The same definition is in `board/can_frames.py` (board and PC) and at the top of
`g474/g474_can_unit.c` (`next_frame`). `can_agent/build.sh` compares both for 1,000 frames of several seeds.

State: one 32-bit number x, at the start the seed (seed 0 is taken as 1, because xorshift32 stays at 0).

    next(x):  x ^= x << 13;  x ^= x >> 17;  x ^= x << 5      (32 bits)

Frame i, for i = 0, 1, 2, ...: four numbers in a row, a = next(x), b = next(a), c = next(b), d = next(c), then x = d.

| Part | Rule |
|---|---|
| extended | bit 0 of a: 1 = 29-bit identifier, 0 = 11-bit identifier |
| length | (a >> 8) mod 9: 0 to 8 data bytes |
| identifier | b and 0x1FFFFFFF (extended) or b and 0x7FF, then bit 0 replaced by the sender: 0 = the chip, 1 = the G474 |
| data bytes 0 to 3 | c, low byte first |
| data bytes 4 to 7 | d, low byte first |

- Only `length` data bytes are used. All frames are data frames of classic CAN.
- The two lists never hold the same identifier, whatever the seeds: bit 0 differs. It is the last bit of the arbitration,
  so each side wins about half of the arbitrations.
- Within one list an identifier may come twice (11 bits). That does no harm: the lists are compared in order.
- Identifiers whose upper seven bits are all 1 can occur. CAN 2.0A did not allow them. The chip and the FDCAN take them.

Check values, seed 1: frame 0 from the chip = extended 1, identifier 0x4080600, bytes C5 A8 CC; from the G474 the same
with identifier 0x4080601.
