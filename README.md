# uie_bench

Underwater image enhancement on an embedded CPU (Raspberry Pi 4). Each enhancer is timed per frame at 1280×720, its
sustained throughput is measured with thermal state logged, and its quality will be scored. The study design is in
[`docs/STUDY_DESIGN.md`](docs/STUDY_DESIGN.md).

## Timing harness

```sh
make -C native                      # build ee_vis (eeye's correction), on the machine that will run it
uv run pytest -q                    # tests, including ee_vis
uv run uie-bench time --input FRAMES --out runs/NAME \
    --method raw --method he --method clahe --method grayworld-clahe --method eeye \
    --threads 4 --warmup 20 --frames 600 --cooldown-temp 50 --cooling fan --ambient-c 22
uv run uie-bench time ... --method clahe --seconds 600   # sustained throughput, for the throttling figure
```

`FRAMES` is a folder of images or a video. At most `--max-input-frames` (default 60) are decoded, resized and held in
memory. Methods cycle through them, so file I/O is never timed. Warm-up lasts at least `--warmup` calls (default 20)
and at least `--warmup-min-s` seconds (default 2). On the Pi 4 a 1-call warm-up starts timing at 600 MHz; a 2 s floor
starts it at 1800 MHz, because the `ondemand` governor needs that long to ramp up.

For every method, `OUT/<method>/` holds:
- `summary.json`: median, p95 and p99 ms; frames per second; CPU-seconds per frame; a thermal summary;
- `per_frame.csv`;
- `thermal.csv`: temperature, clock, throttle flags and machine CPU, once a second.

The other files in `OUT/`:
- `run.json` records the machine, OpenCV build, code commit (and dirty state), arguments and input hashes;
- `run.log` is the progress log (`tail -f` it);
- `DONE` marks a finished run.

**What is timed:**
- The Python methods (`raw`, `he`, `clahe`, `grayworld`, `grayworld-clahe`) are OpenCV's compiled code on BGR
  frames, including each method's own colour conversions.
- `eeye` and `eeye-still` run in C on eeye's native YUV 4:2:2 format, through `native/ee_vis`: statistics plus
  correction, the region eeye itself runs.
- `eeye-still` starts each frame afresh, which is the correction without its temporal filter.
- `raw@256` resizes the frame to 256×256 and back and does nothing else. It is the reference for learned
  `NAME@256` methods, since the round trip blurs the frame.

## Temporal stability

```sh
uv run uie-bench warp --input CLIP [--input CLIP ...] --out runs/NAME --method raw --method eeye [...]
```

This command scores the flow warping error of Lai et al. (ECCV 2018) for each method's output:
- **What is measured:** the masked mean squared difference, in RGB in [0, 1], between each output frame and the next
  one warped back to it, averaged over the clip.
- **Flow and occlusion:** DIS flow and a forward-backward occlusion mask, computed once from the *raw* frames and
  shared by every method.
- **Reporting:** each method's error is shown beside the raw clip's, and as a ratio to it.
  - Contrast stretching amplifies the raw residual, and blur lowers it.
  - The comparison that isolates flicker is `eeye` against `eeye-still`.
  - Learned `NAME@256` methods are compared with `raw@256`.

Outputs in `OUT/`:
- `warp.csv`: one row per clip and method;
- `per_pair.csv`: one row per frame pair;
- `frames/CLIP/METHOD.jpg`: the middle frame, at half size;
- `run.json`, `run.log` and `DONE`, as for `time`.

## Learned models

Models are exported to ONNX on the laptop and run with ONNX Runtime on the Pi's CPU:

```sh
uv run --group export python -m uie_bench.export.funiegan \
    --weights ~/data/models/funiegan/funie_generator.pth --out models/
uv run uie-bench time ... --method funiegan --method funiegan@256
```

- **Export:** the `export` group installs CPU-only PyTorch. Checkpoints load with `weights_only=True`. The exporter
  checks the ONNX output against PyTorch and writes a `.json` sidecar next to the `.onnx`. The sidecar records the
  source, the weights and ONNX hashes, the input and output ranges, and the size multiple. Sidecars are committed;
  `.onnx` files are not.
- **Method names:**
  - `NAME` runs at the frame's own size (1280×720), padded by reflection to the model's multiple, with the padding
    split between opposite sides;
  - `NAME@N` resizes to N×N and back, as the authors run most of these models.
- **Timing:** pre- and post-processing count as part of the method. Intra-op thread spinning is off, so idle
  threads don't count as CPU cost.

| Model | Source | Check |
|---|---|---|
| `funiegan` | FUnIE-GAN generator (Islam et al., IEEE RA-L 2020), re-implemented, weights from github.com/xahidbuffon/FUnIE-GAN @ 8f934c8 (MIT) | ONNX vs PyTorch, max abs diff 1.2e-5 |
| `mobileie` | MobileIE, re-parameterised, UIEB weights (Yan et al., ICCV 2025), re-implemented, weights from github.com/AVC2-UESTC/MobileIE @ 7030d12 (Apache-2.0) | ONNX vs PyTorch, max abs diff 1.8e-5 |

`native/vendor/electric-eye/` holds eeye's correction, copied unchanged from electric-eye (see `PROVENANCE.md`
there). `ee_vis` output was checked byte-identical to electric-eye's own `bench/ee_run`: video and still modes, 1 and
4 threads, 320×240 and 322×182.

## Licence

MIT (`LICENSE`). The vendored electric-eye files in `native/vendor/electric-eye/` carry their own MIT licence.
Datasets are not part of this repository and keep their own terms (UIEB, for instance, is for non-commercial
academic use only).
