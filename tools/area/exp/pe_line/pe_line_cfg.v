// 범용 line unit 의 설정 레지스터 파일: host LINE_W 나 hart 설정 창에서 바이트 단위로 쓰고, 모든 설정을 한 벡터로 내는 저장부
`default_nettype none

// NB bytes of settings, written one byte at a time (we, addr, wdata) and read by the engines
// as one flat vector q (byte i in q[8i+7:8i]). Reset and soft reset clear nothing here:
// the settings survive a soft reset, as LINE_CFG does (design 4.10 N22); rst_n clears them.
// LCFG_LATCH (area study): store each byte in level-sensitive latches opened by a write
// pulse that is registered one clock earlier, instead of flip-flops with a load enable.
module pe_line_cfg #(
    parameter NB = 92
) (
    input  wire            clk,
    input  wire            rst_n,
    input  wire            we,
    input  wire [6:0]      addr,
    input  wire [7:0]      wdata,
    output wire [8*NB-1:0] q
);

`ifdef LCFG_ICG
  // one integrated clock gate per byte: the flip-flops have no load-enable multiplexer
  genvar i;
  generate
    for (i = 0; i < NB; i = i + 1) begin : g_b
      wire gclk;
      sg13cmos5l_lgcp_1 u_cg (.CLK(clk), .GATE(we && addr == i), .GCLK(gclk));
      reg [7:0] b;
      always @(posedge gclk or negedge rst_n) if (!rst_n) b <= 8'd0; else b <= wdata;
      assign q[8*i +: 8] = b;
    end
  endgenerate
`elsif LCFG_LATCH
  reg  [6:0] a_q;
  reg  [7:0] d_q;
  reg        w_q;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      a_q <= 7'd0; d_q <= 8'd0; w_q <= 1'b0;
    end else begin
      a_q <= addr; d_q <= wdata; w_q <= we;
    end
  end
  genvar i;
  generate
    for (i = 0; i < NB; i = i + 1) begin : g_b
      reg [7:0] b;
      // open while the registered write pulse selects this byte and the clock is low:
      // the data and address are stable from the previous rising edge
      wire g = w_q && (a_q == i) && !clk;
      always @* if (!rst_n) b = 8'd0; else if (g) b = d_q;
      assign q[8*i +: 8] = b;
    end
  endgenerate
`else
  reg [8*NB-1:0] r;
  integer j;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) r <= {8*NB{1'b0}};
    else if (we)
      for (j = 0; j < NB; j = j + 1)
        if (addr == j) r[8*j +: 8] <= wdata;
  end
  assign q = r;
`endif

endmodule
