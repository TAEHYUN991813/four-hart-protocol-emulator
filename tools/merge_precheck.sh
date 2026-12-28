#!/bin/bash
# 합치기 직전에 커밋 하나를 이력 없는 사본으로 꺼내 문서·증거 검사와 검사기 자가 시험을 모두 돌리는 스크립트
# Usage: tools/merge_precheck.sh [commit [base]]   (default HEAD; base for the privacy step: the files changed
#        between base and commit, default the merge base with v4/docs-wip-20261223; run inside the repository)
#
# A reviewer gets the repository without its history (a zip of the public repository, a shallow
# clone). The pre-commit checks run in the development repository, where git can answer every
# question about older commits, so a stale evidence/private_history_20261210/git_record.json.xz
# or a planted control that no longer applies is not seen there (2026-12-24: evidence 5 errors and
# ledger 1 problem only in such a copy; doc_controls 23 of 27 with 4 NOT APPLIED). This script
# takes `git archive <commit>` into a new folder, makes it a repository with that one commit (the
# reviewer's case), and runs there:
#   evidence_check check, evidence_check selftest, ledger_check check, ledger_check selftest,
#   readme_numbers check, doclinks, private_history_map check, sources check, doc_controls,
#   tools/merge_precheck_claims.py (the short rows of docs/claims.md against their expected last line),
#   docs/first_protocol/check.sh (the worked example: firmware passes, planted bug and a too fast clock fail; about 40 s),
#   a privacy step: the files added or changed between base and commit (inside .xz too) must not
#   hold a private network address, an e-mail address or a personal string of $PRIVACY_PATTERNS
#   (a file outside the repository; missing or empty is a FAIL); home folders of the machines that
#   ran a log stay, as in the evidence already in the repository (REDACTIONS.md)
# Each prints one line: PASS or FAIL and the tool's last line. A control that doc_controls could
# not plant (NOT APPLIED) is a miss there, so it fails this script too. When evidence_check or
# ledger_check fails, the lines that name the git record are printed, so a question the record
# does not answer is named. Exit 0 only if every check passes.
# The copy goes under $TMPDIR (set it to a disk with room; the tree is about 250 MB).
set -u
repo=$(git rev-parse --show-toplevel) || exit 2
rev=${1:-HEAD}
sha=$(git -C "$repo" rev-parse --verify "$rev^{commit}") || exit 2
work=$(mktemp -d "${TMPDIR:-/tmp}/merge_precheck_XXXXXX") || exit 2
trap 'rm -rf "$work"' EXIT
tree="$work/tree"; logs="$work/logs"; mkdir -p "$tree" "$logs"
git -C "$repo" archive "$sha" | tar -x -C "$tree" || exit 2
# -f: every file git archive gives was tracked, some match .gitignore (*.vcd, runs/); without -f they
# drop out and evidence_check reports them as ignored. So the IGNORED check always passes in this copy;
# that check is the pre-commit's, run in the development repository.
( cd "$tree" && git init -q && git add -A -f && git -c user.name=copy -c user.email=copy@localhost commit -q -m copy ) || exit 2
base=${2:-$(git -C "$repo" merge-base "$sha" v4/docs-wip-20261223 2>/dev/null)}
echo "MERGE_PRECHECK commit ${sha:0:12} single-commit copy without history; privacy step from ${base:0:12}"

fail=0
check() {   # name, pass marker, command...
    local name=$1 marker=$2; shift 2
    ( cd "$tree" && "$@" ) > "$logs/$name.log" 2>&1
    local rc=$? last
    last=$(grep -v '^\s*$' "$logs/$name.log" | tail -1 | cut -c1-200)
    if [ $rc -eq 0 ] && grep -q "$marker" "$logs/$name.log"; then
        echo "  PASS  $name: $last"
    else
        echo "  FAIL  $name (rc $rc): $last"
        fail=1
        case $name in evidence_check|ledger_check)
            grep -iE "record|history" "$logs/$name.log" | head -5 | sed 's/^/        /' | cut -c1-220;;
        esac
    fi
}
check evidence_check      "EVIDENCE_CHECK PASS"      python3 tools/evidence_check.py check
check evidence_selftest   "."                        python3 tools/evidence_check.py selftest
check ledger_check        "LEDGER_CHECK PASS"        python3 tools/ledger_check.py check
check ledger_selftest     "LEDGER_SELFTEST PASS"     python3 tools/ledger_check.py selftest
check readme_numbers      "README_NUMBERS PASS"      python3 tools/readme_numbers.py check
check doclinks            "DOCLINKS PASS"            python3 tools/doclinks.py
check private_history_map "PRIVATE_HISTORY_MAP PASS" python3 tools/private_history_map.py check
check sources             "SOURCES PASS"             python3 tools/sources.py check
check doc_controls        "DOC_CONTROLS PASS"        python3 tools/doc_controls.py
check claims_lines        "CLAIMS_LINES PASS"        python3 "$repo/tools/merge_precheck_claims.py"
check first_protocol      "FIRST_PROTOCOL PASS"      bash docs/first_protocol/check.sh
# privacy step on the files that changed since base: general rules here (private network
# addresses, an e-mail address), the personal strings from a file outside the repository named
# by $PRIVACY_PATTERNS (one extended regex per line, # comments); no file is exempt, this one neither.
# Only file names and counts are printed, never the text that matched.
gen='(^|[^0-9.])(10\.[0-9]{1,3}|192\.168|172\.(1[6-9]|2[0-9]|3[01]))\.[0-9]{1,3}\.[0-9]{1,3}([^0-9.]|$)|[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+\.[A-Za-z0-9.-]+'
pp=${PRIVACY_PATTERNS:-}
pers=""
[ -n "$pp" ] && [ -f "$pp" ] && pers=$(grep -v '^\s*#' "$pp" | grep -v '^\s*$' | paste -sd'|')
: > "$logs/privacy.log"
if [ -z "$pers" ]; then
    echo "  FAIL  privacy: personal patterns not given (set PRIVACY_PATTERNS to a non-empty file outside the repository)"; fail=1
