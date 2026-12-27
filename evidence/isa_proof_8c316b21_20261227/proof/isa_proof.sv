// 코어 회로(pe_core)와 설명서로 쓴 모델(isa_step)을 나란히 놓고, 한 틱 뒤의 상태와 요청이 같은지 묻는 증명 틀
//
// One tick of hart HART: clock A (slot == HART, the hart's own clock) and clock B (the other hart's clock).
// Every input of the core is a free input of this module, so it can have any value in any clock. The state of the
// core in the first clock is free too (the circuit has no initial values), unless FROM_RESET is defined.
//
// The wrapper keeps what the hart and the core's inputs were in clock A (a_*) and in clock B (b_*), gives them to
// the model, and compares:
//   after clock A  the requests of the core in clock A, the pin registers, the event flags (file isa_checks.vh)
//   after clock B  the whole state of the hart
// "// probe <wire> <path>" lines: the run script connects the wire to a register inside the core, read only.
`default_nettype none
module isa_proof #(parameter HART = `P_HART, parameter [15:0] OPS = `P_OPS, parameter RUNS = `P_RUNS) (
    input wire        clk,
    input wire        i_rst_n,           // used only with INV_PROOF
    input wire        soft_rst,
    input wire        soft_rst_next,
    input wire [1:0]  run,
    input wire [9:0]  start1,
    input wire [15:0] fetch_ins,
    input wire [7:0]  pins_in,
    input wire [4:0]  gpi,
    input wire        in_empty,
    input wire [7:0]  in_data,
    input wire        out_full,
    input wire        pin_empty,
    input wire [7:0]  pin_data,
    input wire        pout_full,
    input wire [7:0]  peer_low,
    input wire [7:0]  peer_high,
    input wire [7:0]  peer_oe,
    input wire [7:0]  pb_oe,
    input wire [7:0]  pb_flip,
    input wire [7:0]  other_low,
    input wire        peer_gpo_we,
    input wire [5:0]  peer_gpo,
    input wire        peer_sel_we,
    input wire [2:0]  peer_sel_pin,
    input wire        peer_sel_pol,
    input wire        peer_sel_oe,
    input wire        mem_refused,       // the port of the shared SRAM goes to somebody else at the end of this clock (pe_shm: busy_u)
    input wire [7:0]  dm_rdata,
    input wire        fb_locked,         // the frame buffer rule drops a store now (project.v: !fb_ok)
    input wire        tx_busy,
    input wire        rx_own,
    input wire        rx_done,
    input wire        rx_crc_ok,
    input wire [10:0] rx_len,
    input wire        pel_fire,
    input wire        pel_fire_hart,
    input wire [2:0]  pel_fire_pin,
    input wire        pel_fire_val,
    input wire        pel_fire_oe,
    input wire        pel_busy,
    input wire [63:0] dly_regs,          // the eight delay line registers
    input wire [7:0]  dly_cal,           // calibration value
    input wire [22:0] pel_period,        // period estimate of the launcher
    input wire [1:0]  su_own,
    input wire [7:0]  su_rdata,
    input wire        su_stall,
    input wire        inj_req,
    input wire        inj_hart,
    input wire [15:0] inj_word
);
  localparam H = (HART != 0);

`ifdef FROM_RESET
  // Runs from reset: rst_n is low in the first clock only, then the core starts from its reset state.
  reg started = 1'b0;
  always @(posedge clk) started <= 1'b1;
  wire rst_n = started;
`elsif INV_PROOF
  wire rst_n = i_rst_n;
`elsif HARD_RESET
  // rst_n is low in the first clock only; the registers of that clock are free.
  reg started = 1'b0;
  always @(posedge clk) started <= 1'b1;
  wire rst_n = started;
`else
  // Any state: rst_n is high, the registers of the first clock are free.
  wire rst_n = 1'b1;
