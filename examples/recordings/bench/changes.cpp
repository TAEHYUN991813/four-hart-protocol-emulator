// 표본 바이트를 표준 입력으로 받아 선마다 변화 수와 가장 짧은 펄스를 세고, 모든 변화를 파일로 쓰는 도구
// SPDX-License-Identifier: Apache-2.0
// usage: changes BYTES_PER_SAMPLE WIRES OUTPUT     prints "changes:shortest pulse" (in samples, -1 without one) for every wire
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
typedef uint64_t u64;
int main(int, char** a) {
  size_t size = atoi(a[1]), wires = atoi(a[2]), have = 0;
  FILE* f = fopen(a[3], "wb");
  if (!f) return 1;
  std::vector<unsigned char> b(size << 20);
  std::vector<u64> n(wires), at(wires);
  std::vector<int64_t> pulse(wires, -1);
  u64 i = 0, last = 0;
  while (size_t r = fread(b.data() + have, 1, b.size() - have, stdin)) {
    have += r;
    size_t m = have / size;
    for (size_t k = 0; k < m; ++k, ++i) {
      u64 v = 0;
      memcpy(&v, &b[k * size], size);
      if (wires < 64) v &= (1ull << wires) - 1;
      if (i && v == last) continue;
      for (u64 d = i ? v ^ last : 0; d; d &= d - 1) {
        int w = __builtin_ctzll(d);
        int64_t t = i - at[w];
        if (n[w]++ && (pulse[w] < 0 || t < pulse[w])) pulse[w] = t;
        at[w] = i;
      }
      last = v;
      u64 pair[2] = {i, v};
      fwrite(pair, 8, 2, f);
    }
    have -= m * size;
    memmove(b.data(), &b[m * size], have);
  }
  for (size_t w = 0; w < wires; ++w) printf("%llu:%lld ", (unsigned long long)n[w], (long long)pulse[w]);
  return fclose(f) ? 1 : 0;
}
