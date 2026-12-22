// 비트 흐름 위의 범용 기호층: 설정형 parity, 표지 비트로 정하는 기호 길이, 경계 일치 버림, 반복 채움, 송신 기호 큐
`default_nettype none

// Symbol layer (PE_SU_ABSORB_PLAN 28.4). It sits after the bit engine of pe_pblock: on receive it
// cuts the bit stream into symbols, checks a parity bit and drops chosen symbols; on transmit it
// turns queued symbols (or a fill symbol when the queue is empty) into a bit stream with the
// same parity and length rules. It knows no protocol: every length, range, value and polarity
// below is a register, and every register is 0 after reset and clear (the layer is off).
//
// Symbol frame on the line, first bit first:
//   [parity bit P, if CTRL.par_on] then the symbol bits s[0], s[1], ... s[len-1].
// A symbol value is kept with s[0] in bit 0 (line order), bits at and above len are 0; sy_d
// and the queue entries use this form, so the marker bits are part of the value.
//
// Length. With MARK.m_on the marker is s[mpos] (one bit) or {s[mpos+1], s[mpos]} (two bits,
// MARK.m_two); its value v (0 to 3) picks LEN[v]. Without a marker every symbol has length
// LEN[0]. The length used (len_of) is LEN[v], raised to the end of the marker (mpos + 1 or
// mpos + 2) when shorter, raised to 1, and cut to 10. Receive knows the length once the marker
// bits are in; transmit takes it from the marker bits of the queued value.
//
// Parity. P is chosen so that the XOR of P, of the previous symbol's bits s[i] with
// i >= PSEL.pf, and of this symbol's bits s[i] with i < PSEL.pc, equals CTRL.par_odd. pf >= 10
// leaves the previous symbol out, pc = 0 leaves this symbol out. "Previous" is the symbol
// before on the same line (fill and dropped symbols too); after a transmit start (tx_on rising)
// and after s_sync or a receive start the previous symbol counts as all zeros. Receive checks
// P at the end of the symbol.
//
// Receive hold. When the parity covers the previous symbol (par_on and pf < 10) a symbol is
// only known good after the parity bit of the next one, and when a pair is dropped the first
// one must wait for the second. In these two cases a completed symbol is held until the next
// one completes and is then given out (sy_v) or dropped; otherwise it is given out at once.
// A held symbol waits as long as the line has no next symbol; s_sync discards it.
//
// Drop. A symbol x matches drop value D when len_of(x) = len_of(D) (the length condition)
// and x equals D on the bits that DMASK has set, among the first len_of(x) bits. With
// CTRL.drop_on and not drop_two every symbol that matches DA is dropped; with drop_two two
// symbols in a row, the first matching DA and the second DB, are both dropped (the pair is
// looked for at symbol boundaries only: x DA DB drops the last two, DA DA DB the last two).
// A drop gives sy_drop for one clock and no sy_v for the dropped symbols.
//
// Parity error. A failed check gives sy_err for one clock, discards the held symbol (the one
// the bad bit covers) and the current one, and stops the receiver until s_sync, rx_on low or
// clear: nothing more is given out, STAT bit 2 is set.
//
// Transmit. st_bit_v says st_bit is the next bit of the line (show-ahead); st_req in a clock
// with st_bit_v takes it, and the next bit shows in the following clock, also across a
// symbol boundary (no gap while symbols are available). st_req without st_bit_v is ignored.
// Units and classes (TXPRI v2, PE_SU_ABSORB_PLAN 4a). The line takes units of one or two
// symbols; a two-symbol unit is never split: once its first symbol is loaded, the next load is
// its second (the fill unit FA FB with CTRL.fill_two is such a unit). At a unit boundary the
// next unit comes from the class of the best rank (CLS) that has one ready: class H (one unit
// of one or two symbols, ready only when complete), class M (one unit of one symbol), class N
// (the queue below, one symbol per unit); fill (FA, CTRL.fill_on) only when none has one;
// else nothing (st_bit_v low until a write). st_fill is high
// while the bits shown belong to a fill symbol.
//
// Queue. Two entries of 10 bits, written through TQL then TQH (the TQH write queues the
// value). Two are enough because the queue only covers the firmware's reaction time: the
// symbol on the line is in its own shift register, so a writer that keeps the queue non-empty
// has at least one whole symbol time per write; longer runs come from the frame buffer through
// pe_pblock (G1/G2), not from flip-flops here. A write to TQH while the queue is full or while
// tx_on is 0 is not taken and sets STAT bit 5. tx_on low empties the queue and stops the line.
//
// Class units are written through TUL then TUH: TUH = {cls[1:0], more, 0, 0, 0, bits 9..8}
// puts {x_wd[1:0], TUL} into class cls (1 H, 2 M). For H, more = 1 is the first symbol of a
// two-symbol unit (the unit is not ready until a TUH with more = 0 gives its second); more = 0
// alone is a one-symbol unit. A TUH write is not taken (STAT bit 5) when cls is 0 or 3, when
// M gets more = 1 (M units are one symbol), when that class already holds a ready unit (it is
// free again in the clock its unit is loaded), when H gets a first symbol while assembling, or
// when tx_on is 0. tx_on low and clear empty H, M and a pending second symbol.
//
// Registers (x_addr; reads have no side effect, unlisted addresses read 0 and ignore writes):
//   0x00 CTRL  rw {drop_two, drop_on, fill_two, fill_on, par_odd, par_on, rx_on, tx_on}
//   0x01 PSEL  rw {pc[3:0], pf[3:0]}
//   0x02 MARK  rw {0, 0, 0, m_two, m_on, mpos[2:0]}
//   0x03 LENA  rw {LEN[1], LEN[0]}           (4 bits each)
//   0x04 LENB  rw {LEN[3], LEN[2]}
//   0x05 TQL   rw low 8 bits of the next queue value
//   0x06 TQH   w  queue {x_wd[1:0], TQL}; reads 0
//   0x07 STAT  r  {drop seen, fill sent, queue or class write not taken, parity error,
//                  symbol held, receiver stopped, queue entries[1:0]}
//              w  1 clears the matching one of the four sticky bits [7:4]
//   0x08 FAL, 0x09 FAH [1:0]  fill symbol FA       0x0A FBL, 0x0B FBH [1:0]  fill symbol FB
//   0x0C DAL, 0x0D DAH [1:0]  drop value DA        0x0E DBL, 0x0F DBH [1:0]  drop value DB
//   0x10 DML, 0x11 DMH [1:0]  drop mask DMASK
//   0x12 TUL   rw low 8 bits of the next class symbol
//   0x13 TUH   w  {cls[1:0], more, 0, 0, 0, x_wd[1:0]}: a class symbol (above); reads 0
//   0x14 TUS   r  {0, 0, H unit ready, H assembling, M unit ready, 0, 0, 0}
//   0x15 CLS   rw {0, 0, rank N[1:0], rank M[1:0], rank H[1:0]}: the lower rank goes first,
//              equal ranks in the order H, M, N (reset 0: H, M, N)
// "fill sent": the last bit of a fill unit (FA, or FB with fill_two) was taken.
// Settings are meant to change between frames; s_sync in the same clock as sb_v wins.
module pe_sym (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       clear,     // soft reset: every register to its reset value
    input  wire       x_we,
    input  wire [5:0] x_addr,
    input  wire [7:0] x_wd,
    output reg  [7:0] x_rd,
    // receive
    input  wire       sb_v,      // a received bit in this clock
    input  wire       sb,
    input  wire       s_sync,    // restart: partial symbol, held symbol, parity history, stop
    output reg        sy_v,
    output reg  [9:0] sy_d,
    output reg        sy_err,
    output reg        sy_drop,
    // transmit
    input  wire       st_req,    // the engine takes st_bit in this clock
    output wire       st_bit_v,
    output wire       st_bit,
    output reg        st_fill
`ifdef FORMAL
    // Observation ports for formal/pe_sym_props.sv only (not present in synthesis).
    , output wire [1:0] dbg_tqn,
    output wire [3:0]   dbg_tcnt,
    output wire [10:0]  dbg_tsr,
    output wire         dbg_fph,
    output wire         dbg_ld_fa,
    output wire         dbg_ld_q,
    output wire         dbg_rtail,
    output wire         dbg_rhv,
    output wire [3:0]   dbg_ri,
    output wire         dbg_rph,
    output wire         dbg_rstop,
    output wire [7:0]   dbg_ctrl,
    output wire [9:0]   dbg_hu0,
    output wire [9:0]   dbg_hu1,
    output wire         dbg_h_v,
    output wire         dbg_h_two,
    output wire         dbg_h_asm,
    output wire [9:0]   dbg_mu,
    output wire         dbg_m_v,
    output wire [9:0]   dbg_nx,
    output wire         dbg_nx_v,
    output wire         dbg_nx_fill,
    output wire [9:0]   dbg_tq0,
    output wire [9:0]   dbg_tq1,
    output wire [7:0]   dbg_tul,
    output wire [7:0]   dbg_tql,
    output wire [5:0]   dbg_cls,
    output wire         dbg_ld_h,
    output wire         dbg_ld_m,
    output wire         dbg_ld_nx,
    output wire         dbg_ld_any,
    output wire         dbg_push_ok,
    output wire         dbg_h_wok,
    output wire         dbg_m_wok
