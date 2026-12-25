#!/usr/bin/env python3
# falling edge 를 다시 쓴 사본이 매 클록 원래 칩과 같은지, 저장소의 시험을 두 벌에 함께 돌려 견주게 하는 도구
"""usage: lockstep.py <repository> <half-clock copy of src> <registers> <work folder>
Makes in <work folder> a copy of the repository's test bench that also holds the half-clock copy of the chip (half_clock.py). Both
chips get the same inputs; at every rising clock edge every register of the chip (<registers>: the .regnets file of export_chip.sh)
and every output pin must be the same in both. Then, in <work folder>/test: make NODUMP=1 COCOTB_TEST_MODULES=<a test>.
The line LOCKSTEP at the end of the simulation counts the clocks, the differences and the clocks in which a falling edge mattered."""
import os, re, shutil, sys

repo, half, regs, work = sys.argv[1:5]
MOD = ('tt_um_taehyun9999_protocol_emulator', 'pe_core', 'pe_pad', 'pe_pblock')          # the modules that the copy changes, and their parents
FILE = ('project.v', 'pe_core.v', 'pe_pad.v', 'pe_pblock.v')
os.makedirs(work)
for d in ('src', 'macro', 'firmware', 'tools', 'info.yaml', 'spec', 'host', 'docs'):
    if os.path.exists(os.path.join(repo, d)): os.symlink(os.path.realpath(os.path.join(repo, d)), os.path.join(work, d))
shutil.copytree(os.path.join(repo, 'test'), os.path.join(work, 'test'), ignore=shutil.ignore_patterns('sim_build*', '__pycache__', '*.fst', 'results.xml'))
s = ''
for f in FILE:
    t = open(os.path.join(half, f), encoding='utf8').read()
    for m in MOD: t = re.sub(rf'^(\s*(?:module )?){m}(?= )', rf'\1{m}_h', t, flags=re.M)
    s += t
names = [l.strip().split('/', 1)[1] for l in open(regs, encoding='utf8') if '$' not in l]
b = ['  // ---- the half-clock copy beside the chip (lockstep.py) ----', '  reg [7:0] uio_fall = 8\'dx; always @(negedge clk) uio_fall <= uio_in;', '  wire [7:0] h_uo, h_out, h_oe;',
     f'  {MOD[0]}_h half (.ui_in(ui_in), .uo_out(h_uo), .uio_in(uio_in), .uio_fall(uio_fall), .uio_out(h_out), .uio_oe(h_oe), .ena(ena), .clk(clk), .rst_n(rst_n));',
     '  integer ls_clk = 0, ls_bad = 0, ls_flip = 0, ls_pin = 0;', '  always @(posedge clk) begin', '    ls_clk = ls_clk + 1;',
     '    if ((user_project.u_core.u_pad.xpend | user_project.u_pblock.xpend | user_project.u_pblock1.xpend) != 8\'d0) ls_flip = ls_flip + 1;',
     '    if (user_project.pins_fs != user_project.pins_s) ls_pin = ls_pin + 1;',
     '    if ({uo_out, uio_out, uio_oe} !== {h_uo, h_out, h_oe}) begin ls_bad = ls_bad + 1; if (ls_bad < 20) $display("LOCKSTEP_DIFF t=%0t outputs", $time); end']
b += [f'    if (user_project.{n} !== half.{n}) begin ls_bad = ls_bad + 1; if (ls_bad < 20) $display("LOCKSTEP_DIFF t=%0t {n} %h %h", $time, user_project.{n}, half.{n}); end' for n in names]
b += ['  end', f'  final $display("LOCKSTEP %s: {len(names)} registers and the outputs at %0d clock edges, %0d differences; %0d clocks with a pin that changes at the falling edge, %0d with a pin whose two samples differ",',
      '                 ls_bad == 0 ? "PASS" : "FAIL", ls_clk, ls_bad, ls_flip, ls_pin);', 'endmodule']
p = os.path.join(work, 'test', 'tb.v'); t = open(p, encoding='utf8').read(); i = t.rindex('endmodule')
open(p, 'w', encoding='utf8').write(t[:i] + '\n'.join(b) + t[i + len('endmodule'):] + '\n' + s)
print(f'LOCKSTEP bench with {len(names)} registers in {work}')
