# 하드닝 run 에서 SRAM 핀 buffer 의 출력 net 이 RSZ_DONT_TOUCH_RX 로 모두 don't touch 가 되었는지 세는 검사
"""Check that every SRAM pin buffer output net of a hardening run was set don't touch.

The pin buffers are the (* keep *) cells u_ab, u_bab, u_dinb, u_bdinb, u_menb, u_web, u_benb,
u_bmenb, u_bwenb, u_brenb of the SRAM wrappers (PE_DLY_CELLS). Their output nets must match
RSZ_DONT_TOUCH_RX (config.json), a name rule, so that no resizer step removes the buffer in
front of a macro input pin. This reads the synthesized netlist of the run (the X net of each
pin buffer) and the first resizer log that lists the don't-touch matches, and reports the
buffers whose net was not matched.

Usage: tools/dont_touch_check.py <run dir, e.g. runs/wokwi>
Exit 0 when every pin buffer net matched and there is at least one, 1 otherwise.
"""
import glob
import os
import re
import sys

BUF = re.compile(r"^\s*(sg13cmos5l_buf_\d+)\s+(\S+)\s*\(")
NAMES = re.compile(r"\.u_(ab|bab|dinb|bdinb|menb|web|benb|bmenb|bwenb|brenb)(\s*\[\d+\])?$|"
                   r"\.g_\w+\[\d+\]\.u_(ab|bab|dinb|bdinb|menb|web|benb|bmenb|bwenb|brenb)$")


def norm(name):
    """Netlist or OpenROAD log name -> one form: no escapes, no spaces."""
    return name.replace("\\", "").replace(" ", "")


def main():
    run = sys.argv[1]
    nl = sorted(glob.glob(os.path.join(run, "*-yosys-synthesis", "*.nl.v")))
    logs = sorted(glob.glob(os.path.join(run, "*-openroad-*", "*.log")))
    if not nl:
        print(f"dont_touch_check: no synthesized netlist under {run}")
        return 1
    text = open(nl[-1], encoding="utf8").read()
    bufs = {}                                   # instance -> X net
    for m in re.finditer(r"(sg13cmos5l_buf_\d+)\s+(\S+(?:\s\[\d+\])?)\s*\((.*?)\);", text, re.S):
        inst = norm(m.group(2))
        if not NAMES.search(inst):
            continue
        x = re.search(r"\.X\(([^)]*)\)", m.group(3))
        if x:
            bufs[inst] = norm(x.group(1))
    matched, src = set(), None
    for lg in logs:
        nets = re.findall(r"^\[INFO\] Net '([^']+)' matched don't touch", open(lg, encoding="utf8", errors="replace").read(), re.M)
        if nets:
            matched, src = {norm(n) for n in nets}, lg
            break
    missing = sorted(i for i, n in bufs.items() if n not in matched)
    print(f"dont_touch_check: {len(bufs)} SRAM pin buffers in {os.path.relpath(nl[-1], run)}, "
          f"{len(bufs) - len(missing)} output nets matched in {os.path.relpath(src, run) if src else 'no resizer log'}")
    for i in missing[:20]:
        print(f"  not matched: {i} -> {bufs[i]}")
    return 0 if bufs and not missing else 1


if __name__ == "__main__":
    sys.exit(main())
