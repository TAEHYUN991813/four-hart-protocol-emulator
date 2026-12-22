// 두 hart 의 레지스터 파일: 비동기 읽기 2포트와 쓰기 2포트(실행 결과, 한 cycle 늦은 ld 결과)
`default_nettype none

// Register file of one core, 16 x 8 flip-flops (8 per hart, word {hart, reg}).
// Write port A is the executing hart's result. Write port B is the late write of a load:
// the byte comes out of the shared SRAM one cycle after the load executed, in the other
// hart's cycle, so B never writes the bank of the hart port A writes in that cycle (the
// two harts own different banks). Every word has an asynchronous reset so gate-level
// simulation stays X free.
module pe_rf (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       we_a,
    input  wire [3:0] waddr_a,
    input  wire [7:0] wdata_a,
    input  wire       we_b,
    input  wire [3:0] waddr_b,
    input  wire [7:0] wdata_b,
    input  wire [3:0] raddr0,
    output wire [7:0] rdata0,
    input  wire [3:0] raddr1,
    output wire [7:0] rdata1
`ifdef FORMAL
    , output wire [127:0] dbg_flat   // whole array, for proofs only
`endif
);

  wire [127:0] flat;
  // Port B (the late load write) writes the bank of the other hart, never the bank port A
  // writes in that cycle (pe_core), so one data select per bank serves its eight words.
  wire [7:0] wd_bank0 = (we_b && !waddr_b[3]) ? wdata_b : wdata_a;
  wire [7:0] wd_bank1 = (we_b &&  waddr_b[3]) ? wdata_b : wdata_a;

  genvar i;
  generate
    for (i = 0; i < 16; i = i + 1) begin : g_word
      reg [7:0] word;
      always @(posedge clk or negedge rst_n) begin
        if (!rst_n) word <= 8'd0;
        else if ((we_b && waddr_b == i[3:0]) || (we_a && waddr_a == i[3:0]))
          word <= i[3] ? wd_bank1 : wd_bank0;
      end
      assign flat[i*8+:8] = word;
    end
  endgenerate

  // Both read ports address the bank of the executing hart (raddr0[3] == raddr1[3] in
  // pe_core), so the bank is selected once for both.
  wire [63:0] rbank = raddr0[3] ? flat[127:64] : flat[63:0];
  assign rdata0 = rbank[raddr0[2:0]*8+:8];
  assign rdata1 = rbank[raddr1[2:0]*8+:8];
`ifdef FORMAL
  assign dbg_flat = flat;
`endif

endmodule
