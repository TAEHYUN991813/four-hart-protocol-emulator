// 512 word x 16 bit IHP 1포트 SRAM 매크로 하나를 감싼 래퍼(프로그램 메모리 u_prog, 깊은 캡처 메모리 u_capmem)
`default_nettype none

// One synchronous port: the address is taken at the rising edge and the word appears
// after it, until the next access. A write also shows the written word (write through).
// The macro has no reset; words never written read as unknown in simulation.
module pe_progmem (
    input  wire        clk,
    input  wire        we,
    input  wire [8:0]  addr,
    input  wire [15:0] wdata,
    output wire [15:0] rdata,
    // BIST port of the macro (pe_mbist): bist_en switches the macro to the bist_* pins,
    // bist_hold keeps the functional port idle around that switch and during the test.
    // Both are 0 unless the host runs MBIST, and the macro then works as before.
    input  wire        bist_en,
    input  wire        bist_hold,
    input  wire        bist_men,
    input  wire        bist_wen,
    input  wire        bist_ren,
    input  wire [8:0]  bist_addr,
    input  wire [15:0] bist_din
);

  // Clock buffer above the macro clock pins (hardening flow only, PE_DLY_CELLS):
  // src/config.json places sram_clkb next to A_CLK (MANUAL_GLOBAL_PLACEMENTS) and keeps
  // it through the resizer steps (RSZ_DONT_TOUCH_RX). CTS then sees its input as the macro
  // sink and drives the macro from a buffer a few um away, instead of one leaf buffer
  // spread over several macros. Any other synthesis or simulation: a wire.
  wire sram_clk;
`ifdef PE_DLY_CELLS
  (* keep *) sg13cmos5l_buf_16 sram_clkb (.A(clk), .X(sram_clk));
`else
  assign sram_clk = clk;
`endif

  // Data input buffers (hardening flow only, PE_DLY_CELLS): one buf_4 in front of every
  // A_DIN and A_BIST_DIN pin, kept through synthesis (keep) but left to the resizer: with
  // don't-touch the post-placement repair stops (RSZ-3006, it cannot insert a buffer in
  // front of a don't-touch pin). The repair steps
  // do not take the macro's input slew limit (0.595 ns, slow corner) as a target, and some
  // drivers of these pins are one-size cells (o21ai_1, nand2_1) 100 um and more away on
  // Metal3; without a buffer the extracted slew reached 0.74 ns (run F5t-d66). Any other
  // synthesis or simulation: wires.
  wire [15:0] sram_din, sram_bdin;
`ifdef PE_DLY_CELLS
  genvar gb;
  generate
    for (gb = 0; gb < 16; gb = gb + 1) begin : g_dinb
      (* keep *) sg13cmos5l_buf_8 u_dinb  (.A(wdata[gb]),    .X(sram_din[gb]));
      (* keep *) sg13cmos5l_buf_8 u_bdinb (.A(bist_din[gb]), .X(sram_bdin[gb]));
    end
  endgenerate
`else
  assign sram_din  = wdata;
  assign sram_bdin = bist_din;
`endif

  // Control and address input buffers (hardening flow only, PE_DLY_CELLS): one buf_4 in
  // front of every other macro input that logic drives (A_MEN, A_WEN, A_ADDR, A_BIST_EN,
  // A_BIST_MEN, A_BIST_WEN, A_BIST_REN, A_BIST_ADDR), kept and left to the
  // resizer like the data buffers, for the same reason: on run 1ea8457 an o21ai_1 drove
  // u_shm1 A_WEN to 0.785 ns, on run 9fd0271 a buf_1 drove u_capmem A_BIST_ADDR[4] to
  // 1.25 ns (limit 0.595 ns, slow corner). Any other synthesis or simulation: wires.
  wire       men = !bist_hold;
  wire       sram_men, sram_we, sram_ben, sram_bmen, sram_bwen, sram_bren;
  wire [8:0] sram_addr, sram_baddr;
`ifdef PE_DLY_CELLS
  (* keep *) sg13cmos5l_buf_8 u_menb  (.A(men),      .X(sram_men));
  (* keep *) sg13cmos5l_buf_8 u_web   (.A(we),       .X(sram_we));
  (* keep *) sg13cmos5l_buf_8 u_benb  (.A(bist_en),  .X(sram_ben));
  (* keep *) sg13cmos5l_buf_8 u_bmenb (.A(bist_men), .X(sram_bmen));
  (* keep *) sg13cmos5l_buf_8 u_bwenb (.A(bist_wen), .X(sram_bwen));
  (* keep *) sg13cmos5l_buf_8 u_brenb (.A(bist_ren), .X(sram_bren));
  genvar ga;
  generate
    for (ga = 0; ga < 9; ga = ga + 1) begin : g_addrb
      (* keep *) sg13cmos5l_buf_8 u_ab  (.A(addr[ga]),      .X(sram_addr[ga]));
      (* keep *) sg13cmos5l_buf_8 u_bab (.A(bist_addr[ga]), .X(sram_baddr[ga]));
    end
  endgenerate
`else
  assign sram_men   = men;
  assign sram_we    = we;
  assign sram_ben   = bist_en;
  assign sram_bmen  = bist_men;
  assign sram_bwen  = bist_wen;
  assign sram_bren  = bist_ren;
  assign sram_addr  = addr;
  assign sram_baddr = bist_addr;
`endif

  RM_IHPSG13_1P_512x16_c2_bm_bist u_sram (
      .A_CLK      (sram_clk),
      .A_MEN      (sram_men),
      .A_WEN      (sram_we),
      .A_REN      (1'b1),
      .A_ADDR     (sram_addr),
      .A_DIN      (sram_din),
      .A_DLY      (1'b1),
      .A_DOUT     (rdata),
      .A_BM       (16'hFFFF),
      .A_BIST_CLK (sram_clk),
      .A_BIST_EN  (sram_ben),
      .A_BIST_MEN (sram_bmen),
      .A_BIST_WEN (sram_bwen),
      .A_BIST_REN (sram_bren),
      .A_BIST_ADDR(sram_baddr),
      .A_BIST_DIN (sram_bdin),
      .A_BIST_BM  (16'hFFFF)
  );

endmodule
