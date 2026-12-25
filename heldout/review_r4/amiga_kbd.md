## From the review

Rests on GATE/blind4_20261222/review/amiga_kbd_sub2.md (result review by sub2; sub3 reviewed the tests). GATE/ is kept outside the repository.

Findings of the review:
- The logs do not print the firmware name, hash or word count. The document's 80 words and 18 words, and "all passed with the same two files", could not be checked from the logs; they are confirmed only by the official run of the committed files (14 of 14). The coordinator listed this to disclose (2026-12-23 14:04 KST).
- The logs do not record which control copy ran. Controls are matched to runs only by test name, time order and failure text.
- The rule that a broken $F9 is itself treated like any other code (a counter of owed $F9, edge_lost_f9 expects two $F9) is a choice the source does not make; the source does not say what happens when $F9 breaks again. It is not contrary to the source, but the citation "(p. 359)" extends the source's rule to this case and should say so. The coordinator listed this to disclose (14:04 KST).
- "Result: pass" on the first line has no qualifier. The review suggests adding "in RTL simulation".
- Path notation: the document writes `extra/test_amiga_kbd_edge.py` and `extra/amiga_kbd_controls.py`; in the commit they are under test/ (minor). The coordinator listed this to disclose (14:04 KST).
- The rules section states that at 01:05Z the process list showed the folder name of another simulation. The session wrote that it did not open it, so the review does not treat it as a problem, but the fact that another pick's name was visible stays on record.
- No overstatement, no FAIL missing from the document, and no interpretation contrary to the source were found. All 13 planted bugs failed with the texts in the document.

Coordinator mistakes (from ASSIGN_notes.md):
- 2026-12-23 09:30 KST: the amiga_kbd test-writing session (with ds1302) read ASSIGN_r4_ADD1.md and so learned the gap in item 2 (the timer state after `.to`). The cause was that kit/PROMPT_test.md did not tell sessions not to open the assignment documents (coordinator). The amiga_kbd tests, model and documents contain none of the related words (.to, tset, twait; grep 0 hits). The test writer does not write firmware; the firmware session started fresh and did not read outside its isolated folder (read log check). The amiga_kbd tests were already finished at 09:28 KST, and the 09:30 KST notice went to the other five sessions. At 12:55 KST the coordinator recorded that the firmware session found the timer state after `.to` by itself (failures_r4_amiga_kbd.md F1), to be disclosed together with the 09:30 KST fact.
- 2026-12-23 09:18 KST, concerns all six picks: the six test-writing sessions shared one scratch folder because the coordinator did not give each its own; the ds1302 session deleted scratchpad/extra/*.py at 09:17:08, and sim.sh may have been overwritten. Each session was then given its own folder.
- Coordinator's mistake (all picks; stated by the coordinator, not in ASSIGN_notes.md): the board replay of rule 5 was left out of the plan at 12:52 KST and found at 14:55 KST; it was registered at 18:12 KST (GATE/blind4_20261222/board/PREREG_board_blind4.md, kept outside the repository).
- Board: not run at the time of writing; the board replay of rule 5 is recorded separately.
