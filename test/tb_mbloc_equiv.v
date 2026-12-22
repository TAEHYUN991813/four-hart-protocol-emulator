// 공유 bus 의 옛 MBIST 제어기(pe_mbist_ref)와 제어기+매크로별 collar 구조를 같은 입력으로 돌려 매 clock 출력과 BIST 핀을 비교하는 등가 시뮬레이션
`default_nettype none
`timescale 1ns/10ps

// pe_mbist_ref is src/pe_mbist.v of commit 605dee8 (one bus to all macros, A_DOUT of the
// five macros into the controller), renamed by run_mbloc_equiv.sh. Both get the same start,
// cfg, rd_idx and A_DOUT words. dout of the macro under test is the expected word of the read
// compared in this clock (taken from the reference) with a bit flipped now and then; the
// other macros get random words. Every clock: rd_byte, busy, done, bist_en, func_hold equal;
// the macro with bist_en = 1 sees on its collar's pins what the reference puts on the bus;
// every other collar keeps its BIST pins at 0. The pins are compared as the macro samples
// them, at the rising edge before it updates anything (the collar drives them from a
// falling-edge stage); while reset is low every BIST pin of every collar must be 0.
module tb_mbloc_equiv;
  reg         clk = 1'b0;
  reg         rst_n = 1'b0;
  reg         start = 1'b0;
  reg  [7:0]  cfg = 8'd0;
  reg  [3:0]  rd_idx = 4'd0;
  reg  [79:0] dout = 80'd0;

  // reference
  wire [7:0]  r_byte;
  wire        r_busy, r_done, r_men, r_wen, r_ren;
  wire [4:0]  r_en, r_hold;
  wire [9:0]  r_addr;
  wire [15:0] r_din;
  pe_mbist_ref #(.NMAC(5), .BIG(5'b01001)) ref0 (
      .clk(clk), .rst_n(rst_n), .start(start), .cfg(cfg), .rd_idx(rd_idx), .rd_byte(r_byte),
      .busy(r_busy), .done(r_done), .bist_en(r_en), .func_hold(r_hold), .bist_men(r_men),
      .bist_wen(r_wen), .bist_ren(r_ren), .bist_addr(r_addr), .bist_din(r_din), .dout(dout));

  // controller and collars, wired as in src/project.v
  wire [7:0]  n_byte;
  wire        n_busy, n_done, run, alg, allbg;
  wire [4:0]  n_en, n_hold, men, wen, ren;
  wire [9:0]  a0, a1, a2, a3, a4;
  wire [15:0] d0, d1, d2, d3, d4, s0, s1, s2, s3, s4;
  pe_mbist #(.NMAC(5), .BIG(5'b01001)) dut (
      .clk(clk), .rst_n(rst_n), .start(start), .cfg(cfg), .rd_idx(rd_idx), .rd_byte(n_byte),
      .busy(n_busy), .done(n_done), .bist_en(n_en), .func_hold(n_hold), .bist_run(run),
      .bist_alg(alg), .bist_allbg(allbg), .syn(s2 | s4));
  pe_mbist_col #(.BIG(1'b1)) u_c0 (.clk(clk), .rst_n(rst_n), .en(n_en[0]), .run(run), .alg(alg),
      .allbg(allbg), .bist_men(men[0]), .bist_wen(wen[0]), .bist_ren(ren[0]), .bist_addr(a0),
      .bist_din(d0), .dout(dout[15:0]), .syn_in(16'd0), .syn_out(s0));
  pe_mbist_col #(.BIG(1'b0)) u_c1 (.clk(clk), .rst_n(rst_n), .en(n_en[1]), .run(run), .alg(alg),
      .allbg(allbg), .bist_men(men[1]), .bist_wen(wen[1]), .bist_ren(ren[1]), .bist_addr(a1),
      .bist_din(d1), .dout(dout[31:16]), .syn_in(s0), .syn_out(s1));
  pe_mbist_col #(.BIG(1'b0)) u_c2 (.clk(clk), .rst_n(rst_n), .en(n_en[2]), .run(run), .alg(alg),
      .allbg(allbg), .bist_men(men[2]), .bist_wen(wen[2]), .bist_ren(ren[2]), .bist_addr(a2),
      .bist_din(d2), .dout(dout[47:32]), .syn_in(s1), .syn_out(s2));
  pe_mbist_col #(.BIG(1'b1)) u_c3 (.clk(clk), .rst_n(rst_n), .en(n_en[3]), .run(run), .alg(alg),
      .allbg(allbg), .bist_men(men[3]), .bist_wen(wen[3]), .bist_ren(ren[3]), .bist_addr(a3),
      .bist_din(d3), .dout(dout[63:48]), .syn_in(16'd0), .syn_out(s3));
  pe_mbist_col #(.BIG(1'b0)) u_c4 (.clk(clk), .rst_n(rst_n), .en(n_en[4]), .run(run), .alg(alg),
      .allbg(allbg), .bist_men(men[4]), .bist_wen(wen[4]), .bist_ren(ren[4]), .bist_addr(a4),
      .bist_din(d4), .dout(dout[79:64]), .syn_in(s3), .syn_out(s4));

  function [15:0] pattern(input [2:0] b);
    case (b)
      3'd1:    pattern = 16'h5555;
      3'd2:    pattern = 16'h3333;
      3'd3:    pattern = 16'h0F0F;
      3'd4:    pattern = 16'h00FF;
      default: pattern = 16'h0000;
    endcase
  endfunction

  // pins of macro i (512-word macros use bits [8:0] of the address)
  function [29:0] pins(input integer i);
    case (i)
      0: pins = {men[0], wen[0], ren[0], 1'b0, a0, d0};
      1: pins = {men[1], wen[1], ren[1], 1'b0, 1'b0, a1[8:0], d1};
      2: pins = {men[2], wen[2], ren[2], 1'b0, 1'b0, a2[8:0], d2};
      3: pins = {men[3], wen[3], ren[3], 1'b0, a3, d3};
      default: pins = {men[4], wen[4], ren[4], 1'b0, 1'b0, a4[8:0], d4};
    endcase
  endfunction
  function [29:0] rpins(input integer i);
    rpins = (i == 0 || i == 3) ? {r_men, r_wen, r_ren, 1'b0, r_addr, r_din}
                               : {r_men, r_wen, r_ren, 1'b0, 1'b0, r_addr[8:0], r_din};
  endfunction

  integer err = 0, cyc = 0, rcyc = 0, reads = 0, fails = 0, runs = 0, i, seed, seed0;
  reg [15:0] exp_w;
  always #5 clk = ~clk;

  // checks at the rising edge, on the values before it (what the macros sample)
  always @(posedge clk) if (!rst_n) begin
    if (|{men, wen, ren, a0, a1, a2, a3, a4, d0, d1, d2, d3, d4}) begin
      err = err + 1;
      if (err < 10) $display("MISMATCH reset pins t=%0t", $time);
    end
    rcyc = rcyc + 1;
  end else begin
    cyc = cyc + 1;
    if ({r_byte, r_busy, r_done, r_en, r_hold} !== {n_byte, n_busy, n_done, n_en, n_hold}) begin
      err = err + 1;
      if (err < 10) $display("MISMATCH ctl t=%0t ref %h %b %b %b %b new %h %b %b %b %b", $time,
          r_byte, r_busy, r_done, r_en, r_hold, n_byte, n_busy, n_done, n_en, n_hold);
    end
    for (i = 0; i < 5; i = i + 1) begin
      if (n_en[i] && pins(i) !== rpins(i)) begin
        err = err + 1;
        if (err < 10) $display("MISMATCH pins mac %0d t=%0t ref %h new %h", i, $time, rpins(i), pins(i));
      end
      if (!n_en[i] && (men[i] || wen[i] || ren[i])) begin
        err = err + 1;
        if (err < 10) $display("MISMATCH idle collar %0d t=%0t", i, $time);
      end
    end
    if (ref0.c_rd) begin
      reads = reads + 1;
      if (ref0.bad) fails = fails + 1;
    end
  end

  // inputs for the next clock
  always @(posedge clk) begin
    #1;
    rd_idx <= $random(seed);
    // A_DOUT of the compare clock: the expected word, sometimes with a bit flipped
    exp_w = pattern(ref0.c_bg) ^ {16{ref0.c_x}};
    dout <= {$random(seed), $random(seed), $random(seed)};
    #0;
    if (($random(seed) & 255) < 3) dout[16 * ref0.mac +: 16] <= exp_w ^ (16'd1 << ($random(seed) & 15));
    else dout[16 * ref0.mac +: 16] <= exp_w;
    start <= 1'b0;
    if (!r_busy && ($random(seed) & 7) == 0) begin
      start <= 1'b1;
      cfg <= $random(seed);          // includes mac 5 to 7 (ignored) and bits 7:5
      if (cfg[2:0] < 5) runs = runs + 1;
    end else if (r_busy && ($random(seed) & 1023) == 0) begin
      start <= 1'b1;                 // start while busy: ignored by both
      cfg <= $random(seed);
    end
  end

  integer limit;
  initial begin
    if (!$value$plusargs("seed=%d", seed)) seed = 1;
    seed0 = seed;
    if (!$value$plusargs("cycles=%d", limit)) limit = 2000000;
    #23 rst_n = 1'b1;
    // one reset in the middle of a run
    #(limit * 5);
    @(negedge clk) rst_n = 1'b0;
    @(negedge clk) rst_n = 1'b1;
    #(limit * 5);
    $display("EQUIV %s seed=%0d clocks=%0d reset_clocks=%0d runs_started~%0d reads_compared=%0d failing_reads=%0d mismatches=%0d",
             (err == 0 && rcyc > 0) ? "PASS" : "FAIL", seed0, cyc, rcyc, runs, reads, fails, err);
    $finish;
  end
endmodule
