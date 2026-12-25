// formal 용 512x16 SRAM 매크로 대역: 임의로 고른 word 하나만 기억하고 나머지 word 의 읽기는 아무 값이나 내는 모델
`default_nettype none

// Stands in for the IHP macro in formal/run_formal_shm.sh. The solver picks one word, tw
// (a constant input of the props), whose contents this model keeps exactly as the macro would (bit mask,
// read with A_REN, the output held until the next read). A read of any other word returns
// a free value, so a claim proved about word tw holds for every word. The contents start
// free too (mem0 in the first clock): the macro has no reset.
module RM_IHPSG13_1P_512x16_c2_bm_bist (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [8:0]  A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output wire [15:0] A_DOUT,
    input  wire [15:0] A_BM,
    input  wire        A_BIST_CLK,
    input  wire        A_BIST_EN,
    input  wire        A_BIST_MEN,
    input  wire        A_BIST_WEN,
    input  wire        A_BIST_REN,
    input  wire [8:0]  A_BIST_ADDR,
    input  wire [15:0] A_BIST_DIN,
    input  wire [15:0] A_BIST_BM
);

  // tw is driven from the props' input of the same name by run_formal_shm.sh
  // (connect -set after flattening), which holds it constant.
  wire [8:0] tw;
  (* anyseq *) reg [15:0] other, mem0;
  reg        started = 1'b0;
  reg [15:0] mem;
  reg [15:0] dout;

  always @(posedge A_CLK) begin
    started <= 1'b1;
    if (!started) mem <= mem0;
    else if (A_MEN && A_WEN && A_ADDR == tw) mem <= (mem & ~A_BM) | (A_DIN & A_BM);
    if (A_MEN && A_WEN && A_REN) dout <= (A_ADDR == tw) ? ((mem & ~A_BM) | (A_DIN & A_BM)) : other;
    else if (A_MEN && A_REN) dout <= (A_ADDR == tw) ? mem : other;
  end
  assign A_DOUT = dout;

  wire _unused = &{A_DLY, A_BIST_CLK, A_BIST_EN, A_BIST_MEN, A_BIST_WEN, A_BIST_REN,
                   A_BIST_ADDR, A_BIST_DIN, A_BIST_BM, 1'b0};

endmodule
