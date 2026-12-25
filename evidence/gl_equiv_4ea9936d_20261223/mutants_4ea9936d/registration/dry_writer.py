# run_equiv_gl_mutants.sh 안의 사본 생성 파이썬 부분을 그대로 꺼낸 드라이런용 사본(증명은 돌리지 않음)
import hashlib, re, sys
net, out, names = sys.argv[1], sys.argv[2], sys.argv[3:]
src = open(net).read()
# name: (instance, expected cell, operation, arguments), one table per netlist md5
TABLES = {
  "06966f3f": {
    "tie_uo2":      ("_34196_", "sg13cmos5l_buf_1", "tie", ("A", "1'b1")),
    "tie_oe0_d":    ("_31689_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "and_or_st4":   ("_17527_", "sg13cmos5l_and2_1", "type", ("sg13cmos5l_or2_1", {})),
    "swap_st":      ("_17415_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "xnor_xor_td":  ("_16690_", "sg13cmos5l_xnor2_1", "type", ("sg13cmos5l_xor2_1", {"Y": "X"})),
    "swap_txsr0":   ("_27473_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "nand_nor_gpo": ("_18994_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
  },
  "0a081fd1": {
    "tie_uo2":      ("_38453_", "sg13cmos5l_buf_1", "tie", ("A", "1'b1")),
    "tie_pinoe0_d": ("_38248_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "and_or_st4":   ("_21951_", "sg13cmos5l_and2_1", "type", ("sg13cmos5l_or2_1", {})),
    "swap_st":      ("_21854_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "xnor_xor_td":  ("_21194_", "sg13cmos5l_xnor2_1", "type", ("sg13cmos5l_xor2_1", {"Y": "X"})),
    "swap_txsr0":   ("_24441_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "nand_nor_gpo": ("_30679_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_paddr0":  ("_20901_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "xor_xnor_capaddr0": ("_20419_", "sg13cmos5l_xor2_1", "type", ("sg13cmos5l_xnor2_1", {"X": "Y"})),
    "nand_nor_capwe": ("_20312_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
  },
  "e620f13b": {
    "tie_uo2":      ("_36423_", "sg13cmos5l_buf_1", "tie", ("A", "1'b1")),
    "tie_pinoe0_d": ("_35636_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "nand_nor_st4": ("_18996_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_st4":     ("_19025_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "nand_nor_uo6": ("_30471_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_txsr0":   ("_23724_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_gpo":     ("_27339_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_paddr0":  ("_32329_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "swap_p1addr0": ("_32850_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "xor_xnor_capaddr0": ("_31881_", "sg13cmos5l_xor2_1", "type", ("sg13cmos5l_xnor2_1", {"X": "Y"})),
    "swap_capwe":   ("_31811_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_shmaddr0": ("_31253_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "swap_shmwe":   ("_31888_", "sg13cmos5l_nand2b_1", "swap", ("A_N", "B")),
    "and_or_shm1we": ("_31895_", "sg13cmos5l_and3_1", "type", ("sg13cmos5l_or3_1", {})),
    "tie_rsts_d":   ("_35585_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
  },
  "d5e01a4c": {
    "tie_uo2":      ("place7319", "sg13cmos5l_buf_8", "tie", ("A", "1'b1")),
    "tie_pinoe0_d": ("_45322_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "nand_nor_st4": ("_22229_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_st4":     ("_22884_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "nor_nand_uo6": ("_43114_", "sg13cmos5l_nor2_1", "type", ("sg13cmos5l_nand2_1", {})),
    "swap_txsr0":   ("_25007_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_gpo":     ("_22926_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_paddr0":  ("_30472_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_p1addr0": ("_43959_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "xor_xnor_capaddr0": ("_26320_", "sg13cmos5l_xor2_1", "type", ("sg13cmos5l_xnor2_1", {"X": "Y"})),
    "swap_capwe":   ("_40898_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_shmaddr0": ("_24784_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "swap_shmwe":   ("_23984_", "sg13cmos5l_nand2b_1", "swap", ("A_N", "B")),
    "and_or_shm1we": ("_27039_", "sg13cmos5l_and3_1", "type", ("sg13cmos5l_or3_1", {})),
    "tie_rsts_d":   ("_44851_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
  },
  "4ea9936d": {
    "tie_uo2":      ("wire13212", "sg13cmos5l_buf_4", "tie", ("A", "1'b1")),
    "tie_pinoe0_d": ("_45422_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "nand_nor_st4": ("_40776_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_st4":     ("_41131_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "nor_nand_uo6": ("_39462_", "sg13cmos5l_nor2_1", "type", ("sg13cmos5l_nand2_1", {})),
    "swap_txsr0":   ("_25062_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_gpo":     ("_22619_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_paddr0":  ("_24273_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_p1addr0": ("_39965_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "xor_xnor_capaddr0": ("_26141_", "sg13cmos5l_xor2_1", "type", ("sg13cmos5l_xnor2_1", {"X": "Y"})),
    "swap_capwe":   ("_38503_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_shmaddr0": ("_23186_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "swap_shmwe":   ("_22620_", "sg13cmos5l_nand2b_1", "swap", ("A_N", "B")),
    "and_or_shm1we": ("_43019_", "sg13cmos5l_and3_1", "type", ("sg13cmos5l_or3_1", {})),
    "tie_rsts_d":   ("_44955_", "sg13cmos5l_dfrbpq_2", "tie", ("D", "1'b1")),
  },
  "a00336ae": {
    "tie_uo2":      ("place7383", "sg13cmos5l_buf_8", "tie", ("A", "1'b1")),
    "tie_pinoe0_d": ("_45353_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
    "nand_nor_st4": ("_22505_", "sg13cmos5l_nand2_1", "type", ("sg13cmos5l_nor2_1", {})),
    "swap_st4":     ("_22572_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "nor_nand_uo6": ("_43452_", "sg13cmos5l_nor2_1", "type", ("sg13cmos5l_nand2_1", {})),
    "swap_txsr0":   ("_25425_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_gpo":     ("_43454_", "sg13cmos5l_a22oi_1", "swap", ("A1", "B1")),
    "swap_paddr0":  ("_38714_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_p1addr0": ("_37842_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "xor_xnor_capaddr0": ("_26575_", "sg13cmos5l_xor2_1", "type", ("sg13cmos5l_xnor2_1", {"X": "Y"})),
    "swap_capwe":   ("_39361_", "sg13cmos5l_o21ai_1", "swap", ("A1", "B1")),
    "swap_shmaddr0": ("_24282_", "sg13cmos5l_a21oi_1", "swap", ("A1", "B1")),
    "swap_shmwe":   ("_41233_", "sg13cmos5l_nand2b_1", "swap", ("A_N", "B")),
    "and_or_shm1we": ("_41501_", "sg13cmos5l_and2_1", "type", ("sg13cmos5l_or2_1", {})),
    "tie_rsts_d":   ("_44886_", "sg13cmos5l_dfrbpq_1", "tie", ("D", "1'b1")),
  },
}
MUT = {"identity": (None, None, None, None), **TABLES[hashlib.md5(src.encode()).hexdigest()[:8]]}
for name in names:
    if name not in MUT:
        sys.exit(f"unknown mutant {name}; known: {' '.join(MUT)}")
    inst, cell, op, arg = MUT[name]
    text = src
    desc = "unmodified copy"
    if inst:
        pat = re.compile(r"^(\s*)(sg13cmos5l_\w+)(\s+" + re.escape(inst) + r"\s*\()(.*?)(\);)", re.M | re.S)
        hits = list(pat.finditer(src))
        assert len(hits) == 1, f"{name}: {len(hits)} instances named {inst}"
        m = hits[0]
        assert m.group(2) == cell, f"{name}: {inst} is {m.group(2)}, expected {cell}"
        typ, body = m.group(2), m.group(4)
        pins = re.findall(r"\.(\w+)\(([^()]*)\)", body)
        conn = {p: v for p, v in pins}
        if op == "tie":
            pin, val = arg
            desc = f"{inst} {typ}: .{pin}({conn[pin].strip()}) -> .{pin}({val})"
            conn[pin] = val
        elif op == "swap":
            a, b = arg
            desc = f"{inst} {typ}: nets of {a} ({conn[a].strip()}) and {b} ({conn[b].strip()}) swapped"
            conn[a], conn[b] = conn[b], conn[a]
        elif op == "type":
            new, ren = arg
            desc = f"{inst} {typ} -> {new}" + "".join(f", pin {o} -> {n}" for o, n in ren.items())
            typ = new
            conn = {ren.get(p, p): v for p, v in conn.items()}
        new_body = ",\n    ".join(f".{p}({v})" for p, v in conn.items())
        text = src[:m.start()] + m.group(1) + typ + m.group(3) + new_body + m.group(5) + src[m.end():]
        assert text != src
    d = f"{out}/{name}"
    import os
    os.makedirs(d, exist_ok=True)
    open(f"{d}/netlist.v", "w").write(text)
    open(f"{d}/mutation.txt", "w").write(f"{name}: {desc}\nmd5 {hashlib.md5(text.encode()).hexdigest()}\n")
    print(f"{name}: {desc}")
