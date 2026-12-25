// 보드 PS 에서 시연 플랫폼의 PADS 레지스터로 칩 uio 핀에 시각 지정 파형을 내고 실제 쓴 시각을 기록하는 도구
// stdin: lines "<clocks after start> <value byte>" (50 MHz clocks, ascending); the drive mask is
// argv[1] (hex, uio pins the host drives). stdout: "<clocks after start, read after the write> <value>
// <clocks read just before the write>" per line: the pin changed between the two readings.
// Loop mode (PADS bit 16) is kept as it is.
#include <fcntl.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/mman.h>

#define BASE   0xA0000000u
#define R_TICK 4
#define R_PADS 6

int main(int argc, char **argv)
{
    uint32_t mask = argc > 1 ? strtoul(argv[1], NULL, 16) & 0xFF : 1;
    static uint32_t at[200000], val[200000], got[200000], pre[200000];
    int n = 0;
    while (n < 200000 && scanf("%u %x", &at[n], &val[n]) == 2)
        n++;
    int fd = open("/dev/mem", O_RDWR | O_SYNC);
    if (fd < 0) { perror("/dev/mem"); return 1; }
    volatile uint32_t *reg = mmap(NULL, 0x1000, PROT_READ | PROT_WRITE, MAP_SHARED, fd, BASE);
    if (reg == MAP_FAILED) { perror("mmap"); return 1; }
    uint32_t keep = reg[R_PADS] & 0x10000u;
    uint32_t t0 = reg[R_TICK] + 5000;                 /* 100 us to settle */
    for (int i = 0; i < n; i++) {
        while ((int32_t)(t0 + at[i] - reg[R_TICK]) > 0)
            ;
        pre[i] = reg[R_TICK] - t0;
        reg[R_PADS] = keep | (mask << 8) | (val[i] & 0xFF);
        __sync_synchronize();
        (void)reg[R_PADS];          /* same register: returns only after the write landed */
        got[i] = reg[R_TICK] - t0;
    }
    for (int i = 0; i < n; i++)
        printf("%u %02x %u\n", got[i], val[i], pre[i]);
    return 0;
}
