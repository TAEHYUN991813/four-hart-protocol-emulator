# pe_su.v 의 RX FIFO 를 깊이 매개변수 RXD(한 곳)로 바꾸는 편집기(B6 초안, 2 의 거듭제곱이 아닌 깊이도)
import sys
src, dst = sys.argv[1], sys.argv[2]
depth = sys.argv[3] if len(sys.argv) > 3 else "4"
t = open(src).read()
def rep(a, b):
    global t
    assert t.count(a) == 1, a[:70]
    t = t.replace(a, b)
rep("module pe_su #(\n    parameter ADV = 1\n", "module pe_su #(\n    parameter ADV = 1,\n    // RX FIFO depth in entries (B6): the one place it is set; 2 or more, at most 15\n    parameter RXD = %s\n" % depth)
rep("    output wire [1:0]    dbg_rqc,\n    output wire          dbg_rwp,\n    output wire          dbg_rrp,\n    output wire [15:0]   dbg_rq,\n",
    "    output wire [$clog2(RXD+1)-1:0] dbg_rqc,   // entries in the RX FIFO, 0 to RXD\n    output wire [$clog2(RXD)-1:0] dbg_rwp,\n    output wire [$clog2(RXD)-1:0] dbg_rrp,\n    output wire [8*RXD-1:0] dbg_rq,           // entry i at bits 8i + 7 .. 8i\n")
rep("    output wire [7:0]    dbg_rr,       // repeats of entries 1, 0 (repeat compression)\n",
    "    output wire [4*RXD-1:0] dbg_rr,           // repeats of entry i at bits 4i + 3 .. 4i (repeat compression)\n")
rep("""  reg  [7:0]  rq0, rq1;
  reg         rwp, rrp;
  reg  [1:0]  rqc;
  wire        rempty = (rqc == 2'd0);
  wire        rfull  = rqc[1];
  wire [7:0]  rhead  = rrp ? rq1 : rq0;
  reg  [1:0]  rqh0, rqh1;              // bits 9..8 of a symbol word (sym_rx), else 0
  wire [1:0]  rhead_h = rrp ? rqh1 : rqh0;
""", """  // RX FIFO: RXD entries (B6; two before), entry i in rqv[8i +: 8], rqhv[2i +: 2], rrv[4i +: 4];
  // the pointers count 0 to RXD - 1 and wrap there (RXD need not be a power of two)
  localparam RXP = $clog2(RXD), RXC = $clog2(RXD + 1);
  reg  [8*RXD-1:0] rqv;
  reg  [RXP-1:0] rwp, rrp;
  reg  [RXC-1:0] rqc;
  wire [3:0]  rqc4   = rqc;            // the count as the low nibble of the default read
  wire        rempty = (rqc == {RXC{1'b0}});
  wire        rfull  = (rqc == RXD[RXC-1:0]);
  wire [7:0]  rhead  = rqv[8*rrp +: 8];
  reg  [2*RXD-1:0] rqhv;               // bits 9..8 of a symbol word (sym_rx), else 0
  wire [1:0]  rhead_h = rqhv[2*rrp +: 2];
  wire [RXP-1:0] rtp = (rwp == {RXP{1'b0}}) ? RXD[RXP-1:0] - 1'b1 : rwp - 1'b1;   // the tail
  wire [RXP-1:0] rwp_n = (rwp == RXD[RXP-1:0] - 1'b1) ? {RXP{1'b0}} : rwp + 1'b1;
  wire [RXP-1:0] rrp_n = (rrp == RXD[RXP-1:0] - 1'b1) ? {RXP{1'b0}} : rrp + 1'b1;
""")
rep("""  reg  [3:0]  rr0, rr1;                // repeats still in each entry
  wire [3:0]  rr_h   = rrp ? rr1 : rr0;  // of the head
  wire [3:0]  rr_t   = rwp ? rr0 : rr1;  // of the last entry written (the tail)
""", """  reg  [4*RXD-1:0] rrv;                // repeats still in each entry
  wire [3:0]  rr_h   = rrv[4*rrp +: 4];  // of the head
  wire [3:0]  rr_t   = rrv[4*rtp +: 4];  // of the last entry written (the tail)
""")
rep("""  wire [9:0]  r_tail   = rwp ? {rqh0, rq0} : {rqh1, rq1};""",
    """  wire [9:0]  r_tail   = {rqhv[2*rtp +: 2], rqv[8*rtp +: 8]};""")
