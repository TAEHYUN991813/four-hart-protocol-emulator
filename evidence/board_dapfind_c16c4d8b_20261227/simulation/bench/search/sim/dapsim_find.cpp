// ../../sim/dapsim.cpp 의 사본에 찾기 시험이 쓰는 타이머(TIM1 의 펄스, TIM2 의 캡처)와 DMA 한 번의 전송을 더한 함께 시뮬레이션 프로그램
/*
 * usage: dapsim out=<folder> [seed=<hex>] [ppm=<n>] [rise=<ns>[,<ns of S1>]] [seen=<the same, for the FPGA>] [push=<the same, when the chip drives the 1>] [waves=1] [idle=<us>]
 *   <out>/tty   a link to a virtual terminal: the serial line of the G474. pc/dap_bridge.py opens it as it opens the real one.
 *   <out>/host  a UNIX socket: the register block of the FPGA (sim/pe_demo.py speaks to it, so board/dap_board.py runs unchanged)
 *   <out>/sim.log, with waves=1 also <out>/wires.txt and <out>/pc.txt (the program counter of hart 0)
 *
 * The G474's program is the machine code of its image for the board, translated instruction by instruction by arm2cpp.py, with the clocks
 * that each one takes. When it reads or writes its port, the chip and the wires are run up to that time first. While the program waits for a
 * byte on the serial line, time stands still, except for `idle` us at the start of every wait and for what the host's side does: neither
 * program of the chip counts time on its own. A byte on the serial line takes no time.
 *
 * The world around the chip (wires, clock of the FPGA, SPI engine of its register block) is that of ../../board_inv_wires_director_20261227/sim.
 */
#include "Vchip.h"
#include "Vchip___024root.h"
#include "verilated.h"
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <fcntl.h>
#include <map>
#include <poll.h>
#include <string>
#include <sys/socket.h>
#include <sys/un.h>
#include <termios.h>
#include <unistd.h>
#include <vector>
#include "arm.h"
extern "C" void partner_main(void);
typedef uint32_t tick;

typedef uint64_t fs_t;
static const fs_t NEVER = ~0ull, US_FS = 1000000000ull;
static const fs_t TICK_FS = 6944444ull;              // 1/144 us

// ---- options
static std::map<std::string, std::string> opt;
static double num(const char* k, double d) { return opt.count(k) ? atof(opt[k].c_str()) : d; }
static FILE *log_sim, *log_wires, *log_pc;
static void say(const char* f, ...) {
  va_list a; va_start(a, f); vfprintf(log_sim, f, a); va_end(a); fputc('\n', log_sim); fflush(log_sim);
}
static uint64_t rng = 1;
static uint32_t rnd() { rng += 0x9E3779B97F4A7C15ull; uint64_t z = rng; z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ull; z = (z ^ z >> 27) * 0x94D049BB133111EBull; return (uint32_t)((z ^ z >> 31) >> 16); }
static uint32_t rnd(uint32_t lo, uint32_t hi) { return lo + rnd() % (hi - lo + 1); }
[[noreturn]] static void finish(int why);
[[noreturn]] static void broken(const char* f, ...) {
  char b[400]; va_list a; va_start(a, f); vsnprintf(b, sizeof b, f, a); va_end(a);
  say("SIM_ERROR %s", b); finish(3);
}

// ---- the wires. -1 = nobody, 0, 1
struct Wire { int partner = -1, chip = -1, pulse = -1, level = 1; bool pull = true; fs_t rise_at = NEVER, seen_at = NEVER, clash = NEVER; };      // rise_at: for the partner, seen_at: for the FPGA
static Wire W[4];
static fs_t RISE[2], SEEN[2], PUSH[2], t_zero = 0; // SEEN: the same rise as the input of the FPGA sees it (lower threshold); t_zero: the moment of "go"
                                          // PUSH: the rise for the partner when the chip drives the 1. The pins of this FPGA lift a line to about 1.4 V only
                                          // (evidence/board_pin_drive_c16c4d8b_20261226), and the resistor does the rest. 120.5 ns for S1 is
                                          // fitted to the development run on the board (27 December, 12:47): at 1.7 MHz the board read 95 of
                                          // 4,523 rising bits right, this simulation 91 to 95; every other bit was right in both
