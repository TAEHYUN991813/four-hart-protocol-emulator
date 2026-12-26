# inv_ra 명세의 두 예제(프레임, 검사값, 심벌 비트)를 계산해 출력하는 스크립트

def crc12(data):
    reg = 0xFFF
    for byte in data:
        for i in range(8):
            fb = ((reg >> 11) ^ (byte >> i)) & 1
            reg = (reg << 1) & 0xFFF
            if fb:
                reg ^= 0x807
    return reg

def frame(h0, payload=()):
    head = [h0, len(payload)]
    crc = crc12(head)
    total = sum(payload) % 255
    sym = []
    for b in head:
        sym += [b & 15, b >> 4]
    sym += [crc & 15, (crc >> 4) & 15, crc >> 8]
    for b in list(payload) + [total]:
        sym += [b & 15, b >> 4]
    return head, crc, total, sym

def names(n):
    out = ["H0 low", "H0 high", "LEN low", "LEN high", "CRC 3..0", "CRC 7..4", "CRC 11..8"]
    for i in range(n):
        out += ["P%d low" % i, "P%d high" % i]
    return out + ["SUM low", "SUM high"]

def hx(data):
    return " ".join("%02X" % b for b in data)

def show(title, h0, payload=(), wrong_check=False):
    head, crc, total, sym = frame(h0, payload)
    print("**%s**" % title)
    print()
    print("Header %s, CRC 0x%03X, payload %s, sum of payload %d mod 255 = 0x%02X."
          % (hx(head), crc, hx(payload) if payload else "none", sum(payload), total))
    if wrong_check:
        sym[-2] ^= 1
        print("Armed fault 1: bit 0 of symbol SUM low is inverted, so the sum on the wires is 0x%02X."
              % (sym[-2] | sym[-1] << 4))
    print()
    print("```")
    print("no  field      D3 D2 D1 D0")
    for i, (name, s) in enumerate(zip(names(len(payload)), sym), 1):
        print("%2d  %-9s   %d  %d  %d  %d" % (i, name, s >> 3 & 1, s >> 2 & 1, s >> 1 & 1, s & 1))
    print("```")
    print()

def examples():
    print("### Example 1: the node delivers three bytes")
    print()
    cmd = [0x53, 3, 0x11, 0x22, 0xF0]
    print("Computer to node, long before the poll: `%s`" % hx(cmd))
    print()
    show("Frame 1, partner pushes POLL, S=0", 0x02)
    show("Frame 2, partner fetches DATA, S=0, E=0", 0x01, cmd[2:])
    show("Frame 3, partner pushes ACK, S=0 (closing frame)", 0x03)
    print("Node to computer, after frame 3 has ended: `4B`")
    print()
    print("### Example 2: a faulted ACK, then the repeat")
    print()
    pay = [0xA5, 0x5A]
    print("Computer to node, long before frame 1: `46 01`")
    print()
    show("Frame 1, partner pushes DATA, S=0", 0x01, pay)
    print("Node to computer, after frame 1 has ended: `%s`" % hx([0x52, len(pay)] + pay))
    print()
    show("Frame 2, partner fetches ACK, S=0, E=1, with the fault", 0x23, wrong_check=True)
    print("Node to computer, after frame 2 has ended: `46 01`")
    print()
    print("The partner discards frame 2. It starts frame 3 at least 10 ms after frame 1 ended.")
    print()
    show("Frame 3, partner pushes DATA again, S=0", 0x01, pay)
    show("Frame 4, partner fetches ACK, S=0, E=1", 0x23)
    print("Node to computer for frames 3 and 4: nothing, since the payload is a repeat.")

if __name__ == "__main__":
    examples()
