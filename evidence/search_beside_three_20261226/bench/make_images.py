# 코어 0(찾기 + UART)과 코어 1(I2C + DShot) 프로그램 낱말을 저장소 사본의 어셈블러와 test_four_protocols.py 의 함수 그대로 만드는 도구
# usage: make_images.py <repo copy> <out dir> [nop_pel] [nop_dshot]
import ast
import os
import re
import sys

sys.dont_write_bytecode = True
repo, out = sys.argv[1], sys.argv[2]
flags = set(sys.argv[3:])
sys.path.insert(0, os.path.join(repo, "tools"))
from peasm import assemble  # noqa: E402

# the functions of test_four_protocols.py, taken from its source unchanged (the module itself imports cocotb)
src_path = os.path.join(repo, "test", "test_four_protocols.py")
tree = ast.parse(open(src_path, encoding="utf8").read())
keep = {"fw", "spi_fw", "uart_tx_fw", "dshot_fw", "prefixed", "images"}
body = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in keep]
assert {n.name for n in body} == keep
ns = {"os": os, "re": re, "assemble": assemble, "HERE": os.path.join(repo, "test"),
      "MOSI": 0, "MISO": 1, "SCK": 2, "CS": 3, "UTX": 4, "SCL": 5, "SDA": 6, "DP": 7}
exec(compile(ast.Module(body=body, type_ignores=[]), src_path, "exec"), ns)

# core 1: hart 2 I2C controller, hart 3 DShot600, exactly images() of the test
_, _, w1, h3 = ns["images"](dshot_nop="nop_dshot" in flags)

# core 0: hart 0 the search firmware, hart 1 the UART transmitter prefixed as in images()
pel = open(os.path.join(repo, "fpga", "zcu104_demo", "pel_auto", "spi_device_pel_auto2.pe"), encoding="utf8").read()
assert "hart1:" not in pel
if "nop_pel" in flags:
    lines = pel.split("\n")
    i = [k for k, l in enumerate(lines) if l.startswith("fell:")]
    assert len(i) == 1 and "low MISO" in lines[i[0] + 1]
    lines.insert(i[0] + 1, "        nop")
    pel = "\n".join(lines)
t0 = pel + "\nhart1:\n" + ns["prefixed"](ns["uart_tx_fw"](), "U_")
w0, l0 = assemble(t0, {"U_TX": 4})
h1 = l0["hart1"]
assert len(w0) <= 1024 and len(w1) <= 1024

os.makedirs(out, exist_ok=True)
for name, w in (("core0.hex", w0), ("core1.hex", w1)):
    open(os.path.join(out, name), "w").write("\n".join(f"{x:04x}" for x in w) + "\n")
open(os.path.join(out, "starts.txt"), "w").write(f"h1={h1} h3={h3}\n")
print(f"core0 {len(w0)} words, hart 1 at {h1}; core1 {len(w1)} words, hart 3 at {h3}; flags {sorted(flags)}")
