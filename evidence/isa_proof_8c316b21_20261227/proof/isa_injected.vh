// 디버그 장치가 끼워 넣은 명령(docs/debug.md)이 돌 때 모델의 답에서 달라지는 것: PC, halted, 멈춘 hart 의 틱 발생기
//
// docs/debug.md, What it does: the word "runs whatever the run bit, a breakpoint or halt say. The PC stays where it is, unless the
// word is jmp or ljmp". And: "Its timer counts in that tick like in any other." So the model gets such a word with the
// run bit set and halted clear, and its answers are used but for:
//   the PC           stays, unless the word is jmp or ljmp
//   halted           a halted hart stays halted
//   tick generator   counts only while the hart runs (architecture.md, Tick generators), so in a stopped hart not in clock A. An
//                    injected tfn, tfk, tfm or twait.f works on it as in a running hart (the manual has no sentence).
  wire        inj_jump  = (a_instr[15:9] == 7'b0101_000) || (a_instr[15:10] == 6'b1111_10);
  wire        inj_tg    = (a_instr[15:11] == 5'b1111_0) && (a_instr[5:3] == 3'b101);
  wire        inj_still = a_injx && !(a_run && !a_halted);          // the hart itself does not run in clock A
  wire [9:0]  x_pc      = (a_injx && !inj_jump) ? a_pc : n_pc;
  wire        x_halted  = n_halted || (a_injx && a_halted);

  // The generator of a hart that does not run in clock A: what an injected word for it writes, then clock B. No clock of
  // the generator passes in clock A, so the model gets the written values as its state and a word that does nothing.
  wire [15:0] i_data = {a_r[8*a_instr[10:8] +: 8], a_r[8*a_instr[2:0] +: 8]};
  wire        i_tfn  = inj_tg && (a_instr[7:6] == 2'b00);
  wire        i_tfk  = inj_tg && (a_instr[7:6] == 2'b01);
  wire        i_tfm  = inj_tg && (a_instr[7:6] == 2'b10);
  wire        i_take = (a_instr == 16'hF0E8) || (a_instr == 16'hF0E9);
  wire [11:0] i_acc  = (a_tg_k != 12'd0 && a_tg_k < a_tg_m) ? a_tg_k : 12'd0;    // tickgen.md, Instructions
  wire [15:0] i_tg_n;
  wire [11:0] i_tg_k, i_tg_m, i_tg_acc;
  wire [16:0] i_tg_left;
  wire        i_tg_pend, i_tg_late;
  isa_step still (
      .instr(16'h0000), .w_run(1'b0), .s_halted(1'b0), .w_run_b(b_run && !x_halted),
      .s_tg_n(i_tfn ? i_data : a_tg_n), .s_tg_k(i_tfk ? i_data[11:0] : a_tg_k), .s_tg_m(i_tfm ? i_data[11:0] : a_tg_m),
      .s_tg_left(i_tfn ? {1'b0, i_data} : a_tg_left), .s_tg_acc(i_tfn ? i_acc : a_tg_acc),
      .s_tg_pend(a_tg_pend && !i_tfn && !i_take), .s_tg_late(a_tg_late),
      .n_tg_n(i_tg_n), .n_tg_k(i_tg_k), .n_tg_m(i_tg_m), .n_tg_left(i_tg_left), .n_tg_acc(i_tg_acc),
      .n_tg_pend(i_tg_pend), .n_tg_late(i_tg_late)
  );
  wire [16:0] x_tg_left  = inj_still ? i_tg_left : n_tg_left;
  wire [11:0] x_tg_acc   = inj_still ? i_tg_acc  : n_tg_acc;
  wire        x_tg_pend  = inj_still ? i_tg_pend : n_tg_pend;
  wire        x_tg_late  = inj_still ? i_tg_late : n_tg_late;
  wire        x_late_status = inj_still ? (n_late || i_tg_late) : late_status;       // architecture.md, Tick generators