elif [ -z "$base" ]; then
    echo "  FAIL  privacy: no base commit"; fail=1
else
    pat="$gen|$pers"
    git -C "$repo" diff --name-only --diff-filter=AM "$base" "$sha" | while read -r f; do
        p="$tree/$f"; [ -f "$p" ] || continue
        # .xz and .gz are read decompressed; '@cocotb.' (a Python decorator) is not an e-mail address, and
        # 192.168.0.2 is the documented default address of firmware/net.pe (docs/net.md), not a network of ours
        # and '<test>@v2.log', '<test>@v4.xml' (with .xz) are the file names of the x64 evidence, not e-mail addresses
        # (also '<test>@v2.add3.xml', '<test>@v2.add3.log.xz' and the key '<test>@v2.add3': the second runs of x64_add3)
        # and the commit author's address TAEHYUN9999@users.noreply.github.com, exactly that one (public as the author of the commits); other noreply addresses still count
        # and '<control>@project.v' (with any '<name>@<file>.v' or '.sv'): test/controls*.sh names a Verilog file after the control, not an e-mail address
        # and 'rise@0.000ns', 'fall@9.999ns': the clock edges of a Vivado timing report, not e-mail addresses
        # and 'ISO 11898-1:2015 <private address>': a clause number (docs/canfd.md), not an address
        # and 'UDP <private address>:9999 to 255.255.255.255:9999': the fixed packet of the chip's 10BASE-T demo program, not a network of ours
        case $f in *.xz) cat_="xz -dc";; *.gz) cat_="gzip -dc";; *) cat_="cat";; esac
        n=$($cat_ "$p" 2>/dev/null | LC_ALL=C sed -E -e 's/@cocotb\.//g' -e 's/(^|[^A-Za-z0-9._%+-])TAEHYUN9999@users\.noreply\.github\.com([^A-Za-z0-9.-]|$)/\1\2/g' -e 's/192\.168\.0\.2([^0-9]|$)/\1/g' -e 's/([a-z0-9_])@(v[24](\.add3)?\.(log|xml)(\.xz)?)([^A-Za-z0-9.-]|$)/\1_\2\6/g' -e 's/([a-z0-9_])@(v[24]\.add3)([^A-Za-z0-9.-]|$)/\1_\2\3/g' -e 's/([A-Za-z0-9_])@([A-Za-z0-9_]+\.s?v)([^A-Za-z0-9.-]|$)/\1_\2\3/g' -e 's/(rise|fall)@[0-9]+\.[0-9]+ns([^A-Za-z0-9.-]|$)/\1\2/g' -e 's/ISO 11898-1:2015 10\.4\.2\.6([^0-9.]|$)/\1/g' -e 's/UDP 192\.168\.50\.2:9999 to 255\.255\.255\.255:9999//g' | LC_ALL=C grep -aciE "$pat")
        [ "${n:-0}" -gt 0 ] && echo "$f $n" >> "$logs/privacy.log"
    done
    nf=$(git -C "$repo" diff --name-only --diff-filter=AM "$base" "$sha" | wc -l)
    if [ -s "$logs/privacy.log" ]; then
        echo "  FAIL  privacy: $(wc -l < "$logs/privacy.log") of $nf changed files have matching lines (file, lines):"; sed 's/^/        /' "$logs/privacy.log" | head -20; fail=1
    else
        echo "  PASS  privacy: 0 of $nf changed files match ($(echo "$pers" | tr '|' '\n' | wc -l) personal patterns from outside the repository)"
    fi
fi
na=$(grep -c "^NOT APPLIED" "$logs/doc_controls.log")
[ "$na" -gt 0 ] && { grep "^NOT APPLIED" "$logs/doc_controls.log" | sed 's/^/        /' | cut -c1-200; }
echo "MERGE_PRECHECK $([ $fail = 0 ] && echo PASS || echo FAIL) (commit ${sha:0:12}; doc_controls NOT APPLIED $na)"
exit $fail
