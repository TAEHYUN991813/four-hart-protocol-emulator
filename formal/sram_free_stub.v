// formal 용 SRAM 매크로 대역(512x16, 1024x16): 읽기 값을 스크립트가 이어 주는 선(d)으로 내는 모델
`default_nettype none

// Stand in for the IHP macros in formal/run_formal_coreiso.sh. The read data d is left
// undriven here: the script connects d of core 0's macros in both copies of the chip to
// one input of the props (the same word in both), and d of core 1's macros to an input of
// its own in each copy (free in every clock, so core 1's memories differ between them).
module RM_IHPSG13_1P_512x16_c2_bm_bist (
    input  wire        A_CLK, A_MEN, A_WEN, A_REN,
    input  wire [8:0]  A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output wire [15:0] A_DOUT,
    input  wire [15:0] A_BM,
    input  wire        A_BIST_CLK, A_BIST_EN, A_BIST_MEN, A_BIST_WEN, A_BIST_REN,
    input  wire [8:0]  A_BIST_ADDR,
    input  wire [15:0] A_BIST_DIN,
    input  wire [15:0] A_BIST_BM
);
  wire [15:0] d;
  assign A_DOUT = d;
endmodule

module RM_IHPSG13_1P_1024x16_c2_bm_bist (
    input  wire        A_CLK, A_MEN, A_WEN, A_REN,
    input  wire [9:0]  A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output wire [15:0] A_DOUT,
    input  wire [15:0] A_BM,
    input  wire        A_BIST_CLK, A_BIST_EN, A_BIST_MEN, A_BIST_WEN, A_BIST_REN,
    input  wire [9:0]  A_BIST_ADDR,
    input  wire [15:0] A_BIST_DIN,
    input  wire [15:0] A_BIST_BM
);
  wire [15:0] d;
  assign A_DOUT = d;
endmodule
