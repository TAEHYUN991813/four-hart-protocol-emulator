#!/usr/bin/env python3
# v1 최종 DEF 에서 u_dly 셀(지연 사슬·mux, 손으로 놓은 1,400 셀)의 좌표를 뽑아 config.json 의 MANUAL_GLOBAL_PLACEMENTS 에 합치는 도구(P0: v2 하드닝에서 u_dly 를 v1 자리에 둠)
"""usage: udly_v1_place.py DEF CONFIG_IN CONFIG_OUT [--prefix u_dly.]

Reads the COMPONENTS of DEF (the final DEF of the v1 hardening run), keeps the instances whose
name starts with the prefix, and writes CONFIG_OUT = CONFIG_IN with those instances added to
MANUAL_GLOBAL_PLACEMENTS (location in microns, DEF orientation). Entries already in the config
are kept; an instance already there is left as it is. The file is edited as text (the config has
repeated "//" comment keys that a JSON round trip would drop): the new lines go before the closing
brace of the MANUAL_GLOBAL_PLACEMENTS object, in its one-entry-a-line style, and one "//" line
naming the source DEF goes before the object. The keys are Verilog names (DEF bus-bit
escapes removed): LibreLane's Odb.ManualGlobalPlacement escapes the bus-bit characters itself
(scripts/odbpy/reader.py escape_verilog_name) and sets each instance PLACED after global
placement and before detailed placement, so the legalizer may still move a cell; the acceptance
check (tools/p0_accept.py) measures how far each one ended up from the v1 location.
Last line: UDLY_V1_PLACE <n> instances added (<k> kept), <file>."""
import json
import re
import sys

COMP = re.compile(r"^\s*-\s+(\S+)\s+(\S+)\s+\+\s+(PLACED|FIXED)\s+\(\s*(-?\d+)\s+(-?\d+)\s*\)\s+(\S+)")


def components(path, prefix):
    units, out, inside = 1000, {}, False
    for line in open(path):
        if line.startswith("UNITS DISTANCE MICRONS"):
            units = int(line.split()[3])
        elif line.startswith("COMPONENTS"):
            inside = True
        elif line.startswith("END COMPONENTS"):
            break
        elif inside:
            m = COMP.match(line)
            if m and m.group(1).replace("\\", "").startswith(prefix):
                name = m.group(1).replace("\\", "")
                out[name] = {"location": [int(m.group(4)) / units, int(m.group(5)) / units],
                             "orientation": m.group(6), "cell": m.group(2)}
    return out


def main():
    a = sys.argv[1:]
    prefix = a[a.index("--prefix") + 1] if "--prefix" in a else "u_dly."
    a = [x for i, x in enumerate(a) if x != "--prefix" and (i == 0 or a[i - 1] != "--prefix")]
    if len(a) != 3:
        sys.exit(__doc__)
    def_path, cin, cout = a
    comps = components(def_path, prefix)
    if not comps:
        sys.exit(f"UDLY_V1_PLACE FAIL: no instance with prefix {prefix} in {def_path}")
    text = open(cin).read()
    mgp = json.loads(text).get("MANUAL_GLOBAL_PLACEMENTS") or {}   # duplicate "//" keys collapse here, the object does not
    kept = sum(1 for k in comps if k in mgp)
    lines = text.split("\n")
    start = [i for i, l in enumerate(lines) if l.strip().startswith('"MANUAL_GLOBAL_PLACEMENTS": {')]
    if len(start) != 1:
        sys.exit("UDLY_V1_PLACE FAIL: the config has no single MANUAL_GLOBAL_PLACEMENTS object line")
    i0 = start[0]
    end = next(i for i in range(i0 + 1, len(lines)) if lines[i].strip() in ("},", "}"))
    new = [f'    "{k}": {{"location": [{v["location"][0]:.2f}, {v["location"][1]:.2f}], "orientation": "{v["orientation"]}"}}'
           for k, v in sorted(comps.items()) if k not in mgp]
    if new:
        lines[end - 1] = lines[end - 1].rstrip() + ("," if not lines[end - 1].rstrip().endswith(",") else "")
        lines[end - 1] = lines[end - 1].replace("{,", "{")   # an empty object stays valid
        lines[end:end] = [l + "," for l in new[:-1]] + [new[-1]]
        note = (f'  "//": "P0 (v2): the {len(new)} cells of u_dly (delay chains and their muxes) are placed where the '
                f'final DEF of the v1 hardening run put them ({def_path.split("/07_WT/")[-1]}), added by tools/udly_v1_place.py; '
                f'Odb.ManualGlobalPlacement sets them PLACED before detailed placement, tools/p0_accept.py measures how far they moved.",')
        lines.insert(i0, note)
    out = "\n".join(lines)
    json.loads(out)   # still JSON
    with open(cout, "w") as f:
        f.write(out)
    added = len(new)
    cells = {}
    for v in comps.values():
        cells[v["cell"]] = cells.get(v["cell"], 0) + 1
    print("cells: " + ", ".join(f"{c} {n}" for c, n in sorted(cells.items(), key=lambda x: -x[1])))
    print(f"UDLY_V1_PLACE {added} instances added ({kept} kept), {cout}")


if __name__ == "__main__":
    main()
