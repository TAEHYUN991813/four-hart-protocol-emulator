// SRAM 매크로 하나 옆에서 MBIST 제어기와 같은 순서로 BIST 핀을 하강 edge 레지스터로 구동하고 읽은 word 를 비교해 syndrome 을 사슬로 넘기는 collar
`default_nettype none

// Local part of the SRAM self test (pe_mbist, docs/mbist.md), one per macro, placed by its
// pins. pe_mbist keeps the run state machine, the result registers and the host interface;
// it sends only run, alg and allbg to the collars, and the bist_en of each macro.
//
// While its macro's bist_en is 1 the collar steps the same sequencer as pe_mbist (the
// expressions below are those of pe_mbist): one operation per clock while run is 1, from
// background, element, operation and address 0 (cleared while bist_en is 0). It drives
// the macro's A_BIST_* pins from that state, so the address and data bus stays next to the
// macro instead of running to all five macros. A read issued in clock c is compared in
// clock c + 1 against the expected word, as in pe_mbist; the syndrome (read XOR expected)
// of that read is ORed into the chain syn_in -> syn_out, and is 0 in every other clock.
// Only the macro under test has bist_en = 1, so the chain end carries its syndrome.
// With bist_en = 0 the BIST enables and address are 0 (the macro uses its functional port);
// bist_din keeps the last pattern for the one clock after bist_en falls (the state is
// cleared at the end of that clock) and is 0 after it, with no access in either.
//
// Output stage on the falling clock edge: the values the pins need for the next rising
// edge (act, w_now, x_now, bg, addr) are registered at the falling edge in the middle of
// the clock, and the pins are decoded from those registers. At every rising edge the
// macro sees the same pin values as without the stage (no added clock), but a pin now
// changes half a clock after the edge the macro samples on, so the macro's hold time is met
// by construction and the repair steps add no delay cells on these short paths next to the
// macro. Both halves of the clock carry half a period of setup (sequencer -> stage, stage
// -> macro pin). The stage is clocked through two inverters of the chip clock, eight
// flip-flops each (max fanout), instantiated as cells in the hardening flow (PE_DLY_CELLS,
// kept through the resizer by RSZ_DONT_TOUCH_RX); any other synthesis or simulation uses ~clk.
// Reset clears the stage, so the pins are inactive (all 0) from reset on.
module pe_mbist_col #(
    parameter BIG   = 1'b0,                   // 1: 1024 words, 0: 512 words
    parameter FIRST = 1'b0                    // 1: first collar of a chain (syn_in is not read)
) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        en,                    // bist_en of this macro (pe_mbist)
    input  wire        run,                   // pe_mbist issues one operation in this clock
    input  wire        alg,                   // 1: March SS, 0: March C-
    input  wire        allbg,                 // five backgrounds
    output wire        bist_men,              // A_BIST_MEN, A_BIST_WEN, ... of this macro
    output wire        bist_wen,
    output wire        bist_ren,
    output wire [9:0]  bist_addr,
    output wire [15:0] bist_din,
    input  wire [15:0] dout,                  // A_DOUT of this macro
    input  wire [15:0] syn_in,                // chain from the previous collar (0 at the first)
    output wire [15:0] syn_out
);

  reg  [2:0]  bg, el, op;
  reg  [9:0]  addr;
  reg         c_rd;
  reg  [2:0]  c_bg;

  function [15:0] pattern(input [2:0] b);
    case (b)
      3'd1:    pattern = 16'h5555;
      3'd2:    pattern = 16'h3333;
      3'd3:    pattern = 16'h0F0F;
      3'd4:    pattern = 16'h00FF;
      default: pattern = 16'h0000;
    endcase
  endfunction

  // Sequencer, as in pe_mbist.
  wire       mid    = (el != 3'd0) && (el != 3'd5);
  wire       y      = (el == 3'd2) || (el == 3'd4);
  wire       w_now  = (el == 3'd0) || (mid && (alg ? (op == 3'd2 || op == 3'd4) : (op == 3'd1)));
  wire       x_now  = mid && (y ^ (alg ? (op == 3'd4) : (op == 3'd1)));
  wire       lastop = !mid || (alg ? (op == 3'd4) : (op == 3'd1));
  wire       down   = (el == 3'd3) || (el == 3'd4);
  wire       ndown  = (el == 3'd2) || (el == 3'd3);   // the next element runs down
  wire [9:0] amax   = BIG ? 10'd1023 : 10'd511;
  wire       lasta  = down ? (addr == 10'd0) : (addr == amax);
  wire       laste  = (el == 3'd5);
  wire       lastbg = !allbg || (bg == 3'd4);
  wire       act    = run && en;

  // falling-edge output stage
  wire       clk_n0, clk_n1;
`ifdef PE_DLY_CELLS
  (* keep *) sg13cmos5l_inv_2 u_ckn0 (.A(clk), .Y(clk_n0));
  (* keep *) sg13cmos5l_inv_2 u_ckn1 (.A(clk), .Y(clk_n1));