static uint32_t clashes = 0; static double clash_ns = 0;
uint64_t pt = 0; static uint32_t tick0 = 0; static fs_t partner_phase = 0;
static fs_t partner_fs(int later = 0) { return (pt + (uint64_t)(int64_t)later) * TICK_FS + partner_phase; }

static void note_wires(fs_t t) {
  if (!log_wires) return;
  char l[5] = "", p[5] = "", c[5] = ""; const char* s = "-01";
  for (int k = 0; k < 4; k++) { l[k] = (char)('0' + W[k].level); p[k] = s[W[k].partner + 1]; c[k] = s[W[k].chip + 1]; }
  fprintf(log_wires, "%12.3f %10u %s %s %s\n", ((double)t - (double)t_zero) / 1e9, (uint32_t)((t - partner_phase) / TICK_FS) + tick0, l, p, c);
}
static void settle(int k, fs_t t) {                  // a released wire has had its time to rise
  if (W[k].rise_at <= t) { fs_t at = W[k].rise_at; W[k].rise_at = NEVER; W[k].level = 1; note_wires(at); }
}
static void fallen(int k, fs_t t);
static void drive(int k, int side, int v, fs_t t) {  // side 0 = partner, 1 = chip, 2 = TIM1 of the partner (open drain)
  Wire& w = W[k]; settle(k, t);
  int& me = side == 2 ? w.pulse : side ? w.chip : w.partner; int was = w.level;
  if (me == v) return;
  me = v;
  bool low = w.partner == 0 || w.chip == 0 || w.pulse == 0, high = w.partner == 1 || w.chip == 1;
  if (w.clash != NEVER && !(low && high)) {
    double d = (double)(t - w.clash) / 1e6; clashes++; clash_ns += d;
    if (clashes <= 20) say("CLASH %.0f W%d both sides drove different levels for %.0f ns", ((double)w.clash - (double)t_zero) / 1e6, k, d);
    w.clash = NEVER;
  }
  if (low && high && w.clash == NEVER) w.clash = t;
  if (low) { w.level = 0; w.rise_at = w.seen_at = NEVER; }
  else if (w.partner == 1) { w.level = 1; w.rise_at = w.seen_at = NEVER; }
  else if (!w.level && w.pull) {                     // only W0 and W1 have a resistor; a rise that has begun goes on
    w.rise_at = std::min(w.rise_at, t + (w.chip == 1 ? PUSH : RISE)[k]); w.seen_at = std::min(w.seen_at, t + std::min(w.chip == 1 ? PUSH[k] : NEVER, SEEN[k]));
  }
  note_wires(t);
  if (was && !w.level) fallen(k, t);
}
static int level_at(int k, fs_t t) { settle(k, t); return W[k].level; }
static int fpga_sees(int k, fs_t t) { return level_at(k, t) || W[k].seen_at <= t; }

// ---- the chip and the clock of the FPGA: 50 MHz, one flip-flop in the pad of W1, the four free pins pulled up
static VerilatedContext* ctx; static Vchip* top;
static fs_t half = 10000000ull, next_edge = 0; static uint64_t clocks = 0;
static uint8_t ui = 2; static int w1_iff = 1;        // ui: bit 0 SCK, bit 1 CS_N, bit 2 MOSI, bits 3 to 6 what the board sets; bit 7 is S0 on this board

struct Spi {                                         // the engine of the FPGA's register block: half a period of 4 clocks (clk/8), gaps between the bytes as from C
  const uint8_t* tx = nullptr; uint8_t* rx = nullptr; int n = 0, k = 0, bit = 0, div = 0, wait = 0; bool busy = false, high = false; uint8_t sh = 0; int gap = 30;
  void start(const uint8_t* t, uint8_t* r, int count) { tx = t; rx = r; n = count; k = 0; busy = true; ui &= (uint8_t)~2; wait = 20; bit = 7; high = false; div = 0; sh = 0; mosi(); }
  void mosi() { ui = (uint8_t)((ui & ~4) | ((tx[k] >> bit & 1) << 2)); }
  void clock(int miso) {
    if (!busy) return;
    if (wait) { if (--wait == 0 && k == n) busy = false; return; }
    if (++div < 4) return;
    div = 0;
    if (!high) { ui |= 1; sh = (uint8_t)(sh << 1 | miso); high = true; return; }
    ui &= (uint8_t)~1; high = false;
    if (bit) { bit--; mosi(); return; }
    rx[k++] = sh; bit = 7; sh = 0;
    if (k == n) { ui |= 2; ui &= (uint8_t)~4; wait = 20; } else { mosi(); wait = gap ? (int)rnd(gap, 2 * gap) : 1; }
  }
};
static Spi spi;