`endif
);

  localparam A_CTRL = 6'h00, A_PSEL = 6'h01, A_MARK = 6'h02, A_LENA = 6'h03, A_LENB = 6'h04;
  localparam A_TQL = 6'h05, A_TQH = 6'h06, A_STAT = 6'h07;
  localparam A_FAL = 6'h08, A_FAH = 6'h09, A_FBL = 6'h0A, A_FBH = 6'h0B;
  localparam A_DAL = 6'h0C, A_DAH = 6'h0D, A_DBL = 6'h0E, A_DBH = 6'h0F;
  localparam A_DML = 6'h10, A_DMH = 6'h11;
  localparam A_TUL = 6'h12, A_TUH = 6'h13, A_TUS = 6'h14, A_CLS = 6'h15;

  // ---------------------------------------------------------------- settings
  reg  [7:0] ctrl, psel, tql, tul;
  reg  [5:0] cls;
  reg  [4:0] mark;
  reg  [7:0] lena, lenb;
  reg  [9:0] fa, fb, da, db, dm;

  wire tx_on = ctrl[0], rx_on = ctrl[1], par_on = ctrl[2], par_odd = ctrl[3];
  wire fill_on = ctrl[4], fill_two = ctrl[5], drop_on = ctrl[6], drop_two = ctrl[7];
  wire [3:0] pf = psel[3:0], pc = psel[7:4];
  wire [2:0] mpos = mark[2:0];
  wire m_on = mark[3], m_two = mark[4];
  wire [3:0] mend = m_on ? ({1'b0, mpos} + 4'd1 + {3'd0, m_two}) : 4'd0;   // bits up to the marker's end
  wire hold = (drop_on && drop_two) || (par_on && pf < 4'd10);

  // bits i < n set
  function [9:0] lowm(input [3:0] n);
    integer i;
    begin
      for (i = 0; i < 10; i = i + 1) lowm[i] = (i < n);
    end
  endfunction

  // Functions read only their arguments, so a simulator re-evaluates a continuous assignment
  // that calls them when a setting changes (module signals read inside a function are not in
  // its sensitivity).
  // a LEN value raised to the marker end, raised to 1 and cut to 10
  function [3:0] clamp_len(input [3:0] l, input [3:0] me);
    reg [3:0] x;
    begin
      x = (l < me) ? me : l;
      if (x == 4'd0) x = 4'd1;
      if (x > 4'd10) x = 4'd10;
      clamp_len = x;
    end
  endfunction
  wire [15:0] els = {clamp_len(lenb[7:4], mend), clamp_len(lenb[3:0], mend),
                     clamp_len(lena[7:4], mend), clamp_len(lena[3:0], mend)};

  // the length of a symbol whose marker bits are those of v (els: the four lengths)
  function [3:0] len_of(input [9:0] v, input on, input two, input [2:0] p, input [15:0] el);
    reg [1:0] mk;
    begin
      mk = !on ? 2'd0 : two ? {v[{1'b0, p} + 4'd1], v[p]} : {1'b0, v[p]};
      case (mk)
        2'd0: len_of = el[3:0];
        2'd1: len_of = el[7:4];
        2'd2: len_of = el[11:8];
        default: len_of = el[15:12];
      endcase
    end
  endfunction

  // parity of the bits that the next symbol's P covers (i >= f) and of the bits that this
  // symbol's own P covers (i < c)
  function tail_par(input [9:0] v, input [3:0] f);
    tail_par = ^(v & ~lowm(f));
  endfunction
  function head_par(input [9:0] v, input [3:0] c);
    head_par = ^(v & lowm(c));
  endfunction

  // ---------------------------------------------------------------- transmit
  reg  [9:0]  tq0, tq1;      // queue, tq0 is the head
  reg  [1:0]  tqn;           // entries in it
  reg  [10:0] tsr;           // bits of the frame on the line, tsr[0] shown now
  reg  [3:0]  tcnt;          // bits of it not yet taken
  reg  [9:0]  nx;            // the second symbol of the unit on the line
  reg         nx_v;          // it is due: the next load takes it
  reg         nx_fill;       // it is a fill symbol (FB)
  reg  [9:0]  hu0, hu1, mu;  // class H unit (one or two symbols), class M unit (one)
  reg         h_v, h_two, h_asm, m_v;
  reg         tunit;         // the frame on the line ends a fill unit
  reg         ttail;         // tail parity of the last symbol loaded
  reg         st_ovf, st_fsent;

  assign st_bit_v = (tcnt != 4'd0);
  assign st_bit   = tsr[0];
  wire take  = st_req && st_bit_v;
  wire ld    = tx_on && (tcnt == 4'd0 || (take && tcnt == 4'd1));
  // the class of the best rank that has a unit ready: {rank, class} smallest
  wire [3:0] k_h = {cls[1:0], 2'd0}, k_m = {cls[3:2], 2'd1}, k_n = {cls[5:4], 2'd2};
  wire       n_v = tqn != 2'd0;
  wire       s_h = h_v && !(m_v && k_m < k_h) && !(n_v && k_n < k_h);
  wire       s_m = m_v && !(h_v && k_h < k_m) && !(n_v && k_n < k_m);
  wire       s_n = n_v && !(h_v && k_h < k_n) && !(m_v && k_m < k_n);
  wire ld_nx = ld && nx_v;
  wire ld_h  = ld && !nx_v && s_h;
  wire ld_m  = ld && !nx_v && s_m;
  wire ld_q  = ld && !nx_v && s_n;
  wire ld_fa = ld && !nx_v && !h_v && !m_v && !n_v && fill_on;
  wire ld_fb = ld_nx && nx_fill;
  wire [9:0] t_raw = ld_nx ? nx : ld_h ? hu0 : ld_m ? mu : ld_q ? tq0 : fa;
  wire [3:0] t_len = len_of(t_raw, m_on, m_two, mpos, els);
  wire [9:0] t_sym = t_raw & lowm(t_len);
  wire       t_p   = par_odd ^ ttail ^ head_par(t_sym, pc);
  wire       push  = x_we && x_addr == A_TQH;
  wire       push_ok = push && tx_on && (tqn != 2'd2 || ld_q);
  // class writes
  wire       upush = x_we && x_addr == A_TUH;
  wire       u_h = x_wd[7:6] == 2'd1, u_m = x_wd[7:6] == 2'd2, u_more = x_wd[5];
  wire [9:0] u_val = {x_wd[1:0], tul};
  wire       h_free = !h_v || ld_h;
  wire       h_wok = upush && tx_on && u_h && h_free && !(u_more && h_asm);
  wire       m_wok = upush && tx_on && u_m && !u_more && (!m_v || ld_m);
  wire       u_bad = upush && !h_wok && !m_wok;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      tq0 <= 10'd0; tq1 <= 10'd0; tqn <= 2'd0; tsr <= 11'd0; tcnt <= 4'd0;
      tunit <= 1'b0; ttail <= 1'b0; st_fill <= 1'b0;
      nx <= 10'd0; nx_v <= 1'b0; nx_fill <= 1'b0;
      hu0 <= 10'd0; hu1 <= 10'd0; h_v <= 1'b0; h_two <= 1'b0; h_asm <= 1'b0; mu <= 10'd0; m_v <= 1'b0;
    end else if (clear || !tx_on) begin
      tq0 <= 10'd0; tq1 <= 10'd0; tqn <= 2'd0; tsr <= 11'd0; tcnt <= 4'd0;
      tunit <= 1'b0; ttail <= 1'b0; st_fill <= 1'b0;
      nx <= 10'd0; nx_v <= 1'b0; nx_fill <= 1'b0;
      hu0 <= 10'd0; hu1 <= 10'd0; h_v <= 1'b0; h_two <= 1'b0; h_asm <= 1'b0; mu <= 10'd0; m_v <= 1'b0;
    end else begin
      // class H: a ready unit leaves when it is loaded; a write fills the free class
      if (ld_h && !h_wok) h_v <= 1'b0;
      if (h_wok) begin
        if (u_more) begin hu0 <= u_val; h_asm <= 1'b1; h_v <= 1'b0; end
        else if (h_asm) begin hu1 <= u_val; h_two <= 1'b1; h_asm <= 1'b0; h_v <= 1'b1; end
        else begin hu0 <= u_val; h_two <= 1'b0; h_v <= 1'b1; end
      end
      // class M
      if (ld_m && !m_wok) m_v <= 1'b0;
      if (m_wok) begin mu <= u_val; m_v <= 1'b1; end
      // queue: pop the head when it is loaded, then append a taken write
      if (ld_q) begin
        tq0 <= (push_ok && tqn == 2'd1) ? {x_wd[1:0], tql} : tq1;
        tq1 <= (push_ok && tqn == 2'd2) ? {x_wd[1:0], tql} : 10'd0;
        tqn <= push_ok ? tqn : tqn - 2'd1;
      end else if (push_ok) begin
        if (tqn == 2'd0) tq0 <= {x_wd[1:0], tql};
        else tq1 <= {x_wd[1:0], tql};
        tqn <= tqn + 2'd1;
      end
      // line
      if (ld_nx || ld_h || ld_m || ld_q || ld_fa) begin
        tsr     <= par_on ? {t_sym, t_p} : {1'b0, t_sym};
        tcnt    <= t_len + {3'd0, par_on};
        ttail   <= tail_par(t_sym, pf);
        st_fill <= ld_fb || ld_fa;
        tunit   <= ld_fb || (ld_fa && !fill_two);
        // the second symbol of a two-symbol unit waits in nx
        nx_v    <= (ld_h && h_two) || (ld_fa && fill_two);
        nx_fill <= ld_fa && fill_two;
        if (ld_h && h_two) nx <= hu1;
        else if (ld_fa && fill_two) nx <= fb;
      end else if (take) begin
        tsr  <= {1'b0, tsr[10:1]};
        tcnt <= tcnt - 4'd1;
        if (tcnt == 4'd1) begin
          st_fill <= 1'b0;
          tunit   <= 1'b0;
        end
      end
    end
  end

  // ---------------------------------------------------------------- receive
  reg  [9:0] rsym;           // bits of the symbol so far
  reg  [3:0] ri;             // how many
  reg        rph;            // its parity bit is in
  reg        rpar;
  reg        rtail;          // tail parity of the last completed symbol
  reg  [9:0] rhold;          // the held symbol
  reg        rhv, rhm;       // held symbol valid, it matches DA
  reg        rstop;          // stopped after a parity error
  reg        st_perr, st_dseen;

  wire       r_on   = rx_on && !s_sync && !rstop;
  wire       r_par  = r_on && sb_v && par_on && !rph;
  wire       r_bit  = r_on && sb_v && !(par_on && !rph);
  wire [9:0] r_n    = rsym | ({9'd0, sb} << ri);
  wire [3:0] r_len  = len_of(r_n, m_on, m_two, mpos, els);
  wire       r_end  = r_bit && (ri + 4'd1 >= mend) && (ri + 4'd1 >= r_len);
  wire       r_ok   = !par_on || ((rpar ^ rtail ^ head_par(r_n, pc)) == par_odd);
  wire [3:0] da_len = len_of(da, m_on, m_two, mpos, els);
  wire [3:0] db_len = len_of(db, m_on, m_two, mpos, els);
  wire       m_da   = (r_len == da_len) && (((r_n ^ da) & dm & lowm(r_len)) == 10'd0);
  wire       m_db   = (r_len == db_len) && (((r_n ^ db) & dm & lowm(r_len)) == 10'd0);
  wire       d_one  = drop_on && !drop_two && m_da;
  wire       d_two  = drop_on && drop_two && rhv && rhm && m_db;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      rsym <= 10'd0; ri <= 4'd0; rph <= 1'b0; rpar <= 1'b0; rtail <= 1'b0;
      rhold <= 10'd0; rhv <= 1'b0; rhm <= 1'b0; rstop <= 1'b0;
      sy_v <= 1'b0; sy_d <= 10'd0; sy_err <= 1'b0; sy_drop <= 1'b0;
    end else if (clear || !rx_on || s_sync) begin
      rsym <= 10'd0; ri <= 4'd0; rph <= 1'b0; rpar <= 1'b0; rtail <= 1'b0;
      rhold <= 10'd0; rhv <= 1'b0; rhm <= 1'b0; rstop <= 1'b0;
      sy_v <= 1'b0; sy_d <= 10'd0; sy_err <= 1'b0; sy_drop <= 1'b0;
    end else begin
      sy_v <= 1'b0; sy_d <= 10'd0; sy_err <= 1'b0; sy_drop <= 1'b0;
      if (r_par) begin
        rpar <= sb;
        rph  <= 1'b1;
      end else if (r_bit && !r_end) begin
        rsym <= r_n;
        ri   <= ri + 4'd1;
      end else if (r_end) begin
        rsym  <= 10'd0;
        ri    <= 4'd0;
        rph   <= 1'b0;
        rtail <= tail_par(r_n, pf);
        if (!r_ok) begin
          sy_err <= 1'b1;
          rstop  <= 1'b1;
          rhv    <= 1'b0;
          rhold  <= 10'd0;
        end else if (d_two) begin
          sy_drop <= 1'b1;
          rhv     <= 1'b0;
          rhold   <= 10'd0;
        end else if (d_one || hold) begin
          // the held one is checked now: give it out
          sy_v    <= rhv;
          sy_d    <= rhv ? rhold : 10'd0;
          sy_drop <= d_one;
          rhv     <= !d_one && hold;
          rhold   <= (!d_one && hold) ? r_n : 10'd0;
          rhm     <= m_da;
        end else begin
          sy_v <= 1'b1;
          sy_d <= r_n;
        end
      end
    end
  end

  // ---------------------------------------------------------------- registers
  wire wst = x_we && x_addr == A_STAT;
  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      ctrl <= 8'd0; psel <= 8'd0; mark <= 5'd0; lena <= 8'd0; lenb <= 8'd0; tql <= 8'd0; tul <= 8'd0; cls <= 6'd0;
      fa <= 10'd0; fb <= 10'd0; da <= 10'd0; db <= 10'd0; dm <= 10'd0;
      st_ovf <= 1'b0; st_fsent <= 1'b0; st_perr <= 1'b0; st_dseen <= 1'b0;
    end else if (clear) begin
      ctrl <= 8'd0; psel <= 8'd0; mark <= 5'd0; lena <= 8'd0; lenb <= 8'd0; tql <= 8'd0; tul <= 8'd0; cls <= 6'd0;
      fa <= 10'd0; fb <= 10'd0; da <= 10'd0; db <= 10'd0; dm <= 10'd0;
      st_ovf <= 1'b0; st_fsent <= 1'b0; st_perr <= 1'b0; st_dseen <= 1'b0;
    end else begin
      if (x_we)
        case (x_addr)
          A_CTRL: ctrl <= x_wd;
          A_PSEL: psel <= x_wd;
          A_MARK: mark <= x_wd[4:0];
          A_LENA: lena <= x_wd;
          A_LENB: lenb <= x_wd;
          A_TQL:  tql  <= x_wd;
          A_TUL:  tul  <= x_wd;
          A_CLS:  cls  <= x_wd[5:0];
          A_FAL:  fa[7:0] <= x_wd;
          A_FAH:  fa[9:8] <= x_wd[1:0];
          A_FBL:  fb[7:0] <= x_wd;
          A_FBH:  fb[9:8] <= x_wd[1:0];
          A_DAL:  da[7:0] <= x_wd;
          A_DAH:  da[9:8] <= x_wd[1:0];
          A_DBL:  db[7:0] <= x_wd;
          A_DBH:  db[9:8] <= x_wd[1:0];
          A_DML:  dm[7:0] <= x_wd;
          A_DMH:  dm[9:8] <= x_wd[1:0];
          default: ;
        endcase
      // sticky bits: an event in the same clock as a clearing write wins
      st_perr  <= (st_perr  && !(wst && x_wd[4])) || (r_end && !r_ok);
      st_ovf   <= (st_ovf   && !(wst && x_wd[5])) || (push && !push_ok) || u_bad;
      st_fsent <= (st_fsent && !(wst && x_wd[6])) || (tx_on && take && tcnt == 4'd1 && tunit);
      st_dseen <= (st_dseen && !(wst && x_wd[7])) || (r_end && r_ok && (d_one || d_two));
    end
  end

  always @(*) begin
    case (x_addr)
      A_CTRL: x_rd = ctrl;
      A_PSEL: x_rd = psel;
      A_MARK: x_rd = {3'd0, mark};
      A_LENA: x_rd = lena;
      A_LENB: x_rd = lenb;
      A_TQL:  x_rd = tql;
      A_STAT: x_rd = {st_dseen, st_fsent, st_ovf, st_perr, rhv, rstop, tqn};
      A_FAL:  x_rd = fa[7:0];
      A_FAH:  x_rd = {6'd0, fa[9:8]};
      A_FBL:  x_rd = fb[7:0];
      A_FBH:  x_rd = {6'd0, fb[9:8]};
      A_DAL:  x_rd = da[7:0];
      A_DAH:  x_rd = {6'd0, da[9:8]};
      A_DBL:  x_rd = db[7:0];
      A_DBH:  x_rd = {6'd0, db[9:8]};
      A_DML:  x_rd = dm[7:0];
      A_DMH:  x_rd = {6'd0, dm[9:8]};
      A_TUL:  x_rd = tul;
      A_TUS:  x_rd = {2'd0, h_v, h_asm, m_v, 3'd0};
      A_CLS:  x_rd = {2'd0, cls};
      default: x_rd = 8'd0;
    endcase
  end

`ifdef FORMAL
  assign dbg_tqn   = tqn;
  assign dbg_tcnt  = tcnt;
  assign dbg_tsr   = tsr;
  assign dbg_fph   = nx_v;
  assign dbg_ld_fa = ld_fa;
  assign dbg_ld_q  = ld_q;
  assign dbg_rtail = rtail;
  assign dbg_rhv   = rhv;
  assign dbg_ri    = ri;
  assign dbg_rph   = rph;
  assign dbg_rstop = rstop;
  assign dbg_ctrl  = ctrl;
  assign dbg_hu0 = hu0; assign dbg_hu1 = hu1; assign dbg_h_v = h_v; assign dbg_h_two = h_two;
  assign dbg_h_asm = h_asm; assign dbg_mu = mu; assign dbg_m_v = m_v; assign dbg_nx = nx;
  assign dbg_nx_v = nx_v; assign dbg_nx_fill = nx_fill; assign dbg_tq0 = tq0; assign dbg_tq1 = tq1;
  assign dbg_tul = tul; assign dbg_tql = tql; assign dbg_cls = cls; assign dbg_ld_h = ld_h;
  assign dbg_ld_m = ld_m; assign dbg_ld_nx = ld_nx; assign dbg_push_ok = push_ok;
  assign dbg_ld_any = ld_nx || ld_h || ld_m || ld_q || ld_fa;
  assign dbg_h_wok = h_wok; assign dbg_m_wok = m_wok;
`endif

endmodule
