// PDK SRAM 행동 모델(SRAM_1P_behavioral_bm_bist)의 사본에 stuck-at, 주소 디코더, coupling, 읽기/쓰기 결함을 주입하는 시험용 모델
//
// Derived from macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v
// (Copyright 2023 IHP PDK Authors, Licensed under the Apache License, Version 2.0).
// The BIST multiplexer and the read/write timing are those of the PDK model; the accesses
// go through do_write and do_read, which add one fault chosen at run time. The fault
// semantics are those of tools/march_model.py (class Mem); test/test_mbist.py compares the
// two. Testbench only: not synthesizable.
//
// Fault registers (set from the test, then a rising edge on f_load re-initializes the
// memory to the power-up pattern of the model and applies the fault):
//   f_kind  0 none, 1 SAF, 2 TF, 3 AF_NA, 4 AF_MAP, 5 AF_MULTI, 6 AF_BIT, 7 CFin, 8 CFid,
//           9 CFst, 10 DRDF, 11 RDF, 12 WDF, 13 IRF, 14 IO
//   f_a, f_b    cell (address, bit) of the fault; for AF_BIT the address bit; for IO the bit
//   f_a2, f_b2  second cell (coupling victim, AF_MAP/AF_MULTI target address)
//   f_v         SAF: stuck value. TF: 1 cannot rise, 0 cannot fall. AF_BIT, IO: stuck value.
//               CFin: 1 rising, 0 falling aggressor transition. CFid: {rising, forced value}.
//               CFst: {aggressor state, forced value}.
`timescale 1ns/10ps
module SRAM_1P_fault_bm_bist #(
    parameter P_DATA_WIDTH = 16,
    parameter P_ADDR_WIDTH = 9
) (
    input  wire [P_ADDR_WIDTH-1:0] A_ADDR,
    input  wire [P_DATA_WIDTH-1:0] A_DIN,
    input  wire [P_DATA_WIDTH-1:0] A_BM,
    input  wire                    A_MEN,
    input  wire                    A_WEN,
    input  wire                    A_REN,
    input  wire                    A_CLK,
    input  wire                    A_DLY,
    output wire [P_DATA_WIDTH-1:0] A_DOUT,
    input  wire                    A_BIST_EN,
    input  wire [P_ADDR_WIDTH-1:0] A_BIST_ADDR,
    input  wire [P_DATA_WIDTH-1:0] A_BIST_DIN,
    input  wire [P_DATA_WIDTH-1:0] A_BIST_BM,
    input  wire                    A_BIST_MEN,
    input  wire                    A_BIST_WEN,
    input  wire                    A_BIST_REN,
    input  wire                    A_BIST_CLK
);

  localparam K_SAF = 4'd1, K_TF = 4'd2, K_AF_NA = 4'd3, K_AF_MAP = 4'd4, K_AF_MULTI = 4'd5,
             K_AF_BIT = 4'd6, K_CFIN = 4'd7, K_CFID = 4'd8, K_CFST = 4'd9, K_DRDF = 4'd10,
             K_RDF = 4'd11, K_WDF = 4'd12, K_IRF = 4'd13, K_IO = 4'd14;
  localparam NW = 1 << P_ADDR_WIDTH;

  reg [P_DATA_WIDTH-1:0] memory [0:NW-1];
  reg [P_DATA_WIDTH-1:0] dr_r;

  reg [3:0] f_kind = 4'd0;
  reg [9:0] f_a = 10'd0, f_a2 = 10'd0;
  reg [3:0] f_b = 4'd0, f_b2 = 4'd0;
  reg [1:0] f_v = 2'd0;
  reg       f_load = 1'b0;

  // BIST-MUX, as in the PDK model
  wire [P_ADDR_WIDTH-1:0] ADDR_MUX = (A_BIST_EN == 1'b1) ? A_BIST_ADDR : A_ADDR;
  wire [P_DATA_WIDTH-1:0] DIN_MUX  = (A_BIST_EN == 1'b1) ? A_BIST_DIN : A_DIN;
  wire [P_DATA_WIDTH-1:0] BM_MUX   = (A_BIST_EN == 1'b1) ? A_BIST_BM : A_BM;
  wire MEN_MUX = (A_BIST_EN == 1'b1) ? A_BIST_MEN : A_MEN;
  wire WEN_MUX = (A_BIST_EN == 1'b1) ? A_BIST_WEN : A_WEN;
  wire REN_MUX = (A_BIST_EN == 1'b1) ? A_BIST_REN : A_REN;
  wire CLK_MUX = (A_BIST_EN == 1'b1) ? A_BIST_CLK : A_CLK;

  task apply_static;
    reg [15:0] t;
    begin
      if (f_kind == K_SAF) begin
        t = memory[f_a]; t[f_b] = f_v[0]; memory[f_a] = t;
      end else if (f_kind == K_CFST && memory[f_a][f_b] == f_v[1]) begin
        t = memory[f_a2]; t[f_b2] = f_v[0]; memory[f_a2] = t;
      end
    end
  endtask

  task init_mem;
    integer i;
    begin
      for (i = 0; i < NW; i = i + 1) memory[i] = (i * 40503) ^ 32'h5A5A;
      apply_static;
    end
  endtask

  initial init_mem;
  always @(posedge f_load) init_mem;

  task do_write(input [P_ADDR_WIDTH-1:0] a_in, input [15:0] d, input [15:0] bm);
    reg [P_ADDR_WIDTH-1:0] a;
    reg [15:0] old, nw, vic;
    reg        multi, rise;
    begin
      if (!(f_kind == K_AF_NA && a_in == f_a)) begin
        multi = (f_kind == K_AF_MULTI && a_in == f_a);
        a = a_in;
        if (f_kind == K_AF_BIT) a[f_b] = f_v[0];
        if (f_kind == K_AF_MAP && a == f_a) a = f_a2;
        old = memory[a];
        nw  = (old & ~bm) | (d & bm);
        if (a == f_a && f_kind == K_TF && old[f_b] != nw[f_b] && nw[f_b] == f_v[0])
          nw[f_b] = old[f_b];
        if (a == f_a && f_kind == K_WDF && bm[f_b] && old[f_b] == nw[f_b])
          nw[f_b] = ~old[f_b];
        memory[a] = nw;
        if (multi) memory[f_a2] = (memory[f_a2] & ~bm) | (d & bm);
        if (a == f_a && (f_kind == K_CFIN || f_kind == K_CFID)) begin
          rise = (f_kind == K_CFIN) ? f_v[0] : f_v[1];
          if (old[f_b] != nw[f_b] && nw[f_b] == rise) begin
            vic = memory[f_a2];
            if (f_kind == K_CFIN) vic[f_b2] = ~vic[f_b2];
            else vic[f_b2] = f_v[0];
            memory[f_a2] = vic;
          end
        end
        apply_static;
      end
    end
  endtask

  task do_read(input [P_ADDR_WIDTH-1:0] a_in, output [15:0] val);
    reg [P_ADDR_WIDTH-1:0] a;
    reg [15:0] t;
    reg        multi;
    begin
      if (f_kind == K_AF_NA && a_in == f_a) begin
        val = 16'h0000;
      end else begin
        multi = (f_kind == K_AF_MULTI && a_in == f_a);
        a = a_in;
        if (f_kind == K_AF_BIT) a[f_b] = f_v[0];
        if (f_kind == K_AF_MAP && a == f_a) a = f_a2;
        val = memory[a];
        if (multi) val = val & memory[f_a2];
        if (a == f_a && f_kind == K_DRDF) begin
          t = memory[a]; t[f_b] = ~t[f_b]; memory[a] = t;
        end else if (a == f_a && f_kind == K_RDF) begin
          t = memory[a]; t[f_b] = ~t[f_b]; memory[a] = t; val = t;
        end else if (a == f_a && f_kind == K_IRF) begin
          val[f_b] = ~val[f_b];
        end
        if (f_kind == K_IO) val[f_b] = f_v[0];
      end
    end
  endtask

  reg [15:0] rv;
  always @(posedge CLK_MUX) begin
    if (MEN_MUX == 1'b1 && WEN_MUX == 1'b1) begin
      if (REN_MUX == 1'b1) dr_r <= (memory[ADDR_MUX] & ~BM_MUX) | (DIN_MUX & BM_MUX);
      do_write(ADDR_MUX, DIN_MUX, BM_MUX);
    end else if (MEN_MUX == 1'b1 && REN_MUX == 1'b1) begin
      do_read(ADDR_MUX, rv);
      dr_r <= rv;
    end
  end

  assign A_DOUT = dr_r;

endmodule
