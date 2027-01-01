#!/usr/bin/env python3
# 브라우저 시연 여섯 쪽(docs/demo/index.html, program.html, draw.html, protocols.html, gates.html, by_ear.html)을 만드는 도구: 칩 모형, 프로그램, 상대, 화면을 쪽마다 파일 하나로 묶음
"""Build the six pages of docs/demo: each is one file that runs in a browser, without a server and without a network.

  python3 tools/build_demo.py             needs yosys (made with 0.69), about 15 s
  python3 tools/build_demo.py --check     builds them again and compares them with the files in the repository

In all six pages:
  src/, macro/              the chip, translated by tools/rtl2js.py

docs/demo/index.html, hide two numbers from the chip:
  docs/demo/src/page.html   the text and the style
  docs/demo/src/page.js     the sliders, the drawings, the table
  docs/demo/src/host.js     all that is outside the chip: clock, wires, loader, the host with its two secrets
  fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe   the program, assembled by tools/peasm.py
  docs/fig/fig_known_answer.png                       the result on the FPGA board

docs/demo/program.html, change the program:
  docs/demo/src/program/page.html, page.js   the text, the style, the drawings
  docs/demo/src/program/asm.js               the assembler, tools/peasm.py written again in JavaScript
  docs/demo/src/program/bench.js             all that is outside the chip: clock, wires, the computer, four devices
  docs/demo/src/program/programs.js          the five programs and the changes to try

docs/demo/draw.html, draw a 0 and a 1 and let the chip send a text with them:
  docs/demo/src/draw/page.html, page.js   the text, the style, the steps to click, the drawing of the wire
  docs/demo/src/draw/pegen.js             the generator, tools/pegen.py written again in JavaScript
  docs/demo/src/draw/reader.js            reads the text back from the wire, with the drawing alone
  docs/demo/src/draw/codes.js             the drawings to start from, the link, one run; asm.js and bench.js are those of program.html

docs/demo/protocols.html, see the protocols that sigrok reads from the pins:
  docs/demo/src/protocols/page.html, page.js   the text, the style, the drawings
  docs/demo/src/protocols/catalog.js           the list: name, pins, program, test, how sigrok is called
  docs/demo/src/protocols/recordings.js        the recorded inputs and outputs, and what sigrok read (record.sh, make.js)
  docs/demo/src/protocols/play.js              one run: the recorded inputs go into the chip, its outputs are compared

docs/demo/gates.html, run the finished layout gate by gate:
  gl/                                      the netlist of the final layout, turned into tables by tools/gl2js.py
  docs/demo/src/gates/die.json             where every cell stands (make_die.py, from the DEF and LEF of the layout)
  docs/demo/src/gates/page.html, page.js   the text, the style, the buttons
  docs/demo/src/gates/die.js               the picture of the layout
  docs/demo/src/gates/gates.js             computes the cells
  docs/demo/src/gates/run.js               one run: the gates and the source with the same inputs; asm.js, bench.js and
                                           programs.js are those of program.html

docs/demo/by_ear.html, make up a protocol that the chip then learns by ear:
  docs/demo/src/by_ear/page.html, page.js, parts.js   the text, the style, the buttons, the labels on the signals
  docs/demo/src/by_ear/device.js, draw.js, learn.js, program.js   the files of the same names in examples/by_ear, written
                                                      again in JavaScript (test_port.js compares their answers)
  docs/demo/src/by_ear/chip.js, run.js                the host of the chip, and one run; asm.js is that of program.html

The same without a browser (needs node): node docs/demo/src/test.js, node docs/demo/src/program/test.js,
node docs/demo/src/draw/test.js, node docs/demo/src/protocols/test.js, node docs/demo/src/gates/test.js and
node docs/demo/src/by_ear/test_page.js.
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
import gl2js                                                   # noqa: E402
import rtl2js                                                  # noqa: E402
from peasm import assemble                                     # noqa: E402

PROGRAM = "fpga/zcu104_demo/pel_auto/spi_device_pel_auto2.pe"
FIGURE = "docs/fig/fig_known_answer.png"
OUT = "docs/demo/index.html"
OUT2 = "docs/demo/program.html"
OUT3 = "docs/demo/protocols.html"
OUT4 = "docs/demo/gates.html"
OUT5 = "docs/demo/draw.html"
OUT6 = "docs/demo/by_ear.html"


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf8") as f:
        return f.read()


def bundle(path, scripts):
    page = read(path)
    for name, text in scripts.items():
        tag = f'<script src="{name}"></script>'
        assert page.count(tag) == 1 and "</script" not in text, name
        page = page.replace(tag, "<script>\n" + text + "</script>")
    with open(os.path.join(ROOT, FIGURE), "rb") as f:
        page = page.replace('src="fig_known_answer.png"', 'src="data:image/png;base64,' + base64.b64encode(f.read()).decode() + '"')
    assert not re.search(r'(src|href)="(?!data:|https?:|#)', page), "the page must not need a second file"
    return page


def main():
    ap = argparse.ArgumentParser(description="Build the six pages of docs/demo.")
    ap.add_argument("--yosys", default="yosys")
    ap.add_argument("--check", action="store_true", help="compare with the files in the repository, write nothing")
    a = ap.parse_args()
    version = subprocess.run([a.yosys, "-V"], check=True, capture_output=True, text=True).stdout.split("(")[0].strip()
    chip = f"// made by tools/rtl2js.py with {version} from src/ and macro/ (memory models: Copyright IHP PDK Authors, Apache License 2.0): do not edit\n" + rtl2js.Gen(rtl2js.netlist(ROOT, a.yosys)).emit()
    words, _ = assemble(read(PROGRAM))
    pages = {OUT: bundle("docs/demo/src/page.html", {
        "chip.js": chip,
        "program.js": f"// {PROGRAM}, assembled by tools/peasm.py\nconst PROGRAM=" + json.dumps(words, separators=(",", ":")) + ";\n",
        "host.js": read("docs/demo/src/host.js"),
        "page.js": read("docs/demo/src/page.js"),
    })}
    pages[OUT2] = bundle("docs/demo/src/program/page.html", {
        "chip.js": chip, **{n: read("docs/demo/src/program/" + n) for n in ("asm.js", "bench.js", "programs.js", "page.js")}})
    pages[OUT3] = bundle("docs/demo/src/protocols/page.html", {
        "chip.js": chip, **{n: read("docs/demo/src/protocols/" + n) for n in ("catalog.js", "recordings.js", "play.js", "page.js")}})
    pages[OUT4] = bundle("docs/demo/src/gates/page.html", {
        "chip.js": chip, "tables.js": gl2js.script(gl2js.tables(ROOT)),
        **{n: read("docs/demo/src/program/" + n) for n in ("asm.js", "bench.js", "programs.js")},
        **{n: read("docs/demo/src/gates/" + n) for n in ("gates.js", "die.js", "run.js", "page.js")}})
    pages[OUT5] = bundle("docs/demo/src/draw/page.html", {
        "chip.js": chip, **{n: read("docs/demo/src/program/" + n) for n in ("asm.js", "bench.js")},
        **{n: read("docs/demo/src/draw/" + n) for n in ("pegen.js", "reader.js", "codes.js", "page.js")}})
    pages[OUT6] = bundle("docs/demo/src/by_ear/page.html", {
        "chip_model.js": chip, "asm.js": read("docs/demo/src/program/asm.js"),
        **{n: read("docs/demo/src/by_ear/" + n) for n in ("chip.js", "device.js", "draw.js", "learn.js", "program.js", "run.js", "parts.js", "page.js")}})
    bad = 0
    for path, page in pages.items():
        out = os.path.join(ROOT, path)
        if a.check:
            same = os.path.exists(out) and read(path) == page
            bad += not same
            print("SAME" if same else "DIFFERENT", path, f"({version})")
            continue
        with open(out, "w", encoding="utf8") as f:
            f.write(page)
        print(path, len(page) // 1024, "KB,", version)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
