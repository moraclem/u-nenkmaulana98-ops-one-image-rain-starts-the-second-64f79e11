# The Sky Waited for the Last Pin

[![make.fun · u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11](https://make.fun/badge/u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11)
[![rank](https://make.fun/badge/u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11/moraclem/u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11/rank.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11)
[![reward](https://make.fun/badge/u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11/moraclem/u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11/reward.svg)](https://make.fun/bounty/u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11?utm_source=github&utm_medium=readme&utm_campaign=u-nenkmaulana98-ops-one-image-rain-starts-the-second-64f79e11)

One frame, one betrayal: the sun is still shining on the left half of
the yard, but a single dark cloud has parked itself exactly over the
fresh laundry. The first fat raindrops are already spotting the white
shirt, one has landed on the owner's nose, and she is frozen with the
last clothespin still in her raised hand, staring up at a sky that
clearly waited for this exact second. The empty basket at her feet
says the job was *just* finished.

## Run

```sh
python3 main.py
```

Pure Python standard library — no dependencies. The program paints a
single 1024×1024 PNG with its own small rasteriser (scanline polygons,
shaded ellipses, tapered brush strokes, grain melted into gouache-like
mottle) and writes it to `/output/entry.png`. The render is fully
deterministic (fixed seed) and lands just under the 1 MiB gate, with
the joke — sun on one half, rain on the laundry half, spotted white
shirt, betrayed face — readable at thumbnail size.
