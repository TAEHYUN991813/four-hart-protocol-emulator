// 마른 시험용 STM32G474 의 흉내: USART1, TIM2, LPUART1, GPIO, 사이클 계수기를 144 MHz 한 주기씩 움직이고, 그 위에서 실제 프로그램 uart_echo_moment.c 를 PC 용으로 컴파일해 돌림
/*
 * Only what the program uses is modelled, after RM0440: USART (40.5.4 FIFO, 40.5.6 looks and noise flag, 40.5.8 BRR), TIM2 captures (30.5), GPIO (9.4).
 * An access to a register takes COST periods, the instructions between two accesses take none. A write that the hardware would ignore
 * (BRR, OVER8, ONEBIT, SWAP, FIFOEN while UE = 1) or an unknown register ends the simulation with a message.
 */
#ifndef G474_MODEL_H
#define G474_MODEL_H
#include <ucontext.h>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <deque>
#include <string>

struct G474 {
  static const int COST = 4;
  uint64_t cyc = 0, cpu_at = 0;
  uint32_t ga[16], gb[16], rcc[64];
  // USART1
  uint32_t cr1 = 0, cr2 = 0, cr3 = 0, brr = 0; bool ore = false;
  std::deque<std::pair<uint32_t, uint32_t>> rxf; std::deque<uint32_t> txf;       // received: character, flags
  double next_look = 0, tx_next = 0; int was = 0, cnt = 0, low = 0, tx_bit = -1, tx_line = 1; uint32_t ch = 0, flags = 0, sh = 0;
  // TIM2
  uint32_t t_cr1 = 0, t_sr = 0, t_ccmr2 = 0, t_ccer = 0, t_arr = 0xFFFFFFFFu, ccr3 = 0, ccr4 = 0; uint64_t t0 = 0; int ti = 0;
  // LPUART1: 20 times faster than 115,200 baud, so that an answer does not take long
  std::deque<uint8_t> lp_in, lp_fifo; std::string lp_out; uint64_t lp_free = 0;
  uint64_t n_rx = 0, n_tx = 0, n_pulse = 0;

  static void die(const char* why, uint32_t a) { fprintf(stderr, "G474_MODEL %s at 0x%08x\n", why, a); exit(9); }
  void power_on() {                                        // the pins as startup.c leaves them: everything on the four wires analog
    for (auto& x : ga) x = 0;
    for (auto& x : gb) x = 0;
    for (auto& x : rcc) x = 0;
    ga[0] = 0xEBFFFFAFu; ga[3] = 0x64000000u; ga[8] = 0xCC00u; gb[0] = 0xFFFFFEFFu;
  }
  uint32_t mode(int pin) const { return ga[0] >> (2 * pin) & 3; }
  uint32_t af(int pin) const { return ga[pin > 7 ? 9 : 8] >> (4 * (pin & 7)) & 15; }
  double div() const { return cr1 >> 15 & 1 ? ((brr & 0xFFF0u) | (brr & 7u) << 1) / 2.0 : brr; }      // bit time in periods
  int looks() const { return cr1 >> 15 & 1 ? 8 : 16; }

