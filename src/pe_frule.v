// 받은 바이트 흐름에 설정형 규칙 줄(위치, 길이, 바이트별 값과 마스크)과 선로 지속 규칙을 적용해 버림, 재무장, 보고를 내는 프레임 판정 장치(G10)
`default_nettype none

// Frame rules (G10, PE_SU_ABSORB_PLAN 28.3). A sub-unit of the shift unit: it watches the
// received bytes of a frame and the lane levels, and tells the unit to drop the rest of a
// frame, to restart reception, or to report. Every value is a setting (docs/pblock.md, Frame
// rules); nothing here knows a frame format.
//
// Settings (x_ window, 64 bytes, x_rd is a combinational read; unused addresses read 0):
//   0x00..0x07  VAL0..VAL7   compare value of pool slot s
//   0x08..0x0F  MSK0..MSK7   compare mask of slot s (1 = the bit is compared)
//   0x10+4r     POSr [5:0]   first byte position of rule line r (0..63)
//   0x11+4r     BASr [2:0]   pool slot of the line's first byte; byte j uses slot BAS+j mod 8
//   0x12+4r     CFGr         [7] neg, [6] report, [5] rearm, [4] drop, [3] ones, [2:0] len
//   0x20        LPAT         [6] report, [5] rearm, [4] drop, [3:2] value, [1:0] mask
//   0x21        LRUN         n: samples in a row (0 = the lane rule is off)
// Reset and clear: every CFGr.len and LRUN are 0 (every rule off) and the run state is
// cleared; the other bytes keep their values on clear (no rule reads them while it is off).
//
// Rule line r (on when len != 0): the bytes at positions POS..POS+len-1 are compared with
// slots BAS..BAS+len-1 under the masks. The line matches when all len bytes arrived and
// every one equals its value, or, with ones, every one has all its masked bits at 1. The
// line fires on a match, or with neg on no match (also when the frame ended before the
// line's last byte). When it fires: drop raises f_drop (from the clock after its last byte,
// or in the rf_end clock when it fires only then) until rf_end; rearm gives f_rearm in the
// rf_end clock; report sets f_hit[r] at rf_end. f_hit holds until the next rf_end.
//
// Lane rule (on when LRUN != 0): an ln_v sample with (ln & mask) == (value & mask) counts,
// any other ln_v sample restarts the count; the n-th counting sample in a row is the event
// (once per run): report gives f_ln_ev, rearm gives f_rearm, both in that clock; drop raises
// f_drop from the next clock until rf_end or rf_start. A write of LPAT or LRUN restarts the
// count.
//
// Frame timing: a byte (rb_v) in an rf_end clock belongs to the ending frame; rf_start in
// that clock starts the next frame empty. A byte in an rf_start clock (without rf_end) is
// the new frame's.
module pe_frule (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        clear,
    input  wire        x_we,
    input  wire [5:0]  x_addr,
    input  wire [7:0]  x_wd,
    output reg  [7:0]  x_rd,
    input  wire        rb_v,
    input  wire [7:0]  rb_d,
    input  wire [10:0] rb_idx,
    input  wire        rf_start,
    input  wire        rf_end,
    input  wire        ln_v,
    input  wire [1:0]  ln,
    output wire        f_drop,
    output reg  [3:0]  f_hit,
    output wire        f_rearm,
    output wire        f_ln_ev
);

  // ---- settings ----
  reg [7:0] val [0:7];
  reg [7:0] msk [0:7];
  reg [5:0] pos [0:3];
  reg [2:0] bas [0:3];
  reg [7:0] cfg [0:3];
  reg [6:0] lpat;
  reg [7:0] lrun;

  // ---- run state ----
  reg [3:0] dn, okv, ok1;   // per line: last byte seen, all equal so far, all ones so far
  reg       drop_q;
  reg [7:0] lcnt;           // lane rule: counting samples in a row (stops at n)

  // Per-slot compare of the byte at hand: one comparator per slot, shared by the lines.
  wire [7:0] s_eq, s_one;
  genvar s;
  generate
    for (s = 0; s < 8; s = s + 1) begin : g_slot
      assign s_eq[s]  = (((rb_d ^ val[s]) & msk[s]) == 8'd0);
      assign s_one[s] = ((rb_d & msk[s]) == msk[s]);
    end
  endgenerate

  // Per line: window test, next state, firing.
  wire       base_init = rf_start && !rf_end;   // a new frame starts before this byte
  wire [3:0] dn_n, okv_n, ok1_n, fire, en;
  genvar r;
  generate
    for (r = 0; r < 4; r = r + 1) begin : g_line
      wire [2:0]  len  = cfg[r][2:0];
      wire [11:0] d    = {1'b0, rb_idx} - {6'd0, pos[r]};      // d[11]: before the window
      wire        in   = rb_v && !d[11] && (d[10:3] == 8'd0) && (d[2:0] < len);
      wire [2:0]  sl   = bas[r] + d[2:0];
      wire        dn_b = base_init ? 1'b0 : dn[r];
      wire        okv_b = base_init ? 1'b1 : okv[r];
      wire        ok1_b = base_init ? 1'b1 : ok1[r];
      assign en[r]    = (len != 3'd0);
      assign dn_n[r]  = dn_b || (in && (d[2:0] == len - 3'd1));
      assign okv_n[r] = okv_b && (!in || s_eq[sl]);
      assign ok1_n[r] = ok1_b && (!in || s_one[sl]);
      // match: complete and equal (or all ones when allowed); fire: match, or no match with neg
      wire        m    = dn_n[r] && (okv_n[r] || (cfg[r][3] && ok1_n[r]));
      assign fire[r]  = en[r] && (cfg[r][7] ? !m : m);
    end
  endgenerate

  wire [3:0] act_drop  = {cfg[3][4], cfg[2][4], cfg[1][4], cfg[0][4]};
  wire [3:0] act_rearm = {cfg[3][5], cfg[2][5], cfg[1][5], cfg[0][5]};
  wire [3:0] act_rep   = {cfg[3][6], cfg[2][6], cfg[1][6], cfg[0][6]};
  wire       drop_now  = |(fire & act_drop & dn_n);   // a line fired at its last byte
  wire       end_drop  = rf_end && |(fire & act_drop);
  wire       end_rearm = rf_end && |(fire & act_rearm);

  // Lane rule
  wire       l_on  = (lrun != 8'd0);
  wire       l_cnt = ln_v && (((ln ^ lpat[3:2]) & lpat[1:0]) == 2'd0);
  wire       l_ev  = l_on && l_cnt && (lcnt == lrun - 8'd1);
  wire       l_wr  = x_we && (x_addr == 6'h20 || x_addr == 6'h21);

  assign f_drop  = drop_q || end_drop;
  assign f_rearm = end_rearm || (l_ev && lpat[5]);
  assign f_ln_ev = l_ev && lpat[6];

  // ---- settings writes ----
  integer i;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      for (i = 0; i < 8; i = i + 1) begin
        val[i] <= 8'd0;
        msk[i] <= 8'd0;
      end
      for (i = 0; i < 4; i = i + 1) begin
        pos[i] <= 6'd0;
        bas[i] <= 3'd0;
        cfg[i] <= 8'd0;
      end
      lpat <= 7'd0;
      lrun <= 8'd0;
    end else if (clear) begin
      for (i = 0; i < 4; i = i + 1) cfg[i][2:0] <= 3'd0;
      lrun <= 8'd0;
    end else if (x_we) begin
      if (x_addr[5:3] == 3'd0) val[x_addr[2:0]] <= x_wd;
      if (x_addr[5:3] == 3'd1) msk[x_addr[2:0]] <= x_wd;
      if (x_addr[5:4] == 2'd1) begin
        case (x_addr[1:0])
          2'd0: pos[x_addr[3:2]] <= x_wd[5:0];
          2'd1: bas[x_addr[3:2]] <= x_wd[2:0];
          2'd2: cfg[x_addr[3:2]] <= x_wd;
          default: ;
        endcase
      end
      if (x_addr == 6'h20) lpat <= x_wd[6:0];
      if (x_addr == 6'h21) lrun <= x_wd;
    end
  end

  always @(*) begin
    x_rd = 8'd0;
    case (x_addr[5:3])
      3'd0: x_rd = val[x_addr[2:0]];
      3'd1: x_rd = msk[x_addr[2:0]];
      3'd2, 3'd3:
        case (x_addr[1:0])
          2'd0: x_rd = {2'd0, pos[x_addr[3:2]]};
          2'd1: x_rd = {5'd0, bas[x_addr[3:2]]};
          2'd2: x_rd = cfg[x_addr[3:2]];
          default: x_rd = 8'd0;
        endcase
      3'd4:
        if (x_addr[2:0] == 3'd0) x_rd = {1'b0, lpat};
        else if (x_addr[2:0] == 3'd1) x_rd = lrun;
      default: x_rd = 8'd0;
    endcase
  end

  // ---- run state ----
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      dn     <= 4'd0;
      okv    <= 4'hF;
      ok1    <= 4'hF;
      drop_q <= 1'b0;
      f_hit  <= 4'd0;
      lcnt   <= 8'd0;
    end else if (clear) begin
      dn     <= 4'd0;
      okv    <= 4'hF;
      ok1    <= 4'hF;
      drop_q <= 1'b0;
      f_hit  <= 4'd0;
      lcnt   <= 8'd0;
    end else begin
      if (rf_end) begin
        dn     <= 4'd0;
        okv    <= 4'hF;
        ok1    <= 4'hF;
        drop_q <= 1'b0;
        f_hit  <= fire & act_rep;
      end else begin
        dn     <= dn_n;
        okv    <= okv_n;
        ok1    <= ok1_n;
        drop_q <= (drop_q && !rf_start) || drop_now || (l_ev && lpat[4]);
      end
      if (l_wr || (ln_v && !l_cnt)) lcnt <= 8'd0;
      else if (l_cnt && lcnt != lrun) lcnt <= lcnt + 8'd1;
    end
  end

endmodule