rep("(rr_t != 4'd15) && !(rpop_e && rqc == 2'd1);   // not into an entry leaving now",
    "(rr_t != 4'd15) && !(rpop_e && rqc == 1);   // not into an entry leaving now")
rep("""      rq0 <= 8'd0; rq1 <= 8'd0; rqh0 <= 2'd0; rqh1 <= 2'd0;
      rwp <= 1'b0; rrp <= 1'b0; rqc <= 2'd0; rr0 <= 4'd0; rr1 <= 4'd0;
    end else if (clear || rflush) begin
      rwp <= 1'b0; rrp <= 1'b0; rqc <= 2'd0; rr0 <= 4'd0; rr1 <= 4'd0;
    end else begin
      if (rxn_pop) begin   // the whole entry leaves: its repeats go with it
        if (rrp) rr1 <= 4'd0; else rr0 <= 4'd0;
      end
      if (rpush_ok) begin
        if (rwp) begin rq1 <= rp_d; rqh1 <= rp_h; rr1 <= 4'd0; end
        else begin rq0 <= rp_d; rqh0 <= rp_h; rr0 <= 4'd0; end
        rwp <= rwp + 1'b1;
      end
      // a repeat taken by a read and one added by rmerge to the same entry cancel
      if (rmerge && !(rpop && !rpop_e && rwp != rrp)) begin
        if (rwp) rr0 <= rr0 + 4'd1; else rr1 <= rr1 + 4'd1;
      end
      if (rpop && !rpop_e && !(rmerge && rwp != rrp)) begin
        if (rrp) rr1 <= rr1 - 4'd1; else rr0 <= rr0 - 4'd1;
      end
      if (rpop_e) rrp <= rrp + 1'b1;
      if (rpush_ok && !rpop_e) rqc <= rqc + 2'd1;
      if (rpop_e && !rpush_ok) rqc <= rqc - 2'd1;
    end""", """      rqv <= {8*RXD{1'b0}}; rqhv <= {2*RXD{1'b0}};
      rwp <= {RXP{1'b0}}; rrp <= {RXP{1'b0}}; rqc <= {RXC{1'b0}}; rrv <= {4*RXD{1'b0}};
    end else if (clear || rflush) begin
      rwp <= {RXP{1'b0}}; rrp <= {RXP{1'b0}}; rqc <= {RXC{1'b0}}; rrv <= {4*RXD{1'b0}};
    end else begin
      if (rxn_pop)   // the whole entry leaves: its repeats go with it
        rrv[4*rrp +: 4] <= 4'd0;
      if (rpush_ok) begin
        rqv[8*rwp +: 8] <= rp_d; rqhv[2*rwp +: 2] <= rp_h; rrv[4*rwp +: 4] <= 4'd0;
        rwp <= rwp_n;
      end
      // a repeat taken by a read and one added by rmerge to the same entry (one entry held)
      // cancel
      if (rmerge && !(rpop && !rpop_e && rqc == 1))
        rrv[4*rtp +: 4] <= rr_t + 4'd1;
      if (rpop && !rpop_e && !(rmerge && rqc == 1))
        rrv[4*rrp +: 4] <= rr_h - 4'd1;
      if (rpop_e) rrp <= rrp_n;
      if (rpush_ok && !rpop_e) rqc <= rqc + 1'b1;
      if (rpop_e && !rpush_ok) rqc <= rqc - 1'b1;
    end""")
rep("      5'd31:  rdata = pg2 ? {snap_v, 5'd0, snap[9:8]} : {2'b0, tcnt, 2'b0, rqc};\n      default: rdata = {2'b0, tcnt, 2'b0, rqc};",
    "      5'd31:  rdata = pg2 ? {snap_v, 5'd0, snap[9:8]} : {2'b0, tcnt, rqc4};\n      default: rdata = {2'b0, tcnt, rqc4};")
rep("  assign dbg_rq       = {rq1, rq0};", "  assign dbg_rq       = rqv;")
rep("  assign dbg_rr       = {rr1, rr0};", "  assign dbg_rr       = rrv;")
open(dst, "w").write(t)
print("ok")
