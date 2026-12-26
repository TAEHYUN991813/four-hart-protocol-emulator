#!/bin/bash
# 지어낸 프로토콜의 추첨: 정해진 시각까지 기다린 뒤 drand 값을 두 중계기에서 읽어 비교하고, 서명을 확인하고, 성질을 뽑아 기록하고 도장을 찍는 스크립트
# usage: draw6.sh <repository with heldout/invented_fast> <out folder>      last line DRAW6_PASS ... or DRAW6_FAIL ...
set -u -o pipefail; export TZ=UTC
W=$1; O=$2; J=/mnt/ext/60_CONTEST_WORK/62_JANE_STREET_ASIC_20261102; mkdir -p "$O"; O=$(realpath "$O"); cd "$W" || exit 9; C=heldout/invented_fast/commitment.json
log() { echo "$(date -u +%FT%TZ) $*" | tee -a "$O/draw.log"; }
( cd heldout/invented_fast && LC_ALL=C sha256sum -c --quiet SHA256SUMS ) || { log "DRAW6_FAIL the registered files changed"; exit 2; }
read -r CH R T < <(python3 -c "import json;c=json.load(open('$C'));b=c['beacon'];print(b['chain_hash'],c['round'],b['genesis_time']+(c['round']-1)*b['period'])")
log "commitment sha256 $(sha256sum $C | cut -c1-16) round $R at $(date -u -d @$T +%FT%TZ)"
while [ "$(date +%s)" -lt $((T + 20)) ]; do sleep 15; done
for i in $(seq 1 40); do
  curl -fsS -m 20 "https://api.drand.sh/$CH/public/$R" -o "$O/round_api.json" && curl -fsS -m 20 "https://drand.cloudflare.com/$CH/public/$R" -o "$O/round_cf.json" && break; sleep 30; done
curl -fsS -m 20 "https://api.drand.sh/$CH/info" -o "$O/info_api.json"
read -r RA SA < <(python3 -c "import json;d=json.load(open('$O/round_api.json'));print(d['randomness'],d['signature'])") || { log "DRAW6_FAIL no value"; exit 3; }
read -r RB SB < <(python3 -c "import json;d=json.load(open('$O/round_cf.json'));print(d['randomness'],d['signature'])") || { log "DRAW6_FAIL no value"; exit 3; }
[ -n "$RA" ] && [ "$RA" = "$RB" ] && [ "$SA" = "$SB" ] || { log "DRAW6_FAIL relays differ"; exit 4; }
log "relays agree: randomness ${RA:0:16}"
"$J/99_KEPT_20261122/venv_bls/bin/python" tools/beacon_verify.py "$O/round_api.json" --info "$O/info_api.json" --chain-hash "$CH" --round "$R" 2>&1 | tee "$O/beacon.txt" | tail -n 1; /usr/bin/grep -q "beacon_verify: PASS" "$O/beacon.txt" || { log "DRAW6_FAIL signature"; exit 5; }
python3 heldout/invented_fast/draw_features.py draw "$C" --randomness "$RA" --signature "$SA" -o "$O/record.json" && python3 heldout/invented_fast/draw_features.py verify "$O/record.json" | tee "$O/verify.txt"; /usr/bin/grep -q "^VERIFY PASS" "$O/verify.txt" || { log "DRAW6_FAIL verify"; exit 6; }
( cd "$O" && sha256sum record.json round_api.json round_cf.json info_api.json > SHA256SUMS_draw && "$J/99_KEPT_20261122/venv_ots/bin/ots" stamp SHA256SUMS_draw 2>&1 | tail -n 1 )
log "DRAW6_PASS $(python3 -c "import json;print('; '.join(' '.join([p['id'],p['role'],p['rate'],p['code'],p['order'],p['end'],p['check'],*p['twists']]) for p in json.load(open('$O/record.json'))['protocols']))")"
