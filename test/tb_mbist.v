// MBIST(pe_mbist 제어기와 매크로별 collar pe_mbist_col)와 SRAM 매크로 5개(1024x16 두 개, 512x16 세 개)를 int5 배치 순서로 묶은 단독 시험 wrapper
`default_nettype none
`timescale 1ns/10ps

// Macro numbers as in docs/mbist.md: 0 core 0 program (1024), 1 core 0 shared SRAM (512),
// 2 capture SRAM (512), 3 core 1 program (1024), 4 core 1 shared SRAM (512).
// MODEL_PDK: the PDK wrappers with their behavioural core (-DFUNCTIONAL); otherwise the
// fault-injecting copy test/sram_fault_bm_bist.v for every macro.
// The functional port of all five macros is one bus driven by the test (f_*), with the
// chip's gate A_MEN = f_men[i] & ~func_hold[i]. rule_err counts violations of the
// datasheet rule around A_BIST_EN changes, x_err reads that returned X, reset_err edges
// with reset low at which a BIST pin of a collar was not 0 (reset_clk counts those edges).
// The BIST pins of macro i come from collar u_c<i>, chained as in src/project.v
// (u_c0 -> u_c1 -> u_c2 and u_c3 -> u_c4, the two ends ORed into the controller).
module tb_mbist;
  reg         clk = 1'b0;
  reg         rst_n = 1'b0;
  reg         start = 1'b0;
  reg  [7:0]  cfg = 8'd0;
  reg  [3:0]  rd_idx = 4'd0;
  reg  [4:0]  f_men = 5'd0;
  reg         f_wen = 1'b0, f_ren = 1'b0;
  reg  [9:0]  f_addr = 10'd0;
  reg  [15:0] f_din = 16'd0;

  wire [7:0]  rd_byte;
  wire        busy, done, run, alg, allbg;
  wire [4:0]  bist_en, func_hold;
  wire [4:0]  men, wen, ren;                   // BIST pins of macro i
  wire [9:0]  a0, a1, a2, a3, a4;
  wire [15:0] d0, d1, d2, d3, d4;
  wire [15:0] s0, s1, s2, s3, s4;              // syndrome chain
  wire [79:0] dout;
  wire [4:0]  a_men = f_men & ~func_hold;

  pe_mbist #(.NMAC(5), .BIG(5'b01001)) dut (
      .clk(clk), .rst_n(rst_n), .start(start), .cfg(cfg), .rd_idx(rd_idx), .rd_byte(rd_byte),
      .busy(busy), .done(done), .bist_en(bist_en), .func_hold(func_hold), .bist_run(run),
      .bist_alg(alg), .bist_allbg(allbg), .syn(s2 | s4));

  pe_mbist_col #(.BIG(1'b1)) u_c0 (.clk(clk), .rst_n(rst_n), .en(bist_en[0]), .run(run),
      .alg(alg), .allbg(allbg), .bist_men(men[0]), .bist_wen(wen[0]), .bist_ren(ren[0]),
      .bist_addr(a0), .bist_din(d0), .dout(dout[15:0]), .syn_in(16'd0), .syn_out(s0));
  pe_mbist_col #(.BIG(1'b0)) u_c1 (.clk(clk), .rst_n(rst_n), .en(bist_en[1]), .run(run),
      .alg(alg), .allbg(allbg), .bist_men(men[1]), .bist_wen(wen[1]), .bist_ren(ren[1]),
      .bist_addr(a1), .bist_din(d1), .dout(dout[31:16]), .syn_in(s0), .syn_out(s1));
  pe_mbist_col #(.BIG(1'b0)) u_c2 (.clk(clk), .rst_n(rst_n), .en(bist_en[2]), .run(run),
      .alg(alg), .allbg(allbg), .bist_men(men[2]), .bist_wen(wen[2]), .bist_ren(ren[2]),
      .bist_addr(a2), .bist_din(d2), .dout(dout[47:32]), .syn_in(s1), .syn_out(s2));
  pe_mbist_col #(.BIG(1'b1)) u_c3 (.clk(clk), .rst_n(rst_n), .en(bist_en[3]), .run(run),
      .alg(alg), .allbg(allbg), .bist_men(men[3]), .bist_wen(wen[3]), .bist_ren(ren[3]),
      .bist_addr(a3), .bist_din(d3), .dout(dout[63:48]), .syn_in(16'd0), .syn_out(s3));
  pe_mbist_col #(.BIG(1'b0)) u_c4 (.clk(clk), .rst_n(rst_n), .en(bist_en[4]), .run(run),
      .alg(alg), .allbg(allbg), .bist_men(men[4]), .bist_wen(wen[4]), .bist_ren(ren[4]),
      .bist_addr(a4), .bist_din(d4), .dout(dout[79:64]), .syn_in(s3), .syn_out(s4));

`ifdef MODEL_PDK
  `define MAC1K RM_IHPSG13_1P_1024x16_c2_bm_bist
  `define MAC512 RM_IHPSG13_1P_512x16_c2_bm_bist
`else
  `define MAC1K SRAM_1P_fault_bm_bist #(.P_DATA_WIDTH(16), .P_ADDR_WIDTH(10))
  `define MAC512 SRAM_1P_fault_bm_bist #(.P_DATA_WIDTH(16), .P_ADDR_WIDTH(9))
