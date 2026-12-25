// 보드 PS 에서 pe_demo_axi 의 SPI 엔진으로 USB 패킷을 칩 FIFO 에 늦지 않게 넣는 호스트 도구
// The firmware (usb_ls.pe, usb_ls_h.pe) reads each packet byte at its byte boundary and
// stalls when the FIFO (4 bytes) is empty. On this board one SPI byte costs about 128
// clocks with the MMIO overhead (64 clocks of SCK at clk/8), so the poll-and-burst host of
// docs/usb_ls.md (5-byte STATUS, then the free slots) falls behind on long packets.
// Default (paced): the host knows the bit stream, so it computes when the chip takes each
// byte (J 40 clocks, then SYNC and the bytes LSB first with bit stuffing, 50/3 clocks per
// bit) and writes byte k when the chip takes byte k-3: three bytes of margin against a
// stall (byte k is not due yet; a Linux scheduling delay used up a two-byte margin once on
// the board) and at most three bytes in the 4-deep FIFO (byte k-3 is being taken). The
// first burst is L and the first three bytes. USB_FEED_POLL=1 selects the poll-and-burst host.
// usage: usb_feed <spi_half> <seconds> <period_ms> <hex bytes of the packet ...>
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>

#define BASE       0xA0000000u
#define R_CTRL     0            /* word offsets */
#define R_SPI      1
#define R_TICK     4
#define CTRL_CS_N  0x100u
#define CMD_STATUS 0x03
#define CMD_FIFO_W 0x20
#define FIFO_DEPTH 4
#define J_CLK      40.0
#define BIT_CLK    (100.0 / 3.0)

static volatile uint32_t *reg;
static uint32_t ctrl;
static uint32_t byte_clk;
static uint32_t last_tick;      /* TICK when the last SPI byte finished */

static void spi_byte(uint8_t b, uint8_t *rx)
{
    uint32_t t0 = reg[R_TICK], v;
    reg[R_SPI] = b;
    __sync_synchronize();
    /* the busy bit is valid only once the posted write has landed: wait one byte time too */
    do {
        v = reg[R_SPI];
        last_tick = reg[R_TICK];
    } while ((v & 0x100u) || (uint32_t)(last_tick - t0) < byte_clk);
    if (rx)
        *rx = (uint8_t)v;
}

/* one transaction; land[i] = TICK when byte i finished (may be NULL) */
static void xfer(const uint8_t *tx, int n, uint8_t *rx, uint32_t *land)
{
    reg[R_CTRL] = ctrl & ~CTRL_CS_N;
    __sync_synchronize();
    for (int i = 0; i < n; i++) {
        spi_byte(tx[i], rx ? rx + i : NULL);
        if (land)
            land[i] = last_tick;
    }
    reg[R_CTRL] = ctrl | CTRL_CS_N;
    __sync_synchronize();
}

static double now(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec + ts.tv_nsec * 1e-9;
}

/* bits sent before byte k starts (SYNC included, stuffed bits included) */
static void boundaries(const uint8_t *pkt, int len, double *start)
{
    int bits = 0, ones = 0;
    for (int i = 0; i < 8; i++) {           /* SYNC 0000_0001 */
        int b = i == 7;
        bits++;
        ones = b ? ones + 1 : 0;
    }
    for (int k = 0; k < len; k++) {
        start[k] = bits;
        for (int i = 0; i < 8; i++) {
            int b = (pkt[k] >> i) & 1;
            bits++;
            ones = b ? ones + 1 : 0;
            if (ones == 6) {
                bits++;                     /* stuffed 0 */
                ones = 0;
            }
        }
    }
}