static void pins(fs_t t) {
  uint8_t oe = top->uio_oe, o = top->uio_out;
  int l0 = fpga_sees(0, t);
  top->uio_in = (uint8_t)(((~oe | o) & 0xF0) | level_at(3, t) << 3 | level_at(2, t) << 2 | w1_iff << 1 | l0);
  top->ui_in = (uint8_t)(l0 << 7 | ui);
}
static void outputs(fs_t t) {
  uint8_t oe = top->uio_oe, o = top->uio_out;
  for (int k = 0; k < 2; k++) drive(k, 1, oe >> k & 1 ? o >> k & 1 : -1, t);     // on the board only P0 and P1 can leave the FPGA
}
static void clock_edge() {
  fs_t t = next_edge; next_edge += half;
  if (!top->clk) {                                   // rising
    int miso = top->uo_out & 1, iff = fpga_sees(1, t);
    pins(t); top->clk = 1; top->eval(); outputs(t);
    w1_iff = iff; clocks++;
    if (log_pc) { static int was = -1; int pc = top->rootp->tt_um_taehyun9999_protocol_emulator__DOT__u_core__DOT__pcA; if (pc != was) { was = pc; fprintf(log_pc, "%.3f %d\n", (double)t / 1e9, pc); } }
    spi.clock(miso);
  } else { pins(t); top->clk = 0; top->eval(); outputs(t); }
}
static void world_to(fs_t t) { while (next_edge <= t) clock_edge(); }

// ---- the host's side of the chip: <out>/host. One line, one answer
static int ctl_listen = -1, ctl = -1, tty = -1; static std::string ctl_in;
static void run_clocks(uint64_t n) { for (uint64_t e = clocks + n; clocks < e;) clock_edge(); }
static bool wires_move = false, x_open = false; static std::vector<uint8_t> x_tx, x_rx;       // wires_move: the G474 is at work, so nothing here may let time pass
static void ctl_answer(std::string a) { a += "\n"; if (write(ctl, a.data(), a.size()) < 0) { close(ctl); ctl = -1; } }
static void x_done() { x_open = false; std::string a; char b[3]; for (uint8_t r : x_rx) { snprintf(b, sizeof b, "%02x", r); a += b; } ctl_answer(a); }
static void ctl_line(const std::string& l) {         // X <hex>: SPI transfer; U <n>: ui[6:3]; O: uo; R <0|1>: rst_n; W <us>: let time pass; Q: end
  char o = l.empty() ? '?' : l[0]; const char* p = l.c_str() + (l.size() > 2 ? 2 : l.size()); uint64_t pass = 0; std::string a = "ok";
  if (o == 'X') {
    x_tx.clear(); unsigned v; for (; sscanf(p, "%2x", &v) == 1; p += 2) x_tx.push_back((uint8_t)v);
    x_rx.assign(x_tx.size(), 0); spi.gap = 1; spi.start(x_tx.data(), x_rx.data(), (int)x_tx.size()); x_open = true;
    if (!wires_move) { while (spi.busy) clock_edge(); x_done(); }
    return;
  }
  if (o == 'U') { ui = (uint8_t)((ui & 7) | (atoi(p) & 15) << 3); pass = 50; }
  else if (o == 'O') { a = std::to_string(top->uo_out); pass = 50; }
  else if (o == 'R') { top->rst_n = (uint8_t)(atoi(p) & 1); pass = 50; }
  else if (o == 'W') pass = (uint64_t)(atof(p) * 50);
  else if (o == 'Q') finish(0);
  else a = "?";
  if (!wires_move) run_clocks(pass);
  ctl_answer(a);
}
static void ctl_serve() {                            // whatever the host's side has sent by now
  if (ctl < 0) { ctl = accept(ctl_listen, nullptr, nullptr); if (ctl < 0) return; fcntl(ctl, F_SETFL, O_NONBLOCK); ctl_in.clear(); }
  if (x_open) { if (spi.busy) { if (wires_move) return; while (spi.busy) clock_edge(); } x_done(); }
  char b[65536]; ssize_t n = read(ctl, b, sizeof b);
  if (n == 0) { close(ctl); ctl = -1; return; }
  if (n > 0) ctl_in.append(b, (size_t)n);
  for (size_t e; !x_open && (e = ctl_in.find('\n')) != std::string::npos;) { std::string l = ctl_in.substr(0, e); ctl_in.erase(0, e + 1); ctl_line(l); if (ctl < 0) return; }
}

