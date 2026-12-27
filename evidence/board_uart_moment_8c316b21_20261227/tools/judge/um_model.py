# 칩 프로그램(chip/uart_moment.pe)의 탐색 순서와 수신기를 난수로 흉내 내어 보드 기록과 같은 글을 만드는 빠른 모형 (판정기 자체 시험과 허용 오차 확인용, 회로 시뮬레이션이 아님)
"""board_log(setting, tb, looks, late, rng)      the text that board/um_board.py would print
A pulse of L clocks is `late` clocks longer at the receiver. The receiver reads bit j at (j + 1 + (mid - 1) / looks) bit times after look 1,
and look 1 comes 0 to 1 look after the fall, every phase equally likely. So the answers of a burst follow the binomial distribution."""

HEAD = "LOADED 410 words, first difference -1, preset 0, time 0.000"
STATUS = "70de8b00005002000000001050505050"


def board_log(setting, tb, looks, late, rng, mid=None, lose=0.0, silent=False, sharp=False, answers=None):
    """rng: numpy.random.Generator. lose: share of the answers that get lost. silent: nobody answers.
    sharp: the receiver starts its clock with the fall, so look 1 always comes at once.
    answers: another receiver, a function (length, pulses) that gives the same as zeros() below."""
    s = setting
    told, npb, bmin, bmax, keep = s[0] << 16 | s[1] << 8 | s[2], s[13], s[14], s[15], s[16]
    mid = looks // 2 + 1 if mid is None else mid
    lines, seq, thrown, row = [HEAD, "SETTING " + "".join("%02x" % b for b in s)], [0], [0], [0]

    def rec(*b):
        lines.append("REC " + "".join("%02x" % x for x in b) + "%02x" % (seq[0] & 255))
        seq[0] += 1

    def zeros(length):
        """Answers of one burst by their number of zero bits."""
        x = (length + late) / tb - 1 - (mid - 1) / looks          # bits after the earliest moment at which bit 0 is read
        j = min(8, max(0, int(x // 1) + 1)) if x > 0 else 0       # j bits are surely read inside the pulse, or j - 1 and by chance one more
        if j == 0:
            return {0: npb}
        p = 1.0 if sharp else min(1.0, (x - (j - 1)) * looks)
        k = int(rng.binomial(npb, p)) if p < 1 else npb
        return {j - 1: npb - k, j: k}

    class Many(Exception):
        pass

    def burst(j, length, step):
        while True:
            z = answers(length, npb) if answers else zeros(length)
            n = 0 if silent else int(rng.binomial(npb, 1 - lose)) if lose else npb
            if n != npb:
                rec(0xD0 | j, length >> 8, length & 255, 0, 0, n, step)
                thrown[0] += 1; row[0] += 1
                if row[0] == 16:
                    raise Many
                continue
            row[0] = 0
            a, b = z.get(j, 0), z.get(j + 1, 0)
            rec(0xB0 | j, length >> 8, length & 255, a, b, npb - a - b, step)
            return a, b, npb - a - b

    error = 0
    try:
        for j in range(8):
            lo, hi = (j + 1) * told >> 8, (j + 2) * told >> 8
            while hi - lo >= 2:
                m = (lo + hi) >> 1
                a, b, _ = burst(j, m, 0)
                if b < a:
                    lo = m
                else:
                    hi = m
            es, el = 0xFFFF, 0
            for step, length, way in ((1, hi, -1), (2, hi + 1, 1)):
                run = 0
                while run < keep:
                    n, not_small, not_large = 0, 0, 0
                    while n < bmin or (n < bmax and not (not_small and not_large)):
                        a, b, c = burst(j, length, step)
                        n += 1; not_small |= b or c; not_large |= a or c
                    if not_small:
                        es = min(es, length)
                    if not_large:
                        el = max(el, length)
                    run = 0 if (not_small if step == 1 else not_large) else run + 1
                    length += way
            rec(0xE0 | j, (es - 1) >> 8, (es - 1) & 255, (el + 1) >> 8, (el + 1) & 255, thrown[0] >> 8, thrown[0] & 255)
    except Many:
        error = 2
    rec(0xF0, error, 0, 0, 0, thrown[0] >> 8, thrown[0] & 255)
    return lines + ["STATUS " + STATUS, "LATE 0 0", "END complete records=%d left=0 seconds=1.00" % seq[0]]
