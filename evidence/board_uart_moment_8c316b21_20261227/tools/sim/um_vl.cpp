// 칩 회로(Verilator)와 UART 수신기 모형(한 비트를 N 번 보고 받은 글자를 되보냄)을 이어 펄스 재기 프로그램을 돌리는 시뮬레이션
/*
 * usage: um_vl image=<chip/image.json> set=<40 hex digits: the 20 settings> out=<log> tb=<bit time in clocks of the chip, nominal>
 *              looks=<N> [mid=<k>] [vote=3|1] [late=<looks>] [ppm=<n>] [drop=<n>] [extra=<n>] [lump=<us>] [seed=<n>] [seconds=<limit>]
 *
 * The receiver looks at the line N times a bit with its own clock, which runs all the time and does not know the pulses:
 * bit time tb x (1 + ppm / 1000000), phase from the seed. The first look that reads 0 after a 1 is look 1 of the start bit.
 * Each bit is what the look `mid` of its N looks says (vote=1) or two of the three looks mid - 1, mid, mid + 1 (vote=3).
 * Start and stop bit are judged in the same way; a wrong start bit is forgotten, a character with a wrong stop bit counts as an error.
 *   late=<n>   takes every look n looks later (control)
 *   drop=<n>   loses one character of n, by chance (control); extra=<n>  sends one of n twice (control)
 *   lump=<us>  the characters go back in lumps, as over USB: they are collected, and every <us> microseconds all go back at once
 * The log has the lines of the board's program: SETTING, REC (8 bytes in hex), STATUS, END, and MODEL with the truth about the receiver.
 */
#include "Vchip.h"
#include "verilated.h"
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <deque>
#include <fstream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

typedef uint64_t fs_t;                               // femtoseconds
static const fs_t CLK = 20000000ull, NEVER = ~0ull;

static std::map<std::string, std::string> opt;
static double num(const char* k, double d) { return opt.count(k) ? atof(opt[k].c_str()) : d; }
static uint64_t rng = 1;
static double rnd() { rng += 0x9E3779B97F4A7C15ull; uint64_t z = rng; z = (z ^ z >> 30) * 0xBF58476D1CE4E5B9ull; z = (z ^ z >> 27) * 0x94D049BB133111EBull; return (double)((z ^ z >> 31) >> 11) / 9007199254740992.0; }

// ---- the receiver and what sends the characters back
static int N, MID, VOTE, LATE, DROP, EXTRA; static double t_bit, t_look, lump;
struct Receiver {
  double next = 0; int was = 1, cnt = 0, low3 = 0; unsigned ch = 0; double edge = 0;
  uint64_t chars = 0, bad_start = 0, bad_stop = 0, dropped = 0, doubled = 0; uint64_t phase[16] = {0};
  std::deque<std::pair<double, int>> line;           // changes of the line back to the chip
  std::vector<unsigned> held; double free_at = 0, lump_at = 0; int back = 1;
  void send(unsigned c, double t) {
    double s = std::max(t, free_at) + t_look * rnd();
    int lv = 1;
    for (int b = 0; b < 10; b++) { int v = b == 0 ? 0 : b == 9 ? 1 : c >> (b - 1) & 1; if (v != lv) line.push_back({s + b * t_bit, v}); lv = v; }
    free_at = s + 10 * t_bit;
  }
  void got(double t) {
    chars++;
    if (DROP && rnd() * DROP < 1) { dropped++; return; }
    int n = 1; if (EXTRA && rnd() * EXTRA < 1) { doubled++; n = 2; }
    while (n--) { if (lump > 0) held.push_back(ch); else send(ch, t); }
  }
  void look(int v) {
    double t = next; next += t_look;
    if (!cnt) { if (was && !v) { cnt = 1; ch = 0; low3 = 0; int p = (int)((t - edge) / t_look * 16); phase[p < 0 ? 0 : p > 15 ? 15 : p]++; } was = v; if (!cnt) return; }
    else { cnt++; was = v; }
    int k0 = cnt - 1 - LATE;                         // looks since look 1, taken LATE looks later
    if (k0 < 0) return;
    int b = k0 / N, k = k0 % N + 1;
    if (VOTE == 1) { if (k != MID) return; low3 = v ? 0 : 3; }
    else { if (k < MID - 1 || k > MID + 1) return; if (k == MID - 1) low3 = 0; low3 += !v; if (k != MID + 1) return; }
    int bit = low3 < 2;
    if (b == 0) { if (bit) { bad_start++; cnt = 0; } }
    else if (b <= 8) ch |= (unsigned)bit << (b - 1);
    else { if (bit) got(t); else bad_stop++; cnt = 0; }
  }
};
static Receiver R;

