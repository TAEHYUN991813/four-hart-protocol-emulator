// 리셋 가능한 플립플롭 메모리: 쓰기 1포트와 비동기 읽기 2포트
`default_nettype none

// Flip-flop memory with one write port and two combinational read ports.
// Every word has an asynchronous reset so gate-level simulation stays X free.
module pe_ffmem #(
    parameter WIDTH = 16,
    parameter DEPTH = 128,
    parameter ABITS = 7
) (
    input  wire             clk,
    input  wire             rst_n,
    input  wire             we,
    input  wire [ABITS-1:0] waddr,
    input  wire [WIDTH-1:0] wdata,
    input  wire [ABITS-1:0] raddr0,
    output wire [WIDTH-1:0] rdata0,
    input  wire [ABITS-1:0] raddr1,
    output wire [WIDTH-1:0] rdata1
`ifdef FORMAL
    , output wire [WIDTH*DEPTH-1:0] dbg_flat   // whole array, for proofs only
`endif
);

  wire [WIDTH*DEPTH-1:0] flat;

  genvar i;
  generate
    for (i = 0; i < DEPTH; i = i + 1) begin : g_word
      reg [WIDTH-1:0] word;
      always @(posedge clk or negedge rst_n) begin
        if (!rst_n) word <= {WIDTH{1'b0}};
        else if (we && waddr == i[ABITS-1:0]) word <= wdata;
      end
      assign flat[i*WIDTH+:WIDTH] = word;
    end
  endgenerate

  assign rdata0 = flat[raddr0*WIDTH+:WIDTH];
  assign rdata1 = flat[raddr1*WIDTH+:WIDTH];
`ifdef FORMAL
  assign dbg_flat = flat;
`endif

endmodule
