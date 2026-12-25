# tools/heldout.py 를 쓰지 않고 docstring 만 보고 heldout-v1 규칙을 다시 짠 독립 구현(seed 해석 두 가지, 섞는 방향 두 가지를 모두 출력)
import hashlib, itertools, sys, json
ids = [l.split("\t")[0] for l in open(sys.argv[1]) if l.strip() and not l.startswith("#")][1:]
lst, rnd, rand, k = hashlib.sha256(open(sys.argv[1], "rb").read()).hexdigest(), int(sys.argv[2]), sys.argv[3].lower(), int(sys.argv[4])
seed_hex = hashlib.sha256(f"heldout-v1|{lst}|{rnd}|{rand}".encode()).hexdigest()
def words(seed_bytes):
    for c in itertools.count():
        b = hashlib.sha256(seed_bytes + c.to_bytes(8, "big")).digest()
        for i in range(0, 32, 8):
            yield int.from_bytes(b[i:i + 8], "big")
def pick(seed_bytes, forward):
    a, w, out = list(ids), words(seed_bytes), []
    n = len(a)
    for i in range(k):
        m = n - i
        lim = 2**64 - (2**64 % m)
        x = next(w)
        while x >= lim:
            x = next(w)
        j = x % m
        if forward:
            a[i], a[i + j] = a[i + j], a[i]; out.append(a[i])
        else:
            t = m - 1; a[t], a[j] = a[j], a[t]; out.append(a[t])
    return out
for name, sb in (("seed=hex text", seed_hex.encode()), ("seed=raw 32 bytes", bytes.fromhex(seed_hex))):
    for fw in (True, False):
        print(f"{name:18s} {'forward' if fw else 'backward'}: {' '.join(pick(sb, fw))}")
