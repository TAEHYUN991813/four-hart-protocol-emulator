// NUCLEO-G474RE 에서 공개 DS1302 드라이버(arduino-ds1302, 고치지 않음)로 칩 ds1302 사본의 시각·RAM·쓰기 보호·시계 진행을 쓰고 읽어 시드와 견준 셈을 VCP 로 답하는 플래시 실행 펌웨어
/*
 * Built by build.sh with ds1302_glue.cpp and third_party/arduino-ds1302/DS1302.cpp (g474_flash.ld). VCP (LPUART1, 115200 8N1): one
 * command a line, one answer line a command, CR LF. Every DS1302 transfer is made by the driver's own code (DS1302::time,
 * writeRamBulk, readRamBulk, writeRam, readRam, writeProtect, halt, readRegister); this file picks the values and counts.
 * Pins (ds1302_glue.cpp): CE PA15 (S2 = chip P2), SCLK PA4 (S3 = chip P3), I/O PA7 (S0 = chip P0, open drain when it writes).
 * Every pin of the shared lines is analog at the start and after doff.
 * Values of round r of a seed: x = seed + r * 0x9E3779B9 (1 when that is 0), then each value from the next xorshift32 of x:
 * time = year x % 100, month 1 + x % 12, date 1 + x % 28, hour x % 24, minute x % 60, second x % 58, day 1 + x % 7 (in this
 * order), then the 31 RAM bytes (low byte of x each), then the single RAM address x % 31 and its byte.
 * Commands:
 *   dcfg                 pins on (CE and SCLK low, I/O input)                                -> D_CFG ok idr=0x..
 *   dreg <seed> <rounds> each round: write protect off (control register read back: 00 wanted); time set by the burst write and
 *                        read back by the burst read (all seven fields wanted, the second may be one later); 31 RAM bytes by
 *                        burst, read back by burst; one RAM byte by the single write, read back; write protect on (80 read
 *                        back), the single write of the inverted byte (must be refused), read back; write protect off
 *     -> D_REG rounds= wp0_bad= time_ok= time_bad= ram_ok= ram_bad_bytes= single_bad= wp1_bad= wp_leak= first_bad= last_ram=<hex>
 *   dclk <s>             the clock: halt off, time 99-12-31 23:59:50 (day 5) set by the burst write (which restarts the second,
 *                        DS1302 data sheet p.6 and ds1302.pe chain), read at 0.5 s and at s + 0.5 s by the DWT counter; then halt
 *                        on and read again 2.5 s later
 *     -> D_CLK s= at_half=<seconds after the set at 0.5 s> at_end=<at s + 0.5 s> date_end=<yy-mm-dd> halted_moved=<seconds while halted>
 *   doff                 pins analog                                                          -> D_OFF ok
 * A command that fails answers "... fail <why>". The driver has no time limits of its own; it never waits for the chip.
 */
#include "common.h"
#include "glue_regs.h"

#define G_BSRR(p) REG((p) + 0x18)

void ds_init(void);
uint8_t ds_read_reg(uint8_t reg);
void ds_write_protect(int on);
void ds_halt(int on);
void ds_time_set(const uint8_t *t);
void ds_time_get(uint8_t *t);
void ds_ram_write_bulk(const uint8_t *p, int n);
void ds_ram_read_bulk(uint8_t *p, int n);
void ds_ram_write(uint8_t a, uint8_t v);
uint8_t ds_ram_read(uint8_t a);

void glue_pin_mode(uint32_t bit, uint32_t mode) { pin_mode(GPIOA, (int)bit, mode); }
void glue_pin_od(uint32_t bit, int od) { pin_od(GPIOA, (int)bit, od); }
void glue_bsrr(uint32_t v) { G_BSRR(GPIOA) = v; }
uint32_t glue_idr(void) { return G_IDR(GPIOA); }
void glue_delay_us(uint32_t us) { uint32_t t = cyc(); while (cyc() - t < US_CYC(us)) { } }

static int on;
static uint32_t gx;

static void kv(const char *k, uint32_t v) { puts_(k); putu(v); }
static uint32_t nx(void) { gx ^= gx << 13; gx ^= gx >> 17; gx ^= gx << 5; return gx; }

static void cfg(void)
{
    bus_pins_detach();
    /* CE (PA15) and SCLK (PA4) low push-pull, low speed; I/O (PA7) input without pull; driver constructor does the same */
    G_BSRR(GPIOA) = (1u << (15 + 16)) | (1u << (4 + 16));
    pin_od(GPIOA, 15, 0); pin_od(GPIOA, 4, 0);
    pin_mode(GPIOA, 15, 1); pin_mode(GPIOA, 4, 1);
    pin_pull(GPIOA, 7, 0); pin_mode(GPIOA, 7, 0);
    glue_delay_us(20);
    ds_init();
    on = 1;
}

/* seconds from the start of the month of t (date, hour, minute, second): enough for the windows used here */
static uint32_t secs(const uint8_t *t) { return ((t[2] * 24u + t[3]) * 60u + t[4]) * 60u + t[5]; }