  void uart_reset() { cr1 = cr2 = cr3 = brr = 0; ore = false; rxf.clear(); txf.clear(); cnt = was = 0; tx_bit = -1; tx_line = 1; }
  void tim_reset() { t_cr1 = t_sr = t_ccmr2 = t_ccer = ccr3 = ccr4 = 0; t_arr = 0xFFFFFFFFu; }
  void look(int v) {
    int N = looks(), mid = N / 2 + 1; bool one = cr3 >> 11 & 1;
    if (!cnt) { if (was && !v) { cnt = 1; ch = flags = 0; } was = v; if (!cnt) return; } else { cnt++; was = v; }
    int b = (cnt - 1) / N, k = (cnt - 1) % N + 1;
    if (one) { if (k != mid) return; low = v ? 0 : 3; }
    else { if (k < mid - 1 || k > mid + 1) return; if (k == mid - 1) low = 0; low += !v; if (k != mid + 1) return; if (low == 1 || low == 2) flags |= 4; }
    int bit = low < 2;
    if (b == 0) { if (bit) cnt = 0; }
    else if (b <= 8) ch |= (uint32_t)bit << (b - 1);
    else { if (!bit) flags |= 2; if (rxf.size() >= 8) ore = true; else rxf.push_back({ch, flags}); n_rx++; cnt = 0; }
  }
  void step(int s0) {                                      // one period of 144 MHz; s0 is the level at PA9
    bool alt = mode(9) == 2;
    if ((cr1 & 5) == 5) while (next_look <= (double)cyc) { look(alt && af(9) == 7 ? s0 : 0); next_look += div() / looks(); }     // an input that is not connected reads 0
    if (tx_bit >= 0) { if ((double)cyc >= tx_next) { tx_bit++; tx_next += div(); tx_line = tx_bit <= 8 ? sh >> (tx_bit - 1) & 1 : 1; if (tx_bit == 10) tx_bit = -1; } }
    if (tx_bit < 0 && !txf.empty() && (cr1 & 9) == 9) { sh = txf.front(); txf.pop_front(); tx_bit = 0; tx_line = 0; tx_next = (double)cyc + div(); n_tx++; }
    int t = alt && af(9) == 10 ? s0 : 0;
    if (t != ti && t_cr1 & 1) {
      if (t && (t_ccer >> 8 & 3) == 1 && (t_ccmr2 & 3) == 1) { if (t_sr & 8) t_sr |= 1u << 11; ccr3 = (uint32_t)(cyc - t0); t_sr |= 8; n_pulse++; }
      if (!t && (t_ccer >> 12 & 3) == 3 && (t_ccmr2 >> 8 & 3) == 2) { if (t_sr & 16) t_sr |= 1u << 12; ccr4 = (uint32_t)(cyc - t0); t_sr |= 16; }
    }
    ti = t;
    if (!lp_in.empty() && cyc >= lp_free && lp_fifo.size() < 8) { lp_fifo.push_back(lp_in.front()); lp_in.pop_front(); lp_free = cyc + 625; }
    cyc++;
  }
  int s1() const { return mode(10) == 2 && af(10) == 7 && cr2 >> 15 & 1 ? tx_line : mode(10) == 1 ? (int)(ga[5] >> 10 & 1) : 1; }

