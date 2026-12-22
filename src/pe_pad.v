// core 의 pad 레지스터(pad 규칙: 켜짐과 값의 순서)와, Protocol Block 의 반 clock 전이를 wired AND 뜻 그대로 pad 에 내는 falling-edge 부분
`default_nettype none

// The pad flip-flops of a core, moved out of pe_core so that a formal wrapper can drive them
// alone (PE_SU_ABSORB_PLAN 21.6, option iii).
//
// want_out / want_oe: what the harts and their peers ask of the pads this clock, already the
// wired AND of everybody (the Protocol Block's share is its value in the first half of the
// clock before, see project.v).
// pb_oe, pb_flip: the Protocol Block's enables and the pins it flips at the falling edge of
// this clock (its xpend). others_low: pins that a hart or the other core pulls low. A pin is
// flipped here only where the Protocol Block drives it and nobody else pulls it low: there
// the wired AND result is the Protocol Block's value, so the flip keeps the wired AND meaning
// (a pin somebody pulls low stays low).
//
// The pin's value is pin_out ^ pin_x. pin_out and pin_oe change at rising edges only, pin_x
// at falling edges only, so no pin has two flip-flops changing at one edge (no glitch).
// Pad rule (docs/dual_role.md, Pad timing): no pad changes its output and its enable bit at
// the same edge where the state in between would be low; the rule looks at the pin's value.
module pe_pad (
    input  wire       clk,
    input  wire       rst_n,
    input  wire [7:0] want_out,
    input  wire [7:0] want_oe,
    input  wire [7:0] pb_oe,
    input  wire [7:0] pb_flip,
    input  wire [7:0] others_low,
    output reg  [7:0] pin_out,
    output reg  [7:0] pin_oe,
    output reg  [7:0] pin_x
);
  wire [7:0] pe         = pin_out ^ pin_x;
  wire [7:0] up_first   = ~pin_oe & ~pe & want_oe & want_out;
  wire [7:0] down_first =  pin_oe &  pe & ~want_oe;
  reg  [7:0] xpend;
  // a pin the pad rule stages this clock shows the rule's value (released, output 1) and is
  // not flipped
  wire [7:0] flip       = pb_oe & pb_flip & ~others_low & ~(up_first | down_first);

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      pin_out <= 8'd0;
      pin_oe  <= 8'd0;
      xpend   <= 8'd0;
    end else begin
      pin_out <= (want_out | down_first) ^ pin_x;
      pin_oe  <= want_oe & ~up_first;
      xpend   <= flip;
    end
  end
  always @(negedge clk or negedge rst_n)
    if (!rst_n) pin_x <= 8'd0;
    else pin_x <= pin_x ^ xpend;
endmodule