static void dreg(uint32_t seed, uint32_t rounds)
{
    uint32_t wp0_bad = 0, time_ok = 0, time_bad = 0, ram_ok = 0, ram_bad = 0, single_bad = 0, wp1_bad = 0, wp_leak = 0;
    uint32_t first_bad = 0xFFFFFFFFu;
    uint8_t t[7], g[7], ram[31], rd[31];
    for (uint32_t r = 0; r < rounds; r++) {
        uint32_t bad0 = wp0_bad + time_bad + ram_bad + single_bad + wp1_bad + wp_leak;
        gx = seed + r * 0x9E3779B9u;
        if (!gx) gx = 1;
        t[0] = (uint8_t)(nx() % 100u); t[1] = (uint8_t)(1u + nx() % 12u); t[2] = (uint8_t)(1u + nx() % 28u);
        t[3] = (uint8_t)(nx() % 24u); t[4] = (uint8_t)(nx() % 60u); t[5] = (uint8_t)(nx() % 58u); t[6] = (uint8_t)(1u + nx() % 7u);
        for (int k = 0; k < 31; k++) ram[k] = (uint8_t)nx();
        uint32_t a = nx() % 31u;
        uint8_t v = (uint8_t)nx();
        ds_write_protect(0);
        if (ds_read_reg(7) != 0x00u) wp0_bad++;
        ds_time_set(t);
        ds_time_get(g);
        int same = 1;
        for (int k = 0; k < 7; k++) if (k != 5 && g[k] != t[k]) same = 0;
        if (g[5] != t[5] && g[5] != t[5] + 1u) same = 0;
        if (same) time_ok++; else time_bad++;
        ds_ram_write_bulk(ram, 31);
        ds_ram_read_bulk(rd, 31);
        int rb = 0;
        for (int k = 0; k < 31; k++) rb += rd[k] != ram[k];
        if (rb) ram_bad += (uint32_t)rb; else ram_ok++;
        ds_ram_write((uint8_t)a, v);
        if (ds_ram_read((uint8_t)a) != v) single_bad++;
        ds_write_protect(1);
        if (ds_read_reg(7) != 0x80u) wp1_bad++;
        ds_ram_write((uint8_t)a, (uint8_t)~v);
        if (ds_ram_read((uint8_t)a) != v) wp_leak++;
        ds_write_protect(0);
        ram[a] = v;
        if (first_bad == 0xFFFFFFFFu && wp0_bad + time_bad + ram_bad + single_bad + wp1_bad + wp_leak != bad0) first_bad = r;
    }
    ds_ram_read_bulk(rd, 31);
    kv("D_REG rounds=", rounds); kv(" wp0_bad=", wp0_bad); kv(" time_ok=", time_ok); kv(" time_bad=", time_bad); kv(" ram_ok=", ram_ok);
    kv(" ram_bad_bytes=", ram_bad); kv(" single_bad=", single_bad); kv(" wp1_bad=", wp1_bad); kv(" wp_leak=", wp_leak);
    puts_(" first_bad="); if (first_bad == 0xFFFFFFFFu) puts_("-1"); else putu(first_bad);
    puts_(" last_ram="); for (int k = 0; k < 31; k++) puthex8(rd[k]);
    endl();
}

static void wait_ms(uint32_t ms) { for (uint32_t i = 0; i < ms; i++) glue_delay_us(1000); }

static void dclk(uint32_t s)
{
    static const uint8_t t0[7] = {99, 12, 31, 23, 59, 50, 5};
    uint8_t g[7], h[7];
    ds_write_protect(0);
    ds_halt(0);
    ds_time_set(t0);
    wait_ms(500);
    ds_time_get(g);
    uint32_t at_half = secs(g) - secs(t0);
    wait_ms(s * 1000u);
    ds_time_get(g);
    /* past midnight of 31-12-99 the clock goes to 01-01-00: date 1, a new month; count it from the date of t0 */
    uint32_t at_end = g[2] == 1 ? secs(g) + 31u * 86400u - secs(t0) : secs(g) - secs(t0);
    ds_halt(1);
    ds_time_get(h);
    wait_ms(2500);
    ds_time_get(g);
    uint32_t moved = secs(g) - secs(h);
    ds_halt(0);
    kv("D_CLK s=", s); kv(" at_half=", at_half); kv(" at_end=", at_end);
    puts_(" date_end="); puthex8((uint8_t)((h[0] / 10u) << 4 | h[0] % 10u)); puts_("-"); puthex8((uint8_t)((h[1] / 10u) << 4 | h[1] % 10u));
    puts_("-"); puthex8((uint8_t)((h[2] / 10u) << 4 | h[2] % 10u));
    kv(" halted_moved=", moved); endl();
}

int main(void)
{
    sys_init();
    puts_("D_INIT ok ds1302 driver: ce pa15, sclk pa4, io pa7, ker_hz="); putu(SYSCLK_HZ); endl();
    for (;;) {
        line_wait();
        const char *l = skip_sp(line_take()), *a = next_word(l);
        uint32_t v[2];
        if (word_is(l, "dcfg")) {
            cfg(); puts_("D_CFG ok idr=0x"); puthex(G_IDR(GPIOA), 4); endl();
        } else if (word_is(l, "dreg")) {
            if (!on) { puts_("D_REG fail no dcfg command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 16) || !parse_u(&a, &v[1], 10) || v[1] > 100000u) { puts_("D_REG fail usage: dreg <seed hex> <rounds>"); endl(); continue; }
            dreg(v[0], v[1]);
        } else if (word_is(l, "dclk")) {
            if (!on) { puts_("D_CLK fail no dcfg command before"); endl(); continue; }
            if (!parse_u(&a, &v[0], 10) || v[0] < 1u || v[0] > 25u) { puts_("D_CLK fail usage: dclk <s 1..25>"); endl(); continue; }
            dclk(v[0]);
        } else if (word_is(l, "doff")) {
            bus_pins_detach(); on = 0; puts_("D_OFF ok"); endl();
        } else { puts_("D_ERR unknown command"); endl(); }
    }
}