// ---- the chip
static VerilatedContext* ctx; static Vchip* top; static uint64_t clocks = 0; static uint8_t ui = 2; static int tx_was = 1;
static void run_model(double until) {                // everything that the receiver does before the next clock edge
  while (R.next < until) R.look(tx_was);
  if (lump > 0 && R.lump_at < until) { for (unsigned c : R.held) R.send(c, R.lump_at + 300e9 * rnd()); R.held.clear(); R.lump_at += lump * 1e9; }
  while (!R.line.empty() && R.line.front().first < until) { R.back = R.line.front().second; R.line.pop_front(); }
}
static void clock_edge() {
  double t = (double)clocks * CLK;
  run_model(t);
  int l0 = tx_was; uint8_t oe = top->uio_oe, o = top->uio_out;
  top->uio_in = (uint8_t)(((~oe | o) & 0xFC) | R.back << 1 | l0); top->ui_in = ui;
  top->clk = 1; top->eval();
  oe = top->uio_oe; o = top->uio_out;
  int l = oe & 1 ? o & 1 : 1;
  if (oe & 2) { fprintf(stderr, "the chip drives the wire of the answers\n"); exit(3); }
  if (tx_was && !l) R.edge = t;
  tx_was = l;
  top->clk = 0; top->eval();
  clocks++;
}
static void run_clocks(uint64_t n) { while (n--) clock_edge(); }
static std::vector<uint8_t> host(std::vector<uint8_t> tx) {      // one SPI transfer, SCK = clk / 8
  std::vector<uint8_t> rx;
  ui = 0; run_clocks(10);
  for (uint8_t c : tx) {
    uint8_t in = 0;
    for (int b = 7; b >= 0; b--) { ui = (uint8_t)((c >> b & 1) << 2); run_clocks(4); in = (uint8_t)(in << 1 | (top->uo_out & 1)); ui |= 1; run_clocks(4); }
    ui &= (uint8_t)~1; rx.push_back(in); run_clocks(4);
  }
  ui = 2; run_clocks(12);
  return rx;
}
static std::string slurp(const std::string& f) { std::ifstream i(f); if (!i) { fprintf(stderr, "cannot read %s\n", f.c_str()); exit(2); } std::stringstream s; s << i.rdbuf(); return s.str(); }

