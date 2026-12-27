// 모사에서만 씀: OpenOCD 가 보는 시계를 느리게 해서, 다시 묻는 0.5 초 안에 보드에서와 비슷한 횟수가 들어가게 하는 조각 (LD_PRELOAD)
/* The simulation needs 100 to 200 ms for a try that takes 16 ms on the board. OpenOCD repeats a refused question for half a second of its own
 * clock, gettimeofday(). With SLOW_CLOCK=12 this clock runs 12 times slower. OpenOCD itself is not changed, and on the board this file is not used.
 *   gcc -O2 -shared -fPIC -o slow_clock.so slow_clock.c        SLOW_CLOCK=12 LD_PRELOAD=./slow_clock.so openocd ... */
#include <stdint.h>
#include <stdlib.h>
#include <sys/time.h>
#include <time.h>

int gettimeofday(struct timeval *restrict tv, void *restrict tz)
{
    static int64_t start;
    static int slow;
    struct timespec now;
    int64_t us;
    (void)tz;
    clock_gettime(CLOCK_REALTIME, &now);
    us = (int64_t)now.tv_sec * 1000000 + now.tv_nsec / 1000;
    if (!slow) {
        const char *e = getenv("SLOW_CLOCK");
        start = us;
        slow = e && atoi(e) > 0 ? atoi(e) : 1;
    }
    us = start + (us - start) / slow;
    tv->tv_sec = us / 1000000;
    tv->tv_usec = us % 1000000;
    return 0;
}
