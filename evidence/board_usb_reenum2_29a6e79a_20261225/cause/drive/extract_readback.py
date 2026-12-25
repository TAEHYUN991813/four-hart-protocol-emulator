# 0 만 든 비트를 올린 뒤의 되읽기 세 번에서 PMOD 핀 설정이 들어 있는 열(행 4, 열 192)만 뽑아 표로 만드는 도구
"""usage: extract_readback.py <rb_z1.bin> <rb_z1b.bin> <rb_z1c.bin> <far_index.json> > readback_r4c192.tsv
   The three files are the readback of the whole configuration (frames of 93 words) of this ZCU104 on 2026-12-22, after a bit with nothing in it.
   They are 19 MB each and not in the repository; their sha256 are in the table."""
import hashlib, json, sys
import numpy as np
F = json.load(open(sys.argv[4])); N = 51906
R = [np.fromfile(f, dtype=">u4")[118:118 + N * 93].reshape(N, 93) for f in sys.argv[1:4]]
for f in sys.argv[1:4]:
    print("# %s  %s" % (hashlib.sha256(open(f, "rb").read()).hexdigest(), f.split("/")[-1]))
A, O = np.bitwise_and.reduce(R), np.bitwise_or.reduce(R); idx = [i for i in range(N) if F[i] is not None and (F[i] >> 18) & 63 == 4 and (F[i] >> 8) & 1023 == 192 and (F[i] >> 24) & 7 == 0]
print("# frames of row 4, column 192: %d; frames without a single 1: %d" % (len(idx), sum(not O[i].any() for i in idx)))
print("minor\tword\tread_1_in_all_three\tread_1_in_any")
for i in idx:
    if O[i].any():
        for w in range(93):
            print("%d\t%d\t%08x\t%08x" % (F[i] & 255, w, A[i, w], O[i, w]))
