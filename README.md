# uee_bench

Underwater image enhancement on an embedded CPU (Raspberry Pi 4). Each enhancer is timed per frame at 1280×720, its
sustained throughput is measured with thermal state logged, and its quality will be scored. The study design is in
[`docs/STUDY_DESIGN.md`](docs/STUDY_DESIGN.md).

## Timing harness

```sh
make -C native                      # build ee_vis (eeye's correction), on the machine that will run it
uv run pytest -q                    # tests, including ee_vis
uv run uee-bench time --input FRAMES --out runs/NAME \
    --method raw --method he --method clahe --method grayworld-clahe --method eeye \
    --threads 4 --warmup 20 --frames 600 --cooldown-temp 50
uv run uee-bench time ... --method clahe --seconds 600   # sustained throughput, for the throttling figure
```

`FRAMES` is a folder of images or a video. At most `--max-input-frames` (default 60) are decoded, resized and held in
memory. Methods cycle through them, so file I/O is never timed.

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

`native/vendor/electric-eye/` holds eeye's correction, copied unchanged from electric-eye (see `PROVENANCE.md`
there). `ee_vis` output was checked byte-identical to electric-eye's own `bench/ee_run`: video and still modes, 1 and
4 threads, 320×240 and 322×182.
