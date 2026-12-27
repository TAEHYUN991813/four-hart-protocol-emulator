<!-- 지어낸 프로토콜 여덟을 칩과 마이크로컨트롤러(STM32G474)가 실제 선으로 주고받는 시험: 누가 무엇을 쓰는지와 서로의 약속 -->
# Invented protocols over real wires: who writes what, and how the parts fit

Work folder (IW): `/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102/GATE/v3v4_20261222/board_inv_wires_director_20261227`

## 1. What is shown

Twelve protocols that did not exist before were made by a public random number, and the chip learned each one from its specification alone. All of that happened in simulation. Here eight of them run over real wires: the chip (the submitted circuit in an FPGA) with the program that was judged then, and an STM32G474 microcontroller as the partner. **The microcontroller's program comes from an author who has read the specification and nothing else.** So two programs, written apart from each other, meet on real wires for the first time.

| Who | Writes |
|---|---|
| H, the harness author | `g474/wires.h`, `g474/console.h`, build files, `sim/` (co-simulation), `board/` and `pc/` tools, the runner, the images of the chip's programs |
| P1 | w1, cd, cb |
| P2 | w2, od, dp |
| P3 | ds, fd |

## 2. What a partner author may read

Only this file, `specs/<id>/spec.md`, `specs/<id>/example.py`, `g474/wires.h`, `g474/console.h` and `sim/README.md`. **Not** the repository or any copy of it (`heldout/`, `firmware/`, `docs/`, `test/`, any `*.pe`), not `chip/`, and not the files of the other partner authors. This is the point of the whole test, and the reads are checked afterwards from the record of the session.

If the specification leaves something open, write the question and the reading that you chose into `notes/<id>.md` and go on. Do not ask anybody who knows the chip's program. If a run fails, decide from the specification which side is wrong and write it down with the line of the text; never bend your program to what the chip does.

## 3. The wires

| Wire | Microcontroller | Chip | Who drives it | Resistor |
|---|---|---|---|---|
| W0 | PA7 | P0 | either side | 1.5 kOhm to 3.3 V |
| W1 | PA6 | P1 | either side | 1.5 kOhm to 3.3 V |
| W2 | PA5 | P2 | only the microcontroller | none: drive it from the start |
| W3 | PA4 | P3 | only the microcontroller | none: drive it from the start |

| Protocol | Its wires |
|---|---|
| w1 | W = W0 |
| w2 | P2N = W0, N2P = W1 |
| cd | CLK = W0, DATA = W1 |
| od | CLK = W0, DATA = W1 |
| cb | REQ = W0, ANS = W1 |
| dp | A = W0, B = W1 |
| ds | ND = W0, NS = W1, PD = W2, PS = W3 |
| fd | ND = W0, CK = W1, PD = W2, SEL = W3 |

A wire that is let go rises in roughly 0.1 to 0.2 us (resistor and cable). The specifications say "high at once"; allow for the rise where your program looks at a wire. The microcontroller's pins on W0 and W1 have their internal pull-ups on (five pins, 25 to 55 kOhm each, beside the 1.5 kOhm of the bench), so these wires rise a little faster (added 27 December, 05:20; the co-simulation does not change). An unused wire is not touched (W2 and W3 stay driven low by the tools).

## 4. The microcontroller's side: `g474/inv_<id>.c`

One C file for each protocol, C11, no library, `#include "wires.h"` and `#include "console.h"`, `int main(void)`. The same file, unchanged, is built for the microcontroller and for the co-simulation. 144 MHz, no interrupts, no other task: a wait loop is accurate to a few ticks.

`wires.h` (H writes it; these names are fixed):

```c
typedef uint32_t tick;                    /* 144 ticks are 1 us; wraps after 29.8 s: use differences only */
#define NS(x) ...                         /* ns to ticks, for constants */
#define US(x) ...                         /* us to ticks, for constants or variables */
enum { W0 = 1, W1 = 2, W2 = 4, W3 = 8 };  /* masks */
void     wires_setup(uint32_t push_pull, uint32_t open_drain);  /* call once; all wires start let go (push-pull ones too) */
void     wires_set(uint32_t mask, uint32_t level);   /* the wires of mask, all in the same instant: bit 1 = high (an open-drain wire: let go), bit 0 = low */
void     wires_free(uint32_t mask);                  /* let the wires of mask go, all in the same instant */
uint32_t wires_get(void);                            /* the four levels in one look, bit k = Wk */
tick     now(void);
void     wait_to(tick t);                            /* returns at t, or at once if t has passed */
uint32_t wait_change(uint32_t mask, uint32_t was, tick until, tick *when);
         /* returns the first look at which (wires_get() & mask) differs from was; *when = its time. At `until` it returns was, and *when = until */
typedef struct { tick t; uint32_t level; } edge;
uint32_t record(uint32_t mask, tick quiet, tick until, edge *list, uint32_t max);
         /* notes the time and the levels at every change of the wires of mask; ends after `quiet` without a change (counted from the last change, or
            from the call), at `until`, or when the list is full; returns how many. A look takes about 60 ns */
void     play(const edge *list, uint32_t n, uint32_t mask);   /* sets the wires of mask to list[k].level at list[k].t */
uint32_t wires_free_rise(tick *when);                /* only in programs that are built with -DWIRES_QUICK (od, ds, fd): lets W0 go and notes when it
                                                        rose, to 2 ticks; returns W0, or 0 when W0 is still low after some 35 ticks */
```

