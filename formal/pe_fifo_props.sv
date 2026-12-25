// pe_fifo를 독립 shift 모델과 비교해 개수, 플래그, 데이터 순서를 증명하는 formal 래퍼
`default_nettype none

module pe_fifo_props (
    input wire       clk,
    input wire       rst_n,
    input wire       clear,
    input wire       push,
    input wire [7:0] din,
    input wire       pop
);

  wire [7:0] dout;
  wire       empty, full;
  wire [2:0] count;

  pe_fifo dut (
      .clk(clk), .rst_n(rst_n), .clear(clear), .push(push), .din(din),
      .pop(pop), .dout(dout), .empty(empty), .full(full), .count(count)
  );

  // Start in reset.
  reg init = 1'b1;
  always @(posedge clk) init <= 1'b0;
  always @(*) if (init) assume (!rst_n);

  // Reference model: a shift queue, head at q[0].
  reg [7:0] q0, q1, q2, q3;
  reg [2:0] n;
  wire acc_push = push && (n != 3'd4);
  wire acc_pop  = pop && (n != 3'd0);

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      n <= 3'd0;
    end else if (clear) begin
      n <= 3'd0;
    end else begin
      if (acc_pop) begin
        q0 <= q1;
        q1 <= q2;
        q2 <= q3;
      end
      if (acc_push) begin
        case (n - (acc_pop ? 3'd1 : 3'd0))
          3'd0: q0 <= din;
          3'd1: q1 <= din;
          3'd2: q2 <= din;
          default: q3 <= din;
        endcase
      end
      n <= n + (acc_push ? 3'd1 : 3'd0) - (acc_pop ? 3'd1 : 3'd0);
    end
  end

  always @(*) begin
    if (rst_n && !init) begin
      // Count matches the model and never exceeds four entries.
      assert (count == n);
      assert (count <= 3'd4);
      // Flags agree with the count.
      assert (empty == (count == 3'd0));
      assert (full == (count == 3'd4));
      // First-word fall-through: the head is visible whenever the FIFO is not empty.
      if (!empty) assert (dout == q0);
    end
  end

  // Reachability check (task reach): these claims are false on purpose. The prover must
  // find a trace that fills the FIFO and then drains it, or the proof above is vacuous.
`ifdef REACH
  reg was_full = 1'b0;
  always @(posedge clk) if (rst_n && full) was_full <= 1'b1;
  always @(*) if (rst_n && !init) assert (!(was_full && empty));
`endif

endmodule