// ---- the G474's side: PA7 to PA4 are S0 to S3, PA9 is S0 and PA8 and PA10 are S1 too (inputs)
uint8_t arm_ccm[32768], arm_ram[98304]; uint64_t arm_busy = 0; uint32_t arm_last = 0;
static const int WRITE = 2, READ = -1;               // ticks from the start of a store to the change on the wire, of a load to the moment whose level it gets
static uint32_t moder = ~0u, otyper = 0, odr = 0, speed = 0, pulls = 0; static uint64_t looked = 0;
static fs_t pulse_on = NEVER, pulse_off = NEVER;     // TIM1: when S1 is pulled low and let go
static void world(int later = 0) {
  for (fs_t e; (e = std::min(pulse_on, pulse_off)) <= partner_fs(later);) {
    world_to(e); drive(1, 2, e == pulse_on ? 0 : -1, e); (e == pulse_on ? pulse_on : pulse_off) = NEVER;
  }
  world_to(partner_fs(later));
  if (clocks > looked + 5000) { looked = clocks; ctl_serve(); }          // the host's side also gets its answers while the wires move (every 100 us)
}
static void pins_set() {                             // what the registers of the port say for each wire: low, high, or let go
  world(WRITE);
  for (int k = 0; k < 4; k++) {
    int p = 7 - k; bool out = (moder >> 2 * p & 3) == 1, one = odr >> p & 1;
    drive(k, 0, !out || (one && otyper >> p & 1) ? -1 : one, partner_fs(WRITE));
  }
}
static uint32_t pins_get() {
  world(READ);
  uint32_t v = 0xF80Fu; int l[4];
  for (int k = 0; k < 4; k++) { l[k] = level_at(k, partner_fs(READ)); v |= (uint32_t)l[k] << (7 - k); }
  return v | (uint32_t)l[0] << 9 | (uint32_t)l[1] << 8 | (uint32_t)l[1] << 10;
}
[[noreturn]] void arm_lost(uint32_t pc) { broken(pc == ~0u ? "main() of the G474's program has returned" : "the G474's program jumped to %08x", pc); }

