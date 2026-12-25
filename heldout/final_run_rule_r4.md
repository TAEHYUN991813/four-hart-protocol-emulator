# Round 4: how the outcome is measured

Written on 2026-12-23 before any firmware session had reported. It adds to judge_rules_blind4.md and changes none of its rules.

1. The outcome of a pick is not taken from the firmware session's own runs. The coordinator runs `final_judge.sh <id>` on the last commit of that session.
2. The script exports the committed tree into a new folder, so files that were not committed do not count. It stops if src, macro, info.yaml, the tools, the common test files or a frozen test differ from the test commit.
3. The run has an empty environment except HOME, LANG and PATH. The variables that change a test (`*_FW`, `*_SIDE`, `DS1302_VCC`, `DS1302_SECOND_MS`, `X10_TICKS` and the like) are therefore not set. The environment is kept in env.txt.
4. A long module may be run one test at a time. Then every test of the module is run and all results are given.
5. The time of the first full pass is the firmware session's own time, checked against its log. If the final run differs from the session's result, both are published and the final run counts.
