// 10BASE-T 수신 선로가 쉬는 동안 칩에 0 을 주는 보드 쪽 수신기 회로 (IEEE 802.3 14.3.1.3.2 의 squelch 자리)
// The board has no 10BASE-T receiver, only an input that reads one wire of the pair; that wire rests at 1.
// A 10BASE-T receiver keeps its output quiet when no signal is there. This block does the same: after QUIET
// clocks without an edge the output is 0, and the next edge opens it again. While data is on the line
// (an edge at least every 100 ns) the line goes through unchanged: rx_i to rx_o is one gate, no flip-flop.
`default_nettype none
module rx_squelch #(
    parameter QUIET = 64          // 1.28 us at 50 MHz: longer than any gap in a frame, shorter than the 9.6 us between frames
) (
    input  wire clk,
    input  wire rst_n,
    input  wire rx_i,
    output wire rx_o
);
  (* ASYNC_REG = "TRUE" *) reg [1:0] meta;
  reg       last, quiet;
  reg [6:0] count;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      meta <= 2'b11; last <= 1'b1; count <= 7'd0; quiet <= 1'b1;
    end else begin
      meta <= {meta[0], rx_i};
      last <= meta[1];
      if (meta[1] != last)         begin count <= 7'd0; quiet <= 1'b0; end
      else if (count == QUIET - 1) quiet <= 1'b1;
      else                         count <= count + 7'd1;
    end
  assign rx_o = rx_i & ~quiet;
endmodule
`default_nettype wire
