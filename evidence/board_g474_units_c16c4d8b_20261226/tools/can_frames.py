# 칩과 G474 가 서로에게 보내는 난수 CAN 프레임 목록을 시드에서 만드는 함수(보드와 PC 가 함께 씀, 정의는 can_agent/FRAMES.md)
CHIP, G474 = 0, 1       # who sends: bit 0 of every identifier


def xorshift32(x):
    x ^= (x << 13) & 0xFFFFFFFF
    x ^= x >> 17
    x ^= (x << 5) & 0xFFFFFFFF
    return x


def can_frames(n, seed, side):
    """The first n frames that `side` sends, each (extended 0 or 1, identifier, data bytes)."""
    x, out = (seed & 0xFFFFFFFF) or 1, []       # xorshift32 stays at 0, so seed 0 is taken as 1
    for _ in range(n):
        a = xorshift32(x)
        b = xorshift32(a)
        c = xorshift32(b)
        x = d = xorshift32(c)
        ide = a & 1
        ident = (b & (0x1FFFFFFE if ide else 0x7FE)) | side
        data = list(c.to_bytes(4, "little") + d.to_bytes(4, "little"))[:(a >> 8) % 9]
        out.append((ide, ident, data))
    return out
