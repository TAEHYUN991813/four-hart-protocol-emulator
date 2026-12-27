// 클록 A 와 클록 B 에서 받아 둔 값과, 그 값으로 도는 설명서 모델(isa_step)
//
// v_a = 1: the clock before this one was a clock A of the hart; v_b = 1: the one before that was, and the last one
// was its clock B. So with v_b the state of the core is the state after the tick. A clock with a soft reset in it is
// no tick of the model (run_state.py covers that clock).
  reg v_a = 1'b0, v_b = 1'b0;
  always @(posedge clk) begin
    v_a <= rst_n && own && !soft_rst;
    v_b <= rst_n && v_a && !soft_rst;
  end

  // ---- clock A ------------------------------------------------------------------------------------------------------
  reg  [15:0] a_instr;
  reg         a_injx;
  reg  [63:0] a_r;
  reg         a_z, a_c, a_halted, a_late, a_freeze;
  reg  [9:0]  a_pc, a_ret;
  reg  [15:0] a_count, a_period, a_crc, a_poly;
  reg  [2:0]  a_prescale;
  reg  [6:0]  a_unit;
  reg  [7:0]  a_s_out, a_s_oe;
  reg  [3:0]  a_ev;
  reg  [15:0] a_tg_n;
  reg  [11:0] a_tg_k, a_tg_m, a_tg_acc;
  reg  [16:0] a_tg_left;
  reg         a_tg_pend, a_tg_late;
  reg         a_run, a_in_empty, a_out_full, a_peer_empty, a_peer_full, a_refused, a_fb_locked, a_pel_busy;
  reg  [7:0]  a_pins, a_in_data, a_peer_data;
  reg  [4:0]  a_gpi;
  reg  [22:0] a_per;
  reg         a_fire, a_fire_val, a_fire_oe;
  reg  [2:0]  a_fire_pin;
  reg  [63:0] a_dly;
  reg  [7:0]  a_cal, a_pb_rdata;
  reg         a_pb_owner, a_pb_ready, a_tx_busy, a_rx_busy, a_rx_good;
  reg  [10:0] a_rx_len;
  always @(posedge clk) if (own) begin
    a_instr <= p_ins;  a_injx <= p_injx;
    a_r <= h_r;  a_z <= h_z;  a_c <= h_c;  a_pc <= h_pc;  a_ret <= h_ret;  a_halted <= h_halted;  a_late <= h_late;
    a_count <= h_count;  a_period <= h_period;  a_freeze <= h_freeze;  a_prescale <= h_prescale;  a_unit <= h_unit;
    a_crc <= h_crc;  a_poly <= h_poly;  a_s_out <= h_out;  a_s_oe <= h_oe;  a_ev <= p_evf;
    a_tg_n <= h_tg_n;  a_tg_k <= h_tg_k;  a_tg_m <= h_tg_m;  a_tg_left <= h_tg_left;  a_tg_acc <= h_tg_acc;
    a_tg_pend <= h_tg_pend;  a_tg_late <= h_tg_late;
    a_run <= run[H];  a_pins <= pins_in;  a_gpi <= gpi;
    a_in_empty <= in_empty;  a_in_data <= in_data;  a_out_full <= out_full;
    a_peer_empty <= pin_empty;  a_peer_data <= pin_data;  a_peer_full <= pout_full;
    a_refused <= mem_refused;  a_fb_locked <= fb_locked;
    a_pel_busy <= pel_busy;  a_per <= pel_period;
    a_fire <= pel_fire && (pel_fire_hart == H);  a_fire_pin <= pel_fire_pin;  a_fire_val <= pel_fire_val;
    a_fire_oe <= pel_fire_oe;
    a_dly <= dly_regs;  a_cal <= dly_cal;
    a_pb_owner <= su_own[H];  a_pb_ready <= !su_stall;  a_pb_rdata <= su_rdata;
    a_tx_busy <= tx_busy;  a_rx_busy <= rx_own;  a_rx_good <= rx_done && rx_crc_ok;  a_rx_len <= rx_len;
  end

  // ---- clock B ------------------------------------------------------------------------------------------------------
  reg         b_run, b_fire, b_fire_val, b_fire_oe;
  reg  [7:0]  b_mem_rdata;
  reg  [2:0]  b_fire_pin;
  always @(posedge clk) if (!own) begin
    b_run <= run[H];  b_mem_rdata <= dm_rdata;
    b_fire <= pel_fire && (pel_fire_hart == H);  b_fire_pin <= pel_fire_pin;  b_fire_val <= pel_fire_val;
    b_fire_oe <= pel_fire_oe;
  end

  // ---- the model ----------------------------------------------------------------------------------------------------
  wire        defined, exec, ends;
  wire [6:0]  form;
  wire [63:0] n_r;
  wire        n_z, n_c, n_halted, n_late, n_freeze, n_tg_pend, n_tg_late, late_status;
  wire [9:0]  n_pc, n_ret;
  wire [15:0] n_count, n_period, n_crc, n_poly, n_tg_n;
  wire [2:0]  n_prescale;
  wire [6:0]  n_unit;
  wire [7:0]  n_out, n_oe, a_out, a_oe;
  wire [3:0]  n_ev;
  wire [11:0] n_tg_k, n_tg_m, n_tg_acc;
  wire [16:0] n_tg_left;
  wire        q_in_pop, q_out_push, q_peer_pop, q_peer_push, q_mem, q_mem_we, q_mem_drop, q_steal, q_arm, q_arm_val;
  wire        q_pelsel, q_pelsel_pol, q_pelsel_oe, q_cap_on, q_cap_off, q_gpo, q_dly, q_rx_arm, q_tx_frame;
  wire        q_pb_rd, q_pb_wr, q_pb_nb;
  wire [7:0]  q_fifo_data, q_mem_wdata, q_arm_off, q_dly_data, q_tx_len, q_pb_wdata;
  wire [9:0]  q_mem_addr;
  wire [2:0]  q_arm_pin, q_pelsel_pin, q_dly_sel;
  wire [5:0]  q_gpo_data;
  wire [4:0]  q_pb_sel;

