# Use of AI tools

The competition asks entrants to describe how they used AI tools. This page separates what the repository itself shows from what only the author can state. The second part is left for the author to write and check.

## What the repository shows

Counted at commit `7466e99` (TODO(final): recount at the submitted commit with the commands below).

| Fact | Count |
|---|---|
| Commits reachable from `7466e99` | 511 |
| Commits from the Tiny Tapeout template history (2024-04-19 to 2026-10-19, by the template's contributors) | 63 |
| Commits of this project (2026-11-02 to 2026-11-12), all recorded with the author name `Claude Code` | 448 |
| Of these, with a `Co-Authored-By:` line naming a Claude model | 446 (422 `Claude Opus 5.5`, 24 `Claude Fable 5.1`) |
| Of these, without that line | 2, both merge commits |
| Commits with a `Claude-Session:` line | 446, from 2 sessions |
| Project commit subjects written in Korean | 68 of 448 |

`Claude Code` is Anthropic's coding agent. The author's git configuration sets the commit author name to `Claude Code`, so the name alone does not say who made a commit; the `Co-Authored-By:` and `Claude-Session:` lines are what record AI involvement. None of these counts says how much of a commit the author wrote or changed by hand.

Commands:

```sh
git rev-list --count HEAD
git log --format='%an' HEAD | sort | uniq -c
git log --format=%B HEAD | grep -o 'Co-Authored-By: Claude[^<]*' | sort | uniq -c
git log --format=%B HEAD | grep -c 'Claude-Session:'
git log --author='Claude Code' --format=%s HEAD | grep -cP '[\x{AC00}-\x{D7A3}]'   # subjects in Korean
```

Code that is not the author's or the AI's, for completeness: the Tiny Tapeout template (`.github/`, `test/tb.v`, parts of `info.yaml` and `test/Makefile`), the SRAM macro views in `macro/` (IHP Open PDK), and `src/pdn_cfg.tcl` (from the Loom project, Apache-2.0, credited in its header).

## What the author decided and what the AI did

TODO(author): this part must be written and checked by the author; it is not derived from the repository.

- TODO(author): the tools and models used, and for which parts (architecture, RTL, firmware, assembler, tests, formal properties, FPGA bench, physical flow, documents).
- TODO(author): the decisions the author made (for example the barrel structure with two harts, the instruction set, which protocols, the move to the SRAM program memory, what to build on the FPGA boards) and the ones proposed by the AI and accepted.
- TODO(author): what the author did by hand: board wiring and bring-up, reviewing results, reading the specifications.
- TODO(author): how AI output was checked before it was kept. The checks that exist in the repository are listed in `docs/verification.md`: planted bugs that every test and proof must catch, formal proofs, unmodified vendor IP in co-simulation, predictions written before a board run (`fpga/board/predictions/`), and the FPGA boards. Say which of these were used as gates for AI-written changes and where AI output was wrong.
- TODO(author): anything the AI was not allowed to do.
