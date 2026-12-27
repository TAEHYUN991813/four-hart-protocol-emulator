// 두 hart 의 핀 레지스터와 다른 코어의 구동이 핀 하나로 합쳐지는 규칙, 그리고 끼워 넣은 명령을 받는 규칙의 비교
//
// architecture.md, Pins: a pin is enabled when any hart enables it and is low when any hart drives it low, high when one
// drives it high and none low. The core gives these to its pad registers (pe_pad, which has proofs of its own) and to
// the other core in the clock before its registers change: so what it gave is compared with the registers one clock later.
  reg  [7:0] g_low, g_high, g_oe, g_want_out, g_want_oe, g_peer_low, g_peer_high, g_peer_oe;
  reg        g_inj, g_slot;
  reg  [15:0] g_inj_word, g_fetch;
  reg        g_v = 1'b0;                                              // the clock before this one was no reset clock
  always @(posedge clk) begin
    g_low <= own_low;  g_high <= own_high;  g_oe <= own_oe;  g_want_out <= p_want_out;  g_want_oe <= p_want_oe;
    g_peer_low <= peer_low;  g_peer_high <= peer_high;  g_peer_oe <= peer_oe;
    g_inj <= inj_req && (p_slot != inj_hart);  g_inj_word <= inj_word;  g_fetch <= fetch_ins;  g_slot <= p_slot;
    g_v <= rst_n && !soft_rst;
  end
`ifndef FROM_RESET
  wire [7:0] any_low  = (p_oeA & ~p_outA) | (p_oeB & ~p_outB);
  wire [7:0] any_high = (p_oeA & p_outA) | (p_oeB & p_outB);
  wire [7:0] any_oe   = p_oeA | p_oeB;
  always @* begin
    if (g_v) begin
      W_low:      assert (g_low == any_low);
      W_high:     assert (g_high == any_high);
      W_oe:       assert (g_oe == any_oe);
      W_want_out: assert (g_want_out == ((any_high | g_peer_high) & ~(any_low | g_peer_low)));
      W_want_oe:  assert (g_want_oe == (any_oe | g_peer_oe));
      W_slot:     assert (p_slot == !g_slot);                         // the harts take turns
      W_inj:      assert (p_injx == g_inj);                           // docs/debug.md: the next clock of that hart
      W_ins:      assert (p_ins == (g_inj ? g_inj_word : g_fetch));
    end
    W_pads:       assert (p_pad_pb_oe == pb_oe && p_pad_flip == pb_flip && p_pad_low == (own_low | other_low));
    W_ack:        assert (inj_ack == (inj_req && (p_slot != inj_hart)));
    W_slot_o:     assert (slot_o == p_slot);
  end
`endif
