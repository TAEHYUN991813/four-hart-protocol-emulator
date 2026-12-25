#!/usr/bin/env python3
# falling edge 레지스터를 값 그대로 rising edge 만으로 다시 쓴 RTL 사본을 만드는 도구
"""usage: half_clock.py <RTL folder> <output folder>

The proof tools take one step per clock, at the rising edge. The chip has six registers that change at the falling edge:
  project.v    pins_fm, pins_fs   the pins sampled half a clock later, two flip-flops
  pe_pad.v     pin_x              the half-clock part of the pads (one register in each core; the one of core 1 drives nothing)
  pe_pblock.v  pin_x              the half-clock part of the Protocol Block's pins (one register in each of the two blocks)
Read as they are, those tools would let them change at the rising edge, with the pins of the rising edge. This copy says the same as
the chip at every rising edge, with registers of the rising edge only:
  a new input uio_fall is the value of the pins at the falling edge before; pins_fm is that value (0 in reset), and pins_fs, the
  value pins_fm had one falling edge earlier, is a register that takes pins_fm at each rising edge;
  pin_x_q is the value of pin_x in the first half of a clock, and pin_x = pin_x_q ^ xpend its value in the second half, which is what
  every rising edge sees.
lockstep_tb.v runs the copy and the chip side by side. Every edit must match exactly once, or the tool stops."""
import re, os, shutil, sys

EDITS = {
    'project.v': [
        (r'( *input  wire \[7:0\] uio_in,[^\n]*\n)', r'\1    input  wire [7:0] uio_fall, // the pins at the falling edge before\n'),
        (r'  reg \[7:0\] pins_fm, pins_fs;\n  always @\(negedge clk or negedge rst_s\) begin\n    if \(!rst_s\) begin\n      pins_fm <= 8\'d0;\n      pins_fs <= 8\'d0;\n'
         r'    end else begin\n      pins_fm <= pins_d;\n      pins_fs <= pins_fm;\n    end\n  end\n',
         "  wire [7:0] pins_fm = rst_s ? uio_fall : 8'd0;   // pins_d is the pin: the delay lines have no delay here\n  reg  [7:0] pins_fs;\n"
         "  always @(posedge clk or negedge rst_s)\n    if (!rst_s) pins_fs <= 8'd0;\n    else pins_fs <= pins_fm;\n")],
    'pe_pad.v': [
        (r'output reg  \[7:0\] pin_x\n', 'output wire [7:0] pin_x\n'),
        (r'  always @\(negedge clk or negedge rst_n\)\n    if \(!rst_n\) pin_x <= 8\'d0;\n    else pin_x <= pin_x \^ xpend;\n',
         "  reg  [7:0] pin_x_q;\n  assign pin_x = pin_x_q ^ xpend;\n  always @(posedge clk or negedge rst_n)\n    if (!rst_n) pin_x_q <= 8'd0;\n    else pin_x_q <= pin_x;\n")],
    'pe_pblock.v': [
        (r'output reg  \[7:0\] pin_x,', 'output wire [7:0] pin_x,'),
        (r'  always @\(negedge clk or negedge rst_n\)\n    if \(!rst_n\) pin_x <= 8\'d0;\n    else pin_x <= pin_x \^ xpend;\n',
         "  reg  [7:0] pin_x_q;\n  assign pin_x = pin_x_q ^ xpend;\n  always @(posedge clk or negedge rst_n)\n    if (!rst_n) pin_x_q <= 8'd0;\n    else pin_x_q <= pin_x;\n")]}


def main():
    src, out = sys.argv[1:3]; os.makedirs(out, exist_ok=True)
    for f in sorted(os.listdir(src)):
        if f.endswith('.v'): shutil.copyfile(os.path.join(src, f), os.path.join(out, f))
    for f, edits in EDITS.items():
        s = open(os.path.join(out, f), encoding='utf8').read()
        for a, b in edits:
            s, n = re.subn(a, b, s)
            if n != 1: raise SystemExit(f'HALF_CLOCK ERROR {f}: {n} places match {a[:60]!r}')
        open(os.path.join(out, f), 'w', encoding='utf8').write(s)
    left = [f'{f}:{i}' for f in sorted(os.listdir(out)) if f.endswith('.v') and not f.startswith('RM_IHPSG13_')
            for i, l in enumerate(open(os.path.join(out, f), encoding='utf8'), 1) if re.search(r'^[^/]*negedge clk', l)]
    if left: raise SystemExit(f'HALF_CLOCK ERROR falling edges left: {left}')
    print('HALF_CLOCK PASS', sum(map(len, EDITS.values())), 'edits, no falling edge left')


main()