static int send_paced(const uint8_t *data, int n)
{
    const uint8_t *pkt = data + 1;
    int len = n - 1, first = n < 4 ? n : 4;
    double start[64];
    uint8_t buf[1 + FIFO_DEPTH];
    uint32_t land[1 + FIFO_DEPTH];
    boundaries(pkt, len, start);
    buf[0] = CMD_FIFO_W;
    memcpy(buf + 1, data, first);
    xfer(buf, first + 1, NULL, land);
    uint32_t t_l = land[1];                 /* L in the FIFO: the idle loop takes it */
    int late = 0;
    int k = first - 1;
    while (k < len) {
        /* byte j may go once the chip takes byte j-3; when the host is behind, every byte
           already allowed goes in one transaction so the command byte is paid once */
        uint32_t due = t_l + (uint32_t)(J_CLK + BIT_CLK * start[k - 3]);
        if ((int32_t)(due - 2 * byte_clk - reg[R_TICK]) < 0)
            late++;
        while ((int32_t)(due - 2 * byte_clk - reg[R_TICK]) > 0)
            ;
        uint32_t now_t = reg[R_TICK] + 2 * byte_clk;
        int m = 1;
        while (k + m < len && m < 3 &&
               (int32_t)(now_t - (t_l + (uint32_t)(J_CLK + BIT_CLK * start[k + m - 3]))) >= 0)
            m++;
        uint8_t w[4] = {CMD_FIFO_W};
        memcpy(w + 1, pkt + k, m);
        xfer(w, m + 1, NULL, NULL);
        k += m;
    }
    return late;
}

static int send_poll(const uint8_t *data, int n, long *polls_full)
{
    int i = 0, polls = 0;
    while (i < n) {
        uint8_t st[5] = {CMD_STATUS, 0, 0, 0, 0}, rx[5];
        xfer(st, 5, rx, NULL);
        int room = FIFO_DEPTH - ((rx[4] >> 4) & 7);
        if (room <= 0) {
            (*polls_full)++;
            if (++polls > 200000)
                return -1;
            continue;
        }
        int k = room < n - i ? room : n - i;
        uint8_t buf[1 + FIFO_DEPTH];
        buf[0] = CMD_FIFO_W;
        memcpy(buf + 1, data + i, k);
        xfer(buf, k + 1, NULL, NULL);
        i += k;
    }
    return 0;
}

int main(int argc, char **argv)
{
    if (argc < 5) {
        fprintf(stderr, "usage: usb_feed <spi_half> <seconds> <period_ms> <hex bytes>\n");
        return 2;
    }
    uint32_t half = strtoul(argv[1], NULL, 0) & 0xF;
    double secs = atof(argv[2]);
    int period_us = (int)(atof(argv[3]) * 1000);
    int poll = getenv("USB_FEED_POLL") != NULL;
    uint8_t data[64];
    int n = 0;
    data[n++] = (uint8_t)(argc - 4);                    /* L */
    for (int i = 4; i < argc && n < 64; i++)
        data[n++] = (uint8_t)strtoul(argv[i], NULL, 16);

    int fd = open("/dev/mem", O_RDWR | O_SYNC);
    if (fd < 0) { perror("/dev/mem"); return 1; }
    reg = mmap(NULL, 0x1000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, BASE);
    if (reg == MAP_FAILED) { perror("mmap"); return 1; }

    uint32_t ctrl0 = reg[R_CTRL];
    ctrl = (ctrl0 & ~(0xFu << 11)) | (half << 11) | CTRL_CS_N;
    reg[R_CTRL] = ctrl;
    byte_clk = 16 * ((half ? half : 7) + 1) + 8;

    long packets = 0, polls_full = 0, late = 0;
    double t_end = now() + secs;
    while (now() < t_end) {
        if (poll) {
            if (send_poll(data, n, &polls_full) < 0) {
                fprintf(stderr, "FIFO stays full\n");
                reg[R_CTRL] = ctrl0;
                return 3;
            }
        } else {
            late += send_paced(data, n);
        }
        packets++;
        usleep(period_us);
    }
    reg[R_CTRL] = ctrl0;
    printf("usb_feed %s: %ld packets of L=%d, %s %ld, spi half %u\n", poll ? "poll" : "paced",
           packets, n - 1, poll ? "full polls" : "writes started after k-3 (3-byte margin left)", poll ? polls_full : late, half);
    return 0;
}