`ifdef ALL_WORDS
  // every one of the 65,536 words: compared with the model of the word without its unused bits (isa_open.vh)
`include "isa_open.vh"
  wire [15:0] m_instr = clean(a_instr);
  wire        no_rd   = flags_only(a_instr);
`else
  wire [15:0] m_instr = a_instr;
  wire        no_rd   = 1'b0;
`endif
  wire [63:0] x_r     = no_rd ? a_r : n_r;

  isa_step model (
      .instr(m_instr),
      .s_r(a_r), .s_z(a_z), .s_c(a_c), .s_pc(a_pc), .s_ret(a_ret), .s_halted(a_halted && !a_injx), .s_late(a_late),
      .s_count(a_count), .s_period(a_period), .s_freeze(a_freeze), .s_prescale(a_prescale), .s_unit(a_unit),
      .s_crc(a_crc), .s_poly(a_poly), .s_out(a_s_out), .s_oe(a_s_oe), .s_ev(a_ev),
      .s_tg_n(a_tg_n), .s_tg_k(a_tg_k), .s_tg_m(a_tg_m), .s_tg_left(a_tg_left), .s_tg_acc(a_tg_acc),
      .s_tg_pend(a_tg_pend), .s_tg_late(a_tg_late),
      .w_run(a_run || a_injx), .w_run_b(b_run), .w_pins(a_pins), .w_gpi(a_gpi),
      .w_in_empty(a_in_empty), .w_in_data(a_in_data), .w_out_full(a_out_full),
      .w_peer_empty(a_peer_empty), .w_peer_data(a_peer_data), .w_peer_full(a_peer_full),
      .w_mem_refused(a_refused), .w_mem_rdata(b_mem_rdata), .w_fb_locked(a_fb_locked),
      .w_pel_busy(a_pel_busy), .w_per(a_per),
      .w_fire_a(a_fire), .w_fire_a_pin(a_fire_pin), .w_fire_a_val(a_fire_val), .w_fire_a_oe(a_fire_oe),
      .w_fire_b(b_fire), .w_fire_b_pin(b_fire_pin), .w_fire_b_val(b_fire_val), .w_fire_b_oe(b_fire_oe),
      .w_dly(a_dly), .w_cal(a_cal), .w_pb_owner(a_pb_owner), .w_pb_ready(a_pb_ready), .w_pb_rdata(a_pb_rdata),
      .w_tx_busy(a_tx_busy), .w_rx_busy(a_rx_busy), .w_rx_good(a_rx_good), .w_rx_len(a_rx_len),
      .defined(defined), .form(form), .exec(exec), .ends(ends),
      .n_r(n_r), .n_z(n_z), .n_c(n_c), .n_pc(n_pc), .n_ret(n_ret), .n_halted(n_halted), .n_late(n_late),
      .n_count(n_count), .n_period(n_period), .n_freeze(n_freeze), .n_prescale(n_prescale), .n_unit(n_unit),
      .n_crc(n_crc), .n_poly(n_poly), .n_out(n_out), .n_oe(n_oe), .a_out(a_out), .a_oe(a_oe), .n_ev(n_ev),
      .n_tg_n(n_tg_n), .n_tg_k(n_tg_k), .n_tg_m(n_tg_m), .n_tg_left(n_tg_left), .n_tg_acc(n_tg_acc),
      .n_tg_pend(n_tg_pend), .n_tg_late(n_tg_late), .late_status(late_status),
      .q_in_pop(q_in_pop), .q_out_push(q_out_push), .q_peer_pop(q_peer_pop), .q_peer_push(q_peer_push),
      .q_fifo_data(q_fifo_data), .q_mem(q_mem), .q_mem_we(q_mem_we), .q_mem_addr(q_mem_addr),
      .q_mem_wdata(q_mem_wdata), .q_mem_drop(q_mem_drop), .q_steal(q_steal),
      .q_arm(q_arm), .q_arm_pin(q_arm_pin), .q_arm_val(q_arm_val), .q_arm_off(q_arm_off),
      .q_pelsel(q_pelsel), .q_pelsel_pin(q_pelsel_pin), .q_pelsel_pol(q_pelsel_pol), .q_pelsel_oe(q_pelsel_oe),
      .q_cap_on(q_cap_on), .q_cap_off(q_cap_off), .q_gpo(q_gpo), .q_gpo_data(q_gpo_data),
      .q_dly(q_dly), .q_dly_sel(q_dly_sel), .q_dly_data(q_dly_data),
      .q_rx_arm(q_rx_arm), .q_tx_frame(q_tx_frame), .q_tx_len(q_tx_len),
      .q_pb_rd(q_pb_rd), .q_pb_wr(q_pb_wr), .q_pb_nb(q_pb_nb), .q_pb_sel(q_pb_sel), .q_pb_wdata(q_pb_wdata)
  );
`include "isa_injected.vh"
