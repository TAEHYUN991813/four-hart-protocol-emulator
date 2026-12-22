// 범용 line unit 의 송신 엔진: 분수 NCO 비트 시계, frame buffer 의 구간 표, stuffing, line code 표, 반 clock 출력, 주기 펄스와 쉼 간격을 설정으로 묶는 장치
`default_nettype none

// Transmit engine of pe_line (design LINE_UNIT_DESIGN_20261124, sections 3, 4.1 to 4.5, 4.10).
// No protocol name or constant: every value comes from the settings or from the segment
// table that the writer puts in the frame buffer.
//
// Bit clock: a half-clock NCO. The next edge comes N + k/M half clocks after the last one
// (N, k, M settings). cnt holds the half clocks from this clock's rising edge to the next
// edge; when cnt is 1 or 2 the edge falls in this clock, at the rising (cnt 1) or the
// falling (cnt 2) half. r is the remainder 0..M-1 of the edge. half = 1 (level 2) puts an
// edge of the falling half on the falling-edge flip-flop b (pin = a ^ b), level 3 (half = 0)
// on the next rising edge. fine (level 1) puts every edge on a rising edge and gives the
// table address {falling half, r[1:0]} to the delay line (tap table in pe_dly).
//
// Symbols: an edge carries one line state; with sym2 a bit takes two edges (two halves).
// The line state comes from the code table ctab: 16 entries of 2 bits addressed by
// {bit, previous line state (2), half}.
//
// Segment table: seg_n entries, each two buffer words {kind[3:0], stuff[1:0], tail, len[8:0]}
// and {value[15:0]}, read in turn through the same buffer read port (sw_req / sw_word).
//   kind 0 pattern: len bits of value, LSB first, repeated through value (bit i = value[i % 16])
//   kind 1 buffer: the frame's bytes (len from the start), LSB first
//   kind 2 crc: len bits from the CRC engine (its state shifts out)
//   kind 3 fixed: line state value[1:0] for len edges (no table)
//   kind 4 release: the pins' enable goes off, then the end
//   kind 5 length byte: the start length as a byte; with value[0] the high nibble is the
//          complement of the low one
//   tail = 1: this segment's last edge restarts the periodic timer (design N9)
module pe_line_tx (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        clear,
    // start
    input  wire        go,
    input  wire [7:0]  go_len,
    output reg         busy,
    // settings
    input  wire [11:0] s_n,
    input  wire [7:0]  s_k,
    input  wire [7:0]  s_m,
    input  wire        s_half,
    input  wire        s_fine,
    input  wire        s_sym2,
    input  wire [31:0] s_ctab,
    input  wire [1:0]  s_strule,     // 0 n equal -> complement, 1 n ones -> 0, 2 n zeros -> 1, 3 off
    input  wire [3:0]  s_stn,
    input  wire [2:0]  s_stinit,
    input  wire [2:0]  s_segn,
    input  wire [3:0]  s_preoe,
    input  wire [7:0]  s_lenmax,
    input  wire        s_lenz,
    input  wire [5:0]  s_txbase,
    input  wire [1:0]  s_idle,
    input  wire [19:0] s_period,
    input  wire [3:0]  s_pwidth,
    input  wire [1:0]  s_ppins,
    input  wire        s_ppon,
    input  wire        s_pprst,
    input  wire [8:0]  s_gap,
    // frame buffer (byte 2k in [15:8] of word k)
    output reg  [5:0]  raddr,
    input  wire [15:0] rdata,
    // crc engine
    output wire        crc_start,
    output wire        crc_step,
    output wire        crc_shift,
    output wire        crc_bit,
    input  wire        crc_q,
    // pins
    output reg  [1:0]  pa,           // rising-edge part
    output reg  [1:0]  pb,           // falling-edge part (pin = pa ^ pb)
    output reg         oe,
    output wire [2:0]  tap_addr,     // {falling half, r[1:0]} for the tap table
    output wire        fine_on
);

  // ---------------- NCO ----------------
  reg  [12:0] cnt;
  reg  [7:0]  r;
  wire        e_now  = busy && (cnt == 13'd1 || cnt == 13'd2);
  wire        e_fall = cnt == 13'd2;
  wire [8:0]  rk     = {1'b0, r} + {1'b0, s_k};
  wire        carry  = rk >= {1'b0, s_m};
  wire [7:0]  r_n    = carry ? rk[7:0] - s_m : rk[7:0];
  wire [12:0] step_n = {1'b0, s_n} + {12'd0, carry};

  // ---------------- segment and bit source ----------------
  reg  [2:0]  seg;
  reg  [3:0]  kind;
  reg  [1:0]  stm;            // stuffing mode of the segment
  reg         tail;
  reg  [8:0]  left;           // bits (or edges) left in the segment
  reg  [15:0] val;
  reg  [7:0]  len;
  reg  [6:0]  bpos;           // byte position in the buffer segment
  reg  [7:0]  sh;             // byte being sent
  reg  [2:0]  bitn;
  reg  [3:0]  pi;             // pattern index
  reg         hf;             // second half of a two-edge symbol
  reg  [1:0]  ln;             // line state now
  reg  [3:0]  run;            // stuffing run
  reg         stf;            // the next bit is a stuff bit
  reg  [1:0]  ld;             // segment load step: 0 idle, 1 word 0, 2 word 1
  reg  [3:0]  pre;            // enable lead
  reg         fin;

  wire        cur_bit = stf ? (s_strule == 2'd0 ? ~ln[0] : s_strule == 2'd2) :
                        kind == 4'd0 ? val[pi] :
                        kind == 4'd1 ? sh[bitn] :
                        kind == 4'd2 ? crc_q :
                        kind == 4'd5 ? (val[0] && bitn[2] ? ~len[bitn - 3'd4] : len[bitn]) : 1'b0;
  wire [3:0]  ta      = {cur_bit, ln, hf};
  wire [1:0]  code    = s_ctab[2*ta +: 2];
  wire [1:0]  nxt     = kind == 4'd3 ? val[1:0] : code;
  wire        last_e  = (!s_sym2 || hf) && !stf;          // this edge ends a bit
  wire        seg_end = last_e && left == 9'd1;

  // stuffing count rule
  wire        same    = s_strule == 2'd0 ? (cur_bit == ln[0]) : s_strule == 2'd1 ? cur_bit : !cur_bit;
  wire        do_st   = stm[0] && s_strule != 2'd3 && last_e && same && run + 4'd1 == s_stn;

  assign crc_start = go && !busy;
  assign crc_step  = e_now && last_e && (kind == 4'd1 || kind == 4'd5) && stm[1];
  assign crc_shift = e_now && last_e && kind == 4'd2;
  assign crc_bit   = cur_bit;

  // ---------------- periodic timer and gap ----------------
  reg  [19:0] tmr;
  reg  [3:0]  pw;
  reg         gapping;
  wire        pp_fire = s_ppon && !busy && !gapping && tmr == s_period;

  // ---------------- tap address ----------------
  assign fine_on  = s_fine;
  assign tap_addr = {e_fall, r[1:0]};

  wire start_ok = go && !busy && !gapping && pw == 4'd0 &&
                  (go_len <= s_lenmax) && !(s_lenz && go_len == 8'd0);

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      cnt <= 13'd0; r <= 8'd0; busy <= 1'b0; seg <= 3'd0; kind <= 4'd0; stm <= 2'd0;
      tail <= 1'b0; left <= 9'd0; val <= 16'd0; len <= 8'd0; bpos <= 7'd0; sh <= 8'd0;
      bitn <= 3'd0; pi <= 4'd0; hf <= 1'b0; ln <= 2'd0; run <= 4'd0; stf <= 1'b0; ld <= 2'd0;
      pre <= 4'd0; fin <= 1'b0; raddr <= 6'd0; pa <= 2'd0; oe <= 1'b0; tmr <= 20'd0;
      pw <= 4'd0; gapping <= 1'b0;
    end else if (clear) begin
      busy <= 1'b0; ld <= 2'd0; oe <= 1'b0; pa <= s_idle ^ pb; ln <= s_idle; fin <= 1'b0;
      tmr <= s_pprst ? 20'd0 : tmr; gapping <= 1'b0; pw <= 4'd0;
    end else begin
      tmr <= (pp_fire || (gapping && tmr == {11'd0, s_gap})) ? 20'd0 : tmr + 20'd1;
      if (gapping && tmr == {11'd0, s_gap}) gapping <= 1'b0;
      if (pp_fire) begin pw <= s_pwidth; pa <= s_ppins ^ pb; end
      else if (pw != 4'd0) begin pw <= pw - 4'd1; if (pw == 4'd1) pa <= s_idle ^ pb; end
      if (start_ok) begin
        busy <= 1'b1; len <= go_len; seg <= 3'd0; ld <= 2'd1; raddr <= 6'd0;
        pre <= s_preoe; oe <= 1'b1; cnt <= 13'd0; r <= 8'd0; run <= {1'b0, s_stinit};
        bpos <= 7'd0; fin <= 1'b0;
      end else if (busy) begin
        // segment table read: two words from the start of the buffer, then the data words
        if (ld == 2'd1) begin
          kind <= rdata[15:12]; stm <= rdata[11:10]; tail <= rdata[9];
          left <= rdata[8:0] == 9'd0 ? {len, 3'b000} : rdata[8:0];
          raddr <= raddr + 6'd1; ld <= 2'd2;
        end else if (ld == 2'd2) begin
          val <= rdata; pi <= 4'd0; bitn <= 3'd0; hf <= 1'b0; ld <= 2'd0;
          raddr <= kind == 4'd1 ? s_txbase + {2'd0, bpos[6:3]} : raddr + 6'd1;
          if (kind == 4'd1) sh <= rdata[15:8];
          if (kind == 4'd4) begin oe <= 1'b0; busy <= 1'b0; fin <= 1'b1; gapping <= s_gap != 9'd0; end
          if (cnt == 13'd0) cnt <= {9'd0, s_preoe} + 13'd2;
        end else begin
          if (pre != 4'd0) pre <= pre - 4'd1;
          cnt <= e_now ? cnt - 13'd2 + step_n : cnt - 13'd2;
          if (e_now) begin
            r  <= r_n;
            ln <= nxt;
            if (e_fall && s_half && !s_fine) pa <= pa; else pa <= nxt ^ pb;
            hf <= s_sym2 ? !hf : 1'b0;
            if (last_e) begin
              run <= stf ? 4'd0 : (same ? run + 4'd1 : 4'd0);
              stf <= do_st;
              if (!stf) begin
                bitn <= bitn + 3'd1; pi <= pi + 4'd1; left <= left - 9'd1;
                if (kind == 4'd1 && bitn == 3'd7) begin
                  bpos <= bpos + 7'd1;
                  sh   <= bpos[0] ? rdata[15:8] : rdata[7:0];
                  if (bpos[0]) raddr <= raddr + 6'd1;
                end
              end
            end
            if (seg_end) begin
              if (tail && s_pprst) tmr <= 20'd0;
              if (seg + 3'd1 == s_segn) begin busy <= 1'b0; oe <= 1'b0; fin <= 1'b1; gapping <= s_gap != 9'd0; end
              else begin seg <= seg + 3'd1; ld <= 2'd1; raddr <= {3'd0, seg + 3'd1, 1'b0}; end
            end
          end
        end
      end
    end
  end

  // falling-edge part of the pin: an edge of the falling half at level 2
  always @(negedge clk or negedge rst_n) begin
    if (!rst_n) pb <= 2'd0;
    else if (e_now && e_fall && s_half && !s_fine) pb <= nxt ^ pa;
  end

endmodule
