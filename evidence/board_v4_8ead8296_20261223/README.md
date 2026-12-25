# What was changed in the copied files

The files here are copies of verdict files, registrations and hashes of the runs in `summary.md`, made with the same builder as the v2 record (`build_excerpt_v4.py`, outside this repository: a copy of v2's with the runs changed and two more patterns). To keep private strings out of the repository, these strings were replaced in 42 copied text files (listed in `_subs.txt` as CHANGED):

| Replaced | Placeholder | Times |
|---|---|---|
| the absolute folder of the board evidence on the work machine | `<board evidence>/` | 556 |
| other absolute folders of the work machine | `<work>/`, `<work>` | 18 |
| the home folder on the board | `<board home>` | 15 |
| the JTAG cable serial number | `<cable serial>` | 17 |
| the tools of the work folder named by a tools path (this repository has no such files) | `<board_v4 work>/tools/` | 2 |

Nothing else was changed.

The SHA-256 lists (`runs/<run>/original_files.sha256`, `registration/original_files.sha256`) were made from the original files, before any replacement, so a copied file that was changed does not match its line there.

A file with an OpenTimestamps proof (`.ots`) is copied unchanged, because a change would break the proof. Three such files, `PREREG_board_v4_ADD1.md.txt` (renamed, `ots verify -f PREREG_board_v4_ADD1.md.txt PREREG_board_v4_ADD1.md.ots`), `SHA256SUMS_board_v4.txt` and `SHA256SUMS_board_v4_r2.txt`, were left out at first (`LEFT_OUT` in `_subs.txt`), because the two lists hold absolute paths and the document names tools of the work folder. They were added on 2026-12-25, byte for byte, so that their proofs can be checked here.
