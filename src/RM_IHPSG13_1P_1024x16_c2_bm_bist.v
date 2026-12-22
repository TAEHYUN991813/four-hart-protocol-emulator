// IHP 1024x16 SRAM 매크로의 포트만 있는 블랙박스(합성과 lint 용, 동작 모델은 macro/ 에 있음)
`default_nettype none

// No body on purpose: the flow places the hard macro (MACROS in config.json) and the
// simulation model is macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/*.v. A body here would
// be synthesized into flip-flops. Ports copied from the PDK model, commit 2bbec755.
/* verilator lint_off UNUSEDSIGNAL */
/* verilator lint_off UNDRIVEN */
(* blackbox *)
module RM_IHPSG13_1P_1024x16_c2_bm_bist (
    input  wire        A_CLK,
    input  wire        A_MEN,
    input  wire        A_WEN,
    input  wire        A_REN,
    input  wire [9:0]  A_ADDR,
    input  wire [15:0] A_DIN,
    input  wire        A_DLY,
    output wire [15:0] A_DOUT,
    input  wire [15:0] A_BM,
    input  wire        A_BIST_CLK,
    input  wire        A_BIST_EN,
    input  wire        A_BIST_MEN,
    input  wire        A_BIST_WEN,
    input  wire        A_BIST_REN,
    input  wire [9:0]  A_BIST_ADDR,
    input  wire [15:0] A_BIST_DIN,
    input  wire [15:0] A_BIST_BM
);
endmodule
/* verilator lint_on UNDRIVEN */
/* verilator lint_on UNUSEDSIGNAL */