`endif

  // ---- the circuit, unchanged -------------------------------------------------------------------------------------
  wire [9:0]  fetch_addr, pc0, pc1;
  wire [7:0]  pin_out, pin_oe, pin_x, out_data, own_low, own_high, own_oe, dm_addr, dm_wdata, tx_len, pel_arm_off;
  wire [5:0]  gpo, gpo_wd;
  wire        in_pop, out_push, pin_pop, pout_push, gpo_we, sel_we, sel_pol, sel_oe, dm_req, dm_we, dm_x;
  wire [2:0]  sel_pin, pel_arm_pin, pel_ref_pin, dly_sel;
  wire [1:0]  dm_page, halted, late;
  wire        rx_arm, tx_start, cap_arm, cap_stop, pel_arm, pel_arm_hart, pel_arm_val, pel_ref_pol, pel_ref_oe;
  wire        dly_we, dly_rcal, su_wr, su_rd, inj_ack, slot_o;
  wire [4:0]  su_sel;
  wire [3:0]  flags;
  wire        dm_skip, dm_gnt;
  wire [7:0]  dly_rdata;

  pe_core u_core (
      .clk(clk), .rst_n(rst_n), .soft_rst(soft_rst), .soft_rst_next(soft_rst_next), .run(run), .start1(start1),
      .fetch_addr(fetch_addr), .fetch_ins(fetch_ins), .pins_in(pins_in), .gpi(gpi),
      .pin_out(pin_out), .pin_oe(pin_oe), .pin_x(pin_x), .gpo(gpo),
      .in_empty(in_empty), .in_data(in_data), .in_pop(in_pop),
      .out_full(out_full), .out_data(out_data), .out_push(out_push),
      .pin_empty(pin_empty), .pin_data(pin_data), .pin_pop(pin_pop), .pout_full(pout_full), .pout_push(pout_push),
      .peer_low(peer_low), .peer_high(peer_high), .peer_oe(peer_oe),
      .own_low(own_low), .own_high(own_high), .own_oe(own_oe),
      .pb_oe(pb_oe), .pb_flip(pb_flip), .other_low(other_low),
      .peer_gpo_we(peer_gpo_we), .peer_gpo(peer_gpo), .peer_sel_we(peer_sel_we), .peer_sel_pin(peer_sel_pin),
      .peer_sel_pol(peer_sel_pol), .peer_sel_oe(peer_sel_oe),
      .gpo_we(gpo_we), .gpo_wd(gpo_wd), .sel_we(sel_we), .sel_pin(sel_pin), .sel_pol(sel_pol), .sel_oe(sel_oe),
      .dm_req(dm_req), .dm_we(dm_we), .dm_addr(dm_addr), .dm_wdata(dm_wdata), .dm_x(dm_x), .dm_page(dm_page),
      // dm_io and dm_io_rdata are tied to 0 at both cores of the top level (project.v), so they are here.
      .dm_skip(dm_skip), .dm_io(1'b0), .dm_io_rdata(8'd0), .dm_gnt(dm_gnt), .dm_rdata(dm_rdata),
      .tx_busy(tx_busy), .rx_own(rx_own), .rx_done(rx_done), .rx_crc_ok(rx_crc_ok), .rx_len(rx_len),
      .rx_arm(rx_arm), .tx_start(tx_start), .tx_len(tx_len), .cap_arm(cap_arm), .cap_stop(cap_stop),
      .halted(halted), .late(late), .pc0(pc0), .pc1(pc1),
      .pel_fire(pel_fire), .pel_fire_hart(pel_fire_hart), .pel_fire_pin(pel_fire_pin),
      .pel_fire_val(pel_fire_val), .pel_fire_oe(pel_fire_oe), .pel_busy(pel_busy),
      .pel_arm(pel_arm), .pel_arm_hart(pel_arm_hart), .pel_arm_pin(pel_arm_pin), .pel_arm_val(pel_arm_val),
      .pel_arm_off(pel_arm_off), .pel_ref_pin(pel_ref_pin), .pel_ref_pol(pel_ref_pol), .pel_ref_oe(pel_ref_oe),
      .dly_we(dly_we), .dly_sel(dly_sel), .dly_rcal(dly_rcal), .dly_rdata(dly_rdata),
      .su_own(su_own), .su_wr(su_wr), .su_rd(su_rd), .su_sel(su_sel), .su_rdata(su_rdata), .su_stall(su_stall),
      .inj_req(inj_req), .inj_hart(inj_hart), .inj_word(inj_word), .inj_ack(inj_ack),
      .slot_o(slot_o), .flags(flags)
  );

`include "isa_world.vh"    // what lies between the ports of the core and the words of the manual
`include "isa_state.vh"    // the state of the hart: probes into the registers of the core
`include "isa_model.vh"    // what is kept from clock A and clock B, and the model
`include "isa_inv.vh"      // facts about the registers that hold in every state that can occur
`ifdef INV_PROOF
  // only the facts of isa_inv.vh
`elsif RESET_PROOF
`include "isa_reset.vh"    // one clock of soft reset, or of rst_n
`else
`include "isa_checks.vh"   // the assumptions, the comparisons and the covers
`include "isa_pins.vh"     // how the harts' pin registers make a pin, and how a word of the debug unit gets in
`endif
endmodule

// One cover per instruction form, in a module of its own so that each has its own name (cov[form].c.C_form).
module isa_form_cover (input wire hit);
  always @* begin C_form: cover (hit); end
endmodule
`default_nettype wire
