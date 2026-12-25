// 한 클럭의 32 bit 계수기를 Gray 부호로 다른 클럭 영역에 옮겨 binary 로 되돌리는 클럭 생존 확인용 계수기
`timescale 1ns / 1ps
`default_nettype none

// count_dst is the clk_src cycle count seen in the clk_dst domain (two ASYNC_REG flip-flops
// on the Gray code, then Gray -> binary). The XDC limits the gray_q -> sync_m path with
// set_max_delay -datapath_only so that at most one bit is in flight at a time.
module kr260_gray_count (
    input  wire        clk_src,
    input  wire        clk_dst,
    output reg  [31:0] count_dst
);
  reg [31:0] bin_q  = 32'd0;
  reg [31:0] gray_q = 32'd0;
  always @(posedge clk_src) begin
    bin_q  <= bin_q + 32'd1;
    gray_q <= bin_q ^ (bin_q >> 1);
  end

  (* ASYNC_REG = "TRUE" *) reg [31:0] sync_m = 32'd0, sync_q = 32'd0;
  integer i;
  reg [31:0] bin_d;
  always @(*) begin
    bin_d[31] = sync_q[31];
    for (i = 30; i >= 0; i = i - 1) bin_d[i] = bin_d[i + 1] ^ sync_q[i];
  end
  initial count_dst = 32'd0;
  always @(posedge clk_dst) begin
    sync_m    <= gray_q;
    sync_q    <= sync_m;
    count_dst <= bin_d;
  end
endmodule

`default_nettype wire
