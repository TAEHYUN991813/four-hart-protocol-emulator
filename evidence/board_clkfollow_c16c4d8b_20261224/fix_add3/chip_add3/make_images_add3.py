# (ADD3) 고친 clkfollow_tx.pe 의 보드판과 k = 0 대조판, 옛 펌웨어의 보드판(대조), 메아리판, 시계비판을 보드 이미지 json 으로 만드는 스크립트
"""Build the four chip images of the board test (no hardware access).

  cf_main  firmware clkfollow_tx.pe of r5_clkfollow_sub2 with '.equ REF, 4' -> '.equ REF, 2' and
           '.equ OUT, 5' -> '.equ OUT, 1' (each found exactly once; nothing else changed)
  cf_ctl   cf_main with 'tfk r7, r2' -> 'tfk r7, r7' (exactly once): k = 0, the registered control
  cf_echo  chip/cf_echo.pe: P2 copied to P1 (wiring check and wire latency)
  cf_cal   chip/cf_cal.pe: P1 toggles every 20000 clocks (clock ratio)

Assembled with tools/peasm.py of the r5 tree (repo 042dc351 + new files, src tree 8c316b21 = the
bit's src); the words are compared with the assembler of 07_WT/v4_pelper_20261222 (the bit's chip
tree) and must be the same. Writes chip/clkfollow_tx_board.pe, chip/clkfollow_tx_board_ctl.pe and
chip/images_board_clkfollow.json, prints one line per image.
usage: python3 chip/make_images.py"""
import hashlib, importlib.util, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__))
R = "<work>"
SRC = R + "/GATE/v3v4_20261222/r6_clkfollow_fix_1224/clkfollow_tx.pe"
OLD = R + "/GATE/v3v4_20261222/r5_clkfollow_sub2/clkfollow_tx.pe"   # the first version, sha dab7b67d...
SRC_SHA = "d779f8e9b54660fce8e31f89bd8ec455c61d3c89bb3e136ceef62bfc267dcd6e"
ASM_A = R + "/GATE/v3v4_20261222/r5_clkfollow_sub2/tree/tools/peasm.py"
ASM_B = R + "/07_WT/v4_pelper_20261222/tools/peasm.py"
PIN_SUBST = ((".equ REF, 4", ".equ REF, 2"), (".equ OUT, 5", ".equ OUT, 1"))
CTL_SUBST = ("tfk r7, r2", "tfk r7, r7")


def load_asm(path, name):
    sys.dont_write_bytecode = True
    s = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m.assemble


def subst(text, pairs):
    for old, new in pairs:
        n = text.count(old)
        assert n == 1, f"{old!r} found {n} times"
        text = text.replace(old, new)
    return text


def main():
    raw = open(SRC, "rb").read()
    assert hashlib.sha256(raw).hexdigest() == SRC_SHA, "clkfollow_tx.pe is not the registered file"
    text = raw.decode("utf8")
    main_t = subst(text, PIN_SUBST)
    ctl_t = subst(main_t, (CTL_SUBST,))
    old_t = subst(open(OLD, encoding="utf8").read(), PIN_SUBST)
    open(os.path.join(HERE, "clkfollow_tx_board.pe"), "w", encoding="utf8").write(main_t)
    open(os.path.join(HERE, "clkfollow_tx_board_ctl.pe"), "w", encoding="utf8").write(ctl_t)
    texts = {"cf_main": main_t, "cf_ctl": ctl_t, "cf_old": old_t,
             "cf_echo": open(os.path.join(HERE, "..", "chip", "cf_echo.pe"), encoding="utf8").read(),
             "cf_cal": open(os.path.join(HERE, "..", "chip", "cf_cal.pe"), encoding="utf8").read()}
    asm_a, asm_b = load_asm(ASM_A, "peasm_r5"), load_asm(ASM_B, "peasm_v4")
    img = {}
    for k, t in texts.items():
        wa, la = asm_a(t, {})
        wb, _ = asm_b(t, {})
        assert wa == wb, f"{k}: the two assemblers differ"
        img[k] = {"words": wa, "hart1": la.get("hart1", 0), "harts": 1}
        print(f"IMAGE {k} words {len(wa)} text_sha256 {hashlib.sha256(t.encode()).hexdigest()[:16]} "
              f"words_sha256 {hashlib.sha256(json.dumps(wa).encode()).hexdigest()[:16]}")
    d = [i for i, (a, b) in enumerate(zip(img["cf_main"]["words"], img["cf_ctl"]["words"])) if a != b]
    assert len(img["cf_main"]["words"]) == len(img["cf_ctl"]["words"]) and len(d) == 1, d
    print(f"CTL differs from MAIN in word {d[0]} only: {img['cf_main']['words'][d[0]]:#06x} -> {img['cf_ctl']['words'][d[0]]:#06x}")
    dst = os.path.join(HERE, "images_board_clkfollow.json")
    json.dump(img, open(dst, "w"), sort_keys=True)
    print("IMAGES_OK", dst, hashlib.sha256(open(dst, "rb").read()).hexdigest())


if __name__ == "__main__":
    main()