int main(int argc, char** argv) {
  for (int i = 1; i < argc; i++) { std::string s = argv[i]; size_t e = s.find('='); if (e == std::string::npos) return 2; opt[s.substr(0, e)] = s.substr(e + 1); }
  for (const char* k : {"image", "set", "out", "tb", "looks"}) if (!opt.count(k)) { fprintf(stderr, "missing %s=\n", k); return 2; }
  rng = (uint64_t)num("seed", 1) * 1099511628211ull + 12345; for (int i = 0; i < 8; i++) rnd();
  N = (int)num("looks", 16); MID = (int)num("mid", N / 2 + 1); VOTE = (int)num("vote", 3); LATE = (int)num("late", 0); DROP = (int)num("drop", 0); EXTRA = (int)num("extra", 0);
  double tb = num("tb", 0), ppm = num("ppm", 0), limit = num("seconds", 60);
  t_bit = tb * CLK * (1 + ppm * 1e-6); t_look = t_bit / N; lump = num("lump", 0); R.next = t_look * rnd(); R.lump_at = lump * 1e9 * rnd();
  FILE* log = fopen(opt["out"].c_str(), "w"); if (!log) { fprintf(stderr, "cannot write the log\n"); return 2; }
  // the image: {"words": [...], "hart1": n}
  std::string text = slurp(opt["image"]); std::vector<int> words; int hart1 = -1;
  { size_t a = text.find("\"words\""), b = text.find('[', a), h = text.find("\"hart1\""); if (a == std::string::npos || h == std::string::npos) { fprintf(stderr, "no program in the image\n"); return 2; }
    for (const char* p = text.c_str() + b + 1; *p && *p != ']';) { char* e; long v = strtol(p, &e, 10); if (e == p) { p++; continue; } words.push_back((int)v); p = e; }
    hart1 = atoi(text.c_str() + text.find(':', h) + 1); }
  std::vector<uint8_t> set{0x12, 0x00};
  if (opt["set"].size() != 40) { fprintf(stderr, "set= takes 40 hex digits\n"); return 2; }
  for (int i = 0; i < 20; i++) set.push_back((uint8_t)strtol(opt["set"].substr(2 * i, 2).c_str(), nullptr, 16));
  fprintf(log, "MODEL looks=%d mid=%d vote=%d late=%d tb=%.6f ppm=%g drop=%d extra=%d lump=%g seed=%s\n", N, MID, VOTE, LATE, tb, ppm, DROP, EXTRA, lump, opt.count("seed") ? opt["seed"].c_str() : "1");
  fprintf(log, "SETTING %s\n", opt["set"].c_str());
  ctx = new VerilatedContext; ctx->randReset(0); top = new Vchip(ctx); top->ena = 1; top->clk = 0; top->rst_n = 0; top->ui_in = 2; top->uio_in = 0xFF; top->eval();
  run_clocks(50); top->rst_n = 1; run_clocks(400);
  // as Chip.load() does it: stop, program, start of hart 1, soft reset, settings, run
  host({0x01, 0}); { std::vector<uint8_t> d{0x10, 0}; for (int w : words) { d.push_back((uint8_t)(w >> 8)); d.push_back((uint8_t)w); } host(d); }
  if (hart1 > 255) host({0x02, (uint8_t)(hart1 >> 8), (uint8_t)hart1}); else host({0x02, (uint8_t)hart1});
  host({0x01, 4}); host(set); host({0x01, 3});
  uint64_t c0 = clocks; timespec w0; clock_gettime(CLOCK_MONOTONIC, &w0);
  std::vector<uint8_t> rec; bool ended = false; uint64_t records = 0;
  while (!ended && (double)(clocks - c0) * 20e-9 < limit) {
    std::vector<uint8_t> st = host({0x03, 0, 0, 0, 0}); int n = st[4] & 7;
    if (!n) { run_clocks(500); continue; }
    std::vector<uint8_t> tx(n + 1, 0); tx[0] = 0x21; std::vector<uint8_t> rx = host(tx);
    for (int i = 1; i <= n; i++) {
      rec.push_back(rx[i]);
      if (rec.size() == 8) { fprintf(log, "REC "); for (uint8_t b : rec) fprintf(log, "%02x", b); fprintf(log, "\n"); fflush(log); records++; ended = (rec[0] & 0xF0) == 0xF0; rec.clear(); }
    }
  }
  run_clocks(2000);
  std::vector<uint8_t> s = host({0x03, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0});
  fprintf(log, "STATUS "); for (size_t i = 1; i < s.size(); i++) fprintf(log, "%02x", s[i]); fprintf(log, "\n");
  timespec w1; clock_gettime(CLOCK_MONOTONIC, &w1); double wall = (double)(w1.tv_sec - w0.tv_sec) + (double)(w1.tv_nsec - w0.tv_nsec) * 1e-9, sim = (double)(clocks - c0) * 20e-9;
  fprintf(log, "RECEIVER chars=%llu bad_start=%llu bad_stop=%llu dropped=%llu doubled=%llu phases=", (unsigned long long)R.chars, (unsigned long long)R.bad_start, (unsigned long long)R.bad_stop, (unsigned long long)R.dropped, (unsigned long long)R.doubled);
  for (int i = 0; i < 16; i++) fprintf(log, "%s%llu", i ? "," : "", (unsigned long long)R.phase[i]);
  fprintf(log, "\nEND %s records=%llu simulated=%.4f s wall=%.1f s\n", ended ? "complete" : "TIME_IS_UP", (unsigned long long)records, sim, wall);
  fclose(log);
  printf("%s %s records=%llu late=%d steal=%d simulated=%.4f s wall=%.1f s\n", ended ? "SIM_DONE" : "SIM_TIMEOUT", opt["out"].c_str(), (unsigned long long)records, (s[4] & 0x88) ? 1 : 0, (s[7] >> 5) & 1, sim, wall);
  return ended ? 0 : 4;
}