`else
  assign clk_n0 = ~clk;
  assign clk_n1 = ~clk;
`endif
  reg        o_act, o_w, o_x;
  reg  [2:0] o_bg;
  reg  [9:0] o_addr;

  always @(posedge clk_n0 or negedge rst_n) begin
    if (!rst_n) begin
      o_act <= 1'b0; o_w <= 1'b0; o_x <= 1'b0; o_bg <= 3'd0; o_addr[1:0] <= 2'd0;
    end else begin
      o_act <= act; o_w <= w_now; o_x <= x_now; o_bg <= bg; o_addr[1:0] <= addr[1:0];
    end
  end

  always @(posedge clk_n1 or negedge rst_n) begin
    if (!rst_n) o_addr[9:2] <= 8'd0;
    else        o_addr[9:2] <= addr[9:2];
  end

  assign bist_men  = o_act;
  assign bist_wen  = o_act && o_w;
  assign bist_ren  = o_act && !o_w;
  assign bist_addr = o_addr;
  assign bist_din  = pattern(o_bg) ^ {16{o_x}};

  // The compare result of this collar and its chain output are kept as nets (keep), so that
  // synthesis compares A_DOUT inside each collar, by its macro, instead of merging the five
  // compares and the OR chain into one cone (which put it in the middle of the die and
  // carried every macro's A_DOUT there).
  // The first collar of a chain has no syn_o net: there syn_o would equal cmp, and two kept
  // nets of one value stay as 16 wire-to-wire connections whose buffer order in synthesis
  // differs from run to run.
  (* keep *) wire [15:0] cmp;
  // A compared read was not the last operation of elements 1 to 4 (it left the element as
  // it was), or a read of element 5 (x = 0): its x is y of the element now.
  assign cmp     = {16{c_rd}} & (dout ^ pattern(c_bg) ^ {16{y}});
  generate
    if (FIRST) begin : g_first
      assign syn_out = cmp;
      wire _unused = &{syn_in, 1'b0};
    end else begin : g_chain
      (* keep *) wire [15:0] syn_o;
      assign syn_o   = syn_in | cmp;
      assign syn_out = syn_o;
    end
  endgenerate

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      bg <= 3'd0; el <= 3'd0; op <= 3'd0; addr <= 10'd0;
      c_rd <= 1'b0; c_bg <= 3'd0;
    end else begin
      // compare stage
      c_rd <= act && !w_now;
      c_bg <= bg;
      if (!en) begin
        bg <= 3'd0; el <= 3'd0; op <= 3'd0; addr <= 10'd0;
      end else if (run) begin
        if (!lastop) begin
          op <= op + 3'd1;
        end else begin
          op <= 3'd0;
          if (!lasta) begin
            addr <= down ? addr - 10'd1 : addr + 10'd1;
          end else if (!laste) begin
            el <= el + 3'd1;
            addr <= ndown ? amax : 10'd0;
          end else begin
            el <= 3'd0;
            addr <= 10'd0;
            if (!lastbg) bg <= bg + 3'd1;
          end
        end
      end
    end
  end

endmodule