`endif

  `MAC1K u_m0 (.A_CLK(clk), .A_MEN(a_men[0]), .A_WEN(f_wen), .A_REN(f_ren), .A_ADDR(f_addr),
      .A_DIN(f_din), .A_DLY(1'b1), .A_DOUT(dout[15:0]), .A_BM(16'hFFFF), .A_BIST_CLK(clk),
      .A_BIST_EN(bist_en[0]), .A_BIST_MEN(men[0]), .A_BIST_WEN(wen[0]), .A_BIST_REN(ren[0]),
      .A_BIST_ADDR(a0), .A_BIST_DIN(d0), .A_BIST_BM(16'hFFFF));
  `MAC512 u_m1 (.A_CLK(clk), .A_MEN(a_men[1]), .A_WEN(f_wen), .A_REN(f_ren), .A_ADDR(f_addr[8:0]),
      .A_DIN(f_din), .A_DLY(1'b1), .A_DOUT(dout[31:16]), .A_BM(16'hFFFF), .A_BIST_CLK(clk),
      .A_BIST_EN(bist_en[1]), .A_BIST_MEN(men[1]), .A_BIST_WEN(wen[1]), .A_BIST_REN(ren[1]),
      .A_BIST_ADDR(a1[8:0]), .A_BIST_DIN(d1), .A_BIST_BM(16'hFFFF));
  `MAC512 u_m2 (.A_CLK(clk), .A_MEN(a_men[2]), .A_WEN(f_wen), .A_REN(f_ren), .A_ADDR(f_addr[8:0]),
      .A_DIN(f_din), .A_DLY(1'b1), .A_DOUT(dout[47:32]), .A_BM(16'hFFFF), .A_BIST_CLK(clk),
      .A_BIST_EN(bist_en[2]), .A_BIST_MEN(men[2]), .A_BIST_WEN(wen[2]), .A_BIST_REN(ren[2]),
      .A_BIST_ADDR(a2[8:0]), .A_BIST_DIN(d2), .A_BIST_BM(16'hFFFF));
  `MAC1K u_m3 (.A_CLK(clk), .A_MEN(a_men[3]), .A_WEN(f_wen), .A_REN(f_ren), .A_ADDR(f_addr),
      .A_DIN(f_din), .A_DLY(1'b1), .A_DOUT(dout[63:48]), .A_BM(16'hFFFF), .A_BIST_CLK(clk),
      .A_BIST_EN(bist_en[3]), .A_BIST_MEN(men[3]), .A_BIST_WEN(wen[3]), .A_BIST_REN(ren[3]),
      .A_BIST_ADDR(a3), .A_BIST_DIN(d3), .A_BIST_BM(16'hFFFF));
  `MAC512 u_m4 (.A_CLK(clk), .A_MEN(a_men[4]), .A_WEN(f_wen), .A_REN(f_ren), .A_ADDR(f_addr[8:0]),
      .A_DIN(f_din), .A_DLY(1'b1), .A_DOUT(dout[79:64]), .A_BM(16'hFFFF), .A_BIST_CLK(clk),
      .A_BIST_EN(bist_en[4]), .A_BIST_MEN(men[4]), .A_BIST_WEN(wen[4]), .A_BIST_REN(ren[4]),
      .A_BIST_ADDR(a4[8:0]), .A_BIST_DIN(d4), .A_BIST_BM(16'hFFFF));

  // Datasheet rule, sampled at each clock edge as the macro sees it: when A_BIST_EN of a
  // macro differs between two edges, neither edge may have an operation on either port.
  // Also: one BIST_EN at a time, no BIST access to a 512-word macro above word 511.
  reg  [4:0]  en_p = 5'd0, op_p = 5'd0;
  integer     rule_err = 0, x_err = 0, reset_err = 0, reset_clk = 0, k;
  reg         rd_p = 1'b0;
  always @(posedge clk) begin
    if (!rst_n) begin
      reset_clk = reset_clk + 1;
      if (|{men, wen, ren, a0, a1, a2, a3, a4, d0, d1, d2, d3, d4}) reset_err = reset_err + 1;
    end
    for (k = 0; k < 5; k = k + 1) begin
      if (bist_en[k] != en_p[k] && (op_p[k] || a_men[k] || men[k]))
        rule_err = rule_err + 1;
    end
    if ((bist_en & (bist_en - 5'd1)) != 5'd0) rule_err = rule_err + 1;
    if ((men[1] && a1[9]) || (men[2] && a2[9]) || (men[4] && a4[9])) rule_err = rule_err + 1;
    // a read issued at the previous edge must not return X
    if (rd_p && ^(dout[16 * dut.mac +: 16]) === 1'bx) x_err = x_err + 1;
    for (k = 0; k < 5; k = k + 1)
      op_p[k] = a_men[k] || men[k];
    en_p = bist_en;
    rd_p = |(men & ren);
  end

`ifndef NODUMP
  initial begin
    if ($test$plusargs("dump")) begin
      $dumpfile("tb_mbist.fst");
      $dumpvars(0, tb_mbist);
    end
  end
`endif
endmodule
