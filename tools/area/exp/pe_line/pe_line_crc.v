// 범용 line unit 의 공유 CRC 엔진: 폭, 다항식, 초기값, 반사, xorout, residue 를 설정으로 받아 clock 당 1 또는 2 비트를 처리하는 LFSR
`default_nettype none

// One CRC engine shared by the transmit and the receive engine of pe_line (only one of them
// runs a frame at a time). Every protocol value is a setting. The data bits enter in line
// order, so one shift direction serves both bit orders of a CRC: the state sits in crc[w:0]
// and shifts right, the feedback and the first output bit are crc[0]. For a CRC usually
// written MSB first (non-reflected), the writer reverses the generator, the initial value
// and the residue over w + 1 bits; the bits on the line are the same.
//   poly     generator without its top term, in [w:0] (reversed as said)
//   w        width - 1, used only at start: init1 loads ones into crc[w:0].
//   res      the value the state has after a good frame (its check bits included), already
//            inverted by the writer when the protocol inverts the check bits.
//   xout1    the bits sent are inverted (the residue is not affected: see res).
// A secondary setting (poly2, res2 of up to 8 bits, init2, w2) is chosen per frame with sel2
// at start.
// Two data bits per clock with `two` (d[0] first).
module pe_line_crc (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        start,      // load the initial state (and take sel2)
    input  wire        sel2,
    input  wire        step,       // take d this clock
    input  wire        two,        // two bits this clock
    input  wire [1:0]  d,
    input  wire        shift_out,  // move the state toward the output by one (or two) bits
    output wire [1:0]  q,          // the next bit(s) to send, q[0] first
    output wire        res_ok,     // state equals the residue
    // settings
    input  wire [4:0]  w,
    input  wire [31:0] poly,
    input  wire        init1,
    input  wire        xout1,
    input  wire [31:0] res,
    input  wire [2:0]  w2,
    input  wire [7:0]  poly2,
    input  wire [7:0]  res2,
    input  wire        init2
);

  reg  [31:0] crc;
  reg         use2;

  wire [31:0] pl = use2 ? {24'd0, poly2} : poly;
  wire [31:0] rs = use2 ? {24'd0, res2} : res;

  // one bit in: fixed feedback position, no mask needed (unused bits stay 0: the
  // polynomial has none there and nothing shifts in from outside the state)
  function [31:0] adv;
    input [31:0] c;
    input        b;
    input [31:0] p;
    begin
      adv = (c >> 1) ^ ((c[0] ^ b) ? p : 32'd0);
    end
  endfunction

  wire [31:0] one  = adv(crc, d[0], pl);
  wire [31:0] two_ = adv(one, d[1], pl);
  wire [31:0] so1  = crc >> 1;
  wire [31:0] so2  = crc >> 2;

  // ones in the state's bits for an all-ones start (thermometer from the width)
  wire [4:0]  ws    = sel2 ? {2'b00, w2} : w;
  wire [31:0] th    = ~(32'hFFFF_FFFE << ws);                 // [ws:0]

  assign q      = crc[1:0] ^ {2{xout1}};
  assign res_ok = crc == rs;

  always @(posedge clk or negedge rst_n) begin
    if (!rst_n) begin
      crc  <= 32'd0;
      use2 <= 1'b0;
    end else if (start) begin
      use2 <= sel2;
      crc  <= (sel2 ? init2 : init1) ? th : 32'd0;
    end else if (step) begin
      crc  <= two ? two_ : one;
    end else if (shift_out) begin
      crc  <= two ? so2 : so1;
    end
  end

endmodule
