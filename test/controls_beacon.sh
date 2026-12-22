#!/bin/bash
# 저장된 drand round 6662846 값으로 beacon_verify.py 의 PASS 와 변조 대조군 FAIL 을 오프라인으로 확인하는 스크립트
# Usage: PY=<python with py_ecc> test/controls_beacon.sh     (from anywhere; no network)
# The good value and a held-out record carrying it must PASS; each control changes one thing and
# must FAIL with the named reason. A control that changes the signature or the round leaves every
# other check satisfied (the randomness is recomputed, the expected round follows), so only the BLS
# check can catch it. Without py_ecc the tool must stop with exit 3, not PASS.
set -u
HERE=$(dirname "$(realpath "$0")"); ROOT=$(realpath "$HERE/..")
PY=${PY:-python3}
E=$ROOT/evidence/heldout_rehearsal_20261123
D=$E/drand
V=$D/round_6662846_api.drand.sh.json
INFO=$D/chain_info.json
CH=8990e7a9aaed2ffed73dbd7092123d6f289930540d7651336225dc172e51b2ce
T=$(mktemp -d -t beacon_controls.XXXX)
bad=0
mk() {  # mk OUT EXPR: OUT = the good value with python EXPR applied to d
  python3 - "$V" "$T/$1" "$2" <<'EOF'
import hashlib, json, sys
d = json.load(open(sys.argv[1]))
def flip(h, i=10):
    b = bytearray(bytes.fromhex(h)); b[i] ^= 1; return b.hex()
def rerand(d):
    d["randomness"] = hashlib.sha256(bytes.fromhex(d["signature"])).hexdigest()
exec(sys.argv[3])
json.dump(d, open(sys.argv[2], "w"))
EOF
}
run() {  # run NAME WANT_RC GREP ARGS...
  local name=$1 want=$2 pat=$3; shift 3
  local out rc
  out=$("$@" 2>&1); rc=$?
  if [ "$rc" = "$want" ] && grep -q -- "$pat" <<< "$out"; then
    echo "ok    $name (exit $rc)"
  else
    echo "WRONG $name (exit $rc, wanted $want and '$pat')"; echo "$out" | sed 's/^/      /'; bad=$((bad + 1))
  fi
}
BV="$ROOT/tools/beacon_verify.py"
run "good round value" 0 "beacon_verify: PASS" $PY "$BV" "$V" --info "$INFO" --chain-hash $CH --round 6662846
for f in "$D"/round_6662846_*.json; do
  run "good value of ${f##*_6662846_}" 0 "beacon_verify: PASS" $PY "$BV" "$f" --info "$INFO" --chain-hash $CH --round 6662846
done
# a held-out record with previous_signature copied into beacon_value; heldout.py verify must ignore it
python3 - "$E/rehearsal_record_filled.json" "$V" "$T/record.json" <<'EOF'
import json, sys
r = json.load(open(sys.argv[1])); v = json.load(open(sys.argv[2]))
r["beacon_value"]["previous_signature"] = v["previous_signature"]
json.dump(r, open(sys.argv[3], "w"), indent=2)
EOF
run "good record (commitment from the record)" 0 "beacon_verify: PASS" $PY "$BV" "$T/record.json" --info "$INFO"
run "heldout.py verify accepts the added field" 0 "verify: PASS" bash -c "cd '$ROOT' && python3 tools/heldout.py verify '$T/record.json'"

mk sig.json 'd["signature"] = flip(d["signature"]); rerand(d)'
run "signature byte changed (randomness recomputed)" 1 "BLS signature does not verify" $PY "$BV" "$T/sig.json" --info "$INFO" --chain-hash $CH --round 6662846
mk sig_only.json 'd["signature"] = flip(d["signature"], 50)'
run "signature byte changed (randomness kept)" 1 "randomness is not SHA-256" $PY "$BV" "$T/sig_only.json" --info "$INFO" --chain-hash $CH --round 6662846
mk prev.json 'd["previous_signature"] = flip(d["previous_signature"])'
run "previous_signature byte changed" 1 "BLS signature does not verify" $PY "$BV" "$T/prev.json" --info "$INFO" --chain-hash $CH --round 6662846
mk round.json 'd["round"] += 1'
run "round number changed (expected round follows)" 1 "BLS signature does not verify" $PY "$BV" "$T/round.json" --info "$INFO" --chain-hash $CH --round 6662847
run "round other than the expected one" 1 "value round 6662846, expected 6662847" $PY "$BV" "$V" --info "$INFO" --chain-hash $CH --round 6662847
mk noprev.json 'del d["previous_signature"]'
run "previous_signature missing" 1 "no previous_signature" $PY "$BV" "$T/noprev.json" --info "$INFO" --chain-hash $CH --round 6662846
run "other chain hash (quicknet)" 1 "the expected chain is 52db9ba7" $PY "$BV" "$V" --info "$INFO" --chain-hash 52db9ba70e0cc0f6eaf7803dd07447a1f5477735fd3f661792ba94600c84e971 --round 6662846
python3 - "$INFO" "$T/info_pk.json" <<'EOF'
import json, sys
i = json.load(open(sys.argv[1])); b = bytearray(bytes.fromhex(i["public_key"])); b[20] ^= 1
i["public_key"] = b.hex(); json.dump(i, open(sys.argv[2], "w"))
EOF
run "public key byte changed in the info" 1 "differs from its hash field" $PY "$BV" "$V" --info "$T/info_pk.json" --chain-hash $CH --round 6662846
run "no py_ecc: exit 3, never PASS" 3 "NOT CHECKED (exit 3)" python3 -I -S "$BV" "$V" --info "$INFO" --chain-hash $CH --round 6662846
rm -rf "${T:?}"
echo "controls_beacon: $([ $bad = 0 ] && echo PASS || echo "FAIL ($bad wrong)")"
exit $((bad > 0))
