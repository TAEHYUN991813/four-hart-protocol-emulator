// 면적 실험 E5: pe_pblock 에 붙일 범용 기호층(길이 두 종 기호, 앞 기호에 걸친 parity, 채움 기호, 수신 길이 구분, 일치 기호 버림, frame buffer 순환 쓰기)만 따로 잰 모듈(시험용 아님)
`default_nettype none

// Area-only model of the symbol layer (plan section 18). It sits between the TX FIFO / RX
// assembly of pe_pblock and the bit engine, so its cost adds to pe_pblock's.
// TX: an entry is a symbol of len_a or len_b bits (chosen by its first bit, the flag); before
// each symbol one parity bit is sent: XOR of the previous symbol's bits from bit p_from on,
// of this symbol's first p_cur bits, and p_pol. With the FIFO empty the fill symbol is sent.
// RX: after a parity bit the flag bit gives the symbol's length; the parity is checked; a
// symbol that matches (value & mask) is dropped; the others are written to the frame buffer
// as a ring (word pointer wraps at ring_end, the reader's pointer is a setting).
module pe_sym_e5 (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        cfg_we,
    input  wire [3:0]  cfg_sel,
    input  wire [7:0]  cfg_d,
    // TX side
    input  wire        fifo_empty,
    input  wire        pop,          // the engine takes the next symbol
    input  wire [9:0]  fifo_sym,
    output wire [9:0]  tx_sym,       // the symbol to send now (fill when the FIFO is empty)
    output wire [3:0]  tx_len,
    output reg         tx_par,       // the parity bit before it
    // RX side
    input  wire        rx_v,         // a received bit
    input  wire        rx_b,
    output reg         rx_we,
    output reg  [5:0]  rx_waddr,
    output reg  [15:0] rx_wdata,
    output reg         par_err,
    output wire        ring_full
);
  reg [3:0] len_a, len_b, p_from, p_cur;
  reg       p_pol, sym_on;
  reg [9:0] fill, d_mask, d_val;
  reg [5:0] ring_end, rd_ptr;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      len_a <= 0; len_b <= 0; p_from <= 0; p_cur <= 0; p_pol <= 0; sym_on <= 0;
      fill <= 0; d_mask <= 0; d_val <= 0; ring_end <= 0; rd_ptr <= 0;
    end else if (cfg_we)
      case (cfg_sel)
        4'd0: {len_a, len_b} <= cfg_d;
        4'd1: {p_from, p_cur} <= cfg_d;
        4'd2: {sym_on, p_pol} <= cfg_d[1:0];
        4'd3: fill[7:0] <= cfg_d;
        4'd4: fill[9:8] <= cfg_d[1:0];
        4'd5: d_mask[7:0] <= cfg_d;
        4'd6: d_mask[9:8] <= cfg_d[1:0];
        4'd7: d_val[7:0] <= cfg_d;
        4'd8: d_val[9:8] <= cfg_d[1:0];
        4'd9: ring_end <= cfg_d[5:0];
        4'd10: rd_ptr <= cfg_d[5:0];
        default: ;
      endcase

  // ---------------- TX
  wire [9:0] cur = fifo_empty ? fill : fifo_sym;
  assign tx_sym = cur;
  assign tx_len = cur[0] ? len_b : len_a;
  reg  [9:0] prev;
  reg  [3:0] prev_len;
  function par_of(input [9:0] v, input [3:0] from, input [3:0] n);
    integer i; reg p;
    begin p = 1'b0; for (i = 0; i < 10; i = i + 1) if (i >= from && i < n) p = p ^ v[i]; par_of = p; end
  endfunction
  wire p_now = par_of(prev, p_from, prev_len) ^ par_of(cur, 4'd0, p_cur) ^ p_pol;
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin prev <= 0; prev_len <= 0; tx_par <= 0; end
    else if (pop && sym_on) begin prev <= cur; prev_len <= tx_len; tx_par <= p_now; end

  // ---------------- RX
  reg  [3:0] rcnt, rlen;
  reg  [9:0] rsym, rprev;
  reg  [3:0] rprev_len;
  reg        rpar, rstate;       // 0: waiting for the parity bit, 1: in a symbol
  reg  [5:0] wptr;
  reg        half;
  reg  [7:0] lo;
  assign ring_full = (wptr + 6'd1 == rd_ptr) || (wptr == ring_end && rd_ptr == 6'd0);
  wire [9:0] rs_n = rsym | ({9'd0, rx_b} << rcnt);
  wire       r_end = rstate && (rcnt + 4'd1 == rlen);
  wire       drop = ((rs_n & d_mask) == d_val);
  always @(posedge clk or negedge rst_n)
    if (!rst_n) begin
      rcnt <= 0; rlen <= 0; rsym <= 0; rprev <= 0; rprev_len <= 0; rpar <= 0; rstate <= 0;
      wptr <= 0; half <= 0; lo <= 0; rx_we <= 0; rx_waddr <= 0; rx_wdata <= 0; par_err <= 0;
    end else begin
      rx_we <= 1'b0;
      if (rx_v && sym_on) begin
        if (!rstate) begin rpar <= rx_b; rstate <= 1'b1; rcnt <= 0; rsym <= 0; end
        else begin
          if (rcnt == 4'd0) begin
            rlen <= rx_b ? len_b : len_a;
            if ((par_of(rprev, p_from, rprev_len) ^ rx_b ^ p_pol) != rpar) par_err <= 1'b1;
          end
          rsym <= rs_n; rcnt <= rcnt + 4'd1;
          if (r_end) begin
            rstate <= 1'b0; rprev <= rs_n; rprev_len <= rlen;
            if (!drop && !ring_full) begin
              // two bytes per symbol slot: {flag and high bits, low byte}
              rx_we <= 1'b1; rx_waddr <= wptr; rx_wdata <= {6'd0, rs_n};
              wptr <= (wptr == ring_end) ? 6'd0 : wptr + 6'd1;
            end
          end
        end
      end
    end
endmodule
