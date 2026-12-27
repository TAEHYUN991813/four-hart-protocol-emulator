// 칩 뒤의 컴퓨터가 하는 일(computer.txt 의 S, R, W, L)을 차례로 하고 기록하는 부분: 보드의 pump.c 와 함께 시뮬레이션(sim/iwsim.cpp)이 같은 글을 씀
/*
 * The file that includes this one gives four functions:
 *   void     link_xfer(const uint8_t *tx, uint8_t *rx, int n);   one transaction with the chip, n bytes both ways
 *   uint32_t link_us(void);                                      microseconds since the script started
 *   void     link_pace(void);                                    returns when the next look at the chip is due
 *   uint32_t link_after_end(void);                               microseconds since the partner has ended, 0 while it runs
 * and the two times PUMP_TAIL_US and PUMP_HARD_US. Then it calls pump_run(text of computer.txt, log).
 *
 * One look: STATUS (its fourth byte holds the numbers of bytes in the two queues of the chip), then all report bytes that are there,
 * then as many command bytes as fit. The chip's queues hold four bytes each. The computer looks all the time, also in W and in S, so
 * a report never waits for a step of the script.
 *
 * Log, whole microseconds since the start of the script, bytes in lower-case hex, "-" for none:
 *   S <us> <n>     the last of the n bytes was given to the chip at this time
 *   R <us> <hex>   the n bytes; the time is the one at which the last of them was read from the chip
 *   T <us> <hex>   the time L was over; the bytes that had come by then (they count as taken)
 *   Z <us> <hex>   at the end: bytes that no R asked for; the time of the last of them
 *   E <us> <text>  something went wrong with the script or the chip (never in a good run)
 */
#ifndef PUMP_CORE_H
#define PUMP_CORE_H
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define PUMP_MAX (1u << 20)
#define PUMP_STUCK_US 5000000u                       /* the chip takes no command byte for so long: give the step up */

static uint8_t  pump_got[PUMP_MAX];
static uint32_t pump_at[PUMP_MAX];
static uint32_t pump_n, pump_taken, pump_looks, pump_bad, pump_last_look, pump_longest;

static uint32_t pump_look(const uint8_t *out, uint32_t left)         /* returns how many bytes of out the chip took */
{
    uint8_t tx[8], rx[8];
    uint32_t there, inside, k = 0, t;
    link_pace();
    t = link_us();
    if (pump_looks++ && t - pump_last_look > pump_longest) pump_longest = t - pump_last_look;
    pump_last_look = t;
    memset(tx, 0, sizeof tx);
    tx[0] = 0x03;
    link_xfer(tx, rx, 5);
    there = rx[4] & 7u;
    inside = rx[4] >> 4 & 7u;
    if (there > 4 || inside > 4) { pump_bad++; return 0; }
    if (there) {
        tx[0] = 0x21;
        link_xfer(tx, rx, 1 + (int)there);
        t = link_us();
        for (uint32_t j = 0; j < there && pump_n < PUMP_MAX; j++) { pump_got[pump_n] = rx[1 + j]; pump_at[pump_n++] = t; }
    }
    if (left && inside < 4) {
        k = 4 - inside < left ? 4 - inside : left;
        tx[0] = 0x20;
        memcpy(tx + 1, out, k);
        link_xfer(tx, rx, 1 + (int)k);
    }
    return k;
}

static void pump_hex(FILE *log, uint32_t from, uint32_t to)
{
    if (from == to) fputc('-', log);
    for (; from < to; from++) fprintf(log, "%02x", pump_got[from]);
    fputc('\n', log);
}

static int pump_digit(char c) { return c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1; }

/* returns the number of E lines */
static int pump_run(const char *text, FILE *log)
{
    static uint8_t out[1 << 16];
    uint32_t limit = 1000000u, line = 0;
    int errors = 0;
    while (*text) {
        const char *s = text, *e = strchr(text, '\n');
        char what;
        line++;
        text = e ? e + 1 : text + strlen(text);
        while (*s == ' ' || *s == '\t' || *s == '\r') s++;
        what = *s;
        if (what == 0 || what == '\n' || what == '#') continue;
        s++;
        while (*s == ' ' || *s == '\t') s++;
        if (what == 'S') {
            uint32_t n = 0, given = 0, t0 = link_us();
            int h, l;
            for (; n < sizeof out && (h = pump_digit(s[0])) >= 0 && (l = pump_digit(s[1])) >= 0; s += 2) out[n++] = (uint8_t)(h << 4 | l);
            if (!n || (*s != 0 && *s != '\n' && *s != '\r' && *s != ' ')) { fprintf(log, "E %u line %u: S wants an even number of hex digits\n", link_us(), line); errors++; continue; }
            while (given < n && link_us() - t0 < PUMP_STUCK_US && link_after_end() < PUMP_HARD_US) {
                uint32_t k = pump_look(out + given, n - given);
                if (k) t0 = link_us();
                given += k;
            }
            if (given < n) { fprintf(log, "E %u line %u: the chip took %u of %u bytes\n", link_us(), line, given, n); errors++; }
            else fprintf(log, "S %u %u\n", link_us(), n);
        } else if (what == 'R' || what == 'W' || what == 'L') {
            char *end;
            uint32_t v = (uint32_t)strtoul(s, &end, 10), t0 = link_us();
            if (end == s) { fprintf(log, "E %u line %u: %c wants a number\n", link_us(), line, what); errors++; continue; }
            if (what == 'L') limit = v * 1000u;
            else if (what == 'W') while (link_us() - t0 < v * 1000u && link_after_end() < PUMP_HARD_US) pump_look(0, 0);
            else {
                while (pump_n - pump_taken < v && link_us() - t0 < limit && link_after_end() < PUMP_HARD_US) pump_look(0, 0);
                if (pump_n - pump_taken >= v) {
                    fprintf(log, "R %u ", v ? pump_at[pump_taken + v - 1] : link_us());
                    pump_hex(log, pump_taken, pump_taken + v);
                    pump_taken += v;
                } else {
                    fprintf(log, "T %u ", link_us());
                    pump_hex(log, pump_taken, pump_n);
                    pump_taken = pump_n;
                }
            }
        } else { fprintf(log, "E %u line %u: unknown step\n", link_us(), line); errors++; }
        fflush(log);
    }
    while (link_after_end() < PUMP_TAIL_US) pump_look(0, 0);
    if (pump_n > pump_taken) { fprintf(log, "Z %u ", pump_at[pump_n - 1]); pump_hex(log, pump_taken, pump_n); }
    fflush(log);
    return errors;
}
#endif
