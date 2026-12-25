#!/usr/bin/env python3
# 브라우저 시연(docs/demo/index.html)을 만드는 도구: 칩 모형, 프로그램, 호스트, 화면을 파일 하나로 묶음
"""Build docs/demo/index.html: one file that runs in a browser, without a server and without a network.

  python3 tools/build_demo.py             needs yosys (made with 0.69), about 15 s
  python3 tools/build_demo.py --check     builds it again and compares it with the file in the repository

What goes in:
  docs/demo/src/page.html   the text and the style
  docs/demo/src/page.js     the sliders, the drawings, the table
  docs/demo/src/host.js     all that is outside the chip: clock, wires, loader, the host with its two secrets
  src/, macro/              the chip, translated by tools/rtl2js.py
  fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe   the program, assembled by tools/peasm.py
  docs/fig/fig_known_answer.png                       the result on the FPGA board

The same search without a browser: node docs/demo/src/test.js (needs node).
"""
import argparse
import base64
import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import rtl2js                                                  # noqa: E402
from peasm import assemble                                     # noqa: E402

PROGRAM = "fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe"
FIGURE = "docs/fig/fig_known_answer.png"
OUT = "docs/demo/index.html"


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf8") as f:
        return f.read()


def main():
    ap = argparse.ArgumentParser(description="Build docs/demo/index.html.")
    ap.add_argument("--yosys", default="yosys")
    ap.add_argument("--check", action="store_true", help="compare with the file in the repository, write nothing")
    a = ap.parse_args()
    version = subprocess.run([a.yosys, "-V"], check=True, capture_output=True, text=True).stdout.split("(")[0].strip()
    chip = rtl2js.Gen(rtl2js.netlist(ROOT, a.yosys)).emit()
    words, _ = assemble(read(PROGRAM))
    scripts = {
        "chip.js": f"// made by tools/rtl2js.py with {version} from src/ and macro/ (memory models: Copyright IHP PDK Authors, Apache License 2.0): do not edit\n" + chip,
        "program.js": f"// {PROGRAM}, assembled by tools/peasm.py\nconst PROGRAM=" + json.dumps(words, separators=(",", ":")) + ";\n",
        "host.js": read("docs/demo/src/host.js"),
        "page.js": read("docs/demo/src/page.js"),
    }
    page = read("docs/demo/src/page.html")
    for name, text in scripts.items():
        tag = f'<script src="{name}"></script>'
        assert page.count(tag) == 1 and "</script" not in text, name
        page = page.replace(tag, "<script>\n" + text + "</script>")
    with open(os.path.join(ROOT, FIGURE), "rb") as f:
        page = page.replace('src="fig_known_answer.png"', 'src="data:image/png;base64,' + base64.b64encode(f.read()).decode() + '"')
    assert not re.search(r'(src|href)="(?!data:|https?:|#)', page), "the page must not need a second file"
    out = os.path.join(ROOT, OUT)
    if a.check:
        same = os.path.exists(out) and read(OUT) == page
        print("SAME" if same else "DIFFERENT", OUT, f"({version})")
        return 0 if same else 1
    with open(out, "w", encoding="utf8") as f:
        f.write(page)
    print(OUT, len(page) // 1024, "KB,", version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
