// 표준 입력의 줄 명령으로 칩의 호스트 SPI 와 바깥 장치의 핀을 움직이고 여덟 선의 모든 변화를 돌려주는 시험대
// SPDX-License-Identifier: Apache-2.0
//
// One command per line, one answer line per command. Times are in ps, a decimal integer.
//   X hh hh ...       one host SPI transaction (mode 0, 5 MHz); answers the bytes that the chip sent back, in hex
//   E t pin v         the device changes its pin at time t (not before now): v = 0, 1, or z to let go of the wire
//   R t               runs until time t
//   L                 every change of the wires since the last L: "t:bus:chip" (bus = level of the eight wires,
//                     chip = the pins that the chip drives, both in hex), separated by blanks
//   T                 the time now
//   Q                 ends
// The device's changes go on while the host talks: X takes 1.6 us a byte and runs through them.
#include "Vtop.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <queue>
#include <sstream>
#include <string>
#include <vector>
typedef uint64_t u64;
static const u64 HALF = 10000;   // 50 MHz
static Vtop* top;
static u64 now = 0, next_edge = 0;
static int clk = 0;
static uint8_t ui = 2, oe = 0, out = 0;
struct Ev { u64 t, n; int pin; char v; };
struct Later { bool operator()(const Ev& a, const Ev& b) const { return a.t != b.t ? a.t > b.t : a.n > b.n; } };
static std::priority_queue<Ev, std::vector<Ev>, Later> evq;
static u64 ev_n = 0;
struct Ch { u64 t; uint8_t bus, chip; };
static std::vector<Ch> rec;
static int last = -1;

static void note() {
  int b = top->bus | (top->chip_oe << 8);
  if (b != last) { rec.push_back({now, (uint8_t)b, (uint8_t)(b >> 8)}); last = b; }
}
static void pins() { top->ui_in = ui; top->ext_oe = oe; top->ext_out = out; top->eval(); note(); }
static void device(u64 upto) {                       // the device's changes up to and including time upto
  while (!evq.empty() && evq.top().t <= upto) {
    u64 t = evq.top().t;
    while (!evq.empty() && evq.top().t == t) {       // changes at one instant are one change
      Ev e = evq.top(); evq.pop();
      if (e.v == 'z') oe &= ~(1 << e.pin);
      else { oe |= 1 << e.pin; out = (out & ~(1 << e.pin)) | ((e.v == '1') << e.pin); }
    }
    now = t; pins();
  }
}
static void half() {
  if (!evq.empty() && evq.top().t < next_edge) device(next_edge - 1);
  now = next_edge; next_edge += HALF; clk ^= 1;
  top->clk = clk; top->eval(); note();
}
static void rises(int n) { while (n) { half(); if (clk) --n; } }
static void run_to(u64 t) {
  while (next_edge <= t) half();
  device(t); if (t > now) now = t;
}
static std::string xfer(const std::vector<int>& d) {  // Bench.xfer of test/test.py
  static const char* H = "0123456789abcdef";
  std::string r; ui &= ~2; pins(); rises(5);
  for (int b : d) {
    int v = 0;
    for (int k = 7; k >= 0; --k) {
      ui = (ui & ~4) | (((b >> k) & 1) << 2); pins(); rises(5); v = v << 1 | (top->uo_out & 1);
      ui |= 1; pins(); rises(5); ui &= ~1; pins(); rises(5); }
    if (!r.empty()) r += ' ';
    r += H[v >> 4]; r += H[v & 15]; }
  ui |= 2; pins(); rises(5); return r;
}

int main() {
  std::ios::sync_with_stdio(false);
  Verilated::randReset(0);
  top = new Vtop;
  top->rst_n = 0; top->clk = 0; pins(); rises(5); top->rst_n = 1; pins(); rises(5);
  std::string line;
  while (std::getline(std::cin, line)) {
    std::istringstream s(line); std::string c; s >> c;
    if (c == "X") { std::vector<int> d; std::string h; while (s >> h) d.push_back(strtol(h.c_str(), nullptr, 16)); std::cout << xfer(d) << "\n"; }
    else if (c == "E") { u64 t; int p; char v; s >> t >> p >> v;
      if (!s || t < now || p < 0 || p > 7 || (v != '0' && v != '1' && v != 'z')) { std::cout << "error: " << line << "\n"; }
      else { evq.push({t, ev_n++, p, v}); std::cout << "ok\n"; } }
    else if (c == "R") { u64 t; s >> t; if (!s || t < now) std::cout << "error: " << line << "\n"; else { run_to(t); std::cout << "ok\n"; } }
    else if (c == "L") { char b[48]; bool first = true;
      for (auto& e : rec) { snprintf(b, sizeof b, "%s%llu:%02x:%02x", first ? "" : " ", (unsigned long long)e.t, e.bus, e.chip); std::cout << b; first = false; }
      std::cout << "\n"; rec.clear(); }
    else if (c == "T") std::cout << now << "\n";
    else if (c == "Q") break;
    else std::cout << "error: " << line << "\n";
    std::cout.flush();
  }
  top->final(); delete top; return 0;
}
