#!/usr/bin/env python3
# 반례 탐색의 시작 상태가 원래 RTL 이 reset 부터 실제로 가는 상태인지, 같은 입력을 넣은 Icarus 시뮬레이션으로 확인하는 시험대를 만드는 도구
"""usage: start_state.py <copy.aig> <copy.map> <registers of the chip> <testbench.v>

The searches for the planted faults start from a state that core_iso.py computes (started). The test bench gives the RTL of src/, with its falling
edges and the simulation models of the memories, the same inputs from the reset on, and compares every register of the chip with that state,
half a clock after the last rising edge, when the falling-edge registers have the values that the next rising edge sees."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core_iso import PROGRAM, Chip, in_use, started

copy = Chip(*sys.argv[1:3]); regs = [l.strip().split('/', 1)[1] for l in open(sys.argv[3], encoding='utf8') if '$' not in l]; wave = in_use(); N = len(wave)
state = started(copy, regs); vector = lambda f: f"{N}'h{sum(f(w) << t for t, w in enumerate(wave)):x}"
MEM = {'u_prog.u_sram': 1024, 'u_prog1.u_sram': 1024, 'u_shm.u_sram.u_sram': 512, 'u_shm1.u_sram.u_sram': 512, 'u_capmem.u_sram': 512}; ARRAY = 'i_SRAM_1P_behavioral_bm_bist.memory'
tb = ['`timescale 1ns/1ps', 'module tb;', '  reg clk = 0, rst_n = 0; reg [7:0] ui_in = 0, uio_in = 0; wire [7:0] uo_out, uio_out, uio_oe; integer t, bad = 0;', '  always #10 clk = ~clk;',
      '  tt_um_taehyun9999_protocol_emulator dut (.ui_in(ui_in), .uo_out(uo_out), .uio_in(uio_in), .uio_out(uio_out), .uio_oe(uio_oe), .ena(1\'b1), .clk(clk), .rst_n(rst_n));',
      f'  localparam [{N - 1}:0] RST = {vector(lambda w: w[0])}, SCK = {vector(lambda w: w[1] & 1)}, CS = {vector(lambda w: w[1] >> 1 & 1)}, MOSI = {vector(lambda w: w[1] >> 2 & 1)}, P0 = {vector(lambda w: w[2])};', '  initial begin']
tb += [f'    for (t = 0; t < {n}; t = t + 1) dut.{m}.{ARRAY}[t] = 16\'d0;' for m, n in MEM.items()] + [f"    dut.u_prog.u_sram.{ARRAY}[{i}] = 16'h{w:04x};" for i, w in enumerate(PROGRAM)]
tb += [f'    for (t = 0; t < {N}; t = t + 1) begin rst_n = RST[t]; ui_in[2:0] = {{MOSI[t], CS[t], SCK[t]}}; uio_in[0] = P0[t]; @(posedge clk); #1; end', '    @(negedge clk); #1;']
tb += [f"    if (dut.{n} !== {len(copy.net[n])}'h{x:x}) begin bad = bad + 1; $display(\"DIFFERENT {n} %h, expected {x:x}\", dut.{n}); end" for n, x in state.items()]
tb += [f'    $display("START_STATE %s: {len(state)} registers of the RTL after {N} clocks from the reset, %0d differ; {sum(x != 0 for x in state.values())} of them are not 0; launcher locked %b, line receive %b", bad == 0 ? "PASS" : "FAIL", bad, dut.u_pel.locked, dut.lm_rx);', '    $finish;', '  end', 'endmodule']
open(sys.argv[4], 'w', encoding='utf8').write('\n'.join(tb) + '\n')
