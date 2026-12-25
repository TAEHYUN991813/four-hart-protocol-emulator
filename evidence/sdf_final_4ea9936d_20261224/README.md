# sdf_final_4ea9936d_20261224

The SDF files of the three signoff corners of the v4 final layout (netlist MD5 4ea9936d), the files read by the SDF gate-level runs of that netlist (`gl_sdf_test_4ea9936d_20261224`, `gl_sdf_rest_4ea9936d_20261224`, `sdf_tap_4ea9936d_20261224`), so that those runs can be repeated from a clone. This is the v4 counterpart of `sdf_final_a00336ae_20261221`; it holds no simulation result.

## Contents

- `nom_fast_1p32V_m40C/`, `nom_typ_1p20V_25C/`, `nom_slow_1p08V_125C/`: `tt_um_taehyun9999_protocol_emulator__<corner>.sdf.gz`, made with `gzip -9n` from `runs/wokwi/final/sdf/<corner>/` of the local v4 hardening run (work tree `07_WT/v4_harden_20261223`, tree commit `9cae4381`, `src/` `8c316b21`). That run folder is outside `GATE/v3v4_20261222/sdf_v4`; the files were read from it, not changed.
- `source.md5`: MD5 of the three unpacked SDF files and of the run's final netlist (`nl/`, MD5 `4ea9936daf2a317227903dccd9ae67ff`).
- `physical_v4_artifacts.md5`: a copy of `GATE/v3v4_20261222/physical_v4/artifacts.md5`, written after the hardening run. Its lines for `sdf/*/*.sdf` and `nl/*.nl.v` have the same MD5 values as `source.md5` (fast `727e2bb1`, typ `7cf74b2c`, slow `c9ece4d7`, netlist `4ea9936d`).
- `annot_sdf.md5`: MD5 of the converted SDF (`annot.sdf`) in every staged run folder of the v4 SDF runs (`gl_stage/gl_sdf_v4_4ea9936d*`, `local_runs/gl_sdf_v4_4ea9936d_add3`). There are exactly three values, one per corner, each in 19 folders: every run of one corner read the same converted file. The conversion is described in each run's `convert.txt`.

## Check

`mkdir -p /tmp/sdf_4ea9 && cp -r nom_* /tmp/sdf_4ea9/ && gunzip -r /tmp/sdf_4ea9 && md5sum /tmp/sdf_4ea9/*/*.sdf` gives the three SDF lines of `source.md5`.