// ---- LPUART1 is <out>/tty
static std::string rx, tx; static size_t rx_at = 0; static uint64_t commands = 0; static double idle_us = 50;
static void tty_wait() {                             // the program looks for a byte and there is none
  if (!tx.empty()) { for (size_t k = 0; k < tx.size();) { ssize_t n = write(tty, tx.data() + k, tx.size() - k); if (n > 0) k += (size_t)n; else usleep(1000); } tx.clear(); commands++; }
  wires_move = false; run_clocks((uint64_t)(idle_us * 50)); ctl_serve();
  for (;;) {
    pollfd p[2] = {{tty, POLLIN, 0}, {ctl < 0 ? ctl_listen : ctl, POLLIN, 0}};
    if (poll(p, 2, 60000) == 0) continue;
    if (p[1].revents) ctl_serve();
    if (p[0].revents & POLLIN) { char b[4096]; ssize_t n = read(tty, b, sizeof b); if (n > 0) { rx.assign(b, (size_t)n); rx_at = 0; break; } }
  }
  while (partner_fs() < next_edge) pt += 100;        // time has passed for the G474 too
  wires_move = true;
}
// TIM2 starts again at each fall of SWCLK (S2) and notes its count at each fall of SWDIO (S1); DMA1 channel 1 stores four of them
static uint32_t t1[32], t2[32], dma[8], afrh = 0; static fs_t clk_fell = 0; static uint32_t dma_to = 0; static uint64_t t1_end = 0;
static void fallen(int k, fs_t t) {
  if (k == 2) clk_fell = t;
  if (k != 1 || !(t2[0] & 1) || !(t2[0x20 / 4] >> 12 & 1) || (moder >> 20 & 3) != 2 || (moder >> 30 & 3) != 2) return;
  t2[0x40 / 4] = (uint32_t)((t - partner_phase) / TICK_FS - (clk_fell - partner_phase) / TICK_FS); t2[0x10 / 4] |= 1u << 4;
  if ((t2[0x0C / 4] >> 12 & 1) && (dma[2] & 1) && dma[3]) {
    if (dma[4] != 0x40000040u || dma_to - 0x20000000u >= sizeof arm_ram) broken("DMA from %08x to %08x", dma[4], dma_to);
    memcpy(arm_ram + (dma_to - 0x20000000u), &t2[0x40 / 4], 4); dma[3]--; dma_to += dma[2] >> 7 & 1 ? 4 : 0; }
}
uint32_t arm_read(uint32_t a) {
  if (a >= 0x40000000u && a < 0x40000080u) return t2[(a & 0x7F) / 4];
  if (a >= 0x40020000u && a < 0x40020020u) { world(); return dma[(a & 0x1F) / 4]; }
  if (a == 0x40012C00u) return pt >= t1_end ? 0 : 1;
  if (a == 0x40021048u || a == 0x40021058u || a == 0x40021060u) return 0;
  if (a == 0x48000024u) return afrh;
  switch (a) {
    case 0xE0001004u: return (tick)(pt + 1) + tick0;
    case 0x48000010u: return pins_get();
    case 0x48000000u: return moder;
    case 0x48000004u: return otyper;
    case 0x48000008u: return speed;
    case 0x4800000Cu: return pulls;
    case 0x40008024u: return rx_at < rx.size() ? (uint8_t)rx[rx_at++] : 0;
    case 0x4000801Cu: { static int looks = 0; static size_t was = 0;      // the program sends as long as it does not ask twice for a byte that is not there
      if (rx_at < rx.size()) { looks = 0; return 1u << 7 | 1u << 5; }
      if (tx.size() != was) { was = tx.size(); looks = 0; }
      if (++looks > 2) { tty_wait(); looks = 0; was = 0; return 1u << 7 | 1u << 5; }
      return 1u << 7; }
  }
  broken("the G474's program reads register %08x", a);
}
void arm_write(uint32_t a, uint32_t v) {
  if (a >= 0x40000000u && a < 0x40000080u) { world(); t2[(a & 0x7F) / 4] = v; return; }
  if (a >= 0x40020000u && a < 0x40020020u) { world(); if (a == 0x40020008u && (v & 1) && !(dma[2] & 1)) dma_to = dma[5]; dma[(a & 0x1F) / 4] = v; return; }
  if (a >= 0x40012C00u && a < 0x40012C80u) {
    t1[(a & 0x7F) / 4] = v;
    if (a == 0x40012C00u && (v & 1)) {                 // one pulse, if PA8 is TIM1_CH1 and open drain
      if ((moder >> 16 & 3) != 2 || (afrh & 15) != 6 || !(otyper >> 8 & 1)) broken("TIM1 starts, but PA8 is not its open-drain output");
      pulse_on = partner_fs(2 + (int)t1[0x34 / 4]); pulse_off = partner_fs(2 + (int)t1[0x2C / 4]); t1_end = pt + 2 + t1[0x2C / 4]; }
    return; }
  if (a == 0x40021048u || a == 0x40021058u || a == 0x40021060u || a == 0x40020800u) return;
  if (a == 0x48000024u) { afrh = v; return; }
  switch (a) {
    case 0x48000018u: odr = (odr & ~(v >> 16)) | (v & 0xFFFFu); pins_set(); return;
    case 0x48000004u: otyper = v; pins_set(); return;
    case 0x48000000u: moder = v; pins_set(); return;
    case 0x48000008u: speed = v; return;
    case 0x4800000Cu: pulls = v; return;
    case 0x40008020u: return;
    case 0x40008028u: tx += (char)v; return;
  }
  broken("the G474's program writes register %08x", a);
}

static void finish(int why) {
  for (int k = 0; k < 4; k++) if (W[k].clash != NEVER) { clashes++; say("CLASH S%d both sides drive different levels until the end", k); }
  say("PORT_A 0x48000000 : %08X 0x48000004 : %08X 0x4800000C : %08X 0x48000014 : %08X 0x48000400 : FFFFFEFF", moder, otyper, pulls, odr);       // as the debugger would read them; port B is not simulated
  say("SIM_END rc=%d answers=%llu clashes=%u clash_ns=%.0f simulated_ms=%.3f", why, (unsigned long long)commands, clashes, clash_ns, (double)clocks / 50e3);
  fclose(log_sim); if (log_wires) { fclose(log_wires); fclose(log_pc); }
  _Exit(why);
}

