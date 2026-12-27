// arm2cpp.py 가 옮긴 기계어가 쓰는 것: 레지스터 연산, 두 메모리, 포트와 직렬선(iwsim.cpp)으로 가는 길, 상대 장치의 시각 pt
#ifndef ARM_H
#define ARM_H
#include <cstdint>
#include <cstring>
extern uint64_t pt;                                  // the partner's clock, in ticks of 1/144 us
extern uint8_t arm_ccm[32768], arm_ram[98304];
extern uint64_t arm_busy;                            // until when a store to a port keeps the private bus waiting
extern uint32_t arm_last;                            // the target of the last access
uint32_t arm_read(uint32_t a);                       // a register of a port, the serial line or the cycle counter; adds what the bus costs
void arm_write(uint32_t a, uint32_t v);
[[noreturn]] void arm_lost(uint32_t pc);

static inline uint32_t sum(uint32_t x, uint32_t y, uint32_t c, uint32_t* N, uint32_t* Z, uint32_t* C, uint32_t* V)
{
  uint64_t u = (uint64_t)x + y + c; uint32_t r = (uint32_t)u;
  if (N) { *N = r >> 31; *Z = !r; *C = (uint32_t)(u >> 32); *V = (~(x ^ y) & (x ^ r)) >> 31; }
  return r;
}
static inline uint32_t ror32(uint32_t x, uint32_t n) { n &= 31; return n ? x >> n | x << (32 - n) : x; }
static inline uint32_t lsl_by(uint32_t x, uint32_t n, uint32_t* c) { if (n && c) *c = n > 32 ? 0 : x >> (32 - n) & 1; return n > 31 ? 0 : x << n; }
static inline uint32_t lsr_by(uint32_t x, uint32_t n, uint32_t* c) { if (n && c) *c = n > 32 ? 0 : x >> (n - 1) & 1; return n > 31 ? 0 : x >> n; }
static inline uint32_t asr_by(uint32_t x, uint32_t n, uint32_t* c) { if (n > 31) n = 32; if (n && c) *c = x >> (n - 1) & 1; return (uint32_t)((int32_t)x >> (n > 31 ? 31 : n)); }
static inline uint32_t ror_by(uint32_t x, uint32_t n, uint32_t* c) { uint32_t r = ror32(x, n); if (n && c) *c = r >> 31; return r; }
static inline uint32_t turn(uint32_t x) { uint32_t r = 0; for (int i = 0; i < 32; i++) r |= (x >> i & 1) << (31 - i); return r; }
static inline uint32_t swap16(uint32_t x) { return (x & 0xFF00FF00u) >> 8 | (x & 0x00FF00FFu) << 8; }
static inline uint32_t divide_time(uint32_t x, uint32_t y) { if (!x || !y || y > x) return 1; return 2 + (uint32_t)(__builtin_clz(y) - __builtin_clz(x)) / 4; }   // DDI 0439B: 2 to 12 in all
// Data go to four places: SRAM1, SRAM2 (the stack), the ports, and the cycle counter on the private bus. Each change of the place costs one
// clock more, and the private bus waits until a store to a port is done. Fitted to the board (sim/README.md). The code memory has its own bus.
static inline void go_to(uint32_t a)
{
  uint32_t to = a >> 28 == 0xE ? 4 : a >> 28 != 2 ? 3 : a < 0x20014000u ? 1 : 2;
  if (a >> 28 == 1) return;
  if (to == 4 && pt < arm_busy) pt = arm_busy;
  if (to != arm_last) { arm_last = to; pt++; }
}
template <class T> static inline T* arm_at(uint32_t a)
{
  go_to(a);
  if (a - 0x20000000u <= sizeof arm_ram - sizeof(T)) return (T*)(arm_ram + (a - 0x20000000u));
  if (a - 0x10000000u <= sizeof arm_ccm - sizeof(T)) return (T*)(arm_ccm + (a - 0x10000000u));
  return nullptr;
}
static inline uint32_t ld4(uint32_t a) { uint32_t* p = arm_at<uint32_t>(a); return p ? *p : arm_read(a); }
static inline uint32_t ld2(uint32_t a) { uint16_t* p = arm_at<uint16_t>(a); return p ? *p : arm_read(a); }
static inline uint32_t ld1(uint32_t a) { uint8_t* p = arm_at<uint8_t>(a); return p ? *p : arm_read(a); }
static inline void st4(uint32_t a, uint32_t v) { uint32_t* p = arm_at<uint32_t>(a); if (p) *p = v; else { arm_write(a, v); arm_busy = pt + 5; } }
static inline void st2(uint32_t a, uint32_t v) { uint16_t* p = arm_at<uint16_t>(a); if (p) *p = (uint16_t)v; else arm_write(a, v); }
static inline void st1(uint32_t a, uint32_t v) { uint8_t* p = arm_at<uint8_t>(a); if (p) *p = (uint8_t)v; else arm_write(a, v); }
#endif
