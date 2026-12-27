#!/usr/bin/env python3
# web.pe 와 page.html 을 칩에 올릴 이미지로 만들고, 실수를 하나씩 심은 사본(대조군)을 함께 어셈블해 images_web.json 과 해시 목록을 쓰는 스크립트
"""usage: python3 make_images.py <repository> [<folder of the results, default: the folder of this file>]

images_web.json: {key: {"words": [...], "hart1": start of hart 1, "what": the mistake, "plant": the same for the judge}}, and the two texts under "page" and "t404" (hex).
Key "web" is web.pe as it is. The other keys are copies with one planted mistake each, made by one exact replacement of text.
images_web.txt lists the SHA-256 of the sources, the number of words and the changed lines of every copy.
The places in the text of the page that web.pe holds as constants are checked against the text here."""
import difflib
import hashlib
import json
import os
import re
import sys

T404 = b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\nConnection: close\r\n\r\n"


def page_text(folder):
    """The whole answer to GET / with visit number 000000 and pin 0: header and page.html."""
    with open(os.path.join(folder, "page.html"), "rb") as f:
        html = f.read()
    return b"HTTP/1.1 200 OK\r\nContent-Type: text/html;charset=utf-8\r\nContent-Length: %d\r\nConnection: close\r\n\r\n" % len(html) + html


# key: (old text, new text, what the mistake is)
BUGS = {
    "bug_ipsum": ("        st r2, BUF+11\n        ldi r0, END\n", "        addi r2, 1\n        st r2, BUF+11\n        ldi r0, END\n", "the header checksum of every answer is wrong by one"),
    "bug_tcpsum": ("        st r2, BUF+37\n        jmp snd\n", "        addi r2, 1\n        st r2, BUF+37\n        jmp snd\n", "the TCP checksum of every answer is wrong by one"),
    "bug_ack": ("        st r4, BUF+33\n        ld r3, BUF+27\n", "        addi r0, 1\n        adc r1, r6\n        st r4, BUF+33\n        ld r3, BUF+27\n", "the acknowledgment number of every answer is one too high (with the right checksum for it)"),
    "bug_char": ("s2:     ldi r2, TXT             ; the page\n", "s2:     ldi r2, WRONG\n        ldi r0, '?'\n        stx r0, 3:[r2]\n        ldi r2, TXT             ; the page\n", "one character of the page is wrong, after its checksum has been made"),
    "bug_nocheck": ("        call sums\n        and r0, r2\n        cmpi r0, 0xFF\n        jnz bad\n        ldi r3, CGOOD\n", "        call sums\n        ldi r3, CGOOD\n", "the program does not look at the TCP checksum of the packets that it gets"),
}


def main(argv):
    here = os.path.dirname(os.path.abspath(__file__))
    out = argv[2] if len(argv) > 2 else here
    sys.path.insert(0, os.path.join(argv[1], "tools"))
    sys.dont_write_bytecode = True
    from peasm import assemble
    with open(os.path.join(here, "web.pe"), encoding="utf-8") as f:
        src = f.read()
    equ = {k: int(v, 0) for k, v in re.findall(r"^\.equ (\w+), (0x[0-9A-Fa-f]+|\d+)", src, re.M)}
    page = page_text(here)
    end, dig, pin = equ["TXT"] + len(page), equ["TXT"] + page.index(b"<b>000000</b>") + 3, equ["TXT"] + page.index(b"Pin P2 is <b>0</b>") + 13
    want = {"TXE": end & 255, "TLENH": len(page) >> 8, "TLENL": len(page) & 255, "DP": dig - 256, "PP": pin - 256}
    for k, v in want.items():
        if equ[k] != v:
            raise SystemExit("IMAGES FAIL web.pe says %s = 0x%02X, page.html needs 0x%02X" % (k, equ[k], v))
    if len(page) % 2 or end > 512 or dig < 256 or len(T404) != 64:
        raise SystemExit("IMAGES FAIL the page has %d bytes: it must be even, end at 512 at most, and its numbers must be in the second half" % len(page))
    wrong = page.index(b"comes from a chip</h1>")                        # the character that bug_char spoils: in page 3 of the memory?
    wrong = page.index(b"You are visit") if equ["TXT"] + wrong < 256 else wrong
    img, lines = {"page": page.hex(), "t404": T404.hex()}, []
    for key in ["web"] + sorted(BUGS):
        s, what = src, "the program as it is"
        if key != "web":
            old, new, what = BUGS[key]
            if s.count(old) != 1:
                raise SystemExit("IMAGES FAIL the place for %s is there %d times" % (key, s.count(old)))
            s = s.replace(old, new)
            if key == "bug_char":                                         # and the right one comes back after the packet, so only the bytes on the line are wrong
                a = "s9:     ldi r0, END\n"
                assert s.count(a) == 1
                s = s.replace(a, "s9:     ldi r2, WRONG\n        ldi r0, '%c'\n        stx r0, 3:[r2]\n        ldi r0, END\n" % page[wrong])
                s = s.replace(".equ TX, 0\n", ".equ TX, 0\n.equ WRONG, 0x%02X\n" % (equ["TXT"] + wrong - 256))
        words, labels = assemble(s, None)
        img[key] = {"words": words, "hart1": labels["hart1"], "what": what, "plant": {} if key == "web" else {key[4:]: wrong if key == "bug_char" else 1}}
        lines.append("%-12s %4d words  sha256 of the words %s  %s" % (key, len(words), hashlib.sha256(json.dumps(words).encode()).hexdigest(), what))
        if key != "web":
            lines += ["             " + x for x in difflib.unified_diff(src.splitlines(), s.splitlines(), lineterm="", n=0) if x[:2] not in ("--", "++", "@@")]
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "images_web.json"), "w") as f:
        json.dump(img, f)
        f.write("\n")
    head = ["%s  %s" % (hashlib.sha256(open(os.path.join(here, n), "rb").read()).hexdigest(), n) for n in ("web.pe", "page.html")]
    with open(os.path.join(out, "images_web.txt"), "w") as f:
        f.write("\n".join(head + ["the answer to GET / has %d bytes, %d of them HTML; visit number at byte %d, pin at byte %d" % (len(page), len(page) - page.index(b"\r\n\r\n") - 4, dig - equ["TXT"], pin - equ["TXT"])] + lines) + "\n")
    print("IMAGES PASS %d programs, web has %d of 1,024 words" % (len(img) - 2, len(img["web"]["words"])))


if __name__ == "__main__":
    main(sys.argv)
