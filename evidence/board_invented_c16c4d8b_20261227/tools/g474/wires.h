// 상대 장치의 C 프로그램이 선 네 줄(W0..W3)을 보고 움직이는 함수: 마이크로컨트롤러와 함께 시뮬레이션(WIRES_SIM)이 같은 이름을 씀
/*
 * The same program file, unchanged, is built for the microcontroller (wires_g474.h) and for the co-simulation (WIRES_SIM).
 * 144 MHz, no interrupts. The clock, the serial line and all pins are ready when main() starts, and nothing is driven.
 *
 *   W0 = PA7 = chip P0, W1 = PA6 = chip P1    1.5 kOhm to 3.3 V, let go = high after 0.1 to 0.2 us
 *   W2 = PA5 = chip P2, W3 = PA4 = chip P3    no resistor: the program drives them from the start
 *
 * wires_setup(push_pull, open_drain) takes two masks. A wire in neither mask is not yours: W2 and W3 are then driven low for
 * good, W0 and W1 are not touched, and its bit in wires_get() is 0. After wires_setup every wire of the two masks is let go.
 *
 * Every visible change of one call of wires_set or wires_free happens at one instant, also when some wires of the mask were
 * driven and others let go. wires_set on a push-pull wire that was let go makes it driven again.
 *
 * What the calls cost on the microcontroller, in ticks (7 ticks are about 50 ns), counted from the assembly of the real build:
 *   wait_to       returns 3 to 11 after t
 *   wires_set     the wires change 4 to 12 after the call; wires_free 5 to 8
 *   wait_change   one look every 11; the noted time is 0 to 14 after the change on the wire; 15 for the call itself
 *   record        one look every 11, noted 0 to 14 after the change; after a noted change the next look comes 28 later (0.2 us)
 *   play          each entry within 4 of its time, if it is 45 (0.3 us) or more after the one before
 * Your own code between the calls costs time as well: 1 to 2 ticks an instruction, so a loop over the 600 bits of a long frame can
 * need 100 us. Where the text wants an answer soon, work bit by bit while the frame comes in. The co-simulation charges 10 ticks for
 * every basic block of your code.
 */
#ifndef WIRES_H
#define WIRES_H
#include <stdint.h>

typedef uint32_t tick;                               /* 144 ticks are 1 us; wraps after 29.8 s: use differences only, (int32_t)(a - b) < 0 for "a is before b" */
#define TICKS_PER_US 144
/* ns to ticks, rounded. For constants; a variable works up to 29 ms (32-bit arithmetic). Use t - NS(x), not t + NS(-x). */
#define NS(x) ((tick)(__builtin_constant_p(x) ? (tick)(((x) * 144ll + 500) / 1000) : ((uint32_t)(x) * 144u + 500u) / 1000u))
/* us to ticks, for constants (1.25 is allowed) or whole-number variables. Not above 14.9 s if the result is compared. */
#define US(x) ((tick)((x) * 144))

enum { W0 = 1, W1 = 2, W2 = 4, W3 = 8 };             /* masks */

typedef struct { tick t; uint32_t level; } edge;

#ifdef WIRES_SIM
#define WIRES_FN   extern
#define WIRES_LOOP extern
#else
#define WIRES_FN   static inline __attribute__((unused))
#ifdef WIRES_QUICK                                      /* build.sh sets it for od, ds and fd: shorter ways into and out of these calls */
#define WIRES_LOOP static inline __attribute__((unused, always_inline))
#else
#define WIRES_LOOP static __attribute__((unused, noipa))   /* never inlined: the same loop, so the same times, in every program */
#endif
#endif

/* Call it once, first. */
WIRES_FN void wires_setup(uint32_t push_pull, uint32_t open_drain);

/* The wires of mask, all in the same instant: bit 1 = high (an open-drain wire: let go), bit 0 = low. Other bits of level are not looked at. */
WIRES_FN void wires_set(uint32_t mask, uint32_t level);

/* Lets the wires of mask go, all in the same instant. */
WIRES_FN void wires_free(uint32_t mask);

/* The levels on the wires (not what you drive) in one look: bit k = Wk. */
WIRES_FN uint32_t wires_get(void);

WIRES_FN tick now(void);

/* Returns at t, or at once if t has passed. t may be at most 14.9 s ahead. */
WIRES_LOOP void wait_to(tick t);

/* Looks until (wires_get() & mask) differs from was, and returns that new value of (wires_get() & mask); *when = the time of the look.
   At `until` it returns was, and *when = until. It looks at least once, also if `until` has passed. when may be 0. */
WIRES_LOOP uint32_t wait_change(uint32_t mask, uint32_t was, tick until, tick *when);

/* Notes the time and the levels (wires_get() & mask) at every change of the wires of mask into list[0..max-1]. The first look, at the
   call, is what the changes are compared with; it is not noted. Ends after `quiet` without a change (counted from the last change, or
   from the call), at `until`, or when the list is full. Returns how many changes were noted. */
WIRES_LOOP uint32_t record(uint32_t mask, tick quiet, tick until, edge *list, uint32_t max);

/* Sets the wires of mask to list[k].level at list[k].t, k = 0 to n - 1, and returns right after the last one. It works out each level
   before its time comes. An entry whose time has passed is set at once. */
WIRES_LOOP void play(const edge *list, uint32_t n, uint32_t mask);

#ifndef WIRES_SIM
#include "wires_g474.h"
#endif
#endif
