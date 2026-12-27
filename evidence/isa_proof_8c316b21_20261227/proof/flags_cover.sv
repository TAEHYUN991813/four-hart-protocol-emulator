// 명령 형태마다 Z 와 C 가 바뀔 수 있는지 모델의 모든 상태에서 묻는 틀: 설명서의 플래그 표를 손이 아니라 풀이기로 만든다
//
// The model answers in the same clock, every input is free. So a cover that is reached shows a state in which the form
// changes the flag, and a cover that is not reached is a proof that it never does.
`default_nettype none
module flags_cover (
    input wire clk, input wire [15:0] instr, input wire [63:0] r, input wire z, input wire c, input wire [9:0] pc, input wire [9:0] ret,
    input wire halted, input wire late, input wire [15:0] count, input wire [15:0] period, input wire freeze,
    input wire [2:0] prescale, input wire [6:0] unit, input wire [15:0] crc, input wire [15:0] poly, input wire [7:0] out,
    input wire [7:0] oe, input wire [3:0] ev, input wire [15:0] tg_n, input wire [11:0] tg_k, input wire [11:0] tg_m,
    input wire [16:0] tg_left, input wire [11:0] tg_acc, input wire tg_pend, input wire tg_late, input wire run, input wire run_b,
    input wire [7:0] pins, input wire [4:0] gpi, input wire in_empty, input wire [7:0] in_data, input wire out_full,
    input wire peer_empty, input wire [7:0] peer_data, input wire peer_full, input wire refused, input wire [7:0] mem_rdata,
    input wire fb_locked, input wire pel_busy, input wire [22:0] per, input wire [63:0] dly, input wire [7:0] cal,
    input wire pb_owner, input wire pb_ready, input wire [7:0] pb_rdata, input wire tx_busy, input wire rx_busy,
    input wire rx_good, input wire [10:0] rx_len
);
  wire       defined, n_z, n_c;
  wire [6:0] form;
  isa_step model (
      .instr(instr), .s_r(r), .s_z(z), .s_c(c), .s_pc(pc), .s_ret(ret), .s_halted(halted), .s_late(late), .s_count(count),
      .s_period(period), .s_freeze(freeze), .s_prescale(prescale), .s_unit(unit), .s_crc(crc), .s_poly(poly), .s_out(out),
      .s_oe(oe), .s_ev(ev), .s_tg_n(tg_n), .s_tg_k(tg_k), .s_tg_m(tg_m), .s_tg_left(tg_left), .s_tg_acc(tg_acc),
      .s_tg_pend(tg_pend), .s_tg_late(tg_late), .w_run(run), .w_run_b(run_b), .w_pins(pins), .w_gpi(gpi), .w_in_empty(in_empty),
      .w_in_data(in_data), .w_out_full(out_full), .w_peer_empty(peer_empty), .w_peer_data(peer_data), .w_peer_full(peer_full),
      .w_mem_refused(refused), .w_mem_rdata(mem_rdata), .w_fb_locked(fb_locked), .w_pel_busy(pel_busy), .w_per(per),
      .w_fire_a(1'b0), .w_fire_b(1'b0), .w_dly(dly), .w_cal(cal), .w_pb_owner(pb_owner), .w_pb_ready(pb_ready),
      .w_pb_rdata(pb_rdata), .w_tx_busy(tx_busy), .w_rx_busy(rx_busy), .w_rx_good(rx_good), .w_rx_len(rx_len),
      .defined(defined), .form(form), .n_z(n_z), .n_c(n_c)
  );
  genvar f;
  generate for (f = 1; f <= 102; f = f + 1) begin : form_
    flag_hit u (.any(defined && form == f), .z(defined && form == f && n_z != z), .c(defined && form == f && n_c != c));
  end endgenerate
endmodule

module flag_hit (input wire any, input wire z, input wire c);
  always @* begin C_any: cover (any); C_z: cover (z); C_c: cover (c); end
endmodule
`default_nettype wire
