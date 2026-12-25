# What was changed in the copied files

The files here are copies of verdict files, registrations and hashes of the runs in `summary.md`. To keep private strings out of the repository, these strings were replaced in 19 copied text files (listed in `_subs.txt` as CHANGED):

| Replaced | Placeholder | Times |
|---|---|---|
| the absolute folder of the board evidence on the work machine | `<board evidence>/` | 262 |
| other absolute folders of the work machine | `<work>/` | 6 |
| the home folder on the board | `<board home>` | 11 |

The JTAG cable serial numbers, board network addresses and MAC addresses would be replaced with `<cable serial>`, `<board address>` and `<mac>`; the kept files hold none. Nothing else was changed.

The SHA-256 lists (`runs/<run>/original_files.sha256`, `negctl/original_files.sha256`, `uio_rejudge9l/original_files.sha256`) were made from the original files, before any replacement, so a copied file that was changed does not match its line there; the original stays on the work machine.

A file with an OpenTimestamps proof (`.ots`) is copied unchanged, because a change would break the proof. One such file, `uio_rejudge9l/SHA256SUMS_uio_rejudge9l.txt`, was left out at first (`LEFT_OUT` in `_subs.txt`), because it holds absolute paths. It was added on 2026-12-25, byte for byte, so that its proof can be checked here.
