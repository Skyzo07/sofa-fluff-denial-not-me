# NOT ME.

An original editorial cartoon of a golden retriever sitting proudly in
the middle of an exploded sofa cushion, pretending nothing happened.

He sits like a statue of innocence — chest puffed, chin high, front
paws planted primly together — while cushion stuffing buries the sofa,
spills across the floor, floats in the air, sits on his head like a
toupee, sticks to his nose, and dangles from the corner of his mouth.
His eyes slide pointedly away from the evidence, his tail thumps
happily over the fluff, paw prints in the drift lead straight to him,
a cushion spring has popped clean out, and the picture frame hangs
crooked. One pristine teal pillow survives untouched beside him. His
official statement, in the speech bubble: "NOT ME."

## How it works

`main.py` is pure Python 3 standard library — no PIL, no numpy, no
third-party packages. It contains a small supersampling scanline
rasterizer (ellipses, polygons, thick polylines, arcs, alpha blending,
deterministic fluff drifts, hand-drawn stroke lettering) that renders
the scene at 2048x2048, box-downsamples it to 1024x1024 with a gentle
vignette, and encodes the PNG with `zlib`.

## Run

```sh
python3 main.py
```

Writes `/output/entry.png` (1024x1024 PNG, well under 1 MiB, a few
seconds). If `/output` is not writable it falls back to `./entry.png`;
a path passed as `argv[1]` (or the `ENTRY_OUT` environment variable)
overrides the destination for local testing.

Entry for the make.fun competition:
https://make.fun/bounty/u-bryanphan-sofa-fluff-denial-pairwise-image-judge-48346fd1
