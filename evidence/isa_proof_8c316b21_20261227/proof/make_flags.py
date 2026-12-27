# 명령마다 Z 와 C 에 무슨 일이 생기는지의 표를 만들고, "그대로 둔다"고 적은 칸을 풀이기의 답과 맞춰 보는 스크립트
"""Usage: make_flags.py MODEL.v cover.log OUT.tsv     (cover.log: from flags_cover.sv)
Checked: every one of the 102 forms stands in exactly one row; "kept" stands exactly where the solver proved that the
flag never changes; every other rule stands where it found a state in which the flag does change."""
import re
import sys

K = "kept"
ZERO = "1 if the result is 0"
ROWS = [
    # instructions as the manual writes them, forms of the model, Z, C
    ("`nop halt twait twait.t twait.f tgeth tgetl tset tsetr tpre`", "nop halt twait twait_t twait_f tgeth tgetl tset tsetr tpre", K, K),
    ("`tfn tfk tfm`, `evs evc`", "tfn tfk tfm evs evc", K, K),
    ("`ldi`, `djnz`, `jmp jz jnz jc jnc call ret jtab ljmp lcall`", "ldi djnz jmp jz jnz jc jnc call ret jtab ljmp lcall", K, K),
    ("`low high rel shout wrp woe` (`.h` too), `rdp gpo gpi`",
     "low high rel shout wrp woe low_h high_h rel_h shout_h wrp_h woe_h rdp gpo gpi", K, K),
    ("`ld st ldx stx`, `dlyw dlyr dlyr.cal pelper`", "ld_a ld_r st_a st_r ldx stx dlyw dlyr dlyr_cal pelper", K, K),
    ("`crc crcset crcpoly crcgh crcgl`", "crc crc_lsb crcset crcpoly crcgh crcgl", K, K),
    ("`plaunch plaunchr pelsel`, `capon capoff`, `rxarm txframe rxbytes`",
     "plaunch plaunchr pelsel capon capoff rxarm txframe rxbytes", K, K),
    ("words that do nothing", "nothing", K, K),
    ("`add addi adc`", "add addi adc", ZERO, "carry out"),
    ("`sub cmp cmpi sbc cpc`", "sub cmp cmpi sbc cpc", ZERO, "borrow (1: the unsigned result is below 0)"),
    ("`shl shr rlc rrc`", "shl shr rlc rrc", ZERO, "the bit shifted out"),
    ("`mov and or xor test`", "mov and or xor test", ZERO, K),
    ("`mov and or xor` with bit 4, `par`", "mov_p and_p or_p xor_p par", ZERO, "parity of the result (1: an odd number of ones)"),
    ("`shin`", "shin", "1 if the pin is low", K),
    ("`rxb txb rxp txp`", "rxb txb rxp txp", "0 when the byte moves; `.nb`: 1 if the FIFO is empty (`rxb rxp`) or full (`txb txp`)", K),
    ("`waitp waitm waite`", "waitp waitm waite", "with `.to`: 0 on a match, 1 on a timeout; without `.to` kept", K),
    ("`waitp2`", "waitp2", "as `waitp`", "1 if the second pin is at its level as the wait ends, else 0 (0 on a timeout)"),
    ("`rxwait`", "rxwait", "0 if a good frame is in the buffer, else 1; 1 for the hart that does not own the Protocol Block", K),
    ("`twait.f.nb`", "twait_fn", "1 if the generator runs and no tick was pending, else 0 (0 with a stopped generator)", K),
    ("`pbread pbwrite`", "pbread pbwrite",
     "0 when the access completes; `.nb`: 1 if it would stall. For the hart that is not the owner: `.nb` 1, plain form kept", K),
]
model, log, out = sys.argv[1:4]
num = {f[2:].lower(): int(n) for f, n in re.findall(r"\b(F_[A-Z0-9_]+)\s*=\s*7'd(\d+)", open(model).read()) if int(n)}
text = open(log).read()
hit = {k: set(int(n) for n in re.findall(r"\bReached cover statement in step 0 at flags_cover: form_\[(\d+)\]\.u\.C_" + k + r"\b", text))
       for k in ("any", "z", "c")}
miss = {k: set(int(n) for n in re.findall(r"Unreached cover statement at flags_cover: form_\[(\d+)\]\.u\.C_" + k + r"\b", text))
        for k in ("any", "z", "c")}
everything = set(num.values())
assert len(everything) == 102 and hit["any"] == everything, (len(everything), len(hit["any"]))
for k in ("z", "c"):
    assert hit[k] | miss[k] == everything and not hit[k] & miss[k], k
forms = [f for r in ROWS for f in r[1].split()]
assert sorted(forms) == sorted(num), set(num) ^ set(forms)
bad = [f"{f} {k}" for r in ROWS for f in r[1].split() for k, rule in (("z", r[2]), ("c", r[3])) if (rule == K) != (num[f] in miss[k])]
with open(out, "w") as fd:
    fd.write("instructions\tZ\tC\tforms of the model\n")
    fd.writelines("\t".join((r[0], r[2], r[3], r[1])) + "\n" for r in ROWS)
print(f"FLAGS {'PASS' if not bad else 'FAIL'}: 102 forms in {len(ROWS)} rows, Z kept by {len(miss['z'])}, C kept by {len(miss['c'])}, wrong {bad}")
sys.exit(bool(bad))
