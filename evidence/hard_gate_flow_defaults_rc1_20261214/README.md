# FLOW_DEFAULTS of tools/hard_gate.py against LibreLane 3.1.0.dev4 and 3.1.0rc1

Item 1 (`config`) of `tools/hard_gate.py` compares every key of a run's `resolved.json` that matches `CONFIG_KEYS` with `src/config.json`, and a key the config leaves out with the table `FLOW_DEFAULTS`. The table was read from LibreLane 3.1.0.dev4; the gate also accepts runs of 3.1.0rc1, the version of the final layout. This folder shows, key by key, that the table holds for both versions.

- `table.md`: the 43 keys of `FLOW_DEFAULTS`. For each version the value is the PDK's `set ::env(KEY)` in `ihp-sg13cmos5l/libs.tech/librelane/config.tcl` or `sg13cmos5l_stdcell/config.tcl` if set there (marked `pdk`), else the package default of the Classic flow and its steps (`package`). dev4: package 3.1.0.dev4, PDK `89d42ee6`; rc1: package 3.1.0rc1, PDK `e73adb40`. The last value column is `resolved.json` of the final layout's run `reh_rc1_Cp_A` (`02469ed2`, `src/` `a5e5cff8`); keys its `src/config.json` sets are shown and not judged (item 1 compares those with the config). Result: 43 keys, 0 differ.
- `defaults_table.py`: writes `table.md`; exit 1 if any value differs. Values are compared as the gate compares them (`norm`, `split_list` of `tools/hard_gate.py`).
- `controls.txt`: a copy of the run with one value changed in `resolved.json` (`DESIGN_REPAIR_MAX_CAP_PCT` 21 for 20, a key the config leaves out): `tools/hard_gate.py check` fails item 1 on that key, the unchanged run passes, and `defaults_table.py` reports the key and exits 1. The check of the run's values against the table is the gate's own item 1 for both versions; no separate check was added.

Reproduce (a venv per LibreLane version, `pip install librelane==<version>`, and the PDK at its commit):

```sh
python3 evidence/hard_gate_flow_defaults_rc1_20261214/defaults_table.py \
  dev4=<venv 3.1.0.dev4>/bin/python3,<PDK root at 89d42ee6> \
  rc1=<venv 3.1.0rc1>/bin/python3,<PDK root at e73adb40> \
  --run <run>/runs/wokwi/resolved.json --config <run>/src/config.json
```
