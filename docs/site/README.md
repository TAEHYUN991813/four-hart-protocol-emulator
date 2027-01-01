# The project page

[Open it](https://taehyun991813.github.io/four-hart-protocol-emulator/). The page, [index.html](index.html), says in pictures what the chip does and what was tested, and links each number to its record in this repository. It is one HTML file with its pictures and the evidence video in [`assets/`](assets); nothing is loaded from other sites.

The workflow [`site`](../../.github/workflows/site.yaml) puts it on GitHub Pages with [`tools/make_site.sh`](../../tools/make_site.sh), together with the browser demo of [`docs/demo`](../demo) and the 3D view of the layout.

The pictures are drawn in draw.io. Those made for this page have their sources in [`src/`](src); the names that end in `_n_en` are the versions for narrow screens. The picture of [listening](../../examples/by_ear) comes from there, and the others are the pictures of [`docs/fig`](../fig), whose sources are in [`docs/fig/src`](../fig/src). `demo.png` is the lower right part of the demo after a search.

The video, [evidence_video_en.mp4](assets/evidence_video_en.mp4), lasts two minutes and has subtitles and no sound. It shows one sealed trial of the [first run](../../evidence/board_known_answer_c16c4d8b_20261225/summary.md) with its real log lines, then the results of all 15,000 trials, the three buses, the drawn protocols and what is not shown yet.
