# Figure sources

The figures of `docs/fig/` and `docs/board/` are drawn by hand in draw.io; their sources are the `.drawio` files of this folder and of [`docs/board/src/`](../../board/src). One PNG is exported with

    drawio -x -f png -s 2 -b 12 -o <png> <drawio>

(for example `drawio -x -f png -s 2 -b 12 -o docs/fig/fig01_overview.png docs/fig/src/fig01_overview.drawio`). No figure carries a number of the evidence; the numbers are in the documents and the ledger. The one exception is `fig_known_answer.drawio`: its dots and bars are the data of two board runs. [`tools/known_answer_fig.py`](../../../tools/known_answer_fig.py) draws it from the raw logs in `evidence/`, and with `--check` it compares the file here with a new drawing.