  uint32_t read(uint32_t a) {
    uint32_t o = a & 0x3FF;
    if (a == 0xE0001004u) return (uint32_t)cyc;
    switch (a & ~0x3FFu) {
      case 0x48000000u: if (o < 0x30) return ga[o >> 2]; break;
      case 0x48000400u: if (o < 0x30) return gb[o >> 2]; break;
      case 0x40021000u: if (o < 0x100) return rcc[o >> 2]; break;
      case 0x40013800u:
        if (o == 0x00) return cr1;
        if (o == 0x04) return cr2;
        if (o == 0x08) return cr3;
        if (o == 0x0C) return brr;
        if (o == 0x1C) return (rxf.empty() ? 0 : rxf.front().second | 1u << 5) | (ore ? 8u : 0) | (txf.size() < 8 ? 1u << 7 : 0) | ((cr1 & 9) == 9 ? 1u << 21 : 0) | ((cr1 & 5) == 5 ? 1u << 22 : 0);
        if (o == 0x24) { if (rxf.empty()) return 0; uint32_t c = rxf.front().first; rxf.pop_front(); return c; }
        break;
      case 0x40000000u:
        if (o == 0x00) return t_cr1;
        if (o == 0x10) return t_sr;
        if (o == 0x3C) { t_sr &= ~8u; return ccr3; }
        if (o == 0x40) { t_sr &= ~16u; return ccr4; }
        break;
      case 0x40008000u:
        if (o == 0x1C) return (lp_fifo.empty() ? 0 : 1u << 5) | 1u << 7;
        if (o == 0x24) { if (lp_fifo.empty()) return 0; uint32_t c = lp_fifo.front(); lp_fifo.pop_front(); return c; }
        break;
    }
    die("read of a register that is not modelled", a); return 0;
  }
  void write(uint32_t a, uint32_t v) {
    uint32_t o = a & 0x3FF;
    switch (a & ~0x3FFu) {
      case 0x48000000u:
        if (o == 0x18) { ga[5] = (ga[5] & ~(v >> 16)) | (v & 0xFFFF); return; }
        if (o < 0x30) { ga[o >> 2] = v; return; }
        break;
      case 0x40021000u:
        if (o < 0x100) { rcc[o >> 2] = v; if (o == 0x40 && v >> 14 & 1) uart_reset(); if (o == 0x38 && v & 1) tim_reset(); return; }
        break;
      case 0x40013800u:
        if (!(rcc[0x60 >> 2] >> 14 & 1)) die("USART1 has no clock", a);
        if (o == 0x00) {
          if ((cr1 & 1) && ((cr1 ^ v) & (1u << 15 | 1u << 29 | 1u << 12 | 1u << 28))) die("OVER8 or FIFOEN changed while UE = 1", a);
          if (!(cr1 & 5) || (cr1 & 5) != 5) if ((v & 5) == 5) next_look = (double)cyc + div() / looks() * 0.37;
          cr1 = v; if ((cr1 & 1) && brr < 16) die("BRR below 16", a); return; }
        if (o == 0x04 || o == 0x08 || o == 0x0C) { if (cr1 & 1) die("CR2, CR3 or BRR written while UE = 1", a); (o == 4 ? cr2 : o == 8 ? cr3 : brr) = v; return; }
        if (o == 0x20) { if (v & 8) ore = false; if (!rxf.empty()) rxf.front().second &= ~(v & 7); return; }
        if (o == 0x28) { if (txf.size() >= 8) die("TDR written while the FIFO is full", a); txf.push_back(v & 255); return; }
        break;
      case 0x40000000u:
        if (!(rcc[0x58 >> 2] & 1)) die("TIM2 has no clock", a);
        if (o == 0x00) { if ((v & 1) && !(t_cr1 & 1)) t0 = cyc; t_cr1 = v; return; }
        if (o == 0x10) { t_sr &= v; return; }
        if (o == 0x1C) { t_ccmr2 = v; return; }
        if (o == 0x20) { t_ccer = v; return; }
        if (o == 0x2C) { t_arr = v; return; }
        break;
      case 0x40008000u:
        if (o == 0x20) return;
        if (o == 0x28) { lp_out += (char)v; return; }
        break;
    }
    die("write to a register that is not modelled", a);
  }
};
static G474 g4;

// ---- the program as a second thread of control: it runs until its next access lies in the future
static ucontext_t cx_main, cx_fw; static char fw_stack[1 << 18]; static bool fw_on = false;
static void spend() { g4.cpu_at = (g4.cpu_at > g4.cyc ? g4.cpu_at : g4.cyc) + G474::COST; while (g4.cpu_at > g4.cyc) swapcontext(&cx_fw, &cx_main); }
struct Reg {                                               // stands where the program has *(volatile uint32_t *)address
  uint32_t a;
  explicit Reg(uint32_t x) : a(x) {}
  operator uint32_t() const { spend(); return g4.read(a); }
  const Reg& operator=(uint32_t v) const { spend(); g4.write(a, v); return *this; }
  const Reg& operator|=(uint32_t v) const { uint32_t x = *this; return *this = x | v; }
  const Reg& operator&=(uint32_t v) const { uint32_t x = *this; return *this = x & v; }
};
namespace fw {
#include "uart_echo_native.inc"
}
static void fw_entry() { fw::fw_main(); }
static void fw_start() {
  if (fw_on) G474::die("the program can be started once in a simulation", 0);
  getcontext(&cx_fw); cx_fw.uc_stack.ss_sp = fw_stack; cx_fw.uc_stack.ss_size = sizeof fw_stack; cx_fw.uc_link = &cx_main; makecontext(&cx_fw, fw_entry, 0); g4.cpu_at = g4.cyc; fw_on = true;
}
static void g4_step(int s0) { g4.step(s0); if (fw_on && g4.cpu_at <= g4.cyc) swapcontext(&cx_main, &cx_fw); }
#endif