int main(int argc, char** argv) {
  for (int i = 1; i < argc; i++) { std::string s = argv[i]; size_t e = s.find('='); if (e == std::string::npos) return 2; opt[s.substr(0, e)] = s.substr(e + 1); }
  if (!opt.count("out")) { fprintf(stderr, "missing out=\n"); return 2; }
  std::string o = opt["out"] + "/"; log_sim = fopen((o + "sim.log").c_str(), "w"); if (!log_sim) return 2;
  if (num("waves", 0) != 0) { log_pc = fopen((o + "pc.txt").c_str(), "w"); log_wires = fopen((o + "wires.txt").c_str(), "w"); fprintf(log_wires, "# us, tick of the cycle counter, then for S0 S1 S2 S3: the level, what the G474 drives, what the chip drives (- = let go)\n"); }
  if (!opt.count("seed")) opt["seed"] = "1";
  for (char c : opt["seed"]) rng = rng * 1099511628211ull + (uint8_t)c;
  for (int i = 0; i < 8; i++) rnd();
  double ppm = opt.count("ppm") ? num("ppm", 0) : (rnd() & 1 ? 40 : -40); idle_us = num("idle", 50);
  half = (fs_t)(1e7 * (1 - ppm * 1e-6) + 0.5);
  std::string rise = opt.count("rise") ? opt["rise"] : "108,160"; size_t comma = rise.find(',');        // the values that the bench measured on 27 December
  RISE[0] = (fs_t)(atof(rise.c_str()) * 1e6); RISE[1] = comma == std::string::npos ? RISE[0] : (fs_t)(atof(rise.c_str() + comma + 1) * 1e6);
  partner_phase = rnd(0, 6944443); tick0 = rnd();
  W[2].pull = W[3].pull = false;
  std::string seen = opt.count("seen") ? opt["seen"] : rise; comma = seen.find(',');
  SEEN[0] = (fs_t)(atof(seen.c_str()) * 1e6); SEEN[1] = comma == std::string::npos ? SEEN[0] : (fs_t)(atof(seen.c_str() + comma + 1) * 1e6);
  std::string push = opt.count("push") ? opt["push"] : "108,120.5"; comma = push.find(',');
  PUSH[0] = (fs_t)(atof(push.c_str()) * 1e6); PUSH[1] = comma == std::string::npos ? PUSH[0] : (fs_t)(atof(push.c_str() + comma + 1) * 1e6);
  tty = posix_openpt(O_RDWR | O_NOCTTY); if (tty < 0 || grantpt(tty) || unlockpt(tty)) return 2;
  int keep = open(ptsname(tty), O_RDWR | O_NOCTTY); termios t; tcgetattr(keep, &t); cfmakeraw(&t); tcsetattr(keep, TCSANOW, &t);     // stays open, so the line never hangs up
  unlink((o + "tty").c_str()); if (symlink(ptsname(tty), (o + "tty").c_str())) return 2;
  sockaddr_un u{}; u.sun_family = AF_UNIX; snprintf(u.sun_path, sizeof u.sun_path, "%shost", o.c_str()); unlink(u.sun_path);
  ctl_listen = socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK, 0); if (bind(ctl_listen, (sockaddr*)&u, sizeof u) || listen(ctl_listen, 2)) { fprintf(stderr, "no socket %s\n", u.sun_path); return 2; }
  say("SIM seed=%s chip clock %+.0f ppm, rise %s ns, for the FPGA %s ns, when the chip drives %s ns, idle %.0f us", opt["seed"].c_str(), ppm, rise.c_str(), seen.c_str(), push.c_str(), idle_us);
  ctx = new VerilatedContext; ctx->randReset(0); top = new Vchip(ctx); top->ena = 1; top->clk = 0; top->rst_n = 0; top->ui_in = 2; top->uio_in = 0xFF; top->eval();
  next_edge = partner_fs() + 1000; run_clocks(50); top->rst_n = 1; run_clocks(50);
  while (partner_fs() < next_edge) pt += 100;
  printf("SIM_READY\n"); fflush(stdout);
  partner_main();
}
