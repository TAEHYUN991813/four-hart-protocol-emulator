// 호스트와 코어 사이에서 바이트를 전달하는 4단 동기 FIFO
`default_nettype none

// Synchronous byte FIFO, four entries, first-word fall-through.
module pe_fifo (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       clear,
    input  wire       push,
    input  wire [7:0] din,
    input  wire       pop,
    output wire [7:0] dout,
    output wire       empty,
    output wire       full,
    output wire [2:0] count
);

  reg [7:0] mem0, mem1, mem2, mem3;
  reg [1:0] wptr, rptr;
  reg       full_q;   // four entries held (wptr = rptr then, as when empty)

  wire do_push = push && !full;
  wire do_pop  = pop && !empty;

  assign full  = full_q;
  assign empty = (wptr == rptr) && !full_q;
  assign count = {full_q, wptr - rptr};
  assign dout  = (rptr == 2'd0) ? mem0 : (rptr == 2'd1) ? mem1 : (rptr == 2'd2) ? mem2 : mem3;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      mem0   <= 8'd0;
      mem1   <= 8'd0;
      mem2   <= 8'd0;
      mem3   <= 8'd0;
      wptr   <= 2'd0;
      rptr   <= 2'd0;
      full_q <= 1'b0;
    end else if (clear) begin
      wptr   <= 2'd0;
      rptr   <= 2'd0;
      full_q <= 1'b0;
    end else begin
      if (do_push) begin
        case (wptr)
          2'd0: mem0 <= din;
          2'd1: mem1 <= din;
          2'd2: mem2 <= din;
          default: mem3 <= din;
        endcase
        wptr <= wptr + 2'd1;
      end
      if (do_pop) rptr <= rptr + 2'd1;
      if (do_push && !do_pop && wptr + 2'd1 == rptr) full_q <= 1'b1;
      if (do_pop && !do_push) full_q <= 1'b0;
    end
  end

endmodule
