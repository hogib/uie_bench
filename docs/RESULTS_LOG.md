# Results log

Dated record of what was run, what came out, and what it rules in or out. Newest last. Run folders are under
`runs/` on the laptop (gitignored) unless another host is named. **Provenance:** entries drafted by Claude
(Opus 5.5) from the runs they cite; record this for the IEEE AI disclosure.

## 2026-12-18 — VO on AQUALOC harbour, development sequences 01 and 04

**Setup.** ORB-SLAM3 monocular (KannalaBrandt8 fisheye, settings from the Kalibr file), headless runner
`vo/orbslam3/mono_folder`, frames fed at the recorded 20 fps, 4 runs in parallel at `nice 19` on udap2. Enhanced
sequences come from `uie-bench enhance` (one pass per sequence, so eeye's temporal state is continuous). Score:
ATE RMSE after Sim(3) Umeyama alignment against the COLMAP reference (one pose per 5 frames), always with coverage,
because `SaveTrajectoryEuRoC` keeps only the largest map. The reference has no stated accuracy (Ferrera 2019:
reprojection error 0.69–0.90 px only), so centimetre differences are leads, not results.

**Dev matrix** (`runs/2026-12-18-vo-dev-matrix`, commit 7b6f3f0; 2 sequences × raw/HE/CLAHE/eeye × 5 runs, 40/40
finished). ATE RMSE in metres, median [range]:

| | #01 (all methods: 99.7 % tracked, 1 map, no loss) | #04 (haze and collision at frames ~1959–2270) |
|---|---|---|
| raw | 0.132 [0.099–0.152] | loses track, 2 maps, merged 5/5; coverage 97.7 %; 0.034–0.088 |
| HE | 0.122 [0.110–0.153] | loses track, never merged (0/5); coverage 51.6 % |
| CLAHE | 0.090 [0.080–0.109] | merged 4/5 (coverage 98.7 %) |
| eeye | 0.110 [0.031–0.130] | **r1, r5 never lose track and are wrong: 3.25 / 3.47 m**; r2–r4 lose track, not merged |

- CLAHE is below raw on #01 in 23 of 25 run pairs, by about 4 cm. Lead only (see the reference caveat).
- No loop closure fired in any run. ORB-SLAM3 time per frame: about 11 ms raw, 13–14 ms enhanced.

**Silent failure check added to `vo-score`** (commit 5ffdd7e): lost episodes, maps, merges, loops, and the
path-length ratio (estimated / true, after alignment) per 15 s window; a window outside [0.5, 2] is "off". On the dev
matrix only eeye r1 and r5 on #04 have windows off (7/14 each, minimum ratios 0.14 and 0.01). Every other run has
0 windows off, ratios 0.90–1.11, except eeye r2 on #04, minimum 0.58 (close to the cut-off).

**What the eeye failures are not:**
1. *The static dark corner* (`runs/2026-12-18-vo-h04-cornermask`): top-right corner inpainted (disc r = 64 px,
   OpenCV TELEA) in raw and eeye, 5 runs each. Masked eeye still fails silently in 3/5 (ATE 1.2–3.5 m). Masked raw
   behaves like raw (4/4 lose track once, merge, 4–7 cm). One masked raw run crashed inside ORB-SLAM3 (Sophus
   `SO3::exp` NaN abort, status 134), the only crash in 61 ORB-SLAM3 runs so far.
2. *A handful of clustered points* (`runs/2026-12-18-vo-h04-tracked`, commit e05dbfe, which logs per-frame
   keypoints, inlier map points and their spread over an 8×8 grid): raw has 0 tracked points from frame 1959 and
   loses track. The eeye runs that fail silently hold **30–100 inliers over 10–25 of 64 cells** through the whole
   haze. Figure: `runs/2026-12-18-vo-h04-tracked/tracked_haze.png`. This batch: eeye 3/5 silent (r1, r2, r5:
   3.5 m, path ratio 0.01–0.06), raw 0/5.
3. *Features fixed in the image* (sensor pattern, port dust): ORB matches between frames 5 apart in the haze move
   21–26 px, none under 1 px, for raw, HE, CLAHE and eeye alike.

**Not shown, plausible:** points triangulated in haze with poor depth let the monocular scale collapse. A strict
ratio-test matcher finds only 7–14 matches per pair in eeye's haze frames, against ORB-SLAM3's 30–100 guided matches.

**Result as it stands.** On #04, unmasked eeye fails silently in 5 of 10 runs (both batches); raw in 0 of 14
(including masked raw). Enhancement can keep a tracker running through haze where it would otherwise stop, and the
trajectory it then produces can be wrong by metres while the tracker reports OK. Without the path-ratio check this
would be scored as full coverage.

## 2026-12-18 — Pi 4: bare board, then the cooler

**Bare-board sustained run** (Pi `~/uie_bench/runs/2026-12-18-sustained-bare`, copied to `runs/`; 1280×720, 4
threads, 10 min per method, `--cooling bare-open-air`, Brackish input as the latency runs). Stopped by hand after
HE, as intended (the bare board is not a paper condition; the sealed box is the worst case), so the folder has no
DONE; raw and HE are complete.

| Method | fps, first 30 s | fps, last 60 s | Peak | Soft limit (flag 0x8) |
|---|---|---|---|---|
| raw (copy) | 929 | 928 | 64 °C | never |
| HE | 122.5 | 113.5 (−7 %) | 84 °C | from 265 s, then on for the rest; clock down to 1629 MHz |

HE also steps down ~3 % at about 80 s, at 73 °C, before any flag. Cause not known; compare with the cooled run.

**Cooler fitted** about 21:20 (heatsink + fan; model and fan pin to record). Fitted with the board powered, then
rebooted at 21:28 so `get_throttled` starts at `0x0`. Idle temperature fell from 47 °C (bare) to 37–38 °C.
First cooled latency set (`runs/2026-12-18-light-cooled` on the Pi): same medians as bare within 1–2 %, as expected
for 600-frame runs; temperature after CLAHE 51.6 °C against 65.7 °C bare; the whole set took 49 s against 5 min 18 s,
the difference being cooldown waits. Cooled latency (4 sets) and sustained runs: `runs/2026-12-18-cooled.sh` on
the Pi, log `runs/2026-12-18-cooled.log`.

**Correction (2026-12-19): the fan was miswired from fitting until about 22:37.** The user moved the red lead to
pin 4 (5 V) then; the temperature in the grey-world + CLAHE run fell from 61 to 54 °C from 170 s into it, under the
same load. So these 2026-12-18 runs are **"heatsink, fan miswired"** (fan state unknown: off, or slow), not the cooled
condition: all `2026-12-18-light-cooled*` and `2026-12-18-mobileie-cooled` latency runs, and the sustained raw, HE,
CLAHE, grey-world and grey-world + CLAHE. Sustained eeye, MobileIE@256 and FUnIE-GAN@256 ran with the fan working.
The affected runs are repeated with the fan on 5 V in `2026-12-19-*` (`runs/2026-12-19-cooled-rerun.sh` on the Pi,
label `heatsink-fan-5v`). Idle temperature: 47 °C bare, 37–38 °C miswired, 33.6 °C with the fan on 5 V.

**Cooled sustained runs, as first recorded** (`runs/2026-12-18-sustained-cooled`, finished 23:15; `get_throttled` still `0x0` at the
end, so no throttle or soft-limit event since the reboot). Rate in the last minute against the first 30 s, peak
temperature:

| Method | fps (wall, `summary.json`) | Rate change | Peak |
|---|---|---|---|
| raw (copy) | 930 | 0 % | 57 °C |
| HE | 121 | 0 % (bare: −7 %, 84 °C) | 69 °C |
| CLAHE | 67.0 | −1.5 %, after ~480 s, clock at 1800 MHz | 73 °C |
| grey-world | 354 | 0 % | 59 °C |
| grey-world + CLAHE | 56.6 | 0 % | 63 °C, then falling to 54 °C from ~200 s under the same load (the fan being rewired, see the correction above) |
| eeye | 358 | 0 % | 59 °C |
| MobileIE@256 | 13.2 | 0 % | 55 °C |
| FUnIE-GAN@256 | 2.9 | 0 % | 59 °C |

With the fan nothing throttles in 10 minutes and the hottest method (CLAHE) stays 7 °C under the soft limit. The bare
board's early 3 % HE step at 80 s does not occur with the fan, and the clock was at 1800 MHz then, so it is thermal
but not a clock cap; cause not established. Figure: `runs/2026-12-18-sustained-bare-vs-cooled.png`.

**Cooled sustained runs, fan on 5 V** (`runs/2026-12-19-sustained-cooled`, 00:45–01:35 on 2026-12-19, start at
idle 33.6 °C; `get_throttled` `0x0` at the end). Raw, HE, CLAHE, grey-world and grey-world + CLAHE are from this
rerun; eeye, MobileIE@256 and FUnIE-GAN@256 from 2026-12-18, which ran with the fan working.

| Method | fps (wall, `summary.json`) | Rate change, last 60 s vs first 30 s | Peak, 5 V | Peak, miswired | Peak, bare |
|---|---|---|---|---|---|
| raw (copy) | 928 | 0 % | 47 °C | 57 °C | 64 °C |
| HE | 121.5 | 0 % (bare: −7 %) | 54 °C | 69 °C | 84 °C |
| CLAHE | 66.4 | 0 % | 58 °C | 73 °C | – |
| grey-world | 354 | 0 % | 51 °C | 59 °C | – |
| grey-world + CLAHE | 56.4 | 0 % | 57 °C | 63 °C | – |
| eeye | 358 | 0 % | 59 °C | – | – |
| MobileIE@256 | 13.2 | 0 % | 55 °C | – | – |
| FUnIE-GAN@256 | 2.9 | 0 % | 59 °C | – | – |

"0 %" is within ±0.5 %. With the fan on 5 V every method runs 10 minutes at 1800 MHz with no flag, and the hottest
(eeye, FUnIE-GAN@256) peak about 21 °C under the soft limit. The miswired runs reached the same frame rates, so the
2026-12-18 fps numbers stand; only their temperatures overstate the cooled condition. Raw starts at 47 °C and cools
to 43 °C: the cooldown gate is 50 °C, above what the fan holds a copy loop at. Figure:
`runs/2026-12-19-sustained-bare-vs-cooled.png` (bare = `2026-12-18-sustained-bare`; cooled = the five rerun methods
plus the three 2026-12-18 ones, combined through a folder of symlinks, since the script takes one folder per
condition).

**Latency, fan on 5 V** (`2026-12-19-light-cooled{,-rep1..3}`, `-light-cooled-funiegan256{,-rep1..3}`,
`-mobileie-cooled`). Median p50 over the four repetitions against bare (2026-12-17): within 1 % for every light
method, MobileIE@256 76.4 vs 76.2 ms, MobileIE (full size) 870 vs 880 ms; FUnIE-GAN@256 347 vs 336 ms (+3 %, repetition
p50s 340–354 vs 332–345 ms). The miswired runs agree with both within the same margins. As expected, cooling does not
change short-run latency; it only matters for sustained load.

Figure script: `scripts/fig_sustained.py` (frame rate relative to the first 30 s and SoC temperature, per method,
one line per condition).
