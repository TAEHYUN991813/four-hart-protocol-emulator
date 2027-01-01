// 녹음된 핀 변화를 원래 시각 그대로 칩 핀에 넣고, 호스트 SPI 로 칩이 낸 바이트를 읽어 시각과 함께 돌려주는 시험대
// SPDX-License-Identifier: Apache-2.0
//
// One command per line, one answer line per command. Times are in ps, a decimal integer.
//   F file num den t0 pin:wire ...      plays a file of changes (pairs of 64 bit numbers: sample number, levels of all wires);
//                     sample k is at t0 + k * num / den ps; until t0 the pins have the levels of sample 0
//   X hh hh ...       one host SPI transaction (mode 0, 5 MHz)
//   R t               runs until t
//   G t p             runs until t and reads the output queues meanwhile: core 0 when its data ready pin is high, core 1 every
//                     p ps (0: never); answers "t:core:hh ..." (t = the end of the transaction that read the byte)
//   V                 pins among the played ones that the chip drove, and the time of the first time it did
//   T, Q              the time now; end
#include "Vtop.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>
typedef uint64_t u64;
static const u64 HALF = 10000;   // 50 MHz
static Vtop* top;
static u64 now = 0, next_edge = 0, drove_t = 0;
static int clk = 0;
static uint8_t ui = 2, oe = 0, out = 0, drove = 0;
struct Ev { u64 t; uint8_t v; };
static std::vector<Ev> ev;
static size_t ne = 0;

static void note() { uint8_t d = top->chip_oe & oe; if (d & ~drove) { if (!drove) drove_t = now; drove |= d; } }
static void pins() { top->ui_in = ui; top->ext_oe = oe; top->ext_out = out; top->eval(); note(); }
static void device(u64 upto) { while (ne < ev.size() && ev[ne].t <= upto) { now = ev[ne].t; out = ev[ne++].v; pins(); } }
static void half() {
  if (ne < ev.size() && ev[ne].t < next_edge) device(next_edge - 1);
  now = next_edge; next_edge += HALF; clk ^= 1;
  top->clk = clk; top->eval(); note();
}
static void rises(int n) { while (n) { half(); if (clk) --n; } }
static void run_to(u64 t) { while (next_edge <= t) half(); device(t); if (t > now) now = t; }
static std::vector<int> xfer(const std::vector<int>& d) {
  std::vector<int> r; ui &= ~2; pins(); rises(5);
  for (int b : d) {
    int v = 0;
    for (int k = 7; k >= 0; --k) {
      ui = (ui & ~4) | (((b >> k) & 1) << 2); pins(); rises(5); v = v << 1 | (top->uo_out & 1);
      ui |= 1; pins(); rises(5); ui &= ~1; pins(); rises(5); }
    r.push_back(v); }
  ui |= 2; pins(); rises(5); return r;
}
static int fetch(int core, std::ostream& o) {     // the bytes that wait in the output queue of a core
  int n = xfer({core ? 0x05 : 0x03, 0, 0, 0, 0})[4] & 7;
  if (!n) return 0;
  std::vector<int> d(n + 1, 0); d[0] = core ? 0x23 : 0x21;
  auto r = xfer(d); char b[40];
  for (int k = 1; k <= n; ++k) { snprintf(b, sizeof b, "%llu:%d:%02x ", (unsigned long long)now, core, r[k]); o << b; }
  return n;
}
int main() {
  std::ios::sync_with_stdio(false);
  Verilated::randReset(0);
  top = new Vtop;
  top->rst_n = 0; top->clk = 0; pins(); rises(5); top->rst_n = 1; pins(); rises(5);
  std::string line;
  while (std::getline(std::cin, line)) {
    std::istringstream s(line); std::string c; s >> c; std::ostringstream o;
    if (c == "F") {
      std::string f, m; u64 num, den, t0; s >> f >> num >> den >> t0;
      struct Map { int pin, bit; }; std::vector<Map> map;
      while (s >> m) { Map q{0, 0}; sscanf(m.c_str(), "%d:%d", &q.pin, &q.bit); map.push_back(q); oe |= 1 << q.pin; }
      FILE* h = fopen(f.c_str(), "rb"); u64 kv[2]; int last = -1; ev.clear(); ne = 0;
      if (!h || t0 < now) { std::cout << "error: " << line << std::endl; continue; }
      while (fread(kv, 8, 2, h) == 2) {
        uint8_t v = 0; for (auto& q : map) v |= ((kv[1] >> q.bit) & 1) << q.pin;
        if (last < 0) { out = v; pins(); } else if (v != last) ev.push_back({t0 + (u64)((unsigned __int128)kv[0] * num / den), v});
        last = v; }
      fclose(h); o << ev.size();
    } else if (c == "X") { std::vector<int> d; std::string h; while (s >> h) d.push_back(strtol(h.c_str(), nullptr, 16));
      char b[8]; for (int v : xfer(d)) { snprintf(b, sizeof b, "%02x ", v); o << b; }
    } else if (c == "R") { u64 t; s >> t; if (t > now) run_to(t); o << "ok";
    } else if (c == "G") { u64 t, p, q = now; s >> t >> p;
      while (now < t) {
        if (top->uo_out & 2) fetch(0, o);
        else if (p && now >= q) { q = now + p; fetch(1, o); }
        else rises(1); }
    } else if (c == "V") { char b[48]; snprintf(b, sizeof b, "%02x %llu", drove, (unsigned long long)drove_t); o << b;
    } else if (c == "T") o << now;
    else if (c == "Q") break;
    else o << "error: " << line;
    std::cout << o.str() << "\n"; std::cout.flush();
  }
  top->final(); delete top; return 0;
}