`console.h`: the serial line to the PC, 115200 baud. `const char *line_get(void)` waits for a line; `line_poll()` asks whether one is there; `put_s`, `put_u`, `put_x(value, digits)`, `put_nl`; `get_u(&p, &v)`, `get_x(&p, &v)`, `get_bytes(&p, buf, max)` (hex string) read a line. Never print while the partner has to watch the wires: keep the results in memory (up to 60 KB) and print them at the end.

Commands that every program answers, one line each:

| Line from the PC | Answer |
|---|---|
| `hello` | `P <id> ready` |
| `new` | `ok`: the list is empty again, all wires at their rest levels |
| `x <anything you need>` | `ok <k>`: exchange k is stored |
| `go <seconds>` | nothing at once; after the last exchange or after that time: one line `r <k> <anything>` for each exchange, then `end <n>` |

## 5. The lists: `lists/<id>.py`

`python3 lists/<id>.py <kind> <seed hex> <n> <folder>` writes three files. Python 3.8, standard library, the same output for the same arguments.

- `partner.txt`: the `x` lines for the microcontroller, in order.
- `computer.txt`: what the computer behind the chip does (6).
- `truth.json`: whatever your judge needs. It is made from the seed alone and never from a log.

Kinds:
- `good`: n right exchanges, over everything that the text allows: all lengths, all kinds, all values of every field, and **the partner's own times spread over the whole range that the text gives it**.
- `faults`: n exchanges, about half of them right; in the others the partner (or the computer) makes one of the mistakes for which the text says how the node reacts. Every such mistake that this partner can make comes at least five times when n is 100 or more. List them in `notes/<id>.md`.

An exchange should not need more than about 50 ms, so that 300 of them take at most 20 s.

## 6. The computer behind the chip: `computer.txt`

The chip gives the bytes of its reports to a computer and takes command bytes from it. On the board that is a small C program on the FPGA's processor (`board/pump.c`), in the co-simulation the same steps in C++. It looks at the chip about every 20 us; now and then the operating system holds it for a few ms, so nothing on the wires may depend on its speed beyond what the text demands of a computer.

```
S <hex>     give these bytes to the chip, in order, as fast as it takes them
R <n>       wait until n more report bytes have come (counted from the end of the last R)
W <ms>      wait
L <ms>      from here on, an R waits at most so long (at the start 1000)
```

The log has one line for each step: `S <us> <n>`, `R <us of the last byte> <hex>`, `T <us> <hex of what came>` when the time was over (the next steps go on), and `Z <us> <hex>` for bytes that nobody waited for, at the end.

**Who starts first.** In w1, cd and ds the node starts the exchanges: the microcontroller gets `go` first, then the computer's script starts. In w2, od, fd, dp and cb the partner starts them: the computer's script starts first, `go` comes 0.5 s later. If your partner has to wait until the computer has loaded something, leave a pause that you choose (20 ms are plenty) or use what the text offers on the wires.

## 7. The judge: `judge/<id>.py`

`python3 -I judge/<id>.py <truth.json> <partner log> <computer log>` prints one line and up to five lines for the first wrong exchanges:

```
INV <id> <kind> PASS|FAIL exchanges=<n> right=<n> node_times_checked=<n> outside=<n> ...
```

An exchange is right when the partner got exactly what the text says, bit for bit, the computer got exactly the reports that the text says, and every time of the node that the text limits lies in its limits, as far as the microcontroller can measure it (give the widening that you allow for its looks, at most 0.15 us, and say why). `PASS` needs every exchange. A run with nothing in the log is a FAIL.

## 8. The co-simulation

`bash sim/run.sh <id> <kind> <seed> <n> [bug]` (H writes it; `sim/README.md` says when it is ready): the chip's circuit (Verilator) with its real program, your C file compiled for the PC, the computer's script, then your judge. The logs have the same form as on the board. Until it is ready, write the C file, the lists and the judge, and check your coding of frames against `example.py`.

First runs count: note in `notes/<id>.md` the first complete run, its time and what it showed, before you change anything.

## 9. House rules

- The first line of every source file says in Korean what the file does. Comments and texts in plain English, short sentences.
- No personal names, no account names, no host names, no serial numbers in any file.
- Every command under `taskset -c 4,8,9 nice -n 19`; at most two processes at a time. Temporary files under `/dev/shm/jane_tmp/iw_<name>/`, not under /tmp.
- Nobody touches the board, the debugger, the serial line or any ssh to the board. The director runs the board.
- No git command. No file outside IW and your temporary folder is changed.
- To see or stop a process use the PID of what you started. Never search or stop processes by a pattern of their command line.
