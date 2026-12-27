// 보드의 ARM 프로세서에서 도는 칩 뒤의 컴퓨터: computer.txt 의 단계(pump_core.h)를 FPGA 레지스터의 SPI 로 칩과 주고받고 시각을 적는 프로그램
/*
 * usage: pump <computer.txt> <log> <start file> <end file> <limit s> [<register file, default /dev/mem>]
 * Run by inv_board.py as root after the chip's program is running. It waits for the start file, does the steps, and after the
 * script keeps looking at the chip until 200 ms after the end file has appeared (the partner has ended) or the limit is over.
 * Nobody else may use the chip's host link meanwhile. Prints one line PUMP at the end.
 *
 * SPI at clk/8 (6.25 MHz) through the AXI block (rtl/pe_demo_axi.v), a look every 20 us. SCHED_FIFO on the last CPU, memory locked; once
 * every ms it sleeps 80 us, so that it stays below the 95 % that Linux gives real-time tasks, and looks for the end file.
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <sched.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define BASE      0xA0000000u
#define R_CTRL    0                                  /* word offsets */
#define R_SPI     1
#define R_ID      3
#define R_TICK    4
#define CTRL_CS_N 0x100u
#define SPI_HALF  3u                                 /* half period - 1 in clocks: clk/8 */
#define BYTE_CLK  (16u * (SPI_HALF + 1u) + 8u)       /* a byte, in TICKs of 20 ns, before its result is taken */
#define ID_VALUE  0x50E0DE01u

#define PUMP_TAIL_US 200000u
#define PUMP_HARD_US 1000000u
static void link_xfer(const uint8_t *tx, uint8_t *rx, int n);
static uint32_t link_us(void);
static void link_pace(void);
static uint32_t link_after_end(void);
#include "pump_core.h"

static volatile uint32_t *reg;
static uint32_t ctrl;
static uint64_t t_start, t_next, t_slot, t_end, limit_ns;
static const char *end_file;

static uint64_t ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * 1000000000u + (uint64_t)t.tv_nsec;
}

static void link_xfer(const uint8_t *tx, uint8_t *rx, int n)
{
    reg[R_CTRL] = ctrl & ~CTRL_CS_N;
    __sync_synchronize();
    for (int k = 0; k < n; k++) {
        uint32_t t0 = reg[R_TICK], v;
        reg[R_SPI] = tx[k];
        __sync_synchronize();                        /* a read can overtake the posted write: the result counts after a byte time */
        do v = reg[R_SPI]; while ((v & 0x100u) || reg[R_TICK] - t0 < BYTE_CLK);
        rx[k] = (uint8_t)v;
    }
    reg[R_CTRL] = ctrl | CTRL_CS_N;
    __sync_synchronize();
}

static uint32_t link_us(void) { return (uint32_t)((ns() - t_start) / 1000u); }
static uint32_t link_after_end(void) { return t_end ? (uint32_t)((ns() - t_end) / 1000u) : 0; }

static void link_pace(void)
{
    uint64_t t = ns();
    if (t - t_slot > 1000000u) {
        struct timespec s = { 0, 80000 };
        if (!t_end && (access(end_file, F_OK) == 0 || t - t_start > limit_ns)) t_end = t;
        nanosleep(&s, 0);
        t_slot = t = ns();
    }
    while (t < t_next) t = ns();
    t_next = t + 20000u;
}

int main(int argc, char **argv)
{
    static char text[4u << 20];
    if (argc < 6 || argc > 7) { fprintf(stderr, "usage: pump <computer.txt> <log> <start file> <end file> <limit s> [<registers>]\n"); return 2; }
    FILE *f = fopen(argv[1], "r"), *log = fopen(argv[2], "w");
    if (!f || !log) { perror("pump: file"); return 2; }
    size_t n = fread(text, 1, sizeof text - 1, f);
    fclose(f);
    if (n == sizeof text - 1) { fprintf(stderr, "pump: script too long\n"); return 2; }
    end_file = argv[4];
    limit_ns = strtoull(argv[5], 0, 10) * 1000000000u;

    int real = argc == 6, fd = open(real ? "/dev/mem" : argv[6], O_RDWR | O_SYNC);
    if (fd < 0) { perror("pump: registers"); return 1; }
    reg = mmap(0, 0x1000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, real ? BASE : 0);
    if (reg == MAP_FAILED) { perror("pump: mmap"); return 1; }
    if (reg[R_ID] != ID_VALUE) { fprintf(stderr, "pump: AXI ID 0x%08X, not 0x%08X: is the demo bit loaded?\n", reg[R_ID], ID_VALUE); return 1; }
    uint32_t ctrl0 = reg[R_CTRL];
    ctrl = (ctrl0 & ~(0xFu << 11)) | SPI_HALF << 11 | CTRL_CS_N;
    reg[R_CTRL] = ctrl;
    __sync_synchronize();

    int cpu = (int)sysconf(_SC_NPROCESSORS_ONLN) - 1, rt = 0;
    cpu_set_t set;
    CPU_ZERO(&set); CPU_SET(cpu > 0 ? cpu : 0, &set);
    sched_setaffinity(0, sizeof set, &set);
    /* the group of a login has no real-time share on this kernel (CONFIG_RT_GROUP_SCHED). So this process, and no other, moves to the
     * root group first; that ends with it. Without it the program goes on as it is, and real_time=0 tells it */
    char me[16];
    int len = snprintf(me, sizeof me, "%d\n", (int)getpid()), group = open("/sys/fs/cgroup/cpu,cpuacct/tasks", O_WRONLY);
    if (group < 0 || write(group, me, (size_t)len) != len) fprintf(stderr, "pump: not in the root group (%s)\n", strerror(errno));
    if (group >= 0) close(group);
    struct sched_param p = { .sched_priority = 50 };
    if (sched_setscheduler(0, SCHED_FIFO, &p) == 0) rt = 1; else fprintf(stderr, "pump: no real-time priority (%s)\n", strerror(errno));
    if (mlockall(MCL_CURRENT | MCL_FUTURE)) fprintf(stderr, "pump: memory not locked (%s)\n", strerror(errno));

    uint64_t t_wait = ns();
    while (access(argv[3], F_OK)) {
        struct timespec s = { 0, 200000 };
        if (ns() - t_wait > limit_ns || access(end_file, F_OK) == 0) { reg[R_CTRL] = ctrl0; fprintf(stderr, "pump: no start\n"); return 3; }
        nanosleep(&s, 0);
    }
    t_start = t_next = t_slot = ns();
    int errors = pump_run(text, log);
    double secs = (double)(ns() - t_start) / 1e9;
    fclose(log);
    reg[R_CTRL] = ctrl0;
    __sync_synchronize();
    printf("PUMP looks=%u per_s=%.0f longest_pause_us=%u bytes_from_chip=%u script_errors=%d bad_status=%u real_time=%d end=%s seconds=%.3f\n",
           pump_looks, pump_looks / secs, pump_longest, pump_n, errors, pump_bad, rt, access(end_file, F_OK) ? "limit" : "file", secs);
    return 0;
}
