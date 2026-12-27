<!-- 실선 시험의 상대 저자 셋이 실제로 연 파일을 기록에서 확인한 결과 -->
# What the three authors of the partner programs opened

Checked 2026-12-27 06:35:34 KST in the records of their sessions (every tool call and the text of every script): P1 (w1, cd, cb) 297 calls, P2 (w2, od, dp) 288 calls, P3 (ds, fd) 260 calls.

- None of them opened the programs of the chip, the circuit, the tests of these protocols, the plans with the planted mistakes or a web page.
- They opened their own folders, the shared bench folder and the output of their own runs.
- They did not open the manual of the chip either. A search of all their tool calls for the names of the 141 pages in the folder docs (instruction set, Protocol Block, edge launcher and so on), at 2026-12-27 10:59:14 KST, found none. The same search finds them in the record of an author who had the manual.
- One name of a planted mistake was seen: bug1_status_order of inv_cd, by P1, at 2026-12-27 04:14:39, in the list of runs. The judge of inv_cd was from 03:56 and its list and program from 04:11. This mistake is not used.
- P2 saw names of files in the folder of the partner programs, the build script, the hashes of the other specifications and PASS or FAIL lines of other runs. It said so itself.
- P1 ended at 06:51 (1,373 items). The check was repeated then: nothing new.
- P1 named two slips itself, and its record agrees. At 04:33 it searched all files of the notes folder for a phrase, so the notes of the two others were in the search; the output had two lines, both of its own file. At 04:29 it deleted the Python cache folders of the shared judge and list folders, which may have held cache files of the two others.
- P1 worked once more from 07:07 to 07:26 on the partner program of inv_cd: it now looks at DATA 16 times in a row after the last rise of CLK. The coordinator had asked for this because of a simulated slow wire, before any run on the board. The list and the judge stayed as they were.
- P2 worked once more from 07:55 to 08:52 on the list of inv_dp, which had asked again too early after a pair of answers (105 calls), and P3 from 09:18 to 09:56 on the partner program of inv_fd, whose clock had been too slow on the board (69 calls). The check was repeated at 10:20 KST for both: none of these calls opened a program of the chip, the circuit, the tests of the protocols or the plans with the planted mistakes. Both let the chip run in the simulation, as before; its image is loaded there by name and is not shown.
