# 구동 세기와 기울기만 바꾼 두 핀 비트의 구성 프레임을 견주어 핀마다 그 설정이 들어 있는 워드와 비트를 뽑는 도구
"""usage: drive_bits.py <folder with base.bit and <pin>_<what>.bit> <far_index.json> > drive_bits.tsv
   base.bit: two bidirectional pins J6 and M8, LVCMOS33, DRIVE 8, SLEW SLOW. The others change one setting of one pin."""
import glob, json, os, re, struct, sys
import numpy as np
D, FAR = sys.argv[1:3]; F = json.load(open(FAR)); N = 51906
def fr(f):
    s = open(f, "rb").read(); a = s.index(struct.pack(">I", 0x50000000 | 0x49A87A)) + 4
    return np.frombuffer(s, ">u4", N * 93, a).reshape(N, 93)
B = fr(D + "/base.bit"); print("pin\tsetting\trow\tcolumn\tminor\tword\tbit\tbase\tchanged")
for f in sorted(glob.glob(D + "/[A-Z]*_*.bit")):
    pin, what = os.path.basename(f)[:-4].split("_"); A = fr(f)
    for i, w in np.argwhere(A != B):
        if F[i] is None: continue
        r, c, m = (F[i] >> 18) & 63, (F[i] >> 8) & 1023, F[i] & 255; x = int(A[i, w] ^ B[i, w])
        for b in range(32):
            if x >> b & 1: print("\t".join(map(str, (pin, what, r, c, m, w, b, int(B[i, w]) >> b & 1, int(A[i, w]) >> b & 1))))
